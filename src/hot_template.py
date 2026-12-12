"""Fixed WeChat template and content contract for Tech Brief."""
import re
from html import escape

BODY_LIMIT = 650
MINT = "#edfbf3"

HOT_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "insufficient": {"type": "BOOLEAN"},
        **{key: {"type": "STRING"} for key in ("title", "digest", "brief")},
        "paragraphs": {"type": "ARRAY", "items": {
            "type": "OBJECT", "properties": {"text": {"type": "STRING"}, "highlight": {"type": "STRING"},
                                           "sources": {"type": "ARRAY", "items": {"type": "INTEGER"}}},
            "required": ["text", "sources"]}},
    },
    "required": ["insufficient", "title", "digest", "brief", "paragraphs"],
}


def validate(article, reports):
    if not isinstance(article, dict) or article.get("insufficient"):
        raise ValueError("缺乏足够的同一事件报道，未生成速报")
    if set(article) - HOT_SCHEMA["properties"].keys():
        raise ValueError("速报含有模板以外的字段")

    def check(field, value, limit):
        if not isinstance(value, str) or not 0 < len(value.strip()) <= limit or re.search(
                r"<[^>]+>|https?://|\*\*|```|\n", value, re.I):
            size = len(value) if isinstance(value, str) else "缺失"
            raise ValueError(f"{field} 需要单行纯文本，当前长度 {size}，上限 {limit}")
    for field, limit in {"title": 48, "digest": 120, "brief": 100}.items():
        check(field, article.get(field), limit)
    items = article.get("paragraphs")
    if not isinstance(items, list) or not 2 <= len(items) <= 7:
        raise ValueError("正文需要 2 至 7 段")
    media = set()
    length = 0
    for item in items:
        if not isinstance(item, dict) or set(item) - {"text", "sources", "highlight"}:
            raise ValueError("仅允许正文、重点短语及依据编号")
        check("paragraphs.text", item.get("text"), 160)
        length += len(item["text"])
        highlight = item.get("highlight", "")
        if not isinstance(highlight, str) or len(highlight) > 32 or highlight not in item["text"]:
            raise ValueError("重点短语须取自本段原文，最多 32 字")
        ids = item.get("sources")
        if not isinstance(ids, list) or not ids:
            raise ValueError("每段都需要有出处")
        for i in ids:
            if type(i) is not int or not 1 <= i <= len(reports):
                raise ValueError("来源编号无效")
            media.add(reports[i - 1]["media"])
    if length > BODY_LIMIT:
        raise ValueError(f"正文共 {length} 字，超过 {BODY_LIMIT} 字上限")
    if len(media) < 2:
        raise ValueError("有效来源不足两个")
    return article


def render(article, reports, now, placements=None):
    paragraphs, urls = [], {}
    marks = 0
    for index, item in enumerate(article["paragraphs"]):
        text = escape(item["text"])
        highlight = item.get("highlight")
        if highlight and marks < 3:
            before, phrase, after = item["text"].partition(highlight)
            text = (f'{escape(before)}<span style="background-color:{MINT};color:#095c46">'
                    f'{escape(phrase)}</span>{escape(after)}')
            marks += 1
        paragraphs.append(f'<p style="margin:0 0 20px;line-height:1.88;font-weight:400">{text}</p>')
        for i in item["sources"]:
            report = reports[i - 1]
            urls[escape(report["link"])] = None
        if placements and index in placements:
            filename, media = placements[index]
            paragraphs.append(f'<img src="{escape(filename)}" alt="{escape(media)}" '
                              'style="display:block;width:100%;max-width:560px;height:auto;margin:0 auto"/>'
                              '<p style="margin:6px 0 20px;font-size:11px;color:#718096;text-align:center">'
                              f'▲ 图片来源：{escape(media)}</p>')
    sources = "".join('<p style="margin:10px 0;padding-left:16px;line-height:1.65">'
                      '<span style="display:inline-block;width:16px;margin-left:-16px;font-size:10px;vertical-align:1px;color:#16a477">●</span>'
                      '<a style="color:#576b95;word-break:break-all" '
                      f'href="{url}">{url}</a></p>' for url in urls)

    return f"""<section style="font-size:16px;letter-spacing:0.55px;color:#333;word-break:break-word;text-align:left">
<section style="background-color:#092c2c;border-top:4px solid #46e0b2;padding:24px 20px">
<p style="margin:0 0 14px;color:#82f3ce;font-size:11px;letter-spacing:2px">TECH BRIEF / BREAKING NEWS</p>
<p style="margin:0 0 12px;color:#fff;font-size:28px;line-height:1.4">科技速报</p>
<p style="margin:0;color:#bddad4;font-size:12px">{now:%Y年%m月%d日 · %H:%M} 北京时间</p></section>
<img src="../assets/cover_hot.jpg" alt="科技速报" style="display:block;width:100%;height:auto;margin:0 0 24px"/>
<section style="background-color:{MINT};border-left:3px solid #16a477;padding:18px 16px;margin:0 0 24px">
<p style="margin:0 0 10px;color:#087453;font-size:12px">SIGNAL / 热点提要</p>
<p style="margin:0;color:#23463c;font-size:15px;line-height:1.9">{escape(article["brief"])}</p></section>
{"".join(paragraphs)}
<section style="margin-top:28px;border-top:1px solid #e5e7eb;padding-top:12px;font-size:13px;color:#718096">
参考来源{sources}</section></section>"""
