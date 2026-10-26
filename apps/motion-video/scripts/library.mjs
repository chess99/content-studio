#!/usr/bin/env node
import {readFileSync, readdirSync, existsSync, realpathSync} from 'node:fs';
import {resolve, dirname, join, relative, isAbsolute} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createServer} from 'node:http';
import {parseArgs} from 'node:util';
import {Marked, Renderer} from 'marked';

const APP = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const ROOT = resolve(APP, '../..');
const CATEGORIES = {opening:'开场', camera:'运镜', transition:'转场', typography:'文字',
  'ui-entrance':'界面编排', interaction:'操作因果', data:'数据叙事', effects:'视觉强调', rhythm:'节奏', outro:'收尾'};

function contained(root, path) {
  const rel = relative(root, path);
  return rel && !rel.startsWith('..') && !isAbsolute(rel);
}

// Keep one source of truth: both the browser and the Agent search this catalogue.
export function loadLibrary(root = ROOT) {
  const manifest = JSON.parse(readFileSync(join(root, 'vendor/skills.json'), 'utf8')).skills;
  const entries = [];
  const shot = manifest['video-shotcraft'];
  const styles = manifest['mg-styles-15'];
  const enrich = (config, path) => ({path:relative(root, path), license:config.license,
    revision:config.commit, repository:config.repository.replace(/\.git$/, '')});
  const shotRoot = resolve(root, shot.destination);
  const index = JSON.parse(readFileSync(join(shotRoot, 'gallery/api/library.json'), 'utf8'));
  for (const card of index.cards) {
    const path = resolve(shotRoot, card.source);
    if (!contained(shotRoot, path) || !existsSync(path) || !contained(realpathSync(shotRoot), realpathSync(path))) throw new Error(`镜头参考缺失或越界：${card.name}`);
    entries.push({id:`shot:${card.name}`, name:card.name, title:card.name, type:'shot',
      category:card.category, categoryLabel:CATEGORIES[card.category] ?? card.category,
      summary:card.summary, use:card.use, intention:card.intention, duration:card.duration,
      energy:card.energy, variants:card.styles.map(s=>s.key),
      preview:`https://vincentwei1021.github.io/video-shotcraft/library.html#${encodeURIComponent(card.name)}`,
      ...enrich(shot,path)});
  }
  const styleRoot = resolve(root, styles.destination);
  for (const name of readdirSync(join(styleRoot, 'prompts')).filter(n=>n.endsWith('.md')).sort()) {
    const path = join(styleRoot, 'prompts', name);
    const content = readFileSync(path, 'utf8');
    const title = content.split('\n').find(l=>l.startsWith('# '))?.slice(2).trim() ?? name;
    const signature = content.split('# Signature features and key techniques (the result is judged against these)')[1]?.split('# How to work')[0]?.trim();
    const slug = name.slice(0,-3);
    entries.push({id:`style:${slug}`, name:slug, title, type:'style', category:'style', categoryLabel:'动效风格',
      summary:signature?.split('\n')[0] ?? title, use:'确定整片视觉语言与风格特征',
      preview:`https://vincentwei1021.github.io/mg-styles-15/#${slug}`, ...enrich(styles,path)});
  }
  return entries;
}

export function searchLibrary(entries, {query = '', type = '', category = ''} = {}) {
  const terms = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
  return entries.filter(e=>(!type || e.type===type) && (!category || e.category===category)
    && terms.every(t=>[e.name,e.title,e.summary,e.use,e.intention,e.categoryLabel,...(e.variants ?? [])].join(' ').toLowerCase().includes(t)));
}

export function entryDocument(entries, id, root = ROOT) {
  const entry = entries.find(e=>e.id===id);
  if (!entry) return null;
  return {...entry, content:readFileSync(join(root,entry.path),'utf8')};
}

const escapeHTML = text => String(text).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export function renderDocument(doc) {
  const renderer=new Renderer();
  renderer.html=({text})=>escapeHTML(text);
  renderer.image=({text})=>escapeHTML(text);
  renderer.link=function({href,tokens}) {
    const label=this.parser.parseInline(tokens);
    try {
      const source=doc.path.split('/').slice(3).join('/');
      const url=new URL(href,`${doc.repository}/blob/${doc.revision}/${source}`);
      if(!['https:','http:'].includes(url.protocol)) return label;
      return `<a href="${escapeHTML(url.href)}" target="_blank" rel="noopener noreferrer">${label}</a>`;
    } catch {return label;}
  };
  const markdown=doc.content.replace(/^---\r?\n[\s\S]*?\r?\n---\r?\n/,'');
  return new Marked({renderer}).parse(markdown);
}

export function createLibraryServer(entries = loadLibrary(), root = ROOT) {
  const html = readFileSync(join(APP,'assets/library.html'));
  return createServer((req,res)=>{
    const send = (status,body,type='application/json; charset=utf-8')=>{
      res.writeHead(status,{'Content-Type':type,'Cache-Control':'no-store',
        'X-Content-Type-Options':'nosniff','Content-Security-Policy':"default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"});
      res.end(typeof body==='string' || Buffer.isBuffer(body) ? body : JSON.stringify(body));
    };
    if (req.method!=='GET') return send(405,{error:'只支持读取'});
    try {
      const url = new URL(req.url,'http://localhost');
      if (url.pathname==='/') return send(200,html,'text/html; charset=utf-8');
      if (url.pathname==='/api/library') return send(200,searchLibrary(entries,{
        query:url.searchParams.get('q') ?? '', type:url.searchParams.get('type') ?? '',category:url.searchParams.get('category') ?? ''}));
      if (url.pathname.startsWith('/api/entry/')) {
        const doc=entryDocument(entries,decodeURIComponent(url.pathname.slice('/api/entry/'.length)),root);
        return doc ? send(200,{...doc,html:renderDocument(doc)}) : send(404,{error:'没有找到参考'});
      }
      return send(404,{error:'没有找到页面'});
    } catch { return send(400,{error:'无法读取参考，请检查 vendor 完整性'}); }
  });
}

export async function main(argv=process.argv.slice(2)) {
  const {values,positionals}=parseArgs({args:argv,allowPositionals:true,options:{
    query:{type:'string',default:''},type:{type:'string'},category:{type:'string'},json:{type:'boolean'},port:{type:'string',default:'5197'},help:{type:'boolean'}}});
  const [command='serve',id]=positionals;
  if(values.help) {console.log('library.mjs serve [--port 5197]\nlibrary.mjs list [--query 搜索] [--type shot|style] [--category data] [--json]\nlibrary.mjs show <shot:卡名|style:编号名称>');return;}
  const entries=loadLibrary();
  if(command==='list') {
    const result=searchLibrary(entries,values);
    console.log(values.json ? JSON.stringify(result,null,2) : result.map(e=>`${e.id}\t${e.categoryLabel}\t${e.summary}`).join('\n'));
  } else if(command==='show') {
    const doc=entryDocument(entries,id);
    if(!doc) throw new Error('没有找到参考。先用 list 搜索完整 ID。');
    console.log(values.json ? JSON.stringify(doc,null,2) : `${doc.path}\n${doc.license}\n${doc.content}`);
  } else if(command==='serve') {
    const port=Number(values.port);
    if(!Number.isInteger(port)||port<0||port>65535) throw new Error('端口须为 0–65535 的整数。');
    const server=createLibraryServer(entries);
    await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(port,'127.0.0.1',resolve);});
    console.log(`镜头与风格参考：http://127.0.0.1:${server.address().port}`);
  } else throw new Error(`不支持的命令：${command}`);
}
if(process.argv[1] && resolve(process.argv[1])===fileURLToPath(import.meta.url)) {
  main().catch(e=>{console.error(e.message);process.exitCode=1;});
}
