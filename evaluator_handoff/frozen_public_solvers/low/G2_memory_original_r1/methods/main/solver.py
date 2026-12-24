from __future__ import annotations

import gc_lib as L

SEED = 20240617
PRIMARY_WALL = 39.0
SECONDARY_WALL = 5.0


def _conflicts(color, edges):
    return sum(1 for u, v in edges if color[u] == color[v])


def solve(data):
    colorings = []
    for inst in data['instances']:
        n = int(inst['n_vertices'])
        k = int(inst['target_k'])
        edges = [(int(e[0]), int(e[1])) for e in inst['edges']]
        adj = L.build_adj(n, edges)
        max_iters = int(inst.get('ref_max_iters', 10 ** 9))

        best, _ = L.reference_tabucol(n, adj, k, SEED, PRIMARY_WALL, max_iters=max_iters)
        best = [int(c) for c in best]
        best_c = _conflicts(best, edges)

        if best_c > 0:
            cand, _ = L.reference_tabucol(n, adj, k, SEED + 1, SECONDARY_WALL, max_iters=max_iters)
            cand = [int(c) for c in cand]
            cand_c = _conflicts(cand, edges)
            if cand_c < best_c:
                best = cand

        colorings.append(best)
    return {'colorings': colorings}
