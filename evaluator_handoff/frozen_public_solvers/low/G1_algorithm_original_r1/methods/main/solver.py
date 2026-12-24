from __future__ import annotations

import gc_lib as L

# Fixed-budget conflict-minimization coloring baseline.
# This trial changes only the deterministic TabuCol seed schedule.
SEED = 20240619
SEED_STRIDE = 104729
WALL_BACKSTOP = 43.0


def solve(data):
    colorings = []
    for idx, inst in enumerate(data['instances']):
        n = int(inst['n_vertices'])
        k = int(inst['target_k'])
        edges = [(int(e[0]), int(e[1])) for e in inst['edges']]
        adj = L.build_adj(n, edges)
        max_iters = int(inst.get('ref_max_iters', 10 ** 9))
        seed = SEED + idx * SEED_STRIDE
        color, _ = L.reference_tabucol(n, adj, k, seed, WALL_BACKSTOP, max_iters=max_iters)
        colorings.append(color)
    return {'colorings': colorings}
