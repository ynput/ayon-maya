from ayon_server.settings import (
    BaseSettingsModel,
    SettingsField,
)


class ProductTypeItemModel(BaseSettingsModel):
    _layout = "compact"
    product_type: str = SettingsField(
        title="Product type",
        description="Product type name",
    )
    label: str = SettingsField(
        "",
        title="Label",
        description="Label to display in UI for the product type",
    )


class CreateWorkfileModel(BaseSettingsModel):
    is_mandatory: bool = SettingsField(
        False,
        title="Mandatory workfile",
        description=(
            "Workfile cannot be disabled by user in UI."
            " Requires core addon 1.4.1 or newer."
        )
    )
    product_type_items: list[ProductTypeItemModel] = SettingsField(
        default_factory=list,
        title="Product type items",
        description=(
            "Optional list of product types that this plugin can create."
        )
    )


class BasicCreatorModel(BaseSettingsModel):
    enabled: bool = SettingsField(True, title="Enabled")
    default_variants: list[str] = SettingsField(
        default_factory=list, title="Default Variants"
    )
    product_type_items: list[ProductTypeItemModel] = SettingsField(
        default_factory=list,
        title="Product type items",
        description=(
            "Optional list of product types that this plugin can create."
        ),
    )


class CreateRigModel(BasicCreatorModel):
    usd_contribution: bool = SettingsField(
        False,
        title="USD contribution",
        description=(
            "Publish a USD representation for the rig that embeds the rig in "
            "the USD asset as Maya reference, using the USD contribution "
            "workflow. Loading the USD asset in Maya then allows to load the "
            "rig and publish its animation onto the USD asset."
        ),
    )


class CreateLookModel(BasicCreatorModel):
    make_tx: bool = SettingsField(False, title="Make tx files")
    rs_tex: bool = SettingsField(False, title="Make Redshift texture files")
    include_texture_reference_objects: bool = SettingsField(
        False,
        title="Texture Reference Objects"
    )


class CreateUnrealStaticMeshModel(BasicCreatorModel):
    static_mesh_prefix: str = SettingsField("S", title="Static Mesh Prefix")
    collision_prefixes: list[str] = SettingsField(
        default_factory=list,
        title="Collision Prefixes"
    )


class CreateUnrealSkeletalMeshModel(BasicCreatorModel):
    joint_hints: str = SettingsField("jnt_org", title="Joint root hint")


class CreateMultiverseLookModel(BasicCreatorModel):
    publish_mip_map: bool = SettingsField(False, title="publish_mip_map")


class BasicExportMeshModel(BasicCreatorModel):
    write_face_sets: bool = SettingsField(False, title="Write Face Sets")
    include_shaders: bool = SettingsField(False, title="Include Shaders")


class CreateAnimationModel(BaseSettingsModel):
    # Note this Creator does not have a generic "enabled" flag as it a
    # HiddenCreator, so we can't inherit from BasicCreatorModel, but we
    # still want to have the same options for variants and product types
    default_variants: list[str] = SettingsField(
        default_factory=list, title="Default Variants"
    )
    product_type_items: list[ProductTypeItemModel] = SettingsField(
        default_factory=list,
        title="Product type items",
        description=(
            "Optional list of product types that this plugin can create."
        ),
    )
    include_parent_hierarchy: bool = SettingsField(
        False,
        title="Include Parent Hierarchy")
    include_user_defined_attributes: bool = SettingsField(
        False,
        title="Include User Defined Attributes")


class CreatePointCacheModel(BasicCreatorModel):
    include_user_defined_attributes: bool = SettingsField(
        False,
        title="Include User Defined Attributes"
    )


class MayaUsdCreatorModel(BasicCreatorModel):
    include_user_defined_attributes: bool = SettingsField(
        False,
        title="Include User Defined Attributes",
        description=(
            "Default value for whether to include all custom maya attributes "
            "found on nodes as metadata (userProperties) in USD."
        )
    )
    attr: str = SettingsField(
        "",
        title="Custom Attributes",
        description=(
            "Default custom attributes to export, separated by comma. "
            "E.g. 'attr1, attr2'"
        )
    )
    attr_prefix: str = SettingsField(
        "",
        title="Custom Attributes Prefix",
        description=(
            "Default custom attribute prefixes to export, separated by comma. "
            "E.g. 'prefix1, prefix2'"
        )
    )


class CreateProxyAlembicModel(BasicCreatorModel):
    write_color_sets: bool = SettingsField(False, title="Write Color Sets")
    write_face_sets: bool = SettingsField(False, title="Write Face Sets")


class CreateAssModel(BasicCreatorModel):
    expandProcedurals: bool = SettingsField(False, title="Expand Procedurals")
    motionBlur: bool = SettingsField(False, title="Motion Blur")
    motionBlurKeys: int = SettingsField(2, title="Motion Blur Keys")
    motionBlurLength: float = SettingsField(0.5, title="Motion Blur Length")
    maskOptions: bool = SettingsField(False, title="Export Options")
    maskCamera: bool = SettingsField(False, title="Export Cameras")
    maskLight: bool = SettingsField(False, title="Export Lights")
    maskShape: bool = SettingsField(False, title="Export Shapes")
    maskShader: bool = SettingsField(False, title="Export Shaders")
    maskOverride: bool = SettingsField(False, title="Export Override Nodes")
    maskDriver: bool = SettingsField(False, title="Export Drivers")
    maskFilter: bool = SettingsField(False, title="Export Filters")
    maskColor_manager: bool = SettingsField(
        False,
        title="Export Color Managers"
    )
    maskOperator: bool = SettingsField(False, title="Export Operators")
    maskImager: bool = SettingsField(False, title="Export Imagers")
    boundingBox: bool = SettingsField(False, title="Export Bounding Box")
    compressed: bool = SettingsField(
        False,
        title="Use gzip Compression (.ass.gz)"
    )


class CreateReviewModel(BasicCreatorModel):
    useMayaTimeline: bool = SettingsField(
        False,
        title="Use Maya Timeline for Frame Range."
    )


class CreateVrayProxyModel(BasicCreatorModel):
    vrmesh: bool = SettingsField(False, title="VrMesh")
    alembic: bool = SettingsField(False, title="Alembic")


class CreateSetDressModel(BasicCreatorModel):
    exactSetMembersOnly: bool = SettingsField(
        False,
        title="Exact Set Members Only"
    )
    shader: bool = SettingsField(False, title="Include shader")


class CreatorsModel(BaseSettingsModel):
    use_entity_attributes_as_defaults: bool = SettingsField(
        False,
        title="Use current context entity attributes as frame range defaults",
        description=(
            "For frame range attributes on the created instances, use the "
            "current context's task entity as the default value. When "
            "disabled it will default to Maya's current timeline."
        )
    )
    CreateAnimation: CreateAnimationModel = SettingsField(
        default_factory=CreateAnimationModel,
        title="Create Animation"
    )
    CreateAss: CreateAssModel = SettingsField(
        default_factory=CreateAssModel,
        title="Create Arnold Scene Source",
    )
    CreateCamera: BasicCreatorModel = SettingsField(
        default_factory=BasicCreatorModel,
        title="Create Camera"
    )
    CreateCameraRig: BasicCreatorModel = SettingsField(
        default_factory=BasicCreatorModel,
        title="Create Camera Rig"
    )
    CreateLayout: BasicCreatorModel = SettingsField(
        default_factory=BasicCreatorModel,
        title="Create Layout"
    )
    CreateLook: CreateLookModel = SettingsField(
        default_factory=CreateLookModel,
        title="Create Look"
    )
    CreateMatchmove: BasicCreatorModel = SettingsField(
        default_factory=BasicCreatorModel,
        title="Create Matchmove"
    )
    CreateMayaScene: BasicCreatorModel = SettingsField(
        default_factory=BasicCreatorModel,
        title="Create Maya Scene"
    )
    CreateMayaUsd: MayaUsdCreatorModel = SettingsField(
        default_factory=MayaUsdCreatorModel,
        title="Create Maya USD"
    )
    CreateMayaUsdModel: BasicCreatorModel = SettingsField(
        default_factory=BasicCreatorModel,
        title="Create Maya USD: Model"
    )
    CreateMayaUsdLayer: BasicCreatorModel = SettingsField(
        default_factory=BasicCreatorModel,
        title="Create Maya USD Export Layer"
    )
    CreateModel: BasicExportMeshModel = SettingsField(
        default_factory=BasicExportMeshModel,
        title="Create Model"
    )
    CreateMultishotLayout: BasicCreatorModel = SettingsField(
        default_factory=BasicCreatorModel,
        title="Create Multi-shot Layout"
    )
    CreateMultiverseLook: CreateMultiverseLookModel = SettingsField(
        default_factory=CreateMultiverseLookModel,
        title="Create Multiverse Look"
    )
    CreateMultiverseUsd: BasicCreatorModel = SettingsField(
        default_factory=BasicCreatorModel,
        title="Create Multiverse USD"
    )
    CreateMultiverseUsdComp: BasicCreatorModel = SettingsField(
        default_factory=BasicCreatorModel,
        title="Create Multiverse USD Composition"
    )
    CreateMultiverseUsdOver: BasicCreatorModel = SettingsField(
        default_factory=BasicCreatorModel,
        title="Create Multiverse USD Override"
    )
    CreateOxCache: BasicCreatorModel = SettingsField(
        default_factory=BasicCreatorModel,
        title="Create Ornatrix Cache"
    )
    CreateOxRig: BasicCreatorModel = SettingsField(
        default_factory=BasicCreatorModel,
        title="Create Ornatrix Rig"
    )
    CreatePointCache: CreatePointCacheModel = SettingsField(
        default_factory=CreatePointCacheModel,
        title="Create Point Cache"
    )
    CreateProxyAlembic: CreateProxyAlembicModel = SettingsField(
        default_factory=CreateProxyAlembicModel,
        title="Create Proxy Alembic"
    )
    CreateRedshiftProxy: BasicCreatorModel = SettingsField(
        default_factory=BasicCreatorModel,
        title="Create Redshift Proxy"
    )
    CreateRender: BasicCreatorModel = SettingsField(
        default_factory=BasicCreatorModel,
        title="Create Render"
    )
    CreateRenderSetup: BasicCreatorModel = SettingsField(
        default_factory=BasicCreatorModel,
        title="Create Render Setup Preset"
    )
    CreateReview: CreateReviewModel = SettingsField(
        default_factory=CreateReviewModel,
        title="Create Review"
    )
    CreateRig: CreateRigModel = SettingsField(
        default_factory=CreateRigModel,
        title="Create Rig"
    )
    CreateSetDress: CreateSetDressModel = SettingsField(
        default_factory=CreateSetDressModel,
        title="Create Set Dress"
    )
    CreateUnrealSkeletalMesh: CreateUnrealSkeletalMeshModel = SettingsField(
        default_factory=CreateUnrealSkeletalMeshModel,
        title="Create Unreal- Skeletal Mesh"
    )
    CreateUnrealStaticMesh: CreateUnrealStaticMeshModel = SettingsField(
        default_factory=CreateUnrealStaticMeshModel,
        title="Create Unreal - Static Mesh"
    )
    CreateUnrealYetiCache: BasicCreatorModel = SettingsField(
        default_factory=BasicCreatorModel,
        title="Create Unreal - Yeti Cache"
    )
    CreateVrayProxy: CreateVrayProxyModel = SettingsField(
        default_factory=CreateVrayProxyModel,
        title="Create VRay Proxy"
    )
    CreateVRayScene: BasicCreatorModel = SettingsField(
        default_factory=BasicCreatorModel,
        title="Create VRay Scene"
    )
    CreateWorkfile: CreateWorkfileModel = SettingsField(
        default_factory=CreateWorkfileModel,
        title="Create Workfile"
    )
    CreateXgen: BasicCreatorModel = SettingsField(
        default_factory=BasicCreatorModel,
        title="Create Xgen"
    )
    CreateYetiCache: BasicCreatorModel = SettingsField(
        default_factory=BasicCreatorModel,
        title="Create Yeti Cache"
    )
    CreateYetiRig: BasicCreatorModel = SettingsField(
        default_factory=BasicCreatorModel,
        title="Create Yeti Rig"
    )


DEFAULT_CREATORS_SETTINGS = {
    "use_entity_attributes_as_defaults": False,
    "CreateAnimation": {
        "default_variants": ["Main"],
        "include_parent_hierarchy": False,
        "include_user_defined_attributes": False,
    },
    "CreateAss": {
        "boundingBox": True,
        "compressed": False,
        "default_variants": ["Main"],
        "enabled": True,
        "expandProcedurals": False,
        "maskCamera": False,
        "maskColor_manager": False,
        "maskDriver": False,
        "maskFilter": False,
        "maskImager": False,
        "maskLight": False,
        "maskOperator": False,
        "maskOptions": False,
        "maskOverride": False,
        "maskShader": False,
        "maskShape": False,
        "motionBlur": True,
        "motionBlurKeys": 2,
        "motionBlurLength": 0.5,
    },
    "CreateCamera": {"default_variants": ["Main"], "enabled": True},
    "CreateCameraRig": {"default_variants": ["Main"], "enabled": True},
    "CreateLayout": {"default_variants": ["Main"], "enabled": True},
    "CreateLook": {
        "default_variants": ["Main"],
        "enabled": True,
        "include_texture_reference_objects": False,
        "make_tx": True,
        "rs_tex": False,
    },
    "CreateMatchmove": {"default_variants": ["Main"], "enabled": True},
    "CreateMayaScene": {"default_variants": ["Main"], "enabled": True},
    "CreateMayaUsd": {
        "default_variants": ["Main"],
        "enabled": True,
        "include_user_defined_attributes": False,
        "attr": "",
        "attr_prefix": "",
    },
    "CreateMayaUsdModel": {"default_variants": ["Main"], "enabled": True},
    "CreateMayaUsdLayer": {"default_variants": ["Main"], "enabled": True},
    "CreateModel": {
        "default_variants": ["Main", "Proxy", "Sculpt"],
        "enabled": True,
        "include_shaders": False,
        "write_face_sets": True,
    },
    "CreateMultishotLayout": {"default_variants": ["Main"], "enabled": True},
    "CreateMultiverseLook": {"enabled": False, "publish_mip_map": True},
    "CreateMultiverseUsd": {"default_variants": ["Main"], "enabled": False},
    "CreateMultiverseUsdComp": {"default_variants": ["Main"], "enabled": False},
    "CreateMultiverseUsdOver": {"default_variants": ["Main"], "enabled": False},
    "CreateOxCache": {"default_variants": ["Main"], "enabled": False},
    "CreateOxRig": {"default_variants": ["Main"], "enabled": False},
    "CreatePointCache": {
        "default_variants": ["Main"],
        "enabled": True,
        "include_user_defined_attributes": False,
    },
    "CreateProxyAlembic": {
        "default_variants": ["Main"],
        "enabled": True,
        "write_color_sets": False,
        "write_face_sets": False,
    },
    "CreateRedshiftProxy": {"default_variants": ["Main"], "enabled": True},
    "CreateRender": {"default_variants": ["Main"], "enabled": True},
    "CreateRenderSetup": {"default_variants": ["Main"], "enabled": True},
    "CreateReview": {
        "default_variants": ["Main"],
        "enabled": True,
        "useMayaTimeline": True,
    },
    "CreateRig": {
        "default_variants": ["Main", "Sim", "Cloth"],
        "enabled": True,
        "usd_contribution": False,
    },
    "CreateSetDress": {
        "default_variants": ["Main", "Anim"],
        "enabled": True,
        "exactSetMembersOnly": True,
        "shader": True,
    },
    "CreateUnrealSkeletalMesh": {
        "default_variants": ["Main"],
        "enabled": True,
        "joint_hints": "jnt_org",
    },
    "CreateUnrealStaticMesh": {
        "collision_prefixes": ["UBX", "UCP", "USP", "UCX"],
        "default_variants": ["", "_Main"],
        "enabled": True,
        "static_mesh_prefix": "S",
    },
    "CreateUnrealYetiCache": {
        "default_variants": ["Main", "Sim", "Cloth"],
        "enabled": True,
    },
    "CreateVrayProxy": {
        "alembic": True,
        "default_variants": ["Main"],
        "enabled": True,
        "vrmesh": True,
    },
    "CreateVRayScene": {"default_variants": ["Main"], "enabled": True},
    "CreateXgen": {"default_variants": ["Main"], "enabled": True},
    "CreateYetiCache": {"default_variants": ["Main"], "enabled": True},
    "CreateYetiRig": {"default_variants": ["Main"], "enabled": True},
}
