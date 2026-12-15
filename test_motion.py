"""Translation tracks, the ground hard constraint and the rebuilt curtsy."""
import copy
import math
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
        cls.curtsy_clip = lab.Clip(lab.bake(cls.curtsy))

    def curtsy_world(self, t):
        return lab._world_pose(self.curtsy_clip.rotations(t), self.curtsy_clip.positions(t))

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

    def test_curtsy_plants_left_foot_points_right_toe_bends_knees_opens_arms_and_leans(self):
        start = self.curtsy_world(0.)
        end = self.curtsy_world(self.curtsy['duration'])
        peak_t = 1.323529
        deep = self.curtsy_world(peak_t)
        self.assertLess(np.linalg.norm(start[lab.NAME_INDEX['r_toe']][1] - end[lab.NAME_INDEX['r_toe']][1]), .002)
        left_start = start[lab.NAME_INDEX['l_foot']][1]
        for t in (.5, 1., peak_t, 1.8, 2.6):
            left = self.curtsy_world(t)[lab.NAME_INDEX['l_foot']][1]
            self.assertLess(float(np.abs(left - left_start).max()), .007, t)
        left_ankle = deep[lab.NAME_INDEX['l_foot']][1]
        hips = deep[lab.NAME_INDEX['hips']][1]
        self.assertLess(abs(hips[0] - left_ankle[0]), .04)
        rest = rest_world()
        heel = np.array([rest['l_foot'][1][0], rest['l_foot'][1][1] - .06, lab.GROUND_PLANE])
        target = heel + .18 * np.array([1., -1., 0.]) / math.sqrt(2.)
        target[2] = rest['r_toe'][1][2]
        right_toe = deep[lab.NAME_INDEX['r_toe']][1]
        self.assertLess(float(np.linalg.norm(right_toe - target)), .008)
        for name in ('l_foot', 'l_ball', 'l_toe', 'r_toe'):
            for height in contact_z(deep, name):
                self.assertLess(abs(height - lab.GROUND_PLANE), .004, name)
        for name in ('r_ball', 'r_foot'):
            for height in contact_z(deep, name):
                self.assertGreater(height, lab.GROUND_PLANE + .035, name)
        for side in ('l', 'r'):
            hip, knee, ankle = (deep[lab.NAME_INDEX[side + n]][1] for n in ('_thigh', '_knee', '_foot'))
            self.assertGreater(knee[1], hip[1] + .02, side)
            self.assertGreater(knee[1], ankle[1] + .02, side)
            self.assertGreater(knee[0], min(hip[0], ankle[0]) - .02, side)
            self.assertLess(knee[0], max(hip[0], ankle[0]) + .02, side)
        # Weight shift, right-foot travel, knees and arms all start together.
        early = self.curtsy_world(.4)
        self.assertLess(early[lab.NAME_INDEX['hips']][1][0] - start[lab.NAME_INDEX['hips']][1][0], -.08)
        toe_travel = early[lab.NAME_INDEX['r_toe']][1] - start[lab.NAME_INDEX['r_toe']][1]
        self.assertGreater(float(np.linalg.norm(toe_travel[:2])), .04)
        self.assertGreater(toe_travel[2], .008)
        self.assertGreater(early[lab.NAME_INDEX['l_knee']][1][1] - start[lab.NAME_INDEX['l_knee']][1][1], .03)
        self.assertGreater(np.linalg.norm(early[lab.NAME_INDEX['l_hand']][1] - start[lab.NAME_INDEX['l_hand']][1]), .05)
        self.assertLess(early[lab.NAME_INDEX['hips']][1][2], start[lab.NAME_INDEX['hips']][1][2] - .01)
        # The toe arrives first; the squat continues down a little farther.
        touch = self.curtsy_world(1.10)
        self.assertLess(min(contact_z(touch, 'r_toe')), lab.GROUND_PLANE + .006)
        self.assertGreater(touch[lab.NAME_INDEX['hips']][1][2] - hips[2], .005)
        around = [self.curtsy_world(t)[lab.NAME_INDEX['hips']][1][2] for t in (1.45, 1.60, 1.75)]
        self.assertGreater(abs(around[1] - around[0]), .01)
        self.assertGreater(abs(around[2] - around[1]), .01)
        # The recovery starts fast and settles slowly (more distance in its first half).
        rise_mid = self.curtsy_world((peak_t + 2.176471) / 2.)[lab.NAME_INDEX['hips']][1][2]
        rise_end = self.curtsy_world(2.176471)
        self.assertGreater(rise_mid - hips[2],
                           rise_end[lab.NAME_INDEX['hips']][1][2] - rise_mid + .02)
        chest_rot = deep[lab.NAME_INDEX['chest']][0]
        for side in ('l', 'r'):
            hand, elbow, shoulder = (deep[lab.NAME_INDEX[side + n]] for n in ('_hand', '_elbow', '_shoulder'))
            outward = -1 if side == 'l' else 1
            upper = elbow[1] - shoulder[1]
            forearm = hand[1] - elbow[1]
            elbow_angle = math.degrees(math.acos(np.clip(
                np.dot(-upper, forearm) / np.linalg.norm(upper) / np.linalg.norm(forearm), -1., 1.)))
            self.assertGreater(elbow_angle, 100., side)
            self.assertLess(elbow_angle, 125., side)
            local_fore = (chest_rot.T @ forearm) / np.linalg.norm(forearm)
            self.assertGreater(local_fore[1] * outward, .80, side)
            self.assertGreater(local_fore[2], .20, side)
            local_upper = chest_rot.T @ upper
            self.assertLess(local_upper[0], -.25, side)
            self.assertLess(abs(math.degrees(math.atan2(local_upper[1] * outward,
                                                         -local_upper[0]))), 20., side)
            palm = hand[0] @ np.array([0., 0., -1.])
            fingers = hand[0] @ np.array([1., 0., 0.])
            self.assertLess(palm[2], -.95)
            self.assertGreater(fingers[0] * outward, .80, side)
            self.assertGreater(fingers[1], .20, side)
            self.assertLess(abs(fingers[2]), .20)
            finger_span = {}
            for digit in ('index', 'middle', 'ring', 'pinky'):
                base = hand[0].T @ (deep[lab.NAME_INDEX[side + '_' + digit + '_finger1']][1] - hand[1])
                tip = hand[0].T @ (deep[lab.NAME_INDEX[side + '_' + digit + '_finger3']][1] - hand[1])
                self.assertLess(abs(tip[1] - base[1]), .003, side + ' ' + digit)
                self.assertLess(tip[2], base[2] - .01, side + ' ' + digit)
                finger_span[digit] = (base[1], tip[1])
            self.assertLess(abs((finger_span['pinky'][1] - finger_span['index'][1]) -
                                (finger_span['pinky'][0] - finger_span['index'][0])), .005, side)
        for name in ('l_clavicle', 'r_clavicle', 'l_shoulder', 'r_shoulder'):
            self.assertEqual(len(self.curtsy['tracks'][name]), 1, name)
        head = deep[lab.NAME_INDEX['head']][0]
        forward = head @ np.array([0., 0., -1.])
        self.assertLess(forward[2], -.10)
        rest_chest = rest_world()['chest'][0]
        lean = Rotation.from_matrix(rest_chest.T @ chest_rot)
        self.assertGreater(math.degrees(lean.magnitude()), 4.6)
        self.assertLess(math.degrees(lean.magnitude()), 5.4)
        world_lean = Rotation.from_matrix(chest_rot @ rest_chest.T)
        self.assertLess(world_lean.as_rotvec()[0], -.05)
        for world in (start, end, rise_end):
            upright = Rotation.from_matrix(rest_chest.T @ world[lab.NAME_INDEX['chest']][0])
            self.assertLess(math.degrees(upright.magnitude()), .3)


if __name__ == '__main__':
    unittest.main()
