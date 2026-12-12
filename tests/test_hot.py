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
    "brief": "云雀将语音转写移到手机端，首批已有两款设备支持断网转写。",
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
        read.return_value = [entry("www.ithome.com", "云雀 2 其他来源"), entry("www.techcrunch.com", "云雀 2 发布"), entry("theverge.com", "云雀 2 试用"),
                             entry("techcrunch.com.fake.com", "云雀 2 泄露"), entry("venturebeat.com", "云雀 1"),
                             entry("techcrunch.com", "云雀 2 预览", 49), entry("venturebeat.com", "云雀 2 发布")]
        rows = hot.collect("云雀 2", NOW)
        self.assertEqual([r["media"] for r in rows], ["TechCrunch AI", "The Verge AI"])
        read.return_value = [entry("theverge.com", "云雀")]
        for keyword in ("云雀", " ", "x" * 81):
            with self.assertRaises(ValueError):
                hot.collect(keyword, NOW)

    @patch("src.hot.requests.get")
    def test_community_sources(self, get):
        get.return_value.json.return_value = {"hits": [
            {"title": "Astra", "objectID": "10", "created_at_i": NOW.timestamp()}]}
        story = hot.read_feed((hot.HN, {}))[0]
        self.assertEqual(story["link"], "https://news.ycombinator.com/item?id=10")
        get.return_value.json.return_value = [{"publishedAt": "2026-12-12T06:30:00Z",
                                              "paper": {"id": "123", "title": "Astra"}}]
        paper = hot.read_feed((hot.PAPERS, {}))[0]
        self.assertEqual(paper["link"], "https://huggingface.co/papers/123")
        self.assertEqual(paper["published_parsed"], NOW.utctimetuple())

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
        self.assertNotIn(ARTICLE["title"], page.select_one(".article-card").text)
        self.assertIn("微信排版效果实时预览区", page.select_one(".article-card").text)
        self.assertIn("gemini-4-hydrogen", post.call_args_list[0].args[0])
        self.assertIn("gemini-4-neon", post.call_args_list[1].args[0])
        intro, cover_img, brief = page.select("#wechat-content > section > *")[:3]
        self.assertIn("科技速报", intro.text)
        self.assertEqual(cover_img.name, "img")
        self.assertIn("#edfbf3", brief["style"])
        self.assertIn(ARTICLE["brief"], brief.text)
        body = page.select_one("#wechat-content").text
        self.assertIn(ARTICLE["lead"], body)
        self.assertNotIn(ARTICLE["title"], body)
        self.assertNotIn(ARTICLE["digest"], body)
        cover = page.select_one("#wechat-content img")["src"]
        self.assertEqual(cover, "../assets/cover_hot.jpg")
        self.assertTrue((Path(__file__).resolve().parents[1] / "docs/hot" / cover).resolve().is_file())
        self.assertEqual(page.select_one("a[download]")["href"], cover)
        self.assertNotIn("summary.png", str(page))
