import {mkdir, readFile, writeFile} from "node:fs/promises";
import {existsSync} from "node:fs";
import {spawn} from "node:child_process";
import {join, resolve} from "node:path";
import {resolveProjectContext} from "./project-args.mjs";
import {readAudioReview} from "./finish-audio.mjs";

const root = resolve(import.meta.dirname, "..");
const {projectDir, projectKey} = resolveProjectContext(process.argv, root);
const mode = process.argv.includes("--final") ? "final" : "draft";
const video = join(projectDir, "renders", `${mode}.mp4`);
const timelinePath = join(projectDir, "timeline.json");
if (!existsSync(video) || !existsSync(timelinePath)) throw new Error("缺少视频或时间线，请先准备并渲染项目。");

const timeline = JSON.parse(await readFile(timelinePath, "utf8"));
const probe = JSON.parse(await run("ffprobe", ["-v", "error", "-show_streams", "-show_format", "-of", "json", video], true));
const videoStream = probe.streams.find((stream) => stream.codec_type === "video");
const audioStream = probe.streams.find((stream) => stream.codec_type === "audio");
const actualDuration = Number(probe.format.duration);
const expectedDuration = timeline.totalFrames / timeline.fps;
const expectedScale = mode === "draft" ? 0.5 : 1;
const audioReportPath = join(projectDir, "renders", `${mode}-audio-review.json`);
const silentDraft = mode === "draft" && !timeline.scenes.some(s => s.audioPath) && !existsSync(join(projectDir, "audio-plan.json"));
const {report:audioReport,errors,warnings} = silentDraft ? {report:null, errors:[], warnings:["纯画面预览，未混音"]} : await readAudioReview(video,audioReportPath);
const [num,den] = (videoStream?.avg_frame_rate ?? "0/1").split("/").map(Number);
if (!Number.isFinite(num/den) || Math.abs(num/den - timeline.fps) > 0.01) errors.push("帧率与时间线不符");
if (audioStream && audioStream.codec_name !== "aac") errors.push("音频编码不是 AAC");

if (!videoStream) errors.push("缺少视频流");
if (!silentDraft && !audioStream) errors.push("缺少音频流");
if (videoStream && (videoStream.width !== timeline.width * expectedScale || videoStream.height !== timeline.height * expectedScale)) {
  errors.push(`分辨率异常：${videoStream.width}×${videoStream.height}`);
}
if (videoStream && videoStream.codec_name !== "h264") errors.push(`视频编码不是 H.264：${videoStream.codec_name}`);
if (Math.abs(actualDuration - expectedDuration) > 0.25) errors.push(`时长偏差过大：期望 ${expectedDuration.toFixed(2)} 秒，实际 ${actualDuration.toFixed(2)} 秒`);

for (const scene of timeline.scenes) {
  if (!scene.sourceIds.length) errors.push(`${scene.id} 没有来源`);
  for (const caption of scene.captions) {
    const length = [...caption.text.replace(/\s/g, "")].length;
    if (length > 24) warnings.push(`${scene.id} 字幕偏长（${length} 字）：${caption.text}`);
    if (caption.startFrame < 0 || caption.endFrame > scene.durationInFrames || caption.startFrame >= caption.endFrame) {
      errors.push(`${scene.id} 字幕时间越界：${caption.text}`);
    }
  }
}

const blackOutput = await run("ffmpeg", ["-hide_banner", "-i", video, "-vf", "blackdetect=d=0.8:pix_th=0.02", "-an", "-f", "null", "-"], true, true);
const blackSegments = [...blackOutput.matchAll(/black_start:([\d.]+).*?black_end:([\d.]+)/g)].map((match) => ({start: Number(match[1]), end: Number(match[2])}));
if (blackSegments.length) warnings.push(`检测到 ${blackSegments.length} 段黑帧候选`);

const volumeOutput = silentDraft ? "" : await run("ffmpeg", ["-hide_banner", "-i", video, "-af", "volumedetect", "-vn", "-f", "null", "-"], true, true);
const meanVolume = Number(volumeOutput.match(/mean_volume:\s*(-?[\d.]+) dB/)?.[1]);
const maxVolume = Number(volumeOutput.match(/max_volume:\s*(-?[\d.]+) dB/)?.[1]);
if (Number.isFinite(maxVolume) && maxVolume > -0.5) warnings.push(`音频峰值接近削波：${maxVolume} dB`);
if (Number.isFinite(meanVolume) && meanVolume < -26) warnings.push(`平均音量偏低：${meanVolume} dB`);

const snapshotDir = join(root, "tmp", "qa", projectKey, mode);
await mkdir(snapshotDir, {recursive: true});
const samples = timeline.scenes.flatMap(scene => (scene.shots ?? [{id:"",from:0,durationInFrames:scene.durationInFrames}])
  .map(shot => ({
    frame: scene.from + shot.from + Math.floor(shot.durationInFrames / 2),
    file: join(snapshotDir, scene.id + (shot.id ? "." + shot.id : "") + ".png"),
  })));
for (const sample of samples) {
  const second = (sample.frame / timeline.fps).toFixed(6);
  await run("ffmpeg", ["-hide_banner", "-loglevel", "error", "-y", "-ss", second, "-i", video,
    "-frames:v", "1", "-vf", "scale=270:-2", sample.file]);
}

const montage = join(snapshotDir, "montage.png");
const columns = Math.min(4, samples.length);
const height = 2 * Math.round(135 * timeline.height / timeline.width);
const montageLayout = samples.map((_, i) => (i%columns)*270 + "_" + Math.floor(i/columns)*height).join("|");
await run("ffmpeg", ["-hide_banner","-loglevel","error","-y",...samples.flatMap(s => ["-i",s.file]),
  ...(samples.length > 1 ? ["-filter_complex","xstack=inputs=" + samples.length + ":layout=" + montageLayout + ":fill=black"] : []),
  "-frames:v","1",montage]);

const report = {
  status: errors.length ? "failed" : warnings.length ? "passed-with-warnings" : "passed",
  checkedAt: new Date().toISOString(),
  mode,
  file: video,
  expected: {duration: expectedDuration, width: timeline.width * expectedScale, height: timeline.height * expectedScale, fps: timeline.fps},
  voice: timeline.voice,
  actual: {fps:num/den, duration: actualDuration, width: videoStream?.width, height: videoStream?.height, videoCodec: videoStream?.codec_name, audioCodec: audioStream?.codec_name, meanVolume, maxVolume,
    integratedLufs: audioReport?.encoded?.input_i, truePeakDbtp: audioReport?.encoded?.input_tp},
  listeningReview: "pending",
  blackSegments,
  errors,
  warnings,
  snapshots: samples.map(s => s.file),
  sampleFrames: samples.map(s => s.frame),
  montage: join(snapshotDir, "montage.png"),
};
await writeFile(join(projectDir, "renders", `${mode}-review-report.json`), `${JSON.stringify(report, null, 2)}\n`);

console.log(`质检状态：${report.status}`);
console.log(`视频：${videoStream?.width}×${videoStream?.height} / ${actualDuration.toFixed(2)} 秒 / ${videoStream?.codec_name} + ${audioStream?.codec_name}`);
if (!silentDraft) console.log(`音量：mean ${meanVolume} dB / max ${maxVolume} dB`);
for (const warning of warnings) console.log(`警告：${warning}`);
for (const error of errors) console.error(`错误：${error}`);
if (errors.length) process.exitCode = 1;

function run(command, args, capture = false, mergeStderr = false) {
  return new Promise((resolveRun, rejectRun) => {
    const child = spawn(command, args, {cwd: root, windowsHide: true});
    let stdout = "";
    let stderr = "";
    child.stdout.on("data", (chunk) => { stdout += chunk; if (!capture) process.stdout.write(chunk); });
    child.stderr.on("data", (chunk) => { stderr += chunk; if (!capture) process.stderr.write(chunk); });
    child.on("error", rejectRun);
    child.on("close", (code) => code === 0 ? resolveRun(mergeStderr ? `${stdout}\n${stderr}` : stdout) : rejectRun(new Error(`${command} 失败 (${code})\n${stderr}`)));
  });
}
