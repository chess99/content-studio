---
name: media-download
description: 下载、归档在线视频/图集并一键蒸馏为 AI 可读的研究证据包（口播转写 + 场景关键帧 + macOS Vision OCR）。用于抖音、B站、YouTube 等媒体素材获取与博主内容研究。
---

# 媒体下载与研究蒸馏

按来源选择下载器，下载后可一键运行 `tools/media_digest.py` 将视频批量蒸馏为紧凑的 `digest.md` 与 `bundle.md`（供 AI 一次通读，替代直接喂原始视频）。

## 快速路由

| 来源 / 需求 | 命令与参考 |
|---|---|
| 抖音单作品、图集、分享短链或带 `vid=`/`modal_id=` 的主页链接 | `uv run skills/media-download/scripts/douyin_download.py single "<链接或ID>" -o "<OUTPUT_DIR>"`（详见 [抖音下载](references/douyin.md)） |
| B 站单稿 / 全部分 P | `uv run skills/media-download/scripts/bilibili_download.py "<链接或BV>" -o "<OUTPUT_DIR>"`（详见 [B 站下载](references/bilibili.md)） |
| B 站 UP 主页 / YouTube 频道或播放列表枚举 | `yt-dlp --ignore-config --flat-playlist --dump-single-json --playlist-end 30 "<主页或列表链接>"`（详见 [通用下载](references/yt-dlp.md)） |
| 跨合集/跨主题代表性选样 | `python3 tools/media_digest.py "<creator-index.json>" --sample --strategy typical --limit 5` |
| 视频批量蒸馏为 AI 证据包（单遍抽帧 + Vision OCR + Apple Silicon ASR） | `python3 tools/media_digest.py "<MEDIA_DIR>" -o "<RESEARCH_DIR>"` |

## 约束与验收

- **外部输出边界**：优先采用 `TOPIC_DIR` / `CONTENT_ROOT`；未提供时定位同级 `../content`，遵循其 `AGENTS.md`（研究类放入 `research/YYYYMMDD-<slug>/`）。严禁将正式素材、模型权重或凭证写入本工具仓库。
- **PATH 提醒**：非交互 shell 中如提示 `uv: command not found`，先追加 `export PATH="/Users/zcs/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"`。
- **抖音主页说明**：抖音公开移动分享页对未登录主页存在前端风控，单作品下载器支持带 `?vid=` / `modal_id=` 的链接及批量 ID 列表；需要批量研究某博主时，先通过浏览器/列表拿到作品 ID，再用 `douyin_download.py single <id1> <id2> ...` 限流归档并交给 `tools/media_digest.py` 蒸馏。
- **完整性护栏**：`complete: true` 仅在媒体流校验（FFprobe）与 SHA-256 记录完成后写入；封面或纯音频不得冒充视频。遇到验证码或权限限制直接报告实际状态，不绕过访问控制。
