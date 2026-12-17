"""使用 Fish Audio 为项目生成同稿样音或逐场景配音。"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from project_paths import add_project_arguments, resolve_project

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
from openrouter_tts import load_api_key, load_settings, synthesize, normalize_model
from asset_reuse import can_reuse, record_output


DEFAULT_MODEL = "s2.1-pro-free"
DEFAULT_SPEED = 1.05


def main() -> None:
    parser = argparse.ArgumentParser()
    add_project_arguments(parser)
    parser.add_argument("--config", default="config.json", help="项目内的配置文件名")
    parser.add_argument("--reference-id")
    parser.add_argument("--voice-alias", default="voice")
    parser.add_argument("--model")
    parser.add_argument("--speed", type=float)
    parser.add_argument("--transport", choices=["fish-audio", "openrouter"])
    parser.add_argument("--api-key-file", type=Path)
    parser.add_argument("--sample", action="store_true")
    parser.add_argument("--scene", action="append", help="只生成指定场景，可重复传入；与 --force 合用时只重做这些场景")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    project_dir, project_key = resolve_project(root, args)
    config_path = project_dir / args.config
    config = json.loads(config_path.read_text(encoding="utf-8"))
    voice = resolve_voice_settings(
        config,
        reference_id=args.reference_id,
        model=args.model,
        speed=args.speed,
    )
    require_script_approval(config)

    env = load_env(root / ".env")
    local_voice = load_settings()
    transport = args.transport or config.get("voice", {}).get("transport") or local_voice.get("provider", "fish-audio")
    if transport not in {"openrouter", "fish-audio"}:
        raise ValueError(f"不支持的 Fish transport：{transport}")

    script = json.loads((project_dir / "script.json").read_text(encoding="utf-8"))
    if args.sample and args.scene:
        raise ValueError("--sample 与 --scene 不能同时使用。")
    script["scenes"] = [s for s in script["scenes"] if "silentFrames" not in s and not s.get("audioFile")]
    if not script["scenes"]:
        raise ValueError("脚本没有场景。")
    if args.sample:
        sample_id = f"fish-{voice['model'].replace('/', '-').replace(':', '-')}-{args.voice_alias}"
        jobs = [(
            sample_id,
            " ".join(script["scenes"][i]["displayText"] for i in dict.fromkeys([0, min(4, len(script["scenes"]) - 1)])),
            project_dir / "publish" / "voice-samples" / f"{sample_id}.mp3",
        )]
    else:
        audio_subdirectory = voice["audioSubdirectory"]
        audio_extension = voice["audioExtension"]
        jobs = [
            (
                scene["id"],
                scene.get("speechText") or scene["displayText"],
                root / "public" / "generated" / project_key / audio_subdirectory / f'{scene["id"]}.{audio_extension}',
            )
            for scene in script["scenes"]
        ]
        if args.scene:
            unknown = set(args.scene) - {job[0] for job in jobs}
            if unknown:
                raise ValueError(f"场景不存在：{', '.join(sorted(unknown))}")
            jobs = [job for job in jobs if job[0] in args.scene]

    # Inspect the complete change before making any network requests.
    prepared = [(job_id, text, destination, generation_request(text, voice, transport))
                for job_id, text, destination in jobs]
    reusable = [not args.force and can_reuse(destination, request)
                for _, _, destination, request in prepared]
    if all(reusable):
        print(f"全部 {len(jobs)} 段配音与请求、文件记录一致，沿用现有素材。")
        return
    if transport == "openrouter":
        api_key = (load_api_key(args.api_key_file) if args.api_key_file else
                   env.get("OPENROUTER_API_KEY") or load_api_key(settings=local_voice))
    else:
        api_key = os.environ.get("FISH_AUDIO_API_KEY") or env.get("FISH_AUDIO_API_KEY")
        if not api_key:
            raise RuntimeError("缺少 FISH_AUDIO_API_KEY")

    for index, (job_id, text, destination, request) in enumerate(prepared, start=1):
        destination.parent.mkdir(parents=True, exist_ok=True)
        if reusable[index - 1]:
            print(f"[{index}/{len(jobs)}] 跳过 {job_id}")
            continue
        if transport == "openrouter":
            metadata = synthesize(text, destination, api_key, model=voice["model"],
                                  voice=voice["referenceId"], force=args.force)
            record_output(destination, request, text)
            print(f"[{index}/{len(jobs)}] {job_id} / OpenRouter / {metadata['duration']:.2f}s")
            continue
        body = json.dumps(request["payload"], ensure_ascii=False).encode("utf-8")
        audio = request_audio(api_key, voice["model"], body)
        if len(audio) < 1024:
            raise RuntimeError(f"Fish Audio 返回文件过小：{len(audio)} bytes")
        with tempfile.NamedTemporaryFile(dir=destination.parent, suffix=".mp3", delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(audio)
        try:
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)
        record_output(destination, request, text)
        print(f"[{index}/{len(jobs)}] {job_id} / {len(audio)} bytes")


def generation_request(text: str, voice: dict, transport: str) -> dict:
    if transport == "openrouter":
        return {"provider": transport, "model": normalize_model(voice["model"]),
                "payload": {"input": text, "voice": voice["referenceId"], "response_format": "mp3"}}
    return {"provider": transport, "model": voice["model"], "payload": {
        "text": text,
        "reference_id": voice["referenceId"],
        "temperature": 0.6,
        "top_p": 0.7,
        "prosody": {"speed": voice["speed"], "volume": 0, "normalize_loudness": True},
        "chunk_length": 200,
        "normalize": True,
        "format": "mp3",
        "sample_rate": 44100,
        "mp3_bitrate": 192,
        "latency": "normal",
        "max_new_tokens": 4096,
        "repetition_penalty": 1.2,
        "min_chunk_length": 50,
        "condition_on_previous_chunks": True,
        "early_stop_threshold": 1,
    }}


def resolve_voice_settings(
    config: dict,
    *,
    reference_id: str | None = None,
    model: str | None = None,
    speed: float | None = None,
) -> dict[str, str | float]:
    voice = config.get("voice") or {}
    provider = voice.get("provider")
    if provider != "fish-audio" and not reference_id:
        raise ValueError(
            f"当前 voice.provider={provider!r}，默认生成 Fish 配音需要设为 'fish-audio'；"
            "试听其他配置时可显式传入 --reference-id。"
        )

    resolved_reference_id = reference_id or voice.get("referenceId")
    if not resolved_reference_id:
        raise ValueError("Fish Audio 缺少 referenceId；请写入 config.json 的 voice.referenceId 或传入 --reference-id。")

    resolved_model = model or voice.get("model") or DEFAULT_MODEL
    resolved_speed = speed if speed is not None else voice.get("rate", DEFAULT_SPEED)
    if isinstance(resolved_speed, bool) or not isinstance(resolved_speed, (int, float)):
        raise ValueError(f"Fish Audio voice.rate 必须是数字：{resolved_speed!r}")
    if not 0.5 <= float(resolved_speed) <= 2:
        raise ValueError(f"无效 Fish Audio 语速：{resolved_speed}")

    audio_extension = voice.get("audioExtension", "mp3")
    if audio_extension != "mp3":
        raise ValueError("当前 Fish Audio 生成器只支持 voice.audioExtension='mp3'")

    return {
        "referenceId": str(resolved_reference_id),
        "model": str(resolved_model),
        "speed": float(resolved_speed),
        "audioSubdirectory": str(voice.get("audioSubdirectory", "audio-fish")),
        "audioExtension": audio_extension,
    }


def require_script_approval(config: dict) -> None:
    if (config.get("gates") or {}).get("scriptApproved") is not True:
        raise RuntimeError("脚本尚未通过人工审核：请先将 config.json 的 gates.scriptApproved 设为 true。")


def request_audio(api_key: str, model: str, body: bytes, attempts: int = 4) -> bytes:
    request = urllib.request.Request(
        "https://api.fish.audio/v1/tts",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "model": model,
        },
    )
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(request, timeout=240) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")[:1000]
            raise RuntimeError(f"Fish Audio 请求失败：{error.code} {detail}") from error
        except (urllib.error.URLError, TimeoutError) as error:
            last_error = error
            if attempt == attempts:
                break
            delay = 1.5 * (2 ** (attempt - 1))
            print(f"Fish Audio 连接失败，{delay:g} 秒后重试（{attempt}/{attempts}）")
            time.sleep(delay)
    raise RuntimeError("Fish Audio 多次连接失败") from last_error


def load_env(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    result: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        result[key] = value
    return result


if __name__ == "__main__":
    main()
