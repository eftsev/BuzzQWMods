"""Quaternion / transform helpers and forward kinematics (quats as (x,y,z,w))."""
import math


def qmul(a, b):
    ax, ay, az, aw = a; bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def qconj(q):
    return (-q[0], -q[1], -q[2], q[3])


def qrot(q, v):
    x, y, z, _ = qmul(qmul(q, (v[0], v[1], v[2], 0.0)), qconj(q))
    return (x, y, z)


def qnorm(q):
    n = math.sqrt(sum(x * x for x in q)) or 1
    return tuple(x / n for x in q)


class X:
    """Rigid transform with per-axis scale applied before rotation (local scale ignored for children)."""
    __slots__ = ('q', 't')

    def __init__(self, q=(0, 0, 0, 1), t=(0, 0, 0)):
        self.q, self.t = q, tuple(t)

    def __mul__(self, o):
        r = qrot(self.q, o.t)
        return X(qnorm(qmul(self.q, o.q)), (self.t[0] + r[0], self.t[1] + r[1], self.t[2] + r[2]))

    def inv(self):
        qi = qconj(self.q)
        r = qrot(qi, self.t)
        return X(qi, (-r[0], -r[1], -r[2]))

    def apply(self, v):
        r = qrot(self.q, v)
        return (self.t[0] + r[0], self.t[1] + r[1], self.t[2] + r[2])


def world(parents, local):
    """local: list of X per joint (parents precede children). -> list of world X."""
    W = [None] * len(parents)
    for j, p in enumerate(parents):
        W[j] = local[j] if p is None else W[p] * local[j]
    return W
