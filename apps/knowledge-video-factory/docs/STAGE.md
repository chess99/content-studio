# 从录音、素材或机制做连续镜头

在 `TOPIC_DIR/video` 依照 `projects/_template` 初始化输入、脚本、分镜和配置。以下路径均相对 video。数据表首行为 `series,year,value,unit,sourceId,notes`，无数据只留表头。脚本和分镜每场同名，场景与镜头 id 用字母数字开头，允许下划线与连字符。画幅由 `config.video` 指定，如 1080×1440、1080×1920、1920×1080，宽高用 4 的倍数。

## 先定时间

一场可以容纳整段录音。换发音人、要单独重录或必须另留无声段时再分场。听一遍，在什么地方观众需要看到结果、哪里要让一句话落下来，直接记在分镜里。

- 有录音和校过的 SRT 时，将 `voice` 设为 `{"provider":"recording","leadSeconds":0,"tailSeconds":0}`。跳过合成。字幕时间相对录音起点，编号按文件顺序计数。允许多行，保留段间和头尾空白。SRT 由项目输入维护，导出的 `publish/subtitles.srt` 会重新按成片帧率量化。已有录音也可改配 `timingFile` 做逐词同步。
- 要配音时走工作流的脚本审核与配音步骤。使用 `timingFile` 或火山原生时间戳时可以按词切。只有粗估字幕时用人工帧号，先听后调。
- 无旁白场在脚本写 `"silentFrames":90`，displayText 和 speechText 设为空串，不写音频与字幕字段。分镜用 `"durationMode":"fixed"`。全片无旁白可设 `voice.provider` 为 `none`。无声音计划时能直接预览画面，正式版需配声音计划。

脚本单场示意，来源在 input/sources.json 登记。提供录音时，音频和 SRT 是实际播放依据，核对文字与来源后再使用。

```json
{"id":"trace","displayText":"点一下，结果出来了。","speechText":"点一下，结果出来了。",
 "audioFile":"input/take.wav","srtFile":"input/take.srt","sourceIds":["capture"]}
```

## 让对象跨镜头延续

分镜例子假设第二条字幕开始时进入机制图。第一镜用实录保留操作和反馈，让观众先建立空间关系。下一镜保留关键信息，展开实录看不到的过程。若操作反馈较慢，就等反馈出现再切。

```json
{"id":"trace","durationMode":"fromAudio","sourceIds":["capture"],
 "visual":{"template":"stage","shots":[
   {"id":"action","frame":0,"kind":"video","file":"input/screen.mp4",
    "trimBefore":12,"sourceId":"capture","role":"evidence","fit":"contain"},
   {"id":"inside","atSubtitle":2,"kind":"motion"}
 ]}}
```

- 每镜只写一个起点。首镜 `frame:0`，后续用场内 `frame`、从 1 开始的 `atSubtitle` 或同场实测 `atCue`。末尾自动延到下一镜或场尾。按目标帧率计帧，切点严格递增。多句讲同一件事，可以不切。
- `video` 支持 MP4/MOV/WebM，建议 H.264 MP4。trimBefore 按项目帧率计，时长按视频流检查。素材静音，原声需要时在 audio-plan 单独选段。`image` 支持 PNG、JPEG 和 WebP。默认 contain，允许裁边时指定 cover。媒体必须在项目内且 sourceId 在本场脚本来源内，登记出处与使用权。实证用 evidence，示意用 illustration，生成媒体用 generated，会显示 AI 生成标识。素材可见性和使用权分别核对。
- `motion` 使用项目根的单文件 `motion.tsx`。纯素材无需此文件。要在实拍上画标记、转场衔接或跨素材保留同一个对象，设置 `visual.overlay:true`，组件会同时覆盖图片和视频。默认烧录字幕，画面已表达同样的数字时可设 `visual.burnCaptions:false`，独立 SRT 照常导出。图表设 `visual.dataSeries`，读 `scene.visual.points`。
- `stage` 使用完整画布，不附加栏目、Logo、固定页眉。用于稳定排版的已有模板仍可和它分场混用。

## 自定义图层

```tsx
import React from "react";
import {interpolate} from "remotion";

export default function Motion({scene, shot, frame, shotFrame, programFrame, fps, width, height}) {
  if (shot.id !== "inside") return null;
  const x = interpolate(shotFrame, [0, Math.max(1, shot.durationInFrames - 1)],
    [0.15 * width, 0.85 * width], {extrapolateRight: "clamp"});
  return <svg width={width} height={height}>
    <circle cx={x} cy={height / 2} r={width * 0.04} fill="#93f9cc" />
  </svg>;
}
```

用场内 frame 保持连续运动，用 shotFrame 控制局部揭示，用 programFrame 延续全片时钟。先把可调数值放进 visual，组件读入。根据场内 `scene.shots` 和 `scene.semanticEvents` 做局部动画。只依赖输入与帧，不用系统时间、无种子随机或上一张实际渲染的状态。需历史状态时固定步长预计算，跳帧和并发渲染都能查到同一姿态。

可以从 `./kinematics.mjs` 导入两种本地解算器，渲染时引擎提供。点均为 `{x,y}`。

- `followChain(previous, head, spacing, maxTurn)` 逐节投影到固定距离，可用弧度限制相邻转角，返回新关节数组。先预热再截取可用帧，检查急转与拖尾。
- `solveLimb(root, target, upper, lower, bend)` 从末端求双节关节位置。bend 取 1 或 −1，返回 joint、end 和 reachable。超出臂展时末端停在可达边界。支撑期固定脚底目标，换步期再移动。

## 执行

在应用目录下运行。先检查外部工程源码与导入，仅对可信代码传 `--with-motion`。运行时复制单文件到本地构建目录，使用应用的 React 与 Remotion 依赖。只改 motion.tsx 可直接再渲染。修改素材、声音、字幕、分镜或参数后重新 prepare。

```sh
node scripts/prepare-project.mjs --project-dir "<VIDEO_DIR>"
node scripts/render-project.mjs --project-dir "<VIDEO_DIR>" --with-motion
node scripts/qa-video.mjs --project-dir "<VIDEO_DIR>"
python ../../tools/media_review.py "<VIDEO_DIR>/renders/draft.mp4" --output-dir "<VIDEO_DIR>/review" --cues "<VIDEO_DIR>/edit-cues.json"
```

先用渲染命令追加 `--frame 120` 导出全片第 120 帧（从 0 开始），输出 renders/frame-120.png。图表要看最大读数、最高点和游标到达时的间距，避免读数抢先揭晓或与峰值重叠。屏幕文字溢出和遮挡仍需看图。

加 `--alpha` 单独导出 motion.tsx 图层，输出无声的 renders/layer.mov（ProRes 4444）。与 `--frame 120` 同用时只出 layer-120.png。图层不包含底片、引擎字幕、生成标记和其他模板。留空区域透明，组件自己画出的实色背景仍然不透明。合回成片时保留生成内容标识。抽帧和图层输出独立于 --final 及 --cover-only。

纯素材渲染可省去 --with-motion。默认并发 2，通过 config.render.concurrency 调整。qa 每镜取中间帧。edit-cues.json 保留全片秒数，镜头名为 `场景.cut.镜头`，实测语义点为 `场景.关键点`。声音计划可将 cues 设为 edit-cues.json。检查切点前后、完整动态和编码后听感，超过 60 个点时按段选取。全片预览与脚本经确认后再用 --final。
