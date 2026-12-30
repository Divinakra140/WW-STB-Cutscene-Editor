# WW-STB-Cutscene-Editor, copyright (C) 2026 Divinakra
# Free software under the GNU General Public License, version 3. See the file LICENSE.
"""Changing color movements (.brk) with keys. The keys belong to an actor and lie at the moments of the scene where you see them."""
import base64
import collections
import hashlib
import json
import re
import struct

import bpy

from . import colors as cl
from . import models
from .scene import ROOM

NEW = bpy.app.version >= (2, 80, 0)
LOOPS = [('0', 'Once, then hold the end', ''), ('1', 'Once, then back to the start', ''), ('2', 'Again and again', ''),
         ('3', 'Forward and back, once', ''), ('4', 'Forward and back, again and again', '')]
PLACE = re.compile(r'^ww_tints\[(\d+)\]\.(\w+)$')
# not empty while the add-on writes the colors itself, and what the color keys said the last time
BUSY, SEEN = [], {}
CHOICES, MIXERS = {}, {}
EMPTY = 'room for more '
# what is told to the rest of the add-on: something was picked (with the row), and the length changed
CALLS = {}


def with_room(m, most):
    """The .brk with more colors than it uses. They belong to a material that no model has, so nobody sees them. most: how many it needs"""
    tracks = collections.OrderedDict(m.tracks)
    for kind, n in zip(('color', 'constant'), most):
        for i in range(n - sum(k == kind for _, k, _ in m.tracks)):
            tracks['%s%d' % (EMPTY, i // 4), kind, i % 4] = [[(0, 0, 0, 0)] for _ in range(4)]
    return cl.pack(tracks, m.length, m.loop)


def curves_of(data):
    a = data.animation_data
    if not a or not a.action:
        return []
    slot = getattr(a, 'action_slot', None)
    if slot is None:
        return list(a.action.fcurves)
    bags = [s.channelbag(slot) for l in a.action.layers for s in l.strips]
    return [f for b in bags if b for f in b.fcurves]


def actors(scene):
    return [o for o in scene.objects if o.get('ww_kind') == 'actor' and len(o.ww_colors)]


def find(scene, name):
    """(the actor that has the keys of this color movement, its settings), or (None, None)"""
    for o in actors(scene) if name else ():
        for e in o.ww_colors:
            if e.name.lower() == name.lower():
                return o, e
    return None, None


class Edited:
    """The color keys in Blender, used like a .brk."""

    def __init__(self, obj, edit, live=False):
        self.obj, self.edit, self.live = obj, edit, live
        self.length, self.loop = edit.length, int(edit.loop)
        self.rows = [(i, t) for i, t in enumerate(obj.ww_tints) if t.file == edit.name]
        self.curves = {(f.data_path, f.array_index): f for f in curves_of(obj) if f.data_path.startswith('ww_tints[')}

    def when(self, f):
        """The moment of the scene where the keys of this color frame are."""
        return self.edit.start + f * self.edit.scale

    def curve(self, i, c):
        return self.curves.get(('ww_tints[%d].%s' % (i, 'color' if c < 3 else 'alpha'), c % 3))

    def value(self, i, c, f):
        """From 0 to 255. c: red, green, blue or alpha"""
        line, t = None if self.live else self.curve(i, c), self.obj.ww_tints[i]
        v = 255 * (line.evaluate(self.when(f)) if line else t.color[c] if c < 3 else t.alpha)
        low, high = cl.used_by(t.kind)
        return min(max(v, low), high)

    def at(self, f):
        f, out = min(max(f, 0), self.length), {}
        for i, t in self.rows:
            out.setdefault(t.material, {})[t.kind, t.number] = tuple(int(round(self.value(i, c, f))) for c in range(4))
        return out

    def lines(self, i, what):
        return [self.curve(i, c) for c in (range(3) if what == 'color' else (3,))]

    def keys_at(self, line, f):
        return [k for k in line.keyframe_points if abs(k.co[0] - self.when(f)) < .3 * max(self.edit.scale, .01)] if line else []

    def keyed(self, i, what, f):
        """(is there a key at this frame, does what you see still need one)"""
        t = self.obj.ww_tints[i]
        v = list(t.color) if what == 'color' else [t.alpha]
        lines = self.lines(i, what)
        return any(self.keys_at(x, f) for x in lines), any(x is None or abs(x.evaluate(self.when(f)) - y) > .002 for x, y in zip(lines, v))

    def tracks(self):
        """The keys the way the game wants them, and if anything is different from the file: (tracks, changed)"""
        base, out = cl.Colors(base64.b64decode(self.edit.base)) if self.edit.base else None, collections.OrderedDict()
        changed = base is None or base.length != self.length or base.loop != self.loop
        for i, t in self.rows:
            old, (low, high) = base.tracks.get((t.material, t.kind, t.number)) if base else None, cl.used_by(t.kind)
            out[t.material, t.kind, t.number] = lines = []
            for c in range(4):
                v = [self.value(i, c, f) for f in range(self.length + 1)]
                if old and (base.length == self.length or old[c][-1][0] <= self.length) and all(
                        abs(min(max(base.value(old[c], f), low), high) - x) < .02 for f, x in enumerate(v)):
                    lines.append(old[c])            # you didn't touch it, so it keeps the exact numbers of the game
                else:
                    lines.append([int(round(x)) for x in v])
                    changed = True
        return out, changed or list(out) != [k for k in base.tracks if not k[0].startswith(EMPTY)]

    def sign(self):
        """Changes when the colors change. Says if they are still like you saved them."""
        v = [[t.material, t.kind, t.number] + [round(self.value(i, c, f), 2) for c in range(4) for f in range(self.length + 1)] for i, t in self.rows]
        return hashlib.md5(json.dumps([self.length, self.loop, v]).encode()).hexdigest()

    def changed(self):
        return self.tracks()[1] and self.edit.saved != self.sign()

    def pack(self):
        """The bytes of the .brk. Without any color it gives None."""
        tracks, _ = self.tracks()
        for key, lines in tracks.items():
            tracks[key] = [x if isinstance(x[0], tuple) else cl.fit(x, key[1]) for x in lines]
        return cl.pack(tracks, self.length, self.loop) if tracks else None


def write_line(line, points, start, scale):
    """Gives a curve the keys of a .brk: [(frame, number, slope before, slope after)]"""
    line.keyframe_points.add(len(points) - len(line.keyframe_points))
    for i, (p, (t, v, before, after)) in enumerate(zip(line.keyframe_points, points)):
        left = (t - points[i - 1][0]) / 3 if i else 1
        right = (points[i + 1][0] - t) / 3 if i + 1 < len(points) else 1
        p.co = start + t * scale, v / 255
        p.handle_left_type = p.handle_right_type = 'FREE'
        p.handle_left = start + (t - left) * scale, (v - before * left) / 255
        p.handle_right = start + (t + right) * scale, (v + after * right) / 255
        p.interpolation = 'BEZIER'
    line.update()


def retime(obj, edit, start, scale):
    """Moves the keys to another moment of the scene. The colors stay the same."""
    if abs(edit.start - start) < 1e-3 and abs(edit.scale - scale) < 1e-4:
        return
    e = Edited(obj, edit)
    for i, _ in e.rows:
        for c in range(4):
            line = e.curve(i, c)
            for k in line.keyframe_points if line else ():
                # the handles first, because Blender moves some of them along with the key
                left, x, right = [start + (p[0] - edit.start) / edit.scale * scale for p in (k.handle_left, k.co, k.handle_right)]
                a, b, d = k.handle_left[1], k.co[1], k.handle_right[1]
                k.co, k.handle_left, k.handle_right = (x, b), (left, a), (right, d)
            if line:
                line.update()
    edit.start, edit.scale = start, scale


def back_to_keys(obj, edit, f):
    """Every color gets what its keys say at this color frame."""
    e = Edited(obj, edit)
    BUSY.append(1)
    try:
        for i, t in e.rows:
            v = [e.value(i, c, min(max(f, 0), e.length)) / 255 for c in range(4)]
            if max(abs(a - b) for a, b in zip(v, list(t.color) + [t.alpha])) > 1e-5:
                t.color, t.alpha = v[:3], v[3]
    finally:
        BUSY.pop()


def values(obj):
    """What the keys and the colors say right now."""
    return ([round(x, 4) for f in curves_of(obj) if f.data_path.startswith('ww_tints[') for k in f.keyframe_points for x in (k.co[0], k.co[1], k.handle_left[1], k.handle_right[1])],
            [round(x, 4) for t in obj.ww_tints for x in list(t.color) + [t.alpha]], [(e.name, e.length, e.loop) for e in obj.ww_colors])


# ------------------------------------------------------------------------------- the colors of a model

def used_colors(model, material):
    """What a material does with its colors: {(kind, number): [red, green and blue, alpha]}, and how they are without a .brk"""
    i = next((i for i, x in enumerate(model.material) if x[0] == material), None)
    if i is None:
        return {}, None
    key = id(model), i
    if key not in MIXERS or MIXERS[key][0] is not model:
        try:
            MIXERS[key] = model, cl.Mixer(model, i)
        except (ValueError, IndexError, struct.error):
            MIXERS[key] = model, None
    mixer = MIXERS[key][1]
    return (mixer.used(), mixer) if mixer else ({}, None)


def choices(model):
    """Every color of the model that changes something you can see: [(material, kind, number)]"""
    if id(model) in CHOICES and CHOICES[id(model)][0] is model:
        return CHOICES[id(model)][1]
    out = []
    CHOICES[id(model)] = model, out
    for name, info in model.material:
        used, mixer = used_colors(model, name) if info and name else ({}, None)
        if not used or any(x[0] == name for x in out):
            continue
        p = model.picture(info)
        small = models.Picture(p.name, p.rgba[::max(1, p.rgba.shape[0] // 8), ::max(1, p.rgba.shape[1] // 8)], p.wrap)
        for kind, number in used:
            old = list((mixer.color if kind == 'color' else mixer.constant)[number])
            looks = []
            for v in (0, 90, 255):
                looks += [mixer.picture(small, {(kind, number): x}) for x in ([v] * 3 + old[3:], old[:3] + [v], [v] * 4)]
            if any((x != looks[0]).any() for x in looks):
                out.append((name, kind, number))
    return out


def title(t):
    return '%s, %s %d' % (t.material, 'color' if t.kind == 'color' else 'fixed color', t.number + 1)


# ------------------------------------------------------------------------------- starting and taking away

def begin(obj, model, name, m, base, start, scale):
    """Turns a color movement into keys that you can change."""
    BUSY.append(1)
    try:
        e = obj.ww_colors.add()
        e.name, e.length, e.start, e.scale = name, m.length, start, scale
        e.loop = str(m.loop) if str(m.loop) in [x[0] for x in LOOPS] else '2'
        e.base = base64.b64encode(base).decode('ascii') if base else ''
        for (material, kind, number), lines in m.tracks.items():
            if material.startswith(EMPTY):
                continue
            add(obj, e, model, material, kind, number, lines)
    finally:
        BUSY.pop()
    return obj.ww_colors[len(obj.ww_colors) - 1]


def add(obj, edit, model, material, kind, number, lines):
    rgb, alpha = used_colors(model, material)[0].get((kind, number), (False, False))
    BUSY.append(1)
    try:
        i, t = len(obj.ww_tints), obj.ww_tints.add()
        t.file, t.material, t.kind, t.number, t.rgb, t.has_alpha = edit.name, material, kind, number, bool(rgb), bool(alpha)
        for what in ('color', 'alpha'):
            t.keyframe_insert(what, frame=edit.start)
        for f in curves_of(obj):
            if f.data_path == 'ww_tints[%d].color' % i:
                write_line(f, lines[f.array_index], edit.start, edit.scale)
            elif f.data_path == 'ww_tints[%d].alpha' % i:
                write_line(f, lines[3], edit.start, edit.scale)
    finally:
        BUSY.pop()


def remove_row(obj, n):
    a = obj.animation_data
    slot = getattr(a, 'action_slot', None) if a else None
    bags = ([s.channelbag(slot) for l in a.action.layers for s in l.strips] if slot else [a.action]) if a and a.action else []
    for path, c in [(f.data_path, f.array_index) for f in curves_of(obj) if PLACE.match(f.data_path) and int(PLACE.match(f.data_path).group(1)) == n]:
        for b in bags:
            f = b.fcurves.find(path, index=c) if b else None
            if f:
                b.fcurves.remove(f)
    for f in curves_of(obj):
        x = PLACE.match(f.data_path)
        if x and int(x.group(1)) > n:
            f.data_path = 'ww_tints[%d].%s' % (int(x.group(1)) - 1, x.group(2))
    BUSY.append(1)
    try:
        obj.ww_tints.remove(n)
    finally:
        BUSY.pop()


def end(obj, edit):
    """Takes the keys away."""
    name = edit.name
    for i in reversed([i for i, t in enumerate(obj.ww_tints) if t.file == name]):
        remove_row(obj, i)
    obj.ww_colors.remove(next(i for i, e in enumerate(obj.ww_colors) if e.name == name))


# ------------------------------------------------------------------------------- when the scene is read again

def keep(scene):
    """Everything you changed, before the actors are made again."""
    out = []
    for obj in actors(scene):
        lines = {(f.data_path, f.array_index): [(tuple(k.co), tuple(k.handle_left), tuple(k.handle_right), k.handle_left_type, k.handle_right_type, k.interpolation)
                                                for k in f.keyframe_points] for f in curves_of(obj) if PLACE.match(f.data_path)}
        for e in obj.ww_colors:
            rows = [((t.material, t.kind, t.number, t.rgb, t.has_alpha), {(p, c): v for (p, c), v in lines.items() if p.startswith('ww_tints[%d].' % i)})
                    for i, t in enumerate(obj.ww_tints) if t.file == e.name]
            out.append((obj['ww_name'], (e.name, e.length, e.loop, e.base, e.saved, e.start, e.scale), rows))
    return out


def give_back(scene, kept, wanted):
    """Gives them to the new actors. wanted: {actor: names of its color movements}. An actor that is gone gives them to one that uses the same."""
    there = {o['ww_name']: o for o in scene.objects if o.get('ww_kind') == 'actor'}
    BUSY.append(1)
    try:
        for who, settings, rows in kept:
            users = [n for n in [who] + sorted(wanted) if n in there and settings[0].lower() in wanted.get(n, ())] or [n for n in [who] if n in there]
            if not users:
                continue
            obj = there[users[0]]
            e = obj.ww_colors.add()
            e.name, e.length, e.loop, e.base, e.saved, e.start, e.scale = settings
            for row, lines in rows:
                i, t = len(obj.ww_tints), obj.ww_tints.add()
                t.file = e.name
                t.material, t.kind, t.number, t.rgb, t.has_alpha = row
                for what in {PLACE.match(p).group(2) for p, _ in lines}:
                    t.keyframe_insert(what, frame=e.start)
                old = {(PLACE.match(p).group(2), c): v for (p, c), v in lines.items()}
                for f in curves_of(obj):
                    x = PLACE.match(f.data_path)
                    v = old.get((x.group(2), f.array_index)) if x and int(x.group(1)) == i else None
                    if v:
                        f.keyframe_points.add(len(v) - len(f.keyframe_points))
                        for k, (co, left, right, a, b, how) in zip(f.keyframe_points, v):
                            k.co, k.handle_left_type, k.handle_right_type, k.interpolation = co, a, b, how
                            k.handle_left, k.handle_right = left, right
                        f.update()
    finally:
        BUSY.pop()


# ------------------------------------------------------------------------------- what an actor keeps in Blender

def call(name, *a):
    if not BUSY and name in CALLS:
        CALLS[name](*a)


def props(notes):
    """Blender 2.8 and newer want their properties written in another way than 2.79."""
    return {'__annotations__': notes} if NEW else notes


P = bpy.props
Tint = type('WW_Tint', (bpy.types.PropertyGroup,), dict(props(collections.OrderedDict([
    ('file', P.StringProperty()), ('material', P.StringProperty()), ('kind', P.StringProperty()), ('number', P.IntProperty()),
    ('rgb', P.BoolProperty(default=True)), ('has_alpha', P.BoolProperty(default=True)),
    ('color', P.FloatVectorProperty(name='Color', size=3, subtype='COLOR_GAMMA', min=-4.02, max=4.01, soft_min=0, soft_max=1,
                                    update=lambda self, context: call('picked', self, 'color', context),
                                    description='Pick a color, then make a key with the button next to it')),
    ('alpha', P.FloatProperty(name='Alpha', min=-4.02, max=4.01, soft_min=0, soft_max=1, update=lambda self, context: call('picked', self, 'alpha', context),
                              description='For most things 0 is invisible and 1 is all there, but for a few it is the other way around. You see it right away'))])),
    __module__=__name__))
Edit = type('WW_Colors', (bpy.types.PropertyGroup,), dict(props(collections.OrderedDict([
    ('name', P.StringProperty()), ('base', P.StringProperty()), ('saved', P.StringProperty()), ('start', P.FloatProperty()), ('scale', P.FloatProperty(default=1)),
    ('length', P.IntProperty(name='Last color frame', min=0, max=30000, update=lambda self, context: call('longer', context),
                             description='Where the colors end. The game plays 30 frames in a second')),
    ('loop', P.EnumProperty(name='Then', items=LOOPS, default='0', update=lambda self, context: call('longer', context),
                            description='What happens after the last color frame, when the colors run by themselves'))])),
    __module__=__name__))
