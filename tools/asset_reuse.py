"""配音复用记录：校验请求、口播与产物，避免文件名相同导致误用旧素材。"""
from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def request_digest(request: dict) -> str:
    return digest(json.dumps(request, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode("utf-8"))


def receipt_path(destination: Path) -> Path:
    return destination.with_name(destination.name + ".reuse.json")


def can_reuse(destination: Path, request: dict) -> bool:
    """存在但无有效记录的产物停止执行；重做由调用方显式选择。"""
    if not destination.exists():
        return False
    try:
        receipt = json.loads(receipt_path(destination).read_text(encoding="utf-8"))
        valid = (receipt["schemaVersion"] == 1
                 and receipt["requestSha256"] == request_digest(request)
                 and receipt["audioSha256"] == digest(destination.read_bytes())
                 and destination.stat().st_size > 1024)
    except (OSError, ValueError, KeyError, TypeError):
        valid = False
    if not valid:
        raise ValueError(f"{destination.name} 的请求或文件已变化，或缺少复用记录；核对后用 --force 重做。")
    return True


def record_output(destination: Path, request: dict, speech_text: str) -> None:
    payload = {"schemaVersion": 1, "requestSha256": request_digest(request),
               "inputSha256": digest(speech_text.encode("utf-8")),
               "audioSha256": digest(destination.read_bytes())}
    path = receipt_path(destination)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=".reuse-", delete=False) as temporary:
        temporary_path = Path(temporary.name)
        json.dump(payload, temporary, ensure_ascii=False, indent=2)
        temporary.write("\n")
    try:
        temporary_path.replace(path)
    finally:
        temporary_path.unlink(missing_ok=True)
