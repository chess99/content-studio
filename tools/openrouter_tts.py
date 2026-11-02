"""通过 OpenRouter 生成 MP3 配音，默认使用免费的 Fish S2.1。"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_MODEL = "fish-audio/s2.1-pro-free:free"
DEFAULT_VOICE = "29a7eea9ed484ef6b175da9bcfb49979"
ENDPOINT = "https://openrouter.ai/api/v1/audio/speech"
SETTINGS_PATH = Path.home() / ".config/content-studio/voice.json"


def load_settings(path: Path = SETTINGS_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def load_api_key(key_file: str | Path | None = None, settings: dict | None = None) -> str:
    settings = settings or {}
    if key_file:
        key = Path(key_file).expanduser().read_text(encoding="utf-8").strip()
    elif os.environ.get("OPENROUTER_API_KEY"):
        key = os.environ["OPENROUTER_API_KEY"].strip()
    elif settings.get("apiKeyFile"):
        return load_api_key(settings["apiKeyFile"])
    else:
        raise ValueError("缺少 OPENROUTER_API_KEY；可传 --api-key-file 或在本机 voice.json 配置 apiKeyFile。")
    if key.startswith(("OPENROUTER_API_KEY=", "export OPENROUTER_API_KEY=")):
        key = key.split("=", 1)[1].strip().strip("\"'")
    if not key or any(c.isspace() for c in key):
        raise ValueError("OpenRouter 密钥文件需包含单个密钥，或 OPENROUTER_API_KEY=...。")
    return key


def normalize_model(model: str) -> str:
    # OpenRouter's published example omits :free, but only this route has an endpoint.
    if model in {"s2.1-pro-free", "fish-audio/s2.1-pro-free"}:
        return DEFAULT_MODEL
    return model


def request_speech(text: str, api_key: str, *, model: str = DEFAULT_MODEL,
                   voice: str = DEFAULT_VOICE, attempts: int = 3) -> tuple[bytes, dict]:
    if not text.strip():
        raise ValueError("配音文本为空。")
    model = normalize_model(model)
    payload = {"model": model, "input": text, "response_format": "mp3"}
    if voice:
        payload["voice"] = voice
    request = urllib.request.Request(ENDPOINT, method="POST",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"})
    started = time.monotonic()
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=180) as response:
                data = response.read()
                mime = response.headers.get("Content-Type", "").split(";", 1)[0]
                if mime not in {"audio/mpeg", "audio/mp3"} or len(data) < 1024:
                    raise RuntimeError(f"OpenRouter 未返回有效 MP3（{mime or '无 Content-Type'}，{len(data)} bytes）。")
                return data, {"provider": "openrouter", "model": model, "voice": voice,
                    "responseFormat": "mp3", "mimeType": mime,
                    "generationId": response.headers.get("X-Generation-Id"),
                    "inputSha256": hashlib.sha256(text.encode()).hexdigest(),
                    "audioSha256": hashlib.sha256(data).hexdigest(),
                    "generationSeconds": round(time.monotonic() - started, 3)}
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")
            try:
                detail = json.loads(detail).get("error", {}).get("message", "请求失败")
            except (ValueError, AttributeError):
                detail = "请求失败"
            detail = str(detail).replace(api_key, "[redacted]")[:500]
            if error.code not in {429, 502, 503, 504} or attempt + 1 == attempts:
                raise RuntimeError(f"OpenRouter TTS {error.code}：{detail}") from None
        except (urllib.error.URLError, TimeoutError):
            if attempt + 1 == attempts:
                raise RuntimeError("OpenRouter TTS 连接失败或超时。") from None
        time.sleep(2 ** attempt)
    raise RuntimeError("OpenRouter TTS 未完成。")


def synthesize(text: str, destination: Path, api_key: str, *,
               model: str = DEFAULT_MODEL, voice: str = DEFAULT_VOICE,
               force: bool = False) -> dict:
    if destination.exists() and not force:
        raise FileExistsError(f"输出已存在：{destination}；需要重做时传 --force。")
    data, metadata = request_speech(text, api_key, model=model, voice=voice)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=destination.parent, suffix=".mp3", delete=False) as file:
        temporary = Path(file.name)
        file.write(data)
    try:
        probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "json", str(temporary)], check=True, capture_output=True, text=True)
        metadata["duration"] = float(json.loads(probe.stdout)["format"]["duration"])
        if metadata["duration"] <= 0:
            raise ValueError("生成的 MP3 时长无效。")
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    destination.with_suffix(".json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--text-file", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model")
    parser.add_argument("--voice")
    parser.add_argument("--api-key-file", type=Path)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    settings = load_settings()
    metadata = synthesize(args.text_file.read_text(encoding="utf-8"), args.output,
        load_api_key(args.api_key_file, settings), model=args.model or settings.get("model", DEFAULT_MODEL),
        voice=args.voice or settings.get("voice", DEFAULT_VOICE), force=args.force)
    print(json.dumps({"file": str(args.output), **metadata}, ensure_ascii=False))


if __name__ == "__main__":
    main()
