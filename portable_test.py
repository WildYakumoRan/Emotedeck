import studio,deck,sys,io,tempfile
studio.setup_storage(deck.ROOT)
import mocap
sys.path.insert(0,str(deck.ROOT.parents[1]/'runtime/capture'))
import av,numpy as np
b=io.BytesIO()
with av.open(b,'w',format='mp4') as video:
 s=video.add_stream('mpeg4',rate=20);s.width=s.height=256
 for i in range(12):
  f=av.VideoFrame.from_ndarray(np.zeros((256,256,3),np.uint8),format='rgb24')
  video.mux(s.encode(f))
 video.mux(s.encode())
print('frames',len(mocap.infer(b.getvalue(),dict(start=0,span=.5,fps=20,mirror='0'))))
with tempfile.TemporaryDirectory() as tmp:
 for joint in (False,True):
  m=deck.compile_project(deck.default_project(),deck.Path(tmp)/'test.zip',joint)
  print(m['patch_sha256'])
