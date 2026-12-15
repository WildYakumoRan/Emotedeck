"""Translation tracks, the ground hard constraint and the rebuilt curtsy."""
import copy
import unittest
import numpy as np
from scipy.spatial.transform import Rotation

import deck
from deck import lab


def rest_world():
    world = {}
    for bone in lab.rest_bones():
        parent = bone['parent']
        Rp, pp = world.get(parent, (np.eye(3), np.zeros(3)))
        world[bone['index']] = (Rp @ Rotation.from_quat(bone['quaternion']).as_matrix(),
                                pp + Rp @ np.array(bone['position'], dtype=float))
    return {bone['name']: world[bone['index']] for bone in lab.rest_bones()}


def clip_world(action, t):
    clip = lab.Clip(lab.bake(action))
    return lab._world_pose(clip.rotations(t), clip.positions(t))


def contact_z(world, name):
    R, p = world[lab.NAME_INDEX[name]]
    return [float((p + R @ np.array(point))[2]) for point in lab.FOOT_CONTACTS[name]]


class MotionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.project = deck.default_project()
        cls.curtsy = next(a for a in cls.project['actions'] if a['id'] == 'curtsy')
        cls.wave = next(a for a in cls.project['actions'] if a['id'] == 'wave')

    def test_translation_tracks_bake_into_native_position_channels(self):
        action = copy.deepcopy(self.wave)
        action.update(id='move-test', slot=0, ground=False,
                      translations={'l_hand': [{'t': 0, 'p': [0., 0., 0.]},
                                               {'t': 1., 'p': [.12, -.07, .03]},
                                               {'t': action['duration'], 'p': [0., 0., 0.]}]})
        lab.validate(dict(format='skyhop-motion-project', rigSignature=lab.SIGNATURE, actions=[action]))
        body = lab.bake(action)
        clip = lab.Clip(body)
        index = lab.NAMES.index('l_hand')
        rest = np.array(lab.BONES['l_hand']['pose'][9:12], dtype=float)
        for t, expected in ((0., [0., 0., 0.]), (.5, [.06, -.035, .015]), (1., [.12, -.07, .03])):
            actual = clip.positions(t)[index] - rest
            self.assertLess(float(np.abs(actual - expected).max()), .0012, t)
        from retarget_clips import streams
        rotation_count = sum(channel == 3 for _, channel in streams(body, 90)[0][2])
        position_count = sum(channel == 2 for _, channel in streams(body, 90)[0][2])
        self.assertEqual(rotation_count, 90)
        self.assertEqual(position_count, 1)

    def test_ground_constraint_settles_lowest_sole_on_rest_plane(self):
        grounded = copy.deepcopy(self.curtsy)
        grounded['translations'] = {}
        ungrounded = copy.deepcopy(grounded)
        ungrounded['id'] = 'ungrounded-test'
        ungrounded['slot'] = 0
        ungrounded['ground'] = False
        lab.validate(dict(format='skyhop-motion-project', rigSignature=lab.SIGNATURE,
                          actions=[grounded, ungrounded]))
        worst = 0.
        highest_ungrounded = 0.
        for t in (0., .5, .8, 1.2, 1.5, 2., 2.5, 3.):
            low = lab._contact_min_z(clip_world(grounded, t))
            worst = max(worst, abs(low - lab.GROUND_PLANE))
            highest_ungrounded = max(highest_ungrounded, lab._contact_min_z(clip_world(ungrounded, t)))
        self.assertLess(worst, .002)
        self.assertGreater(highest_ungrounded, lab.GROUND_PLANE + .05)

    def test_root_translation_is_applied_after_grounding(self):
        action = copy.deepcopy(self.curtsy)
        action.update(id='root-test', slot=0)
        action['rootTranslation'] = [{'t': 0, 'p': [0., 0., 0.]},
                                     {'t': 1.5, 'p': [.10, .20, 0.]},
                                     {'t': 3., 'p': [0., 0., 0.]}]
        lab.validate(dict(format='skyhop-motion-project', rigSignature=lab.SIGNATURE, actions=[action]))
        base = clip_world(self.curtsy, .75)
        shifted = clip_world(action, .75)
        for name in ('head', 'l_hand', 'l_foot', 'r_ball'):
            movement = shifted[lab.NAME_INDEX[name]][1] - base[lab.NAME_INDEX[name]][1]
            self.assertLess(float(np.abs(movement - np.array([.05, .10, 0.])).max()), .002, name)
        self.assertLess(abs(lab._contact_min_z(shifted) - lab.GROUND_PLANE), .002)
        lifted = copy.deepcopy(action)
        lifted['id'] = 'root-height-test'
        lifted['rootTranslation'] = [{'t': 0, 'p': [.10, .20, .05]}, {'t': 3., 'p': [.10, .20, .05]}]
        lab.validate(dict(format='skyhop-motion-project', rigSignature=lab.SIGNATURE, actions=[lifted]))
        self.assertAlmostEqual(lab._contact_min_z(clip_world(lifted, 1.)), lab.GROUND_PLANE + .05, delta=.002)

    def test_curtsy_center_step_open_arms_and_nod(self):
        start = clip_world(self.curtsy, 0.)
        end = clip_world(self.curtsy, self.curtsy['duration'])
        deep = clip_world(self.curtsy, 1.3)
        self.assertLess(np.linalg.norm(start[lab.NAME_INDEX['r_ball']][1] - end[lab.NAME_INDEX['r_ball']][1]), .002)
        left_ankle = start[lab.NAME_INDEX['l_foot']][1]
        right_ball = deep[lab.NAME_INDEX['r_ball']][1]
        hips = deep[lab.NAME_INDEX['hips']][1]
        self.assertGreater(right_ball[0], .03)
        self.assertGreater(right_ball[0] - hips[0], .07)
        self.assertLess(left_ankle[1] - right_ball[1], .06)
        for name in ('l_foot', 'l_ball', 'l_toe', 'r_ball', 'r_toe'):
            for height in contact_z(deep, name):
                self.assertLess(abs(height - lab.GROUND_PLANE), .004, name)
        for height in contact_z(deep, 'r_foot'):
            self.assertGreater(height, lab.GROUND_PLANE + .035)
        for side in ('l', 'r'):
            hand, elbow, shoulder = (deep[lab.NAME_INDEX[side + n]] for n in ('_hand', '_elbow', '_shoulder'))
            outward = -1 if side == 'l' else 1
            palm = hand[0] @ np.array([0., 0., -1.])
            fingers = hand[0] @ np.array([outward, 0., 0.])
            self.assertGreater(hand[1][0] * outward - shoulder[1][0] * outward, .25)
            self.assertLess(abs(hand[1][2] - elbow[1][2]), .02)
            self.assertLess(palm[2], -.95)
            self.assertGreater(fingers[0], .95)
        head = deep[lab.NAME_INDEX['head']][0]
        forward = head @ np.array([0., 0., -1.])
        self.assertLess(forward[2], -.10)
        chest = deep[lab.NAME_INDEX['chest']][0]
        rest_chest = rest_world()['chest'][0]
        self.assertLess(Rotation.from_matrix(rest_chest.T @ chest).magnitude(), np.radians(2.))
        # The swinging foot is the only one off the floor during the step.
        swing = clip_world(self.curtsy, .5)
        self.assertGreater(min(contact_z(swing, 'r_ball')), lab.GROUND_PLANE + .01)
        self.assertLess(abs(min(contact_z(swing, 'l_foot')) - lab.GROUND_PLANE), .004)


if __name__ == '__main__':
    unittest.main()
