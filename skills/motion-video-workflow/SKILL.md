---
name: motion-video-workflow
description: 制作或修改知识讲解、产品演示、资讯解读、定制动效和已有素材剪辑。AI 负责研究、编导、实现、组装与审片，每个镜头可用真实素材、程序动画或按需生成。交付实际视频和可编辑源工程。
---

# 自媒体视频制作

只分析参考片时直接给结论，下载、抽帧、转写和试验用系统临时目录。制作正式作品时确定 `TOPIC_DIR`，读取内容仓库 `AGENTS.md` 与 `brand/BRAND.md`，按其规则保存成片和工程。产品仓库仅供取证、录制和必要的素材读取。只改已有片段时，沿用原工程。

## 把观众要看的事定下来

只有题材或感觉时走 [创意策划](../creative-direction/SKILL.md)；已有概念但缺观看过程时读 [导演设计](../creative-direction/references/video-treatment.md)。一句话定观众看完能理解什么，再找最能证明这句话的动作。决定镜头长短的是实际说话、动作和阅读所需时间。

新做视频或重剪时先读[视频制作判断](references/production.md)。从没看过参考片的观众出发，先试一段能看出前因后果的连续画面，再确定各镜素材和动作。正式工程放在 `TOPIC_DIR/video/`，新建 HTML 工程放在 `video/project/`。

| 画面要做的事 | 首选 | 增强条件 |
|---|---|---|
| 展示功能或报告事实 | [真实产品录制](references/product-demo.md)、[原始素材](references/footage.md)、具名来源与可复核数据 | 可加镜头推近、局部标注、定格；合成或重演不得当证据 |
| 解释关系、步骤、对比和变化 | [HTML 动效](references/html-video.md)：CSS/SVG、Canvas、需要时用 GSAP 或 3D | 动作按帧可独立求值；现成结构化系列可选 [知识工厂](../knowledge-video-workflow/SKILL.md) |
| 让实拍叠层、图表或同一对象跟随整段录音 | [知识工厂](../knowledge-video-workflow/SKILL.md) 的 [连续镜头](../../apps/knowledge-video-factory/docs/STAGE.md) | SRT 定位句段，精确动作使用实测词级时间戳，保留来源与审核流程 |
| 让观众看到无法录制的空间、动作或氛围 | 先试原创插画、局部变形、照片、实物录制或授权素材 | 只有运动本身承担表达、廉价替代失效，才按镜选视频模型；先写明停损和回退 |
| 用参考片学表达 | [镜头拆解](references/reference-study.md) | 要复用角色、素材或语言版本时再评估 [Hypit](references/hypit.md)；学习机制，不直接复制品牌、构图或素材 |

资讯的报道来源、事实发生日期和数据口径随段记录。示意、生成或重演明确标注。已有工程保留原有依赖和渲染链路。

## 按镜施工、合片、修订

1. 每镜只安排一个主信息或主动作。写清从什么状态开始、观众在哪一帧看见变化、结果停留多久、凭什么切下一镜。延续物体、视线、方向、色彩或声音中的一条线索；有意跳切也给观众定位。
2. 无配音也可以成立；有配音先锁定文案，再用接受的录音或 TTS 的真实时长与 [词级证据](../video-audio-workflow/references/speech-timing.md) 切字幕、放动作落点。近义改写会改变语速和落点，重做受影响镜头与音轨。付费及外发遵守具体授权；不因素材缺失自动调用外部服务。
3. 单个 HTML 或 Remotion 工程能完成时直接渲染。多个独立成片需要硬切或单镜替换时，用 [片单合片](../../apps/motion-video/README.md#整理镜头与合片) 记录顺序、帧数和来源。保留可编辑源工程。片单会丢弃各镜原声，需要声音时先用 [视频声音](../video-audio-workflow/SKILL.md) 混出整片 WAV，再指定 master。
4. 看实片，不只读分镜。检查每个镜头首帧、主动作落点、切点前后一帧与阅读停顿；正常速度完整看一次，在手机视野复查字幕、遮挡、硬切和突跳。有声音时完整试听人声、节奏和混音。保持事实证据与示意画面可区分。参照 [独立审片](../creative-direction/references/creative-review.md)，分析确切时间码与改法，修复后只重做受影响的镜头并复测全片。
5. 用 `tools/media_review.py` 核对解码、时长、尺寸，在临时目录生成检查报告和联系表，用完清理。报告把技术检查、实际观看/试听、真人设备验证分别说明。成片及按需封面、字幕和文案进 `video/publish/`；源文件、素材许可和模型生成记录随工程留存。平台声明取决于实际素材和渠道规则，未调用视频模型也可能含 AI 配音或合成图。不在未授权时创建平台草稿或公开发布。

交付成片或收到后续反馈时，按[何时更新视频工作流](../creative-direction/references/creative-review.md#何时更新视频工作流)判断是否有值得复用的新经验。没有就不记。

文案按 [直接表达](../content-producer/references/direct-expression.md) 复查。选型依据与研究出处见 [视频技术选型](../../docs/video-engine-selection.md)。
