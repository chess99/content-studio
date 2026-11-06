# 视频引擎选择

核对日期：2026-11-07。下表比较工程能力、现有工作区适配和维护成本；没有使用统一素材完成跨产品质量、费用与速度测试，因此不作综合质量排名。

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
