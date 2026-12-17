import {copyFile,readFile} from 'node:fs/promises';
import {existsSync,createReadStream} from 'node:fs';
import {dirname,join,resolve} from 'node:path';
import {createHash} from 'node:crypto';
import {execFile} from 'node:child_process';
import {promisify} from 'node:util';

const exec=promisify(execFile);
const audioTools=resolve(import.meta.dirname,'../../../tools/video_audio.py');
async function run(args){
  await exec(process.env.PYTHON??(process.platform==='win32'?'python':'python3'),[audioTools,...args],{maxBuffer:16*1024*1024});
}

export async function finishAudio({video,output,projectDir,mode,duration,fps,hasVoice=true}){
  const audioDir=join(dirname(output),`audio-${mode}-${Date.now()}`);
  const audioPlan=join(projectDir,'audio-plan.json');
  if(existsSync(audioPlan)){
    const plan=JSON.parse(await readFile(audioPlan,'utf8'));
    if(!Number.isFinite(plan.duration)||Math.abs(plan.duration-duration)>1/fps||plan.fps!==fps){
      throw new Error('audio-plan.json 的时长、帧率须与准备好的时间线一致。');
    }
    await run(['mix',audioPlan,...(hasVoice?['--voice',video]:[]),'--output-dir',audioDir]);
  }else{
    await run(['normalize',video,'--output-dir',audioDir]);
  }
  const mixReport=JSON.parse(await readFile(join(audioDir,'report.json'),'utf8'));
  const target=mixReport.normalization.requested;
  const mixedVideo=join(audioDir,'video.mp4');
  await run(['mux',video,'--audio',join(audioDir,'master.wav'),'--output',mixedVideo,
    '--lufs',String(target.lufs),'--true-peak',String(target.truePeak)]);
  await copyFile(mixedVideo,output);
  const reportPath=join(dirname(output),`${mode}-audio-review.json`);
  await copyFile(join(audioDir,'video.audio-review.json'),reportPath);
  return {audioDir,reportPath};
}

export async function readAudioReview(video,reportPath){
  const errors=[],warnings=[];
  if(!existsSync(reportPath))return {report:null,errors,warnings:['缺少编码后的响度与 true peak 报告，请重新渲染或运行声音检查。']};
  const report=JSON.parse(await readFile(reportPath,'utf8'));
  const hash=createHash('sha256');
  for await(const chunk of createReadStream(video))hash.update(chunk);
  if(report.sha256!==hash.digest('hex'))errors.push('声音报告对应其他版本，请重新渲染并测量。');
  if(report.technicalOk!==true)errors.push(...(report.errors??['声音检查未通过']));
  if(!Number.isFinite(report.encoded?.input_i)||!Number.isFinite(report.encoded?.input_tp)||!Number.isFinite(report.target?.truePeak)){
    errors.push('声音报告缺少有效响度或 true peak 测量。');
  }else if(report.encoded.input_tp>report.target.truePeak+0.1){
    errors.push('编码后的 true peak 超出本片上限。');
  }
  return {report,errors,warnings};
}
