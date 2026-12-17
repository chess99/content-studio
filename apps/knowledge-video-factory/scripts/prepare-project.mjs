import {copyFile, mkdir, readFile, rm, writeFile} from "node:fs/promises";
import {existsSync} from "node:fs";
import {spawn} from "node:child_process";
import {resolve, join, relative, extname} from "node:path";
import {resolveProjectContext} from "./project-args.mjs";
import {loadTiming, resolveSpeechTiming, sha256} from "../../../tools/semantic_timing.mjs";

import {planShots, stageMedia, editCues, validId, projectFile} from "./stage.mjs";
import {readSrt} from "./recording.mjs";
import {loadVolcTiming} from "../src/providers/volcengine.mjs";

const root = resolve(import.meta.dirname, "..");
const {projectDir, projectKey} = resolveProjectContext(process.argv, root);
const publicDir = join(root, "public", "generated", projectKey);
const tmpDir = join(root, "tmp");
const configFlagIndex = process.argv.indexOf("--config");
const configFile = configFlagIndex >= 0 ? process.argv[configFlagIndex + 1] : "config.json";
if (!configFile) throw new Error("--config 后缺少文件名");
const script = JSON.parse(await readFile(join(projectDir, "script.json"), "utf8"));
const storyboard = JSON.parse(await readFile(join(projectDir, "storyboard.json"), "utf8"));
const sources = JSON.parse(await readFile(join(projectDir, "input", "sources.json"), "utf8"));
const config = JSON.parse(await readFile(await projectFile(projectDir, configFile), "utf8"));
const audioSubdirectory = config.voice.audioSubdirectory ?? "audio";
if (!validId(audioSubdirectory)) throw new Error("无效配音目录");
const audioDir = join(publicDir, audioSubdirectory);
const dataRows = parseCsv(await readFile(join(projectDir, "input", "data.csv"), "utf8"));

const propsPath = join(tmpDir, projectKey + "-render-props.json");
// A failed refresh must not leave a renderable stale timeline pointing at partly replaced media.
await rm(propsPath, {force:true});
validateProject({script, storyboard, sources, dataRows});
await mkdir(audioDir, {recursive: true});
await mkdir(tmpDir, {recursive: true});

const fps = config.video.fps;
if (!Number.isInteger(fps) || fps <= 0) throw new Error("fps 须为正整数");
await mkdir(join(projectDir, "publish"), {recursive: true});
const leadFrames = Math.round((config.voice.leadSeconds ?? 0.25) * fps);
const tailFrames = Math.round((config.voice.tailSeconds ?? 0.5) * fps);
const audioPlaybackRate = Number(config.voice.playbackRate ?? 1);
if (!Number.isFinite(audioPlaybackRate) || audioPlaybackRate < 0.5 || audioPlaybackRate > 2) {
  throw new Error(`voice.playbackRate 超出合理范围：${config.voice.playbackRate}`);
}
if (![leadFrames, tailFrames].every(n => Number.isInteger(n) && n >= 0)) throw new Error("配音前后留白无效");
let cursor = 0;
const preparedScenes = [];

for (const scriptScene of script.scenes) {
  const boardScene = storyboard.scenes.find((scene) => scene.id === scriptScene.id);
  const track = await prepareTrack(scriptScene);
  const {durationInFrames, semanticEvents} = track;
  const visual = {...boardScene.visual};
  const cueFrame = (id, fallback) => {
    if (id === undefined) return fallback;
    const event = semanticEvents.find(event => event.id === id);
    if (!event) throw new Error(`${scriptScene.id} 画面引用了不存在的关键点 ${id}`);
    return event.frame;
  };
  const visualStartFrame = cueFrame(visual.atCue, 0);
  const visualEndFrame = cueFrame(visual.untilCue, durationInFrames);
  if (visualEndFrame <= visualStartFrame) throw new Error(`${scriptScene.id} 的画面关键点区间无效。`);
  if (visual.dataSeries) {
    const rows = dataRows.filter(row => row.series === visual.dataSeries);
    if (!rows.length || rows.some(row => !scriptScene.sourceIds.includes(row.sourceId)
      || !row.year?.trim() || !row.value?.trim() || !Number.isFinite(+row.year) || !Number.isFinite(+row.value))) {
      throw new Error(scriptScene.id + " 数据序列缺失、数值无效或来源未列入本场");
    }
    visual.points = rows.map(row => ({year: Number(row.year), value: Number(row.value)}));
  }

  let shots;
  if (visual.template === "stage") {
    if (visual.points && !visual.dataSeries) throw new Error("stage 图表须从 dataSeries 读取");
    shots = planShots(visual, durationInFrames, semanticEvents, scriptScene.sourceIds,
      track.captionTiming === "weighted-duration" ? [] : track.captions);
    await stageMedia(shots, {projectDir, publicDir, projectKey, fps});
    delete visual.shots;
  }
  preparedScenes.push({
    id: scriptScene.id,
    from: cursor,
    ...track,
    shots,
    displayText: scriptScene.displayText,
    sourceIds: scriptScene.sourceIds,
    template: visual.template,
    visual,
    visualStartFrame,
    visualDurationInFrames: visualEndFrame - visualStartFrame,
  });
  cursor += durationInFrames;
}

const timeline = {
  project: projectKey,
  configFile,
  title: config.title,
  seriesLabel: config.seriesLabel,
  fps,
  width: config.video.width,
  height: config.video.height,
  totalFrames: cursor,
  voice: config.voice,
  brand: config.brand,
  cover: config.cover,
  scenes: preparedScenes,
};

const cuts = editCues(timeline);
await writeFile(join(projectDir, "edit-cues.json"), JSON.stringify(cuts, null, 2) + "\n");
await writeFile(join(projectDir, "timeline.json"), `${JSON.stringify(timeline, null, 2)}\n`);
await writeFile(join(projectDir, "speech-cues.json"), `${JSON.stringify({schemaVersion: 1, fps,
  events: preparedScenes.flatMap(scene => scene.semanticEvents.map(event => ({
    id: `${scene.id}.${event.id}`, t: (scene.from + event.frame) / fps,
  }))),
}, null, 2)}\n`);
await writeFile(join(projectDir, "publish", "subtitles.srt"), toSrt(timeline));
await writeFile(propsPath, `${JSON.stringify(timeline, null, 2)}\n`);

console.log(`已准备 ${preparedScenes.length} 个场景。`);
console.log(`总时长：${(cursor / fps).toFixed(2)} 秒。`);
console.log(`渲染参数：${relative(root, join(tmpDir, `${projectKey}-render-props.json`))}`);

async function prepareTrack(scriptScene) {
  if (scriptScene.silentFrames !== undefined) {
    if (!Number.isInteger(scriptScene.silentFrames) || scriptScene.silentFrames < 1 || scriptScene.speechText
      || scriptScene.audioFile || scriptScene.timingFile || scriptScene.srtFile || scriptScene.semanticCues?.length
      || scriptScene.captionChunks?.length) throw new Error("无旁白段需要正整数 silentFrames，不能包含口播、字幕或音频");
    return {durationInFrames: scriptScene.silentFrames, captions: [], semanticEvents: [], audioStartFrame: 0};
  }
  const volc = config.voice.provider === "volcengine";
  const audioExtension = scriptScene.audioFile ? extname(scriptScene.audioFile).slice(1).toLowerCase() : config.voice.audioExtension ?? (config.voice.provider === "edge-tts" ? "mp3" : "wav");
  if (!["wav","mp3","m4a","aac","flac"].includes(audioExtension)) throw new Error("无效音频格式");
  const name = scriptScene.id + "." + audioExtension;
  const folder = scriptScene.audioFile ? "recordings" : volc ? "audio-volc" : audioSubdirectory;
  if (!scriptScene.audioFile && ["recording","none"].includes(config.voice.provider)) {
    throw new Error(scriptScene.id + " 缺少 audioFile 或 silentFrames");
  }
  const audioFile = join(publicDir, folder, name);
  if (scriptScene.audioFile || volc) {
    const source = await projectFile(projectDir, scriptScene.audioFile ?? "audio-volc/" + name);
    await mkdir(join(publicDir, folder), {recursive: true});
    await copyFile(source, audioFile);
  }
  if (!existsSync(audioFile) || (!scriptScene.audioFile && process.argv.includes("--force-voice"))) {
    if (config.gates?.scriptApproved !== true) throw new Error("合成配音需要脚本审核");
    if (config.voice.provider === "edge-tts") {
      await generateEdgeTts({
        text: scriptScene.speechText,
        outputPath: audioFile,
        voice: config.voice.name,
        rate: config.voice.rate,
        pitch: config.voice.pitch,
      });
    } else if (config.voice.provider === "sapi") {
      await generateSapi({
        text: scriptScene.speechText,
        outputPath: audioFile,
        voice: config.voice.name,
        rate: config.voice.rate,
      });
    } else {
      throw new Error(`缺少预生成配音：${audioFile}\n当前 provider=${config.voice.provider}，请先运行对应的 voice 命令。`);
    }
  }

  const audioSeconds = await probeDuration(audioFile);
  const audioFrames = Math.ceil((audioSeconds / audioPlaybackRate) * fps);
  const durationInFrames = leadFrames + audioFrames + tailFrames;
  const speechText = scriptScene.speechText || scriptScene.displayText;
  const receiptFile = `${audioFile}.reuse.json`;
  if (!scriptScene.audioFile && !volc && existsSync(receiptFile)) {
    const receipt = JSON.parse(await readFile(receiptFile, "utf8"));
    if (receipt.inputSha256 !== sha256(speechText) || receipt.audioSha256 !== sha256(await readFile(audioFile))) {
      throw new Error(`${scriptScene.id} 配音与当前口播或复用记录不一致，请重新生成配音。`);
    }
  }
  if (volc && !scriptScene.audioFile && (scriptScene.timingFile || scriptScene.srtFile)) {
    throw new Error("火山合成直接使用同次返回的时间戳");
  }
  let speechTiming;
  if (scriptScene.srtFile) {
    speechTiming = await readSrt(projectDir, scriptScene, {fps, leadFrames, playbackRate: audioPlaybackRate, audioSeconds});
  } else if (scriptScene.timingFile || (volc && !scriptScene.audioFile)) {
    const timing = scriptScene.timingFile
      ? await loadTiming(await projectFile(projectDir, scriptScene.timingFile), audioFile, speechText)
      : await loadVolcTiming(projectDir, scriptScene, config.voice, audioFile);
    if (Math.abs(timing.durationSeconds - audioSeconds) > 1 / fps) throw new Error("时间戳音频时长不一致。");
    speechTiming = resolveSpeechTiming({timing, speechText, fps, leadFrames, playbackRate: audioPlaybackRate,
      captionChunks: scriptScene.captionChunks ?? [scriptScene.displayText],
      captionSpeechChunks: scriptScene.captionSpeechChunks,
      cues: scriptScene.semanticCues});
  } else if (scriptScene.semanticCues?.length) {
    throw new Error(`${scriptScene.id} 使用语义关键点，需要 timingFile 中的实测时间戳。`);
  }
  const captions = speechTiming?.captions ?? makeCaptions({
    chunks: scriptScene.captionChunks ?? [scriptScene.displayText],
    audioFrames,
    leadFrames,
  });
  return {durationInFrames, audioStartFrame: leadFrames, audioPlaybackRate,
    audioPath: "generated/" + projectKey + "/" + folder + "/" + name,
    captions, captionTiming: speechTiming?.method ?? "weighted-duration", semanticEvents: speechTiming?.events ?? []};
}

function parseCsv(text) {
  const [header, ...lines] = text.trim().split(/\r?\n/);
  const keys = header.split(",");
  return lines.filter(Boolean).map((line) => {
    const values = line.split(",");
    return Object.fromEntries(keys.map((key, index) => [key, values[index] ?? ""]));
  });
}

function validateProject({script: scriptData, storyboard: boardData, sources: sourceData, dataRows: rows}) {
  const sourceIds = new Set(sourceData.sources.map((source) => source.id));
  const boardIds = new Set(boardData.scenes.map((scene) => scene.id));
  const errors = [];

  const ids = new Set(scriptData.scenes.map(s => s.id));
  if (!ids.size || new Set(scriptData.scenes.map(s => String(s.id).toLowerCase())).size !== scriptData.scenes.length || boardIds.size !== boardData.scenes.length
    || ids.size !== boardIds.size) errors.push("脚本和分镜须非空、逐场对应且 id 唯一");
  for (const scene of scriptData.scenes) {
    if (!validId(scene.id) || !Array.isArray(scene.sourceIds) || !scene.sourceIds.length) errors.push("场景 id 或来源缺失：" + scene.id);
    const board = boardData.scenes.find(b => b.id === scene.id);
    if (!board?.visual?.template) errors.push(scene.id + " 缺少分镜或模板");
    if (board?.sourceIds?.some(id => !scene.sourceIds?.includes(id))) errors.push(scene.id + " 分镜来源须列入脚本");
    if (board?.durationMode && board.durationMode !== (scene.silentFrames === undefined ? "fromAudio" : "fixed")) {
      errors.push(scene.id + " 分镜时长策略与脚本不一致");
    }
    for (const id of scene.sourceIds ?? []) {
      if (!sourceIds.has(id)) errors.push(`${scene.id} 引用了不存在的来源 ${id}`);
    }
  }
  for (const row of rows) {
    if (row.sourceId && !sourceIds.has(row.sourceId)) {
      errors.push(`数据 ${row.series}/${row.year} 引用了不存在的来源 ${row.sourceId}`);
    }
  }
  if (errors.length) throw new Error(`项目验证失败：\n- ${errors.join("\n- ")}`);
}

function makeCaptions({chunks, audioFrames, leadFrames}) {
  const weights = chunks.map((chunk) => Math.max(1, [...chunk.replace(/[，。；！？：、\s]/g, "")].length));
  const totalWeight = weights.reduce((sum, value) => sum + value, 0);
  let used = 0;
  return chunks.map((text, index) => {
    const startFrame = leadFrames + Math.round((used / totalWeight) * audioFrames);
    used += weights[index];
    const endFrame = leadFrames + Math.round((used / totalWeight) * audioFrames);
    return {text, startFrame, endFrame};
  });
}

async function generateSapi({text, outputPath, voice, rate}) {
  await run("powershell.exe", [
    "-NoProfile",
    "-ExecutionPolicy", "Bypass",
    "-File", join(root, "scripts", "generate-sapi.ps1"),
    "-Text", text,
    "-OutputPath", outputPath,
    "-Rate", String(rate),
    "-Voice", voice,
  ]);
}

async function generateEdgeTts({text, outputPath, voice, rate, pitch}) {
  const executable = join(root, ".venv", "Scripts", process.platform === "win32" ? "edge-tts.exe" : "edge-tts");
  if (!existsSync(executable)) {
    throw new Error("未找到 Edge TTS。请先在项目 .venv 中安装 edge-tts。");
  }
  await run(executable, [
    "--voice", voice,
    `--rate=${rate ?? "+0%"}`,
    `--pitch=${pitch ?? "+0Hz"}`,
    "--text", text,
    "--write-media", outputPath,
  ]);
}

async function probeDuration(file) {
  const output = await run("ffprobe", [
    "-v", "error",
    "-show_entries", "format=duration",
    "-of", "default=noprint_wrappers=1:nokey=1",
    file,
  ], true);
  const value = Number(output.trim());
  if (!Number.isFinite(value) || value <= 0) throw new Error(`无法读取音频时长：${file}`);
  return value;
}

function run(command, args, capture = false) {
  return new Promise((resolveRun, rejectRun) => {
    const child = spawn(command, args, {cwd: root, windowsHide: true});
    let stdout = "";
    let stderr = "";
    child.stdout.on("data", (chunk) => { stdout += chunk; if (!capture) process.stdout.write(chunk); });
    child.stderr.on("data", (chunk) => { stderr += chunk; if (!capture) process.stderr.write(chunk); });
    child.on("error", rejectRun);
    child.on("close", (code) => code === 0 ? resolveRun(stdout) : rejectRun(new Error(`${command} 失败 (${code})\n${stderr}`)));
  });
}

function toSrt(timelineData) {
  let index = 1;
  const blocks = [];
  for (const scene of timelineData.scenes) {
    for (const caption of scene.captions) {
      const start = (scene.from + caption.startFrame) / timelineData.fps;
      const end = (scene.from + caption.endFrame) / timelineData.fps;
      blocks.push(`${index++}\n${formatSrtTime(start)} --> ${formatSrtTime(end)}\n${caption.text}`);
    }
  }
  return `${blocks.join("\n\n")}\n`;
}

function formatSrtTime(seconds) {
  const ms = Math.max(0, Math.round(seconds * 1000));
  const hours = Math.floor(ms / 3600000);
  const minutes = Math.floor((ms % 3600000) / 60000);
  const secs = Math.floor((ms % 60000) / 1000);
  const millis = ms % 1000;
  return `${String(hours).padStart(2, "0")}:${String(minutes).padStart(2, "0")}:${String(secs).padStart(2, "0")},${String(millis).padStart(3, "0")}`;
}
