import inspect

from ayon_maya.api import plugin
from ayon_core.lib import EnumDef


class CreateMayaUsdLayer(plugin.MayaCreator):
    """Create Maya USD Export from `mayaUsdProxyShape` layer"""

    identifier = "io.openpype.creators.maya.mayausdlayer"
    label = "Maya USD Export Layer"
    product_base_type = "usd"
    product_type = product_base_type
    icon = "cubes"
    description = "A layer of a Maya USD proxy shape stage, published as is."
    detailed_description = inspect.cleandoc("""
        ### Maya USD Export Layer

        Publishes a single layer of a `mayaUsdProxyShape` stage, including
        any edits made to it in Maya.

        Choose the proxy shape and layer with **Stage and Layer
        Identifier**. The layer is exported as is; nothing else in the Maya
        scene is included.
    """)

    def get_publish_families(self):
        return ["usd", "mayaUsdLayer"]

    def get_instance_attr_defs(self):

        from maya import cmds
        import mayaUsd

        # Construct the stage + layer EnumDef from the maya proxies in the
        # scene and the Sdf.Layer stack of the Usd.Stage per proxy.
        items = []
        for proxy in cmds.ls(type="mayaUsdProxyShape", long=True):
            stage = mayaUsd.ufe.getStage(proxy)
            if not stage:
                continue

            for layer in stage.GetLayerStack(includeSessionLayers=False):

                proxy_nice_name = proxy.rsplit("|", 2)[-2]
                layer_nice_name = layer.GetDisplayName()
                label = "{} -> {}".format(proxy_nice_name, layer_nice_name)
                value = ">".join([proxy, layer.identifier])

                items.append({
                    "label": label,
                    "value": value
                })

        if not items:
            # EnumDef is not allowed to be empty
            items.append("<NONE>")

        defs = [
            EnumDef("defaultUSDFormat",
                    label="File format",
                    items={
                        "usdc": "Binary",
                        "usda": "ASCII"
                    },
                    default="usdc"),
            EnumDef("stageLayerIdentifier",
                    label="Stage and Layer Identifier",
                    items=items)
        ]

        return defs
