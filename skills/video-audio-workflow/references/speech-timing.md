# 口播时间戳与语义关键点

当字幕、补充画面、图表或音效需要跟随某句实际发声时读取。共享工具 `tools/semantic_timing.mjs` 导入词级时间戳，绑定实际音频与口播文本，再把语义位置换算成帧。它不调用语音模型，也不根据文字长度伪造测量结果。

## 获得并保存证据

优先保存配音服务返回的词级边界，或对最终接受的音频运行 WhisperX 等对齐工具。已有 HyperFrames 的 `transcribe` 也可按其帮助转写；核对实际输出粒度和目标语言。模型、语言支持与安装依赖由当前环境决定，不为本工具强制安装另一套模型。

支持以下 JSON 的秒级边界：`[{"text":"价格","start":0.6,"end":0.9}]`、`{"words":[...]}`、WhisperX 的 `word_segments` 或 `segments[].words`，其中词面可用 `word` 或 `text`。仅有 `segments[].text/start/end` 的句级转写与 SRT 不可作为词级证据导入。相邻词允许留白，重叠、缺时间、倒序与超出音频时长会报错。

```sh
node tools/semantic_timing.mjs import --audio "<AUDIO>" --transcript "<PROJECT>/timing/raw-s01.json" --speech-file "<PROJECT>/timing/speech-s01.txt" --provider whisperx --output "<PROJECT>/timing/s01.json"
```

豆包 3.0 可直接以该次合成的 `alignment.json` 作为 `--transcript`，用 `--provider doubao-seed-tts-3.0`，传同一次生成的 `speech.mp3` 和原始稿（UTF-8 无 BOM）。工具先核对音频与文本摘要，再按实际音频时长和文字校验词边界。结果标记为供应商合成对齐；若没有对齐、漏词或对齐超出时长，改用独立对齐或人工时间轴，不伪造精准时间。

口播文本与脚本的 `speechText` 保持相同字符，包括文件末尾换行。导入要求转写和口播在忽略标点、空白、大小写及全半角差异后相同。漏词、数字读法、术语或断词不同须先核对；工具不做模糊猜测。保留原始转写，导入文件记录其摘要、音频摘要和口播摘要。换 take 或改口播后重新对齐并导入。

精度受原始测量影响。语义边界落在一个多字测量词内部时，工具要求更细证据或调整分组，不自动插值成“精确到字”。时间戳通过验证后仍需试听关键段落。

## 语义与显示分开

场景声明例：

```json
{
  "id": "price",
  "speechText": "现在增长百分之十。",
  "displayText": "现在增长10%。",
  "captionChunks": ["现在", "增长10%。"],
  "captionSpeechChunks": ["现在", "增长百分之十。"],
  "timingFile": "timing/price.json",
  "semanticCues": [
    {"id": "growth", "phrase": "增长", "edge": "start"}
  ]
}
```

`captionSpeechChunks` 与展示字幕一一对应，拼起来须覆盖完整口播；相同读法可省略。字幕分组首尾须落在测量词边界。工具保留语音停顿，不把间隙平均分摊到文字。

每个语义关键点有稳定的 `id`、目标 `phrase`，可选 `edge: "start" | "end"`、从 1 开始的 `occurrence` 与成片秒数偏移 `offsetSeconds`。词句重复时必须选择出现次数。改变台词、语种或观点后，重新判断原关键点的表达作用并更新选择；标识符不会自动理解新文案。

独立 HTML/GSAP、Canvas 或音效工程可解析单场景并消费其 `events`：

```sh
node tools/semantic_timing.mjs resolve --audio "<AUDIO>" --timing "<PROJECT>/timing/price.json" --scene "<PROJECT>/price.scene.json" --fps 30 --output "<PROJECT>/cues.json"
```

场景 JSON 可包含 `leadFrames` 和 `playbackRate`，均作用于成片时间。`events[].frame` 为帧位置，`events[].t` 为秒，可接 `media_review.py --cues` 或已有声音计划。多场景工程由调用方加上场景起点；不要把局部时间当作整片时间。参考片的时间戳仅用于研究，新片需使用自己的音频。

## 知识视频接入

`script.json` 的场景增加 `timingFile` 与需要的 `semanticCues` 后，正常运行 `prepare-project.mjs`。`timingFile` 是相对视频项目的路径。准备阶段核对音频和口播摘要，并按实际播放速率、片头留白及场景起点解析。

`storyboard.json` 的 `visual.atCue` / `visual.untilCue` 可引用同场景关键点，控制画面进入/退出；组件内部动画从进入时重新计时。未声明的边界沿用整个场景。不存在或倒序的区间会失败。更细的对象变化可由自定义组件读取 `semanticEvents`。

时间线保存 `captionTiming` 和 `semanticEvents`；项目的 `speech-cues.json` 输出整片秒级关键点，供抽帧与声音编排使用。没有词级证据的旧项目继续使用 `weighted-duration` 字幕，不支持语义关键点；这种估计适合预览，精确声画强调前应补实测证据。

```sh
python3 tools/media_review.py "<VIDEO>" --output-dir "<REVIEW_DIR>" --cues "<VIDEO_DIR>/speech-cues.json"
```

## 沿用配音

Fish 项目生成器为每个产物保存 `<音频文件>.reuse.json`，校验实际请求、口播及音频摘要。台词、声线、实际传给接口的模型参数或文件变动时停止，避免误用旧配音；所有待生成项先检查完，再请求服务。局部重做使用 `--scene <场景ID> --force`，`--scene` 可重复传入。不指定场景时，`--force` 会重做全部场景。新变体需要保留旧 take 时，在项目配置中使用独立 `audioSubdirectory`。

旧音频缺少记录时先核对来源；需要生成器重新制作时显式选择相应文件或 `--force`。准备时间线时也会核对已有复用记录的口播和音频摘要。此记录目前由 Fish 直连与 OpenRouter 项目生成器写入，其他配音后端维持各自原有复用行为。
