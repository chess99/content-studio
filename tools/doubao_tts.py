"""豆包 Seed-TTS 3.0 单段付费配音。默认仅估算；不重试、不跟随重定向。

https://docs.volcengine.com/docs/doubao-voice/seed-tts-3-0-http-streaming?lang=zh
https://docs.volcengine.com/docs/doubao-voice/seed-tts-3-0-intro?lang=zh
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import http.client
import json
import math
import os
import sys
import tempfile
import uuid
from contextlib import closing
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
HOST = "voice.cn-beijing.volces.com"
MODEL = "doubao-seed-tts-3.0"
MAX_LINE = 4 * 1024 * 1024


class TTSError(Exception):
    """仅放可公开的错误说明，避免回显服务端原文、稿件和请求头。"""


def billable_chars(text: str) -> int:
    # 汉字（含日文汉字）按 2，其余含标点、空格和换行按 1。扩展区保守计入。
    return len(text) + sum(
        c == "〇" or "\u3400" <= c <= "\u4dbf" or "\u4e00" <= c <= "\u9fff"
        or "\uf900" <= c <= "\ufaff" or "\U00020000" <= c <= "\U0002fa1f"
        or "\U00030000" <= c <= "\U00033fff" for c in text
    )


def check_output(path: Path) -> Path:
    if not path.is_absolute() or path.name in ("", "..") or not path.parent.is_dir():
        raise TTSError("--output-dir 需为绝对路径，父目录须已存在。")
    dest = path.parent.resolve(strict=True) / path.name
    if ROOT == dest or ROOT in dest.parents or os.path.lexists(dest):
        raise TTSError("输出必须是仓库外尚不存在的新目录。")
    return dest


def alignment_segment(event: dict) -> dict:
    if not isinstance(event.get("text"), str) or not isinstance(event.get("words"), list):
        raise TTSError("alignment 格式不正确。")
    words = []
    for item in event["words"]:
        if not isinstance(item, dict) or not isinstance(item.get("word"), str):
            raise TTSError("alignment 缺少字词。")
        start, end = item.get("startTime"), item.get("endTime")
        if not all(type(t) in (int, float) and math.isfinite(t) for t in (start, end)) or not 0 <= start <= end:
            raise TTSError("alignment 时间戳无效。")
        words.append({"word": item["word"], "startTime": start, "endTime": end})
    return {"text": event["text"], "words": words}


def receive(response, audio) -> dict:
    if response.status != 200:
        raise TTSError(f"豆包 TTS HTTP {response.status}。")
    if response.headers.get("Content-Type", "").split(";")[0].strip().lower() != "text/plain":
        raise TTSError("未收到 text/plain JSONL 事件流。")
    ready = closed = False
    digest = hashlib.sha256()
    alignment = []
    alignment_bytes = 0
    prefix = b""
    # HTTPResponse.readline 跨传输块拼行；每个 audio 事件单独解码，立即写入暂存区。
    while line := response.readline(MAX_LINE + 1):
        if len(line) > MAX_LINE:
            raise TTSError("单行事件过长。")
        if not line.strip():
            continue
        event = json.loads(line.decode("utf-8"))
        if not isinstance(event, dict) or closed:
            raise TTSError("无效事件或 final 后仍有数据。")
        kind = event.get("event")
        if kind == "error":
            raise TTSError("豆包 TTS 返回 error 事件。")
        if not ready:
            if kind != "ready":
                raise TTSError("缺少 ready 事件。")
            ready = True
        elif kind == "audio" and isinstance(event.get("audio"), str):
            chunk = base64.b64decode(event["audio"], validate=True)
            prefix += chunk[:3 - len(prefix)]
            audio.write(chunk)
            digest.update(chunk)
        elif kind == "alignment":
            alignment_bytes += len(line)
            if alignment_bytes > 2 * MAX_LINE:
                raise TTSError("对齐数据超出限制。")
            alignment.append(alignment_segment(event))
        elif kind == "final" and event.get("is_final") is True and event.get("reason") == "TTS_STREAM_FINAL_REASON_CLOSED":
            closed = True
        else:
            raise TTSError("无法识别的事件或异常结束信号。")
    if not closed or response.length or not audio.tell():
        raise TTSError("事件流截断、未正常结束或音频为空。")
    # 仅排除明显不符的载荷。是否可解码、时长和口播质量须在音频验收时另查。
    if audio.tell() < 10 or not (prefix == b"ID3" or (prefix[0] == 0xff and prefix[1] & 0xe6 == 0xe2)):
        raise TTSError("音频不符合 MP3 文件头。")
    return {"audioSha256": digest.hexdigest(), "alignment": alignment}


def execute(dest: Path, payload: dict, plan: dict) -> dict:
    key = os.environ.get("DOUBAO_TTS_API_KEY", "").strip()
    if not key or not key.isascii() or not key.isprintable() or " " in key:
        raise TTSError("需要有效的环境变量 DOUBAO_TTS_API_KEY。")
    request_id = str(uuid.uuid4())
    headers = {"X-Api-Key": key, "X-Request-Id": request_id, "Content-Type": "application/json"}
    path = "/api/v3/text-to-speech/" + quote(plan["voiceId"], safe="") + "/streaming"
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    # 同一目标并发启动时只允许一次请求。异常中断残留的锁须先核账再手动清理。
    lock = dest.with_name(f".{dest.name}.doubao.lock")
    with lock.open("x") as handle:
        handle.write(request_id)
    try:
        check_output(dest)
        with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".doubao-") as tmp:
            stage = Path(tmp)
            with (stage / "speech.mp3").open("xb") as audio, closing(http.client.HTTPSConnection(HOST, timeout=180)) as conn:
                print(f"requestId={request_id}；失败也可能计费，请核账后再试。", file=sys.stderr)
                conn.request("POST", path, body=body, headers=headers)
                with conn.getresponse() as response:
                    result = receive(response, audio)
            metadata = {**plan, "kind": "tts-alignment", "unit": "seconds", "audio": "speech.mp3",
                        "requestId": request_id, **result}
            encoded = json.dumps(metadata, ensure_ascii=False, allow_nan=False, indent=2)
            if key in encoded:
                raise TTSError("返回内容异常，已拒绝保存。")
            (stage / "alignment.json").write_text(encoded + "\n", encoding="utf-8")
            stage.rename(check_output(dest))
            return {"requestId": request_id, "audioSha256": result["audioSha256"],
                    "alignmentSegments": len(result["alignment"])}
    finally:
        lock.unlink()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--text-file", required=True, type=Path, help="UTF-8 纯文本，保留换行和空白")
    parser.add_argument("--voice-id", required=True, help="已开通的 3.0 音色 ID")
    parser.add_argument("--output-dir", required=True, type=Path, help="仓库外新目录的绝对路径")
    parser.add_argument("--instructions", help="表达指令，如：自然克制")
    parser.add_argument("--language-code", default="zh")
    parser.add_argument("--execute", action="store_true", help="将稿件和表达指令发送到火山引擎，可能计费")
    parser.add_argument("--max-billable-chars", type=int, help="本次允许的估算计费字符上限，执行时必填")
    args = parser.parse_args(argv)
    try:
        dest = check_output(args.output_dir)
        with args.text_file.open(encoding="utf-8-sig", newline="") as source:
            text = source.read(10001)
        if not text.strip() or len(text) > 10000:
            raise TTSError("需提供非空且不超过 10000 字符的稿件。")
        if not args.voice_id.strip() or args.voice_id in (".", "..") or not args.language_code.strip():
            raise TTSError("需要有效音色和语种。")
        count = billable_chars(text)
        limit = args.max_billable_chars
        if args.execute and limit is None:
            raise TTSError("--execute 需要 --max-billable-chars。")
        if limit is not None and count > limit:
            raise TTSError(f"预计 {count} 计费字符，超出本次上限。")
        payload = {"text": text, "model_id": MODEL, "language_code": args.language_code,
                   "output_format": {"format": "mp3", "sample_rate": 24000, "bit_rate": 160000},
                   "enable_subtitle": True}
        if args.instructions:
            payload["voice_settings"] = {"instructions": [args.instructions]}
        plan = {"model": MODEL, "voiceId": args.voice_id, "languageCode": args.language_code,
                "estimatedBillableChars": count, "maxBillableChars": limit,
                "inputSha256": hashlib.sha256(text.encode()).hexdigest()}
        result = execute(dest, payload, plan) if args.execute else {}
        print(json.dumps({**plan, "dryRun": not args.execute, **result}, ensure_ascii=False))
        return 0
    except TTSError as exc:
        print(str(exc), file=sys.stderr)
    except (OSError, http.client.HTTPException, ValueError, OverflowError, RecursionError):
        print("文件、输出锁、网络或 JSONL 编码异常；未自动重试。", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
