import {readFile} from "node:fs/promises";
import {projectFile} from "./stage.mjs";

const stamp = /^(\d{2,}):([0-5]\d):([0-5]\d)[,.](\d{3})$/;
function seconds(text) {
  const parts = stamp.exec(text);
  if (!parts) throw new Error("SRT 时间格式无效：" + text);
  const [,h,m,s,ms] = parts.map(Number);
  return h*3600 + m*60 + s + ms/1000;
}

// The input audio owns the whole interval, including breaths before and after the subtitles.
export function parseSrt(text, {fps, leadFrames, playbackRate, audioSeconds}) {
  let lastEnd = 0;
  return text.trim().split(/\r?\n\s*\r?\n/).map((block, index) => {
    const [number, range, ...lines] = block.split(/\r?\n/);
    const times = range?.trim().split(/\s+-->\s+/);
    if (!/^\d+$/.test(number.trim()) || times?.length !== 2 || !lines.join("").trim()) {
      throw new Error("SRT 第 " + (index + 1) + " 段无效");
    }
    const [start,end] = times.map(seconds);
    const toFrame = t => leadFrames + Math.round(t * fps / playbackRate);
    const startFrame = toFrame(start);
    const endFrame = toFrame(Math.min(end, audioSeconds));
    if (start < lastEnd || end > audioSeconds + 0.001 || endFrame <= startFrame) {
      throw new Error("SRT 字幕重叠、短于一帧或超出录音时长：" + number);
    }
    lastEnd = end;
    return {text: lines.join("\n").trim(), startFrame, endFrame};
  });
}

export async function readSrt(project, scene, options) {
  if (scene.semanticCues?.length || scene.timingFile) throw new Error("SRT 只提供字幕段边界，逐词对齐请改用 timingFile");
  const file = await projectFile(project, scene.srtFile);
  const captions = parseSrt(await readFile(file, "utf8"), options);
  if (scene.captionChunks && JSON.stringify(scene.captionChunks) !== JSON.stringify(captions.map(c => c.text))) {
    throw new Error("captionChunks 与 SRT 不一致，请只保留一份字幕");
  }
  return {method: "srt-segments", captions, events: []};
}
