# 用 Hypit 改编参考片

当任务需要把参考片变成可编辑格式，并持续替换人物、台词、产品、补充镜头或语言时使用。单条产品演示、局部改字幕、纯动效，以及已有工程的精修，继续使用已有引擎。不同引擎的任务分工见 [视频引擎选择](../../../docs/video-engine-selection.md)。

先按 [参考片研究](reference-study.md) 理解完整观看过程，把原片时间码、叙事作用、画面/声音关系和目标改动连接起来。Agent 负责分析、改编和编写工程；Hypit 提供生产语言和执行工具。抽帧或 `check` 通过不代表已经完整还原原片。

## 本地接入

读取 `apps/hypit-video/README.md`，使用该 app 的固定版本。原版入口位于 `vendor/hypit-ai/hypit/SKILL.md`；只按入口表读取当前需要的参考。工作区的内容路径、已有授权和发布边界继续生效。无需全局安装 skill、自动更新、注册账户或把项目迁回工具仓库。

正式工程位于 `TOPIC_DIR/video/hypit/`，包含自述项目边界的 `package.json`、Sources、Recipes、Runs、素材及必要组件。先通过一个代表性片段验证：改编是否成立、目标语言是否可读、人物与声音是否一致，再展开全片或变体。输出保留可编辑工程与成片，事实与数字仍记录来源。

## 改编与变体

- 用目标脚本中的具名范围和事件表达素材出现的理由；真正的时间来自目标配音或表演。无口播动作和独立动效可用秒/帧事件。
- 分开可替换素材与持续存在的画面系统。例如采访布局可复用，两位人物、对话、产品镜头与字幕样式分别变化。更换语言后重新检查阅读、版式和表演长度。
- 先看 `plan` 列出的外部请求，再执行已有授权覆盖的工作。没有素材生成服务时先完成本地可制作的部分，保留缺项事实。
- 复用通过实际 Build Output 的 `build-record` / `satisfy` 声明；不要依靠文件名或假设隐式缓存。改变字体、字幕或布局时，保留已满意的图片、音视频和对齐结果。
- 在 Studio 中检查受影响区间，导出后核对实际视频。交付时说明已观看与试听的范围，保留项目使用的包版本和素材来源。

## 常用原版参考

| 当前问题 | 读取 |
|---|---|
| 理解原片及其表达结构 | `vendor/hypit-ai/hypit/references/creation/reference-video.md` |
| 更换角色、产品或语言 | `vendor/hypit-ai/hypit/references/creation/transformations.md` |
| 目标脚本与实际表演时间 | `vendor/hypit-ai/hypit/references/creation/script-and-time.md` |
| 组件边界与可编辑参数 | `vendor/hypit-ai/hypit/references/production/component-design.md` |
| 保存并沿用已有素材 | `vendor/hypit-ai/hypit/references/production/runs.md`、`builds.md` |
| 本地渲染、Worker 与预览 | `vendor/hypit-ai/hypit/references/environment/profile.md`、`production/studio.md`、`production/rendering.md` |
