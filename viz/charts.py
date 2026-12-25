"""ECharts 配置层：每个函数只返回 option 字典，不碰 Streamlit。

约定
----
* 颜色统一走 ``PALETTE``，标题、轴、tooltip 统一走 ``BASE``，保证八张图是一套视觉语言。
* 需要函数的地方（tooltip formatter、文字随机色）用 ``fn:`` 前缀写字符串。
  渲染层有两条通道：``streamlit-echarts`` 会把 ``fn:`` 转成 JsCode 占位符，内置通道
  会在浏览器端 ``revive`` 成真函数——因此这些函数**必须自包含**，不能引用外部的
  ``ChartScope`` 之类的全局变量（组件 iframe 里没有它）。
"""

from __future__ import annotations

import json
from typing import Iterable, Sequence

PALETTE = ["#5EEAD4", "#8B93FF", "#FF7AB6", "#FFC46B", "#59C2FF", "#B78CFF", "#7CE38B", "#FF9F6B"]

FONT = '"Inter","HarmonyOS Sans SC","PingFang SC","Microsoft YaHei",system-ui,sans-serif'

INK = "#E9EDF7"
MUTED = "#8A93A8"
FAINT = "#6E7A91"
GRID_LINE = "rgba(255,255,255,.06)"

# 数字缩写（亿/万），内联进每段 JS，保证函数自包含
FMT_JS = (
    "var f=function(n){n=Number(n)||0;"
    "if(n>=1e8)return (n/1e8).toFixed(2)+' 亿';"
    "if(n>=1e4)return (n/1e4).toFixed(2)+' 万';"
    "return String(n);};"
)

TOOLTIP = {
    "trigger": "item",
    "backgroundColor": "rgba(10,14,24,.94)",
    "borderColor": "rgba(255,255,255,.12)",
    "borderWidth": 1,
    "padding": [10, 14],
    "textStyle": {"color": INK, "fontSize": 12, "fontFamily": FONT},
    "extraCssText": "border-radius:12px;box-shadow:0 20px 48px -24px rgba(0,0,0,.95);backdrop-filter:blur(14px);",
    "confine": True,
}

BASE = {
    "backgroundColor": "transparent",
    "textStyle": {"fontFamily": FONT, "color": MUTED},
    "color": PALETTE,
    "animationDuration": 780,
    "animationEasing": "cubicOut",
    "tooltip": TOOLTIP,
}


def _grad(c1: str, c2: str, horizontal: bool = False) -> dict:
    """渐变用 ECharts 的"纯对象"写法，而不是 ``new echarts.graphic.LinearGradient``。

    纯对象可以被 JSON 原样传递，两条渲染通道（streamlit-echarts / 内置 iframe）
    都能正确解析；写成 JS 表达式时只有内置通道能用，组件通道会退化成白色。
    """
    return {
        "type": "linear",
        "x": 0,
        "y": 0,
        "x2": 1 if horizontal else 0,
        "y2": 0 if horizontal else 1,
        "colorStops": [
            {"offset": 0, "color": c1},
            {"offset": 1, "color": c2},
        ],
    }


def _axis_label(size: int = 11) -> dict:
    return {"color": MUTED, "fontSize": size, "fontFamily": FONT}


def _split_line() -> dict:
    return {"show": True, "lineStyle": {"color": GRID_LINE, "type": "dashed"}}


def _base(**overrides) -> dict:
    option = {
        "backgroundColor": "transparent",
        "textStyle": dict(BASE["textStyle"]),
        "color": list(PALETTE),
        "animationDuration": BASE["animationDuration"],
        "animationEasing": BASE["animationEasing"],
        "tooltip": dict(TOOLTIP),
    }
    option.update(overrides)
    return option


# --------------------------------------------------------------------------- #
# 01 结构解剖
# --------------------------------------------------------------------------- #
def composition_donut(items: Sequence[dict], total_label: str = "页面元素") -> dict:
    """页面元素构成：文本块、链接、图片、脚本、样式各占多少。"""
    total = sum(item["value"] for item in items)
    return _base(
        tooltip={
            **TOOLTIP,
            "formatter": "fn:function(p){return '<b style=\"color:#fff\">'+p.name+'</b><br/>数量 '+p.value"
            " + ' 个<br/>占全部元素 '+p.percent+'%';}",
        },
        title={
            "text": f"{total:,}",
            "subtext": total_label,
            "left": "center",
            "top": "32%",
            "textAlign": "center",
            "textStyle": {"color": INK, "fontSize": 28, "fontWeight": 600, "fontFamily": FONT},
            "subtextStyle": {"color": FAINT, "fontSize": 11, "fontFamily": FONT},
        },
        legend={
            "bottom": 0,
            "left": "center",
            "icon": "circle",
            "itemWidth": 7,
            "itemHeight": 7,
            "itemGap": 14,
            "textStyle": {"color": MUTED, "fontSize": 11, "fontFamily": FONT},
            "data": [item["name"] for item in items],
        },
        series=[
            {
                "name": total_label,
                "type": "pie",
                "radius": ["54%", "74%"],
                "center": ["50%", "44%"],
                "avoidLabelOverlap": True,
                "padAngle": 2,
                "itemStyle": {"borderColor": "rgba(8,11,20,.92)", "borderWidth": 3, "borderRadius": 7},
                "label": {"show": False},
                "labelLine": {"show": False},
                "emphasis": {
                    "scale": True,
                    "scaleSize": 7,
                    "itemStyle": {"shadowBlur": 26, "shadowColor": "rgba(94,234,212,.5)"},
                },
                "data": [{"name": item["name"], "value": item["value"]} for item in items],
            }
        ],
    )


def tag_bar(items: Sequence[dict], limit: int = 10) -> dict:
    """标签频次：这个页面是靠 div 堆出来的，还是真的用了语义标签。"""
    rows = list(items)[:limit][::-1]
    names = [row["name"] for row in rows]
    values = [row["value"] for row in rows]
    return _base(
        grid={"left": 4, "right": 44, "top": 8, "bottom": 4, "containLabel": True},
        tooltip={
            **TOOLTIP,
            "formatter": "fn:function(p){return '<b style=\"color:#fff\">&lt;'+p.name+'&gt;</b><br/>出现 '+p.value+' 次';}",
        },
        xAxis={"type": "value", "show": False, "splitLine": {"show": False}},
        yAxis={
            "type": "category",
            "data": names,
            "axisTick": {"show": False},
            "axisLine": {"show": False},
            "axisLabel": {**_axis_label(11), "formatter": "fn:function(v){return '<'+v+'>';}"},
        },
        series=[
            {
                "type": "bar",
                "data": values,
                "barWidth": 9,
                "itemStyle": {
                    "borderRadius": [0, 6, 6, 0],
                    "color": _grad(PALETTE[0], "rgba(94,234,212,.25)", horizontal=True),
                },
                "label": {
                    "show": True,
                    "position": "right",
                    "distance": 8,
                    "color": FAINT,
                    "fontSize": 10.5,
                    "fontFamily": FONT,
                },
                "emphasis": {"itemStyle": {"color": PALETTE[1]}},
            }
        ],
    )


# --------------------------------------------------------------------------- #
# 02 内容提纯
# --------------------------------------------------------------------------- #
def _compact(num: int) -> str:
    if num >= 10000:
        return f"{num / 10000:.2f}万"
    if num >= 1000:
        return f"{num / 1000:.1f}k"
    return f"{num:,}"


def funnel_waterfall(steps: Sequence[dict]) -> dict:
    """瀑布图：原始 HTML 一路"脱水"成有效正文，每一步损耗多少字符。"""
    names = [step["name"] for step in steps]
    values = [step["value"] for step in steps]

    bases, deltas, colors, labels = [], [], [], []
    for index, value in enumerate(values):
        if index == 0 or index == len(values) - 1:
            bases.append(0)
            deltas.append(value)
            colors.append(PALETTE[1] if index == 0 else PALETTE[0])
            labels.append(_compact(value))
        else:
            drop = max(values[index - 1] - value, 0)
            bases.append(value)
            deltas.append(drop)
            colors.append(PALETTE[2])
            labels.append(f"−{_compact(drop)}")

    total = values[-1] if values else 0
    cuts = [0] + [max(values[i - 1] - values[i], 0) for i in range(1, len(values))]
    return _base(
        grid={"left": 10, "right": 14, "top": 30, "bottom": 6, "containLabel": True},
        tooltip={
            **TOOLTIP,
            "formatter": "fn:function(p){var b=p.data;" + FMT_JS +
            "return '<b style=\"color:#fff\">'+b.name+'</b><br/>该步剩余 '+f(b.raw)+"
            "' 字符<br/>该步剔除 '+f(b.cut)+' 字符';}",
        },
        xAxis={
            "type": "category",
            "data": names,
            "axisTick": {"show": False},
            "axisLine": {"lineStyle": {"color": "rgba(255,255,255,.1)"}},
            "axisLabel": {**_axis_label(10.5), "interval": 0, "lineHeight": 15},
        },
        yAxis={
            "type": "value",
            "splitLine": _split_line(),
            "axisLabel": {
                **_axis_label(10),
                "formatter": "fn:function(v){" + FMT_JS + "return f(v);}",
            },
        },
        series=[
            {
                "name": "底座",
                "type": "bar",
                "stack": "wf",
                "barWidth": 30,
                "itemStyle": {"color": "transparent"},
                "emphasis": {"itemStyle": {"color": "transparent"}},
                "silent": True,
                "data": [
                    {"value": base, "name": name, "raw": value, "cut": cut}
                    for base, name, value, cut in zip(bases, names, values, cuts)
                ],
                "tooltip": {"show": False},
            },
            {
                "name": "变化量",
                "type": "bar",
                "stack": "wf",
                "barWidth": 30,
                "data": [
                    {
                        "value": delta,
                        "name": name,
                        "raw": value,
                        "cut": cut,
                        "itemStyle": {"color": color, "borderRadius": [4, 4, 0, 0]},
                        "label": {
                            "show": True,
                            "position": "top",
                            "color": MUTED,
                            "fontSize": 10,
                            "fontFamily": FONT,
                            "formatter": label,
                        },
                    }
                    for delta, color, label, name, value, cut in zip(deltas, colors, labels, names, values, cuts)
                ],
            },
        ],
        graphic=[
            {
                "type": "text",
                "right": 6,
                "top": 2,
                "style": {
                    "text": f"最终留存 {total:,} 字符",
                    "fill": PALETTE[0],
                    "font": f"500 11px {FONT}",
                },
            }
        ],
    )


def keyword_cloud(keywords: Sequence[dict], limit: int = 70) -> dict:
    rows = [row for row in keywords if row["value"] > 1][:limit] or list(keywords)[:20]
    data = [
        {
            "name": row["name"],
            "value": row["value"],
            # 逐词上色：权重越高越靠青色，长尾词退到紫/粉，避免随机色造成的杂乱
            "textStyle": {"color": PALETTE[min(index * len(PALETTE) // max(len(rows), 1), len(PALETTE) - 1)]},
        }
        for index, row in enumerate(rows)
    ]
    return _base(
        tooltip={
            **TOOLTIP,
            "formatter": "fn:function(p){return '<b style=\"color:#fff\">'+p.name+'</b> · '+p.value+' 次';}",
        },
        series=[
            {
                # 注意：echarts-wordcloud 注册的系列名是大小写敏感的 "wordCloud"
                "type": "wordCloud",
                "shape": "circle",
                "left": "center",
                "top": "center",
                "width": "96%",
                "height": "96%",
                "sizeRange": [12, 44],
                "rotationRange": [0, 0],
                "gridSize": 7,
                "drawOutOfBound": False,
                "textStyle": {"fontFamily": FONT, "fontWeight": 600},
                "emphasis": {
                    "textStyle": {"textShadowBlur": 16, "textShadowColor": "rgba(94,234,212,.55)"}
                },
                "data": data,
            }
        ],
    )


# --------------------------------------------------------------------------- #
# 03 词汇与链接
# --------------------------------------------------------------------------- #
def keyword_bar(keywords: Sequence[dict], limit: int = 10) -> dict:
    rows = list(keywords)[:limit]
    names = [row["name"] for row in rows]
    values = [row["value"] for row in rows]
    peak = max(values) if values else 1
    return _base(
        grid={"left": 6, "right": 10, "top": 22, "bottom": 6, "containLabel": True},
        tooltip={
            **TOOLTIP,
            "formatter": "fn:function(p){return '<b style=\"color:#fff\">'+p.name+'</b><br/>出现 '+p.value"
            " + ' 次 · 占榜单 '+Math.round(p.value/'+str(peak)+'*100)+'%';}",
        },
        xAxis={
            "type": "category",
            "data": names,
            "axisTick": {"show": False},
            "axisLine": {"lineStyle": {"color": "rgba(255,255,255,.1)"}},
            "axisLabel": {
                **_axis_label(10.5),
                "interval": 0,
                "rotate": 0,
                "hideOverlap": True,
                "formatter": "fn:function(v){return v.length>6?v.slice(0,6)+'…':v;}",
            },
        },
        yAxis={"type": "value", "splitLine": _split_line(), "axisLabel": _axis_label(10)},
        series=[
            {
                "type": "bar",
                "data": values,
                "barWidth": "46%",
                "itemStyle": {
                    "borderRadius": [7, 7, 0, 0],
                    "color": _grad(PALETTE[0], "rgba(139,147,255,.18)"),
                },
                "emphasis": {"itemStyle": {"color": _grad("#FFFFFF", PALETTE[0])}},
                "label": {
                    "show": True,
                    "position": "top",
                    "color": FAINT,
                    "fontSize": 10,
                    "fontFamily": FONT,
                },
            }
        ],
    )


def link_pie(breakdown: dict) -> dict:
    labels = {"internal": "站内链接", "external": "站外链接", "anchor": "页内锚点", "mailto": "邮件链接"}
    data = [
        {"name": labels[key], "value": breakdown.get(key, 0)}
        for key in ("internal", "external", "anchor", "mailto")
        if breakdown.get(key)
    ]
    return _base(
        tooltip={
            **TOOLTIP,
            "formatter": "fn:function(p){return '<b style=\"color:#fff\">'+p.name+'</b><br/>'+p.value"
            " + ' 条 · '+p.percent+'%';}",
        },
        legend={
            "bottom": 0,
            "left": "center",
            "icon": "circle",
            "itemWidth": 7,
            "itemHeight": 7,
            "itemGap": 14,
            "textStyle": {"color": MUTED, "fontSize": 11, "fontFamily": FONT},
        },
        series=[
            {
                "type": "pie",
                "radius": ["42%", "68%"],
                "center": ["50%", "46%"],
                "padAngle": 2,
                "itemStyle": {"borderColor": "rgba(8,11,20,.92)", "borderWidth": 3, "borderRadius": 7},
                "label": {
                    "color": MUTED,
                    "fontSize": 11,
                    "fontFamily": FONT,
                    "formatter": "{b}\n{d}%",
                    "lineHeight": 16,
                },
                "labelLine": {"length": 8, "length2": 6, "lineStyle": {"color": "rgba(255,255,255,.18)"}},
                "emphasis": {"scale": True, "scaleSize": 6},
                "data": data,
            }
        ],
    )


# --------------------------------------------------------------------------- #
# 04 阅读节奏 / 站点趋势
# --------------------------------------------------------------------------- #
def rhythm_line(lengths: Sequence[int]) -> dict:
    values = list(lengths)[:60]
    avg = round(sum(values) / len(values), 1) if values else 0
    step = max(len(values) // 10, 1)
    return _base(
        grid={"left": 8, "right": 18, "top": 26, "bottom": 6, "containLabel": True},
        tooltip={
            **TOOLTIP,
            "trigger": "axis",
            "axisPointer": {"type": "line", "lineStyle": {"color": "rgba(94,234,212,.35)"}},
            "formatter": "fn:function(ps){var p=ps[0];return '第 '+(p.dataIndex+1)+' 段 · '+p.value+' 字';}",
        },
        xAxis={
            "type": "category",
            "boundaryGap": False,
            "data": [str(i + 1) for i in range(len(values))],
            "axisLine": {"lineStyle": {"color": "rgba(255,255,255,.1)"}},
            "axisTick": {"show": False},
            "axisLabel": {**_axis_label(10), "interval": step - 1},
        },
        yAxis={"type": "value", "splitLine": _split_line(), "axisLabel": _axis_label(10)},
        series=[
            {
                "name": "段落字数",
                "type": "line",
                "smooth": True,
                "symbol": "circle",
                "symbolSize": 5,
                "showSymbol": False,
                "lineStyle": {"width": 2.4, "color": PALETTE[0], "shadowBlur": 14, "shadowColor": "rgba(94,234,212,.45)"},
                "itemStyle": {"color": PALETTE[0]},
                "areaStyle": {"color": _grad("rgba(94,234,212,.32)", "rgba(94,234,212,0)")},
                "markLine": {
                    "silent": True,
                    "symbol": "none",
                    "label": {
                        "formatter": f"平均 {avg:g} 字",
                        "color": PALETTE[2],
                        "fontSize": 10,
                        "fontFamily": FONT,
                        "position": "insideEndTop",
                    },
                    "lineStyle": {"color": PALETTE[2], "type": "dashed", "width": 1},
                    "data": [{"yAxis": avg}],
                },
                "data": values,
            }
        ],
    )


def trend_line(pages: Sequence[dict]) -> dict:
    labels = [f"P{i + 1}" for i in range(len(pages))]
    chars = [page["chars"] for page in pages]
    links = [page["links"] for page in pages]
    # 页面信息直接内联进 JS，避免依赖 iframe 里的全局变量
    pages_js = json.dumps(
        [
            {"title": page["title"], "url": page["url"], "chars": page["chars"], "links": page["links"]}
            for page in pages
        ],
        ensure_ascii=False,
    )
    return _base(
        grid={"left": 10, "right": 22, "top": 34, "bottom": 6, "containLabel": True},
        tooltip={
            **TOOLTIP,
            "trigger": "axis",
            "axisPointer": {"type": "line", "lineStyle": {"color": "rgba(94,234,212,.35)"}},
            "formatter": "fn:function(ps){var P=" + pages_js + ";var i=ps[0].dataIndex;var p=P[i];"
            "return '<b style=\"color:#fff\">'+p.title+'</b><br/>'+p.url+'<br/>正文 '+p.chars"
            " + ' 字符 · 链接 '+p.links+' 个';}",
        },
        legend={
            "top": 0,
            "right": 0,
            "icon": "roundRect",
            "itemWidth": 10,
            "itemHeight": 4,
            "textStyle": {"color": MUTED, "fontSize": 11, "fontFamily": FONT},
        },
        xAxis={
            "type": "category",
            "boundaryGap": False,
            "data": labels,
            "axisLine": {"lineStyle": {"color": "rgba(255,255,255,.1)"}},
            "axisTick": {"show": False},
            "axisLabel": _axis_label(10.5),
        },
        yAxis=[
            {"type": "value", "splitLine": _split_line(),
             "axisLabel": {**_axis_label(10), "formatter": "fn:function(v){" + FMT_JS + "return f(v);}"}},
            {"type": "value", "splitLine": {"show": False}, "axisLabel": _axis_label(10)},
        ],
        series=[
            {
                "name": "正文字符",
                "type": "line",
                "smooth": True,
                "symbolSize": 6,
                "lineStyle": {"width": 2.4, "color": PALETTE[0]},
                "itemStyle": {"color": PALETTE[0]},
                "areaStyle": {"color": _grad("rgba(94,234,212,.3)", "rgba(94,234,212,0)")},
                "data": chars,
            },
            {
                "name": "链接数",
                "type": "line",
                "yAxisIndex": 1,
                "smooth": True,
                "symbolSize": 5,
                "lineStyle": {"width": 1.8, "type": "dashed", "color": PALETTE[1]},
                "itemStyle": {"color": PALETTE[1]},
                "data": links,
            },
        ],
    )


# --------------------------------------------------------------------------- #
# 05 健康度
# --------------------------------------------------------------------------- #
def health_gauge(score: int, grade: str = "") -> dict:
    return _base(
        series=[
            {
                "type": "gauge",
                "startAngle": 210,
                "endAngle": -30,
                "min": 0,
                "max": 100,
                "radius": "96%",
                "center": ["50%", "56%"],
                "progress": {
                    "show": True,
                    "width": 11,
                    "roundCap": True,
                    "itemStyle": {"color": _grad(PALETTE[2], PALETTE[0], horizontal=True)},
                },
                "axisLine": {"lineStyle": {"width": 11, "color": [[1, "rgba(255,255,255,.07)"]]}},
                "pointer": {"show": False},
                "axisTick": {"show": False},
                "splitLine": {"show": False},
                "axisLabel": {"show": False},
                "anchor": {"show": False},
                "detail": {
                    "valueAnimation": True,
                    "offsetCenter": [0, "-4%"],
                    "fontSize": 38,
                    "fontWeight": 600,
                    "color": INK,
                    "fontFamily": FONT,
                    "formatter": "{value}",
                },
                "title": {"offsetCenter": [0, "26%"], "color": FAINT, "fontSize": 11, "fontFamily": FONT},
                "data": [{"value": score, "name": grade or "健康度"}],
            }
        ]
    )


def health_radar(items: Iterable[dict]) -> dict:
    items = list(items)
    return _base(
        tooltip={**TOOLTIP, "formatter": "fn:function(p){return p.name+' · '+p.value+' 分';}"},
        radar={
            "center": ["50%", "52%"],
            "radius": "66%",
            "indicator": [{"name": item["name"], "max": 100} for item in items],
            "splitNumber": 4,
            "axisName": {"color": MUTED, "fontSize": 10.5, "fontFamily": FONT},
            "splitLine": {"lineStyle": {"color": "rgba(255,255,255,.08)"}},
            "splitArea": {"areaStyle": {"color": ["rgba(255,255,255,.02)", "rgba(255,255,255,0)"]}},
            "axisLine": {"lineStyle": {"color": "rgba(255,255,255,.08)"}},
        },
        series=[
            {
                "type": "radar",
                "symbolSize": 4,
                "lineStyle": {"width": 2, "color": PALETTE[1]},
                "itemStyle": {"color": PALETTE[1]},
                "areaStyle": {"color": "rgba(139,147,255,.22)"},
                "data": [{"value": [item["score"] for item in items], "name": "页面体检"}],
            }
        ],
    )
