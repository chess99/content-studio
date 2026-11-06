# Hypit 可选引擎

用于参考片改编、口播/采访/广告格式复用，以及更换人物、台词、产品或语言的多版本制作。已有 HTML/GSAP、Canvas 和 Remotion 工程继续沿用自己的引擎。任务入口见 [Hypit 改编](../../skills/motion-video-workflow/references/hypit.md)，选型见 [视频引擎选择](../../docs/video-engine-selection.md)。

## 版本与安装

需要 Node.js 22.15+、FFmpeg/FFprobe；本地画面渲染还需要 Chrome。运行时固定 `@hypit/hypit@0.3.1`，完整依赖由 `package-lock.json` 固定。原版 skill 在 `vendor/hypit-ai/hypit/`，对应上游 `v0.3.1`。`vendor/skills.json` 记录提交和摘要，关闭自动发现。

```sh
npm --prefix apps/hypit-video ci
node apps/hypit-video/scripts/hypit.mjs version
node apps/hypit-video/scripts/hypit.mjs --project-dir "<TOPIC_DIR>/video/hypit" check build.svrun
node apps/hypit-video/scripts/hypit.mjs --project-dir "<TOPIC_DIR>/video/hypit" plan build.svrun --json
```

包装器使用本 app 的已安装发行包，工程目录必须在 content-studio 之外。工程自身的 `package.json` 声明 `"hypit": {"project": true}`，所需额外组件和字体由该工程的 manifest 和锁文件维护。包装器不自动安装、升级、登录或生成素材；其余参数交给当前 Hypit 命令处理。

2026-11-07 核对时，主分支已准备 0.3.2，但 npm 官方源最新发行版为 0.3.1。升级时一起核对 skill、发行包、项目组件和锁文件。使用已安装包的 `vocabulary` 与帮助确认语法；上游示例中的旧属性也可能被新组件拒绝。

## 执行与交付

`check` 验证语法与图；`plan` 列出所需工作，不提交生成。首次执行时按项目选择 Runtime Profile，仅配置本片需要的本地程序和 Provider。`runtime init` 生成的 Profile 需要按环境调整；已有 Chrome 可通过 HTML Endpoint 的 `chromePath` 指定，不必重复下载浏览器。

```sh
node apps/hypit-video/scripts/hypit.mjs --project-dir "<PROJECT>" runtime init
node apps/hypit-video/scripts/hypit.mjs --project-dir "<PROJECT>" plan build.svrun --runtime hypit.runtime.json
node apps/hypit-video/scripts/hypit.mjs --project-dir "<PROJECT>" runtime up
node apps/hypit-video/scripts/hypit.mjs --project-dir "<PROJECT>" build build.svrun --follow
```

`build` 会执行选中的工作，包括 Profile 中连接的外部服务。付费工作遵循当前任务已有的账户、范围和费用授权。精修时用 Run 的 `build-record` 与 `satisfy` 显式保留已经满意的素材；失败 Build 中的完整 Output 也可沿用。关闭观察终端不代表执行已停止，先查询 `activity` / `status`。

视频源文件、Profile、Results、生成媒体和导出文件都保留在外部工程；密钥使用 Hypit 凭据存储。导出视频后通过共享 `tools/media_review.py` 检查，播放与试听实际成片。项目完成后关闭本项目不再需要的 Worker。

## 许可

Hypit 使用附加条件的 Apache 2.0 许可证，原文见 [UPSTREAM-LICENSE](../../vendor/hypit-ai/hypit/UPSTREAM-LICENSE)。内部商业制作、为客户制作内容和单组织部署在许可列出的允许范围内；多租户服务、商业再分发及品牌信息另有约束。将本 app 或 Hypit 派生代码随商业产品提供给第三方前，按实际用途核对许可。产出内容的权利还取决于所用素材与模型条款。
