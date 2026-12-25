"""数据清洗与处理模块。

顺序很重要：先去"机器噪音"（脚本、样式），再去"布局噪音"（导航栏、页脚、Cookie 横幅），
然后去重、切句、分词、去停用词，最后才统计。每一步都记下字符量的变化，
前端那条瀑布图就是这条流水线的账本。
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from dataclasses import dataclass, field

import jieba
from bs4 import BeautifulSoup

from .parser import PageDoc

jieba.setLogLevel(logging.ERROR)

NOISE_SELECTORS = ("script", "style", "noscript", "svg", "template")
BOILERPLATE_SELECTORS = ("nav", "header", "footer", "aside", "form")

# 常见中文停用词 + 网页模板词
STOPWORDS_ZH = set(
    """
    的 了 和 是 在 我 有 就 不 人 都 一 一个 上 也 很 到 说 要 去 你 会 着 没有 看 好 自己 这
    那 这个 那个 我们 你们 他们 她们 它们 他 她 它 而 及 与 或 但 但是 如果 因为 所以 于是
    可以 已经 还是 就是 这样 那样 什么 怎么 为什么 如何 以及 并且 不过 只是 还有 一些 这些
    那些 之后 之前 现在 目前 同时 通过 进行 需要 应该 能够 可能 对于 关于 由于 根据 按照
    其中 其他 另外 每个 各种 非常 更加 比较 一下 一样 时候 地方 方面 问题 内容 情况 方式
    更多 点击 查看 阅读 原文 链接 详情 了解 欢迎 关注 分享 转载 来源 编辑 作者 时间 浏览
    首页 上一页 下一页 上一篇 下一篇 登录 注册 搜索 菜单 导航 网站 页面 用户 我们 大家
    如果 不会 不是 没有 不能 一点 一直 已经 正在 还是 只有 虽然 然而 因此 然后 其实 并且
    the a an and or but if then than that this these those of to in on at for from by with
    is are was were be been being it its as we you they he she i not no so such can will
    would could should may might must do does did have has had does not also more most other
    into over under about after before between during out up down off again further once
    here there when where why how all any both each few some own same too very just now
    """
    .split()
)

SENTENCE_END = re.compile(r"(?<=[。！？!?；;\n])")
CJK = re.compile(r"[\u4e00-\u9fff]")
LATIN_WORD = re.compile(r"[A-Za-z][A-Za-z'-]{2,}")
PUNCT_SPACE = re.compile(r"[\s\W_]+", re.UNICODE)
COOKIE_HINTS = ("cookie", "隐私政策", "使用条款", "接受所有", "同意并继续", "订阅我们")


@dataclass
class CleanResult:
    """清洗后的正文数据与各阶段账本。"""

    text: str = ""
    sentences: list[str] = field(default_factory=list)
    tokens: list[str] = field(default_factory=list)
    keywords: list[tuple[str, int]] = field(default_factory=list)
    funnel: list[dict] = field(default_factory=list)   # [{"name": str, "value": int}]
    stats: dict = field(default_factory=dict)
    paragraph_lengths: list[int] = field(default_factory=list)
    removed_duplicates: int = 0


def collapse_whitespace(text: str) -> str:
    """把连续空白（含换行）压成单个空格，同时清掉零宽字符。"""
    text = text.replace("\u200b", "").replace("\ufeff", "")
    return re.sub(r"\s+", " ", text).strip()


def strip_punctuation(text: str) -> str:
    return PUNCT_SPACE.sub("", text)


def is_boilerplate(text: str) -> bool:
    """判断一段文本是不是模板化的噪音（版权、Cookie、纯导航）。"""
    lowered = text.lower()
    if any(hint in lowered for hint in COOKIE_HINTS):
        return True
    if len(text) < 8 and text.endswith(("|", "»", ">")):
        return True
    return False


def dedupe_paragraphs(paragraphs: list[str]) -> tuple[list[str], int]:
    """按"归一化后的前 60 字"去重，挡掉页面上重复出现的模块文案。"""
    seen: set[str] = set()
    kept: list[str] = []
    for para in paragraphs:
        key = re.sub(r"\s+", "", para).lower()[:60]
        if not key or key in seen:
            continue
        seen.add(key)
        kept.append(para)
    return kept, len(paragraphs) - len(kept)


def split_sentences(text: str) -> list[str]:
    parts = [s.strip() for s in SENTENCE_END.split(text) if s and s.strip()]
    return [s for s in parts if len(strip_punctuation(s)) >= 4]


def tokenize(text: str, min_cjk: int = 2, min_latin: int = 3) -> list[str]:
    """中文用 jieba、英文用正则，合并后统一去停用词、去纯数字、去单字。"""
    tokens: list[str] = []
    for word in jieba.lcut(text):
        word = word.strip().lower()
        if not word or not strip_punctuation(word):
            continue
        if CJK.search(word):
            if len(word) >= min_cjk and word not in STOPWORDS_ZH:
                tokens.append(word)
        elif LATIN_WORD.fullmatch(word):
            if len(word) >= min_latin and word not in STOPWORDS_ZH:
                tokens.append(word)
    return tokens


def keyword_frequency(tokens: list[str], top_n: int = 60) -> list[tuple[str, int]]:
    counter = Counter(tokens)
    return counter.most_common(top_n)


def reading_minutes(cjk_chars: int, latin_words: int = 0, cpm: int = 420, wpm: int = 220) -> float:
    """中文按 420 字/分钟、英文按 220 词/分钟估算阅读时长。"""
    minutes = cjk_chars / cpm + latin_words / wpm
    return round(minutes, 1) if minutes else 0.0


def distill_funnel(html: str, effective_chars: int | None = None) -> list[dict]:
    """量化"从原始 HTML 到有效正文"的每一步损耗。

    ``effective_chars`` 由 ``clean_document`` 传入时，最后一步与 KPI 的
    ``stats["chars"]`` 使用同一结果，避免瀑布图和顶部指标各算各的。
    """
    raw_len = len(html)
    soup = BeautifulSoup(html, "lxml")

    for tag in soup(list(NOISE_SELECTORS)):
        tag.decompose()
    after_noise = len(str(soup))

    for tag in soup(list(BOILERPLATE_SELECTORS)):
        tag.decompose()
    after_boilerplate = len(str(soup))

    visible = collapse_whitespace(soup.get_text(" "))
    after_text = len(visible)
    funnel_effective = len(strip_punctuation(visible))
    if effective_chars is not None:
        # 解析器只保留正文块、清洗还会去重，因此以清洗结果为准；
        # min 仅用于兜底极端 HTML，保证瀑布阶段单调，不改变正常页面数值。
        effective = min(max(int(effective_chars), 0), after_text)
    else:
        effective = funnel_effective

    steps = [
        ("原始 HTML", raw_len),
        ("剔除脚本样式", min(after_noise, raw_len)),
        ("剔除外框与表单", min(after_boilerplate, after_noise)),
        ("提取可见文本", min(after_text, after_boilerplate)),
        ("有效正文", min(effective, after_text)),
    ]
    return [{"name": name, "value": value} for name, value in steps]


def clean_document(doc: PageDoc, html: str = "") -> CleanResult:
    """把 PageDoc 的段落清洗成最终正文 + 分词 + 词频 + 账本。"""
    paragraphs = [collapse_whitespace(p) for p in doc.paragraphs if p]
    paragraphs = [p for p in paragraphs if not is_boilerplate(p)]
    paragraphs, removed = dedupe_paragraphs(paragraphs)

    text = collapse_whitespace(" ".join(paragraphs) if paragraphs else doc.text)
    sentences = split_sentences(text)
    tokens = tokenize(text)
    keywords = keyword_frequency(tokens)

    cjk_chars = len(CJK.findall(text))
    effective_chars = len(strip_punctuation(text))
    words_total = len(tokens)
    unique_words = len({t for t in tokens})
    avg_sentence = round(effective_chars / len(sentences), 1) if sentences else 0.0
    avg_para = round(effective_chars / len(paragraphs), 1) if paragraphs else 0.0

    stats = {
        "chars": effective_chars,
        "visible_chars": len(text),
        "cjk_chars": cjk_chars,
        "words": words_total,
        "unique_words": unique_words,
        "sentences": len(sentences),
        "paragraphs": len(paragraphs),
        "avg_sentence_len": avg_sentence,
        "avg_para_len": avg_para,
        "read_minutes": reading_minutes(cjk_chars, len(LATIN_WORD.findall(text))),
        "type_token_ratio": round(unique_words / words_total, 3) if words_total else 0.0,
    }

    funnel = distill_funnel(html, effective_chars) if html else []
    paragraph_lengths = [len(strip_punctuation(p)) for p in paragraphs][:80]

    return CleanResult(
        text=text,
        sentences=sentences,
        tokens=tokens,
        keywords=keywords,
        funnel=funnel,
        stats=stats,
        paragraph_lengths=paragraph_lengths,
        removed_duplicates=removed,
    )
