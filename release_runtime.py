from pathlib import Path
import shutil,sys
r=Path('release/EmoteDeck-R1')
def cp(src,dst):
 src=Path(src); dst=r/dst
 dst.parent.mkdir(exist_ok=True,parents=True)
 if src.is_dir():shutil.copytree(src,dst,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__','tests','test','*.pyc','site-packages','idlelib','tkinter','ensurepip','venv'))
 else:shutil.copy2(src,dst)
def runtime():
 base=Path(sys.base_prefix)
 for f in ['python.exe','python311.dll','python3.dll','LICENSE.txt','Lib','DLLs','vcruntime140.dll','vcruntime140_1.dll']:cp(base/f,'runtime/'+f)
 (r/'runtime/python311._pth').write_text('Lib\nDLLs\nLib/site-packages\n../app/EmoteDeck\n')
 for folder,dest,allowed in [(base/'Lib/site-packages','runtime/Lib/site-packages',['numpy','scipy','lz4','lupa']), (Path('../SkyHop/build/mocap-env/Lib/site-packages'),'runtime/capture',None)]:
  for f in folder.iterdir():
   if f.name.startswith(('pip','setuptools','__pycache__','_distutils')) or f.suffix=='.pth':continue
   if allowed and f.name.split('-')[0].split('.')[0] not in allowed:continue
   cp(f,dest+'/'+f.name)
if __name__=='__main__':runtime()
