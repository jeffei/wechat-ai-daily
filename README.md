# 🤖 微信公众号 AI 大模型早报 + 具身智能周报自动化流水线 (WeChat AI Daily)

> 基于 **GitHub Actions + Google Gemini 3.x + GitHub Pages** 的全自动资讯采集、智能成稿、高质感自媒体排版与一键发文系统。零服务器成本，专为微信个人订阅号打造。
>
> - **周一 / 三 / 五**：全球 AI 大模型科技早报（深海军蓝主题）
> - **周日**：具身智能周报（机械橙主题，覆盖过去一周人形机器人重大进展）

---

## 手动生成科技热点速报

进入 [Actions → Hot News](https://github.com/jeffei/wechat-ai-daily/actions/workflows/hot_news.yml)，点击 **Run workflow**，选择 **main**，输入关键词，再点击运行。关键词会显示在运行记录中。建议使用英文产品名或型号，如 `OpenAI`、`NVIDIA`。以空格分隔的多个词需同时匹配，不自动翻译。

速报保留 Daily 的检索渠道，增查 Fortune、The Information、华尔街日报、CNBC、美联社等媒体，以及 OpenAI、GitHub 官方资料和专业技术媒体。在近 48 小时的结果中按标题去重，每个来源优先选取带正文或摘要的最新报道。仅有标题的线索和社区讨论不用于成稿。

速报由 `hot_fetcher.py` 采集，`hot.py` 调用 Gemini 综合多篇报道，`hot_template.py` 校验并排版。优先使用 Gemini 4 Hydrogen，失败时依次尝试 Gemini 4 Neon、3.8 Flash 和 3.6 Flash。热点提要不超过 100 字。正文目标 400～600 字，含标点、空格和英文最多 650 个字符，不含提要、图注和参考来源。最多三处重点短语与提要共用浅绿色底色。模型按段标记依据，程序在文末「参考来源」列出实际引用的原文 URL 并去重。正文最多插入两张引用来源的配图，图下标注实际取图媒体，复用 Weekly 的静态图和 GIF 处理流程，跳过视频。正文顶部自动附上科技速报专属封面（`docs/assets/cover_hot.jpg`），也可点击「下载栏目封面」单独保存。标题和摘要单独复制，避免在微信正文中重复。未找到两个来源、素材不足或生成校验失败时，不覆盖上次速报。

任务复用仓库的 `GEMINI_API_KEY`，需要允许 Actions 写入 main，并按下文将 Pages 发布源设为 main 的 `/docs`。成功后仅更新 `docs/hot/` 下的工作台和配图，请求 Pages 构建。点击运行摘要里的链接打开**公开**工作台，核对时间和原文后分别复制标题、摘要和正文。页面只显示最近一次成功的速报，不占用早报归档，不自动群发微信。

本地已配置密钥时，可在仓库根目录执行 `HOT_KEYWORD="OpenAI" python -m src.hot`，打开 `docs/hot/index.html` 预览。该命令不会推送。

## 📌 项目背景与核心特色

微信个人订阅号受限于官方接口权限，无法直接通过 API 进行无人值守群发。本项目采用目前业内最优雅、最稳定的**“99% 自动化 + 1% 手动极速确认”**架构：

* **双栏目智能切换**：周日自动切换具身智能周报模式，独立关键词库、独立 Gemini 写作指令、独立橙色主题模板；其余三天正常出大模型早报。
* **全球热点自动追踪**：
  * 大模型早报：TechCrunch AI、VentureBeat AI、The Verge AI、Hacker News、Hugging Face Daily Papers。
  * 具身智能周报：IEEE Spectrum Robotics、The Robot Report、TechCrunch Robotics、VentureBeat AI、The Verge、Hacker News（机器人话题）、Hugging Face。
* **Google Gemini 3.x 深度撰稿**：智能提炼高价值科技新闻，自动产出爆款标题、精炼摘要与深度锐评。
* **微信原生黄金排版**：AI 只生成 JSON 内容，不参与样式设计；固定模板保证每期视觉一致性。
* **自动生成速览海报**：基于 Pillow 自动绘制 800px 高清科技风速览长图（`summary.png`），供朋友圈及社群分发。
* **极速发文工作台**：生成专属静态网页，内置**标题复制、摘要复制、正文一键复制**，将日常发文压缩至 15 秒内。
* **历史版本自动归档**：按执行时间戳归档，严格滚动保留最新 5 期，避免仓库臃肿。

---

## 🏗️ 系统架构图

```mermaid
flowchart TD
    A[GitHub Actions 定时触发<br/>周一/三/五: 大模型早报<br/>周日: 具身智能周报] --> B[src/fetcher.py<br/>抓取全球 AI 重大科技新闻]
    B --> C[src/writer.py<br/>调用 Gemini 3.x 生成 JSON 内容]
    C --> D1[生成爆款标题 & 摘要]
    C --> T[src/template.py 固定模板渲染]
    T --> D2[生成正文 HTML]
    C --> D3[提取核心看点]
    D3 --> E[src/image_generator.py<br/>生成高清速览海报 summary.png]
    D1 & D2 & E --> F[src/builder.py<br/>组装 index.html 发布工作台]
    F --> G[src/main.py<br/>归档至 docs/ 并保留最新 5 期]
    G --> H[GitHub Pages<br/>自动部署上线]
    H --> I[📱 运营者 15 秒一键复制到微信后台发布]
```

---

## 🚀 运营者日常发文指南（15 秒极速流程）

每逢周一、三、五早上 10:00，云端自动出稿后，执行以下步骤即可完成发布：

1. **打开专属发布工作台**：
   访问你的 GitHub Pages 网址：`https://<你的用户名>.github.io/wechat-ai-daily/`。
2. **复制标题与摘要**：
   * 在页面顶部的【微信后台一键发文助手】中，点击 **【复制标题】** ➔ 粘贴至微信公众平台标题栏。
   * 点击 **【复制摘要】** ➔ 粘贴至微信公众平台摘要栏。
3. **复制并粘贴正文**：
   * 点击右上角绿色大按钮 **【📋 一键复制正文排版】**。
   * 打开微信公众号后台编辑器，光标置于正文区，按键盘快捷键 **`Ctrl + V`（Mac 按 `Cmd + V`）**。
   * 包含科技封面、固定栏目、新闻卡片与影响解读的完整排版将瞬间呈现。
4. **保存封面与摘要图（可选）**：
   * 点击 **【⬇️ 下载原尺寸摘要海报】**，可作为文章封面图或发布到微信朋友圈/社群引流。
5. **点击群发**，完成发布！

---

## 🛠️ 初次部署与环境搭建

如果你要重新部署一套或迁移到新账号，请按以下步骤操作：

### 1. 准备密钥
* 前往 [Google AI Studio](https://aistudio.google.com/) 创建并获取 `GEMINI_API_KEY`。

### 2. 配置 GitHub Repository Secrets
1. 进入 GitHub 仓库 ➔ **Settings** ➔ **Secrets and variables** ➔ **Actions**。
2. 点击 **New repository secret**，添加：
   * `GEMINI_API_KEY`: 填入你的 Google Gemini API 密钥。
   * `SERVERCHAN_KEY`: *(可选)* 填入 Server酱 SendKey，用于出稿后向手机微信推送提醒。

### 3. 配置 GitHub Actions 读写权限
进入仓库 ➔ **Settings** ➔ **Actions** ➔ **General** ➔ 滚动到底部 **Workflow permissions**：
* 勾选 **`Read and write permissions`** ➔ 点击 **Save**（确保机器人能自动提交生成的文章）。

### 4. 开启 GitHub Pages
进入仓库 ➔ **Settings** ➔ **Pages**：
* **Source**: 选择 `Deploy from a branch`。
* **Branch**: 选择 `main` 分支，目录选择 `/docs` ➔ 点击 **Save**。
* 稍等 1~2 分钟即可生成你的专属网站。

---

## 📂 项目目录结构说明

```text
wechat-ai-daily/
├── .github/
│   └── workflows/
│       └── daily_news.yml      # GitHub Actions 自动化定时工作流
├── docs/                       # GitHub Pages 静态网站根目录
│   ├── assets/
│   │   ├── cover_llm.jpg       # AI 大模型早报封面图（长期图床）
│   │   └── cover_embodied.jpg  # 具身智能周报封面图（长期图床）
│   ├── YYYY-MM-DD_HH-MM-SS/    # 历史执行版本归档（自动滚动保留最新 5 期）
│   │   ├── index.html
│   │   └── summary.png
│   ├── index.html              # 供外部访问的最新一期发布工作台
│   └── summary.png             # 最新一期速览海报
├── src/
│   ├── fetcher.py              # 全球 AI/大模型 & 具身智能新闻采集器 (RSS/API，双模式)
│   ├── writer.py               # Gemini 3.x JSON 写作、内容校验与降级引擎（双模式）
│   ├── template.py             # 固定微信内联样式模板与内容协议
│   ├── image_generator.py      # Pillow 高清信息图海报生成器
│   ├── builder.py              # 网页组装器（含一键复制逻辑与样式）
│   └── main.py                 # 主执行调度入口、历史归档清理与通知分发
├── requirements.txt            # Python 运行时依赖
└── README.md                   # 开发者与运营文档
```

---

## 👨‍💻 二次开发与功能定制指南

### 1. 本地运行与调试

```bash
# 1. 克隆仓库
git clone https://github.com/<你的用户名>/wechat-ai-daily.git
cd wechat-ai-daily

# 2. 安装依赖
pip install -r requirements.txt

# 3. 设置临时环境变量
export GEMINI_API_KEY="AIzaSy..."   # Linux/macOS
# $env:GEMINI_API_KEY="AIzaSy..."  # Windows PowerShell

# 4. 执行完整流程测试
python src/main.py
```
运行完成后，可在本地浏览器直接双击打开 `docs/index.html` 预览效果。

---

### 2. 核心模块定制方式

#### A. 修改新闻抓取源 (`src/fetcher.py`)
可在 `aggregate_news()` 中增减 RSS 订阅源或爬虫源。例如增加国内媒体、arXiv 论文或特定行业科技源。

#### B. 调整内容与固定模板
* **内容写作**：修改 `src/writer.py` 的 `SYSTEM_PROMPT`，AI 只输出纯文本 JSON。
* **内容协议**：`src/template.py` 的 `ARTICLE_SCHEMA` 定义 `title`、`digest`、`highlights`、`trend`、`news`、`commentary`；新闻分类固定为 `focus`、`industry`、`business`。
* **微信样式**：只修改 `src/template.py` 的 `render_article()`，栏目顺序、配色、图片与内联 CSS 统一由代码维护，不再要求 AI 排版。正文中的特殊字符自动转义，错误 JSON 会触发原有重试流程，不会作为 HTML 发布。
* **保留原有功能**：标题/摘要/正文复制、速览海报、模型降级、历史归档和通知流程不变。已移除人物插画，仅保留顶部科技封面。
* **验证**：运行 `python -m unittest discover -s tests -v`。历史已生成页面不会自动重新排版，新模板在下一次生成时生效。
* **模型调用机制**：
  * 首选 `gemini-3.8-flash`（带 3 次 503 弹性退避重试）。
  * 自动无缝降级至 `gemini-3.6-flash` 及当前 API Key 授权的其他 3.x 活跃模型，坚决剔除已下线的 2.x/1.x 旧模型。

#### C. 修改海报设计与尺寸 (`src/image_generator.py`)
* 海报默认宽度为 800px，采用深蓝微质感卡片风格。
* GitHub Actions 运行环境在 `.github/workflows/daily_news.yml` 中自动安装了 `fonts-wqy-microhei` 矢量中文字体，确保云端文字渲染清晰无乱码。

#### D. 修改定时发送时间与频率 (`.github/workflows/daily_news.yml`)
修改 workflow 中的 cron 表达式：
```yaml
on:
  schedule:
    # 目前设置为：周一/三/五 + 周日 中国时间 08:00 (即 UTC 00:00)
    - cron: '0 0 * * 0,1,3,5'
```
* 如需每天早上 8:30 执行，可修改为：`'30 0 * * *'`（UTC 00:30）。

---

## ❓ 常见问题排查 (FAQ)

#### Q1: 打开 GitHub Pages 出现 404？
* 确认仓库 **Settings ➔ Pages** 已启用，Source 为 `Deploy from a branch`，分支为 `main`，目录为 `/docs`。
* 首次启用或刚提交后，GitHub 需 1~2 分钟构建，可在 Actions 页面查看 `pages build and deployment` 进度。
* 强制刷新浏览器缓存（`Ctrl + F5`）或在隐身窗口打开。

#### Q2: 遇到 Gemini 接口返回 HTTP 503？
* 503 代表 Google 全球集群瞬时流量高峰（`high demand spike`）。代码已内置 3 次指数退避自动重试，通常几秒内即可恢复；若持续高峰，会自动降级调用 `3.6-flash`。

#### Q3: 复制到微信后台后图片无法加载？
* 微信会在粘贴富文本时实时下载图片并转存到腾讯 CDN。请确保封面图片使用的是绝对路径（如项目已配置好的 GitHub Pages 图床链接）。

---

## 📄 License
MIT License. 欢迎自由 Fork、修改与分发！
