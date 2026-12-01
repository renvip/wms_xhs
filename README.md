<img src="images/logo.png" alt="万木生 logo" width="120"/>

---

[![License: CC BY-NC-SA 4.0](https://img.shields.io/badge/License-CC%20BY--NC--SA%204.0-lightgrey.svg)](https://creativecommons.org/licenses/by-nc-sa/4.0/)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![Vue 3](https://img.shields.io/badge/vue-3.x-green.svg)](https://vuejs.org/)

# 万木生 - 小红书AI图文生成器

> 让传播不再需要门槛，让创作从未如此简单

一句话生成完整的小红书图文：AI 自动产出爆款标题、分页正文与封面配图，多用户 SaaS 化运营，支持订阅与余额计费。

## ✨ 功能特性

- **一句话生图文**：输入主题 → AI 生成 6-9 页大纲 → 逐页生成配图，全程 10-20 秒
- **多用户 SaaS**：注册登录、余额/订阅双计费、每日生图限额、礼品卡兑换
- **管理后台**：套餐管理、礼品卡批量生成与导出、用户管理
- **历史记录**：按用户隔离的作品库，支持搜索、统计、一键下载
- **自定义 API Key**：用户可绑定自己的模型服务，绕开平台计费
- **移动端骨架**：Expo React Native 项目已就绪（`mobile/`）

## 🏗️ 技术架构

### 后端
- **语言**: Python 3.11+
- **框架**: Flask + flask-jwt-extended + flask-limiter + SQLAlchemy
- **AI 模型**: 兼容 OpenAI 接口与 Google Gemini（文案 + 图片生成）
- **包管理**: uv

### 前端
- **框架**: Vue 3 + TypeScript
- **构建**: Vite
- **状态管理**: Pinia

---

## 📦 部署

### 方式一：Docker 部署

```bash
# 构建镜像
docker build -t wms-xhs:latest .

# 启动（需同目录准备 .env，模板见 .env.example）
docker-compose up -d
```

访问 http://localhost:12398 即可使用。

**生产环境环境变量（重要，见 `.env.example`）：**

```bash
# .env（与 docker-compose.yml 同目录，compose 会自动注入）
JWT_SECRET_KEY=<随机密钥>        # 必设：python3 -c "import secrets; print(secrets.token_hex(32))"
ADMIN_USERNAME=admin             # 生产必设：启动时自动创建该管理员账号
ADMIN_PASSWORD=<强密码>          # 未设置时首位注册用户会自动成为管理员（仅限本地开发）
SUBSCRIPTION_DAILY_LIMIT=50      # 订阅用户每日生图限额（北京时间 0 点重置）
RATELIMIT_STORAGE_URI=memory://  # 多 worker 部署建议改 redis://host:6379/0
```

> ⚠️ 面向公网部署时必须设置 `ADMIN_USERNAME/ADMIN_PASSWORD`，否则攻击者可在你之前
> 抢注首个账号接管管理后台。HTTPS（JWT 走明文 HTTP 会被窃取）与反向代理同理必配。

### 方式二：本地开发部署

**前置要求：** Python 3.11+、Node.js 18+、pnpm、uv

```bash
# 1. 克隆项目
git clone https://github.com/renvip/wms_xhs.git
cd wms_xhs

# 2. 配置 API 服务（填入你的 Key，或启动后在 Web 设置页配置）
cp text_providers.yaml.example text_providers.yaml
cp image_providers.yaml.example image_providers.yaml

# 3. 安装并启动后端
uv sync
uv run python -m backend.app     # http://localhost:12398

# 4. 安装并启动前端（开发热更）
cd frontend && pnpm install && pnpm dev   # http://localhost:5173
```

---

## 🎮 使用指南

### 基础使用
1. **注册登录**：首次注册后充值或兑换礼品卡获得额度
2. **输入主题**: 在首页输入想要创作的主题，如"如何在家做拿铁"
3. **生成大纲**: AI 自动生成 6-9 页的内容大纲
4. **编辑确认**: 可以编辑和调整每一页的描述
5. **生成图片**: 点击生成，实时查看进度
6. **下载使用**: 一键下载所有图片

### 进阶使用
- **上传参考图片**: 适合品牌方，保持品牌视觉风格
- **修改描述词**: 精确控制每一页的内容和构图
- **重新生成**: 对不满意的页面单独重新生成

---

## 🔧 配置说明

配置支持两种方式：**Web 界面配置（推荐）** 或直接编辑 YAML 文件。

### 文本生成配置（`text_providers.yaml`）

```yaml
active_provider: openai

providers:
  openai:
    type: openai_compatible
    api_key: sk-xxxxxxxxxxxxxxxxxxxx
    base_url: https://api.openai.com/v1
    model: gpt-4o
```

### 图片生成配置（`image_providers.yaml`）

```yaml
active_provider: gemini

providers:
  gemini:
    type: google_genai
    api_key: AIzaxxxxxxxxxxxxxxxxxxxxxxxxx
    model: gemini-3-pro-image-preview
    high_concurrency: false  # 高并发模式

  # 智谱 CogView-3-Flash：免费文生图（每月自动续额度），可作备用/体验通道
  # 注意：仅支持文生图（无参考图编辑），中文封面文字渲染弱于 Nano Banana Pro
  zhipu_free:
    type: image_api
    api_key: <智谱开放平台 API Key，open.bigmodel.cn 注册获取>
    base_url: https://open.bigmodel.cn/api/paas/v4
    model: cogview-3-flash
    image_size: 2K

  # Right Code 绘图接口：异步任务制（提交返回 task_id，自动轮询取结果）。
  # 注意：① 不同模型必须选对接口——GPT Image 系走 OpenAI Images 协议，
  # Nano Banana（Gemini）系走 generateContent 协议，模型名须与 Key 绑定渠道一致；
  # ② base_url 是否带业务前缀（如 /draw）取决于 Key 绑定的渠道：
  # 遇到 403「API Key 仅允许访问绑定渠道」时，先尝试去掉前缀走站点根路径
  rightapi_gpt_image:
    type: image_api
    api_key: <Right Code API Key，rightapi.ai 获取>
    base_url: https://www.right.codes   # Key 绑定渠道走根路径；带 /draw 前缀的渠道则填根+/draw
    model: gpt-image-2         # 接口协议按模型名自动分配，无需手动配端点
    # endpoint_type: auto      # 默认按模型推断：gpt-image* → OpenAI Images；
                               # nano-banana / gemini-*-image → generateContent。也可手动指定
    async_poll: true           # 开启异步任务轮询
    # size: 1536x2048          # 可选：像素直传覆盖（默认按比例映射，宽高为 16 的倍数）
    # quality: high            # 可选：auto/low/medium/high（2.5/2.6 另支持 xhigh/max）
    # poll_timeout: 300        # 可选：轮询超时秒数

  rightapi_nano_banana:
    type: image_api
    api_key: <Right Code API Key>
    base_url: https://www.right.codes
    model: gemini-nano-banana-2.1   # Nano Banana（Gemini）系 → generateContent 协议
    endpoint_type: gemini_draw      # 简写，等价 /v1beta/models/{model}:generateContent
    async_poll: true
    image_size: 4K             # Gemini imageConfig（1K/2K/4K）
```

> 图片服务商通用可选项：`response_format`（默认不发送；部分只认 b64_json 的服务商可设为 `b64_json`）；
> 异步任务制服务商加 `async_poll: true`（Right Code /draw 等，设置页表单有「异步任务模式」开关）；
> 带参考图时异步模式自动改走 `/v1/images/edits` 图片编辑端点（JSON 传图支持异步）；
> Gemini 图像模型（Nano Banana 系）端点填 `gemini_draw`。

### 高并发模式说明

- **关闭（默认）**：图片逐张生成，适合有速率限制的 API
- **开启**：图片并行生成（最多 15 张同时），需要 API 支持高并发

---

## 📝 更新日志

### v2.0.0 (2026-11-30) — 万木生 SaaS 化改造
- ✨ 多用户认证（JWT）与历史记录按用户隔离（并发写保护）
- ✨ 计费体系：余额整数分记账、订阅每日生图限额、礼品卡兑换
- ✨ 管理后台：套餐/礼品卡/用户管理、管理员重置用户密码
- 🔒 安全加固：接口限流、管理员环境变量引导、金额全链路整数分
- 🎨 品牌升级：红墨 → 万木生，全新新芽 logo
- 📱 Expo React Native 移动端骨架

---

## 📄 开源协议

### 个人使用 - CC BY-NC-SA 4.0

本项目基于 [RedInk](https://github.com/HisMax/RedInk)（作者默子 Histone）改造而来，原始作品采用 [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) 协议，本衍生项目沿用相同协议分发。

**你可以自由地：**
- ✅ **个人使用** - 用于学习、研究、个人项目
- ✅ **分享** - 在任何媒介以任何形式复制、发行本作品
- ✅ **修改** - 修改、转换或以本作品为基础进行创作

**但需要遵守以下条款：**
- 📝 **署名** - 必须给出适当的署名，提供指向本协议的链接，同时标明是否对原始作品作了修改
- 🚫 **非商业性使用** - 不得将本作品用于商业目的
- 🔄 **相同方式共享** - 如果你修改、转换或以本作品为基础进行创作，你必须以相同的协议分发你的作品

### 商业授权

如需将本项目用于**商业目的**（付费服务、SaaS 运营、集成到商业产品等），请联系原始作者获取商业授权：

- 📧 Email: histonemax@gmail.com
- 💬 微信: Histone2024（请注明"商业授权咨询"）

---

## 🙏 致谢

- [RedInk](https://github.com/HisMax/RedInk) by 默子 (Histone) - 本项目的上游原始作品
- [Google Gemini](https://ai.google.dev/) - 强大的文案生成能力
- [Linux.do](https://linux.do/) - 优秀的开发者社区
