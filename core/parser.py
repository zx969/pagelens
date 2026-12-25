"""HTML 解析模块：把一坨 HTML 变成结构化的 ``PageDoc``。

只做"看得见的结构"：标题、描述、层级标题、正文段落、链接、图片、脚本与样式规模、
标签频次。真正的文本清洗交给 ``cleaner``，语义打分交给 ``analyzer``。
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Optional

from bs4 import BeautifulSoup

from .fetcher import FetchResult, absolute_url, same_site

NOISE_TAGS = ("script", "style", "noscript", "svg", "template", "iframe")
# 导航/页脚/表单属于页面框架：链接和图片仍要单独统计，但不计入正文段落。
BOILERPLATE_TAGS = ("nav", "header", "footer", "aside", "form")
BLOCK_TAGS = ("p", "li", "blockquote", "pre", "td", "dd", "figcaption")


@dataclass
class Link:
    href: str
    text: str
    kind: str            # internal / external / mailto / anchor
    in_nav: bool = False


@dataclass
class Image:
    src: str
    alt: str
    lazy: bool = False

    @property
    def has_alt(self) -> bool:
        return bool(self.alt.strip())


@dataclass
class PageDoc:
    """一页网页的结构化快照。"""

    url: str
    final_url: str
    status_code: int
    title: str = ""
    description: str = ""
    lang: str = ""
    canonical: str = ""
    headings: dict[str, list[str]] = field(default_factory=dict)   # h1 -> [...]
    paragraphs: list[str] = field(default_factory=list)
    links: list[Link] = field(default_factory=list)
    images: list[Image] = field(default_factory=list)
    text: str = ""
    html_bytes: int = 0
    script_count: int = 0
    script_bytes: int = 0
    style_count: int = 0
    style_bytes: int = 0
    tag_counts: Counter = field(default_factory=Counter)
    elapsed_ms: int = 0
    encoding: str = "utf-8"
    json_ld: int = 0
    tables: int = 0
    forms: int = 0

    @property
    def domain(self) -> str:
        from urllib.parse import urlparse

        return urlparse(self.final_url).hostname or ""

    @property
    def heading_total(self) -> int:
        return sum(len(v) for v in self.headings.values())

    @property
    def internal_links(self) -> int:
        return sum(1 for link in self.links if link.kind == "internal")

    @property
    def external_links(self) -> int:
        return sum(1 for link in self.links if link.kind == "external")


def _clean_inline(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def classify_link(href: str, page_url: str, resolved: str | None = None) -> str:
    """链接分类。必须以补全后的绝对地址判断内外链，否则相对链接会被误判成外链。"""
    if href.startswith("mailto:"):
        return "mailto"
    if href.startswith("#"):
        return "anchor"
    target = resolved or href
    return "internal" if same_site(page_url, target) else "external"


def parse_page(result: FetchResult) -> PageDoc:
    """解析 ``FetchResult``，容错优先：缺少 title / 描述也不报错。"""
    soup = BeautifulSoup(result.html, "lxml")

    title = _clean_inline(soup.title.get_text()) if soup.title else ""
    if not title:
        og_title = soup.find("meta", attrs={"property": "og:title"})
        title = _clean_inline(og_title.get("content", "")) if og_title else ""

    description = ""
    for attrs in ({"name": "description"}, {"property": "og:description"}, {"name": "twitter:description"}):
        node = soup.find("meta", attrs=attrs)
        if node and node.get("content"):
            description = _clean_inline(node["content"])
            break

    html_tag = soup.find("html")
    lang = (html_tag.get("lang") or "").strip() if html_tag else ""

    canonical_node = soup.find("link", attrs={"rel": lambda v: v and "canonical" in v})
    canonical = canonical_node.get("href", "").strip() if canonical_node else ""

    headings: dict[str, list[str]] = {}
    for level in ("h1", "h2", "h3"):
        items = [_clean_inline(h.get_text()) for h in soup.find_all(level)]
        headings[level] = [i for i in items if i][:40]

    paragraphs: list[str] = []
    for node in soup.find_all(BLOCK_TAGS):
        if node.find_parent(NOISE_TAGS + BOILERPLATE_TAGS):
            continue
        text = _clean_inline(node.get_text(" "))
        if len(text) >= 12:
            paragraphs.append(text)
    if not paragraphs:
        body = soup.body.get_text(" ") if soup.body else soup.get_text(" ")
        paragraphs = [p for p in (_clean_inline(b) for b in re.split(r"[。！？!?\n]", body)) if len(p) >= 12]

    # 体积与标签频次必须在移除脚本样式之前统计
    script_nodes = soup.find_all("script")
    style_nodes = soup.find_all("style") + soup.find_all("link", attrs={"rel": "stylesheet"})
    script_bytes = sum(len(str(n)) for n in script_nodes)
    style_bytes = sum(len(str(n)) for n in style_nodes)
    tag_counts = Counter(tag.name for tag in soup.find_all(True))
    json_ld = sum(1 for n in soup.find_all("script", attrs={"type": "application/ld+json"}))

    # 正文全文：去掉脚本样式后取可见文本
    for tag in soup(list(NOISE_TAGS)):
        tag.decompose()
    text = _clean_inline(soup.get_text(" "))

    links: list[Link] = []
    for node in soup.find_all("a", href=True):
        href = node["href"].strip()
        absolute = absolute_url(result.final_url, href) or href
        kind = classify_link(href, result.final_url, absolute)
        links.append(
            Link(
                href=absolute,
                text=_clean_inline(node.get_text(" "))[:80],
                kind=kind,
                in_nav=bool(node.find_parent(["nav", "header", "footer"])),
            )
        )

    images: list[Image] = []
    for node in soup.find_all("img"):
        src = node.get("src") or node.get("data-src") or node.get("data-original") or ""
        images.append(
            Image(
                src=absolute_url(result.final_url, src) or src,
                alt=_clean_inline(node.get("alt", "")),
                lazy="data-src" in node.attrs or "loading" in node.attrs,
            )
        )

    return PageDoc(
        url=result.url,
        final_url=result.final_url,
        status_code=result.status_code,
        title=title,
        description=description,
        lang=lang,
        canonical=canonical,
        headings=headings,
        paragraphs=paragraphs,
        links=links,
        images=images,
        text=text,
        html_bytes=result.size_bytes,
        script_count=len(script_nodes),
        script_bytes=script_bytes,
        style_count=len(style_nodes),
        style_bytes=style_bytes,
        tag_counts=tag_counts,
        elapsed_ms=result.elapsed_ms,
        encoding=result.encoding,
        json_ld=json_ld,
        tables=len(soup.find_all("table")),
        forms=len(soup.find_all("form")),
    )
