import assert from "node:assert/strict";
import test from "node:test";
import {mkdtemp,readFile,writeFile,mkdir,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join,resolve} from "node:path";
import {execFileSync} from "node:child_process";
import {generate} from "../scripts/generate-volc-project.mjs";
import {requestFor,synthesize} from "../src/providers/volcengine.mjs";

const voice={provider:"volcengine",voiceId:"test-id",rate:1.1,instructions:["平缓"]};
const scene={id:"intro",speechText:"开始。",displayText:"开始。",sourceIds:["input"],
  semanticCues:[{id:"go",phrase:"始"}]};
const bytes=Buffer.alloc(24000).toString("base64");
const audio={event:"audio",audio:bytes};
const alignment={event:"alignment",words:[{word:"开",startTime:0.1,endTime:0.4},{word:"始",startTime:0.4,endTime:0.9}]};
const final={event:"final",is_final:true,reason:"TTS_STREAM_FINAL_REASON_CLOSED"};
const reply=events=>new Response(events.map(e=>JSON.stringify(e)).join("\r\n"));
const ok=[{event:"ready"},audio,alignment,audio,final];

test("Seed 3.0 JSONL must close successfully, with complete aligned speech",async()=>{
  const request=requestFor(scene,voice);
  for(const data of [[audio,alignment,audio],[audio,audio,final],[audio,alignment,final],
    [{event:"error"}],[{event:"audio",audio:"?"},final]]) {
    await assert.rejects(synthesize(request,"fake",async()=>reply(data)));
  }
  await assert.rejects(synthesize(request,"fake",async()=>new Response("fake",{status:403})),/HTTP 403/);
  assert.throws(()=>requestFor(scene,{...voice,voiceId:"../escape"}));
});

test("paid synthesis is opt-in, skips original recordings, reuses verified takes and feeds prepare",async t=>{
  const project=await mkdtemp(join(tmpdir(),"studio-volc-"));
  const app=resolve(import.meta.dirname,"..");
  const key=project.split(/[\\/]/).at(-1).toLowerCase();
  const old=process.env.VOLCENGINE_TTS_API_KEY;
  process.env.VOLCENGINE_TTS_API_KEY="test-only-placeholder";
  t.after(async()=>{
    if(old===undefined) delete process.env.VOLCENGINE_TTS_API_KEY; else process.env.VOLCENGINE_TTS_API_KEY=old;
    await rm(project,{recursive:true,force:true});
    await rm(join(app,"public/generated",key),{recursive:true,force:true});
    await rm(join(app,"tmp",key+"-render-props.json"),{force:true});
  });
  const config={voice,video:{fps:30,width:1080,height:1440},gates:{scriptApproved:false}};
  const put=(file,data)=>writeFile(join(project,file),JSON.stringify(data));
  await put("config.json",config);
  await put("script.json",{scenes:[scene,{id:"skip",silentFrames:3},{id:"live",audioFile:"local.wav"}]});
  let calls=0;
  const run=(...args)=>generate(["--project-dir",project,...args],async(url,init)=>{
    calls++;
    assert.match(url,/\/test-id\/streaming$/);
    assert.equal(JSON.parse(init.body).enable_subtitle,true);
    assert.equal(init.headers["X-Api-Key"],"test-only-placeholder");
    return reply(ok);
  });
  await run();
  await assert.rejects(run("--allow-paid"),/审核/);
  await assert.rejects(run("--force","--allow-paid"),/限定/);
  assert.equal(calls,0);
  config.gates.scriptApproved=true;
  await put("config.json",config);
  await run("--allow-paid");
  await run("--allow-paid");
  assert.equal(calls,1);
  const metadata=await readFile(join(project,"audio-volc/intro.timing.json"),"utf8");
  assert.ok(!metadata.includes("test-only-placeholder"));
  await mkdir(join(project,"input"));
  await put("input/sources.json",{sources:[{id:"input"}]});
  await writeFile(join(project,"input/data.csv"),"series,year,value,sourceId\n");
  await put("script.json",{scenes:[scene]});
  await put("storyboard.json",{scenes:[{id:"intro",visual:{template:"stage",shots:[
    {kind:"motion",id:"a",frame:0},{kind:"motion",id:"b",atCue:"go"}]}}]});
  const cli=file=>execFileSync(process.execPath,[join(app,"scripts",file),"--project-dir",project,"--final"],{stdio:"pipe"});
  cli("prepare-project.mjs");
  const timeline=JSON.parse(await readFile(join(project,"timeline.json"),"utf8"));
  assert.equal(timeline.scenes[0].shots[1].from,20);
  assert.throws(()=>cli("render-project.mjs"),/预览确认/);
  await put("config.json",{...config,voice:{...voice,rate:1.2}});
  await assert.rejects(run("--allow-paid"),/参数已变化/);
  assert.equal(calls,1);
});
