import assert from "node:assert/strict";
import test from "node:test";
import {mkdtemp, mkdir, writeFile, rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {parseSrt} from "../scripts/recording.mjs";
import {planShots, editCues, projectFile, stageMedia} from "../scripts/stage.mjs";
import {followChain, solveLimb} from "../src/video/kinematics.mjs";

const options = {fps:30, leadFrames:3, playbackRate:1.5, audioSeconds:5};
const srt = "\ufeff1\r\n00:00:00,200 --> 00:00:01,500\r\n起\n步\n\n2\n00:00:03,000 --> 00:00:04,000\n到达";
const captions = parseSrt(srt, options);
const events = [{id:"reveal",frame:72}];
const shots = [{id:"start",kind:"motion",frame:0},{id:"change",kind:"motion",atSubtitle:2},
  {id:"end",kind:"video",atCue:"reveal",sourceId:"source",role:"evidence",file:"take.mp4"}];
const plan = shots => planShots({shots}, 106, events, ["source"], captions);

test("SRT preserves pauses and multi-line text under retiming, rejects broken boundaries", () => {
  assert.deepEqual(captions, [{text:"起\n步",startFrame:7,endFrame:33},{text:"到达",startFrame:63,endFrame:83}]);
  for (const broken of ["",srt.replace("03,000","01,000"),srt.replace("04,000","06,000"),srt.replace("00,200","01,498")]) {
    assert.throws(() => parseSrt(broken, options), /SRT/);
  }
});

test("a single clock spans captions, pauses and speech hits with exclusive cut ends", () => {
  const result = plan(shots);
  assert.deepEqual(result.map(s=>[s.from,s.durationInFrames]), [[0,63],[63,9],[72,34]]);
  const cues = editCues({fps:30,scenes:[{id:"a", from:30, shots:result, semanticEvents:events}]});
  assert.deepEqual(cues.events.map(e => e.t), [1,3.1,3.4,3.4]);
  assert.equal(cues.events[1].id,"a.cut.change");
  for (const change of [{atCue:"missing"},{id:"start"},{atCue:"reveal",frame:6},{atCue:undefined,frame:63},
    {sourceId:"other"},{trimBefore:-1},{kind:"bad"},{role:"unverified"}]) {
    assert.throws(() => plan([shots[0],shots[1],{...shots[2],...change}]));
  }
  assert.throws(() => plan([{...shots[0],frame:3}]));
  assert.throws(() => planShots({shots},106,events,["source"]), /切点/);
});

test("media is confined to project and checked against actual video duration", async t => {
  const dir = await mkdtemp(join(tmpdir(),"studio-stage-"));
  t.after(()=>rm(dir,{recursive:true,force:true}));
  const projectDir = join(dir,"project");
  await mkdir(projectDir);
  await writeFile(join(dir,"outside.mp4"),"no");
  await assert.rejects(projectFile(projectDir,"../outside.mp4"),/越出/);
  const {execFileSync} = await import("node:child_process");
  execFileSync("ffmpeg",["-v","error","-f","lavfi","-i","color=s=64x64:d=1:r=30",join(projectDir,"take.mp4")]);
  const args = {projectDir,publicDir:join(dir,"public"),projectKey:"test",fps:30};
  const clip = plan(shots)[2];
  await assert.rejects(stageMedia([clip],args),/时长不足/);
  clip.durationInFrames = 29;
  clip.trimBefore = 1;
  await stageMedia([clip],args);
  assert.match(clip.src,/^generated\/test\/shots\/.*\.mp4$/);
});

test("fixed length chain and limb keep segment lengths even for coincident and unreachable targets", () => {
  const distance = (a,b) => Math.hypot(a.x-b.x,a.y-b.y);
  const root = {x:0,y:0};
  const original = [root,{x:2,y:0},{x:4,y:0}];
  const pose = followChain(original,{x:2,y:0},2,.3);
  assert.deepEqual(pose, [{x:2,y:0},{x:4,y:0},{x:6,y:0}]);
  assert.equal(original[0].x,0);
  let chain = original;
  for (let i=0;i<100;i++) {
    chain=followChain(chain,{x:3*Math.cos(i),y:3*Math.sin(i)},2,.3);
    for (let j=1;j<3;j++) assert.ok(Math.abs(distance(chain[j-1],chain[j])-2)<1e-8);
    assert.ok(distance(chain[0],chain[2]) >= 4*Math.cos(.15)-1e-8);
  }
  for (const target of [root,{x:1,y:1},{x:9,y:0}]) {
    const {joint,end,reachable}=solveLimb(root,target,3,2,-1);
    assert.ok(Math.abs(distance(root,joint)-3)<1e-8);
    assert.ok(Math.abs(distance(joint,end)-2)<1e-8);
    assert.equal(reachable,target.y===1);
  }
  assert.equal(distance(root,solveLimb(root,root,2,2).joint),2);
});
