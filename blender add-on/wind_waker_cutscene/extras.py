"""Everything a character wears or holds that has no animation of its own: another model of the same .arc file, and how the
game puts it on. The numbers are the ones in the code of the game (a whole turn is 0x10000)."""
import math

import numpy as np


def path(*steps):
    """One matrix for a few steps, in the order the game does them: ('x', angle), ('y', angle), ('z', angle), ('move', x, y, z) or
    ('size', how big)."""
    out = np.eye(4)
    for how, *v in steps:
        m = np.eye(4)
        if how == 'move':
            m[:3, 3] = v
        elif how == 'size':
            m[:3, :3] *= v[0]
        else:
            a, b = {'x': (1, 2), 'y': (2, 0), 'z': (0, 1)}[how]
            c, s = math.cos(v[0] * math.pi / 0x8000), math.sin(v[0] * math.pi / 0x8000)
            m[a, a], m[a, b], m[b, a], m[b, b] = c, -s, s, c
        out = out @ m
    return out


HERE = np.eye(4)
MASK = path(('y', 0x4000), ('z', -0x4000), ('move', 0, 40, 125))
FEATHERS = [('j_dk_o_%s2' % n, None, 4., 6.) for n in ('la', 'lb', 'ra', 'rb')]
HAND_R, HAND_L, HEAD = ('handr', HERE), ('handl', HERE), ('head', HERE)

SHEATH = 'cl_poda'
ON_BACK = SHEATH, path(('move', -11.25, 4.5, .45), ('z', -0x1c71))
LINK_L, LINK_R = ('cl_lhanda', HERE), ('cl_rhanda', HERE)


def rows(*lines):
    """Where the pieces of a long body lie, one behind the other: [(joint, matrix)]. lines: (steps to the first one, steps from
    each one to the next, how big they are)"""
    out = []
    for first, way, sizes in lines:
        at = path(*first)
        for size in sizes:
            out.append(('', at @ path(*size) if isinstance(size, list) else at @ path(('size', size))))
            at = at @ path(*way)
    return 'each', out


def puppet():
    """The big puppet hangs on strings, and the game places every ball of it by itself. Here it hangs still, seen from its head."""
    big, far, chest = 1.3, 240.5, np.array([0, -104, -468.])
    hip, out = chest + [0, -401, 0], [(chest, None, 4.225)]

    def line(start, end, sizes):
        way = (end - start) / np.linalg.norm(end - start)
        out.extend((start + way * (far * i + 100 * big * x), way, big * x) for i, x in enumerate(sizes))
    line(hip, chest + [0, -800, -800], [1.8])
    for side in (1, -1):
        line(chest + [422 * side, 106, 84], chest + [700 * side, -900, 300], [.9, 1.2, .9, .6, .3])
    for side in (1, -1):
        line(hip + [187 * side, -47, 60], chest + [500 * side, -1300, -100], [1.2, .8, .4])
    line(hip + [0, -140, -200], chest + [0, -700, -1200], [1.2 - .122 * i for i in range(9)] + [.84])
    found = []
    for at, way, size in out:
        m = path(('y', math.atan2(way[0], way[2]) * 0x8000 / math.pi), ('x', -math.atan2(way[1], math.hypot(way[0], way[2])) * 0x8000 / math.pi)) if way is not None else np.eye(4)
        m[:3, :3] *= size / 2.08
        m[:3, 3] = at / 2.08
        found.append(('', m))
    return 'each', found


def times(*files):
    """A list of files, some of them more than once."""
    return ' '.join(' '.join([f] * n) for f, n in files)


SWING = path(('move', 150, 0, 0), ('x', 0x4000), ('z', 0x4000))
HARP = 'backbone2', path(('move', 2.2, -11.681, 1.3), ('z', 0x7f7e), ('y', 0x2894), ('x', 0x3f11))
WEAK = 'jyakuten', path(('move', 150, 150, 0), ('y', 0x4000), ('size', 2))
WALL_L, WALL_R = path(('move', 1370, -200, 539), ('y', -0x2000)), path(('move', -1390, -200, 579), ('y', 0x2000))

# {body: [(what it is, the model or models, where it is, if you see it from the start)]}
# where: (joint, matrix), {its own joint: joint of the body} (only the points of those joints are taken), a list of such
# tables, a chain of small pieces [(joint, joint before it, how big, how long)], ('each', one of these for every model), or
# 'same' if it has the same bones as the body. "file.bdl:joint" is only the part of the model that hangs on this joint
EXTRAS = {
    # his hands are other ones in many animations, so they are not part of his body here
    'cl': [('left hand', 'cl.bdl', {'cl_lhanda': 'cl_lhanda'}, True)] +
          [('left hand %d' % (i + 2), 'hands.bdl', {'cl_lhand' + n: 'cl_lhanda'}, False) for i, n in enumerate('bcdefg')] +
          [('right hand', 'cl.bdl', {'cl_rhanda': 'cl_rhanda'}, True)] +
          [('right hand %d' % (i + 2), 'hands.bdl', {'cl_rhand' + n: 'cl_rhanda'}, False) for i, n in enumerate('bcde')] +
          [('sword', 'swa.bdl swgripa.bdl', LINK_L, False), ('sword 2', 'swms.bdl swgripms.bdl', LINK_L, False),
           ('sword on the back', 'swgripa.bdl', ON_BACK, False), ('sword on the back 2', 'swgripms.bdl', ON_BACK, False),
           ('sheath 2', 'podms.bdl', (SHEATH, HERE), False),
           ('shield', 'sha.bdl', LINK_R, False), ('shield 2', 'shms.bdl', LINK_R, False),
           ('shield on the back', 'sha.bdl', (SHEATH, path(('move', 15.5, 4.75, 0), ('z', -0x4000))), False),
           ('shield on the back 2', 'shms.bdl', (SHEATH, path(('move', 15.5, 4.75, -.2), ('z', -0x4000))), False),
           ('bracelets', 'pring.bdl', {'pringl': 'larmb_jnt', 'pringr': 'rarmb_jnt'}, False),
           ('iron boots', 'hboots.bdl', [{'cl_hbootsa': s + 'legb_jnt', 'cl_hbootsb': s + 'toe_jnt', 'cl_hbootsc': s + 'foot_jnt'} for s in 'lr'], False),
           ('hair without hat', 'katsura.bdl', ('head_jnt', HERE), False),
           ('baton', 'takt.bdl', LINK_L, False), ('leaf', 'fan.bdl', LINK_L, False), ('hammer', 'hammer.bdl', LINK_L, False),
           ('hookshot', 'hookshot.bdl', LINK_L, False), ('bow', 'bow.bdl', LINK_R, False), ('boomerang', 'boomerang.bdl', ('cl_lhanda', path(('move', 10.3, 36.6, 1.1), ('z', -0x2af3), ('y', -0x357), ('x', -0x39f4))), False),
           ('telescope', 'telescope.bdl', ('cl_lhanda', path(('move', 8, 15, 1), ('z', -0x41f), ('y', 0x4444), ('x', -0x4000))), False),
           ('camera', 'camera.bdl', LINK_L, False), ('tingle tuner', 'tceiver.bdl', LINK_L, False),
           ('bottle', 'bottleemp.bdl bottlecap.bdl', LINK_L, False)],
    'ac': [('flower', 'ac_flower.bdl', HAND_R, False), ('flower 2', 'ac_flower02.bdl', HAND_R, False)],
    'aj': [('stick', 'aj_stick.bdl', HAND_L, True)],
    'ba': [('blanket', 'ba_cloth.bdl', ('footl', HERE), False)],
    'bb': [('tail', 'bb_tail.bdl', [('ob', 'oa', 1., 1.)], True)],
    'bk': [('shield', 'bk_tate.bmd', ('tate', HERE), False),
           ('telescope', 'bouen.bdl', ('buki', path(('y', 0x4000), ('move', 0, 0, 50))), False),
           ('swing of the weapon', 'bk_kb.bmd:blura', ('buki', SWING), False), ('swing of the weapon 2', 'bk_kb.bmd:blurb', ('buki', SWING), False)],
    'bgn_head1': [('puppet body', times(('bgn_main1.bdl', 1), ('bgn_body1.bdl', 26), ('bgn_jyakutena.bdl', 1)), puppet(), False),
                  ('snake body', times(('bgn_deku1.bdl', 9), ('bgn_jyakutena3.bdl', 1)),
                   rows(([('move', 0, 0, -250)], [], [2]), ([('move', 0, 0, -550)], [('move', 0, 0, -150)], [1.7 * x / 10 for x in (10, 9, 8, 7, 6, 5, 4, 3, 6)])), False)],
    'bgn_kumo1': [('weak spot', 'bgn_jyakutena2.bdl', WEAK, True), ('weak spot 2', 'bgn_jyakutenb2.bdl', WEAK, False),
                  ('weak spot 3', 'bgn_jyakutenc2.bdl', WEAK, False)],
    'bj': [('leaves of the arms', 'pl_al.bdl pl_ar.bdl', ('each', [('arml2', HERE), ('armr2', HERE)]), True)],
    'bm': [('bag', 'bm_bag.bdl', ('backbone', HERE), True), ('knife', 'bm_knife.bdl', ('backbone', HERE), False),
           ('stick', 'bm_stick.bdl', HAND_R, False), ('binder', 'bm_binder.bdl', HAND_R, False)],
    'bn': [('bag', 'bn_kaban.bdl', HAND_L, False), ('paper', 'bn_tirasi.bdl', HAND_R, False)],
    'bs': [('helmet', 'bs_met.bdl', ('head', path(('move', 4, 0, 0))), False)],
    'bst': [('chest', 'mune.bdl', ('', HERE), False), ('arms', 'udel.bdl uder.bdl', ('each', [('', WALL_L), ('', WALL_R)]), False)],
    'btd': [('body 2', 'sotai.bmd', 'same', False)],
    'bwd': [('tail', times(('bwd_shippoa.bdl', 19), ('bwd_shippob.bdl', 1)),
             rows(([('move', 0, 0, -400)], [('move', 0, 0, -200)], [1.1 - .02 * i for i in range(20)])), True),
            ('tongue', times(('bero.bdl', 29), ('bero_saki.bdl', 1)),
             ('each', [('sita', path(('move', 20 * i, 0, 0), ('y', 0x4000))) for i in range(30)]), False)],
    'by1': [('lower part', 'by_low1.bdl', ('center', HERE), True), ('lower part 2', 'by_low2.bdl', ('center', HERE), False),
            ('eyes', 'by_eye.bdl', HEAD, False), ('mask', 'by_mask.bdl', HEAD, False)],
    'cb': [('cello', 'cb_cello.bdl', ('arml2', HERE), False), ('bow', 'cb_stick.bdl', ('armrend', HERE), False)],
    'cc': [('stone', 'cc_iwa.bdl', ('', HERE), False)],
    'ck': [('bottle', 'ck_flasco.bdl', HAND_L, False), ('jar', 'ck_jar.bdl', HAND_R, False)],
    'co': [('letter', 'co_letter.bdl', HAND_R, False)],
    'dk': [('mask', 'dk_kamen.bdl', ('j_dk_atama1', MASK), True), ('mask', 'dk_kamen4.bdl', ('j_dk_atama1', MASK), True),
           ('broken mask', 'buhina.bdl buhinb.bdl buhinc.bdl buhind.bdl', ('j_dk_atama1', path(('y', 0x4000), ('z', -0x4000), ('move', 0, 55, 110))), False),
           ('tail', 'dk_tail.bdl', FEATHERS, True)],
    'do_main1': [('eyes', times(('do_eye1.bdl', 12)), ('each', [('j_do_me%d' % (i + 1), HERE) for i in range(12)]), True)],
    'dy': [('flower', 'dy_fl.bdl', ('handrb', HERE), False)],
    'fm': [('hole', 'ypit00.bdl', ('', HERE), False)],
    'fn_body': [('crane', 'vfncr.bdl', ('j_fn_mast', path(('z', -0x4000))), False),
                ('cannon', 'vfncn.bdl', ('j_fn_mast', path(('z', -0x4000), ('y', -0x8000))), False)],
    'gk': [('hair', 'gk_hair.bdl', HEAD, False), ('hat', 'gk_hat.bdl', HEAD, True)],
    'ho': [('necklace', 'ho_pend.bdl', ('backbone', HERE), False)],
    'hr': [('eyebrows', 'h_brow.bdl', HEAD, True), ('eyebrows 2', 'r_brow.bdl', HEAD, False)],
    'ji': [('tears', 'yjitr00.bdl', HEAD, False)],
    'kf': [('hair', 'kf_hair.bdl', ('head', path(('move', 33.87, 3.26, 0), ('y', -0x4000), ('x', -0x4000))), True)],
    'kg': [('plate', 'kg_plate.bdl', ('handl', path(('move', 23.46, -22.26, -47.05), ('z', 0x1f4b), ('y', -0x4f00), ('x', 0x1f4b))), False)],
    'ko': [('twig', 'koeda.bdl', ('armr2', HERE), False)],
    'kp': [('letter', 'lt_01.bdl', HAND_L, False), ('letter 2', 'lt_02.bdl', HAND_L, False)],
    'kt_model': [('wings', 'kt_hane.bmd', ('', path(('move', 0, 130, 80))), True)],
    'jb': [('light', 'lf.bmd', ('jb_case', path(('move', 0, -150, 0), ('size', 2))), False)],
    'koboss_head': [('rest of the body', times(('koboss_body.bdl', 12), ('koboss_shippo.bdl', 1)),
                     rows(([('move', 0, 0, -70), ('z', -0x8000)], [('move', 0, 0, -70)], [1] * 13)), True)],
    'ls': [('hands', 'lshand.bdl', {'ls_handl': 'handl', 'ls_handr': 'handr'}, True)],
    'md': [('harp', 'md_harp.bdl', HARP, True), ('light of the harp', 'ymdhp00.bdl', HARP, False)],
    'mn': [('bag', 'mn_bag.bdl', ('shoulderr', HERE), True)],
    'p1': [('stick', 'dora_stick.bdl', HAND_R, False)],
    'p2': [('dagger', 'p2_daggergrip.bdl', (14, HERE), True), ('dagger 2', 'p2dagger.bdl', (12, HERE), False),
           ('telescope', 'p2_telescope.bdl', (12, HERE), False)],
    'ro': [('hat 2', 'ro_hat2.bdl', HEAD, False), ('hat 3', 'ro_hat3.bdl', HEAD, False)],
    'sa': [('cup', 'sa_cup04.bdl', HAND_R, False), ('cup 2', 'sa_cup05.bdl', HAND_R, False)],
    'mg_head': [('rest of the body', times(('mg_body.bdl', 6), ('mg_tail.bdl', 1)), rows(([('move', 0, 0, -50)], [('move', 0, 0, -52)], [1.25] * 7)), True)],
    'mo': [('swing of the weapon', 'kb.bmd:blura', ('mo_yari', path(('move', 150, 0, 0), ('z', 0x4000))), False),
           ('swing of the weapon 2', 'kb.bmd:blurb', ('mo_yari', path(('move', 150, 0, 0), ('z', 0x4000))), False)],
    'so': [('brush', 'so_fude.bdl', HEAD, True)],
    'vmcwd': [('base', 'vmcbs.bdl', ('', HERE), True)],
    'tn_main': [('helmet', 'tn_kabuto1.bmd', ('j_tn_atama1', HERE), True), ('helmet 2', 'tn_kabuto2.bmd', ('j_tn_atama1', HERE), False),
                ('shield', 'tn_tate1.bmd', ('j_tn_item_l1', HERE), True)],
    'um': [('telescope', 'um_scope.bdl', HAND_R, False)],
    'uo': [('letter', 'uo_letter.bdl', HAND_R, False)],
    'wz': [('mask', 'wz_kamen.bdl', ('wiz_atama_1', HERE), True)],
    'ym': [('sickle', 'ymkama.bdl', HAND_R, False)],
    'zl': [('cloth', 'cloth.bdl', ('chest', HERE), False)],
}
# the points of these joints are not shown with the body, because they are extras
APART = {'cl': ['cl_lhanda', 'cl_rhanda']}
SIZES = .25, .275, .2875, .3, .325, .375, .4625, .575, .8


def find(names, joint):
    low = [(n or '').lower() for n in names]
    return joint if isinstance(joint, int) else low.index(joint)


def pieces(files, place):
    """[(file, the joint of it that is meant or '', where it is)]"""
    split = [f.partition(':') for f in files]
    each = isinstance(place, tuple) and place[0] == 'each'
    return [(f, joint, place[1][i] if each else place) for i, (f, _, joint) in enumerate(split)]


def lay(place, model, names, joints):
    """How this model lies on a character: [(the model, for each of its joints: joint of the character, matrix there)].
    joints: where the ones of the character are while it rests. The joint -1 is the middle of the character."""
    own = model.joints_at()
    if isinstance(place, str):
        return [(model, list(range(len(own))), [HERE] * len(own))]
    if isinstance(place, list) and isinstance(place[0], dict):
        return [x for p in place for x in lay(p, model, names, joints)]
    if isinstance(place, dict):
        # these joints lie on the ones of the body, and what hangs on them comes along
        low, on, at = [(n or '').lower() for n in model.joint_names], [], []
        for j in range(len(low)):
            up = j
            while up >= 0 and low[up] not in place:
                up = model.parent[up]
            on.append(find(names, place[low[up]] if up >= 0 else sorted(place.values())[0]))
            at.append(np.linalg.inv(own[up]) @ own[j] if up >= 0 else HERE)
        return [(model, on, at)]
    if isinstance(place, tuple):
        on = find(names, place[0]) if place[0] != '' else -1
        return [(model, [on] * len(own), [place[1] @ x for x in own])]
    out = []
    for joint, before, big, long in place:
        # in the game these swing around. Here they lie the way they do when nobody moves
        on = find(names, joint)
        at = joints[on][:3, 3] + (joints[on][:3, 0] * 10 if before else 0)
        way = at - joints[find(names, before)][:3, 3] if before else joints[on][:3, 0]
        turn = path(('y', math.atan2(way[0], way[2]) * 0x8000 / math.pi), ('x', -math.atan2(way[1], math.hypot(way[0], way[2])) * 0x8000 / math.pi))
        for i, size in enumerate(SIZES):
            m = turn.copy()
            m[:3, :3] *= size * big
            m[:3, 3] = at
            m = np.linalg.inv(joints[on]) @ m
            out.append((model, [on] * len(own), [m @ x for x in own]))
            at = at + turn[:3, 2] * ((i + 1) * .03 + .25) * 40 * long
    return out


def only(model, faces, joints, those=True):
    """The faces that hang on these joints of the model, or all the others."""
    mine = {i for i, n in enumerate(model.joint_names) if (n or '').lower() in joints}
    good = [{j for j, _ in model.mix[x]} <= mine if mixed else x in mine for mixed, x in model.draw]
    f, uv, ma = faces
    keep = [i for i, t in enumerate(f) if all(good[model.which[v]] for v in t) == those]
    return [f[i] for i in keep], uv.reshape(-1, 3, 2)[keep].reshape(-1, 2), [ma[i] for i in keep]


def points(model, on, place, joints):
    """Where its points are, and which joints of the character move them."""
    w = [(joints[a] if a >= 0 else HERE) @ m for a, m in zip(on, place)]
    weights = []
    for d in model.which:
        mixed, x = model.draw[d]
        weights.append([(on[j], k) for j, k in model.mix[x]] if mixed else [(on[x], 1.)])
    return model.pose(at=w), weights
