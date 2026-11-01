# 声音计划与命令

所有命令在 Content Studio 根目录执行，路径使用实际外部工程。工具只需要 Python 3.10+ 与 FFmpeg/FFprobe，无 Python 第三方依赖。

## 最小计划

```json
{
  "schemaVersion": 1,
  "duration": 8,
  "fps": 30,
  "master": {"lufs": -16, "truePeak": -1.5, "lra": 11},
  "cues": "cues.json",
  "clips": [
    {"id": "narration", "role": "voice", "file": "audio/voice.wav", "at": 0,
     "source": {"kind": "generated", "license": "project-authorized"}},
    {"id": "score", "role": "music", "file": "audio/music.wav", "at": 0, "gainDb": -12,
     "fadeIn": 0.1, "fadeOut": 0.5,
     "source": {"kind": "provided", "license": "user-authorized"}},
    {"id": "switch", "role": "sfx", "file": "audio/click.mp3", "gainDb": -8,
     "sync": {"event": "switch-changed", "anchor": "onset"}, "required": true,
     "source": {"kind": "stock", "license": "CC0-1.0", "url": "<真实素材详情页>"}}
  ]
}
```

来源字段按真实素材填写，上面的 `project-authorized` 只表示项目已有授权，不能替代供应商或素材本身的条款。`cues.json` 沿用动态视频的 `schemaVersion:1 / fps / events:[{id,t}]`。也可以将 `events` 直接放在声音计划内。`t`、`at`、`duration`、`trimStart` 和淡入淡出单位均为秒。

## 字段行为

- `role` 支持 `voice`、`music`、`sfx`、`ambience`。`gainDb` 是 dB 增益，保持输入文件原电平关系；工具不按文件名决定音色和响度。
- `at` 直接设置文件播放开始。`sync` 根据测量的 `onset` 或 `peak` 自动计算开始位置，两者只能选一。片头前的部分会裁去并记录，片尾外的部分截去；试听时确认拖尾。
- `trimStart` 选择源文件入点，`duration` 选择片段长度。默认片段长度取源文件剩余时长与影片时长中的较小值，不循环播放音乐；需要循环时先制作平滑循环工作副本。
- 每条素材默认有极短淡入淡出以减少切边爆音，可调为 0。报告重测处理后的落点，超过两帧会报告失败。一个音效文件含多次事件时，应先裁成所需片段。
- 人声的 `duckDb` 默认 12，控制其活动区间对背景的压低量；人声间隙平滑恢复。音效可额外设置 `duckDb`，默认不压低背景。深度、片段增益和 fades 由实际听感调整。
- `required` 默认 true。音效在落点附近没有可测能量时报告失败；可选音效设 false 后仅警告。素材本身静音、缺失或时间非法时直接停止。
- 本工具检查的是音效在独立音效轨的能量，无法自动保证它在混音中的可辨识性。背景遮蔽、发音、情绪与音色必须试听。

## 输出与复现

`mix` 输出 `voice.wav`、`music.wav`、`sfx.wav`、`ambience.wav` 中实际使用的分轨，以及必要的背景让位轨、`master.wav`、`preview.m4a` 和 `report.json`。master 为 48 kHz 双声道 PCM，preview 为 AAC。保留原分轨与处理参数，可修改一个声音后重做新版本。

`inspect` 返回文件时长、起音、峰值位置、采样峰值、RMS 与活动区间。检测使用 48 kHz 单声道分析副本；渲染保留双声道，采样峰值与 true peak 分开。活动区间来自能量阈值，不具备识字或说话人分离能力。

`normalize <FILE> --output-dir <NEW_DIR>` 可单独处理已有音轨或视频中的音轨。`mux` 保留视频码流并替换声音，输出旁边的 `*.audio-review.json` 记录最终 AAC 的响度和 true peak。声音与视频时长差异超过 0.12 秒时停止，先回到工程修正。

工具拒绝在 Content Studio 内保存产物，也拒绝覆盖现有混音目录、视频或检查记录。响度测量不把静音当作有效结果；所有命令失败均返回非零退出码。
