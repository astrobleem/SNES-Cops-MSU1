"""Build the COPS MSU and matched stereo PCM tracks from one restored lap."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import hashlib
import json
import mmap
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

from cards import encode_card
import encoding
from msu_package import MsuFrame, _write_msu, MSU_TITLE, FPS, BPP

N=52462
BYTES=256*160*3

def samples(k):
    return (k*44100*1001+15000)//30000

def decode(video,folder):
    with video.open('rb') as src:
        if hashlib.file_digest(src,'sha256').hexdigest()!='073d164faca47cbaf8bfdd2f9bbe945b097e878219d28c2b03004259489fe7d4':
            raise ValueError('Expected the validated single lap from restore_cops.py')
    subprocess.run(['ffmpeg','-nostdin','-v','error','-xerror','-threads','4','-i',str(video),
                    '-map','0:v','-vf','scale=256:160:flags=lanczos,format=rgb24',
                    '-fps_mode','passthrough','-f','rawvideo',str(folder/'loop.rgb'),
                    '-map','0:a','-ac','2','-ar','44100','-f','s16le',str(folder/'loop.s16')],check=True)

def track(pcm,chapter):
    start=samples(chapter['start'])*4
    size=((chapter['count']*44100*1001+12000)//24000)*4
    total=min(len(pcm),samples(N)*4)
    chunk=pcm[start:min(total,start+size)]
    if len(chunk)<size:
        chunk+=pcm[:size-len(chunk)]
    return b'MSU1'+bytes(4)+chunk

def movie(rgb,chapter,pool):
    def convert(index):
        offset=((chapter['start']+(5*index+2)//4)%N)*BYTES
        return MsuFrame(*encoding.encode_frame(rgb[offset:offset+BYTES]))
    print(chapter['id'],chapter['name'],chapter['count'],flush=True)
    # Bound the queued frames independently of clip duration.
    for i in range(0,chapter['count'],64):
        yield from pool.map(convert,range(i,min(chapter['count'],i+64)))

def build(video,out,plan,workers,cached=None):
    out.mkdir(parents=True,exist_ok=True)
    records=json.loads(plan.read_text())['chapters']
    with ExitStack() as stack:
        root=Path(stack.enter_context(tempfile.TemporaryDirectory(dir=out)))
        if cached is None:
            decode(video,root)
            cached=root
        def data(name):
            f=stack.enter_context((cached/name).open('rb'))
            return stack.enter_context(mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ))
        rgb,pcm=data('loop.rgb'),data('loop.s16')
        if len(rgb)!=BYTES*N or abs(len(pcm)//4-samples(N))>4096:
            raise ValueError(f'Unexpected decoded lap length {len(rgb)//BYTES}, {len(pcm)//4}')
        encoding.prepare()
        pool=stack.enter_context(ThreadPoolExecutor(max_workers=workers))
        chapters=[]
        for cid in range(11):
            chapters.append((cid,1,[MsuFrame(*encode_card(cid))],b'MSU1'+bytes(4+4*1840)))
        for c in records:
            chapters.append((c['id'],c['count'],movie(rgb,c,pool),b''))
            (root/('COPS-%d.pcm'%c['id'])).write_bytes(track(pcm,c))
        _write_msu(root/'COPS.msu',chapters,MSU_TITLE,FPS,BPP)
        for path in root.glob('COPS-*.pcm'):
            path.replace(out/path.name)
        (root/'COPS.msu').replace(out/'COPS.msu')
        print('Built',len(chapters),'chapters in',out)

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('video',type=Path)
    ap.add_argument('--out',type=Path,default=Path('distribution'))
    ap.add_argument('--plan',type=Path,default=Path('build/levels.json'))
    ap.add_argument('--workers',type=int,default=5)
    ap.add_argument('--decoded',type=Path,help='Use a local cache of loop.rgb and loop.s16')
    opt=ap.parse_args()
    build(opt.video,opt.out,opt.plan,opt.workers,opt.decoded)
