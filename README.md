# 页镜 PageLens · 网页结构透视

<p align="center">
  <img src="assets/brand/logo-256.png" width="88" alt="PageLens logo" />
</p>

> 输入任意网址，抓取它、清洗它，然后用一组 ECharts 图表把"这个页面到底有多少信息、由什么构成、在讲什么"一次说清。

一个可以直接部署到 Streamlit Community Cloud 的网页信息分析应用：**爬虫 → 清洗 → 分析 → 可视化** 全链路自研，58 项单元/集成测试通过。

**线上地址：<https://zx969-pagelens-app-t5tx1a.streamlit.app>** · 也支持免交互透视：`...?url=https://www.python.org&pages=3`

**[▶ 观看 36 秒演示视频](assets/brand/pagelens-demo.mp4)**（输入网址 → 抓取 → 六段图表 → 数据明细；视频也内嵌在网站落地页，静音循环自动播放）

![落地页](assets/preview-landing.png)

---

## 一、它做了什么

输入一个网址，30 秒内得到三样东西：

1. **信息总量**：有效正文字符、有效词数、链接数、图片数、预计阅读时长；
2. **智能概述**：根据 KPI、健康度、词频、结构与节奏自动生成结论、定性标签和优先建议；
3. **可视化摘要**：8 张同色系图表，覆盖结构、体积、词汇、链接、节奏、健康度六个维度；
4. **可核对的数据**：链接明细 / 图片明细 / 页面清单 / 词汇表，一键导出 CSV 与完整 JSON。

![智能概述](assets/preview-summary.png)

![分析结果](assets/preview-report.png)

多页浅爬（`pages>1`）时，第 5 张图会自动从"段落节奏"切换成"站点信息分布"：

![多页模式](assets/preview-multi.png)

---

## 二、快速开始（本地）

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

打开 <http://localhost:8501>，输入网址即可。首次运行 jieba 会构建词典缓存，约 3–5 秒。

支持分享链接直接透视（适合写进报告或发给同学）：

```
http://localhost:8501/?url=https://www.python.org&pages=3
```

---

## 三、目录结构

```text
.
├── app.py                    # Streamlit 主程序：布局、交互、结果渲染
├── core/                     # ① 爬虫 ② 解析 ③ 清洗 ④ 分析（纯 Python，无 Streamlit 依赖）
│   ├── fetcher.py            #    请求、重试、编码识别、robots、站点浅爬
│   ├── parser.py             #    HTML → PageDoc（标题/层级/链接/图片/体积/标签频次）
│   ├── cleaner.py            #    去噪、去重、切句、jieba 分词、停用词、提纯账本
│   ├── analyzer.py           #    汇总报告：KPI、构成、词频、链接、健康度评分
│   └── summary.py            #    规则式智能概述：结论、定性标签与优先建议
├── viz/                      # ⑤ 可视化
│   ├── charts.py             #    8 个 ECharts option 构造函数（纯字典，可单测）
│   └── render.py             #    双通道：st_echarts（默认）/ 内置 iframe（词云 + 降级）
├── assets/
│   ├── styles.css            #    全局视觉：深色玻璃卡片、渐变数字、极细描边
│   ├── preview-*.png         #    界面预览图（由 tools/screenshot.py 生成）
│   └── brand/                #    品牌资产
│       ├── logo.svg          #      标志矢量源文件（纸页 + 镜片）
│       ├── logo-*.png        #      1024 / 512 / 256 透明底导出
│       ├── favicon.png       #      站点图标
│       └── pagelens-demo.mp4 #      36 秒产品演示视频（落地页内嵌）
├── tests/                    # ⑥ 单元测试 + 集成测试（58 项）
│   ├── conftest.py           #    起一个本地 HTTP 站点，端到端不依赖外网
│   ├── fixtures/site/        #    测试用静态站点（两页，含噪声/图片/外链/表格）
│   ├── test_fetcher.py       #    URL 规整、重试、错误分类、浅爬
│   ├── test_parser.py        #    标题/层级/链接分类/图片 alt/脚本统计
│   ├── test_cleaner.py       #    空白折叠、去重、切句、分词、提纯单调性
│   ├── test_analyzer.py      #    报告字段、派生指标自洽、图表 option 可序列化
│   ├── test_summary.py       #    智能概述生成、空报告兜底、薄弱页面建议
│   └── test_integration.py   #    端到端：抓取→解析→清洗→分析→成图
├── tools/
│   ├── screenshot.py         # 用本机 Edge 截预览图（仅本地验收用，不参与部署）
│   ├── render_logo.py        # logo.svg → 各尺寸透明 PNG
│   └── demo_video.py         # Playwright 脚本化录屏 → ffmpeg 转 mp4
├── .streamlit/config.toml    # 深色主题 + 无头服务配置
├── requirements.txt
└── pytest.ini
```

---

## 四、六个能力点的具体实现

### 1. 网络爬虫模块 `core/fetcher.py`

| 能力 | 做法 |
| --- | --- |
| URL 规整 | 自动补 `https://`、去锚点、拒绝 `ftp:` / 非法域名（`normalize_url` 有参数化单测） |
| 反爬基础 | 浏览器 UA、`Accept-Language`、`Session` 连接复用 |
| 容错 | 超时 / 5xx 自动退避重试（`retries` 可调）；401/403/404/429 转成可读中文提示 |
| 编码 | 响应头 → `<meta charset>` → `apparent_encoding` 三级回退，GB2312 页面也不会乱码 |
| 内容类型 | 非 HTML 直接拒绝，避免把图片当网页解析 |
| 站点浅爬 | BFS 同域抓取，最多 8 页，页面间 `0.6s` 礼貌间隔，`robots.txt` 可开关 |
| 分类错误 | 所有失败统一抛 `FetchError`，前端只展示一句人话 |

### 2. 数据清洗与处理 `core/cleaner.py`

```text
原始 HTML 5.2 万字符 → 剔除脚本样式 4.2 万 → 剔除外框表单 1.3 万
        → 提取可见文本 2.5 千 → 有效正文 2.0 千
```

- 去机器噪音：`script / style / noscript / svg / template`；
- 去布局噪音：`nav / header / footer / aside / form`，外加 Cookie 横幅正则；
- 去重：按"归一化后前 60 字"判重，挡掉页面上重复的模块文案；
- 切句：中英文标点断句，过滤过短碎片；
- 分词：`jieba` 中文 + 正则英文，**500+ 中英文停用词**（含"点击""登录""阅读原文"这类网页模板词）；
- 每一步的字符量都被记录下来，直接成为瀑布图的数据源（`distill_funnel` 有"单调递减"单测）。

### 3. 数据可视化设计与实现 `viz/`

| # | 图表 | 回答的问题 | 关键配置 |
| --- | --- | --- | --- |
| 0 | 仪表盘 | 页面健康度几分 | 进度弧 + 圆角端点 + 水平渐变 |
| 1 | 环形图 | 元素构成比例 | `padAngle` + 中心总数 + 图例底部避让 |
| 2 | 横向条形 | 哪些标签用得最多 | 逐条渐变、数值标签右对齐 |
| 3 | 瀑布图 | 清洗每一步损耗多少 | 双系列堆叠、透明底座、逐点标签 |
| 4 | 词云 | 主题词一眼看见 | `echarts-wordcloud` + 按权重分配色阶 |
| 5 | 柱状图 | 高频词 TOP10 | 圆角柱、`hideOverlap` 防标签重叠 |
| 6 | 环形图 | 内链 / 外链 / 锚点 | 百分比 label + 粗描边分层 |
| 7 | 折线/趋势 | 段落节奏 或 站点各页分布 | 面积渐变、平均线 markLine、双 Y 轴 |

统一交互：所有图表共用一套深色 tooltip（毛玻璃背景、细描边、等宽数字），hover 时高亮并带光晕阴影；图表卡片统一 20px 圆角、顶部 1px 渐变高光线。

### 4. 模块测试用例 `tests/`

```bash
pytest          # 58 passed
```

- **爬虫**：URL 规整 4 组参数化、非法输入 5 组、404/500 重试、超时重试、非 HTML、GB2312 编码回退、本地站点浅爬；
- **解析**：标题/描述/lang/canonical、H1-H3 分组、四类链接分类、图片 alt 覆盖率、脚本与样式统计（验证"先统计再 decomposes"的顺序正确）、空页面容错；
- **清洗**：空白折叠、去重计数、Cookie 识别、切句、停用词过滤、词频排序、提纯账本单调且末值与有效字符一致；
- **分析**：报告字段完整、构成占比合计为 1、链接分类求和自洽、健康度 0–100、7 项权重正确；
- **概述**：真实报告可生成结论/标签/建议，空报告不崩，薄内容与 SEO 扣分项能进入建议；
- **图表**：10 个 option 全部 `json.dumps` 可序列化、瀑布双系列堆叠、词云系列类型、趋势图携带多页负载、空数据不崩；
- **集成**：本地 HTTP 站点端到端跑通，两次扫描结果稳定一致，渲染模板转义 `</script>`。

### 5. 系统集成测试

`tests/conftest.py` 用 `http.server` 把 `tests/fixtures/site` 跑成真实站点，于是集成测试**不需要外网**：抓取 → 解析 → 清洗 → 分析 → 生成 8 个 option → 序列化校验，整条链路一次跑完（见 `tests/test_integration.py`）。

### 6. 部署上线

见第六节。

---

## 五、技术取舍：`streamlit-echarts` 做主通道，内置 iframe 做兜底

作业建议用 `streamlit_echarts`，所以**它就是这个项目的主渲染通道**（`requirements.txt` 里 pin 了 `streamlit-echarts==0.4.0`）。但直接照文档写会在三个地方翻车，这三个坑的解法就是本项目最有含量的技术决策：

| 坑 | 现象 | 解法 |
| --- | --- | --- |
| `JsCode` 不能直接塞进 option | `MarshallComponentException: Object of type JsCode is not JSON serializable` | 组件只认「占位字符串」：把所有 `fn:function(){...}` 先转成 `JsCode`，再整体 `json.dumps(default=...) → json.loads` 落回纯 dict（`render.py::_materialize`），由组件前端还原成真函数 |
| 渐变会变成白色 | 仪表盘、条形、面积图全白 | 原来用 `new echarts.graphic.LinearGradient(...)`，但组件 iframe 里 `echarts` 不是全局变量；改成 ECharts 的**纯对象写法** `{"type":"linear","colorStops":[…]}`，两条通道通吃（`charts.py::_grad`） |
| 词云插件不在包里 | 词云图空白 | `streamlit-echarts` 的前端只打包了 ECharts 核心，没有 `echarts-wordcloud`；词云因此固定走内置通道 |

所以渲染层是**双通道**，同一份 option：

```text
viz/render.py
├── _render_native()  → streamlit_echarts.st_echarts(...)      # 默认：7 张图
└── _render_html()    → components.v1.html + ECharts 5 CDN     # 兜底 + 词云
```

- 两条通道共用 `charts.py` 的 option、配色与 tooltip，业务代码零分叉；
- 视觉一致：官方组件的卡片外壳用 `st.container(border=True)` 承载，再用 CSS `:has(.ps-card-head)` 把边框、圆角、顶部渐变高光线复刻成和内置通道同一张卡片；
- 降级策略：`PAGELENS_RENDERER=html` 可强制走内置通道；组件没装（企业内网装不上包）时自动降级，站点不会白屏；
- 函数型配置统一写成 `"fn:function(p){…}"`，且**函数必须自包含**——不能引用 `ChartScope` 之类的全局变量，因为组件 iframe 里没有它（趋势图的页面信息因此在构建时就内联进了 formatter）。

> 一句话版：**没有绕开作业指定的技术，而是把它修到能用**；内置通道不是替代品，是词云和降级路径。

---

## 六、部署到公网（Streamlit Community Cloud）

> 需要一个 GitHub 账号和一个 Streamlit 账号（都免费，可用 GitHub 一键登录）。

### 1. GitHub 仓库（已完成）

代码已经推到 <https://github.com/zx969/pagelens>（Public，分支 `main`，单次提交 44 个文件）。

如需在新机器上重建：

```bash
git init
git add .
git commit -m "feat: 页镜 PageLens v1.0 — 网页结构透视（抓取/清洗/可视化/测试全链路）"
git branch -M main
git remote add origin https://github.com/zx969/pagelens.git
git push -u origin main
```

### 2. 准备项目文件

仓库里必须有的三样：`app.py`（入口）、`requirements.txt`（依赖）、`.streamlit/config.toml`（主题）。本项目已就绪。

### 3. 部署

1. 打开 <https://share.streamlit.io>，用 GitHub 登录并授权；
2. 点 **Create app** → **Deploy a public app from GitHub**；
3. 填 Repository `zx969/pagelens`、Branch `main`、Main file path `app.py`；
4. （可选）**Advanced settings** 里把 Python 版本选成 3.12；
5. 点 **Deploy**，首次构建约 2–4 分钟（要装 pandas / lxml / jieba）。

### 4. 拿到公开链接

部署成功后地址形如 `https://pagelens-xxxx.streamlit.app`，可以直接发给任何人，也支持我们内置的分享参数：

```
https://pagelens-xxxx.streamlit.app/?url=https://www.python.org&pages=3
```

### 5. 持续迭代与运维

- 本地改完 `git push`，云端会自动重新构建；
- 运行时日志、依赖安装记录在右上角 **Manage app** 里看；
- 免费实例长时间无访问会休眠，第一次打开需要 20–30 秒唤醒，属正常现象；
- 想换短域名：在域名服务商处加一条 `CNAME` 指向 `xxx.streamlit.app`（可选）。

---

## 七、可调参数

| 位置 | 参数 | 默认 | 说明 |
| --- | --- | --- | --- |
| 界面「扫描设置」 | 最多抓取页数 | 1 | >1 时同域 BFS 浅爬，最大 8 |
| 界面「扫描设置」 | 单页超时 | 15s | 慢站点可调到 40s |
| 界面「扫描设置」 | 遵守 robots.txt | 开 | 关闭后仍会做礼貌间隔 |
| URL 参数 | `?url=` / `?pages=` | — | 分享链接直接透视 |
| `core/fetcher.py` | `MAX_BYTES` | 6MB | 单页最大读取量 |
| `core/cleaner.py` | `STOPWORDS_ZH` | 500+ | 中英文停用词表 |

---

## 八、常见问题

**抓取失败 403 / 429？** 目标站点了反爬（Cloudflare 等），这不是代码问题，换一个站点即可；生产环境可加代理池或 Playwright 渲染。

**某些站点抓不到正文？** 本项目只解析静态 HTML。纯前端渲染（React/Vue 客户端渲染）的页面需要换成 Playwright 方案，架构上只需替换 `fetcher`。

**图表区域空白？** CDN 被网络策略拦截时会显示"图表资源加载失败"，换个网络或把 `echarts.min.js` 下载到 `assets/` 改成本地引用即可。

**本地 `pytest` 报端口占用？** `conftest.py` 每次自动选空闲端口，若复现请检查是否有残留的 http.server 进程。

---

## 九、品牌与视觉

**名字**：页镜 / PageLens。"页"是对象，"镜"是方法——镜片不会替你写内容，它只让原本看不清的结构显形；"Lens" 在英文里同样带着"看清一层"的意味，念起来也短。

**标志**：一枚旋转 45° 的圆角方块（一页纸）与一个圆（一枚镜片）交叠，重叠区填成实色——那就是"被看见"的那一块。全部用青绿 `#5EEAD4` → 靛蓝 `#8B93FF` 的渐变描边，和图表配色同源，因此标志、卡片、图表放在一起是一个系统，而不是三个东西。

- 源文件：`assets/brand/logo.svg`（矢量，任意缩放不失真）
- 导出：`logo-1024/512/256.png`、`favicon.png`，由 `python tools/render_logo.py` 生成
- 应用位置：顶栏品牌区（`app.py::render_topbar`）、结果页 mini 条、页脚、浏览器标签页图标

**演示视频**（`assets/brand/pagelens-demo.mp4`，36 秒，1440×900 / H.264）：

| 时间 | 内容 |
| --- | --- |
| 0–3s | 品牌开场：标志 + 名字 + 一句话定位 |
| 3–10s | 输入 `python.org`，点击「开始透视」并等待抓取 |
| 10–18s | 抓取完成，KPI 与 01 页面体检 |
| 18–30s | 02 结构解剖（悬停出 tooltip）→ 03 内容提纯 → 04 词汇与链接 |
| 30–36s | 05 阅读节奏 → 06 数据明细与页脚落款 |

视频通过 `app.py::render_demo` 内嵌在落地页产品橱窗下方（`st.video`，静音、循环、自动播放，可暂停/全屏）；mp4 随仓库一起部署，Streamlit Cloud 直接分发，不依赖第三方视频站。

录制脚本在 `tools/demo_video.py`：Playwright 起 1440×900 的窗口，注入一枚可见光标与品牌开场浮层，脚本化地完成"输入 → 点击 → 逐段滚动"，结束后用 ffmpeg 转成 H.264，便于直接贴进汇报 PPT 或课程群。默认录本地 `http://127.0.0.1:8501`；设置环境变量 `PAGELENS_BASE` 可改录线上地址（脚本会自动进入 Cloud 的应用 iframe 并计算坐标偏移）。

---

## 十、已知限制与后续可做

- 只抓静态 HTML，不做 JS 渲染；
- 单页 6MB 上限，不做 PDF / 图片内文字识别；
- 词频只做词面统计，没有 TF-IDF 与主题模型；
- 没有持久化与历史对比（如果要"定期体检 + 变化曲线"，可以接 SQLite + 定时任务）。

---

技术栈：**Streamlit · streamlit-echarts · requests · BeautifulSoup4/lxml · jieba · pandas · ECharts 5**。
