# -*- coding: utf-8 -*-
"""Creator of Redshift proxy product types."""

from ayon_maya.api import plugin, lib
from ayon_core.lib import BoolDef


class CreateRedshiftProxy(plugin.MayaCreator):
    """Create instance of Redshift Proxy product."""

    identifier = "io.openpype.creators.maya.redshiftproxy"
    label = "Redshift Proxy"
    product_base_type = "redshiftproxy"
    product_type = product_base_type
    icon = "gears"
    description = "Redshift proxy (.rs) export."

    def get_instance_attr_defs(self):

        defs = [
            BoolDef("farm",
                    label="Submit to Farm",
                    default=False),
            BoolDef("animation",
                    label="Export animation",
                    default=False)
        ]

        defs.extend(lib.collect_animation_defs(
            create_context=self.create_context))
        return defs
