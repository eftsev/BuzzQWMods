"""Pose a character clip / prop clip in world space."""
import edgeclip as EC
import es01
import fk


def bind_of(S):
    return [(p[0:4], p[4:7], p[8:11]) for p in S['pose']]


def world_at(S, clip_d, f):
    P = EC.pose(clip_d, f, bind_of(S))
    return fk.world(S['parent'], [fk.X(P[j][0], P[j][1]) for j in range(S['nj'])])


def hands(S):
    """(left?, right?) wrists: joints with >= 4 children whose bind x is far from the centre line."""
    W = fk.world(S['parent'], [fk.X(p[0:4], p[4:7]) for p in S['pose']])
    ch = {}
    for j, p in enumerate(S['parent']):
        if p is not None:
            ch.setdefault(p, []).append(j)
    cand = [j for j, c in ch.items() if len(c) >= 4]
    cand.sort(key=lambda j: W[j].t[0])
    return cand[0], cand[-1], W
