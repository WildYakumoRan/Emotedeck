"""Resident EmoteDeck detector. Consumes only local, bounded RGBA frames."""
from pathlib import Path
import hashlib
import json
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'SkyHop/editor'))
from capture_worker import MODEL, SHA, mp, np


def run():
    raw = MODEL.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA:
        raise ValueError('Pose model checksum mismatch')
    opts = mp.tasks.vision.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_buffer=raw,
                                          delegate=mp.tasks.BaseOptions.Delegate.CPU),
        running_mode=mp.tasks.vision.RunningMode.VIDEO, num_poses=1,
        min_pose_detection_confidence=.46, min_tracking_confidence=.5)
    source = sys.stdin.buffer
    with mp.tasks.vision.PoseLandmarker.create_from_options(opts) as detector:
        while header := source.read(13):
            tick, w, h, mirror = struct.unpack('<QHH?', header)
            if not 1 <= max(w,h) <= 640 or not min(w,h):
                raise ValueError('Invalid dimensions')
            frame = np.frombuffer(source.read(w*h*4), np.uint8).reshape(h,w,4)
            rgb = frame[:, ::-1 if mirror else 1, :3]
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
            result = detector.detect_for_video(image, tick)
            row = {}
            if result.pose_world_landmarks:
                row['xyz'] = [[p.x,p.y,p.z,min(p.visibility or 0,p.presence or 0)]
                              for p in result.pose_world_landmarks[0]]
                row['uv'] = [[round(1-p.x if mirror else p.x,4),round(p.y,4)]
                             for p in result.pose_landmarks[0]]
            print(json.dumps(row,allow_nan=False,separators=(',',':')),flush=True)


if __name__ == '__main__':
    try:
        run()
    except Exception as exc:
        print(json.dumps({'error':str(exc)[:180]}),flush=True)
