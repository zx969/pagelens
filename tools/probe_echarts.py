"""探针：验证 streamlit-echarts 在当前 Streamlit 版本下能否正常出图（含 JsCode 版 tooltip）。"""

from __future__ import annotations

import streamlit as st

try:
    from streamlit_echarts import JsCode, st_echarts
except Exception as exc:  # noqa: BLE001
    st.error(f"import 失败：{type(exc).__name__}: {exc}")
    st.stop()

import json


def materialize(obj):
    """把 JsCode 换成组件能识别的占位字符串（streamlit-echarts 的约定）。"""
    return json.loads(json.dumps(obj, default=lambda o: o.js_code if isinstance(o, JsCode) else str(o)))

st.title("streamlit-echarts 探针")
st.caption(f"streamlit {st.__version__}")

DATA = [
    {"name": "文本段落", "value": 454, "itemStyle": {"color": "#5EEAD4"}},
    {"name": "链接", "value": 96, "itemStyle": {"color": "#8B93FF"}},
    {"name": "图片", "value": 1, "itemStyle": {"color": "#FF7AB6"}},
    {"name": "脚本", "value": 11, "itemStyle": {"color": "#FFC46B"}},
    {"name": "样式", "value": 7, "itemStyle": {"color": "#59C2FF"}},
]

option = {
    "backgroundColor": "transparent",
    "tooltip": {
        "trigger": "item",
        "formatter": JsCode(
            "function(p){return p.name + ' · ' + p.value + ' 个元素（' + p.percent + '%）';}"
        ),
    },
    "legend": {"bottom": 0, "textStyle": {"color": "#8a93a8"}},
    "series": [
        {
            "type": "pie",
            "radius": ["48%", "72%"],
            "center": ["50%", "44%"],
            "avoidLabelOverlap": True,
            "itemStyle": {"borderColor": "#0a0e18", "borderWidth": 2},
            "label": {"show": False},
            "data": DATA,
        }
    ],
}

try:
    st_echarts(materialize(option), height="340px", key="probe-pie")
    st.success("st_echarts 渲染成功：tooltip 用的是 JsCode 里的函数")
except Exception as exc:  # noqa: BLE001
    st.error(f"渲染失败：{type(exc).__name__}: {exc}")
