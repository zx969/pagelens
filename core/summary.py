"""智能概述：把结构化报告翻译成一段人能直接读的总评。

不依赖外部大模型或网络请求，所有结论都来自 ``analyzer`` 产出的指标，
因此结果稳定、可离线运行、也可以写单元测试。前端只负责展示这里的字段。
"""

from __future__ import annotations

import statistics
from typing import Any


def _int(value: Any, default: int = 0) -> int:
    """安全转整数，兼容 None / 字符串数字。"""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _ratio(part: float, total: float) -> float:
    return part / total if total else 0.0


def _truncate(text: str, limit: int = 42) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _top_words(keywords: list[Any], limit: int = 5) -> list[str]:
    """兼容 ``{"name", "value"}`` 字典和 ``(词, 次数)`` 元组两种词频结构。"""
    words: list[str] = []
    for item in keywords or []:
        name = item.get("name") if isinstance(item, dict) else (item[0] if item else None)
        if name:
            words.append(str(name))
        if len(words) >= limit:
            break
    return words


def _depth_label(chars: int) -> tuple[str, str]:
    if chars >= 3000:
        return "内容充实", "good"
    if chars >= 1200:
        return "篇幅中等", "neutral"
    if chars >= 400:
        return "内容偏薄", "warn"
    return "有效内容很少", "warn"


def _diversity_label(ttr: float, words: int) -> tuple[str, str]:
    if words < 30:
        return "样本不足", "neutral"
    if ttr >= 0.45:
        return "词汇丰富", "good"
    if ttr >= 0.30:
        return "词汇适中", "neutral"
    return "用词较集中", "warn"


def _link_label(links: dict[str, int]) -> tuple[str, str]:
    total = _int(links.get("total"))
    if total == 0:
        return "几乎无链接", "warn"
    external = _int(links.get("external"))
    internal = _int(links.get("internal"))
    ext_ratio = _ratio(external, total)
    if ext_ratio >= 0.45:
        return "外链开放", "good"
    if _ratio(internal, total) >= 0.7:
        return "站内导航型", "neutral"
    return "内外链均衡", "neutral"


def _rhythm_label(paragraph_lengths: list[int], avg_para: float) -> tuple[str, str]:
    lengths = [_int(x) for x in (paragraph_lengths or []) if _int(x) > 0]
    if len(lengths) >= 6:
        mean = statistics.fmean(lengths)
        cv = statistics.pstdev(lengths) / mean if mean else 0
        if cv >= 0.9:
            return "段落节奏起伏大", "warn"
    if avg_para >= 160:
        return "长段落偏多", "warn"
    if lengths:
        return "段落节奏平稳", "good"
    return "缺少段落数据", "neutral"


def build_summary(data: dict[str, Any]) -> dict[str, Any]:
    """根据完整报告生成概述。

    返回结构：
        headline: 一句话结论
        paragraphs: 2–3 段展开解读
        tags: 四个定性标签（内容厚度 / 词汇 / 链接 / 节奏）
        suggestions: 优先改进建议
    """
    site = data.get("site") or {}
    kpi = data.get("kpi") or {}
    health = data.get("health") or {}
    links = data.get("links") or {}
    stats = data.get("clean_stats") or {}
    keywords = data.get("keywords") or []
    composition = data.get("composition") or []
    funnel = data.get("funnel") or []
    rhythm = data.get("rhythm") or []
    pages = data.get("pages") or []

    title = _truncate(str(site.get("title") or site.get("domain") or "该页面"))
    domain = str(site.get("domain") or "")
    score = _int(health.get("score"))
    grade = str(health.get("grade") or "未评分")
    page_count = max(_int(kpi.get("pages"), 1), 1)

    chars = _int(kpi.get("chars"))
    words = _int(kpi.get("words"))
    unique_words = _int(kpi.get("unique_words"))
    images = _int(kpi.get("images"))
    read_minutes = _float(kpi.get("read_minutes"))
    paragraphs_n = _int(stats.get("paragraphs"))
    sentences_n = _int(stats.get("sentences"))
    avg_para = _float(stats.get("avg_para_len"))
    ttr = _float(stats.get("type_token_ratio"))
    removed_duplicates = _int(data.get("removed_duplicates"))

    topic_words = _top_words(keywords, 5)
    topic = "、".join(topic_words[:3])

    depth_text, depth_tone = _depth_label(chars)
    diversity_text, diversity_tone = _diversity_label(ttr, words)
    link_text, link_tone = _link_label(links)
    rhythm_text, rhythm_tone = _rhythm_label(rhythm, avg_para)

    scope = f"由 {page_count} 个页面组成的站点" if page_count > 1 else "单页"
    topic_clause = f"，话题主要集中在 {topic}" if topic else ""
    headline = (
        f"《{title}》是一个{depth_text}的{scope}：清洗后约 {chars:,} 个有效字符、"
        f"预计阅读 {read_minutes:g} 分钟{topic_clause}；"
        f"内容健康度 {score}/100（{grade}）。"
    )

    paragraphs: list[str] = []

    # 第一段：内容规模与词汇
    scale_parts = [
        f"清洗脚本、样式与重复模板后，保留 {chars:,} 个有效字符、{words:,} 个词",
    ]
    if unique_words:
        scale_parts.append(f"其中去重词汇 {unique_words:,} 个")
    if paragraphs_n:
        scale_parts.append(f"共 {paragraphs_n} 段、{sentences_n} 句")
    scale_sentence = "，".join(scale_parts) + "。"
    if words >= 30:
        if ttr >= 0.45:
            vocab_comment = f"词汇多样性约 {ttr:.2f}，用词较丰富，主题覆盖不单一。"
        elif ttr >= 0.30:
            vocab_comment = f"词汇多样性约 {ttr:.2f}，核心词集中、表达相对收敛。"
        else:
            vocab_comment = f"词汇多样性仅 {ttr:.2f}，高频词重复较明显，可补充同义表达与细节内容。"
    else:
        vocab_comment = "可分析文本较少，词汇指标仅供参考。"
    paragraphs.append(scale_sentence + vocab_comment)

    # 第二段：结构、链接与图片
    structure_bits: list[str] = []
    element_total = sum(_int(item.get("value")) for item in composition if isinstance(item, dict))
    if element_total:
        top_family = max(composition, key=lambda x: _int(x.get("value")))
        share = _ratio(_int(top_family.get("value")), element_total)
        structure_bits.append(
            f"共解析出约 {element_total:,} 个结构元素，占比最高的是"
            f"“{top_family.get('name', '未知')}”（{share:.0%}）"
        )
    total_links = _int(links.get("total"))
    if total_links:
        structure_bits.append(
            f"链接 {total_links} 条（站内 {_int(links.get('internal'))}、"
            f"站外 {_int(links.get('external'))}）"
        )
    if images:
        structure_bits.append(f"图片 {images} 张")
    if structure_bits:
        paragraphs.append("；".join(structure_bits) + "。")

    # 第三段：提纯损耗与阅读节奏
    quality_bits: list[str] = []
    if len(funnel) >= 2:
        raw_len = _int(funnel[0].get("value"))
        effective_len = _int(funnel[-1].get("value"))
        retention = _ratio(effective_len, raw_len)
        if raw_len:
            if retention < 0.05:
                quality_bits.append(
                    f"纯文本约占原始 HTML 体积的 {retention:.1%}；分母包含标签、脚本与样式，"
                    "占比低不一定代表正文少，也可能是页面框架或前端代码较重"
                )
            else:
                quality_bits.append(
                    f"纯文本约占原始 HTML 体积的 {retention:.1%}（分母含标签与脚本），"
                    "清洗账本可在“内容提纯”中查看"
                )
    if avg_para:
        if avg_para >= 160:
            quality_bits.append(f"平均段落约 {avg_para:.0f} 字，长段落偏多，适合增加小标题与分段")
        else:
            quality_bits.append(f"平均段落约 {avg_para:.0f} 字，段落长度较适合屏幕阅读")
    if removed_duplicates >= 5:
        quality_bits.append(f"去重阶段移除了 {removed_duplicates} 段重复文案，模板化内容较多")
    if quality_bits:
        paragraphs.append("；".join(quality_bits) + "。")

    tags = [
        {"label": "内容厚度", "value": depth_text, "tone": depth_tone},
        {"label": "词汇多样性", "value": diversity_text, "tone": diversity_tone},
        {"label": "链接结构", "value": link_text, "tone": link_tone},
        {"label": "阅读节奏", "value": rhythm_text, "tone": rhythm_tone},
    ]

    suggestions: list[str] = []

    # 健康度扣分项本身已经带了可执行的 detail，按分数从低到高取。
    health_items = health.get("items") or []
    weak_items = sorted(
        (item for item in health_items if isinstance(item, dict) and _int(item.get("score")) < 80),
        key=lambda item: (_int(item.get("score")), -_int(item.get("weight"))),
    )
    for item in weak_items[:4]:
        name = str(item.get("name") or "检查项")
        detail = str(item.get("detail") or "").rstrip("。")
        suggestions.append(f"{name}：{detail}。")

    if chars and chars < 800:
        suggestions.append("有效正文偏少，若用于 SEO 或内容汇报，建议补充实质性文字与说明。")
    if removed_duplicates >= 5:
        suggestions.append("重复模块较多，可精简页脚、推广条与重复导航，让主体内容更突出。")
    if avg_para >= 160:
        suggestions.append("长段落较多，建议用小标题、列表和换行拆分，提升扫读效率。")
    if not keywords and chars < 400:
        suggestions.append("未提取到稳定关键词；若页面依赖 JavaScript 渲染，当前静态抓取可能拿不到正文。")

    # 去重并限制条数，避免极端页面刷出一屏建议。
    deduped: list[str] = []
    for tip in suggestions:
        if tip not in deduped:
            deduped.append(tip)
    suggestions = deduped[:6]

    if not suggestions:
        suggestions.append("未发现明显短板，标题、描述、层级与无障碍等基础项整体完整。")

    return {
        "headline": headline,
        "paragraphs": paragraphs,
        "tags": tags,
        "suggestions": suggestions,
        "domain": domain,
        "topic_words": topic_words,
    }
