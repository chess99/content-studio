# 视频引擎选择

旧引擎实测记录：2026-11-07。制作主线与新增案例核对：2026-12-17。下表比较工程能力、现有工作区适配和维护成本；没有使用统一素材完成跨产品质量、费用与速度测试，因此不作综合质量排名。

| 工具 | 优先考虑的需求 | 对本工作区的选择 |
|---|---|---|
| [Hypit](https://github.com/hypit-ai/hypit) | 参考片改编、目标口播驱动的字幕/画面关系、人物/产品/语言变体、显式保留生成素材 | 选入原版 skill 与参考；固定 npm 运行时作为可选引擎。现有项目继续沿用自己的格式 |
| [HyperFrames](https://github.com/heygen-com/hyperframes) | HTML/CSS/GSAP/Canvas 自由动效、产品演示、确定性渲染与时间线预览 | 现有动态视频默认，已提供稳定包装器、镜头检索与审片工具；优先在此复用语义关键点 |
| [Remotion](https://www.remotion.dev/docs/ai/skills) | React 组件、参数化视频、复杂数据图表、可追溯结构化知识视频 | 现有知识工厂使用；字幕、配音与关键点能力在当前链路增补。许可按官方商业条款核对 |
| [OpenFilm](https://github.com/openfilm/openfilm) | 希望 Agent 与人共同编辑 HTML 镜头，直接改元素与时间线，导出到常见剪辑器 | 值得在手工精修需求增长时评估。MIT；其 `frame(t)` 与可回写编辑器有吸引力，但当前与已接入 HTML 路线重叠，未安装验证 |
| [Diffusion Studio](https://github.com/diffusionstudio/editor) | 原始素材剪辑、去口头词、字幕、长视频选段，以及画布操作回写代码 | 作为素材编辑器候选。SolidJS/JSX、桌面应用与 MCP 是另一套工程/交互体系，当前未安装验证；MPL-2.0 |
| [OpenMontage](https://github.com/calesthio/OpenMontage) | 研究、写稿、素材检索/生成、3D 与视频合成的整套生产编排 | 适合参考任务覆盖面。其完整编排与本工作区职责重叠，未整体引入；AGPL-3.0 |
| [Revideo](https://github.com/midrender/revideo) | TypeScript 代码动画与参数化视频应用 | MIT 的备选框架；本工作区已有两个执行后端，暂未发现必须新增此后端的能力缺口 |

Hypit 在“参考片变成可反复改编的工程”这一方向有清晰且完整的设计，属于值得认真评估的候选。选择它的依据是语义时间、可替换组件与 Run 输出复用，star 数只反映关注度。它要求 Agent 实际理解和重建参考片；不同风格的还原质量、生成模型一致性和批量成功率仍须用具体片子验证。

## 2026-12-17：把选型单位从整部片改成单镜

统一制作入口见 [视频制作](../skills/motion-video-workflow/SKILL.md)。默认复用 HyperFrames。直接用现有 HTML、Canvas、React 或剪辑工程能表达清楚时，不叠加片单；混合录制、程序镜头和生成素材时，用轻量本地片单组装。已有结构化知识厂继续服务固定版式和逐句信源。暂不切换全部引擎，也不把大量外部 skills 设成必读。

- **浙大猫学长。** [Vibe Motion 组织首页的当前做法](https://github.com/vibe-motion#我现在怎么做) 将老脚手架和 skills 列为早期做法，当前偏向从 MotionFace 选一两种表达参考、直接写 HTML/Canvas，再按动作挑声音。实看 [Moonshot](https://github.com/vibe-motion/skills/blob/main/brand-launch-video-star/assets/moonshot-product-hypercut.gif) 的公开无声 GIF：约 2.6 秒给输入、4 秒转换为进度、9.4–10.8 秒让结果停留、12 秒左右抽取圆环接落版。对比 [Burger King](https://github.com/vibe-motion/skills/blob/main/brand-launch-video-star/assets/burger-king-flame-shift.gif)：主体位置承接快切，中间用纯字卡留出停顿。读 [发布片教程](https://github.com/vibe-motion/skills/blob/main/brand-launch-video-star/SKILL.md) 与 [半开区间检查](https://github.com/vibe-motion/skills/blob/main/brand-launch-video-star/scripts/validate-timeline.mjs)。从中保留起势、落点、刹停、留读和承接。[弹弓教程](https://www.douyin.com/video/7612896725929381183) 约 46–81 秒把支架、弹性绳、弹丸和边界拆开，分别定义动作和约束。后段再补回弹与高速模糊。[多光标作品](https://www.douyin.com/video/7712768160419614003) 约 4 秒用口令打断节拍，随后拉远揭示手机与显示器。前者示范怎样实现动作，后者展示声音和取景如何改变观众的判断。技能与预览并无统一许可，未搬运上游代码、预览、音频或品牌素材。
- **知识与产品。** [Four Clocks 分镜](https://github.com/kiselas/every-frame-is-code/blob/main/examples/gps/SCRIPT.md) 让同一个定位点跨地图、信号环与测距球变化；可学的是让一个对象承担解释。[可复现产品录屏实现](https://github.com/ashrafchowdury/programatic-demo/blob/main/flows/smoke.ts) 将真实操作与后期镜头处理分开；保留实际界面与结果停顿，镜头运动只帮助观众看清证据。
- **已有实拍与人手精剪。** [FireRed OpenStoryline](https://github.com/FireRedTeam/FireRed-OpenStoryline) 展示开箱、Vlog 与基于语音的粗剪。[OpenFilm](https://github.com/openfilm/openfilm) 展示编辑后的局部改动如何随项目保留；借其可修订的思路，不为内部工作区部署新的编辑器。确需进专业剪辑软件时，评估 [Remotion OTIO 导出](https://www.remotion.dev/docs/opentimeline/export)，复杂镜头可能需预渲染，不承诺无损工程互通。
- **资讯与合成。** [AP 编辑规范](https://www.ap.org/the-definitive-source/announcements/ap-updates-newsroom-standards-for-artificial-intelligence/) 把辅助生成与可用于新闻证明的图像分开。在本工作区，真实来源、日期、口径是资讯成片的一部分；示意图可以解释，不能充当现场证明。按实际渠道规则复核标识，见 [抖音规范](https://trust.douyin.com/article/7151778480801102)。
- **预算。** 文案和声音稳定后再买难替代的镜头。[豆包语音 3.0](https://docs.volcengine.com/docs/doubao-voice/billing-instructions?lang=zh) 的后付费例价是每万计费字符 ¥1.50，1000 纯汉字按两倍计约 ¥0.30；[方舟](https://docs.volcengine.com/docs/ark/model-pricing?lang=zh) 示例中，Seedance 2.5 的 5 秒 720p、16:9、无输入视频约 ¥7.56，480p 样片和正式片各计费。均为研究时的官方口径，不是预算保证；实际画幅、音频、参考视频、重试和地区都可能改变费用。工作区默认不触发生成视频；需要时先写下为什么录制、程序动画或静图不够、镜头允许试几版以及失败后的替代，并保留选定的本地素材和来源。

## Hypit 接入边界

- `vendor/hypit-ai/hypit/` 保留原版 skill、全部配套参考和许可证；`discovery: false`，由动态视频入口按需读取。精确提交、跟踪 tag 与摘要在 `vendor/skills.json`。
- `apps/hypit-video/` 用 npm 安装发行包并固定完整依赖，不复制整个上游 monorepo。`v0.3.1` 是本次核对时已发布的版本；主分支准备中的 0.3.2 未进入 npm 官方源。
- 本地编排负责外部内容路径、已有授权、事实来源与交付检查。上游的全局安装、默认模型网关、自动升级和账户连接不自动进入工作区默认流程。
- 内部制作可依许可证使用；多租户托管、商业再分发和品牌呈现按其 [附加许可条件](../vendor/hypit-ai/hypit/UPSTREAM-LICENSE) 处理。将工作区工具作为产品分发给第三方时重新核对该用途。

当前主线为 HyperFrames / Remotion；有明确参考片改编与变体需求时可选择 Hypit。需要大量手工素材精剪、画布操作与 Agent 双向协作时，再以同一条真实任务比较 OpenFilm 与 Diffusion Studio。选型以工程可编辑性、改动成本、成片表现和维护负担为准。

## 可跨引擎复用的能力

`tools/semantic_timing.mjs` 把接受后的音频证据与目标台词绑定，输出字幕和具名关键点，不依赖 Hypit 代码。知识视频准备器直接消费这些值；HTML/Canvas 和声音工具可消费同一份秒/帧事件。`tools/asset_reuse.py` 为 Fish 项目生成器核对请求和产物，避免仅凭文件存在而沿用旧配音。

参考片学习记录原片证据及其叙事作用，改编使用目标脚本、目标素材与实际表演时间。可复用格式不承诺复用原片的传播效果。具体契约见 [口播时间戳](../skills/video-audio-workflow/references/speech-timing.md) 与 [Hypit 改编入口](../skills/motion-video-workflow/references/hypit.md)。

## 验证范围

2026-11-07 在 macOS 上验证 Hypit 固定版安装、版本识别、外部工程边界、Source/Run 检查和计划；完成无模型调用的 2 秒本地文字视频导出，检查 H.264、30 fps、320×240，并打开联系表。知识工厂完成 3 秒技术样片，关键点在 1.2 秒进入、2.5 秒退出；检查了落点前后帧、字幕、视频参数与音轨。两份样片及报告保留在外部临时目录，测试音频和时间戳为夹具。

知识工厂、动态视频、Hypit 入口和工作区相关回归共 37 项通过；三个修改后的自研 skill 通过 `quick_validate.py`，类型、结构和 vendor 摘要检查通过。验证覆盖导入、版本绑定、重复词句、读法映射、关键点换算、画面区间、配音复用与局部重做。真实语音识别精度、人物生成、完整参考片还原质量、批量费用与跨工具同素材比较尚未实测。

2026-12-17 验收：用两段独立的 30 fps Canvas 动效和一张本地证据摘要静帧组装 15 秒竖屏样片。逐帧编码与 FFmpeg 装配验证 450 帧、H.264、540×960 和单条 AAC 音轨，抽看出入点以及动作前后帧。HyperFrames 检查阶段可运行，当前云端其渲染进程提前结束；本次样片用同一 Canvas 绘制函数在本地 Chromium 逐帧捕获，再由片单合成。没有实测供应商出声、真机播放或资讯与产品长片，也未调用付费接口。
