from __future__ import annotations

import gc_lib as L

SEED = 20240617
PRIMARY_WALL = 37.0
RESTART_WALL = 3.5
RESTART_SEED_OFFSETS = (130363, 271829)


def _conflicts(color, edges):
    total = 0
    for u, v in edges:
        if int(color[u]) == int(color[v]):
            total += 1
    return total


def solve(data):
    colorings = []
    for inst in data['instances']:
        n = int(inst['n_vertices'])
        k = int(inst['target_k'])
        edges = [(int(e[0]), int(e[1])) for e in inst['edges']]
        adj = L.build_adj(n, edges)
        max_iters = int(inst.get('ref_max_iters', 10 ** 9))

        color, _ = L.reference_tabucol(
            n, adj, k, SEED, PRIMARY_WALL, max_iters=max_iters
        )
        best = [int(c) for c in color]
        best_conflicts = _conflicts(best, edges)

        if best_conflicts > 0:
            for offset in RESTART_SEED_OFFSETS:
                alt_color, _ = L.reference_tabucol(
                    n,
                    adj,
                    k,
                    SEED + offset,
                    RESTART_WALL,
                    max_iters=max_iters,
                )
                alt = [int(c) for c in alt_color]
                alt_conflicts = _conflicts(alt, edges)
                if alt_conflicts < best_conflicts:
                    best = alt
                    best_conflicts = alt_conflicts
                    if best_conflicts == 0:
                        break

        colorings.append(best)

    return {'colorings': colorings}
