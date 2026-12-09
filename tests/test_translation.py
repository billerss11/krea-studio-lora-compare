import unittest
from unittest.mock import Mock, patch

import requests

import translation


class TranslationPreviewTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        translation._translate.cache_clear()
        self.addCleanup(translation._translate.cache_clear)
        self.preview = translation.KreaStudioGoogleTranslatePreview()

    @patch.dict("os.environ", {"GOOGLE_TRANSLATION_API_KEY": ""})
    @patch("translation.requests.post")
    async def test_network_failure_can_recover_with_the_same_prompt(self, post):
        text = "A blue cup."
        ok = Mock()
        ok.json.return_value = [[["蓝色的杯子。", text]]]
        post.side_effect = [requests.exceptions.SSLError("EOF"), requests.Timeout(), ok]

        warning, = await self.preview.translate("auto", "zh-cn", text)
        self.assertIn("Google 翻译暂不可用", warning)
        self.assertIn(text, warning)
        self.assertEqual(post.call_count, 2)

        for _ in range(2):
            self.assertEqual(await self.preview.translate("auto", "zh-cn", text), ("蓝色的杯子。",))
        self.assertEqual(post.call_count, 3)

    @patch.dict("os.environ", {"GOOGLE_TRANSLATION_API_KEY": ""})
    @patch("translation.requests.post")
    async def test_rate_limit_does_not_trigger_a_second_request(self, post):
        response = requests.Response()
        response.status_code = 429
        post.return_value.raise_for_status.side_effect = requests.HTTPError(response=response)

        warning, = await self.preview.translate("auto", "zh-cn", "A blue cup.")
        self.assertIn("HTTP 429", warning)
        self.assertEqual(post.call_count, 1)
