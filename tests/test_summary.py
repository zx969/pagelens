"""智能概述生成器测试：真实链路、空报告兜底、薄弱页面建议。"""

from __future__ import annotations

from core.analyzer import build_report
from core.fetcher import crawl_site
from core.summary import build_summary


def test_summary_from_real_crawl(site_url):
    report = build_report(crawl_site(site_url, max_pages=1, respect_robots=False, delay=0))
    summary = report["summary"]

    assert summary["headline"]
    assert "健康度" in summary["headline"]
    assert summary["paragraphs"], "至少应有一段内容解读"
    assert len(summary["tags"]) == 4
    assert all({"label", "value", "tone"} <= set(tag) for tag in summary["tags"])
    assert summary["suggestions"]


def test_summary_tolerates_empty_report():
    summary = build_summary({})

    assert "0/100" in summary["headline"]
    assert len(summary["tags"]) == 4
    # 没有任何指标时也要给出可展示的兜底建议，而不是空列表或抛异常。
    assert summary["suggestions"]


def test_summary_flags_thin_content_and_weak_seo():
    data = {
        "site": {"title": "示例页", "domain": "example.com"},
        "kpi": {
            "chars": 120,
            "words": 12,
            "unique_words": 10,
            "images": 0,
            "read_minutes": 0.1,
            "pages": 1,
        },
        "health": {
            "score": 38,
            "grade": "需要重做",
            "items": [
                {"name": "页面标题", "score": 0, "weight": 15, "detail": "缺少 <title>"},
            ],
        },
        "links": {"total": 0, "internal": 0, "external": 0},
        "keywords": [],
        "composition": [],
        "funnel": [],
        "rhythm": [],
        "clean_stats": {"paragraphs": 1, "sentences": 1, "avg_para_len": 120, "type_token_ratio": 0.8},
    }

    summary = build_summary(data)
    tips = "\n".join(summary["suggestions"])

    assert "页面标题" in tips
    assert "正文偏少" in tips
    depth_tag = next(tag for tag in summary["tags"] if tag["label"] == "内容厚度")
    assert depth_tag["tone"] == "warn"
