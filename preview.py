"""Produce a portable motion sheet from the two shipped 91-channel archives."""
import json
import struct
import zipfile
import numpy as np
import deck
from build_motion_review import sample
from retarget_clips import encode_stream, streams

JOINTS = ['hips','spine2','chest','neck','head','look']
for s in ('l_', 'r_'):
    JOINTS += [s+n for n in ('shoulder','elbow','hand')]
    JOINTS += [s+digit+'_finger'+str(j) for digit in ('thumb','index','middle','ring','pinky') for j in (1,2,3)]


def read(combined):
    with zipfile.ZipFile(deck.package(combined)) as z:
        info=json.loads(z.read('build-report.json'))
        items=deck.read_patch(z.read(deck.ASSET))
    result=[]
    for n,identifier in enumerate(deck.routes.RESOURCES):
        clip=items[identifier,deck.na.ANIM_TYPE]
        row=info['clips'][n]
        assert deck.reb.digest(clip)==row['sha256']
        result.append((row['name'],row['duration'],clip))
    return result


def build():
    solo=read(False)
    assert solo==read(True)
    rig=deck.reb.current_inputs()[2]
    inverse={n:i for i,n in enumerate(rig.mapping)}
    rows=[]
    for name,duration,clip in solo:
        raw=bytearray()
        for header,initial,keys in streams(clip,91):
            raw+=encode_stream(header,[initial[n] for n in rig.mapping],
                  {(inverse[n],ch):v for (n,ch),v in keys.items()})
        struct.pack_into('<I',raw,12,len(raw))
        positions,_=sample(bytes(raw),np.linspace(0,duration,round(duration*40)+1))
        frames=np.stack([positions[n] for n in JOINTS],axis=1)
        assert np.isfinite(frames).all() and np.abs(frames).max()<1.5
        rows.append([name,duration,np.rint(frames*1000).astype(int).tolist()])
    dataset=json.dumps([JOINTS,rows],ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
    html=(deck.ROOT/'preview.html').read_text('utf-8').replace('/*DATA*/',dataset)
    out=deck.DIST/'EmoteDeck-Preview.html'
    out.write_text(html,encoding='utf-8')
    print(out)


if __name__=='__main__':
    build()
