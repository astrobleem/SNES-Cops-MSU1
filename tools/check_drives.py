"""Check drive and moving-target data by executing the arcade routines in py65."""
from argparse import ArgumentParser
from pathlib import Path
from py65.devices.mpu6502 import MPU
from cops_drives import decode
from game import read_roms

parser = ArgumentParser(description=__doc__)
parser.add_argument('roms', type=Path)
rom, data = read_roms(parser.parse_args().roms)
s = decode(rom, data)
b = bytearray(bytes(0x2000) + rom + data[:0x6000])
m = MPU(memory=b)

def run(pc, stop=0xef0, limit=500):
    m.sp=0xff
    m.stPushWord(stop-1)
    m.pc=pc
    while m.pc!=stop and limit:
        m.step()
        limit-=1
    assert m.pc==stop, (hex(pc),hex(m.pc))
def word(addr): return b[addr]+256*b[addr+1]
b[0x25b2]=b[0x3659]=b[0x578b]=0x60 # no cabinet audio and no player I/O
rows=routes=checks=0
for route in s['drives']:
    i=route['id']
    b[0x273]=i
    run(0x7853)
    assert route['frame']==sum(10**x*b[0xc4+x] for x in range(5))
    assert route['control_frame']==sum(10**x*b[0xd3+x] for x in range(5))
    for j,row in enumerate(route['rows']):
        b[0x271],b[0x272]=j&255,j>>8
        run(0x7888)
        addr=word(0x16)-0xe000+(0x4000 if b[0xb001]&128 else 0x6000)
        assert list(data[addr:addr+5])==row
        rows+=1
    b[0x10c1]=1
    for v,l in enumerate(route['variants']):
        b[0x108d]=v
        b[0x10c6]=int(i>=2)
        run(0x7e21)
        if not l: assert b[word(0x2c)]==255
        for e in l:
            j=e['tick']
            b[0x2a],b[0x2b]=(j-1)&255,(j-1)>>8
            run(0x7e80)
            b[0x2a],b[0x2b]=j&255,j>>8
            run(0x7e80,stop=0x7ea3)
            assert b[0x290]==e['id']|e['flags']
            checks+=1
        routes+=1
print(rows,'rows and',checks,'events from',routes,'variants matched CPU')
steps=strikes=0
for key,scene in s['moving'].items():
    b[0x290]=int(key)
    b[0x32]=b[0x33]=0
    run(0x7eea,0x7f41)
    assert scene['frame']==sum(10**x*b[0xc4+x] for x in range(5))
    for t in range(1,scene['ticks']+1):
        run(0x3a5c)
        prev=b[0x33]
        run(0x7f5b)
        took=b[0x33]!=prev
        assert took==(t in scene['strike_ticks'])
        strikes+=int(took)
        assert (b[0x32]==128)==(t==scene['ticks'])
        w=next((w for w in scene['windows'] if w['after']<t<=w['through']),None)
        if b[0x28c] or t==scene['ticks']:
            assert w is None
        else:
            x,y=b[0x28d:0x28f]
            rx,ry=b[0x297:0x299]
            assert w['rect']==[max(0,x-rx+1),min(256,x+rx+1),max(0,y-ry+1),min(256,y+ry+1)]
            steps+=1
print(steps,'moving aim samples and',strikes,'strikes from',len(s['moving']),'scenes matched CPU')
