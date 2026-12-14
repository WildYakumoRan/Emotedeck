import unittest
import numpy as np
import deck,mocap
from test_mocap import example
from test_deck import unpack

class Extended(unittest.TestCase):
    def test_long(self):
        rows=example()
        seq=[dict(rows[i%20],t=i/30) for i in range(901)]
        a=mocap.convert(seq,dict(fps=30,mode='full',smooth=.55,align='1',mirror='0',loop='0'),deck.lab.rest_bones())['action']
        self.assertEqual(a['duration'],30.)
        self.assertIn('l_knee',a['tracks'])
        a['tracks']['r_foot']=[dict(t=i/30,q=[0.,0.,0.,1.]) for i in range(901)]
        deck.lab.validate(dict(format='skyhop-motion-project',rigSignature=deck.lab.SIGNATURE,actions=[a]))
        base,names,rig,_=deck.reb.current_inputs()
        clip=deck.clip(a,rig)
        for _,_,keys in deck.streams(clip,91):
            self.assertEqual(keys[names.index('r_foot'),3][-1][0],30000)

    def test_masks(self):
        base,names,rig,_=deck.reb.current_inputs()
        graph,first=deck.routes.build(base,names,['upper']+['full']*8)
        masks=list(deck.reb.inspect_masks(graph,91))
        for i,state in enumerate(deck.routes.records(graph)[first:]):
            values=np.frombuffer(masks[deck.na.u(state,108)],dtype='<f4')
            for joint in deck.routes.LOWER:self.assertEqual(values[names.index(joint)],float(i>0))
            self.assertEqual(values[names.index('head')],1.)
            self.assertEqual(values[rig.slot],0.)
