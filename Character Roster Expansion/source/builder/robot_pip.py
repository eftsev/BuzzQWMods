"""Robbie's in-game icon camera: level, Knight-style, aimed where Music Quiz frames him (head bone + 13)."""
import struct
import emo_convert as E
import skins_build as B

AIM_Z = 146.0          # Music Quiz: RigHead (134.2) + CD_PIPCAMOFFSET 13, less QW's usual ~1-4 below that
DIST_Y = 150.0         # every QW character camera sits 150 in front
FOV = (0.25, 0.4375)   # Knight 0.22/0.385, Yogi 0.16/0.28 (same 1.75 aspect); the box head is wider


def entries(q, n):
    """q: clean QW pak (Knight template), n: installed pak -> [(name, bytes)] for the 3 RobotSuit emo + esc."""
    kn = q.read(B.ROOT % ('KNIGHT', 'Knight', 1, 'emo'))
    km = kn[E.qw_layout(kn)['node'] + 0x200:E.qw_layout(kn)['node'] + 0x240]
    m = list(struct.unpack('>16f', km))
    m[3], m[7], m[11] = 0.0, DIST_Y, AIM_Z
    mat = struct.pack('>16f', *m)
    out = []
    for v in (1, 2, 3):
        name = B.ROOT % ('ROBOTSUIT', 'RobotSuit', v, 'emo')
        d = bytearray(n.read(name))
        at = E.qw_layout(bytes(d))['node'] + 0x200
        d[at:at + 0x40] = mat
        out.append((name, bytes(d)))
        en = B.ROOT % ('ROBOTSUIT', 'RobotSuit', v, 'esc')
        e = bytearray(n.read(en))
        assert len(e) == 0x80
        e[0x70:0x74] = struct.pack('>f', FOV[0]); e[0x78:0x7C] = struct.pack('>f', FOV[1])
        out.append((en, bytes(e)))
    return out
