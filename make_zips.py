# WW-STB-Cutscene-Editor, copyright (C) 2026 Divinakra
# Free software under the GNU General Public License, version 3. See the file LICENSE.
"""Makes "Blender add-on.zip" (to install in Blender) and the zip for sharing."""
import os, stat, zipfile
W = os.path.dirname(os.path.abspath(__file__))
def put(z, path, name, run=False):
    i = zipfile.ZipInfo(name, (2026, 12, 27, 12, 0, 0))
    i.compress_type, i.external_attr, i.create_system = zipfile.ZIP_DEFLATED, (0o100755 if run else 0o100644) << 16, 3
    z.writestr(i, open(path, 'rb').read())
A = os.path.join(W, 'Blender add-on.zip')
with zipfile.ZipFile(A, 'w') as z:
    for f in ('__init__.py', 'bones.py', 'colors.py', 'extras.py', 'folders.py', 'models.py', 'paint.py', 'scene.py', 'tints.py'):
        put(z, os.path.join(W, 'blender add-on', 'wind_waker_cutscene', f), 'wind_waker_cutscene/' + f)
    put(z, os.path.join(W, 'LICENSE'), 'wind_waker_cutscene/LICENSE')
    for f in ('cutscene_editor.py', 'names.txt'):
        put(z, os.path.join(W, 'program files', f), 'wind_waker_cutscene/' + f)
T = 'WW-STB-Cutscene-Editor'
with zipfile.ZipFile(os.path.join(W, T + '.zip'), 'w') as z:
    for f in ('Cutscene editor (Mac).command', 'Cutscene editor (Windows).bat', 'How to use it.txt', 'LICENSE', 'Blender add-on.zip', 'program files/cutscene_editor.py', 'program files/names.txt'):
        put(z, os.path.join(W, f), T + '/' + f, f.endswith('.command'))
for f in (A, os.path.join(W, T + '.zip')):
    with zipfile.ZipFile(f) as z:
        assert z.testzip() is None
        print(os.path.basename(f), os.path.getsize(f), z.namelist())
