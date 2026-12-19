from pathlib import Path
import shutil,hashlib,json,zipfile,sys
from integrate_live import home,integrate
base=home/'release/EmoteDeck-R7-MacDonaLd3'
out=home/'dist/EmoteDeck-Live-R7'
app=out/'app/EmoteDeck'
zh='**实时动捕**\u3000启动编辑器，在左侧点「实时动捕」，选择全身或仅上身，再点「开启摄像头」。用 Chrome 或 Edge 授权摄像头，保持单人入镜。左侧显示检测骨架，右侧的角色实时跟随。帧率是采样目标，右上角显示实际处理帧率和单帧用时。建议从 20 fps 开始。\n\n点「开始录制」，默认倒计时 3 秒。点「结束录制」后命名并点「添加到备选库」，即可编辑关键帧。每段最长 30 秒。若丢失跟踪超过 0.55 秒，系统保留最后一个有效帧之前的动作。关闭动捕窗口会丢弃还未添加的片段。切到后台会关闭摄像头。画面只在本机内存中处理，动作工程只保存关节数据和录制参数。\n\n实时预览在编辑器内运行。要在游戏里使用，先给动作分配 1 至 9 号槽，导出模组并在 Arsenal 部署，再按 F8 选择动作。原槽位动作会留在备选库。'
en='**Live capture**\u3000Click Live in the editor, choose Full body or Upper body, then Open camera. Allow camera access in Chrome or Edge. Keep one person in view. The left pane shows tracked joints and the rig follows live on the right. Start with a target of 20 fps. The top right shows measured frame rate and processing time.\n\nClick Record for a three-second countdown, then Finish. Name the take and click Add to library to edit its keyframes. Each take runs up to 30 seconds. A tracking gap longer than 0.55 seconds ends the take at the last valid frame. Closing the dialog discards an unsaved take. Hiding the tab stops the camera. Frames are processed locally in memory. Only joint data and capture settings are saved.\n\nLive preview runs inside the editor. To play a take in game, assign it to a slot from 1 to 9, export the mod, deploy in Arsenal and press F8. The previous action stays in the library.'
def docs(text):
    return text.replace('## 中文\n','## 中文\n\n'+zh+'\n',1).replace('## English\n','## English\n\n'+en+'\n',1).replace('18789','18793').replace('Release 7 · MacDonaLd3 |','Release 7 · Live · MacDonaLd3 |')
if __name__=='__main__':
    if not out.exists():
        shutil.copytree(base,out,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    integrate(app)
    for path in ('README.md','app/EmoteDeck/README.md'):
        (out/path).write_text(docs((base/path).read_text('utf8')),'utf8')
    assert (app/'projects/autosave.json').read_bytes()==(home/'projects/autosave.json').read_bytes()
    if '--pack' in sys.argv:
        assert (app/'projects/autosave.json').read_bytes()==(home/'projects/autosave.json').read_bytes()
        for p in (base/'Mods').iterdir():
            if p.is_file():assert p.read_bytes()==(out/'Mods'/p.name).read_bytes()
        package=out.with_name(out.name+'-Windows-x64.zip')
        with zipfile.ZipFile(package,'w',zipfile.ZIP_DEFLATED,compresslevel=2) as z:
            for p in out.rglob('*'):
                if p.is_file() and p.suffix!='.pyc':z.write(p,p.relative_to(out.parent))
        with zipfile.ZipFile(package) as z:assert z.testzip() is None
        digest=hashlib.sha256(package.read_bytes()).hexdigest()
        package.with_suffix('.sha256').write_text(digest+'  '+package.name+'\n')
        print(package,package.stat().st_size,digest)
