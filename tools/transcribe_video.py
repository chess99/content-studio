#!/usr/bin/env python3
"""Transcribe a local video/audio file with automatic backend selection and caching.

Backends (auto priority on Apple Silicon):
1. mlx-whisper (Apple Silicon Metal accelerated, invoked directly or via `uv run --with mlx-whisper`)
2. faster-whisper (if installed)
3. whisper-cli (whisper.cpp GGML fallback)

All model caches stay outside this repository (HF_HOME defaults to ~/.cache/huggingface).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

DEFAULT_MLX_MODEL = "mlx-community/whisper-small-mlx"
DEFAULT_WHISPER_CPP_MODEL = Path.home() / ".cache" / "content-studio" / "asr" / "ggml-small.bin"
DEFAULT_PROMPT = "请使用简体中文输出标点完整的财报、股市、指标与技术分析口播内容。"
MAX_PROMPT_CHARS = 180  # Keep well within Whisper's 224-token initial_prompt budget.


def clamp_prompt(prompt: str | None) -> str:
    if not prompt:
        return ""
    cleaned = " ".join(prompt.split())
    return cleaned[:MAX_PROMPT_CHARS]


def file_fingerprint(path: Path) -> str:
    st = path.stat()
    h = hashlib.sha256()
    h.update(f"{st.st_size}:{st.st_mtime_ns}".encode("utf-8"))
    with path.open("rb") as fh:
        h.update(fh.read(65536))
    return h.hexdigest()[:16]


def format_ts(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000)))
    ms = total_ms % 1000
    total_s = total_ms // 1000
    s = total_s % 60
    m = (total_s // 60) % 60
    h = total_s // 3600
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def format_srt_ts(seconds: float) -> str:
    return format_ts(seconds).replace(".", ",")


def detect_backend(requested: str = "auto") -> str:
    if requested != "auto":
        return requested
    if platform.system() == "Darwin" and platform.machine() == "arm64":
        try:
            __import__("mlx_whisper")
            return "mlx-whisper"
        except ImportError:
            if shutil.which("uv"):
                return "mlx-whisper-uv"
    try:
        __import__("faster_whisper")
        return "faster-whisper"
    except ImportError:
        pass
    if shutil.which("whisper-cli"):
        return "whisper-cli"
    if shutil.which("uv"):
        return "mlx-whisper-uv"
    raise RuntimeError("未找到可用的本地语音转写后端（需要 uv/mlx-whisper、faster-whisper 或 whisper-cli）")


def extract_wav(video: Path, wav: Path) -> None:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("缺少 ffmpeg，无法提取音轨")
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vn", "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"提取音轨失败：{proc.stderr.strip()[-1000:]}")


def run_mlx_whisper_inproc(wav: Path, model: str, language: str, prompt: str) -> list[dict]:
    import mlx_whisper  # type: ignore

    kwargs = {"path_or_hf_repo": model, "language": language}
    if prompt:
        kwargs["initial_prompt"] = prompt
    res = mlx_whisper.transcribe(str(wav), **kwargs)
    return [
        {"start": float(seg.get("start", 0.0)), "end": float(seg.get("end", 0.0)), "text": str(seg.get("text", "")).strip()}
        for seg in res.get("segments", [])
        if str(seg.get("text", "")).strip()
    ]


def run_mlx_whisper_uv(wav: Path, model: str, language: str, prompt: str) -> list[dict]:
    uv = shutil.which("uv")
    if not uv:
        raise RuntimeError("缺少 uv，无法启动 mlx-whisper 隔离环境")
    env = os.environ.copy()
    env.setdefault("HF_HOME", str(Path.home() / ".cache" / "huggingface"))
    env.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    runner = (
        "import json, sys, mlx_whisper; "
        "wav, model, lang, prompt = sys.argv[1:5]; "
        "kw = {'path_or_hf_repo': model, 'language': lang}; "
        "kw.update({'initial_prompt': prompt} if prompt else {}); "
        "res = mlx_whisper.transcribe(wav, **kw); "
        "segs = [{'start': float(s.get('start', 0)), 'end': float(s.get('end', 0)), 'text': str(s.get('text', '')).strip()} "
        "for s in res.get('segments', []) if str(s.get('text', '')).strip()]; "
        "print(json.dumps(segs, ensure_ascii=False))"
    )
    proc = subprocess.run(
        [uv, "run", "--python", "3.12", "--with", "mlx-whisper", "python", "-c", runner, str(wav), model, language, prompt],
        env=env, capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"mlx-whisper 转写失败：{proc.stderr.strip()[-1500:]}")
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    if not lines:
        return []
    return json.loads(lines[-1])


def run_faster_whisper(wav: Path, model: str, language: str, prompt: str) -> list[dict]:
    from faster_whisper import WhisperModel  # type: ignore

    model_name = "small" if model == DEFAULT_MLX_MODEL else model
    wm = WhisperModel(model_name, device="auto", compute_type="int8")
    segments, _ = wm.transcribe(str(wav), language=language, initial_prompt=prompt or None)
    return [
        {"start": float(seg.start), "end": float(seg.end), "text": seg.text.strip()}
        for seg in segments
        if seg.text.strip()
    ]


def run_whisper_cli(wav: Path, model_path: Path, language: str, prompt: str, out_base: Path) -> list[dict]:
    if not shutil.which("whisper-cli"):
        raise RuntimeError("缺少 whisper-cli")
    if not model_path.is_file():
        raise RuntimeError(f"缺少 GGML 模型文件：{model_path}")
    cmd = [
        "whisper-cli", "-m", str(model_path), "-f", str(wav), "-l", language,
        "-osrt", "-of", str(out_base),
    ]
    if prompt:
        cmd.extend(["--prompt", prompt])
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"whisper-cli 执行失败：{proc.stderr.strip()[-1000:]}")
    srt_path = out_base.with_suffix(".srt")
    if not srt_path.is_file():
        return []
    segments: list[dict] = []
    for block in re.split(r"\n\s*\n", srt_path.read_text(encoding="utf-8").strip()):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if len(lines) < 3 or "-->" not in lines[1]:
            continue
        start_s, end_s = [p.strip() for p in lines[1].split("-->", 1)]
        def to_sec(ts: str) -> float:
            h, m, rest = ts.replace(",", ".").split(":")
            return int(h) * 3600 + int(m) * 60 + float(rest)
        segments.append({"start": to_sec(start_s), "end": to_sec(end_s), "text": " ".join(lines[2:])})
    return segments


def _atomic_write(path: Path, text: str) -> None:
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _prompt_hash(prompt: str) -> str:
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:12]


def write_outputs(out_dir: Path, basename: str, video: Path, backend: str, model: str,
                  language: str, prompt_hash: str, fingerprint: str, segments: list[dict]) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"{basename}.json"
    md_path = out_dir / f"{basename}.md"
    srt_path = out_dir / f"{basename}.srt"
    txt_path = out_dir / f"{basename}.txt"

    srt_lines: list[str] = []
    md_lines = [
        f"# 视频语音转写（{backend} / {model}）",
        "",
        f"- 视频：`{video.name}`",
        f"- 片段数：{len(segments)}",
        "",
    ]
    plain_lines: list[str] = []
    for idx, seg in enumerate(segments, 1):
        start, end, text = float(seg["start"]), float(seg["end"]), str(seg["text"]).strip()
        srt_lines.append(f"{idx}\n{format_srt_ts(start)} --> {format_srt_ts(end)}\n{text}\n")
        md_lines.append(f"- [{format_ts(start)} --> {format_ts(end)}] {text}")
        plain_lines.append(text)

    # Write sibling artifacts before committing JSON as the cache sentinel.
    _atomic_write(srt_path, "\n".join(srt_lines))
    _atomic_write(md_path, "\n".join(md_lines) + "\n")
    _atomic_write(txt_path, "\n".join(plain_lines) + "\n")

    payload = {
        "schema_version": 2,
        "video": str(video),
        "fingerprint": fingerprint,
        "backend": backend,
        "model": model,
        "language": language,
        "prompt_hash": prompt_hash,
        "segment_count": len(segments),
        "segments": segments,
    }
    _atomic_write(json_path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    return {
        "status": "transcribed",
        "backend": backend,
        "model": model,
        "segment_count": len(segments),
        "json": str(json_path),
        "md": str(md_path),
        "srt": str(srt_path),
        "txt": str(txt_path),
    }


def transcribe(video: Path, out_dir: Path, *, backend: str = "auto", model: str = DEFAULT_MLX_MODEL,
               language: str = "zh", prompt: str = DEFAULT_PROMPT, basename: str = "transcript",
               force: bool = False) -> dict:
    video = video.expanduser().resolve()
    out_dir = out_dir.expanduser().resolve()
    if not video.is_file():
        raise FileNotFoundError(f"输入文件不存在：{video}")

    fp = file_fingerprint(video)
    chosen = detect_backend(backend)
    safe_prompt = clamp_prompt(prompt)
    p_hash = _prompt_hash(safe_prompt)
    cached_json = out_dir / f"{basename}.json"
    md_path = out_dir / f"{basename}.md"
    srt_path = out_dir / f"{basename}.srt"
    txt_path = out_dir / f"{basename}.txt"
    if not force and cached_json.is_file() and md_path.is_file() and srt_path.is_file() and txt_path.is_file():
        try:
            cached = json.loads(cached_json.read_text(encoding="utf-8"))
            if (
                cached.get("fingerprint") == fp
                and cached.get("backend") == chosen
                and cached.get("model") == model
                and cached.get("language") == language
                and cached.get("prompt_hash") == p_hash
                and isinstance(cached.get("segments"), list)
            ):
                return {
                    "status": "cached",
                    "backend": cached.get("backend"),
                    "model": cached.get("model"),
                    "segment_count": len(cached["segments"]),
                    "json": str(cached_json),
                    "md": str(md_path),
                    "srt": str(srt_path),
                    "txt": str(txt_path),
                }
        except (ValueError, OSError):
            pass

    with tempfile.TemporaryDirectory(prefix="content-asr-") as tmp:
        wav = Path(tmp) / "audio.wav"
        extract_wav(video, wav)
        if chosen == "mlx-whisper":
            segments = run_mlx_whisper_inproc(wav, model, language, safe_prompt)
        elif chosen == "mlx-whisper-uv":
            segments = run_mlx_whisper_uv(wav, model, language, safe_prompt)
        elif chosen == "faster-whisper":
            segments = run_faster_whisper(wav, model, language, safe_prompt)
        elif chosen == "whisper-cli":
            model_path = Path(model) if model != DEFAULT_MLX_MODEL else DEFAULT_WHISPER_CPP_MODEL
            segments = run_whisper_cli(wav, model_path, language, safe_prompt, Path(tmp) / "out")
        else:
            raise ValueError(f"不支持的后端：{chosen}")

    return write_outputs(out_dir, basename, video, chosen, model, language, p_hash, fp, segments)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path, help="输入视频或音频文件")
    parser.add_argument("--out-dir", type=Path, required=True, help="输出目录（须在仓库外）")
    parser.add_argument("--backend", default="auto", choices=("auto", "mlx-whisper", "mlx-whisper-uv", "faster-whisper", "whisper-cli"))
    parser.add_argument("--model", default=DEFAULT_MLX_MODEL, help="模型名称或 GGML 路径")
    parser.add_argument("--language", default="zh")
    parser.add_argument("--prompt", default=DEFAULT_PROMPT)
    parser.add_argument("--basename", default="transcript")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    result = transcribe(
        args.video, args.out_dir, backend=args.backend, model=args.model,
        language=args.language, prompt=args.prompt, basename=args.basename, force=args.force,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
