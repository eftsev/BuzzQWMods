"""Edge ES01 skeleton (inside a QW .emo): joints, parents, local bind pose, user channels."""
import struct
import emo_convert as E
from skins_build import U16, U32


def parse(d, at=None, rel=0):
    if at is None:
        at = E.qw_layout(d)['es']
    assert d[at:at + 4] == b'ES01'
    p = lambda o: at + o + U32(d, at + o) - rel
    nj, nu = U16(d, at + 0xC), U16(d, at + 0xE)
    names = [U32(d, at + U32(d, at + 4) + 4 * i) for i in range(nj)]
    pose = [struct.unpack('>12f', d[p(0x14) + 48 * i:p(0x14) + 48 * i + 48]) for i in range(nj)]
    par = [U16(d, p(0x18) + 2 * i) for i in range(nj)]
    par = [x if x != 0xFFFF and x < nj else None for x in par]
    user = [U32(d, p(0x20) + 4 * i) for i in range(nu)]
    return dict(nj=nj, nu=nu, names=names, pose=pose, parent=par, user=user,
                user_info=[U32(d, p(0x24) + 4 * i) for i in range(nu)])
