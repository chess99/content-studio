import {execFile} from "node:child_process";
import {promisify} from "node:util";
import {copyFile, mkdir, realpath} from "node:fs/promises";
import {extname, isAbsolute, join, relative, resolve, sep} from "node:path";
import {sha256} from "../../../tools/semantic_timing.mjs";

const exec = promisify(execFile);
export const validId = id => typeof id === "string" && /^[a-zA-Z0-9][a-zA-Z0-9_-]*$/.test(id);

export async function projectFile(projectDir, file) {
  if (!file || typeof file !== "string" || isAbsolute(file)) throw new Error("素材须用项目内相对路径");
  const path = await realpath(resolve(projectDir, file));
  const rel = relative(await realpath(projectDir), path);
  if (!rel || isAbsolute(rel) || rel === ".." || rel.startsWith(".." + sep)) throw new Error("素材越出项目目录");
  return path;
}

// 切点以场景帧为准，结束帧由下一镜决定。手写切点与实测语义点分开保留。
export function planShots(visual, duration, events, sourceIds, captions = []) {
  if (visual.atCue !== undefined || visual.untilCue !== undefined) throw new Error("stage 覆盖整场，请在镜头上指定 atCue");
  if (!Array.isArray(visual.shots) || !visual.shots.length) throw new Error("stage 缺少 shots");
  const ids = new Set();
  const shots = visual.shots.map((shot, i) => {
    if (!validId(shot.id) || ids.has(shot.id.toLowerCase())) throw new Error("镜头 id 无效或重复");
    ids.add(shot.id.toLowerCase());
    if (!["motion", "image", "video"].includes(shot.kind)) throw new Error("未知镜头类型 " + shot.kind);
    if ([shot.atCue, shot.frame, shot.atSubtitle].filter(v => v !== undefined).length !== 1) throw new Error("镜头只能选一种切点");
    const from = shot.atCue !== undefined ? events.find(e => e.id === shot.atCue)?.frame
      : shot.atSubtitle !== undefined ? (Number.isInteger(shot.atSubtitle) ? captions[shot.atSubtitle-1]?.startFrame : undefined)
      : shot.frame;
    if (!Number.isInteger(from) || from < 0 || from >= duration || (!i && from !== 0)) {
      throw new Error(shot.id + " 切点缺失或越界，首镜从 0 帧开始");
    }
    if (shot.kind !== "motion") {
      if (!sourceIds.includes(shot.sourceId)) throw new Error(shot.id + " 缺少本场来源");
      if (!["evidence", "illustration", "generated"].includes(shot.role)) throw new Error("须声明素材用途 role");
      if (!["contain", "cover"].includes(shot.fit ?? "contain")) throw new Error("fit 无效");
    }
    const trim = shot.trimBefore ?? 0;
    if (!Number.isInteger(trim) || trim < 0 || (trim && shot.kind !== "video")) throw new Error("trimBefore 无效");
    return {id: shot.id, kind: shot.kind, from, role: shot.role, sourceId: shot.sourceId,
      trimBefore: trim, fit: shot.fit ?? "contain", file: shot.file};
  });
  for (const [i, shot] of shots.entries()) {
    shot.durationInFrames = (shots[i+1]?.from ?? duration) - shot.from;
    if (shot.durationInFrames <= 0) throw new Error("镜头切点须严格递增");
  }
  return shots;
}

export async function stageMedia(shots, {projectDir, publicDir, projectKey, fps}) {
  for (const shot of shots) {
    if (shot.kind === "motion") continue;
    const path = await projectFile(projectDir, shot.file);
    const ext = extname(path).toLowerCase();
    const allowed = shot.kind === "video" ? [".mp4", ".mov", ".webm"] : [".png", ".webp", ".jpg", ".jpeg"];
    if (!allowed.includes(ext)) throw new Error("不支持的媒体格式 " + ext);
    const {stdout} = await exec("ffprobe", ["-v", "error", "-select_streams", "V:0", "-show_entries",
      "stream=width,height,duration", "-of", "json", path]);
    const stream = JSON.parse(stdout).streams[0];
    if (!stream?.width || !stream.height) throw new Error("缺少可用画面 " + shot.file);
    if (shot.kind === "video" && !(Number(stream.duration) * fps + 0.01 >= shot.trimBefore + shot.durationInFrames)) {
      throw new Error("视频流时长不足或未知，请调整切点或转码为 MP4：" + shot.file);
    }
    const name = sha256(path).slice(0, 20) + ext;
    await mkdir(join(publicDir, "shots"), {recursive: true});
    await copyFile(path, join(publicDir, "shots", name));
    shot.src = "generated/" + projectKey + "/shots/" + name;
  }
}

export function editCues(timeline) {
  const events = [];
  for (const scene of timeline.scenes) {
    for (const shot of scene.shots ?? []) {
      events.push({id: scene.id + ".cut." + shot.id, t: (scene.from + shot.from) / timeline.fps});
    }
    for (const cue of scene.semanticEvents) {
      events.push({id: scene.id + "." + cue.id, t: (scene.from + cue.frame) / timeline.fps});
    }
  }
  if (new Set(events.map(e => e.id)).size !== events.length) throw new Error("整片切点 id 冲突");
  return {schemaVersion: 1, fps: timeline.fps, events: events.sort((a,b) => a.t - b.t)};
}
