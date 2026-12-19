from release_runtime import *
import deck, tempfile,json
sky=deck.SKY
e=r/'app/EmoteDeck'
for f in 'deck.py routes.py studio.py defaults.json emotes.lua emotes.html controls.js capture.js live.js live_preview.js live_pose.py live_worker.py emotes.js studio.js take01-library.json README.md'.split():cp(f,'app/EmoteDeck/'+f)
for f in '''build.py build_mdl3.py build_animation_rebase.py build_engine_port.py native_assets.py native_motion.py mdl_graph.py mdl_clip_time.py tuning.py motion_curves.py retarget_clips.py VERSION settings.json effect_catalog.json tests/fixtures/avatar-rig.json vendor/HD2Runtime/scripts/hd2_game_data.py editor/server.py editor/capture_worker.py editor/mocap.py editor/i18n.js editor/curves.js editor/style.css editor/mocap.js editor/base_assets/levitation.animation dependencies/mocap'''.split():cp(sky/f,'app/SkyHop/'+f)
for f in 'LICENSE build/three.module.js build/three.core.js examples/jsm/controls/OrbitControls.js examples/jsm/controls/TransformControls.js examples/jsm/exporters/GLTFExporter.js examples/jsm/utils/BufferGeometryUtils.js'.split():
 path='editor/node_modules/three/'+f
 cp(sky/path,'app/SkyHop/'+path)
f='player-0x18dead01056b72e9.bin'
cp(deck.na.DIAG/f,'mod-tools/diagnostics/'+f)
def change(p,a,b):
 s=p.read_text('utf8');assert a in s,a;p.write_text(s.replace(a,b),'utf8')
change(e/'emotes.html','id="quick"','id="quick" hidden style="display:none"')
change(e/'studio.py',"'/api/combined','/api/quick'","'/api/combined',")
change(e/'studio.py','18769','18779')
change(e/'../SkyHop/editor/mocap.py',"ROOT/'build/mocap-env/Scripts/python.exe'","ROOT.parents[1]/'runtime/python.exe'")
change(e/'../SkyHop/editor/capture_worker.py','import av',"sys.path.insert(0,str(Path(sys.executable).parent/'capture'))\nimport av")
(r/'Start-EmoteDeck.cmd').write_text('@echo off\ncd /d "%~dp0"\n"runtime\\python.exe" -I -B -X utf8 app\\EmoteDeck\\studio.py --open\nif errorlevel 1 pause\n')
(e/'portable.py').write_text('''import json,deck
from retarget_clips import Retargeter
def template(combined):
    data=json.loads((deck.ROOT/'template.json').read_bytes())
    raw=(deck.ROOT/('joint.bin' if combined else 'solo.bin')).read_bytes()
    assert deck.reb.digest(raw)==data['hashes'][int(combined)]
    items=deck.read_patch(raw)
    rig=Retargeter(deck.lab.NAMES,data['names'],(deck.ROOT/'reference.bin').read_bytes())
    return (items.pop(deck.reb.GRAPH),data['names'],rig,data['checks']),items,data['joint'] if combined else None
''')
if not (e/'template.json').exists():
 inputs=deck.reb.current_inputs()
 base,names,rig,checks=inputs
 with tempfile.TemporaryDirectory() as tmp:joint,extra,info=deck.skyhop_resources(inputs,Path(tmp))
 hashes=[]
 for name,graph,extras in [('solo',base,{}),('joint',joint,extra)]:
  raw=deck.reb.archive([(*deck.reb.GRAPH,graph)]+[(*k,v) for k,v in extras.items()])
  (e/(name+'.bin')).write_bytes(raw);hashes.append(deck.reb.digest(raw))
 (e/'reference.bin').write_bytes(deck.clip(deck.default_project()['actions'][0],rig))
 (e/'template.json').write_bytes(deck.encoded(dict(names=names,checks=checks,joint=info,hashes=hashes)))
cp('README.md','README.md')
