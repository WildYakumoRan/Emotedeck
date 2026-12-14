from release_runtime import r,Path
import zipfile,hashlib
def sha(f):return hashlib.file_digest(f.open('rb'),'sha256').hexdigest()
mods=r/'Mods';mods.mkdir(exist_ok=True)
for src in Path('dist').glob('EmoteDeck*1.2.0-27243501.zip'):
 with zipfile.ZipFile(src) as old,zipfile.ZipFile(mods/src.name,'w',zipfile.ZIP_DEFLATED) as z:
  for name in old.namelist():
   if not name.startswith('README'):z.writestr(name,old.read(name))
  z.write('README.md','README.md')
assert len(list(mods.glob('*.zip')))==2
(r/'SHA256SUMS.txt').write_text(''.join(sha(f)+'  Mods/'+f.name+'\n' for f in mods.glob('*.zip')))
out=r.parent/'EmoteDeck-R1-Windows-x64.zip'
with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED,compresslevel=3) as z:
 for f in sorted(r.rglob('*')):
  if f.is_file() and '__pycache__' not in f.parts and f.suffix!='.pyc':z.write(f,f.relative_to(r.parent))
out.with_suffix('.sha256').write_text(sha(out)+'  '+out.name+'\n')
print(out,out.stat().st_size,sha(out))
with zipfile.ZipFile(out) as z:
 assert z.testzip() is None
 z.extractall(r.parent/'R1-check')
