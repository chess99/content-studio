#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["yt-dlp>=2026.8.19"]
# ///
"""使用 yt-dlp 下载 B 站普通投稿，按 BV / 分 P 归档到指定外部目录。"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[3]
VIDEO_ID = r"(?:BV[0-9A-Za-z]{10}|av[0-9]+)"


def normalize_url(value: str) -> str:
    value = value.strip()
    if re.fullmatch(VIDEO_ID, value):
        value = f"https://www.bilibili.com/video/{value}"
    parsed = urlparse(value)
    if parsed.scheme not in ("http", "https") or parsed.username or parsed.password:
        raise ValueError("请提供 BV / av 号、普通投稿链接或 b23.tv 分享短链")
    if parsed.hostname == "b23.tv":
        with urlopen(Request(value, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as response:
            value = response.url
        parsed = urlparse(value)
    if parsed.hostname not in ("www.bilibili.com", "bilibili.com", "m.bilibili.com"):
        raise ValueError("仅接受 bilibili.com 普通投稿和 b23.tv 短链")
    match = re.fullmatch(rf"/video/({VIDEO_ID})/?", parsed.path)
    if not match:
        raise ValueError("当前仅支持 /video/BV… 与 /video/av… 普通投稿，不枚举合集或主页")
    page = parse_qs(parsed.query).get("p", ["1"])[-1]
    if not page.isdigit() or int(page) < 1:
        raise ValueError("分 P 参数必须是正整数")
    return f"https://www.bilibili.com/video/{match[1]}/?p={int(page)}"


def external_output(path: Path) -> Path:
    path = path.expanduser().resolve()
    if path == ROOT or ROOT in path.parents:
        raise ValueError("输出目录必须位于工具仓库之外")
    return path


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def save_json(path: Path, data: dict) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def checked_file(directory: Path, name: str) -> Path:
    path = (directory / name).resolve()
    if path.parent != directory.resolve() or not path.is_file():
        raise ValueError(f"归档文件缺失或路径无效：{name}")
    return path


def verify_archive(directory: Path) -> dict | None:
    metadata = directory / "metadata.json"
    if not metadata.exists():
        return None
    data = json.loads(metadata.read_text(encoding="utf-8"))
    if not data.get("complete"):
        return None
    files = data.get("files")
    if not files or not any(f.get("role") == "video" for f in files):
        raise ValueError("完整归档缺少视频记录")
    for record in files:
        path = checked_file(directory, record["name"])
        if path.stat().st_size != record["bytes"] or digest(path) != record["sha256"]:
            raise ValueError(f"归档校验失败：{path.name}；需要重下时使用 --force")
    return data


def probe_video(path: Path, expected_duration: float | None) -> dict:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "format=duration:stream=codec_type,codec_name,width,height", "-of", "json", str(path)],
        check=True, capture_output=True, text=True,
    )
    data = json.loads(result.stdout)
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not video or not any(s.get("codec_type") == "audio" for s in streams):
        raise ValueError("下载结果必须同时包含视频流和音频流")
    duration = float(data.get("format", {}).get("duration", 0))
    if duration <= 0:
        raise ValueError("下载结果的时长无效")
    if expected_duration and abs(duration - expected_duration) > max(3, expected_duration * .02):
        raise ValueError("下载结果时长与源信息不符，可能只获取了试看片段")
    return {"method": "ffprobe", "duration": duration, "streams": streams}


class Logger:
    def debug(self, message: str) -> None:
        if not message.startswith("[debug]"):
            print(message, file=sys.stderr)

    def warning(self, message: str) -> None:
        print(message, file=sys.stderr)

    error = warning


def ydl_options(args: argparse.Namespace) -> dict:
    # Python API 不加载用户的 CLI 配置，避免意外执行 exec 或向仓库写凭证。
    options = {"noplaylist": True, "logger": Logger(), "noprogress": True,
               "socket_timeout": 30, "retries": 3, "fragment_retries": 3,
               "format": "bv[vcodec^=avc1]+ba/bv+ba/b", "merge_output_format": "mp4",
               "writesubtitles": args.subtitles, "subtitleslangs": ["all", "-danmaku"],
               "subtitlesformat": "srt/best"}
    if args.cookies:
        # yt-dlp 会回写 cookiefile；用内存 CookieJar 载入，保持原文件只读。
        from yt_dlp.cookies import YoutubeDLCookieJar
        jar = YoutubeDLCookieJar(str(args.cookies.expanduser().resolve()))
        jar.load(ignore_discard=True, ignore_expires=True)
        options["_cookie_jar"] = jar
    return options


def metadata_for(info: dict, url: str, page: int, version: str) -> dict:
    return {"schema_version": 1, "complete": False, "source_url": url,
            "id": info["id"].split("_p")[0], "page": page,
            "title": info.get("title"), "description": info.get("description"),
            "uploader": info.get("uploader"), "uploader_id": info.get("uploader_id"),
            "duration": info.get("duration"), "timestamp": info.get("timestamp"),
            "format_id": info.get("format_id"), "width": info.get("width"),
            "height": info.get("height"), "yt_dlp_version": version,
            "recorded_at": datetime.now(timezone.utc).isoformat()}


def archive_part(url: str, args: argparse.Namespace, options: dict) -> dict:
    from yt_dlp import YoutubeDL
    from yt_dlp.version import __version__
    page = int(parse_qs(urlparse(url).query)["p"][-1])
    known_id = urlparse(url).path.strip("/").split("/")[-1]
    if known_id.startswith("BV") and not args.force:
        existing = args.output / known_id / f"p{page:03d}"
        if verify_archive(existing):
            return {"status": "skipped", "directory": str(existing)}
    # 元数据先验证投稿身份；不把临时 CDN URL、请求头或 Cookie 写入归档。
    with YoutubeDL(options) as ydl:
        if "_cookie_jar" in options:
            ydl.cookiejar = options["_cookie_jar"]
        info = ydl.extract_info(url, download=False)
    if info.get("_type", "video") != "video" or not re.fullmatch(r"BV[0-9A-Za-z]{10}(?:_p[0-9]+)?", info.get("id", "")):
        raise ValueError("该链接不是可独立归档的普通投稿分 P")
    directory = args.output / info["id"].split("_p")[0] / f"p{page:03d}"
    if not args.force and verify_archive(directory):
        return {"status": "skipped", "directory": str(directory)}
    directory.mkdir(parents=True, exist_ok=True)
    metadata = metadata_for(info, url, page, __version__)
    if args.metadata_only:
        metadata["available_formats"] = [{k: f.get(k) for k in
            ("format_id", "width", "height", "vcodec", "acodec", "filesize", "format_note")}
            for f in info.get("formats", [])]
        metadata["subtitle_languages"] = list(info.get("subtitles", {}))
        save_json(directory / "metadata-preview.json", metadata)
        return {"status": "metadata", "directory": str(directory), "title": info.get("title")}
    if args.force:
        # 只替换本工具在该分 P 下生成的 source 文件，不删除用户的其他材料。
        for path in directory.glob("source.*"):
            if path.is_file() and path.suffix in (
                ".mp4", ".mkv", ".webm", ".flv", ".m4a", ".srt", ".vtt", ".ass", ".lrc", ".json", ".part", ".ytdl",
            ):
                path.unlink()
    save_json(directory / "metadata.json", metadata)
    download_options = {**options, "outtmpl": str(directory / "source.%(ext)s")}
    with YoutubeDL(download_options) as ydl:
        if "_cookie_jar" in options:
            ydl.cookiejar = options["_cookie_jar"]
        downloaded = ydl.extract_info(url, download=True)
    candidates = [p for p in directory.glob("source.*") if p.suffix in (".mp4", ".mkv", ".webm", ".flv")
                  and not re.search(r"\.f\d+\.", p.name)]
    if len(candidates) != 1:
        raise ValueError("未得到唯一的合并视频；保留已下载文件供重试")
    video = candidates[0]
    check = probe_video(video, info.get("duration"))
    metadata.update({k: downloaded.get(k) for k in ("format_id", "width", "height")})
    metadata["validation"] = check
    metadata["files"] = []
    for path in sorted(directory.glob("source.*")):
        if path != video and path.suffix not in (".srt", ".vtt", ".ass", ".lrc", ".json"):
            continue
        role = "video" if path == video else "subtitle"
        metadata["files"].append({"name": path.name, "role": role,
            "bytes": path.stat().st_size, "sha256": digest(path)})
    metadata["complete"] = True
    save_json(directory / "metadata.json", metadata)
    return {"status": "downloaded", "directory": str(directory), "video": str(video),
            "height": check["streams"][0].get("height"), "duration": check["duration"]}


def part_urls(url: str, all_parts: bool, options: dict) -> list[str]:
    if not all_parts:
        return [url]
    from yt_dlp import YoutubeDL
    with YoutubeDL({**options, "noplaylist": False, "extract_flat": True}) as ydl:
        if "_cookie_jar" in options:
            ydl.cookiejar = options["_cookie_jar"]
        info = ydl.extract_info(url.split("?")[0], download=False)
    if info.get("_type") != "playlist":
        return [normalize_url(info.get("webpage_url") or url)]
    urls = [normalize_url(entry["url"]) for entry in info["entries"]]
    if not urls:
        raise ValueError("未获取到分 P 列表")
    return urls


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("urls", nargs="+", help="普通投稿链接、BV / av 号或 b23.tv 短链")
    parser.add_argument("-o", "--output", type=Path, required=True, help="工具仓库之外的素材目录")
    parser.add_argument("--all-parts", action="store_true", help="下载该投稿全部分 P；默认只下载链接指定的 P 或 P1")
    parser.add_argument("--metadata-only", action="store_true", help="只保存精简元数据与可用格式")
    parser.add_argument("--subtitles", action="store_true", help="保存当前账号可获取的字幕，排除弹幕")
    parser.add_argument("--cookies", type=Path, help="可选，只读 Netscape Cookie 文件；默认匿名")
    parser.add_argument("--force", action="store_true", help="替换该分 P 的归档文件")
    args = parser.parse_args(argv)
    try:
        args.output = external_output(args.output)
        if not args.metadata_only:
            for tool in ("ffmpeg", "ffprobe"):
                if not shutil.which(tool):
                    raise ValueError(f"缺少 {tool}，请先安装 FFmpeg")
        options = ydl_options(args)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    failed = False
    for value in args.urls:
        try:
            urls = part_urls(normalize_url(value), args.all_parts, options)
        except Exception as error:
            print(json.dumps({"status": "failed", "input": value, "error": str(error)}, ensure_ascii=False))
            failed = True
            continue
        for url in urls:
            try:
                result = archive_part(url, args, options)
            except Exception as error:
                result = {"status": "failed", "source_url": url, "error": str(error)}
                failed = True
            print(json.dumps(result, ensure_ascii=False), flush=True)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
