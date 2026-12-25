# yt-dlp 通用下载

YouTube 等其他在线音视频优先直接调用 [yt-dlp](https://github.com/yt-dlp/yt-dlp)。先确认机器上有 `yt-dlp`，或用 `uvx --from 'yt-dlp[default]' yt-dlp` 临时运行；不要求修改全局安装。B 站分 P 归档与抖音走本 skill 的专用路径。

## 单条视频

先查看当前可获取的格式，不下载媒体：

```sh
uvx --from 'yt-dlp[default]' yt-dlp --ignore-config --no-playlist -F "<媒体链接>"
```

研究参考片时使用系统临时目录，要求保存时使用指定目录。合并后打印实际文件路径。

```sh
uvx --from 'yt-dlp[default]' yt-dlp --ignore-config --no-playlist \
  -P "<外部素材目录>" -o "%(extractor_key)s/%(id)s/source.%(ext)s" \
  --merge-output-format mp4 --no-simulate --print after_move:filepath "<媒体链接>"
```

`--ignore-config` 避免用户全局配置中的输出路径、自动下载列表或外部命令改变本次任务。默认采用 yt-dlp 的格式选择；用户指定画质或编码时，按 `-F` 结果选择。需要单独音频、字幕或限量列表时，查看当前 `--help` 并使用相应参数，无需再写平台包装脚本。

## 来源与完整性

- 通过 `--skip-download --print '%(extractor_key)s | %(id)s | %(title)s | %(uploader)s | %(webpage_url)s'` 获取精简来源信息；将稳定来源与实际文件一起记录。不默认保存包含临时媒体地址和请求头的完整信息 JSON。
- 下载成功后用 FFprobe 核对音视频流、分辨率和时长；按任务需要完整解码、抽帧或试听。yt-dlp 的成功退出码不能代替媒体验收。
- 此通用命令使用 yt-dlp 原生断点续传和文件存在处理，没有两个内部归档脚本的哈希校验与 `complete` 记录。需要长期归档时按实际文件补充 SHA-256，不把原生跳过称为已完成完整性校验。

## 失败时

先确认版本和 [上游站点问题](https://github.com/yt-dlp/yt-dlp/issues)，可用 `uvx --refresh --from 'yt-dlp[default]' yt-dlp …` 重新解析安装版本。网站进入支持列表不保证任意链接都能下载。

YouTube 可能需要 JavaScript 运行时和当前的 `yt-dlp-ejs` 组件；按 [上游 EJS 指南](https://github.com/yt-dlp/yt-dlp/wiki/EJS) 检查当前依赖，不把缺少运行时或登录校验误判为站点永久不支持。只有用户提供或授权的 Cookie 才可用于需要登录的内容。

当前通用入口未对所有上游站点逐一做真实下载验证；新链接按本次实际结果汇报。
