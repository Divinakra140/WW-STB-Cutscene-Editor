# WW-STB-Cutscene-Editor, copyright (C) 2026 Divinakra
# Free software under the GNU General Public License, version 3. See the file LICENSE.
"""Reads the color movements (.brk) of the game, and mixes the picture of a material the way the game does it.
Knows nothing about Blender."""
import re

import numpy as np

try:
    from . import models
except ImportError:
    import models

get = models.get
LIGHT = re.compile(r'^(Z[AB]?toon|toon|ZA|ZB|.*_dummy|cy_kankyo)', re.I)


class Colors:
    """A .brk file: the colors of some materials at every frame."""

    def __init__(self, b):
        if b[:4] != b'J3D1' or b[4:8] not in (b'brk1', b'brk2') or b[0x20:0x24] != b'TRK1':
            raise ValueError('not a .brk file')
        d = b[0x20:]
        self.loop, _, self.length = get('>BBH', d, 8)
        counts, at = get('>2H', d, 12), get('>14I', d, 0x20)
        self.tracks = {}        # {(material, 'color' or 'constant', number): the four lines of red, green, blue, alpha}
        for kind in (0, 1):
            if not counts[kind]:
                continue
            names = models.names_at(d, at[4 + kind])
            for i in range(counts[kind]):
                e = at[kind] + 28 * i
                lines = []
                for c in range(4):
                    n, first, two = get('>3H', d, e + 6 * c)
                    o, size = at[6 + 4 * kind + c] + 2 * first, 4 if two else 3
                    if n == 1:
                        lines.append([(0, get('>h', d, o)[0], 0, 0)])
                    else:
                        v = [get('>%dh' % size, d, o + 2 * size * k) for k in range(n)]
                        lines.append([(x[0], x[1], x[2], x[-1]) for x in v])
                self.tracks[names[i], ('color', 'constant')[kind], d[e + 24]] = lines

    @staticmethod
    def value(keys, f):
        i = next((i for i, k in enumerate(keys) if k[0] > f), len(keys))
        if not keys:
            return 0
        if i == 0:
            return keys[0][1]
        if i == len(keys):
            return keys[-1][1]
        a, b = keys[i - 1], keys[i]
        size = b[0] - a[0]
        x = (f - a[0]) / size
        w = (3 - 2 * x) * x * x
        return (1 - w) * a[1] + w * b[1] + (x - 1) ** 2 * x * size * a[3] + (x - 1) * x * x * size * b[2]

    def at(self, f):
        """{material: {(kind, number): (red, green, blue, alpha)}}"""
        f, out = min(max(f, 0), self.length), {}
        for (name, kind, number), lines in self.tracks.items():
            v = [int(round(self.value(k, f))) for k in lines]
            low, high = (0, 255) if kind == 'constant' else (-1024, 1023)
            out.setdefault(name, {})[kind, number] = tuple(min(max(x, low), high) for x in v)
        return out


class Mixer:
    """The steps that the game uses to make the color of a material."""

    def __init__(self, model, material):
        b, sec, p = model.b, {}, 32
        while p + 8 <= len(b):
            tag, size = get('>4sI', b, p)
            if size < 8:
                break
            sec[tag] = b[p:p + size]
            p += size
        m = sec.get(b'MAT3')
        if m is None:
            raise ValueError('an old kind of model')
        at = get('>30I', m, 12)
        self.model, self.b = model, m
        e = at[0] + 0x14c * get('>H', m, at[1] + 2 * material)[0]

        def numbers(o, n, form='H'):
            return get('>%d%s' % (n, form), m, e + o)
        none = 0xffff
        self.steps = []
        count = m[at[19] + m[e + 4]]
        orders, stages, swaps = numbers(0xbc, 16), numbers(0xe4, 16), numbers(0x104, 16)
        k_color, k_alpha = numbers(0x9c, 16, 'B'), numbers(0xac, 16, 'B')
        tables = [tuple(m[at[22] + 4 * x:at[22] + 4 * x + 4]) if x != none else (0, 1, 2, 3) for x in numbers(0x124, 4)]
        for i in range(count):
            coord, picture, channel = get('>3B', m, at[16] + 4 * orders[i])
            swap = get('>2B', m, at[21] + 4 * swaps[i]) if swaps[i] != none else (0, 0)
            self.steps.append(dict(stage=m[at[20] + 20 * stages[i]:at[20] + 20 * stages[i] + 20], coord=coord, picture=picture, channel=channel,
                                   k=(k_color[i], k_alpha[i]), light=tables[swap[0]], look=tables[swap[1]]))
        self.color = [get('>4h', m, at[17] + 8 * x) if x != none else (0, 0, 0, 0) for x in numbers(0xdc, 4)]
        self.constant = [tuple(m[at[18] + 4 * x:at[18] + 4 * x + 4]) if x != none else (255,) * 4 for x in numbers(0x94, 4)]
        own = [tuple(m[at[5] + 4 * x:at[5] + 4 * x + 4]) if x != none else (255,) * 4 for x in numbers(8, 2)]
        # the game lights a material brightly at most places, so here it always has its own full color
        lit = [m[at[7] + 8 * x:at[7] + 8 * x + 8] if x != none else b'\0' * 8 for x in numbers(0xc, 4)]
        self.own = [tuple(own[i // 2][:3]) + (own[i // 2][3],) for i in range(4)]
        for i in range(4):
            if lit[i][1]:
                self.own[i] = (255, 255, 255, 255)      # the color is painted on the points
        self.use = [get('>H', m, at[15] + 2 * x)[0] if x != none else None for x in numbers(0x84, 8)]
        mix = at[25] + 4 * numbers(0x148, 1)[0]
        test = at[24] + 8 * numbers(0x146, 1)[0]
        self.clear = m[e] == 4 or m[mix] == 1
        self.test, self.mode = tuple(m[test:test + 5]), m[e]

    def infos(self):
        n = get('>H', self.model.tex, 8)[0]
        o, names = get('>2I', self.model.tex, 12)
        names, t, out = models.names_at(self.model.tex, names), self.model.tex, []
        for i in range(n):
            e = o + 32 * i
            kind, _, w, h, wx, wy, _, pk, _, po = get('>BBHHBBBBHI', t, e)
            out.append((names[i], e + get('>I', t, e + 28)[0], kind, w, h, e + po, pk, (wx, wy)))
        return out

    def picture(self, main, values=None):
        """The finished picture. main: the picture that lies on the model, values: what a .brk says about this material"""
        color, constant = [np.array(x, float) for x in self.color], [np.array(x, float) for x in self.constant]
        for (kind, i), v in (values or {}).items():
            if i < 4:
                (color if kind == 'color' else constant)[i] = np.array(v, float)
        h, w = main.rgba.shape[:2] if main else (4, 4)
        infos = self.infos()
        # 0 is the result, 1 to 3 are the colors that a .brk can move
        reg = [np.zeros((h, w, 4)) + color[(i + 3) % 4] for i in range(4)]

        def look(step):
            i = self.use[step['picture']] if step['picture'] < 8 else None
            if i is None or i >= len(infos):
                return np.full((h, w, 4), 255.)
            info = infos[i]
            if main and info[0] == main.name.partition(' and ')[0]:
                return main.rgba.astype(float)
            a = self.model.picture(info).rgba.astype(float)
            if LIGHT.match(info[0] or ''):
                return np.broadcast_to(a.reshape(-1, 4)[a[..., :3].sum(-1).argmax()], (h, w, 4))
            y, x = ((np.arange(h) + .5) * len(a) / h).astype(int), ((np.arange(w) + .5) * len(a[0]) / w).astype(int)
            return a[y][:, x]

        def fixed(number, alpha):
            """The constant color a step has picked."""
            if number < 8:
                v = 255 * (8 - number) / 8
                return v if alpha else np.array([v] * 3)
            if number < 12:
                return 255. if alpha else np.array([255.] * 3)
            if number < 16:
                return constant[number - 12][3] if alpha else constant[number - 12][:3]
            v = constant[(number - 16) % 4][(number - 16) // 4]
            return v if alpha else np.array([v] * 3)
        for step in self.steps:
            s = step['stage']
            tex, ras = look(step)[..., list(step['look'])], np.array(self.own[{0: 0, 1: 2, 2: 1, 3: 3, 4: 0, 5: 2}.get(step['channel'], 0)], float)[list(step['light'])]
            if step['channel'] in (6, 0xff):
                ras = np.zeros(4)
            kc, ka = fixed(step['k'][0], False), fixed(step['k'][1], True)

            def c(n):
                if n < 8:
                    r = reg[n // 2]
                    return r[..., 3:].repeat(3, -1) if n % 2 else r[..., :3]
                v = {8: tex[..., :3], 9: tex[..., 3:].repeat(3, -1), 10: ras[:3], 11: np.array([ras[3]] * 3), 12: 255., 13: 127.5, 14: kc}.get(n, 0.)
                return np.broadcast_to(v, (h, w, 3))

            def a(n):
                v = reg[n][..., 3] if n < 4 else {4: tex[..., 3], 5: ras[3], 6: ka}.get(n, 0.)
                return np.broadcast_to(v, (h, w))

            def mix(v, op, bias, scale, clamp):
                w0, x, y, z = v
                if op > 1:
                    # adds the third color where the first is bigger than the second, or the same
                    p, q = np.floor(np.clip(w0, 0, 255)), np.floor(np.clip(x, 0, 255))
                    r = z + np.where(p > q if op % 2 == 0 else p == q, y, 0)
                else:
                    p, q, y = [np.clip(k, 0, 255) for k in (w0, x, y)]
                    part = p + (q - p) * y / 255
                    r = (z - part if op else z + part) + (0, 127.5, -127.5)[bias if bias < 3 else 0]
                    r = r * (1, 2, 4, .5)[scale]
                return np.clip(r, 0, 255) if clamp else np.clip(r, -1024, 1023)
            rgb = mix([c(n) for n in s[1:5]], *s[5:9])
            alpha = mix([a(n) for n in s[10:14]], *s[14:18])
            new = reg[s[9]].copy()
            new[..., :3] = rgb
            reg[s[9]] = new
            new = reg[s[18]].copy()
            new[..., 3] = alpha
            reg[s[18]] = new
        out = np.clip(np.floor(reg[0] + .5), 0, 255).astype(np.uint8)
        if self.mode == 1:
            out[..., 3] = 255
        elif self.mode == 2:
            kind, ref = self.test[0], self.test[1]
            if kind in (4, 6):
                out[..., 3] = np.where(out[..., 3] > ref if kind == 4 else out[..., 3] >= ref, 255, 0)
        return out
