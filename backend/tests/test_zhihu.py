import json
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from app.config import Settings
from app.envelope import APIError
from app.routers.zhihu import search_zhihu


class QuoteReferences(TestCase):
    def lookup(self, secret=None):
        return search_zhihu("i7-13700 视频剪辑", SimpleNamespace(role="buyer"),
                            Settings(zhihu_access_secret=secret))["data"]

    @patch("app.routers.zhihu.HTTPSConnection")
    def test_missing_key_is_an_offline_state(self, connection):
        self.assertEqual(self.lookup(), {"status": "unconfigured", "sources": []})
        connection.assert_not_called()

    @patch("app.routers.zhihu.HTTPSConnection")
    def test_formats_sources_and_rejects_non_zhihu_links(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 200
        item = {"Title": "<b>型号</b> 对比", "AuthorName": "作者", "ContentText": "摘要",
                "Url": "https://www.zhihu.com/question/123/answer/456"}
        response.read.return_value = json.dumps({"Code": 0, "Data": {"Items": [
            item, item, {**item, "Url": "https://www.zhihu.com.example.org/article"}
        ]}}).encode()
        payload = self.lookup("fixture")
        self.assertEqual(payload["status"], "live")
        self.assertEqual(payload["sources"], [{"title": "型号 对比", "author": "作者",
                                               "excerpt": "摘要", "url": item["Url"]}])
        args, kwargs = connection.return_value.request.call_args
        self.assertIn("Query=i7-13700+", args[1])
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer fixture")
        connection.return_value.close.assert_called_once()

    @patch("app.routers.zhihu.HTTPSConnection")
    def test_empty_results_and_errors_are_distinct(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"Code":0,"Data":{"Items":[]}}'
        self.assertEqual(self.lookup("fixture"), {"status": "live", "sources": []})
        response.read.return_value = b'{"Code":30001}'
        with self.assertRaises(APIError):
            self.lookup("fixture")
