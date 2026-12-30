import inspect

from ayon_maya.api import plugin
from ayon_core.lib import BoolDef


class CreateXgen(plugin.MayaCreator):
    """Xgen"""

    identifier = "io.openpype.creators.maya.xgen"
    label = "Xgen"
    product_base_type = "xgen"
    product_type = product_base_type
    icon = "pagelines"
    description = "XGen collection with its descriptions and guides."
    detailed_description = inspect.cleandoc("""
        ### Xgen

        Publishes a single XGen collection (`xgmPalette`) with its
        descriptions and the geometry it is grown on.

        Add only the collection node to the instance. The collection must
        be in a namespace and may not have inactive modifiers.
    """)

    def get_instance_attr_defs(self):
        return [
            BoolDef("farm",
                    label="Submit to Farm",
                    default=False),
        ]
