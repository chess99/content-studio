# 微信视频号分享链接

用户发来普通视频的 `https://weixin.qq.com/sph/…` 短链、包含短链的分享文字或 `https://channels.weixin.qq.com/finder-preview/pages/sph?id=…` 预览链接时，直接调用脚本。每次处理一条，不枚举账号。暂不支持直播、图集、公众号文章和私密作品。

```sh
uv run skills/media-download/scripts/wechat_channels_download.py "<链接>" -o "<OUTPUT_DIR>"
```

- 需要 Python 3.10+、uv 和 FFprobe。调研时使用本次任务的系统临时目录。下载器通过 [wx-downloader 0.1.2](https://github.com/QinGeneral/wx-downloader) 将规范化的分享链接交给腾讯元宝解析，无需修改代理或安装证书。
- 首次使用或本地登录过期时，脚本打开独立的 Chrome 登录窗口。提醒用户在窗口内完成元宝登录，保持进程运行，登录后自动继续。若微信快捷登录按钮错位，可选弹窗底部的「手机」登录。登录状态默认由依赖保存在本机 `~/.config/wx-channels/`，不要让用户发送 Cookie 或验证码，不打印或提交凭据。
- 后续优先复用本地登录。无人值守时可加 `--no-login` 禁止弹窗。若服务端明确提示登录已失效，执行 `uvx --from wx-downloader==0.1.2 wx-downloader login` 后重试一次。解析失败或无视频地址时报告具体阶段，不反复要求扫码。
- 每条视频保存在 `<OUTPUT_DIR>/<分享码>/source.mp4`，同目录的 `metadata.json` 记录作者、描述、来源链接、文件校验值和媒体信息。分享码只用于识别同一条分享链接，同一作品的不同分享码可能不同。
- 下载成功返回 `downloaded`。已有匹配的归档且大小和 SHA-256 一致时返回 `skipped`，无需登录。目录冲突或校验失败时保留已有文件，换空目录重试。下载失败返回非零退出码。
- 参考片分析直接向 `python3 tools/media_digest.py` 传入上述单作品目录。结合时长、音轨、首尾画面和口播核对完整性。
