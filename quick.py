"""Arsenal 0.36.2 joint deployment. Stage first, replace only the animation patch."""
import json, os, shutil, sys, tempfile, time, uuid, zipfile
from pathlib import Path
import deck
import arsenal_quick as a

SOLO='77bf170a-ac5d-5fd1-a304-9bed736a5510'
JOINT=str(uuid.uuid5(uuid.NAMESPACE_URL,deck.routes.OWNER+' + SkyHop Flow'))
LABEL='SkyHop + EmoteDeck 快速部署'

def install(dest,dry=False):
    if not dry:a.idle()
    saved={f:f.read_bytes() for f in (a.DB,a.SNAP,a.RECEIPT)}
    cfg=json.loads(saved[a.DB])
    if (cfg['appVersion']!='0.36.2' or cfg['setTopPriority'] or
        Path(cfg['userGameDir']).resolve()!=a.d.GAME or Path(cfg['userModsDir']).resolve()!=a.LIB.resolve()
        or cfg['selectedProfile']!=a.PROFILE or cfg['deployedProfile']!=a.PROFILE):
        raise ValueError('请先在 Arsenal 选择并部署 SkyHop 快速部署配置')
    profile=cfg['modsList'][a.PROFILE]
    index={m['uuid']:m for m in cfg['modsLibrary']}
    ids=[m['uuid'] for m in profile['mods'] if m['enabled']]
    if ids not in [a.BASE+[v,a.MDL] for v in (SOLO,JOINT,a.SKY)] or any(
        m['uuid'] not in a.BASE+[SOLO,JOINT,a.SKY,a.MDL] for m in profile['mods']):
        raise ValueError('配置组合已变化，请核对六个基础模组、动作包与 MDL3')
    patch=a.d.DATA/(a.d.PREFIX+'2')
    before=a.inventory(a.d.DATA)
    old=patch.read_bytes()
    if (old!=(Path(index[ids[-2]]['path'])/deck.ASSET).read_bytes() or
        ids!=[x['uuid'] for x in json.loads(saved[a.SNAP])['deployedMods']]):
        raise ValueError('Arsenal 库与已部署动作包存在差异，请先核对')
    library=a.LIB/JOINT
    if library.exists()!=(JOINT in index) or library.resolve()!=a.LIB.resolve()/JOINT or (
            JOINT in index and Path(index[JOINT]['path']).resolve()!=library.resolve()):
        raise ValueError('合并包库路径已变化')
    with tempfile.TemporaryDirectory(dir=a.APP,prefix='deck-stage-') as tmp:
        work=Path(tmp); stage=work/'data';stage.mkdir()
        motion=a.entry(work/JOINT,dest,JOINT)
        motion.update(label='SkyHop + EmoteDeck',tags=['SkyHop','EmoteDeck'])
        if JOINT in index:motion['addedAt']=index[JOINT]['addedAt']
        mods=[index[i] for i in a.BASE]+[motion,index[a.MDL]]
        def run(op,**kw):
            return a.helper(dict(operation=op,mods=mods,ids=[JOINT],**kw),work)
        result=run('stage',stage=str(stage),temp=tmp)
        raw=(work/JOINT/deck.ASSET).read_bytes()
        target={**before,patch.name:deck.reb.digest(raw)}
        if a.inventory(stage)!=target:raise ValueError('模拟部署改变了动作包之外的文件')
        with zipfile.ZipFile(dest) as z:
            meta=json.loads(z.read('build-report.json'))
        if not meta.get('skyhop') or target[patch.name]!=meta['patch_sha256']:raise ValueError('合并包校验失败')
        motion['contentHash']=result['hashes'][JOINT]
        refs=result['refs']
        summary=dict(profile=LABEL,patch=target[patch.name],changed=[] if old==raw else [patch.name],path=str(dest))
        if dry:return summary
        a.idle()
        if a.inventory(a.d.DATA)!=before or any(f.read_bytes()!=v for f,v in saved.items()):
            raise ValueError('部署期间配置已更新，请重试')
        backup=a.STORE/(time.strftime('%Y%m%d-%H%M%S')+'-joint-'+uuid.uuid4().hex[:6])
        backup.mkdir(parents=True)
        for f,v in saved.items():(backup/f.name).write_bytes(v)
        (backup/'previous.patch').write_bytes(old)
        if library.exists():shutil.copytree(library,backup/'previous-library')
        moved=installed=switched=False
        written=[]
        try:
            if library.exists():
                os.replace(library,work/'old');moved=True
            os.replace(work/JOINT,library);installed=True
            motion['path']=str(library)
            if JOINT in index:index[JOINT].update(motion)
            else:cfg['modsLibrary'].append(motion)
            profile.update(label=LABEL,mods=refs)
            if raw!=old:a.atomic(patch,raw);switched=True
            if a.inventory(a.d.DATA)!=target:raise ValueError('补丁回读失败')
            snapshot=run('snapshot',refs=refs,data=str(a.d.DATA))
            if [m['uuid'] for m in snapshot['deployedMods']]!=a.BASE+[JOINT,a.MDL]:
                raise ValueError('部署顺序校验失败')
            receipt=json.loads(saved[a.RECEIPT])
            receipt.update(installed=a.d.hashes(a.d.files(a.d.DATA)),mode='EmoteDeck + SkyHop',arsenal_profile=a.PROFILE)
            for f,v in [(a.SNAP,snapshot),(a.RECEIPT,receipt),(a.DB,cfg)]:
                if f.read_bytes()!=saved[f]:raise ValueError('配置已被其他程序更新')
                a.atomic(f,deck.encoded(v));written.append(f)
            verified=run('verify',refs=refs,data=str(a.d.DATA))
            if any(verified[k]!=snapshot[k] for k in ('deployedFiles','deployedMods')):
                raise ValueError('Arsenal 库校验失败')
            summary['backup']=str(backup)
            (backup/'result.json').write_bytes(deck.encoded(summary))
            return summary
        except BaseException:
            for f in reversed(written):a.atomic(f,saved[f])
            if switched:a.atomic(patch,old)
            if installed:os.replace(library,work/JOINT)
            if moved:os.replace(work/'old',library)
            raise

if __name__=='__main__':
    if '--skyhop' in sys.argv:
        a.idle()
        import studio
        studio.setup_storage(deck.ROOT)
        saved=deck.lab.PROJECTS/'autosave.json'
        project=json.loads(saved.read_bytes()) if saved.exists() else deck.default_project()
        dest=deck.lab.EXPORTS/('Joint-'+uuid.uuid4().hex[:8]+'.zip')
        deck.compile_project(project,dest,True,sky_project=json.load(sys.stdin))
    else:
        dest=deck.package(True)
    print(json.dumps(install(dest,dry='--dry' in sys.argv),ensure_ascii=False))

