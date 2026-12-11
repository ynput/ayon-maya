import json
from pydantic import validator
from ayon_server.settings import (
    BaseSettingsModel,
    SettingsField,
    ensure_unique_names,
)
from ayon_server.exceptions import BadRequestException
from .publish_playblast import (
    ExtractPlayblastSetting,
    DEFAULT_PLAYBLAST_SETTING,
)


def extract_maya_usd_overrides_enum():
    return [
        {"label": "Strip Namespaces", "value": "stripNamespaces"},
        {"label": "World-Space", "value": "worldspace"},
        {"label": "Export Component Tags", "value": "exportComponentTags"},
        {"label": "Export Visibility", "value": "exportVisibility"},
        {"label": "Merge Transform and Shape", "value": "mergeTransformAndShape"},
        {"label": "Default Subdivision Method", "value": "defaultMeshScheme"},
        {"label": "Export BlendShapes", "value": "exportBlendShapes"},
        {"label": "Export Skins", "value": "exportSkin"},
        {"label": "Export Skeletons", "value": "exportSkels"},
        {"label": "Export Collection Based Bindings", "value": "exportCollectionBasedBindings"},
        {"label": "Export Color Sets", "value": "exportColorSets"},
        {"label": "Export Display Color", "value": "exportDisplayColor"},
        {"label": "Export Materials", "value": "exportMaterials"},
        {"label": "Export Assigned Materials", "value": "exportAssignedMaterials"},
        {"label": "Export Instances", "value": "exportInstances"},
        {"label": "Export UVs", "value": "exportUVs"},
        {"label": "Up Axis", "value": "upAxis"},
        {"label": "Export Unit", "value": "unit"},
    ]


def up_axis_enum():
    """Get Up Axis enumerator."""
    return [
        {"label": "y", "value": "y"},
        {"label": "z", "value": "z"},
    ]


def extract_alembic_data_format_enum():
    return [
        {"label": "ogawa", "value": "ogawa"},
        {"label": "HDF", "value": "HDF"}
    ]


def extract_alembic_overrides_enum():
    return [
        {"label": "Custom Attributes", "value": "attr"},
        {"label": "Custom Attributes Prefix", "value": "attrPrefix"},
        {"label": "Data Format", "value": "dataFormat"},
        {"label": "Euler Filter", "value": "eulerFilter"},
        {"label": "Mel Per Frame Callback", "value": "melPerFrameCallback"},
        {"label": "Mel Post Job Callback", "value": "melPostJobCallback"},
        {"label": "Pre Roll", "value": "preRoll"},
        {"label": "Pre Roll Start Frame", "value": "preRollStartFrame"},
        {
            "label": "Python Per Frame Callback",
            "value": "pythonPerFrameCallback"
        },
        {
            "label": "Python Post Job Callback",
            "value": "pythonPostJobCallback"
        },
        {"label": "Renderable Only", "value": "renderableOnly"},
        {"label": "Strip Namespaces", "value": "stripNamespaces"},
        {"label": "User Attr", "value": "userAttr"},
        {"label": "User Attr Prefix", "value": "userAttrPrefix"},
        {"label": "UV Write", "value": "uvWrite"},
        {"label": "UVs Only", "value": "uvsOnly"},
        {"label": "Verbose", "value": "verbose"},
        {"label": "Visible Only", "value": "visibleOnly"},
        {"label": "Whole Frame Geo", "value": "wholeFrameGeo"},
        {"label": "World Space", "value": "worldSpace"},
        {"label": "Write Color Sets", "value": "writeColorSets"},
        {"label": "Write Creases", "value": "writeCreases"},
        {"label": "Write Face Sets", "value": "writeFaceSets"},
        {"label": "Write Normals", "value": "writeNormals"},
        {"label": "Write UV Sets", "value": "writeUVSets"},
        {"label": "Write Visibility", "value": "writeVisibility"}
    ]


class BasicExtractorModel(BaseSettingsModel):
    enabled: bool = SettingsField(False, title="Enabled")
    optional: bool = SettingsField(False, title="Optional")
    active: bool = SettingsField(False, title="Active")


class BasicValidateModel(BaseSettingsModel):
    enabled: bool = SettingsField(False, title="Enabled")
    optional: bool = SettingsField(False, title="Optional")
    active: bool = SettingsField(False, title="Active")


class ValidateMeshUVSetMap1Model(BasicValidateModel):
    """Validate model's default uv set exists and is named 'map1'."""
    pass


class ValidateNoAnimationModel(BasicValidateModel):
    """Ensure no keyframes on nodes in the Instance."""
    pass


class ValidateRigOutSetNodeIdsModel(BaseSettingsModel):
    enabled: bool = SettingsField(
        False,
        title="ValidateSkinclusterDeformerSet"
    )
    optional: bool = SettingsField(False, title="Optional")
    allow_history_only: bool = SettingsField(False, title="Allow history only")


class ValidateModelContentModel(BaseSettingsModel):
    enabled: bool = SettingsField(False, title="Enabled")
    optional: bool = SettingsField(False, title="Optional")
    validate_top_group: bool = SettingsField(
        False,
        title="Validate one top group"
    )


class ValidateTransformNamingSuffixModel(BaseSettingsModel):
    enabled: bool = SettingsField(False, title="Enabled")
    optional: bool = SettingsField(False, title="Optional")
    SUFFIX_NAMING_TABLE: str = SettingsField(
        "{}",
        title="Suffix Naming Tables",
        widget="textarea",
        description=(
            "Validates transform suffix based on"
            " the type of its children shapes."
        )
    )

    @validator("SUFFIX_NAMING_TABLE")
    def validate_json(cls, value):
        if not value.strip():
            return "{}"
        try:
            converted_value = json.loads(value)
            success = isinstance(converted_value, dict)
        except json.JSONDecodeError:
            success = False

        if not success:
            raise BadRequestException(
                "The text can't be parsed as json object"
            )
        return value
    ALLOW_IF_NOT_IN_SUFFIX_TABLE: bool = SettingsField(
        False,
        title="Allow if suffix not in table"
    )


class CollectMayaRenderModel(BaseSettingsModel):
    sync_workfile_version: bool = SettingsField(
        False,
        title="Sync render version with workfile"
    )


class CollectFbxAnimationModel(BaseSettingsModel):
    enabled: bool = SettingsField(False, title="Collect Fbx Animation")
    optional: bool = SettingsField(False, title="Optional")
    active: bool = SettingsField(False, title="Active")
    input_connections: bool = SettingsField(True, title="Input Connections")
    up_axis: str = SettingsField(
        "",
        enum_resolver=up_axis_enum, title="Up Axis"
    )


class CollectFbxCameraModel(BaseSettingsModel):
    enabled: bool = SettingsField(False, title="CollectFbxCamera")
    optional: bool = SettingsField(False, title="Optional")
    active: bool = SettingsField(False, title="Active")
    input_connections: bool = SettingsField(True, title="Input Connections")
    up_axis: str = SettingsField(
        "",
        enum_resolver=up_axis_enum, title="Up Axis"
    )


class CollectFbxMatchmoveModel(CollectFbxCameraModel):
    enabled: bool = SettingsField(False, title="CollectFbxMatchmove")


class CollectGLTFModel(BaseSettingsModel):
    enabled: bool = SettingsField(False, title="CollectGLTF")


class CollectMayaUsdFilterPropertiesModel(BaseSettingsModel):
    enabled: bool = SettingsField(
        False,
        title="Maya USD Export Chaser: Filter Properties"
    )
    default_filter: str = SettingsField(
        title="Default Filter",
        description=(
            "Set the default filter for USD properties to export. It uses"
            " [SideFX Houdini Pattern Matching in Parameters]"
            "(https://www.sidefx.com/docs/houdini/network/patterns.html)."
            "\nSome examples would include:\n"
            "- Only include xforms: `xformOp*`\n"
            "- Everything but xforms: `* ^xformOp*`\n"
            "- Everything but mesh point data: `* ^extent ^points"
            " ^faceVertexCounts ^faceVertexIndices ^primvars*`"
        ),
        default=""
    )


class ValidateFrameRangeModel(BaseSettingsModel):
    enabled: bool = SettingsField(False, title="ValidateFrameRange")
    optional: bool = SettingsField(False, title="Optional")
    active: bool = SettingsField(False, title="Active")
    exclude_product_base_types: list[str] = SettingsField(
        default_factory=list,
        title="Exclude product base types"
    )


class ValidateShaderNameModel(BaseSettingsModel):
    """
    Shader name regex can use named capture group asset to validate against current asset name.
    """
    enabled: bool = SettingsField(False, title="ValidateShaderName")
    optional: bool = SettingsField(False, title="Optional")
    active: bool = SettingsField(False, title="Active")
    regex: str = SettingsField(
        "(?P<asset>.*)_(.*)_SHD",
        title="Validation regex"
    )


class ValidateAttributesModel(BaseSettingsModel):
    enabled: bool = SettingsField(False, title="ValidateAttributes")
    attributes: str = SettingsField(
        "{}", title="Attributes", widget="textarea")

    @validator("attributes")
    def validate_json(cls, value):
        if not value.strip():
            return "{}"
        try:
            converted_value = json.loads(value)
            success = isinstance(converted_value, dict)
        except json.JSONDecodeError:
            success = False

        if not success:
            raise BadRequestException(
                "The attributes can't be parsed as json object"
            )
        return value


class ValidateLoadedPluginModel(BaseSettingsModel):
    enabled: bool = SettingsField(False, title="ValidateLoadedPlugin")
    optional: bool = SettingsField(False, title="Optional")
    whitelist_native_plugins: bool = SettingsField(
        False,
        title="Whitelist Maya Native Plugins"
    )
    authorized_plugins: list[str] = SettingsField(
        default_factory=list, title="Authorized plugins"
    )


class ValidateMayaUnitsModel(BaseSettingsModel):
    enabled: bool = SettingsField(False, title="ValidateMayaUnits")
    optional: bool = SettingsField(False, title="Optional")
    validate_linear_units: bool = SettingsField(
        False,
        title="Validate linear units",
        description=(
            "Whether to validate the Maya scene linear units against "
            "the _Scene Unit_ settings"
        ),
    )
    validate_angular_units: bool = SettingsField(
        False,
        title="Validate angular units",
        description=(
            "Whether to validate the Maya scene angular units against "
            "the _Scene Unit_ settings"
        ),
    )
    validate_fps: bool = SettingsField(
        False,
        title="Validate FPS",
        description=(
            "Whether to validate the Maya scene FPS against the task "
            "context's FPS"
        ))


class ValidateUnrealStaticMeshNameModel(BaseSettingsModel):
    enabled: bool = SettingsField(False, title="ValidateUnrealStaticMeshName")
    optional: bool = SettingsField(False, title="Optional")
    validate_mesh: bool = SettingsField(False, title="Validate mesh names")
    validate_collision: bool = SettingsField(
        False,
        title="Validate collision names"
    )


class ValidateCycleErrorModel(BaseSettingsModel):
    enabled: bool = SettingsField(False, title="ValidateCycleError")
    optional: bool = SettingsField(False, title="Optional")
    families: list[str] = SettingsField(
        default_factory=list, title="Families"
    )


class ValidatePluginPathAttributesAttrModel(BaseSettingsModel):
    name: str = SettingsField(title="Node type")
    value: str = SettingsField(title="Attribute")


class ValidatePluginPathAttributesModel(BaseSettingsModel):
    """Fill in the node types and attributes you want to validate.

    <p>e.g. <b>AlembicNode.abc_file</b>, the node type is <b>AlembicNode</b>
    and the node attribute is <b>abc_file</b>
    """

    enabled: bool = SettingsField(False, title="Enabled")
    optional: bool = SettingsField(False, title="Optional")
    active: bool = SettingsField(False, title="Active")
    attribute: list[ValidatePluginPathAttributesAttrModel] = SettingsField(
        default_factory=list,
        title="File Attribute"
    )

    @validator("attribute")
    def validate_unique_outputs(cls, value):
        ensure_unique_names(value)
        return value


# Validate Render Setting
class RendererAttributesModel(BaseSettingsModel):
    _layout = "compact"
    type: str = SettingsField(title="Type")
    value: str = SettingsField(title="Value")


class ValidateRenderSettingsModel(BaseSettingsModel):
    enabled: bool = SettingsField(False, title="Enabled")
    optional: bool = SettingsField(False, title="Optional")
    active: bool = SettingsField(False, title="Active")
    arnold_render_attributes: list[RendererAttributesModel] = SettingsField(
        default_factory=list, title="Arnold Render Attributes")
    vray_render_attributes: list[RendererAttributesModel] = SettingsField(
        default_factory=list, title="VRay Render Attributes")
    redshift_render_attributes: list[RendererAttributesModel] = SettingsField(
        default_factory=list, title="Redshift Render Attributes")
    renderman_render_attributes: list[RendererAttributesModel] = SettingsField(
        default_factory=list, title="Renderman Render Attributes")


class ValidateCameraContentsModel(BaseSettingsModel):
    enabled: bool = SettingsField(False, title="Enabled")
    optional: bool = SettingsField(False, title="Optional")
    validate_shapes: bool = SettingsField(
        False,
        title="Validate presence of shapes"
    )


class ExtractProxyAlembicModel(BasicExtractorModel):
    families: list[str] = SettingsField(
        default_factory=list,
        title="Families")


class ExtractAlembicModel(BasicExtractorModel):
    families: list[str] = SettingsField(
        default_factory=list,
        title="Families")
    eulerFilter: bool = SettingsField(
        False,
        title="Euler Filter",
        description="Apply Euler filter while sampling rotations."
    )
    renderableOnly: bool = SettingsField(
        False,
        title="Renderable Only",
        description="Only export renderable visible shapes."
    )
    stripNamespaces: bool = SettingsField(
        False,
        title="Strip Namespaces",
        description=(
            "Namespaces will be stripped off of the node before being written "
            "to Alembic."
        )
    )
    uvsOnly: bool = SettingsField(
        False,
        title="UVs Only",
        description=(
            "If this flag is present, only uv data for PolyMesh and SubD "
            "shapes will be written to the Alembic file."
        )
    )
    uvWrite: bool = SettingsField(
        False,
        title="UV Write",
        description=(
            "Uv data for PolyMesh and SubD shapes will be written to the "
            "Alembic file."
        )
    )
    verbose: bool = SettingsField(
        False,
        title="Verbose",
        description="Prints the current frame that is being evaluated."
    )
    visibleOnly: bool = SettingsField(
        False,
        title="Visible Only",
        description="Only export dag objects visible during frame range."
    )
    wholeFrameGeo: bool = SettingsField(
        False,
        title="Whole Frame Geo",
        description=(
            "Data for geometry will only be written out on whole frames."
        )
    )
    worldSpace: bool = SettingsField(
        False,
        title="World Space",
        description="Any root nodes will be stored in world space."
    )
    writeColorSets: bool = SettingsField(
        False,
        title="Write Color Sets",
        description="Write vertex colors with the geometry."
    )
    writeCreases: bool = SettingsField(
        False,
        title="Write Creases",
        description="Write the geometry's edge and vertex crease information."
    )
    writeFaceSets: bool = SettingsField(
        False,
        title="Write Face Sets",
        description="Write face sets with the geometry."
    )
    writeFaceSetsForceFaceAssignment: bool = SettingsField(
        False,
        title="Write Face Sets: Force all assignments",
        description=(
            "When writing with face sets is enabled then force all"
            " assignments to be face assignments on export so that all"
            " material assignments become face sets."
        )
    )
    writeNormals: bool = SettingsField(
        False,
        title="Write Normals",
        description="Write normals with the deforming geometry."
    )
    writeUVSets: bool = SettingsField(
        False,
        title="Write UV Sets",
        description=(
            "Write all uv sets on MFnMeshes as vector 2 indexed geometry "
            "parameters with face varying scope."
        )
    )
    writeVisibility: bool = SettingsField(
        False,
        title="Write Visibility",
        description=(
            "Visibility state will be stored in the Alembic file. Otherwise "
            "everything written out is treated as visible."
        )
    )
    preRoll: bool = SettingsField(
        False,
        title="Pre Roll",
        description=(
            "When enabled, the pre roll start frame is used to pre roll the "
            "When enabled, the pre roll start frame is used to being the "
            "evaluation of the mesh. From the pre roll start frame to the "
            "alembic start frame, will not be written to disk. This can be "
            "used for simulation run up."
        )
    )
    preRollStartFrame: int = SettingsField(
        0,
        title="Pre Roll Start Frame",
        description=(
            "The frame to start scene evaluation at.  This is used to set the "
            "starting frame for time dependent translations and can be used to"
            " evaluate run-up that isn't actually translated.\n"
            "NOTE: Pre Roll needs to be enabled for this start frame "
            "to be considered."
        )
    )
    dataFormat: str = SettingsField(
        "",
        enum_resolver=extract_alembic_data_format_enum,
        title="Data Format",
        description="The data format to use to write the file."
    )
    bake_attributes: list[str] = SettingsField(
        default_factory=list, title="Bake Attributes",
        description="List of attributes that will be included in the alembic "
                    "export.",
    )
    bake_attribute_prefixes: list[str] = SettingsField(
        default_factory=list, title="Bake Attribute Prefixes",
        description="List of attribute prefixes for attributes that will be "
                    "included in the alembic export.",
    )
    attr: str = SettingsField(
        "",
        title="Custom Attributes",
        placeholder="attr1;attr2",
        description=(
            "Attributes matching by name will be included in the Alembic "
            "export. Attributes should be separated by semi-colon `;`"
        )
    )
    attrPrefix: str = SettingsField(
        "",
        title="Custom Attributes Prefix",
        placeholder="prefix1;prefix2",
        description=(
            "Attributes starting with these prefixes will be included in the "
            "Alembic export. Attributes should be separated by semi-colon `;`"
        )
    )
    userAttr: str = SettingsField(
        "",
        title="User Attr",
        placeholder="attr1;attr2",
        description=(
            "Attributes matching by name will be included in the Alembic "
            "export. Attributes should be separated by semi-colon `;`"
        )
    )
    userAttrPrefix: str = SettingsField(
        "",
        title="User Attr Prefix",
        placeholder="prefix1;prefix2",
        description=(
            "Attributes starting with these prefixes will be included in the "
            "Alembic export. Attributes should be separated by semi-colon `;`"
        )
    )
    melPerFrameCallback: str = SettingsField(
        "",
        title="Mel Per Frame Callback",
        description=(
            "When each frame (and the static frame) is evaluated the string "
            "specified is evaluated as a Mel command."
        )
    )
    melPostJobCallback: str = SettingsField(
        "",
        title="Mel Post Job Callback",
        description=(
            "When the translation has finished the string specified is "
            "evaluated as a Mel command."
        )
    )
    pythonPerFrameCallback: str = SettingsField(
        "",
        title="Python Per Frame Callback",
        description=(
            "When each frame (and the static frame) is evaluated the string "
            "specified is evaluated as a python command."
        )
    )
    pythonPostJobCallback: str = SettingsField(
        "",
        title="Python Post Job Callback",
        description=(
            "When the translation has finished the string specified is "
            "evaluated as a python command."
        )
    )
    overrides: list[str] = SettingsField(
        default_factory=list,
        enum_resolver=extract_alembic_overrides_enum,
        title="Exposed Overrides",
        description=(
            "Expose the attribute in this list to the user when publishing."
        )
    )


class ExtractMayaUsdCustomAttrNameMappingModel(BaseSettingsModel):
    _layout = "compact"
    name: str = SettingsField("", title="Maya name")
    usd_name: str = SettingsField("", title="USD name")


def maya_usd_default_mesh_scheme_enum():
    return [
        {"label": "Catmull Clark", "value": "catmullClark"},
        {"label": "Loop", "value": "loop"},
        {"label": "Bilinear", "value": "bilinear"},
        {"label": "None", "value": "none"},
    ]


def maya_usd_export_skin_enum():
    return [
        {"label": "None", "value": "none"},
        {"label": "Auto", "value": "auto"},
        {"label": "Explicit", "value": "explicit"},
    ]


def maya_usd_unit_enum():
    return [
        {"label": "Maya Preferences", "value": "mayaPrefs"},
        {"label": "None", "value": "none"},
        {"label": "Millimeters", "value": "mm"},
        {"label": "Centimeters", "value": "cm"},
        {"label": "Meters", "value": "m"},
        {"label": "Inches", "value": "in"},
        {"label": "Feet", "value": "ft"},
    ]


def maya_usd_up_axis_enum():
    """Get Up Axis enumerator."""
    return [
        {"value": "mayaPrefs", "label": "Maya Preferences"},
        {"value": "none", "label": "None"},
        {"value": "y", "label": "y"},
        {"value": "z", "label": "z"},
    ]


class ExtractMayaUsdGeneralModel(BasicExtractorModel):
    overrides: list[str] = SettingsField(
        default_factory=list,
        enum_resolver=extract_maya_usd_overrides_enum,
        title="Exposed Overrides",
        description=(
            "Expose the attribute in this list to the user when publishing."
        ),
    )
    # Maya USD export options exposed to settings so defaults can be set
    stripNamespaces: bool = SettingsField(
        title="Strip Namespaces",
        default=True,
        description="Strip namespaces from Maya node names when writing USD.",
        section="Export defaults",
    )
    worldspace: bool = SettingsField(
        title="World-Space",
        default=True,
        description=(
            "Export root prims using their full world-space transforms "
            "instead of local transforms."
        ),
    )
    exportComponentTags: bool = SettingsField(
        title="Export Component Tags",
        default=False,
        description=(
            "When enabled, export geometry component tags as UsdGeomSubset "
            "data."
        ),
    )
    exportVisibility: bool = SettingsField(
        title="Export Visibility",
        default=True,
        description=(
            "Export visibility state and animation from Maya visibility"
            " attributes."
        ),
    )
    mergeTransformAndShape: bool = SettingsField(
        title="Merge Transform and Shape",
        default=True,
        description=(
            "Combine Maya transform and shape into a single USD prim that has "
            "transform and geometry. Results in smaller and faster scenes; "
            "gprims are unpacked back into transform+shape when imported into "
            "Maya."
        ),
    )
    defaultMeshScheme: str = SettingsField(
        enum_resolver=maya_usd_default_mesh_scheme_enum,
        default="catmullClark",
        title="Default Subdivision Method",
        description=(
            "Default subdivision method for meshes. Options: catmullClark, "
            "loop, bilinear, none. Per-mesh scheme can be authored with a "
            "USD_ATTR_subdivisionScheme attribute."
        ),
    )
    exportBlendShapes: bool = SettingsField(
        title="Export BlendShapes",
        default=True,
        description="Enable or disable export of blend shape (morph) data.",
    )
    exportSkin: str = SettingsField(
        enum_resolver=maya_usd_export_skin_enum,
        default="none",
        title="Export Skin",
        description=(
            "How to export skin cluster data:\n"
            "- **none** do not export\n"
            "- **auto** export if present\n"
            "- **explicit** - export only explicitly tagged skin clusters."
        ),
    )
    exportSkels: str = SettingsField(
        enum_resolver=maya_usd_export_skin_enum,
        default="none",
        title="Export Skeletons",
        description=(
            "How to export skeletons:\n"
            "- **none** do not export\n"
            "- **auto** export all skeletons (may create SkelRoots)\n"
            "- **explicit** only those under SkelRoots."
        ),
    )
    exportCollectionBasedBindings: bool = SettingsField(
        title="Export Collection Based Bindings",
        default=False,
        description=(
            "When enabled, export material bindings as collection-based"
            " assignments. This authors materialCollections (`-mcs`) and binds"
            " materials to collections instead of per-gprim direct bindings."
        ),
    )
    exportColorSets: bool = SettingsField(
        title="Export Color Sets",
        default=True,
        description="Enable or disable exporting of color sets.",
    )
    exportDisplayColor: bool = SettingsField(
        title="Export Display Color",
        default=False,
        description=(
            "Enable or disable exporting of display color information."
        ),
    )
    exportMaterials: bool = SettingsField(
        title="Export Materials",
        default=True,
        description="Enable or disable export of materials.",
    )
    exportAssignedMaterials: bool = SettingsField(
        title="Export Assigned Materials",
        default=False,
        description="Only export materials that are assigned to meshes.",
    )
    exportInstances: bool = SettingsField(
        title="Export Instances",
        default=True,
        description="Enable or disable export of instanced geometry.",
    )
    exportUVs: bool = SettingsField(
        title="Export UVs",
        default=True,
        description="Enable or disable export of UV sets.",
    )
    upAxis: str = SettingsField(
        enum_resolver=maya_usd_up_axis_enum,
        title="Up Axis",
        default="mayaPrefs",
        description=(
            "Control the up-axis authored in USD:\n"
            "- **mayaPrefs** follows Maya preferences\n"
            "- **none** authors no up-axis\n"
            "- or explicitly choose **y** or **z** to author that axis and "
            "convert data if needed."
        ),
    )
    unit: str = SettingsField(
        enum_resolver=maya_usd_unit_enum,
        title="Export Unit",
        default="mayaPrefs",
        description=(
            "Control units authored in USD:\n"
            "- **mayaPrefs** follows Maya preferences\n"
            "- **none** authors no units\n"
            "- or choose explicit units (mm, cm, m, in, ft) to author and"
            " convert data accordingly."
        ),
    )

    """
    Custom attributes overrides allow user defined attributes to be exported
    using custom naming overrides, e.g. by prefixing them all with a default
    namespace or specifying explict Maya name to USD name mapping.

    You can also customize it with the mapping JSON which expects a key
    for each Maya attribute name to customize output values for, using the
    [custom attribute `USD_UserExportedAttributesJson` syntax](https://github.com/Autodesk/maya-usd/blob/dev/lib/mayaUsd/commands/Readme.md#specifying-arbitrary-attributes-for-export).

    Any existing `USD_UserExportedAttributesJson` attribute on nodes in the
    scene will still be the strongest opinion - hence these mappings only
    apply defaults if not explicitly specified in the scene.
    """  # noqa
    custom_attr_namespace: str = SettingsField(
        title="Custom Attribute Default Namespace",
        default="userProperties:",
        section="Custom Attributes",
        description=(
            "Default namespace prefix used when exporting custom Maya"
            " attributes to USD when no explicit usdAttrName is provided."
        ),
    )
    custom_attr_name_mapping: list[
        ExtractMayaUsdCustomAttrNameMappingModel
    ] = SettingsField(
        title="Custom Attribute Name Mapping",
        default_factory=list,
        description=(
            "Direct mappings from Maya attribute names to USD attribute"
            " names. Specify as a list of mappings."
        ),
    )
    custom_attr_mapping: str = SettingsField(
        title="Advanced Custom Attribute Mapping",
        default="{}",
        description=(
            "Advanced JSON mapping for Maya->USD attribute conversions."
            " Matches the USD_UserExportedAttributesJson structure used by"
            " mayaUSDExport."
        ),
        widget="textarea",
        syntax="json",
    )

    @validator("custom_attr_mapping")
    def validate_json(cls, value):
        if not value.strip():
            return "{}"
        try:
            converted_value = json.loads(value)
            success = isinstance(converted_value, dict)
        except json.JSONDecodeError:
            success = False

        if not success:
            raise BadRequestException(
                "The attributes can't be parsed as json object"
            )
        return value


class ExtractMayaUsdAnimModel(BasicExtractorModel):
    """Animation specific Maya USD export options.

    Disable the geometry data that does not change over time, like UVs,
    color sets and materials, to reduce the size of the animation output.

    Only the options listed here are specific to the animation export.
    All other export options (e.g. Strip Namespaces, World-Space or Merge
    Transform and Shape) use the values from the **Extract Maya USD**
    settings.
    """
    overrides: list[str] = SettingsField(
        enum_resolver=extract_maya_usd_overrides_enum,
        title="Exposed Overrides",
        description=(
            "Expose the attribute in this list to the user when publishing."
            " Options not defined in these settings default to the values"
            " from the Extract Maya USD settings."
        ),
    )
    exportUVs: bool = SettingsField(
        title="Export UVs",
        default=True,
        description="Enable or disable export of UV sets.",
    )
    exportColorSets: bool = SettingsField(
        title="Export Color Sets",
        default=True,
        description="Enable or disable exporting of color sets.",
    )
    exportMaterials: bool = SettingsField(
        title="Export Materials",
        default=True,
        description="Enable or disable export of materials.",
    )
    exportAssignedMaterials: bool = SettingsField(
        title="Export Assigned Materials",
        default=False,
        description="Only export materials that are assigned to meshes.",
    )


class ExtractMayaSceneRawModel(BasicExtractorModel):
    """Add loaded instances to those published families:"""
    add_for_families: list[str] = SettingsField(
        default_factory=list, title="Families"
    )


class ExtractCameraAlembicModel(BaseSettingsModel):
    enabled: bool = SettingsField(False, title="ExtractCameraAlembic")
    optional: bool = SettingsField(False, title="Optional")
    active: bool = SettingsField(False, title="Active")
    bake_attributes: str = SettingsField(
        "[]", title="Bake Attributes", widget="textarea",
        description="List of attributes that will be included in the alembic "
                    "camera export. Needs to be written as a JSON list.",
    )

    @validator("bake_attributes")
    def validate_json_list(cls, value):
        if not value.strip():
            return "[]"
        try:
            converted_value = json.loads(value)
            success = isinstance(converted_value, list)
        except json.JSONDecodeError:
            success = False

        if not success:
            raise BadRequestException(
                "The text can't be parsed as json object"
            )
        return value


class ExtractGLBModel(BasicExtractorModel):
    ogsfx_path: str = SettingsField("", title="GLSL Shader Directory")


class ExtractLookArgsModel(BaseSettingsModel):
    argument: str = SettingsField(title="Argument")
    parameters: list[str] = SettingsField(
        default_factory=list, title="Parameters"
    )


class ExtractLookModel(BasicExtractorModel):
    maketx_arguments: list[ExtractLookArgsModel] = SettingsField(
        default_factory=list,
        title="Extra arguments for maketx command line"
    )


class ExtractGPUCacheModel(BasicExtractorModel):
    families: list[str] = SettingsField(default_factory=list, title="Families")
    step: float = SettingsField(1.0, ge=1.0, title="Step")
    stepSave: int = SettingsField(1, ge=1, title="Step Save")
    optimize: bool = SettingsField(False, title="Optimize Hierarchy")
    optimizationThreshold: int = SettingsField(
        1, ge=1, title="Optimization Threshold"
    )
    optimizeAnimationsForMotionBlur: bool = SettingsField(
        False,
        title="Optimize Animations For Motion Blur"
    )
    writeMaterials: bool = SettingsField(False, title="Write Materials")
    useBaseTessellation: bool = SettingsField(
        False,
        title="User Based Tessellation"
    )


class PublishersModel(BaseSettingsModel):
    CollectMayaRender: CollectMayaRenderModel = SettingsField(
        default_factory=CollectMayaRenderModel,
        title="Collect Render Layers",
        section="Collectors"
    )
    CollectFbxAnimation: CollectFbxAnimationModel = SettingsField(
        default_factory=CollectFbxAnimationModel,
        title="Collect FBX Animation",
    )
    CollectFbxCamera: CollectFbxCameraModel = SettingsField(
        default_factory=CollectFbxCameraModel,
        title="Collect Camera for FBX export",
    )
    CollectFbxMatchmove: CollectFbxMatchmoveModel = SettingsField(
        default_factory=CollectFbxMatchmoveModel,
        title="Collect Matchmove for FBX export",
    )
    CollectFbxModel: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Collect Model for FBX export",
    )
    CollectGLTF: CollectGLTFModel = SettingsField(
        default_factory=CollectGLTFModel,
        title="Collect Assets for GLB/GLTF export"
    )
    CollectMayaUsdFilterProperties: CollectMayaUsdFilterPropertiesModel = (
        SettingsField(
            default_factory=CollectMayaUsdFilterPropertiesModel,
            title="Maya USD Export Chaser: Filter Properties"
        )
    )
    ValidateInstanceInContext: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Instance In Context",
        section="Validators"
    )
    ValidateFrameRange: ValidateFrameRangeModel = SettingsField(
        default_factory=ValidateFrameRangeModel,
        title="Validate Frame Range"
    )
    ValidateShaderName: ValidateShaderNameModel = SettingsField(
        default_factory=ValidateShaderNameModel,
        title="Validate Shader Name"
    )
    ValidateShadingEngine: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Look Shading Engine Naming"
    )
    ValidateMayaColorSpace: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Colorspace"
    )
    ValidateAttributes: ValidateAttributesModel = SettingsField(
        default_factory=ValidateAttributesModel,
        title="Validate Attributes"
    )
    ValidateLoadedPlugin: ValidateLoadedPluginModel = SettingsField(
        default_factory=ValidateLoadedPluginModel,
        title="Validate Loaded Plugin"
    )
    ValidateMayaUnits: ValidateMayaUnitsModel = SettingsField(
        default_factory=ValidateMayaUnitsModel,
        title="Validate Maya Units"
    )
    ValidateUnrealStaticMeshName: ValidateUnrealStaticMeshNameModel = (
        SettingsField(
            default_factory=ValidateUnrealStaticMeshNameModel,
            title="Validate Unreal Static Mesh Name"
        )
    )
    ValidateCycleError: ValidateCycleErrorModel = SettingsField(
        default_factory=ValidateCycleErrorModel,
        title="Validate Cycle Error"
    )
    ValidatePluginPathAttributes: ValidatePluginPathAttributesModel = (
        SettingsField(
            default_factory=ValidatePluginPathAttributesModel,
            title="Plug-in Path Attributes"
        )
    )
    ValidateRenderSettings: ValidateRenderSettingsModel = SettingsField(
        default_factory=ValidateRenderSettingsModel,
        title="Validate Render Settings"
    )
    ValidateResolution: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Resolution Setting"
    )
    ValidateCurrentRenderLayerIsRenderable: BasicValidateModel = (
        SettingsField(
            default_factory=BasicValidateModel,
            title="Validate Current Render Layer Has Renderable Camera"
        )
    )
    ValidateGLSLMaterial: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate GLSL Material"
    )
    ValidateGLSLPlugin: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate GLSL Plugin"
    )
    ValidateOrnatrixRigContent: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Ornatrix Rig Content"
    )
    ValidateOrnatrixCacheContent: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Ornatrix Cache Content"
    )
    ValidateRenderImageRule: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Render Image Rule (Workspace)"
    )
    ValidateRenderNoDefaultCameras: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate No Default Cameras Renderable"
    )
    ValidateRenderSingleCamera: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Render Single Camera "
    )
    ValidateRenderLayerAOVs: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Render Passes/AOVs Are Registered"
    )
    ValidateStepSize: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Step Size"
    )
    ValidateVRayDistributedRendering: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="VRay Distributed Rendering"
    )
    ValidateVrayReferencedAOVs: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="VRay Referenced AOVs"
    )
    ValidateVRayTranslatorEnabled: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="VRay Translator Settings"
    )
    ValidateVrayProxy: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="VRay Proxy Settings"
    )
    ValidateVrayProxyMembers: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="VRay Proxy Members"
    )
    ValidateYetiRenderScriptCallbacks: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Yeti Render Script Callbacks"
    )
    ValidateYetiRigCacheState: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Yeti Rig Cache State"
    )
    ValidateYetiRigInputShapesInInstance: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Yeti Rig Input Shapes In Instance"
    )
    ValidateYetiRigSettings: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Yeti Rig Settings"
    )
    # Model - START
    ValidateModelContent: ValidateModelContentModel = SettingsField(
        default_factory=ValidateModelContentModel,
        title="Validate Model Content",
        section="Model"
    )
    ValidateTransformNamingSuffix: ValidateTransformNamingSuffixModel = (
        SettingsField(
            default_factory=ValidateTransformNamingSuffixModel,
            title="Validate Transform Naming Suffix",
        )
    )
    ValidateColorSets: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Color Sets",
    )
    ValidateMeshHasOverlappingUVs: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Mesh Has Overlapping UVs",
    )
    ValidateMeshArnoldAttributes: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Mesh Arnold Attributes",
    )
    ValidateMeshShaderConnections: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Mesh Shader Connections",
    )
    ValidateMeshSingleUVSet: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Mesh Single UV Set",
    )
    ValidateMeshHasUVs: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Mesh Has UVs",
    )
    ValidateMeshLaminaFaces: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Mesh Lamina Faces",
    )
    ValidateMeshNgons: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Mesh Ngons",
    )
    ValidateMeshNonManifold: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Mesh Non-Manifold",
    )
    ValidateMeshNoNegativeScale: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Mesh No Negative Scale",
    )
    ValidateMeshNonZeroEdgeLength: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Mesh Edge Length Non Zero",
    )
    ValidateMeshNormalsUnlocked: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Mesh Normals Unlocked",
    )
    ValidateMeshUVSetMap1: ValidateMeshUVSetMap1Model = SettingsField(
        default_factory=ValidateMeshUVSetMap1Model,
        title="Validate Mesh UV Set Map 1",
    )
    ValidateMeshVerticesHaveEdges: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Mesh Vertices Have Edges",
    )
    ValidateNoAnimation: ValidateNoAnimationModel = SettingsField(
        default_factory=ValidateNoAnimationModel,
        title="Validate No Animation",
    )
    ValidateNoNamespace: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate No Namespace",
    )
    ValidateNoNullTransforms: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate No Null Transforms",
    )
    ValidateNoUnknownNodes: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate No Unknown Nodes",
    )
    ValidateNodeNoGhosting: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Node No Ghosting",
    )
    ValidateSceneUnknownNodes: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Scene Unknown Nodes"
    )
    ValidateShapeDefaultNames: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Shape Default Names",
    )
    ValidateShapeRenderStats: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Shape Render Stats",
    )
    ValidateShapeZero: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Shape Zero",
    )
    ValidateTransformZero: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Transform Zero",
    )
    ValidateUniqueNames: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Unique Names",
    )
    ValidateNoVRayMesh: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate No V-Ray Proxies (VRayMesh)",
    )
    ValidateUnrealMeshTriangulated: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate if Mesh is Triangulated",
    )
    ValidateAlembicVisibleOnly: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Alembic Visible Node",
    )
    ValidateAlembicDefaultsPointcache: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Alembic Defaults Pointcache"
    )
    ValidateAlembicDefaultsAnimation: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Alembic Defaults Animation"
    )
    ExtractProxyAlembic: ExtractProxyAlembicModel = SettingsField(
        default_factory=ExtractProxyAlembicModel,
        title="Extract Proxy Alembic",
        section="Model Extractors",
    )
    ExtractObj: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract OBJ"
    )
    # Model - END

    # Rig - START
    ValidateRigContents: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Rig Contents",
        section="Rig",
    )
    ValidateRigOutSetHasMembers: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Rig Out Set Has Members",
    )
    ValidateRigJointsHidden: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Rig Joints Hidden",
    )
    ValidateRigControllers: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Rig Controllers",
    )
    ValidateAnimationContent: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Animation Content",
    )
    ValidateOutRelatedNodeIds: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Animation Out Set Related Node Ids",
    )
    ValidateAnimationProductBaseTypePublish: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Animation Product Type Publish",
    )
    ValidateRigControllersArnoldAttributes: BasicValidateModel = (
        SettingsField(
            default_factory=BasicValidateModel,
            title="Validate Rig Controllers (Arnold Attributes)",
        )
    )
    ValidateSingleAssembly: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Single Assembly",
    )
    ValidateAnimatedRigContent: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Animated Rig Content",
    )
    ValidateSkeletalMeshHierarchy: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Skeletal Mesh Top Node",
    )
    ValidateSkeletonRigContents: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Skeleton Rig Contents"
    )
    ValidateSkeletonRigControllers: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Skeleton Rig Controllers"
    )
    ValidateSkinclusterDeformerSet: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Skincluster Deformer Relationships",
    )
    ValidateSkeletonRigOutputIds: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Skeleton Rig Output Ids"
    )
    ValidateSkeletonTopGroupHierarchy: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Skeleton Top Group Hierarchy",
    )
    ValidateRigOutSetNodeIds: ValidateRigOutSetNodeIdsModel = SettingsField(
        default_factory=ValidateRigOutSetNodeIdsModel,
        title="Validate Rig Out Set Node Ids",
    )
    ValidateSkeletonRigOutSetNodeIds: ValidateRigOutSetNodeIdsModel = (
        SettingsField(
            default_factory=ValidateRigOutSetNodeIdsModel,
            title="Validate Skeleton Rig Out Set Node Ids",
        )
    )
    # Rig - END
    ValidateCameraAttributes: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Camera Attributes"
    )
    ValidateAssRelativePaths: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Ass Relative Paths"
    )
    ValidateNoDefaultCameras: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate No Default Cameras"
    )
    ValidateUnrealUpAxis: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Validate Unreal Up-Axis Check"
    )
    ValidateCameraContents: ValidateCameraContentsModel = SettingsField(
        default_factory=ValidateCameraContentsModel,
        title="Validate Camera Content"
    )
    ExtractPlayblast: ExtractPlayblastSetting = SettingsField(
        default_factory=ExtractPlayblastSetting,
        title="Extract Playblast Settings",
        section="Extractors"
    )
    ExtractActiveViewThumbnail: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Active View Thumbnail",
        section="Extractors"
    )
    ExtractArnoldSceneSource: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Arnold Scene Source"
    )
    ExtractCameraMayaScene: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Camera Maya Scene"
    )
    ExtractFBXAnimation: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Animation FBX"
    )
    ExtractFBX: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract FBX"
    )
    ExtractMayaSceneRaw: ExtractMayaSceneRawModel = SettingsField(
        default_factory=ExtractMayaSceneRawModel,
        title="Maya Scene(Raw)"
    )
    ExtractCameraAlembic: ExtractCameraAlembicModel = SettingsField(
        default_factory=ExtractCameraAlembicModel,
        title="Extract Camera Alembic"
    )
    ExtractGLB: ExtractGLBModel = SettingsField(
        default_factory=ExtractGLBModel,
        title="Extract GLB"
    )
    ExtractLook: ExtractLookModel = SettingsField(
        default_factory=ExtractLookModel,
        title="Extract Look"
    )
    ExtractGPUCache: ExtractGPUCacheModel = SettingsField(
        default_factory=ExtractGPUCacheModel,
        title="Extract GPU Cache",
    )
    ExtractLayout: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Layout"
    )
    ExtractMayaUsdLayer: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Maya USD Layer"
    )
    ExtractModel: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Model (Maya Scene)"
    )
    ExtractAlembic: ExtractAlembicModel = SettingsField(
        default_factory=ExtractAlembicModel,
        title="Extract Alembic"
    )
    ExtractAnimation: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Animation (Alembic)",
        description="Alembic extractor for loaded rigs"
    )
    ExtractMayaUsd: ExtractMayaUsdGeneralModel = SettingsField(
        default_factory=ExtractMayaUsdGeneralModel,
        title="Extract Maya USD"
    )
    ExtractMayaUsdModel: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Maya USD with Model"
    )
    ExtractMayaUsdPointcache: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Maya USD with Pointcache"
    )
    ExtractMayaUsdAnim: ExtractMayaUsdAnimModel = SettingsField(
        default_factory=ExtractMayaUsdAnimModel,
        title="Extract Maya USD with Animation",
        description=(
            "Export options not defined here are taken from the"
            " Extract Maya USD settings."
        ),
    )
    ExtractMultiverseLook: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Multiverse Look"
    )
    ExtractMultiverseUsdComposition: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Multiverse USD Composition"
    )
    ExtractMultiverseUsdOverride: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Multiverse USD Override"
    )
    ExtractMultiverseUsd: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Multiverse USD"
    )
    ExtractOxCache: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Ornatrix Cache"
    )
    ExtractOxRig: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Ornatrix Rig"
    )
    ExtractRedshiftProxy: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Redshift Proxy"
    )
    ExtractRenderSetup: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Render Setup"
    )
    ExtractRig: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Rig"
    )
    ExtractSkeletonMesh: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Extract Skeleton Mesh"
    )
    ExtractThumbnail: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Thumbnail"
    )
    ExtractUnrealSkeletalMeshAbc: BasicValidateModel = SettingsField(
        default_factory=BasicValidateModel,
        title="Extract Unreal Skeletal Mesh - Alembic"
    )
    ExtractUnrealSkeletalMeshFbx: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Unreal Skeletal Mesh - FBX"
    )
    ExtractUnrealStaticMesh: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Unreal Static Mesh"
    )
    ExtractUnrealYetiCache: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Unreal Yeti Cache"
    )
    ExtractVRayProxy: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract VRay Proxy"
    )
    ExtractVrayscene: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract VRay Scene"
    )
    ExtractWorkfileXgen: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Workfile Xgen"
    )
    ExtractXgen: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Xgen"
    )
    ExtractYetiCache: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Yeti Cache"
    )
    ExtractYetiRig: BasicExtractorModel = SettingsField(
        default_factory=BasicExtractorModel,
        title="Extract Yeti Rig"
    )


DEFAULT_SUFFIX_NAMING = {
    "mesh": ["_GEO", "_GES", "_GEP", "_OSD"],
    "nurbsCurve": ["_CRV"],
    "nurbsSurface": ["_NRB"],
    "locator": ["_LOC"],
    "group": ["_GRP"]
}

DEFAULT_PUBLISH_SETTINGS = {
    "CollectMayaRender": {
        "sync_workfile_version": False
    },
    "CollectFbxAnimation": {
        "enabled": False,
        "optional": True,
        "active": True,
        "input_connections": True,
        "up_axis": "y"
    },
    "CollectFbxCamera": {
        "enabled": False,
        "optional": False,
        "active": True,
        "input_connections": True,
        "up_axis": "y"
    },
    "CollectFbxMatchmove": {
        "enabled": False,
        "optional": False,
        "active": True,
        "input_connections": True,
        "up_axis": "y"
    },
    "CollectFbxModel": {
        "enabled": False,
        "optional": False,
        "active": True
    },
    "CollectGLTF": {
        "enabled": False
    },
    "CollectMayaUsdFilterProperties": {
        "enabled": False,
        "default_filter": ""
    },
    "ValidateInstanceInContext": {
        "enabled": True,
        "optional": True,
        "active": True
    },
    "ValidateFrameRange": {
        "enabled": True,
        "optional": True,
        "active": True,
        "exclude_product_base_types": [
            "model",
            "rig",
            "staticMesh"
        ]
    },
    "ValidateShaderName": {
        "enabled": False,
        "optional": True,
        "active": True,
        "regex": "(?P<asset>.*)_(.*)_SHD"
    },
    "ValidateShadingEngine": {
        "enabled": True,
        "optional": True,
        "active": True
    },
    "ValidateMayaColorSpace": {
        "enabled": True,
        "optional": True,
        "active": True
    },
    "ValidateAttributes": {
        "enabled": False,
        "attributes": "{}"
    },
    "ValidateLoadedPlugin": {
        "enabled": False,
        "optional": True,
        "whitelist_native_plugins": False,
        "authorized_plugins": []
    },
    "ValidateMayaUnits": {
        "enabled": True,
        "optional": False,
        "validate_linear_units": True,
        "validate_angular_units": True,
        "validate_fps": True
    },
    "ValidateUnrealStaticMeshName": {
        "enabled": True,
        "optional": True,
        "validate_mesh": False,
        "validate_collision": True
    },
    "ValidateCycleError": {
        "enabled": True,
        "optional": False,
        "families": [
            "rig"
        ]
    },
    "ValidatePluginPathAttributes": {
        "enabled": False,
        "optional": False,
        "active": True,
        "attribute": [
            {"name": "AlembicNode", "value": "abc_File"},
            {"name": "VRayProxy", "value": "fileName"},
            {"name": "RenderManArchive", "value": "filename"},
            {"name": "pgYetiMaya", "value": "cacheFileName"},
            {"name": "aiStandIn", "value": "dso"},
            {"name": "RedshiftSprite", "value": "tex0"},
            {"name": "RedshiftBokeh", "value": "dofBokehImage"},
            {"name": "RedshiftCameraMap", "value": "tex0"},
            {"name": "RedshiftEnvironment", "value": "tex2"},
            {"name": "RedshiftDomeLight", "value": "tex1"},
            {"name": "RedshiftIESLight", "value": "profile"},
            {"name": "RedshiftLightGobo", "value": "tex0"},
            {"name": "RedshiftNormalMap", "value": "tex0"},
            {"name": "RedshiftProxyMesh", "value": "fileName"},
            {"name": "RedshiftVolumeShape", "value": "fileName"},
            {"name": "VRayTexGLSL", "value": "fileName"},
            {"name": "VRayMtlGLSL", "value": "fileName"},
            {"name": "VRayVRmatMtl", "value": "fileName"},
            {"name": "VRayPtex", "value": "ptexFile"},
            {"name": "VRayLightIESShape", "value": "iesFile"},
            {"name": "VRayMesh", "value": "materialAssignmentsFile"},
            {"name": "VRayMtlOSL", "value": "fileName"},
            {"name": "VRayTexOSL", "value": "fileName"},
            {"name": "VRayTexOCIO", "value": "ocioConfigFile"},
            {"name": "VRaySettingsNode", "value": "pmap_autoSaveFile2"},
            {"name": "VRayScannedMtl", "value": "file"},
            {"name": "VRayScene", "value": "parameterOverrideFilePath"},
            {"name": "VRayMtlMDL", "value": "filename"},
            {"name": "VRaySimbiont", "value": "file"},
            {"name": "dlOpenVDBShape", "value": "filename"},
            {"name": "pgYetiMayaShape", "value": "liveABCFilename"},
            {"name": "gpuCache", "value": "cacheFileName"},
        ]
    },
    "ValidateRenderSettings": {
        "enabled": True,
        "active": True,
        "optional": False,
        "arnold_render_attributes": [],
        "vray_render_attributes": [],
        "redshift_render_attributes": [],
        "renderman_render_attributes": []
    },
    "ValidateResolution": {
        "enabled": True,
        "optional": True,
        "active": True
    },
    "ValidateCurrentRenderLayerIsRenderable": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateGLSLMaterial": {
        "enabled": False,
        "optional": False,
        "active": True
    },
    "ValidateGLSLPlugin": {
        "enabled": False,
        "optional": False,
        "active": True
    },
    "ValidateOrnatrixRigContent": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateOrnatrixCacheContent": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateRenderImageRule": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateRenderNoDefaultCameras": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateRenderSingleCamera": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateRenderLayerAOVs": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateStepSize": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateVRayDistributedRendering": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateVrayReferencedAOVs": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateVRayTranslatorEnabled": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateVrayProxy": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateVrayProxyMembers": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateYetiRenderScriptCallbacks": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateYetiRigCacheState": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateYetiRigInputShapesInInstance": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateYetiRigSettings": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateModelContent": {
        "enabled": True,
        "optional": False,
        "validate_top_group": True
    },
    "ValidateTransformNamingSuffix": {
        "enabled": True,
        "optional": True,
        "SUFFIX_NAMING_TABLE": json.dumps(DEFAULT_SUFFIX_NAMING, indent=4),
        "ALLOW_IF_NOT_IN_SUFFIX_TABLE": True
    },
    "ValidateColorSets": {
        "enabled": True,
        "optional": True,
        "active": True
    },
    "ValidateMeshHasOverlappingUVs": {
        "enabled": False,
        "optional": True,
        "active": True
    },
    "ValidateMeshArnoldAttributes": {
        "enabled": False,
        "optional": True,
        "active": True
    },
    "ValidateMeshShaderConnections": {
        "enabled": True,
        "optional": True,
        "active": True
    },
    "ValidateMeshSingleUVSet": {
        "enabled": False,
        "optional": True,
        "active": True
    },
    "ValidateMeshHasUVs": {
        "enabled": True,
        "optional": True,
        "active": True
    },
    "ValidateMeshLaminaFaces": {
        "enabled": False,
        "optional": True,
        "active": True
    },
    "ValidateMeshNgons": {
        "enabled": False,
        "optional": True,
        "active": True
    },
    "ValidateMeshNonManifold": {
        "enabled": False,
        "optional": True,
        "active": True
    },
    "ValidateMeshNoNegativeScale": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateMeshNonZeroEdgeLength": {
        "enabled": True,
        "optional": True,
        "active": True
    },
    "ValidateMeshNormalsUnlocked": {
        "enabled": False,
        "optional": True,
        "active": True
    },
    "ValidateMeshUVSetMap1": {
        "enabled": False,
        "optional": True,
        "active": True
    },
    "ValidateMeshVerticesHaveEdges": {
        "enabled": True,
        "optional": True,
        "active": True
    },
    "ValidateNoAnimation": {
        "enabled": False,
        "optional": True,
        "active": True
    },
    "ValidateNoNamespace": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateNoNullTransforms": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateNoUnknownNodes": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateNodeNoGhosting": {
        "enabled": False,
        "optional": False,
        "active": True
    },
    "ValidateShapeDefaultNames": {
        "enabled": False,
        "optional": True,
        "active": True
    },
    "ValidateShapeRenderStats": {
        "enabled": False,
        "optional": True,
        "active": True
    },
    "ValidateShapeZero": {
        "enabled": False,
        "optional": True,
        "active": True
    },
    "ValidateTransformZero": {
        "enabled": False,
        "optional": True,
        "active": True
    },
    "ValidateUniqueNames": {
        "enabled": False,
        "optional": True,
        "active": True
    },
    "ValidateNoVRayMesh": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateUnrealMeshTriangulated": {
        "enabled": False,
        "optional": True,
        "active": True
    },
    "ValidateAlembicVisibleOnly": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ExtractProxyAlembic": {
        "enabled": False,
        "optional": False,
        "active": True,
        "families": [
            "proxyAbc"
        ]
    },
    "ExtractObj": {
        "enabled": False,
        "optional": True,
        "active": True
    },
    "ValidateRigContents": {
        "enabled": False,
        "optional": True,
        "active": True
    },
    "ValidateRigOutSetHasMembers": {
        "enabled": True,
        "optional": True,
        "active": True
    },
    "ValidateRigJointsHidden": {
        "enabled": False,
        "optional": True,
        "active": True
    },
    "ValidateRigControllers": {
        "enabled": False,
        "optional": True,
        "active": True
    },
    "ValidateAnimationContent": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateOutRelatedNodeIds": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateAnimationProductBaseTypePublish": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateRigControllersArnoldAttributes": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateSceneUnknownNodes": {
        "enabled": True,
        "optional": True,
        "active": True
    },
    "ValidateSingleAssembly": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateAnimatedRigContent": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateSkeletalMeshHierarchy": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateSkeletonRigContents": {
        "enabled": True,
        "optional": True,
        "active": True
    },
    "ValidateSkeletonRigControllers": {
        "enabled": False,
        "optional": True,
        "active": True
    },
    "ValidateSkinclusterDeformerSet": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateRigOutSetNodeIds": {
        "enabled": True,
        "optional": False,
        "allow_history_only": False
    },
    "ValidateSkeletonRigOutSetNodeIds": {
        "enabled": False,
        "optional": False,
        "allow_history_only": False
    },
    "ValidateSkeletonRigOutputIds": {
        "enabled": False,
        "optional": True,
        "active": True
    },
    "ValidateSkeletonTopGroupHierarchy": {
        "enabled": True,
        "optional": True,
        "active": True
    },
    "ValidateCameraAttributes": {
        "enabled": False,
        "optional": True,
        "active": True
    },
    "ValidateAssRelativePaths": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateNoDefaultCameras": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ValidateUnrealUpAxis": {
        "enabled": False,
        "optional": True,
        "active": True
    },
    "ValidateCameraContents": {
        "enabled": True,
        "optional": False,
        "validate_shapes": True
    },
    "ValidateAlembicDefaultsPointcache": {
        "enabled": True,
        "optional": True,
        "active": True
    },
    "ValidateAlembicDefaultsAnimation": {
        "enabled": True,
        "optional": True,
        "active": True
    },
    "ExtractPlayblast": DEFAULT_PLAYBLAST_SETTING,
    "ExtractActiveViewThumbnail": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ExtractArnoldSceneSource": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ExtractCameraMayaScene": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ExtractFBXAnimation": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ExtractFBX": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ExtractMayaSceneRaw": {
        "enabled": True,
        "optional": False,
        "active": True,
        "add_for_families": [
            "layout"
        ]
    },
    "ExtractCameraAlembic": {
        "enabled": True,
        "optional": True,
        "active": True,
        "bake_attributes": "[]"
    },
    "ExtractGLB": {
        "enabled": False,
        "optional": False,
        "active": True,
        "ogsfx_path": "/maya2glTF/PBR/shaders/glTF_PBR.ogsfx"
    },
    "ExtractLook": {
        "enabled": True,
        "optional": False,
        "active": True,
        "maketx_arguments": []
    },
    "ExtractGPUCache": {
        "enabled": False,
        "optional": False,
        "active": True,
        "families": [
            "model",
            "animation",
            "pointcache"
        ],
        "step": 1.0,
        "stepSave": 1,
        "optimize": True,
        "optimizationThreshold": 40000,
        "optimizeAnimationsForMotionBlur": True,
        "writeMaterials": True,
        "useBaseTessellation": True
    },
    "ExtractLayout": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ExtractMayaUsdLayer": {
        "enabled": True,
        "optional": False,
        "active": True
    },
    "ExtractModel": {
        "enabled": True,
        "optional": True,
        "active": True
    },
    "ExtractAlembic": {
        "enabled": True,
        "optional": False,
        "active": True,
        "families": [
            "pointcache",
            "model",
            "vrayproxy.alembic"
        ],
        "attr": "",
        "attrPrefix": "",
        "bake_attributes": [],
        "bake_attribute_prefixes": [],
        "dataFormat": "ogawa",
        "eulerFilter": False,
        "melPerFrameCallback": "",
        "melPostJobCallback": "",
        "overrides": [
            "attr",
            "attrPrefix",
            "renderableOnly",
            "visibleOnly",
            "worldSpace",
            "writeColorSets",
            "writeFaceSets",
            "writeNormals"
        ],
        "preRoll": False,
        "preRollStartFrame": 0,
        "pythonPerFrameCallback": "",
        "pythonPostJobCallback": "",
        "renderableOnly": False,
        "stripNamespaces": True,
        "uvsOnly": False,
        "uvWrite": True,
        "userAttr": "",
        "userAttrPrefix": "",
        "verbose": False,
        "visibleOnly": False,
        "wholeFrameGeo": False,
        "worldSpace": True,
        "writeColorSets": False,
        "writeCreases": False,
        "writeFaceSets": False,
        "writeFaceSetsForceFaceAssignment": False,
        "writeNormals": True,
        "writeUVSets": False,
        "writeVisibility": False
    },
    "ExtractAnimation": {
        "enabled": True,
        "optional": False,
        "active": True,
    },
    "ExtractMayaUsd": {
        "enabled": True,
        "optional": False,
        "active": True,
        "overrides": [
            "stripNamespaces",
            "worldspace",
            "exportComponentTags",
            "exportVisibility",
            "mergeTransformAndShape",
            "defaultMeshScheme"
        ],
        "stripNamespaces": True,
        "worldspace": True,
        "exportComponentTags": False,
        "exportVisibility": True,
        "mergeTransformAndShape": True,
        "defaultMeshScheme": "catmullClark",
        "exportBlendShapes": True,
        "exportSkin": "none",
        "exportSkels": "none",
        "exportCollectionBasedBindings": False,
        "exportColorSets": True,
        "exportDisplayColor": False,
        "exportMaterials": True,
        "exportAssignedMaterials": False,
        "exportInstances": True,
        "exportUVs": True,
        "upAxis": "mayaPrefs",
        "unit": "mayaPrefs",
        "custom_attr_namespace": "userProperties:",
        "custom_attr_name_mapping": [],
        "custom_attr_mapping": "{}",
    },
    "ExtractMayaUsdModel": {
        "enabled": True,
        "optional": True,
        "active": False,
    },
    "ExtractMayaUsdPointcache": {
        "enabled": True,
        "optional": True,
        "active": False,
    },
    "ExtractMayaUsdAnim": {
        "enabled": True,
        "optional": True,
        "active": False,
        "overrides": [
            "stripNamespaces",
            "worldspace",
            "exportComponentTags",
            "exportVisibility",
            "mergeTransformAndShape",
            "defaultMeshScheme"
        ],
        "exportUVs": True,
        "exportColorSets": True,
        "exportMaterials": True,
        "exportAssignedMaterials": False,
    },
    "ExtractMultiverseLook": {
        "enabled": False,
        "optional": False,
        "active": True,
    },
    "ExtractMultiverseUsdComposition": {
        "enabled": False,
        "optional": False,
        "active": True,
    },
    "ExtractMultiverseUsdOverride": {
        "enabled": False,
        "optional": False,
        "active": True,
    },
    "ExtractMultiverseUsd": {
        "enabled": False,
        "optional": False,
        "active": True,
    },
    "ExtractOxCache": {
        "enabled": True,
        "optional": False,
        "active": True,
    },
    "ExtractOxRig": {
        "enabled": True,
        "optional": False,
        "active": True,
    },
    "ExtractRedshiftProxy": {
        "enabled": True,
        "optional": False,
        "active": True,
    },
    "ExtractRenderSetup": {
        "enabled": True,
        "optional": False,
        "active": True,
    },
    "ExtractRig": {
        "enabled": True,
        "optional": False,
        "active": True,
    },
    "ExtractSkeletonMesh": {
        "enabled": True,
        "optional": True,
        "active": True,
    },
    "ExtractThumbnail": {
        "enabled": True,
        "optional": False,
        "active": True,
    },
    "ExtractUnrealSkeletalMeshAbc": {
        "enabled": True,
        "optional": True,
        "active": True,
    },
    "ExtractUnrealSkeletalMeshFbx": {
        "enabled": True,
        "optional": True,
        "active": True,
    },
    "ExtractUnrealStaticMesh": {
        "enabled": True,
        "optional": False,
        "active": True,
    },
    "ExtractUnrealYetiCache": {
        "enabled": True,
        "optional": False,
        "active": True,
    },
    "ExtractVRayProxy": {
        "enabled": True,
        "optional": False,
        "active": True,
    },
    "ExtractVrayscene": {
        "enabled": True,
        "optional": False,
        "active": True,
    },
    "ExtractWorkfileXgen": {
        "enabled": True,
        "optional": False,
        "active": True,
    },
    "ExtractXgen": {
        "enabled": True,
        "optional": False,
        "active": True,
    },
    "ExtractYetiCache": {
        "enabled": True,
        "optional": False,
        "active": True,
    },
    "ExtractYetiRig": {
        "enabled": True,
        "optional": False,
        "active": True,
    }
}
