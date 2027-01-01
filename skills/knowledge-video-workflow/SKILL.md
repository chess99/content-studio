---
name: knowledge-video-workflow
description: 用录音与 SRT、数据、实拍和代码动效制作可追溯知识视频。用于把文章、数据或研究主题制作成竖屏知识视频、口播视频、动态图表视频或无真人财经视频，编排 brief、脚本、分镜、配音、字幕、渲染和质检；不用于普通图文或长文。
---

# 知识视频工作流

## 定位

新题材先走 [视频制作](../motion-video-workflow/SKILL.md)，由内容和镜头决定形式。已有知识工厂工程，或需要录音驱动的连续镜头、逐句信源、批量口播时，直接用本引擎。

题材已知但面向谁、讲清什么、如何组织观看过程仍不明确时，先用 `skills/creative-direction/SKILL.md` 确定讲解目标与概念。知识内容以理解和可追溯证据为准，不自动套用广告销售目标。已有脚本或局部修改直接沿用工程。

使用 `apps/knowledge-video-factory/` 作为确定性生产引擎，使用内容资产仓库作为唯一正式资产来源。执行前读取：

- `apps/knowledge-video-factory/AGENTS.md`
- `apps/knowledge-video-factory/docs/WORKFLOW.md`
- 内容资产仓库根目录 `AGENTS.md`
- 内容资产仓库根目录 `brand/BRAND.md`

账号级 `brand/BRAND.md` 约束定位、语气、事实边界和可选身份资产，是唯一默认生效的品牌入口。它不提供固定封面模板。只使用其中明确列出的正式资产，探索稿和参考片不作为品牌输入。`apps/knowledge-video-factory/themes/` 只提供版式、图表和动效预设，不得覆盖内容判断和外部品牌边界。

已有录音与 SRT、同一对象跨句变化、实拍与代码混剪、需要无旁白演示时，读 [连续镜头](../../apps/knowledge-video-factory/docs/STAGE.md)。先把一次操作或一条因果链组织成一个场景。多个切点共用音轨与对象状态。已有录音和无旁白段跳过配音生成，沿用现成字幕先校时间。纯素材或代码镜头可用完整画布。无论采用何种镜头，都先读 [视频制作判断](../motion-video-workflow/references/production.md)。

需要更强的机制表达或动态图解时，按 `skills/motion-video-workflow/references/reference-study.md` 搜索镜头与风格参考。先写清对象、关系和状态怎样变化，再选择注册模板或实现局部自定义镜头。自定义画面仍接收当前工程的来源、数据与实际配音时间线，不直接粘贴上游 demo 的品牌与示意数值。字幕与画面需精确跟随口播时，按 [口播时间戳与语义关键点](../video-audio-workflow/references/speech-timing.md) 导入真实词级证据。没有证据时继续使用加权字幕，并保留估计精度。

## 目录

先确定 `TOPIC_DIR`，视频项目目录固定为：

```text
VIDEO_DIR = TOPIC_DIR/video/
```

新项目从 `apps/knowledge-video-factory/projects/_template/` 初始化到 `VIDEO_DIR`。不要在 app 的 `projects/` 中创建正式选题。

## 阶段

脚本提交确认前，读取 [直接表达与必要限定](../content-producer/references/direct-expression.md)，检查口播、字幕与标题；修改后核对原有 `sourceIds` 和事实范围，再进入配音。

1. 填写 `video/input/source.md`、`sources.json` 和必要的数据文件。
2. 生成并核对 `brief.json`。
3. 生成带 `sourceIds` 的 `script.json`，等待脚本人工确认。
4. 选择与主题匹配、且不违反母品牌规则的视觉预设，生成 `storyboard.json`；按内容选择连续镜头 stage 或已有版式。
5. 脚本确认后再生成配音、字幕和时间线。
6. 生成低清预览并运行技术质检。
7. 按 `skills/creative-direction/references/creative-review.md` 完成独立内容与成片审核，修复关键问题并复核；事实、来源与本引擎门禁继续适用。
8. 用户确认低清预览后再渲染正式版。
9. 平台需要独立封面时，根据内容选择最强成片关键帧、真实素材、图片模型或混合制作。封面必须交付主题与点击理由，不套固定品牌模板，不添加无信息编号。
10. 将最终封面、字幕、标题、平台文案、来源说明和视频放入 `video/publish/`；不自动上传平台。

交付成片或收到后续反馈时，按[何时更新视频工作流](../creative-direction/references/creative-review.md#何时更新视频工作流)判断是否有值得复用的新经验。没有就不记。

## 引擎命令

声音设计与混音按 `skills/video-audio-workflow/SKILL.md` 执行。`render-project.mjs` 默认进行双遍响度处理并复测最终 AAC；项目有 `audio-plan.json` 时接入配乐、音效和环境层，同时保留原渲染人声。计划时长与 fps 必须匹配准备后的时间线，正式渲染前的人工确认继续适用。

在 `content-studio` 根目录运行：

```powershell
python apps/knowledge-video-factory/scripts/generate-fish-project.py --project-dir "<VIDEO_DIR>"
node apps/knowledge-video-factory/scripts/prepare-project.mjs --project-dir "<VIDEO_DIR>"
node apps/knowledge-video-factory/scripts/render-project.mjs --project-dir "<VIDEO_DIR>"
node apps/knowledge-video-factory/scripts/qa-video.mjs --project-dir "<VIDEO_DIR>"
```

上面第一条只用于 Fish 合成。新项目需要中文表达指令或原生字词时间戳时，根据 [火山配音](../video-audio-workflow/references/volcengine.md) 选用 3.0。自写 TSX 或叠加层按连续镜头说明加 `--with-motion`。

脚本经人工确认并将 `config.json` 的 `gates.scriptApproved` 设为 `true` 后，才运行第一条 Fish 命令；它会把完整逐场景文案发送到 Fish Audio。Fish 是正式默认配音，模型、声线和语速从项目 `config.json` 读取；`s2.1-pro-free` 用于开发和小规模生成，大规模生产可切 `s2.1-pro`。公开声线商用前核实授权。

无网络、需要零调用费或 Fish 不可用时，改用 `generate-qwen-project-local.py` 生成独立的 Qwen 音频目录；Edge 只用于工程预览。正式渲染在用户确认低清预览后增加 `--final`。所有配音脚本都传入 `--project-dir`；如果某个 provider 尚不支持外部目录，先修复适配器，不要把项目复制回 app。

## 门禁

- 每个事实性句子和图表值必须可追溯到 `sourceIds`。
- 付费配音或素材服务在脚本确认前不得调用。
- 正式渲染在低清预览确认前不得执行。
- `KnowledgeCover` 只用于工程预览；正式发布封面由上层工作流按内容重新判断，不自动把预览稿当成发布图。
- 不得自动公开发布。
