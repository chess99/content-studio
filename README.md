# Content Studio

本地优先的内容创作工作区。把选题、产品更新和已有素材做成文章、图片或视频，保留可编辑工程，按需对接发布工具。

## 从任务开始

| 想完成的内容 | 入口 |
|---|---|
| 为一个或多个项目做首批宣传、持续连载与发布后复盘 | [产品宣传与持续运营](skills/product-campaign/SKILL.md) |
| 只有目标、题材或感觉，需要创意策划与视频方案 | [创意策划](skills/creative-direction/SKILL.md) |
| 还没确定形式，或要同时做文章、图文和视频 | [内容制作](skills/content-producer/SKILL.md) |
| 博客、公众号、深度长文 | [长文工作流](skills/longform-workflow/SKILL.md) |
| 小红书、抖音图片轮播 | [图文工作流](skills/image-post-workflow/SKILL.md) |
| 信息图、机制图、知识漫画 | [视觉叙事](skills/visual-storytelling/SKILL.md) |
| 知识讲解、产品演示、资讯视频和素材剪辑 | [视频制作](skills/motion-video-workflow/SKILL.md) |
| 整段录音配 SRT、连续数据图解、已有知识工厂工程 | [知识工厂](skills/knowledge-video-workflow/SKILL.md) · [连续镜头](apps/knowledge-video-factory/docs/STAGE.md) |
| 视频配音、配乐、音效、混音与声音检查 | [视频声音](skills/video-audio-workflow/SKILL.md) |
| 下载原始视频、音频或社交平台图集 | [媒体下载](skills/media-download/SKILL.md) |
| 预览并创建公众号草稿 | [公众号发布](skills/wechat-publish/SKILL.md) |

可以直接描述目标和提供材料，由 Agent 选择对应入口。单项修改沿用原有文件与工程。

## 做一支片，再决定下一支

1. **找一个值得看完的问题。** 只有目标时先找观众所处的具体情境。已有脚本、分镜或技术路线，直接从缺的那一步开始。要学热门作品，先分清[看到了什么、为什么值得试](docs/film-direction.md)，再用自己的素材做一次新判断。
2. **先试最容易看错的几秒。** 让人看见变化，留出看懂结果的时间。[导演设计](skills/creative-direction/references/video-treatment.md)管叙事、节奏与视线。每镜可以选实录、绘制、建模、生成或混用。保留能回到原件的工程。已有剪辑软件能交片，就直接用它。
3. **交接只看实际需要。** 可用原工程交整片。分开生产时，先对齐剪入剪出状态、声音和时码。需要本地硬切时再把[连续 PNG 或录屏](docs/conform-shot.md)接入片单。任何来源的成片都能直接[按帧审片](docs/video-review.md)，记下看不懂的时刻，改后重看。
4. **连载从结果开始。** 观众能拿走什么？怎样确认他用得起来？一份真实演示可以留下短片、可保存的判断图或复现样例。按需用[本机复盘清单](docs/campaign-review.md)对照发布后的反馈和具体画面，决定下一集。

## 工作区与内容

本仓库保存制作能力。具体选题、文稿、素材、工程与成片保存在独立的 `content` 仓库，博客发布副本保存在 `blog`。优先使用调用方提供的路径；常见布局为三个同级目录，支持 macOS/Linux 与 Windows。

普通调研和工具试验直接给结论，按需附原始链接。下载的参考片、抽帧、转写和测试结果放在系统临时目录，用完清理。

制作正式作品时明确 `TOPIC_DIR`，先读取内容仓库的 `AGENTS.md` 与 `brand/BRAND.md`。保留作品、必要来源和可编辑工程。

```text
skills/                         自研任务入口与流程
vendor/                         固定版本的第三方技术参考与工具
apps/motion-video/              可编辑 HTML 视频与本地渲染
apps/hypit-video/               参考片改编与变体制作的可选引擎
apps/knowledge-video-factory/   结构化知识视频、配音与字幕
apps/wx-publisher/              公众号排版、预览与草稿
labs/xhs-publisher/             小红书发布实验
tools/                          转录、媒体检查与工作区维护
docs/                           模块设计和集成说明
```

## 开始使用

手上有一条成片时，从这里开始。在仓库根目录运行，只需 Python 3.10+、FFmpeg 和 FFprobe。把示例路径换成自己的原片和一个新的外部输出目录。

```sh
python3 tools/media_review.py "/path/to/film.mp4" --output-dir "/path/to/review-01" --player
```

独立首看时，用以 `review.html#first` 结尾的本地地址打开，或由制作者先点「无提示首看」再交屏。直接打开 `review.html` 会显示片名和问题，适合自检。先看一遍再对照落点，按 N 记意见，关闭前导出。字幕、时码、遮挡预演和播放限制见[本机审片](docs/video-review.md)。审片原始报告含本机路径，留在临时目录或已忽略的 `video/renders/`。还没有内容库时，可先在工作站仓库外用自有目录存放项目。

### 安装制作台与检查工作区

```sh
python3 tools/workspace_doctor.py
```

检查 Agent 入口、上游完整性与基础媒体工具。发现失效软链时：

```sh
python3 tools/workspace_doctor.py --repair-links
```

脚本保留真实目录，只修复软链。Windows 需支持 Git 软链检出及创建软链，必要时启用开发者模式。`.agents/skills/` 是发现入口，`.claude/skills` 和 `.catpaw/skills` 复用它。

视频按[要展示的变化](skills/motion-video-workflow/references/production.md)选择镜头。已有录音可直接导入。豆包语音 3.0 支持[单段试音](skills/video-audio-workflow/SKILL.md)和[知识工厂逐场配音](skills/video-audio-workflow/references/volcengine.md)。

按任务安装应用依赖即可。视频动效与剪辑的快速上手与渲染命令见 [motion-video](apps/motion-video/README.md)；知识视频见 [knowledge-video-factory](apps/knowledge-video-factory/README.md)；公众号排版见 [wx-publisher](apps/wx-publisher/README.md)。

## 上游能力

- 归藏：真实产品组件、影片方向、配乐与审片。
- HyperFrames：HTML 视频、时间线编辑、渲染与技术检查。
- Hypit：按需使用的参考片改编、语义编排与素材变体；原版参考在 vendor，运行时单独锁定安装，见 [接入说明](apps/hypit-video/README.md)。
- 宝玉：信息图布局与漫画叙事参考。
- human-writing：中文写作与改稿。
- Vincent：124 张镜头卡与参考实现、15 套动效风格提示词，接入可搜索的本地参考库。
- Serge Shima 与 Motion Creative Strategy Team：创意方法、受众与传播角度、概念构思参考，由本地创意策划按需调用。

新增第三方源码由本地 workflow 按需读取，保持上游原样。许可与选型说明见 [创作能力集成](docs/creative-integrations.md)，精确 commit、内容摘要、额外许可证文件和本地补丁见 `vendor/skills.json`。

```sh
python3 tools/sync_vendor_skills.py --check
python3 tools/sync_vendor_skills.py baoyu-infographic baoyu-comic
python3 tools/sync_vendor_skills.py hyperframes --locked
```

同步默认跟踪 ref；`--locked` 使用已登记 commit。存在本地补丁或未登记改动时停止，避免静默覆盖。升级后检查差异、运行相应测试并提交。

## 常用工具

- [`tools/conform_shot.py`](docs/conform-shot.md) 接收连续 PNG 或视频片段，按目标帧数居中留边，输出片单可接收的无声 MP4。
- [`tools/media_review.py`](docs/video-review.md) 读取实际帧时码、输出分页联系表。加 `--player` 在本地对照字幕、动作和遮挡，导出带时码的审片意见。
- [`tools/campaign_review.py`](docs/campaign-review.md) 读取计划与累计观测 CSV，按作品和渠道列出下次检查事项与数据缺口。
- `tools/sfx_catalog.py`：检索带许可与人类反馈的音效候选，或选取已有离线音效；下载时保留来源与声学测量。
- `tools/video_audio.py`：起音和峰值分析、关键点对位、人声优先混音、双遍响度与 AAC 编码复测。
- `node apps/motion-video/scripts/video.mjs library serve`：打开镜头与风格参考库；Agent 可通过 `library list --query "搜索" --json` 检索同一批参考。
- `tools/media_digest.py` 直接打印视频画面文字与口播，指定 `-o` 时才另存一份 `summary.md`。
- `tools/transcribe_video.py` 按需导出本地音视频的转录与字幕。
- `tools/semantic_timing.mjs`：导入绑定音频版本的词级证据，将字幕和语义关键点解析为秒/帧；见 [口播时间戳](skills/video-audio-workflow/references/speech-timing.md)。
- `chatgpt-imagegen`：供缺少原生生图能力的环境使用的兼容入口；有原生工具时优先使用原生能力。
- [media-download](skills/media-download/SKILL.md)：通用音视频调用 yt-dlp，B 站分 P 与抖音视频／图集使用专用脚本。

本地转换、检查和预览可以直接执行。创建平台草稿、公开发布各自遵循明确授权；密钥、登录态和模型缓存不进入 Git。

## 验证

```sh
python3 tools/workspace_doctor.py
uv run --python 3.12 --with requests python -m unittest discover -s tests -v
python3 -m py_compile tools/sync_vendor_skills.py tools/workspace_doctor.py tools/media_review.py tools/review_frames.py tools/review_player.py tools/conform_shot.py tools/campaign_review.py
npm --prefix apps/motion-video test
npm --prefix apps/wx-publisher test
pnpm --dir apps/knowledge-video-factory check:structure
pnpm --dir apps/knowledge-video-factory typecheck
```

修改自研 skill 后运行 `skill-creator` 的 `quick_validate.py`。视频流程还需实际渲染、打开抽帧、播放视频与试听；技术检查不替代内容和审美判断。

文案与结果汇报的表达改进、证据及行为验收见 [直接表达的设计与验证](docs/direct-expression.md)。
