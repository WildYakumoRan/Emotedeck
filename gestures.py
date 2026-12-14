"""Original one-shot gestures in SkyHop Motion's editable, neutral-pose format.

The landmarks are choreographed here. SkyHop's monocular retargeter solves the
arms, torso and gaze. Wrist roll and finger articulation are authored separately.
"""
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.spatial.transform import Rotation
from editor import server as lab
import mocap


# Right arm in chest space, mirrored to the left. Wrist coordinates in cm
# about the midpoint of the shoulder line. Each pose also gives an elbow pole,
# clavicle elevation (degrees), finger direction, palm normal and grip (0..1).
DOWN = (.35, -1, -.5)
SIDE = (1, -.4, -.55)
FRONT = (.55, -.1, -1)
WIDE = (1, -.36, -.12)
RELAX = ((29, 10, -55), DOWN, 0, (.08, .34, -1), (-1, .1, -.1), .24)
LIFT = ((36, 31, -27), SIDE, 4, (-.1, 1, .18), (-1, .1, .1), .17)
OPEN = ((23, 38, -10), FRONT, 4, (-.15, 1, .47), (-1, -.12, 0), .055)
TOUCH = ((2.4, 41, -2), (.21, -.1, -1), 5, (0, 1, .53), (-1, 0, 0), 0.)
WAVE_OUT = ((51, 16, 19), (1, .1, -.3), 12, (.40, .15, 1), (.05, 1, -.13), .045)
WAVE_IN = ((30, 20, 20), (1, .15, -.3), 10, (-.59, .15, 1), (-.08, 1, -.08), .04)
HALF = ((51, 17, 17), (1, .08, -.45), 14, (-.19, .25, 1), (-1, .5, 0), .13)
LOVE = ((17.4, 9, 52), WIDE, 22, (-1, 0, .14), (0, 0, -1), .43)
FIST = ((38, 26, 1), SIDE, 8, (-.38, .5, 1), (-1, .1, 0), 1)
HIGH = ((45, 14, 51), WIDE, 20, (.1, 0, 1), (-.8, .7, 0), .95)
WONDER = ((55, 27, -10), (.45, -.25, -.75), 21, (.44, 1, .05), (0, 0, 1), .08)
REST = ((10, 21, -8), FRONT, 2, (-1, 0, .44), (0, -1, 0), .05)
FACE = ((5, 26, 13), FRONT, 3, (-.44, 0, 1), (.12, -1, -.26), .14)
COME = ((27, 50, -1), FRONT, 4, (0, 1, .23), (0, -.23, 1), .04)
CURL = ((25, 42, 5), FRONT, 5, (-.1, 1, .94), (0, -.94, 1), .83)


def choreography():
    # Body keys are time, chest XYZ, gaze XYZ relative to chest, all in degrees.
    # An absent left arm rests at the side. True mirrors the right-hand motion.
    yield 'wave', '挥手', 2.55, [
        (.4, 0, -4, 7, 4, 2, -10), (.98, 3, -3, 6, -3, -4, -7),
        (1.71, 1, -6, 5, 2, -2, -7), (2.25, -1, 1, -2, -3, 0, 1)], [
        (.32, LIFT), (.66, WAVE_OUT), (.94, WAVE_IN), (1.2, WAVE_OUT),
        (1.46, WAVE_IN), (1.73, WAVE_OUT), (1.97, WAVE_IN), (2.23, LIFT)], []
    yield 'clap', '鼓掌', 2.5, [
        (.4, 3, -1, -4, -3, 2, 3), (.72, -2, 0, 0, -5, 0, 0),
        (1.08, 2, 2, 3, 1, -2, -3), (1.49, -1, 1, 2, -6, 0, -2),
        (1.9, 2, 0, -2, 1, 0, 2)], [
        (.45, OPEN), (.67, TOUCH), (.71, TOUCH), (.89, OPEN),
        (1.07, TOUCH), (1.11, TOUCH), (1.29, OPEN), (1.47, TOUCH),
        (1.51, TOUCH), (1.69, OPEN), (1.87, TOUCH), (1.91, TOUCH), (2.1, OPEN)], True
    yield 'heart', '比心', 3.1, [
        (.37, -4, 0, 0, -6, 0, 0), (.95, 3, 0, 0, 6, -1, 0),
        (1.56, 2, -5, 1, -3, -9, 1), (2.12, 0, -4, 0, -5, -6, 0),
        (2.62, -3, 0, 0, 2, 1, 0)], [
        (.34, LIFT), (.68, HALF), (1.05, LOVE), (2.04, LOVE),
        (2.43, HALF), (2.75, LIFT)], True
    yield 'shrug', '耸肩', 2.45, [
        (.29, -4, 0, -3, -3, 1, 4), (.72, 4, -3, 2, -6, -11, -5),
        (1.14, 2, -2, 2, -4, -8, -5), (1.55, 4, 4, 0, 1, 7, 7),
        (2.09, -3, 0, 0, -3, 2, 2)], [
        (.32, LIFT), (.72, WONDER), (1.2, (*WONDER[:2], 12, *WONDER[3:])),
        (1.54, WONDER), (1.95, LIFT)], True
    yield 'cheer', '欢呼', 2.8, [
        (.35, -7, 1, 1, -4, -2, 0), (.77, 6, -5, 3, 11, 0, 0),
        (1.09, -2, 3, -4, -3, 2, 0), (1.45, 5, 3, -3, 6, 5, 0),
        (1.72, 1, 0, 0, 3, 0, 0), (2.06, 6, -4, 4, 8, 2, -2),
        (2.46, -4, 1, -2, -6, -2, 2)], [
        (.38, FIST), (.76, HIGH), (1.1, FIST), (1.41, HIGH), (1.71, FIST),
        (2.05, HIGH), (2.4, FIST)], [
        (.46, FIST), (.87, HIGH), (1.29, FIST), (1.63, HIGH), (2.05, HIGH), (2.4, FIST)]
    spread = ((47, 12, -45), SIDE, 2, (.58, .15, -.82), (-.3, .15, -.94), .09)
    yield 'curtsy', '屈膝礼', 2.75, [
        (.42, 1, 0, 0, 0, 0, 0), (1.18, -5, 2, 0, -9, 0, 0),
        (1.52, -5, 2, 0, -8, 0, 0), (2.26, 0, 0, 0, 0, 0, 0)], [
        (.72, spread), (1.78, spread)], True
    yield 'facepalm', '捂脸', 2.85, [
        (.32, 4, 1, -5, 6, -1, 5), (.74, -6, -2, 4, -14, 2, -3),
        (1.16, -12, 1, 4, -18, 2, -5), (1.65, -11, 2, 4, -18, -2, 4),
        (1.96, -11, 1, 3, -16, 1, -5), (2.54, -2, 0, 0, -8, 0, 0)], [
        (.34, OPEN), (.7, FACE), (1.96, FACE), (2.16, REST), (2.46, OPEN)], []
    yield 'beckon', '招手', 2.7, [
        (.48, -5, 1, 11, 1, -2, -9), (.86, 1, -2, 7, -5, -4, -6),
        (1.22, -5, 2, 10, 2, 0, -10), (1.55, -1, 0, 8, -6, -4, -7),
        (1.95, -5, 1, 10, 1, 0, -9), (2.26, 1, -1, 4, -4, -2, -4)], [
        (.47, COME), (.77, CURL), (1.05, COME), (1.35, CURL), (1.67, COME),
        (1.97, CURL), (2.21, COME)], []


def interpolate(times, keys):
    return PchipInterpolator([t for t, _ in keys], [v for _, v in keys])(times)


def arm_points(rig, prefix, sign, keys, times):
    """Generate elbow and wrist landmarks, using measured arm segment lengths."""
    points = interpolate(times, [(t, [*wrist, *pole, lift, grip])
                                 for t, (wrist, pole, lift, _, _, grip) in keys])
    points[:, :3] = mocap.one_euro(points[:, None, :3] / 100, times, .12)[:, 0]
    clav, shoulder, elbow, hand = (rig.pos[prefix + n] for n in
                                   ('clavicle', 'shoulder', 'elbow', 'hand'))
    upper = np.linalg.norm(shoulder - elbow)
    lower = np.linalg.norm(elbow - hand)
    mirror = np.array([sign, 1, 1])
    for row in points:
        lift = Rotation.from_euler('y', -sign * row[6], degrees=True).as_matrix()
        wrist = row[:3] * mirror - (lift - np.eye(3)) @ (shoulder - clav)
        wrist[0] -= shoulder[0]
        pole = row[3:6] * mirror
        distance = np.linalg.norm(wrist)
        axis = wrist / distance
        reach = np.clip(distance, .18, upper + lower - .018)
        along = (reach**2 + upper**2 - lower**2) / (2 * reach)
        across = mocap.unit(pole - axis * (axis @ pole), mocap.Z)
        joint = along * axis + np.sqrt(upper**2 - along**2) * across
        yield joint, reach * axis, lift, row[7]


def wrist_and_fingers(rig, prefix, sign, keys, times, frames, grips):
    # Express authored hand directions as wrist offsets. Interpolate the offsets
    # in forearm space so the palm follows the elbow between contact poses.
    hand = prefix + 'hand'
    offsets = []
    mirror = np.array([sign, 1, 1])
    for t, (_, _, _, tip, palm, _) in keys:
        pose = frames[np.argmin(abs(times - t))]
        fore = np.eye(3)
        for name in ('clavicle', 'shoulder', 'elbow', 'hand'):
            n = prefix + name
            fore = fore @ rig.local[n]
            if n != hand:
                fore = fore @ Rotation.from_quat(pose[n]).as_matrix()
        fore = rig.world['chest'] @ fore
        desired = mocap.frame(mirror * tip, -mirror * palm)
        local = Rotation.from_matrix(fore.T @ desired)
        offsets.append((t, local.as_rotvec()))
    wrist = Rotation.from_rotvec(interpolate(times, offsets))
    for i, q in enumerate(wrist.as_quat()):
        frames[i][hand] = q
        # The forearm mesh has an independent twist channel parallel to the hand.
        roll = 2 * np.arctan2(q[0], q[3])
        frames[i][hand + '_twist'] = Rotation.from_euler('x', .6 * roll).as_quat()
    for finger, spread in zip(('index', 'middle', 'ring', 'pinky'), (7, 2, -4, -10)):
        for j, curl in enumerate((57, 76, 46), 1):
            name = prefix + finger + '_finger' + str(j)
            flex = Rotation.from_euler('y', 3 + curl * grips, degrees=True)
            if j == 1:
                flex = Rotation.from_euler('z', sign * spread * (1 - grips), degrees=True) * flex
            offset = Rotation.from_matrix(rig.local[name]).inv() * flex
            for frame, q in zip(frames, offset.as_quat()):
                frame[name] = q
    # Thumb opposition occurs across the palm. Align its three phalanges
    # in hand space to keep the thumb clear of the other palm during claps.
    previous = np.eye(3)
    for j, (opened, closed) in enumerate((
        ((.7, .71, .08), (.51, .37, -.78)),
        ((.92, .38, .03), (.82, -.48, -.31)),
        ((1, .1, -.1), (.56, -.81, 0))), 1):
        name = prefix + 'thumb_finger' + str(j)
        rest = rig.world[hand].T @ rig.world[name]
        targets = ((1 - grips[:, None]) * opened + grips[:, None] * closed) * [1, sign, 1]
        actual = np.array([mocap.swing(rest[:, 0], vector) @ rest for vector in targets])
        local = rig.local[name].T @ np.swapaxes(previous, -1, -2) @ actual
        for frame, q in zip(frames, Rotation.from_matrix(local).as_quat()):
            frame[name] = q
        previous = actual


def gesture(rig, slug, name, duration, body, right, left):
    times = np.linspace(0, duration, round(duration * 40) + 1)
    neutral = [0] * 6
    body = interpolate(times, [(0, neutral), (.08, neutral)] +
                       [(r[0], r[1:]) for r in body] +
                       [(duration - .08, neutral), (duration, neutral)])
    arms = []
    for side, sign, path in [('l_', -1, right if left is True else left), ('r_', 1, right)]:
        keys = [(0, RELAX), (.08, RELAX), *path, (duration - .08, RELAX), (duration, RELAX)]
        arms.append((side, sign, keys, list(arm_points(rig, side, sign, keys, times))))
    frames = []
    memory = {}
    for i, angles in enumerate(body):
        trunk = Rotation.from_euler('xyz', angles[:3], degrees=True).as_matrix()
        gaze = trunk @ Rotation.from_euler('xyz', angles[3:], degrees=True).as_matrix()
        points = np.zeros((33, 3))
        points[0] = gaze @ [0, .12, 0]
        for j, (side, sign, _, path) in enumerate(arms):
            points[7 + j] = gaze @ [sign * .08, 0, 0]
            points[23 + j] = [sign * .09, 0, 0]
            points[11 + j] = shoulder = trunk @ [sign * .21, 0, .50]
            points[13 + j] = shoulder + trunk @ path[i][0]
            points[15 + j] = shoulder + trunk @ path[i][1]
        if i:
            memory['dt'] = times[i] - times[i - 1]
        pose = rig.solve(points, {19, 20}, True, np.eye(3), memory)
        # Transfer the clavicle lift without rotating the solved arm twice.
        for side, sign, _, path in arms:
            delta = path[i][2]
            clav, arm = side + 'clavicle', side + 'shoulder'
            pose[clav] = Rotation.from_matrix(rig.world[clav].T @ delta @ rig.world[clav]).as_quat()
            correction = Rotation.from_matrix(rig.world[arm].T @ delta.T @ rig.world[arm])
            pose[arm] = (correction * Rotation.from_quat(pose[arm])).as_quat()
        if slug == 'curtsy':
            t = times[i]
            def ease(x):
                return .5 - .5*np.cos(np.pi*np.clip(x, 0, 1))
            dip = ease((t-.43)/.76) - ease((t-1.51)/.76)
            step = ease((t-.12)/.58) - ease((t-2.01)/.58)
            for side, angles in [('l_', (18*dip, -36*dip, 18*dip)),
                                 ('r_', (14*dip-12*step, -28*dip, 14*dip-6*step))]:
                for joint, angle in zip(('thigh','knee','foot'), angles):
                    n = side + joint
                    axis = rig.world[n].T @ [1.,0.,0.]
                    pose[n] = Rotation.from_rotvec(axis*np.deg2rad(angle)).as_quat()
        frames.append(pose)
    for side, sign, keys, path in arms:
        wrist_and_fingers(rig, side, sign, keys, times, frames, np.array([p[3] for p in path]))
    tracks = {n: mocap.simplify(times, [f[n] for f in frames], tolerance=.45) for n in frames[0]}
    return dict(id=slug, name=name, source='levitation', duration=duration, sourceRate=1.,
                sourceStart=0., binding='', neutral=True, tracks=tracks, frames=[],
                curves={}, oscillations={})


def actions():
    rig = mocap.Rig(lab.rest_bones())
    return [gesture(rig, *row) for row in choreography()]
