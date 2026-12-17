// Seed TTS 3.0 HTTP JSONL. Keep the exact PCM clock for subtitle boundaries.
import {randomUUID} from "node:crypto";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {createTiming, loadTiming, sha256, spokenKey} from "../../../../tools/semantic_timing.mjs";

const rate = 24000;
export function requestFor(scene, voice) {
  const text = scene.speechText || scene.displayText;
  const speed = voice.rate ?? 1;
  const instructions = voice.instructions ?? [];
  if (voice.provider !== "volcengine" || typeof voice.voiceId !== "string" || !/^[a-zA-Z0-9_-]+$/.test(voice.voiceId)
    || (voice.audioExtension ?? "wav") !== "wav") throw new Error("需要 volcengine 的 3.0 voiceId 和 wav 输出");
  if (typeof text !== "string" || !text.trim() || text.length > 10000 || !Number.isFinite(speed)
    || speed < 0.5 || speed > 2 || !Array.isArray(instructions) || instructions.some(i => typeof i !== "string")) {
    throw new Error("检查合成文本、rate 或 instructions");
  }
  return {voiceId: voice.voiceId, body: {model_id: "doubao-seed-tts-3.0", text, enable_subtitle: true,
    enable_inline_tag: false, voice_settings: {speed, instructions}, output_format: {format: "pcm", sample_rate: rate}}};
}

function wav(pcm) {
  const header = Buffer.alloc(44);
  header.write("RIFF");
  header.writeUInt32LE(pcm.length + 36, 4);
  header.write("WAVEfmt ", 8);
  header.writeUInt32LE(16, 16);
  header.writeUInt16LE(1, 20);
  header.writeUInt16LE(1, 22);
  header.writeUInt32LE(rate, 24);
  header.writeUInt32LE(rate*2, 28);
  header.writeUInt16LE(2, 32);
  header.writeUInt16LE(16, 34);
  header.write("data", 36);
  header.writeUInt32LE(pcm.length, 40);
  return Buffer.concat([header, pcm]);
}

export async function synthesize(request, key, send = fetch) {
  if (!key) throw new Error("缺少 VOLCENGINE_TTS_API_KEY");
  const id = randomUUID();
  const url = "https://voice.cn-beijing.volces.com/api/v3/text-to-speech/" + encodeURIComponent(request.voiceId) + "/streaming";
  const response = await send(url, {method: "POST", redirect: "error", signal: AbortSignal.timeout(120000),
    headers: {"Content-Type": "application/json", "X-Api-Key": key, "X-Request-Id": id}, body: JSON.stringify(request.body)});
  if (!response.ok) throw new Error("火山 TTS HTTP " + response.status + "，请求 " + id);
  const chunks = [], words = [];
  let done = false;
  for (const line of (await response.text()).split(/\r?\n/)) {
    if (!line.trim()) continue;
    const e = JSON.parse(line);
    if (done || e.event === "error") throw new Error("火山 TTS 异常，检查控制台请求 " + id);
    if (e.event === "audio") {
      const chunk = Buffer.from(e.audio, "base64");
      if (!chunk.length || chunk.toString("base64") !== e.audio) throw new Error("音频分片损坏");
      chunks.push(chunk);
    } else if (e.event === "alignment") {
      for (const w of e.words) {
        if (typeof w.word !== "string") throw new Error("时间戳缺少原词");
        if (spokenKey(w.word)) words.push({text: w.word, start: w.startTime, end: w.endTime});
      }
    } else if (e.event === "final") {
      if (e.is_final !== true || e.reason !== "TTS_STREAM_FINAL_REASON_CLOSED") throw new Error("合成未正常结束");
      done = true;
    } else if (e.event !== "ready") throw new Error("未知语音事件");
  }
  const pcm = Buffer.concat(chunks);
  if (!done || !pcm.length || pcm.length % 2) throw new Error("合成流不完整");
  const audio = wav(pcm);
  const timing = createTiming({audio, speechText: request.body.text, transcript: words,
    provider: request.body.model_id, durationSeconds: pcm.length / (rate*2)});
  timing.requestSha256 = sha256(JSON.stringify(request));
  return {audio, timing};
}

export async function loadVolcTiming(project, scene, voice, audioFile) {
  const request = requestFor(scene, voice);
  const timing = await loadTiming(join(project, "audio-volc", scene.id + ".timing.json"), audioFile, request.body.text);
  if (timing.requestSha256 !== sha256(JSON.stringify(request))) throw new Error(scene.id + " 的火山合成参数已变化");
  return timing;
}
