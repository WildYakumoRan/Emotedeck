import json, tempfile, unittest, threading
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import studio, arsenal_name as a


class Names(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        db=Path(temp.name)/'db.json'
        mdl=dict(uuid=a.MDL,label="Arsenal existing name",enabled=False)
        deck=dict(uuid=a.DECK,label='EmoteDeck',enabled=True)
        self.cfg=dict(appVersion='0.36.2',userGameDir=str(a.GAME),selectedProfile=a.PROFILE,
                      modsLibrary=[mdl,deck],modsList={a.PROFILE:dict(label='test',mods=[deck,mdl])})
        db.write_text(json.dumps(self.cfg),'utf8')
        for f in a.FILES:
            (db.parent/f).write_text(json.dumps(dict(code=Path(f).stem, strings={
                'tab.title':'old tab', 'title.main':'old main', 'other':'unchanged'})),'utf8')
        overrides=patch.multiple(a,DB=db,LANGUAGES=db.parent,BACKUPS=db.parent/'backups',EXE=db)
        overrides.start()
        self.addCleanup(overrides.stop)
    def test_names(self):
        before=a.DB.read_bytes()
        self.assertFalse(a.status()['synced'])
        with patch.object(a.subprocess,'Popen') as launch:
            s=a.apply('  表情 · One  ',a.status()['rev'],True)
            launch.assert_called_once_with([str(a.EXE)],cwd=a.EXE.parent)
        self.assertEqual(s['name'],'表情 · One')
        self.assertTrue(s['synced'])
        self.assertFalse(s['loaderEnabled'])
        self.assertEqual(a.DB.read_bytes(),before)
        for path,raw in a.read().items():
            self.assertEqual(json.loads(raw)['strings'],{'tab.title':s['name'],'title.main':s['name'],'other':'unchanged'})
        self.assertFalse(a.apply(s['name'],s['rev'])['changed'])
        s=a.apply('标题 "游戏"',s['rev'])
        self.assertTrue(a.apply('再次改名',s['rev'])['synced'])

    def test_rollback(self):
        before=a.read()
        original=a.replace
        def fail(path,data,expected):
            if path.name=='en.json': raise OSError('locked')
            original(path,data,expected)
        with patch.object(a,'replace',side_effect=fail):
            with self.assertRaises(OSError):a.apply('测试',a.status()['rev'])
        self.assertEqual(a.read(),before)

    def test_bad_or_stale(self):
        rev=a.status()['rev']
        for v in [' ','a'*49,'x\ny','<bad>',None,'{name}']:
            with self.assertRaises(ValueError):a.apply(v,rev)
        p=a.LANGUAGES/'zh-CN.json'
        p.write_bytes(p.read_bytes()+b' ')
        with self.assertRaises(ValueError):a.apply('my name',rev)
        self.assertFalse(a.status()['synced'])

    def test_web(self):
        with studio.ThreadingHTTPServer(('127.0.0.1',0),studio.Handler) as server:
            server.pages=studio.studio_files()
            threading.Thread(target=server.serve_forever,daemon=True).start()
            url=f'http://127.0.0.1:{server.server_port}/'
            try:
                self.assertIn(b'arsenal.html',urlopen(url+'emotes.html').read())
                self.assertIn(b'loaderState',urlopen(url+'arsenal.html').read())
                s=json.load(urlopen(url+'api/arsenal-name'))
                def send(headers):
                    data=json.dumps(dict(rev=s['rev'],name='九格动作')).encode()
                    return json.load(urlopen(Request(url+'api/arsenal-name',data,headers)))
                with self.assertRaises(HTTPError):send({})
                headers={'X-Editor-Token':studio.lab.TOKEN}
                with self.assertRaises(HTTPError):send(dict(headers,Origin='https://example.org'))
                self.assertEqual(send(headers)['name'],'九格动作')
            finally:server.shutdown()
