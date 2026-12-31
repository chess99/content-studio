# 抖音视频投稿 CLI

使用 Node.js、Playwright Core、本机 Chrome 和 ffprobe。脚本操作抖音创作者中心，支持公开、立即发布一条视频，不跨平台同步。首次用手机扫码，后续复用专属浏览器资料。无需修改日常 Chrome 权限或导出 Cookie。

## 使用

在本目录运行。建议使用 Node.js 22 或 24。

```sh
npm ci --ignore-scripts
node login.mjs
node cli.mjs validate /path/to/douyin.json
node cli.mjs publish /path/to/douyin.json --confirm-public
node cli.mjs status /path/to/douyin.json
```

- `validate` 只读本地文件，列出账号、文案、素材、视频时长及历史提交记录。
- `publish` 仅在用户已明确授权公开发布本条作品时运行。上传视频、填写文案、按配置设置 AI 声明、上传双封面、核对表单、提交一次，最后查询作品详情。没有创建平台草稿的命令。
- `status` 只读查询，先核对账号，再按本地作品 ID 查询。没有 ID 时从最新作品中找唯一匹配项。请保留原视频、双封面与清单，查询也使用它们验证身份和时长。列表未刷新时只重查，不补发。

在作品库中将清单和素材放在一起，路径相对清单解析。账号填创作者首页显示的抖音号字符串，话题直接写入描述。AI 声明需按本次素材如实填写。当前版本只支持 `true` 选择「内容由AI生成」或 `false` 保持默认。需要其他声明时不要使用此发布命令。

```json
{
  "account": "目标抖音号",
  "title": "作品标题",
  "description": "作品简介 #话题",
  "video": "video.mp4",
  "cover34": "cover-34.jpg",
  "cover43": "cover-43.jpg",
  "ai": true
}
```

`profiles/` 保存专用 Chrome 会话，`runtime/` 存放按账号和视频内容摘要区分的提交记录，两者均不进入 Git。点击前独占写入 pending 记录。即使网络中断，同一份文件也不会再次上传。出现超时、验证弹窗或状态不明时，先运行 `status`，再核对创作者中心作品管理。只有确认未提交时才能移走对应本地记录。更换机器、丢失记录或重新编码视频后，需另外检查是否已发过。

## 实测记录

2026-12-31 在 macOS 上使用 Playwright Core 1.58.2 和系统 Chrome 分步走通真实投稿，核实公开作品页及创作者中心作品状态。随后整理为上述命令，重新实测了本地校验、按列表查询、按作品 ID 查询。单命令发布没有用同一作品重复测试。网页改版后可在 `editor.mjs` 逐段调整。运行 `npm test` 验证参数校验及防重逻辑。

1. 首页核对抖音号，直接打开[上传页](https://creator.douyin.com/creator-micro/content/upload)。有未发布提示就停下，保留原有内容。独立 Chrome 可直接给文件控件设置路径，中文 MP4 文件名可用。
2. 页面同时存在普通标题和付费视频标题。限定「填写作品标题」和可见的描述编辑器。平台可能把描述换行显示为星号，命令行版本统一按单行填写。声明弹窗点击整行 label，保存后回读声明。
3. 本次页面先竖后横。按 3:4 和 4:3 文字定位，分别设置封面。上传组件同时含新增与替换文件控件，选可见拖拽区内的新增控件。切换方向会同步上一张，需显式上传第二张，保存后核对两张比例。封面预览会卸载视频元素，先切回视频预览再校验时长。
4. 超过 5 分钟的视频可能无法快速检测，本次正常发布。封面检测单独核对。跳回管理页时列表一度仍显示旧数据，刷新后才出现新作品。点击作品标题进入详情，读取状态和作品 ID。列表的「分享」会打开私信对象选择，不用于取链接。

## 方案选择

- [social-auto-upload](https://github.com/dreammis/social-auto-upload/blob/main/docs/CLI.md) 有现成的登录、检查和视频上传命令，适合多平台场景。
- [douyin-auto-publish](https://github.com/Stemmaker/douyin-auto-publish/blob/main/scripts/douyin-publish.cjs) 支持双封面和声明。检查到的版本会尝试放弃已有草稿，且自检失败后仍调用提交步骤。本工具独立实现，保留已有草稿，自检不通过即停止。
- 本次没有可用的抖音开放平台应用授权，实际使用网页自动化，未调用私有接口。将来若有官方应用和投稿授权，可复用清单与去重逻辑。
