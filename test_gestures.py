"""Check editable poses by forward kinematics at the editor's 100 Hz bake rate."""
import unittest
import numpy as np
from scipy.spatial.transform import Rotation, Slerp

from deck import bound, default_project, lab, routes


def positions(action):
    times = np.linspace(0., action['duration'], round(action['duration'] * 100) + 1)
    world = {}
    xyz = {}
    for bone in lab.rest_bones():
        index, name = bone['index'], bone['name']
        parent = bone['parent']
        base, center = world.get(parent, (np.eye(3), np.zeros(3)))
        xyz[name] = center + base @ bone['position']
        rotation = base @ Rotation.from_quat(bone['quaternion']).as_matrix()
        if name in action['tracks']:
            keys = action['tracks'][name]
            deltas = Rotation.from_quat([k['q'] for k in keys])
            delta = deltas[0] if len(keys) == 1 else Slerp([k['t'] for k in keys], deltas)(times)
            rotation = rotation @ delta.as_matrix()
        world[index] = rotation, xyz[name]
    return xyz


def separation(p, a, b):
    return np.linalg.norm(p[a] - p[b], axis=-1)


def entries(mask):
    return np.count_nonzero(mask[1:] & ~mask[:-1])


class GestureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.actions = bound(default_project())
        cls.positions = {a['id']: positions(a) for a in cls.actions}

    def test_editor_contract_and_angular_speed(self):
        self.assertEqual(len(self.actions), routes.SLOTS)
        lab.validate(dict(format='skyhop-motion-project', rigSignature=lab.SIGNATURE, actions=self.actions))
        for a in self.actions:
            self.assertTrue(a['neutral'] and not a['binding'] and not a['frames'])
            self.assertTrue(set(a['tracks']) <= (routes.UPPER | routes.LOWER if a['id']=='curtsy' else routes.UPPER))
            for name, keys in a['tracks'].items():
                with self.subTest(action=a['id'], joint=name):
                    q = Rotation.from_quat([k['q'] for k in keys])
                    dt = np.diff([k['t'] for k in keys])
                    if len(dt):
                        speed = np.degrees((q[1:] * q[:-1].inv()).magnitude()) / dt
                        self.assertLess(speed.max(), 520.)
                    self.assertLess(np.degrees((q[-1] * q[0].inv()).magnitude()), .15)

    def test_capture_sweep(self):
        p = self.positions['sweep']
        self.assertGreater(separation(p, 'r_hand', 'l_hand').max(), 1.45)
        for side in ['l_', 'r_']:
            self.assertGreater(p[side + 'hand'][:, 2].max(), 1.85)

    def test_clap_and_overhead_heart(self):
        p = self.positions['clap']
        distance = separation(p, 'r_middle_finger1', 'l_middle_finger1')
        self.assertEqual(entries(distance < .06), 4)
        self.assertGreater(distance.min(), .025)
        p = self.positions['heart']
        contact = separation(p, 'r_middle_finger3', 'l_middle_finger3') < .05
        self.assertGreater(contact.sum(), 85)
        self.assertTrue(np.all(p['r_middle_finger3'][contact, 2] > p['head'][contact, 2] + .18))

    def test_wave_beckon_and_cheer(self):
        p = self.positions['wave']
        self.assertEqual(entries(p['r_middle_finger3'][:, 0] > .42), 3)
        p = self.positions['beckon']
        self.assertEqual(entries(separation(p, 'r_middle_finger3', 'r_hand') < .14), 3)
        p = self.positions['cheer']
        self.assertEqual(entries(p['r_hand'][:, 2] > 1.9), 3)
        self.assertEqual(entries(p['l_hand'][:, 2] > 1.9), 2)

    def test_shrug_curtsy_and_facepalm(self):
        p = self.positions['shrug']
        height = (p['r_shoulder'][:, 2] + p['l_shoulder'][:, 2]) / 2
        self.assertGreater(height.max() - height[0], .04)
        self.assertGreater(separation(p, 'r_hand', 'l_hand').max(), 1.)
        p = self.positions['curtsy']
        self.assertLess(np.ptp(p['head'][:, 1]), .16)
        self.assertGreater(np.ptp(p['l_knee'][:, 1]), .09)
        self.assertGreater(p['r_foot'][0,1]-p['r_foot'][135,1], .12)
        p = self.positions['facepalm']
        near = separation(p, 'r_middle_finger1', 'head')
        self.assertGreater(np.count_nonzero(near < .21), 110)
        self.assertGreater(near.min(), .15)


if __name__ == '__main__':
    unittest.main()
