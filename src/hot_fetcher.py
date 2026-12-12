"""Collect and rank sources for keyword-driven technology briefs."""
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin, urlsplit

import feedparser
import requests
from bs4 import BeautifulSoup

from .fetcher import extract_image_url

CST = timezone(timedelta(hours=8))
# Editorial priority follows insertion order. Only the brief uses these feeds.
MEDIA = {
    "fortune.com": "Fortune", "theinformation.com": "The Information",
    "wsj.com": "The Wall Street Journal", "cnbc.com": "CNBC", "apnews.com": "AP",
    "bloomberg.com": "Bloomberg", "nytimes.com": "The New York Times", "reuters.com": "Reuters",
    "techcrunch.com": "TechCrunch AI", "venturebeat.com": "VentureBeat AI",
    "theverge.com": "The Verge AI", "wired.com": "WIRED", "arstechnica.com": "Ars Technica",
    "openai.com": "OpenAI", "github.com": "GitHub", "thenewstack.io": "The New Stack",
    "siliconangle.com": "SiliconANGLE", "sdtimes.com": "SD Times", "pymnts.com": "PYMNTS",
    "macrumors.com": "MacRumors", "9to5mac.com": "9to5Mac", "digitaltrends.com": "Digital Trends",
    "androidauthority.com": "Android Authority", "thurrott.com": "Thurrott",
    "macobserver.com": "The Mac Observer", "xda-developers.com": "XDA",
    "unite.ai": "Unite.AI", "the-decoder.com": "The Decoder",
}
FEEDS = [
    "https://techcrunch.com/category/artificial-intelligence/feed/",
    "https://venturebeat.com/category/ai/feed/",
    "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
    "https://fortune.com/feed/", "https://www.theinformation.com/feed",
    "https://feeds.a.dj.com/rss/RSSWSJD.xml", "https://rss.nytimes.com/services/xml/rss/nyt/Technology.xml",
    "https://www.wired.com/feed/rss", "https://arstechnica.com/feed/",
    "https://openai.com/news/rss.xml", "https://github.blog/changelog/feed/",
    "https://thenewstack.io/feed/", "https://siliconangle.com/feed/", "https://sdtimes.com/feed/",
    "https://www.pymnts.com/feed/", "https://www.macrumors.com/macrumors.xml",
    "https://9to5mac.com/feed/", "https://www.digitaltrends.com/feed/",
    "https://www.androidauthority.com/feed/", "https://www.thurrott.com/feed",
    "https://www.macobserver.com/feed/", "https://www.xda-developers.com/feed/",
    "https://www.unite.ai/feed/", "https://the-decoder.com/feed/",
]
HN = "https://hn.algolia.com/api/v1/search_by_date"
PAPERS = "https://huggingface.co/api/daily_papers"


def read_feed(job):
    url, params = job
    try:
        response = requests.get(url, params=params, timeout=(3, 6))
        response.raise_for_status()
        if url == HN:
            return [dict(title=hit["title"], link=f"https://news.ycombinator.com/item?id={hit['objectID']}",
                         published_parsed=datetime.fromtimestamp(hit["created_at_i"], timezone.utc).utctimetuple())
                    for hit in response.json().get("hits", []) if hit.get("title") and hit.get("created_at_i")]
        if url == PAPERS:
            papers = sorted(response.json(), key=lambda x: x["paper"].get("upvotes", 0), reverse=True)
            return [dict(title=item["paper"]["title"], summary=item["paper"].get("summary", ""),
                         link=f"https://huggingface.co/papers/{item['paper']['id']}",
                         published_parsed=datetime.fromisoformat(item["publishedAt"].replace("Z", "+00:00")).utctimetuple())
                    for item in papers[:4] if item.get("publishedAt")]
        return feedparser.parse(response.content).entries
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        print(f"跳过暂时不可用的 {urlsplit(url).hostname} ({type(exc).__name__})")
        return []


def media_url(base, value):
    if not isinstance(value, str) or not value.strip():
        return ""
    try:
        url = urljoin(base, value.strip())
        parts = urlsplit(url)
    except ValueError:
        return ""
    if parts.path.lower().endswith((".mp4", ".webm", ".mov", ".m3u8")):
        return ""
    if parts.scheme == "https" and parts.hostname and parts.netloc == parts.hostname:
        return url
    return ""


def enrich(report, tokens):
    # Only retrieve public articles on the approved publisher host.
    url = report["link"]
    if not report["summary"] or report["media"] == "Hugging Face Daily Papers":
        return
    try:
        response = requests.get(url, timeout=(3, 6), allow_redirects=False)
        if response.is_redirect:
            target = urljoin(url, response.headers["Location"])
            if target != url + "/":
                return
            response = requests.get(target, timeout=(3, 6), allow_redirects=False)
        if response.status_code != 200:
            return
        soup = BeautifulSoup(response.content, "html.parser")
        image = soup.select_one('meta[property="og:image"]')
        if image and not report.get("image_url"):
            report["image_url"] = media_url(url, image.get("content"))
        for node in soup.select("video, iframe, script, aside, form, nav"):
            node.decompose()
        text = " ".join(p.get_text(" ", strip=True) for p in soup.select("article p, main p")
                        if len(p.get_text(strip=True)) > 40)
        excerpt = text[:16000] if report["media"] in ("OpenAI", "GitHub") else text[:4000]
        if (len(excerpt) > len(report["summary"]) and all(t in compact(excerpt) for t in tokens)
                and "complete the form to unlock" not in excerpt.lower()):
            report["summary"] = excerpt
    except requests.RequestException:
        pass


def compact(s):
    return re.sub(r"[^\w+#]", "", s.casefold())


def collect(keyword, now):
    terms = re.sub(r'\s+', ' ', keyword).strip()
    if not terms or len(terms) > 80:
        raise ValueError("请输入 1 至 80 个字符的科技热点关键词")
    jobs = [(url, {}) for url in FEEDS]
    for domains in (("fortune.com", "theinformation.com", "wsj.com", "cnbc.com", "apnews.com",
                     "bloomberg.com", "nytimes.com", "reuters.com"),
                    ("techcrunch.com", "venturebeat.com", "theverge.com", "wired.com", "arstechnica.com")):
        scope = " OR ".join("site:" + domain for domain in domains)
        jobs.append(("https://news.google.com/rss/search", {
            "q": f"{terms} ({scope}) when:2d", "hl": "en", "gl": "US", "ceid": "US:en"}))
    jobs.append((HN, {"query": terms, "tags": "story", "numericFilters": "points>50"}))
    jobs.append((PAPERS, {}))

    tokens = [compact(t) for t in terms.split() if re.search(r"\w", t)]
    if not tokens:
        raise ValueError("关键词需要包含文字或数字")
    reports = {}
    with ThreadPoolExecutor(max_workers=10) as pool:
        for (url, _), entries in zip(jobs, pool.map(read_feed, jobs)):
            for entry in entries:
                stamp = entry.get("published_parsed") or entry.get("updated_parsed")
                if not stamp:
                    continue
                published = datetime(*stamp[:6], tzinfo=timezone.utc).astimezone(CST)
                if not now - timedelta(hours=48) <= published <= now:
                    continue
                link = entry.get("link", "")
                parsed = urlsplit(link)
                if parsed.scheme != "https" or parsed.netloc != parsed.hostname:
                    continue
                indexed = parsed.hostname == "news.google.com"
                host = urlsplit(entry.get("source", {}).get("href", "")).hostname if indexed else parsed.hostname
                media = next((name for domain, name in MEDIA.items()
                              if host == domain or (host or "").endswith("." + domain)), None)
                if url == HN and host == "news.ycombinator.com":
                    media = "Hacker News"
                elif url == PAPERS and host == "huggingface.co":
                    media = "Hugging Face Daily Papers"
                if not media:
                    continue
                title = entry.get("title", "").strip()
                if indexed:
                    title = title.rsplit(" - ", 1)[0]
                if not title:
                    continue
                raw_html = (entry.get("content") or [{}])[0].get("value") or entry.get("summary", "")
                if not indexed and not all(t in compact(title + raw_html[:6000]) for t in tokens):
                    continue
                fragment = BeautifulSoup("" if indexed else raw_html, "html.parser")
                summary = fragment.get_text(" ", strip=True)[:4000]
                raw = (title + " " + summary[:450]).casefold()
                if not all(t in compact(raw) for t in tokens):
                    continue
                if "ai" in tokens and not re.search(r"(?<![a-z])ai(?![a-z])|openai|人工智能", raw):
                    continue
                key = (media, compact(title))
                if key in reports:
                    continue
                image = "" if indexed else extract_image_url(dict(entry, summary=raw_html))
                reports[key] = dict(media=media, title=title, summary=summary, image_url=media_url(link, image),
                                    time=published.strftime("%m-%d %H:%M"), link=link, published=published)
    priority = {name: i for i, name in enumerate(MEDIA.values())}
    ranked = sorted(reports.values(), key=lambda r: (not r["summary"], priority.get(r["media"], 99),
                                                     -r["published"].timestamp()))
    seen = set()
    selected = []
    outlets = set()
    for report in ranked:
        title = compact(report["title"])
        if title in seen or report["media"] in outlets:
            continue
        seen.add(title)
        outlets.add(report["media"])
        report.pop("published")
        selected.append(report)
    if len(outlets) < 2:
        raise ValueError("近 48 小时内未找到两个匹配的速报来源，请简化关键词或稍后重试")
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda r: enrich(r, tokens), selected))
    return selected
