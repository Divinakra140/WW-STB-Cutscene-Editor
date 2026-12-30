# WW-STB-Cutscene-Editor, copyright (C) 2026 Divinakra
# Free software under the GNU General Public License, version 3. See the file LICENSE.
"""Shows the color movements (.brk) in Blender: the picture of a material changes while the scene plays."""
import json

import bpy
import numpy as np

from . import colors

NEW = bpy.app.version >= (2, 80)
MIXERS = {}
# what was painted the last time. Not kept in the .blend, because undo brings back everything there but not the pictures
LAST = {}
SOLID = 'ww solid'
# how strong a color has to be for its dot, in blocks of 4 by 4
DOTS = (np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) * 16 + 8)


def remember(mesh, looks):
    """looks: for every material (its picture is drawn twice to the right, below, it stops at the edge)"""
    mesh['ww_looks'] = json.dumps(looks)


def node_of(m):
    """The part of a material that holds its picture."""
    return next((n for n in m.node_tree.nodes if n.type == 'TEX_IMAGE' and n.name != SOLID), None) if m.use_nodes else None


def dotted(a):
    """Fades a picture with small dots, so you always see what is behind it."""
    more = max(1, 256 // max(a.shape[:2]))
    a = a.repeat(more, 0).repeat(more, 1).copy()
    h, w = a.shape[:2]
    a[..., 3] = np.where(a[..., 3] > DOTS[np.arange(h)[:, None] % 4, np.arange(w) % 4], 255, 0)
    return a


def show_solid(m, a, edge):
    """The solid view can only show if something is there or not. So it gets a picture of its own, that fades with small dots"""
    nodes, main = m.node_tree.nodes, node_of(m)
    n = nodes.get(SOLID)
    if n is None:
        n = nodes.new('ShaderNodeTexImage')
        n.name, n.location, n.interpolation = SOLID, (main.location[0], main.location[1] - 300), 'Closest'
        n.label = 'only for the solid view'
    n.extension = main.extension
    a = dotted(a)
    h, w = a.shape[:2]
    if n.image is None or tuple(n.image.size) != (w, h):
        n.image = bpy.data.images.new('ww solid ' + m.name, w, h, alpha=True)
    fill(n.image, a, edge)
    nodes.active = n


def show_picture(mesh, slot, im):
    """Gives a material another picture."""
    m = mesh.materials[slot]
    if NEW:
        n = node_of(m)
        if n:
            n.image = im
            m.node_tree.nodes.active = n
        return
    for s in m.texture_slots:
        if s and s.texture and s.texture.type == 'IMAGE':
            s.texture.image = im
    if mesh.uv_textures:
        for face, x in zip(mesh.polygons, mesh.uv_textures[0].data):
            if face.material_index == slot:
                x.image = im


def picture_of(mesh, slot):
    m = mesh.materials[slot] if slot < len(mesh.materials) else None
    if m is None:
        return None
    if NEW:
        n = node_of(m)
        return n.image if n else None
    return next((s.texture.image for s in m.texture_slots if s and s.texture and s.texture.type == 'IMAGE'), None)


def same_look(mesh):
    """In Blender 2.79 every mesh has its own pictures. This gives a copy of an actor the ones that its materials show now."""
    if NEW or not mesh.uv_textures:
        return
    now = [picture_of(mesh, i) for i in range(len(mesh.materials))]
    for face, x in zip(mesh.polygons, mesh.uv_textures[0].data):
        im = now[face.material_index] if face.material_index < len(now) else None
        if im and x.image != im:
            x.image = im


def see_through(m):
    """A picture that slowly fades needs more than "there or not there"."""
    if hasattr(m, 'surface_render_method'):
        m.surface_render_method = 'BLENDED'
    elif hasattr(m, 'blend_method'):
        m.blend_method = 'BLEND'
    else:
        m.game_settings.alpha_blend = 'ALPHA'


def fill(im, a, edge):
    """Puts new colors into a picture. a: rows from the top"""
    v = (a[::-1].astype(np.float32) / 255).ravel()
    if hasattr(im.pixels, 'foreach_set'):
        im.pixels.foreach_set(v)
    else:
        im.pixels = v.tolist()
        im.use_clamp_x = im.use_clamp_y = edge
    im.update()
    if not NEW:
        im.gl_free()


def paint(mesh, model, first, movement, f):
    """Gives the materials of a model the colors of this frame. first: where its materials begin, movement: None for the normal look"""
    looks = json.loads(mesh.get('ww_looks', '[]'))
    now = movement.at(f) if movement else {}
    for i, (name, info) in enumerate(model.material):
        slot = first + i
        im = picture_of(mesh, slot)
        if im is None or not info or slot >= len(looks) or not looks[slot]:
            continue
        values, old = now.get(name), im.get('ww_before')
        if not values:
            before = bpy.data.images.get(old) if old else None
            if before:
                show_picture(mesh, slot, before)
            continue
        key = repr(sorted(values.items()))
        if old and LAST.get(im.name) == key:
            continue
        kind = id(model), i
        if kind not in MIXERS or MIXERS[kind][0] is not model:
            try:
                MIXERS[kind] = model, colors.Mixer(model, i)
            except (ValueError, IndexError, colors.models.struct.error):
                MIXERS[kind] = model, None
        mixer = MIXERS[kind][1]
        if mixer is None:
            continue
        a = mixer.picture(model.picture(info), values)
        right, below, edge = looks[slot]
        for axis, double in ((1, right), (0, below)):
            if double:
                a = np.concatenate([a, a[:, ::-1] if axis else a[::-1]], axis)
        if not old:
            before = im
            before.use_fake_user = True         # it comes back when the color movement is over
            im = bpy.data.images.new('ww color ' + (name or 'material'), a.shape[1], a.shape[0], alpha=True)
            im['ww_before'] = before.name
            show_picture(mesh, slot, im)
            if mixer.clear:
                see_through(mesh.materials[slot])
        fill(im, a, edge)
        if NEW and mixer.clear:
            show_solid(mesh.materials[slot], a, edge)
        LAST[im.name] = key


def names_in(movement, model):
    """True if this color movement is made for this model."""
    mine = {n for n, _ in model.material}
    return any(n in mine for n, _, _ in movement.tracks)
