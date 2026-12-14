function updateDeck(){
 fillPicker();
 const grid=$('deckGrid');grid.replaceChildren();
 for(let n=1;n<=9;n++){
  const a=project.actions.find(x=>x.slot===n), b=document.createElement('button'), num=document.createElement('b');
  num.textContent=String(n).padStart(2,'0');b.append(num,a?.name||'空槽');
  b.disabled=!a;b.classList.toggle('active',a?.id===actionId);
  b.onclick=()=>{playing=false;actionId=a.id;time=0;$('autoKey').checked=true;refreshUI();selectBone(selected)};
  grid.append(b);
 }
}
$('bodyMode').onchange=()=>{remember();current().body=$('bodyMode').value;changed();refreshUI()};
$('quick').onclick=async()=>{
 const btn=$('quick');btn.disabled=true;
 try{
  if(saving)await saving;if(dirty)await save(false);if(dirty)throw Error('请先保存当前工程');
  btn.textContent='正在合并部署…';
  await post('quick');toast('SkyHop 和九个表情已部署，重启游戏后生效');
 }catch(e){toast(e.message,true)}
 finally{btn.disabled=false;btn.textContent='Arsenal 联合部署'}
};
function differs(a,base){
 return JSON.stringify({...a,slot:0})!==JSON.stringify({...base,slot:0});
}
function mergeDefaults(){
 for(const base of defaults.values()){
  const a=project.actions.find(x=>x.id===base.id);
  if(a&&!differs(a,base))continue;
  if(a)a.id=crypto.randomUUID();
  project.actions.push({...clone(base),slot:0});
 }
}
// First edit becomes a copy in the same slot, leaving the original selectable.
function protectOriginal(){
 const a=current(),base=defaults.get(a.id);
 if(!base||!differs(a,base))return;
 const i=project.actions.indexOf(a);
 a.id=actionId=crypto.randomUUID();
 if(a.name===base.name)a.name+=' · 自定义';
 project.actions[i]={...clone(base),slot:0};
 project.actions.push(a);
 $('actionTitle').textContent=a.name;
 if(document.activeElement!==$('actionName'))$('actionName').value=a.name;
 refreshSlots(project.actions,a);
}
function fillPicker(){
 const pick=$('pick'),a=current();
 pick.replaceChildren(new Option(a.slot?'替换第 '+a.slot+' 格':'请在右侧选择表情槽位',''));
 pick.disabled=!a.slot;
 for(const v of project.actions){
  pick.add(new Option((v.slot?'['+v.slot+'] ':'')+v.name,v.id));
 }
 pick.value=a.slot?a.id:'';
}
$('pick').onchange=()=>{
 const a=project.actions.find(x=>x.id===$('pick').value),slot=current().slot;
 if(!a||!slot)return;
 assignSlot(project.actions,a,slot,remember,changed,refreshUI);
 if(a.slot===slot){actionId=a.id;time=0;playing=false;refreshUI();selectBone(selected)}
 else fillPicker();
};
function jointKeys(){return current().tracks[selected]||[]}
function keyIndex(){return jointKeys().findIndex(k=>Math.abs(k.t-time)<=.000051)}
function markKey(){
 const i=keyIndex(),keys=jointKeys();
 $('keyList').value=String(i);
 $('keyTime').max=current().duration;
 $('keyTime').value=Number((keys[i]?.t??time).toFixed(6));
 $('keyTime').disabled=$('moveKey').disabled=$('deleteKey').disabled=i<0;
 $('prevKey').disabled=!keys.some(k=>k.t<time-.000051);
 $('nextKey').disabled=!keys.some(k=>k.t>time+.000051);
 $('keys').querySelector('.chosen')?.classList.remove('chosen');
 $('keys').children[i]?.classList.add('chosen');
}
function populateKeys(){
 const list=$('keyList');
 list.replaceChildren(new Option('选择关键帧',-1));
 jointKeys().forEach((k,i)=>list.add(new Option((i+1)+' · '+k.t.toFixed(4)+' s',i)));
 list.disabled=!jointKeys().length;
}
function jumpKey(k){
 if(!k)return;
 playing=false;time=k.t;$('autoKey').checked=true;
 refreshSliders();refreshTime();refreshCurveUI();
}
$('prevKey').onclick=()=>jumpKey(jointKeys().filter(k=>k.t<time-.000051).at(-1));
$('nextKey').onclick=()=>jumpKey(jointKeys().find(k=>k.t>time+.000051));
$('keyList').onchange=()=>jumpKey(jointKeys()[Number($('keyList').value)]);
$('moveKey').onclick=()=>{
 const keys=jointKeys(),k=keys[keyIndex()],at=$('keyTime').valueAsNumber;
 if(!k||!Number.isFinite(at)||at<0||at>current().duration)return toast('请选择关键帧并填写动作时长内的秒数',true);
 if(keys.some(v=>v!==k&&Math.abs(v.t-at)<.0001))return toast('这个时间已有关键帧，请换一个时间',true);
 remember();playing=false;k.t=time=at;keys.sort((a,b)=>a.t-b.t);
 changed();refreshTime();refreshSliders();
};
$('keyTime').onkeydown=e=>{if(e.key==='Enter')$('moveKey').click()};
