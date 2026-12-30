# WW-STB-Cutscene-Editor, copyright (C) 2026 Divinakra
# Free software under the GNU General Public License, version 3. See the file LICENSE.
bl_info = {
    'name': 'WW-STB-Cutscene-Editor',
    'author': 'Divinakra',
    'version': (1, 8, 0),
    'blender': (2, 79, 0),
    'location': '3D View > side panel > WW Cutscene (in Blender 2.79: left side, press T)',
    'description': 'Opens the cutscenes of The Wind Waker, so you can move the camera, the actors, their bones and their colors, and saves them for the game',
    'category': 'Import-Export',
}

import base64
import hashlib
import json
import math
import os
import re
import shutil
import struct
import tempfile
import time
import zlib

import bpy
import numpy as np
from bpy.app.handlers import persistent
from mathutils import Matrix, Vector
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, FloatProperty, IntProperty, StringProperty

from . import bones as bn
from . import colors as cl
from . import cutscene_editor as ce
from . import extras as ex
from . import folders
from . import models
from . import paint as pt
from . import scene as sc
from . import tints as tn
from .bones import angles

NEW = bpy.app.version >= (2, 80, 0)
Oops = ce.Oops
FOLDERS = folders.Folders(' cutscene', 'wind_waker_cutscene.json', 'original', Oops)
get = struct.unpack_from

# the game has y up, Blender has z up
SWAP = np.array([[1., 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]])     # Blender to game
BACK = SWAP.T

# where the bodies of the characters with their own name are: (.arc, body, things on the head)
BODIES = {
    'Link': ('Link', 'cl.bdl', []), 'p_zelda': ('Pz', 'pz.bdl', []), 'Gnd': ('Gnd', 'gnd.bdl', []),
    'Zl1': ('Zl', 'zl.bdl', []), 'Ls1': ('Ls', 'ls.bdl', []), 'Ba1': ('Ba', 'ba.bdl', []), 'Km1': ('Km', 'km.bdl', []),
    'P1a': ('P1', 'p1.bdl', ['p1a_head.bdl']), 'P1b': ('P1', 'p1.bdl', ['p1b_head.bdl']), 'P1c': ('P1', 'p1.bdl', ['p1c_head.bdl']),
    'P2a': ('P2', 'p2.bdl', ['p2head01.bdl']), 'P2b': ('P2', 'p2.bdl', ['p2head02.bdl']), 'P2c': ('P2', 'p2.bdl', ['p2head03.bdl']),
    'Ym1': ('Ym', 'ym.bdl', ['ymhead01.bdl']), 'Ym2': ('Ym', 'ym.bdl', ['ymhead02.bdl']), 'Dk': ('Dk', 'dk.bdl', []),
    'Jb1': ('Jb', 'jb.bdl', []), 'Hi1': ('Hi', 'hi.bdl', []), 'Tc': ('Tc', 'tc.bdl', []), 'Md1': ('Md', 'md.bdl', []),
    'Cb1': ('Cb', 'cb.bdl', ['cb_face.bdl']), 'De1': ('De', 'de.bdl', []), 'Vteng': ('Vteng', 'vteng.bdl', []),
    'Vdora': ('Vdora', 'vdora.bdl', []), 'Ship': ('Ship', 'fn_body.bdl', ['fn_head_h.bdl']), 'Pirates': ('Kaizokusen', 'oba_kaizoku_a.bdl', []),
    'Bms2': ('Bms', 'by2.bdl', ['by_head.bdl']), 'DmKmm': ('Demo_Kmm', 'ka.bmd', []), 'Branch': ('Kwood_00', 'ws.bmd', []),
    'Ktaruo': ('DBarrel', 'ktaru_02.bdl', []), 'Touseki': ('Touseki', 'atosk_a.bdl', []), 'X_tower': ('X_tower', 'x_tower.bdl', []),
    'dmgroom': ('Dmgroom', 'dmgroom.bdl', []), 'Gdemo20': ('Gdemo20', 'gdemo20_1.bdl', []), 'Ghrwp': ('Ghrwp', 'ghrwpa00.bdl', []),
    'Psail': ('Kaizokusen', 'amast.bdl', []), 'SMBdor': ('Mbdoor', 's_mbdfu.bdl', []), 'Tide3': ('Gmtw', 'gmtw00.bdl', []), 'Throck': ('Aisi', 'aisi.bdl', []),
    'MegamiD': ('Doguu', 'vgsba.bdl', ['vgshd.bdl']), 'MegamiF': ('Doguu', 'vgsba.bdl', ['vgshf.bdl']), 'MegamiN': ('Doguu', 'vgsba.bdl', ['vgshn.bdl']),
}
BODIES.update(('zouK' + n, ('VzouK', 'vzouk.bdl', [])) for n in ['', '1', '2', '3', '4'])
# the bone the head hangs on, if that isn't called head
HEAD_BONES = {'Cb1': 'backbone', 'Ship': 'j_fn_gattai'}
# more models an actor is made of, written like the ones in extras.py. These have animations of their own in the game, but
# here they only hang on the body
MIDDLE = '', ex.HERE
PARTS = {
    'Md1': [('arms', 'mdarm.bdl', {'armlloc': 'arml', 'armrloc': 'armr'}, True), ('wings', 'mdwing.bdl', {'winglloc': 'arml', 'wingrloc': 'armr'}, False)],
    'Cb1': [('leaves', 'pp.bdl', ('', ex.path(('move', 0, 24.8, 1.5))), False)],
    'p_zelda': [('bow', 'bow.bdl', ('hand_l1', ex.HERE), False)],
    'SMBdor': [('left door', 's_mbd_l.bdl', MIDDLE, True), ('right door', 's_mbd_r.bdl', MIDDLE, True), ('bar', 's_mbdto.bdl', MIDDLE, True)],
    'Ghrwp': [('light', 'ghrwpb00.bdl', MIDDLE, True)],
    'MegamiD': [('base', 'vgsma.bdl', MIDDLE, True), ('pearl', 'vgspd.bdl', MIDDLE, True)],
    'MegamiF': [('base', 'vgsma.bdl', MIDDLE, True), ('pearl', 'vgspf.bdl', MIDDLE, True)],
    'MegamiN': [('base', 'vgsma.bdl', MIDDLE, True), ('pearl', 'vgspn.bdl', MIDDLE, True)],
}
for n in 'abc':
    PARTS['P2' + n] = [('book', 'p2book.bdl', ('backbone', ex.HERE), False)]


# ------------------------------------------------------------------------------- small helpers for all Blenders

def props(cls):
    """Blender 2.8 and newer want their properties written in another way than 2.79."""
    if NEW:
        notes = dict(cls.__dict__.get('__annotations__', {}))
        for k, v in list(cls.__dict__.items()):
            if type(v).__name__ == '_PropertyDeferred' or isinstance(v, tuple) and len(v) == 2 and callable(v[0]) and isinstance(v[1], dict):
                notes[k] = v
                delattr(cls, k)
        cls.__annotations__ = notes
    return cls


def link(context, obj):
    (context.scene.collection if NEW else context.scene).objects.link(obj)


def curves_of(data):
    a = data.animation_data
    if not a or not a.action:
        return []
    slot = getattr(a, 'action_slot', None)
    if slot is None:
        return a.action.fcurves
    # since Blender 4.4 one action can move several things, each has its own slot
    bags = [s.channelbag(slot) for l in a.action.layers for s in l.strips]
    return [f for b in bags if b for f in b.fcurves]


def matrix(obj):
    return np.array(obj.matrix_world, float)


def to_blender(p):
    return np.stack([p[..., 0], -p[..., 2], p[..., 1]], -1)


def keys(data, path, a, limit, first=0, owner=None):
    """Writes the numbers of every step as a few keys with handles, so they are easy to change."""
    a = np.asarray(a, float).reshape(len(a), -1)
    many = a.shape[1] > 1
    full = data.path_from_id(path) if owner else path
    a = a.astype(float)
    if np.abs(a - a[0]).max() < limit / 5:
        setattr(data, path, a[0] if many else a[0, 0])
        data.keyframe_insert(path, frame=first)
        return
    cuts = [0] + sc.find_cuts(a, limit) + [len(a)]
    points = []
    for s, e in zip(cuts, cuts[1:]):
        k = sc.fit(a[s:e], limit)
        for i, (t, v, before, after) in enumerate(k):
            left = (t - k[i - 1][0]) / 3 if i else 1
            right = (k[i + 1][0] - t) / 3 if i + 1 < len(k) else 1
            points.append((s + t + first, v, before, after, left, right, i + 1 == len(k) and e < len(a)))
    setattr(data, path, a[0] if many else a[0, 0])
    data.keyframe_insert(path, frame=points[0][0])
    for f in curves_of(owner or data):
        if f.data_path != full:
            continue
        c = f.array_index if many else 0
        f.keyframe_points.add(len(points) - 1)
        for p, (t, v, before, after, left, right, cut) in zip(f.keyframe_points, points):
            p.co = t, v[c]
            p.handle_left_type = p.handle_right_type = 'FREE'
            p.handle_left = t - left, v[c] - before[c] * left
            p.handle_right = t + right, v[c] + after[c] * right
            p.interpolation = 'CONSTANT' if cut else 'BEZIER'
        f.update()


# ------------------------------------------------------------------------------- the scene that is open

class Part:
    """One of the models an actor is made of. The first one is the body, the others hang on its joints."""

    def __init__(self, model, on=None, at=None, faces=None):
        self.model, self.on, self.at = model, on, at
        self.faces = faces or model.mesh()

    def points(self, joints):
        if self.on is None:
            return self.model.pose(at=joints)
        return self.model.pose(at=[(joints[a] if a >= 0 else ex.HERE) @ m for a, m in zip(self.on, self.at)])


def kind_of(what):
    """Someone has only one hat. "hat 2" is another one."""
    return re.sub(r' \d+$', '', what)


def numbered(name):
    return bool(re.match('0x[0-9a-f]+$', name or '', re.I))


# the characters whose names in the files are hard to guess
NAMES = {'p_zelda': 'Zelda', 'Gnd': 'Ganondorf', 'Zl1': 'Tetra', 'Ls1': 'Aryll', 'Ba1': 'Grandma', 'Hi1': 'King of Hyrule', 'Tc': 'Tingle', 'Md1': 'Medli',
         'Cb1': 'Makar', 'De1': 'Deku Tree', 'Jb1': 'Jabun', 'Ship': 'King of Red Lions'}


def object_folder(path):
    """The folder with the .arc files of a game, or None. You can pick the game itself, or a folder in it."""
    for p in (path, os.path.join(path, 'Object'), os.path.join(path, 'res', 'Object'), os.path.join(path, 'files', 'res', 'Object')) if path else ():
        if os.path.isdir(p) and any(n.lower().endswith('.arc') and not n.startswith('.') for n in os.listdir(p)):
            return p


def places_for(home, game):
    """Where the files of the game are looked for. Your own always come first, and only what is missing comes from the complete game."""
    more = object_folder(bpy.path.abspath(game) if game else '')
    return [p for p in (home, more if more and not folders.same(more, home) else None) if p and os.path.isdir(p)]


class Open:
    """The files of the scene: its text, its .arc and the models it needs."""

    def __init__(self, path, game=''):
        self.path, self.folder = path, os.path.dirname(path)
        old = os.path.join(self.folder, 'original')
        arcs = [n for n in os.listdir(old) if n.lower().endswith('.arc') and not n.startswith('.')] if os.path.isdir(old) else []
        if len(arcs) != 1:
            raise Oops('this text is not in a folder that was made from an .arc file. Please open the .arc file')
        self.arc = ce.Arc(ce.read(os.path.join(old, arcs[0])))
        self.name = arcs[0]
        # the folder in the game this scene comes from
        self.home = os.path.dirname(FOLDERS.source(self.folder)[0] or self.folder)
        add = os.path.join(self.folder, 'files to add')
        for n in sorted(os.listdir(add)) if os.path.isdir(add) else []:
            if not n.startswith('.') and os.path.isfile(os.path.join(add, n)):
                self.arc.put(n, ce.read(os.path.join(add, n)))
        self.files = ce.Files(self.arc)
        self.places, self.gone = places_for(self.home, game), None
        self.others, self.meshes, self.moves, self.ready = {}, {}, {}, {}
        self.paints = {}
        self.wears, self.wears_text = {}, '{}'      # {actor: {thing: if you see it}}, only what was changed
        self.more, self.new_link = None, {}
        self.read()

    def read(self):
        self.text = ce.read(self.path).decode('utf-8')
        self.scene = sc.Scene(self.text, self.files)
        m = re.match(r'# Cutscene: (.*)', self.text)
        self.title = m.group(1).strip() if m else os.path.basename(self.path)
        if self.more is None:
            self.more = next((m for m in (ce.More(self.places),) if m.links), None)
        if self.more:
            objects = [(p.code, p.flag, p.raw_name, p.steps()) for p in self.scene.parts]
            self.more.choose_link(objects, self.files)
            self.new_link = {i: p for i, _, p in ce.link_files(self.folder)}
            self.more.mine.update({i: n for i, n, _ in ce.link_files(self.folder)})
        self.plays = {p.name: self.scene.play(p) for p in self.scene.actors()}
        self.colors = {p.name: self.scene.colors(p) for p in self.scene.actors()}
        self.round = str(time.time())       # what the actors show from before is old now

    def other(self, name):
        """Another .arc file of the game, if it can be found."""
        if name not in self.others:
            self.others[name] = None
            for p in self.places:
                f = os.path.join(p, name + '.arc')
                if self.others[name] is None and os.path.isfile(f):
                    self.others[name] = ce.Arc(ce.read(f))
        return self.others[name]

    def missing(self):
        """The characters that can't be shown, because their models are in files that were not found: [(who, file)]"""
        if self.gone is None:
            self.gone = []
            for p in self.scene.actors():
                if p.name in BODIES and not self.other(BODIES[p.name][0]):
                    self.gone.append((NAMES.get(p.name, p.name), BODIES[p.name][0] + '.arc'))
            if any(p.name == 'Link' and any(isinstance(x[2], int) for x in self.plays.get('Link', [])) for p in self.scene.actors()) and not (self.more and self.more.link_name):
                self.gone += [('Movements of Link', n) for n in ('LkD00.arc', 'LkD01.arc') if not any(os.path.isfile(os.path.join(p, n)) for p in self.places)]
        return self.gone

    @staticmethod
    def file(arc, name):
        for f in arc.real() if arc and name else []:
            if f['name'].lower() == name.lower():
                return ce.unpack_yaz0(f['data'])

    def models_for(self, actor, name):
        """The models an actor is made of. A model that can't be read is shown as a simple figure."""
        try:
            return self.find_models(actor, name)
        except (ValueError, IndexError, KeyError, struct.error):
            return []

    def ready_model(self, arc, name):
        """A model of another .arc file. Each one is only read once."""
        key = arc, name.lower()
        if key not in self.ready:
            b = self.file(self.other(arc), name)
            self.ready[key] = models.Model(b) if b else None
            if b:
                self.ready[key].mesh()
        return self.ready[key]

    def by_number(self, actor, number):
        """A few actors use the files of their own .arc, by their numbers: (name, file)"""
        arc = self.other(BODIES[actor][0]) if actor in BODIES else None
        f = next((f for f in arc.real() if f['id'] == int(number, 16)), None) if arc else None
        return (f['name'], ce.unpack_yaz0(f['data'])) if f else ('', None)

    def body_of(self, actor, name):
        """The file with the body. The number of a model says how an actor looks, and only for a few it is another file."""
        return next((n for n in [self.by_number(actor, name)[0]] if n.lower().endswith(('.bdl', '.bmd'))), BODIES[actor][1]) \
            if actor == 'Branch' and numbered(name) else BODIES[actor][1]

    def things_of(self, actor, name):
        """What an actor can wear or hold: [(what, the models, where, if you see it now)]"""
        if actor not in BODIES or name and not numbered(name):
            return []
        arc, body, _ = BODIES[actor]
        there = {f['name'].lower() for f in self.other(arc).real()} if self.other(arc) else ()
        out, now = [], self.wears.get(actor, {})
        for what, files, place, seen in PARTS.get(actor, []) + ex.EXTRAS.get(os.path.splitext(body)[0].lower(), []):
            if all(f.partition(':')[0] in there for f in files.split()):
                out.append((what, files.split(), place, now.get(what, seen)))
        return out

    def find_models(self, actor, name):
        """All parts of an actor, the body first"""
        if name and not (actor in BODIES and numbered(name)):
            b = self.file(self.arc, name)
            return [Part(models.Model(b))] if b else []
        if actor not in BODIES:
            return []
        arc, _, heads = BODIES[actor]
        title = self.body_of(actor, name)
        model = self.ready_model(arc, title)
        if not model:
            return []
        out, names, joints = [Part(model)], model.joint_names, bn.Skeleton(model).joint
        on = next((i for i, n in enumerate(names) if HEAD_BONES.get(actor, 'head') in (n or '').lower()), None)
        for h in heads if on is not None else []:
            h = self.ready_model(arc, h)
            if h:
                out.append(Part(*ex.lay((on, ex.HERE), h, names, joints)[0]))
        things = [x for x in self.things_of(actor, name) if x[3]]
        apart = ex.APART.get(os.path.splitext(title)[0].lower(), [])
        mine = [x for x in things if x[1] == [title] and isinstance(x[2], dict)]
        if apart and len(mine) == len(apart):
            things = [x for x in things if x not in mine]       # all of it is there, so the body stays in one piece
        elif apart:
            out[0].faces = ex.only(model, model.mesh(), apart, False)
        for _, files, place, _ in things:
            table = place[0] if isinstance(place, list) else place
            more = []
            try:
                for f, joint, where in ex.pieces(files, place):
                    m = self.ready_model(arc, f)
                    faces = ex.only(m, m.mesh(), [joint]) if joint else ex.only(m, m.mesh(), table) if isinstance(table, dict) else None
                    more += [Part(*piece, faces=faces) for piece in ex.lay(where, m, names, joints)]
            except (ValueError, IndexError, KeyError, struct.error):
                continue        # a changed model without this joint still comes, only without this thing
            out += more
        return out

    def movement(self, m, actor=None):
        if m is None:
            return None
        own = actor in BODIES and not isinstance(m, int) and numbered(m)
        key = (actor, m) if own else m
        if key not in self.moves:
            b = None
            if isinstance(m, int):
                n = self.more.link(m) if self.more else ''
                if m in self.new_link:
                    b = ce.unpack_yaz0(ce.read(self.new_link[m]))
                for a in ('LkD00', 'LkD01'):
                    b = b or (self.file(self.other(a), n) if n.endswith('.bck') else None)
            elif own:
                n, b = self.by_number(actor, m)
                b = b if n.lower().endswith('.bck') else None
            else:
                b = self.file(self.arc, m)
            try:
                self.moves[key] = models.Movement(b) if b else None
            except (ValueError, struct.error, IndexError):
                self.moves[key] = None
        return self.moves[key]

    def color_movement(self, name):
        """A .brk of this scene"""
        if name not in self.paints:
            b = self.file(self.arc, name)
            try:
                self.paints[name] = cl.Colors(b) if b else None
            except (ValueError, IndexError, struct.error):
                self.paints[name] = None
        return self.paints[name]

    def color_now(self, actor, state, step, edited={}):
        """(the color movement an actor shows at this step, its frame). edited: the ones you are changing"""
        now = next((c for c in reversed(self.colors.get(actor, [])) if c[0] <= step), None)
        m = edited.get(now[1].lower()) or self.color_movement(now[1]) if now else None
        if not m:
            return None, 0
        # most of them follow the movement of the actor, a few run by themselves
        return m, round(self.alone_at(actor, self.colors[actor].index(now), step, edited)[0] if now[2] else self.scene.raw_frame(state, step), 2)

    def alone_at(self, actor, i, step, edited={}):
        """Colors that run by themselves: (their frame at this step, the step of frame 0). The game starts them at 0, but after others
        that ran by themselves it goes on at their frame, and then it always goes round."""
        first, name, _ = self.colors[actor][i]
        m = edited.get(name.lower()) or self.color_movement(name)
        size, loop, begin = max(m.length, 1) if m else 1, m.loop if m else 2, 0
        old = self.colors[actor][i - 1] if i else None
        if old and old[2] and not any(old[0] < t <= first for t in self.new_models(actor)):
            begin, loop = int(self.alone_at(actor, i - 1, first, edited)[0]), 2
        f = begin + max(step - first, 0)
        turn = f // size
        if loop == 2:
            return f % size, first - begin + turn * size
        if loop in (3, 4) and (loop == 4 or f < 2 * size):
            return size - f % size if turn % 2 else f % size, first - begin + turn // 2 * 2 * size
        return min(f, size) if loop == 0 else f if f < size else 0, first - begin

    def new_models(self, actor):
        """The steps where an actor gets its model. The game makes room for its colors only there."""
        p = self.plays.get(actor, [])
        return [s[0] for i, s in enumerate(p) if s[1] and (not i or p[i - 1][1] != s[1])]


NOW = {}
BUSY = [False]


def opened(scene):
    """The open scene. It is read again when a .blend file was loaded."""
    path = FOLDERS.now_at(bpy.path.abspath(scene.ww_text))
    if not path:
        return None
    if path not in NOW:
        if not os.path.isfile(path):
            return None
        NOW[path] = Open(path, scene.ww_game)
    o, text = NOW[path], scene.get('ww_wears', '{}')
    if o.wears_text != text:
        o.wears, o.wears_text = json.loads(text).get(scene.ww_text, {}), text
    return o


def follow():
    """The first time a scene is saved, its folder moves to the place you picked. This tells it to everything that knows the old one."""
    for s in bpy.data.scenes:
        old = s.ww_text
        new = FOLDERS.now_at(bpy.path.abspath(old)) if old else old
        if new == bpy.path.abspath(old):
            continue
        for b in s.objects:
            if b.get('ww_scene') == old:
                b['ww_scene'] = new
        wears = json.loads(s.get('ww_wears', '{}'))
        if old in wears:
            wears[new] = wears.pop(old)
            s['ww_wears'] = json.dumps(wears, sort_keys=True)
        NOW.pop(bpy.path.abspath(old), None)
        s.ww_text = new


def settle(context):
    """Moves the open scene to the folder you picked, if it was never saved before."""
    o = opened(context.scene)
    if o and FOLDERS.waits(o.folder):
        FOLDERS.settle(o.folder)
        follow()


def tagged(scene, kind):
    return [o for o in scene.objects if o.get('ww_kind') == kind]


def show(scene, step, live=False):
    """Lets every actor do its movement at this step. live: with the colors you just picked, also without a key"""
    o = opened(scene)
    if not o:
        return
    posed = show_bones(scene, step)
    edited = {e.name.lower(): tn.Edited(a, e, live) for a in tn.actors(scene) for e in a.ww_colors}
    skins = {x['ww_name']: x for x in tagged(scene, 'skin') if x.type == 'MESH'} if edited or any(o.colors.values()) else {}
    for obj in tagged(scene, 'actor'):
        states = o.plays.get(obj['ww_name'])
        if not states or obj.type != 'MESH' or obj.mode == 'EDIT':
            continue
        state = next((s for s in reversed(states) if s[0] <= step), states[0])
        # an actor made for this scene isn't there before its first model. After its end it stays the way it is, like in the game
        born = next((s[0] for s in states if s[1]), 0)
        there = obj['ww_name'][:5] != 'd_act' or born <= step
        there = there and obj['ww_name'] not in posed
        name = state[1] or next((s[1] for s in states if s[1]), None)
        parts = body(o, obj, name)
        if not parts:
            continue
        move = o.movement(state[2], obj['ww_name'])
        f = round(o.scene.frame(state, step, move.length), 3) if move else 0
        color, cf = o.color_now(obj['ww_name'], state, step, edited)
        now = repr((o.round, name, state[2], f, there))
        look_now = repr((o.round, name, sorted((k, sorted(v.items())) for k, v in color.at(cf).items()) if isinstance(color, tn.Edited) else
                         (id(color), min(max(cf, 0), color.length)) if color else None))
        if pt.LAST.get('mesh ' + obj.data.name) != look_now:
            pt.LAST['mesh ' + obj.data.name] = look_now
            pt.paint(obj.data, parts[0].model, 0, color, cf)
            if obj['ww_name'] in skins:
                pt.same_look(skins[obj['ww_name']].data)
        if obj.data.get('ww_shown') == now:
            continue
        obj.data['ww_shown'] = now
        joints = parts[0].model.joints_at(move, f)
        p = to_blender(np.concatenate([x.points(joints) for x in parts]))
        if len(p) == len(obj.data.vertices):
            if not there:
                p = p * 0
            obj.data.vertices.foreach_set('co', p.astype(np.float32).ravel())
            obj.data.update()


def bones_of(scene, name=None):
    """The skeletons that were made in this scene: {actor: skeleton}"""
    all_of = {b['ww_name']: b for b in tagged(scene, 'bones') if b.type == 'ARMATURE' and b.get('ww_scene') == scene.ww_text}
    return all_of.get(name) if name else all_of


def last_frame(arm):
    """The movement of a skeleton ends with its last key."""
    x = [f.keyframe_points[-1].co[0] for f in curves_of(arm) if len(f.keyframe_points)]
    return max(int(round(max(x))) if x else 0, int(arm['ww_first']))


def show_bones(scene, step):
    """While a skeleton moves an actor, its own skin is there instead of the actor."""
    posed, arms = set(), bones_of(scene)
    for skin in tagged(scene, 'skin'):
        arm = skin.parent
        there = arm is not None and arms.get(skin['ww_name']) == arm and (arm.mode == 'POSE' or int(arm['ww_first']) <= step <= last_frame(arm))
        if there:
            posed.add(skin['ww_name'])
        for k in ('hide_viewport' if NEW else 'hide', 'hide_render'):
            if getattr(skin, k) == there:
                setattr(skin, k, not there)
    return posed


def wanted(obj, name, seen):
    return ' '.join([obj['ww_name'], name or 'body'] + ['+ ' + x for x in seen])


def body(o, obj, name):
    """Makes sure the actor wears the right model. An actor can change it in the middle of a scene."""
    seen = [x[0] for x in o.things_of(obj['ww_name'], name) if x[3]]
    key = obj.name, name, tuple(seen)
    if key not in o.meshes:
        parts = o.models_for(obj['ww_name'], name)
        want = wanted(obj, name, seen)
        old = next((m for m in bpy.data.meshes if m.get('ww_mesh') == want and m.get('ww_of') == obj.name), None)
        if parts:
            if old is None or len(old.vertices) != sum(len(x.model.which) for x in parts):
                old = make_mesh(want, parts)
                old['ww_mesh'], old['ww_of'] = want, obj.name
        # only its name: after an undo Blender has other meshes, and the old ones would crash it
        o.meshes[key] = parts, old.name if old else ''
    parts, mesh = o.meshes[key]
    if parts:
        mesh = bpy.data.meshes.get(mesh)
        if mesh is None or mesh.get('ww_of') != obj.name or mesh.get('ww_mesh') != wanted(obj, name, seen):
            del o.meshes[key]
            return body(o, obj, name)
        if obj.data != mesh:
            obj.data = mesh
            # the box that makes the picture dark is around the camera, and you should see through it
            kind = 'WIRE' if 'fade' in (name or '').lower() else 'TEXTURED'
            if NEW:
                obj.display_type = kind
            else:
                obj.draw_type = kind
    return parts


# ------------------------------------------------------------------------------- making things in Blender

def make_picture(p, double, edge, solid):
    data = p.png(double, solid)
    mark = '%08x%d' % (zlib.crc32(data) & 0xffffffff, edge)
    old = next((i for i in bpy.data.images if i.get('ww_mark') == mark), None)
    if old:
        return old
    fd, path = tempfile.mkstemp('.png')
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
        im = bpy.data.images.load(path)
        im.pack()
        im.name = 'ww ' + p.name
        im['ww_mark'] = mark
        if not NEW:
            im.use_clamp_x = im.use_clamp_y = edge
    finally:
        os.remove(path)
    return im


def make_material(name, im, edge):
    m = bpy.data.materials.new('ww ' + name)
    if NEW:
        m.use_nodes = True
        t = m.node_tree
        s = next((n for n in t.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if im and s:
            n = t.nodes.new('ShaderNodeTexImage')
            n.image, n.location, n.extension = im, (-300, 300), 'EXTEND' if edge else 'REPEAT'
            t.links.new(n.outputs['Color'], s.inputs['Base Color'])
            t.links.new(n.outputs['Alpha'], s.inputs['Alpha'])
            t.nodes.active = n
            if hasattr(m, 'blend_method'):
                m.blend_method = 'CLIP'
        if s and 'Roughness' in s.inputs:
            s.inputs['Roughness'].default_value = 1
    else:
        m.specular_intensity = 0
        m.use_transparent_shadows = True
        if im:
            x = bpy.data.textures.new('ww ' + name, 'IMAGE')
            x.image, x.extension = im, 'EXTEND' if edge else 'REPEAT'
            slot = m.texture_slots.add()
            slot.texture, slot.texture_coords = x, 'UV'
            slot.use_map_alpha = True
            m.use_transparency, m.alpha = True, 0
    return m


def make_mesh(name, parts):
    joints = parts[0].model.joints_at()
    points = to_blender(np.concatenate([x.points(joints) for x in parts]))
    mesh = bpy.data.meshes.new('ww ' + name)
    tris, uvs, mats, images, looks, at, first = [], [], [], [], [], 0, 0
    for part in parts:
        model, (f, uv, ma) = part.model, part.faces
        uv = np.array(uv, float)
        tris += [[x + at for x in t] for t in f]
        uvs.append(uv)
        mats += [x + first for x in ma]
        for i, (n, info) in enumerate(model.material):
            im, edge, mine, look_of = None, False, np.repeat(np.array(ma, int) == i, 3), None
            try:
                p = model.picture(info) if info else None
                if p:
                    # behind the edge of a picture the game repeats it, mirrors it, or goes on with the color of the edge
                    past = [bool(mine.any() and np.abs(uv[mine, x] - .5).max() > .51) for x in (0, 1)]
                    double = [past[x] and p.wrap[x] == 2 for x in (0, 1)]
                    edge = all(p.wrap[x] == 0 or not past[x] for x in (0, 1))
                    im = make_picture(p, double, edge, i in model.solid)
                    uv[mine] *= [.5 if x else 1 for x in double]
                    look_of = double + [edge]
            except (ValueError, IndexError):
                im = None
            images.append(im)
            looks.append(look_of)
            mesh.materials.append(make_material(n, im, edge))
        at += len(model.which)
        first += len(model.material)
    mesh.from_pydata([tuple(p) for p in points.tolist()], [], tris)
    if tris:
        uv = np.concatenate(uvs)
        uv[:, 1] = 1 - uv[:, 1]
        if NEW:
            mesh.uv_layers.new(name='UVMap')
        else:
            mesh.uv_textures.new('UVMap')
        mesh.uv_layers[0].data.foreach_set('uv', uv.astype(np.float32).ravel())
        mesh.polygons.foreach_set('material_index', mats)
        mesh.polygons.foreach_set('use_smooth', [True] * len(tris))
        if not NEW:
            for face, m in zip(mesh.uv_textures[0].data, mats):
                face.image = images[m]
    pt.remember(mesh, looks)
    mesh.update()
    return mesh


def make_figure(name):
    """Stands in for a character whose model isn't there. The nose shows where it looks."""
    ring = [(math.cos(i * math.pi / 4), math.sin(i * math.pi / 4)) for i in range(8)]
    v = [(22 * x, 22 * y, 0) for x, y in ring] + [(12 * x, 12 * y, 75) for x, y in ring] + [(14 * x, 14 * y, 100) for x, y in ring]
    f = [(i, (i + 1) % 8, (i + 1) % 8 + 8, i + 8) for i in range(8)] + [(i + 8, (i + 1) % 8 + 8, (i + 1) % 8 + 16, i + 16) for i in range(8)]
    f += [tuple(range(7, -1, -1)), tuple(range(16, 24))]
    v += [(-5, -11, 84), (5, -11, 84), (0, -11, 94), (0, -32, 86)]
    f += [(24, 25, 27), (25, 26, 27), (26, 24, 27)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(v, [], f)
    mesh.update()
    return mesh


def make_empty(context, name, kind, size):
    e = bpy.data.objects.new(name, None)
    if NEW:
        e.empty_display_type, e.empty_display_size = kind, size
    else:
        e.empty_draw_type, e.empty_draw_size = kind, size
    link(context, e)
    return e


def make_actor(context, o, part, start, n):
    states = o.plays.get(part.name, [])
    name = next((s[1] for s in states if s[1]), None)
    if name or part.name[:5] != 'd_act':
        obj = bpy.data.objects.new(part.name, make_figure(part.name))
        link(context, obj)
    else:
        obj = make_empty(context, part.name, 'PLAIN_AXES', 30)
    obj['ww_kind'], obj['ww_name'] = 'actor', part.name
    obj.parent = start
    if obj.type == 'MESH':
        body(o, obj, name)
    place, turn, size = [o.scene.track(part, g, n)[0] for g in ('position', 'turn', 'size')]
    turn = np.radians(turn)
    obj.rotation_mode = 'XZY'
    keys(obj, 'location', to_blender(place), .05)
    keys(obj, 'rotation_euler', to_blender(turn), .0005)
    keys(obj, 'scale', np.abs(size[:, [0, 2, 1]]), .001)
    return obj


def look(place, at, roll):
    """The matrices of the camera in the game."""
    z = place - at
    z /= np.maximum(np.linalg.norm(z, axis=1), 1e-9)[:, None]
    x = np.stack([z[:, 2], 0 * z[:, 0], -z[:, 0]], 1)
    n = np.linalg.norm(x, axis=1)
    x = np.where((n < 1e-6)[:, None], (1., 0, 0), x / np.maximum(n, 1e-9)[:, None])
    y = np.cross(z, x)
    c, s = np.cos(np.radians(roll))[:, None], np.sin(np.radians(roll))[:, None]
    return np.stack([x * c + y * s, y * c - x * s, z], 2)


def camera_tracks(scene, n):
    p = scene.camera()
    if not p:
        return None
    a, first, _ = scene.track(p, 'position', n)
    return dict(place=a, at=scene.track(p, 'look at', n)[0], roll=scene.track(p, 'roll', n)[0][:, 0],
                angle=scene.track(p, 'view angle', n)[0][:, 0], first=first or 0)


def make_camera(context, o, start, n):
    c = camera_tracks(o.scene, n)
    cam = bpy.data.objects.new('camera', bpy.data.cameras.new('camera'))
    link(context, cam)
    cam['ww_kind'] = 'camera'
    cam.parent = start
    d = cam.data
    d.sensor_fit, d.sensor_height, d.clip_start, d.clip_end = 'VERTICAL', 24, 1, 200000
    setattr(d, 'display_size' if NEW else 'draw_size', 60)
    r = np.einsum('ij,njk->nik', BACK[:3, :3], look(c['place'], c['at'], c['roll']))
    keys(cam, 'location', to_blender(c['place']), .05)
    keys(cam, 'rotation_euler', angles(r), .0003)
    keys(d, 'lens', 12 / np.tan(np.radians(np.clip(c['angle'], 1, 170)) / 2), .01)
    context.scene.camera = cam
    return cam


def leave_edit(context):
    """Buttons only work right when nothing is being edited any more, also not an object that isn't selected."""
    for x in [x for x in context.scene.objects if x.mode not in ('OBJECT', 'POSE')]:
        now = context.object
        if NEW:
            context.view_layer.objects.active = x
        else:
            context.scene.objects.active = x
        if bpy.ops.object.mode_set.poll():
            bpy.ops.object.mode_set(mode='OBJECT')
        if NEW:
            context.view_layer.objects.active = now
        else:
            context.scene.objects.active = now


def activate(context, obj):
    for x in context.scene.objects:
        x.select_set(x == obj) if NEW else setattr(x, 'select', x == obj)
    if NEW:
        context.view_layer.objects.active = obj
    else:
        context.scene.objects.active = obj


def make_helpers(context, arm, names, model):
    """Blender can't pass on every size like the game does. These hidden bones do: for every bone one that knows its place, one
    that takes over its turn, and one that takes over its size. The last ones move the skin."""
    bpy.ops.object.mode_set(mode='EDIT')
    edit, made = arm.data.edit_bones, {}
    for n in names:
        for k in ('place', 'turn', 'size'):
            b = made[k, n] = edit.new('%s of %s' % (k, n))
            b.head, b.tail = (0, 0, 0), (0, edit[n].length, 0)
            b.matrix = edit[n].matrix
    for n, p, alone in zip(names, model.parent, model.alone):
        above = names[p] if p >= 0 else None
        if above:
            made['place', n].parent = made['size', above]
            made['turn', n].parent = made['turn' if alone else 'size', above]
        made['size', n].parent = made['turn', n]
    called = {k: b.name for k, b in made.items()}
    bpy.ops.object.mode_set(mode='OBJECT')
    group = arm.data.collections.new('helpers') if hasattr(arm.data, 'collections') else None
    for (k, n), name in sorted(called.items()):
        b = arm.pose.bones[name]
        steps = {'place': [('COPY_LOCATION', n, True)], 'turn': [('COPY_ROTATION', n, True), ('COPY_LOCATION', called['place', n], False)],
                 'size': [('COPY_SCALE', n, True)]}[k]
        for kind, other, own in steps:
            c = b.constraints.new(kind)
            c.target, c.subtarget = arm, other
            c.owner_space = c.target_space = 'LOCAL' if own else 'POSE'
        if group:
            for x in list(arm.data.bones[name].collections):
                x.unassign(arm.data.bones[name])
            group.assign(arm.data.bones[name])
        else:
            arm.data.bones[name].layers = [i == 31 for i in range(32)]
        for x in (arm.data.bones[name], b):
            if hasattr(x, 'hide'):
                x.hide = True
    if group:
        group.is_visible = False
    arm['ww_helpers'] = json.dumps([called['size', n] for n in names])


def make_bones(context, o, actor, name, first):
    """A skeleton at the place of the actor, with a skin that hangs on it."""
    parts = o.models_for(actor['ww_name'], name)
    if not parts:
        raise Oops('the model of %s was not found, so I don\'t know its bones' % actor['ww_name'])
    body_model = parts[0].model
    skeleton = bn.Skeleton(body_model)
    arm = bpy.data.objects.new(actor['ww_name'] + ' bones', bpy.data.armatures.new(actor['ww_name'] + ' bones'))
    link(context, arm)
    activate(context, arm)
    bpy.ops.object.mode_set(mode='EDIT')
    names, edit = [], arm.data.edit_bones
    made = [None] * len(skeleton.parent)
    for j in skeleton.order():
        b = made[j] = edit.new(body_model.joint_names[j] or 'bone %d' % j)
        b.head, b.tail = (0, 0, 0), (0, skeleton.long[j], 0)
        b.matrix = Matrix((BACK @ skeleton.rest[j]).tolist())
        if skeleton.parent[j] >= 0:
            b.parent = made[skeleton.parent[j]]
            if body_model.alone[j]:
                if hasattr(b, 'inherit_scale'):
                    b.inherit_scale = 'NONE_LEGACY'         # the way it always was
                else:
                    b.use_inherit_scale = False
    names = [b.name for b in made]
    bpy.ops.object.mode_set(mode='OBJECT')
    arm['ww_kind'], arm['ww_name'], arm['ww_scene'] = 'bones', actor['ww_name'], context.scene.ww_text
    arm['ww_bones'], arm['ww_model'], arm['ww_first'] = json.dumps(names), name or '', first
    if NEW:
        arm.data.display_type, arm.show_in_front = 'STICK', True
    else:
        arm.data.draw_type, arm.show_x_ray = 'STICK', True
    if skeleton.shears():
        make_helpers(context, arm, names, body_model)
        skeleton.helped = True
    arm.parent = actor
    make_skin(context, o, actor, arm, skeleton, name)
    return arm, skeleton


def make_skin(context, o, actor, arm, skeleton, name):
    """What the skeleton moves: everything the actor is made of right now."""
    parts, names = body(o, actor, name), json.loads(arm.get('ww_helpers') or arm['ww_bones'])
    points, weights = skeleton.skin([(parts[0].model, None)])
    points = [points]
    for x in parts[1:]:
        p, w = ex.points(x.model, x.on, x.at, skeleton.joint)
        points.append(p)
        weights = weights + w
    points = np.concatenate(points)
    mesh = actor.data.copy()
    for k in ('ww_mesh', 'ww_of', 'ww_shown'):
        if k in mesh:
            del mesh[k]
    mesh.vertices.foreach_set('co', to_blender(points).astype(np.float32).ravel())
    skin = bpy.data.objects.new(actor['ww_name'] + ' skin', mesh)
    link(context, skin)
    skin['ww_kind'], skin['ww_name'], skin.parent, skin.hide_select = 'skin', actor['ww_name'], arm, True
    groups, same = [skin.vertex_groups.new(name=n) for n in names], {}
    for i, w in enumerate(weights):
        for j, k in w:
            if j >= 0:      # -1 is the middle of the actor, that no bone moves
                same.setdefault((j, k), []).append(i)
    for (j, k), v in same.items():
        groups[j].add(v, k, 'ADD')
    m = skin.modifiers.new('bones', 'ARMATURE')
    m.object = arm
    return skin


def rest_of(arm):
    """How the bones really lie in Blender, in the directions of the game."""
    return [bn.rigid(SWAP @ np.array(arm.data.bones[n].matrix_local, float)) for n in json.loads(arm['ww_bones'])]


def pose_keys(arm, m, first, exact):
    """Gives every bone its keys. m: own matrices [bone, frame, 4, 4]"""
    for n, a in zip(json.loads(arm['ww_bones']), m):
        b = arm.pose.bones[n]
        b.rotation_mode = 'QUATERNION'
        size, turn, place = bn.apart(a)
        keys(b, 'rotation_quaternion', bn.quaternions(turn), exact * .4, first, arm)
        for path, v, limit, usual in (('location', place, .01, 0), ('scale', size, exact * 1.8, 1)):
            if np.abs(v - usual).max() > limit:
                keys(b, path, v, limit, first, arm)


def read_pose(context, arm, first, last):
    """Where all bones are at every frame, with everything that pulls at them: [frame, bone, 4, 4]"""
    scene, names = context.scene, json.loads(arm.get('ww_helpers') or arm['ww_bones'])
    out, old = np.empty((last - first + 1, len(names), 4, 4)), scene.frame_current
    BUSY[0] = True
    try:
        for f in range(first, last + 1):
            scene.frame_set(f)
            a = arm.evaluated_get(context.evaluated_depsgraph_get()) if NEW else arm
            own = SWAP @ np.array(arm.matrix_local, float)
            for i, n in enumerate(names):
                out[f - first, i] = own @ np.array(a.pose.bones[n].matrix, float)
    finally:
        BUSY[0] = False
        scene.frame_set(old)
    return out


def keep_bones(scene):
    """The skeletons are work of the user, so they stay when the scene is read again. Gives them to the new actors."""
    for arm in [b for b in tagged(scene, 'bones')]:
        actor = next((a for a in tagged(scene, 'actor') if a['ww_name'] == arm['ww_name']), None)
        if arm.get('ww_scene') == scene.ww_text and actor:
            arm.parent = actor


def forget(scene, kinds=('actor', 'camera', 'start')):
    remove([o for o in scene.objects if o.get('ww_kind') in kinds])


def remove(objects):
    for o in objects:
        mesh = o.data if o.type == 'MESH' else None
        bpy.data.objects.remove(o, do_unlink=True)
        if mesh and not mesh.users:
            bpy.data.meshes.remove(mesh)
    for m in [m for m in bpy.data.meshes if m.get('ww_of') and not m.users]:
        bpy.data.meshes.remove(m)
    for o in NOW.values():      # they may still know one that is gone now
        o.meshes.clear()


def keep_text(scene, text):
    """Remembers how the text was when it was read, so only what was moved gets written."""
    t = bpy.data.texts.get(scene.ww_base) if scene.ww_base else None
    t = t or bpy.data.texts.new('cutscene as opened')
    t.from_string(text)
    t.use_fake_user = True
    scene.ww_base = t.name


def go_to(context, obj=None):
    """Brings the views to an actor. They look from where the camera of the scene is, so no wall is in the way."""
    scene = context.scene
    scene.frame_set(scene.frame_current)
    if NEW:
        context.view_layer.update()
    else:
        scene.update()
    camera, start = scene.camera, tagged(scene, 'start')
    eye = camera.matrix_world.translation.copy() if camera else None
    ahead = camera.matrix_world.to_3x3() * Vector((0, 0, -1)) if camera and not NEW else camera.matrix_world.to_3x3() @ Vector((0, 0, -1)) if camera else None
    found = []
    for x in [obj] if obj else tagged(scene, 'actor'):
        if x.type != 'MESH' or not len(x.data.vertices):
            continue
        p = np.ones((len(x.data.vertices), 4))
        a = np.empty(len(p) * 3, np.float32)
        x.data.vertices.foreach_get('co', a)
        p[:, :3] = a.reshape(-1, 3)
        p = (p @ matrix(x).T)[:, :3]
        size, middle = np.ptp(p, 0).max(), Vector(((p.min(0) + p.max(0)) / 2).tolist())
        if size > 5:
            found.append((middle, size, (middle - eye).length if camera else 0, (middle - eye).dot(ahead) if camera else 0))
    if obj:
        if not found:
            raise Oops('%s is not there at this moment. Go to another time' % obj['ww_name'])
        to, size, far, _ = found[0]
        way = to - eye if camera and far > 1 else Vector((0, 1, -.2))
        away = min(far, size * 2.5) if camera and far > 1 else size * 2.5
    elif camera:
        # like the camera sees it, and the view turns around the nearest one it looks at
        seen = [x for x in found if x[3] > .7 * x[2]]
        away = min([x[3] for x in seen] or [300])
        way, to = ahead, eye + ahead * away
    else:
        to, way, away = found[0][0] if found else start[0].matrix_world.translation, Vector((0, 1, -.2)), 600
    for screen in bpy.data.screens:
        for area in screen.areas:
            for v in area.spaces:
                if v.type == 'VIEW_3D' and v.region_3d:
                    r = v.region_3d
                    r.view_perspective = 'PERSP'        # the other kind looks from outside, and only sees walls
                    r.view_rotation = way.to_track_quat('-Z', 'Y')
                    r.view_location, r.view_distance = to, away


def views(context):
    """The maps are thousands of units big, so the views have to see far."""
    for screen in bpy.data.screens:
        for area in screen.areas:
            for v in area.spaces:
                if v.type == 'VIEW_3D':
                    v.clip_start, v.clip_end = 1, 200000
                    if NEW:
                        v.shading.color_type = 'TEXTURE'
                    else:
                        v.show_textured_solid = True


def open_scene(context, path):
    scene = context.scene
    NOW.pop(path, None)
    o = NOW[path] = Open(path, scene.ww_game)
    old = tagged(scene, 'start')
    where = matrix(old[0]) if old else None
    kept = tn.keep(scene) if scene.ww_text == path else []
    forget(scene)
    scene.ww_text = path
    scene.render.fps, scene.render.fps_base = 30, 1
    scene.sync_mode = 'FRAME_DROP'      # big scenes play at their real speed, even if Blender has to leave pictures out
    scene.frame_start, scene.frame_end = 0, o.scene.length
    scene.ww_length = str(o.scene.length)
    keep_text(scene, o.text)
    start = make_empty(context, 'start of the scene', 'ARROWS', 100)
    start['ww_kind'] = 'start'
    if where is not None:
        place(start, where)
    n = o.scene.length + 1
    BUSY[0] = True
    try:
        # Blender 2.79 draws the first ones last, so you can look through an actor that fades away
        for p in sorted(o.scene.actors(), key=lambda p: not o.colors.get(p.name)):
            make_actor(context, o, p, start, n)
        if o.scene.camera():
            make_camera(context, o, start, n)
    finally:
        BUSY[0] = False
    keep_bones(scene)
    tn.give_back(scene, kept, {k: [c[1].lower() for c in v] for k, v in o.colors.items()})
    views(context)
    scene.frame_set(0)
    show(scene, 0)
    swatches(scene)
    return o


def place(obj, m):
    obj.location = m[:3, 3]
    obj.rotation_euler = angles(m[None, :3, :3])[0]


# ------------------------------------------------------------------------------- from Blender to the scene

def camera_at(scene, step):
    """Markers can switch between cameras, like always in Blender."""
    m = [x for x in scene.timeline_markers if x.camera and x.frame <= step]
    if m:
        return max(m, key=lambda x: x.frame).camera
    m = [x for x in scene.timeline_markers if x.camera]
    return min(m, key=lambda x: x.frame).camera if m else scene.camera


def view_angle(context, cam):
    r = context.scene.render
    if NEW:
        now = context.evaluated_depsgraph_get()
        p = cam.evaluated_get(now).calc_matrix_camera(now, x=r.resolution_x, y=r.resolution_y, scale_x=r.pixel_aspect_x, scale_y=r.pixel_aspect_y)
    else:
        p = cam.calc_matrix_camera(r.resolution_x, r.resolution_y, r.pixel_aspect_x, r.pixel_aspect_y)
    return 2 * math.degrees(math.atan(1 / p[1][1]))


def look_through(context, n):
    """Where everything is at every step, in the numbers of the game."""
    scene = context.scene
    start = tagged(scene, 'start')
    if len(start) != 1:
        raise Oops('there should be exactly one "start of the scene"')
    actors = {}
    for obj in tagged(scene, 'actor'):
        if obj['ww_name'] in actors:
            raise Oops('there are two objects for "%s". Delete the copy, and use "New actor" for a new one' % obj['ww_name'])
        actors[obj['ww_name']] = obj
    all_m = {k: np.empty((n, 4, 4)) for k in actors}
    cam_m, cam_v = np.empty((n, 4, 4)), np.empty(n)
    old, wm = scene.frame_current, context.window_manager
    BUSY[0] = True
    wm.progress_begin(0, n)
    try:
        for i in range(n):
            scene.frame_set(i)
            back = np.linalg.inv(matrix(start[0]))
            for k, obj in actors.items():
                all_m[k][i] = back @ matrix(obj)
            cam = camera_at(scene, i)
            if cam is None or cam.type != 'CAMERA':
                raise Oops('the scene has no camera')
            cam_m[i] = back @ matrix(cam)
            cam_v[i] = view_angle(context, cam)
            if i % 50 == 0:
                wm.progress_update(i)
    finally:
        wm.progress_end()
        BUSY[0] = False
        scene.frame_set(old)
    return actors, all_m, cam_m, cam_v


def actor_numbers(m, near):
    g = np.einsum('ij,njk,kl->nil', SWAP, m, BACK)
    size = np.linalg.norm(g[:, :3, :3], axis=1)
    r = g[:, :3, :3] / np.maximum(size, 1e-9)[:, None, :]
    # something of size 0 has no direction, so it keeps the one from before or after
    good = np.nonzero(size.min(axis=1) > .001)[0]
    if not len(good):
        return g[:, :3, 3], np.repeat(near[None], len(m), 0), size
    r = r[good[np.maximum(np.searchsorted(good, np.arange(len(m)), 'right') - 1, 0)]]
    turn = np.degrees(angles(r, np.radians(near)))
    return g[:, :3, 3], turn, size


def camera_numbers(m, away):
    g = np.einsum('ij,njk->nik', SWAP, m)
    r = g[:, :3, :3] / np.maximum(np.linalg.norm(g[:, :3, :3], axis=1), 1e-9)[:, None, :]
    eye, ahead = g[:, :3, 3], -r[:, :, 2]
    # straight up or down has no roll in the game, so look a tiny bit to the side
    steep = np.hypot(ahead[:, 0], ahead[:, 2]) < .002
    if steep.any():
        ahead = ahead + np.where(steep[:, None], r[:, :, 1] * np.sign(-ahead[:, 1:2]) * .002, 0)
        ahead /= np.linalg.norm(ahead, axis=1)[:, None]
    at = eye + ahead * away[:, None]
    flat = look(eye, at, np.zeros(len(eye)))
    x = np.einsum('nij,nik->njk', flat, r)
    roll = np.degrees(np.unwrap(np.arctan2(x[:, 1, 0], x[:, 0, 0])))
    return eye, at, np.where(np.abs(roll) < .002, 0, roll)


def turned(a, b):
    """The angle between turns, in degrees."""
    m = [models.matrices(np.ones((len(x), 3)), np.radians(x), np.zeros((len(x), 3)))[:, :3, :3] for x in (a, b)]
    t = np.einsum('nij,nij->n', *m)
    return np.degrees(np.arccos(np.clip((t - 1) / 2, -1, 1)))


def write_scene(context, o):
    """Compares Blender with the text as it was opened, and writes what was moved. Gives the names of these things."""
    scene = context.scene
    n = scene.frame_end + 1
    if n < 2:
        raise Oops('the scene needs an end. Set it in the timeline')
    base_text = bpy.data.texts.get(scene.ww_base)
    if base_text is None:
        raise Oops('the text "cutscene as opened" is gone. Please open the scene again')
    base = sc.Scene(base_text.as_string(), o.files)
    now = sc.Scene(ce.read(o.path).decode('utf-8'), o.files)
    actors, all_m, cam_m, cam_v = look_through(context, n)
    before, changed = now.begin(), []
    longer = scene.frame_end - int(scene.ww_length)
    if longer:
        now.set_length(now.length + longer)
        changed.append('the length')
    for name, m in all_m.items():
        old, part = base.part('actor', name), now.part('actor', name)
        if not old or not part:
            raise Oops('"%s" is not in the text any more. Please open the scene again' % name)
        was = {g: base.track(old, g, n) for g in ('position', 'turn', 'size')}
        end = min(part.end, n - 1) + 1
        new = dict(zip(('position', 'turn', 'size'), actor_numbers(m, was['turn'][0][0])))
        # some things in the game have a size below zero, which mirrors them. That can't be shown, so it's kept
        minus = (was['size'][0] < 0).any()
        did = False
        for g, limit in (('position', .3), ('turn', .15), ('size', .004)):
            a, first, _ = was[g]
            first = first or 0
            if g != 'position' and minus:
                continue
            d = turned(new[g], a) * (np.minimum(new['size'], was['size'][0]).min(axis=1) > .001) if g == 'turn' else np.abs(new[g] - a).max(axis=1)
            if not (d[first:end] > limit).any():
                continue
            if first and (np.abs(new[g][:first] - new[g][first]).max() > limit):
                first = 0
            now.write(part, g, new[g], first, {'position': .1, 'turn': .05, 'size': .001}[g])
            did = True
        if did:
            changed.append(name)
    old, part = camera_tracks(base, n), now.camera()
    if part:
        away = np.linalg.norm(old['at'] - old['place'], axis=1)
        cuts = [0] + sc.find_cuts(np.concatenate([cam_m[:, :3, 3], cam_m[:, :3, 2] * 300], 1), .1) + [n]
        for s, e in zip(cuts, cuts[1:]):
            away[s:e] = min(max(np.median(away[s:e]), 100), 5000)
        eye, at, roll = camera_numbers(cam_m, away)
        r_old, r_new = look(old['place'], old['at'], old['roll']), look(eye, at, roll)
        d = np.degrees(np.arccos(np.clip((np.einsum('nij,nij->n', r_old, r_new) - 1) / 2, -1, 1)))
        end = min(part.end, n - 1) + 1
        f = old['first']
        if ((np.abs(eye - old['place']).max(axis=1) > .3) | (d > .12) | (np.abs(cam_v - old['angle']) > .1))[f:end].any():
            for g, a, limit in (('view angle', cam_v[:, None], .03), ('roll', roll[:, None], .04), ('look at', at, .1), ('position', eye, .1)):
                now.write(part, g, a, 0, limit)
            changed.append('the camera')
    if not changed:
        return []
    now.clean(before)
    text = now.text(o.title, o.more)
    save_text(o, text)
    keep_text(scene, text)
    scene.ww_length = str(now.length)
    o.read()
    return changed


def save_text(o, text):
    """The text from before is always kept."""
    safe = os.path.join(o.folder, 'older texts')
    if not os.path.isdir(safe):
        os.makedirs(safe)
    base, i = os.path.splitext(os.path.basename(o.path))[0], 1
    while os.path.exists(os.path.join(safe, '%s %d.txt' % (base, i))):
        i += 1
    ce.write(os.path.join(safe, '%s %d.txt' % (base, i)), ce.read(o.path))
    ce.write(o.path, text.encode('utf-8'))


def change_text(context, o, change):
    """Does the same change to the text and to the copy that is used to see what was moved."""
    base = bpy.data.texts.get(context.scene.ww_base)
    if base is None:
        raise Oops('the text "cutscene as opened" is gone. Please open the scene again')
    out = []
    for text in (ce.read(o.path).decode('utf-8'), base.as_string()):
        s = sc.Scene(text, o.files)
        change(s)
        out.append(s.text(o.title, o.more))
    save_text(o, out[0])
    keep_text(context.scene, out[1])
    o.read()


# ------------------------------------------------------------------------------- maps

def start_point(arc, stb):
    """Where a scene starts in a map: the list of events in Stage.arc knows it."""
    b = next((f['data'] for f in arc.real() if f['name'].lower() == 'event_list.dat'), None)
    if not b:
        return None
    b = ce.unpack_yaz0(b)
    h = get('>14I', b)

    def word(o):
        return b[o:o + 32].split(b'\0')[0].decode('latin1').lower()
    for i in range(h[5]):
        k, found = get('>I', b, h[4] + 0x50 * i + 0x38)[0], {}
        while k < h[7] and len(found) < 50:
            d = h[6] + 0x40 * k
            kind, at, size, k = get('>4I', b, d + 0x24)
            found[word(d)] = kind, at, size
        name = found.get('filename')
        if not name or b[h[12] + name[1]:].split(b'\0')[0].decode('latin1').lower() != stb.lower():
            continue
        p, a = found.get('offsetpos'), found.get('offsetangy')
        p = get('>3f', b, h[8] + 4 * p[1]) if p else (0, 0, 0)
        a = get('>f', b, h[8] + 4 * a[1])[0] if a else 0
        m = models.matrices(np.ones((1, 3)), np.radians([[0, a, 0]]), np.array([p], float))[0]
        return SWAP.T @ m @ SWAP
    return None


def room_place(stage, name):
    """Rooms of the sea have their own place."""
    m = re.match(r'room(\d+)\.arc$', name, re.I)
    b = next((f['data'] for f in stage.real() if f['name'].lower() == 'stage.dzs'), None) if stage else None
    if not m or not b:
        return np.eye(4)
    b = ce.unpack_yaz0(b)
    for i in range(get('>I', b)[0]):
        tag, n, at = get('>4sII', b, 4 + 12 * i)
        for k in range(n if tag == b'MULT' else 0):
            x, z, a, room = get('>ffhB', b, at + 12 * k)
            if room == int(m.group(1)):
                g = models.matrices(np.ones((1, 3)), np.array([[0, a * math.pi / 32768, 0]]), np.array([[x, 0, z]]))[0]
                return SWAP.T @ g @ SWAP
    return np.eye(4)


def numbers_of(stage, stb):
    """The numbers that this scene has in the list of events of a map."""
    files = {f['name'].lower(): f for f in stage.real()}
    if 'event_list.dat' not in files or 'stage.dzs' not in files:
        return set()
    b = ce.unpack_yaz0(files['event_list.dat']['data'])
    h, names = get('>14I', b), set()

    def word(o):
        return b[o:o + 64].split(b'\0')[0].decode('latin1').lower()
    for e in range(h[1]):
        o = h[0] + 0xb0 * e
        for i in range(min(get('>I', b, o + 0x7c)[0], 20)):
            cut, seen = get('>I', b, h[2] + 0x50 * get('>I', b, o + 0x2c + 4 * i)[0] + 0x30)[0], set()
            while cut < h[5] and cut not in seen:
                seen.add(cut)
                k, more = get('>I', b, h[4] + 0x50 * cut + 0x38)[0], set()
                while k < h[7] and k not in more:
                    more.add(k)
                    d = h[6] + 0x40 * k
                    kind, at, size, k = get('>4I', b, d + 0x24)
                    if word(d) == 'filename' and word(h[12] + at) == stb.lower():
                        names.add(word(o))
                cut = get('>I', b, h[4] + 0x50 * cut + 0x3c)[0]
    b = ce.unpack_yaz0(files['stage.dzs']['data'])
    for i in range(get('>I', b)[0]):
        tag, n, at = get('>4sII', b, 4 + 12 * i)
        if tag == b'EVNT':
            return {k for k in range(n) if b[at + 24 * k + 1:at + 24 * k + 16].split(b'\0')[0].decode('latin1').lower() in names}
    return set()


def rooms_with(folder, number):
    """The rooms of a map, which of them ask for the Demo file with this number, and the events that start where Link comes in."""
    rooms = sorted(n for n in os.listdir(folder) if re.match(r'room\d+\.arc$', n, re.I))
    mine, begin = [], set()
    for n in rooms if number is not None else []:
        for f in ce.Arc(ce.read(os.path.join(folder, n))).real():
            if f['name'].lower() != 'room.dzr':
                continue
            b = ce.unpack_yaz0(f['data'])
            for i in range(get('>I', b)[0]):
                tag, count, at = get('>4sII', b, 4 + 12 * i)
                if tag == b'LBNK' and number in b[at:at + 12]:
                    mine.append(n)
                if tag == b'PLYR':
                    begin |= {b[at + 32 * k + 8] for k in range(count)}
    return rooms, sorted(set(mine)), begin


def stage_file(folder):
    return next((os.path.join(folder, n) for n in os.listdir(folder) if n.lower() == 'stage.arc'), None)


def find_maps(o):
    """The maps of the game that play this scene: a list of (folder, rooms), the best one first, and if there were any maps."""
    stb = scene_file(o)
    m = re.match(r'demo(\d+)', o.name, re.I)
    number = int(m.group(1)) if m else None
    looked = False
    for p in o.places:
        for q in (os.path.join(os.path.dirname(os.path.abspath(p)), 'Stage'),):
            if not os.path.isdir(q):
                continue
            found = []
            for n in sorted(os.listdir(q)):
                folder = os.path.join(q, n)
                f = stage_file(folder) if os.path.isdir(folder) and not n.startswith('.') else None
                if not f:
                    continue
                looked = True
                try:
                    stage = ce.Arc(ce.read(f))
                    if start_point(stage, stb) is None:
                        continue
                    rooms, mine, begin = rooms_with(folder, number)
                    # maps that were made from a copy still have the scenes of the old map in their list
                    copy = not numbers_of(stage, stb) & begin
                except (Oops, OSError, ValueError, IndexError, struct.error):
                    continue        # a map that can't be read doesn't stop the search
                if mine or len(rooms) == 1:
                    found.append((not mine, copy, folder, mine or rooms))
            if found:
                return [x[2:] for x in sorted(found)], True
    return [], looked


def scene_file(o):
    return os.path.splitext(os.path.basename(o.path))[0] + '.stb'


def load_map(context, folder, names, stb, only_place=False):
    """Puts rooms around the scene, and the scene in its place. Gives how many models there are, and if the map knows the scene."""
    s = stage_file(folder)
    stage = ce.Arc(ce.read(s)) if s else None
    spot = start_point(stage, stb) if stage else None
    if spot is not None:
        place(tagged(context.scene, 'start')[0], spot)
    count = 0
    for n in names if not only_place else []:
        arc, m = ce.Arc(ce.read(os.path.join(folder, n))), room_place(stage, n)
        for f in arc.real():
            if re.match(r'model\d*\.b[dm][dl]$', f['name'].lower()):
                model = models.Model(ce.unpack_yaz0(f['data']))
                title = '%s %s' % (os.path.splitext(n)[0], os.path.splitext(f['name'])[0])
                obj = bpy.data.objects.new(title, make_mesh(title, [Part(model)]))
                link(context, obj)
                obj['ww_kind'] = 'map'
                obj.hide_select = True
                place(obj, m)
                count += 1
    return count, spot is not None


def map_name(folder, rooms):
    return '%s, %s' % (os.path.basename(os.path.normpath(folder)), ', '.join(os.path.splitext(n)[0] for n in rooms))


def own_map(context, o, show_it):
    """Looks for the map of the scene and loads it. Gives what to tell, and if it was found."""
    s = context.scene
    s.ww_map = s.ww_others = ''
    found, looked = find_maps(o)
    if not found:
        if looked:
            return 'No map of this game plays %s. Press "Show a map" and pick one' % scene_file(o), False
        return 'The map was not found, because this file is not in an extracted game. Press "Show a map" and pick it', False
    folder, rooms = found[0]
    try:
        load_map(context, folder, rooms, scene_file(o), not show_it)
    except (Oops, OSError, ValueError, IndexError, struct.error):
        return 'The map %s can\'t be read' % map_name(folder, rooms), False
    s.ww_map = map_name(folder, rooms)
    s.ww_others = ', '.join(os.path.basename(f) for f, _ in found[1:])
    return 'The map is %s' % s.ww_map, True


# ------------------------------------------------------------------------------- buttons

class Button:
    bl_options = {'REGISTER', 'UNDO'}
    kind = 'INFO'

    def execute(self, context):
        try:
            leave_edit(context)
            follow()
            r = self.go(context)
        except (Oops, OSError) as e:
            s = str(e)
            self.report({'ERROR'}, s[:1].upper() + s[1:] + '.')
            return {'CANCELLED'}
        if r:
            self.report({self.kind}, r)
        return {'FINISHED'}


class Openable(Button):
    @classmethod
    def poll(cls, context):
        return bool(context.scene.ww_text)

    def now(self, context):
        o = opened(context.scene)
        if not o:
            raise Oops('the text of the scene is gone. Please open it again')
        return o


class Picker(Button):
    bl_options = {'INTERNAL', 'UNDO'}

    def invoke(self, context, event):
        home = os.path.expanduser('~')
        self.directory = os.path.join(FOLDERS.now() or next((p for p in (os.path.join(home, 'Documents'), home) if os.path.isdir(p)), ''), '')
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def go(self, context):
        FOLDERS.pick(bpy.path.abspath(self.directory))
        settle(context)
        if self.then:
            self.kind, words = save_scene(context, **json.loads(self.then))
            return words
        return 'New cutscene files are saved in %s from now on' % FOLDERS.now()



@props
class WW_OT_folder(Picker, bpy.types.Operator):
    """The folder where your cutscene files are saved. Click to pick another one. What you have in the old one stays there, and the add-on still finds it"""
    bl_idname = 'ww.folder'
    bl_label = 'Save my cutscene files here'
    directory = StringProperty(subtype='DIR_PATH')
    filter_folder = BoolProperty(default=True, options={'HIDDEN'})
    then = StringProperty(options={'HIDDEN', 'SKIP_SAVE'})      # what you chose in the save window, if it asked for this folder


@props
class WW_OT_backup(Picker, bpy.types.Operator):
    """The folder for the backup. The new .arc file goes right where the old one is"""
    bl_idname = 'ww.backup'
    bl_label = 'Use as backup folder'
    directory = StringProperty(subtype='DIR_PATH')
    filter_folder = BoolProperty(default=True, options={'HIDDEN'})
    then = StringProperty(options={'HIDDEN', 'SKIP_SAVE'})


def folder_for(path):
    """The folder with the text and the files of a scene. As long as it was never saved, it waits with the settings of Blender."""
    folder, (waits, there) = FOLDERS.place(path), FOLDERS.waiting(path)
    own = there and any(os.listdir(os.path.join(waits, n)) for n in ('files to add', 'files for Link') if os.path.isdir(os.path.join(waits, n)))
    if folder:
        return FOLDERS.settle(waits) if own and not os.path.isdir(folder) else folder
    if there and not own and FOLDERS.source(waits)[1] != folders.md5(path):
        shutil.rmtree(waits)        # the .arc file is another one now
    return waits


@props
class WW_OT_open(Button, bpy.types.Operator):
    """Opens a cutscene and its map: pick a Demo .arc file in files/res/Object of your extracted game, or the text in a folder that was made from one"""
    bl_idname = 'ww.open'
    bl_label = 'Open a cutscene'
    filepath = StringProperty(subtype='FILE_PATH')
    filter_glob = StringProperty(default='*.arc;*.txt', options={'HIDDEN'})
    with_map = BoolProperty(name='Show its map', default=True, description='Finds the map of the scene in the extracted game and shows it. '
                            'Without it, the scene is only put in its place. For when you have your own map open')

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def go(self, context):
        path = os.path.abspath(bpy.path.abspath(self.filepath))
        if path.lower().endswith('.arc'):
            folder = folder_for(path)
            if not os.path.isdir(folder):
                ce.open_arc(path, folder, places_for(os.path.dirname(path), context.scene.ww_game))
            FOLDERS.note(path, folder)
            path = folder
        if os.path.isdir(path):
            t = sorted(n for n in os.listdir(path) if n.lower().endswith('.txt') and not n.startswith('.'))
            if not t:
                raise Oops('there is no text of a cutscene in that folder')
            path = os.path.join(path, t[0])
        if not path.lower().endswith('.txt') or not os.path.isfile(path):
            raise Oops('please pick a Demo .arc file, or the text of a cutscene')
        if context.scene.ww_text != path:
            forget(context.scene, ('start',))       # the place in the map of another scene
        o = open_scene(context, path)
        forget(context.scene, ('map',))
        words, found = own_map(context, o, self.with_map)
        go_to(context)
        self.kind = 'INFO' if found else 'WARNING'
        if FOLDERS.lost() and FOLDERS.waits(o.folder):
            self.kind = 'WARNING'
            words += '. The folder with your saved cutscenes isn\'t there right now, so this is the one from the .arc file: %s' % FOLDERS.lost()
        if o.missing():
            self.kind = 'WARNING'
            words += '. Missing: %s' % ', '.join('%s (%s)' % x for x in o.missing())
            folders.afterwards(bpy.ops.ww.missing)
        return 'Opened %s, %.1f seconds. %s' % (o.title, o.scene.length / sc.FPS, words)


@props
class WW_OT_missing(Openable, bpy.types.Operator):
    """Tells why some characters are only a simple figure, and lets you pick a complete game that has them"""
    bl_idname = 'ww.missing'
    bl_label = 'Some characters are missing'
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        more = {'title': self.bl_label, 'confirm_text': 'Pick a complete game'} if bpy.app.version >= (4, 2, 0) else {}
        return context.window_manager.invoke_props_dialog(self, width=wide(context, 480), **more)

    def check(self, context):
        return True         # Blender 2.79 only shows what changed in the window if this says so

    def draw(self, context):
        o, game = self.now(context), context.scene.ww_game
        gone = o.missing()
        c = self.layout.column(align=True)
        c.label(text='These models were not found next to %s:' % o.name)
        for who, file in gone[:10]:
            c.label(text='%s: %s' % (who, file), icon='ERROR')
        if len(gone) > 10:
            c.label(text='and %d more' % (len(gone) - 10))
        c.separator()
        c.label(text='This is normal and expected for this .arc. Nothing is wrong with it.')
        c.label(text='This is because not every model is packed inside a standalone .arc,')
        c.label(text='some are referenced from other arcs. Until they are found, you see')
        c.label(text='a simple figure instead.')
        c.separator()
        if game and not object_folder(bpy.path.abspath(game)):
            c.label(text='The complete game you picked before isn\'t there right now:')
            folders.show_path(c, game)
        elif game:
            c.label(text='They are not in the game you picked either:')
            folders.show_path(c, game)
        c.label(text='Pick a complete extracted game, for example the original one.')
        c.label(text='Your own files always come first. Only what is missing comes from there,')
        c.label(text='and nothing in it gets changed. You only have to do this once.')
        if bpy.app.version < (4, 2, 0):
            c.separator()
            c.label(text='Press OK to pick the folder of the game.', icon='FILE_FOLDER')

    def go(self, context):
        folders.afterwards(bpy.ops.ww.game)


@props
class WW_OT_game(Button, bpy.types.Operator):
    """Picks a complete extracted game. The characters that are missing in your own folder come from there"""
    bl_idname = 'ww.game'
    bl_label = 'Use this game'
    bl_options = {'INTERNAL'}
    directory = StringProperty(subtype='DIR_PATH')
    filter_folder = BoolProperty(default=True, options={'HIDDEN'})

    def invoke(self, context, event):
        o, game = opened(context.scene), context.scene.ww_game
        start = game if game and os.path.isdir(game) else o.home if o else os.path.expanduser('~')
        m = re.match(r'(.*)[\\/][^\\/]+[\\/]files[\\/]res[\\/]Object[\\/]?$', start, re.I)      # where the folder of your own game is
        self.directory = os.path.join(m.group(1) if m else start, '')
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def go(self, context):
        path, s = os.path.abspath(bpy.path.abspath(self.directory)), context.scene
        if not object_folder(path):
            raise Oops('there is no game in this folder. Pick the folder that has "files" and "sys" in it: %s' % path)
        s.ww_game = path
        if not opened(s):
            return
        # everything you moved stays, only the files are read again
        path = FOLDERS.now_at(bpy.path.abspath(s.ww_text))
        o = NOW[path] = Open(path, s.ww_game)
        words = ''
        if not s.ww_map and not tagged(s, 'map'):
            words = '. ' + own_map(context, o, True)[0]
        show(s, s.frame_current)
        if o.missing():
            self.kind = 'WARNING'
            return 'Still missing in this game: %s%s' % (', '.join('%s (%s)' % x for x in o.missing()), words)
        return 'All characters are there now' + words


class WW_OT_again(Openable, bpy.types.Operator):
    """Reads the text and the files again, after you changed them outside of Blender. Moves you haven't saved are lost"""
    bl_idname = 'ww.again'
    bl_label = 'Read the text again'

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def go(self, context):
        f = context.scene.frame_current
        open_scene(context, bpy.path.abspath(context.scene.ww_text))
        context.scene.frame_set(f)


def in_game(path):
    """If this file is inside of an extracted game."""
    return bool(re.search(r'[\\/]files[\\/]res[\\/]', os.path.abspath(path), re.I))


def files_to_replace(o):
    """The .arc files "Save for the game" would write: {name: path, or None if it can't be found}. Only next to the file you opened,
    never in the complete game. A file for Link that isn't there yet is made there."""
    names = [o.name]
    if ce.link_files(o.folder):
        old = os.path.join(o.folder, 'original', 'Link')
        names += [n for n in (os.listdir(old) if os.path.isdir(old) else []) if re.match(r'^LkD0\d\.arc$', n)][:1]
    return {n: os.path.join(o.home, n) if n != o.name or os.path.isfile(os.path.join(o.home, n)) else None for n in names}


def keep_old(scene, folder, path):
    """Puts a copy of a file into the folder "backup" before it is replaced."""
    old, name = ce.read(path), os.path.basename(path)
    # no new copy for each save, only when the file is not the one that was written here the last time
    if json.loads(scene.get('ww_wrote', '{}')).get(path) == hashlib.md5(old).hexdigest():
        return
    base, end = os.path.splitext(name)
    place, i = os.path.join(folder, 'backup'), 1
    for p in (os.path.join(folder, 'original', name), os.path.join(folder, 'original', 'Link', name)):
        if os.path.isfile(p) and ce.read(p) == old:
            return
    safe = os.path.join(place, name)
    while os.path.isfile(safe):
        if ce.read(safe) == old:
            return
        i += 1
        safe = os.path.join(place, '%s %d%s' % (base, i, end))
    if not os.path.isdir(place):
        os.makedirs(place)
    ce.write(safe, old)
    if ce.read(safe) != old:
        raise Oops('the backup could not be written, so %s was not changed' % name)


def wide(context, n):
    """Blender 2.79 counts the width of a window in dots, so on a sharp screen the words would be cut off."""
    if bpy.app.version >= (2, 80, 0):
        return n
    y = context.user_preferences.system
    return int(n * getattr(y, 'pixel_size', 1) * y.dpi / 72 * 1.1)


def needs_folder(o, where, backup):
    """If you have to pick a folder first. To replace a file without a backup, you don't."""
    return FOLDERS.waits(o.folder) and not FOLDERS.now() and (where == 'copy' or backup)


def save_scene(context, where, backup):
    """Writes the text and the .arc file. where: copy or game. Gives (INFO or WARNING, what to tell)."""
    if FOLDERS.now():
        settle(context)
    o, scene = opened(context.scene), context.scene
    if not o:
        raise Oops('the text of the scene is gone. Please open it again')
    painted = write_colors(scene, o)
    o = make_room(context, o)
    changed = write_scene(context, o)
    many = 'Moved: %s' % ((', '.join(changed[:6]) + (' and %d more' % (len(changed) - 6) if len(changed) > 6 else '')) or 'nothing')
    if painted:
        many += '. New colors: %s' % ', '.join(painted)
    if where == 'copy':
        out = ce.save_arc(o.folder)
        return 'INFO', 'Saved. Your game is not changed yet. Copy the new %s into it, from %s. %s' % (o.name, os.path.dirname(out), many)
    made = ce.save_arc(o.folder, files_to_replace(o), (lambda p: keep_old(scene, o.folder, p)) if backup else None)
    wrote = json.loads(scene.get('ww_wrote', '{}'))
    wrote.update({p: hashlib.md5(b).hexdigest() for p, b in made})
    scene['ww_wrote'] = json.dumps(wrote)
    source = FOLDERS.source(o.folder)[0]
    if source and os.path.isfile(source):
        FOLDERS.note(source, o.folder)
    good = all(in_game(p) for p, _ in made)
    return 'INFO' if good else 'WARNING', 'Saved in %s. %s%s' % (
        ' and '.join(p for p, _ in made), many, '' if good else '. This file is not inside of an extracted game, so copy it into yours')


NOTHING = 'Nothing was saved. The .arc file is the way it was'


@props
class WW_OT_now(Openable, bpy.types.Operator):
    """Goes on with what you chose above"""
    bl_idname = 'ww.now'
    bl_label = 'Save for the game'
    bl_options = {'INTERNAL'}
    then = StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def go(self, context):
        then = json.loads(self.then)
        need = needs_folder(self.now(context), **then)
        if need:
            op = bpy.ops.ww.backup if then['where'] == 'game' else bpy.ops.ww.folder
        else:
            op = bpy.ops.ww.sure if then['where'] == 'game' and not then['backup'] else bpy.ops.ww.write
        folders.close_window(context, op, then=self.then)


class WW_OT_wait(folders.Wait, bpy.types.Operator):
    """Keeps the window open until you choose something"""
    bl_idname = 'ww.wait'


@props
class WW_OT_sure(Openable, bpy.types.Operator):
    """Asks one more time before the file is replaced without a backup"""
    bl_idname = 'ww.sure'
    bl_label = 'Are you sure?'
    bl_options = {'INTERNAL'}
    place = FloatProperty(min=0, max=1, get=folders.look, options={'HIDDEN', 'SKIP_SAVE'})
    then = StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        return folders.open_window(self, context, wide(context, 440), bpy.ops.ww.wait, must=True)

    def cancel(self, context):
        folders.went_away(bpy.ops.ww.nothing)

    def draw(self, context):
        folders.draw_sure(self.layout, self, 'ww.answer', self.then)

    def go(self, context):
        pass


@props
class WW_OT_answer(Openable, bpy.types.Operator):
    """Replaces the file without a backup, or leaves everything the way it is"""
    bl_idname = 'ww.answer'
    bl_label = 'Are you sure?'
    bl_options = {'INTERNAL'}
    yes = BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    then = StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def go(self, context):
        if self.yes:
            folders.close_window(context, bpy.ops.ww.write, then=self.then)
            return
        folders.close_window(context)
        return NOTHING


class WW_OT_nothing(Button, bpy.types.Operator):
    """Says that nothing was saved"""
    bl_idname = 'ww.nothing'
    bl_label = 'Nothing was saved'
    bl_options = {'INTERNAL'}

    def go(self, context):
        return NOTHING


@props
class WW_OT_write(Openable, bpy.types.Operator):
    """Saves what you chose in the window"""
    bl_idname = 'ww.write'
    bl_label = 'Save for the game'
    bl_options = {'INTERNAL', 'UNDO'}
    then = StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def go(self, context):
        self.kind, words = save_scene(context, **json.loads(self.then))
        return words


@props
class WW_OT_save(Openable, bpy.types.Operator):
    """Writes everything you moved into the text and saves the scene for the game. You choose if you want a separate .arc file, or if the one you opened gets replaced"""
    bl_idname = 'ww.save'
    bl_label = 'Save for the game'
    where = EnumProperty(name='Save', items=[
        ('copy', 'Make a separate .arc file', 'The file you opened stays the way it is. You copy the new one into your game yourself'),
        ('game', 'Replace the .arc file I opened', 'Writes over the file you opened, so there is no second one')])
    place = FloatProperty(min=0, max=1, get=folders.look, options={'HIDDEN', 'SKIP_SAVE'})
    backup = BoolProperty(name='Keep a backup of the old file (a good idea)', default=True, description='Puts a copy of the old file into the folder of the scene first')

    def invoke(self, context, event):
        self.backup = True
        try:
            self.now(context)
            if FOLDERS.now():
                settle(context)
        except (Oops, OSError) as e:
            self.report({'ERROR'}, str(e)[:1].upper() + str(e)[1:] + '.')
            return {'CANCELLED'}
        return folders.open_window(self, context, wide(context, 440), bpy.ops.ww.wait)

    def cancel(self, context):
        folders.went_away(bpy.ops.ww.nothing)

    def check(self, context):
        return True         # Blender 2.79 only shows what changed in the window if this says so

    def draw(self, context):
        self.draw_choice(context)
        folders.draw_place(self.layout, self)

    def draw_choice(self, context):
        l, o = self.layout, self.now(context)
        l.label(text='Save for the game')
        l.column(align=True).prop(self, 'where', expand=True)
        b = l.box().column()
        then = {'where': self.where, 'backup': self.backup}
        ask, lost = needs_folder(o, self.where, self.backup), FOLDERS.lost()
        if ask and lost:
            b.label(text='The folder you picked before isn\'t there right now:', icon='ERROR')
            folders.show_path(b, lost)
        if self.where == 'copy' and ask:
            b.label(text='Next, you choose a folder for your cutscene files.', icon='FILE_FOLDER')
            b.label(text='The new %s goes in there, together with the text of the cutscene,' % o.name)
            b.label(text='a copy of the original .arc file, and your own models and movements.')
            b.label(text='You only choose it once, and you can change it later in the panel.')
            b.label(text='Your game doesn\'t change until you copy the new file into it yourself.')
            folders.main_button(l, 'ww.now', 'Choose where to save the new .arc', then)
            return
        if self.where == 'copy':
            b.label(text='The new %s goes into the folder "new" in' % o.name, icon='FILE_FOLDER')
            folders.show_path(b, o.folder)
            b.label(text='Your game doesn\'t change until you copy it into the game yourself.')
            folders.main_button(l, 'ww.now', 'Make the new .arc', then)
            return
        files = files_to_replace(o)
        for n, p in files.items():
            if p is None:
                b.label(text='%s was not found, so it can\'t be replaced.' % n, icon='ERROR')
        if None in files.values():
            b.label(text='Choose a separate .arc file, or open the Demo .arc file in your game again.')
            return
        new = [n for n, p in files.items() if not os.path.isfile(p)]
        b.label(text='This writes over %s.' % ' and '.join(n for n in files if n not in new), icon='ERROR')
        for n in new:
            b.label(text='%s isn\'t in your folder yet, so it is added there.' % n, icon='FILE_TICK')
        b.label(text='You can\'t undo this in Blender. %s in' % ('The files are' if len(files) > 1 else 'The file is'))
        for p in sorted({os.path.dirname(p) for p in files.values()}):
            folders.show_path(b, p)
        if not all(in_game(p) for p in files.values()):
            b.label(text='That is not inside of an extracted game, so you still have to copy it there.', icon='QUESTION')
        folders.draw_backup(b, self)
        if ask:
            b.label(text='Next, you choose a folder for the backup and the text of the cutscene.', icon='FILE_FOLDER')
            b.label(text='The .arc itself stays where it is. You only choose this folder once.')
        elif not FOLDERS.waits(o.folder):
            b.label(text='Your text%s go%s into' % ((' and the backup', '') if self.backup else ('', 'es')), icon='FILE_FOLDER')
            folders.show_path(b, o.folder)
        if not self.backup:
            b.label(text='Without a backup, what is in the file now is gone.', icon='ERROR')
        folders.main_button(l, 'ww.now', 'Permanently replace .arc' if not self.backup else
                            'Choose a backup .arc location' if ask else 'Back up and replace .arc', then)

    def go(self, context):
        o = self.now(context)
        game = self.where == 'game'
        files = files_to_replace(o) if game else {}
        for n, p in files.items():
            if p is None:
                raise Oops('nothing was saved. %s was not found, so it can\'t be replaced. Choose a separate .arc file, or open the Demo .arc file in your game again' % n)
        if needs_folder(o, self.where, self.backup):
            raise Oops('nothing was saved. Please pick a folder for your cutscene files first')
        self.kind, words = save_scene(context, self.where, self.backup)
        return words


@props
class WW_OT_map(Openable, bpy.types.Operator):
    """Shows a map of the game (Room .arc files in files/res/Stage) and puts the scene in the right place of it"""
    bl_idname = 'ww.map'
    bl_label = 'Show a map'
    filepath = StringProperty(subtype='FILE_PATH')
    directory = StringProperty(subtype='DIR_PATH')
    files = CollectionProperty(type=bpy.types.OperatorFileListElement)
    filter_glob = StringProperty(default='*.arc', options={'HIDDEN'})
    only_place = BoolProperty(name='Only the right place', description="Don't load the map, only move the scene to its place in it. For when you have your own map open")

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def go(self, context):
        o = self.now(context)
        names = [f.name for f in self.files if f.name] or [os.path.basename(self.filepath)]
        folder = self.directory or os.path.dirname(self.filepath)
        stb = scene_file(o)
        before = tagged(context.scene, 'map')
        count, known = load_map(context, folder, names, stb, self.only_place)
        if not count and not self.only_place:
            raise Oops('there is no map in that file. Pick a Room file, like Room0.arc')
        if count:
            remove(before)
        context.scene.ww_map, context.scene.ww_others = map_name(folder, names), ''
        if not known:
            self.kind = 'WARNING'
            return 'This map doesn\'t say where %s starts. If it looks wrong, move "start of the scene"' % stb
        return 'The scene is in its place now'


# ------------------------------------------------------------------------------- changing the colors

def color_state(context):
    """What the selected actor shows right now: (the scene, its name, its .brk, the frame of it), or None if it can't have colors."""
    scene, name = context.scene, chosen(context)
    o = opened(scene) if name and name[:5] == 'd_act' else None
    state = state_now(o, scene, name) if o else None
    if not state or not any(s[1] for s in o.plays[name]):
        return None
    now = next((c for c in reversed(o.colors.get(name, [])) if c[0] <= scene.frame_current), None)
    if not now:
        return o, name, '', 0
    a, e = tn.find(scene, now[1])
    m, f = o.color_now(name, state, scene.frame_current, {e.name.lower(): tn.Edited(a, e)} if e else {})
    return o, name, now[1], f if m else None


def color_edit(context):
    """The colors you are changing right now: (the scene, the selected actor, who has the keys, the settings, the color frame), or None"""
    now = color_state(context)
    a, e = tn.find(context.scene, now[2]) if now else (None, None)
    return (now[0], now[1], a, e, now[3] or 0) if e else None


def run_of(o, name, brk, step):
    """Where the color frames lie in the scene: (the step of frame 0, steps for one frame, does it run at this step)"""
    every = o.colors.get(name, [])
    mine = [i for i, c in enumerate(every) if c[1].lower() == brk.lower()]
    if not mine:
        return 0, 1, False
    i = next((i for i in reversed(mine) if every[i][0] <= step), mine[0])
    first, _, alone = every[i]
    last = every[i + 1][0] if i + 1 < len(every) else o.scene.length + 1
    if alone:
        a, e = tn.find(bpy.context.scene, brk)
        return o.alone_at(name, i, step, {brk.lower(): tn.Edited(a, e)} if e else {})[1], 1, step >= first
    states = o.plays[name]
    there = [s for k, s in enumerate(states) if s[0] < last and (k + 1 == len(states) or states[k + 1][0] > first)] or states[:1]
    now = next((s for s in reversed(there) if s[0] <= step), there[0])
    runs = [s for s in there if s[4][0] == 3 and s[4][1] > 0]
    if runs:
        s = now if now in runs else min(runs, key=lambda s: abs(s[0] - step))
        return s[4][2], sc.FPS / s[4][1], s is now and first <= step < last
    how, v, since = now[4]
    return since - (v if how == 2 else 0), 1, False


def color_model(o, obj, state):
    """The body of an actor, that has the materials with the colors."""
    name = state[1] or next((s[1] for s in o.plays[obj['ww_name']] if s[1]), None)
    key = next((k for k in o.meshes if k[0] == obj.name and k[1] == name), None)
    parts = o.meshes[key][0] if key else body(o, obj, name)
    return parts[0].model if parts else None


def actor_of(scene, name):
    return next((a for a in tagged(scene, 'actor') if a['ww_name'] == name and a.type == 'MESH'), None)


def swatches(scene):
    """The colors in the panel show what the keys say at this moment, also if the scene shows the same colors twice."""
    o = opened(scene)
    who = chosen(bpy.context) if o else None
    for a in tn.actors(scene) if o else ():
        for e in a.ww_colors:
            name = next((n for n in (who, a['ww_name']) if n and any(c[1].lower() == e.name.lower() for c in o.colors.get(n, []))), None)
            state = state_now(o, scene, name) if name else None
            m, f = o.color_now(name, state, scene.frame_current, {e.name.lower(): tn.Edited(a, e)}) if state else (None, 0)
            tn.back_to_keys(a, e, f if isinstance(m, tn.Edited) and m.edit.name == e.name else 0)


def picked(tint, what, context):
    """You picked a color in the panel, so you see it right away."""
    scene, now = context.scene, color_edit(context)
    if not now:
        return
    o, name, a, e, f = now
    # Blender can give another handle than the one in the list, so look it up
    i = next((i for i, t in enumerate(a.ww_tints) if (t.file, t.material, t.kind, t.number) == (tint.file, tint.material, tint.kind, tint.number)), None)
    if i is not None and scene.tool_settings.use_keyframe_insert_auto and f <= e.length:
        color_key(o, name, a, e, i, what, f, scene.frame_current)
    show(scene, scene.frame_current, True)


def color_key(o, name, a, e, i, what, f, step):
    start, scale, runs = run_of(o, name, e.name, step)
    if runs:        # the scene can show the same colors more than once. The keys are where you are working
        tn.retime(a, e, start, scale)
    a.ww_tints[i].keyframe_insert(what, frame=tn.Edited(a, e).when(int(round(f))))


def refresh(scene):
    swatches(scene)
    show(scene, scene.frame_current)


def write_colors(scene, o, only=None):
    """Puts the colors you changed into the folder of the scene, for the new .arc. Gives their names."""
    out, ready = [], []
    for a in tn.actors(scene):
        for e in a.ww_colors:
            if only and e.name not in only:
                continue
            x = tn.Edited(a, e)
            if not x.rows:
                raise Oops('nothing was saved. %s has no colors, so press "Add a color" or start it over' % e.name)
            sign = x.sign()
            if e.saved == sign:
                continue
            try:
                b = x.pack() if x.tracks()[1] else base64.b64decode(e.base)
            except (ValueError, struct.error):
                raise Oops('nothing was saved. %s is too long for one file. Make it shorter' % e.name)
            ready.append((e, b, sign))
    for e, b, sign in ready:
        if b != o.file(o.arc, e.name):
            put_file(o, e.name, b)
            out.append(e.name)
        e.base, e.saved = base64.b64encode(b).decode('ascii'), sign
    return out


def put_file(o, name, b):
    """Adds a file to the scene, or replaces it."""
    add = os.path.join(o.folder, 'files to add')
    if not os.path.isdir(add):
        os.makedirs(add)
    ce.write(os.path.join(add, name), b)
    o.arc.put(name, b)
    o.paints.pop(name, None)


def put_words(s, part, step, words):
    """Puts colors onto the line at this step, together with what is there already. Gives the command when it needs a new one."""
    for x in part.lines:
        for i, (c, d) in enumerate(x[2]) if x[0] == step and x[1] == 0x80 else ():
            t = ce.extra_text(d, s.files) or '' if c == 0x81 else ''
            m = re.match(r'^(extra 1 .*?\[big(?: list)?: )([^\]]*)(\].*)$', t)
            if m:
                v = m.group(2).split()
                v = [y for k in range(0, len(v), 2) if v[k] not in ('0x4', '0x7') for y in v[k:k + 2]]
                x[2][i] = ce.command_data('actor', m.group(1) + ' '.join(v + words.split()) + m.group(3), s.files)
                return []
    return [ce.command_data('actor', 'extra 1 [big: %s]' % words, s.files)]


def make_room(context, o):
    """The game makes room for the colors of an actor when it gets its model, for as many as its first .brk has. Later ones only use
    this room, and without it the game would crash. So the first one gets as many as the biggest one needs."""
    need, first, lines = [0, 0], {}, []
    for p in o.scene.actors():
        every, starts = o.scene.slots(p) if p.name[:5] == 'd_act' else [], o.new_models(p.name)
        for start, end in zip(starts, starts[1:] + [o.scene.length + 1]):
            mine = [(at, n) for at, n in every if start <= at < end]
            sizes = [cl.counts(b) for b in (o.file(o.arc, n) for _, n in mine if n.lower() != tn.ROOM) if b and b[4:7] == b'brk']
            if not sizes:
                continue
            most, n = [max(x) for x in zip(*sizes)], mine[0][1].lower()
            if mine[0][0] == start and n != tn.ROOM:
                first[n] = [max(x) for x in zip(first.get(n, (0, 0)), most)]
                continue
            need = [max(x) for x in zip(need, most)]
            if mine[0][0] != start:
                lines.append((p.name, start))
    for n, most in first.items():
        b = o.file(o.arc, n)
        if b and b[4:7] == b'brk' and any(x < y for x, y in zip(cl.counts(b), most)):
            put_file(o, n, tn.with_room(cl.Colors(b), most))
    old = o.file(o.arc, tn.ROOM)
    if any(need) and (old is None or any(x < y for x, y in zip(cl.counts(old), need))):
        put_file(o, tn.ROOM, tn.with_room(cl.Colors.empty(1, 0), need))
    if lines:
        o = NOW[o.path] = Open(o.path, context.scene.ww_game)

        def change(s):
            for name, step in lines:
                part = s.part('actor', name)
                new = part and put_words(s, part, step, '0x4 ' + tn.ROOM)
                if new:
                    part.add(step, new, first=False)
        change_text(context, o, change)
    return o


def start_colors(context, o, name, step, brk, alone):
    """Writes into the text that an actor shows a color movement from this step on. alone: again and again, without the movement of the actor"""
    def change(s):
        part = s.part('actor', name)
        if part is None:
            raise Oops('"%s" is not in the text' % name)
        if step > part.end:
            raise Oops('the part of %s is over at this moment. Go to an earlier time' % name)
        words, state = '%s %s' % ('0x7' if alone else '0x4', brk), next((x for x in reversed(s.play(part)) if x[0] <= step), None)
        new = put_words(s, part, step, words)
        # without this the time of the actor doesn't run
        still = not any(c >> 5 == 59 and at <= step for at, c, _ in part.commands() if c > 255)
        if still or not alone and (state is None or state[2] is None and state[4][0] == 2):
            # nothing moves this actor, so its time doesn't run yet
            run = ce.command_data('actor', 'frame runs 30', s.files)
            for x in part.lines:
                if x[0] == step and x[1] == 0x80:
                    x[2] = [p for p in x[2] if p[0] < 256 or p[0] >> 5 != run[0] >> 5]
            new.append(run)
        if new:
            part.add(step, new, first=False)
    change_text(context, o, change)


class WithColors(Openable):
    @classmethod
    def poll(cls, context):
        try:
            return bool(context.scene.ww_text) and color_edit(context) is not None
        except (Oops, OSError):
            return False


class CanColor(Openable):
    @classmethod
    def poll(cls, context):
        try:
            return bool(context.scene.ww_text) and color_state(context) is not None
        except (Oops, OSError):
            return False


class WW_OT_color_edit(CanColor, bpy.types.Operator):
    """Turns these colors into keys, so you can change them. Your files only change when you save"""
    bl_idname = 'ww.color_edit'
    bl_label = 'Change these colors'

    def go(self, context):
        self.now(context)
        scene = context.scene
        o, name, brk, _ = color_state(context)
        b = o.file(o.arc, brk) if brk else None
        if not b or not o.color_movement(brk):
            raise Oops('%s is not in this .arc file' % brk if brk else 'this actor has no color animation at this moment')
        if not tn.find(scene, brk)[1]:
            a = actor_of(scene, name)
            start, scale, _ = run_of(o, name, brk, scene.frame_current)
            tn.begin(a, color_model(o, a, state_now(o, scene, name)), next(f['name'] for f in o.arc.real() if f['name'].lower() == brk.lower()), cl.Colors(b), b, start, scale)
        refresh(scene)
        return 'Go to a moment of the scene, pick a color and press the button next to it to make a key'


def color_items(self, context):
    now = color_state(context)
    a = actor_of(context.scene, now[1]) if now else None
    model = color_model(now[0], a, state_now(now[0], context.scene, now[1])) if a else None
    fit = [f['name'] for f in now[0].arc.real() if f['name'].lower().endswith('.brk')] if model else []
    fit = [n for n in fit if now[0].color_movement(n) and pt.names_in(now[0].color_movement(n), model)]
    LISTS['color'] = [(n, n, '') for n in sorted(fit)] or [('-', 'no colors for this model', '')]
    return LISTS['color']


def every_item(self, context):
    """All colors of the model, for a new color animation."""
    LISTS['every'] = colors_of(context, False)
    return LISTS['every']


def left_items(self, context):
    """The colors of the model that are not in this color animation yet."""
    LISTS['left'] = colors_of(context, True)
    return LISTS['left']


def colors_of(context, only_new):
    now = color_state(context)
    a = actor_of(context.scene, now[1]) if now else None
    model = color_model(now[0], a, state_now(now[0], context.scene, now[1])) if a else None
    who, e = tn.find(context.scene, now[2]) if now and only_new else (None, None)
    there = {(t.material, t.kind, t.number) for t in who.ww_tints if t.file == e.name} if e else ()
    return [('|'.join((m, k, str(n))), '%s, %s %d' % (m, 'color' if k == 'color' else 'fixed color', n + 1), '')
                     for m, k, n in (tn.choices(model) if model else []) if (m, k, n) not in there] or \
        [('none', 'Every color is already there' if there else 'This model has no colors that can change', '')]


WITH = 'with', 'Together with the movement', 'It starts over when the actor starts another movement, and stops when the actor stands still. The game mostly does it like this'
ALONE = 'alone', 'By itself, from here on', 'It starts at this moment, whatever the actor does'


def normal(model, material, kind, number):
    """How a color is without a color animation."""
    mixer = tn.used_colors(model, material)[1]
    return [[(0, int(v), 0, 0)] for v in (mixer.color if kind == 'color' else mixer.constant)[number]]


@props
class WW_OT_color_start(CanColor, bpy.types.Operator):
    """The selected actor shows another color animation from this moment of the scene on"""
    bl_idname = 'ww.color_start'
    bl_label = 'Colors from here on'
    name = EnumProperty(name='Colors', items=color_items)
    how = EnumProperty(name='Play it', items=[WITH, ALONE])

    def invoke(self, context, event):
        o, name, _, _ = color_state(context)
        state = state_now(o, context.scene, name)
        self.how = 'alone' if state[2] is not None and state[4][0] == 2 else 'with'      # it stands still
        return context.window_manager.invoke_props_dialog(self, width=wide(context, 340))

    def go(self, context):
        o, name, step = self.now(context), chosen(context), context.scene.frame_current
        if self.name == '-':
            raise Oops('there are no color animations for this model in this .arc file. Press "New color animation" to make one')
        start_colors(context, o, name, step, self.name, self.how == 'alone')
        refresh(context.scene)
        return '%s shows %s from %.2f seconds on' % (name, self.name, step / sc.FPS)


@props
class WW_OT_color_new(CanColor, bpy.types.Operator):
    """Makes a new color animation (.brk) for the selected actor, that starts at this moment of the scene"""
    bl_idname = 'ww.color_new'
    bl_label = 'New color animation'
    title = StringProperty(name='Name', default='my_colors', description='Letters, numbers and _')
    which = EnumProperty(name='Changes', items=every_item, description='You can add more colors later')
    how = EnumProperty(name='Play it', items=[ALONE, WITH])
    seconds = FloatProperty(name='Seconds', default=1, min=.04, max=1000, description='How long it is, from this moment on')

    def invoke(self, context, event):
        o, name, _, _ = color_state(context)
        there, i = {f['name'].lower() for f in o.arc.real()}, 1
        self.title = 'my_colors'
        while self.title.lower() + '.brk' in there:
            i += 1
            self.title = 'my_colors_%d' % i
        step = context.scene.frame_current
        self.how, self.seconds = 'alone', max(context.scene.frame_end - step, 1) / sc.FPS
        return context.window_manager.invoke_props_dialog(self, width=wide(context, 340))

    def go(self, context):
        o, scene, step = self.now(context), context.scene, context.scene.frame_current
        name = color_state(context)[1]
        title = re.sub(r'\.brk$', '', self.title.strip(), flags=re.I)
        if not re.match(r'^[a-zA-Z0-9_]{1,40}$', title):
            raise Oops('the name can only have letters, numbers and _')
        brk = title + '.brk'
        if o.file(o.arc, brk) is not None:
            raise Oops('there is a %s already. Take another name, or pick it with "Colors from here on"' % brk)
        if self.which == 'none':
            raise Oops('this model has no colors that can change')
        a = actor_of(scene, name)
        model = color_model(o, a, state_now(o, scene, name))
        material, kind, number = self.which.rsplit('|', 2)
        key = material, kind, int(number)
        lines = normal(model, *key)
        # the text can only have the name of a file that is there
        alone, state = self.how == 'alone', state_now(o, scene, name)
        long = max(int(round(self.seconds * sc.FPS)), 1)
        b = cl.pack({key: lines}, long, 0)
        put_file(o, brk, b)
        fresh = NOW[o.path] = Open(o.path, scene.ww_game)
        try:
            start_colors(context, fresh, name, step, brk, alone)
        except Oops:
            os.remove(os.path.join(o.folder, 'files to add', brk))
            NOW.pop(o.path)
            raise
        start, scale, runs = run_of(fresh, name, brk, step)
        if runs:        # its time is not always at 0 here
            long = max(int(math.ceil((step + long - start) / scale)), 1)
        m = cl.Colors(cl.pack({key: lines}, min(long, 30000), 0))
        a = actor_of(scene, name)
        tn.begin(a, color_model(fresh, a, state_now(fresh, scene, name)), brk, m, b, start, scale)
        refresh(scene)
        return 'Made %s. Pick a color and press the button next to it to make a key' % brk


class WW_OT_color_off(CanColor, bpy.types.Operator):
    """The selected actor doesn't start these colors any more. The .brk file stays in the .arc, so you can use it again with "Colors from here on\""""
    bl_idname = 'ww.color_off'
    bl_label = 'Take these colors off'

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def go(self, context):
        o, scene = self.now(context), context.scene
        _, name, brk, _ = color_state(context)
        now = next((c for c in reversed(o.colors.get(name, [])) if c[0] <= scene.frame_current), None)
        if not now:
            raise Oops('this actor has no color animation at this moment')

        def change(s):
            part = s.part('actor', name)
            end = next((c[0] for c in o.colors[name] if c[0] > now[0]), None)
            for x in part.lines if part else ():
                if x[1] == 0x80 and now[0] <= x[0] and (end is None or x[0] < end):
                    x[2] = [p for p in (without(s, p) for p in x[2]) if p]
                    if not x[2]:
                        x[1] = -1
            if part:
                part.lines = [x for x in part.lines if x[1] != -1]
        change_text(context, o, change)
        a, e = tn.find(scene, brk)
        if e and not any(c[1].lower() == brk.lower() for v in o.colors.values() for c in v):
            for x in write_colors(scene, o, [e.name]) if tn.Edited(a, e).rows else ():      # what you made stays in the file
                self.report({'INFO'}, 'Kept your colors in %s' % x)
            tn.end(a, e)
        refresh(scene)
        return '%s doesn\'t start %s any more at %.2f seconds' % (name, brk, now[0] / sc.FPS)


def without(s, p):
    """A command without its colors, or None when there is nothing else in it."""
    t = ce.extra_text(p[1], s.files) or '' if p[0] == 0x81 else ''
    m = re.match(r'^(extra 1 .*?\[big(?: list)?: )([^\]]*)(\].*)$', t)
    v = m.group(2).split() if m else []
    left = [y for k in range(0, len(v), 2) if v[k] not in ('0x4', '0x7') for y in v[k:k + 2]]
    if left == v:
        return p
    return ce.command_data('actor', m.group(1) + ' '.join(left) + m.group(3), s.files) if left or m.group(1).count('[') > 1 else None


@props
class WW_OT_color_fresh(WithColors, bpy.types.Operator):
    """Reads these colors from the file again. What you changed in Blender and didn't save is lost"""
    bl_idname = 'ww.color_fresh'
    bl_label = 'Start the colors over'
    which = EnumProperty(name='Read', items=[('own', 'The last one you saved', 'If you never saved it, this is the one of the game'),
                                             ('game', 'The original of the game', 'The one in the .arc file you opened first')])

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def go(self, context):
        self.now(context)
        o, name, a, e, _ = color_edit(context)
        old, brk = os.path.join(o.folder, 'original', o.name), e.name
        b = o.file(ce.Arc(ce.read(old)) if self.which == 'game' else o.arc, brk)
        if not b:
            raise Oops('%s is your own, so the game has no original of it' % brk)
        start, scale = e.start, e.scale
        tn.end(a, e)
        tn.begin(a, color_model(o, a, state_now(o, context.scene, a['ww_name'])), brk, cl.Colors(b), b, start, scale)
        refresh(context.scene)
        return '%s is the way it was in the file again' % brk


@props
class WW_OT_color_key(WithColors, bpy.types.Operator):
    """Makes a key at this moment, so the color stays. If there is a key already and nothing changed, it takes the key away"""
    bl_idname = 'ww.color_key'
    bl_label = 'Make a color key'
    number = IntProperty(options={'HIDDEN'})
    what = StringProperty(options={'HIDDEN'})

    def go(self, context):
        self.now(context)
        scene = context.scene
        o, name, a, e, f = color_edit(context)
        if not 0 <= f <= e.length:
            raise Oops('the colors end at frame %d. Go to an earlier moment, or raise "Last color frame"' % e.length)
        x, f = tn.Edited(a, e), int(round(f))
        there, new = x.keyed(self.number, self.what, f)
        lines = x.lines(self.number, self.what)
        if there and not new:
            if any(line is None or len(line.keyframe_points) < 2 for line in lines):
                raise Oops('this is the only key of this color, so it stays')
            for line in lines:
                for k in x.keys_at(line, f):
                    line.keyframe_points.remove(k)
                line.update()
        else:
            color_key(o, name, a, e, self.number, self.what, f, scene.frame_current)
        refresh(scene)


@props
class WW_OT_color_add(WithColors, bpy.types.Operator):
    """Adds another color of the model that can change over time"""
    bl_idname = 'ww.color_add'
    bl_label = 'Add a color'
    bl_property = 'which'
    which = EnumProperty(items=left_items, name='Color')

    def go(self, context):
        self.now(context)
        if self.which == 'none':
            return
        o, name, a, e, _ = color_edit(context)
        material, kind, number = self.which.rsplit('|', 2)
        me = actor_of(context.scene, name)
        model = color_model(o, me, state_now(o, context.scene, name))
        tn.add(a, e, model, material, kind, int(number), normal(model, material, kind, int(number)))
        refresh(context.scene)


@props
class WW_OT_color_remove(WithColors, bpy.types.Operator):
    """Takes this color out of the color animation. The model shows its normal color again"""
    bl_idname = 'ww.color_remove'
    bl_label = 'Take this color out'
    number = IntProperty(options={'HIDDEN'})

    def go(self, context):
        self.now(context)
        a = color_edit(context)[2]
        tn.remove_row(a, self.number)
        refresh(context.scene)


def draw_colors(layout, context):
    """The part of the panel for the colors of the selected actor."""
    now = color_state(context)
    if not now:
        return
    o, name, brk, f = now
    b = layout.box()
    a, e = tn.find(context.scene, brk)
    r = b.row(align=True)
    r.label(text='Colors: ' + (brk or 'none at this moment'), icon='COLOR')
    if e:
        r.operator('ww.color_fresh', text='', icon='FILE_REFRESH')
    if brk:
        r.operator('ww.color_off', text='', icon='X')
    if e:
        x, open_, at = tn.Edited(a, e), False, int(round(f or 0))
        for i, t in x.rows:
            c = b.column(align=True)
            r = c.row(align=True)
            r.label(text=tn.title(t))
            r.operator('ww.color_remove', text='', icon='X', emboss=False).number = i
            if not t.rgb and not t.has_alpha:
                c.label(text='This model doesn\'t show it')
            for what in [w for w, on in (('color', t.rgb), ('alpha', t.has_alpha)) if on]:
                there, new = x.keyed(i, what, min(max(at, 0), e.length))
                r = c.row(align=True)
                r.prop(t, what, text='' if what == 'color' else 'Alpha', slider=what == 'alpha')
                k = r.operator('ww.color_key', text='', icon=('DECORATE_KEYFRAME' if there else 'DECORATE_ANIMATE') if NEW else 'SPACE2' if there else 'SPACE3')
                k.number, k.what = i, what
                open_ = open_ or new
        if open_:
            b.label(text='Press the button next to it to keep it', icon='ERROR')
        if at > e.length:
            b.label(text='The colors end at frame %d' % e.length, icon='ERROR')
        else:
            b.label(text='Color frame %d%s' % (at, '' if run_of(o, name, brk, context.scene.frame_current)[2] else ', it doesn\'t run here'))
        c = b.column(align=True)
        c.operator_menu_enum('ww.color_add', 'which', icon='ZOOMIN' if not NEW else 'ADD')
        c.prop(e, 'length')
        if any(n.lower() == brk.lower() and alone for _, n, alone in o.colors.get(name, [])):
            c.prop(e, 'loop')
    elif brk and f is None:
        b.label(text='It is not in this .arc file', icon='ERROR')
    elif brk:
        b.operator('ww.color_edit', icon='COLOR')
    c = b.column(align=True)
    c.operator('ww.color_start', icon='ACTION')
    c.operator('ww.color_new', icon='ZOOMIN' if not NEW else 'ADD')


# Blender forgets the words in a list if nobody else keeps them
LISTS = {}


def model_items(self, context):
    o = opened(context.scene)
    LISTS['model'] = v = [(f['name'],) * 2 + ('',) for f in sorted(o.arc.real(), key=lambda f: f['name']) if f['name'][-4:].lower() in ('.bdl', '.bmd')] if o else []
    return v or [('-', 'no models in this scene', '')]


def move_items(self, context):
    o = opened(context.scene)
    LISTS['move'] = v = [(f['name'],) * 2 + ('',) for f in sorted(o.arc.real(), key=lambda f: f['name']) if f['name'].lower().endswith('.bck')] if o else []
    return v or [('-', 'no movements here', '')]


def next_items(self, context):
    o, obj = opened(context.scene), context.object
    if not obj or obj.get('ww_name') != 'Link':
        return move_items(self, context)
    LISTS['link'] = v = [('%d' % i, n, '') for i, n in sorted(o.more.mine.items(), key=lambda x: x[1]) if n.endswith('.bck')] if o and o.more else []
    return v or [('-', 'the movements of Link were not found', '')]


PLAY = [('loop', 'Again and again', ''), ('hold the end', 'Once, then hold the end', ''), ('once', 'Once, then on from the start', ''), ('back and forth', 'Back and forth', '')]


@props
class WW_OT_actor(Openable, bpy.types.Operator):
    """Puts a new actor at the 3D cursor. Your own models go into the folder "files to add" first"""
    bl_idname = 'ww.actor'
    bl_label = 'New actor'
    model = EnumProperty(name='Model', items=model_items)
    movement = EnumProperty(name='Movement', items=move_items)
    play = EnumProperty(name='Play it', items=PLAY)
    speed = FloatProperty(name='Speed', default=1, min=0, max=10)
    still = BoolProperty(name='Without a movement')

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def go(self, context):
        o = self.now(context)
        if self.model == '-':
            raise Oops('there are no models in this scene. Put one into the folder "files to add" and press "Read the text again"')
        names = {p.name for p in o.scene.actors()}
        if len(names) >= 32:
            raise Oops('a scene can have only 32 actors')
        name = next('d_act%d' % i for i in range(1, 99) if 'd_act%d' % i not in names)
        cursor = context.scene.cursor.location if NEW else context.scene.cursor_location
        start = tagged(context.scene, 'start')[0]
        p = SWAP @ np.linalg.inv(matrix(start)) @ np.array(list(cursor) + [1.])
        line = 'position %.2f %.2f %.2f | turn 0 0 0 | size 1 1 1 | model %s' % (p[0], p[1], p[2], self.model)
        if not self.still and self.movement != '-':
            line += ' | movement %s | play %s | frame runs %g' % (self.movement, self.play, 30 * self.speed)
        paras = [ce.command_data('actor', x.strip(), o.files) for x in line.split('|')]

        def change(s):
            last = max([i for i, x in enumerate(s.parts) if x.kind == 'actor'] or [len(s.parts) - 1])
            s.parts.insert(last + 1, sc.Part(b'JACT', 0, name.encode() + b'\0', [(0x80, paras), (2, s.length), (0, 0)]))
        change_text(context, o, change)
        obj = make_actor(context, o, o.scene.part('actor', name), start, o.scene.length + 1)
        activate(context, obj)
        show(context.scene, context.scene.frame_current)
        return 'Made %s' % name


def start_movement(context, o, name, step, movement, play, speed):
    """Writes into the text that an actor does a movement from this step on. Link's is a number."""
    words = ['play ' + play, 'frame runs %g' % (30 * speed)]
    if name != 'Link':
        words.insert(0, 'movement ' + movement)
    paras = [ce.command_data('actor', w, o.files) for w in words]

    def change(s):
        part = s.part('actor', name)
        if part is None:
            raise Oops('"%s" is not in the text' % name)
        if step > part.end:
            raise Oops('the part of %s is over at this moment, and it only stands still from here on. Go to an earlier time' % name)
        new = list(paras)
        if name == 'Link':
            # his movement is a number in a list, together with his face and his eyes, which stay
            old = [d for at, c, d in part.commands() if c == 0x81 and at <= step and ' [medium' in (ce.extra_text(d, s.files) or '')[:18]]
            if not old:
                raise Oops('Link has no movement before this moment, so I don\'t know his face and hands. Start later')
            t = re.sub(r'(\[medium(?: list)?: )\d+', r'\g<1>' + movement, ce.extra_text(old[-1], s.files), 1)
            new = [ce.command_data('actor', 'movement 0x200', s.files), ce.command_data('actor', t, s.files)] + new
        codes = {c for c, _ in new}
        for x in part.lines:
            if x[0] == step and x[1] == 0x80:
                x[2] = [p for p in x[2] if p[0] not in codes and p[0] >> 5 not in {c >> 5 for c in codes if c > 255}]
        part.add(step, new, first=False)
    change_text(context, o, change)


@props
class WW_OT_move(Openable, bpy.types.Operator):
    """The selected actor starts another movement at this moment of the scene"""
    bl_idname = 'ww.move'
    bl_label = 'Movement from here on'
    movement = EnumProperty(name='Movement', items=next_items)
    play = EnumProperty(name='Play it', items=PLAY)
    speed = FloatProperty(name='Speed', default=1, min=0, max=10)

    @classmethod
    def poll(cls, context):
        return bool(context.scene.ww_text) and context.object is not None and context.object.get('ww_kind') == 'actor'

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def go(self, context):
        o, name, step = self.now(context), context.object['ww_name'], context.scene.frame_current
        if self.movement == '-':
            raise Oops('there are no movements to choose from')
        start_movement(context, o, name, step, self.movement, self.play, self.speed)
        show(context.scene, step)
        return '%s starts a new movement at %.2f seconds' % (name, step / sc.FPS)


@props
class WW_OT_bones(Openable, bpy.types.Operator):
    """Gives the selected actor bones you can turn, so you can change its movement or make a new one"""
    bl_idname = 'ww.bones'
    bl_label = 'Pose it yourself'
    start = EnumProperty(name='Start with', items=[('now', 'What it does now', 'The movement it does at this moment of the scene'),
                                                   ('other', 'Another movement', 'It begins at this moment of the scene'),
                                                   ('still', 'No movement', 'Only the bones. You begin at this moment of the scene')])
    movement = EnumProperty(name='Movement', items=next_items)

    @classmethod
    def poll(cls, context):
        return WW_OT_move.poll(context)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def check(self, context):
        return True         # Blender 2.79 only shows what changed in the window if this says so

    def draw(self, context):
        self.layout.prop(self, 'start')
        if self.start == 'other':
            self.layout.prop(self, 'movement')

    def go(self, context):
        o, actor, scene = self.now(context), context.object, context.scene
        name, step = actor['ww_name'], scene.frame_current
        if bones_of(scene, name):
            raise Oops('%s has bones already. To begin again, delete "%s" first' % (name, bones_of(scene, name).name))
        states = o.plays.get(name) or []
        i = max([k for k, s in enumerate(states) if s[0] <= step] or [0])
        if not states:
            raise Oops('%s has no model' % name)
        state = states[i]
        model = state[1] or next((s[1] for s in states if s[1]), None)
        first, frames, move = step, [0], None
        if self.start == 'now':
            move = o.movement(state[2], name)
            if move is None:
                raise Oops('%s does no movement at this moment. Choose "No movement" to begin from nothing' % name)
            # from where this movement began, as long as it runs in the scene, but only one round of it
            while i and states[i - 1][2] == state[2] and states[i - 1][3:] == state[3:]:
                i -= 1
            first = states[i][0]
            end = next((s[0] for s in states if s[0] > first and s[2:] != state[2:]), o.scene.part('actor', name).end + 1)
            how, speed = state[4][0], state[4][1]
            n = min(end - first, int(round(move.length / speed * sc.FPS)) + 1) if how == 3 and speed > 0 else end - first
            frames = [o.scene.frame(state, first + k, move.length) for k in range(max(min(n, scene.frame_end + 1 - first), 1))]
            if how == 3 and speed > 0 and len(frames) > 1 and frames[-1] < frames[-2]:
                frames[-1] = move.length
        elif self.start == 'other':
            m = self.movement
            move = o.movement(int(m) if name == 'Link' and m.isdigit() else m, name)
            if move is None:
                raise Oops('this movement can\'t be read')
            frames = range(move.length + 1)
        for skin in tagged(scene, 'skin'):
            if skin['ww_name'] == name and skin.parent is None:
                bpy.data.objects.remove(skin, do_unlink=True)
        arm, skeleton = make_bones(context, o, actor, model, first)
        BUSY[0] = True
        try:
            pose_keys(arm, skeleton.to_bones(move, frames, rest_of(arm))[0], first, skeleton.exact())
        finally:
            BUSY[0] = False
        bpy.ops.object.mode_set(mode='POSE')
        scene.frame_set(step)
        show(scene, step)
        return 'You can turn the bones of %s now. Its movement begins at %.2f seconds' % (name, first / sc.FPS)


@props
class WW_OT_bck(Openable, bpy.types.Operator):
    """Saves what the bones do as a movement of the game (.bck) and lets the actor use it in the scene"""
    bl_idname = 'ww.bck'
    bl_label = 'Save the movement'
    title = StringProperty(name='Name', default='my_move', description='Letters, numbers and _')
    play = EnumProperty(name='Play it', items=PLAY, default='hold the end')

    @classmethod
    def poll(cls, context):
        return bool(context.scene.ww_text) and context.object is not None and context.object.get('ww_kind') in ('bones', 'actor') and \
            bones_of(context.scene, context.object['ww_name']) is not None

    def invoke(self, context, event):
        arm = bones_of(context.scene, context.object['ww_name'])
        self.title = arm.get('ww_title') or 'my_' + (re.sub(r'\W', '', arm['ww_name'].lower()) or 'move')
        self.play = arm.get('ww_play') or 'hold the end'
        return context.window_manager.invoke_props_dialog(self)

    def go(self, context):
        o, scene = self.now(context), context.scene
        arm = bones_of(scene, context.object['ww_name'])
        name, first, last = arm['ww_name'], int(arm['ww_first']), last_frame(arm)
        title = re.sub(r'\.bck$', '', self.title.strip(), flags=re.I)
        if not re.match(r'^[a-zA-Z0-9_]{1,40}$', title):
            raise Oops('the name can only have letters, numbers and _')
        if last - first < 1:
            raise Oops('the bones have no keys after %.2f seconds. Go to a later moment, turn some bones and press I' % (first / sc.FPS))
        parts = o.models_for(name, arm['ww_model'] or None)
        if not parts or len(parts[0].model.parent) != len(json.loads(arm['ww_bones'])):
            raise Oops('the model of %s was not found, or it changed since the bones were made' % name)
        gone = [n for n in json.loads(arm['ww_bones']) if n not in arm.data.bones]
        if gone:
            raise Oops('the bone "%s" is gone. The game needs all of them, with their old names' % gone[0])
        file = title + '.bck'
        own = os.path.join(o.folder, 'files to add', file)
        number = next((i for i, n in o.more.mine.items() if n.lower() == file.lower()), None) if name == 'Link' and o.more else None
        if name == 'Link' and not (o.more and o.more.link_name and o.other(o.more.link_name[:-4])):
            raise Oops('LkD00.arc and LkD01.arc were not found. Set "Game" to a complete extracted game')
        if number is not None and number not in o.new_link or name != 'Link' and not os.path.exists(own) and o.file(o.arc, file) is not None:
            raise Oops('the game has a movement with the name %s already. Please take another name' % file)
        skeleton = bn.Skeleton(parts[0].model)
        size, turn, spot = skeleton.from_bones(read_pose(context, arm, first, last), rest_of(arm))
        try:
            data = skeleton.pack(size, turn, spot, {'loop': 2, 'hold the end': 0, 'once': 1, 'back and forth': 4}[self.play])
        except (ValueError, struct.error):
            raise Oops('this movement is too long for one file. Make two shorter ones')
        if name == 'Link':
            if len(data) > ce.LINK_ROOM:
                raise Oops('this movement needs %d KB, and the game has only %d KB for one movement of Link. Make it shorter' % (len(data) // 1024 + 1, ce.LINK_ROOM // 1024))
            safe = os.path.join(o.folder, 'original', 'Link')
            if not os.path.isdir(safe):
                os.makedirs(safe)
                ce.write(os.path.join(safe, o.more.link_name), next(ce.read(f) for f in (os.path.join(p, o.more.link_name) for p in o.places) if os.path.isfile(f)))
            if number is None:
                arc = ce.Arc(ce.read(os.path.join(safe, o.more.link_name)))
                number = max([f['id'] for f in arc.real()] + [arc.next_id - 1] + list(o.new_link)) + 1
            own = os.path.join(o.folder, 'files for Link', '%d %s' % (number, file))
        if not os.path.isdir(os.path.dirname(own)):
            os.makedirs(os.path.dirname(own))
        ce.write(own, data)
        arm['ww_title'], arm['ww_play'] = title, self.play
        # the files are read again, so the text knows the new one
        fresh = Open(o.path, scene.ww_game)
        NOW[o.path] = fresh
        start_movement(context, fresh, name, first, str(number) if name == 'Link' else file, self.play, 1)
        show(scene, scene.frame_current)
        return 'Saved %s, %.2f seconds, %d KB. "Save for the game" puts it into the .arc' % (file, (last - first) / sc.FPS, len(data) // 1024 + 1)


@props
class WW_OT_wear(Openable, bpy.types.Operator):
    """Shows or hides this. It is only to see how it looks here, the game decides itself what an actor holds"""
    bl_idname = 'ww.wear'
    bl_label = 'Show or hide'
    what = StringProperty()

    def go(self, context):
        o, scene, obj = self.now(context), context.scene, context.object
        name = obj['ww_name'] if obj else ''
        state = state_now(o, scene, name)
        things = o.things_of(name, state and state[1])
        on = not next((x[3] for x in things if x[0] == self.what), True)
        everyone = json.loads(scene.get('ww_wears', '{}'))
        mine = everyone.setdefault(scene.ww_text, {}).setdefault(name, {})
        for k, _, _, seen in things:        # only one of a kind at a time
            if on and seen and kind_of(k) == kind_of(self.what):
                mine[k] = False
        mine[self.what] = on
        scene['ww_wears'] = json.dumps(everyone, sort_keys=True)
        o, arm = opened(scene), bones_of(scene, name)
        actor = next((a for a in tagged(scene, 'actor') if a['ww_name'] == name), None)
        if arm and actor and actor.type == 'MESH':
            parts = o.models_for(name, arm['ww_model'] or None)
            if parts and len(parts[0].model.parent) == len(json.loads(arm['ww_bones'])):
                remove([x for x in tagged(scene, 'skin') if x.parent == arm])
                make_skin(context, o, actor, arm, bn.Skeleton(parts[0].model), arm['ww_model'] or None)
        show(scene, scene.frame_current)


def state_now(o, scene, name):
    states = o.plays.get(name)
    return next((s for s in reversed(states) if s[0] <= scene.frame_current), states[0]) if states else None


@props
class WW_OT_wide(bpy.types.Operator):
    """Changes the shape of the picture you see through the camera. What the game does stays the same"""
    bl_idname = 'ww.wide'
    bl_label = 'Shape of the picture'
    wide = BoolProperty()

    def execute(self, context):
        r = context.scene.render
        r.resolution_x, r.resolution_y, r.resolution_percentage = 854 if self.wide else 640, 480, 100
        r.pixel_aspect_x = r.pixel_aspect_y = 1
        return {'FINISHED'}


class WW_OT_look(Openable, bpy.types.Operator):
    """Brings your view to the selected actor, or to what the camera sees right now. Good when you got lost in the map"""
    bl_idname = 'ww.look'
    bl_label = 'Go to the scene'

    def go(self, context):
        self.now(context)
        name = chosen(context)
        # while its bones move it, the actor is hidden and its skin is there instead
        there = [x for k in ('skin', 'actor') for x in tagged(context.scene, k) if name and x['ww_name'] == name]
        there = [x for x in there if not (x.hide_viewport if NEW else x.hide)]
        go_to(context, there[0] if there else None)


def chosen(context):
    obj = context.object
    if obj and obj.get('ww_kind') in ('actor', 'bones') and (obj.select_get() if NEW else obj.select):
        return obj['ww_name']


def missing_now(scene):
    """How many characters of the open scene can't be shown."""
    try:
        o = opened(scene)
        return len(o.missing()) if o else 0
    except (Oops, OSError):
        return 0


class WW_PT_panel(bpy.types.Panel):
    bl_label = 'Cutscene editor'
    bl_idname = 'WW_PT_panel'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI' if NEW else 'TOOLS'
    bl_category = 'WW Cutscene'

    def draw(self, context):
        s, l = context.scene, self.layout
        c = l.column(align=True)
        c.operator('ww.open', icon='FILE_FOLDER' if NEW else 'FILESEL')
        l.prop(s, 'ww_game')
        if not s.ww_text:
            return
        c = l.column(align=True)
        c.label(text=os.path.basename(os.path.dirname(s.ww_text)))
        c.label(text='%.2f of %.2f seconds' % (s.frame_current / 30., s.frame_end / 30.))
        gone = missing_now(s)
        if gone:
            c.operator('ww.missing', text='%d missing: why?' % gone, icon='ERROR')
        c = l.column(align=True)
        c.label(text='Map: ' + (s.ww_map or 'not found'))
        if s.ww_others:
            c.label(text='Also in: ' + s.ww_others)
        c.operator('ww.map', icon='WORLD')
        l.operator('ww.look', text='Go to ' + (chosen(context) or 'the scene'), icon='VIEWZOOM')
        r = l.row(align=True)
        r.operator('ww.wide', text='4:3 picture').wide = False
        r.operator('ww.wide', text='16:9 picture').wide = True
        c = l.column(align=True)
        c.operator('ww.actor', icon='OUTLINER_OB_ARMATURE')
        c.operator('ww.move', icon='ACTION')
        c = l.column(align=True)
        c.operator('ww.bones', icon='POSE_HLT')
        c.prop(s.tool_settings, 'use_keyframe_insert_auto', text='Make keys by itself')
        c.operator('ww.bck', icon='EXPORT')
        obj = context.object
        o = opened(s) if obj and obj.get('ww_kind') in ('actor', 'bones') else None
        state = state_now(o, s, obj['ww_name']) if o else None
        things = o.things_of(obj['ww_name'], state and state[1]) if o else []
        if things:
            b = l.box().column(align=True)
            b.prop(s, 'ww_things', icon='TRIA_DOWN' if s.ww_things else 'TRIA_RIGHT', emboss=False)
            c = b.column_flow(columns=2, align=True)
            for k, _, _, seen in things if s.ww_things else ():
                c.operator('ww.wear', text=k, icon='HIDE_OFF' if seen and NEW else 'HIDE_ON' if NEW else 'RESTRICT_VIEW_OFF' if seen else 'RESTRICT_VIEW_ON').what = k
        try:
            draw_colors(l, context)
        except (Oops, OSError):
            pass
        l.operator('ww.again', icon='FILE_REFRESH')
        if FOLDERS.picked():
            c = l.column(align=True)
            c.label(text='Saved in:')
            c.operator('ww.folder', text=FOLDERS.title(), icon='FILE_FOLDER')
        r = l.row()
        r.scale_y = 1.6
        r.operator('ww.save', icon='FILE_TICK')


@persistent
def on_frame(scene, *_):
    if not BUSY[0] and getattr(scene, 'ww_text', ''):
        try:
            show(scene, scene.frame_current)
        except (Oops, OSError):
            pass


@persistent
def on_colors(scene, *_):
    """After Blender moved the colors in the panel along with their keys."""
    if not BUSY[0] and getattr(scene, 'ww_text', '') and tn.actors(scene):
        try:
            swatches(scene)
        except (Oops, OSError):
            pass


@persistent
def on_change(*_):
    """When you move a color key, undo something or pick another actor, you see it right away."""
    scene = bpy.context.scene
    if BUSY[0] or tn.BUSY or not scene or not getattr(scene, 'ww_text', ''):
        return
    there = tn.actors(scene)
    if not there and not tn.SEEN:
        return
    new, old = {a.name: tn.values(a) for a in there}, tn.SEEN.get('keys')
    who, before = chosen(bpy.context), tn.SEEN.get('who')
    if (new, who) == (old, before):
        return
    try:
        if {k: v[::2] for k, v in new.items()} != {k: v[::2] for k, v in (old or {}).items()} or who != before:
            swatches(scene)
            show(scene, scene.frame_current)
        else:
            show(scene, scene.frame_current, True)
    except (Oops, OSError):
        pass
    tn.SEEN.clear()
    if there:
        tn.SEEN.update(keys={a.name: tn.values(a) for a in there}, who=who)


def longer(context):
    try:
        show(context.scene, context.scene.frame_current)
    except (Oops, OSError):
        pass


def changes():
    return bpy.app.handlers.depsgraph_update_post if NEW else bpy.app.handlers.scene_update_post


def frames():
    """Blender 2.79 only shows new shapes while it plays if it gets them before it goes to the next frame."""
    return bpy.app.handlers.frame_change_post if NEW else bpy.app.handlers.frame_change_pre


@persistent
def on_load(*_):
    pt.LAST.clear()
    NOW.clear()
    tn.SEEN.clear()


PROMPT = folders.prompts({'WW_OT_backup': 'Choosing backup folder', 'WW_OT_folder': 'Choosing the folder for your cutscene files', 'WW_OT_game': 'Choosing a complete game'})
CLASSES = [tn.Tint, tn.Edit, WW_OT_folder, WW_OT_open, WW_OT_missing, WW_OT_game, WW_OT_backup, WW_OT_now, WW_OT_wait, WW_OT_sure, WW_OT_answer, WW_OT_nothing, WW_OT_write, WW_OT_again, WW_OT_save, WW_OT_map, WW_OT_actor, WW_OT_move, WW_OT_bones, WW_OT_bck, WW_OT_wear, WW_OT_color_edit, WW_OT_color_start, WW_OT_color_new, WW_OT_color_off, WW_OT_color_fresh, WW_OT_color_key, WW_OT_color_add, WW_OT_color_remove, WW_OT_wide, WW_OT_look, WW_PT_panel]


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    for t in folders.file_window_tops():
        t.prepend(PROMPT)
    s = bpy.types.Scene
    s.ww_text = StringProperty(options={'HIDDEN'})
    s.ww_base = StringProperty(options={'HIDDEN'})
    s.ww_length = StringProperty(options={'HIDDEN'})
    s.ww_game = StringProperty(name='Game', subtype='DIR_PATH', description='A complete extracted game. Your own files always come first, and only the characters '
                               'and maps that are missing there come from this one. It is the same for all your cutscenes',
                               get=lambda self: FOLDERS.remembered()['game'],
                               set=lambda self, path: FOLDERS.remember(game=os.path.abspath(bpy.path.abspath(path)) if path else ''))
    s.ww_map = StringProperty(options={'HIDDEN'})
    s.ww_others = StringProperty(options={'HIDDEN'})
    s.ww_things = BoolProperty(name='What it wears and holds', default=True, description='Opens or closes this list')
    bpy.types.Object.ww_tints = CollectionProperty(type=tn.Tint)
    bpy.types.Object.ww_colors = CollectionProperty(type=tn.Edit)
    tn.CALLS.update(picked=picked, longer=longer)
    frames().append(on_frame)
    bpy.app.handlers.frame_change_post.append(on_colors)
    changes().append(on_change)
    bpy.app.handlers.load_post.append(on_load)


def unregister():
    for t in folders.file_window_tops():
        t.remove(PROMPT)
    frames().remove(on_frame)
    bpy.app.handlers.frame_change_post.remove(on_colors)
    changes().remove(on_change)
    del bpy.types.Object.ww_tints, bpy.types.Object.ww_colors
    bpy.app.handlers.load_post.remove(on_load)
    for n in ('ww_text', 'ww_base', 'ww_length', 'ww_game', 'ww_map', 'ww_others', 'ww_things'):
        delattr(bpy.types.Scene, n)
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
