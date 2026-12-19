from pathlib import Path
import tempfile, json,zipfile
import deck,arsenal_quick as ar
mod=Path('dist/live-test.zip')
fw=next(Path('dist/EmoteDeck-Live-R7/Mods').glob('MacDonaLd3*.zip'))
with zipfile.ZipFile(mod) as z:
 assert z.testzip() is None
 report=json.loads(z.read('build-report.json'))
 assert report['script']['labels'][0]=='Live upper'
 original=json.loads(Path('migration/baseline.json').read_bytes())['project']['original_clips']
 assert all(x['sha256']==y['sha256']for x,y in zip(original[1:],report['clips'][1:]))
 assert report['loader_sha256']==ar.reb.digest(fw.read_bytes())
 print(report['script']['times'],report['script']['labels'])
with tempfile.TemporaryDirectory() as temp:
 work=Path(temp);data=work/'data';data.mkdir()
 entries=[]
 for path in [mod,fw]:
  with zipfile.ZipFile(path) as z:
   cfg=json.loads(z.read('manifest.json'));uid=cfg['Guid']
   z.extractall(work/uid)
   opts=[dict(name=o['Name'],description=o['Description'],include=o['Include'],enabled=True,suboptions=[]) for o in cfg['Options']]
   entries.append(dict(uuid=uid,path=str(work/uid),label=cfg['Name'],description=cfg['Description'],iconPath=None,tags=[],nexusData=None,options=opts,addedAt='2026-12-19T00:00:00Z'))
 result=ar.helper(dict(operation='stage',mods=entries,ids=[m['uuid']for m in entries],stage=str(data),temp=temp),work)
 for i,(pkg,folder) in enumerate([(mod,'data'),(fw,'Addon'),(fw,'MacDonaLd3')]):
  with zipfile.ZipFile(pkg) as z:
   for ext in ar.d.SUFFIX:
    assert (data/(ar.d.PREFIX+str(i)+ext)).read_bytes()==z.read(folder+'/'+deck.sky.BASE+ext)
 print('Arsenal staged all 9 files in order')
