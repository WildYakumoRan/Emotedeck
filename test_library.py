"""Round trip the editable library and check the game payload separately."""
import copy,json,tempfile,unittest,zipfile
from pathlib import Path
import deck,studio

class Loadout(unittest.TestCase):
    def test_library(self):
        p=deck.default_project()
        original=deck.bound(p)
        self.assertEqual([a['name'] for a in original],['挥手','鼓掌','比心','耸肩','欢呼','屈膝礼','捂脸','招手','展臂舞'])
        edit=copy.deepcopy(original[0])
        original[0]['slot']=0
        edit.update(id='edit',name='热情挥手')
        edit['tracks']['r_shoulder'][2]['t']=.1123
        p['actions'].append(edit)
        original[1]['slot'],original[2]['slot']=3,2
        p=studio.prepare(json.loads(deck.encoded(p)))
        self.assertGreater(len(p['actions']),9)
        expected=['热情挥手','比心','鼓掌','耸肩','欢呼','屈膝礼','捂脸','招手','展臂舞']
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/'test.zip'
            report=deck.compile_project(p,dest,combined=True)
            with zipfile.ZipFile(dest) as z:
                packed=json.loads(z.read('motion-project.json'))
                self.assertEqual(len(packed['actions']),9)
                self.assertEqual([a['name'] for a in deck.bound(packed)],expected)
                self.assertEqual(deck.bound(packed)[0]['tracks']['r_shoulder'][2]['t'],.1123)
                self.assertEqual(report['script']['labels'],expected)
        self.assertEqual(len(deck.bound(deck.default_project())),9)
        with self.assertRaises(ValueError):
            p['actions'][0]['slot']=1
            studio.prepare(p)
