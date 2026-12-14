"""Turn the local Take 01 arm sweep into a self-contained, eased one-shot."""
import json
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation as R
import mocap


def dance(relaxed):
    src = json.loads(Path(__file__).with_name('take01-upper.json').read_bytes())
    dt = 1/src['fps']
    frames = src['rotations']
    ts = np.arange(len(frames))*dt
    tracks = {}
    for name,keys in relaxed['tracks'].items():
        rest = keys[0]['q']
        if name not in frames[0]:
            tracks[name]=[dict(t=0.,q=rest)]
            continue
        raw = R.from_quat([f[name] for f in frames])
        # Average on SO(3), keeping the shoulders responsive while softening
        # monocular roll jitter on the wrists. Correct quaternion sign flips.
        rotations = raw
        for _ in range(3 if name.endswith('hand') else 1):
            middle = rotations[1:-1]
            tangent = ((middle.inv()*rotations[:-2]).as_rotvec()+
                       (middle.inv()*rotations[2:]).as_rotvec())*.24
            rotations = R.concatenate([rotations[:1],middle*R.from_rotvec(tangent),rotations[-1:]])
        # Bridge both ends to the same stance; stagger the finger-side joints.
        lag = .05 if name.endswith(('elbow','hand')) else 0
        first = R.from_quat(rest)
        def bridge(a,b):
            return a*R.from_rotvec((a.inv()*b).as_rotvec()*np.array([.15,.50,.85])[:,None])
        keys = R.concatenate([first,bridge(first,rotations[0]),rotations,
                              bridge(rotations[-1],first),first])
        times = np.r_[0, .1+lag, .2+lag, .3+lag, ts+.4+lag,
                      3.32+lag,3.49+lag,3.66+lag,3.9]
        tracks[name] = mocap.simplify(times,keys.as_quat(),tolerance=.55)
    return dict(id='sweep',name='展臂舞',source='levitation',neutral=True,binding='',
                duration=3.9,sourceStart=0.,sourceRate=1.,tracks=tracks,frames=[],
                curves={},oscillations={},origin={k:src[k] for k in ('source','start','end','fps')})
