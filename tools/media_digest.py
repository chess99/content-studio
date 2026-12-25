#!/usr/bin/env python3
"""从本地视频提取带时间码的画面文字与口播，默认只输出到终端。"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import media_review  # noqa: E402
import transcribe_video  # noqa: E402
import vision_ocr  # noqa: E402

VIDEO_EXTS = (".mp4", ".mkv", ".webm", ".mov", ".flv")


def external_output(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    if resolved == ROOT or ROOT in resolved.parents:
        raise ValueError("输出目录必须位于 content-studio 仓库之外")
    return resolved


def dedup_ocr_lines(frames_ocr: list[tuple[float, list[str]]]) -> list[tuple[float, list[str]]]:
    """过滤相邻关键帧之间高度重复的 OCR 文本行，保留新增/变化的指标和图表文字。"""
    seen: set[str] = set()
    cleaned: list[tuple[float, list[str]]] = []
    for ts, lines in frames_ocr:
        unique_lines: list[str] = []
        for ln in lines:
            norm = re.sub(r"\s+", "", ln)
            if len(norm) < 2 or norm in seen:
                continue
            seen.add(norm)
            unique_lines.append(ln)
        if unique_lines:
            cleaned.append((ts, unique_lines))
    return cleaned


def digest_one_video(video_path: Path, *, max_frames: int = 14,
                     scene_threshold: float = 0.12, min_interval: float = 3.0,
                     enable_ocr: bool = True, enable_asr: bool = True,
                     asr_backend: str = "auto", asr_model: str = transcribe_video.DEFAULT_MLX_MODEL,
                     prompt: str = transcribe_video.DEFAULT_PROMPT) -> dict:
    """原片目录只读。每条视频独占一个临时目录，异常退出也清理中间文件。"""
    meta_path = video_path.parent / "metadata.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
    title = meta.get("title") or video_path.stem
    author = meta.get("author") or meta.get("uploader")
    source = meta.get("source_url") or f"{video_path.parent.name}/{video_path.name}"
    errors: list[str] = []
    dedup_ocr = []
    transcript_segments = []

    with tempfile.TemporaryDirectory(prefix="media-digest-") as temp:
        work = Path(temp).resolve()
        if enable_ocr:
            try:
                frames = media_review.extract_keyframes(
                    video_path, work / "keyframes", scene_threshold=scene_threshold,
                    min_interval=min_interval, max_frames=max_frames,
                )
                lines = vision_ocr.ocr_images([Path(f["path"]) for f in frames])
                dedup_ocr = dedup_ocr_lines([
                    (float(f["timestamp"]), lines.get(f["path"]) or []) for f in frames
                ])
            except Exception as exc:
                errors.append(f"OCR 失败：{exc}")
        if enable_asr:
            try:
                result = transcribe_video.transcribe(
                    video_path, work, backend=asr_backend, model=asr_model, prompt=prompt,
                )
                transcript = json.loads(Path(result["json"]).read_text(encoding="utf-8"))
                transcript_segments = [s for s in transcript.get("segments", []) if str(s.get("text", "")).strip()]
            except Exception as exc:
                errors.append(f"转写失败：{exc}")

    byline = f"{author} · " if author else ""
    md_lines = [f"# {title}", "", f"{byline}{source}", ""]
    if dedup_ocr:
        md_lines.append("## 画面文字")
        md_lines.append("")
        for ts, lines in dedup_ocr:
            md_lines.append(f"- **[{int(ts // 60):02d}:{int(ts % 60):02d}]** " + "；".join(lines))
        md_lines.append("")
    if transcript_segments:
        md_lines.append("## 口播")
        md_lines.append("")
        bucket_text: list[str] = []
        bucket_start: float | None = None
        for seg in transcript_segments:
            st = float(seg.get("start", 0.0))
            txt = str(seg.get("text", "")).strip()
            if bucket_start is None:
                bucket_start = st
            if st - bucket_start >= 30.0 and bucket_text:
                md_lines.append(f"- **[{int(bucket_start // 60):02d}:{int(bucket_start % 60):02d}]** " + " ".join(bucket_text))
                bucket_start = st
                bucket_text = [txt]
            else:
                bucket_text.append(txt)
        if bucket_text and bucket_start is not None:
            md_lines.append(f"- **[{int(bucket_start // 60):02d}:{int(bucket_start % 60):02d}]** " + " ".join(bucket_text))
        md_lines.append("")

    text = "\n".join(md_lines).strip() if dedup_ocr or transcript_segments else ""
    if not text and not errors:
        errors.append("未提取到文字或口播")
    return {"video": str(video_path), "text": text, "errors": errors}


def discover_videos(target: Path) -> list[Path]:
    target = target.expanduser().resolve()
    if target.is_file():
        return [target]
    if not target.is_dir():
        raise FileNotFoundError(f"目标路径不存在：{target}")
    direct = [p for p in target.glob("source.*") if p.suffix in VIDEO_EXTS]
    if direct:
        return direct[:1]
    videos = []
    for child in sorted(target.iterdir()):
        if child.is_dir():
            files = [p for p in child.glob("source.*") if p.suffix in VIDEO_EXTS]
            videos.extend(files[:1])
    return videos


def digest_batch(target: Path, out_dir: Path | None = None, *, workers: int = 2,
                 force: bool = False, **kwargs) -> dict:
    """仅在明确指定导出目录且有文字时写一份 Markdown。"""
    videos = discover_videos(target)
    if not videos:
        raise ValueError(f"未在 {target} 下找到可分析的视频文件")
    output = external_output(out_dir) / "summary.md" if out_dir is not None else None
    if output and (output.is_symlink() or (output.exists() and not force)):
        raise FileExistsError(f"请指定新的输出目录：{output}")

    # 多线程首次使用 Vision 时，先在主线程完成一次编译。
    if len(videos) > 1 and kwargs.get("enable_ocr", True) and vision_ocr.is_available():
        vision_ocr.ensure_binary()
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        items = list(pool.map(lambda video: digest_one_video(video, **kwargs), videos))
    text = "\n\n".join(item["text"] for item in items if item["text"])
    if output and text:
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("w" if force else "x", encoding="utf-8") as stream:
            stream.write(text + "\n")
    return {"count": len(items), "items": items, "text": text}


def series_key(item: dict) -> str:
    """将同质化日更标题归并到同一系列桶，便于跨合集/跨主题均衡选样。"""
    mix = (item.get("mix_name") or "").strip()
    if mix:
        return f"mix:{mix}"
    title = (item.get("title") or "").strip()
    cleaned = re.sub(r"^(?:20\d{2}[-./年])?\d{1,2}[-./月]\d{1,2}日?\s*", "", title)
    prefix = re.split(r"[：:|｜#\s]", cleaned, maxsplit=1)[0][:10]
    return f"topic:{prefix or 'other'}"


def select_samples(items: list[dict], *, limit: int = 5, strategy: str = "typical",
                   mix: str | None = None, match: str | None = None,
                   exclude: str | None = None) -> list[dict]:
    """确定性代表性选样：支持跨合集/跨主题均衡 + 互动与时间兼顾。"""
    filtered = list(items)
    if mix:
        filtered = [
            x for x in filtered
            if mix.lower() in (x.get("mix_name") or "").lower() or mix == str(x.get("mix_id") or "")
        ]
    if match:
        pat = re.compile(match, re.I)
        filtered = [x for x in filtered if pat.search((x.get("title") or "") + " " + (x.get("mix_name") or ""))]
    if exclude:
        pat = re.compile(exclude, re.I)
        filtered = [x for x in filtered if not pat.search((x.get("title") or "") + " " + (x.get("mix_name") or ""))]

    if limit <= 0 or not filtered:
        return []
    if strategy == "recent":
        return sorted(filtered, key=lambda x: x.get("created_at") or 0, reverse=True)[:limit]
    if strategy == "likes":
        return sorted(filtered, key=lambda x: x.get("likes") or 0, reverse=True)[:limit]

    buckets: dict[str, list[dict]] = {}
    for item in filtered:
        buckets.setdefault(series_key(item), []).append(item)

    ordered_buckets: list[list[dict]] = []
    for _, group in sorted(buckets.items(), key=lambda kv: len(kv[1]), reverse=True):
        by_likes = sorted(group, key=lambda x: (x.get("likes") or 0, x.get("created_at") or 0), reverse=True)
        by_recent = sorted(group, key=lambda x: x.get("created_at") or 0, reverse=True)
        merged: list[dict] = []
        seen: set[str] = set()
        for a, b in zip(by_likes, by_recent):
            for cand in (a, b):
                cid = str(cand.get("id") or cand.get("url") or cand.get("title"))
                if cid not in seen:
                    seen.add(cid)
                    merged.append(cand)
        ordered_buckets.append(merged)

    picked: list[dict] = []
    while len(picked) < limit and ordered_buckets:
        next_round: list[list[dict]] = []
        for bucket in ordered_buckets:
            if len(picked) >= limit:
                break
            if bucket:
                picked.append(bucket.pop(0))
            if bucket:
                next_round.append(bucket)
        ordered_buckets = next_round
    return picked


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path, help="单个视频文件、单作品目录、批量媒体目录或 creator-index.json（配合 --sample）")
    parser.add_argument("-o", "--output", type=Path, help="另存一份 summary.md 的目录，默认只打印文字")
    parser.add_argument("--sample", action="store_true", help="对目标 JSON 索引执行代表性选样")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--strategy", choices=("typical", "recent", "likes"), default="typical")
    parser.add_argument("--mix", help="按合集名过滤")
    parser.add_argument("--match", help="按标题正则匹配")
    parser.add_argument("--exclude", help="按标题正则排除")
    parser.add_argument("--max-frames", type=int, default=14)
    parser.add_argument("--scene-threshold", type=float, default=0.12)
    parser.add_argument("--min-interval", type=float, default=3.0)
    parser.add_argument("--no-ocr", action="store_true")
    parser.add_argument("--no-asr", action="store_true")
    parser.add_argument("--asr-backend", default="auto")
    parser.add_argument("--asr-model", default=transcribe_video.DEFAULT_MLX_MODEL)
    parser.add_argument("--prompt", default=transcribe_video.DEFAULT_PROMPT)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--force", action="store_true", help="允许替换导出目录已有的 summary.md")
    args = parser.parse_args(argv)
    if args.sample:
        data = json.loads(args.target.expanduser().read_text(encoding="utf-8"))
        items = data.get("items") if isinstance(data, dict) else data
        picked = select_samples(items or [], limit=args.limit, strategy=args.strategy,
                                mix=args.mix, match=args.match, exclude=args.exclude)
        print(json.dumps({"count": len(picked), "strategy": args.strategy, "items": picked}, ensure_ascii=False, indent=2))
        return 0
    res = digest_batch(
        args.target, args.output, workers=args.workers,
        max_frames=args.max_frames, scene_threshold=args.scene_threshold,
        min_interval=args.min_interval, enable_ocr=not args.no_ocr,
        enable_asr=not args.no_asr, asr_backend=args.asr_backend,
        asr_model=args.asr_model, prompt=args.prompt, force=args.force,
    )
    for item in res["items"]:
        for error in item["errors"]:
            print(f'{item["video"]}：{error}', file=sys.stderr)
    if not res["text"]:
        return 1
    print(res["text"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
