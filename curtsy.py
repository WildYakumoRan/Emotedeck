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
    return u * u * u * (u * (u * 6 - 15) + 10)


def rise_progress(u, ramp=.10):
    """Quadratic ease-out rise, with a short smooth acceleration at the bottom."""
    if u <= 0.:
        return 0.
    if u >= 1.:
        return 1.
    if u <= ramp:
        return u * u / ramp
    return 1. - (1. - u) ** 2 / (1. - ramp)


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
KNEE_FORWARD = {'l': np.array([0., 1., 0.]), 'r': np.array([0., 1., 0.])}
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
    wave = next(a for a in json.loads((ROOT / 'defaults.json').read_bytes()) if a['id'] == 'wave')
    idle = {name: keys[0]['q'] for name, keys in wave['tracks'].items()}
    idle_quats = {name: R.from_quat(q) for name, q in idle.items()}

    r_foot_rest = rotation('r_foot')
    r_foot_rest_q = R.from_matrix(r_foot_rest)
    r_toe_rest = position('r_toe').copy()
    foot_to_toe = r_foot_rest.T @ (position('r_toe') - position('r_foot'))
    left_heel = np.array([position('l_foot')[0], position('l_foot')[1] - .06, lab.GROUND_PLANE])
    plant_toe = left_heel + .18 * np.array([1., -1., 0.]) / math.sqrt(2.)
    plant_toe[2] = position('r_toe')[2]
    pre_foot_q = R.from_euler('x', -10., degrees=True) * r_foot_rest_q
    plant_foot_q = (R.from_euler('z', -35., degrees=True) *
                    R.from_euler('x', -55., degrees=True) * r_foot_rest_q)
    idle_world = fk(idle)
    # Keep the four fingers together, keeping the relaxed finger curl from idle
    # while dropping the wave's spread component.
    for side in 'lr':
        for finger in ('index', 'middle', 'ring', 'pinky'):
            for joint in (1, 2, 3):
                name = f'{side}_{finger}_finger{joint}'
                rest = local_rest_rotation(name).as_matrix()
                final_idle = rest @ R.from_quat(idle[name]).as_matrix()
                # ZYX: Z is the wave's abduction, Y is the natural finger curl.
                flex = R.from_euler('y', R.from_matrix(final_idle).as_euler('ZYX', degrees=True)[1],
                                    degrees=True)
                idle[name] = (local_rest_rotation(name).inv() * flex).as_quat().tolist()

    # The blue reference is the client's left-elbow key at 1.296 s: the upper
    # arm is still idle, the forearm points out to the side and naturally
    # forward.  Mirror the same relative elbow rotation to the right arm.
    blue_elbow = np.array([-0.2360661536265828, -0.5476771953112042,
                           -0.08838444506730553, 0.7978161760193562])
    blue_elbow = R.from_quat(blue_elbow / np.linalg.norm(blue_elbow))
    reflection = np.diag([-1., 1., 1.])
    elbow_world = {}
    elbow_target = {}
    for side in 'lr':
        shoulder, elbow = side + '_shoulder', side + '_elbow'
        shoulder_idle = R.from_matrix(idle_world[shoulder][0])
        elbow_idle = R.from_matrix(idle_world[elbow][0])
        if side == 'l':
            elbow_world[side] = shoulder_idle * local_rest_rotation(elbow) * blue_elbow
            elbow_target[side] = blue_elbow.as_quat()
        else:
            relative = elbow_world['l'] * R.from_matrix(idle_world['l_elbow'][0]).inv()
            mirrored = R.from_matrix(reflection @ relative.as_matrix() @ reflection)
            elbow_world[side] = mirrored * elbow_idle
            elbow_target[side] = (local_rest_rotation(elbow).inv() *
                                  (shoulder_idle.inv() * elbow_world[side])).as_quat()

    arm_target = {}
    up = np.array([0., 0., 1.])
    for side in 'lr':
        elbow, hand = side + '_elbow', side + '_hand'
        elbow_idle = R.from_matrix(idle_world[elbow][0])
        fore_idle = np.array(idle_world[hand][1]) - np.array(idle_world[elbow][1])
        forearm_open = (elbow_world[side] * elbow_idle.inv()).apply(fore_idle)
        finger_dir = forearm_open.copy()
        finger_dir[2] = 0.
        finger_dir /= np.linalg.norm(finger_dir)
        hand_flat = R.from_matrix(np.column_stack((finger_dir, np.cross(up, finger_dir), up)))
        hand_local = elbow_world[side].inv() * hand_flat
        hand_delta = local_rest_rotation(hand).inv() * hand_local
        arm_target[side] = {'elbow': elbow_target[side], 'hand': hand_delta.as_quat()}

    # The previous cut had its lowest point at 1.575 s and finished rising at
    # 2.30 s.  Stretch that recovery by 1/0.85 while keeping the same total
    # length, so the rise is exactly 0.85x its former average speed.
    old_peak, old_rise_end, old_duration = 1.575, 2.30, 3.0
    recovery_rate = .85
    peak = old_duration - (old_duration - old_peak) / recovery_rate
    rise_end = peak + (old_rise_end - old_peak) / recovery_rate

    def recovered(old_t):
        return peak + (old_t - old_peak) / recovery_rate

    def depth_at(t):
        if t <= .10:
            return 0.
        if t < peak:
            u = (t - .10) / (peak - .10)
            return .5 - .5 * math.cos(math.pi * u)
        if t < rise_end:
            u = (t - peak) / (rise_end - peak)
            return 1. - rise_progress(u)
        return 0.

    lean_shares = {'spine1': 2.0, 'spine2': 1.5, 'chest': 1.5}
    lean_axes = {
        name: R.from_matrix(rotation(name)).inv().apply(np.array([-1., 0., 0.]))
        for name in lean_shares
    }
    critical = [.10, 1.10, 1.22, peak, rise_end,
                recovered(1.55), recovered(1.95), recovered(2.30),
                recovered(2.55), recovered(2.70), recovered(2.92)]
    times = np.unique(np.round(np.concatenate([
        np.linspace(0, duration, round(duration * 30) + 1), critical]), 6))

    def arm_pose(side, weight):
        elbow, hand, twist = (side + n for n in ('_elbow', '_hand', '_hand_twist'))
        elbow_q = Slerp([0., 1.], R.concatenate([
            R.from_quat(idle[elbow]), R.from_quat(arm_target[side]['elbow'])]))(weight)
        hand_q = Slerp([0., 1.], R.concatenate([
            R.from_quat(idle[hand]), R.from_quat(arm_target[side]['hand'])]))(weight)
        return {elbow: elbow_q.as_quat(), hand: hand_q.as_quat(),
                twist: hand_twist(hand_q.as_quat())}

    rotations = {name: [] for name in (
        'l_thigh', 'l_knee', 'l_foot', 'r_thigh', 'r_knee', 'r_foot', 'neck', 'head',
        'spine1', 'spine2', 'chest',
        'l_elbow', 'l_hand', 'l_hand_twist', 'r_elbow', 'r_hand', 'r_hand_twist')}
    shifts = []
    reach_failures = []
    for t in times:
        weight = ease(t, 0.05, 0.55) * (1 - ease(t, recovered(2.30), recovered(2.92)))
        depth = depth_at(t)
        roll = ease(t, 0.02, 0.42) * (1 - ease(t, recovered(2.30), recovered(2.92)))
        out = ease(t, 0.10, 1.10)
        back = ease(t, recovered(1.95), recovered(2.70))
        placement = out - back
        lift = 0.04 * (math.sin(math.pi * out) + (math.sin(math.pi * back) if back > 0 else 0))
        shift = np.array([-0.17 * weight, -0.03 * weight, -0.15 * depth])
        activity = 1 - (1 - weight) * (1 - depth) * (1 - placement) * (1 - roll)
        left_pole = REST_POLE['l'] * (1 - activity) + KNEE_FORWARD['l'] * activity
        left_pole /= np.linalg.norm(left_pole)
        right_pole = REST_POLE['r'] * (1 - activity) + KNEE_FORWARD['r'] * activity
        right_pole /= np.linalg.norm(right_pole)
        shifts.append(shift)

        # Left foot is fixed flat; the supporting leg bends toward the front.
        left_result, left_ok = leg('l', position('l_thigh') + shift, position('l_foot'),
                                   rotation('l_foot'), left_pole)

        # The right toe touches 45 degrees to the right behind the left heel.
        right_base = Slerp([0., 1.], R.concatenate([r_foot_rest_q, pre_foot_q]))(roll)
        right_q = Slerp([0., 1.], R.concatenate([right_base, plant_foot_q]))(placement)
        toe_target = r_toe_rest + placement * (plant_toe - r_toe_rest) + np.array([0, 0, lift])
        ankle_target = toe_target - right_q.apply(foot_to_toe)
        right_result, right_ok = leg('r', position('r_thigh') + shift, ankle_target,
                                     right_q.as_matrix(), right_pole)
        if not (left_ok and right_ok):
            reach_failures.append(round(float(t), 3))
        for name, key in [('l_thigh', 'thigh'), ('l_knee', 'knee'), ('l_foot', 'foot'),
                          ('r_thigh', 'thigh'), ('r_knee', 'knee'), ('r_foot', 'foot')]:
            rotations[name].append(left_result[key] if name[0] == 'l' else right_result[key])

        for name, share in lean_shares.items():
            lean = R.from_rotvec(lean_axes[name] * math.radians(share * depth))
            rotations[name].append(lean.as_quat())
        nod = ease(t, 0.08, 1.22) * (1 - ease(t, recovered(1.55), recovered(2.30)))
        for name, degrees in [('neck', 3.0), ('head', 5.0)]:
            delta = R.from_euler('y', degrees * nod, degrees=True)
            rotations[name].append((idle_quats[name] * delta).as_quat())
        arms = ease(t, 0.05, 1.22) * (1 - ease(t, recovered(1.55), recovered(2.55)))
        for side in 'lr':
            result = arm_pose(side, arms)
            for name in (side + '_elbow', side + '_hand', side + '_hand_twist'):
                rotations[name].append(result[name])

    for name in ('l_thigh', 'l_knee', 'l_foot', 'r_thigh', 'r_knee', 'r_foot'):
        rotations[name][0] = np.array([0., 0., 0., 1.])
        rotations[name][-1] = np.array([0., 0., 0., 1.])
    for name in ('neck', 'head'):
        rotations[name][0] = np.array(idle[name])
        rotations[name][-1] = np.array(idle[name])
    for name in ('l_elbow', 'l_hand', 'l_hand_twist', 'r_elbow', 'r_hand', 'r_hand_twist'):
        rotations[name][0] = np.array(idle[name])
        rotations[name][-1] = np.array(idle[name])

    tracks = {}
    for name, q in idle.items():
        if name not in rotations:
            tracks[name] = [{'t': 0, 'q': q}]
    for name, values in rotations.items():
        fine = ((name.startswith(('l_', 'r_')) and ('thigh' in name or 'knee' in name or 'foot' in name or 'ball' in name))
                or name in lean_shares)
        tolerance = 0.05 if fine else 0.35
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
