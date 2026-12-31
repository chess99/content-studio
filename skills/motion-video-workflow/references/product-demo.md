# 产品演示

先确认实际要宣传的功能和版本范围。用户已指定范围就沿用；未指定时从提供的材料提出一个具体范围。不能把尚未发布的功能演成已上线，也不能从几个提交推断产品全貌。

## 镜头素材

要证明用户确实做得成，保留同一次使用的真实输入、操作、反馈和可重开的结果。要解释机制，可拆用真实业务组件与固定演示数据、经核对的截图或示意。抽象动画适合解释流程与机制。画面中的产品名称、功能标签、数值和结果要能回到来源。

组件抽取放入独立视频工程，补齐必要 provider 和样式；不带入账户 Cookie、生产接口、用户数据或完整业务依赖。接通一个镜头后先出静帧，确认视觉与产品一致。复杂原生应用可以使用录屏，不强行重写一套假界面。

把产品的动作转成影片动作：操作触发结果，结果带出下一段；镜头放大观众需要看清的局部。产品设计语言决定颜色、字形和材质，构图与字号为视频观看距离调整。

需要已调校的操作、运镜或数据镜头时，通过 `video.mjs library list --query "<目的或动作>"` 搜索 `video-shotcraft`，读取卡片和准确 demo 源码。选用的是运动关系与时值；示例中的页面、品牌、数据和声音均需适配当前产品。接入方式见 [从参考片到镜头](reference-study.md)。

## 给观众一个可以挑错的位置

- 先选一个具体输入，保留可辨认但不私密的细节。按原速走到结果，复制一份到别处试读或重新打开。在成片里保留让人认得出是同一份输入的地标。录制时屏蔽通知、个人目录、头像、订单、令牌和历史建议。测试数据和生成的插图明确标出。
- 让两次操作只差一个决定。比如选同一份数据的两个导出选项，在相同阅读器里检查边界。要验证错误或回退，给出会失败的条件和恢复后的状态。只看终态可能漏掉一段中间失败。看不出变化就另选可观察的结果。
- 把「能走通的环境」写在观众需要它的时候。本机示例、官网样张、内测版本和当前可安装版各自支持不同的主张。发生过加速、拼接、外部补边、重绘或遮挡时交代影响，计时和性能比较保留未经删减的底片。
- 手机尺寸优先读关键操作和结果。焦点移动后，仍能从相邻行或导航知道它属于哪一步。桌面铺满缩小后看不清的字，可以先给全貌，再移到局部。控件名字、单位、当前选择不能被字幕挡住。
- 到达和完成分开看。实际入口能否打开、未登录能否试用、限制和归属有没有说明，发前再走一次。想让人讨论时问一个看完就能判断的问题，不要求读者晒出真实文件。长期主题的后续取舍见[产品宣传](../../product-campaign/SKILL.md)。

## 归藏参考与工具

源码：`vendor/op7418/guizang-product-video-skill/`。

- 镜头方向：`references/direction.md`、`references/visual-vocabulary.md`。
- 接入真实组件：`references/component-pipeline.md`。
- 声音制作与审片：`references/audio-sourcing.md`、`references/audio-and-qa.md`、`references/review.md`。
- 需要 React 业务组件与逐帧浏览器交互时，可使用上游起步工程：

```sh
python3 vendor/op7418/guizang-product-video-skill/scripts/init_project.py --output "<TOPIC_DIR>/video/project" --style repo --repo "<PRODUCT_REPO>"
python3 vendor/op7418/guizang-product-video-skill/scripts/check_environment.py --project "<TOPIC_DIR>/video/project" --engine browser
```

该工程使用上游自己的 build、preview、render 命令；先读其 `references/starter.md`，不要交给本地 HyperFrames 包装器渲染。仅在确需该运行时才初始化它。

上游主体为 AGPL-3.0，`assets/fallback/` 有单独的 BUSL-1.1 来源说明；保留原许可证。默认使用产品自己的设计与素材，不把 CodePilot fallback 当成本工作区公共品牌。分发派生代码前核对对应条款。简单 HTML 动效使用本工作区独立编写的起步工程。
