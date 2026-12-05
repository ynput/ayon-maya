import logging
from collections import defaultdict

import ayon_api
from qtpy import QtWidgets, QtCore

from ayon_core.pipeline import get_current_project_name
from ayon_core.style import get_objected_colors
from ayon_core.tools.utils.lib import (
    preserve_expanded_rows,
    preserve_selection,
)

from .models import (
    AssetModel,
    LookModel,
    TreeModel,
)
from . import commands
from .views import View

from maya import cmds


class SeparatorItemDelegate(QtWidgets.QStyledItemDelegate):
    """Draw separators of a combobox as a line.

    The default combobox delegate draws them 1px high, which is invisible
    with the AYON stylesheet.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._color = get_objected_colors("bg-menu-separator").get_qcolor()

    @staticmethod
    def _is_separator(index):
        return index.data(QtCore.Qt.AccessibleDescriptionRole) == "separator"

    def sizeHint(self, option, index):
        if self._is_separator(index):
            return QtCore.QSize(0, 9)
        return super().sizeHint(option, index)

    def paint(self, painter, option, index):
        if not self._is_separator(index):
            super().paint(painter, option, index)
            return
        rect = option.rect
        y = rect.center().y()
        painter.save()
        painter.setPen(self._color)
        painter.drawLine(rect.left() + 4, y, rect.right() - 4, y)
        painter.restore()


class AssetOutliner(QtWidgets.QWidget):
    refreshed = QtCore.Signal()
    selection_changed = QtCore.Signal()

    def __init__(self, parent=None):
        super(AssetOutliner, self).__init__(parent)

        title = QtWidgets.QLabel("Assets", self)
        title.setAlignment(QtCore.Qt.AlignCenter)
        title.setStyleSheet("font-weight: bold; font-size: 12px")

        project_label = QtWidgets.QLabel("Project:", self)
        project_combobox = QtWidgets.QComboBox(self)
        project_combobox.setItemDelegate(
            SeparatorItemDelegate(project_combobox)
        )
        project_combobox.setToolTip(
            "Project to find the folders and looks of the nodes in.\n"
            "Projects above the separator are loaded in the scene."
        )
        project_layout = QtWidgets.QHBoxLayout()
        project_layout.addWidget(project_label)
        project_layout.addWidget(project_combobox, 1)

        model = AssetModel()
        view = View(self)
        view.setModel(model)
        view.customContextMenuRequested.connect(self.right_mouse_menu)
        view.setSortingEnabled(False)
        view.setHeaderHidden(True)
        view.setIndentation(10)

        from_all_asset_btn = QtWidgets.QPushButton(
            "Get All Assets", self
        )
        from_selection_btn = QtWidgets.QPushButton(
            "Get Assets From Selection", self
        )

        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(title)
        layout.addLayout(project_layout)
        layout.addWidget(from_all_asset_btn)
        layout.addWidget(from_selection_btn)
        layout.addWidget(view)

        self._fill_projects(project_combobox)

        # Build connections
        project_combobox.currentIndexChanged.connect(self._on_project_changed)
        from_selection_btn.clicked.connect(self.get_selected_assets)
        from_all_asset_btn.clicked.connect(self.get_all_assets)

        selection_model = view.selectionModel()
        selection_model.selectionChanged.connect(self.selection_changed)

        self.view = view
        self.model = model
        self._project_combobox = project_combobox

        self.log = logging.getLogger(__name__)

    @staticmethod
    def _fill_projects(combobox):
        """List projects loaded in the scene above a separator.

        The current project is listed first in its group and selected.
        """
        current_project_name = get_current_project_name()
        scene_project_names = commands.get_scene_project_names()
        project_names = set(ayon_api.get_project_names())
        project_names.add(current_project_name)

        def sort_key(project_name):
            return project_name != current_project_name, project_name.lower()

        scene_project_names = sorted(scene_project_names, key=sort_key)
        other_project_names = sorted(
            project_names.difference(scene_project_names), key=sort_key
        )
        combobox.addItems(scene_project_names)
        if scene_project_names and other_project_names:
            combobox.insertSeparator(combobox.count())
        combobox.addItems(other_project_names)
        combobox.setCurrentText(current_project_name)

    def _on_project_changed(self):
        self.clear()

    def get_project_name(self):
        """Return project to find the folders and looks in."""
        return self._project_combobox.currentText()

    def clear(self):
        self.model.clear()

        # fix looks remaining visible when no items present after "refresh"
        # todo: figure out why this workaround is needed.
        self.selection_changed.emit()

    def add_items(self, items):
        """Add new items to the outliner"""

        self.model.add_items(items)
        self.refreshed.emit()

    def get_selected_items(self):
        """Get current selected items from view

        Returns:
            list: list of dictionaries
        """

        selection_model = self.view.selectionModel()
        return [row.data(TreeModel.ItemRole)
                for row in selection_model.selectedRows(0)]

    def get_all_assets(self):
        """Add all items from the current scene"""

        with preserve_expanded_rows(self.view):
            with preserve_selection(self.view):
                self.clear()
                nodes = commands.get_all_asset_nodes()
                items = commands.create_items_from_nodes(
                    nodes, self.get_project_name()
                )
                self.add_items(items)
                return len(items) > 0

    def get_selected_assets(self):
        """Add all selected items from the current scene"""

        with preserve_expanded_rows(self.view):
            with preserve_selection(self.view):
                self.clear()
                nodes = commands.get_selected_nodes()
                items = commands.create_items_from_nodes(
                    nodes, self.get_project_name()
                )
                self.add_items(items)

    def get_nodes(self, selection=False):
        """Find the nodes in the current scene per folder."""

        items = self.get_selected_items()

        # Collect all nodes by hash (optimization)
        if not selection:
            nodes = cmds.ls(dag=True, long=True)
        else:
            nodes = commands.get_selected_nodes()
        id_nodes = commands.create_folder_id_hash(nodes)

        # Collect the asset item entries per folder
        # and collect the namespaces we'd like to apply
        folder_items = {}
        namespaces_by_folder_path = defaultdict(set)
        for item in items:
            folder_entity = item["folder_entity"]
            folder_id = folder_entity["id"]
            folder_path = folder_entity["path"]
            namespaces_by_folder_path[folder_path].add(item.get("namespace"))

            if folder_path in folder_items:
                continue

            folder_items[folder_path] = item
            folder_items[folder_path]["nodes"] = id_nodes.get(folder_id, [])

        # Filter nodes to namespace (if only namespaces were selected)
        for folder_path in folder_items:
            namespaces = namespaces_by_folder_path[folder_path]

            # When None is present there should be no filtering
            if None in namespaces:
                continue

            # Else only namespaces are selected and *not* the top entry so
            # we should filter to only those namespaces.
            nodes = folder_items[folder_path]["nodes"]
            nodes = [node for node in nodes if
                     commands.get_namespace_from_node(node) in namespaces]
            folder_items[folder_path]["nodes"] = nodes

        return folder_items

    def select_asset_from_items(self):
        """Select nodes from listed asset"""

        items = self.get_nodes(selection=False)
        nodes = []
        for item in items.values():
            nodes.extend(item["nodes"])

        commands.select(nodes)

    def right_mouse_menu(self, pos):
        """Build RMB menu for asset outliner"""

        active = self.view.currentIndex()  # index under mouse
        active = active.sibling(active.row(), 0)  # get first column
        globalpos = self.view.viewport().mapToGlobal(pos)

        menu = QtWidgets.QMenu(self.view)

        # Direct assignment
        apply_action = QtWidgets.QAction(menu, text="Select nodes")
        apply_action.triggered.connect(self.select_asset_from_items)

        if not active.isValid():
            apply_action.setEnabled(False)

        menu.addAction(apply_action)

        menu.exec_(globalpos)


class LookOutliner(QtWidgets.QWidget):
    menu_apply_action = QtCore.Signal()

    def __init__(self, parent=None):
        super(LookOutliner, self).__init__(parent)

        # Looks from database
        title = QtWidgets.QLabel("Looks", self)
        title.setAlignment(QtCore.Qt.AlignCenter)
        title.setStyleSheet("font-weight: bold; font-size: 12px")
        title.setAlignment(QtCore.Qt.AlignCenter)

        model = LookModel()

        # Proxy for dynamic sorting
        proxy = QtCore.QSortFilterProxyModel()
        proxy.setSourceModel(model)

        view = View(self)
        view.setModel(proxy)
        view.setMinimumHeight(180)
        view.setToolTip("Use right mouse button menu for direct actions")
        view.customContextMenuRequested.connect(self.right_mouse_menu)
        view.sortByColumn(0, QtCore.Qt.AscendingOrder)

        # look manager layout
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(title)
        layout.addWidget(view)

        self.view = view
        self.model = model

    def clear(self):
        self.model.clear()

    def add_items(self, items):
        self.model.add_items(items)

    def get_selected_items(self):
        """Get current selected items from view

        Returns:
            list: list of dictionaries
        """

        items = [i.data(TreeModel.ItemRole) for i in self.view.get_indices()]
        return [item for item in items if item is not None]

    def right_mouse_menu(self, pos):
        """Build RMB menu for look view"""

        active = self.view.currentIndex()  # index under mouse
        active = active.sibling(active.row(), 0)  # get first column
        globalpos = self.view.viewport().mapToGlobal(pos)

        if not active.isValid():
            return

        menu = QtWidgets.QMenu(self.view)

        # Direct assignment
        apply_action = QtWidgets.QAction(menu, text="Assign looks..")
        apply_action.triggered.connect(self.menu_apply_action)

        menu.addAction(apply_action)

        menu.exec_(globalpos)
