# 从参考片到镜头

用户提供参考视频、风格方向或要求学习创作者时读取此文。先核对作者和原作，选择能覆盖不同表达问题的少量作品。抖音链接按 `skills/douyin-download/SKILL.md` 下载；跨主题素材与分析遵循实际内容库规则。

## 观察什么

先播放，再按信息任务拆解。为有价值的片段保留时间码、画面变化、观众读到的意义、声音落点和素材来源。例如搜索框输入后列表收敛，因果链需要连续可见；线条延伸为下一幅图形，连接承担了叙事。

均匀抽帧用于了解全貌，快速动作要额外查看前后帧。分清实际观看、源码说明和作者自述；模型评分仅作定位问题的线索。人物、官方预告片、歌曲和截图分别核对来源，参考片的公开可看性不等于素材可复用许可。

## 查找现成参考

```sh
node apps/motion-video/scripts/video.mjs library list --query "搜索" --json
node apps/motion-video/scripts/video.mjs library list --type style --query "线条" --json
node apps/motion-video/scripts/video.mjs library show shot:type-and-filter
node apps/motion-video/scripts/video.mjs library serve
```

本地目录同时提供可搜索页面和 Agent 命令。镜头卡来自 Apache-2.0 的 `video-shotcraft`，风格提示词来自 MIT 的 `mg-styles-15`；版本与选入路径见 `vendor/skills.json`。用卡时读取准确的参考实现，沿相对 import 补齐共享组件。需要真实页面纹理的 demo 须换入目标产品的截图和实测坐标。库内 Remotion 代码用于 Remotion 工程；迁移到 Canvas/GSAP 时需要重新实现和核对时值。

只读取任务需要的卡片、提示词片段和技术参考。本地入口负责制作流程，上游入口中的固定问答、推广、账户操作和自动升级不进入默认行为。`video-talkcraft` 与 `anything2explainer` 有非商业许可限制，当前未纳入生产依赖。

## 转成自己的片子

- 先确定观众应理解的变化，再决定素材、空间和运动。参考可以提供时值、运动关系和风格特征；文案、品牌、配色、叙事和画幅由当前内容决定。
- 自由创作可直接从概念与素材设计独立镜头，无需选卡。已有调校过的卡能减少试错时再使用，不要求凑齐某种镜头组合。
- 用一个关键镜头检验方向。知识讲解优先让对象、连接、数量或状态发生变化；产品演示优先让操作与结果在画面中成立。
- 现有工程沿用原引擎。新建自由动效可用 HTML/GSAP、Canvas/WebGL 或已有 Remotion 链路；只为验证一种运动不增加一套编辑器。

## 声画落点与检查

镜头与声音共用一份关键点表，记录实际动作发生的秒数。配音锚点来自真实声音；BGM 拍点须结合波形和试听。文件可以沿用工程已有格式，调用本地审片工具时转换成以下最小契约。

```json
{
  "schemaVersion": 1,
  "fps": 30,
  "events": [
    {"id": "search-result", "t": 2.4},
    {"id": "detail-reveal", "t": 4.1}
  ]
}
```

```sh
python3 tools/media_review.py "<VIDEO>" --output-dir "<REVIEW_DIR>" --cues "<PROJECT>/cues.json"
```

工具在均匀抽帧外增加落点前、落点、落点后三张画面，`review.json` 保留关键点与抽帧对应关系。用它检查弹出、穿帮、文字替换、撞击和转场两侧；声画同步、节奏与听感仍需实际播放。静止可以服务阅读，持续微动不能替代有意义的变化。

审片意见说明时间码、可观察的问题、对理解的影响和修复方式。先修复事实错误、读不清、漏素材、声音突变和最影响表达的镜头。修复后检查受影响区间与全片衔接，不用追逐分数安排无止境的迭代。研究细节与许可随素材和工程保存，面向观众的画面只承载本片内容。
