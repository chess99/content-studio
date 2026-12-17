import {copyFile, mkdir, readFile, stat, unlink, writeFile} from "node:fs/promises";
import {existsSync} from "node:fs";
import {spawn} from "node:child_process";
import {dirname, join, resolve} from "node:path";
import {createRequire} from "node:module";
import {resolveProjectContext} from "./project-args.mjs";
import {projectFile} from "./stage.mjs";
import {finishAudio} from "./finish-audio.mjs";

const root = resolve(import.meta.dirname, "..");
const {projectDir, projectKey} = resolveProjectContext(process.argv, root);
const mode = process.argv.includes("--final") ? "final" : "draft";
const coverOnly = process.argv.includes("--cover-only");

const frameArg = process.argv.indexOf("--frame");
const still = frameArg !== -1;
const alpha = process.argv.includes("--alpha");
if ((still || alpha) && (mode === "final" || coverOnly)) throw new Error("抽帧或图层输出不能与成片、封面同时执行");

const propsPath = join(root, "tmp", `${projectKey}-render-props.json`);
if (!existsSync(propsPath)) {
  throw new Error("缺少渲染参数，请先为同一项目运行 video:prepare。");
}

const props = JSON.parse(await readFile(propsPath, "utf8"));
if (JSON.stringify(props) !== JSON.stringify(JSON.parse(await readFile(join(projectDir,"timeline.json"),"utf8")))) {
  throw new Error("渲染缓存与当前项目不一致，请重新 prepare");
}
const frame = still ? Number(process.argv[frameArg+1]) : 0;
if (!Number.isInteger(frame) || frame < 0 || frame >= props.totalFrames) throw new Error("--frame 超出全片帧范围");
const hasVoice = props.scenes.some(scene => scene.audioPath);
const hasPlan = existsSync(join(projectDir,"audio-plan.json"));
const config = JSON.parse(await readFile(await projectFile(projectDir,props.configFile ?? "config.json"),"utf8"));
if (mode === "final" && !coverOnly && (config.gates?.scriptApproved !== true || config.gates?.previewApproved !== true)) {
  throw new Error("正式渲染需要脚本与预览确认");
}
if (!coverOnly && mode === "final" && !hasVoice && !hasPlan) throw new Error("无旁白成片请先准备声音计划");
let entry = "src/video/index.ts";
const motion = props.scenes.some(scene => scene.shots?.some(s => s.kind === "motion") || scene.visual.overlay === true);
if (alpha && !motion) throw new Error("--alpha 需要自定义的 motion.tsx 图层");
if (motion && !coverOnly) {
  if (!process.argv.includes("--with-motion")) throw new Error("请检查项目 motion.tsx 后加 --with-motion 运行自定义镜头");
  const dir = join(root,"tmp",projectKey);
  await mkdir(dir, {recursive:true});
  await copyFile(join(root,"src/video/kinematics.mjs"), join(dir,"kinematics.mjs"));
  await copyFile(await projectFile(projectDir,"motion.tsx"), join(dir,"motion.tsx"));
  entry = "tmp/" + projectKey + "/entry.tsx";
  await writeFile(join(root,entry), `import React from "react";
import {registerRoot} from "remotion";
import {RemotionRoot} from "../../src/video/Root";
import {MotionContext} from "../../src/video/Stage";
import Motion from "./motion";
registerRoot(() => <MotionContext.Provider value={Motion}><RemotionRoot/></MotionContext.Provider>);
`);
}
const renderDir = join(projectDir, "renders");
const publishDir = join(projectDir, "publish");
await mkdir(renderDir, {recursive: true});
await mkdir(publishDir, {recursive: true});

const output = join(renderDir, `${mode}.mp4`);
const rawOutput = join(renderDir, `${mode}-raw.mp4`);
const chrome = process.env.CHROME_PATH ?? (process.platform === "win32" ? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe" : undefined);
const require = createRequire(import.meta.url);
const cliPackagePath = require.resolve("@remotion/cli/package.json");
const cliPackage = JSON.parse(await readFile(cliPackagePath, "utf8"));
const remotionCli = join(dirname(cliPackagePath), cliPackage.bin.remotion);
const args = [
  "render",
  entry,
  "KnowledgeVideo",
  rawOutput,
  `--props=${propsPath}`,
  ...(chrome ? [`--browser-executable=${chrome}`] : []),
  "--codec=h264",
  "--concurrency=" + (config.render?.concurrency ?? 2),
  "--offthreadvideo-cache-size-in-bytes=67108864",
  "--offthreadvideo-video-threads=1",
  `--crf=${mode === "draft" ? 26 : 18}`,
  `--scale=${mode === "draft" ? 0.5 : 1}`,
  "--overwrite",
  "--log=info",
];

if (still || alpha) {
  const layerProps = join(root, "tmp", projectKey + "-layer.json");
  if (alpha) await writeFile(layerProps, JSON.stringify({...props, layerOnly: true}));
  const asset = join(renderDir, still ? (alpha ? "layer-" : "frame-") + frame + ".png" : "layer.mov");
  const flags = still ? ["--frame=" + frame, "--image-format=png"] :
    ["--codec=prores", "--prores-profile=4444", "--pixel-format=yuva444p10le",
      "--image-format=png", "--muted", "--concurrency=" + (config.render?.concurrency ?? 2)];
  await run(process.execPath, [remotionCli, still ? "still" : "render", entry, "KnowledgeVideo", asset,
    "--props=" + (alpha ? layerProps : propsPath), ...(chrome ? ["--browser-executable=" + chrome] : []),
    ...flags, "--overwrite"]);
  console.log("已输出：" + asset);
} else if (!coverOnly) {
  console.log(`开始渲染 ${mode}：${(props.totalFrames / props.fps).toFixed(2)} 秒`);
  await run(process.execPath, [remotionCli, ...args]);
  if (!existsSync(rawOutput) || (await stat(rawOutput)).size < 1024) {
    throw new Error(`渲染器未生成有效视频：${rawOutput}`);
  }
  if (hasVoice || hasPlan) {
    await finishAudio({video:rawOutput,output,projectDir,mode,duration:props.totalFrames/props.fps,fps:props.fps,hasVoice});
  } else {
    await copyFile(rawOutput, output);
    console.log("纯画面预览，未混音");
  }
  await unlink(rawOutput);
  if (!existsSync(output) || (await stat(output)).size < 1024) {
    throw new Error(`响度处理后未生成有效视频：${output}`);
  }
}

if (mode === "final" || coverOnly) {
  if (!coverOnly) await copyFile(output, join(publishDir, "final.mp4"));
  const coverPropsPath = join(root, "tmp", `${projectKey}-cover-props.json`);
  await writeFile(coverPropsPath, `${JSON.stringify(props, null, 2)}\n`);
  await run(process.execPath, [
    remotionCli,
    "still",
    "src/video/index.ts",
    "KnowledgeCover",
    join(renderDir, "cover-preview.png"),
    `--props=${coverPropsPath}`,
    ...(chrome ? [`--browser-executable=${chrome}`] : []),
    "--frame=0",
    "--overwrite",
  ]);
}

if (!still && !alpha) console.log(coverOnly ? "工程预览封面已更新。" : `已输出：${output}`);

function run(command, commandArgs) {
  return new Promise((resolveRun, rejectRun) => {
    const child = spawn(command, commandArgs, {cwd: root, stdio: "inherit", windowsHide: true});
    child.on("error", rejectRun);
    child.on("close", (code) => code === 0 ? resolveRun() : rejectRun(new Error(`${command} 失败 (${code})`)));
  });
}
