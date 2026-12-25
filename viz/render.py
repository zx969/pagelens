"""图表渲染层：把一份 ECharts option 渲染成一张"卡片"。

两条通道（默认优先官方组件）
---------------------------
1. **streamlit-echarts 通道（默认）**：直接调用 ``streamlit_echarts.st_echarts``，
   option 里的 ``fn:function(){...}`` 会转成组件约定的 ``JsCode`` 占位符，由组件前端
   还原成真函数；卡片外壳用 ``st.container(border=True)`` + CSS 复刻，视觉与内置通道一致。
2. **内置通道（兜底 / 词云专用）**：``streamlit.components.v1.html`` 自己挂 ECharts 5，
   CDN 三级回退。之所以保留它：
   * ``streamlit-echarts`` 的前端只打包了 ECharts 核心，没有 ``echarts-wordcloud`` 插件，
     词云只能走这条通道；
   * 组件不可用（依赖没装、企业内网装不上包）时整站仍能出图；
   * **Streamlit Community Cloud 上组件的静态资源会被子路径代理掉成 404**（实测
     v1 组件高度恒为 0），因此在云端自动走这条通道，见 ``on_streamlit_cloud()``。

两条通道共用同一套 option，因此图表配置、配色、tooltip 逻辑只有一份。
开关：环境变量 ``PAGELENS_RENDERER=html`` 强制内置通道、``=native`` 强制组件通道。
"""

from __future__ import annotations

import html as html_lib
import json
import os
from functools import lru_cache
from typing import Any

import streamlit.components.v1 as components

ECHARTS_CDN = [
    "https://cdn.jsdelivr.net/npm/echarts@5.5.1/dist/echarts.min.js",
    "https://unpkg.com/echarts@5.5.1/dist/echarts.min.js",
    "https://cdn.staticfile.net/echarts/5.5.1/echarts.min.js",
]
WORDCLOUD_CDN = [
    "https://cdn.jsdelivr.net/npm/echarts-wordcloud@2.1.0/dist/echarts-wordcloud.min.js",
    "https://unpkg.com/echarts-wordcloud@2.1.0/dist/echarts-wordcloud.min.js",
    "https://cdn.staticfile.net/echarts-wordcloud/2.1.0/echarts-wordcloud.min.js",
]

RENDERER = os.environ.get("PAGELENS_RENDERER", "auto").strip().lower()

_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8" />
<style>
  html, body { margin:0; padding:0; background:transparent; }
  * { box-sizing:border-box; }
  .ps-card{
    position:relative; overflow:hidden;
    font-family:"Inter","HarmonyOS Sans SC","PingFang SC","Microsoft YaHei",system-ui,sans-serif;
    border:1px solid rgba(255,255,255,.075);
    border-radius:20px;
    background:linear-gradient(158deg, rgba(255,255,255,.055), rgba(255,255,255,.012));
    padding:14px 14px 8px;
  }
  .ps-card::after{
    content:""; position:absolute; left:0; right:0; top:0; height:1px;
    background:linear-gradient(90deg, transparent, rgba(94,234,212,.5), rgba(139,147,255,.35), transparent);
  }
  .ps-head{ display:flex; align-items:baseline; gap:10px; padding:2px 6px 8px; }
  .ps-title{ font-size:13.5px; font-weight:600; color:#E9EDF7; letter-spacing:.01em; }
  .ps-note{ font-size:11px; color:#6E7A91; margin-left:auto; font-variant-numeric:tabular-nums; }
  #chart{ width:100%; }
  .ps-err{ display:flex; align-items:center; justify-content:center; height:100%;
           color:#7A859C; font-size:12px; letter-spacing:.02em; }
</style></head>
<body>
  <div class="ps-card">
    __HEAD__
    <div id="chart" style="height:__HEIGHT__px"></div>
  </div>
<script>
(function(){
  var ECHARTS = __ECHARTS__;
  var WORDCLOUD = __WORDCLOUD__;
  var OPTION = __OPTION__;
  var NEED_WC = __NEED_WC__;
  var el = document.getElementById('chart');

  // 图表里需要的小工具：数字缩写 + 当前报告的多页数据
  window.ChartScope = {
    fmt: function(n){
      n = Number(n) || 0;
      if(n >= 1e8) return (n/1e8).toFixed(2) + ' 亿';
      if(n >= 1e4) return (n/1e4).toFixed(2) + ' 万';
      return String(n);
    },
    pages: [],
    donutCenter: function(opt){ return opt; }
  };

  function fail(msg){
    el.innerHTML = '<div class="ps-err">' + (msg || '图表资源加载失败，请检查网络后刷新') + '</div>';
  }

  function loadOne(list, i, ok, bad){
    if(i >= list.length){ bad(); return; }
    var s = document.createElement('script');
    s.src = list[i];
    s.async = true;
    s.onload = function(){ ok(); };
    s.onerror = function(){ loadOne(list, i + 1, ok, bad); };
    document.head.appendChild(s);
  }

  function revive(node){
    if(Array.isArray(node)){ for(var i=0;i<node.length;i++){ node[i]=revive(node[i]); } return node; }
    if(node && typeof node === 'object'){
      for(var k in node){ if(Object.prototype.hasOwnProperty.call(node,k)) node[k]=revive(node[k]); }
      return node;
    }
    if(typeof node === 'string' && node.indexOf('fn:') === 0){
      try { return (new Function('return (' + node.slice(3) + ')'))(); }
      catch(e){ return node; }
    }
    return node;
  }

  function boot(){
    window.__psStage = 'boot';
    if(typeof echarts === 'undefined'){ fail(); return; }
    var chart;
    try { chart = echarts.init(el, null, {renderer:'canvas'}); }
    catch(e){ fail('浏览器不支持 Canvas 渲染'); return; }
    var option = revive(OPTION);
    if(option.__pages){ window.ChartScope.pages = option.__pages; delete option.__pages; }
    try { chart.setOption(option); window.__psStage = 'rendered'; } catch(e){ fail('图表配置异常：' + e.message); return; }
    var ro = (function(){
      var t = null;
      return function(){ clearTimeout(t); t = setTimeout(function(){ chart.resize(); }, 60); };
    })();
    window.addEventListener('resize', ro);
    if(window.ResizeObserver){ new ResizeObserver(ro).observe(document.body); }
  }

  loadOne(ECHARTS, 0, function(){
    window.__psStage = 'echarts-loaded';
    if(NEED_WC){ loadOne(WORDCLOUD, 0, boot, boot); } else { boot(); }
  }, function(){ fail(); });
})();
</script>
</body></html>"""


def _dumps(obj: Any) -> str:
    text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    # 避免提前闭合 <script>
    return text.replace("</", "<\\/")


@lru_cache(maxsize=1)
def on_streamlit_cloud() -> bool:
    """是否跑在 Streamlit Community Cloud 上。

    Cloud 会把组件静态资源挂在子路径代理后面，``streamlit-echarts 0.4.0`` 的
    v1 组件用相对路径 ``./static/...`` 取包，结果全是 404、组件高度为 0（白块）。
    实测只能靠内置通道，所以在这里做一次运行环境识别。
    """
    if os.environ.get("IS_STREAMLIT_CLOUD"):  # Cloud 注入的平台变量
        return True
    cwd = os.getcwd().replace("\\", "/")
    return cwd.startswith("/mount/src")  # Cloud 的工作目录是 /mount/src/<repo>


@lru_cache(maxsize=1)
def native_ready() -> bool:
    """streamlit-echarts 是否可用（可用则优先走官方组件）。"""
    if RENDERER == "html":
        return False
    if RENDERER != "native" and on_streamlit_cloud():
        # 显式写 PAGELENS_RENDERER=native 可强制试组件，便于在云端排障
        return False
    try:
        from streamlit_echarts import st_echarts  # noqa: F401
    except Exception:  # noqa: BLE001
        return False
    return True


def _to_js_code(node: Any) -> Any:
    """把 ``fn:`` 前缀的字符串换成 JsCode，组件前端会还原成真正的函数。"""
    from streamlit_echarts import JsCode

    if isinstance(node, str):
        return JsCode(node[3:]) if node.startswith("fn:") else node
    if isinstance(node, dict):
        return {k: _to_js_code(v) for k, v in node.items()}
    if isinstance(node, (list, tuple)):
        return [_to_js_code(v) for v in node]
    return node


def _materialize(option: dict) -> dict:
    """JsCode → 占位字符串，得到组件能 JSON 序列化的 option。"""
    def default(obj: Any) -> str:
        code = getattr(obj, "js_code", None)
        if code is not None:
            return code
        raise TypeError(f"无法序列化 {type(obj)!r}")

    return json.loads(json.dumps(_to_js_code(option), default=default, ensure_ascii=False))


def _render_native(option: dict, height: int, title: str, note: str, key: str | None) -> None:
    """官方组件通道：Streamlit 容器当卡片外壳，图表本体交给 st_echarts。"""
    import streamlit as st
    from streamlit_echarts import st_echarts

    widget_key = key or f"ps-{abs(hash(title + note)) % (10**8)}"
    with st.container(border=True, key=f"card-{widget_key}"):
        if title or note:
            st.markdown(
                '<div class="ps-card-head">'
                f'<span class="ps-title">{html_lib.escape(title)}</span>'
                f'<span class="ps-note">{html_lib.escape(note)}</span>'
                "</div>",
                unsafe_allow_html=True,
            )
        st_echarts(_materialize(option), height=f"{height}px", key=widget_key)


def _render_html(option: dict, height: int, title: str, note: str, wordcloud: bool) -> None:
    head = ""
    if title or note:
        head = (
            '<div class="ps-head">'
            f'<span class="ps-title">{html_lib.escape(title)}</span>'
            f'<span class="ps-note">{html_lib.escape(note)}</span>'
            "</div>"
        )

    doc = (
        _TEMPLATE.replace("__HEAD__", head)
        .replace("__HEIGHT__", str(height))
        .replace("__ECHARTS__", _dumps(ECHARTS_CDN))
        .replace("__WORDCLOUD__", _dumps(WORDCLOUD_CDN))
        .replace("__OPTION__", _dumps(option))
        .replace("__NEED_WC__", "true" if wordcloud else "false")
    )

    frame_height = height + 62 + (26 if head else 0)
    components.html(doc, height=frame_height, scrolling=False)


def render_chart(
    option: dict,
    height: int = 330,
    title: str = "",
    note: str = "",
    key: str | None = None,
    wordcloud: bool = False,
) -> None:
    """渲染一个带卡片的 ECharts 图表。

    词云固定走内置通道（官方组件没打包 wordcloud 插件），其余图表默认走
    ``streamlit-echarts``；组件不可用时自动降级，站点不会白屏。
    """
    if wordcloud or not native_ready():
        _render_html(option, height, title, note, wordcloud)
        return
    _render_native(option, height, title, note, key)
