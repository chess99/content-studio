import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,mkdir,writeFile,readFile,appendFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
import {finishAudio,readAudioReview} from '../scripts/finish-audio.mjs';
const exec=promisify(execFile);

test('render finishing normalizes narration, applies an optional plan and rejects stale reports',async t=>{
  const project=await mkdtemp(join(tmpdir(),'knowledge-audio-'));
  t.after(()=>rm(project,{recursive:true,force:true}));
  const renders=join(project,'renders');await mkdir(renders);
  const raw=join(renders,'raw.mp4'),output=join(renders,'draft.mp4');
  await exec('ffmpeg',['-v','error','-nostdin','-f','lavfi','-i','color=c=white:s=320x240:r=30:d=3',
    '-f','lavfi','-i','sine=frequency=350:duration=3','-c:v','libx264','-c:a','aac',raw]);
  const first=await finishAudio({video:raw,output,projectDir:project,mode:'draft',duration:3,fps:30});
  const checked=await readAudioReview(output,first.reportPath);
  assert.deepEqual(checked.errors,[]);assert.equal(checked.report.listeningReview,'pending');
  assert.ok(checked.report.encoded.input_tp<=-1.4);
  await exec('ffmpeg',['-v','error','-f','lavfi','-i','sine=frequency=130:duration=3',join(project,'music.wav')]);
  await writeFile(join(project,'audio-plan.json'),JSON.stringify({schemaVersion:1,duration:3,fps:30,
    master:{lufs:-17,truePeak:-2},clips:[{id:'bed',role:'music',file:'music.wav',gainDb:-18}]}));
  const second=await finishAudio({video:raw,output,projectDir:project,mode:'draft',duration:3,fps:30});
  const planned=await readAudioReview(output,second.reportPath);
  assert.deepEqual(planned.errors,[]);assert.equal(planned.report.target.lufs,-17);
  assert.equal(planned.report.target.truePeak,-2);
  const mix=JSON.parse(await readFile(join(second.audioDir,'report.json'),'utf8'));
  assert.ok(mix.ducking.windows.length>0);assert.ok(mix.stems.music.endsWith('music-ducked.wav'));
  await writeFile(second.reportPath,JSON.stringify({...planned.report,encoded:{...planned.report.encoded,input_tp:1}}));
  assert.ok((await readAudioReview(output,second.reportPath)).errors.some(e=>e.includes('上限')));
  await writeFile(second.reportPath,JSON.stringify(planned.report));
  await appendFile(output,'changed-version');
  assert.ok((await readAudioReview(output,second.reportPath)).errors.some(e=>e.includes('其他版本')));
  await writeFile(join(project,'audio-plan.json'),JSON.stringify({duration:2,fps:30}));
  await assert.rejects(()=>finishAudio({video:raw,output,projectDir:project,mode:'draft',duration:3,fps:30}),/时长/);
});
