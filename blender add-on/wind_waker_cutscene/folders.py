# copyright (C) 2026 Divinakra
# Free software under the GNU General Public License, version 3. See the file LICENSE.
"""Where your files go: into a folder that you pick once, and never into the game.
Every .arc file gets its own folder in there. This file is the same in both add-ons."""
import hashlib
import json
import os
import re
import shutil
import tempfile
import time

import bpy

RECORD = 'made from.txt'
SUMS = {}


def same(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def md5(path):
    """What is in a file, as a short number. Big files are only read again when they changed."""
    if not os.path.isfile(path):
        return ''
    now = os.stat(path)
    key = path, now.st_mtime, now.st_size
    if key not in SUMS:
        with open(path, 'rb') as f:
            SUMS[key] = hashlib.md5(f.read()).hexdigest()
    return SUMS[key]


def inside_game(path):
    """If a folder is in the part of an extracted game that ends up on the disc."""
    path = os.path.abspath(path)
    if os.path.isdir(os.path.join(path, 'files', 'res')):
        return True
    while True:
        up, name = os.path.split(path)
        if name.lower() in ('files', 'sys') and os.path.isdir(os.path.join(up, 'files', 'res')) or name.lower() == 'res' and os.path.isdir(os.path.join(path, 'Object')):
            return True
        if up == path:
            return False
        path = up


def afterwards(op, **more):
    """Opens the next window as soon as the one before is really closed. Blender 2.79 can crash if both are there."""
    def go(*_):
        if go in later:
            later.remove(go)
        for window in bpy.context.window_manager.windows:
            area = next((a for a in window.screen.areas if a.type == 'VIEW_3D'), None)
            if area:
                break
        else:
            return
        where = dict(window=window, screen=window.screen, area=area, region=next(r for r in area.regions if r.type == 'WINDOW'))
        if bpy.app.version >= (3, 2, 0):
            with bpy.context.temp_override(**where):
                op('INVOKE_DEFAULT', **more)
        else:
            op(dict(bpy.context.copy(), **where), 'INVOKE_DEFAULT', **more)
    later = []
    if bpy.app.background:      # there are no windows
        return
    if bpy.app.version >= (2, 80, 0):
        bpy.app.timers.register(go, first_interval=.1)
    else:
        later = bpy.app.handlers.scene_update_post
        later.append(go)


WINDOW = {'open': False, 'answered': False, 'next': None, 'number': 0}


def open_window(op, context, width, wait, must=False, field=False):
    """A window without Blender's own OK button, because its words can't change. Every window of this kind has its own buttons.
    wait: the operator that keeps it open, must: only its own buttons and Esc close it, field: there is a text field at the top."""
    WINDOW.update(open=True, answered=False, next=None, number=WINDOW['number'] + 1, since=time.time(), rect=None, other=None,
                  must=must, field=field, held=False, typing=False)
    out = context.window_manager.invoke_popup(op, width=width)
    wait('INVOKE_DEFAULT')
    return out


def measured():
    """Where Blender is drawing right now, in pixels of its window: (x, y, width, height)"""
    if bpy.app.version < (2, 80, 0):
        import bgl
        b = bgl.Buffer(bgl.GL_INT, 4)
        bgl.glGetIntegerv(bgl.GL_VIEWPORT, b)
        return tuple(b.to_list())
    r = getattr(bpy.context, 'region_popup', None)
    return (r.x, r.y, r.width, r.height) if r and r.width > 1 else None


def look(self):
    """Blender asks for this number while it draws the window, and that is the only moment that tells where the window is."""
    r = measured()
    if r and r != WINDOW.get('other'):
        WINDOW['rect'] = r
    return 0


def draw_place(layout, op):
    """A tiny dark dot in the lower left corner, only there for look()."""
    WINDOW['other'] = measured() if bpy.app.version < (2, 80, 0) else None      # that is still another part of Blender
    row = layout.split(**{'percentage' if bpy.app.version < (2, 80, 0) else 'factor': .01})
    row.scale_y = .1
    row.prop(op, 'place', text='', slider=True)


class Wait:
    """Blender closes these windows as soon as the mouse leaves them. This gets every event first, and keeps those away that
    would close the window. If Blender doesn't tell where the window is, everything goes on as usual."""
    bl_label = 'Waits for your answer'
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        self.number = WINDOW['number']
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        w = WINDOW
        if not w['open'] or w['answered'] or w['number'] != self.number:
            return {'FINISHED', 'PASS_THROUGH'}
        go, stop = {'PASS_THROUGH'}, {'RUNNING_MODAL'}
        button = event.type in ('LEFTMOUSE', 'RIGHTMOUSE', 'MIDDLEMOUSE')
        press = button and event.value in ('PRESS', 'DOUBLE_CLICK')
        if press and time.time() - w['since'] < .5:
            return stop         # the second half of a double click
        if not w['rect']:
            return go if time.time() - w['since'] > .5 else stop
        x, y, width, height = w['rect']
        inside = x <= event.mouse_x <= x + width and y <= event.mouse_y <= y + height
        if press:
            w['held'] = inside
            w['typing'] = inside and w['field'] and event.mouse_y > y + height - width * .13
        elif button and event.value == 'RELEASE' and w['held']:
            w['held'] = False
            return go
        if inside or w['held'] or event.type == 'ESC' or press and not w['must']:
            return go
        if w['typing'] and not button and event.type not in ('MOUSEMOVE', 'INBETWEEN_MOUSEMOVE') and not event.type.startswith('TIMER'):
            w['typing'] = event.type not in ('RET', 'NUMPAD_ENTER', 'TAB')
            return go
        return stop


def close_window(context, op=None, **more):
    """Closes such a window, because Blender leaves it open after a click. What comes next waits until it is really gone:
    Blender 2.79 would close the next window together with this one."""
    if not WINDOW['open']:
        if op:
            afterwards(op, **more)
        return
    WINDOW.update(answered=True, next=(op, more) if op else None)
    context.window.screen = context.window.screen


def went_away(nothing):
    """The window is gone. Esc closes it too, and then this says that nothing was saved."""
    answered, now = WINDOW['answered'], WINDOW['next']
    WINDOW.update(open=False, answered=False, next=None)
    if now:
        afterwards(now[0], **now[1])
    elif not answered:
        afterwards(nothing)


def main_button(layout, now, text, then):
    c = layout.column()
    c.scale_y = 1.3
    c.operator(now, text=text).then = json.dumps(then)


def prompts(texts):
    """Says at the top of Blender's file window what you are choosing there. texts: {name of the button's class: words}"""
    def draw(self, context):
        op = getattr(context.space_data, 'active_operator', None)
        if op and op.bl_idname in texts:
            self.layout.label(text=texts[op.bl_idname], icon='FILE_FOLDER')
    return draw


def draw_sure(layout, op, answer, then):
    b = layout.box().column()
    b.label(text='Are you sure?', icon='QUESTION')
    b.label(text='This is the most destructive action possible in this toolkit,')
    b.label(text='but it is also the fastest and cleanest.')
    b.label(text='I want to make sure this was intended and not a slip of the mouse.')
    c = layout.column()
    c.scale_y = 1.3
    for yes, text in ((False, 'No, I did not mean to press this'), (True, 'Yes, I am sure')):
        o = c.operator(answer, text=text)
        o.yes, o.then = yes, then
    draw_place(layout, op)


def draw_backup(layout, op):
    """A box that you can also see well when it's off."""
    layout.prop(op, 'backup', toggle=True, icon='CHECKBOX_HLT' if op.backup else 'CHECKBOX_DEHLT')


def show_path(layout, path, wide=56):
    """The name of a folder, in more than one line if it's long."""
    line = ''
    for part in re.findall(r'[^\\/]*[\\/]+|[^\\/]+$', path):
        if line and len(line + part) > wide:
            layout.label(text=line)
            line = ''
        line += part
    layout.label(text=line)


class Folders:
    """ending: how the folder of one .arc file ends, settings: the file that remembers your choice,
    record: the folder inside of it for the note that says which file it belongs to."""

    def __init__(self, ending, settings, record, oops):
        self.ending, self.settings, self.record, self.oops = ending, settings, record, oops

    def file(self):
        return os.path.join(bpy.utils.user_resource('CONFIG'), self.settings)

    def remembered(self):
        """folders: the ones you picked, moved: where the folders went that were not saved yet, game: a complete extracted game"""
        out = {'folders': [], 'moved': {}, 'game': ''}
        try:
            with open(self.file(), 'rb') as f:
                out.update(json.loads(f.read().decode('utf-8')))
        except (OSError, ValueError, TypeError):
            pass
        return out

    def remember(self, **new):
        if not os.path.isdir(os.path.dirname(self.file())):
            os.makedirs(os.path.dirname(self.file()))
        self.write(self.file(), json.dumps(dict(self.remembered(), **new), indent=1))

    def picked(self):
        """The folder you picked, and then the ones from before, because older work can still be in there."""
        return self.remembered()['folders']

    def now(self):
        """The folder for everything new, or None if you have to pick one."""
        p = self.picked()[:1]
        return p[0] if p and os.path.isdir(p[0]) else None

    def lost(self):
        """The folder you picked, if it isn't there right now."""
        p = self.picked()[:1]
        return p[0] if p and not os.path.isdir(p[0]) else None

    def title(self):
        """What the panel says about it."""
        p = self.now() or self.lost() or ''
        return (os.path.basename(p) or p) + ('' if self.now() else ' (not there)')

    def pick(self, path):
        path = os.path.abspath(path)
        if not os.path.isdir(path):
            raise self.oops('this folder isn\'t there: %s' % path)
        if inside_game(path):
            raise self.oops('this folder is inside of your extracted game, so your files would end up on the disc. Please pick another one, for example in Documents')
        try:
            tempfile.TemporaryFile(dir=path).close()
        except OSError:
            raise self.oops('nothing can be saved in this folder. Please pick another one: %s' % path)
        self.remember(folders=[path] + [p for p in self.picked() if not same(p, path)])

    @staticmethod
    def write(path, text):
        with open(path + '.part', 'wb') as f:
            f.write(text.encode('utf-8'))
        os.replace(path + '.part', path)

    def source(self, folder):
        """The file a folder belongs to, and what was in it the last time: (path or None, number)"""
        try:
            with open(os.path.join(folder, self.record, RECORD), 'rb') as f:
                lines = [x.strip('\r') for x in f.read().decode('utf-8').split('\n') if x.strip()]
            return lines[1], lines[2] if len(lines) > 2 else ''
        except (OSError, ValueError, IndexError):
            return None, ''

    def beside(self, path):
        """Where the folder was in older versions: next to the file."""
        return os.path.splitext(path)[0] + self.ending

    def find(self, path):
        """The folder that belongs to this file, or None. Two games can both have a Link.arc, so the name is not enough."""
        base, mine, moved = os.path.basename(self.beside(path)), [], []
        for root in self.picked():
            try:
                names = sorted(os.listdir(root))
            except OSError:
                continue
            for n in names:
                folder = os.path.join(root, n)
                if not re.match(re.escape(base) + r'( \d+)?$', n, re.I) or not os.path.isdir(folder):
                    continue
                source, was = self.source(folder)
                if source and same(source, path):
                    mine.append((os.stat(os.path.join(folder, self.record, RECORD)).st_mtime, folder))
                    continue
                # the game was moved to another place, or you put a folder from an older version in here
                if source is None and n.lower() == base.lower() or source and not os.path.isfile(source) and was and was == md5(path):
                    moved.append(folder)
        if mine:
            return max(mine)[1]     # the one that was used last
        return self.beside(path) if os.path.isdir(self.beside(path)) else moved[0] if moved else None

    def place(self, path):
        """The folder for this file. If there is none yet, where it will be, or None if you have to pick a folder first."""
        folder, root = self.find(path), self.now()
        return folder or root and self.free(path, root)

    def free(self, path, root):
        """A folder for this file that isn't there yet."""
        base, i = os.path.basename(self.beside(path)), 1
        while os.path.exists(os.path.join(root, base + (' %d' % i if i > 1 else ''))):
            i += 1
        return os.path.join(root, base + (' %d' % i if i > 1 else ''))

    # what is open but was never saved stays with the settings of Blender, so nobody has to pick a folder only to look at something

    def waiting_room(self):
        return os.path.splitext(self.file())[0] + ' not saved yet'

    def waits(self, folder):
        return same(os.path.dirname(folder), self.waiting_room())

    def waiting(self, path):
        """The folder of a file that was never saved: (where it is or will be, if it's there)"""
        root = self.waiting_room()
        for n in sorted(os.listdir(root)) if os.path.isdir(root) else []:
            source = self.source(os.path.join(root, n))[0]
            if source and same(source, path):
                return os.path.join(root, n), True
        return self.free(path, root), False

    def settle(self, folder):
        """Moves such a folder to the place you picked. Gives where it is now."""
        source = self.source(folder)[0]
        new = self.free(source, self.now())
        try:
            shutil.copytree(folder, new)
        except (OSError, shutil.Error):
            shutil.rmtree(new, ignore_errors=True)
            raise self.oops('your files could not be saved in %s. Is there enough space?' % self.now())
        self.note(source, new)
        self.remember(moved=dict(self.remembered()['moved'], **{folder: new}))
        shutil.rmtree(folder, ignore_errors=True)
        return new

    def now_at(self, path):
        """Where a file is, if its folder was moved like that. After an undo or in an older .blend file it still has the old place."""
        if path and not os.path.isfile(path):
            for old, new in self.remembered()['moved'].items():
                if same(old, os.path.dirname(path)):
                    return os.path.join(new, os.path.basename(path))
        return path

    def note(self, path, folder):
        """Writes down which file this folder belongs to."""
        if same(folder, self.beside(path)):
            return
        there = os.path.join(folder, self.record)
        if not os.path.isdir(there):
            os.makedirs(there)
        self.write(os.path.join(there, RECORD), 'This folder belongs to the file below. The add-on needs this note, so please don\'t change it.\n\n%s\n%s\n' % (os.path.abspath(path), md5(path)))


def file_window_tops():
    """Where the words can stand in the file window: newer Blenders have a bar with the folder at the top, 2.79 has the header."""
    return [t for t in (getattr(bpy.types, n, None) for n in ('FILEBROWSER_PT_directory_path', 'FILEBROWSER_HT_header')) if t][:1]
