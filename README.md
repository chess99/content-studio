# Content Studio

本地优先的内容创作工作区。把选题、产品更新和已有素材做成文章、图片或视频，保留可编辑工程，按需对接发布工具。

## 从任务开始

| 想完成的内容 | 入口 |
|---|---|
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
| 抖音视频投稿、查询作品状态 | [抖音投稿 CLI（实验）](labs/douyin-publisher/README.md) |

可以直接描述目标和提供材料，由 Agent 选择对应入口。单项修改沿用原有文件与工程。

创作入口支持三种起点。只有需求时，由创意策划完成受众判断、传播主张和概念；已有概念时，细化叙事与导演设计；已有分镜或镜头要求时，直接制作。你可以从任一层开始，无需先学习专业术语。新视频沿用一条制作主线：先用一个关键镜头试出表达，再给每个镜头选择真实素材、程序动效或按需生成。保留可单镜替换的源工程；完整视频看实际成片，评分仅用于定位问题。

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

```sh
python3 tools/workspace_doctor.py
```

检查 Agent 入口、上游完整性与基础媒体工具。发现失效软链时：

```sh
python3 tools/workspace_doctor.py --repair-links
```

脚本保留真实目录，只修复软链。Windows 需支持 Git 软链检出及创建软链，必要时启用开发者模式。`.agents/skills/` 是发现入口，`.claude/skills` 和 `.catpaw/skills` 复用它。

视频先按[要展示的变化](skills/motion-video-workflow/references/production.md)选择每镜所需的实拍、程序动画与生成素材。已有录音可直接导入。豆包语音 3.0 支持[单段试音](skills/video-audio-workflow/SKILL.md)和[知识工厂逐场配音](skills/video-audio-workflow/references/volcengine.md)。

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

- `tools/media_review.py`：媒体参数检查、带时间码的联系表，输出到指定外部目录。
- `tools/sfx_catalog.py`：检索带许可与人类反馈的音效候选，或选取已有离线音效；下载时保留来源与声学测量。
- `tools/video_audio.py`：起音和峰值分析、关键点对位、人声优先混音、双遍响度与 AAC 编码复测。
- `node apps/motion-video/scripts/video.mjs library serve`：打开镜头与风格参考库；Agent 可通过 `library list --query "搜索" --json` 检索同一批参考。
- `tools/media_digest.py` 直接打印视频画面文字与口播，指定 `-o` 时才另存一份 `summary.md`。
- `tools/transcribe_video.py` 按需导出本地音视频的转录与字幕。
- `tools/semantic_timing.mjs`：导入绑定音频版本的词级证据，将字幕和语义关键点解析为秒/帧；见 [口播时间戳](skills/video-audio-workflow/references/speech-timing.md)。
- `chatgpt-imagegen`：供缺少原生生图能力的环境使用的兼容入口；有原生工具时优先使用原生能力。
- [media-download](skills/media-download/SKILL.md)：通用音视频调用 yt-dlp，微信视频号分享链接、B 站分 P 与抖音视频／图集使用专用脚本。

本地转换、检查和预览可以直接执行。创建平台草稿、公开发布各自遵循明确授权；密钥、登录态和模型缓存不进入 Git。

## 验证

```sh
python3 tools/workspace_doctor.py
uv run --python 3.12 --with requests python -m unittest discover -s tests -v
python3 -m py_compile tools/sync_vendor_skills.py tools/workspace_doctor.py tools/media_review.py
npm --prefix apps/motion-video test
npm --prefix apps/wx-publisher test
pnpm --dir apps/knowledge-video-factory check:structure
pnpm --dir apps/knowledge-video-factory typecheck
```

修改自研 skill 后运行 `skill-creator` 的 `quick_validate.py`。视频流程还需实际渲染、打开抽帧、播放视频与试听；技术检查不替代内容和审美判断。

文案与结果汇报的表达改进、证据及行为验收见 [直接表达的设计与验证](docs/direct-expression.md)。
