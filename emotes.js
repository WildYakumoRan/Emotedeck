import {refreshSlots,assignSlot} from './studio.js';
import {progress,oscillator,curveDefaults} from './curves.js';
import {tr} from './i18n.js';
import {drawLivePose} from './live_preview.js';
import {setupCapture} from './capture.js';
import * as T from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {TransformControls} from 'three/addons/controls/TransformControls.js';
import {GLTFExporter} from 'three/addons/exporters/GLTFExporter.js';
import {mergeGeometries} from 'three/addons/utils/BufferGeometryUtils.js';

const $=id=>document.getElementById(id), clone=x=>JSON.parse(JSON.stringify(x));
const saveEndpoint='save';
async function loadProject(){
  const response=await fetch('/api/project');
  const data=await response.json();
  if(!response.ok)throw Error(data.error||'载入失败');
  return data;
}
const defaults=new Map();
let project,actionId,selected='boss',time=0,playing=false,token,dirty=false,undo=[],redo=[],saving=false,autoTimer;
let editChannel='rotation',groundShift=new T.Vector3(),rootShift=new T.Vector3();
const labels={boss:'躯干整体',hips:'骨盆',spine1:'腰部',spine2:'脊柱',chest:'胸部',neck:'颈部',head:'头部',l_clavicle:'左锁骨',r_clavicle:'右锁骨'};
for(const [s,p] of [['l','左'],['r','右']])for(const [n,c]of Object.entries({shoulder:'上臂 / 肩',elbow:'前臂 / 肘',hand:'手腕',thigh:'大腿 / 髋',knee:'小腿 / 膝',foot:'脚踝',ball:'脚掌',toe:'脚趾'}))labels[s+'_'+n]=p+c;
const label=n=>labels[n]||n.replace(/^l_/,'左 ').replace(/^r_/,'右 ').replace('thumb_finger','拇指 ').replace('index_finger','食指 ').replace('middle_finger','中指 ').replace('ring_finger','无名指 ').replace('pinky_finger','小指 ');
const mainNames=['boss','hips','spine1','spine2','chest','neck','head','l_clavicle','r_clavicle',...['l','r'].flatMap(s=>['shoulder','elbow','hand','thigh','knee','foot','ball'].map(n=>s+'_'+n))];
const view=$('viewport'),renderer=new T.WebGLRenderer({antialias:true,alpha:true});renderer.setPixelRatio(Math.min(devicePixelRatio,2));renderer.setClearColor(0x000000,0);renderer.outputColorSpace=T.SRGBColorSpace;view.appendChild(renderer.domElement);
const scene=new T.Scene(),camera=new T.PerspectiveCamera(36,1,.01,100);camera.up.set(0,0,1);camera.position.set(3.1,4.4,2.4);
const orbit=new OrbitControls(camera,renderer.domElement);orbit.target.set(0,0,.95);orbit.enableDamping=true;orbit.minDistance=1;orbit.maxDistance=10;orbit.update();
scene.add(new T.HemisphereLight(0xc7ddff,0x4b4d4a,2.8));const light=new T.DirectionalLight(0xffefce,3);light.position.set(2,4,5);scene.add(light);const rim=new T.DirectionalLight(0x72aaff,2);rim.position.set(-3,-3,3);scene.add(rim);
const grid=new T.GridHelper(12,48,0x52657c,0x293746);grid.rotation.x=Math.PI/2;grid.position.z=-.04;grid.material.transparent=true;grid.material.opacity=.5;scene.add(grid);
scene.add(new T.ArrowHelper(new T.Vector3(0,1,0),new T.Vector3(0,-.75,-.025),1.6,0xe9cc52,.15,.08));
const rigGroup=new T.Group();scene.add(rigGroup);const bodyGroup=new T.Group();scene.add(bodyGroup);const skeletonGroup=new T.Group();scene.add(skeletonGroup);const ghostGroup=new T.Group();scene.add(ghostGroup);const wholeHandle=new T.Object3D();scene.add(wholeHandle);
const gizmo=new TransformControls(camera,renderer.domElement);gizmo.setMode('rotate');gizmo.setSpace('local');gizmo.setSize(.8);scene.add(gizmo.getHelper());
let nodes=[],byName={},markers=[],segments=[],ghostSegments=[],restWorld={},channelIndex={},baseDuringDrag,baseDuringDragPos,groundDuringDrag=new T.Vector3(),rootDuringDrag=new T.Vector3();
const v=new T.Vector3(),q=new T.Quaternion(),unitY=new T.Vector3(0,1,0);
function material(color,opacity=1){return new T.MeshStandardMaterial({color,roughness:.65,metalness:.2,transparent:opacity<1,opacity,depthWrite:opacity===1});}
const mats={center:material(0xabb9c9),left:material(0x53bdd4),right:material(0xe5bd48),joint:material(0xe6eef7),selected:material(0xffffff),ghost:material(0xa9bccf,.15)};
const jointsGeometry=new T.SphereGeometry(.018,12,8),limbGeometry=new T.CylinderGeometry(1,1,1,12),headGeometry=new T.SphereGeometry(1,24,16);
function segment(a,b,r,mat,group=bodyGroup){const mesh=new T.Mesh(limbGeometry,mat);group.add(mesh);return {a,b,r,mesh};}
function world(n,target=new T.Vector3()){return byName[n].getWorldPosition(target);}
function connect(s){const a=world(s.a),b=world(s.b),d=b.clone().sub(a);s.mesh.position.copy(a).addScaledVector(d,.5);s.mesh.quaternion.setFromUnitVectors(unitY,d.normalize());s.mesh.scale.set(s.r,a.distanceTo(b),s.r);}
let helmet,torso,pelvis,ghostHead,skeletonLines;
function buildRig(){
  nodes=project.bones.map(b=>{const node=new T.Bone();node.name=b.name;node.position.fromArray(b.position);node.quaternion.fromArray(b.quaternion);node.userData.bone=b;return node;});byName={};
  project.bones.forEach((b,i)=>{byName[b.name]=nodes[i];(b.parent<i?nodes[b.parent]:rigGroup).add(nodes[i]);});rigGroup.updateMatrixWorld(true);
  for(const b of project.bones)restWorld[b.name]=nodes[b.index].getWorldQuaternion(new T.Quaternion());
  project.channelNames.forEach((n,i)=>channelIndex[n]=i);
  for(const n of project.channelNames){const mesh=new T.Mesh(jointsGeometry,mats.joint);mesh.userData.name=n;skeletonGroup.add(mesh);markers.push(mesh);}
  const defs=[['hips','spine2',.10],['spine2','chest',.12],['chest','neck',.085],['neck','head',.043],...['l','r'].flatMap(s=>[['chest',s+'_shoulder',.06],[s+'_shoulder',s+'_elbow',.055],[s+'_elbow',s+'_hand',.042],[s+'_hand',s+'_middle_finger1',.035],[s+'_thigh',s+'_knee',.07],[s+'_knee',s+'_foot',.052],[s+'_foot',s+'_ball',.055]])];
  for(const[a,b,r]of defs){const mat=a.startsWith('l_')?mats.left:a.startsWith('r_')?mats.right:mats.center;segments.push(segment(a,b,r,mat));ghostSegments.push(segment(a,b,r,mats.ghost,ghostGroup));}
  helmet=new T.Mesh(headGeometry,material(0xbcc7d5));bodyGroup.add(helmet);ghostHead=new T.Mesh(headGeometry,mats.ghost);ghostGroup.add(ghostHead);
  torso=new T.Mesh(headGeometry,material(0x8595a9));bodyGroup.add(torso);pelvis=new T.Mesh(headGeometry,material(0x5b6d82));bodyGroup.add(pelvis);
  const geo=new T.BufferGeometry();geo.setAttribute('position',new T.Float32BufferAttribute(new Float32Array(project.bones.length*6),3));skeletonLines=new T.LineSegments(geo,new T.LineBasicMaterial({color:0xa7bdd3,transparent:true,opacity:.65,depthTest:false}));skeletonGroup.add(skeletonLines);
}
function current(){return project.actions.find(a=>a.id===actionId);}
function trackKeys(a,n,channel=editChannel){if(channel==='root')return a.rootTranslation||[];return (channel==='translation'?a.translations?.[n]:a.tracks?.[n])||[];}
function setTrackKeys(a,n,keys,channel=editChannel){
  if(channel==='root'){if(keys.length)a.rootTranslation=keys;else delete a.rootTranslation;return;}
  if(channel==='translation'){a.translations??={};if(keys.length)a.translations[n]=keys;else delete a.translations[n];}
  else {if(keys.length)a.tracks[n]=keys;else delete a.tracks[n];}
}
function basePositionsAt(a,t){
  const rest=project.channelNames.map(n=>byName[n].userData.bone.position);
  const f=a.positionFrames;
  if(a.neutral||!f?.length)return rest.map(p=>p.slice());
  const x=Math.max(0,Math.min(f.length-1,t/a.duration*(f.length-1))),i=Math.floor(x),j=Math.min(f.length-1,i+1),w=x-i;
  return f[i][1].map((p,k)=>p.map((v,d)=>v+(f[j][1][k][d]-v)*w));
}
function baseAt(a,t){
  if(a.neutral)return project.channelNames.map(n=>byName[n].userData.bone.quaternion);
  const f=a.frames,x=Math.max(0,Math.min(f.length-1,t/a.duration*(f.length-1))),i=Math.floor(x),j=Math.min(f.length-1,i+1),w=x-i;
  return f[i][1].map((q,k)=>new T.Quaternion().fromArray(q).slerp(new T.Quaternion().fromArray(f[j][1][k]),w).toArray());
}
function offsetPosAt(a,n,t){const keys=a.translations?.[n];let result=new T.Vector3();if(keys?.length){result.fromArray(keys[0].p);let found=false;for(let i=1;i<keys.length;i++)if(t<=keys[i].t){const left=keys[i-1],right=keys[i],w=progress((t-left.t)/(right.t-left.t),left.curve||a.curves?.[n]);result.fromArray(left.p).lerp(new T.Vector3().fromArray(right.p),w);found=true;break;}if(!found&&t>=keys.at(-1).t)result.fromArray(keys.at(-1).p);}return result;}
function rootOffsetAt(a,t){const keys=a.rootTranslation;let result=new T.Vector3();if(keys?.length){result.fromArray(keys[0].p);let found=false;for(let i=1;i<keys.length;i++)if(t<=keys[i].t){const left=keys[i-1],right=keys[i],w=progress((t-left.t)/(right.t-left.t),left.curve);result.fromArray(left.p).lerp(new T.Vector3().fromArray(right.p),w);found=true;break;}if(!found&&t>=keys.at(-1).t)result.fromArray(keys.at(-1).p);}return result;}
function oscillationQuat(a,n,t){const c=a.oscillations?.[n];if(!c)return new T.Quaternion();const axis=new T.Vector3(c.axis==='X'?1:0,c.axis==='Y'?1:0,c.axis==='Z'?1:0);return new T.Quaternion().setFromAxisAngle(axis,oscillator(t,a.duration,c));}
function offsetAt(a,n,t,includeOsc=true){const keys=a.tracks[n];let result=new T.Quaternion();if(keys?.length){result.fromArray(keys[0].q);let found=false;for(let i=1;i<keys.length;i++)if(t<=keys[i].t){const left=keys[i-1],right=keys[i],w=progress((t-left.t)/(right.t-left.t),left.curve||a.curves?.[n]);result.fromArray(left.q).slerp(new T.Quaternion().fromArray(right.q),w);found=true;break;}if(!found&&t>=keys.at(-1).t)result.fromArray(keys.at(-1).q);}if(includeOsc)result.multiply(oscillationQuat(a,n,t));return result;}
const referenceActions=new Map();
function applyGrounding(enabled=current()?.ground){
  groundShift.set(0,0,0);
  if(!enabled||!project.grounding)return;
  const {plane,contacts}=project.grounding;
  rigGroup.updateMatrixWorld(true);
  let low=Infinity;
  for(const [foot,points] of Object.entries(contacts)){
    const node=byName[foot];if(!node)continue;
    for(const point of points){v.fromArray(point);node.localToWorld(v);low=Math.min(low,v.z);}
  }
  const dz=plane-low;
  if(!Number.isFinite(dz)||Math.abs(dz)<1e-9)return;
  const boss=byName.boss,parent=boss.parent;
  const parentQ=parent.getWorldQuaternion(new T.Quaternion()).invert();
  const localDelta=new T.Vector3(0,0,dz).applyQuaternion(parentQ);
  boss.position.add(localDelta);
  groundShift.copy(localDelta);
  rigGroup.updateMatrixWorld(true);
}
function applyRootTranslation(t){
  rootShift.set(0,0,0);
  const offset=rootOffsetAt(current(),t);
  wholeHandle.position.copy(offset);
  if(offset.lengthSq()<1e-16)return;
  const boss=byName.boss,parent=boss.parent;
  const parentQ=parent.getWorldQuaternion(new T.Quaternion()).invert();
  const localDelta=offset.clone().applyQuaternion(parentQ);
  boss.position.add(localDelta);
  rootShift.copy(localDelta);
  rigGroup.updateMatrixWorld(true);
}
function followRootHandle(){
  const offset=wholeHandle.position;
  const parentQ=byName.boss.parent.getWorldQuaternion(new T.Quaternion()).invert();
  const localDelta=offset.clone().applyQuaternion(parentQ);
  byName.boss.position.add(localDelta.clone().sub(rootShift));
  rootShift.copy(localDelta);
  rigGroup.updateMatrixWorld(true);
}
function pose(t,edited=true){
  const action=current(),reference=!edited&&referenceActions.get(action.binding);
  const a=reference||action;
  if(reference)t*=a.duration/action.duration;
  const base=baseAt(a,t),basePos=basePositionsAt(a,t);
  for(let i=0;i<project.channelNames.length;i++){
    const n=project.channelNames[i];
    byName[n].quaternion.fromArray(base[i]);
    byName[n].position.fromArray(basePos[i]);
    if(edited||reference){
      byName[n].quaternion.multiply(offsetAt(a,n,t));
      byName[n].position.add(offsetPosAt(a,n,t));
    }
  }
  rigGroup.updateMatrixWorld(true);
  applyGrounding();
  applyRootTranslation(t);
}
function drawBody(){for(const s of segments)connect(s);helmet.position.copy(world('head')).add(new T.Vector3(0,0,.055));helmet.quaternion.copy(byName.head.getWorldQuaternion(q));helmet.scale.set(.105,.12,.135);torso.position.copy(world('chest')).lerp(world('spine2'),.35);torso.quaternion.setFromUnitVectors(new T.Vector3(0,0,1),world('neck').sub(world('hips')).normalize());torso.scale.set(.20,.12,.19);pelvis.position.copy(world('hips'));pelvis.scale.set(.17,.12,.11);for(const m of markers){m.position.copy(world(m.userData.name));const visible=mainNames.includes(m.userData.name)||m.userData.name===selected;m.visible=visible;m.scale.setScalar(m.userData.name===selected?1.7:1);m.material=m.userData.name===selected?mats.selected:m.userData.name.startsWith('l_')?mats.left:m.userData.name.startsWith('r_')?mats.right:mats.joint;}const points=skeletonLines.geometry.attributes.position;for(const b of project.bones){const i=b.index,end=nodes[i].getWorldPosition(new T.Vector3()),visible=b.name!=='boss'&&(mainNames.includes(b.name)||b.name===selected),p=visible&&b.parent<i?nodes[b.parent].getWorldPosition(new T.Vector3()):end;points.setXYZ(i*2,p.x,p.y,p.z);points.setXYZ(i*2+1,end.x,end.y,end.z);}points.needsUpdate=true;skeletonLines.geometry.computeBoundingSphere();}
function refreshPose(){if(!project)return;const showGhost=$('showGhost').checked&&!$('showGhost').disabled;if(showGhost&&!gizmo.dragging){pose(time,false);for(const s of ghostSegments)connect(s);ghostHead.position.copy(world('head')).add(new T.Vector3(0,0,.055));ghostHead.scale.set(.105,.12,.135);}if(!gizmo.dragging)pose(time);drawBody();skeletonGroup.visible=$('showSkeleton').checked;bodyGroup.visible=$('showBody').checked;ghostGroup.visible=showGhost;}
function snapshot(){return {actions:clone(project.actions),actionId,time,selected};}
function remember(){undo.push(snapshot());if(undo.length>30)undo.shift();redo=[];}
function applySnapshot(s){project.actions=s.actions;actionId=s.actionId;time=s.time;selected=s.selected;refreshUI();selectBone(selected);changed();}
let editRevision=0;
function changed(){protectOriginal();editRevision++;dirty=true;$('saveState').textContent='有修改 · 自动保存中';clearTimeout(autoTimer);autoTimer=setTimeout(()=>save(false),1400);refreshActions();refreshKeys();}
function recordQuat(n,value){const a=current();if($('autoKey').checked){let keys=a.tracks[n]||[{t:0,q:[0,0,0,1]}];const at=Math.max(0,Math.min(a.duration,Math.round(time*10000)/10000));const existing=keys.find(k=>Math.abs(k.t-time)<=.000051);if(existing)existing.q=value.toArray();else keys.push({t:at,q:value.toArray()});a.tracks[n]=keys.sort((a,b)=>a.t-b.t);}else a.tracks[n]=[{t:0,q:value.toArray()}];changed();}
function recordPos(n,value){const a=current();const p=value.toArray().map(x=>Math.max(-10,Math.min(10,x)));if($('autoKey').checked){let keys=a.translations?.[n]||[{t:0,p:[0,0,0]}];const at=Math.max(0,Math.min(a.duration,Math.round(time*10000)/10000));const existing=keys.find(k=>Math.abs(k.t-time)<=.000051);if(existing)existing.p=p;else keys.push({t:at,p});a.translations??={};a.translations[n]=keys.sort((a,b)=>a.t-b.t);}else{a.translations??={};a.translations[n]=[{t:0,p}];}changed();}
function recordRoot(value){const a=current();const p=value.toArray().map(x=>Math.max(-10,Math.min(10,x)));if($('autoKey').checked){let keys=a.rootTranslation||[{t:0,p:[0,0,0]}];const at=Math.max(0,Math.min(a.duration,Math.round(time*10000)/10000));const existing=keys.find(k=>Math.abs(k.t-time)<=.000051);if(existing)existing.p=p;else keys.push({t:at,p});a.rootTranslation=keys.sort((a,b)=>a.t-b.t);}else a.rootTranslation=[{t:0,p}];changed();}
function recordPosition(value){if(editChannel==='root')recordRoot(value);else recordPos(selected,value);}
const axisColors=['x','y','z'];for(const [i,axis]of axisColors.entries()){$('sliders').insertAdjacentHTML('beforeend',`<div class="axis ${axis}"><span>${axis.toUpperCase()}</span><input id="range${i}" aria-label="${axis.toUpperCase()}旋转滑块" type="range" min="-180" max="180" step=".1" value="0"><input id="angle${i}" aria-label="${axis.toUpperCase()}旋转角度" type="number" min="-180" max="180" step=".1" value="0"></div>`);for(const id of ['range'+i,'angle'+i]){$(id).addEventListener(id.startsWith('angle')?'focus':'pointerdown',()=>{playing=false;remember();});$(id).addEventListener('input',()=>{const e=new T.Euler().setFromQuaternion(offsetAt(current(),selected,time,false),'XYZ'),angles=[e.x,e.y,e.z];angles[i]=T.MathUtils.degToRad(Math.max(-180,Math.min(180,Number($(id).value)||0)));recordQuat(selected,new T.Quaternion().setFromEuler(new T.Euler(...angles,'XYZ')));refreshSliders();});}}
const posAxes=['x','y','z'];for(const [i,axis]of posAxes.entries()){$('positionSliders').insertAdjacentHTML('beforeend',`<div class="axis ${axis}"><span>${axis.toUpperCase()}</span><input id="posRange${i}" aria-label="${axis.toUpperCase()}平移滑块（米）" type="range" min="-10" max="10" step=".005" value="0"><input id="posValue${i}" aria-label="${axis.toUpperCase()}平移（米）" type="number" min="-10" max="10" step=".005" value="0"></div>`);for(const id of ['posRange'+i,'posValue'+i]){$(id).addEventListener(id.startsWith('posValue')?'focus':'pointerdown',()=>{playing=false;remember();});$(id).addEventListener('input',()=>{const p=[0,1,2].map(j=>Number($('posValue'+j).value)||0);p[i]=Math.max(-10,Math.min(10,Number($(id).value)||0));recordPosition(new T.Vector3(...p));refreshSliders();});}}
function refreshSliders(){
  if(!project)return;
  const e=new T.Euler().setFromQuaternion(offsetAt(current(),selected,time,false),'XYZ');
  [e.x,e.y,e.z].forEach((x,i)=>{$('range'+i).value=$('angle'+i).value=T.MathUtils.radToDeg(x).toFixed(1);});
  const p=editChannel==='root'?rootOffsetAt(current(),time):offsetPosAt(current(),selected,time);
  [p.x,p.y,p.z].forEach((x,i)=>{$('posRange'+i).value=$('posValue'+i).value=x.toFixed(3);});
}
function setEditChannel(channel){
  editChannel=channel==='root'?'root':channel==='translation'?'translation':'rotation';
  const root=editChannel==='root';
  $('channelRotate').classList.toggle('active',editChannel==='rotation');
  $('channelTranslate').classList.toggle('active',editChannel==='translation');
  $('channelRoot').classList.toggle('active',root);
  $('channelTitle').textContent=root?'整体平移 / 米（世界坐标）':editChannel==='translation'?'局部平移偏移 / 米':'局部旋转偏移';
  $('sliders').classList.toggle('hidden',editChannel!=='rotation');
  $('positionSliders').classList.toggle('hidden',editChannel==='rotation');
  $('curvesPanel').classList.toggle('hidden',root);
  $('search').disabled=root;$('boneSelect').disabled=root;$('mirror').disabled=root;$('resetBone').disabled=root;
  gizmo.setMode(editChannel==='rotation'?'rotate':'translate');
  if(root){
    $('boneTitle').textContent='整体平移';
    $('boneTechnical').textContent='全体骨骼 · 世界坐标';
    gizmo.attach(wholeHandle);
  }else{
    $('boneTitle').textContent=label(selected);
    $('boneTechnical').textContent=selected;
    gizmo.attach(byName[selected]);
  }
  refreshSliders();refreshKeys();
}
$('channelRotate').onclick=()=>{playing=false;setEditChannel('rotation');};
$('channelTranslate').onclick=()=>{playing=false;setEditChannel('translation');};
$('channelRoot').onclick=()=>{playing=false;setEditChannel('root');};
function selectBone(n){
  if(!byName[n]||channelIndex[n]===undefined)return;
  selected=n;$('boneSelect').value=n;
  if(editChannel==='root'){
    $('boneTitle').textContent='整体平移';$('boneTechnical').textContent='全体骨骼 · 世界坐标';
    gizmo.attach(wholeHandle);
  }else{
    $('boneTitle').textContent=label(n);$('boneTechnical').textContent=n;
    gizmo.attach(byName[n]);
  }
  refreshSliders();refreshKeys();refreshCurveUI();
}
function refreshBones(){const search=$('search').value.toLowerCase();$('boneSelect').replaceChildren();const sorted=[...project.channelNames].sort((a,b)=>Number(!mainNames.includes(a))-Number(!mainNames.includes(b)));for(const n of sorted){if(!`${label(n)} ${n}`.toLowerCase().includes(search))continue;const opt=new Option(label(n),n);$('boneSelect').add(opt);}if([...$('boneSelect').options].some(o=>o.value===selected))$('boneSelect').value=selected;$('boneCount').textContent=project.channelNames.length;}
function editedCount(a){return new Set([...Object.keys(a.tracks),...Object.keys(a.translations||{}),...(a.rootTranslation?.length?['rootTranslation']:[]),...Object.keys(a.curves||{}),...Object.keys(a.oscillations||{})]).size;}
function refreshActions(){updateDeck();$('actions').replaceChildren();for(const a of project.actions){const button=document.createElement('button');button.className='actionitem'+(a.id===actionId?' selected':'');const icon=document.createElement('span');icon.className='icon';icon.textContent=a.slot?String(a.slot).padStart(2,'0'):'·';const content=document.createElement('span');content.className='name';content.textContent=a.name;const small=document.createElement('small');small.textContent=`${a.duration.toFixed(2)} s${defaults.has(a.id)?" · 默认":""}`;content.append(small);button.append(icon,content);button.onclick=()=>{playing=false;actionId=a.id;$('autoKey').checked=true;time=0;refreshUI();selectBone(selected);};$('actions').append(button);
}$('libraryCount').textContent=project.actions.length;$('actionCount').textContent=project.actions.filter(a=>a.slot).length+' / 9';$('modifiedBadge').textContent=defaults.has(actionId)?'默认动作':'自定义';}
function refreshKeys(){if(!project)return;populateKeys();refreshCurveUI();const a=current(),keys=trackKeys(a,selected),channel=editChannel==='root'?'整体平移':editChannel==='translation'?'平移':'旋转',joint=editChannel==='root'?'整体':label(selected);$('keys').replaceChildren();for(const key of keys){const b=document.createElement('button');b.className='key';b.textContent='◆';b.title=`${joint} · ${channel} · ${key.t.toFixed(3)} s`;b.style.left=(key.t/a.duration*100)+'%';b.onclick=()=>jumpKey(key);$('keys').append(b);}markKey();$('trackInfo').textContent=`${joint} · ${channel} · ${keys.length} 个关键帧${!$('autoKey').checked?' · 整段调整':''}`;}
function refreshTime(){if(!playing)markKey();$('time').max=current().duration;$('time').value=time;$('timeText').textContent=`${time.toFixed(3)} / ${current().duration.toFixed(3)} s`;$('play').textContent=playing?'Ⅱ':'▶';}
function refreshUI(){refreshActions();const a=current();$('actionTitle').textContent=a.name;$('actionName').value=a.name;$('duration').value=a.duration;$('ground').checked=a.ground!==false;refreshSlots(project.actions,a);$('ruler').replaceChildren();for(let i=0;i<=10;i++){const span=document.createElement('span');span.textContent=(a.duration*i/10).toFixed(2);$('ruler').append(span);}refreshTime();refreshBones();refreshSliders();refreshKeys();}
gizmo.addEventListener('dragging-changed',e=>{orbit.enabled=!e.value;});
gizmo.addEventListener('mouseDown',()=>{playing=false;remember();baseDuringDrag=new T.Quaternion().fromArray(baseAt(current(),time)[channelIndex[selected]]);baseDuringDragPos=new T.Vector3().fromArray(basePositionsAt(current(),time)[channelIndex[selected]]);groundDuringDrag.copy(groundShift);rootDuringDrag.copy(rootShift);});
gizmo.addEventListener('objectChange',()=>{
  if(!gizmo.dragging)return;
  if(editChannel==='root'){
    recordRoot(wholeHandle.position.clone());
    followRootHandle();
  }else if(editChannel==='rotation'&&baseDuringDrag){
    recordQuat(selected,baseDuringDrag.clone().invert().multiply(byName[selected].quaternion).multiply(oscillationQuat(current(),selected,time).invert()));
  }else if(editChannel==='translation'&&baseDuringDragPos){
    const raw=byName[selected].position.clone().sub(baseDuringDragPos);
    if(selected==='boss')raw.sub(groundDuringDrag);
    if(selected==='boss')raw.sub(rootDuringDrag);
    recordPos(selected,raw);
  }
  refreshSliders();
});
const ray=new T.Raycaster(),pointer=new T.Vector2();let down;
renderer.domElement.addEventListener('pointerdown',e=>down=[e.clientX,e.clientY]);renderer.domElement.addEventListener('pointerup',e=>{if(!down||Math.hypot(e.clientX-down[0],e.clientY-down[1])>4||gizmo.axis||e.button!==0)return;const r=renderer.domElement.getBoundingClientRect();pointer.set((e.clientX-r.left)/r.width*2-1,-(e.clientY-r.top)/r.height*2+1);ray.setFromCamera(pointer,camera);const hit=ray.intersectObjects(markers.filter(m=>m.visible))[0];if(hit)selectBone(hit.object.userData.name);});
function setView(which){const target=orbit.target;const positions={front:[0,4.8,1.4],back:[0,-4.8,1.4],side:[4.8,0,1.4],perspective:[3.1,4.4,2.4]};camera.position.fromArray(positions[which]);orbit.target.set(0,0,.95);orbit.update();document.querySelectorAll('[data-view]').forEach(b=>b.classList.toggle('active',b.dataset.view===which));}
document.querySelectorAll('[data-view]').forEach(b=>b.onclick=()=>setView(b.dataset.view));$('frame').onclick=()=>setView('perspective');$('localSpace').onchange=()=>gizmo.setSpace($('localSpace').checked?'local':'world');$('boneSelect').onchange=()=>selectBone($('boneSelect').value);$('search').oninput=refreshBones;
$('play').onclick=()=>{playing=!playing;refreshTime();};$('start').onclick=()=>{time=0;playing=false;refreshTime();refreshSliders();};$('time').oninput=()=>{playing=false;time=Number($('time').value);refreshTime();refreshSliders();};$('autoKey').onchange=refreshKeys;
$('addKey').onclick=()=>{playing=false;remember();const was=$('autoKey').checked;$('autoKey').checked=true;if(editChannel==='root')recordRoot(rootOffsetAt(current(),time));else if(editChannel==='translation')recordPos(selected,offsetPosAt(current(),selected,time));else recordQuat(selected,offsetAt(current(),selected,time,false));$('autoKey').checked=was;};$('deleteKey').onclick=()=>{const a=current(),keys=trackKeys(a,selected);if(!keys.length)return;const i=keyIndex();if(i<0)return toast('请先选中关键帧');playing=false;remember();setTrackKeys(a,selected,keys.filter((_,j)=>j!==i));changed();refreshSliders();};
$('zero').onclick=()=>{remember();if(editChannel==='root')recordRoot(new T.Vector3());else if(editChannel==='translation')recordPos(selected,new T.Vector3());else recordQuat(selected,new T.Quaternion());refreshSliders();};$('resetBone').onclick=()=>{remember();delete current().tracks[selected];if(current().translations)delete current().translations[selected];if(current().curves)delete current().curves[selected];if(current().oscillations)delete current().oscillations[selected];changed();refreshSliders();};$('resetAction').onclick=()=>{if(confirm(tr('还原当前动作的全部旋转和平移修改？'))){remember();current().tracks={};current().translations={};current().rootTranslation=[];current().curves={};current().oscillations={};changed();refreshSliders();}};
$('ground').onchange=()=>{remember();current().ground=$('ground').checked;changed();};
$('mirror').onclick=()=>{const side=selected.startsWith('l_')?'r_':selected.startsWith('r_')?'l_':null;if(!side)return toast('请选择左侧或右侧关节');const target=side+selected.slice(2);if(!byName[target])return;remember();const keys=current().tracks[selected]||[{t:0,q:[0,0,0,1]}];current().tracks[target]=keys.map(k=>{const rest=restWorld[selected],dest=restWorld[target],d=rest.clone().multiply(new T.Quaternion().fromArray(k.q)).multiply(rest.clone().invert());d.set(d.x,-d.y,-d.z,d.w);const result=dest.clone().invert().multiply(d).multiply(dest);return {t:k.t,q:result.toArray()};});changed();toast('已复制到 '+label(target));};
$('undo').onclick=()=>{if(!undo.length)return;redo.push(snapshot());applySnapshot(undo.pop());};$('redo').onclick=()=>{if(!redo.length)return;undo.push(snapshot());applySnapshot(redo.pop());};
$('actionName').onfocus=()=>{playing=false;remember()};
$('actionName').oninput=()=>{
  const name=$('actionName').value.trim()||'未命名动作';
  current().name=name;changed();$('actionTitle').textContent=name;refreshSlots(project.actions,current());
};
$('actionName').onblur=()=>{$('actionName').value=current().name};
$('actionName').onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)e.target.blur()};
$('duration').onchange=()=>{const value=Math.max(.05,Math.min(30,Number($('duration').value)||2));remember();const a=current(),ratio=value/a.duration;for(const keys of Object.values(a.tracks))for(const k of keys)k.t*=ratio;for(const keys of Object.values(a.translations||{}))for(const k of keys)k.t*=ratio;for(const k of a.rootTranslation||[])k.t*=ratio;if(!a.neutral)a.sourceRate/=ratio;a.duration=value;time=Math.min(time,value);changed();refreshUI();};
        $('binding').onchange=()=>{
          assignSlot(project.actions,current(),Number($('binding').value),remember,changed,refreshUI);
        };
    function duplicate(name,neutral=false){remember();const a=clone(current());a.id=crypto.randomUUID();a.name=name;a.binding='';a.slot=0;delete a.capture;if(neutral){a.neutral=true;a.tracks={};a.translations={};a.rootTranslation=[];a.curves={};a.oscillations={};a.duration=2;a.sourceStart=0;a.sourceRate=1;}project.actions.push(a);actionId=a.id;time=0;changed();refreshUI();selectBone(selected);}
$('duplicate').onclick=()=>duplicate(current().name+' 副本');$('newAction').onclick=()=>$('newDialog').showModal();$('cancelNew').onclick=()=>$('newDialog').close();$('confirmNew').onclick=()=>{duplicate($('newName').value.trim()||'新动作',$('newBase').value==='rest');$('newDialog').close();};
function removeMotion(id){
  if(project.actions.length<2)return toast(tr('请至少保留一个动作'));
  const idx=project.actions.findIndex(a=>a.id===id);
  if(idx<0)return;if(defaults.has(id))return toast('默认动作保留在库里，可用其他动作替换槽位');
  const item=project.actions[idx];
  const note=item.slot?'删除后需要补齐该槽位。':'';
  if(!confirm(item.name+'\n'+tr('删除这个动作？可通过撤销恢复。')+(note?'\n'+note:'')))return;
  remember();playing=false;
  project.actions.splice(idx,1);
  if(id===actionId){actionId=project.actions[Math.min(idx,project.actions.length-1)].id;time=0}
  changed();refreshUI();selectBone(selected);
}
$('deleteAction').onclick=()=>removeMotion(actionId);

function toast(message,error=false){$('toast').textContent=message;$('toast').className='visible'+(error?' error':'');clearTimeout(toast.timer);toast.timer=setTimeout(()=>$('toast').className='',6500);}
async function post(endpoint,extra={}){const response=await fetch('/api/'+endpoint,{method:'POST',headers:{'Content-Type':'application/json','X-Editor-Token':token},body:JSON.stringify({project,...extra})});const result=await response.json();if(!response.ok)throw Error(result.error||'操作失败');return result;}
async function save(notify=true){
  clearTimeout(autoTimer);
  if(saving){await saving;if(!dirty)return;}
  const revision=editRevision;
  saving=post(saveEndpoint).then(()=>{
    if(revision===editRevision){dirty=false;$('saveState').textContent='已保存到本机';}
    else autoTimer=setTimeout(()=>save(false),500);
    if(notify)toast('工程已保存');
  }).catch(e=>{$('saveState').textContent='保存失败';toast(e.message,true);})
    .finally(()=>{saving=false;});
  await saving;
}
$('save').onclick=()=>save();$('export').onclick=()=>$('exportMenu').classList.toggle('hidden');document.addEventListener('pointerdown',e=>{if(!e.target.closest('.toolbar'))$('exportMenu').classList.add('hidden');});
function download(data,name,type='application/octet-stream'){const blob=data instanceof Blob?data:new Blob([data],{type});const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),5000);}
$('exportProject').onclick=()=>{download(JSON.stringify(project,null,2),'EmoteDeck.json','application/json');$('exportMenu').classList.add('hidden');};
for(const [id,endpoint]of [['exportNative','animation'],['mdlPackage','mdl-package'],...($('combined')?[['combined','combined']]:[])])$(id).onclick=async()=>{$(id).disabled=true;toast('正在生成，请稍候…');try{const result=await post(endpoint,{action:actionId});const a=document.createElement('a');a.href=result.url;a.download='';a.click();toast('已生成：\n'+result.path);$('exportMenu').classList.add('hidden');}catch(e){toast(e.message,true);}finally{$(id).disabled=false;}};
function exportCharacter(){
  const root=new T.Group(),rig=rigGroup.clone(true);root.add(rig);
  const bones=[];rig.traverse(node=>{if(node.isBone)bones.push(node);});
  const map=Object.fromEntries(bones.map((b,i)=>[b.name,{bone:b,index:i}]));
  for(const b of project.bones){map[b.name].bone.position.fromArray(b.position);map[b.name].bone.quaternion.fromArray(b.quaternion);}
  root.updateMatrixWorld(true);const geometries=[];
  function skin(geometry,name,color){geometry=geometry.toNonIndexed();const count=geometry.attributes.position.count,indices=new Uint16Array(count*4),weights=new Float32Array(count*4),colors=new Float32Array(count*3),c=new T.Color(color);for(let i=0;i<count;i++){indices[i*4]=map[name].index;weights[i*4]=1;colors.set([c.r,c.g,c.b],i*3);}geometry.setAttribute('skinIndex',new T.Uint16BufferAttribute(indices,4));geometry.setAttribute('skinWeight',new T.Float32BufferAttribute(weights,4));geometry.setAttribute('color',new T.Float32BufferAttribute(colors,3));geometries.push(geometry);}
  for(const segment of segments){const a=map[segment.a].bone.getWorldPosition(new T.Vector3()),b=map[segment.b].bone.getWorldPosition(new T.Vector3()),d=b.clone().sub(a),matrix=new T.Matrix4().compose(a.clone().addScaledVector(d,.5),new T.Quaternion().setFromUnitVectors(unitY,d.clone().normalize()),new T.Vector3(segment.r,d.length(),segment.r));const geo=new T.CylinderGeometry(1,1,1,12);geo.applyMatrix4(matrix);skin(geo,segment.a,segment.a.startsWith('l_')?0x53bdd4:segment.a.startsWith('r_')?0xe5bd48:0xabb9c9);}
  const head=new T.SphereGeometry(1,20,12);head.scale(.105,.12,.135);const position=map.head.bone.getWorldPosition(new T.Vector3()).add(new T.Vector3(0,0,.055));head.translate(position.x,position.y,position.z);skin(head,'head',0xbcc7d5);
  const mesh=new T.SkinnedMesh(mergeGeometries(geometries),new T.MeshStandardMaterial({vertexColors:true,roughness:.7}));mesh.name='Preview_Mannequin';root.add(mesh);mesh.bind(new T.Skeleton(bones));return root;
}
$('exportGLB').onclick=async()=>{playing=false;const a=current(),times=Array.from({length:Math.max(2,Math.ceil(a.duration*60)+1)},(_,i)=>Math.min(a.duration,i/60));times[times.length-1]=a.duration;const names=project.channelNames,positions=names.map(()=>[]),rotations=names.map(()=>[]);for(const t of times){pose(t);for(let i=0;i<names.length;i++){const bone=byName[names[i]];positions[i].push(...bone.position.toArray());rotations[i].push(...bone.quaternion.toArray());}}const tracks=[];for(let i=0;i<names.length;i++){tracks.push(new T.VectorKeyframeTrack(names[i]+'.position',times,positions[i]));tracks.push(new T.QuaternionKeyframeTrack(names[i]+'.quaternion',times,rotations[i]));}const animation=new T.AnimationClip(a.name,a.duration,tracks);pose(0);try{const result=await new GLTFExporter().parseAsync(exportCharacter(),{binary:true,onlyVisible:false,animations:[animation]});download(result,'motion.glb');toast('GLB 已导出，包含骨架、旋转与平移轨道');}catch(e){toast(e.message,true);}refreshPose();$('exportMenu').classList.add('hidden');};
$('importProject').onchange=async()=>{const file=$('importProject').files[0];if(!file)return;try{if(file.name.endsWith('.animation')){const result=await importClip(file);remember();result.action.slot=0;project.actions.push(result.action);actionId=result.action.id;time=0;changed();refreshUI();toast('原生动画已导入');return;}const incoming=JSON.parse(await file.text());if(incoming.rigSignature!==project.rigSignature)throw Error('工程骨架不匹配');
clearTimeout(autoTimer);
if(saving)await saving;
await post(saveEndpoint,{project:incoming});
project=await loadProject();mergeDefaults();dirty=false;playing=false;actionId=(project.actions.find(a=>a.slot===1)||project.actions[0]).id;time=0;undo=[];redo=[];refreshUI();selectBone(selected);toast('工程已导入并保存');}catch(e){toast(e.message,true);}finally{$('importProject').value='';}};
$('restore').onclick=()=>{
  if(!confirm('恢复九个默认槽位？自定义动作会保留在备选动作库中。'))return;
  remember();playing=false;time=0;
  for(const a of project.actions)a.slot=defaults.get(a.id)?.slot||0;
  actionId=project.actions.find(a=>a.slot===1).id;changed();refreshUI();selectBone(selected);
};
document.addEventListener('keydown',e=>{if(document.querySelector('dialog[open]'))return;const input=/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName);if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='s'){e.preventDefault();save();}if(input)return;if(e.code==='Space'){e.preventDefault();$('play').click();}if(e.key.toLowerCase()==='k')$('addKey').click();if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'){e.preventDefault();$(e.shiftKey?'redo':'undo').click();}});
new ResizeObserver(()=>{const w=view.clientWidth,h=view.clientHeight;renderer.setSize(w,h);camera.aspect=w/h;camera.updateProjectionMatrix();}).observe(view);
let last=performance.now(),lastUI=0;function animate(now){requestAnimationFrame(animate);const dt=Math.min(.05,(now-last)/1000);last=now;if(document.hidden||$('take')?.open||$('live')?.open)return;if(project){if(playing){time+=dt*Number($('speed').value);if(time>current().duration){if($('loop').checked)time%=current().duration;else{time=current().duration;playing=false;}}if(now-lastUI>40){refreshTime();refreshSliders();lastUI=now;}}refreshPose();}orbit.update();renderer.render(scene,camera);}requestAnimationFrame(animate);

const curveNames={linear:'线性',sine:'正弦缓入缓出',smooth:'平滑三次',smoother:'平滑五次',ease_in:'加速',ease_out:'减速',bezier:'自定义贝塞尔',wave:'正弦波形'};
const curveWidgets={};
function createCurveControls(prefix,container,onchange){
 const wrap=$(container);wrap.classList.add('curveparameters');const select=document.createElement('select');select.id=prefix+'Type';select.setAttribute('aria-label',prefix==='track'?'轨道曲线类型':'切换曲线类型');for(const [id,name]of Object.entries(curveNames))select.add(new Option(name,id));wrap.append(select);
 const fields={};for(const [key,label,lo,hi,step]of [['amplitude','波形幅度',0,1,.01],['frequency','波形周期',0,10,.1],['phase','波形相位 / °',-360,360,1],['x1','贝塞尔 X1',0,1,.01],['y1','贝塞尔 Y1',0,1,.01],['x2','贝塞尔 X2',0,1,.01],['y2','贝塞尔 Y2',0,1,.01]]){const row=document.createElement('label');row.textContent=label;const input=document.createElement('input');input.id=prefix+key;input.type='number';input.min=lo;input.max=hi;input.step=step;row.append(input);wrap.append(row);fields[key]={row,input};input.onchange=()=>onchange(read());}
 function visibility(){for(const [key,f]of Object.entries(fields))f.row.hidden=select.value==='wave'?!['amplitude','frequency','phase'].includes(key):select.value==='bezier'?!['x1','y1','x2','y2'].includes(key):true;}
 function read(){const c={type:select.value};for(const [key,f]of Object.entries(fields)){const v=Number(f.input.value);c[key]=Math.max(Number(f.input.min),Math.min(Number(f.input.max),Number.isFinite(v)?v:curveDefaults[key]));}return c;}
 select.onchange=()=>{visibility();onchange(read());};curveWidgets[prefix]={set(c={}){c={...curveDefaults,...c};select.value=c.type;for(const [key,f]of Object.entries(fields))f.input.value=c[key];visibility();}};
}
function outgoingKey(){const keys=trackKeys(current(),selected);if(keys.length<2)return null;let index=0;while(index+1<keys.length&&keys[index+1].t<=time+.00001)index++;return keys[Math.min(index,keys.length-2)];}
function trackCurve(){return $('curveScope').value==='segment'?outgoingKey()?.curve||current().curves?.[selected]:current().curves?.[selected];}
function drawCurve(id,c){const canvas=$(id),ctx=canvas.getContext('2d'),w=canvas.width,h=canvas.height;ctx.clearRect(0,0,w,h);ctx.strokeStyle='#45556c';ctx.beginPath();ctx.moveTo(8,h-8);ctx.lineTo(w-8,h-8);ctx.moveTo(8,h-8);ctx.lineTo(8,8);ctx.stroke();ctx.strokeStyle='#e9cc52';ctx.lineWidth=2;ctx.beginPath();for(let i=0;i<=150;i++){const x=8+(w-16)*i/150,y=h-8-(h-16)*progress(i/150,c);i?ctx.lineTo(x,y):ctx.moveTo(x,y);}ctx.stroke();}
function refreshCurveUI(){if(!project||!curveWidgets.track)return;curveWidgets.track.set(trackCurve());const c=current().oscillations?.[selected]||{axis:'X',amplitude:0,frequency:.5,phase:0,envelope:false};for(const name of ['Axis','Amplitude','Frequency','Phase'])$('osc'+name).value=c[name.toLowerCase()];$('oscEnvelope').checked=c.envelope;drawCurve('trackCurveCanvas',trackCurve());}
createCurveControls('track','trackCurveFields',c=>{if(!project)return;const key=$('curveScope').value==='segment'?outgoingKey():null;if($('curveScope').value==='segment'&&!key){refreshCurveUI();return toast('请先添加两个关键帧');}remember();if(key)key.curve=c;else{current().curves??={};current().curves[selected]=c;}changed();});
$('curveScope').onchange=refreshCurveUI;
for(const name of ['Axis','Amplitude','Frequency','Phase','Envelope'])$('osc'+name).onchange=()=>{remember();const c={axis:$('oscAxis').value,amplitude:Math.max(0,Math.min(90,Number($('oscAmplitude').value)||0)),frequency:Math.max(0,Math.min(10,Number($('oscFrequency').value)||0)),phase:Math.max(-360,Math.min(360,Number($('oscPhase').value)||0)),envelope:$('oscEnvelope').checked};current().oscillations??={};if(c.amplitude)current().oscillations[selected]=c;else delete current().oscillations[selected];changed();};

function addCaptured(action){
  if(project.actions.length>=128){toast(tr('动作库已满'),true);return false}
  remember();action.slot=0;action.body=action.capture?.mode==='upper'?'upper':'full';project.actions.push(action);actionId=action.id;time=0;playing=false;
  $('autoKey').checked=true;$('search').value='';changed();refreshUI();selectBone('r_shoulder');
  $('actions').lastElementChild?.scrollIntoView({block:'nearest'});
  toast(tr('动捕已添加，自动关键帧已开启'));return true;
}
function showLivePose(target,pose,upper){
  drawLivePose(target,pose,upper,{project,byName,rigGroup,applyGrounding,drawBody,gizmo,ghostGroup,skeletonGroup,bodyGroup,renderer,scene});
}
setupCapture(()=>project&&token,()=>{playing=false;refreshTime()},addCaptured,showLivePose);

try{token=(await(await fetch('/api/session')).json()).token;const initial=await (await fetch('/api/default')).json();
for(const a of initial.actions)if(a.slot)defaults.set(a.id,a);
project=await loadProject();mergeDefaults();actionId=(project.actions.find(a=>a.slot===1)||project.actions[0]).id;buildRig();selected='r_shoulder';refreshUI();selectBone(selected);$('saveState').textContent='已载入九宫格';}catch(e){toast('载入失败：'+tr(e.message),true);$('saveState').textContent='载入失败';console.error(e);}

async function importClip(file){
  const r=await fetch('/api/clip?name='+encodeURIComponent(file.name.slice(0,-10)),{method:'POST',body:file,headers:{'X-Editor-Token':token,'Content-Type':'application/octet-stream'}});
  const result=await r.json();if(!r.ok)throw Error(result.error);return result;
}
