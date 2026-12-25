"""清洗模块单测：空白折叠、去重、切句、分词、停用词过滤、提纯账本。"""

from __future__ import annotations

from core.cleaner import (
    clean_document,
    collapse_whitespace,
    dedupe_paragraphs,
    distill_funnel,
    is_boilerplate,
    keyword_frequency,
    split_sentences,
    strip_punctuation,
    tokenize,
)
from core.fetcher import FetchResult
from core.parser import parse_page


def test_collapse_whitespace():
    assert collapse_whitespace("  你好 \n\t 世界  ") == "你好 世界"
    assert collapse_whitespace("a\u200bb") == "ab"


def test_strip_punctuation_keeps_cjk_and_latin():
    assert strip_punctuation("你好，world！ 2026") == "你好world2026"


def test_dedupe_paragraphs_removes_repeats():
    paragraphs = ["首页 导航 首页 导航", "首页 导航 首页 导航", "这是唯一的正文段落内容"]
    kept, removed = dedupe_paragraphs(paragraphs)
    assert removed == 1
    assert len(kept) == 2


def test_is_boilerplate_flags_cookie_banner():
    assert is_boilerplate("本网站使用 Cookie 以改善体验，继续浏览即表示同意")
    assert not is_boilerplate("这是一段真实的正文内容，讲述网页结构分析的做法。")


def test_split_sentences_handles_cjk_punctuation():
    sentences = split_sentences("这是第一句完整的话。这是第二句完整的话！这是第三句完整的话？")
    assert len(sentences) == 3
    assert sentences[0].endswith("。")


def test_tokenize_filters_stopwords_and_single_chars():
    tokens = tokenize("我们的网页结构分析需要处理 noise the page and content")
    assert any(word in tokens for word in ("网页", "网页结构", "结构"))
    assert "分析" in tokens
    assert "我们" not in tokens       # 停用词
    assert "的" not in tokens
    assert "and" not in tokens
    assert "page" in tokens


def test_keyword_frequency_sorted_desc():
    top = keyword_frequency(["分析", "分析", "网页", "结构", "分析"], top_n=3)
    assert top[0] == ("分析", 3)
    assert len(top) == 3


def test_distill_funnel_is_monotonic():
    html = "<html><head><style>.a{color:red}</style><script>var a=1;</script></head>" \
           "<body><nav>导航</nav><p>正文内容在这里。</p><footer>页脚</footer></body></html>"
    steps = distill_funnel(html)
    values = [step["value"] for step in steps]
    assert len(steps) == 5
    assert values == sorted(values, reverse=True), "每一步的字符量必须单调递减"
    assert values[-1] > 0


def test_clean_document_stats(index_html):
    result = FetchResult(
        url="https://example.com/",
        final_url="https://example.com/",
        status_code=200,
        html=index_html,
        encoding="utf-8",
        elapsed=0.2,
        size_bytes=len(index_html.encode()),
    )
    doc = parse_page(result)
    clean = clean_document(doc, index_html)

    assert clean.stats["chars"] > 100
    assert clean.stats["words"] > 10
    assert clean.stats["sentences"] >= 3
    assert 0 < clean.stats["type_token_ratio"] <= 1
    assert clean.stats["read_minutes"] > 0
    assert clean.funnel and len(clean.funnel) == 5
    assert clean.funnel[-1]["value"] == clean.stats["chars"]
    assert clean.keywords
    assert all(word not in ("的", "the") for word, _ in clean.keywords)
