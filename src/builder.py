import os
import requests
import re
from html import escape
from bs4 import BeautifulSoup, NavigableString, Comment


SECTION_TITLES = (
    "焦点头条", "焦点头条·深度解读", "焦点头条·重磅大事件", "大厂与开源风云", "前沿落地与商业观察",
    "前沿落地与行业观察", "今日风向标", "主编锐评",
    "极客彩蛋", "极客彩蛋·OpenRouter免费大模型福利", "极客彩蛋·OpenRouter免费模型福利",
    "极客彩蛋·免费大模型福利", "极客彩蛋·免费模型福利", "免费模型福利",
    "彩蛋", "彩蛋·OpenRouter免费大模型福利", "彩蛋·OpenRouter免费模型福利",
    "彩蛋·免费大模型福利", "彩蛋·免费模型福利",
)
def normalize_section_headings(article_html: str) -> str:
    """仅清理栏目标题，保留正文、英文词间空格与标题内嵌格式。"""
    # 彻底过滤可能残留的模型结尾标记（如 ===END===）
    article_html = re.sub(r'===\s*END(?:[_\s]*ARTICLE)?\s*===.*$', '', article_html, flags=re.IGNORECASE | re.DOTALL).strip()
    soup = BeautifulSoup(article_html, "html.parser")
    for heading in soup.find_all(["section", "div", "h2", "p"]):
        # 不把包含正文/子标题的整张卡片当成标题处理。
        if heading.find(["section", "div", "h1", "h2", "h3", "p", "ul", "ol", "table"]):
            continue
        label = heading.get_text().strip()
        compact = re.sub(r"\s+", "", label)
        if not any(re.fullmatch(r"[^\w]*" + re.escape(name) + r"[^\w]*", compact)
                   for name in SECTION_TITLES):
            continue
        nodes = [node for node in heading.descendants
                 if isinstance(node, NavigableString) and not isinstance(node, Comment)]
        # HTML 实体已由解析器解码，strip 同时处理 NBSP、全角空格等。
        for node in nodes:
            cleaned = str(node).lstrip()
            node.replace_with(cleaned)
            if cleaned:
                break
        nodes = [node for node in heading.descendants
                 if isinstance(node, NavigableString) and not isinstance(node, Comment)]
        for node in reversed(nodes):
            cleaned = str(node).rstrip()
            node.replace_with(cleaned)
            if cleaned:
                break
        for tag in [heading, *heading.find_all(True)]:
            style = tag.get("style", "")
            style = re.sub(r"(?:^|;)\s*(?:text-indent|white-space)\s*:[^;]*", "", style,
                           flags=re.IGNORECASE).strip("; ")
            tag["style"] = style + "; text-indent: 0; white-space: normal;"
        # 只缩小胶囊本身的留白，不改变导读/总结卡片的 padding。
        if re.search(r"display\s*:\s*(?:table|inline-block)\b", heading.get("style", ""), re.I):
            style = re.sub(r"(?:^|;)\s*padding(?:-left|-right|-inline(?:-start|-end)?)?\s*:[^;]*",
                           "", heading["style"], flags=re.I).strip("; ")
            heading["style"] = style + "; padding: 6px 8px;"
    return str(soup)

def build_preview_page(
    article_html: str,
    title: str = "AI 大模型前沿科技观察",
    digest: str = "近期全球大模型商业与技术核心风向速览。",
    output_path: str = "index.html",
    has_summary_img: bool = True,
    is_hot: bool = False
) -> str:
    """生成带有『标题复制』、『摘要复制』、『审核图』与『一键复制微信正文』的发布工作台"""
    # 新模板直接保留代码定义的样式；旧版 HTML 继续兼容标题清理。
    if not is_hot and 'data-template="ai-daily-v1"' not in article_html:
        article_html = normalize_section_headings(article_html)
    title = escape(title, quote=True)
    digest = escape(digest, quote=True)
    
    summary_img_block = ""
    if has_summary_img:
        summary_img_block = """
        <div style="margin-bottom: 24px; background: #ffffff; padding: 20px; border-radius: 12px; box-shadow: 0 2px 10px rgba(0,0,0,0.04); text-align: center;">
            <div style="font-weight: 600; font-size: 16px; margin-bottom: 8px; color: #2d3748;">
                🖼️ 今日审核速览摘要长图（已自动渲染）
            </div>
            <p style="font-size: 13px; color: #718096; margin-top: 0; margin-bottom: 14px;">
                审核确认今日核心要点，可长按/右键保存直接发朋友圈、社群
            </p>
            <a href="summary.png" target="_blank" title="点击查看大图">
                <img src="summary.png" style="max-width: 100%; height: auto; border-radius: 10px; box-shadow: 0 4px 14px rgba(0,0,0,0.08); border: 1px solid #edf2f7;" alt="今日早报速览摘要图" />
            </a>
            <div style="margin-top: 12px;">
                <a href="summary.png" download="summary.png" style="display: inline-block; background: #f0fdf4; color: #166534; border: 1px solid #bbf7d0; text-decoration: none; padding: 7px 16px; font-size: 13px; border-radius: 6px; font-weight: 600;">
                    ⬇️ 下载原尺寸摘要海报
                </a>
            </div>
        </div>
        """

    brand = "科技速报发布台" if is_hot else "微信公众号 · AI早报发布台"
    preview_heading = (f'<h1 style="font-size:22px;line-height:1.45;margin:0 0 12px;color:#181818">{title}</h1>'
                       if is_hot else """<div style="font-size: 13px; color: #a0aec0; margin-bottom: 16px; border-bottom: 1px dashed #e2e8f0; padding-bottom: 8px;">
                📖 微信排版效果实时预览区（已应用最舒适自媒体排版规范）
            </div>""")
    if is_hot:
        preview_heading = ('<a href="../assets/cover_hot.jpg" download="cover_hot.jpg" '
                           'style="display:inline-block;margin-bottom:16px;color:#576b95;font-size:14px">下载栏目封面</a>'
                           + preview_heading)
    hot_style = """
        @media (max-width: 540px) {
            .top-bar { padding: 10px 12px; gap: 8px; }
            .brand { font-size: 14px; }
            .copy-main-btn { padding: 10px; font-size: 13px; white-space: nowrap; }
            .helper-row { flex-wrap: wrap; gap: 8px; }
            .helper-val { order: 1; width: 100%; }
            .helper-card, .article-card { padding: 18px 16px; }
        }
    """ if is_hot else ""

    template = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title} · 微信公众号发布工作台</title>
    <style>
        body {{
            margin: 0;
            padding: 0;
            background-color: #f0f3f8;
            font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
            color: #2d3748;
        }}
        .top-bar {{
            position: sticky;
            top: 0;
            z-index: 999;
            background: #ffffff;
            box-shadow: 0 2px 10px rgba(0,0,0,0.06);
            padding: 12px 24px;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }}
        .brand {{
            font-weight: 700;
            color: #1a202c;
            font-size: 16px;
        }}
        .copy-main-btn {{
            background: #07c160;
            color: white;
            border: none;
            padding: 11px 24px;
            font-size: 15px;
            font-weight: bold;
            border-radius: 8px;
            cursor: pointer;
            transition: all 0.2s ease;
            box-shadow: 0 2px 8px rgba(7, 193, 96, 0.35);
        }}
        .copy-main-btn:hover {{
            background: #06ad56;
            transform: translateY(-1px);
        }}
        .container {{
            max-width: 740px;
            margin: 24px auto;
            padding: 0 15px;
        }}
        /* 微信公众号发布辅助工作台卡片 */
        .helper-card {{
            background: #ffffff;
            border-radius: 12px;
            padding: 20px 24px;
            margin-bottom: 24px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.04);
            border-top: 4px solid #1a73e8;
        }}
        .helper-title {{
            font-size: 16px;
            font-weight: bold;
            color: #1a202c;
            margin-bottom: 16px;
            display: flex;
            align-items: center;
            gap: 6px;
        }}
        .helper-row {{
            background: #f8fafc;
            border: 1px solid #e2e8f0;
            border-radius: 8px;
            padding: 12px 16px;
            margin-bottom: 12px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 12px;
        }}
        .helper-label {{
            font-weight: 600;
            font-size: 13px;
            color: #4a5568;
            min-width: 75px;
        }}
        .helper-val {{
            font-size: 14px;
            color: #1a202c;
            flex-grow: 1;
            word-break: break-all;
            line-height: 1.5;
        }}
        .small-copy-btn {{
            background: #e8f0fe;
            color: #1a73e8;
            border: none;
            padding: 6px 14px;
            font-size: 12px;
            font-weight: 600;
            border-radius: 6px;
            cursor: pointer;
            white-space: nowrap;
            transition: all 0.15s ease;
        }}
        .small-copy-btn:hover {{
            background: #d2e3fc;
        }}
        .article-card {{
            background: #ffffff;
            padding: 35px 28px;
            border-radius: 12px;
            box-shadow: 0 4px 20px rgba(0,0,0,0.04);
        }}
        .toast {{
            position: fixed;
            top: 75px;
            left: 50%;
            transform: translateX(-50%);
            background: #1a202c;
            color: #ffffff;
            padding: 11px 22px;
            border-radius: 25px;
            display: none;
            font-size: 14px;
            font-weight: 500;
            z-index: 1000;
            box-shadow: 0 4px 12px rgba(0,0,0,0.15);
        }}
    {hot_style}</style>
</head>
<body>
    <div class="top-bar">
        <div class="brand">🚀 {brand}</div>
        <button class="copy-main-btn" onclick="copyArticleBody()">📋 一键复制正文排版</button>
    </div>

    <div id="toast" class="toast">✅ 已复制到剪贴板！</div>

    <div class="container">
        <!-- 微信发布助手（标题、摘要） -->
        <div class="helper-card">
            <div class="helper-title">🎯 微信后台一键发文助手</div>
            
            <div class="helper-row">
                <div class="helper-label">📌 推荐标题</div>
                <div class="helper-val" id="title-text">{title}</div>
                <button class="small-copy-btn" onclick="copyTextById('title-text', '文章标题已复制！')">复制标题</button>
            </div>

            <div class="helper-row">
                <div class="helper-label">📝 推荐摘要</div>
                <div class="helper-val" id="digest-text">{digest}</div>
                <button class="small-copy-btn" onclick="copyTextById('digest-text', '推文摘要已复制！')">复制摘要</button>
            </div>
            
            <div style="font-size: 12px; color: #718096; margin-top: 10px; display: flex; justify-content: space-between;">
                <span>💡 复制标题与摘要后，点击上方绿色按钮复制正文，在公众号后台 Ctrl+V 即可。</span>
            </div>
        </div>

        <!-- 审核速览长图 -->
        {summary_img_block}

        <!-- 微信正文区域 -->
        <div class="article-card">
            {preview_heading}
            <div id="wechat-content">
{article_html}
            </div>
        </div>
    </div>

    <script>
        function showToast(msg) {{
            const toast = document.getElementById('toast');
            toast.innerText = msg;
            toast.style.display = 'block';
            setTimeout(() => {{ toast.style.display = 'none'; }}, 2500);
        }}

        async function copyTextById(elementId, successMsg) {{
            const text = document.getElementById(elementId).innerText.trim();
            try {{
                await navigator.clipboard.writeText(text);
                showToast("✅ " + successMsg);
            }} catch(e) {{
                const input = document.createElement('textarea');
                input.value = text;
                document.body.appendChild(input);
                input.select();
                document.execCommand('copy');
                document.body.removeChild(input);
                showToast("✅ " + successMsg);
            }}
        }}

        async function copyArticleBody() {{
            const content = document.getElementById('wechat-content');
            // 将相对路径图片转为绝对路径，确保微信后台粘贴时能够正常拉取并转存网络图片（尤其是 GIF 动图）
            const clone = content.cloneNode(true);
            const imgs = clone.querySelectorAll('img');
            imgs.forEach(img => {{
                if (img.src) {{
                    img.setAttribute('src', img.src);
                }}
            }});
            const html = clone.innerHTML;
            const text = content.innerText;
            
            try {{
                const blobHtml = new Blob([html], {{ type: 'text/html' }});
                const blobText = new Blob([text], {{ type: 'text/plain' }});
                const data = [new ClipboardItem({{ 'text/html': blobHtml, 'text/plain': blobText }})];
                await navigator.clipboard.write(data);
                showToast('✅ 正文排版已复制！微信后台直接 Ctrl + V 粘贴即可！');
            }} catch (err) {{
                const range = document.createRange();
                range.selectNode(content);
                const selection = window.getSelection();
                selection.removeAllRanges();
                selection.addRange(range);
                document.execCommand('copy');
                selection.removeAllRanges();
                showToast('✅ 正文排版已复制到剪贴板！');
            }}
        }}
    </script>
</body>
</html>
"""
    out_dir = os.path.dirname(output_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(template)
    return output_path

def notify_user(title: str, message: str):
    serverchan_key = os.getenv("SERVERCHAN_KEY")
    if serverchan_key:
        try:
            requests.post(
                f"https://sctapi.ftqq.com/{serverchan_key}.send",
                data={"title": title, "desp": message},
                timeout=10
            )
            print("Server酱 通知已发出")
        except Exception as e:
            print(f"推送通知失败: {e}")
