import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync,existsSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {loadLibrary,searchLibrary,entryDocument,createLibraryServer,renderDocument} from '../scripts/library.mjs';

const root=fileURLToPath(new URL('../../..',import.meta.url));
test('search finds purpose and exact variants with local source and pinned licensing',()=>{
  const entries=loadLibrary();
  const interaction=searchLibrary(entries,{query:'搜索',category:'interaction'});
  assert.ok(interaction.some(e=>e.id==='shot:type-and-filter'));
  assert.equal(searchLibrary(entries,{query:'axis-rescale-shock'})[0].name,'chart-live-moves');
  assert.ok(searchLibrary(entries,{type:'style',query:'线条'}).length>0);
  assert.equal(searchLibrary(entries,{query:'no-such-reference-999'}).length,0);
  for(const e of entries){
    assert.ok(existsSync(root+'/'+e.path));assert.match(e.revision,/^[a-f0-9]{40}$/);
    const doc=entryDocument(entries,e.id);
    assert.equal(doc.content,readFileSync(root+'/'+e.path,'utf8'));
  }
  assert.equal(entryDocument(entries,'../../.env'),null);
});
test('reference reader formats tables and keeps third-party HTML and unsafe links inert',()=>{
  const doc=entryDocument(loadLibrary(),'shot:type-and-filter');
  const html=renderDocument(doc);assert.ok(html.includes('<table>'));assert.ok(!html.includes('name: type-and-filter'));
  const hostile=renderDocument({...doc,content:'<script>alert(1)</script>\n\n[click](javascript:alert(1))\n\n![image](https://example.invalid/a.png)'});
  assert.ok(!hostile.includes('<script>'));assert.ok(!hostile.includes('href="javascript:'));assert.ok(!hostile.includes('<img'));
});
test('reference server exposes only the catalogue and selected documents',async t=>{
  const server=createLibraryServer();
  await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(0,'127.0.0.1',resolve);});
  t.after(()=>new Promise(resolve=>server.close(resolve)));
  const base=`http://127.0.0.1:${server.address().port}`;
  const result=await fetch(base+'/api/library?q=axis-rescale-shock').then(r=>r.json());
  assert.equal(result[0].id,'shot:chart-live-moves');
  const doc=await fetch(base+'/api/entry/shot%3Atype-and-filter').then(r=>r.json());
  assert.ok(doc.content.includes('TypeAndFilter.tsx'));
  for(const path of ['/vendor/skills.json','/api/entry/..%2F..%2F.env','/missing']){
    assert.equal((await fetch(base+path)).status,404);
  }
  assert.equal((await fetch(base+'/api/library',{method:'POST'})).status,405);
  const page=await fetch(base+'/');assert.equal(page.status,200);
  assert.match(page.headers.get('content-security-policy'),/frame-ancestors 'none'/);
});
