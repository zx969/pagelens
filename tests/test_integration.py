"""系统集成测试：本地站点 -> 抓取 -> 解析 -> 清洗 -> 分析 -> 图表配置，整条链路跑通。"""

from __future__ import annotations

import json

from core import fetcher
from core.analyzer import build_report
from viz import charts, render


def test_end_to_end_pipeline(site_url):
    crawl = fetcher.crawl_site(site_url, max_pages=2, respect_robots=False, delay=0)
    assert crawl.pages, "至少抓到一个页面"

    report = build_report(crawl)

    # 1) 报告结构完整
    assert report["site"]["domain"] == "127.0.0.1"
    assert report["kpi"]["chars"] > 0
    assert report["kpi"]["pages"] == len(crawl.pages)

    # 2) 派生指标自洽
    assert report["links"]["total"] > 0
    assert abs(sum(item["share"] for item in report["composition"]) - 1) < 0.01
    assert report["funnel"][0]["value"] >= report["funnel"][-1]["value"]

    # 3) 每张图都能拿到合法 option
    for option in (
        charts.composition_donut(report["composition"]),
        charts.tag_bar(report["tag_rank"]),
        charts.funnel_waterfall(report["funnel"]),
        charts.keyword_cloud(report["keywords"]),
        charts.keyword_bar(report["keywords"]),
        charts.link_pie(report["links"]),
        charts.trend_line(report["pages"]),
        charts.health_gauge(report["health"]["score"]),
        charts.health_radar(report["health"]["items"]),
    ):
        payload = json.dumps(option, ensure_ascii=False)
        assert payload.startswith("{") and len(payload) > 50

    # 4) 报告能被完整序列化（下载 JSON 依赖这个）
    dumped = json.dumps(report, ensure_ascii=False)
    assert "keywords" in dumped


def test_report_is_stable_across_repeat_scans(site_url):
    first = build_report(fetcher.crawl_site(site_url, max_pages=1, respect_robots=False))
    second = build_report(fetcher.crawl_site(site_url, max_pages=1, respect_robots=False))
    assert first["kpi"]["chars"] == second["kpi"]["chars"]
    assert first["health"]["score"] == second["health"]["score"]


def test_render_escapes_script_tags():
    raw = {"series": [], "title": {"text": "</script><script>alert(1)</script>"}}
    payload = render._dumps(raw)
    assert "</script>" not in payload
    assert "\\/" in payload


def test_render_template_has_no_placeholders_left():
    """模板占位符必须被全部替换，否则页面会显示成源码。"""
    for token in ("__HEAD__", "__HEIGHT__", "__OPTION__", "__ECHARTS__", "__NEED_WC__"):
        assert token in render._TEMPLATE
