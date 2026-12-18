"""Compile the two COPS arcade EPROMs into SNES scene and timing tables."""
import argparse
from pathlib import Path
import json
import struct
from zipfile import ZipFile
import cops_gun, cops_drives

# Two game ticks per disc frame, one-shot VIA timer reloaded in software.
# Driving position advances by four original disc frames per steering record.
def tick(n):
    return (n * 2 + 4) // 5

def frames(n):
    return (n * 4 + 4) // 5

def read_roms(p):
    if p.is_dir():
        files={f.name.lower():f for f in p.rglob('*') if f.is_file()}
        return [files[f].read_bytes() for f in ('u39.bin','u17.bin')]
    with ZipFile(p) as z:
        names={Path(f).name.lower():f for f in z.namelist()}
        return [z.read(names[f]) for f in ('u39.bin','u17.bin')]

def rectify(rect):
    # Invert the capture's CRT overscan. Convert to the normalized pointer
    # coordinates used by all four input devices. Right and bottom inclusive.
    def clamp(n): return min(100,max(0,n))
    x,X,y,Y=rect
    return [clamp((x-12)*100//230),clamp(((X-12)*100-1)//230),
            clamp((y-11)*100//250),clamp(((Y-11)*100-1)//250)]

def compile_routes(roms,out):
    prog,sysrom=read_roms(roms)
    gun=cops_gun.decode(prog)
    clips=cops_gun.clips(gun)
    data=cops_drives.decode(prog,sysrom)
    nodes=bytearray(256*16)
    events=bytearray()
    road=bytearray()
    queue={}
    ids={k:i+16 for i,k in enumerate(sorted(clips))}
    # 0 = lost, 1 = clear, 2 = checkpoint penalty, 3 = crash,
    # 4 = completed finale. Other addresses are chapter identifiers.
    def dest(addr):
        ev=gun['events'][addr]
        if addr in ids: return ids[addr]
        if ev['op']==9: return dest(ev['next'])
        if ev['op']==12: return 1
        if ev['op']==4: return 0
        return 2

    def put(ch,name,start,count,mode,first,end,nxt,ready=0,flags=0,wreck=0):
        assert ch not in queue and 16<=ch<256 and count>0
        struct.pack_into('<8H',nodes,ch*16,mode,first,end,nxt,ready,flags,wreck,count)
        queue[ch]=dict(id=ch,name=name,start=start%52462,count=count,
                       kind=mode,next=nxt,flags=flags,wreck=wreck)
    def window(end,start=0,stop=0,hit=0,rect=(0,0,0,0),strike=0,hidden=0):
        events.extend(struct.pack('<4H4B2H',end,start,stop,hit,*rect,strike,hidden))

    # At two late cut points the capture skips footage. The actors, their
    # falls and target rectangles survive. Index those shots by actual cut.
    edits={'965c':(51895,51992,51963,51986),'969e':(51992,52071,52036,52071),
           '96e0':(52071,52131,0,0)}
    for addr,c in sorted(clips.items()):
        ev=gun['events']
        ch=ids[addr]
        pos=len(events)
        src=c['frame']-190
        count=tick(c['ticks'])
        nxt=dest(c['next'])
        final=0x9724<=int(addr,16)<=0x981a
        # End on the third successful reaction. The following arcade
        # sequence has only strike events and no legal input at all.
        if addr=='980a': nxt=4
        if addr in edits:
            src,e,a,b=edits[addr]
            count=frames(e-src)
            start,stop=(frames(a-src),frames(b-src)) if a else (0,0)
            r=ev[addr]
            if a:
                window(count,start,stop,ids[r['hit']],rectify(r['rect']))
            else: window(count)
        else:
            # Dispatch each event once when its displayed frame arrives.
            # In double-choice sequences the first rectangle is a decoy.
            options={w['hit'] for w in c['windows']}
            ptr=addr
            t=0
            while t<c['ticks']:
                r=ev[ptr]
                end=tick(t+r['ticks'])
                strike=int(r['op']==8 and not final)
                # U39 has the opening of this stairway shot *after* its
                # deadline. Allow the 22 visible frames before the strike.
                if ptr=='92e8':
                    r=dict(r,after=334)
                if 'rect' in r and r['after']<r['ticks']:
                    start=tick(t+r['after'])
                    stop=min(end,tick(t+r['through']))
                    hidden=int(len(options)>1 and ptr==addr)
                    window(end,start,stop,ids[r['hit']],rectify(r['rect']),strike,hidden)
                else: window(end,strike=strike)
                t+=r['ticks']
                ptr=r['next']
        if addr=='981a': nxt=4
        put(ch,addr,src,count,2,pos,len(events),nxt,flags=int(final))
    # Split the driving timeline at the arcade script's mixed encounters.
    # The two mixed courses use the first monotone set of attack cues.
    roots=[]
    cid=105
    for d in data['drives']:
        intro=d['frame']
        ctrl=d['control_frame']
        finish=d['end_frame']
        i=d['id']
        wreck=cid
        put(wreck,'crash'+str(i),d['crash_frame']-190,tick(264),6,0,0,3)
        cid+=1
        roots.append(cid)
        attacks=d["variants"][int(i==3)] if i>=2 else []
        last=intro
        for j,attack in enumerate(attacks+[None]):
            stop=ctrl+attack['tick']//2 if attack else finish
            count=frames(stop-last)
            ready=frames(max(ctrl-last,0))
            first=len(road)
            for frame in range(ready,count):
                row=(last*4+frame*5-ctrl*4)//16
                target,left,right,kind,_=d['rows'][max(0,min(row,len(d['rows'])-1))]
                if i==0 and row==0: target=128
                road.extend((target,kind))
            put(cid,d['name']+' '+str(j+1),last-190,count,1,first,len(road),
                cid+1 if attack else 1,ready,0,wreck)
            cid+=1
            last=stop
            if not attack: break
            a=data['moving'][str(attack['id'])]
            typ=attack['flags']
            bonus=bool(typ&128)
            required=bool(typ&96)
            count=tick(a['ticks'])
            first=len(events)
            windows=a['windows']
            for f in range(count):
                # Choose the closest original sample inside this frame.
                t=min(a['ticks']-1, (5*f+2)//2)
                chosen=next((w for w in windows if w['after']<=t<w['through']),None)
                take=int(any(tick(x)==f for x in a['strike_ticks']))
                if chosen:
                    window(f+1,f,f+1,cid+1,rectify(chosen['rect']),take)
                else: window(f+1,strike=take)
            # Nonbonus hits play a reaction and return to the exact road position.
            after=cid+1+(not bonus)+required
            lose=cid+2 if required else after
            put(cid,'moving '+str(attack['id']),a['frame']-190,count,2,first,len(events),
                lose,flags=2+(4 if bonus else 0),wreck=wreck)
            cid+=1
            if not bonus:
                put(cid,'hit', (8849 if required else 7327)-190,tick(40 if required else 57),6,0,0,
                    after)
                cid+=1
                if required:
                    put(cid,'miss',8872-190,tick(130),6,0,0,wreck)
                    cid+=1
    s=[ids[addr] for addr in gun['entries']]
    # Both menu choices lead to the whole route. The two mixed runs have
    # their own on-foot conclusions. Use a deterministic order for testing.
    order=[roots[0],s[2],s[1],roots[1],s[0],s[3],roots[2],s[9],s[4],s[5],roots[3],s[8],s[6],s[7],s[10]]
    stages=order+[0]+[order[1],order[0]]+order[2:]+[0]
    out.mkdir(parents=True,exist_ok=True)
    blobs=dict(nodes=nodes,road=road,events=events,stages=struct.pack('<32H',*stages))
    if 8+sum(map(len,blobs.values()))>65536: raise ValueError('Campaign overflow')
    for name,v in blobs.items(): (out/(name+'.bin')).write_bytes(v)
    plan=dict(stages=stages,chapters=list(queue.values()))
    for chapter in plan['chapters']:
        assert chapter['next']<5 or chapter['next'] in queue
    (out/'levels.json').write_text(json.dumps(plan,indent=2)+'\n')
    print(len(clips),'disc cuts,',len(events)//16,'shot records,',len(road)//2,'steering samples,',
          len(queue),'video chapters,',sum(v['count'] for v in queue.values()),'frames')
    return plan

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('roms',type=Path)
    ap.add_argument('output',type=Path)
    args=ap.parse_args()
    compile_routes(args.roms,args.output)
