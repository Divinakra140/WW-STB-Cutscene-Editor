# WW-STB-Cutscene-Editor, copyright (C) 2026 Divinakra
# Free software under the GNU General Public License, version 3. See the file LICENSE.
"""Reads the models (.bdl, .bmd), pictures and movements (.bck) of the game. Knows nothing about Blender."""
import math
import re
import struct
import zlib

import numpy as np

get = struct.unpack_from


def names_at(b, o):
    n = get('>H', b, o)[0]
    return [b[o + get('>H', b, o + 6 + 4 * i)[0]:].split(b'\0')[0].decode('latin1') for i in range(n)]


def matrices(s, r, t):
    """Matrices from sizes, turns (radians) and places, for many joints at once."""
    a, b, c = r[:, 0], r[:, 1], r[:, 2]
    ca, sa, cb, sb, cc, sc = np.cos(a), np.sin(a), np.cos(b), np.sin(b), np.cos(c), np.sin(c)
    m = np.zeros((len(s), 4, 4))
    m[:, 0, 0], m[:, 0, 1], m[:, 0, 2] = cb * cc, sa * sb * cc - ca * sc, ca * sb * cc + sa * sc
    m[:, 1, 0], m[:, 1, 1], m[:, 1, 2] = cb * sc, sa * sb * sc + ca * cc, ca * sb * sc - sa * cc
    m[:, 2, 0], m[:, 2, 1], m[:, 2, 2] = -sb, sa * cb, ca * cb
    m[:, :3, :3] *= s[:, None, :]
    m[:, :3, 3] = t
    m[:, 3, 3] = 1
    return m


class Movement:
    """A .bck file."""

    def __init__(self, b):
        if b[:8] != b'J3D1bck1':
            raise ValueError('not a .bck file')
        self.loop, shift, self.length, joints = get('>BbHH', b, 0x28)
        ns, nr, nt = get('>3H', b, 0x2e)
        jo, so, ro, to = [0x20 + x for x in get('>4I', b, 0x34)]
        self.count, self.scale = joints, (1 << shift) * math.pi / 32768
        s, r, t = get('>%df' % ns, b, so), get('>%dh' % nr, b, ro), get('>%df' % nt, b, to)
        self.still = np.zeros((joints, 9))
        self.moving = []
        for j in range(joints):
            e = get('>27H', b, jo + 54 * j)
            for axis in range(3):
                for kind, (v, k) in enumerate(((s, 1.), (r, self.scale), (t, 1.))):
                    n, i, two = e[9 * axis + 3 * kind:9 * axis + 3 * kind + 3]
                    at = kind * 3 + axis
                    if n == 1:
                        self.still[j, at] = v[i] * k
                    elif n:
                        w = 4 if two else 3
                        keys = np.array(v[i:i + w * n], float).reshape(n, w)
                        keys[:, 1:] *= k
                        self.moving.append((j, at, keys[:, 0], keys[:, 1], keys[:, 2], keys[:, -1]))

    def at(self, f):
        v = self.still.copy()
        for j, at, t, x, before, after in self.moving:
            i = int(np.searchsorted(t, f, 'right'))
            if i == 0:
                v[j, at] = x[0]
            elif i == len(t):
                v[j, at] = x[-1]
            else:
                size = t[i] - t[i - 1]
                b = (f - t[i - 1]) / size
                w = (3 - 2 * b) * b * b
                v[j, at] = (1 - w) * x[i - 1] + w * x[i] + (b - 1) ** 2 * b * size * after[i - 1] + (b - 1) * b * b * size * before[i]
        return v[:, :3], v[:, 3:6], v[:, 6:]


class Picture:
    def __init__(self, name, rgba, wrap):
        self.name, self.rgba, self.wrap = name, rgba, wrap

    def png(self, double=(False, False), solid=False):
        """double: also draws the mirrored picture behind it, to the right or below. solid: nothing can be seen
        through"""
        a = self.rgba
        if solid:
            a = a.copy()
            a[..., 3] = 255
        for axis in (1, 0):
            if double[1 - axis]:
                a = np.concatenate([a, a[:, ::-1] if axis else a[::-1]], axis)
        h, w = a.shape[:2]
        raw = b''.join(b'\0' + a[y].tobytes() for y in range(h))

        def part(kind, d):
            return struct.pack('>I', len(d)) + kind + d + struct.pack('>I', zlib.crc32(kind + d) & 0xffffffff)
        return (b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)) +
                part(b'IDAT', zlib.compress(raw, 6)) + part(b'IEND', b''))


def rgb565(v):
    r, g, b = v >> 11 & 31, v >> 5 & 63, v & 31
    return np.stack([r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2, np.full_like(r, 255)], -1).astype(np.uint8)


def rgb5a3(v):
    r, g, b = v >> 10 & 31, v >> 5 & 31, v & 31
    solid = np.stack([r << 3 | r >> 2, g << 3 | g >> 2, b << 3 | b >> 2, np.full_like(r, 255)], -1)
    a = v >> 12 & 7
    clear = np.stack([(v >> 8 & 15) * 17, (v >> 4 & 15) * 17, (v & 15) * 17, a << 5 | a << 2 | a >> 1], -1)
    return np.where((v & 0x8000)[..., None] > 0, solid, clear).astype(np.uint8)


def decode(b, at, kind, w, h, pal=None, pal_kind=0):
    """A picture as rows of red, green, blue, alpha."""
    bw, bh = {0: (8, 8), 1: (8, 4), 2: (8, 4), 8: (8, 8), 9: (8, 4), 14: (8, 8)}.get(kind, (4, 4))
    nx, ny = -(-w // bw), -(-h // bh)
    n = nx * ny
    size = 64 if kind == 6 else 32
    d = np.frombuffer(b, np.uint8, n * size, at).reshape(n, size).astype(np.int64)
    pair = d.reshape(n, size // 2, 2)
    wide = pair[..., 0] << 8 | pair[..., 1]

    def grey(i, a):
        return np.stack([i, i, i, a], -1).astype(np.uint8)
    if kind in (0, 8):
        v = np.stack([d >> 4, d & 15], -1).reshape(n, bw * bh)
    if kind == 0:
        t = grey(v * 17, v * 17)
    elif kind == 1:
        t = grey(d, d)
    elif kind == 2:
        t = grey((d & 15) * 17, (d >> 4) * 17)
    elif kind == 3:
        t = grey(pair[..., 1], pair[..., 0])
    elif kind == 4:
        t = rgb565(wide)
    elif kind == 5:
        t = rgb5a3(wide)
    elif kind == 6:
        t = np.stack([pair[:, :16, 1], pair[:, 16:, 0], pair[:, 16:, 1], pair[:, :16, 0]], -1).astype(np.uint8)
    elif kind in (8, 9, 10):
        v = v if kind == 8 else d if kind == 9 else wide & 0x3fff
        count = min(int(v.max()) + 1, (len(b) - pal) // 2)
        p = np.frombuffer(b, '>u2', count, pal).astype(np.int64)
        p = grey(p & 255, p >> 8) if pal_kind == 0 else rgb565(p) if pal_kind == 1 else rgb5a3(p)
        t = p[np.minimum(v, count - 1)]
    elif kind == 14:
        q = d.reshape(n * 4, 8)
        c0, c1 = q[:, 0] << 8 | q[:, 1], q[:, 2] << 8 | q[:, 3]
        a, z = rgb565(c0).astype(np.int64), rgb565(c1).astype(np.int64)
        four = (c0 > c1)[:, None]
        c2, c3 = np.where(four, (2 * a + z) // 3, (a + z) // 2), np.where(four, (a + 2 * z) // 3, (a + z) // 2)
        c2[:, 3] = 255
        c3[:, 3] = np.where(four[:, 0], 255, 0)
        i = (q[:, 4:, None] >> np.array([6, 4, 2, 0]) & 3).reshape(n * 4, 16)
        t = np.stack([a, z, c2, c3], 1)[np.arange(n * 4)[:, None], i].reshape(n, 2, 2, 4, 4, 4)
        t = t.transpose(0, 1, 3, 2, 4, 5).reshape(n, 64, 4).astype(np.uint8)
    else:
        raise ValueError('unknown kind of picture')
    return t.reshape(ny, nx, bh, bw, 4).transpose(0, 2, 1, 3, 4).reshape(ny * bh, nx * bw, 4)[:h, :w]


class Model:
    """A .bdl or .bmd file as points and triangles that can be moved by a .bck."""

    def __init__(self, b):
        if b[:4] != b'J3D2':
            raise ValueError('not a model')
        self.b, sec, p = b, {}, 32
        while p + 8 <= len(b):
            tag, size = get('>4sI', b, p)
            if size < 8:
                break
            sec[tag] = b[p:p + size]
            p += size
        self.joints(sec[b'JNT1'])
        self.tree(sec[b'INF1'])
        self.weights(sec[b'DRW1'], sec[b'EVP1'])
        self.points(sec[b'VTX1'])
        self.shapes(sec[b'SHP1'])
        # a few old models have MAT2, where the numbers are at other places
        old = b'MAT3' not in sec
        self.materials(sec[b'MAT2' if old else b'MAT3'], sec[b'TEX1'], *(0x138, 0x70, 12) if old else (0x14c, 0x84, 15))

    def joints(self, b):
        n = get('>H', b, 8)[0]
        o, r, names = get('>3I', b, 12)
        self.joint_names = names_at(b, names)
        v = [get('>3f3h2x3f', b, o + 0x40 * get('>H', b, r + 2 * i)[0] + 4) for i in range(n)]
        v = np.array(v, float).reshape(n, 9)
        self.rest = v[:, :3], v[:, 3:6] * math.pi / 32768, v[:, 6:]
        # most joints don't take over the size of the joint before them
        self.alone = np.array([b[o + 0x40 * get('>H', b, r + 2 * i)[0] + 2] == 1 for i in range(n)])
        self.parent = [-1] * n

    def tree(self, b):
        p, above, now, material, self.order = get('>I', b, 20)[0], [-1], -1, 0, []
        while True:
            kind, i = get('>2H', b, p)
            p += 4
            if kind == 0:
                break
            if kind == 1:
                above.append(now)
            elif kind == 2:
                now = above.pop()
            elif kind == 0x10:
                self.parent[i], now = above[-1], i
            elif kind == 0x11:
                material = i
            elif kind == 0x12:
                self.order.append((i, material))
        self.chain = []

    def weights(self, d, e):
        n = get('>H', d, 8)[0]
        a, c = get('>2I', d, 12)
        self.draw = [(d[a + i], get('>H', d, c + 2 * i)[0]) for i in range(n)]
        self.mix, self.back = [], np.zeros((0, 4, 4))
        n = get('>H', e, 8)[0]
        if n:
            a, c, w, m = get('>4I', e, 12)
            k = 0
            for i in range(n):
                self.mix.append([(get('>H', e, c + 2 * (k + j))[0], get('>f', e, w + 4 * (k + j))[0]) for j in range(e[a + i])])
                k += e[a + i]
            count = min((len(e) - m) // 48, len(self.parent))
            self.back = np.zeros((count, 4, 4))
            self.back[:, :3] = np.frombuffer(e, '>f4', count * 12, m).reshape(count, 3, 4)
            self.back[:, 3, 3] = 1
            self.back[~np.isfinite(self.back).all(axis=(1, 2))] = 0
        # old models have a few empty ones at the end that nothing uses
        self.draw = [(k, x) if x < len(self.mix if k else self.parent) else (0, 0) for k, x in self.draw]

    def points(self, b):
        p, starts, kinds = get('>I', b, 8)[0], get('>13I', b, 12), {}
        while get('>I', b, p)[0] != 0xff:
            a, c, t, f = get('>IIIB', b, p)
            kinds[a] = c, t, f
            p += 16

        def read(kind, slot, per):
            if kind not in kinds:
                return None
            c, t, f = kinds[kind]
            o = starts[slot]
            end = min([x for x in starts if x > o] + [len(b)])
            form = ('u1', 'i1', '>u2', '>i2', '>f4')[t]
            per += c
            n = (end - o) // (np.dtype(form).itemsize * per)
            v = np.frombuffer(b, form, n * per, o).reshape(n, per).astype(float)
            return v / (1 << f) if t < 4 else v
        self.place, self.uv = read(9, 0, 2), read(13, 5, 1)
        if self.place.shape[1] == 2:
            self.place = np.hstack([self.place, np.zeros((len(self.place), 1))])

    def shapes(self, b):
        n = get('>H', b, 8)[0]
        o, r, _, ad, mt, dl, mi, pi = get('>8I', b, 12)
        self.tris = []
        for i in range(n):
            e = o + 0x28 * get('>H', b, r + 2 * i)[0]
            sort, packs, attrs, m_first, p_first = get('>BxHHHH', b, e)
            layout, p = [], ad + attrs
            while get('>I', b, p)[0] != 0xff:
                layout.append(get('>2I', b, p))
                p += 8
            form, slots = '>', []
            for a, t in layout:
                if t:
                    form += 'H' if t == 3 else 'B'
                    slots.append(a)
            size = struct.calcsize(form)
            i_matrix, i_place, i_uv = [slots.index(a) if a in slots else None for a in (0, 9, 13)]
            table, out = [0] * 10, []
            for k in range(packs):
                _, count, first = get('>HHI', b, mi + 8 * (m_first + k))
                for q in range(min(count, 10)):
                    x = get('>H', b, mt + 2 * (first + q))[0]
                    if x != 0xffff:
                        table[q] = x
                length, at = get('>2I', b, pi + 8 * (p_first + k))
                q, end = dl + at, dl + at + length
                while q < end:
                    kind = b[q] & 0xf8
                    if kind == 0:
                        q += 1
                        continue
                    count = get('>H', b, q + 1)[0]
                    q += 3
                    v = []
                    for x in range(count):
                        w = get(form, b, q + x * size)
                        v.append((table[w[i_matrix] // 3] if sort == 3 and i_matrix is not None else table[0], w[i_place], w[i_uv] if i_uv is not None else 0))
                    q += count * size
                    if kind == 0x98:
                        out += [(v[j], v[j + 1], v[j + 2]) if j % 2 == 0 else (v[j + 1], v[j], v[j + 2]) for j in range(count - 2)]
                    elif kind == 0xa0:
                        out += [(v[0], v[j], v[j + 1]) for j in range(1, count - 1)]
                    elif kind == 0x90:
                        out += [tuple(v[j:j + 3]) for j in range(0, count - 2, 3)]
                    elif kind == 0x80:
                        for j in range(0, count - 3, 4):
                            out += [(v[j], v[j + 1], v[j + 2]), (v[j], v[j + 2], v[j + 3])]
            self.tris.append(out)

    def materials(self, m, t, size, at_pictures, table):
        """Every material gets its first real picture (not the ones for the light)."""
        n = get('>H', t, 8)[0]
        o, names = get('>2I', t, 12)
        names = names_at(t, names)
        self.pictures, self.tex = {}, t
        infos = []
        for i in range(n):
            e = o + 32 * i
            kind, _, w, h, wx, wy, _, pk, _, po = get('>BBHHBBBBHI', t, e)
            infos.append((names[i], e + get('>I', t, e + 28)[0], kind, w, h, e + po, pk, (wx, wy)))
        count = get('>H', m, 8)[0]
        at, remap, m_names = get('>3I', m, 12)
        m_names, numbers = names_at(m, m_names), get('>I', m, 12 + 4 * table)[0]
        self.material, self.solid, self.unseen = [], set(), set()
        for i in range(count):
            e = at + size * get('>H', m, remap + 2 * i)[0]
            use = [get('>H', m, numbers + 2 * x)[0] for x in get('>8H', m, e + at_pictures) if x != 0xffff]
            use = [x for x in use if x < n]
            good = [x for x in use if not re.match(r'^(Z[AB]?toon|toon|ZA|ZB|.*_dummy|cy_kankyo)', infos[x][0], re.I)] or use
            info = infos[good[0]] if good else None
            if re.search(r'dam[AB](\(\d+\))?$', m_names[i] or ''):
                # the game draws the eyes three times, and two of them are only there so hair can't hide them
                self.unseen.add(i)
            pupil = next((infos[x] for x in use if 'hitomi' in (infos[x][0] or '').lower()), None)
            if size == 0x14c and pupil and pupil != info:
                # the pupil is a picture of its own, that can move over the eye
                k = get('>H', m, e + 0x4a)[0]
                move = get('>2f', m, get('>I', m, 0x40)[0] + 100 * k + 28) if k != 0xffff else (0, 0)
                info += (pupil, move)
            self.material.append((m_names[i], info))
            if size == 0x14c:
                # the game doesn't always use the see-through parts of a picture
                test, mix = m[get('>I', m, 0x6c)[0] + 8 * get('>H', m, e + 0x146)[0]:][:5], m[get('>I', m, 0x70)[0] + 4 * get('>H', m, e + 0x148)[0]]
                if m[e] == 1 and mix == 0 and test[0] == 7 and test[3] == 7:
                    self.solid.add(i)

    def picture(self, info):
        name = info[0] if len(info) < 9 else '%s and %s' % (info[0], info[8][0])
        if name not in self.pictures:
            _, at, kind, w, h, pal, pal_kind, wrap = info[:8]
            a = decode(self.tex, at, kind, w, h, pal, pal_kind)
            if len(info) > 8:
                b, (x, y) = self.picture(info[8]).rgba, info[9]
                row = np.clip(((np.arange(h) + .5) / h + y) * len(b), 0, len(b) - 1).astype(int)
                column = np.clip(((np.arange(w) + .5) / w + x) * len(b[0]), 0, len(b[0]) - 1).astype(int)
                a = a.copy()
                a[..., :3] = (a[..., :3].astype(int) * b[row][:, column, :3] // 255).astype(np.uint8)
            self.pictures[name] = Picture(name, a, wrap)
        return self.pictures[name]

    # ---------------------------------------------------------------------- the finished thing

    def mesh(self):
        """Gives (triangles, uv for every corner, material for every triangle). The points come from pose()."""
        index, faces, uv, mats = {}, [], [], []
        for shape, material in self.order:
            for tri in self.tris[shape] if material not in self.unseen else ():
                f = [index.setdefault((x[0], x[1]), len(index)) for x in tri]
                if len(set(f)) < 3:
                    continue
                faces.append(f)
                uv += [x[2] for x in tri]
                mats.append(material)
        keys = sorted(index, key=index.get)
        self.which = np.array([k[0] for k in keys], int)
        self.local = np.ones((len(keys), 4))
        self.local[:, :3] = self.place[[k[1] for k in keys]] if keys else 0
        uv = self.uv[uv][:, :2] if self.uv is not None and uv else np.zeros((len(uv), 2))
        return faces, uv, mats

    def own(self, s, r, t):
        """The matrix of every joint in the space of the joint before it, like the game makes it."""
        m, p = matrices(s, r, t), np.array(self.parent)
        a = np.nonzero(self.alone & (p >= 0))[0]
        size = s[p[a]]
        m[a, :3, :3] /= np.where(np.abs(size) < 1e-6, 1e-6, size)[:, :, None]
        return m

    def joints_at(self, movement=None, f=0.):
        s, r, t = self.rest
        if movement:
            n = min(movement.count, len(s))
            a = movement.at(f)
            if n < len(s):
                s, r, t = [np.concatenate([x[:n], y[n:]]) for x, y in zip(a, (s, r, t))]
            else:
                s, r, t = [x[:n] for x in a]
        m = self.own(s, r, t)
        done = [None] * len(m)

        def world(i):
            if done[i] is None:
                p = self.parent[i]
                done[i] = m[i] if p < 0 else world(p) @ m[i]
            return done[i]
        return [world(i) for i in range(len(m))]

    def pose(self, movement=None, f=0., root=None, at=None):
        """All points, in the directions of the game."""
        w = self.joints_at(movement, f) if at is None else at
        if root is not None:
            w = [root @ x for x in w]
        m = np.zeros((len(self.draw), 4, 4))
        for i, (mixed, x) in enumerate(self.draw):
            if not mixed:
                m[i] = w[x]
            else:
                for j, k in self.mix[x]:
                    m[i] += k * (w[j] @ self.back[j])
        return np.einsum('aij,aj->ai', m[self.which][:, :3], self.local) if len(self.local) else np.zeros((0, 3))
