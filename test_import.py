"""Verify a valid dual-stream clip beyond the former 5 MB limit in a temp project."""
import json,struct,threading,tempfile,unittest
from pathlib import Path
from urllib.request import urlopen,Request
import studio
from deck import lab,streams
from retarget_clips import encode_stream

class ImportTest(unittest.TestCase):
    def test_large_clip(self):
        old=lab.BASE,lab.EXPORTS,lab.PROJECTS
        try:
            with tempfile.TemporaryDirectory() as tmp:
                studio.setup_storage(Path(tmp))
                with studio.ThreadingHTTPServer(('127.0.0.1',0),studio.Handler) as s:
                    s.pages=studio.studio_files()
                    threading.Thread(target=s.serve_forever,daemon=True).start()
                    try:
                        url='http://127.0.0.1:'+str(s.server_port)
                        def post(path,data):
                            with urlopen(Request(url+'/api/'+path,data=data,headers={'X-Editor-Token':lab.TOKEN}),timeout=60) as response:
                                return json.load(response)
                        template=lab.bake(dict(source='levitation',neutral=True,sourceStart=0,sourceRate=1,duration=.4,tracks={}))
                        head,poses,tracks=streams(template,90)[1]
                        header=bytearray(head);struct.pack_into('<f',header,8,30.)
                        samples={k:[(round(30000*i/3600),v[0][1]) for i in range(1,3601)] for k,v in tracks.items()}
                        stream=encode_stream(header,poses,samples)
                        raw=stream+stream
                        struct.pack_into('<I',raw,12,len(raw))
                        self.assertGreater(len(raw),5_000_000)
                        a=post('clip?name=large',raw)['action']
                        self.assertEqual(a['duration'],30)
                        self.assertEqual((lab.BASE/(a['source']+'.animation')).read_bytes(),raw)
                        print('Imported bytes',len(raw))
                        p=dict(format='skyhop-motion-project',rigSignature=lab.SIGNATURE,actions=[a])
                        self.assertTrue(post('save',json.dumps(dict(project=p)).encode())['ok'])
                        self.assertEqual(json.load(urlopen(url+'/api/project'))['actions'][0]['source'],a['source'])
                    finally:s.shutdown()
        finally:
            lab.BASE,lab.EXPORTS,lab.PROJECTS=old
            lab.source.cache_clear()
