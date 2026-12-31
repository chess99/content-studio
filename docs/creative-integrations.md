# 创作能力集成

2026-11-07 核对上游，2026-12-31 更新任务入口。此文记录生产工具的选型、维护边界和验证方式。上游精确版本与本地摘要见 `vendor/skills.json`。视频引擎的具体取舍见 [视频引擎选择](video-engine-selection.md)。

## 能力分工

| 任务 | 本地入口 | 执行方式 |
|---|---|---|
| 选题转制作任务、跨形态组合 | `content-producer` | 根据读者目标选择已有工作流 |
| 模糊需求、传播策略、概念与叙事设计 | `creative-direction` | 自研创意编排，按需调用行业方法与固定版本的上游参考 |
| 多项目宣传和复盘 | [产品企划](../skills/product-campaign/SKILL.md) | 从可验证的结果选题，按渠道和时间窗口复盘 |
| 长文与图片轮播 | `longform-workflow`、`image-post-workflow` | 保留现有研究、写作和图片质检链路 |
| 信息图、机制图、知识漫画 | `visual-storytelling` | 自研编排，按需读取宝玉布局与叙事参考 |
| 可追溯口播与数据知识视频 | `knowledge-video-workflow` | 现有 Remotion 工厂与配音、字幕管线 |
| 产品演示、自由动效、素材剪辑 | `motion-video-workflow` | [按镜头选工具](../skills/motion-video-workflow/SKILL.md)，可用实录、三维、绘制、代码、生成、混合或现有剪辑工程 |
| 参考片改编、人物/台词/产品/语言变体 | 动态视频的 `hypit.md` | 可选 Hypit 固定版与外部内容工程 |
| 参考片学习、镜头与风格检索 | 动态视频的 `reference-study.md` | 参考片分析、本地参考库、关键点抽帧 |
| 公众号草稿 | `wechat-publish` | 保留现有明确授权边界 |

HTML 制作台的编辑界面复用 HyperFrames。其他工具可直接交整片或[导出独立镜头](conform-shot.md)。工作区负责稳定入口、外部资产路径、版本固定和成片检查；不维护另一套时间线编辑器。知识视频工厂继续承接结构化脚本与事实来源约束，已有项目无需迁移。

参考片格式复用可按需选择 Hypit 及其 Studio。`vendor/hypit-ai/hypit` 保存 `v0.3.1` 原版 skill、参考与附加许可；`apps/hypit-video` 固定可安装发行包与依赖。两者独立维护，默认不参与普通视频制作，也不自动连接 HypiHub 或其他模型账户。

## 上游核对与选择

| 来源 | 核实的能力与边界 | 集成方式 |
|---|---|---|
| [归藏产品视频](https://github.com/op7418/guizang-product-video-skill) | 真实组件接入、影片方向、音效混音和审片；主体 AGPL-3.0，fallback 素材另有 BUSL-1.1 条款 | 完整 vendor、保持原样。由产品演示参考接入，默认使用产品自身素材 |
| [HyperFrames](https://github.com/heygen-com/hyperframes) | HTML 可定位时间轴、编辑预览、逐帧渲染、检查与抽帧；Apache-2.0 | vendor 四个核心技术 skills；运行时使用固定 npm 版本，本地 app 提供统一入口 |
| [宝玉 skills](https://github.com/JimLiu/baoyu-skills) | 信息图布局与风格、漫画分格与角色连续性；MIT | vendor 信息图和漫画两个目录及根许可证；自研 workflow 按需读取参考 |
| [Remotion 官方 skills](https://github.com/remotion-dev/skills) | React 视频、字幕与渲染知识 | 现有 Remotion 应用继续维护；本轮不另添重复自动发现入口，未复制该 skill 仓库 |
| [ai-video-skill](https://github.com/TimoteoAltobrando/ai-video-skill) | 覆盖原片剪辑、生成素材、音乐和多画幅；依赖多种外部服务，流程中有多轮固定确认 | 参考其任务覆盖范围；未复制源码，素材剪辑使用自研流程与本地工具 |
| [Opus video recipes](https://github.com/bilaldemirerr/opus-video-recipes) | 可查看提示词、工程及成片的案例集合 | 用于检验可编辑代码视频路线；案例不进入正式 workflow 依赖 |
| [Orbit](https://github.com/YvanKOB/orbit) | 原生录屏、光标与缩放编辑、录制接口 | 作为真实产品素材采集候选；未安装、未实测，不列为必需能力 |
| [fal 模型接口](https://fal.ai/models/fal-ai/heygen/v3/video-agent/api) | 提供远程生成视频的服务接口 | 按项目按需使用；不绑定账户、不新增默认付费后端 |
| [video-shotcraft](https://github.com/Vincentwei1021/video-shotcraft) | Apache-2.0 的 124 张镜头卡、150 个变体、Remotion 参考实现与共享组件 | 按路径选入 vendor，保持上游字节原样；本地参考库检索，不安装上游工作台与发布器 |
| [mg-styles-15](https://github.com/Vincentwei1021/mg-styles-15) | MIT 的 15 种风格提示词、共享提示词模板和审片标准 | 选入文字参考，沿用现有 HyperFrames 的 Canvas/GSAP 渲染，不复制 500 MB 级案例站 |
| [video-talkcraft](https://github.com/Vincentwei1021/video-talkcraft)、[anything2explainer](https://github.com/Vincentwei1021/anything2explainer) | 口播语义拍、配音驱动画面、镜头质检；PolyForm Noncommercial 1.0.0，商业使用需作者事先授权 | 保留来源指引，本次未复制代码、卡片或模板，不作为生产依赖 |
| [Serge Shima 的 creative-director-skill](https://github.com/smixs/creative-director-skill) | 问题与需求理解、创意生成方法、概念层次、叙事结构；CC BY 4.0 | 选择六份入口与方法文件并保留原 README、署名与许可；自研流程按需读取，不采用获奖阈值与固定数量循环 |
| [Motion Creative Strategy Team](https://github.com/motion-team/creative-strategy-skills) | 受众情境与传播角度、创意构思、评论材料分析；MIT | 选择三个参考 skill；按当前任务适配，完整投放漏斗和营销服务不进入默认流程 |
| [tvc-director](https://github.com/Ethanxwang/tvc-director) | 产品广告的 treatment、资产一致性和视频提示词流程 | 已读入口，未复制；绑定特定模型、固定产品出镜规则和多轮确认，与通用内容入口的范围不同 |

模型名称不进入工作流契约。创作判断由当前 Agent 完成，交付工程记录真实工具版本、素材来源和渲染参数。

## 创意策划与分层使用

`creative-direction` 承接只有目标、感觉或参考的需求，形成观众情境、传播主张、证据、概念和可执行的叙事。已有概念可以从导演设计开始，已有分镜或单镜头修改直接进入制作。`content-producer` 负责交付组合，媒体工作流负责生产；选定方案向下传递，避免相互调用时重新策划。

行业知识按用途组织为判断方法。问题定义借鉴 Design Council、IDEO.org 与 BetterBriefs；信息聚焦和记忆检查参考 Heath 兄弟；传播承诺与画面叙事参考 Ogilvy 的公开资料；叙事对照与广告执行参考 Duarte 和 Google ABCD。各来源、用途、范围与版权处理见 [方法来源](../skills/creative-direction/references/method-sources.md)。本地只保留简短概括与链接，不将书籍和课程正文搬入仓库。

两个新增上游集合是方法参考。Serge Shima（与 Paul Deadcough 合作）的材料按 CC BY 4.0 保留署名及许可，本地任务适配写在自研 skill 中，原文未改。Motion 的材料保留 MIT 许可证。所有引入条目均关闭自动发现，避免同名角色和另一套流程抢占入口。

参考集合的限制参与选型。上游获奖对标与自评分没有形成可验证的效果保证；案例库中的未核验链接、固定情绪等级、固定提案数量及长篇投放矩阵均未成为本地默认要求。受众解释区分证据与假设，评论分析兼看反例，传播目标也覆盖理解、共鸣与审美体验。

完整正式视频默认独立审片，概念阶段与成片阶段分别判断。评审只给实际观察到的部分结论，记录版本与时间码；缺少工具时说明未验证范围。局部修改按影响范围复核，不重复整套创意流程。

## 源码与本地编排

新增上游副本设置 `discovery: false`，由自研入口按需加载。上游的安装方式、账号引导、输出目录和发布流程不自动成为工作区默认行为。这样可以保持源码与上游逐字一致，也让本地适配集中在 `skills/` 和 `apps/`。

- 直接 vendor：适合维护活跃、许可清楚且有可复用技术参考的项目。
- 自研流程：负责创作任务选择、资产边界和已有工具的衔接。
- 本地补丁：只在确有必要时使用；`localPatches` 标明文件与原因，同步工具拒绝覆盖。
- 云端服务与原生采集应用：通过素材或明确接口连接，不复制完整产品进入仓库。

HyperFrames 四个目录保持兄弟目录布局，保留相互引用；其他可选扩展未安装，只有任务需要时再评估。

## 镜头参考与制作入口

`video.mjs library` 为人和 Agent 提供同一份索引。浏览器支持目的搜索、类别过滤、排版后的参考正文与原作链接；命令行提供 `list --json` 和 `show`。参考页只读、只监听本机，无额外编辑状态与复制维护的镜头文案。正文中的 HTML 与可执行链接按惰性文字处理。

镜头库提供可复用的运动关系、时值和实现；影片仍从内容与真实素材设计。新建 HTML 工程支持 `--runtime canvas`，通过 HyperFrames 原生 `hf-seek` 驱动 `renderAt(t)`，继续使用同一编辑器。原有时间线与 Remotion 工程沿用各自链路。

`cues.json` 将画面动作与声音落点放在同一张秒级时间表里。`media_review.py --cues` 在均匀抽帧外增加落点及前后画面，并在报告中保留对应关系。工具不自动评判剪辑质量、字级同步或听感；验收继续依赖播放与具体时间码证据。

`video-shotcraft` 的示例页面截图与音频未选入，依赖纹理的镜头需替换为当前产品素材。保留了参考实现所需的共享组件与布局 JSON，不能将示意页面和数据直接当作产品事实。上游 `SKILL.md` 为审计入口，默认流程由本地 workflow 定义。

## 声音能力

声音入口为 `video-audio-workflow`。已有 Fish/Qwen 配音继续使用，新增工具负责素材候选与许可记录、文件内起音/峰值定位、人声活动区间让位、分轨混音、双遍响度与 AAC 编码后复测。混音参数与测量结果保存在外部工程，具体听感由成片审查确认。

`vibe-motion/skills` 已停止维护；独立的 `vibe-motion/sound` 公开版只含 Freesound 检索下载，多库、BGM 与人声处理属于另外获取的版本。其公开源码无许可证文件，本工作区未复制代码。自研音效入口保留搜索相关性，默认筛选 CC0，并保留下载量、评分人数、描述与预览版本信息。现有 HyperFrames Openverse 检索继续可用，超时与缺项可显式转入离线选材。

知识视频导出已接入共享声音工具。有 `audio-plan.json` 时加入音乐和音效，否则保持已有配音；检查报告绑定成片哈希，替换视频后旧报告不能验证新版本。模型选型、素材库与实际使用边界见 [声音来源与模型](../skills/video-audio-workflow/references/sources-and-models.md)。本轮未调用收费生成服务或安装音乐、降噪模型。

## 维护与验证

```sh
python3 tools/workspace_doctor.py
python3 tools/sync_vendor_skills.py --check
python3 tools/sync_vendor_skills.py hyperframes hyperframes-cli hyperframes-registry media-use
python3 tools/sync_vendor_skills.py baoyu-infographic --locked
```

普通同步跟踪登记 ref，`--locked` 使用登记 commit。同步前检查本地摘要，已有改动或补丁会阻止替换。多个同源 skill 共用一次临时 checkout。根许可证通过 `extraFiles` 一并复制；仓库 `.git`、缓存和依赖目录不进入 vendor。

源码更新后运行本地测试、相应上游测试与真实样片验证，再检查 diff 和摘要并提交。图片创作参考的结构校验不代表具体生图质量，图片交付仍需逐字和视觉检查。

`includePaths` 是相对 `subdirectory` 的文件或目录白名单，选入内容保留原有路径与字节；不支持通配符、路径重叠和软链。同步使用 Git 部分获取和稀疏检出，更新仍检查本地摘要并支持事务回滚。无 `SKILL.md` 的参考集合用 `entrypoint` 指定真实入口，同时设置 `discovery: false`。新增目录需显式加入清单，防止上游增加大文件后意外进入 vendor。

## 2026-10-23 验收

2026-10-23，在 macOS 上完成以下验证：

- 5 个新增或修改的自研 skill 通过 `quick_validate.py`。
- 8 项工作区工具测试、3 项视频入口测试、归藏上游的 18 项测试通过；覆盖版本恢复、同步失败回滚、补丁保护、路径边界与既有工程保护。
- 公众号应用构建完成，151 项回归测试通过。
- 6 秒基础动效与 12 秒真实公众号 Studio 演示均完成 MP4 导出；后者包含中文画面、镜头移动和 AAC 音轨。已检查解码抽帧、时长、画幅及音轨存在性。
- HyperFrames 编辑预览中能加载正确工程、显示画面和音轨时间线，并播放至片尾。

测试样片和报告保存在外部临时目录，未进入仓库。本轮未对 Windows、付费素材服务或图片生成后端做实测；音轨存在性已验证，听感保留为人工验收项。

## 2026-10-26 验证

- 两个新增上游集合可按精确 commit 同步，所有 vendor 摘要和工作区入口通过检查。
- 工作区工具与视频 app 回归覆盖按路径同步、缺文件时保留旧版本、路径与软链边界、语义和变体搜索、参考正文安全排版、只读服务和关键点时序校验。
- Canvas 起步工程在 macOS 实际导出 1280×720、30 fps、6 秒 H.264 视频；检查并移除了等待 GSAP 子时间线的告警。关键点审片生成了可打开的联系表。
- 浏览器验证参考检索和正文阅读。

该技术样片无音轨，不代表声音质量或整套上游镜头已经验收。未对 Windows、所有 Remotion demo 或收费后端做实测。

## 2026-10-27 验证

- 新增创意策划及四个接入工作流通过 `quick_validate.py`，发现入口与全部 vendor 摘要通过检查。
- 两个独立 Agent 完成三类前向任务：基于真实产品文档的模糊需求形成 44 秒视频方案；ZIP 知识内容形成机制讲解方案并区分示意与实测；已定稿字幕任务只修改指定字号。
- 检查了实际方案中的主张与来源、媒介交接、用户参与负担及任务范围。测试交付位于外部临时目录，未加入默认品牌或正式内容资产。

本次验证覆盖策划行为与层次分流，未渲染新成片、执行受众测试或验证传播效果。正式制作仍需成片审片。
