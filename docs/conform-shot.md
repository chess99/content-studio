# 把一个镜头接入片单

Blender、逐格绘制或其他渲染器可以交付连续 PNG。浏览器录屏能直接用 WebM。需要把这些镜头交给 [cut.mjs](../apps/motion-video/README.md#整理镜头与合片) 时，用 [conform_shot.py](../tools/conform_shot.py) 生成与片单画幅和帧率一致的无声 MP4。已有合规 MP4、MOV、单张 PNG 或 JPEG 可直接进入片单。

工具仅需 Python 标准库、FFprobe 与带 libx264 的 FFmpeg。示例从仓库根目录运行，`VIDEO` 指向已有的外部片单目录。先确认该目录下有示例所用的源文件和 `shots/` 子目录。下文所有文件名均相对这个目录，输入、输出和片单留在内容工程中。

## 从透明 PNG 开始

```sh
VIDEO="/absolute/path/to/topic/video"
python3 tools/conform_shot.py --root "$VIDEO" \
  --first frames/door-0041.png --frames 60 --fps 30 --size 1080x1920 \
  --background '#18202F' --output shots/door-01.mp4
```

这里会读取 `door-0041.png` 到 `door-0100.png`，每张占一帧，共两秒。直接给出第一张真实文件名，保留数字位数。范围内缺一张、尺寸改变、出现 APNG 或文件中拼入多张图片，都会停止。若作者按每秒 24 张设计动作，应使用 24 fps 的片单，或在源工程按目标速率重新输出。

所有 PNG 序列都需选定六位十六进制背景色。工具按直通透明度合成到这层底色上，空边也使用同一颜色。输出 MP4 已经不透明。如需透过这一层看到另一条动态素材，先在支持图层的源工程完成合成。带透明通道的视频应先导出直通透明度的连续 PNG。

## 截取录屏

```sh
python3 tools/conform_shot.py --root "$VIDEO" \
  --video captures/preview.webm --start 1.250 --frames 75 --fps 30 \
  --size 1080x1920 --drop-audio --output shots/preview-01.mp4
```

- `--start` 从视频第一张显示画面起算，单位秒，最多六位小数。即使第一帧时间戳不是零，`--start 0` 也从第一帧开始。
- `--frames` 始终写**输出帧数**。上例取 75 个时间点，第 `i` 帧使用 `1.250 + i/30` 秒时仍在显示的源画面，`i` 从 0 到 74。输出长 2.5 秒。可变帧率转换时会按时间保留或跳过画面，无法凭空补上未录到的动作。最后一张显示满一帧，可能比原片结尾多显示不足一帧。取不到指定数量的画面时不生成镜头。
- 工具接受本地 WebM、MKV、MP4、MOV，要求一条方形像素的视频轨。视频默认黑边，可用 `--background '#18202F'` 换色。
- 源文件含声音时，工具会先停下。确认声音已有安排后加 `--drop-audio`。原文件不变，输出不带声音，也不会额外提取 WAV。需要保留讲解或环境声时，另从源文件整理音轨，按剪辑后的时码制作[整片 WAV](../skills/video-audio-workflow/SKILL.md)，在片单中填写 `master`。

## 接入并验证

两种输入都按比例缩放、居中留边，画幅与方向要在源工程先确认。宽、高各为 240–4096 之间的偶数，`--fps` 为 1–60 的整数。单镜最短一帧，片单合计需在 1–600 秒内。输出为恒帧率 H.264、八位 yuv420p。高动态范围或颜色敏感的素材先在源工程完成色彩处理。

命令成功后打印一段 JSON。复制其中的 `src`、`inFrame`、`frames` 到对应镜头。其余报告字段留作核对。来源、授权、画面能证明什么以及镜头的叙事作用须由编导填写。下面是假设两个素材均为自制时的 `$VIDEO/cut.json`。

```json
{
  "schemaVersion": 1,
  "fps": 30,
  "width": 1080,
  "height": 1920,
  "shots": [
    {
      "id": "door",
      "intent": "门打开时露出下一镜要找的图形",
      "origin": "program",
      "rights": "本次原创逐格绘制",
      "src": "shots/door-01.mp4",
      "inFrame": 0,
      "frames": 60
    },
    {
      "id": "preview",
      "intent": "看清切换预览后图形出现在哪里",
      "origin": "capture",
      "rights": "自有演示环境录屏",
      "src": "shots/preview-01.mp4",
      "inFrame": 0,
      "frames": 75
    }
  ]
}
```

```sh
mkdir -p "$VIDEO/renders"
node apps/motion-video/scripts/cut.mjs inspect --plan "$VIDEO/cut.json"
node apps/motion-video/scripts/cut.mjs render --plan "$VIDEO/cut.json" \
  --output "$VIDEO/renders/assembly-01.mp4"
python3 tools/media_review.py "$VIDEO/renders/assembly-01.mp4" \
  --output-dir "$VIDEO/renders/check-01" --expect-size 1080x1920 --expect-duration 4.5 --player
```

上例应得到 135 帧。实际播放后对照源文件，重点看第 59、60 帧的衔接、透明边缘、录屏里的点击时刻和小字。遇到画面太小，先重新构图或裁取需要证明的区域，再转镜头。

## 文件限制

- `--root` 使用仓库外的本地绝对目录。其下只接受本地相对文件名。不要传 URL、命令、通配符、FFmpeg 模式串、播放列表、`..` 或软链。
- 输出父目录需存在，磁盘需支持硬链接。工具在目标目录的临时子目录编码和复核，用硬链接生成新文件。已有文件不会被覆盖，重做时换用新名字。
- 工具不改源文件、片单或授权信息。所有操作都在本地完成。
