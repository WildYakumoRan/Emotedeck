"""EmoteDeck adapter for the local SkyHop Motion Lab. Run in its own process."""
import argparse
import json
import mimetypes
import secrets
import shutil
import sys
import time
import webbrowser
import zipfile
from http.server import ThreadingHTTPServer
from urllib.parse import unquote, urlsplit
from urllib.request import urlopen

sys.dont_write_bytecode = True
from deck import sky, ROOT, compile_project, default_project, lab
from routes import SLOTS

PORTABLE = (ROOT / 'portable.py').is_file()


def setup_storage(home):
    # Lab uses module paths for native imports and its clip cache. Keep every
    # write (even imported .animation data) within this studio's own workspace.
    lab.PROJECTS = home / 'projects'
    lab.EXPORTS = home / 'exports'
    lab.BASE = lab.PROJECTS / 'sources'
    lab.BASE.mkdir(parents=True, exist_ok=True)
    lab.EXPORTS.mkdir(parents=True, exist_ok=True)
    for path in (lab.HERE / 'base_assets').glob('*.animation'):
        if not path.name.startswith('custom_') and not (lab.BASE / path.name).exists():
            shutil.copyfile(path, lab.BASE / path.name)
    lab.source.cache_clear()


def prepare(project):
    seen = set()
    for action in project['actions']:
        action['binding'] = ''
        action.setdefault('ground', True)
        action.setdefault('body','upper' if action.get('capture',{}).get('mode')=='upper' else 'full')
        slot = action.setdefault('slot', 0)
        if type(slot) is not int or not 0 <= slot <= SLOTS or slot in seen:
            raise ValueError('请检查表情槽位。每个编号只能绑定一个动作。')
        if slot:
            seen.add(slot)
    return lab.validate(project)


def studio_files():
    html=(ROOT/'emotes.html').read_text('utf8')
    if not (ROOT/'arsenal.html').is_file():
        start,anchor,rest = html.partition('<a href="/arsenal.html"')
        if anchor:
            html=start+rest.partition('</a>')[2]
    return {'/':html, '/emotes.html':html,
            '/emotes.js':(ROOT/'emotes.js').read_text('utf8')+'\n'+(ROOT/'controls.js').read_text('utf8'),
            '/studio.js':f'const slotCount={SLOTS};\n'+(ROOT/'studio.js').read_text('utf8'),
            '/live_preview.js':(ROOT/'live_preview.js').read_text('utf8'),
            '/live.js':(ROOT/'live.js').read_text('utf8'),
            '/capture.js':(ROOT/'capture.js').read_text('utf8')}


class Handler(lab.Handler):
    def do_GET(self):
        if not self.allowed():
            return self.json({'error': 'Host rejected'}, 403)
        path = unquote(urlsplit(self.path).path)
        if path == '/api/session':
            return self.json({'token': lab.TOKEN, 'studio': 'EmoteDeck'})
        if not PORTABLE and path == '/api/arsenal-name':
            try:
                import arsenal_name
                return self.json(arsenal_name.status())
            except Exception as exc:
                return self.json({'error':str(exc)},400)
        if path in ('/api/project', '/api/default'):
            saved = lab.PROJECTS / 'autosave.json'
            try:
                project = (json.loads(saved.read_text('utf-8')) if path == '/api/project'
                           and saved.is_file() else default_project())
                return self.json(prepare(project))
            except Exception as e:
                return self.json({'error': str(e)}, 400)
        if path in self.server.pages:
            body = self.server.pages[path].encode()
        else:
            if path == '/arsenal.html':
                file = ROOT / 'arsenal.html'
            elif path in ('/i18n.js', '/mocap.js', '/curves.js', '/style.css'):
                file = lab.HERE / path[1:]
            elif path.startswith('/node_modules/three/') and path.endswith('.js'):
                file = (lab.HERE / path[1:]).resolve()
                if not file.is_relative_to((lab.HERE / 'node_modules' / 'three').resolve()):
                    return self.send_error(404)
            elif path.startswith('/exports/') and path.endswith(('.animation', '.zip')):
                file = (lab.EXPORTS / path[9:]).resolve()
                if file.parent != lab.EXPORTS.resolve():
                    return self.send_error(404)
            else:
                return self.send_error(404)
            if not file.is_file():
                return self.send_error(404)
            body = file.read_bytes()
        mime = 'text/html; charset=utf-8' if path in ('/','/emotes.html') else mimetypes.guess_type(path)[0]
        self.send_response(200)
        self.send_header('Content-Type', mime or 'application/octet-stream')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        if getattr(self,'path','') != '/api/live/frame':
            super().log_message(fmt,*args)

    def do_POST(self):
        if self.path in ('/api/animation', '/api/import-animation') or self.path.startswith('/api/mocap?'):
            return super().do_POST()
        if PORTABLE and self.path in ('/api/quick','/api/combined','/api/arsenal-name'):
            return self.send_error(404)
        live = self.path in ('/api/live/start','/api/live/frame','/api/live/close')
        if not live and not self.path.startswith('/api/clip?') and self.path not in ('/api/arsenal-name', '/api/save', '/api/mdl-package', '/api/combined', '/api/quick'):
            return self.send_error(404)
        if not self.allowed() or self.headers.get('X-Editor-Token') != lab.TOKEN:
            return self.json({'error': 'Session rejected'}, 403)
        if self.headers.get('Origin', 'http://' + self.headers['Host']) != 'http://' + self.headers['Host']:
            return self.json({'error': 'Origin rejected'}, 403)
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if live:
                import live_pose
                return live_pose.handle(self,size,lab.rest_bones)
            if self.path == '/api/arsenal-name':
                import arsenal_name
                if not 0 < size <= 2048:
                    return self.json({'error':'无效请求'},400)
                req=json.loads(self.rfile.read(size))
                return self.json(arsenal_name.apply(req['name'],req['rev'],req.get('launch') is True))
            if self.path.startswith('/api/clip?'):
                import hashlib, struct, uuid
                from urllib.parse import parse_qs
                if not 26<=size<=64*1024**2:
                    raise ValueError('单段 .animation 文件需在 26 字节至 64 MiB 之间')
                raw=self.rfile.read(size)
                duration=struct.unpack_from('<f',raw,8)[0]
                if not .05<=duration<=30:
                    raise ValueError('动作时间范围为 0.05 至 30 秒')
                clip=lab.Clip(raw)
                key='custom_'+hashlib.sha256(raw).hexdigest()[:16]
                label=parse_qs(urlsplit(self.path).query).get('name',['导入动作'])[0]
                frames=[[round(i*duration/60,6),[q.tolist() for q in clip.rotations(i*duration/60)]] for i in range(61)]
                position_frames=[[round(i*duration/60,6),[p.tolist() for p in clip.positions(i*duration/60)]] for i in range(61)]
                with lab.LOCK:
                    (lab.BASE/(key+'.animation')).write_bytes(raw)
                return self.json(dict(ok=True,action=dict(id=uuid.uuid4().hex,name=label[:100],source=key,
                    binding='',slot=0,body='full',duration=duration,sourceStart=0.,sourceRate=1.,tracks={},frames=frames,
                    positionFrames=position_frames, ground=True)))
            if size<=0:raise ValueError('请求缺少工程数据')
            if size>256*1024**2:raise ValueError('工程超过 256 MiB，请移出部分备选动作')
            with lab.LOCK:
                project = prepare(json.loads(self.rfile.read(size))['project'])
                if self.path == '/api/save':
                    dest = lab.PROJECTS / 'autosave.json'
                    if dest.exists():
                        shutil.copy2(dest, lab.PROJECTS / 'previous.json')
                    temp = dest.with_suffix('.tmp')
                    temp.write_text(json.dumps(project, ensure_ascii=False), 'utf-8')
                    lab.replace_project(temp, dest)
                    return self.json({'ok': True, 'path': str(dest)})
                missing = set(range(1, SLOTS+1)) - {a['slot'] for a in project['actions']}
                if missing:
                    raise ValueError('请先补齐表情槽位 ' + '、'.join(map(str, sorted(missing))))
                combined = self.path in ('/api/combined','/api/quick')
                name = 'EmoteDeck-Flow-' if combined else 'EmoteDeck-'
                if PORTABLE and 'macdonald' in sky.__name__:
                    name='EmoteDeck-MacDonaLd3-'
                dest = lab.EXPORTS / (name + time.strftime('%Y%m%d-%H%M%S-') + secrets.token_hex(4) + '.zip')
                if self.path=='/api/quick':
                    import quick
                    quick.a.idle()
                compile_project(project, dest, combined=combined)
                if self.path=='/api/quick':
                    import quick
                    return self.json({'ok':True,**quick.install(dest)})
                if not zipfile.is_zipfile(dest):
                    raise ValueError('生成表情模组失败')
                return self.json({'ok': True, 'path': str(dest), 'url': '/exports/' + dest.name})
        except Exception as e:
            return self.json({'error': str(e)}, 400)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=18793 if PORTABLE else 18769)
    parser.add_argument('--open', action='store_true')
    parser.add_argument('--arsenal',action='store_true')
    args = parser.parse_args()
    page = 'arsenal.html' if args.arsenal else 'emotes.html'
    url = f'http://127.0.0.1:{args.port}/'
    if args.open:
        try:
            with urlopen(url + 'api/session', timeout=1) as response:
                if json.load(response).get('studio') == 'EmoteDeck':
                    webbrowser.open(url+page)
                    sys.exit()
        except (OSError, ValueError):
            pass
    setup_storage(ROOT)
    with ThreadingHTTPServer(('127.0.0.1', args.port), Handler) as server:
        server.pages = studio_files()
        print('EmoteDeck', url, flush=True)
        if args.open:
            webbrowser.open(url+page)
        server.serve_forever()
