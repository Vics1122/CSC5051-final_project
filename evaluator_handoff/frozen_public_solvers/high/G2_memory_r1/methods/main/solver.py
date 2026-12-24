from __future__ import annotations

import time
import numpy as np
import gc_lib as L

SEED = 20240617
GRAPH_LIMIT = 40.5


def _prepare(n, edges):
    if n <= 0:
        z = np.zeros(0, dtype=np.int32)
        return z, z, z, np.zeros(1, dtype=np.int64)
    if edges is None or len(edges) == 0:
        z = np.zeros(0, dtype=np.int32)
        return z, z, z, np.zeros(n + 1, dtype=np.int64)
    e = np.asarray(edges, dtype=np.int64)
    if e.size == 0:
        z = np.zeros(0, dtype=np.int32)
        return z, z, z, np.zeros(n + 1, dtype=np.int64)
    if e.ndim == 1:
        e = e.reshape((-1, 2))
    u = e[:, 0].astype(np.int32)
    v = e[:, 1].astype(np.int32)
    keep = (u >= 0) & (u < n) & (v >= 0) & (v < n) & (u != v)
    u = u[keep]
    v = v[keep]
    if u.size == 0:
        z = np.zeros(0, dtype=np.int32)
        return u, v, z, np.zeros(n + 1, dtype=np.int64)
    src = np.concatenate((u, v))
    dst = np.concatenate((v, u))
    order = np.argsort(src, kind='stable')
    adj = dst[order].astype(np.int32)
    deg = np.bincount(src, minlength=n).astype(np.int64)
    off = np.empty(n + 1, dtype=np.int64)
    off[0] = 0
    np.cumsum(deg, out=off[1:])
    return u, v, adj, off


def _total(u, v, colors):
    if u.size == 0:
        return 0
    return int(np.count_nonzero(colors[u] == colors[v]))


def _counts(n, k, u, v, colors):
    counts = np.zeros((n, k), dtype=np.int32)
    if u.size:
        np.add.at(counts, (u, colors[v]), 1)
        np.add.at(counts, (v, colors[u]), 1)
    return counts


def _random_balanced(n, k, rng):
    if n <= 0:
        return np.zeros(0, dtype=np.int32)
    base = (np.arange(n, dtype=np.int32) % np.int32(k)).astype(np.int32)
    rng.shuffle(base)
    return base


def _greedy(n, k, adj, off, rng, order):
    colors = np.full(n, -1, dtype=np.int32)
    for vv in order:
        v = int(vv)
        lo = int(off[v])
        hi = int(off[v + 1])
        if hi > lo:
            nei = adj[lo:hi]
            nc = colors[nei]
            nc = nc[nc >= 0]
            if nc.size:
                cnt = np.bincount(nc, minlength=k).astype(np.int64)
                m = int(cnt.min())
                cand = np.flatnonzero(cnt == m)
            else:
                cand = np.arange(k, dtype=np.int32)
        else:
            cand = np.arange(k, dtype=np.int32)
        colors[v] = int(cand[int(rng.integers(0, cand.size))])
    return colors


def _perturb(colors, n, k, rng, strength, conflict_vertices):
    new = colors.copy()
    if n <= 0 or k <= 1:
        return new
    num = int(n * strength)
    if num < 1:
        num = 1
    if num > n:
        num = n
    if conflict_vertices is not None and conflict_vertices.size and rng.random() < 0.7:
        pool = conflict_vertices
        if pool.size >= num:
            sel = rng.choice(pool, size=num, replace=False)
        else:
            mask = np.ones(n, dtype=bool)
            mask[pool] = False
            others = np.flatnonzero(mask)
            need = num - pool.size
            if need > others.size:
                need = others.size
            if need > 0:
                extra = rng.choice(others, size=need, replace=False)
                sel = np.concatenate((pool, extra))
            else:
                sel = pool
    else:
        sel = rng.choice(n, size=num, replace=False)
    if sel.size:
        old = new[sel]
        c = rng.integers(0, k - 1, size=sel.size)
        c = c + (c >= old).astype(np.int64)
        new[sel] = c.astype(np.int32)
    return new


def _search(n, k, u, v, adj, off, colors, deadline, rng, best_total, best_colors):
    colors = np.asarray(colors, dtype=np.int32).copy()
    counts = _counts(n, k, u, v, colors)
    total = _total(u, v, colors)
    if total < best_total:
        best_total = total
        best_colors = colors.copy()
    if best_total == 0:
        return best_total, best_colors
    tabu = np.zeros((n, k), dtype=np.int32)
    ar = np.arange(n, dtype=np.int32)
    it = 0
    last_improve = 0
    stagnation_limit = max(2000, min(50000, 40 * n))
    while True:
        if time.perf_counter() > deadline:
            break
        cur_conf = counts[ar, colors]
        cv = np.flatnonzero(cur_conf > 0)
        if cv.size == 0:
            best_total = 0
            best_colors = colors.copy()
            break
        old = colors[cv]
        block = counts[cv]
        rows = np.arange(cv.size)
        base = block[rows, old]
        deltas = block - base[:, None]
        deltas[rows, old] = 1000000000
        is_tabu = tabu[cv] > it
        asp = (total + deltas) < best_total
        allowed = (~is_tabu) | asp
        masked = np.where(allowed, deltas, 1000000000)
        min_delta = int(masked.min())
        if min_delta >= 1000000000:
            masked = deltas
            min_delta = int(masked.min())
        flat = np.flatnonzero(masked == min_delta)
        idx = int(flat[int(rng.integers(0, flat.size))])
        vi = idx // k
        c = idx % k
        vtx = int(cv[vi])
        old_color = int(colors[vtx])
        delta = int(deltas[vi, c])
        nei = adj[int(off[vtx]):int(off[vtx + 1])]
        if nei.size:
            counts[nei, old_color] -= 1
            counts[nei, c] += 1
        colors[vtx] = c
        total += delta
        tenure = int(0.6 * cv.size) + int(rng.integers(1, 11))
        if tenure < 1:
            tenure = 1
        tabu[vtx, old_color] = it + tenure
        it += 1
        if total < best_total:
            best_total = total
            best_colors = colors.copy()
            last_improve = it
            if best_total == 0:
                break
        if it - last_improve > stagnation_limit:
            strength = 0.02 + 0.02 * ((it // stagnation_limit) % 10)
            if strength > 0.25:
                strength = 0.25
            cur_conf = counts[ar, colors]
            cvv = np.flatnonzero(cur_conf > 0)
            colors = _perturb(best_colors, n, k, rng, strength, cvv)
            counts = _counts(n, k, u, v, colors)
            total = _total(u, v, colors)
            tabu.fill(0)
            last_improve = it
            if total < best_total:
                best_total = total
                best_colors = colors.copy()
                if best_total == 0:
                    break
            if (it // stagnation_limit) % 6 == 5:
                colors = _random_balanced(n, k, rng)
                counts = _counts(n, k, u, v, colors)
                total = _total(u, v, colors)
                last_improve = it
                if total < best_total:
                    best_total = total
                    best_colors = colors.copy()
                    if best_total == 0:
                        break
    return best_total, best_colors


def solve(data):
    out = []
    for idx, inst in enumerate(data['instances']):
        start = time.perf_counter()
        deadline = start + GRAPH_LIMIT
        n = int(inst['n_vertices'])
        k = int(inst['target_k'])
        if n <= 0:
            out.append([])
            continue
        if k <= 1:
            out.append([0] * n)
            continue
        edges = inst['edges']
        u, v, adj, off = _prepare(n, edges)
        rng = np.random.default_rng(SEED + idx * 1000003)
        best_colors = _random_balanced(n, k, rng)
        best_total = _total(u, v, best_colors)
        if best_total > 0 and time.perf_counter() < deadline - 1.0:
            deg = (off[1:] - off[:-1]).astype(np.float64)
            trials = 4 if n <= 2000 else 2
            for mode in range(trials):
                if best_total == 0:
                    break
                if time.perf_counter() > deadline - 0.4:
                    break
                if mode == 0:
                    order = np.lexsort((rng.random(n), -deg))
                elif mode == 1:
                    order = rng.permutation(n)
                elif mode == 2:
                    order = np.lexsort((rng.random(n), deg))
                else:
                    order = rng.permutation(n)
                cols = _greedy(n, k, adj, off, rng, order)
                tot = _total(u, v, cols)
                if tot < best_total:
                    best_total = tot
                    best_colors = cols
        if best_total > 0 and time.perf_counter() < deadline - 0.2:
            best_total, best_colors = _search(n, k, u, v, adj, off, best_colors, deadline, rng, best_total, best_colors)
        out.append(best_colors.tolist())
    return {'colorings': out}
