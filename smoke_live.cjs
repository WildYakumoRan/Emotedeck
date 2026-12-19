const {chromium}=require('playwright'),fs=require('fs'),assert=require('node:assert/strict'),path=require('path'),cp=require('child_process');
const source=process.argv.includes('--source');
const cwd=path.resolve(source?'.':'dist/EmoteDeck-Live-R7');
const fixture=path.resolve('dist/virtual.y4m');
const port=source?18856:18855;
const code="import studio, tempfile, shutil;from pathlib import Path; test=tempfile.TemporaryDirectory(); root=Path(test.name);shutil.copytree(studio.ROOT/'projects',root/'projects');studio.setup_storage(root);srv=studio.ThreadingHTTPServer(('127.0.0.1',18855),studio.Handler);srv.pages=studio.studio_files();print('ready',flush=True);srv.serve_forever()";
const proc=cp.spawn(source?process.env.PY_EXE:path.join(cwd,'runtime/python.exe'),[...(source?[]:['-I']),'-B','-X','utf8','-u','-c',code.replace('18855',String(port))],{cwd,env:{...process.env,Path:'C:/Windows/System32',TEMP:path.resolve('dist'),TMP:path.resolve('dist')},windowsHide:true});
proc.stderr.on('data',v=>{if(!v.toString().includes(' 200 '))console.log(v.toString())});
proc.stdout.once('data',async()=>{
 let b,p;
 try{
 b=await chromium.launch({channel:'chrome',headless:true,args:['--enable-unsafe-swiftshader','--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream','--use-file-for-fake-video-capture='+fixture]});
 p=await b.newPage({viewport:{width:1400,height:900}});
 p.setDefaultTimeout(11000);
 const errors=[];p.on('pageerror',e=>{errors.push(e.message);console.error(e.message)});
 p.on('dialog',d=>d.accept());
 p.on('response',async r=>{if(r.status()>=400)console.log(r.url(),await r.text().catch(()=>''))});
 await p.goto('http://127.0.0.1:'+port+'/');
 await p.waitForSelector('#deckGrid button:nth-child(8)');
 const original=JSON.parse(fs.readFileSync(cwd+(source?'':'/app/EmoteDeck')+'/projects/autosave.json','utf8'));
 for(const mode of ['full','upper']){
  await p.click('#liveOpen');
  await p.selectOption('#liveMode',mode);
  await p.uncheck('#liveDelay');
  await p.click('#liveStart');
  await p.waitForSelector('#liveRecord:enabled');
  await p.click('#liveRecord');
  await p.waitForTimeout(2400);
  console.log(mode,await p.innerText('#liveStatus'),await p.innerText('#liveStat'),await p.innerText('#liveTime'));
  if(mode==='full'&&!source)await p.screenshot({path:'dist/live-preview.png'});
  if(await p.isVisible('#liveStop'))await p.click('#liveStop');
  assert.equal(await p.evaluate(()=>document.querySelector('#liveVideo').srcObject),null);
  await p.fill('#liveName','Live '+mode);await p.click('#liveAdd');
  await p.click('#export');
  const [dl]=await Promise.all([p.waitForEvent('download'),p.click('#exportProject')]);
  const project=JSON.parse(fs.readFileSync(await dl.path(),'utf8'));
  const take=project.actions.at(-1);
  console.log(take.name,take.capture);
  assert.equal(take.slot,0);assert.equal(take.body,mode);assert(take.duration>=.2);
  assert.equal(!!take.tracks.l_knee,mode==='full');
  assert(take.tracks.r_shoulder.length>=4);
  assert(new Set(take.tracks.r_shoulder.map(k=>JSON.stringify(k.q))).size>2);
  for(let i=1;i<=9;i++)assert.deepEqual(project.actions.find(a=>a.slot===i),original.actions.find(a=>a.slot===i));
 }
 if(source){assert.deepEqual(errors,[]);console.log('Source capture passed');return}
 await p.click('#liveOpen');
 await p.uncheck('#liveDelay');
 await p.click('#liveStart');
 await p.click('#liveRecord');
 await p.waitForTimeout(1200);
 await p.evaluate(()=>{const f=CanvasRenderingContext2D.prototype.getImageData;
   window.resetFrame=()=>{CanvasRenderingContext2D.prototype.getImageData=f};
   CanvasRenderingContext2D.prototype.getImageData=function(...args){const img=f.apply(this,args);img.data.fill(0);return img}});
 await p.waitForSelector('#liveAdd:enabled');
 assert.match(await p.innerText('#liveStatus'),/跟踪中断/);
 await p.evaluate(()=>window.resetFrame());
 console.log('Occlusion test',await p.innerText('#liveStatus'));
 await p.click('#liveClose');
 await p.click('#liveOpen');await p.click('#liveStart');
 await p.waitForSelector('#liveRecord:enabled');
 await p.evaluate(()=>{const track=document.querySelector('#liveVideo').srcObject.getVideoTracks()[0];track.stop();track.dispatchEvent(new Event('ended'))});
 assert.match(await p.innerText('#liveStatus'),/摄像头已断开/);
 await p.click('#liveClose');
 console.log('Disconnected camera released');
 await p.selectOption('#binding','1');
 await p.click('#export');
 const [download,r]=await Promise.all([p.waitForEvent('download',{timeout:100000}),p.waitForResponse(r=>r.url().includes('/api/mdl-package'),{timeout:60000}),p.click('#mdlPackage')]);
 const result=await r.json();assert(r.ok(),JSON.stringify(result));console.log('Exported',result.url);
 await download.saveAs('dist/live-test.zip');assert.deepEqual(fs.readFileSync(result.path),fs.readFileSync('dist/live-test.zip'));
 assert.deepEqual(errors,[]);
 }catch(e){console.error(e);if(p){console.log(await p.locator('#liveStatus').textContent({timeout:800}).catch(()=>''));await p.screenshot({path:'dist/live-err.png'})}process.exitCode=1}
 finally{if(b)await b.close();proc.kill()}
});
