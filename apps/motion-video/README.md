# 动态视频工程

这是[多种制作方式](../../skills/motion-video-workflow/SKILL.md)中的 HTML 制作台，也提供独立的本地片单。用 HTML、CSS、GSAP 和本地媒体制作可编辑视频。适合产品演示、自由动效、机制讲解与素材编排。预览和时间线编辑复用 HyperFrames 自带界面。

## 环境

[独立片单](#整理镜头与合片)只用 Node.js 22+ 和 FFmpeg/FFprobe。只做[本机审片](../../docs/video-review.md)时用 Python 3.10+ 与 FFmpeg/FFprobe 即可。

HTML 工程另需可用的 Chrome。初次使用时在仓库根目录安装依赖。

```sh
npm --prefix apps/motion-video ci
```

`package-lock.json` 固定运行依赖；当前 HyperFrames 为 `0.8.188`，GSAP 为 `3.15.0`。包装器关闭 HyperFrames 遥测，只开放本地制作命令，不安装全局 skills。Chrome 未被识别时，通过 `HYPERFRAMES_BROWSER_PATH` 指定浏览器可执行文件。使用已安装浏览器可避免额外下载。

## 镜头与风格参考

```sh
node apps/motion-video/scripts/video.mjs library serve
node apps/motion-video/scripts/video.mjs library list --query "搜索" --json
node apps/motion-video/scripts/video.mjs library list --type style --query "线条" --json
node apps/motion-video/scripts/video.mjs library show shot:type-and-filter
```

页面位于 `http://127.0.0.1:5197`，支持按目的、动作、类别与名称检索，阅读镜头参数和风格提示词、复制参考名称、打开作者原作。参考内容来自本地固定版本的上游文件，搜索和阅读无需联网；打开原作需要网络。页面只读，不修改工程，不采集账户信息。可加 `--port` 改端口，退出进程后服务关闭。

`video-shotcraft` 保留镜头卡、桥段、参考实现和共享组件；示例页面截图、音频、工作台与发布器未引入。复用 demo 时按 import 补齐组件，将截图和布局替换为目标产品素材。`mg-styles-15` 保留 15 套风格提示词、模板与审片标准。许可与使用范围见 [创作能力集成](../../docs/creative-integrations.md)。

## 新建与预览

以下命令在仓库根目录执行。把占位路径换成实际**绝对路径**，所有工程与输出必须在本仓库以外。

```sh
node apps/motion-video/scripts/video.mjs init --project-dir "<TOPIC_DIR>/video/project" --width 1920 --height 1080 --duration 6
node apps/motion-video/scripts/video.mjs lint --project-dir "<TOPIC_DIR>/video/project"
node apps/motion-video/scripts/video.mjs check --project-dir "<TOPIC_DIR>/video/project" -- --json
node apps/motion-video/scripts/video.mjs snapshot --project-dir "<TOPIC_DIR>/video/project" -- --at 0,2,4
node apps/motion-video/scripts/video.mjs preview --project-dir "<TOPIC_DIR>/video/project"
```

初始化生成一个技术样片及本地 GSAP 文件，用于验证渲染链路。`project.json` 保存初始尺寸、时长和运行版本；实际时间线以 HTML 的 `data-duration`、场景和媒体为准。制作时替换样片内容，修改画幅时同步工程参数。已有目录不会被初始化覆盖。

自由绘制、线稿和程序化图形可加 `--runtime canvas`。该起步工程提供纯函数 `renderAt(t)`，由 HyperFrames 的 `hf-seek` 驱动，继续使用相同的检查、预览和渲染命令。默认 `--runtime timeline` 使用 GSAP。两个入口均生成 `cues.json`，制作后填写实际动作和声音落点。

预览命令输出本地地址，可在浏览器中查看并编辑。命令前台运行，结束预览时停止对应进程。`info`、`timeline` 可查看工程信息。`--` 后的参数传给已安装版本的对应 CLI 命令。

## 渲染与检查

```sh
node apps/motion-video/scripts/video.mjs render --project-dir "<TOPIC_DIR>/video/project" --output "<TOPIC_DIR>/video/renders/preview-01.mp4" --quality draft
python3 tools/media_review.py "<TOPIC_DIR>/video/renders/preview-01.mp4" --output-dir "<TOPIC_DIR>/video/renders/review-preview-01" --expect-duration 6 --expect-size 1920x1080
```

渲染前自动运行 HyperFrames `check`，失败时停止。`draft` 是较低编码质量，保持工程画幅；正式成片使用 `--quality delivery` 并输出到主题的 `video/publish/`。同名成片拒绝覆盖，修改后使用新版本文件名。

媒体检查生成 `probe.json`、`review.json` 和带时间码的 `contact-sheet.png`。有音频要求时增加 `--require-audio`。技术报告检查时长、画幅、像素格式和音轨存在性；视觉与听感保留待审状态，需要实际看画面、播放视频并试听。它不检测全部黑帧、错字、削波或字幕同步问题。

动作和声音可共用关键点表，审片时增加 `--cues "<PROJECT>/cues.json"`。格式为 `{"schemaVersion":1,"fps":30,"events":[{"id":"result-reveal","t":2.4}]}`，`t` 的单位为秒。工具按显示时间戳找最近帧，再按显示顺序取两侧实际存在的邻帧。报告保留 `cueSamples` 和多页联系表。关键点须在成片时长内。固定帧率片核对所填帧率，可变帧率片按秒查找。每次最多 60 个，长片按段检查。加 `--srt 原片.srt --player` 可[审字幕、跳帧和导出意见](../../docs/video-review.md)。声音与动作的同步仍需试听。

## 整理镜头与合片

一个 HTML 工程能表达清楚时，继续用 `video.mjs` 直接渲染。独立镜头来自录屏、代码动效、三维、绘制、生成或已有素材时，可用片单组装。对连续 PNG、可变帧率或画幅不同的输入，先[整理成统一工作片](../../docs/conform-shot.md)。下列命令在仓库根执行，`cut.mjs` 只需 Node、FFmpeg、FFprobe 和源文件。

```sh
set -e
video="<TOPIC_DIR>/video"
run="$video/renders/cut-01"
mkdir -p "$video/renders"
mkdir "$run"
node apps/motion-video/scripts/cut.mjs inspect --plan "$video/cut.json"
node apps/motion-video/scripts/cut.mjs cues --plan "$video/cut.json" > "$run/cues.json"
node apps/motion-video/scripts/cut.mjs render --plan "$video/cut.json" --output "$run/master.mp4"
python3 tools/media_review.py "$run/master.mp4" --output-dir "$run/review" --cues "$run/cues.json" --player
```

每轮换一个 `run` 目录，避免 Shell 重定向覆盖旧的关键点文件。审片报告带有本机路径，保留在本机的渲染目录。

下例的素材已存在，路径相对片单所在目录。

```json
{
  "schemaVersion": 1,
  "fps": 30,
  "width": 1080,
  "height": 1920,
  "shots": [
    {"id": "proof", "intent": "看清筛选之后留下了什么", "src": "shots/actual-ui.mp4", "origin": "capture", "rights": "自有产品录屏", "evidence": "本地测试场景：选中标签后列表更新", "inFrame": 30, "frames": 96, "cue": 52, "question": "还能认出选中的标签和剩下的条目吗？"},
    {"id": "explain", "intent": "复述刚刚发生的变化", "src": "shots/change-map.png", "origin": "program", "rights": "原创示意", "frames": 45}
  ]
}
```

- `origin` 可填 `capture` 实录、`program` 程序、`generated` 生成或 `mixed` 混合合成。仅 `capture` 可带 `evidence`。混合镜头的来源、真实底片和改动画面在源工程分列留存。`question` 选填，随 `cues` 命令写入对应事件。
- 只支持顺序硬切。片单推导每镜的绝对帧，使用左闭右开区间；`cue` 是从镜头第一帧起算的偏移。时长、节奏和源裁切只在这张片单改。单镜换版不动其他源；片单不是项目文件的替代。
- 输入画幅必须与目标一致；视频须适用所设固定帧率。要缩放、混合转场、复杂字幕或多轨编辑，先在源镜头、现有 HTML 工程或剪辑软件处理。事实性图表的数据出处另随脚本或源工程保存；生成镜头只能作示意，不做证据。
- 源视频音轨不直接跟剪；需声音时在片单加 `"master": "audio/master.wav"`，用已经混好的整片 WAV。后续重剪改变总时长时重校时长与声音落点，不静默裁掉叙事。
- `inspect`／`cues` 不改工程。输出不得覆盖旧成片，目标盘须支持硬链接（用于安全发布成片）；没有视频生成、网络素材获取或平台发布。FFprobe、解码与抽帧检查不能替代整片观看和试听。

## 可编辑性与依赖

声音素材检索、动作对位和混音使用 [视频声音工作流](../../skills/video-audio-workflow/SKILL.md)。共享工具可保留人声、配乐、音效和环境分轨，将 `master.wav` 作为整片音轨接入 HTML；移除已包含在 master 中的重复声音，再检查最终 AAC。已有工程也可使用 `video_audio.py mux` 生成保留视频码流的新声音版本。

工程保存本地素材、字体、源 HTML 和必要许可。复杂影片按场景拆分，参考 `skills/motion-video-workflow/`。依赖安装在本 app，工程可通过此包装器在另一台机器复现；分发工程时附带所用版本信息与依赖安装说明。

GSAP 源文件保留原版权头，并随工程复制上游 README 中的许可入口。HyperFrames 采用 Apache-2.0；GSAP 使用其标准许可。第三方字体、照片、音乐和产品组件分别保留来源。

```sh
npm --prefix apps/motion-video test
node --check apps/motion-video/scripts/video.mjs
```
