"""One name for both MDL3 menu titles in the installed language files."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import unicodedata
import uuid

GAME = Path(__file__).resolve().parents[2]
DB = Path(os.environ['LOCALAPPDATA']) / 'hd2arsenal/hd2a_data.json'
EXE = GAME / 'mod-tools/HD2Arsenal/HD2Arsenal.exe'
BACKUPS = GAME / 'mod-tools/diagnostics/emotedeck-labels'
PROFILE = 'skyhop_mdl3'
MDL = 'b0ae9d35-4a69-5918-b43d-51d4d10ff001'
DECK = '77bf170a-ac5d-5fd1-a304-9bed736a5510'
LANGUAGES = Path(os.environ['PROGRAMDATA']) / 'MDL/Helldivers2/Languages'
FILES = ('zh-CN.json', 'en.json')
KEYS = ('tab.title', 'title.main')
DEFAULT = 'MDL3 · EmoteDeck'
LOCK = threading.Lock()


def normalize(value):
    if not isinstance(value, str) or any(unicodedata.category(c) in ('Cc','Cf','Cs','Zl','Zp') for c in value):
        raise ValueError('请使用单行可见文字')
    name = unicodedata.normalize('NFC', value.strip())
    if not 1 <= len(name) <= 48 or any(c in '<>{}' for c in name):
        raise ValueError('请输入 1 至 48 个字符，避开尖括号和花括号')
    return name


def entry(items, uid):
    rows = [m for m in items if m['uuid']==uid]
    if len(rows)!=1:
        raise ValueError('快速配置需要一份 MDL3 和一份独立版 EmoteDeck')
    return rows[0]


def read():
    raw = {}
    for file in FILES:
        path = LANGUAGES / file
        data = path.read_bytes()
        language = json.loads(data)
        if language.get('code')!=path.stem or not all(isinstance(language['strings'].get(k),str) for k in KEYS):
            raise ValueError(f'{file} 缺少 MDL3 标题字段')
        raw[path] = data
    return raw


def revision(raw):
    return hashlib.sha256(b''.join(hashlib.sha256(b).digest() for b in raw.values())).hexdigest()


def status():
    raw=read()
    titles={json.loads(data)['strings'][key] for data in raw.values() for key in KEYS}
    info=dict(name=next(iter(titles)) if len(titles)==1 else DEFAULT, preset=DEFAULT,
              synced=len(titles)==1, rev=revision(raw),profile='未连接 Arsenal',deck='EmoteDeck',
              selected=False,deckEnabled=None,loaderEnabled=None)
    try:
        cfg=json.loads(DB.read_bytes())
        profile=cfg['modsList'][PROFILE]
        ref=entry(profile['mods'], MDL)
        deck=entry(profile['mods'], DECK)
        info.update(profile=profile['label'], deck=deck.get('label','EmoteDeck'),
                    selected=EXE.is_file() and cfg['selectedProfile']==PROFILE and
                    Path(cfg['userGameDir']).resolve()==GAME,
                    deckEnabled=deck['enabled'],loaderEnabled=ref['enabled'])
    except (KeyError,ValueError,OSError,TypeError):
        pass
    return info


def update(data, name):
    # Keep translation labels, placeholders, whitespace and encoding intact.
    import re
    source=json.loads(data)
    expected=source['strings']
    for key in KEYS:
        pattern=rb'("' + re.escape(key.encode()) + rb'"\s*:\s*)"(?:[^"\\]|\\.)*"'
        if expected[key]!=name:
            value=json.dumps(name,ensure_ascii=False).encode()
            data,n=re.subn(pattern,lambda m:m[1]+value,data)
            if n!=1:
                raise ValueError('语言文件的标题字段异常')
            expected[key]=name
    if json.loads(data)!=source:
        raise ValueError('语言文件校验失败')
    return data


def replace(path, data, expected):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    try:
        if path.read_bytes()!=expected:
            raise ValueError('配置已更新，请刷新页面')
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def apply(name, rev, launch=False):
    with LOCK:
        name = normalize(name)
        raw=read()
        if revision(raw)!=rev:
            raise ValueError('MDL3 语言文件已变化，请刷新后重试')
        if launch and not status()['selected']:
            raise ValueError('请检查 Arsenal 和 EmoteDeck 快速配置')
        target={path:update(data,name) for path,data in raw.items()}
        changed=target!=raw
        if changed:
            folder=BACKUPS/(time.strftime('%Y%m%d-%H%M%S-')+uuid.uuid4().hex[:6])
            folder.mkdir(parents=True)
            for path,data in raw.items():
                (folder/path.name).write_bytes(data)
            written=[]
            try:
                for path,data in target.items():
                    if raw[path]!=data:
                        replace(path,data,raw[path])
                        written.append(path)
                if read()!=target:
                    raise ValueError('MDL3 标题回读失败')
            except Exception:
                for path in reversed(written):
                    if path.read_bytes()==target[path]:
                        replace(path,raw[path],target[path])
                raise
        result=status()
        if launch:
            subprocess.Popen([str(EXE)],cwd=EXE.parent)
        return dict(result,changed=changed)
