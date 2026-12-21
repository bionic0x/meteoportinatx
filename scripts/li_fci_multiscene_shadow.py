"""Research-only FCI tracklets, 3–6 consecutive native-grid scenes.

A single sequence-wide validity intersection prevents pair-dependent component
IDs from silently changing at the middle scene. No physical cell identity.
"""
import numpy as np
import li_fci_cell_tracking_shadow as v1
import li_fci_overlap_advection_shadow as v2

UNIQUE = 'UNIQUE_OVERLAP_CANDIDATE'
HARD = {'UNKNOWN_SPLIT', 'UNKNOWN_MERGE', 'UNKNOWN_EDGE_OR_MISSING_SUPPORT'}


def links(pair):
    """Conservative consensus: disagreement/ambiguity is a break, not a bridge."""
    direct = {r['first_object_id']: r for r in pair.get('direct_tracks', [])}
    advected = {r['first_object_id']: r for r in pair.get('advected_tracks', [])}
    proposals = {}
    rejected = {}
    for i in sorted(direct.keys() | advected.keys()):
        rows = [r for r in (direct.get(i), advected.get(i)) if r is not None]
        good = [r for r in rows if r['state'] == UNIQUE]
        targets = {r['second_object_id'] for r in good}
        if any(r['state'] in HARD for r in rows):
            rejected[i] = 'UNKNOWN_SPLIT_MERGE_OR_EDGE'
        elif len(targets) != 1:
            rejected[i] = 'UNKNOWN_CONFLICT' if targets else 'UNKNOWN_ASSOCIATION'
        else:
            proposals[i] = targets.pop()
    for i, j in list(proposals.items()):
        if sum(q == j for q in proposals.values()) > 1:
            # Remove all competing links together, not just the first one.
            for k in [k for k, q in proposals.items() if q == j]:
                rejected[k] = 'UNKNOWN_NONUNIQUE_TARGET'
                del proposals[k]
    return proposals, rejected


def track_sequence(scenes, threshold_k=235., min_pixels=4, max_shift=v2.MAX_SHIFT):
    v1.require(isinstance(scenes, (list, tuple)) and 3 <= len(scenes) <= 6,
               'three to six scenes required')
    parsed = [v1.scene(s) for s in scenes]
    t0, x, y, _, _, _ = parsed[0]
    gid = scenes[0].get('grid_id')
    v1.require(isinstance(gid, str) and bool(gid), 'grid identity required')
    for i, (t, xx, yy, _, _, _) in enumerate(parsed):
        v1.require(scenes[i].get('grid_id') == gid and np.array_equal(x, xx)
                   and np.array_equal(y, yy), 'exact sequence grid required')
        if i:
            dt = (t - parsed[i-1][0]).total_seconds()
            v1.require(598 <= dt <= 602, 'consecutive ten-minute scenes required')
    common = np.logical_and.reduce([p[4] for p in parsed])
    out = dict(schema='fci-multiscene-shadow-v1', state='RESEARCH_ONLY',
               times=[s['time_utc'] for s in scenes], common_valid_fraction=float(common.mean()),
               pairs=[], tracklets=[], physical_cell_identity_verified=False,
               native_scene_provenance_authenticated=False, native_quality_verified=False,
               operational=False, ledger_eligible=False, lightning_jump=None)
    if common.mean() < .95:
        out['state'] = 'UNKNOWN_COMMON_SUPPORT'
        return out
    fixed = [dict(s, bt_valid=common.copy()) for s in scenes]
    pairs = [v2.track(a, b, threshold_k, min_pixels, max_shift)
             for a, b in zip(fixed, fixed[1:])]
    # IDs must refer to identical components across adjacent pair computations.
    for a, b in zip(pairs, pairs[1:]):
        v1.require(a['second_objects'] == b['first_objects'],
                   'middle-scene object identity mismatch')
    frames = [pairs[0]['first_objects']] + [p['second_objects'] for p in pairs]
    active = {o['object_id']: [(0, o['object_id'])] for o in frames[0]}
    completed = []
    for i, pair in enumerate(pairs):
        accepted, rejected = links(pair)
        out['pairs'].append(dict(index=i, accepted=len(accepted), rejected=rejected,
                                 translation=pair['translation']))
        next_active = {}
        for oid, path in active.items():
            if oid in accepted:
                target = accepted[oid]
                next_active[target] = path + [(i+1, target)]
            else:
                completed.append((path, rejected.get(oid, 'UNKNOWN_ASSOCIATION')))
        for o in frames[i+1]:
            oid = o['object_id']
            if oid not in next_active:
                next_active[oid] = [(i+1, oid)]
        active = next_active
    completed.extend((path, 'SEQUENCE_END') for path in active.values())
    for path, end in completed:
        if len(path) < 3:
            continue
        nodes = [dict(scene_index=i, **next(o for o in frames[i] if o['object_id'] == j))
                 for i, j in path]
        elapsed = (parsed[path[-1][0]][0] - parsed[path[0][0]][0]).total_seconds()
        distance = sum(float(np.hypot(b['x_m']-a['x_m'], b['y_m']-a['y_m']))
                       for a, b in zip(nodes, nodes[1:]))
        out['tracklets'].append(dict(nodes=nodes, end_reason=end, elapsed_seconds=elapsed,
                                     projected_path_speed_m_s=distance/elapsed,
                                     ir_bt_cooling_k_per_10min=(nodes[0]['bt_p10_k']-nodes[-1]['bt_p10_k'])*600/elapsed))
    if not out['tracklets']:
        out['state'] = 'UNKNOWN_NO_THREE_SCENE_TRACKLET'
    return out
