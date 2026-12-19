const $=id=>document.getElementById(id);
const txt=(zh,en)=>$('language').value==='en'?en:zh;
const links=[[0,7],[0,8],[11,12],[11,13],[13,15],[12,14],[14,16],[11,23],[12,24],[23,24],[23,25],[25,27],[24,26],[26,28],[27,31],[28,32]];

export function setupLive(session,begin,accept,render){
  const btn=document.createElement('button');
  btn.id='liveOpen';
  const row=document.createElement('div');
  row.className='liveRow';
  $('captureAnchor').before(row);
  row.append($('capture'),btn);
  const label=()=>btn.textContent='● '+txt('实时动捕','Live');
  label();$('language').addEventListener('change',label);
  const panel=document.createElement('dialog');
  panel.id='live';panel.dataset.i18nSkip='';
  document.body.append(panel);
  const style=document.createElement('style');
  style.textContent=[
    '.liveRow{display:flex;gap:6px}.liveRow button{flex:1;padding:7px 2px;font-size:12px;white-space:nowrap}.liveRow #capture small{display:none}',
    '#liveOpen{background:#123a36;color:#82efd2;border-color:#2a6c5e}',
    '#live{width:min(1040px,95vw);padding:20px;max-height:94vh;background:#171f2b;color:#e6edf6;border:1px solid #384c63;border-radius:12px;font-size:13px}',
    '#live::backdrop{background:#050b14db}#live [hidden]{display:none}#live button:disabled{opacity:.43;cursor:default}',
    '#live .lr{display:flex;align-items:center;gap:10px;flex-wrap:wrap}#live h2{margin:0;font-size:18px}#live .fill{flex:1}',
    '#live .screens{display:grid;grid-template-columns:1.38fr 1fr;gap:12px;margin:16px 0 10px}',
    '#live .screen{position:relative;background:radial-gradient(ellipse at 45% 50%,#223347,#0a1019);height:clamp(220px,46vh,430px);border-radius:8px;overflow:hidden;border:1px solid #354354}',
    '#live canvas,#live video{position:absolute;inset:0;width:100%;height:100%;object-fit:contain}',
    '#live small{font:11px monospace;letter-spacing:1px;color:#92e8fa}#live .screen small{position:absolute;left:10px;top:10px;padding:5px 8px;background:#111824c9;border-radius:4px}',
    '#live .settings{margin:14px 0;display:flex;align-items:center;flex-wrap:wrap;gap:12px;border-block:1px solid #354354;padding:12px 0}',
    '#live label{margin:0;display:flex;align-items:center;flex-direction:row;gap:6px}#live input,#live select{width:auto;margin:0}#live #liveName{max-width:150px}#live input[type=range]{width:90px}',
    '#live #liveStatus{color:#86ddcf}#live #liveStat,#live #liveTime{font:13px monospace;color:#bdd3e3}#live #liveTime.rec{color:#ff827d}',
    '#live .note{margin:12px 0 0;color:#9badc3}#live #liveStop{background:#ae3e43;color:white}',
    '@media(max-width:740px){#live .screens{grid-template-columns:1fr 1fr}#live .screen{height:210px}#live{padding:12px}}'
  ].join('\n');
  document.head.append(style);

  let live,serial=1,draft;
  const status=(zh,en)=>$('liveStatus').textContent=txt(zh,en);
  const post=async(s,op,body)=>{
    const r=await fetch('/api/live/'+op,{method:'POST',body,keepalive:op==='close',
      headers:{'X-Editor-Token':session(),'X-Live-ID':s.id,'Content-Type':'application/octet-stream'}});
    const data=await r.json();
    if(!r.ok)throw Error(data.error);
    return data;
  };
  function release(){
    const s=live;
    if(!s)return;
    live=null;
    clearTimeout(s.timer);
    s.stream?.getTracks().forEach(t=>t.stop());
    $('liveVideo').srcObject=null;
    if(s.started)post(s,'close').catch(()=>{});
    for(const el of panel.querySelectorAll('.settings input,.settings select'))el.disabled=false;
    $('liveStart').hidden=false;$('liveEnd').hidden=true;
    $('liveRecord').hidden=false;$('liveRecord').disabled=true;$('liveStop').hidden=true;
    $('liveTime').classList.remove('rec');
  }
  function saveTake(s){
    const frames=s.frames;
    const duration=frames.length?(frames.at(-1).tick-frames[0].tick)/1000:0;
    if(frames.length<4||duration<.2)return false;
    const tracks={};
    for(const {tick,pose} of frames){
      let t=(tick-frames[0].tick)/1000;
      if(s.loop)t=+(t*(1-Math.min(.2,duration*.18)/duration)).toFixed(6);
      for(const [name,q] of Object.entries(pose))(tracks[name]??=[]).push({t,q});
    }
    if(s.loop)for(const keys of Object.values(tracks))keys.push({t:duration,q:keys[0].q});
    const capture={...s.options,live:true,fps:s.fps,loop:s.loop,detected:frames.length,
      joints:Object.keys(tracks).length,keys:Object.values(tracks).reduce((n,k)=>n+k.length,0),duration};
    draft={id:crypto.randomUUID(),source:'levitation',name:'Live',duration,ground:true,sourceStart:0,sourceRate:1,
      binding:'',neutral:true,tracks,frames:[],curves:{},oscillations:{},capture};
    $('liveAdd').disabled=false;
    $('liveTime').textContent=duration.toFixed(2)+' s';
    return true;
  }
  function finish(reason=''){
    const s=live;if(!s)return;
    release();
    if(!panel.open)return;
    const ok=saveTake(s);
    const note=ok?txt('已保留 '+s.frames.length+' 帧，点击添加到备选库。',s.frames.length+' frames ready. Add to library.'):
      s.frames.length?txt('有效片段不足 0.2 秒或 4 帧，请重录。','Record at least 0.2 s and four valid frames.'):txt('摄像头已关闭。','Camera off.');
    $('liveStatus').textContent=[reason,note].filter(Boolean).join(' ');
  }
  function overlay(uv,upper,w,h){
    const el=$('liveLines'),ctx=el.getContext('2d');
    if(el.width!==w||el.height!==h){el.width=w;el.height=h}
    ctx.clearRect(0,0,w,h);
    if(!uv)return;
    const point=i=>[uv[i][0]*w,uv[i][1]*h];
    ctx.lineWidth=2.3;ctx.lineCap='round';
    for(const [a,b] of links){
      if(upper&&b>24)continue;
      ctx.strokeStyle=b%2?'#46efff':'#ffda60';
      ctx.beginPath();ctx.moveTo(...point(a));ctx.lineTo(...point(b));ctx.stroke();
      ctx.fillStyle='white';ctx.beginPath();ctx.arc(...point(b),3,0,Math.PI*2);ctx.fill();
    }
  }
  async function step(s){
    if(live!==s)return;
    const video=$('liveVideo'),tick=Math.round(performance.now());
    if(video.readyState<2||s.lastTime===video.currentTime){
      if(tick-s.lastImage>2500)return finish(txt('摄像头画面中断。','Camera feed stalled.'));
      s.timer=setTimeout(()=>step(s),12);return;
    }
    s.lastTime=video.currentTime;s.lastImage=tick;
    try{
      const scale=Math.min(1,512/Math.max(video.videoWidth,video.videoHeight));
      const w=Math.round(video.videoWidth*scale),h=Math.round(video.videoHeight*scale);
      if(s.input.width!==w||s.input.height!==h){s.input.width=w;s.input.height=h}
      s.ctx.drawImage(video,0,0,w,h);
      const raw=new Uint8Array(12+w*h*4),header=new DataView(raw.buffer);
      header.setBigUint64(0,BigInt(tick),true);header.setUint16(8,w,true);header.setUint16(10,h,true);
      raw.set(s.ctx.getImageData(0,0,w,h).data,12);
      const data=await post(s,'frame',raw);
      if(live!==s)return;
      const upper=s.options.mode==='upper';
      overlay(data.uv,upper,w,h);
      if(data.pose)render($('liveRig'),data.pose,upper);
      const now=performance.now();
      s.rates.push(now);if(s.rates.length>15)s.rates.shift();
      const rate=(s.rates.length-1)*1000/(now-s.rates[0]||1);
      $('liveStat').textContent=rate.toFixed(1)+' fps  ·  '+Math.round(now-tick)+' ms';
      $('liveRecord').disabled=!data.pose;
      if(s.frames.length&&tick-s.frames.at(-1).tick>550)return finish(txt('跟踪中断，已截到最后有效帧。','Tracking lost. Trimmed to last valid frame.'));
      if(!data.pose){
        if(s.go!==undefined&&tick-s.go>5000&&!s.frames.length)return finish(txt('未检测到稳定姿态。','No reliable pose.'));
        status('等待识别，请让双肩和髋部入镜。','Waiting for shoulders and hips in view.');
      }else if(s.go!==undefined){
        if(tick<s.go){
          $('liveTime').textContent=Math.ceil((s.go-tick)/1000)+'…';
          status('倒计时，准备动作。','Get ready.');
        }else{
          const elapsed=s.frames.length?tick-s.frames[0].tick:0;
          if(elapsed>30000||s.frames.length>=950)return finish();
          s.frames.push({tick,pose:data.pose});
          $('liveTime').textContent=(elapsed/1000).toFixed(2)+' / 30 s';
          status('录制中 · '+s.frames.length+' 帧','Recording · '+s.frames.length+' frames');
        }
      }else if(data.weak.length)status('部分关节被遮挡，调整取景或切换仅上身。','Some joints hidden. Reframe or use upper body.');
      else status('跟踪正常，可开始录制。','Tracking ready. Start recording.');
      s.timer=setTimeout(()=>step(s),Math.max(0,1000/s.fps-(performance.now()-tick)));
    }catch(err){if(live===s)finish(err.message)}
  }
  async function openCamera(){
    if(live)return;
    if(draft&&!confirm(txt('重录会丢弃刚才未添加的片段，继续吗？','Discard the pending take and try again?')))return;
    draft=null;$('liveAdd').disabled=true;
    const s=live={id:crypto.randomUUID(),input:document.createElement('canvas'),frames:[],rates:[],
      loop:$('liveLoop').checked,fps:+$('liveFPS').value,options:{mode:$('liveMode').value,
      mirror:$('liveMirror').checked,align:$('liveAlign').checked,smooth:+$('liveSmooth').value/100}};
    s.ctx=s.input.getContext('2d',{willReadFrequently:true});
    for(const el of panel.querySelectorAll('.settings input,.settings select'))el.disabled=true;
    for(const id of ['liveLines','liveRig']){const c=$(id);c.getContext('2d').clearRect(0,0,c.width,c.height)}
    $('liveStart').hidden=true;$('liveEnd').hidden=false;$('liveTime').textContent='0.00 s';$('liveStat').textContent='';
    status('正在请求摄像头权限…','Requesting camera permission…');
    try{
      const camera=await navigator.mediaDevices.getUserMedia({audio:false,video:{width:{ideal:960},height:{ideal:540},frameRate:{ideal:30}}});
      if(live!==s){camera.getTracks().forEach(t=>t.stop());return}
      s.stream=camera;
      camera.getVideoTracks()[0].onended=()=>{if(live===s)finish(txt('摄像头已断开。','Camera disconnected.'))};
      const video=$('liveVideo');video.srcObject=camera;await video.play();
      if(live!==s)return;
      status('正在加载本地姿态模型…','Loading local pose model…');
      await post(s,'start',JSON.stringify(s.options));s.started=true;
      if(live!==s){post(s,'close').catch(()=>{});return}
      s.lastImage=performance.now();step(s);
    }catch(e){
      if(live!==s)return;
      finish(e.name==='NotAllowedError'?txt('请在浏览器中允许摄像头权限。','Allow camera access in your browser.'):e.message);
    }
  }
  btn.onclick=()=>{
    if(!session())return;
    begin();draft=null;
    panel.innerHTML='<div class="lr"><small>EMOTE DECK　/　LIVE</small><h2>'+txt('实时动捕','Live capture')+'</h2><span class="fill"></span><span id="liveStat"></span><button id="liveClose" aria-label="Close">×</button></div>'+
      '<div class="screens"><div class="screen"><video id="liveVideo" muted playsinline></video><canvas id="liveLines"></canvas><small>01　CAMERA</small></div>'+
      '<div class="screen"><canvas width="675" height="560" id="liveRig"></canvas><small>02　RIG</small></div></div>'+
      '<div class="lr"><span class="fill" role="status" id="liveStatus"></span><span id="liveTime">0.00 s</span></div>'+
      '<div class="settings"><select id="liveMode"><option value="full">'+txt('全身','Full body')+'</option><option value="upper">'+txt('仅上身','Upper body')+'</option></select>'+
      '<select id="liveFPS"><option value="12">12 fps</option><option value="20" selected>20 fps</option><option value="30">30 fps</option></select>'+
      '<label>'+txt('防抖','Smooth')+'<input type="range" id="liveSmooth" min="0" max="100" value="45"></label>'+
      '<label><input type="checkbox" id="liveAlign" checked>'+txt('对齐正面','Face front')+'</label><label><input type="checkbox" id="liveMirror">'+txt('还原镜像','Unmirror')+'</label>'+
      '<label><input type="checkbox" id="liveLoop">'+txt('循环','Loop')+'</label><label><input type="checkbox" id="liveDelay" checked>'+txt('倒计时 3 秒','3s delay')+'</label></div>'+
      '<div class="lr"><button id="liveStart">'+txt('开启摄像头','Open camera')+'</button><button hidden id="liveEnd">'+txt('关闭摄像头','Camera off')+'</button>'+
      '<button disabled class="accent" id="liveRecord">'+txt('开始录制','Record')+'</button><button id="liveStop" hidden>'+txt('结束录制','Finish')+'</button><span class="fill"></span>'+
      '<input id="liveName" maxlength="64" value="Live '+String(serial).padStart(2,'0')+'"><button disabled class="accent" id="liveAdd">'+txt('添加到备选库','Add to library')+'</button></div>'+
      '<p class="note">'+txt('仅本机识别，录制只保留关节数据。单段最长 30 秒。关闭窗口或切到后台会停止摄像头。','Local processing. Only joint data is recorded, up to 30 s. Closing or hiding the tab stops the camera.')+'</p>';
    status('选择取景模式，再开启摄像头。','Choose a mode and open the camera.');
    $('liveStart').onclick=openCamera;
    $('liveClose').onclick=()=>panel.close();
    $('liveEnd').onclick=$('liveStop').onclick=()=>finish();
    $('liveRecord').onclick=()=>{
      if(!live||live.go!==undefined)return;
      live.go=performance.now()+($('liveDelay').checked?3000:0);
      $('liveTime').classList.add('rec');
      $('liveRecord').hidden=$('liveEnd').hidden=true;$('liveStop').hidden=false;
    };
    $('liveAdd').onclick=()=>{
      if(!draft)return;
      draft.name=$('liveName').value.trim()||'Live';
      if(accept(draft)){serial++;draft=null;panel.close()}
    };
    panel.showModal();
    render($('liveRig'),{},false);
  };
  panel.onclose=()=>{release();draft=null;panel.replaceChildren()};
  window.addEventListener('pagehide',release);
  document.addEventListener('visibilitychange',()=>{if(document.hidden&&live)finish()});
}
