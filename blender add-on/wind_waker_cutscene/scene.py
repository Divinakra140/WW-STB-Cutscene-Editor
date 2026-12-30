# WW-STB-Cutscene-Editor, copyright (C) 2026 Divinakra
# Free software under the GNU General Public License, version 3. See the file LICENSE.
"""The scene as numbers: where the camera and the actors are at every step, and new ways written back.

This part knows nothing about Blender. All places are in the game's own directions (y is up).
The formulas are the ones of the game (JStudio functionvalue.cpp in the Wind Waker decompilation).
"""
import math
import struct
from bisect import bisect_right

import numpy as np

try:
    from . import cutscene_editor as ce
except ImportError:
    import cutscene_editor as ce

get = struct.unpack_from
FPS = 30
Oops = ce.Oops

GROUPS = {'actor': {'position': (12, 9, 10, 11), 'turn': (16, 13, 14, 15), 'size': (20, 17, 18, 19)},
          'camera': {'position': (24, 21, 22, 23), 'look at': (28, 25, 26, 27), 'roll': (38,), 'view angle': (39,)}}
START = {'size': 1., 'view angle': 50.}


# ------------------------------------------------------------------------------------ curves

def outside(how, x, size):
    if how == 1:
        return math.fmod(x, size) + (size if math.fmod(x, size) < 0 else 0) if size else 0.
    if how == 2 and size:
        x = math.fmod(abs(x), 2 * size)
        return 2 * size - x if x > size else x
    if how == 3:
        return min(max(x, 0.), size)
    return x


def hermite(c0, c1, x, c2, x2, c3, x3):
    a = c0 - c1
    b = a / (x2 - c1)
    c = b - 1.
    d = (3. - 2. * b) * b * b
    return (1. - d) * x + d * c3 + c * c * a * c2 + c * a * b * x3


def spline(t, p, k):
    """A cubic B-spline with its own distance between the points."""
    a, b, c = t - k[0], t - k[1], t - k[2]
    d, e, f = k[3] - t, k[4] - t, k[5] - t
    v = 1. / (k[3] - k[2])
    b3, b2 = d * v / (k[3] - k[1]), c * v / (k[4] - k[2])
    b1, b4, b5 = d * b3 / (k[3] - k[0]), (b * b3 + e * b2) / (k[4] - k[1]), c * b2 / (k[5] - k[2])
    return d * b1 * p[0] + (a * b1 + e * b4) * p[1] + (b * b4 + f * b5) * p[2] + c * b5 * p[3]


# a file without any colors. It is only there so the game makes room for colors that start later
ROOM = 'room_for_colors.brk'


class Curve:
    def __init__(self, all_curves, kind, paras):
        self.all, self.kind = all_curves, kind
        p = dict(paras)
        d = p[1]
        self.range = get('>2f', p[18]) if 18 in p else None
        self.adjust = get('>I', p[20])[0] if 20 in p else 0
        self.style = get('>I', p[22])[0] if 22 in p else 0
        self.out = get('>HH', p[21]) if 21 in p else (0, 0)
        if kind == 1:
            self.refs = get('>%dI' % (len(p[17]) // 4), p[17])[1:]
            self.op = get('>I', d)[0]
            self.value = get('>f' if self.op > 2 else '>I', d, 4)[0]
        elif kind == 2:
            self.value = get('>f', d)[0]
        elif kind == 3:
            self.ends = get('>2f', d)
        elif kind == 4:
            self.every, n = get('>fI', d)
            self.v = get('>%df' % n, d, 8)
        elif kind in (5, 6):
            n = get('>I', d)[0]
            self.step = 2 if kind == 5 else n >> 28
            n &= 0xfffffff
            v = get('>%df' % (self.step * n), d, 4)
            self.v = v
            self.t = v[::self.step]
            self.p = [v[i:i + self.step] for i in range(0, len(v), self.step)]

    def inside(self, t):
        if not self.range:
            return t
        a, z = self.range
        x, size = t - a, z - a
        if x < 0:
            x = outside(self.out[0], x, size)
        elif x >= size:
            x = outside(self.out[1], x, size)
        return x + a

    def time(self, t):
        """range_getParameter: fits the time of the line onto the times of the points."""
        if not self.range or self.adjust == 0:
            return self.inside(t)
        front, back = self.t[0], self.t[-1]
        a, z = self.range
        if self.adjust == 1:
            return self.inside(t + a) - a + front
        if self.adjust == 2:
            return self.inside(t + z) - z + back
        if self.adjust == 3:
            return self.inside(t + .5 * (a + z)) - .5 * (a + z) + .5 * (front + back)
        x = self.inside(t)
        return front + (x - a) * (back - front) / (z - a) if z > a else front

    def at(self, t):
        k = self.kind
        if k == 2:
            return self.value
        if k == 1:
            return self.mix(t)
        if k == 3:
            return self.change(self.inside(t))
        if k == 4:
            x = self.inside(t) / self.every if self.adjust != 4 else (len(self.v) - 1) * (self.inside(t) - self.range[0]) / (self.range[1] - self.range[0])
            v, n = self.v, len(self.v)
            if x < 0:
                return v[0]
            if x >= n - 1:
                return v[-1]
            i = int(x)
            return self.between(x, i, [(j, y) for j, y in enumerate(v)])
        t = self.time(t)
        i = bisect_right(self.t, t)
        if i == 0:
            return self.p[0][1]
        if i == len(self.p):
            return self.p[-1][1]
        a, b = self.p[i - 1], self.p[i]
        if k == 6:
            return hermite(t, a[0], a[1], a[-1], b[0], b[1], b[2])
        return self.between(t, i - 1, self.p)

    def between(self, t, i, p):
        a, b, n = p[i], p[i + 1], len(p)
        style = self.style
        if style == 3 and n < 3:
            style = 1
        if style == 1:
            return a[1] + (b[1] - a[1]) * (t - a[0]) / (b[0] - a[0])
        if style == 2:
            return hermite(t, a[0], a[1], 0., b[0], b[1], 0.)
        if style != 3:
            return a[1]
        # the missing points at both ends are mirrored, like in the game
        t2, t3 = a[0], b[0]
        t4 = p[i + 2][0] if i + 2 < n else 2 * t3 - t2
        t1 = p[i - 1][0] if i > 0 else 2 * t2 - t3
        t0 = p[i - 2][0] if i > 1 else 2 * t1 - t2 if i == 1 else 2 * t2 - t4
        t5 = p[i + 3][0] if i + 3 < n else 2 * t4 - t3 if i + 2 < n else 2 * t3 - t1
        v0 = p[i - 1][1] if i > 0 else 2 * a[1] - b[1]
        v3 = p[i + 2][1] if i + 2 < n else 2 * b[1] - a[1]
        return spline(t, (v0, a[1], b[1], v3), (t0, t1, t2, t3, t4, t5))

    def change(self, x):
        a, z = self.range
        if self.adjust in (0, 1):
            return self.ends[x >= a]
        if self.adjust == 2:
            return self.ends[x >= z]
        if self.adjust == 4 and self.style:
            if x < a:
                return self.ends[0]
            if x >= z:
                return self.ends[1]
            if self.style == 2:
                return hermite(x, a, self.ends[0], 0., z, self.ends[1], 0.)
            return self.ends[0] + (x - a) * (self.ends[1] - self.ends[0]) / (z - a)
        return self.ends[x >= .5 * (a + z)]

    def mix(self, t):
        c = [self.all[i] for i in self.refs]
        if self.op == 1:
            return c[self.value].at(t) if self.value < len(c) else 0.
        if self.op == 2:
            if len(c) < 2:
                return 0.
            i, m = int(math.floor(c[0].at(t))), len(c) - 1
            if self.value == 1:
                i %= m
            elif self.value == 2:
                i = int(outside(2, i, m - 1)) if m > 1 else 0
            return c[min(max(i, 0), m - 1) + 1].at(t)
        if self.op == 3:
            t -= self.value
            for x in c:
                t = x.at(t)
            return t
        v = [x.at(t) for x in c]
        if self.op == 4:
            return sum(v) + self.value
        if self.op == 6:
            r = self.value
            for x in v:
                r *= x
            return r
        r = v[0]
        for x in v[1:]:
            r = r - x if self.op == 5 else r / x
        return r - self.value if self.op == 5 else r / self.value


# ------------------------------------------------------------------------------------ the scene

class Part:
    """One actor, camera, sound ... with its lines as [step, line]."""

    def __init__(self, code, flag, name, steps):
        self.code, self.flag, self.raw_name = code, flag, name
        self.kind, self.name = ce.BLOCKS.get(code), name.rstrip(b'\0').decode('latin1')
        self.lines, now, self.last = [], 0, (0, 0)
        waiting = False
        for t, v in steps:
            if t == 2 and v:
                if waiting:
                    self.lines.append([now, None, None])
                now += v
                waiting = True
                continue
            waiting = False
            if t == 0:
                self.last = (t, v)
            else:
                self.lines.append([now, t, v])
        self.end = now

    def steps(self):
        out, now = [], 0
        for at, t, v in self.lines:
            if at > now:
                out.append((2, at - now))
                now = at
            if t is not None:
                out.append((t, v))
        if self.end > now:
            out.append((2, self.end - now))
        return out + [self.last]

    def commands(self):
        for at, t, v in self.lines:
            if t == 0x80:
                for c, d in v:
                    yield at, c, d

    def add(self, at, paras, first=True):
        """Puts commands onto the line at this step, or makes a new line."""
        for x in self.lines:
            if x[0] == at and x[1] == 0x80:
                x[2] = paras + x[2] if first else x[2] + paras
                return
        i = next((i for i, x in enumerate(self.lines) if x[0] > at), len(self.lines))
        self.lines.insert(i, [at, 0x80, paras])

    def drop(self, codes):
        """Takes commands out, and the lines that are empty then."""
        for x in self.lines:
            if x[1] == 0x80 and x[2]:
                x[2] = [p for p in x[2] if p[0] < 256 or p[0] >> 5 not in codes]
                if not x[2]:
                    x[1] = -1
        self.lines = [x for x in self.lines if x[1] != -1]


class Scene:
    def __init__(self, text, files):
        self.files = files
        self.version, self.raw, objects = ce.parse(ce.from_text(text, files))
        self.parts = [Part(*x) for x in objects]
        self.curves = []
        for t, _, paras in self.raw or []:
            self.curves.append(Curve(self.curves, t, paras))
        self.length = max([p.end for p in self.parts] or [0])

    def part(self, kind, name):
        return next((p for p in self.parts if p.kind == kind and p.name == name), None)

    def actors(self):
        return [p for p in self.parts if p.kind == 'actor']

    def camera(self):
        return next((p for p in self.parts if p.kind == 'camera'), None)

    def channel(self, changes, start, n):
        """The number at every step. changes: [(step, kind of value, value)]"""
        out = np.full(n, float(start))
        for i, (at, how, v) in enumerate(changes):
            end = min(changes[i + 1][0], n) if i + 1 < len(changes) else n
            if at >= end:
                continue
            if how == 2:
                out[at:end] = v
            elif how == 3:
                out[at:end] = v * np.arange(end - at) / FPS
            elif how == 18:
                c = self.curves[v]
                if c.kind == 2:
                    out[at:end] = c.value
                    continue
                last = None
                for k in range(end - at):
                    last = c.at(k / FPS)
                    out[at + k] = last
            elif at:
                out[at:end] = out[at - 1]
        return out

    def track(self, part, group, n):
        """Gives (numbers at every step, first step with a value or None, steps with a new value)."""
        codes = GROUPS[part.kind][group]
        count = 1 if len(codes) == 1 else 3
        changes, times = [[] for _ in range(count)], []
        for at, c, d in part.commands():
            how, code = c & 31, c >> 5
            if c < 256 or code not in codes:
                continue
            times.append(at)
            whole = code == codes[0]
            axes = range(count) if whole else [codes.index(code) - 1]
            for k, axis in enumerate(axes):
                if how in (2, 3):
                    v = get('>f', d, 4 * k)[0]
                elif how == 18:
                    v = get('>I', d, 4 * k)[0]
                else:
                    how, v = 1, 0
                changes[axis].append((at, how, v))
        a = np.stack([self.channel(x, START.get(group, 0.), n) for x in changes], 1)
        first = min(times) if times else None
        if first:
            a[:first] = a[first] if first < n else a[-1]
        return a, first, sorted(set(times))

    # -------------------------------------------------------------------------------- playing the scene

    def play(self, part):
        """What an actor shows: a list of (step, model, movement, play mode, [kind of frame, value, since])."""
        model = move = None
        mode, frame, out = 0, (2, 0., 0), []
        for at, c, d in part.commands():
            how, code = c & 31, c >> 5
            if c == 0x81 and part.name == 'Link':
                s = ce.extra_text(d, self.files) or ''
                v = s.partition(': ')[2].partition(']')[0].split() if ' [medium' in s[:18] else []
                if v and v[0].isdigit() and int(v[0]) != 0xffff:
                    move = int(v[0])
            elif c < 256:
                continue
            elif code == 57 and how == 25:
                model = self.files.name(get('>I', d)[0])
            elif code == 58 and how == 25 and part.name != 'Link':
                move = self.files.name(get('>I', d)[0])
            elif code == 67 and how == 2:
                mode = get('>I', d)[0]
            elif code == 59 and how in (2, 3):
                frame = (how, get('>f', d)[0], at)
            elif code == 59 and how == 18:
                frame = (how, get('>I', d)[0], at)
            now = (at, model, move, mode, frame)
            if out and out[-1][0] == at:
                out[-1] = now
            else:
                out.append(now)
        return out

    def colors(self, part):
        """The color movements of an actor: a list of (step, name, it runs by itself)."""
        out, played = [], self.play(part)
        fresh = [x[0] for i, x in enumerate(played) if i and x[1] != played[i - 1][1]]
        for at, c, d in part.commands():
            s = ce.extra_text(d, self.files) or '' if c == 0x81 and part.name[:5] == 'd_act' else ''
            v = s.partition(' [big: ')[2].partition(']')[0].split()
            for kind, name in zip(v[::2], v[1::2]):
                if kind in ('0x4', '0x7') and name.lower().endswith('.brk') and name.lower() != ROOM:
                    now = (at, name, kind == '0x7')
                    if not out or out[-1][1:] != now[1:] or any(out[-1][0] < x <= at for x in fresh):
                        out.append(now)
        return out

    def slots(self, part):
        """Every file an actor gets for its colors: a list of (step, name)."""
        out = []
        for at, c, d in part.commands():
            s = ce.extra_text(d, self.files) or '' if c == 0x81 else ''
            v = s.partition(' [big: ')[2].partition(']')[0].split()
            out += [(at, n) for kind, n in zip(v[::2], v[1::2]) if kind in ('0x4', '0x7')]
        return out

    def raw_frame(self, state, step):
        """The number the scene gives, before the movement goes back to its start. Colors use it like this."""
        how, v, since = state[4]
        t = max(step - since, 0) / FPS
        return v if how == 2 else v * t if how == 3 else self.curves[v].at(t)

    def frame(self, state, step, length):
        """Which picture of the movement is shown."""
        mode, f = state[3], self.raw_frame(state, step)
        if mode >> 8 == 1:
            f = length - f
        if length > 0 and (f < 0 or f >= length):
            f = outside(mode & 255, f, length)
        return f

    # -------------------------------------------------------------------------------- writing it back

    def new_curve(self, keys):
        """keys: [(step, value, slope before, slope after)] with slopes per step. Gives the number of the curve."""
        if self.raw is None:
            self.raw = []
        two = any(abs(a - b) > 1e-6 for _, _, a, b in keys)
        n = 4 if two else 3
        v = []
        for t, x, a, b in keys:
            v += [t / FPS, x, a * FPS] + ([b * FPS] if two else [])
        data = struct.pack('>I', len(keys) | n << 28) + struct.pack('>%df' % len(v), *v)
        paras = [(18, struct.pack('>2f', keys[0][0] / FPS, keys[-1][0] / FPS)), (1, data), (0, b'')]
        self.raw.append((6, b'', paras))
        self.curves.append(Curve(self.curves, 6, paras))
        return len(self.raw) - 1

    def write(self, part, group, a, first, limit):
        """Replaces the way of one thing by new numbers for every step."""
        codes = GROUPS[part.kind][group]
        part.drop(codes)
        n = min(len(a), part.end + 1)
        cuts = [first] + [c for c in find_cuts(a[:n], limit) if c > first] + [n]
        for s, e in zip(cuts, cuts[1:]):
            keys = fit(a[s:e], limit)
            axes = []
            for k in range(a.shape[1]):
                b = a[s:e, k]
                if b.max() - b.min() < limit / 5:
                    axes.append((2, float(np.float32(round(float(b[0]), 4)))))
                else:
                    axes.append((18, self.new_curve([(t, v[k], l[k], r[k]) for t, v, l, r in keys])))
            if len({h for h, _ in axes}) == 1:
                h = axes[0][0]
                paras = [(codes[0] << 5 | h, struct.pack('>%d%s' % (len(axes), 'fI'[h == 18]), *[v for _, v in axes]))]
            else:
                paras = [(codes[k + 1] << 5 | h, struct.pack('>f' if h == 2 else '>I', v)) for k, (h, v) in enumerate(axes)]
            part.add(s, paras)

    def used(self):
        out, todo = set(), []
        for p in self.parts:
            for _, c, d in p.commands():
                if c > 255 and c & 31 == 18:
                    todo += get('>%dI' % (len(d) // 4), d)
        while todo:
            i = todo.pop()
            if i not in out:
                out.add(i)
                todo += self.curves[i].refs if self.curves[i].kind == 1 else ()
        return out

    def clean(self, before):
        """Drops the curves nobody uses any more. The ones that were not used before stay."""
        now = self.used()
        keep = [i for i in range(len(self.raw or [])) if i in now or i not in before and i < self.old_count]
        if self.raw is None or len(keep) == len(self.raw):
            return
        new = {old: i for i, old in enumerate(keep)}
        raw = []
        for i in keep:
            t, name, paras = self.raw[i]
            if t == 1:
                paras = [(k, struct.pack('>I', get('>I', d)[0]) + b''.join(struct.pack('>I', new.get(x, 0)) for x in get('>%dI' % (len(d) // 4 - 1), d, 4)))
                         if k == 17 else (k, d) for k, d in paras]
            raw.append((t, name, paras))
        self.raw = raw
        for p in self.parts:
            for x in p.lines:
                if x[1] == 0x80:
                    x[2] = [(c, struct.pack('>%dI' % (len(d) // 4), *[new[i] for i in get('>%dI' % (len(d) // 4), d)]))
                            if c > 255 and c & 31 == 18 else (c, d) for c, d in x[2]]

    def set_length(self, n):
        """A longer or shorter scene: everything that lasts until the end moves its end."""
        d = n - self.length
        for p in self.parts:
            if d and self.length - p.end <= 3:
                last = max([x[0] for x in p.lines] or [0])
                if p.end + d < last:
                    raise Oops('the scene can\'t end that early, because "%s" still does something at %.2f seconds' % (p.name, last / FPS))
                p.end += d
        self.length = n

    def text(self, title, more=None):
        b = ce.build(self.version, self.raw, [(p.code, p.flag, p.raw_name, p.steps()) for p in self.parts])
        s = ce.to_text(b, title, self.files, more)
        if ce.from_text(s, self.files) != b:
            raise Oops('something went wrong while writing the text, so nothing was changed')
        return s

    def begin(self):
        self.old_count = len(self.raw or [])
        return self.used()


# ------------------------------------------------------------------------------------ smooth ways through numbers

def find_cuts(a, limit):
    """The steps where something jumps instead of moving."""
    if len(a) < 3:
        return []
    d = np.abs(np.diff(a, axis=0))
    pad = np.zeros((1, a.shape[1]))
    near = np.maximum(np.concatenate([pad, d[:-1]]), np.concatenate([d[1:], pad]))
    jump = d > 4 * near + 10 * limit
    # a jump from one resting place to another, or in the middle of a move
    return [int(i) + 1 for i in np.nonzero(jump.any(axis=1))[0]]


def slopes(a, limit):
    """How fast every number changes at every step, looking back and looking ahead."""
    n = len(a)
    if n < 2:
        z = np.zeros_like(a)
        return z, z
    back, ahead = np.empty_like(a), np.empty_like(a)
    d = np.diff(a, axis=0)
    back[1:], ahead[:-1] = d, d
    back[0], ahead[-1] = d[0], d[-1]
    if n > 2:
        back[2:] = (3 * a[2:] - 4 * a[1:-1] + a[:-2]) / 2
        ahead[:-2] = (-3 * a[:-2] + 4 * a[1:-1] - a[2:]) / 2
        middle = (a[2:] - a[:-2]) / 2
        soft = np.abs(d[1:] - d[:-1]) < limit
        back[1:-1] = np.where(soft, middle, back[1:-1])
        ahead[1:-1] = np.where(soft, middle, ahead[1:-1])
        back[0], ahead[-1] = ahead[0], back[-1]
    return back, ahead


def fit(a, limit):
    """As few points as possible for a smooth way that is never further off than the limit.
    Gives [(step, values, slopes before, slopes after)]."""
    n = len(a)
    a = np.asarray(a, float)
    if n == 1 or np.all(np.abs(a - a[0]) < limit / 5):
        z = np.zeros(a.shape[1])
        return [(0, a[0], z, z)]
    back, ahead = slopes(a, limit)

    def good(i, j):
        size = j - i
        if size < 2:
            return True
        b = np.arange(size + 1)[:, None] / size
        w = (3 - 2 * b) * b * b
        s = b * size
        v = (1 - w) * a[i] + w * a[j] + (b - 1) ** 2 * s * ahead[i] + (b - 1) * s * b * back[j]
        return np.abs(v - a[i:j + 1]).max() <= limit

    keys, i = [0], 0
    while i < n - 1:
        size, best = 1, 1
        while i + size <= n - 1 and good(i, i + size):
            best, size = size, size * 2
        low, high = best, min(size, n - i)
        if i + size > n - 1 and good(i, n - 1):
            low = high = n - 1 - i
        while high - low > 1:
            m = (low + high) // 2
            low, high = (m, high) if good(i, i + m) else (low, m)
        i += low
        keys.append(i)
    # a piece of one step has no room for a bend: it goes straight
    b, f = back.copy(), ahead.copy()
    for p, q in zip(keys, keys[1:]):
        if q - p == 1:
            f[p] = b[q] = a[q] - a[p]
    b[0], f[-1] = f[0], b[-1]
    return [(k, a[k], b[k], f[k]) for k in keys]
