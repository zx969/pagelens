"""分析模块与图表配置单测：报告字段完整性、派生数值自洽、option 可序列化。"""

from __future__ import annotations

import json

import pytest

from core import fetcher
from core.analyzer import analyze, build_report
from viz import charts


@pytest.fixture(scope="module")
def report(site_url):
    crawl = fetcher.crawl_site(site_url, max_pages=2, respect_robots=False, delay=0)
    return build_report(crawl)


def test_report_top_level_keys(report):
    for key in ("site", "kpi", "composition", "keywords", "funnel", "links", "health", "pages", "tag_rank"):
        assert key in report


def test_kpi_is_positive(report):
    kpi = report["kpi"]
    assert kpi["chars"] > 0
    assert kpi["words"] > 0
    assert kpi["links"] >= 3
    assert kpi["images"] >= 3
    assert kpi["pages"] == 2
    assert kpi["bytes_label"].endswith(("B", "KB", "MB"))


def test_composition_sums_to_one(report):
    total_share = sum(item["share"] for item in report["composition"])
    assert total_share == pytest.approx(1.0, abs=0.01)
    names = {item["name"] for item in report["composition"]}
    assert {"文本段落", "链接", "图片", "脚本"} <= names


def test_link_breakdown_consistent(report):
    links = report["links"]
    assert links["total"] == links["internal"] + links["external"] + links["mailto"] + links["anchor"]
    assert links["internal"] >= 2


def test_funnel_decreases(report):
    values = [step["value"] for step in report["funnel"]]
    assert values == sorted(values, reverse=True)
    assert values[-1] > 0


def test_health_score_bounds(report):
    health = report["health"]
    assert 0 <= health["score"] <= 100
    assert health["grade"] in ("优秀", "良好", "待优化", "需要重做")
    assert len(health["items"]) == 7
    assert all(0 <= item["score"] <= 100 for item in health["items"])


def test_pages_and_rhythm(report):
    assert len(report["pages"]) == 2
    assert all(page["chars"] >= 0 for page in report["pages"])
    assert report["rhythm"], "段落节奏数据不应为空"


def test_analyze_accepts_injected_docs(site_url):
    """analyze 是纯函数，可以脱离网络被直接调用。"""
    crawl = fetcher.crawl_site(site_url, max_pages=1, respect_robots=False)
    from core.cleaner import clean_document
    from core.parser import parse_page

    docs = [parse_page(page) for page in crawl.pages]
    cleans = [clean_document(doc, page.html) for doc, page in zip(docs, crawl.pages)]
    data = analyze(crawl, docs, cleans)
    assert data["kpi"]["pages"] == 1


# --------------------------------------------------------------------------- #
# 图表配置
# --------------------------------------------------------------------------- #
def test_all_chart_options_are_json_serializable(report):
    options = [
        charts.composition_donut(report["composition"]),
        charts.tag_bar(report["tag_rank"]),
        charts.funnel_waterfall(report["funnel"]),
        charts.keyword_cloud(report["keywords"]),
        charts.keyword_bar(report["keywords"]),
        charts.link_pie(report["links"]),
        charts.rhythm_line(report["rhythm"]),
        charts.trend_line(report["pages"]),
        charts.health_gauge(report["health"]["score"], report["health"]["grade"]),
        charts.health_radar(report["health"]["items"]),
    ]
    for option in options:
        assert isinstance(option["series"], list) and option["series"]
        assert "tooltip" in option
        json.dumps(option, ensure_ascii=False)  # 不能有不可序列化的对象


def test_waterfall_is_stacked_two_series(report):
    option = charts.funnel_waterfall(report["funnel"])
    first, second = option["series"]
    assert first["stack"] == second["stack"] == "wf"
    assert first["silent"] is True
    assert len(second["data"]) == 5
    assert "formatter" in option["tooltip"]


def test_wordcloud_uses_cloud_series(report):
    option = charts.keyword_cloud(report["keywords"])
    series = option["series"][0]
    assert series["type"] == "wordCloud"
    assert series["data"] and all("name" in row and "value" in row for row in series["data"])


def test_trend_line_carries_pages_payload(report):
    option = charts.trend_line(report["pages"])
    formatter = option["tooltip"]["formatter"]
    # 页面信息被内联进 formatter，函数因此是自包含的（组件 iframe 里没有全局变量可用）
    assert "__pages" not in option
    for page in report["pages"]:
        assert page["url"] in formatter
    assert option["series"][1]["yAxisIndex"] == 1


def test_donut_center_title_matches_total(report):
    option = charts.composition_donut(report["composition"])
    total = sum(item["value"] for item in report["composition"])
    assert option["title"]["text"] == f"{total:,}"


def test_empty_inputs_do_not_crash():
    assert charts.keyword_cloud([])["series"][0]["data"] == []
    assert charts.funnel_waterfall([])["series"][1]["data"] == []
    assert charts.rhythm_line([])["series"][0]["data"] == []
