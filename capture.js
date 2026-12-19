import {setupLive} from './live.js';
import {tr} from './i18n.js';

export function setupCapture(session,begin,accept,renderLive) {
  const $=id=>document.getElementById(id);
  const button=document.createElement('button');
  button.id='capture';button.innerHTML='<svg viewBox="0 0 22 22" fill="none" stroke="currentColor" stroke-width="1.7"><circle cx="11" cy="4.5" r="2.5"/><path d="M2 8l9 2 9-2M11 10v4l-5 6m5-6 5 6"/></svg><span>单目动捕</span><small>CPU</small>';
  $('captureAnchor').before(button);
  setupLive(session,begin,accept,renderLive);
  const panel=document.createElement('dialog');
  panel.id='take';
  panel.innerHTML='<header><div><small>MOTION LAB　 /　 CAPTURE</small><h2>单目动捕</h2></div><button id="takeClose" aria-label="关闭">×</button></header>'+
  '<div class="takeBody"><div><div class="takeMedia" id="takeMedia"><video id="clip" muted playsinline preload="metadata"></video><canvas id="overlay"></canvas><div id="takeEmpty"><strong>导入手机视频或使用摄像头</strong><p>单人入镜，保持手脚可见。建议固定机位，光线均匀。</p></div></div>'+
  '<div class="takeBar"><button id="clipPlay">▶</button><input type="range" min="0" max="30" value="0" step=".001" id="takeTime" aria-label="视频时间"><output id="takeAt">0.00 s</output></div>'+
  '<div class="takeBtns"><label class="filebutton">选择视频<input type="file" id="takeFile" accept="video/*,.mov,.mkv"></label><button id="takeCamera">摄像头录制</button><button id="takeStop" hidden>结束录制</button><button id="takeOnly" type="button" aria-pressed="false" disabled>仅显示骨架</button></div>'+
  '<p class="note">本机 CPU 处理。视频只用于提取关节，工程仅保存动作数据。</p></div>'+
  '<div class="takeControls"><label>动作名称<input id="takeName" maxlength="64" value="Take 01"></label>'+
  '<div class="takePair"><label>起点 / 秒<input id="takeStart" type="number" min="0" max="600" value="0" step=".05"></label><label>时长 / 秒<input id="takeLength" type="number" min=".2" max="30" value="6" step=".05"></label></div>'+
  '<div class="takePair"><label>取样区域<select id="takeMode"><option value="full">全身</option><option value="upper">仅上身</option></select></label><label>采样率<select id="takeFPS"><option>12</option><option selected>20</option><option>30</option></select></label></div>'+
  '<label><span>抖动抑制</span><output id="takeAmount">55%</output><input type="range" min="0" max="100" value="55" id="takeSmooth"></label>'+
  '<label><input id="takeAlign" type="checkbox" checked>起始朝向对齐正前方</label><label><input id="takeMirror" type="checkbox">还原镜像视频</label><label><input id="takeLoop" type="checkbox">首尾衔接循环</label>'+
  '<div id="takeMsg" role="status"></div><button id="takeRun" disabled>提取动作</button><button class="accent" id="takeAdd" disabled>添加到时间轴</button></div></div>';
  document.body.append(panel);
  const video=$('clip'),canvas=$('overlay'),ctx=canvas.getContext('2d'),msg=$('takeMsg');
  let url,track,recorder,stream,timer,busy=false,blob,serial=0,load=0,skeletonOnly=false;
  const pairs=[[11,12],[11,13],[13,15],[12,14],[14,16],[11,23],[12,24],[23,24],[23,25],[25,27],[24,26],[26,28],[27,31],[28,32],[0,7],[0,8]];
  const say=(t,error=false)=>{msg.textContent=t;msg.classList.toggle('error',error)};
  const flag=id=>$(id).checked?'1':'0';
  function setSkeletonOnly(on){
    skeletonOnly=!!on;
    video.style.visibility=skeletonOnly?'hidden':'';
    $('takeOnly').classList.toggle('active',skeletonOnly);
    $('takeOnly').setAttribute('aria-pressed',String(skeletonOnly));
  }
  function invalidate(){
    track=null;$('takeAdd').disabled=true;$('takeOnly').disabled=true;setSkeletonOnly(false);
    ctx.clearRect(0,0,canvas.width,canvas.height);
    if(blob&&!busy)say('视频就绪，可提取最多 30 秒');
  }
  function showFrame(){
    const t=video.currentTime||0;
    $('takeTime').value=t;$('takeAt').textContent=t.toFixed(2)+' s';
    ctx.clearRect(0,0,canvas.width,canvas.height);
    if(!track)return;
    const sample=track.overlay.reduce((a,b)=>Math.abs(b.t-t)<Math.abs(a.t-t)?b:a);
    if(!sample.uv?.length||Math.abs(sample.t-t)>.09)return;
    const width=video.videoWidth,height=video.videoHeight;
    if(!width||!height)return;
    const scale=Math.min(1,960/Math.max(width,height));
    canvas.width=Math.round(width*scale);canvas.height=Math.round(height*scale);
    const xy=i=>[sample.uv[i][0]*canvas.width,sample.uv[i][1]*canvas.height];
    ctx.lineWidth=Math.max(2,canvas.height/165);ctx.lineCap='round';
    for(const [a,b] of pairs){
      if(track.stats.mode==='upper'&&b>24)continue;
      ctx.strokeStyle=b%2?'#57e9ff':'#ffd355';
      ctx.beginPath();ctx.moveTo(...xy(a));ctx.lineTo(...xy(b));ctx.stroke();
      ctx.beginPath();ctx.arc(...xy(b),ctx.lineWidth*1.4,0,Math.PI*2);ctx.fillStyle='white';ctx.fill();
    }
  }
  function draw(){if(video.paused||!panel.open)return;showFrame();requestAnimationFrame(draw)}
  video.onplay=()=>{$('clipPlay').textContent='Ⅱ';draw()};
  video.onpause=()=>{$('clipPlay').textContent='▶';showFrame()};
  video.onseeked=showFrame;
  $('clipPlay').onclick=()=>{if(blob&&video.readyState>=1)video.paused?video.play():video.pause()};
  $('takeTime').oninput=e=>{if(blob&&video.readyState>=1){video.pause();video.currentTime=Number(e.target.value)}};
  $('takeOnly').onclick=()=>{if(track)setSkeletonOnly(!skeletonOnly)};
  function lock(on){
    busy=on;
    for(const id of ['takeFile','takeStart','takeLength','takeMode','takeFPS','takeSmooth','takeAlign','takeMirror','takeLoop','takeCamera'])$(id).disabled=on;
    $('takeRun').disabled=on||!blob;
  }
  function stopCamera(){
    clearTimeout(timer);
    if(recorder&&recorder.state!=='inactive')recorder.stop();
    stream?.getTracks().forEach(t=>t.stop());stream=null;recorder=null;video.srcObject=null;
    $('takeStop').hidden=true;$('takeCamera').hidden=false;
  }
  function reset(){
    video.pause();blob=null;stopCamera();video.removeAttribute('src');video.load();
    if(url)URL.revokeObjectURL(url);url=null;
    invalidate();lock(false);$('takeEmpty').hidden=false;
    $('takeTime').value=0;$('takeAt').textContent='0.00 s';
  }
  function use(file,length){
    reset();
    if(!file||file.size<32||file.size>384*1024**2){say('请选择 384 MB 以内的视频',true);return}
    blob=file;url=URL.createObjectURL(blob);video.src=url;$('takeEmpty').hidden=true;
    $('takeStart').value=0;$('takeLength').value=length||6;
    video.onloadedmetadata=()=>{
      const d=Number.isFinite(video.duration)?video.duration:length||30;
      $('takeTime').max=d;$('takeLength').value=Math.min(30,d).toFixed(3);
      video.currentTime=0;showFrame()
    };
    video.onerror=()=>{if(blob)say('浏览器无法预览，可继续尝试提取动作')};
    lock(false);invalidate();
  }
  $('takeFile').onchange=e=>{if(e.target.files[0])use(e.target.files[0]);e.target.value=''};
  $('takeCamera').onclick=async()=>{
    reset();lock(true);const id=++load;
    try{
      const input=await navigator.mediaDevices.getUserMedia({video:{width:{ideal:960},height:{ideal:540},frameRate:{ideal:24}},audio:false});
      if(!panel.open||id!==load){input.getTracks().forEach(t=>t.stop());return}
      stream=input;video.srcObject=stream;$('takeEmpty').hidden=true;await video.play();
      const chunks=[],rec=new MediaRecorder(stream);recorder=rec;
      rec.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)};
      const start=performance.now();
      rec.onstop=()=>{
        if(panel.open&&id===load)use(new Blob(chunks,{type:rec.mimeType}),Math.min(30,(performance.now()-start)/1000).toFixed(2))
      };
      rec.start();$('takeStop').hidden=false;$('takeCamera').hidden=true;
      say('正在录制，30 秒后自动结束');timer=setTimeout(stopCamera,30000);
    }catch{if(id===load){reset();say('摄像头不可用，请检查权限或导入视频',true)}}
  };
  $('takeStop').onclick=stopCamera;
  for(const id of ['takeStart','takeLength','takeMode','takeFPS','takeSmooth','takeAlign','takeMirror','takeLoop'])$(id).oninput=()=>{
    invalidate();$('takeAmount').textContent=$('takeSmooth').value+'%';
    if(id==='takeStart'&&blob&&video.readyState>=1)video.currentTime=Number($('takeStart').value)||0
  };
  $('takeRun').onclick=async()=>{
    if(!blob||busy)return;
    const query=new URLSearchParams({start:$('takeStart').value,span:$('takeLength').value,mode:$('takeMode').value,
      fps:$('takeFPS').value,smooth:Number($('takeSmooth').value)/100,align:flag('takeAlign'),mirror:flag('takeMirror'),loop:flag('takeLoop')});
    const id=++load;video.pause();invalidate();lock(true);say('正在本机分析动作…');
    try{
      const r=await fetch('/api/mocap?'+query,{method:'POST',headers:{'Content-Type':'application/octet-stream','X-Editor-Token':session()},body:blob});
      const data=await r.json();if(id!==load)return;
      if(!r.ok)throw Error(data.error);
      track=data;const s=data.stats;
      say(s.detected+'/'+s.sampled+' '+tr('有效帧')+' · '+s.joints+' '+tr('关节轨道')+' · '+s.keys+' '+tr('关键帧')+(s.low.length?' · '+tr('部分关节遮挡，请检查动作'):''));
      if(video.readyState>=1)video.currentTime=s.start;showFrame();$('takeAdd').disabled=false;$('takeOnly').disabled=false;
    }catch(e){
      const detail={'No reliable body track':'全身识别不足，请调整取景或选择仅上身','Tracking gap over 0.55 s or invalid clip length':'跟踪中断过长，请缩短片段或换一个角度','Invalid sampling window':'起点需在前 600 秒内，时长为 0.2 至 30 秒','Capture busy':'上一次提取仍在进行，请稍后重试'};
      if(id===load)say(tr(detail[e.message]||e.message),true)
    }
    finally{if(id===load)lock(false)}
  };
  $('takeAdd').onclick=()=>{if(track){
    track.action.name=$('takeName').value.trim()||'Motion Take';
    if(accept(track.action)){serial++;panel.close()}
  }};
  button.onclick=()=>{if(!session())return;begin();$('takeName').value='Take '+String(serial+1).padStart(2,'0');say('支持 MP4、MOV、WebM 和 AVI');panel.showModal()};
  $('takeClose').onclick=()=>panel.close();
  panel.onclose=()=>{load++;reset()};
  window.addEventListener('pagehide',()=>{load++;stopCamera()});
}
