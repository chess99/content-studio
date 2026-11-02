# 声音来源与模型选择

核对日期为 2026-11-01。以下按任务选择，未将收费服务和大模型设为工作区必需依赖。

| 能力 | 可选方案 | 本工作区的使用方式与判断 |
|---|---|---|
| 中文口播 | Fish Audio 官方直连、OpenRouter 免费 Fish 路由、本地 Qwen3-TTS；已有真人录音 | 读取项目与本机配置，先验证短样音。OpenRouter 使用共享 `tools/openrouter_tts.py`，免费路由为 `fish-audio/s2.1-pro-free:free`；保持既有脚本审核门禁 |
| 短点击、真实物体、拟音 | Freesound、现有素材库 | 新工具默认 CC0，记录描述、时长、下载量和评分人数，保留候选给 Agent 与人试听选择。下载的是 MP3 预览，原文件需走官方下载 |
| 一致的 UI 声音 | [Kenney UI Audio](https://kenney.nl/assets/ui-audio)、[Interface Sounds](https://kenney.nl/assets/interface-sounds) | 官方标为 CC0；同一素材包便于保持界面声音统一。需要时下载到具体工程，本轮未捆绑整库 |
| 聚合检索 | [Openverse](https://docs.openverse.org/) | 现有 HyperFrames 已集成。公开 API 可能限流、超时或返回过期链接；保留准确名称的离线回退和缺项检查。音效许可按条目核对 |
| 复杂、特殊音效 | [ElevenLabs Sound Effects](https://elevenlabs.io/docs/overview/capabilities/sound-effects) | 可按描述生成环境、物体与复合声音。节奏和命中次数仍要检查。本轮仅核对文档，没有付费听感实测；项目需要时按已有授权使用 |
| 原创配乐 | [Eleven Music](https://elevenlabs.io/docs/overview/capabilities/music) | 支持器乐与段落结构，使用范围按账户计划和音乐条款。本轮未调用，不宣称优于已有音乐 |
| 本地原创配乐 | [ACE-Step 1.5](https://github.com/ace-step/ACE-Step-1.5) | MIT 项目，支持本地硬件；重型模型按项目安装。作者的性能与质量指标不代替本机试听，本轮未安装权重 |
| 音乐生成研究与原型 | [AudioCraft / MusicGen](https://github.com/facebookresearch/audiocraft) | 代码为 MIT，模型权重为 CC BY-NC 4.0，研究原型与商用生产分别选择，不设为默认生产后端 |
| 本地环境声与采样 | [Stable Audio Open](https://huggingface.co/stabilityai/stable-audio-open-1.0) | 适合短音频生成；模型采用 Stability 的独立许可，使用前核对当前商用条件。未自动下载或列为默认 |
| 原创电子音色、简短提示音 | 代码与合成器 | 适合可控的包络、音高与节拍；复杂真实材质、长篇音乐按试听选择录音或专用模型。需要固定种子并保存源码 |
| 真人录音降噪 | [DeepFilterNet](https://github.com/Rikorose/DeepFilterNet)、有授权的录音修复服务 | 需要先有噪声问题证据，保留原声并做前后试听。干净 TTS 默认保持原声，避免自动降噪造成失真。本轮未安装模型 |
| 混音、对位与交付 | 自研 `video_audio.py` + [FFmpeg](https://ffmpeg.org/ffmpeg-filters.html#loudnorm) | 跨 HyperFrames 与 Remotion 复用，逐文件实测落点、分轨让位、双遍响度与编码复测；无账户和额外调用费 |

## 对视频方案的取舍

`vibe-motion/skills` 的 README 已声明停止维护。声音方案位于独立的 [vibe-motion/sound](https://github.com/vibe-motion/sound)，核对 commit 为 `85a3715fc3ec7d1e765e4960643dcbacbc22f8dc`。

公开版检索 Freesound，利用时长、上传者描述、下载量和评分人数辅助选材。它将相关性结果按下载量重排，下载 MP3 预览；默认许可参数是 `any`。多素材库、配乐合成和人声优化混音属于其另外获取的版本。公开源码未包含许可证文件，本工作区没有复制该代码，也不执行其本机代理修改和购买引导。

吸收的原则包括节奏与音色分别判断、录音来源要适合画面、让人类反馈辅助缩小候选范围。自研接口保留搜索相关性，默认 CC0，明确区分预览和原始文件，并生成每个素材的哈希与声学测量。评分与流行度不足以决定最终选材，声音与画面仍须一起试听。

## 录音许可与生成服务

工具代码、模型权重、生成结果、原始录音各自有条款。Freesound API 的接入条款也与单条声音的 CC 许可分别核对，本地搜索器使用公开搜索页面，不预设已有 API 凭证。CC BY 素材保留作者、标题、许可与来源；Pixabay 素材不按 CC0 标记。付费生成与模型部署只在任务需要时引入，声音处理链路保持本地可用。
