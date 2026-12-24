from __future__ import annotations
import time
import math
import numpy as np
try:
    import gc_lib as L
except Exception:
    L = None

SEED = 20240617
BUDGET = 40.0

def _csr(n, u, v):
    if n <= 0:
        return np.zeros(1, dtype=np.int64), np.empty(0, dtype=np.int64)
    if u.size == 0:
        return np.zeros(n + 1, dtype=np.int64), np.empty(0, dtype=np.int64)
    src = np.concatenate((u, v))
    dst = np.concatenate((v, u))
    order = np.argsort(src, kind='stable')
    adj = dst[order].astype(np.int64, copy=False)
    deg = np.bincount(src, minlength=n).astype(np.int64)
    indptr = np.empty(n + 1, dtype=np.int64)
    indptr[0] = 0
    np.cumsum(deg, out=indptr[1:])
    return indptr, adj

def _conflicts(colors, u, v):
    if u.size == 0:
        return 0
    return int(np.count_nonzero(colors[u] == colors[v]))

def _greedy(n, k, indptr, adj, deg, rng, mode):
    colors = np.full(n, -1, dtype=np.int32)
    if n == 0:
        return colors
    if mode == 0:
        noise = rng.random(n) * (float(deg.mean()) + 1.0) * 0.5
        order = np.argsort(-(deg.astype(np.float64) + noise))
    elif mode == 1:
        order = rng.permutation(n)
    else:
        order = np.argsort(-deg)
    for vv in order:
        vv = int(vv)
        neigh = adj[indptr[vv]:indptr[vv + 1]]
        if neigh.size:
            cn = colors[neigh]
            cn = cn[cn >= 0]
            if cn.size:
                cnt = np.bincount(cn, minlength=k)
                mn = int(cnt.min())
                choices = np.flatnonzero(cnt == mn)
            else:
                choices = np.arange(k)
        else:
            choices = np.arange(k)
        colors[vv] = int(choices[rng.integers(choices.size)])
    return colors

def _complete(n, k, indptr, adj, col, uncolored, rng):
    comp = col.astype(np.int32, copy=True)
    if not uncolored:
        return comp
    arr = np.asarray(uncolored, dtype=np.int64)
    degs = indptr[arr + 1] - indptr[arr]
    order = np.lexsort((rng.random(arr.size), -degs))
    arr = arr[order]
    for vv in arr:
        vv = int(vv)
        neigh = adj[indptr[vv]:indptr[vv + 1]]
        if neigh.size:
            nc = comp[neigh]
            nc = nc[nc >= 0]
            if nc.size:
                cnt = np.bincount(nc, minlength=k)
                mn = int(cnt.min())
                choices = np.flatnonzero(cnt == mn)
            else:
                choices = np.arange(k)
        else:
            choices = np.arange(k)
        comp[vv] = int(choices[rng.integers(choices.size)])
    return comp

def _tabucol(n, k, u, v, indptr, adj, colors, deadline, best_colors, best_conf, rng):
    colors = np.asarray(colors, dtype=np.int32).copy()
    counts = np.zeros((n, k), dtype=np.int32)
    if u.size:
        np.add.at(counts, (u, colors[v]), 1)
        np.add.at(counts, (v, colors[u]), 1)
    ar = np.arange(n, dtype=np.int64)
    vconf = counts[ar, colors].astype(np.int32)
    cur_conf = int(vconf.sum()) // 2
    if cur_conf < best_conf:
        best_conf = cur_conf
        best_colors = colors.copy()
    if best_conf == 0:
        return best_colors, 0
    tabu = np.full((n, k), -1, dtype=np.int32)
    base_tenure = max(5, min(60, int(math.sqrt(max(1, n)) * 0.5) + 7))
    BIG = 10 ** 8
    it = 0
    stall = 0
    while True:
        if (it & 31) == 0:
            if time.perf_counter() >= deadline:
                break
        it += 1
        confl = np.flatnonzero(vconf > 0)
        if confl.size == 0:
            best_conf = 0
            best_colors = colors.copy()
            break
        m = confl.size
        oldc = colors[confl]
        sub = counts[confl]
        delta = sub - vconf[confl][:, None]
        row = np.arange(m)
        delta[row, oldc] = BIG
        allowed = tabu[confl] <= it
        newconf = cur_conf + delta
        asp = newconf < best_conf
        allowed = allowed | asp
        cand = np.where(allowed, delta, BIG)
        best_cols = np.argmin(cand, axis=1)
        best_deltas = cand[row, best_cols]
        min_delta = int(best_deltas.min())
        if min_delta >= BIG:
            cand = delta
            best_cols = np.argmin(cand, axis=1)
            best_deltas = cand[row, best_cols]
            min_delta = int(best_deltas.min())
        verts = np.flatnonzero(best_deltas == min_delta)
        idx = int(verts[rng.integers(verts.size)])
        vtx = int(confl[idx])
        newc = int(best_cols[idx])
        old = int(colors[vtx])
        if newc == old:
            if k <= 1:
                break
            newc = (old + 1 + int(rng.integers(k - 1))) % k
        neigh = adj[indptr[vtx]:indptr[vtx + 1]]
        if neigh.size:
            cy = colors[neigh].copy()
        else:
            cy = None
        colors[vtx] = newc
        cur_conf += min_delta
        if neigh.size:
            mask_old = (cy == old)
            mask_new = (cy == newc)
            if mask_old.any():
                vconf[neigh[mask_old]] -= 1
            if mask_new.any():
                vconf[neigh[mask_new]] += 1
            counts[neigh, old] -= 1
            counts[neigh, newc] += 1
        vconf[vtx] = counts[vtx, newc]
        tenure = base_tenure + int(rng.integers(0, base_tenure + 1))
        tabu[vtx, old] = it + tenure
        if cur_conf < best_conf:
            best_conf = cur_conf
            best_colors = colors.copy()
            stall = 0
            if best_conf == 0:
                break
        else:
            stall += 1
        if stall > 20000 + n * 8:
            break
    return best_colors, best_conf

def _partialcol(n, k, u, v, indptr, adj, start_colors, deadline, best_colors, best_conf, rng):
    col = np.asarray(start_colors, dtype=np.int32).copy()
    if u.size:
        mask = col[u] == col[v]
        if mask.any():
            bad = np.unique(np.concatenate((u[mask], v[mask])))
            col[bad] = -1
    uncolored = list(map(int, np.flatnonzero(col < 0)))
    if not uncolored:
        conf = _conflicts(col, u, v)
        if conf < best_conf:
            best_conf = conf
            best_colors = col.copy()
        return best_colors, best_conf
    counts = np.zeros((n, k), dtype=np.int32)
    cmask = col >= 0
    mask_v = cmask[v]
    if mask_v.any():
        np.add.at(counts, (u[mask_v], col[v[mask_v]]), 1)
    mask_u = cmask[u]
    if mask_u.any():
        np.add.at(counts, (v[mask_u], col[u[mask_u]]), 1)
    pos = np.full(n, -1, dtype=np.int64)
    for i, x in enumerate(uncolored):
        pos[x] = i
    tabu = np.full((n, k), -1, dtype=np.int32)
    base = max(5, min(50, int(math.sqrt(max(1, n)) * 0.5) + 7))
    it = 0
    next_complete = time.perf_counter() + 0.75
    while uncolored:
        if (it & 31) == 0:
            if time.perf_counter() >= deadline:
                break
        it += 1
        idx = int(rng.integers(len(uncolored)))
        vtx = uncolored[idx]
        cnts = counts[vtx]
        allowed = tabu[vtx] <= it
        if not allowed.any():
            allowed = np.ones(k, dtype=bool)
        vals = np.where(allowed, cnts, 1000000)
        mn = int(vals.min())
        choices = np.flatnonzero(vals == mn)
        newc = int(choices[rng.integers(choices.size)])
        last = uncolored.pop()
        if last != vtx:
            uncolored[idx] = last
            pos[last] = idx
        pos[vtx] = -1
        neigh = adj[indptr[vtx]:indptr[vtx + 1]]
        if neigh.size:
            ej = neigh[col[neigh] == newc]
        else:
            ej = None
        if ej is not None and ej.size:
            for yy in ej:
                yy = int(yy)
                col[yy] = -1
                if pos[yy] < 0:
                    pos[yy] = len(uncolored)
                    uncolored.append(yy)
                ny = adj[indptr[yy]:indptr[yy + 1]]
                if ny.size:
                    counts[ny, newc] -= 1
                tabu[yy, newc] = it + base + int(rng.integers(0, base + 1))
        col[vtx] = newc
        if neigh.size:
            counts[neigh, newc] += 1
        if (it & 511) == 0:
            now = time.perf_counter()
            if now >= deadline:
                break
            if now >= next_complete:
                next_complete = now + 0.75
                comp = _complete(n, k, indptr, adj, col, uncolored, rng)
                conf = _conflicts(comp, u, v)
                if conf < best_conf:
                    best_conf = conf
                    best_colors = comp.copy()
                    if best_conf == 0:
                        return best_colors, best_conf
    if uncolored:
        comp = _complete(n, k, indptr, adj, col, uncolored, rng)
        conf = _conflicts(comp, u, v)
        if conf < best_conf:
            best_conf = conf
            best_colors = comp.copy()
    else:
        conf = _conflicts(col, u, v)
        if conf < best_conf:
            best_conf = conf
            best_colors = col.copy()
    return best_colors, best_conf

def _solve_instance(inst, rng):
    start = time.perf_counter()
    n = int(inst['n_vertices'])
    k = int(inst['target_k'])
    raw_edges = inst.get('edges', [])
    if n <= 0:
        return []
    if k <= 1:
        return [0] * n
    if len(raw_edges) == 0:
        return [0] * n
    ev = np.asarray(raw_edges, dtype=np.int64)
    u = ev[:, 0].copy()
    v = ev[:, 1].copy()
    indptr, adj = _csr(n, u, v)
    deg = np.diff(indptr).astype(np.int64)
    deadline = start + BUDGET
    best_colors = _greedy(n, k, indptr, adj, deg, rng, 0)
    best_conf = _conflicts(best_colors, u, v)
    if best_conf > 0:
        for mode in (1, 2):
            col = _greedy(n, k, indptr, adj, deg, rng, mode)
            conf = _conflicts(col, u, v)
            if conf < best_conf:
                best_conf = conf
                best_colors = col
                if best_conf == 0:
                    break
    if best_conf == 0:
        return best_colors.tolist()
    main_deadline = deadline - 4.0
    now = time.perf_counter()
    if now < main_deadline:
        tb = min(main_deadline, now + max(1.0, (main_deadline - now) * 0.35))
        best_colors, best_conf = _tabucol(n, k, u, v, indptr, adj, best_colors, tb, best_colors, best_conf, rng)
    while best_conf > 0 and time.perf_counter() < main_deadline:
        now = time.perf_counter()
        rem = main_deadline - now
        if rem < 0.3:
            break
        pc = now + max(0.4, rem * 0.45)
        best_colors, best_conf = _partialcol(n, k, u, v, indptr, adj, best_colors, pc, best_colors, best_conf, rng)
        if best_conf == 0:
            break
        now = time.perf_counter()
        rem = main_deadline - now
        if rem < 0.2:
            break
        tb = now + max(0.3, rem * 0.55)
        best_colors, best_conf = _tabucol(n, k, u, v, indptr, adj, best_colors, tb, best_colors, best_conf, rng)
    if best_conf > 0:
        now = time.perf_counter()
        if now < deadline:
            best_colors, best_conf = _tabucol(n, k, u, v, indptr, adj, best_colors, deadline, best_colors, best_conf, rng)
    return best_colors.tolist()

def solve(data):
    rng = np.random.default_rng(SEED)
    colorings = []
    for inst in data['instances']:
        t0 = time.perf_counter()
        try:
            colorings.append(_solve_instance(inst, rng))
        except Exception:
            n = int(inst.get('n_vertices', 0))
            k = int(inst.get('target_k', 1))
            if n <= 0:
                colorings.append([])
                continue
            if k <= 1:
                colorings.append([0] * n)
                continue
            raw_edges = inst.get('edges', [])
            fallback = None
            if L is not None:
                try:
                    edges = [(int(e[0]), int(e[1])) for e in raw_edges]
                    adj = L.build_adj(n, edges)
                    max_iters = int(inst.get('ref_max_iters', 10 ** 9))
                    remaining = max(0.5, 39.0 - (time.perf_counter() - t0))
                    wall = min(remaining, 35.0)
                    col, _ = L.reference_tabucol(n, adj, k, SEED, wall, max_iters=max_iters)
                    fallback = [int(c) for c in col]
                except Exception:
                    fallback = None
            if fallback is None:
                fallback = [0] * n
            colorings.append(fallback)
    return {'colorings': colorings}
