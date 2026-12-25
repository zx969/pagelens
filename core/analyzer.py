"""分析模块：把解析结果 + 清洗结果汇总成一份可以直接喂给图表的报告。

报告是一棵纯字典，前端（app.py）和图表层（viz/charts.py）都只依赖它的键名，
这样爬虫、清洗、可视化三块可以各自演进、各自单测。
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from typing import Iterable

from .cleaner import CleanResult
from .fetcher import CrawlReport
from .parser import PageDoc
from .summary import build_summary

ELEMENT_FAMILIES = [
    ("文本段落", ("p", "li", "blockquote", "pre", "dd", "figcaption")),
    ("链接", ("a",)),
    ("图片", ("img", "picture", "source", "video")),
    ("脚本", ("script",)),
    ("样式", ("style", "link")),
    ("标题", ("h1", "h2", "h3", "h4", "h5", "h6")),
    ("表格与表单", ("table", "form", "input", "select", "textarea")),
]


def _bytes_fmt(num: int) -> str:
    for unit in ("B", "KB", "MB"):
        if num < 1024:
            return f"{num:.0f} {unit}" if unit == "B" else f"{num:.1f} {unit}"
        num /= 1024
    return f"{num:.1f} GB"


def _composition(docs: list[PageDoc]) -> list[dict]:
    merged: Counter = Counter()
    for doc in docs:
        for _label, tags in ELEMENT_FAMILIES:
            for tag in tags:
                merged[_label] += doc.tag_counts.get(tag, 0)
    total = sum(merged.values())
    return [
        {"name": label, "value": merged[label], "share": round(merged[label] / total, 4) if total else 0}
        for label in (label for label, _ in ELEMENT_FAMILIES)
        if merged[label]
    ]


def _merge_keywords(cleans: Iterable[CleanResult], top_n: int = 60) -> list[dict]:
    counter: Counter = Counter()
    for clean in cleans:
        counter.update(dict(clean.keywords))
    return [{"name": word, "value": count} for word, count in counter.most_common(top_n)]


def _link_breakdown(docs: list[PageDoc]) -> dict:
    kinds: Counter = Counter()
    for doc in docs:
        kinds.update(link.kind for link in doc.links)
    return {
        "internal": kinds["internal"],
        "external": kinds["external"],
        "mailto": kinds["mailto"],
        "anchor": kinds["anchor"],
        "total": sum(kinds.values()),
    }


def _health(doc: PageDoc, clean: CleanResult) -> dict:
    """一个轻量的"内容健康度"打分：SEO 基础项 + 正文密度 + 无障碍。"""
    items: list[dict] = []

    def add(name: str, score: int, weight: int, detail: str) -> None:
        items.append({"name": name, "score": score, "weight": weight, "detail": detail})

    title_len = len(doc.title)
    if 10 <= title_len <= 40:
        add("页面标题", 100, 15, f"{title_len} 字，长度合适")
    elif title_len:
        add("页面标题", 60, 15, f"{title_len} 字，建议控制在 10–40 字")
    else:
        add("页面标题", 0, 15, "缺少 <title>，搜索引擎无法识别主题")

    desc_len = len(doc.description)
    if 40 <= desc_len <= 200:
        add("元描述", 100, 10, f"{desc_len} 字")
    elif desc_len:
        add("元描述", 65, 10, f"{desc_len} 字，建议 40–200 字")
    else:
        add("元描述", 0, 10, "缺少 meta description")

    h1_count = len(doc.headings.get("h1", []))
    h2_count = len(doc.headings.get("h2", []))
    if h1_count == 1:
        add("标题层级", 100 if h2_count else 80, 15, f"1 个 H1 / {h2_count} 个 H2")
    elif h1_count > 1:
        add("标题层级", 55, 15, f"{h1_count} 个 H1，建议只保留一个")
    else:
        add("标题层级", 20, 15, "没有 H1，页面缺少主标题")

    total_img = len(doc.images)
    with_alt = sum(1 for img in doc.images if img.has_alt)
    alt_ratio = with_alt / total_img if total_img else 1.0
    add(
        "图片无障碍",
        100 if alt_ratio >= 0.9 else (70 if alt_ratio >= 0.6 else 35),
        15,
        f"{with_alt}/{total_img} 张图片带 alt" if total_img else "页面没有图片，默认达标",
    )

    density = clean.stats.get("chars", 0) / max(doc.html_bytes, 1)
    add(
        "正文密度",
        100 if density >= 0.08 else (75 if density >= 0.03 else 40),
        20,
        f"有效正文占 HTML {density:.1%}",
    )

    add(
        "语言声明",
        100 if doc.lang else 55,
        5,
        f"lang = {doc.lang}" if doc.lang else "缺少 html lang 属性",
    )

    add(
        "结构化信息",
        100 if doc.json_ld else (80 if doc.tables else 60),
        10,
        f"{doc.json_ld} 段 JSON-LD" if doc.json_ld else ("有表格结构" if doc.tables else "没有结构化数据"),
    )

    total_weight = sum(item["weight"] for item in items)
    score = round(sum(item["score"] * item["weight"] for item in items) / total_weight)
    return {
        "score": score,
        "grade": "优秀" if score >= 85 else ("良好" if score >= 70 else ("待优化" if score >= 55 else "需要重做")),
        "items": items,
    }


def analyze(report: CrawlReport, docs: list[PageDoc], cleans: list[CleanResult]) -> dict:
    """汇总成最终报告字典。``docs`` 与 ``cleans`` 一一对应，第一个是入口页。"""
    root = docs[0]
    root_clean = cleans[0]
    now = datetime.now()

    kpi = {
        "chars": sum(c.stats["chars"] for c in cleans),
        "words": sum(c.stats["words"] for c in cleans),
        "unique_words": len({token for clean in cleans for token in clean.tokens}),
        "links": sum(len(d.links) for d in docs),
        "images": sum(len(d.images) for d in docs),
        "headings": sum(d.heading_total for d in docs),
        "sentences": sum(c.stats["sentences"] for c in cleans),
        "read_minutes": round(sum(c.stats["read_minutes"] for c in cleans), 1),
        "bytes": report.total_bytes,
        "bytes_label": _bytes_fmt(report.total_bytes),
        "pages": len(docs),
    }

    rhythm_source = max(zip(docs, cleans), key=lambda pair: pair[1].stats["chars"])
    keywords = _merge_keywords(cleans)

    link_rows = [
        {"来源": d.final_url, "链接文字": link.text or "（无文字）", "类型": link.kind, "地址": link.href}
        for d in docs
        for link in d.links
    ][:200]

    image_rows = [
        {"来源": d.final_url, "图片地址": img.src, "alt": img.alt or "（缺失）", "是否懒加载": "是" if img.lazy else "否"}
        for d in docs
        for img in d.images
    ][:200]

    result = {
        "site": {
            "url": root.url,
            "final_url": root.final_url,
            "domain": root.domain,
            "title": root.title or "（无标题）",
            "description": root.description or "（无描述）",
            "lang": root.lang or "未声明",
            "status": root.status_code,
            "elapsed_ms": root.elapsed_ms,
            "encoding": root.encoding,
            "fetched_at": now.strftime("%Y-%m-%d %H:%M:%S"),
            "canonical": root.canonical,
        },
        "kpi": kpi,
        "composition": _composition(docs),
        "keywords": keywords,
        "funnel": root_clean.funnel,
        "rhythm": rhythm_source[1].paragraph_lengths,
        "rhythm_url": rhythm_source[0].final_url,
        "links": _link_breakdown(docs),
        "health": _health(root, root_clean),
        "pages": [
            {
                "url": d.final_url,
                "title": d.title or d.final_url,
                "chars": c.stats["chars"],
                "links": len(d.links),
                "images": len(d.images),
                "bytes": d.html_bytes,
            }
            for d, c in zip(docs, cleans)
        ],
        "tag_rank": [{"name": tag, "value": count} for tag, count in root.tag_counts.most_common(12)],
        "tables": {"links": link_rows, "images": image_rows},
        "clean_stats": root_clean.stats,
        "removed_duplicates": root_clean.removed_duplicates,
    }
    result["summary"] = build_summary(result)
    return result


def build_report(report: CrawlReport) -> dict:
    """``fetcher.CrawlReport`` -> 完整报告。解析器/清洗器都在这里被串起来。"""
    from .cleaner import clean_document
    from .parser import parse_page

    docs = [parse_page(page) for page in report.pages]
    cleans = [clean_document(doc, page.html) for doc, page in zip(docs, report.pages)]
    return analyze(report, docs, cleans)
