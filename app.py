"""PageLens · 页镜 —— Streamlit 主程序。

一条链路：输入网址 -> 抓取（可浅爬） -> 解析结构 -> 清洗正文 -> ECharts 成图。
页面视觉（深色玻璃卡片、渐变数字、极细描边）全部由 assets/styles.css 控制，
图表卡片由 viz/render.py 在 iframe 内绘制，两层共用一套配色。
"""

from __future__ import annotations

import base64
import json
from functools import lru_cache
from html import escape as esc
from pathlib import Path

import pandas as pd
import streamlit as st

from core.analyzer import build_report
from core.fetcher import FetchError, crawl_site, normalize_url
from core.summary import build_summary
from viz import charts
from viz.render import render_chart

ROOT = Path(__file__).parent
CSS = ROOT / "assets" / "styles.css"
BRAND_MARK = ROOT / "assets" / "brand" / "favicon-64.png"
HERO_SHOT = ROOT / "assets" / "brand" / "hero-shot.jpg"
DEMO_VIDEO = ROOT / "assets" / "brand" / "pagelens-demo.mp4"

st.set_page_config(
    page_title="页镜 PageLens · 网页结构透视",
    page_icon=str(BRAND_MARK) if BRAND_MARK.exists() else "◍",
    layout="wide",
    initial_sidebar_state="collapsed",
)


# --------------------------------------------------------------------------- #
# 小工具
# --------------------------------------------------------------------------- #
def load_css() -> None:
    if CSS.exists():
        st.markdown(f"<style>{CSS.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)


def fmt_int(value: float | int) -> str:
    return f"{int(value):,}"


@lru_cache(maxsize=1)
def mark_uri() -> str:
    """把品牌标记内联成 data URI，避免 Streamlit 静态资源路径带来的 404。"""
    if not BRAND_MARK.exists():
        return ""
    blob = base64.b64encode(BRAND_MARK.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{blob}"


@lru_cache(maxsize=1)
def hero_shot_uri() -> str:
    """落地页橱窗里的产品截图（JPEG，构建期压缩到 ~80KB），同样内联。"""
    if not HERO_SHOT.exists():
        return ""
    blob = base64.b64encode(HERO_SHOT.read_bytes()).decode("ascii")
    return f"data:image/jpeg;base64,{blob}"


def render_topbar() -> None:
    """所有页面共用的品牌顶栏。"""
    st.markdown(
        f"""
        <div class="ps-topbar">
          <div class="ps-brand">
            <img class="ps-brand-mark" src="{mark_uri()}" alt="PageLens" />
            <span class="ps-brand-name">页镜</span>
            <span class="ps-brand-en">PAGELENS</span>
          </div>
          <div class="ps-brand-meta">
            <span class="ps-ver">v1.0</span>
            <span class="ps-sep">·</span>
            <span>网页结构透视</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def section(number: str, title: str, hint: str = "") -> None:
    st.markdown(
        f'<div class="ps-sec"><span class="num">{number}</span><h3>{title}</h3>'
        f'<span class="rule"></span><span class="hint">{hint}</span></div>',
        unsafe_allow_html=True,
    )


def lead(text: str) -> None:
    st.markdown(f'<p class="ps-lead">{text}</p>', unsafe_allow_html=True)


# 结果页里输入区收窄，把版面让给图表，避免"表单感"压过"产品感"
COMPACT_CSS = """
<style>
  div[data-testid="stTextInput"] input { height: 46px; font-size: 13.5px; border-radius: 12px; }
  div[data-testid="stButton"] > button { height: 46px; border-radius: 12px; font-size: 13.5px; }
  div[data-testid="stExpander"] { margin-top: 2px; }
  .ps-topbar { margin-bottom: 14px; }
</style>
"""


def chip(text: str, tone: str = "") -> str:
    return f'<span class="ps-chip {tone}">{text}</span>'


# --------------------------------------------------------------------------- #
# 落地页
# --------------------------------------------------------------------------- #
def render_hero() -> None:
    st.markdown(
        """
        <div class="ps-hero">
          <span class="ps-eyebrow">Web Intelligence · 网页结构透视</span>
          <h1 class="ps-h1">把任意一个网址<br/><span class="grad">拆成可读的数据</span></h1>
          <p class="ps-sub">
            输入网址，页镜会抓取页面、剔除脚本样式与模板噪音、切词去停用词，
            最后用一组 ECharts 图表告诉你：这个页面到底有多少信息、由什么构成、在讲什么。
          </p>
          <div class="ps-hero-meta">
            <span class="ps-tag">单页 / 站点浅爬</span>
            <span class="ps-tag">遵守 robots.txt</span>
            <span class="ps-tag">不落库 · 不留存</span>
            <span class="ps-tag">jieba 分词 + ECharts 5</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_showcase() -> None:
    """落地页的产品橱窗：浏览器窗框 + 报告首屏截图 + 悬浮指标。"""
    shot = hero_shot_uri()
    if not shot:
        return
    st.markdown(
        f"""
        <div class="ps-showcase">
          <div class="ps-showcase-bar">
            <span class="ps-dot r"></span><span class="ps-dot y"></span><span class="ps-dot g"></span>
            <span class="ps-url">
              <b>zx969-pagelens-app</b>.streamlit.app&nbsp;/&nbsp;?url=python.org&amp;pages=1
            </span>
          </div>
          <div class="ps-showcase-body">
            <img src="{shot}" alt="页镜结构报告示例：KPI、健康度评分与结构图表" />
            <div class="ps-fade"></div>
            <span class="ps-float left"><i class="pulse"></i>HTTP 200 · 67 ms · utf-8</span>
            <span class="ps-float right">健康度 <b>92</b><span class="dim">/ 100 · 优秀</span></span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_demo() -> None:
    """落地页演示区：静音循环自动播放的真实操作录屏。"""
    if not DEMO_VIDEO.exists():
        return
    st.markdown(
        """
        <div class="ps-demo-head">
          <span class="ps-demo-kicker">DEMO · 36s · 真实操作录屏</span>
          <h3>从一个网址，到六段结构报告</h3>
          <p>输入 <code>python.org</code> 后完整走一遍：页面体检、结构解剖、正文提纯、
             词汇链接、阅读节奏与数据明细。视频静音循环，可暂停、拖动进度或全屏观看。</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    with st.container(key="ps-demo"):
        st.video(str(DEMO_VIDEO), autoplay=True, muted=True, loop=True)
    st.markdown(
        """
        <div class="ps-demo-chips">
          <span>01 页面体检</span>
          <span>02 结构解剖</span>
          <span>03 内容提纯</span>
          <span>04 词汇链接</span>
          <span>05 阅读节奏</span>
          <span>06 数据明细</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_landing() -> None:
    render_showcase()
    render_demo()
    st.markdown(
        """
        <div class="ps-steps">
          <div class="ps-step">
            <span class="idx">STEP 01</span>
            <h4>抓取</h4>
            <p>浏览器 UA + 连接复用，自动识别编码，5xx 与超时退避重试；浅爬模式按广度优先
               取同域页面，页面之间留 <code>0.6s</code> 礼貌间隔。</p>
          </div>
          <div class="ps-step">
            <span class="idx">STEP 02</span>
            <h4>清洗</h4>
            <p>先拆脚本样式，再拆导航页脚，去重、切句，<code>jieba</code> 分词后过滤掉
               五百多个中英文停用词，只留下真正承载语义的词。</p>
          </div>
          <div class="ps-step">
            <span class="idx">STEP 03</span>
            <h4>成图</h4>
            <p>结构、体积、词汇、链接、节奏五个维度，八张联动图表，全部使用同一套
               青紫渐变配色与统一的 tooltip 交互。</p>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        '<p class="ps-lead" style="margin-top:26px">可以试试：<code>example.com</code> · '
        "<code>python.org</code> · <code>sspai.com</code>，或者直接粘你最想分析的页面。</p>",
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="ps-footer"><span class="ps-foot-brand">'
        '<img src="' + mark_uri() + '" alt="" /> PAGELENS · 页镜 v1.0</span>'
        "<span>requests · BeautifulSoup · jieba · ECharts 5</span>"
        "<span>58 项单元测试 / 集成测试</span></div>",
        unsafe_allow_html=True,
    )


# --------------------------------------------------------------------------- #
# 结果显示
# --------------------------------------------------------------------------- #
def render_site_bar(site: dict, kpi: dict) -> None:
    initial = (site["domain"] or "?")[:1].upper()
    status_tone = "ok" if site["status"] < 400 else "warn"
    st.markdown(
        f"""
        <div class="ps-site">
          <div class="ps-favicon">{initial}</div>
          <div class="ps-site-body">
            <div class="ps-site-title">{site['title']}</div>
            <div class="ps-site-url">{site['final_url']}</div>
          </div>
          <div class="ps-chips">
            {chip(f"HTTP {site['status']}", status_tone)}
            {chip(f"{site['elapsed_ms']} ms")}
            {chip(f"{site['encoding']}")}
            {chip(f"{kpi['pages']} 页 · {kpi['bytes_label']}")}
            {chip(f"{site['fetched_at']}")}
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpis(kpi: dict, site: dict, links: dict, alt_ok: int) -> None:
    cards = [
        ("有效正文字符", fmt_int(kpi["chars"]), "剔除脚本样式与模板后的正文"),
        ("有效词数", fmt_int(kpi["words"]), f"去重后 {fmt_int(kpi['unique_words'])} 个词"),
        ("链接总数", fmt_int(kpi["links"]), f"站内 {fmt_int(links['internal'])} · 站外 {fmt_int(links['external'])}"),
        ("图片数量", fmt_int(kpi["images"]), f"其中 {alt_ok} 张写了 alt"),
        ("预计阅读", f"{kpi['read_minutes']:g}<small>分钟</small>", "中文 420 字/分 · 英文 220 词/分"),
    ]
    html = "".join(
        f'<div class="ps-kpi"><div class="lab">{label}</div>'
        f'<div class="val">{value}</div><div class="sub">{sub}</div></div>'
        for label, value, sub in cards
    )
    st.markdown(f'<div class="ps-kpis">{html}</div>', unsafe_allow_html=True)


def render_diagnostics(health: dict) -> None:
    rows = []
    for item in health["items"]:
        tone = "" if item["score"] >= 80 else "warn"
        rows.append(
            f'<div class="row"><span class="name">{item["name"]}</span>'
            f'<div class="bar"><i class="{tone}" style="width:{item["score"]}%"></i></div>'
            f'<span class="score">{item["score"]}</span>'
            f'<span class="detail">{item["detail"]}</span></div>'
        )
    st.markdown(
        f'<div class="ps-diag">{"".join(rows)}</div>',
        unsafe_allow_html=True,
    )


def render_summary(summary: dict) -> None:
    """报告顶部的智能概述卡片：结论、定性标签、解读与建议。"""
    if not summary:
        return

    tag_html = "".join(
        f'<span class="ps-sum-tag {esc(tag.get("tone", "neutral"))}">'
        f'<i></i><em>{esc(tag.get("label", ""))}</em>'
        f"<b>{esc(tag.get('value', ''))}</b></span>"
        for tag in summary.get("tags", [])
    )
    paragraph_html = "".join(f"<p>{esc(p)}</p>" for p in summary.get("paragraphs", []))
    tip_html = "".join(f"<li>{esc(tip)}</li>" for tip in summary.get("suggestions", []))

    st.markdown(
        f"""
        <section class="ps-summary">
          <div class="ps-sum-top">
            <span class="ps-sum-badge">✦ 智能概述</span>
            <span class="ps-sum-note">基于本次抓取、清洗与评分指标自动生成</span>
          </div>
          <h3>{esc(summary.get("headline", ""))}</h3>
          <div class="ps-sum-tags">{tag_html}</div>
          <div class="ps-sum-grid">
            <div class="ps-sum-col">
              <div class="ps-sum-col-h">内容解读</div>
              {paragraph_html}
            </div>
            <div class="ps-sum-col ps-sum-tips">
              <div class="ps-sum-col-h">优先建议</div>
              <ul>{tip_html}</ul>
            </div>
          </div>
        </section>
        """,
        unsafe_allow_html=True,
    )


def render_report(data: dict) -> None:
    site, kpi, health = data["site"], data["kpi"], data["health"]
    alt_ok = sum(1 for row in data["tables"]["images"] if row["alt"] != "（缺失）")

    render_site_bar(site, kpi)
    render_kpis(kpi, site, data["links"], alt_ok)
    render_summary(data.get("summary") or build_summary(data))

    # 01 体检
    section("01", "页面体检", "SEO 基础项 · 正文密度 · 无障碍")
    lead(
        f"健康度 {health['score']} 分（{health['grade']}）。评分由 7 项加权而来："
        "标题、描述、H1 层级、图片 alt、正文密度、语言声明与结构化数据。"
    )
    left, right = st.columns([1, 1.65], gap="medium")
    with left:
        render_chart(charts.health_gauge(health["score"], health["grade"]), height=210, title="内容健康度", note=f"{health['score']}/100")
    with right:
        render_diagnostics(health)

    # 02 结构解剖
    section("02", "结构解剖", "页面由什么元素堆出来")
    lead("环形图看元素构成的比例，条形图看最常见的标签——如果 <code>div</code> 高居榜首，说明这份 HTML 的语义化还有提升空间。")
    left, right = st.columns([1.08, 1], gap="medium")
    with left:
        render_chart(
            charts.composition_donut(data["composition"]),
            height=280,
            title="页面元素构成",
            note=f"{kpi['pages']} 页合计",
        )
    with right:
        render_chart(
            charts.tag_bar(data["tag_rank"]),
            height=280,
            title="标签频次 TOP 10",
            note="入口页",
        )

    # 03 内容提纯
    section("03", "内容提纯", "从原始 HTML 到有效正文的损耗")
    lead("瀑布图是清洗流水线的账本：前两步主要移除脚本、样式与导航页脚，随后剥离 HTML 标签、空白标点并去重；末值与顶部“有效正文字符”一致。")
    left, right = st.columns([1.28, 1], gap="medium")
    with left:
        render_chart(charts.funnel_waterfall(data["funnel"]), height=290, title="信息提纯瀑布", note="单位：字符")
    with right:
        if len(data["keywords"]) >= 5:
            render_chart(
                charts.keyword_cloud(data["keywords"]),
                height=290,
                title="关键词云",
                note=f"TOP {min(len(data['keywords']), 70)}",
                wordcloud=True,
            )
        else:
            st.info("页面有效词汇太少，无法生成词云。试试内容更丰富的网址。")

    # 04 词汇与链接
    section("04", "词汇与链接", "它在讲什么，它指向哪里")
    lead("词频榜回答'主题'，链接环形图回答'性质'——内容站内链多，聚合站外链多，营销页锚点密集。")
    left, right = st.columns([1.18, 1], gap="medium")
    with left:
        render_chart(charts.keyword_bar(data["keywords"]), height=280, title="高频词 TOP 10", note="已去停用词")
    with right:
        render_chart(
            charts.link_pie(data["links"]),
            height=280,
            title="链接结构",
            note=f"共 {fmt_int(data['links']['total'])} 条",
        )

    # 05 节奏 / 趋势
    section("05", "阅读节奏", "多页扫描时是站点趋势，单页时是段落节奏")
    if kpi["pages"] > 1:
        lead("横轴是抓取顺序（P1 为入口页），实线为正文字符量，虚线为链接数，用来判断站点各页的信息密度是否均衡。")
        render_chart(charts.trend_line(data["pages"]), height=260, title="站点信息分布", note=f"{kpi['pages']} 个页面")
    else:
        lead("每一根波峰是一段长段落，波动越大说明写作节奏越跳跃；红色虚线是平均段落长度。")
        render_chart(
            charts.rhythm_line(data["rhythm"]),
            height=260,
            title="段落阅读节奏",
            note=f"{len(data['rhythm'])} 段",
        )

    # 06 明细
    section("06", "数据明细", "可以下载，也可以直接核对")
    tabs = st.tabs(["链接明细", "图片明细", "页面清单", "词汇表"])
    with tabs[0]:
        frame = pd.DataFrame(data["tables"]["links"])
        if frame.empty:
            st.caption("没有抓到链接。")
        else:
            st.dataframe(frame, use_container_width=True, height=300)
            st.download_button(
                "下载链接明细 CSV",
                frame.to_csv(index=False).encode("utf-8-sig"),
                file_name="pagelens_links.csv",
                mime="text/csv",
            )
    with tabs[1]:
        frame = pd.DataFrame(data["tables"]["images"])
        if frame.empty:
            st.caption("页面没有图片。")
        else:
            st.dataframe(frame, use_container_width=True, height=300)
    with tabs[2]:
        frame = pd.DataFrame(data["pages"])
        if frame.empty:
            st.caption("没有页面数据。")
        else:
            frame = frame.rename(columns={
                "url": "地址",
                "title": "标题",
                "chars": "正文字符",
                "links": "链接数",
                "images": "图片数",
                "bytes": "HTML 字节",
            })
            st.dataframe(frame, use_container_width=True, height=240)
    with tabs[3]:
        # 分析层为词云输出的是 {"name", "value"}，这里映射回中文列名；
        # 兼容直接给 (词, 次数) 元组列表的情况。
        raw_keywords = data["keywords"]
        if raw_keywords and isinstance(raw_keywords[0], dict):
            frame = pd.DataFrame(raw_keywords).rename(
                columns={"name": "词", "value": "出现次数"}
            )
        else:
            frame = pd.DataFrame(raw_keywords, columns=["词", "出现次数"])
        if frame.empty:
            st.caption("没有提取到关键词。")
        else:
            st.dataframe(frame[["词", "出现次数"]], use_container_width=True, height=300)

    st.download_button(
        "下载完整报告 JSON",
        json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"),
        file_name="pagelens_report.json",
        mime="application/json",
    )

    st.markdown(
        '<div class="ps-footer"><span class="ps-foot-brand">'
        '<img src="' + mark_uri() + '" alt="" /> PAGELENS · 页镜 v1.0</span>'
        "<span>requests · BeautifulSoup · jieba · ECharts 5</span>"
        f'<span>扫描于 {site["fetched_at"]}</span></div>',
        unsafe_allow_html=True,
    )


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #
def run_scan(url: str, max_pages: int, timeout: float, respect_robots: bool) -> dict:
    bar = st.progress(0.0, text="正在建立连接…")

    def on_progress(done: int, total: int, current: str) -> None:
        bar.progress(min(done / max(total, 1), 1.0), text=f"抓取中 {done}/{total} · {current[:70]}")

    crawl = crawl_site(
        url,
        max_pages=max_pages,
        timeout=timeout,
        respect_robots=respect_robots,
        progress=on_progress,
    )
    bar.progress(1.0, text="抓取完成，正在解析结构、清洗正文…")
    data = build_report(crawl)
    bar.empty()
    return data


def main() -> None:
    load_css()
    render_topbar()
    data = st.session_state.get("report")
    if data:
        st.markdown(COMPACT_CSS, unsafe_allow_html=True)
        st.markdown(
            f'<div class="ps-mini"><img src="{mark_uri()}" alt="" />'
            f'<span class="slash">/</span> {data["site"]["domain"]}'
            f'<span class="slash">/</span> 结构报告</div>',
            unsafe_allow_html=True,
        )
    else:
        render_hero()

    col_input, col_button = st.columns([0.78, 0.22], gap="small", vertical_alignment="bottom")
    with col_input:
        url = st.text_input(
            "网址",
            value="",
            placeholder="输入任意网址，例如 https://www.example.com",
            label_visibility="collapsed",
        )
    with col_button:
        clicked = st.button("开始透视", use_container_width=True)

    with st.expander("扫描设置", expanded=False):
        c1, c2, c3 = st.columns(3)
        max_pages = c1.slider("最多抓取页数", 1, 8, 1, help="大于 1 时会在同域内做广度优先浅爬")
        timeout = c2.slider("单页超时（秒）", 5, 40, 15)
        respect_robots = c3.toggle("遵守 robots.txt", value=True)

    if clicked:
        try:
            target = normalize_url(url)
        except ValueError as exc:
            st.warning(str(exc))
        else:
            try:
                data = run_scan(target, max_pages, float(timeout), bool(respect_robots))
            except FetchError as exc:
                st.error(f"抓取失败：{exc}")
                st.caption("可以换一个网址，或在该站点的「扫描设置」里调大超时时间。")
            else:
                st.session_state["report"] = data
                st.rerun()

    # 支持分享链接直接透视：/?url=https://example.com&pages=3
    shared = st.query_params.get("url")
    if shared and not st.session_state.get("report"):
        try:
            shared_pages = min(max(int(st.query_params.get("pages", 1)), 1), 8)
        except (TypeError, ValueError):
            shared_pages = 1
        try:
            data = run_scan(normalize_url(shared), shared_pages, 15.0, True)
        except (ValueError, FetchError) as exc:
            st.warning(f"分享链接里的网址无法抓取：{exc}")
        else:
            st.session_state["report"] = data
            st.rerun()

    data = st.session_state.get("report")
    if data:
        render_report(data)
    else:
        render_landing()

if __name__ == "__main__":
    main()
