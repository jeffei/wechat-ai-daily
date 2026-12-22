import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

from bs4 import BeautifulSoup
from PIL import Image
from src import hot, hot_fetcher, hot_template


NOW = datetime(2026, 12, 12, 14, 30, tzinfo=hot.CST)
REPORTS = [
    dict(media="示例媒体甲", title="云雀发布离线字幕工具", time="12-12 13:10", summary="支持本地转写", link="https://example.org/1"),
    dict(media="示例媒体乙", title="云雀首批适配两款设备", time="12-12 13:40", summary="两款设备可用", link="https://example.org/2"),
]
ARTICLE = {
    "title": "【演示】手机开了飞行模式，云雀还在出字幕",
    "digest": "虚构样稿。云雀把语音转写搬到了手机上，首批支持两款机型。",
    "brief": "云雀将语音转写移到手机端，首批已有两款设备支持断网转写。",
    "paragraphs": [{"text": "断了网也能接着转。", "sources": [1]},
                  {"text": "首批支持两款手机。", "sources": [2]}],
}


class HotTests(unittest.TestCase):
    @patch("src.hot_fetcher.read_feed")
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
    @patch("src.hot_fetcher.read_feed")
    def test_prefer_rss_content_and_enrich_official_source(self, read, get):
        def entry(host, title):
            return dict(link=f"https://{host}/news", title=title, published_parsed=NOW.utctimetuple())
        read.return_value = [
            entry("www.cnbc.com", "Astra launch"),
            dict(entry("fortune.com", "Astra review"), content=[{"value": "<p>Astra review</p>" * 120}]),
            dict(entry("openai.com", "Introducing Astra"), summary="Astra released"),
            dict(entry("fortune.com", "Astra updated"), summary="Astra"),
            dict(entry("9to5mac.com", "Other product"), summary="x" * 500 + "Astra")]
        get.return_value.is_redirect = False
        get.return_value.status_code = 200
        get.return_value.content = b"<article><p>Astra has a new mode for extended coding sessions.</p></article>"
        rows = hot.collect("Astra", NOW)
        self.assertEqual([r["media"] for r in rows], ["Fortune", "OpenAI", "CNBC"])
        self.assertGreater(len(rows[0]["summary"]), 1200)
        self.assertIn("extended coding", rows[1]["summary"])
        self.assertEqual(get.call_count, 2)

    def test_media_and_sources(self):
        self.assertEqual(hot_fetcher.media_url("https://example.org/", "clip.mp4?x=2"), "")
        rows = [dict(REPORTS[0], videos=["https://example.org/video.mp4"]), REPORTS[1]]
        page = BeautifulSoup(hot.render(ARTICLE, rows, NOW, {1: ("news_img_1.gif", "示例媒体乙")}), "html.parser")
        self.assertEqual(page.select("img")[1]["src"], "news_img_1.gif")
        self.assertEqual(page.select("img")[1].find_next_sibling("p").text, "▲ 图片来源：示例媒体乙")
        self.assertFalse(page.select("video, iframe, strong, b, h2"))
        self.assertNotIn(".mp4", str(page))
        self.assertNotIn("font-weight:bold", str(page))

    @patch("src.hot.download_news_images")
    def test_repeated_press_image(self, download):
        def save_images(data, folder):
            Path(folder).mkdir(parents=True)
            for i, img in enumerate(data["news"], 1):
                img["image_url"] = f"news_img_{i}.jpg"
                Image.new("RGB", (80, 40), (40, 50, 60 + i)).save(Path(folder) / img["image_url"])
        download.side_effect = save_images
        reports = [dict(r, image_url=r["link"] + ".jpg") for r in REPORTS]
        article = dict(ARTICLE, paragraphs=ARTICLE["paragraphs"] + ARTICLE["paragraphs"][::-1])
        with tempfile.TemporaryDirectory() as folder, patch("src.hot.Path", return_value=Path(folder) / "hot"):
            hot.publish(article, reports, NOW)
            self.assertEqual(len(list(Path(folder).rglob("*.jpg"))), 1)
            html = (Path(folder) / "hot/index.html").read_text()
            self.assertIn("▲ 图片来源：示例媒体乙", html)
            self.assertNotIn("▲ 图片来源：示例媒体甲", html)

    @patch.dict(os.environ, GEMINI_API_KEY="test")
    @patch("src.hot.requests.post")
    def test_photo_comparison(self, post):
        with tempfile.TemporaryDirectory() as folder:
            first, second = Path(folder) / "a.jpg", Path(folder) / "b.jpg"
            original = Image.new("L", (160, 160), 100)
            original.paste(240, (40, 40, 120, 120))
            original.save(first)
            adjusted = original.point(lambda value: value // 2)
            adjusted.paste(120, (40, 120, 120, 140))
            adjusted.save(second)
            response = post.return_value
            for decision in (False, True):
                response.json.return_value = {"candidates": [{"finishReason": "STOP", "content": {
                    "parts": [{"text": json.dumps(decision)}]}}]}
                self.assertIs(hot.duplicate_photos(first, second), decision)
            parts = post.call_args.kwargs["json"]["contents"][0]["parts"]
            self.assertEqual([part["inlineData"]["mimeType"] for part in parts[1:]], ["image/jpeg"] * 2)
            post.side_effect = hot.requests.Timeout()
            self.assertTrue(hot.duplicate_photos(first, second))
            original.point(lambda value: 255 - value).save(second)
            self.assertFalse(hot.duplicate_photos(first, second))

    def test_brief_limits_and_highlights(self):
        items = [dict(text="甲乙" + "文" * 128, highlight="甲乙", sources=[1, 2]) for _ in range(5)]
        article = dict(ARTICLE, paragraphs=items)
        hot.validate(article, REPORTS)
        page = BeautifulSoup(hot.render(article, REPORTS, NOW), "html.parser")
        marks = page.select('p[style*="font-weight:400"] > span')
        self.assertEqual([m.text for m in marks], ["甲乙"] * 3)
        self.assertTrue(all("#edfbf3" in m["style"] for m in marks))
        self.assertNotIn("Sources", page.text)
        items[0]["text"] += "字"
        with self.assertRaisesRegex(ValueError, "650"):
            hot.validate(article, REPORTS)
        items[0]["text"] = "未引用的内容"
        with self.assertRaisesRegex(ValueError, "重点短语"):
            hot.validate(article, REPORTS)

    def test_synthesis(self):
        rows = REPORTS + [dict(REPORTS[1], media="其他", link="https://example.org/unused")]
        items = [dict(text="合并两篇报道。", sources=[2, 1]), dict(text="继续说明。", sources=[1])]
        article = hot.validate(dict(ARTICLE, paragraphs=items), rows)
        page = BeautifulSoup(hot.render(article, rows, NOW), "html.parser")
        self.assertEqual([a.text for a in page.select("a")], [rows[1]["link"], rows[0]["link"]])
        self.assertTrue(all(a.text == a["href"] for a in page.select("a")))
        self.assertEqual([m.text for m in page.select("p > span:has(+ a)")], ["●", "●"])
        self.assertNotIn("示例媒体", page.text)
        self.assertLess(page.text.index("继续说明"), page.text.index("参考来源"))
        for ids in ([], [0], [True], [4], "1"):
            with self.assertRaises(ValueError):
                hot.validate(dict(ARTICLE, paragraphs=[items[0], dict(text="测试", sources=ids)]), rows)

    @patch("src.hot.requests.get")
    def test_community_sources(self, get):
        get.return_value.json.return_value = {"hits": [
            {"title": "Astra", "objectID": "10", "created_at_i": NOW.timestamp()}]}
        story = hot_fetcher.read_feed((hot_fetcher.HN, {}))[0]
        self.assertEqual(story["link"], "https://news.ycombinator.com/item?id=10")
        get.return_value.json.return_value = [{"publishedAt": "2026-12-12T06:30:00Z",
                                              "paper": {"id": "123", "title": "Astra"}}]
        paper = hot_fetcher.read_feed((hot_fetcher.PAPERS, {}))[0]
        self.assertEqual(paper["link"], "https://huggingface.co/papers/123")
        self.assertEqual(paper["published_parsed"], NOW.utctimetuple())

    def test_fixed_template(self):
        other = dict(ARTICLE, title="新品发布", brief="产品更新概要。",
                     paragraphs=[dict(text="第二家报道。", sources=[2]), dict(text="第一家报道。", sources=[1])])
        def layout(article):
            body = BeautifulSoup(hot_template.render(hot.validate(article, REPORTS), REPORTS, NOW), "html.parser")
            return [(tag.name, tag.get("style"), tag.text if tag.name == "h2" else "")
                    for tag in body.section.find_all()]
        self.assertEqual(layout(ARTICLE), layout(other))
        self.assertNotIn("heading", hot_template.HOT_SCHEMA["properties"])
        for key in ("heading", "layout", "html"):
            with self.assertRaises(ValueError):
                hot.validate({**ARTICLE, key: "自定义排版"}, REPORTS)

    def test_mixed_language_title(self):
        article = dict(ARTICLE, title="OpenAI 发布 GPT-6.3 Astra，原生音视频理解来了")
        self.assertEqual(hot.validate(article, REPORTS), article)
        with self.assertRaisesRegex(ValueError, "title"):
            hot.validate(dict(article, title="字" * 49), REPORTS)

    @patch("src.hot.time.sleep")
    @patch("src.hot.request_json")
    def test_generate_retries_transient_error(self, request_json, sleep):
        request_json.side_effect = [
            hot.requests.HTTPError(response=Mock(status_code=503)),
            ARTICLE,
        ]
        self.assertEqual(hot.generate("云雀", REPORTS, NOW), ARTICLE)
        self.assertEqual([call.args[0] for call in request_json.call_args_list],
                         [hot.MODELS[0], hot.MODELS[0]])
        sleep.assert_called_once_with(2)

    @patch("src.hot.request_json")
    def test_generate_retries_invalid_response(self, request_json):
        overlong = dict(ARTICLE, paragraphs=[
            {"text": "字" * 136, "sources": [1]} for _ in range(4)
        ] + [{"text": "字" * 136, "sources": [2]}])
        request_json.side_effect = [overlong, ARTICLE]
        self.assertEqual(hot.generate("云雀", REPORTS, NOW), ARTICLE)
        self.assertEqual([call.args[0] for call in request_json.call_args_list],
                         [hot.MODELS[0], hot.MODELS[0]])

    def test_reject_invalid_article(self):
        for data in [dict(insufficient=True), dict(ARTICLE, title="<b>标题</b>"),
                     dict(ARTICLE, paragraphs=ARTICLE["paragraphs"][:1] * 2),
                     dict(ARTICLE, paragraphs=[ARTICLE["paragraphs"][0], dict(text="猜测", sources=[3])])]:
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
                folder_path = Path("docs/hot")
                folder_path.mkdir(parents=True)
                (folder_path / "news_img_1.gif").write_bytes(b"old")
                (folder_path / "keep.jpg").write_bytes(b"unrelated")
                hot.main()
                self.assertFalse((folder_path / "news_img_1.gif").exists())
                self.assertTrue((folder_path / "keep.jpg").exists())
                self.assertEqual(list(Path(".").rglob("*.html")), [Path("docs/hot/index.html")])
                page = BeautifulSoup(Path("docs/hot/index.html").read_text(), "html.parser")
            finally:
                os.chdir(original)
        self.assertEqual(page.select_one("#title-text").text, ARTICLE["title"])
        self.assertEqual(page.select_one("#digest-text").text, ARTICLE["digest"])
        self.assertEqual([a["href"] for a in page.select("#wechat-content a")], [r["link"] for r in REPORTS])
        self.assertFalse(page.select("#wechat-content :is(h2, h3, strong, b, sup)"))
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
        for item in ARTICLE["paragraphs"]:
            self.assertIn(item["text"], body)
        self.assertNotIn(ARTICLE["title"], body)
        self.assertNotIn(ARTICLE["digest"], body)
        cover = page.select_one("#wechat-content img")["src"]
        self.assertEqual(cover, "../assets/cover_hot.jpg")
        self.assertTrue((Path(__file__).resolve().parents[1] / "docs/hot" / cover).resolve().is_file())
        self.assertEqual(page.select_one("a[download]")["href"], cover)
        self.assertNotIn("summary.png", str(page))
