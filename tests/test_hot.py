import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

from bs4 import BeautifulSoup
from src import hot


NOW = datetime(2026, 12, 12, 14, 30, tzinfo=hot.CST)
REPORTS = [
    dict(media="示例媒体甲", title="云雀发布离线字幕工具", time="12-12 13:10", summary="支持本地转写", link="https://example.org/1"),
    dict(media="示例媒体乙", title="云雀首批适配两款设备", time="12-12 13:40", summary="两款设备可用", link="https://example.org/2"),
]
ARTICLE = {
    "title": "【演示】手机开了飞行模式，云雀还在出字幕",
    "digest": "虚构样稿。云雀把语音转写搬到了手机上，首批支持两款机型。",
    "lead": "高铁一进隧道，信号没了，采访录音还能接着转成文字吗？",
    "facts": [{"text": "云雀刚推出的离线字幕工具，断了网也能接着转。", "source": 1},
              {"text": "关键在于，听声音、把声音变成字，这两步都在手机上完成。", "source": 1},
              {"text": "不过，先别急着翻设置。首批能用上这个功能的，只有两款手机。", "source": 2}],
    "heading": "能听清，还得分清谁在说",
    "impact": "比如一段半小时的双人采访。下车前就能拿到文字稿，记者在车上便能搜到那句想引用的原话。",
    "watch": "可要是两个人抢着说话，云雀能把每句话都记到对的人名下吗？",
}


class HotTests(unittest.TestCase):
    @patch("src.hot.read_feed")
    def test_search(self, read):
        def entry(domain, title, hours=1):
            return dict(link=f"https://{domain}/1", title=title,
                        published_parsed=(NOW - timedelta(hours=hours)).utctimetuple())
        read.return_value = [entry("www.ithome.com", "云雀 2 发布"), entry("wired.com", "云雀 2 试用"),
                             entry("ithome.com.fake.com", "云雀 2 泄露"), entry("ifanr.com", "云雀 1"),
                             entry("techcrunch.com", "云雀 2 预览", 49), entry("36kr.com", "云雀 2 发布")]
        rows = hot.collect("云雀 2", NOW)
        self.assertEqual([r["media"] for r in rows], ["IT之家", "WIRED"])
        read.return_value = [entry("wired.com", "云雀")]
        for keyword in ("云雀", " ", "x" * 81):
            with self.assertRaises(ValueError):
                hot.collect(keyword, NOW)

    def test_mixed_language_title(self):
        article = dict(ARTICLE, title="OpenAI 发布 GPT-6.3 Astra，原生音视频理解来了")
        self.assertEqual(hot.validate(article, REPORTS), article)
        with self.assertRaisesRegex(ValueError, "title"):
            hot.validate(dict(article, title="字" * 49), REPORTS)

    def test_reject_invalid_article(self):
        for data in [dict(insufficient=True), dict(ARTICLE, title="<b>标题</b>"),
                     dict(ARTICLE, facts=ARTICLE["facts"][:1] * 2),
                     dict(ARTICLE, facts=ARTICLE["facts"] + [dict(text="猜测", source=3)])]:
            with self.assertRaises(ValueError):
                hot.validate(data, REPORTS)

    @patch.dict(os.environ, HOT_KEYWORD="云雀", GEMINI_API_KEY="test")
    @patch("src.hot.collect", return_value=REPORTS)
    @patch("src.hot.requests.post")
    def test_workbench(self, post, collect):
        response = Mock()
        response.json.return_value = {"candidates": [{"finishReason": "STOP", "content": {
            "parts": [{"text": json.dumps(ARTICLE)}]}}]}
        post.side_effect = [hot.requests.Timeout(), response]
        with tempfile.TemporaryDirectory() as folder:
            original = os.getcwd()
            try:
                os.chdir(folder)
                hot.main()
                self.assertEqual(list(Path(".").rglob("*.html")), [Path("docs/hot/index.html")])
                page = BeautifulSoup(Path("docs/hot/index.html").read_text(), "html.parser")
            finally:
                os.chdir(original)
        self.assertEqual(page.select_one("#title-text").text, ARTICLE["title"])
        self.assertEqual(page.select_one("#digest-text").text, ARTICLE["digest"])
        self.assertEqual([a["href"] for a in page.select("#wechat-content a")], [r["link"] for r in REPORTS])
        self.assertEqual(page.select_one("#wechat-content h2").text, ARTICLE["heading"])
        self.assertEqual(page.select_one(".article-card h1").text, ARTICLE["title"])
        body = page.select_one("#wechat-content").text
        self.assertIn(ARTICLE["lead"], body)
        self.assertNotIn(ARTICLE["title"], body)
        self.assertNotIn(ARTICLE["digest"], body)
        cover = page.select_one("#wechat-content img")["src"]
        self.assertEqual(cover, "../assets/cover_hot.jpg")
        self.assertTrue((Path(__file__).resolve().parents[1] / "docs/hot" / cover).resolve().is_file())
        self.assertEqual(page.select_one("a[download]")["href"], cover)
        self.assertNotIn("summary.png", str(page))
