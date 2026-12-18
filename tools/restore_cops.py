#!/usr/bin/env python3
"""Reassemble one lap of the 907,175,130-byte COPS capture without re-encoding.

Usage: python restore_cops.py VID00001.MP4 COPS-restored.mp4
    or python restore_cops.py VID00001.zip.001 COPS-restored.mp4

Put both .001 and .002 in the same folder. Split archive input uses about
0.91 GB of temporary space. The output occupies another 290,228,676 bytes.

The supplied capture mixes chunks of two encodes of the same recording.
The trailing MP4 index belongs to the higher bitrate version. Two repetitions
have complementary damage. Their intact AVC sync points align across laps.
This tool reads the source only, copying AVC and AAC samples without decoding.
Requires Python 3.9+ with standard library only.
"""
import argparse
import hashlib
import mmap
from pathlib import Path
import struct
import io
import os
import shutil
import tempfile
from zipfile import ZipFile

FILE_SIZE = 907175130
CAPTURE_CRC32 = 0xf4c99988
EXPECTED_INDEX = '66feca8cec446ff6c54aa712dd410563c7a2d9cac11052c6397e37651f83d572'
EXPECTED_OUTPUT = '073d164faca47cbaf8bfdd2f9bbe945b097e878219d28c2b03004259489fe7d4'
INDEX_START = 903796759
FRAMES = 52462
PREROLL = 9
# Each tuple consists of the first output frame (inclusive), one past last,
# and source-frame offset. Negative leading frames are decoded but hidden.
RUNS = ((-PREROLL, 21141, 104925), (21141, 25184, 52463),
        (25184, 47014, 104925), (47014, FRAMES, 52463))


def u32(b, pos):
    return struct.unpack_from('>I', b, pos)[0]


def put(*ns):
    return struct.pack('>%dI' % len(ns), *ns)


def box(tag, data):
    return put(len(data)+8) + tag + data


def boxes(data):
    pos = 0
    while pos < len(data):
        size = u32(data, pos)
        if size < 8 or pos + size > len(data):
            raise ValueError('Invalid MP4 index')
        yield data[pos+4:pos+8], data[pos+8:pos+size]
        pos += size


def read_table(tab, start):
    n = u32(tab, start-4)
    if len(tab) != start+n*4:
        raise ValueError('Invalid MP4 table')
    return struct.unpack_from('>%dI' % n, tab, start)


def duration(data, pos, size):
    return data[:pos]+put(size)+data[pos+4:]


class Track:
    def __init__(self, trak, video):
        self.video = video
        self.scale = 90000 if video else 48000
        self.tick = 3003 if video else 1024
        self.trak = dict(boxes(trak))
        self.mdia = dict(boxes(self.trak[b'mdia']))
        self.minf = dict(boxes(self.mdia[b'minf']))
        self.st = dict(boxes(self.minf[b'stbl']))
        self.pos = read_table(self.st[b'stco'], 8)
        self.size = read_table(self.st[b'stsz'], 12)
        if (self.st[b'stts'] != put(0,1,len(self.pos),self.tick) or
                self.st[b'stsc'] != put(0,1,1,1,1) or
                len(self.size) != len(self.pos) or
                u32(self.mdia[b'mdhd'],12) != self.scale):
            raise ValueError('Unexpected track format')
        self.old_keys = {s-1 for s in read_table(self.st[b'stss'],8)} if video else set()
        self.keys, self.offsets, self.sizes = [], [], []

    def prepare(self):
        for lo, hi, offset in RUNS:
            if self.video:
                first, end = lo+offset, hi+offset
                if first not in self.old_keys:
                    raise ValueError('Missing video sync point')
            else:
                # Align each cut to its nearest AAC packet. Keep the output
                # clock cumulative so no rounding can move later transitions.
                def audio(f):
                    return round(f*3003*48000/(90000*1024))
                lo = max(0,lo)
                first = audio(lo+offset)
                end = first + audio(hi)-audio(lo)
            for i in range(first, end):
                t = len(self.sizes) * self.tick * (48000 if self.video else 90000)
                if self.video:
                    t -= PREROLL*3003*48000
                if i in self.old_keys:
                    self.keys.append(len(self.sizes)+1)
                self.sizes.append(self.size[i])
                yield t, self.pos[i], self.size[i], self

    def build(self, total_ms):
        n = len(self.sizes)
        st = self.st
        st[b'stts'] = put(0,1,n,self.tick)
        st[b'stsz'] = put(0,0,n,*self.sizes)
        st[b'stco'] = put(0,n,*self.offsets)
        if self.video:
            st[b'stss'] = put(0,len(self.keys),*self.keys)
        def pack(children):
            return b''.join(box(k,v) for k,v in children.items())
        self.minf[b'stbl'] = pack(st)
        self.mdia[b'minf'] = pack(self.minf)
        self.mdia[b'mdhd'] = duration(self.mdia[b'mdhd'],16,n*self.tick)
        tkhd = duration(self.trak[b'tkhd'],20,total_ms)
        first = PREROLL*self.tick if self.video else 0
        edts = box(b'elst',put(0,1,total_ms,first,65536))
        return box(b'trak',box(b'tkhd',tkhd)+box(b'edts',edts)+box(b'mdia',pack(self.mdia)))


def _restore_movie(source, output):
    if source.stat().st_size != FILE_SIZE:
        raise ValueError('This tool is for the original 907,175,130-byte mixed capture only.')
    if output.exists():
        raise FileExistsError(f'Output already exists: {output}')
    with source.open('rb') as fp, mmap.mmap(fp.fileno(),0,access=mmap.ACCESS_READ) as data:
        index = data[INDEX_START:]
        if hashlib.sha256(index).hexdigest() != EXPECTED_INDEX:
            raise ValueError('Missing or unexpected trailing capture index')
        mvhd, v, a = list(boxes(index[8:]))
        if (mvhd[0],v[0],a[0]) != (b'mvhd', b'trak', b'trak'):
            raise ValueError('Unexpected trailing index')
        video, audio = Track(v[1],True), Track(a[1],False)
        samples = sorted([*video.prepare(), *audio.prepare()],key=lambda r:r[0])
        total_ms = round(FRAMES*3003/90)
        output.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='cops-', dir=output.parent) as tempdir:
            tmp = Path(tempdir) / 'output.mp4'
            with tmp.open('xb') as dest:
                dest.write(box(b'ftyp',b'isom'+put(512)+b'isomiso2avc1mp41'))
                dest.write(put(8+sum(video.sizes)+sum(audio.sizes))+b'mdat')
                for time, pos, size, track in samples:
                    if track.video:
                        i=pos
                        while i<pos+size:
                            n=u32(data,i)
                            if not n or data[i+4]&0x80 or not data[i+4]&31:
                                raise ValueError(f'Invalid AVC packet near byte {pos}')
                            i += 4+n
                        if i!=pos+size:
                            raise ValueError(f'Damaged AVC packet near byte {pos}')
                    track.offsets.append(dest.tell())
                    dest.write(data[pos:pos+size])
                movie = box(b'mvhd',duration(mvhd[1],16,total_ms))
                dest.write(box(b'moov',movie+video.build(total_ms)+audio.build(total_ms)))
            h = hashlib.sha256()
            with tmp.open('rb') as check:
                for block in iter(lambda: check.read(1024*1024), b''):
                    h.update(block)
            if h.hexdigest() != EXPECTED_OUTPUT:
                raise ValueError('Unexpected restored movie checksum. Check the input.')
            if output.exists():
                raise FileExistsError(f'Output already exists: {output}')
            tmp.rename(output)
    print(f'Wrote {output} ({FRAMES:,} visible frames, {total_ms / 1000:.3f} s)')


class _SplitArchive(io.RawIOBase):
    """Read the two contiguous pieces as one seekable ZIP file."""

    def __init__(self, first, second):
        super().__init__()
        self.files = (first, second)
        self.sizes = [os.fstat(f.fileno()).st_size for f in self.files]
        self.length = sum(self.sizes)
        self.position = 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=os.SEEK_SET):
        if whence == os.SEEK_CUR:
            offset += self.position
        elif whence == os.SEEK_END:
            offset += self.length
        elif whence != os.SEEK_SET:
            raise ValueError('Invalid whence')
        if offset < 0:
            raise OSError('Negative seek')
        self.position = offset
        return offset

    def readinto(self, buf):
        count = 0
        dest = memoryview(buf)
        while count < len(dest) and self.position < self.length:
            i = int(self.position >= self.sizes[0])
            f = self.files[i]
            f.seek(self.position - (self.sizes[0] if i else 0))
            n = f.readinto(dest[count:])
            if not n:
                raise EOFError('Truncated split ZIP')
            self.position += n
            count += n
        return count


def restore(source, output):
    """Read a mixed MP4 or a pair of split ZIP files and save one clean lap."""
    source, output = Path(source), Path(output)
    if output.exists():
        raise FileExistsError(f'Output already exists: {output}')
    if source.suffix != '.001':
        return _restore_movie(source, output)
    second = source.with_suffix('.002')
    if not second.is_file():
        raise FileNotFoundError(f'Place {second.name} next to {source.name}')
    output.parent.mkdir(parents=True, exist_ok=True)
    with source.open('rb') as a, second.open('rb') as b:
        with io.BufferedReader(_SplitArchive(a,b), 1024*1024) as stream:
            with ZipFile(stream) as archive:
                entries = [e for e in archive.infolist()
                           if e.file_size == FILE_SIZE and e.CRC == CAPTURE_CRC32]
                if len(entries) != 1:
                    raise ValueError('Expected the original VID00001.MP4 in the ZIP')
                with tempfile.TemporaryDirectory(prefix='cops-unpack-', dir=output.parent) as tempdir:
                    movie = Path(tempdir) / 'VID00001.MP4'
                    with archive.open(entries[0]) as src, movie.open('xb') as dst:
                        shutil.copyfileobj(src, dst, 1024*1024)
                    _restore_movie(movie, output)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('output',type=Path,nargs='?',default=Path('COPS-restored.mp4'))
    opts=parser.parse_args()
    restore(opts.source,opts.output)
