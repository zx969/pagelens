# 技术取舍：`streamlit-echarts` 到底怎么用、坑在哪

> 这份文档是给"被问到"准备的：结论、证据、复现代码、以及八个追问的标准回答。

## 一句话结论

作业指定的 `streamlit-echarts` **就是本项目的主渲染通道**（8 张图里 7 张走它），自研的 iframe 渲染层只承担两件事：**词云**（组件里没有 `echarts-wordcloud` 插件）和**整站降级**（组件装不上时不出白屏）。

所以这不是"放弃指定技术、换了个自己写的"，而是**把指定技术修到能用**，顺便把三条限制写成了可复现的工程决策。

| 事实 | 证据 |
| --- | --- |
| 依赖已 pin | `requirements.txt`：`streamlit-echarts==0.4.0` |
| 主通道代码 | `viz/render.py::_render_native`（`st_echarts(...)`） |
| 仍在用 `JsCode` 写 tooltip | `viz/render.py::_to_js_code` + `assets/brand/evidence-echarts-tooltip.png`（tooltip 实时弹出） |
| 实测版本 | `streamlit-echarts 0.4.0` × Streamlit **1.49.1 / 1.53.1 / 1.69.0** 均成功出图 |
| 回归 | `pytest` → **60 passed** |

---

## 一、三个真实的坑（每一个都是答辩点）

### 坑 1：`JsCode` 不能直接塞进 option

**现象**

```text
MarshallComponentException: ('Could not convert component args to JSON',
TypeError('Object of type JsCode is not JSON serializable'))
```

**原因**：`streamlit_echarts.JsCode` 不是字符串，它只是把 JS 包成一段带哨兵的占位文本（`--x_x--0_0--...--x_x--0_0--`）。组件序列化参数时用的是 `json.dumps`，遇到自定义对象就炸——**必须先自己把 JsCode 降级成占位字符串**，前端再把占位符换回函数。

**解法**（`viz/render.py`）

```python
def _to_js_code(node):           # "fn:function(p){...}" → JsCode(...)
    from streamlit_echarts import JsCode
    if isinstance(node, str):
        return JsCode(node[3:]) if node.startswith("fn:") else node
    ...

def _materialize(option):        # JsCode 对象 → 占位字符串 → 纯 dict
    return json.loads(json.dumps(_to_js_code(option),
                                 default=lambda o: o.js_code, ensure_ascii=False))
```

于是业务层仍然只写 `"fn:function(p){…}"` 这种**可 JSON 序列化**的字符串，两条通道都能吃。

### 坑 2：渐变全变成白色

**现象**：仪表盘、标签条形图、面积图的渐变全部渲染成白色/灰色，其它都正常。

**原因**：配色原来写的是 JS 表达式

```python
"fn:new echarts.graphic.LinearGradient(0,0,0,1,[...])"
```

内置 iframe 通道里 `echarts` 是全局变量，能跑；但 **`streamlit-echarts` 的组件 iframe 里 `echarts` 不是全局的**（打包成模块作用域），求值失败后被吞掉，颜色退化成默认白。

**解法**：渐变改成 ECharts 的**纯对象写法**，不需要任何 JS：

```python
{"type": "linear", "x": 0, "y": 0, "x2": 0, "y2": 1,
 "colorStops": [{"offset": 0, "color": "#5EEAD4"},
                {"offset": 1, "color": "rgba(94,234,212,0)"}]}
```

这条经验可以反推到所有"看起来只在某一条通道里能用"的写法：**能纯 JSON 就别写 JS**。

### 坑 3：词云插件不在组件包里

`streamlit-echarts` 的前端只打包了 ECharts 核心，没有 `echarts-wordcloud`。因此词云图固定走内置 iframe 通道（CDN 三级回退加载插件），其余 7 张走组件。

### 坑 4：部署到 Streamlit Cloud 后，组件变成 0 高度白块

**现象**：本地一切正常，`git push` 部署到 `*.streamlit.app` 后，图表的卡片标题在、图形没了；打开控制台是一串 404。

**原因**：Cloud 把组件静态资源挂在 `~/+/component/...` 这种**子路径代理**后面，`0.4.0` 的 v1 组件用相对路径 `./static/css/main.*.css`、`./static/js/main.*.js` 取包，代理后路径解析不对，包全 404 → React 从未挂载 → `#root` 空、`<iframe>` 高度为 0。

**解法**：加一层运行环境识别，云端自动走内置通道（`viz/render.py::on_streamlit_cloud()`）：

```python
def on_streamlit_cloud() -> bool:
    if os.environ.get("IS_STREAMLIT_CLOUD"):
        return True
    return os.getcwd().replace("\\", "/").startswith("/mount/src")   # Cloud 的工作目录
```

`PAGELENS_RENDERER=native` 仍可强制试组件，方便在云端排障。这条逻辑有 5 条单测盯着（`tests/test_render.py`），防止以后改动把云端打回白块。

### 坑 5（顺带记录）：`0.7.0` 在导入时就崩

想升级到最新版绕开坑 4 时，撞上的是另一个墙：

```text
StreamlitAPIException: Component 'streamlit-echarts.streamlit_echarts'
must be declared in pyproject.toml with asset_dir to use file-backed js.
```

`0.7.0` 已经迁到 Streamlit 的 components **v2** 协议，但没在 `pyproject.toml` 里声明 `asset_dir`，新版 Streamlit 在 `component()` 注册阶段就拒绝。所以版本必须 **pin 在 `0.4.0`**（v1 协议），这不是偷懒，是能跑的那一版。

---

## 二、为什么不"干脆全用自研 iframe"

| 维度 | `st_echarts` | 自研 iframe |
| --- | --- | --- |
| 是否满足作业指定 | ✅ | ❌ |
| 主题/卡片外壳控制力 | 中（容器靠 CSS 复刻） | 高（整张 HTML 自己写） |
| 交互事件回传 Python | 支持（`events=`） | 需要自己写 postMessage |
| 词云插件 | ❌ | ✅ |
| 依赖 | 需要 pip 装组件 | 只要 Streamlit + 网络 |

结论：**能用官方组件的地方用官方组件**，把自研层压缩成"插件扩展 + 降级"，而不是平行实现一整套。

## 三、为什么不"干脆全用 streamlit-echarts"

- 词云没有插件，硬上只能把词云降级成词频条形图，作业要求的"词云"就没了；
- 企业内网/离线环境装不上包时，整站图表会全空，自研层是保命通道；
- 组件 iframe 里没有 `ChartScope` 这类全局变量，所有 formatter 必须自包含——这条限制我们靠"构建期把数据内联进 JS"解决（见 `charts.py::trend_line`）。

---

## 四、可能被问的 8 个问题

**Q1：你到底用没用 `streamlit-echarts`？**
用了。本地/自托管运行时，8 张图里 7 张是 `st_echarts` 渲染的，`requirements.txt` 里 pin 了 `0.4.0`，代码在 `viz/render.py::_render_native`。两个例外：词云（组件缺 `echarts-wordcloud` 插件）、以及 Streamlit Cloud 上的自动降级（组件的静态资源被云端的子路径代理打成 404，实测 0 高度白块）。

**Q2：为什么 `JsCode` 会报 `not JSON serializable`？**
组件参数要过 `json.dumps`，而 `JsCode` 是自定义对象。它本身只是"占位符生成器"，正确姿势是先 `json.dumps(default=...)` 把占位字符串落成纯文本、再 `json.loads` 回 dict 交给组件，前端把占位符还原成函数。我在 `_materialize()` 里做了这一步。

**Q3：渐变怎么会变白？你怎么发现的？**
ECharts 支持两种渐变写法，一种是 `new echarts.graphic.LinearGradient(...)`，一种是纯对象 `{type:'linear',colorStops:[...]}`。组件 iframe 里 `echarts` 不是全局变量，第一种写法求值失败后被静默吞掉，颜色回落到默认白。截图对比发现的——仪表盘从粉青渐变变成一条白弧。改成纯对象后两条通道都正常，也更符合"配置即可序列化"的原则。

**Q4：两条通道，配置会不会分叉？**
不会。`charts.py` 只产出 option，两条通道吃同一份；差异只在"怎么把 option 交给浏览器"。为了让两条通道都能跑，我反而立了两条硬规矩：函数必须自包含、能用纯 JSON 就不写 JS。

**Q5：视觉怎么保证一致？**
组件通道用 `st.container(border=True)` 当卡片外壳，再用 CSS `:has(.ps-card-head)` 把边框、20px 圆角、顶部 1px 青紫渐变高光线复刻成和内置通道同一张卡片；tooltip 的深色毛玻璃是写在 option 里的（`TOOLTIP` 常量），天然一致。

**Q6：8 个 iframe 会不会慢？**
组件前端由组件自己托管、浏览器缓存 ECharts 包，首屏之后不再走 CDN；内置层才依赖 jsDelivr/unpkg/staticfile。实测 python.org 单页从点击到出图 < 2 秒（抓取本身 ~0.3s，渲染 < 1s）。

**Q7：如果要求"只能用 `streamlit-echarts`、不许自己写 iframe"，怎么改？**
把词云换成"词频 TOP 30 横向条形图"即可，`render_chart()` 里删掉 `wordcloud` 分支，其它不动。这也是我把它设计成"开关"而不是"替代"的原因。

**Q8：这个组件你给它打几分？局限是什么？**
能满足作业与大部分场景，但坑不少：`0.4.0` 是 2021 年的 v1 组件（`JsCode` 要手动落成占位符、前端只打包核心、云端代理下静态资源 404）；`0.7.0` 迁到 v2 却漏了 `pyproject.toml` 的 `asset_dir` 声明，导入即抛异常。上游把这两点补齐（v2 + 正确声明资源目录 + 允许挂插件），我这段降级逻辑就可以整段删掉。

---

## 五、复现步骤

```powershell
# 1) 装依赖（含组件）
python -m pip install -r requirements.txt

# 2) 跑起来：默认走 st_echarts
python -m streamlit run app.py

# 3) 强制走内置通道（用于对比/排障）
$env:PAGELENS_RENDERER="html"
python -m streamlit run app.py

# 4) 回归
python -m pytest          # 60 passed
```

对照图：

- `assets/brand/evidence-echarts-tooltip.png`：组件通道下 tooltip 由 `JsCode` 函数渲染（"链接 · 数量 215 个 · 占全部元素 47.36%"）
- `assets/preview-report.png`：整页效果（7 张组件图 + 1 张词云）
