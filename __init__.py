from .profiles import NODE_CLASS_MAPPINGS as _profiles, NODE_DISPLAY_NAME_MAPPINGS as _profile_names
from .results import KreaStudioCompareOverview, KreaStudioCompareResult
from .translation import KreaStudioGoogleTranslatePreview

WEB_DIRECTORY = "./web"
NODE_CLASS_MAPPINGS = {
    **_profiles,
    "KreaStudioCompareResult": KreaStudioCompareResult,
    "KreaStudioCompareOverview": KreaStudioCompareOverview,
    "KreaStudioGoogleTranslatePreview": KreaStudioGoogleTranslatePreview,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    **_profile_names,
    "KreaStudioCompareResult": "LoRA 细节对比",
    "KreaStudioCompareOverview": "LoRA 对比总览",
    "KreaStudioGoogleTranslatePreview": "Google 翻译预览",
}
