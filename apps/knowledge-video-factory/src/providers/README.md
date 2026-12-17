# 外部服务适配层

当前中文 TTS 路径如下。

- [火山 Seed TTS 3.0](../../../../skills/video-audio-workflow/references/volcengine.md) 可按场生成 WAV 与词级时间戳。默认离线列计划，付费请求须显式开启。

- Fish Audio：正式默认路径，支持官方直连与 OpenRouter；逐场景生成，配置来自项目 `config.json`。`--transport`、项目 `voice.transport`、本机 `~/.config/content-studio/voice.json` 依次决定接入路径。直连凭证来自环境变量或 app `.env`；OpenRouter 还支持显式密钥文件和本机配置的文件引用。
- Qwen3-TTS 0.6B：离线、零调用费兜底；通过独立 `.venv-qwen` 环境运行。
- Edge Neural TTS：快速工程预览路径，无需账号，需联网；通过项目 `.venv` 隔离安装。
- Windows SAPI：最低依赖的离线预览回退；是否可用取决于本机语音组件。

Fish 和 Qwen 必须先分别运行 `scripts/generate-fish-project.py` 或 `scripts/generate-qwen-project-local.py`，再由 `scripts/prepare-project.mjs` 读取预生成音频。Edge 与 SAPI 可由准备脚本按需生成；SAPI 适配脚本是 `scripts/generate-sapi.ps1`。

OpenRouter 复用共享 `tools/openrouter_tts.py`，默认使用 `fish-audio/s2.1-pro-free:free`，记录实际时长、生成 ID 与音频哈希。该路径不支持 Fish 直连接口的语速字段；需要调节时通过项目播放语速小幅微调并重新试听。接口失败时保持原模型报错，不转到收费模型。

任何云端生成都必须在脚本人工确认后执行。Fish 的公开声线 ID 只作为已验证候选，商用前核实授权并优先替换为权属明确的品牌声线。

建议统一返回：音频路径、真实时长、词级时间戳、服务请求 ID、成本信息和可复现参数。密钥从环境变量读取。
