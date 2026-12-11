#!/usr/bin/env python3
"""macOS 原生 Vision OCR 工具（零模型下载、首次编译缓存二进制）。"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

CACHE_DIR = Path.home() / ".cache" / "content-studio"

SWIFT_SOURCE = r'''
import Foundation
import Vision
import ImageIO

struct LineItem: Codable {
    let text: String
    let y: Double
    let x: Double
    let confidence: Double
}

func runRequest(cgImage: CGImage, level: VNRequestTextRecognitionLevel) throws -> [VNRecognizedTextObservation] {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = level
    request.recognitionLanguages = ["zh-Hans", "en-US"]
    request.usesLanguageCorrection = true
    request.usesCPUOnly = true
    let handler = VNImageRequestHandler(cgImage: cgImage, options: [:])
    try handler.perform([request])
    return request.results ?? []
}

func recognize(imagePath: String) -> ([LineItem], String?) {
    let url = URL(fileURLWithPath: imagePath)
    guard let src = CGImageSourceCreateWithURL(url as CFURL, nil),
          let cgImage = CGImageSourceCreateImageAtIndex(src, 0, nil) else {
        return ([], "load_failed")
    }
    var observations: [VNRecognizedTextObservation] = []
    do {
        observations = try runRequest(cgImage: cgImage, level: .accurate)
    } catch {
        do {
            observations = try runRequest(cgImage: cgImage, level: .fast)
        } catch {
            return ([], "vision_error:\(error)")
        }
    }
    var items: [LineItem] = []
    for obs in observations {
        guard let candidate = obs.topCandidates(1).first else { continue }
        let box = obs.boundingBox
        let topY = 1.0 - Double(box.midY)
        let leftX = Double(box.minX)
        items.append(LineItem(text: candidate.string, y: topY, x: leftX, confidence: Double(candidate.confidence)))
    }
    items.sort { a, b in
        let rowA = Int((a.y / 0.018).rounded())
        let rowB = Int((b.y / 0.018).rounded())
        if rowA != rowB {
            return rowA < rowB
        }
        return a.x < b.x
    }
    return (items, nil)
}

let args = Array(CommandLine.arguments.dropFirst())
var output: [String: [LineItem]] = [:]
var errors: [String] = []
for path in args {
    let (items, err) = recognize(imagePath: path)
    output[path] = items
    if let err = err {
        errors.append("\(path): \(err)")
    }
}
if !errors.isEmpty {
    fputs(errors.joined(separator: "\n") + "\n", stderr)
}
let encoder = JSONEncoder()
encoder.outputFormatting = [.withoutEscapingSlashes]
if let data = try? encoder.encode(output), let text = String(data: data, encoding: .utf8) {
    print(text)
}
if !errors.isEmpty && output.values.allSatisfy({ $0.isEmpty }) {
    exit(2)
}
'''


def is_available() -> bool:
    return platform.system() == "Darwin" and shutil.which("swiftc") is not None


def ensure_binary() -> Path:
    if not is_available():
        raise RuntimeError("当前环境不支持 macOS Vision OCR（需要 macOS 与 swiftc）")
    digest = hashlib.sha256(SWIFT_SOURCE.encode("utf-8")).hexdigest()[:12]
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    binary = CACHE_DIR / f"vision-ocr-{digest}"
    if binary.is_file():
        return binary
    with tempfile.TemporaryDirectory(prefix="content-studio-ocr-") as tmp:
        src = Path(tmp) / "vision_ocr.swift"
        tmp_bin = Path(tmp) / "vision-ocr"
        src.write_text(SWIFT_SOURCE, encoding="utf-8")
        result = subprocess.run(
            ["swiftc", "-O", "-framework", "Vision", "-framework", "ImageIO", str(src), "-o", str(tmp_bin)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if result.returncode != 0:
            raise RuntimeError(f"编译 Vision OCR 失败：{result.stderr.strip()[-1000:]}")
        target_tmp = CACHE_DIR / f".vision-ocr-{digest}-{os.getpid()}.tmp"
        shutil.copy2(tmp_bin, target_tmp)
        target_tmp.chmod(0o755)
        target_tmp.replace(binary)
    return binary


def ocr_images(paths: list[Path], *, min_confidence: float = 0.3) -> dict[str, list[str]]:
    """批量识别图片文字，返回 {str(path): [按阅读顺序排列的文本行]}。"""
    resolved = [str(Path(p).expanduser().resolve()) for p in paths if Path(p).is_file()]
    if not resolved:
        return {}
    binary = ensure_binary()
    result = subprocess.run(
        [str(binary), *resolved],
        capture_output=True,
        text=True,
        timeout=max(30, len(resolved) * 10),
    )
    if result.returncode != 0:
        raise RuntimeError(f"Vision OCR 执行失败：{result.stderr.strip()[-1000:]}")
    raw = json.loads(result.stdout or "{}")
    cleaned: dict[str, list[str]] = {}
    for path, items in raw.items():
        lines: list[str] = []
        current_line: list[str] = []
        last_y: float | None = None
        for item in items:
            if float(item.get("confidence", 0)) < min_confidence:
                continue
            text = str(item.get("text", "")).strip()
            if not text:
                continue
            y = float(item.get("y", 0))
            if last_y is not None and abs(y - last_y) > 0.018:
                if current_line:
                    lines.append(" | ".join(current_line))
                current_line = [text]
            else:
                current_line.append(text)
            last_y = y
        if current_line:
            lines.append(" | ".join(current_line))
        cleaned[path] = lines
    return cleaned


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", nargs="+", type=Path, help="要识别的图片路径")
    parser.add_argument("--min-confidence", type=float, default=0.3)
    args = parser.parse_args(argv)
    result = ocr_images(args.images, min_confidence=args.min_confidence)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
