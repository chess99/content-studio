---
name: media-download
description: 下载微信视频号（weixin.qq.com/sph/ 分享链接）、抖音、B 站、YouTube 等平台的视频、音频和图集，或按需提取视频画面文字和口播。用于保存指定媒体、分析参考片和研究创作者。
---

# 媒体下载与分析

先区分用户要文件还是要了解内容。

- 分析视频、研究博主、测试下载器时，只在对话中给结论和必要的来源链接。需要本地处理时，用系统临时目录作为 `<OUTPUT_DIR>`，如 `mktemp -d` 创建的目录。用完只清理本次创建的临时文件。不要在内容库建调研项目，也不为失效引用补存副本。
- 明确要求下载、归档或交付字幕时，按要求保存到指定目录。正式作品要用的素材遵循内容库 `AGENTS.md`，只保留选用的内容和必要的授权信息。不要覆盖用户原件。

## 快速路由

| 来源 / 需求 | 命令与参考 |
|---|---|
| 微信视频号普通视频分享链接 | `uv run skills/media-download/scripts/wechat_channels_download.py "<链接>" -o "<OUTPUT_DIR>"`（详见 [视频号下载与登录](references/wechat-channels.md)） |
| 抖音单作品、图集、分享短链或带 `vid=`/`modal_id=` 的主页链接 | `uv run skills/media-download/scripts/douyin_download.py single "<链接或ID>" -o "<OUTPUT_DIR>"`（详见 [抖音下载](references/douyin.md)） |
| B 站单稿 / 全部分 P | `uv run skills/media-download/scripts/bilibili_download.py "<链接或BV>" -o "<OUTPUT_DIR>"`（详见 [B 站下载](references/bilibili.md)） |
| B 站 UP 主页 / YouTube 频道或播放列表枚举 | `yt-dlp --ignore-config --flat-playlist --dump-single-json --playlist-end 30 "<主页或列表链接>"`（详见 [通用下载](references/yt-dlp.md)） |
| 跨合集/跨主题代表性选样 | `python3 tools/media_digest.py "<creator-index.json>" --sample --strategy typical --limit 5` |
| 从视频文件、单作品目录或批量媒体目录提取画面文字与口播 | `python3 tools/media_digest.py "<输入路径>"` |

`media_digest.py` 默认只打印带时间码的文字，按需使用 `--no-ocr` 或 `--no-asr`。仅在要求导出提取文本时加 `-o "<输出目录>"`，整批写一份 `summary.md`。原始转写供核对，回答时提炼判断并区分观察和推测。

## 下载与核对

- 只处理要求的作品或范围。抖音下载器不枚举主页，批量研究时先通过浏览器或已有列表取得作品 ID，再用 `single <id1> <id2> ...` 下载选中的样本。
- 先核对实际媒体类型、数量、时长和音轨。封面、预览和纯音频不能当作完整视频。下载器的校验信息用于断点恢复和完整性检查，无需另做报告。
- 遇到验证码、付费或权限限制，说明实际情况，不绕过访问控制。模型权重、凭证和下载文件不进工具仓库。
