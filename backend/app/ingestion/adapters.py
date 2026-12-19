import json
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from app.ingestion.http import FetchError, request, validate_url
from bs4 import BeautifulSoup
from defusedxml import ElementTree


def clean(text):
    soup = BeautifulSoup(str(text or ""), "html.parser")
    for tag in soup(["script", "style", "noscript", "form", "iframe", "nav", "footer"]):
        tag.decompose()
    return re.sub(r"\s+", " ", soup.get_text(" ", strip=True)).strip()


def utc(raw):
    if not raw:
        return None
    try:
        try:
            d = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            d = parsedate_to_datetime(raw)
        if not d.tzinfo:
            return None
        return d.astimezone(timezone.utc).replace(tzinfo=None)
    except (TypeError, ValueError, OverflowError):
        return None


def canonical(url):
    validate_url(url, False)
    p = urlsplit(url)
    pairs = [
        (k, v)
        for k, v in parse_qsl(p.query, keep_blank_values=True)
        if not k.lower().startswith(("utm_", "fbclid", "gclid"))
    ]
    return urlunsplit((p.scheme, p.netloc.lower(), p.path or "/", urlencode(pairs), ""))


def row(key, url, title, author, date, body):
    return dict(
        external_id=str(key or url)[:500],
        canonical_url=canonical(url),
        title=clean(title)[:400],
        author=clean(author)[:240],
        published_at=utc(date),
        content=clean(body)[:2500],
    )


def feed(data, base):
    root = ElementTree.fromstring(data)
    for el in root.iter():
        el.tag = el.tag.split("}")[-1]
    if root.tag.lower() not in ("rss", "feed", "rdf"):
        raise FetchError("非 RSS / Atom")
    for el in root.findall(".//item") + root.findall(".//entry"):

        def value(name):
            return el.findtext(name, "").strip()

        link = next(
            (
                a.get("href")
                for a in el.findall("link")
                if a.get("rel", "alternate") == "alternate" and a.get("href")
            ),
            value("link"),
        )
        if not link or not value("title"):
            continue
        try:
            yield row(
                value("guid") or value("id"),
                urljoin(base, link),
                value("title"),
                value("author/name") or value("creator") or value("author"),
                value("published") or value("pubDate") or value("date"),
                value("summary")
                or value("description")
                or value("content")
                or value("encoded"),
            )
        except ValueError:
            continue


class SourceAdapter:
    def __init__(self, source):
        self.source = source

    def fetch(self, cursor, since, limit=20):
        kind, target = self.source.kind, self.source.target
        if kind == "hn":
            from app.ingestion.news import discussions

            return discussions(since, limit), {}
        start = cursor.get("offset", 0)
        if kind == "github":
            url = f"https://api.github.com/repos/{target}/releases?per_page={limit}&page={start // limit + 1}"
        elif kind == "arxiv":
            url = "https://export.arxiv.org/api/query?" + urlencode(
                dict(
                    search_query=target,
                    start=start,
                    max_results=limit,
                    sortBy="submittedDate",
                    sortOrder="descending",
                )
            )
        else:
            url = target
        conditional = {
            k: cursor[key]
            for k, key in [("If-None-Match", "etag"), ("If-Modified-Since", "modified")]
            if cursor.get(key) and not start and cursor.get("url") == url
        }
        data, h, base, status = request(
            url, conditional, kind in ("rss", "url"), kind == "github"
        )
        if status == 304:
            return [], cursor
        if kind == "github":
            rows = [
                row(
                    i["id"],
                    i["html_url"],
                    target + " · " + (i["name"] or i["tag_name"]),
                    i.get("author", {}).get("login"),
                    i["published_at"],
                    i["body"],
                )
                for i in json.loads(data)
                if not i.get("draft")
            ]
        elif kind == "url":
            soup = BeautifulSoup(data, "html.parser")

            def meta(key):
                m = soup.find("meta", attrs={"property": key}) or soup.find(
                    "meta", attrs={"name": key}
                )
                return m.get("content") if m else None

            title = meta("og:title") or (soup.title.get_text() if soup.title else "")
            if not title:
                raise FetchError("网页缺少标题")
            rows = [
                row(
                    target,
                    base,
                    title,
                    meta("author"),
                    meta("article:published_time"),
                    meta("description")
                    or str(soup.article or soup.main or soup.body or ""),
                )
            ]
        else:
            rows = list(feed(data, base))
        if kind == "rss":
            rows = rows[start:]
        more = len(rows) > limit if kind == "rss" else len(rows) == limit
        page = rows[:limit]
        if kind == "arxiv" and page and page[0]["title"] == "Error":
            raise FetchError("arXiv 查询失败")
        current = [
            i
            for i in page
            if i["published_at"] is None or not since or i["published_at"] >= since
        ]
        first = (
            cursor.get("first")
            if start
            else dict(url=url, etag=h.get("etag"), modified=h.get("last-modified"))
        )
        if more and (kind == "rss" or len(current) == len(page)):
            return current, dict(offset=start + limit, first=first)
        return current, first or {}
