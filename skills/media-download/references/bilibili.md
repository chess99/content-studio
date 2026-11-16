# B 站视频下载

使用本仓库 `skills/media-download/scripts/bilibili_download.py`，由 yt-dlp 负责提取官方媒体地址与下载，FFmpeg 合并音视频，FFprobe 检查实际结果。默认匿名访问，不依赖在线解析站。

## 运行与输出

- 在本 skill 所属仓库根目录运行，或使用脚本绝对路径。需要 Python ≥3.10、`uv`、FFmpeg / FFprobe；`uv run` 根据脚本声明准备 yt-dlp。
- 优先采用调用方的 `TOPIC_DIR`、`CONTENT_ROOT`，未提供时可定位同级 `../content`；写入前读取实际资产仓库的 `AGENTS.md`，由它确定素材目录。用户另行指定临时研究目录时使用该目录。
- `-o` 必填，必须在工具仓库之外。正式素材、账号凭证和临时 CDN 地址不进入本仓库。

```sh
uv run skills/media-download/scripts/bilibili_download.py "https://www.bilibili.com/video/BVxxxxxxxxxx/" -o "<素材目录>"
uv run skills/media-download/scripts/bilibili_download.py "https://www.bilibili.com/video/BVxxxxxxxxxx/?p=2" -o "<素材目录>"
uv run skills/media-download/scripts/bilibili_download.py "BVxxxxxxxxxx" --all-parts -o "<素材目录>"
uv run skills/media-download/scripts/bilibili_download.py "<链接>" --metadata-only -o "<素材目录>"
uv run skills/media-download/scripts/bilibili_download.py "<链接>" --subtitles -o "<素材目录>"
```

同一命令可接多个链接。支持完整普通投稿链接、BV / av 号和 b23.tv 短链；默认只下指定的 P，无 `p` 参数时下 P1。`--all-parts` 显式下载该投稿全部分 P，不扩展到 UP 主主页或推荐合集。番剧、直播、互动视频和付费内容不在此入口的支持范围。

每个分 P 保存到 `<素材目录>/<BV号>/p001/`，包含 `source.mp4`（上游格式需要时可能是其他容器）、`metadata.json` 与可选字幕。元数据仅保留标题、作者、稳定来源、格式、实际流信息、文件大小和 SHA-256，不保存 yt-dlp 原始信息 JSON。

## 画质、登录与字幕

- 默认优先 H.264 视频加最佳音轨，便于后续剪辑；缺少 H.264 时采用可用最佳格式。只选择当前访问权限下的格式，实际分辨率见 `metadata.json`。
- 画质受视频、账号和 B 站策略影响。1080p、4K、高码率与大会员权限不能一概而论。需要查看可用画质时先跑 `--metadata-only`。
- `--subtitles` 下载可获取的字幕，排除弹幕。匿名访问可能得到视频却没有字幕；字幕缺失不当作视频下载失败。研究视频时可衔接本地语音转录，并核对画面中的站名、价格和数字。
- 用户已提供自己有权使用的 Netscape Cookie 文件时可追加 `--cookies "<外部凭证文件>"`，工具只在内存载入，不修改原文件。不默认扫描或导出浏览器登录态；不绕过付费、私密或地域访问控制。

## 完整性与失败处理

- `complete: true` 只在音视频合并、FFprobe 确认视频流和音轨、时长合理、文件哈希记录完成后写入。此检查不等于完整解码或内容审阅。
- 重跑先校验已完成归档并跳过；损坏或缺失则报错。`--force` 用于用户要求修复、重下或补取字幕时替换该分 P 的下载文件。
- 未完成下载保留 yt-dlp 的 `.part` 等文件，下次可续传；媒体 URL 过期或服务器不支持 Range 时可能重下。`--metadata-only` 单独写 `metadata-preview.json`，不覆盖下载进度。
- 标准输出每个分 P 一行 JSON，状态为 `downloaded`、`skipped`、`metadata` 或 `failed`；日志在标准错误。退出码 0 表示全部成功或跳过，1 表示有下载失败，2 表示参数或本地依赖错误。
- 提取失败先检查 yt-dlp 更新，`uv run --upgrade-package yt-dlp skills/media-download/scripts/bilibili_download.py …`。412、验证码、登录要求或 403 应报告实际错误，不推断视频已删除。优先检查 [上游问题](https://github.com/yt-dlp/yt-dlp/issues?q=bilibili)，必要时用已连接浏览器核对页面。

选型依据及验证边界见 [下载器选型](bilibili-tool-selection.md)。
