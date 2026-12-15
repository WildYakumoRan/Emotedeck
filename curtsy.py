"""Build the grounded, in-place curtsy from the shared native rig."""
import json
import math
import sys
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation as R, Slerp

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT.parent / 'SkyHop'), str(ROOT.parent / 'SkyHop' / 'editor')]
from editor import server as lab
from mocap import simplify

BONES = {b['name']: b for b in lab.rest_bones()}
WORLD = {}
for b in lab.rest_bones():
    parent = b['parent']
    Rp, pp = WORLD.get(parent, (np.eye(3), np.zeros(3)))
    WORLD[b['index']] = (Rp @ R.from_quat(b['quaternion']).as_matrix(),
                         pp + Rp @ np.array(b['position'], dtype=float))
BY_INDEX = {b['index']: n for n, b in BONES.items()}


def world(name):
    return WORLD[BONES[name]['index']]


def position(name):
    return world(name)[1]


def rotation(name):
    return world(name)[0]


def local_rest_rotation(name):
    return R.from_quat(BONES[name]['quaternion'])


def ease(t, a, b):
    if b <= a:
        return float(t >= b)
    u = min(1.0, max(0.0, (t - a) / (b - a)))
    return u * u * (3 - 2 * u)


def rest_pole(side):
    hip, knee, ankle = (position(side + s) for s in ('_thigh', '_knee', '_foot'))
    l1 = np.linalg.norm(knee - hip)
    l2 = np.linalg.norm(ankle - knee)
    d = ankle - hip
    dist = np.linalg.norm(d)
    along = (l1 * l1 - l2 * l2 + dist * dist) / (2 * dist)
    pole = knee - (hip + along * d / dist)
    return pole / np.linalg.norm(pole)


REST_POLE = {s: rest_pole(s) for s in 'lr'}
OPEN_POLE = {'l': np.array([-0.42, 1.0, -0.02]), 'r': np.array([0.24, 1.0, -0.02])}
LEG_LENGTH = {s: (np.linalg.norm(position(s + '_knee') - position(s + '_thigh')),
                  np.linalg.norm(position(s + '_foot') - position(s + '_knee'))) for s in 'lr'}


def leg(side, hip, target, foot_world, pole, ball_world=None):
    thigh, knee, foot = (side + n for n in ('_thigh', '_knee', '_foot'))
    l1, l2 = LEG_LENGTH[side]
    d = target - hip
    distance = float(np.linalg.norm(d))
    reachable = abs(l1 - l2) + 1e-5 < distance < l1 + l2 - 1e-5
    d = d / max(distance, 1e-9)
    distance = min(max(distance, abs(l1 - l2) + 1e-5), l1 + l2 - 1e-5)
    along = (l1 * l1 - l2 * l2 + distance * distance) / (2 * distance)
    height = math.sqrt(max(0.0, l1 * l1 - along * along))
    p = pole - d * np.dot(pole, d)
    p /= np.linalg.norm(p)
    knee_pos = hip + along * d + height * p
    u = (knee_pos - hip) / l1
    n = np.cross(d, p)
    n /= np.linalg.norm(n)
    q_thigh = R.from_matrix(np.column_stack((u, np.cross(n, u), n)))
    rest_knee = local_rest_rotation(knee)
    guess = q_thigh * rest_knee
    foot_local = np.array(BONES[foot]['position'], dtype=float)
    v0 = guess.apply(foot_local)
    v0 /= np.linalg.norm(v0)
    v = (target - knee_pos)
    v /= np.linalg.norm(v)
    theta = math.atan2(np.dot(np.cross(v0, v), n), np.dot(v0, v))
    q_knee = R.from_rotvec(n * theta) * guess
    d_thigh = local_rest_rotation(thigh).inv() * (R.from_matrix(rotation('hips')).inv() * q_thigh)
    d_knee = rest_knee.inv() * (q_thigh.inv() * q_knee)
    d_foot = local_rest_rotation(foot).inv() * (q_knee.inv() * R.from_matrix(foot_world))
    result = {'thigh': d_thigh.as_quat(), 'knee': d_knee.as_quat(), 'foot': d_foot.as_quat()}
    if ball_world is not None:
        ball = side + '_ball'
        result['ball'] = (local_rest_rotation(ball).inv() *
                          (R.from_matrix(foot_world).inv() * R.from_matrix(ball_world))).as_quat()
    return result, reachable


def simplify_positions(times, positions, tolerance=0.0005):
    values = np.array(positions)
    keep = {0, len(times) - 1}
    todo = [(0, len(times) - 1)]
    while todo:
        a, b = todo.pop()
        if b <= a + 1:
            continue
        w = (times[a + 1:b] - times[a]) / (times[b] - times[a])
        estimate = values[a] + w[:, None] * (values[b] - values[a])
        error = np.linalg.norm(estimate - values[a + 1:b], axis=1)
        i = int(error.argmax())
        if error[i] > tolerance:
            m = a + 1 + i
            keep.add(m)
            todo.extend(((a, m), (m, b)))
    return [{'t': round(float(times[i]), 6), 'p': [round(float(x), 6) for x in values[i]]} for i in sorted(keep)]


def fk(offsets):
    world = {}
    for bone in lab.rest_bones():
        parent = bone['parent']
        Rp, pp = world.get(parent, (np.eye(3), np.zeros(3)))
        q = R.from_quat(bone['quaternion'])
        if bone['name'] in offsets:
            q = q * R.from_quat(offsets[bone['name']])
        world[bone['index']] = (Rp @ q.as_matrix(), pp + Rp @ np.array(bone['position'], dtype=float))
    return {bone['name']: world[bone['index']] for bone in lab.rest_bones()}


def align(a, b):
    a = a / np.linalg.norm(a)
    b = b / np.linalg.norm(b)
    cross = np.cross(a, b)
    size = np.linalg.norm(cross)
    if size < 1e-9:
        return R.identity() if np.dot(a, b) > 0 else R.from_rotvec(np.pi * np.array([1., 0., 0.]))
    return R.from_rotvec(cross / size * math.atan2(size, np.dot(a, b)))


def hand_twist(quaternion):
    """The rig gives the wrist twist bone 60% of the hand's local X twist."""
    q = np.array(quaternion, dtype=float)
    q /= np.linalg.norm(q)
    if q[3] < 0:
        q = -q
    twist = np.array([q[0], 0., 0., q[3]])
    size = np.linalg.norm(twist)
    if size < 1e-9:
        return R.identity().as_quat()
    twist /= size
    return R.from_rotvec(np.array([2 * math.atan2(twist[0], twist[3]) * .6, 0., 0.])).as_quat()


def build():
    duration = 3.0
    times = np.round(np.linspace(0, duration, round(duration * 30) + 1), 6)
    wave = next(a for a in json.loads((ROOT / 'defaults.json').read_bytes()) if a['id'] == 'wave')
    idle = {name: keys[0]['q'] for name, keys in wave['tracks'].items()}
    idle_quats = {name: R.from_quat(q) for name, q in idle.items()}

    p_ball_local = rotation('r_foot').T @ (position('r_ball') - position('r_foot'))
    r_foot_rest = rotation('r_foot')
    r_ball_rest = rotation('r_ball')
    right_ball = position('r_ball').copy()
    target_ball = np.array([0.050, -0.120, 0.0081])
    idle_world = fk(idle)

    arm_open = {'l': np.array([-0.55, 0.10, 1.20]), 'r': np.array([0.55, 0.10, 1.20])}
    arm_pole_open = {'l': np.array([-0.20, -0.30, -1.0]), 'r': np.array([0.20, -0.30, -1.0])}

    def arm_pose(side, weight):
        shoulder, elbow, hand, twist = (side + n for n in ('_shoulder', '_elbow', '_hand', '_hand_twist'))
        S = idle_world[shoulder][1]
        E0 = idle_world[elbow][1]
        W0 = idle_world[hand][1]
        L1 = np.linalg.norm(E0 - S)
        L2 = np.linalg.norm(W0 - E0)
        Qs0 = R.from_matrix(idle_world[shoulder][0])
        Qe0 = R.from_matrix(idle_world[elbow][0])
        Qh0 = R.from_matrix(idle_world[hand][0])
        W = W0 + weight * (arm_open[side] - W0)
        outward = np.array([-1., 0., 0.]) if side == 'l' else np.array([1., 0., 0.])
        up = np.array([0., 0., 1.])
        Qh_open = R.from_matrix(np.column_stack((outward, np.cross(up, outward), up)))
        Qh = Slerp([0., 1.], R.concatenate([Qh0, Qh_open]))(weight)
        d = W - S
        distance = float(np.linalg.norm(d))
        reachable = abs(L1 - L2) + 1e-5 < distance < L1 + L2 - 1e-5
        d /= distance
        along = (L1 * L1 - L2 * L2 + distance * distance) / (2 * distance)
        height = math.sqrt(max(0., L1 * L1 - along * along))
        pole = E0 - (S + along * d)
        pole /= np.linalg.norm(pole)
        pole = pole * (1 - weight) + arm_pole_open[side] * weight
        pole -= d * np.dot(pole, d)
        pole /= np.linalg.norm(pole)
        E = S + along * d + height * pole
        Qs = align(E0 - S, E - S) * Qs0
        Qe = align(W0 - E0, W - E) * Qe0
        parent = next(b['name'] for b in lab.rest_bones() if b['index'] == BONES[shoulder]['parent'])
        Qparent = R.from_matrix(idle_world[parent][0])
        d_shoulder = local_rest_rotation(shoulder).inv() * (Qparent.inv() * Qs)
        d_elbow = local_rest_rotation(elbow).inv() * (Qs.inv() * Qe)
        d_hand = local_rest_rotation(hand).inv() * (Qe.inv() * Qh)
        return {
            shoulder: d_shoulder.as_quat(),
            elbow: d_elbow.as_quat(),
            hand: d_hand.as_quat(),
            twist: hand_twist(d_hand.as_quat()),
        }, reachable

    rotations = {name: [] for name in (
        'l_thigh', 'l_knee', 'l_foot', 'r_thigh', 'r_knee', 'r_foot', 'r_ball', 'neck', 'head',
        'l_shoulder', 'l_elbow', 'l_hand', 'l_hand_twist', 'r_shoulder', 'r_elbow', 'r_hand', 'r_hand_twist')}
    shifts = []
    reach_failures = []
    for t in times:
        weight = ease(t, 0.05, 0.32) * (1 - ease(t, 2.25, 2.62))
        depth = ease(t, 0.30, 0.95) * (1 - ease(t, 1.90, 2.50))
        out = ease(t, 0.20, 0.80)
        back = ease(t, 2.00, 2.55)
        placement = out - back
        lift = 0.055 * (math.sin(math.pi * out) + (math.sin(math.pi * back) if back > 0 else 0))
        shift = np.array([-0.045 * weight, -0.025 * weight, -0.18 * depth])
        shifts.append(shift)

        # Left leg stays planted; the foot only turns out a little.
        left_q = R.from_euler('z', 6.0 * depth, degrees=True) * R.from_matrix(rotation('l_foot'))
        left_pole = REST_POLE['l'] * (1 - depth) + OPEN_POLE['l'] * depth
        left_pole /= np.linalg.norm(left_pole)
        left_result, left_ok = leg('l', position('l_thigh') + shift, position('l_foot'),
                                   left_q.as_matrix(), left_pole)

        # Right foot settles just right of the centerline, ball planted, heel raised.
        yaw = -25.0 * placement
        pitch = -25.0 * placement
        right_q = R.from_euler('z', yaw, degrees=True) * R.from_euler('x', pitch, degrees=True) * R.from_matrix(r_foot_rest)
        ball_target = right_ball + placement * (target_ball - right_ball) + np.array([0, 0, lift])
        ankle_target = ball_target - right_q.apply(p_ball_local)
        right_pole = REST_POLE['r'] * (1 - depth) + OPEN_POLE['r'] * depth
        right_pole /= np.linalg.norm(right_pole)
        ball_q = R.from_euler('z', yaw, degrees=True) * R.from_matrix(r_ball_rest)
        right_result, right_ok = leg('r', position('r_thigh') + shift, ankle_target,
                                     right_q.as_matrix(), right_pole, ball_q.as_matrix())
        if not (left_ok and right_ok):
            reach_failures.append(round(float(t), 3))
        for name, key in [('l_thigh', 'thigh'), ('l_knee', 'knee'), ('l_foot', 'foot'),
                          ('r_thigh', 'thigh'), ('r_knee', 'knee'), ('r_foot', 'foot'), ('r_ball', 'ball')]:
            rotations[name].append(left_result[key] if name[0] == 'l' else right_result[key])

        nod = ease(t, 0.55, 1.15) * (1 - ease(t, 1.72, 2.25))
        for name, degrees in [('neck', 3.0), ('head', 5.0)]:
            delta = R.from_euler('y', degrees * nod, degrees=True)
            rotations[name].append((idle_quats[name] * delta).as_quat())
        arms = ease(t, 0.25, 1.05) * (1 - ease(t, 1.75, 2.40))
        for side in 'lr':
            result, arm_ok = arm_pose(side, arms)
            if not arm_ok:
                reach_failures.append(('arm', side, round(float(t), 3)))
            for name in (side + '_shoulder', side + '_elbow', side + '_hand', side + '_hand_twist'):
                rotations[name].append(result[name])

    for name in ('l_thigh', 'l_knee', 'l_foot', 'r_thigh', 'r_knee', 'r_foot', 'r_ball'):
        rotations[name][0] = np.array([0., 0., 0., 1.])
        rotations[name][-1] = np.array([0., 0., 0., 1.])
    for name in ('neck', 'head'):
        rotations[name][0] = np.array(idle[name])
        rotations[name][-1] = np.array(idle[name])
    for name in ('l_shoulder', 'l_elbow', 'l_hand', 'l_hand_twist', 'r_shoulder', 'r_elbow', 'r_hand', 'r_hand_twist'):
        rotations[name][0] = np.array(idle[name])
        rotations[name][-1] = np.array(idle[name])

    tracks = {}
    for name, q in idle.items():
        if name not in rotations:
            tracks[name] = [{'t': 0, 'q': q}]
    for name, values in rotations.items():
        tolerance = 0.25 if name.startswith(('l_', 'r_')) and ('thigh' in name or 'knee' in name or 'foot' in name or 'ball' in name) else 0.35
        tracks[name] = simplify(times, values, tolerance=tolerance)
    translations = {'boss': simplify_positions(times, shifts)}
    action = {
        'id': 'curtsy', 'name': '屈膝礼', 'source': 'levitation', 'duration': duration,
        'sourceRate': 1.0, 'sourceStart': 0.0, 'binding': '', 'neutral': True,
        'tracks': tracks, 'translations': translations, 'frames': [], 'curves': {}, 'oscillations': {},
        'slot': 6, 'body': 'full', 'ground': True,
    }
    lab.validate(dict(format='skyhop-motion-project', rigSignature=lab.SIGNATURE, actions=[action]))
    return action, reach_failures


if __name__ == '__main__':
    action, failures = build()
    if failures:
        raise SystemExit('Unreachable leg targets at ' + ', '.join(map(str, failures)))
    print('reach failures', failures, 'tracks', len(action['tracks']))
    print('key counts', {k: len(v) for k, v in action['tracks'].items()})
    print('boss keys', len(action['translations']['boss']))
    (ROOT / 'curtsy-action.json').write_text(json.dumps(action, ensure_ascii=False), 'utf-8')
