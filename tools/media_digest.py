#!/usr/bin/env python3
"""将本地视频批量蒸馏为高密度 AI 证据包（单遍场景抽帧 + macOS Vision OCR + 本地 ASR → digest.md & bundle.md）。"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import sys
import threading
import time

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


def atomic_write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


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


def digest_one_video(video_path: Path, item_dir: Path, *, max_frames: int = 14,
                     scene_threshold: float = 0.12, min_interval: float = 3.0,
                     enable_ocr: bool = True, enable_asr: bool = True,
                     asr_backend: str = "auto", asr_model: str = transcribe_video.DEFAULT_MLX_MODEL,
                     prompt: str = transcribe_video.DEFAULT_PROMPT, force: bool = False) -> dict:
    """将单个视频蒸馏为紧凑的 AI 证据包（digest.md + digest.json）。"""
    t0 = time.perf_counter()
    item_dir = external_output(item_dir)
    meta_path = item_dir / "metadata.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
    title = meta.get("title") or video_path.stem
    author = meta.get("author") or meta.get("uploader") or ""
    source_url = meta.get("source_url") or str(video_path)
    vid = meta.get("id") or item_dir.name

    frames_dir = item_dir / "keyframes"
    frames: list[dict] = []
    ocr_by_frame: list[tuple[float, list[str]]] = []
    ocr_elapsed = 0.0
    frame_elapsed = 0.0
    asr_elapsed = 0.0
    asr_status = "skipped"
    transcript_segments: list[dict] = []
    errors: list[str] = []

    t_f = time.perf_counter()
    existing_frames = sorted(frames_dir.glob("frame-*.jpg")) if frames_dir.is_dir() else []
    if existing_frames and not force:
        for idx, fp in enumerate(existing_frames, 1):
            m = re.search(r"-(\d+)s\.jpg$", fp.name)
            ts = float(m.group(1)) if m else float(idx)
            frames.append({"index": idx, "timestamp": ts, "path": str(fp), "name": fp.name})
    else:
        if frames_dir.is_dir():
            shutil.rmtree(frames_dir)
        frames = media_review.extract_keyframes(
            video_path, frames_dir, scene_threshold=scene_threshold,
            min_interval=min_interval, max_frames=max_frames,
        )
    frame_elapsed = round(time.perf_counter() - t_f, 3)

    if enable_ocr and frames:
        t_o = time.perf_counter()
        ocr_cache = item_dir / "ocr.json"
        if ocr_cache.is_file() and not force:
            raw_ocr = json.loads(ocr_cache.read_text(encoding="utf-8"))
        else:
            try:
                raw_ocr = vision_ocr.ocr_images([Path(f["path"]) for f in frames])
                atomic_write_json(ocr_cache, raw_ocr)
            except Exception as exc:
                raw_ocr = {}
                errors.append(f"OCR 失败：{exc}")
        for f in frames:
            lines = raw_ocr.get(f["path"]) or []
            if lines:
                ocr_by_frame.append((float(f["timestamp"]), lines))
        ocr_elapsed = round(time.perf_counter() - t_o, 3)

    if enable_asr:
        t_a = time.perf_counter()
        try:
            asr_res = transcribe_video.transcribe(
                video_path, item_dir, backend=asr_backend, model=asr_model,
                prompt=prompt, basename="transcript", force=force,
            )
            asr_status = asr_res.get("status", "ok")
            t_json = Path(asr_res["json"])
            if t_json.is_file():
                transcript_segments = json.loads(t_json.read_text(encoding="utf-8")).get("segments") or []
        except Exception as exc:
            asr_status = "failed"
            errors.append(f"ASR 失败：{exc}")
        asr_elapsed = round(time.perf_counter() - t_a, 3)

    dedup_ocr = dedup_ocr_lines(ocr_by_frame)

    md_lines = [
        f"# {title}",
        "",
        f"- 作品 ID：`{vid}`",
        f"- 作者：{author or '未知'}",
        f"- 来源：{source_url}",
        f"- 关键帧数：{len(frames)} | OCR 有效帧：{len(dedup_ocr)} | 口播片段：{len(transcript_segments)}",
        "",
    ]
    if dedup_ocr:
        md_lines.append("## 画面关键文字 / 图表 OCR（按时间去重）")
        md_lines.append("")
        for ts, lines in dedup_ocr:
            md_lines.append(f"- **[{int(ts // 60):02d}:{int(ts % 60):02d}]** " + "；".join(lines))
        md_lines.append("")
    if transcript_segments:
        md_lines.append("## 语音口播转写")
        md_lines.append("")
        bucket_text: list[str] = []
        bucket_start: float | None = None
        for seg in transcript_segments:
            st = float(seg.get("start", 0.0))
            txt = str(seg.get("text", "")).strip()
            if not txt:
                continue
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

    digest_md = item_dir / "digest.md"
    atomic_write_text(digest_md, "\n".join(md_lines))
    summary = {
        "id": vid,
        "title": title,
        "author": author,
        "source_url": source_url,
        "video": str(video_path),
        "digest_md": str(digest_md),
        "frames": len(frames),
        "ocr_frames": len(dedup_ocr),
        "transcript_segments": len(transcript_segments),
        "asr_status": asr_status,
        "errors": errors,
        "metrics": {
            "frame_seconds": frame_elapsed,
            "ocr_seconds": ocr_elapsed,
            "asr_seconds": asr_elapsed,
            "total_seconds": round(time.perf_counter() - t0, 3),
        },
    }
    atomic_write_json(item_dir / "digest.json", summary)
    return summary


def discover_videos(target: Path) -> list[tuple[Path, Path]]:
    target = target.expanduser().resolve()
    if target.is_file():
        return [(target, target.parent)]
    if not target.is_dir():
        raise FileNotFoundError(f"目标路径不存在：{target}")
    direct = [p for p in target.glob("source.*") if p.suffix in VIDEO_EXTS]
    if direct:
        return [(direct[0], target)]
    pairs: list[tuple[Path, Path]] = []
    for child in sorted(target.iterdir()):
        if not child.is_dir():
            continue
        vids = [p for p in child.glob("source.*") if p.suffix in VIDEO_EXTS]
        if vids:
            pairs.append((vids[0], child))
    return pairs


def digest_batch(target: Path, out_dir: Path | None = None, *, workers: int = 2, **kwargs) -> dict:
    """批量蒸馏视频并聚合为单份高密度 bundle.md。"""
    t0 = time.perf_counter()
    pairs = discover_videos(target)
    if not pairs:
        raise ValueError(f"未在 {target} 下找到可分析的视频文件")
    bundle_root = external_output(out_dir or (target.parent if target.is_file() else target))

    if kwargs.get("enable_ocr", True) and vision_ocr.is_available():
        vision_ocr.ensure_binary()

    items: list[dict] = []
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futs = [pool.submit(digest_one_video, vp, idir, **kwargs) for vp, idir in pairs]
        for fut in as_completed(futs):
            items.append(fut.result())
    items.sort(key=lambda x: x["id"])

    bundle_lines = [
        "# 视频调研证据包（Bundle）",
        "",
        f"- 生成时间：{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}",
        f"- 样本数量：{len(items)}",
        "",
        "| 作品 ID | 标题 | 关键帧 | OCR帧 | 口播段 | 证据文件 |",
        "|---|---|---:|---:|---:|---|",
    ]
    for it in items:
        safe_title = it["title"].replace("|", " ").replace("\n", " ")[:60]
        bundle_lines.append(
            f"| `{it['id']}` | {safe_title} | {it['frames']} | {it['ocr_frames']} | {it['transcript_segments']} | `{Path(it['digest_md']).name}` |"
        )
    bundle_lines.append("")
    for it in items:
        bundle_lines.append(Path(it["digest_md"]).read_text(encoding="utf-8").strip())
        bundle_lines.append("")

    bundle_md = bundle_root / "bundle.md"
    atomic_write_text(bundle_md, "\n".join(bundle_lines))
    report = {
        "schema_version": 2,
        "status": "ok",
        "count": len(items),
        "bundle_md": str(bundle_md),
        "bundle_bytes": bundle_md.stat().st_size,
        "elapsed_seconds": round(time.perf_counter() - t0, 3),
        "items": items,
    }
    atomic_write_json(bundle_root / "bundle.json", report)
    return report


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
    parser.add_argument("-o", "--output", type=Path, help="bundle.md 输出目录（默认同级目录）")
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
    parser.add_argument("--force", action="store_true")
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
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
