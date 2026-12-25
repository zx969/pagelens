"""解析模块单测：标题/描述/层级标题/链接分类/图片/脚本统计。"""

from __future__ import annotations

from core.fetcher import FetchResult
from core.parser import parse_page


def make_result(html: str, url: str = "https://example.com/blog/post") -> FetchResult:
    return FetchResult(
        url=url,
        final_url=url,
        status_code=200,
        html=html,
        encoding="utf-8",
        elapsed=0.12,
        size_bytes=len(html.encode()),
    )


def test_parse_basic_fields(index_html):
    doc = parse_page(make_result(index_html))
    assert doc.title.startswith("PageScope 测试站点")
    assert "单元测试" in doc.description
    assert doc.lang == "zh-CN"
    assert doc.canonical == "https://example.com/"
    assert doc.status_code == 200
    assert doc.elapsed_ms == 120


def test_headings_are_grouped(index_html):
    doc = parse_page(make_result(index_html))
    assert doc.headings["h1"] == ["网页结构分析示例"]
    assert "测试覆盖的能力" in doc.headings["h2"]
    assert doc.heading_total >= 3


def test_links_are_classified(index_html):
    doc = parse_page(make_result(index_html))
    kinds = {link.kind for link in doc.links}
    assert {"internal", "external", "anchor", "mailto"} <= kinds
    assert doc.internal_links >= 2
    assert doc.external_links == 1


def test_images_alt_coverage(index_html):
    doc = parse_page(make_result(index_html))
    assert len(doc.images) == 3
    assert sum(1 for img in doc.images if img.has_alt) == 2
    assert any(img.lazy for img in doc.images)


def test_script_and_style_stats_survive_noise_removal(index_html):
    doc = parse_page(make_result(index_html))
    assert doc.script_count == 3          # 外链脚本 + 内联脚本 + JSON-LD
    assert doc.json_ld == 1
    assert doc.style_count >= 2           # <style> + <link rel=stylesheet>
    assert doc.script_bytes > 0
    assert doc.tag_counts["p"] >= 3


def test_text_excludes_scripts(index_html):
    doc = parse_page(make_result(index_html))
    assert "__DATA__" not in doc.text
    assert "网页结构分析示例" in doc.text


def test_paragraphs_skip_short_noise_and_site_chrome():
    html = (
        "<html><body>"
        "<nav><li>这是导航菜单里的链接文案，不应计入正文段落</li></nav>"
        "<p>短</p>"
        "<p>这是一段足够长的正文段落，用来验证长度过滤逻辑是否生效。</p>"
        "<footer><p>版权所有 © 2026 页镜测试站点，保留所有权利。</p></footer>"
        "</body></html>"
    )
    doc = parse_page(make_result(html))
    assert len(doc.paragraphs) == 1
    assert doc.paragraphs[0].startswith("这是一段")
    joined = "\n".join(doc.paragraphs)
    assert "导航菜单" not in joined
    assert "版权所有" not in joined


def test_empty_page_is_tolerated():
    doc = parse_page(make_result("<html></html>"))
    assert doc.title == ""
    assert doc.links == []
    assert doc.heading_total == 0
