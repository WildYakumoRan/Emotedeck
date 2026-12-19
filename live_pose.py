"""Single local camera session per editor. No image or motion files are written."""
import atexit
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import threading
import time
import numpy as np
import mocap


class Tracker:
    def __init__(self, bones, upper, align, smoothing):
        self.rig = mocap.Rig(bones)
        self.upper, self.align, self.smoothing = upper, align, smoothing
        self.heading = None
        self.last = None
        self.memory = {}
        self.pose = {}

    def update(self, data, tick):
        joints = np.asarray(data.get('xyz', []), dtype=float)
        if joints.shape != (33,4) or not np.isfinite(joints).all():
            return {}
        # Upper body can remain visible while hips are below the camera.
        anchor = [11,12] if self.upper else [11,12,23,24]
        if min(joints[anchor,3]) < .45:
            return {}
        weak = set(np.where(joints[:,3] < .4)[0].tolist())
        points = -joints[:,[0,2,1]]
        points -= points[anchor].mean(axis=0)
        if self.upper and weak.intersection({23,24}):
            points[23:25] = points[11:13] - .45*mocap.Z
        dt = (tick-self.last)/1000 if self.last is not None else 1
        if dt > .55:
            self.memory.clear()
            self.velocity = np.zeros_like(points)
            self.filtered = points.copy()
            self.pose = {}
        else:
            self.memory['dt'] = dt
            amount = self.smoothing
            self.velocity += ((points-self.previous)/dt-self.velocity)/(1+1/(2*np.pi*dt))
            cutoff = 5-4*amount + (4-2*amount)*np.linalg.norm(self.velocity,axis=1,keepdims=True)
            self.filtered += (points-self.filtered)/(1+amount/(2*np.pi*dt*cutoff))
        self.last, self.previous = tick, points
        if self.heading is None:
            i = 11 if self.upper else 23
            right = points[i+1]-points[i]
            yaw = np.arctan2(right[1],right[0]) if self.align else 0
            self.heading = mocap.R.from_rotvec(-yaw*mocap.Z).as_matrix()
        solved = self.rig.solve(self.filtered,weak,self.upper,self.heading,self.memory)
        self.pose.update({name:q.round(7).tolist() for name,q in solved.items()})
        return dict(pose=self.pose.copy(),uv=data['uv'],weak=sorted(weak.intersection(
                    [13,14,15,16] if self.upper else [13,14,15,16,25,26,27,28])))


class Service:
    def __init__(self):
        self.lock = threading.Lock()
        self.proc = None
        self.deadline = 0
        self.owner = None
        self.tick = -1
        self.watch = threading.Condition()

    def _wait_idle(self, proc):
        with self.watch:
            while self.proc is proc:
                left = self.deadline-time.monotonic()
                if left <= 0:
                    proc.kill()
                    break
                self.watch.wait(left)
        with self.lock:
            if self.proc is proc:
                self.close()

    def close(self):
        with self.watch:
            proc, self.proc = self.proc, None
            self.watch.notify_all()
        self.owner = None
        self.tracker = None
        if proc:
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=5)
            proc.stdin.close()
            proc.stdout.close()

    def request(self, op, owner, raw, bones):
        if not re.fullmatch('[a-f0-9-]{36}',owner):
            raise ValueError('Invalid camera session')
        with self.lock:
            if op == 'close':
                if owner == self.owner:
                    self.close()
                return {}
            if op == 'start':
                if self.owner and self.owner != owner:
                    raise ValueError('Camera session busy')
                cfg = json.loads(raw)
                smooth = float(cfg['smooth'])
                if not 0 <= smooth <= 1 or cfg['mode'] not in ('full','upper'):
                    raise ValueError('Invalid settings')
                self.close()
                self.tracker = Tracker(bones(),cfg['mode']=='upper',cfg['align'],smooth)
                self.mirror = bool(cfg['mirror'])
                self.tick = -1
                self.proc = subprocess.Popen(
                    [str(mocap.PYTHON),'-I','-B',str(Path(__file__).with_name('live_worker.py'))],
                    stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),
                    env={**os.environ,'OPENBLAS_NUM_THREADS':'1','CUDA_VISIBLE_DEVICES':'-1'})
                self.owner = owner
                self.deadline = time.monotonic()+15
                threading.Thread(target=self._wait_idle,args=(self.proc,),daemon=True).start()
                return {}
            if not self.proc or self.owner != owner:
                raise ValueError('Camera session expired')
            tick,w,h = struct.unpack_from('<QHH',raw)
            if not (0 < w <= 640 and 0 < h <= 640 and len(raw)==12+w*h*4
                    and self.tick < tick < 2**53):
                raise ValueError('Invalid camera frame')
            self.tick = tick
            self.deadline = time.monotonic()+15
            try:
                self.proc.stdin.write(struct.pack('<QHH?',tick,w,h,self.mirror))
                self.proc.stdin.write(memoryview(raw)[12:])
                self.proc.stdin.flush()
                row = json.loads(self.proc.stdout.readline(65536))
                if 'error' in row:
                    raise ValueError(row['error'])
                return self.tracker.update(row,tick)
            except Exception:
                self.close()
                raise


service = Service()
atexit.register(service.close)


def handle(handler, size, bones):
    op = handler.path.rsplit('/',1)[-1]
    limit = {'start':512,'frame':640*640*4+12,'close':0}[op]
    if not 0 <= size <= limit:
        raise ValueError('Frame exceeds limit')
    data = handler.rfile.read(size) if size else b''
    return handler.json(service.request(op,handler.headers.get('X-Live-ID',''),data,bones))
