# 火山 Seed TTS 3.0

适合需要表达指令或让字幕、镜头与发音绑定的中文项目。先看[接口与计费字符](https://docs.volcengine.com/docs/doubao-voice/seed-tts-3-0-intro?lang=zh)和[单向流式 HTTP](https://docs.volcengine.com/docs/doubao-voice/seed-tts-3-0-http-streaming?lang=zh)。使用 3.0 的音色与 API Key，旧版音色、资源包是否适用请在控制台核对。按当前账户和服务价目确认费用。

用以下对象替换 config.json 的 voice。示意 ID 来自接口文档，核对当前账号授权后使用。发音歧义先改 speechText，用 captionSpeechChunks 对应展示文案。表达指令单独传，文本内情感标签已关闭。

```json
{"provider":"volcengine","voiceId":"multi_female_tuanzi_v3_uranus_bigtts",
 "rate":1,"instructions":["自然地解释，句尾收住"],"audioExtension":"wav",
 "audioSubdirectory":"audio-volc","leadSeconds":0.1,"tailSeconds":0.25}
```

在仓库根运行。第一条只列待合成场景、待发送的 Unicode 字符数和复用数，离线执行，字符数与计费单位有差异。第二条会向火山发送选中的台词并可能产生费用。仅在脚本确认、gates.scriptApproved 为 true 且费用已获授权时运行。密钥仅从进程环境 VOLCENGINE_TTS_API_KEY 取得，不进项目文件。

```sh
node apps/knowledge-video-factory/scripts/generate-volc-project.mjs --project-dir "<VIDEO_DIR>"
node apps/knowledge-video-factory/scripts/generate-volc-project.mjs --project-dir "<VIDEO_DIR>" --scene intro --allow-paid
```

先取一句试听，判断问句、停顿、专名与情绪，再去掉 --scene 合成剩余段。重做需同时指定 --force 和 --scene。接口失败不自动重试或换模型。网络中断或对齐失败后先查控制台用量。

工具合并 24 kHz 单声道 PCM 并封装 WAV，将供应商 alignment 事件的秒级区间转换为词级证据，输出 `audio-volc/<id>.wav` 和 `<id>.timing.json`。prepare 自动验证音频、请求、文字与时间戳，无需另填 timingFile。缺词、重叠、语种不支持或文本归一化不一致时停止，不能用估算冒充精确对齐。修改分组和语义点不重合成。详细约束见 [语义关键点](speech-timing.md)。
