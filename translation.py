import asyncio
import html
import os
from functools import lru_cache

import requests


# Keep the language codes already stored by the Studio workflow.
LANGUAGES = (
    "af sq am ar hy az eu be bn bs bg ca ceb ny zh-cn zh-tw co hr cs da nl en eo et tl "
    "fi fr fy gl ka de el gu ht ha haw iw he hi hmn hu is ig id ga it ja jw kn kk km ko "
    "ku ky lo la lv lt lb mk mg ms ml mt mi mr mn my ne no or ps fa pl pt pa ro ru sm gd "
    "sr st sn sd si sk sl so es su sw sv tg ta te th tr uk ur ug uz vi cy xh yi yo zu"
).split()
TIMEOUT = (2.5, 4)
TRANSIENT_STATUS = {408, 500, 502, 503, 504}


@lru_cache(maxsize=64)
def _translate(text, source, target, use_cloud):
    if use_cloud:
        data = {"q": text, "target": target, "format": "text"}
        if source != "auto":
            data["source"] = source
        url = "https://translation.googleapis.com/language/translate/v2"
        options = {"json": data, "headers": {"X-Goog-Api-Key": os.environ["GOOGLE_TRANSLATION_API_KEY"]}}
    else:
        url = "https://translate.googleapis.com/translate_a/single"
        options = {"data": {"client": "gtx", "dt": "t", "sl": source, "tl": target, "q": text}}

    response = requests.post(url, timeout=TIMEOUT, **options)
    response.raise_for_status()
    payload = response.json()
    if use_cloud:
        translated = html.unescape(payload["data"]["translations"][0]["translatedText"])
    else:
        if not isinstance(payload, list) or not payload or not isinstance(payload[0], list):
            raise ValueError("Unexpected translation response")
        translated = "".join(
            segment[0] for segment in payload[0]
            if isinstance(segment, list) and segment and isinstance(segment[0], str)
        )
    if not translated.strip():
        raise ValueError("Empty translation")
    return translated


class KreaStudioGoogleTranslatePreview:
    CATEGORY = "Krea Studio/Compare"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("text",)
    FUNCTION = "translate"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "from_translate": (["auto", *LANGUAGES], {"default": "auto"}),
            "to_translate": (LANGUAGES, {"default": "zh-cn"}),
            "text": ("STRING", {"multiline": True}),
        }}

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        # Let the next queue retry a failed preview. Only successful replies enter the LRU.
        return float("nan")

    async def translate(self, from_translate, to_translate, text):
        if not text.strip() or from_translate == to_translate:
            return (text,)
        use_cloud = bool(os.environ.get("GOOGLE_TRANSLATION_API_KEY"))
        for attempt in range(2):
            try:
                result = await asyncio.to_thread(_translate, text, from_translate, to_translate, use_cloud)
                return (result,)
            except requests.HTTPError as exc:
                status = exc.response.status_code if exc.response is not None else None
                reason = f"HTTP {status}" if status is not None else "服务请求失败"
                if status not in TRANSIENT_STATUS:
                    break
            except (requests.ConnectionError, requests.Timeout, requests.exceptions.ChunkedEncodingError):
                reason = "网络连接失败或超时"
            except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
                reason = "未收到有效译文"
                break
            if attempt == 0:
                await asyncio.sleep(0.25)
        return (f"Google 翻译暂不可用（{reason}）。\n\n原文\n{text}",)
