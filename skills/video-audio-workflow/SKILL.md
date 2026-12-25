---
name: video-audio-workflow
description: 为视频设计与制作配音、配乐、音效和混音，处理动作对位、人声让位、响度与声音验收。用于视频配声音、找音效、调整声画节奏或修复声音问题；已有视频工程沿用其渲染器。
---

# 视频声音制作

确定外部 `TOPIC_DIR`，读取内容库的 `AGENTS.md`、`brand/BRAND.md` 和当前视频工程。沿用现有脚本、配音、镜头与关键点表；工程保留采用的声音、计划、许可和编辑所需的分轨。试音、试混与单独的测试报告放在系统临时目录，用完清理。

## 按声音职责选择

| 职责 | 制作判断与入口 |
|---|---|
| 配音 | 优先导入已有录音，延续项目声线。可选 Fish、本地 Qwen 或豆包语音 3.0。脚本确认与预览审核继续生效 |
| 配乐 | 用户提供或有授权的曲库优先。需要新作时根据段落设计，再选择生成模型或代码合成；模型与服务选型读 [来源与模型](references/sources-and-models.md) |
| 动作音效 | 先确定动作、材质、重量、情绪、起音和拖尾，再检索录音；UI 类也可使用声音一致的素材包。真实物体与环境声优先录音或专用生成模型 |
| 环境层 | 用于空间和连续性，根据题材决定是否需要，控制存在感 |

新选声线或收到口音、自然度反馈时，先用实际稿件做一段短样音，覆盖提问、产品名和操作说明。核对模型的声线说明与实际听感；有地域口音的预设要与内容需要相符。保持已确认的声线，反馈要求更换时重新选声；音量指标和 ASR 准确率不能代替试听。

已有校对过的录音和 SRT 时，按 [连续镜头](../../apps/knowledge-video-factory/docs/STAGE.md) 保留原声、停顿与尾音。可按字幕段切镜头，逐词动作另用时间戳。音效可引用 edit-cues.json 中的场景切点。

## Fish 配音入口

本机配置位于 `~/.config/content-studio/voice.json` 时按其中的 provider 使用。OpenRouter 路径由共享工具生成 MP3 与来源元数据，默认免费模型为 `fish-audio/s2.1-pro-free:free`。

```sh
python3 tools/openrouter_tts.py --text-file "<PROJECT>/audio/sample.txt" --output "<PROJECT>/audio/sample.mp3"
```

凭证从 `OPENROUTER_API_KEY`、显式 `--api-key-file` 或本机配置的 `apiKeyFile` 读取。模型和声线可由 `--model`、`--voice` 覆盖；不自动换用收费模型。接口仅传模型、文本、声线与输出格式，Fish 直连接口的语速、prosody 等参数不透传到 OpenRouter。知识视频仍使用 app 的逐场景生成器，其 `--transport openrouter` 复用同一适配器和原有脚本审核闸门。

从镜头里选值得听见的变化。点击、完成、转场、冲击可以有不同声音职责；只在有叙事意义的位置安排音效。节奏和音色分别判断，先对齐动作，再比较素材与配器。静音、稀疏配乐和无配音方案按内容及用户要求决定。

## 可选豆包语音 3.0

知识工厂逐场生成 WAV 和 timing.json 时用 [火山项目配音](references/volcengine.md)，读取 `VOLCENGINE_TTS_API_KEY`。单段试音或独立剪辑用下方工具，读取 `DOUBAO_TTS_API_KEY`，输出 MP3 与 alignment.json。两条路径调用同一服务，选一条即可。

单段口播保存为 UTF-8 无 BOM 纯文本。以下命令默认在本地估算字符数。

```sh
python3 tools/doubao_tts.py --text-file "<VIDEO_DIR>/audio/line-01.txt" --voice-id "<已开通的 3.0 音色 ID>" --output-dir "<VIDEO_DIR>/audio/line-01-take-01"
```

确有本次外发和预算授权后才设置 `DOUBAO_TTS_API_KEY`，加 `--execute --max-billable-chars <本次估算上限>`；也可明确添加 `--instructions "自然，重音落在结果"`。参数发送到火山引擎。按 [官方口径](https://docs.volcengine.com/docs/doubao-voice/seed-tts-3-0-intro?lang=zh)，汉字通常计两字符，最终计量以服务商账单为准。失败不自动重试、也不保证未收费，按请求 ID 查账；原始稿、密钥与作品不进工具仓库。

同一 take 目录包含 `speech.mp3` 和 `alignment.json`。后者是供应商合成对齐，可能为空，不能代替回听或独立 ASR。使用 [口播时间戳](references/speech-timing.md) 做同版本导入；先核对音色、重音、发音和实际时长，才放入字幕与剪辑。换稿、音色、语言和表达指令时保留旧 take，不覆盖。

## 音效选材与验证

```sh
python3 tools/sfx_catalog.py search "soft switch click" --license cc0 --output "<VIDEO_DIR>/audio/candidates-01.json"
python3 tools/sfx_catalog.py get "<VIDEO_DIR>/audio/candidates-01.json" <ID> --output-dir "<VIDEO_DIR>/audio/assets/click-01"
python3 tools/sfx_catalog.py local-list
python3 tools/sfx_catalog.py get-local click-soft --output-dir "<VIDEO_DIR>/audio/assets/click-local"
python3 tools/video_audio.py inspect "<AUDIO_FILE>"
```

检索默认只保留能核对许可的 CC0 候选；允许署名素材时使用 `--license by`，它返回 CC0 和 CC BY。先看来源描述、时长和画面适配，再用下载量、评分人数辅助筛选，实际试听后决定。`get` 保存的是 Freesound MP3 预览版，原始高质量文件需通过其官方下载流程获取。

检索不可用时，检查已有授权素材，或用 `local-list` 中的准确名称选取离线文件。没有匹配时明确处理缺项，不把跳过当作完成。离线 HyperFrames 素材采用 Pixabay Content License，与 CC0 分开记录。`asset.json` 和随附来源说明留在工程里；将素材用于成片与重新分发原音频库分别核对。

## 对位、混音与导出

按 [声音计划](references/audio-plan.md) 将现有声音文件和关键点接入本地工具。点击、开关一般用起音对齐，whoosh、上升音和冲击可用文件内峰值对齐；特别的音色以试听判断。需要精确字级同步时使用真实时间戳或强制对齐，能量检测只辅助定位活动区间。

声音或画面需绑定台词中的词句时，按 [口播时间戳与语义关键点](references/speech-timing.md) 导入证据并解析。它同时说明字幕展示/读法映射、播放速率和 Fish 项目配音复用记录。

```sh
python3 tools/video_audio.py mix "<PROJECT>/audio-plan.json" --output-dir "<VIDEO_DIR>/audio/mix-v01"
python3 tools/video_audio.py mux "<VIDEO>" --audio "<VIDEO_DIR>/audio/mix-v01/master.wav" --output "<VIDEO_DIR>/renders/with-sound-v01.mp4"
```

工具保留人声、音乐、音效与环境分轨，人声活动区间给背景让位。重叠让位取最深值，避免层层衰减。每条音效单独调整增益，按实际音色和动态选择幅度，不能给所有文件统一套百分比。

混音默认以 −16 LUFS、−1.5 dBTP 为试听起点，可在声音计划中调整。双遍 loudnorm 后保留 AAC 编码余量，再测实际编码文件。音量目标服务本片观看条件，不作为所有平台的统一标准。

知识视频的 `render-project.mjs` 已默认使用该响度与复测链路。工程有 `audio-plan.json` 时，把原渲染的人声作为 `--voice` 接入混音，计划中填写配乐、音效和环境层；没有该文件时继续处理原有人声，不自行添加背景声。HyperFrames 工程可将混音后的 master 作为唯一整片音轨，移除已包含在 master 中的重复音轨，再渲染并复测。

## 声音验收

先听有问题的单条素材，再分别听人声、音效、配乐和完整混音，最后播放编码后的成片。检查人声可懂度、声音是否适合材质与动作、提示声是否被遮住、齿音与低频是否疲劳、片头和片尾是否突变、静音段是否合理。

`report.json` 提供声学落点偏差、音效能量、让位区间、双遍处理方式、来源哈希与 AAC 测量。数值通过后继续完成实际试听；`listeningReview` 默认保持 `pending`，脚本不会声称听过。完整视频沿用现有独立审片流程；没有试听能力时，只报告已完成的测量和未检查的听感项。

新增付费生成、上传素材或修改本机代理不包含在检索与混音命令中；外部服务沿用当前任务授权和费用范围。无需安装上游推荐的完整工具包或切换账号。
