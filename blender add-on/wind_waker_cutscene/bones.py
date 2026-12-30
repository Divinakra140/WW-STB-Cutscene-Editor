# WW-STB-Cutscene-Editor, copyright (C) 2026 Divinakra
# Free software under the GNU General Public License, version 3. See the file LICENSE.
"""The skeleton of a model for Blender, and writing movements (.bck). Knows nothing about Blender.

A bone of the game is a point with directions. A bone of Blender also has a length and always lies along its
own y. So every bone of Blender gets the directions of the game, only in another order, which keeps all numbers exact.
"""
import math
import struct

import numpy as np

from .models import matrices
from .scene import fit


def angles(m, near=None):
    """x, y, z of turns for many matrices, where x is done first. Goes on smoothly from one to the next."""
    y = np.arcsin(np.clip(-m[:, 2, 0], -1, 1))
    x, z = np.arctan2(m[:, 2, 1], m[:, 2, 2]), np.arctan2(m[:, 1, 0], m[:, 0, 0])
    out, last = np.empty((len(m), 3)), np.zeros(3) if near is None else np.asarray(near, float)
    for i in range(len(m)):
        if abs(m[i, 2, 0]) > .9999995:
            # straight up or down x and z are the same turn, so z stays and x does the rest
            up = 1 if m[i, 2, 0] < 0 else -1
            ways = [(math.atan2(up * m[i, 0, 1], up * m[i, 0, 2]) + up * last[2], y[i], last[2])]
        else:
            ways = [(x[i], y[i], z[i]), (x[i] + math.pi, math.pi - y[i], z[i] + math.pi)]
        ways = [last + (np.array(v) - last + math.pi) % (2 * math.pi) - math.pi for v in ways]
        last = min(ways, key=lambda v: round(np.abs(v - last).sum(), 6))
        out[i] = last
    return out


def quaternions(m):
    """w, x, y, z of turns for many matrices, without jumps."""
    n = len(m)
    k = np.empty((n, 4, 4))
    a = m[:, :3, :3]
    k[:, 0, 0] = a[:, 0, 0] + a[:, 1, 1] + a[:, 2, 2]
    for i in range(3):
        j, l = (i + 1) % 3, (i + 2) % 3
        k[:, i + 1, i + 1] = a[:, i, i] - a[:, j, j] - a[:, l, l]
        k[:, 0, i + 1] = k[:, i + 1, 0] = a[:, l, j] - a[:, j, l]
        k[:, i + 1, j + 1] = k[:, j + 1, i + 1] = a[:, i, j] + a[:, j, i]
    q = np.linalg.eigh(k)[1][:, :, 3]
    q[0] *= -1 if q[0, np.argmax(np.abs(q[0]))] < 0 else 1
    if n > 1:
        q[1:] *= np.cumprod(np.where((q[1:] * q[:-1]).sum(1) < 0, -1., 1.))[:, None]
    return q


def apart(m):
    """Sizes, turns and places of matrices [..., 4, 4]. A mirrored one gets sizes below zero."""
    size = np.linalg.norm(m[..., :3, :3], axis=-2)
    size = np.where(np.linalg.det(m[..., :3, :3])[..., None] < 0, -size, size)
    turn = m[..., :3, :3] / np.where(np.abs(size) < 1e-9, 1e-9, size)[..., None, :]
    # the nearest real turn, if it is slanted
    slant = np.abs(np.swapaxes(turn, -1, -2) @ turn - np.eye(3)).max((-1, -2)) > 1e-7
    if slant.any():
        u, _, v = np.linalg.svd(turn[slant])
        u[..., 2] *= np.sign(np.linalg.det(u @ v))[:, None]
        turn[slant] = u @ v
    return size, turn, m[..., :3, 3]


def rigid(m):
    """The matrix without its size."""
    m = m.copy()
    x = m[:3, 0] / max(np.linalg.norm(m[:3, 0]), 1e-9)
    y = m[:3, 1] - x * (x @ m[:3, 1])
    y /= max(np.linalg.norm(y), 1e-9)
    m[:3, 0], m[:3, 1], m[:3, 2] = x, y, np.cross(x, y)
    return m


def turn_to(way):
    """The turn that lays the y of the bone along the direction of the game that points to the next joint."""
    k = np.zeros((4, 4))
    a = int(np.argmax(np.abs(way)))
    y = np.zeros(3)
    y[a] = -1. if way[a] < 0 else 1.
    x = np.zeros(3)
    x[(a + 1) % 3] = 1
    k[:3, 0], k[:3, 1], k[:3, 2], k[3, 3] = x, y, np.cross(x, y), 1
    return k


TINY = .0001


def sane(place):
    """Things that are hidden with a size of 0 can have a senseless place in the files of the game, trillions of units away."""
    return np.where(np.abs(place) < 1e7, place, 0)


class Skeleton:
    """rest: where the bones lie (in the directions of the game), long: their length."""

    def __init__(self, model):
        n = len(model.parent)
        self.model, self.parent = model, model.parent
        self.helped = False     # if there are helper bones, that squash things exactly like the game
        local = matrices(np.ones_like(model.rest[0]), model.rest[1], sane(model.rest[2]))
        used = {j for mix in model.mix for j, _ in mix}
        q = [None] * n
        for j in self.order():
            m = None
            if j in used and j < len(model.back) and abs(np.linalg.det(model.back[j])) > 1e-9:
                m = np.linalg.inv(model.back[j])
            # a joint without any size has no real place there
            if m is not None and np.abs(m[:3, 3]).max() < 1e5:
                q[j] = rigid(m)
            else:
                m = rigid(local[j])
                q[j] = m if self.parent[j] < 0 else q[self.parent[j]] @ m
        self.joint, self.rest, self.long = q, [None] * n, [0.] * n
        for j in self.order():
            ways = [(np.linalg.inv(q[j]) @ q[c])[:3, 3] for c in range(n) if self.parent[c] == j]
            way = max(ways, key=np.linalg.norm) if ways else np.zeros(3)
            size = np.abs(way).max() if ways else 0
            if size < .5:
                p = self.parent[j]
                way = (np.linalg.inv(q[j]) @ q[p])[:3, 3] * -1 if p >= 0 else np.array([1., 0, 0])
                size = max(self.long[p] * .5, 2) if p >= 0 else 8
            self.rest[j] = q[j] @ turn_to(way)
            self.long[j] = float(max(size, 1))

    def order(self):
        """Parents first."""
        out, todo = [], [j for j, p in enumerate(self.parent) if p < 0]
        while todo:
            j = todo.pop(0)
            out.append(j)
            todo += [c for c, p in enumerate(self.parent) if p == j]
        return out

    def skin(self, parts):
        """Where the points lie while the skeleton rests, and which bones move them: ([n, 3], [(bone, weight)] for every point)"""
        points, weights = [], []
        for model, on in parts:
            if on is not None:
                p = np.ones((len(model.local), 4))
                p[:, :3] = model.pose()
                points.append((p @ self.joint[on].T)[:, :3])
                weights += [[(on, 1.)]] * len(p)
                continue
            for d, v in zip(model.which, model.local):
                mixed, x = model.draw[d]
                points.append((v if mixed else self.joint[x] @ v)[None, :3])
                weights.append(model.mix[x] if mixed else [(x, 1.)])
        return np.concatenate(points), weights

    # K: from the directions of the joint to the directions of the bone, taken from what Blender really made
    def lean(self, rest):
        return [np.linalg.inv(a) @ b for a, b in zip(self.joint, rest)]

    def to_bones(self, movement, frames, rest):
        """Own matrices for every bone and frame, like Blender wants them, and where the bones are then: [bone, frame, 4, 4]"""
        k, n = self.lean(rest), len(self.parent)
        now, still = np.empty((n, len(frames), 4, 4)), self.model.rest
        pure = np.empty_like(now)
        for i, f in enumerate(frames):
            s, r, t = [x.copy() for x in still]
            if movement:
                m = min(movement.count, n)
                for a, b in zip((s, r, t), movement.at(f)):
                    a[:m] = b[:m]
            t = sane(t)
            # something of size 0 can't be turned any more, so it is only very small
            now[:, i] = self.model.own(np.where(np.abs(s) < TINY, TINY, s), r, t)
            if self.helped:
                pure[:, i] = matrices(np.where(np.abs(s) < TINY, TINY, s), r, t)
        out, pose = np.empty_like(now), np.empty_like(now)
        for j in self.order():
            p = self.parent[j]
            if p >= 0:
                now[j] = now[p] @ now[j]
            bone = now[j] @ k[j]
            if self.helped:
                # the bones get exactly what the joints have, and the helpers do the rest
                before = np.linalg.inv(rest[j]) @ (rest[p] @ np.linalg.inv(k[p]) if p >= 0 else np.eye(4))
                size, turn, place = apart(before @ pure[j] @ k[j])
                out[j], out[j, :, 3, 3] = 0, 1
                out[j, :, :3, :3], out[j, :, :3, 3] = turn * size[:, None, :], place
                pose[j] = bone
                continue
            above = pose[p] @ np.linalg.inv(rest[p]) @ rest[j] if p >= 0 else rest[j][None]
            around = above[:, :3, :3]
            if p >= 0 and self.model.alone[j]:
                # these bones don't take over the size in Blender either, but their place does
                around = pose[p][:, :3, :3] / np.maximum(np.linalg.norm(pose[p][:, :3, :3], axis=1), 1e-12)[:, None, :]
                around = around @ (np.linalg.inv(rest[p]) @ rest[j])[:3, :3]
            own = np.linalg.inv(above) @ bone
            own[:, :3, :3] = np.linalg.inv(around) @ bone[:, :3, :3]
            size, turn, place = apart(own)
            out[j], out[j, :, 3, 3] = 0, 1
            out[j, :, :3, :3], out[j, :, :3, 3] = turn * size[:, None, :], place
            # what Blender shows. That isn't always the same, because it can't squash something in every direction
            pose[j], pose[j, :, :3, 3] = above @ out[j], bone[:, :3, 3]
            pose[j, :, :3, :3] = around @ out[j, :, :3, :3]
        return out, pose

    def shears(self):
        """If a joint of this model can bend the ones after it out of shape: one that takes over the size of the joint before it,
        and has others behind it that don't."""
        free, kids = [p >= 0 and not a for p, a in zip(self.parent, self.model.alone)], self.parent
        return any(free[p] for j, p in enumerate(kids) if p >= 0 and self.model.alone[j])

    def from_bones(self, pose, rest):
        """The matrices of all bones [frame, bone, 4, 4] as numbers of the game: sizes, turns, places [frame, bone, 3]"""
        back = np.array([np.linalg.inv(x) for x in self.lean(rest)])
        j = np.einsum('fbij,bjk->fbik', pose, back)
        size, turn, place = [np.empty(j.shape[:2] + (3,)) for _ in range(3)]
        for b in self.order():
            p = self.parent[b]
            own = j[:, b] if p < 0 else np.linalg.inv(j[:, p]) @ j[:, b]
            if p >= 0 and self.model.alone[b]:
                own[:, :3, :3] *= np.where(np.abs(size[:, p]) < TINY, TINY, size[:, p])[:, :, None]
            s, a, place[:, b] = apart(own)
            size[:, b] = np.where(np.abs(s) < 2 * TINY, 0, s)
            turn[:, b] = angles(a, self.model.rest[1][b])
        return size, turn, place

    def exact(self):
        """How exact the turns have to be. On a giant the smallest turn moves the far end a lot."""
        big = max(np.linalg.norm(q[:3, 3]) for q in self.joint)
        return min(max(.0005 * 150 / max(big, 1), .0001), .0005)

    def pack(self, size, turn, place, loop=2):
        """The .bck."""
        return pack_bck(size, turn, place, loop, self.exact())


def round_off(k, v, unit, limit):
    """The file only has whole numbers for turns and how fast they change. Over many frames that adds up, so long pieces get
    another key in the middle, on the same way."""
    def at(p, q, t):
        size = q[0] - p[0]
        x = (t - p[0]) / size
        now = (1 - (3 - 2 * x) * x * x) * p[1] + (3 - 2 * x) * x * x * q[1] + (x - 1) ** 2 * x * size * p[3] + (x - 1) * x * x * size * q[2]
        fast = (6 * x * x - 6 * x) / size * (p[1] - q[1]) + (3 * x * x - 4 * x + 1) * p[3] + (3 * x * x - 2 * x) * q[2]
        return now, fast
    out, todo = [k[0]], list(k[1:])
    while todo:
        p, q = out[-1], todo[0]
        t = np.arange(p[0], q[0] + 1)
        rough = [[x[0]] + [round(y * unit) / unit for y in x[1:]] for x in (p, q)]
        if q[0] - p[0] < 4 or np.abs(at(rough[0], rough[1], t)[0] - v[p[0]:q[0] + 1]).max() <= limit + .75 / unit:
            out.append(todo.pop(0))
            continue
        m = (p[0] + q[0]) // 2
        x, fast = at(p, q, m)
        todo.insert(0, (m, float(x), float(fast), float(fast)))
    return out


def pack_bck(size, turn, place, loop=2, exact=.0005):
    """A .bck out of the numbers for every frame: [frame, joint, 3], turns in radians."""
    frames, joints = size.shape[:2]
    keys, turns = [], {}
    for j in range(joints):
        for axis in range(3):
            for kind, (a, limit) in enumerate(((size, .001), (turn, exact), (place, .01))):
                v = a[:, j, axis]
                if kind == 1:       # whole turns more or less are the same, and small numbers are kept more exactly
                    v = v - 2 * math.pi * round((v.max() + v.min()) / 4 / math.pi)
                if v.max() - v.min() < limit:
                    x = float(v[0])
                    keys.append([(0, 1. if a is size and abs(x - 1) < limit else x, 0, 0)])
                else:
                    if kind == 1:
                        turns[len(keys)] = v
                    keys.append([(t, x[0], b[0], c[0]) for t, x, b, c in fit(v[:, None], limit)])
    top = max([abs(x) for i, k in enumerate(keys) if i % 3 == 1 for q in k for x in q[1:]] or [0]) * 32768 / math.pi
    shift = 0
    while top / (1 << shift) > 32767.4:
        shift += 1
    unit = 32768 / math.pi / (1 << shift)
    for i, v in turns.items():
        keys[i] = round_off(keys[i], v, unit, exact)
    pools, seen, table = ([], [], []), ({}, {}, {}), []
    for i, k in enumerate(keys):
        kind = i % 3

        def number(x):
            return int(round(x * unit)) if kind == 1 else float(np.float32(x))
        if len(k) == 1:
            v, two = (number(k[0][1]),), 0
        else:
            two = int(any(number(b) != number(c) for _, _, b, c in k))
            when = int if kind == 1 else float
            v = tuple(y for t, x, b, c in k for y in ((when(t), number(x), number(b), number(c)) if two else (when(t), number(x), number(b))))
        at = seen[kind].get(v)
        if at is None:
            at = seen[kind][v] = len(pools[kind])
            pools[kind].extend(v)
        table.append((len(k), at, two))
    if max(len(p) for p in pools) > 65535:
        raise ValueError('too long')
    # in the file the order is: axis by axis, and for each one size, turn, place
    a = b''.join(struct.pack('>3H', *x) for x in table)
    b = struct.pack('>%df' % len(pools[0]), *pools[0])
    c = struct.pack('>%dh' % len(pools[1]), *pools[1])
    d = struct.pack('>%df' % len(pools[2]), *pools[2])
    body, spots = bytearray(b'\0' * 64), []
    for x in (a, b, c, d):
        spots.append(len(body))
        body += x + b'\0' * (-len(x) % 32)
    struct.pack_into('>4sIBbHHHHH4I', body, 0, b'ANK1', len(body), loop, shift, frames - 1, joints, *([len(p) for p in pools] + spots))
    return struct.pack('>8sII16s', b'J3D1bck1', 32 + len(body), 1, b'SVR1' + b'\xff' * 12) + bytes(body)
