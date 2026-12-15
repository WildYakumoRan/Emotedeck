import json,zipfile,shutil,hashlib,subprocess,os,sys
from pathlib import Path
base=Path('release/EmoteDeck-R2')
r=base.with_name('EmoteDeck-R3-SessionFix')
e=r/'app/EmoteDeck'
def ignore(path,names):
 return {'Mods','previous.json','joint.bin','__pycache__','exports'} & set(names)
shutil.copytree(base,r,ignore=ignore,dirs_exist_ok=True)
(r/'Mods').mkdir(exist_ok=True)
shutil.copyfile('emotes.lua',e/'emotes.lua')
def edit(f,*pairs):
 s=f.read_text('utf8')
 for a,b in pairs:
  assert a in s,a
  s=s.replace(a,b)
 f.write_text(s,'utf8')
edit(e/'deck.py',("VERSION = '1.2.0'","VERSION = '1.2.1'"),('README.zh-CN.md','README.md'))
edit(e/'emotes.js',(",['combined','combined']",''))
p=e/'emotes.html'
s=p.read_text('utf8');p.write_text(s[:s.index('<button id="combined"')]+s[s.index('</p></div></div></header>',s.index('<button id="combined"'))+4:],'utf8')
p=e/'studio.py';s=p.read_text('utf8').replace(", '/api/combined', '/api/quick'",'').replace('18779','18783')
s=s[:s.index('                combined = self.path')]+"""                dest = lab.EXPORTS / ('EmoteDeck-SessionFix-' + secrets.token_hex(5) + '.zip')
                compile_project(project, dest)
"""+s[s.index('                if not zipfile.is_zipfile(dest)'):]
p.write_text(s,'utf8')
p=e/'template.json';t=json.loads(p.read_bytes());t['joint']=None;t['hashes']=t['hashes'][:1];p.write_text(json.dumps(t),'utf8')
p=r/'README.md'
s=p.read_text('utf8').replace('Release 2','Release 3 · SessionFix').replace('1.2.0','1.2.1').replace('18779','18783')
lines=s.splitlines()
for i,line in enumerate(lines):
 if line.startswith('1. 解压外层'):lines[i]='1. 解压发布包，将 **Mods** 内的独立版 ZIP 原样导入 Arsenal。已下载单独模组 ZIP 的玩家直接导入即可。'
 if line.startswith('1. Extract the outer'):lines[i]='1. Import the standalone ZIP from **Mods** into [HD2 Arsenal]([ARSENAL_URL]). If you downloaded the mod alone, import that ZIP directly.'
 if line.startswith('6. **保存'):lines[i]=line.split('或生成')[0]+'或生成 MDL3 仅表情包。ZIP 位于 app/EmoteDeck/exports。退出游戏，在 Arsenal 替换旧动作包、重新部署并重启。'
 if line.startswith('6. **Save'):lines[i]=line.split('or an emote-only')[0]+'or a standalone MDL3 ZIP. Find it in app/EmoteDeck/exports. Close the game, replace the old pack in Arsenal, deploy and restart.'
s='\n'.join(lines).replace('也可在单人舰桥尝试，需本机为房主且能唯一识别角色。','多人舰桥中房主和客机均可打开菜单，播放需 Hub 提供本机位置并匹配到唯一角色。').replace('Solo ship playback requires a local host and one identifiable avatar.','Hosts and guests can open the menu on a shared ship. Playback requires a local Hub position and a unique avatar match.')
s=s.replace('## 中文\n','## 中文\n\n**SessionFix** 在角色数据短暂缺失时自动重试，最长等待时间等于所选动作时长。播放中允许 0.5 秒的数据中断。F9 随时取消。首装沿用 R2 的自定义挥手、3 秒屈膝礼和第九格「山姆湖竹节虫之舞」。恢复默认分配可切回下列预设。\n').replace('## English\n','## English\n\n**SessionFix** retries missing player data for up to the selected clip duration and tolerates 0.5 seconds of missing data during playback. F9 cancels. The initial R2 loadout includes a custom wave, a three-second curtsy and the Sam Lake dance in slot 9. Restore defaults to switch to the presets below.\n')
p.write_text(s,'utf8');shutil.copyfile(p,e/'README.md')
out=r/'Mods/EmoteDeck-1.2.1-SessionFix-Standalone.zip'
subprocess.run([str((r/'runtime/python.exe').resolve()),'-I','-B','-X','utf8','-c',"""import studio,deck,json
studio.setup_storage(deck.ROOT)
p=studio.prepare(json.loads((deck.ROOT/'projects/autosave.json').read_bytes()))
deck.compile_project(p,deck.Path('Mods')/'EmoteDeck-1.2.1-SessionFix-Standalone.zip')"""],cwd=r,env={**os.environ,'PATH':os.environ['SystemRoot']+'/System32'},check=True)
import deck
def read(f):
 with zipfile.ZipFile(f) as z:
  assert not z.testzip()
  return deck.read_patch(z.read(deck.ASSET)),json.loads(z.read('build-report.json'))
a,b=read('exports/EmoteDeck-SessionFix.zip');c,d=read(out)
print(d['script'],[k for k in a if a[k]!=c[k]],flush=True)
assert a.keys()==c.keys() and len(c)==11 and all(a[k]==c[k] for k in a if k[1]!=deck.legacy.LUA_TYPE)
assert not d['skyhop'] and d['script']==dict(b['script'],version='1.2.1')
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
(r/'SHA256SUMS.txt').write_text(sha(out)+'  Mods/'+out.name+'\n')
dest=r.with_name(r.name+'-Windows-x64.zip')
with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED,compresslevel=2) as z:
 for f in r.rglob('*'):
  if f.is_file() and f.suffix!='.pyc':z.write(f,f.relative_to(r.parent))
with zipfile.ZipFile(dest) as z:
 assert not z.testzip() and z.read(r.name+'/Mods/'+out.name)==out.read_bytes()
dest.with_suffix('.sha256').write_text(sha(dest)+'  '+dest.name+'\n')
print(dest,dest.stat().st_size)
