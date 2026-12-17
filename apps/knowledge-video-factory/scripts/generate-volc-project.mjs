import {existsSync} from "node:fs";
import {mkdir, readFile, rename, writeFile, rm} from "node:fs/promises";
import {join, resolve} from "node:path";
import {parseArgs} from "node:util";
import {pathToFileURL} from "node:url";
import {validId} from "./stage.mjs";
import {requestFor, synthesize, loadVolcTiming} from "../src/providers/volcengine.mjs";

export async function generate(args, send) {
  const {values} = parseArgs({args, options: {"project-dir": {type:"string"}, scene:{type:"string",multiple:true},
    "allow-paid":{type:"boolean"}, force:{type:"boolean"}}});
  if (!values["project-dir"]) throw new Error("请指定 --project-dir");
  const project = resolve(values["project-dir"]);
  const read = async file => JSON.parse(await readFile(join(project, file), "utf8"));
  const {voice, gates} = await read("config.json");
  const {scenes} = await read("script.json");
  const dir = join(project, "audio-volc");
  if (values.force && !values.scene) throw new Error("--force 需要用 --scene 限定重做范围");
  const eligible = scenes.filter(s => !s.audioFile && s.silentFrames === undefined);
  const selected = eligible.filter(s => !values.scene || values.scene.includes(s.id));
  if (!selected.length || selected.some(s => !validId(s.id)) || new Set(selected.map(s => s.id.toLowerCase())).size !== selected.length
    || values.scene?.some(id => !selected.some(s => s.id === id))) throw new Error("请检查配音场景 id、录音与静默段");
  const jobs = [];
  for (const scene of selected) {
    const request = requestFor(scene, voice);
    const audio = join(dir, scene.id + ".wav"), timing = join(dir, scene.id + ".timing.json");
    if (!values.force && (existsSync(audio) || existsSync(timing))) {
      await loadVolcTiming(project, scene, voice, audio);
      continue;
    }
    jobs.push({scene, request, audio, timing});
  }
  console.log(JSON.stringify({reuse:selected.length-jobs.length, pending:jobs.map(j => j.scene.id),
    textLength:jobs.reduce((n,j) => n + [...j.request.body.text].length, 0)}));
  if (!jobs.length || !values["allow-paid"]) return;
  if (gates?.scriptApproved !== true) throw new Error("火山合成前须审核脚本");
  await mkdir(dir, {recursive:true});
  for (const job of jobs) {
    const result = await synthesize(job.request, process.env.VOLCENGINE_TTS_API_KEY, send);
    for (const [path, data] of [[job.audio,result.audio], [job.timing,JSON.stringify(result.timing,null,2)+"\n"]]) {
      const temp = path + "." + process.pid + ".part";
      try {
        await writeFile(temp, data, {flag:"wx"});
        await rename(temp, path);
      } finally { await rm(temp, {force:true}); }
    }
  }
}
if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  generate(process.argv.slice(2)).catch(e => { console.error(e.message); process.exitCode=1; });
}
