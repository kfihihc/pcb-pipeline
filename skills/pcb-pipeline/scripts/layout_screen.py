"""Read-only layout screening for straight tracks on a KiCad board. No gate thresholds."""
import argparse
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import sys

NM = 1_000_000


def runs(tracks):
    """Group by integer direction and line intercept before merging split tracks."""
    groups = defaultdict(list)
    for net, layer, width, (x, y), (a, b) in tracks:
        dx, dy = a - x, b - y
        scale = math.gcd(dx, dy)
        if not scale:
            continue
        if dx < 0 or (dx == 0 and dy < 0):
            scale *= -1
        u, v = dx // scale, dy // scale
        groups[layer, u, v, u*y - v*x, net, width].append(
            sorted((u*x + v*y, u*a + v*b)))
    for key, spans in sorted(groups.items()):
        spans.sort()
        start, end = spans[0]
        for lo, hi in spans[1:]:
            if lo > end:
                yield (*key, start, end)
                start = lo
            end = max(end, hi)
        yield (*key, start, end)


def parallel(tracks, factor, minimum, exempt, focus):
    results = []
    directions = defaultdict(list)
    for layer, u, v, offset, net, width, start, end in runs(tracks):
        directions[layer, u, v].append((offset, net, width, start, end))
    for (layer, u, v), group in directions.items():
        norm = math.hypot(u, v)
        largest = max(row[2] for row in group)
        for i, (offset, n, w, start, end) in enumerate(group):
            for j in range(i+1, len(group)):
                other, m, z, a, b = group[j]
                pitch = (other-offset)/norm
                if pitch >= largest*factor:
                    break
                if n == m or (focus and not focus.intersection((n, m))) or frozenset((n, m)) in exempt:
                    continue
                lo, hi = max(a, start), min(b, end)
                length = (hi-lo)/norm/NM
                if length < minimum or pitch >= max(w, z)*factor:
                    continue
                p, q = (lo+hi)/2, (offset+other)/2
                results.append(dict(layer=layer, nets=[n,m], widths_mm=[w/NM,z/NM],
                    pitch_mm=round(pitch/NM,6), edge_gap_mm=round((pitch-(w+z)/2)/NM,6),
                    overlap_mm=round(length,6), mid_mm=[round(t/(norm**2*NM),6)
                        for t in (u*p-v*q, v*p+u*q)]))
    return sorted(results, key=lambda r: -r['overlap_mm'])


def positive(value):
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("expected a positive finite number")
    return number


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('board', type=Path)
    parser.add_argument('--net', action='append', default=[], help='focus on any pair involving this net')
    parser.add_argument('--pair', nargs=2, action='append', default=[], help='exempt only this coupled pair')
    parser.add_argument('--factor', type=positive, default=3., help='pitch / larger width')
    parser.add_argument('--min-mm', type=positive, default=3., help='minimum parallel length')
    parser.add_argument('--stub', type=positive, nargs=3, action='append', default=[],
                        metavar=('LENGTH_MM','RISE_NS','PS_PER_MM'), help='screen a measured branch')
    args = parser.parse_args()
    if not args.board.is_file():
        parser.error('board file not found')
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'kit'))
    import kicad_compat as kc
    board = kc.load_board(args.board)
    if not board:
        parser.error('could not load board')
    tracks, arcs, drills = [], [], []
    for t in board.GetTracks():
        net = t.GetNetname()
        if kc.is_via(t):
            drills.append(t.GetDrillValue()/NM)
        elif isinstance(t, kc.pcbnew.PCB_ARC):
            arcs.append(net)
        else:
            p, q = t.GetStart(), t.GetEnd()
            tracks.append((net, board.GetLayerName(t.GetLayer()), t.GetWidth(), (p.x,p.y), (q.x,q.y)))
    focus = set(args.net)
    pairs = {frozenset(pair) for pair in args.pair}
    missing = (focus.union(*pairs) - {t[0] for t in tracks})
    if missing or any(len(pair) != 2 for pair in pairs):
        parser.error(f'check distinct net names and straight tracks, missing {sorted(missing)}')
    print(json.dumps(dict(
        advisory_only=True, coordinates='KiCad absolute mm',
        sha256=hashlib.sha256(args.board.read_bytes()).hexdigest(),
        excluded_arc_count=len(arcs), straight_count=len(tracks),
        min_width_mm=min((t[2]/NM for t in tracks), default=None),
        min_via_drill_mm=min(drills, default=None),
        factor=args.factor, min_overlap_mm=args.min_mm, focus=sorted(focus), exempt=args.pair,
        parallel=parallel(tracks, args.factor, args.min_mm, pairs, focus),
        supplied_branches=[dict(length_mm=l, rise_ns=r, ps_per_mm=d,
            delay_ps=l*d, target_ps=r*50, within_target=l*d <= r*50) for l,r,d in args.stub]
    ), indent=2, ensure_ascii=False, allow_nan=False))


if __name__ == '__main__':
    main()
