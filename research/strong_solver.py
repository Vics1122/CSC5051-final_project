"""Public-development candidates authored by Codex; not DeepSeek research outputs.

Five ablations share this engine. Only standard library and numpy; no data names,
precomputed assignments, external solvers, generated native code or model calls.
"""
import time
import numpy as np

STRATEGY = 'portfolio'
SEARCH_SECONDS = 39.0
SEED = 20261212


def greedy(adj, k, rng):
    n = len(adj)
    noise = rng.random(n)
    order = sorted(range(n), key=lambda v: (-len(adj[v]), float(noise[v])))
    colors = np.full(n, -1, dtype=np.int32)
    for v in order:
        values = colors[adj[v]]
        counts = np.bincount(values[values >= 0], minlength=k)
        choices = np.flatnonzero(counts == counts.min())
        colors[v] = int(choices[int(rng.integers(len(choices)))])
    return colors


def count_conflicts(colors, edge_u, edge_v):
    return int(np.count_nonzero(colors[edge_u] == colors[edge_v]))


def tabu(adj, k, start, deadline, rng, stop_stale=False):
    n = len(adj)
    colors = start.copy()
    vertices = np.arange(n)
    gamma = np.zeros((n, k), dtype=np.int32)
    for v, neighbors in enumerate(adj):
        gamma[v] = np.bincount(colors[neighbors], minlength=k)
    current = int(gamma[vertices, colors].sum()) // 2
    best, best_colors = current, colors.copy()
    expiration = np.zeros((n, k), dtype=np.int32)
    iteration, improved_at = 0, 0
    while current and time.monotonic() < deadline:
        iteration += 1
        conflicts = gamma[vertices, colors]
        active = np.flatnonzero(conflicts)
        if len(active) > 96:
            active = rng.choice(active, 96, replace=False)
        delta = gamma[active] - conflicts[active, None]
        blocked = (expiration[active] > iteration) & (current + delta >= best)
        delta[blocked] = 1000000000
        delta[np.arange(len(active)), colors[active]] = 1000000000
        least = int(delta.min())
        if least == 1000000000:
            delta = gamma[active] - conflicts[active, None]
            delta[np.arange(len(active)), colors[active]] = 1000000000
            least = int(delta.min())
        ties = np.flatnonzero(delta.ravel() == least)
        flat = int(ties[int(rng.integers(len(ties)))])
        v, new = int(active[flat // k]), flat % k
        old = int(colors[v])
        current += int(gamma[v, new] - gamma[v, old])
        colors[v] = new
        gamma[adj[v], old] -= 1
        gamma[adj[v], new] += 1
        expiration[v, old] = iteration + int(rng.integers(1, 11)) + int(0.6 * current)
        if current < best:
            best, best_colors, improved_at = current, colors.copy(), iteration
        if stop_stale and iteration - improved_at > 3000:
            break
    return best_colors, best, iteration


def perturb(colors, adj, k, rng, strength):
    changed = colors.copy()
    active = [v for v, neighbors in enumerate(adj) if np.any(colors[neighbors] == colors[v])]
    if active:
        chosen = rng.choice(active, min(len(active), strength), replace=False)
        changed[chosen] = rng.integers(k, size=len(chosen))
    return changed


def gpx(first, second, adj, k, rng):
    # Alternate largest remaining parental color classes; local search repairs conflicts.
    n = len(first)
    child = np.full(n, -1, dtype=np.int32)
    remaining = np.ones(n, dtype=bool)
    parents = [first, second]
    for c in range(k):
        parent = parents[c % 2]
        counts = np.bincount(parent[remaining], minlength=k)
        ties = np.flatnonzero(counts == counts.max())
        selected = int(ties[int(rng.integers(len(ties)))])
        mask = remaining & (parent == selected)
        child[mask] = c
        remaining[mask] = False
    leftover = np.flatnonzero(remaining).tolist()
    leftover.sort(key=lambda v: -len(adj[v]))
    for v in leftover:
        values = child[adj[v]]
        counts = np.bincount(values[values >= 0], minlength=k)
        ties = np.flatnonzero(counts == counts.min())
        child[v] = int(ties[int(rng.integers(len(ties)))])
    return child


def partial_search(start, adj, k, deadline, rng):
    # A second landscape: proper partial coloring, minimizing uncolored vertices.
    n = len(start)
    colors = start.copy()
    for v in rng.permutation(n):
        if colors[v] >= 0 and np.any(colors[adj[v]] == colors[v]):
            colors[v] = -1
    gamma = np.zeros((n, k), dtype=np.int32)
    for v, neighbors in enumerate(adj):
        values = colors[neighbors]
        gamma[v] = np.bincount(values[values >= 0], minlength=k)
    best = int(np.count_nonzero(colors < 0))
    best_partial = colors.copy()
    expiration = np.zeros((n, k), dtype=np.int32)
    iteration = 0
    while best and time.monotonic() < deadline:
        iteration += 1
        active = np.flatnonzero(colors < 0)
        current = len(active)
        if not current:
            best_partial = colors.copy()
            break
        if current > 64:
            active = rng.choice(active, 64, replace=False)
        cost = gamma[active].copy()
        cost[(expiration[active] > iteration) & (current - 1 + cost >= best)] = 1000000000
        least = int(cost.min())
        if least == 1000000000:
            cost = gamma[active].copy()
            least = int(cost.min())
        ties = np.flatnonzero(cost.ravel() == least)
        flat = int(ties[int(rng.integers(len(ties)))])
        v, new = int(active[flat // k]), flat % k
        displaced = adj[v][colors[adj[v]] == new]
        for w in displaced:
            colors[w] = -1
            gamma[adj[w], new] -= 1
            expiration[w, new] = iteration + int(rng.integers(1, 11)) + int(0.6 * current)
        colors[v] = new
        gamma[adj[v], new] += 1
        uncolored = current - 1 + len(displaced)
        if uncolored < best:
            best, best_partial = uncolored, colors.copy()
    for v in np.flatnonzero(best_partial < 0):
        values = best_partial[adj[v]]
        counts = np.bincount(values[values >= 0], minlength=k)
        best_partial[v] = int(np.argmin(counts))
    return best_partial


def solve_instance(inst):
    started = time.monotonic()
    deadline = started + SEARCH_SECONDS
    n, k = int(inst['n_vertices']), int(inst['target_k'])
    if k <= 1:
        return [0] * n
    edges = np.asarray(inst['edges'], dtype=np.int32).reshape(-1, 2)
    lists = [[] for _ in range(n)]
    for u, v in edges:
        lists[int(u)].append(int(v))
        lists[int(v)].append(int(u))
    adj = [np.asarray(v, dtype=np.int32) for v in lists]
    rng = np.random.default_rng(SEED)
    edge_u, edge_v = edges[:, 0], edges[:, 1]
    best_colors = greedy(adj, k, rng)
    best = count_conflicts(best_colors, edge_u, edge_v)
    if not best:
        return [int(c) for c in best_colors]
    if STRATEGY == 'numpy_tabu':
        colors, score, _ = tabu(adj, k, best_colors, deadline, rng)
        return [int(c) for c in colors]
    population = []
    attempt = 0
    while best and time.monotonic() < deadline - 0.02:
        remaining = deadline - time.monotonic()
        if STRATEGY == 'multistart':
            start = greedy(adj, k, rng)
            seconds = min(6.0, remaining)
        elif STRATEGY == 'ils':
            start = best_colors if attempt == 0 else perturb(best_colors, adj, k, rng, 3 + attempt % 17)
            seconds = min(4.0, remaining)
        elif STRATEGY == 'gpx':
            if len(population) >= 3:
                indices = rng.choice(len(population), 2, replace=False)
                start = gpx(population[int(indices[0])][1], population[int(indices[1])][1], adj, k, rng)
            else:
                start = greedy(adj, k, rng)
            seconds = min(3.5, remaining)
        else:
            phase = attempt % 4
            if phase == 0 or not population:
                start = greedy(adj, k, rng)
            elif phase == 1:
                start = perturb(best_colors, adj, k, rng, 4 + attempt % 13)
            elif phase == 2 and len(population) >= 2:
                indices = rng.choice(len(population), 2, replace=False)
                start = gpx(population[int(indices[0])][1], population[int(indices[1])][1], adj, k, rng)
            else:
                start = partial_search(best_colors, adj, k, min(deadline - 0.05, time.monotonic() + 1.5), rng)
            seconds = min(3.5, deadline - time.monotonic())
        if seconds <= 0:
            break
        colors, score, _ = tabu(adj, k, start, min(deadline, time.monotonic() + seconds), rng, True)
        # Every engine maintains best-so-far; selection uses actual edge counts.
        score = count_conflicts(colors, edge_u, edge_v)
        if score < best:
            best, best_colors = score, colors.copy()
        if not any(np.array_equal(colors, entry[1]) for entry in population):
            population.append((score, colors.copy()))
            population.sort(key=lambda entry: entry[0])
            population = population[:8]
        attempt += 1
    return [int(c) for c in best_colors]


def solve(data):
    return {'colorings': [solve_instance(inst) for inst in data['instances']]}
