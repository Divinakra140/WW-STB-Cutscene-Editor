#!/usr/bin/env python3
# WW-STB-Cutscene-Editor, copyright (C) 2026 Divinakra
# Free software under the GNU General Public License, version 3. See the file LICENSE.
"""Wind Waker cutscene editor: turns the .stb cutscenes of the game into plain text and back.

    python3 cutscene_editor.py Demo43.arc          makes a folder "Demo43 cutscene" with the text
    python3 cutscene_editor.py "Demo43 cutscene"   makes the new Demo43.arc out of that folder
    python3 cutscene_editor.py scene.stb           makes scene.txt
    python3 cutscene_editor.py scene.txt           makes the new scene.stb

It needs nothing but Python 3.6 or newer. The meaning of the numbers comes from the Wind Waker
decompilation (JSystem/JStudio, d_demo.cpp, d_a_demo00.cpp, d_a_player_dproc.inc).
"""
import os
import re
import struct
import sys

FPS = 30            # the game counts cutscenes in 30 steps a second
get = struct.unpack_from


LINK_ROOM = 0xb400        # bytes the game has for one movement of Link


class Oops(Exception):
    """Something the person using the tool can fix."""


# ---------------------------------------------------------------------------- the words

# number of the command: (word, how many values, f = numbers with a point, i = whole numbers,
#                         m = play mode, file = a file of the .arc, sound, particle, text, name)
PLACE = {9: ('position x', 1, 'f'), 10: ('position y', 1, 'f'), 11: ('position z', 1, 'f'), 12: ('position', 3, 'f'),
         13: ('turn x', 1, 'f'), 14: ('turn y', 1, 'f'), 15: ('turn z', 1, 'f'), 16: ('turn', 3, 'f'),
         17: ('size x', 1, 'f'), 18: ('size y', 1, 'f'), 19: ('size z', 1, 'f'), 20: ('size', 3, 'f')}
POINT = {21: ('position x', 1, 'f'), 22: ('position y', 1, 'f'), 23: ('position z', 1, 'f'), 24: ('position', 3, 'f')}
ATTACH = {48: ('attach to', 0, 'name'), 49: ('attach to bone', 0, 'name'), 50: ('attached', 1, 'i')}


def join(*tables):
    return {k: v for t in tables for k, v in t.items()}


WORDS = {
    'actor': join(PLACE, ATTACH, {
        51: ('connect to', 0, 'name'), 52: ('connect to bone', 0, 'name'), 53: ('connected', 1, 'i'),
        57: ('model', 1, 'file'), 58: ('movement', 1, 'file'), 59: ('frame', 1, 'f'), 67: ('play', 1, 'm'),
        75: ('texture frame', 1, 'f'), 76: ('texture movement', 1, 'file'), 78: ('texture play', 1, 'm')}),
    'camera': join(POINT, ATTACH, {
        25: ('look at x', 1, 'f'), 26: ('look at y', 1, 'f'), 27: ('look at z', 1, 'f'), 28: ('look at', 3, 'f'),
        38: ('roll', 1, 'f'), 39: ('view angle', 1, 'f'), 40: ('near', 1, 'f'), 41: ('far', 1, 'f'),
        42: ('near and far', 2, 'f')}),
    'sound': join(POINT, {
        46: ('fade in', 1, 'f'), 47: ('fade out', 1, 'f'), 56: ('in one place', 1, 'i'), 60: ('sound', 1, 'sound'),
        61: ('volume', 1, 'f'), 62: ('left right', 1, 'f'), 63: ('pitch', 1, 'f'), 64: ('tempo', 1, 'f'),
        65: ('echo', 1, 'f')}),
    'particle': join(PLACE, ATTACH, {
        29: ('red', 1, 'f'), 30: ('green', 1, 'f'), 31: ('blue', 1, 'f'), 32: ('alpha', 1, 'f'),
        33: ('color', 3, 'f'), 34: ('color and alpha', 4, 'f'), 46: ('fade in', 1, 'f'), 47: ('fade out', 1, 'f'),
        68: ('particle', 1, 'particle'), 73: ('second color', 3, 'f'), 74: ('second color and alpha', 4, 'f')}),
    'text': {66: ('text', 1, 'text')},
    'control': {}, 'light': {}, 'ambient light': {}, 'fog': {},
}
BLOCKS = {b'JACT': 'actor', b'JCMR': 'camera', b'JSND': 'sound', b'JPTC': 'particle', b'JMSG': 'text',
          b'\xff\xff\xff\xff': 'control', b'JLIT': 'light', b'JABL': 'ambient light', b'JFOG': 'fog'}
PLAY = {0: 'once', 1: 'loop', 2: 'back and forth', 3: 'hold the end'}
OUTSIDE = {0: 'go on', 1: 'repeat', 2: 'back and forth', 3: 'hold'}
STYLES = {None: 'steps', 1: 'straight', 2: 'soft', 3: 'smooth'}
SIZES = {1: 'b', 2: 'h', 3: 'i'}
MIX = {1: 'raw', 2: 'choose', 3: 'shift', 4: 'add', 5: 'subtract', 6: 'multiply', 7: 'divide'}
BACK = {k: {w[0]: (c, w[1], w[2]) for c, w in t.items()} for k, t in WORDS.items()}
BLOCK_CODE = {v: k for k, v in BLOCKS.items()}

EXTRA_NOTES = {4: 'switches on a story flag', 5: 'gives an item', 6: 'black and white, speed', 7: 'makes the controller rumble',
               9: 'fades with black', 10: 'fades with white'}
EXTRA_LIST = {0: 'face', 1: 'texture movement', 2: 'light', 4: 'color movement', 5: 'shadow',
              6: 'texture movement', 7: 'color movement'}


def read_names():
    names = {'sound': {}, 'particle': {}}
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'names.txt')
    if os.path.exists(path):
        with open(path, encoding='ascii') as f:
            for line in f:
                kind, name, value = line.split()
                names[kind][int(value, 16)] = name
    # demo particles carry an extra bit in front of their number
    names['particle'] = {k | 0x10000: v for k, v in names['particle'].items()}
    return names


NAMES = read_names()
VALUES = {k: {n: v for v, n in t.items()} for k, t in NAMES.items()}


def pad4(n):
    return n + 3 & ~3


def number(x):
    """The shortest way to write a number that gives exactly the same number back."""
    raw = struct.pack('>f', x)
    if x != x or x in (float('inf'), float('-inf')):
        return 'bits:' + raw.hex()
    for digits in range(1, 10):
        s = '%.*g' % (digits, x)
        if struct.pack('>f', float(s)) == raw:
            break
    if 'e' in s:
        long = '%.*f' % (digits - 1 - int(s.split('e')[1]) if int(s.split('e')[1]) < digits else 0, x)
        if len(long) < 14 and struct.pack('>f', float(long)) == raw:
            s = long
    return s


def read_number(s):
    if s.startswith('bits:'):
        try:
            return struct.unpack('>f', bytes.fromhex(s[5:]))[0]
        except (ValueError, struct.error):
            raise Oops('"%s" is not a number' % s)
    try:
        return float(s)
    except ValueError:
        raise Oops('"%s" is not a number' % s)


def pack_float(x):
    try:
        return struct.pack('>f', x)
    except OverflowError:
        raise Oops('the number %g is too big' % x)


def whole(s, top=0xffffffff, low=0):
    try:
        v = int(s, 0)
    except ValueError:
        raise Oops('"%s" is not a whole number' % s)
    if not low <= v <= top:
        raise Oops('%s has to be between %d and %d' % (s, low, top))
    return v


# ---------------------------------------------------------------------------- .arc files

def unpack_yaz0(b):
    if b[:4] != b'Yaz0':
        return b
    size, out, i = get('>I', b, 4)[0], bytearray(), 16
    while len(out) < size:
        code = b[i]
        i += 1
        if code == 255:
            out += b[i:i + 8]
            i += 8
            continue
        for k in range(8):
            if len(out) >= size:
                break
            if code & 128 >> k:
                out.append(b[i])
                i += 1
                continue
            back = ((b[i] & 15) << 8 | b[i + 1]) + 1
            n = b[i] >> 4
            i += 2
            if n:
                n += 2
            else:
                n = b[i] + 18
                i += 1
            at = len(out) - back
            if back >= n:
                out += out[at:at + n]
            else:
                out += (out[at:] * (n // back + 1))[:n]
    return bytes(out[:size])


class Arc:
    """A RARC file. Writing it without a change gives the same file again."""

    def __init__(self, b):
        b = unpack_yaz0(b)
        if b[:4] != b'RARC':
            raise Oops("this is not an .arc file of the game")
        self.head = list(get('>8I', b, 0))
        info = list(get('>6IHBB', b, 32))
        nodes, node_at, files, file_at, text_size, text_at, self.next_id, self.same, self.rest = info
        data = self.head[3] + 32
        if not text_size:       # some tools for maps don't write it
            text_size = data - 32 - text_at
        self.text = bytearray(b[32 + text_at:32 + text_at + text_size])
        self.nodes = [list(get('>4sIHHI', b, 32 + node_at + 16 * i)) for i in range(nodes)]
        self.files = []
        for i in range(files):
            fid, hsh, kind, at, size, zero = get('>HHIIII', b, 32 + file_at + 20 * i)
            f = dict(id=fid, hash=hsh, attr=kind >> 24, name_at=kind & 0xffffff, at=at, size=size, zero=zero)
            f['name'] = self.string(f['name_at'])
            f['data'] = None if f['attr'] & 2 else b[data + at:data + at + size]
            self.files.append(f)

    def string(self, at):
        return bytes(self.text[at:]).split(b'\0')[0].decode('latin1')      # some tools leave out the last zero

    def real(self):
        return [f for f in self.files if f['data'] is not None]

    def add_string(self, s):
        while self.text and self.text[-1:] == b'\0' and self.text[-2:-1] == b'\0':
            self.text.pop()
        at = len(self.text)
        self.text += s.encode('latin1') + b'\0'
        return at

    @staticmethod
    def hash(s):
        h = 0
        for c in s.encode('latin1'):
            h = h * 3 + c & 0xffff
        return h

    def entry(self, name, **more):
        f = dict(id=0xffff, hash=self.hash(name), attr=2, name_at=0, at=0, size=16, zero=0, name=name, data=None)
        f.update(more)
        return f

    def insert(self, node, f):
        """Puts a file into a folder, in front of the entries "." and ".."."""
        first, count = node[4], node[3]
        at = first + count
        while at > first and self.files[at - 1]['name'] in ('.', '..'):
            at -= 1
        self.files.insert(at, f)
        node[3] += 1
        for n in self.nodes:
            if n is not node and n[4] >= at:
                n[4] += 1

    def put(self, name, data, number=None):
        """Replaces a file, or adds it to the folder for its kind. Says what it did."""
        # two marks say if a file is packed, and they have to fit
        packed = 0x84 if data[:4] == b'Yaz0' else 0
        for f in self.real():
            if f['name'].lower() == name.lower():
                f['data'], f['attr'] = data, f['attr'] & ~0x84 | packed
                return 'replaced', f['id']
        kind = os.path.splitext(name)[1][1:].lower()
        if not 1 <= len(kind) <= 4 or not re.match(r'^[a-zA-Z0-9_]+\.\w+$', name):
            raise Oops('"%s" can\'t go into an .arc: use a name like my_walk.bck, with letters, numbers and _' % name)
        node = next((n for n in self.nodes[1:] if any(f['data'] is not None and f['name'].lower().endswith('.' + kind)
                                                      for f in self.files[n[4]:n[4] + n[3]])), None)
        if node is None:
            # a new folder, called like the ones the game has for this kind
            kind = {'bck': 'bcks', 'bdl': 'bdlm', 'bmd': 'bmdm'}.get(kind, kind)
            at = self.add_string(kind)
            self.nodes.append([kind.upper().ljust(4).encode(), at, self.hash(kind), 2, len(self.files)])
            dots = [f for f in self.files if f['name'] in ('.', '..')]
            here = next((f['name_at'] for f in dots if f['name'] == '.'), None)
            up = next((f['name_at'] for f in dots if f['name'] == '..'), None)
            here = self.add_string('.') if here is None else here
            up = self.add_string('..') if up is None else up
            self.files += [self.entry('.', name_at=here, at=len(self.nodes) - 1), self.entry('..', name_at=up, at=0)]
            node = self.nodes[-1]
            self.insert(self.nodes[0], self.entry(kind, name_at=at, at=len(self.nodes) - 1))
        new_id = max([f['id'] for f in self.real()] + [self.next_id - 1]) + 1 if number is None else number
        if any(f['id'] == new_id for f in self.real()):
            raise Oops('the number %d of "%s" is already taken' % (new_id, name))
        like = next((f['attr'] for f in self.real()), 0x11) & ~0x84 | packed
        self.insert(node, self.entry(name, id=new_id, attr=like, name_at=self.add_string(name), at=None, data=data))
        self.next_id, self.same = max(self.next_id, new_id + 1), 0
        return 'added', new_id

    def build(self):
        while len(self.text) % 32:
            self.text.append(0)
        node_at = 32
        file_at = node_at + (16 * len(self.nodes) + 31 & ~31)
        text_at = file_at + (20 * len(self.files) + 31 & ~31)
        data_at = text_at + len(self.text)
        data = bytearray()
        for f in sorted(self.real(), key=lambda f: 1 << 40 if f['at'] is None else f['at']):
            f['new_at'], f['size'] = len(data), len(f['data'])
            data += f['data'] + b'\0' * (-len(f['data']) % 32)
        out = bytearray(data_at)
        struct.pack_into('>6IHBB', out, 0, len(self.nodes), node_at, len(self.files), file_at, len(self.text), text_at,
                         self.next_id, self.same, self.rest)
        for i, n in enumerate(self.nodes):
            struct.pack_into('>4sIHHI', out, node_at + 16 * i, *n)
        for i, f in enumerate(self.files):
            struct.pack_into('>HHIIII', out, file_at + 20 * i, f['id'], f['hash'], f['attr'] << 24 | f['name_at'],
                             f['at'] if f['data'] is None else f['new_at'], f['size'], f['zero'])
        out[text_at:data_at] = self.text
        head = self.head[:]
        head[1], head[3] = 32 + data_at + len(data), data_at
        for i in (4, 5, 6):        # the size again, in the box for the kind of memory
            if head[i]:
                head[i] = len(data)
        return struct.pack('>8I', *head) + bytes(out) + bytes(data)


class Files:
    """The names of the files a scene can use, by their number."""

    def __init__(self, arc=None):
        self.by_id, self.by_name = {}, {}
        for f in arc.real() if arc else []:
            self.by_id[f['id']] = f['name']
            self.by_name.setdefault(f['name'].lower(), []).append(f['id'])

    def name(self, v):
        n = self.by_id.get(v & 0xffff) if v >> 16 == 1 else None
        return n if n and len(self.by_name[n.lower()]) == 1 and not re.search(r'[\s|\[\]#]', n) else '0x%X' % v

    def value(self, s):
        ids = self.by_name.get(s.lower())
        if ids and len(ids) == 1:
            return 0x10000 | ids[0]
        if re.match(r'^(0x[0-9a-f]+|\d+)$', s, re.I):
            return whole(s)
        if not self.by_id:
            raise Oops('"%s": file names only work when the text is in the folder made from an .arc' % s)
        raise Oops('there is no file "%s" in the .arc%s' % (s, near(s.lower(), self.by_name)))


def near(word, choices):
    import difflib
    m = difflib.get_close_matches(word, list(choices), 1, .6)
    return ', did you mean "%s"?' % m[0] if m else ''


# ---------------------------------------------------------------------------- .stb to pieces and back

def paragraphs(b, p, end):
    while p < end:
        size, kind = get('>HH', b, p)
        p += 4
        if size & 0x8000:
            size, kind = get('>II', b, p - 4)
            size &= 0x7fffffff
            p += 4
        if p + size > end:
            raise Oops('the file is damaged')
        yield kind, b[p:p + size]
        p += pad4(size)


def paragraph(kind, data):
    if len(data) > 0x7fff or kind > 0xffff:
        head = struct.pack('>II', len(data) | 0x80000000, kind)
    else:
        head = struct.pack('>HH', len(data), kind)
    return head + data + b'\0' * (-len(data) % 4)


def parse(b):
    """Gives (version, curves or None, objects). An object is (type, flag, name, steps)."""
    if b[:4] != b'STB\0' or len(b) < 32:
        raise Oops('this is not an .stb file of the game')
    count, version = get('>I', b, 12)[0], (get('>H', b, 6)[0], get('>H', b, 30)[0])
    p, curves, objects = 32, None, []
    for _ in range(count):
        size, kind = get('>I4s', b, p)
        end = p + size
        if size < 12 or end > len(b):
            raise Oops('the file is damaged')
        if kind == b'JFVB':
            curves, q = [], p + 24
            for _ in range(get('>I', b, p + 20)[0]):
                n, t, id_size = get('>IHH', b, q)
                curves.append((t, bytes(b[q + 8:q + 8 + id_size]), [x for x in paragraphs(b, q + 8 + pad4(id_size), q + n)]))
                q += n
        else:
            flag, id_size = get('>HH', b, p + 8)
            q, steps = p + 12 + pad4(id_size), []
            while q < end:
                w = get('>I', b, q)[0]
                q += 4
                t, v = w >> 24, w & 0xffffff
                if t & 0x80:
                    steps.append((t, list(paragraphs(b, q, q + v))))
                    q += v
                else:
                    steps.append((t, v))
                    if t == 0:
                        break
            objects.append((kind, flag, bytes(b[p + 12:p + 12 + id_size]), steps))
        p = end
    return version, curves, objects


def build(version, curves, objects):
    out = bytearray()
    if curves is not None:
        body = bytearray()
        for t, name, paras in curves:
            c = name + b'\0' * (-len(name) % 4) + b''.join(paragraph(*x) for x in paras)
            body += struct.pack('>IHH', 8 + len(c), t, len(name)) + c
        out += struct.pack('>I4s4sHHII', 24 + len(body), b'JFVB', b'FVB\0', 0xfeff, 0x100, 16 + len(body), len(curves)) + body
    for kind, flag, name, steps in objects:
        body = bytearray(struct.pack('>HH', flag, len(name)) + name + b'\0' * (-len(name) % 4))
        for t, v in steps:
            if t & 0x80:
                c = b''.join(paragraph(*x) for x in v)
                if len(c) > 0xffffff:
                    raise Oops('one line is too long')
                body += struct.pack('>I', t << 24 | len(c)) + c
            else:
                body += struct.pack('>I', t << 24 | v)
        out += struct.pack('>I4s', 8 + len(body), kind) + body
    head = struct.pack('>4sHHII8s6xH', b'STB\0', 0xfeff, version[0], 32 + len(out), len(objects) + (curves is not None), b'jstudio', version[1])
    return head + bytes(out)


# ---------------------------------------------------------------------------- pieces to text

def extra_text(d, files):
    """The list of values for an actor. Every list says how big its numbers are."""
    size = get('>HH', d)
    if size != (0, 4) or len(d) < 8:
        return None
    lists, p = [], 8
    while p < len(d) and d[p]:
        code, n = d[p], 1
        p += 1
        kind, long = SIZES.get(code & 7), code & 8
        if kind is None or code & 0xf0 not in (0x20, 0x30):
            return None
        if long:
            n = d[p]
            p += 1
        kind = kind.upper() if code & 16 else kind
        if p + struct.calcsize('>%d%s' % (n, kind)) > len(d):
            return None
        v = get('>%d%s' % (n, kind), d, p)
        p += struct.calcsize('>%d%s' % (n, kind))
        word = {'B': 'small', 'b': 'signed small', 'H': 'medium', 'h': 'signed medium', 'I': 'big', 'i': 'signed big'}[kind]
        if long and n < 2:
            word += ' list'
        lists.append((word, v))
    return 'extra %d' % get('>I', d, 4)[0] + ''.join(
        ' [%s: %s]' % (w, ' '.join(files.name(x) if w.startswith('big') else str(x) for x in v)) for w, v in lists)


def command_text(kind, code, d, files):
    if code == 0x81:
        s = extra_text(d, files)
        if s and command_data(kind, s, files) == (code, d):
            return s
    word, n, sort = WORDS[kind].get(code >> 5, (None, 0, ''))
    how, s = code & 31, None
    if word and code > 255:
        if how == 1 and not d:
            s = 'off'
        elif how == 18 and len(d) == 4 * n and n:
            s = 'curve ' + ' '.join(str(x) for x in get('>%dI' % n, d))
        elif how == 24 and sort == 'name' and d[-1:] == b'\0':
            s = '"%s"' % d[:-1].decode('latin1')
        elif how == 25 and len(d) == 4:
            v = get('>I', d)[0]
            if sort in NAMES:
                s = NAMES[sort].get(v, '0x%X' % v)
            elif sort == 'text':
                s = str(v)
            elif sort == 'file':
                s = files.name(v)
        elif how in (2, 3) and n and len(d) == 4 * n:
            if sort == 'f':
                s = ('' if how == 2 else 'runs ') + ' '.join(number(x) for x in get('>%df' % n, d))
            elif how == 2:
                v = get('>I', d)[0]
                s = str(v)
                if sort == 'm':
                    s = PLAY[v & 255] + (' backwards' if v >> 8 else '') if v & 255 in PLAY and v >> 8 < 2 else str(v)
        if s is not None:
            s = word + ' ' + s
            try:
                if command_data(kind, s, files) == (code, d):
                    return s
            except Oops:
                pass
    return 'raw 0x%X %s' % (code, d.hex() or '-')


def note(kind, name, code, d, files, more):
    """A comment behind a line, for things that need a second look."""
    if kind == 'text' and code == 66 << 5 | 25:
        return more.message(get('>I', d)[0])
    if code != 0x81 or len(d) < 9:
        return ''
    n, s = get('>I', d, 4)[0], extra_text(d, files) or ''
    lists = [x.split() for x in re.findall(r': ([^\]]*)\]', s)]
    if not lists or not lists[0]:
        return ''
    if name.startswith('d_act'):
        if n in EXTRA_NOTES:
            return 'stops the rumble' if n == 7 and lists[0][0] == '255' else EXTRA_NOTES[n]
        v = lists[0]
        return ', '.join('%s %s' % (EXTRA_LIST.get(int(v[i], 0), 'number ' + v[i]), v[i + 1]) for i in range(0, len(v) - 1, 2)
                         if re.match(r'^(0x)?[0-9A-Fa-f]+$', v[i]))
    if name == 'Link' and n < 6 and 'medium' in s:
        w = ['movement ', 'face ', 'eyes ']
        t = [a + more.link(int(x)) for a, x in zip(w, lists[0]) if int(x) != 0xffff]
        if len(lists) > 1 and len(lists[1]) > 1:
            t.append('hands %s and %s' % tuple(lists[1][:2]))
            if len(lists[1]) > 2:
                t.append('blend %s' % lists[1][2])
        return ', '.join(t)
    return ''


class More:
    """Optional names from other files of the game, only for comments."""

    def __init__(self, folders):
        """folders: one folder with the files of the game, or more of them. Each file comes from the first one that has it."""
        self.messages, self.links, self.mine, self.link_names, self.link_name = {}, [], {}, [], ''
        folders = [folders] if isinstance(folders, str) else folders or []
        for n in ('LkD00.arc', 'LkD01.arc'):
            for folder in folders:
                try:
                    self.links.append(Files(Arc(read(os.path.join(folder, n)))).by_id)
                    self.link_names.append(n)
                    break
                except (OSError, Oops, struct.error, IndexError, ValueError):
                    pass
        for folder in folders:
            try:
                arc = Arc(read(os.path.join(folder, '..', 'Msg', 'bmgres.arc')))
                self.read_bmg(next(f['data'] for f in arc.real() if f['name'].endswith('00.bmg')))
                break
            except (OSError, Oops, StopIteration, struct.error, IndexError, ValueError):
                pass

    def read_bmg(self, b):
        p, parts = 32, {}
        while p + 8 <= len(b):
            tag, size = get('>4sI', b, p)
            if size < 8:
                break
            parts[tag] = p
            p += size
        info, text = parts[b'INF1'], parts[b'DAT1'] + 8
        count, step = get('>HH', b, info + 8)
        for i in range(count):
            at = get('>I', b, info + 16 + step * i)[0]
            q, s = text + at, bytearray()
            while b[q]:
                if b[q] == 0x1a:
                    q += b[q + 1]
                    continue
                s.append(b[q])
                q += 1
            if s:
                self.messages.setdefault(i, ' '.join(s.decode('cp1252', 'replace').split()))

    def message(self, n):
        s = self.messages.get(n)
        return '"%s"' % s if s else ''

    def choose_link(self, objects, files):
        """Link's movements are in LkD00.arc for some scenes and in LkD01.arc for others. The right one is
        the one where all numbers of the scene fit: a movement, a face and eyes."""
        used = []
        for _, _, name, steps in objects:
            for t, v in steps if name == b'Link\0' else []:
                for c, d in v if t == 0x80 else []:
                    m = re.match(r'^extra [0-5] \[medium(?: list)?: ([\d ]+)\]', extra_text(d, files) or '') if c == 0x81 else None
                    if m:
                        used.append([int(x) for x in m.group(1).split()])
        good = [sum(x[0] != 0xffff and all(n == 0xffff or names.get(n, '').endswith(e) for n, e in zip(x, ('.bck', '.btp', '.btk')))
                    for x in used) for names in self.links]
        self.mine, self.link_name = {}, ''
        if good and max(good) and good.count(max(good)) == 1:
            i = good.index(max(good))
            self.mine, self.link_name = dict(self.links[i]), self.link_names[i]

    def link(self, n):
        return self.mine.get(n, str(n))


HEAD = '''# Cutscene: %s
#
# You can edit this text and turn it back into a cutscene. How it works is in "How to use it.txt".
# Behind a # is only a note, the game never sees it. Times are in seconds from the start.
'''


def to_text(b, title, files=None, more=None):
    files, more = files or Files(), more or More(None)
    version, curves, objects = parse(b)
    more.choose_link(objects, files)
    out, used = [HEAD % title], {}
    if version != (3, 3):
        out.append('version %d %d\n' % version)
    for code, flag, name, steps in objects:
        kind = BLOCKS.get(code)
        shown = name[:-1] if name[-1:] == b'\0' else name
        text = shown.decode('latin1')
        if kind is None or name != shown + b'\0' or '"' in text or '\n' in text:
            raise Oops('this cutscene has a part this tool does not know (%r)' % code)
        out.append('\n%s "%s"%s' % (kind, text, ' flag %d' % flag if flag else ''))
        now, waiting = 0, False
        for i, (t, v) in enumerate(steps):
            at = '%8.2f  ' % (now / FPS)
            if t == 2:
                if v == 0:
                    out.append(at + 'wait 0')
                    waiting = False
                    continue
                if waiting:
                    out.append(at + 'nothing')
                now += v
                waiting = True
                continue
            waiting = False
            if t == 0x80:
                line, notes = [], []
                for c, d in v:
                    line.append(command_text(kind, c, d, files))
                    x = note(kind, text, c, d, files, more)
                    if x:
                        notes.append(x)
                    if c & 31 == 18 and c > 255:
                        word = line[-1].split(' curve ')[0]
                        for k, n in enumerate(get('>%dI' % (len(d) // 4), d)):
                            axis = ' ' + 'xyz'[k] if len(d) == 12 else ''
                            used.setdefault(n, []).append('%s "%s" at %.2f, %s%s' % (kind, text, now / FPS, word, axis))
                out.append(at + ' | '.join(line or ['empty']) + ('   # ' + '; '.join(notes) if notes else ''))
            elif t == 0:
                out.append(at + 'end' + (' %d' % v if v else ''))
            elif (t, v) == (4, 1):
                out.append(at + 'wait for the text')
            else:
                out.append(at + 'step %d %d' % (t, v))
        if not steps or steps[-1][0]:
            raise Oops('this cutscene has a part without an end')
    if curves is not None:
        out.append('\n\n# The curves: smooth ways from one number to the next. The times in a curve start at 0\n'
                   '# when the line that uses it begins.\n\ncurves')
        for i, c in enumerate(curves):
            u = used.get(i, [])
            head, *rest = curve_text(i, *c).split('\n')
            n = u[0] + (' and %d more' % (len(u) - 1) if len(u) > 1 else '') if u else 'not used'
            out.append('\n'.join(['\ncurve ' + head + '   # ' + n] + rest))
    return '\n'.join(out) + '\n'


def rows(values, step, each):
    items = [' '.join(number(x) for x in values[i:i + step]) for i in range(0, len(values), step)]
    return ''.join('\n    ' + ' | '.join(items[i:i + each]) for i in range(0, len(items), each))


def curve_text(i, t, name, paras):
    if name:
        raise Oops('curve %d has a name, this tool does not know that' % i)
    p = dict(paras)
    order = [k for k, _ in paras]
    if order != [k for k in (17, 18, 20, 22, 21, 1, 0) if k in p] or 0 not in p or 1 not in p:
        raise Oops('curve %d has parts this tool does not know' % i)
    d, s = p[1], str(i)
    opts = ''
    if 18 in p:
        a, z = get('>2f', p[18])
        opts += ' from %s to %s' % (number(a), number(z))
    if 20 in p:
        opts += ' adjust %d' % get('>I', p[20])
    if 21 in p:
        a, z = get('>HH', p[21])
        opts += ' before %s after %s' % tuple(OUTSIDE.get(x, str(x)).replace(' ', '-') for x in (a, z))
    if t == 2:
        return s + ' always ' + number(get('>f', d)[0])
    if t == 1:
        refs = get('>%dI' % (len(p[17]) // 4), p[17])
        op = get('>I', d)[0]
        return s + ' %s %s value %s' % (MIX[op], ' '.join(map(str, refs[1:])), number(get('>f', d, 4)[0]) if op > 2 else get('>I', d, 4)[0])
    style = STYLES[get('>I', p[22])[0] if 22 in p else None]
    if t == 5:
        n = get('>I', d)[0]
        v = get('>%df' % (2 * n), d, 4)
        if 18 in p and n and not 20 in p and number(v[0]) == number(a) and number(v[-2]) == number(z):
            opts = opts.replace(' from %s to %s' % (number(a), number(z)), '', 1)
        elif 18 not in p:
            opts += ' no range'
        return s + ' points ' + style + opts + rows(v, 2, 6)
    if t == 4:
        step, n = get('>fI', d)
        return s + ' list ' + style + ' every ' + number(step) + opts + rows(get('>%df' % n, d, 8), 1, 10)
    if t == 6:
        n = get('>I', d)[0]
        step = n >> 28
        v = get('>%df' % (step * (n & 0xfffffff)), d, 4)
        if 18 in p and v and number(v[0]) == number(a) and number(v[-step]) == number(z):
            opts = opts.replace(' from %s to %s' % (number(a), number(z)), '', 1)
        return s + ' bend' + (' two-sided' if step == 4 else '') + opts + rows(v, step, 4)
    if t == 3:
        return s + ' change ' + style + ' %s to %s' % tuple(map(number, get('>2f', d))) + opts
    raise Oops('curve %d is of a kind this tool does not know' % i)


# ---------------------------------------------------------------------------- text to pieces

def command_data(kind, s, files):
    """One command of a line, like "position 1 2 3", as (code, data)."""
    s = ' '.join(s.split())
    if s.startswith('raw '):
        a = s.split()
        if len(a) != 3:
            raise Oops('"raw" needs a number and the data')
        try:
            return whole(a[1]), b'' if a[2] == '-' else bytes.fromhex(a[2])
        except ValueError:
            raise Oops('the data behind "raw" is not right')
    if s.startswith('extra '):
        return 0x81, extra_data(s, files)
    table = BACK[kind]
    words = s.split(' ')
    for n in range(len(words), 0, -1):
        word = ' '.join(words[:n])
        if word in table:
            break
    else:
        guess = ' '.join(re.findall(r'^[a-z ]+', s)).strip() or s
        raise Oops('a%s %s has no command "%s"%s' % ('n' if kind[0] == 'a' else '', kind, guess, near(guess, list(table) + ['extra'])))
    code, count, sort = table[word]
    a = words[n:]
    if not a:
        raise Oops('there is nothing behind "%s"' % word)
    if a == ['off']:
        return code << 5 | 1, b''
    if sort == 'name':
        t = s[len(word) + 1:]
        if len(t) < 2 or t[0] != '"' or t[-1] != '"':
            raise Oops('the name behind "%s" has to be in "quotes"' % word)
        return code << 5 | 24, t[1:-1].encode('latin1') + b'\0'
    if a[0] == 'curve':
        need(word, a[1:], count)
        return code << 5 | 18, b''.join(struct.pack('>I', whole(x)) for x in a[1:])
    if sort == 'm':
        t = ' '.join(a)
        for v, w in PLAY.items():
            if t in (w, w + ' backwards'):
                return code << 5 | 2, struct.pack('>I', v | (t != w) << 8)
        if not t.isdigit():
            raise Oops('"%s" has to be followed by once, loop, back and forth or hold the end' % word)
        return code << 5 | 2, struct.pack('>I', whole(t))
    if sort == 'f':
        how = 3 if a[0] == 'runs' else 2
        a = a[how - 2:]
        need(word, a, count)
        return code << 5 | how, b''.join(pack_float(read_number(x)) for x in a)
    need(word, a, 1)
    if sort == 'i':
        return code << 5 | 2, struct.pack('>I', whole(a[0]))
    if sort == 'file':
        v = files.value(a[0])
    elif sort in VALUES and a[0].upper() in VALUES[sort]:
        v = VALUES[sort][a[0].upper()]
    elif sort in VALUES and not a[0][:1].isdigit():
        raise Oops('there is no %s called "%s"%s' % (sort, a[0], near(a[0].upper(), VALUES[sort])))
    else:
        v = whole(a[0])
    return code << 5 | 25, struct.pack('>I', v)


def need(word, a, count):
    if len(a) != count:
        raise Oops('"%s" needs %d number%s here, but there %s %d' % (word, count, 's' * (count != 1), 'is' if len(a) == 1 else 'are', len(a)))


def extra_data(s, files):
    m = re.match(r'^extra (\w+)((?: ?\[[^\]]*\])*)$', s)
    if not m:
        raise Oops('"extra" is written like this: extra 5 [big: 0x10002 0x10003] [small: 4]')
    out = struct.pack('>HHI', 0, 4, whole(m.group(1)))
    body = bytearray()
    for word, values in re.findall(r'\[ ?([a-z ]+?) ?: ?([^\]]*)\]', m.group(2)):
        a = values.split()
        long = word.endswith(' list')
        word = word[:-5] if long else word
        kinds = {'small': 0x31, 'medium': 0x32, 'big': 0x33, 'signed small': 0x21, 'signed medium': 0x22, 'signed big': 0x23}
        if word not in kinds:
            raise Oops('a list in "extra" has to be small, medium or big, not "%s"' % word)
        code = kinds[word]
        size = 8 * [0, 1, 2, 4][code & 7]
        if not a and not long or len(a) > 255:
            raise Oops('a list in "extra" is empty or too long')
        if code == 0x33:
            v = [files.value(x) for x in a]
        elif code & 16:
            v = [whole(x, (1 << size) - 1) for x in a]
        else:
            v = [whole(x, (1 << size - 1) - 1, -(1 << size - 1)) for x in a]
        long = long or len(a) != 1
        body += bytes([code | 8, len(a)] if long else [code])
        body += struct.pack('>%d%s' % (len(a), SIZES[code & 7].upper() if code & 16 else SIZES[code & 7]), *v)
    if m.group(2).count('[') != len(re.findall(r'\[ ?[a-z ]+? ?: ?[^\]]*\]', m.group(2))):
        raise Oops('a list in "extra" is written like this: [small: 1 2 3]')
    if body:
        body += b'\0'
        body += b'\0' * (-len(body) % 4)
    return out + bytes(body)


def curve_data(head, body, number_now):
    """A curve from its first line (without the word "curve") and the numbers under it."""
    a = head.split()
    if len(a) < 2 or not a[0].isdigit():
        raise Oops('a curve starts like this: curve 5 points smooth')
    if int(a[0]) != number_now:
        raise Oops('this should be curve %d. The numbers have to go up one by one' % number_now)
    kind, a = a[1], a[2:]
    paras = []
    if kind in MIX.values():
        op = next(k for k, v in MIX.items() if v == kind)
        if 'value' not in a or a.index('value') != len(a) - 2:
            raise Oops('"%s" is written like this: %s 3 4 value 0' % (kind, kind))
        refs = [whole(x) for x in a[:-2]]
        v = pack_float(read_number(a[-1])) if op > 2 else struct.pack('>I', whole(a[-1]))
        paras = [(17, struct.pack('>%dI' % (len(refs) + 1), len(refs), *refs)), (1, struct.pack('>I', op) + v), (0, b'')]
        return (1, b'', paras), refs
    if kind == 'always':
        need('always', a, 1)
        return (2, b'', [(1, pack_float(read_number(a[0]))), (0, b'')]), []
    types = {'points': 5, 'list': 4, 'bend': 6, 'change': 3}
    if kind not in types:
        raise Oops('there is no curve "%s". Use points, always, bend, list or a mix' % kind)
    t, style, opt = types[kind], None, {}
    if t != 6:
        names = {v: k for k, v in STYLES.items()}
        if not a or a[0] not in names:
            raise Oops('behind "%s" goes smooth, straight, soft or steps' % kind)
        style, a = names[a[0]], a[1:]
    step = 3
    if a[:1] == ['two-sided']:
        step, a = 4, a[1:]
    ends = None
    if t == 3:
        if len(a) < 3 or a[1] != 'to':
            raise Oops('"change" is written like this: change straight 5 to 10 from 0 to 2')
        ends, a = (read_number(a[0]), read_number(a[2])), a[3:]
    outs = {v.replace(' ', '-'): k for k, v in OUTSIDE.items()}
    while a:
        w = a.pop(0)
        if w == 'no' and a[:1] == ['range']:
            a.pop(0)
            opt['norange'] = True
        elif w in ('from', 'to', 'every') and a:
            opt[w] = read_number(a.pop(0))
        elif w == 'adjust' and a:
            opt[w] = whole(a.pop(0))
        elif w in ('before', 'after') and a:
            x = a.pop(0)
            opt[w] = outs[x] if x in outs else whole(x, 0xffff)
        else:
            raise Oops('"%s" doesn\'t belong in this curve%s' % (w, near(w, ['from', 'to', 'every', 'before', 'after', 'adjust'])))
    v = [read_number(x) for x in re.split(r'[\s|]+', ' '.join(body).strip()) if x]
    if t == 3:
        if v:
            raise Oops('"change" has no list of numbers under it')
        data = pack_float(ends[0]) + pack_float(ends[1])
    elif t == 4:
        if 'every' not in opt:
            raise Oops('"list" needs "every" and a time')
        data = pack_float(opt['every']) + struct.pack('>I', len(v)) + b''.join(map(pack_float, v))
    else:
        each = 2 if t == 5 else step
        if not v or len(v) % each:
            raise Oops('every point of this curve needs %d numbers (the time first)' % each)
        times = v[::each]
        if any(x > y for x, y in zip(times, times[1:])):
            raise Oops('the times of the points in this curve have to go up')
        data = struct.pack('>I', len(v) // each | (step << 28 if t == 6 else 0)) + b''.join(map(pack_float, v))
        if not opt.get('norange'):
            opt.setdefault('from', v[0])
            opt.setdefault('to', v[-each])
    if ('from' in opt) != ('to' in opt):
        raise Oops('"from" and "to" belong together')
    if 'from' in opt:
        if opt['from'] > opt['to']:
            raise Oops('"from" has to be smaller than "to"')
        paras.append((18, pack_float(opt['from']) + pack_float(opt['to'])))
    if 'adjust' in opt:
        paras.append((20, struct.pack('>I', opt['adjust'])))
    if style is not None:
        paras.append((22, struct.pack('>I', style)))
    if 'before' in opt or 'after' in opt:
        paras.append((21, struct.pack('>HH', opt.get('before', 0), opt.get('after', 0))))
    return (t, b'', paras + [(1, data), (0, b'')]), []


def strip_note(line):
    """Cuts a note off, but leaves a # inside of quotes alone."""
    quoted = False
    for i, c in enumerate(line):
        if c == '"':
            quoted = not quoted
        elif c == '#' and not quoted:
            return line[:i]
    return line


def from_text(text, files=None):
    files = files or Files()
    version, curves, objects = (3, 3), None, []
    now = kind = None
    last_line = {}
    curve, curve_at = None, 0
    asked = []          # which curves are used where

    def close_curve():
        nonlocal curve
        if curve:
            c, refs = curve_data(curve[0], curve[1:], len(curves))
            for r in refs:
                asked.append((r, curve_at))
            curves.append(c)
        curve = None

    n = 0
    try:
        for n, line in enumerate(text.lstrip('\ufeff').splitlines(), 1):
            line = strip_note(line.replace('\u201c', '"').replace('\u201d', '"').replace('\u00a0', ' ')).strip()
            if not line:
                continue
            m = re.match(r'^([a-z ]+?) "([^"]*)"(?: flag (\d+))?$', line)
            if m and m.group(1) in BLOCK_CODE:
                at, n = n, curve_at or n
                close_curve()
                n = at
                if objects and (not objects[-1][3] or objects[-1][3][-1][0]):
                    raise Oops('the part above ("%s") has no "end" line' % objects[-1][2][:-1].decode('latin1'))
                kind, now = m.group(1), 0
                objects.append((BLOCK_CODE[kind], int(m.group(3) or 0), m.group(2).encode('latin1') + b'\0', []))
                continue
            if line == 'curves':
                if curves is not None:
                    raise Oops('there can be only one "curves" part')
                curves, kind = [], None
                continue
            m = re.match(r'^version (\d+) (\d+)$', line)
            if m:
                version = whole(m.group(1), 7, 2), whole(m.group(2), 7, 2)
                continue
            if curves is not None and kind is None:
                if line.startswith('curve '):
                    at, n = n, curve_at or n
                    close_curve()
                    n = at
                    curve, curve_at = [line[6:]], n
                elif curve:
                    curve.append(line)
                else:
                    raise Oops('this line doesn\'t belong here')
                continue
            m = re.match(r'^(-?[\d.]+)\s+(.+)$', line)
            if not m or kind is None:
                raise Oops('I don\'t understand this line. A line starts with a time, a part starts like this: actor "Link"')
            steps = objects[-1][3]
            if steps and steps[-1][0] == 0:
                raise Oops('there is a line behind the "end" of this part')
            t, rest = round(read_number(m.group(1)) * FPS), m.group(2)
            if t < now:
                raise Oops('%s is earlier than the line above it' % m.group(1))
            if t > now:
                if t - now > 0xffffff:
                    raise Oops('this time is too late')
                steps.append((2, t - now))
                now = t
            if rest == 'nothing':
                pass
            elif rest == 'wait 0':
                steps.append((2, 0))
            elif rest == 'wait for the text':
                steps.append((4, 1))
            elif rest == 'empty':
                steps.append((0x80, []))
            elif re.match(r'^end( \d+)?$', rest):
                steps.append((0, whole(rest[4:] or '0', 0xffffff)))
            elif re.match(r'^step \d+ \d+$', rest):
                steps.append((whole(rest.split()[1], 0x7f), whole(rest.split()[2], 0xffffff)))
            else:
                paras = [command_data(kind, s, files) for s in split_commands(rest)]
                for c, d in paras:
                    if c & 31 == 18 and c > 255:
                        asked += [(x, n) for x in get('>%dI' % (len(d) // 4), d)]
                steps.append((0x80, paras))
        n = curve_at or n
        close_curve()
        if not objects:
            raise Oops('there is no cutscene in this text')
        if not objects[-1][3] or objects[-1][3][-1][0]:
            raise Oops('the last part has no "end" line')
        for x, n in asked:
            if x >= len(curves or []):
                raise Oops('there is no curve %d' % x)
    except Oops as e:
        raise Oops('Line %d: %s' % (n, e))
    except UnicodeEncodeError:
        raise Oops('Line %d: there is a letter in a name that the game doesn\'t know' % n)
    return build(version, curves, objects)


def split_commands(s):
    """Splits at |, but not inside of quotes."""
    out = [x.strip() for x in re.findall(r'(?:"[^"]*"|[^"|])+', s)]
    if '' in out or not out or s.rstrip().endswith('|'):
        raise Oops('there is a | too much')
    return out


# ---------------------------------------------------------------------------- files and folders

def write(path, data):
    with open(path + '.part', 'wb') as f:
        f.write(data)
    os.replace(path + '.part', path)


def read(path):
    with open(path, 'rb') as f:
        return f.read()


def safe_text(b, title, files, more):
    """The text of a scene, tested: it has to give exactly the same scene again."""
    try:
        s = to_text(b, title, files, more)
        same = from_text(s, files) == b
    except (struct.error, IndexError, KeyError, ValueError):
        raise Oops('this tool can\'t read %s' % title)
    if not same:
        raise Oops('%s has something this tool doesn\'t know. No text was made, so nothing can get lost' % title)
    return s


def open_arc(path, folder=None, places=None):
    """Makes the folder with the text. Without folder it goes next to the .arc file. places: where the other files of the game are."""
    here, name = os.path.split(os.path.abspath(path))
    arc = Arc(read(path))
    files, more = Files(arc), More(places or here)
    scenes = [f for f in arc.real() if f['name'].lower().endswith('.stb')]
    if not scenes:
        raise Oops('there is no cutscene (.stb) in %s' % name)
    folder = folder or os.path.join(here, os.path.splitext(name)[0] + ' cutscene')
    if os.path.exists(folder):
        raise Oops('the folder "%s" is already there. Rename it or move it away first, so your work in it is safe' % os.path.basename(folder))
    texts = [(os.path.splitext(f['name'])[0] + '.txt', safe_text(f['data'], '%s from %s' % (f['name'], name), files, more)) for f in scenes]
    os.makedirs(os.path.join(folder, 'original'))
    os.makedirs(os.path.join(folder, 'files to add'))
    write(os.path.join(folder, 'original', name), read(path))
    for n, s in texts:
        write(os.path.join(folder, n), s.encode('utf-8'))
    rest = sorted(f['name'] for f in arc.real() if f not in scenes)
    write(os.path.join(folder, 'original', 'files in it.txt'),
          ('These files are in %s. You can use their names in the text.\n\n%s\n' % (name, '\n'.join(rest))).encode())
    if more.mine:
        write(os.path.join(folder, 'original', 'Link movements.txt'),
              ('These are the movements (.bck), faces (.btp) and eyes (.btk) Link can use in this scene,\n'
               'with their numbers for the "medium" list of his "extra".\n\n%s\n'
               % '\n'.join('%4d  %s' % x for x in sorted(more.mine.items(), key=lambda x: (x[1][-3:], x[0])))).encode())
    print('Done. I made the folder "%s" with %s in it.' % (os.path.basename(folder), ' and '.join(n for n, _ in texts)))
    return folder


def link_files(folder):
    """The new movements of Link: [(number, name, path)]. The number is in front of the name, like "646 my_wave.bck",
    because the text calls his movements by their number."""
    add, out = os.path.join(folder, 'files for Link'), []
    for n in sorted(os.listdir(add)) if os.path.isdir(add) else []:
        m = re.match(r'^(\d+) (\w+\.bck)$', n)
        if m:
            out.append((int(m.group(1)), m.group(2), os.path.join(add, n)))
        elif n.lower().endswith('.bck') and not n.startswith('.'):
            raise Oops('"%s" in "files for Link" needs its number in front, like "646 my_wave.bck"' % n)
    return out


def link_arc(folder, path=None):
    """Link's own movements are in LkD00.arc or LkD01.arc. Gives (name, that file with the new ones in it) or None.
    path is the file to start from, or the one in the folder "original"."""
    old = os.path.join(folder, 'original', 'Link')
    names = [n for n in os.listdir(old) if re.match(r'^LkD0\d\.arc$', n)] if os.path.isdir(old) else []
    new = link_files(folder)
    if not new:
        return None
    if len(names) != 1:
        raise Oops('there are new movements for Link, but LkD00.arc or LkD01.arc is missing in the folder "original/Link"')
    arc = Arc(read(path or os.path.join(old, names[0])))
    for i, n, p in new:
        data = read(p)
        if len(unpack_yaz0(data)) > LINK_ROOM:
            raise Oops('"%s" is too big. The game has only %d KB for one movement of Link' % (n, LINK_ROOM // 1024))
        arc.put(n, data, i)
    return names[0], arc, new


def save_arc(folder, over=None, keep=None):
    """Makes the new .arc in the folder "new". For writing over the files of the game, over is {name: path of that file},
    and keep gets every path before it is written."""
    folder, over = os.path.abspath(folder), over or {}
    old = os.path.join(folder, 'original')
    arcs = [n for n in os.listdir(old) if n.lower().endswith('.arc') and not n.startswith('.')] if os.path.isdir(old) else []
    if len(arcs) != 1:
        raise Oops('I need the folder that this tool made, with the "original" folder in it')
    arc = Arc(read(over.get(arcs[0], os.path.join(old, arcs[0]))))
    add = os.path.join(folder, 'files to add')
    for n in sorted(os.listdir(add)) if os.path.isdir(add) else []:
        if n.startswith('.') or not os.path.isfile(os.path.join(add, n)):
            continue
        did, _ = arc.put(n, read(os.path.join(add, n)))
        print('%s: %s' % (n, did))
    files, changed = Files(arc), 0
    for f in arc.real():
        if not f['name'].lower().endswith('.stb'):
            continue
        n = os.path.splitext(f['name'])[0] + '.txt'
        if not os.path.exists(os.path.join(folder, n)):
            print('%s: there is no text, so it stays as it was' % f['name'])
            continue
        try:
            new = from_text(read(os.path.join(folder, n)).decode('utf-8'), files)
        except UnicodeDecodeError:
            raise Oops('%s: please save the text as UTF-8' % n)
        except Oops as e:
            raise Oops('%s, %s' % (n, e))
        print('%s: %s' % (f['name'], 'the same as before' if new == f['data'] else 'changed'))
        f['data'] = new
    data = arc.build()
    if over:
        link = link_arc(folder, next((p for n, p in over.items() if n != arcs[0] and os.path.isfile(p)), None))
        made = [(over[arcs[0]], data)] + ([(over[link[0]], link[1].build())] if link else [])
        for p, _ in made:
            if keep and os.path.isfile(p):
                keep(p)
        for p, b in made:
            write(p, b)
        return made
    out = os.path.join(folder, 'new')
    os.makedirs(out, exist_ok=True)
    write(os.path.join(out, arcs[0]), data)
    print('Done. The new %s is in the folder "new" (%d KB, the original has %d KB).' % (
        arcs[0], len(data) // 1024, len(unpack_yaz0(read(os.path.join(old, arcs[0])))) // 1024))
    link = link_arc(folder)
    if link and link[2]:
        write(os.path.join(out, link[0]), link[1].build())
        print('%s is in there too, with the new movements of Link: %s' % (link[0], ', '.join('%s is number %d' % (n, i) for i, n, _ in link[2])))
    return os.path.join(out, arcs[0])


def convert(path):
    path = os.path.abspath(path)
    base, end = os.path.splitext(path)
    end = end.lower()
    if os.path.isdir(path):
        return save_arc(path)
    if not os.path.exists(path):
        raise Oops('I can\'t find "%s"' % path)
    if end == '.arc':
        return open_arc(path)
    if end == '.stb':
        if os.path.exists(base + '.txt'):
            raise Oops('%s is already there. Rename it or move it away first, so your work in it is safe' % os.path.basename(base + '.txt'))
        write(base + '.txt', safe_text(read(path), os.path.basename(path), Files(), None).encode('utf-8'))
        print('Done. I made %s.' % os.path.basename(base + '.txt'))
        return base + '.txt'
    if end == '.txt':
        if os.path.isdir(os.path.join(os.path.dirname(path), 'original')):
            return save_arc(os.path.dirname(path))
        try:
            new = from_text(read(path).decode('utf-8'))
        except UnicodeDecodeError:
            raise Oops('please save the text as UTF-8')
        out = base + ' new.stb'
        write(out, new)
        print('Done. I made %s.' % os.path.basename(out))
        return out
    raise Oops('I can only work with .arc, .stb and .txt files and the folders this tool makes')


def clean_path(s):
    """What a terminal writes when a file is dragged into it."""
    s = s.strip()
    if len(s) > 1 and s[0] == s[-1] and s[0] in '"\'':
        return s[1:-1]
    return s if os.name == 'nt' else re.sub(r'\\(.)', r'\1', s)


def main():
    paths = sys.argv[1:]
    if not paths:
        print('Drag one of these into this window and press Enter:\n\n'
              '  a Demo .arc file of the game, to get its cutscene as text\n'
              '  the folder with your edited text, to get the new .arc file\n')
        try:
            paths = [clean_path(input('> '))]
        except (EOFError, KeyboardInterrupt):
            return 1
        print()
    bad = 0
    for p in paths:
        try:
            convert(p)
        except Oops as e:
            print('That didn\'t work. ' + str(e)[:1].upper() + str(e)[1:] + '.')
            bad = 1
        except OSError as e:
            print('That didn\'t work. The computer says: %s' % e)
            bad = 1
    return bad


if __name__ == '__main__':
    sys.exit(main())
