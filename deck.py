"""Build EmoteDeck as an Arsenal package using the local Motion Lab toolchain."""
import argparse
import copy
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import uuid
import zipfile

ROOT = Path(__file__).resolve().parent
SKY = ROOT.parent/'SkyHop'
sys.path[:0] = [str(SKY),str(SKY/'editor')]
import build_mdl3 as sky
from editor import server as lab
from lupa.lua51 import LuaRuntime
from retarget_clips import streams
import routes

reb, na, legacy = sky.reb, sky.na, sky.legacy
VERSION = '1.2.0'
FLOW = SKY/'editor/projects/flow-autosave.json'
DIST = ROOT/'dist'
ASSET = sky.ASSET
encoded = sky.encoded


def flow():
    path = FLOW if FLOW.is_file() else lab.FLOW_TEMPLATE
    return json.loads(path.read_bytes())


def default_project():
    actions=json.loads((ROOT/'defaults.json').read_bytes())
    if [a['slot'] for a in actions]!=list(range(1,routes.SLOTS+1)):
        raise ValueError('默认分配必须按顺序包含九个动作')
    # Copy only an existing solved take, never the input recording.
    source=ROOT/'take01-library.json'
    take=json.loads(source.read_bytes()) if source.exists() else None
    if take:
        take.update(slot=0,binding='')
        actions.append(take)
    for action in actions:
        action.setdefault('ground',True)
    return lab.validate(dict(format='skyhop-motion-project',version=1,rigSignature=lab.SIGNATURE,
                       name='EmoteDeck · 表情工作台',bones=lab.rest_bones(),channelNames=lab.NAMES,
                       actions=actions,notes='表情按槽位 1–9 导出。每个表情独立选择全身或仅上身。'))


def bound(project):
    selected = {}
    for a in project['actions']:
        slot = a.get('slot',0)
        if not slot:
            continue
        if type(slot)!=int or not 1<=slot<=routes.SLOTS or slot in selected:
            raise ValueError(f'表情槽位冲突或越界 {slot}')
        if a.get('binding'):
            raise ValueError('请使用表情槽位绑定')
        if not isinstance(a.get('name'),str) or not a['name'].strip():
            raise ValueError('请填写表情名称')
        if a['duration']<.4:
            raise ValueError('表情时长最少 0.4 秒，需留出淡入和淡出时间')
        selected[slot]=a
    missing = sorted(set(range(1,routes.SLOTS+1))-selected.keys())
    if missing:
        raise ValueError('请补齐表情槽位 '+', '.join(map(str,missing)))
    return [selected[i+1] for i in range(routes.SLOTS)]


def read_patch(data):
    magic,types,count=struct.unpack_from('<III',data)
    assert magic==0xf0000011 and struct.unpack_from('<Q',data,32)[0]==len(data)
    out={}
    for i in range(count):
        p=72+32*types+80*i
        key=struct.unpack_from('<QQ',data,p)
        offset=struct.unpack_from('<Q',data,p+16)[0]
        size=na.u(data,p+56)
        assert key not in out and offset%16==0 and offset+size<=len(data)
        out[key]=data[offset:offset+size]
    return out


def skyhop_resources(inputs, folder, sky_project=None):
    # Build the same 11 bindings as Motion Lab, with the currently saved Flow edits.
    file=folder/'flow.zip'
    project=sky_project or flow()
    if set(sky.bindings(project))!=set(lab.LABELS):
        raise ValueError('SkyHop Flow 的 11 个动作需要先补齐')
    report=sky.compile_project(project,file,variant='Flow + EmoteDeck',inputs=inputs)
    with zipfile.ZipFile(file) as z:
        resources=read_patch(z.read(ASSET))
    graph=resources.pop(reb.GRAPH)
    assert len(resources)==12 and reb.digest(graph)==report['output_graph']
    return graph,resources,dict(version=report['script']['version'],clips=report['clips'],
                                graph=report['output_graph'],project=report['project_sha256'])


def script(acts,first):
    def short_name(name):
        return ''.join(ch for ch in name if ch.isprintable()).strip()[:10] or '动作'
    config=dict(version=VERSION,build=reb.BUILD,key=sky.KEY,first=first,
                labels=[short_name(a['name']) for a in acts],
                times=[a['duration'] for a in acts],events=routes.PLAY,stop=routes.STOP,
                sync=list(routes.SYNC_EVENT_NAMES))
    code=('-- HD2-Addon: '+routes.OWNER+'\nlocal DECK='+sky.tuning.lua(config)+'\n'
          +(ROOT/'emotes.lua').read_text('utf-8')).encode()
    vm=LuaRuntime(register_eval=False,register_builtins=False)
    module=vm.execute(code)
    for name in ('on_enable','on_update','on_disable','on_shutdown'):
        assert callable(module[name]), name
    return struct.pack('<II',len(code),2)+code,config


def clip(action,rig):
    raw=lab.bake(action)
    data=rig.convert(raw)
    parsed=streams(data,91)
    assert parsed[0][1:]==parsed[1][1:]
    for header,poses,keys in parsed:
        assert abs(struct.unpack_from('<f',header,8)[0]-action['duration'])<1e-5
        assert all(b!=rig.slot and c in (2,3) for b,c in keys)
        assert sum(c==3 for _,c in keys)==90
        assert all(v[-1][0]==round(action['duration']*1000) for v in keys.values())
    return data


def package(combined=False):
    return DIST/('EmoteDeck'+('-SkyHop-Flow' if combined else '')+f'-{VERSION}-{reb.BUILD}.zip')


def compile_project(project,dest,combined=False,*,inputs=None,clips=None,sky_project=None):
    project=copy.deepcopy(project)
    for action in project.get('actions',[]):
        action.setdefault('ground',True)
    project=lab.validate(project)
    selected=bound(project)
    portable=(ROOT/'portable.py').exists()
    if portable:
        from portable import template
        inputs,extras,other=template(combined)
    else:
        inputs=inputs or reb.current_inputs()
        extras={}
        other=None
    base,names,rig,checks=inputs
    dest=Path(dest)
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        if combined and not portable:
            base,extras,other=skyhop_resources(inputs,Path(temp),sky_project)
        graph,first=routes.build(base,names,[a.get('body','full') for a in selected])
        payload,config=script(selected,first)
        items=[(legacy.resource_hash(routes.OWNER),legacy.LUA_TYPE,payload)]
        for (res,typ),data in extras.items():
            if typ==legacy.LUA_TYPE:
                items.append((res,typ,data))
        items.append((*reb.GRAPH,graph))
        for (res,typ),data in extras.items():
            if typ==na.ANIM_TYPE:
                items.append((res,typ,data))
        checksums=[]
        for i,a in enumerate(selected):
            data=clip(a,rig) if clips is None else clips[i]
            items.append((routes.RESOURCES[i],na.ANIM_TYPE,data))
            checksums.append(dict(name=a['name'],slot=i+1,duration=a['duration'],state=first+i,
                        hash=f'{routes.RESOURCES[i]:016x}',sha256=reb.digest(data)))
        patch=reb.archive(items)
        saved=read_patch(patch)
        assert len(saved)==len(items)==routes.SLOTS+2+len(extras)
        assert all(saved[key]==data for key,data in extras.items())
        suffix=' + SkyHop Flow' if combined else ''
        description='9 个可编辑全身表情，F8 菜单，依赖 MDL3 dev.70 与 HD2 Data Hub 0.7.5。'
        description+=('已内置 SkyHop Flow。' if combined else '独立版。')+'与其他角色动作图包择一启用。'
        manifest={'Version':1,'Guid':str(uuid.uuid5(uuid.NAMESPACE_URL,routes.OWNER+suffix)),
                  'Name':f'EmoteDeck{suffix} {VERSION}', 'Description':description,
                  'Options':[{'Name':'EmoteDeck'+suffix,'Description':description,'Include':['data']}]}
        report=dict(steam_build=reb.BUILD,game_files=reb.FILE_HASHES,loader=sky.LOADER,loader_sha256=sky.LOADER_SHA,
                    source_graph=reb.GRAPH_SHA,graph_sha256=reb.digest(graph),skeleton=reb.BONES_SHA,
                    stock_states=2642,mask=sorted(routes.UPPER|routes.LOWER),modes=[a.get('body','full') for a in selected],resource_count=len(saved),clips=checksums,
                    skyhop=other,script=config,reference_clips=checks,patch_sha256=reb.digest(patch),
                    runtime_verified=False)
        # Ship only assigned takes. Unbound work stays in the local studio.
        project['actions']=selected
        files={'manifest.json':encoded(manifest),ASSET:patch,ASSET+'.stream':b'',ASSET+'.gpu_resources':b'',
               'build-report.json':encoded(report),'motion-project.json':encoded(project),
               'README.zh-CN.md':(ROOT/'README.md').read_bytes()}
        tmp=Path(temp)/'deck.zip'
        with zipfile.ZipFile(tmp,'w') as z:
            for name,data in files.items():
                z.writestr(zipfile.ZipInfo(name,(2026,12,14,0,0,0)),data,zipfile.ZIP_DEFLATED)
        with zipfile.ZipFile(tmp) as z:
            assert not z.testzip() and all(z.read(k)==v for k,v in files.items())
        os.replace(tmp,dest)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project',type=Path)
    parser.add_argument('--variant',choices=('solo','both','flow'),default='both')
    args=parser.parse_args()
    project=lab.validate(json.loads(args.project.read_bytes())) if args.project else default_project()
    inputs=reb.current_inputs()
    clips=[clip(a,inputs[2]) for a in bound(project)]
    for combined in {'solo':[False],'both':[False,True],'flow':[True]}[args.variant]:
        dest=package(combined)
        report=compile_project(project,dest,combined,inputs=inputs,clips=clips)
        print(dest,report['resource_count'],report['patch_sha256'],flush=True)


if __name__=='__main__':
    main()
