from __future__ import annotations
import time
import numpy as np
import gc_lib as L

SEED = 20240617
BUDGET = 40.0
CHUNK = 32
BIG = 100000000
MEM_LIMIT = 20000000

def _build(n, edges):
    m = len(edges)
    if m == 0:
        z = np.empty(0, dtype=np.int32)
        return z, z, z, np.zeros(n + 1, dtype=np.int32), z, z, np.zeros(n + 1, dtype=np.int32)
    eu = np.fromiter((int(e[0]) for e in edges), dtype=np.int32, count=m)
    ev = np.fromiter((int(e[1]) for e in edges), dtype=np.int32, count=m)
    src = np.concatenate([eu, ev])
    dst = np.concatenate([ev, eu])
    order = np.argsort(src, kind='mergesort')
    nbr = dst[order].astype(np.int32, copy=False)
    deg = np.bincount(src, minlength=n).astype(np.int32)
    indptr = np.zeros(n + 1, dtype=np.int32)
    np.cumsum(deg, out=indptr[1:])
    row_ids = np.repeat(np.arange(n, dtype=np.int32), deg)
    eids = np.concatenate([np.arange(m, dtype=np.int32), np.arange(m, dtype=np.int32)])
    enbr = eids[order].astype(np.int32, copy=False)
    return eu, ev, nbr, indptr, row_ids, enbr, indptr

def _conflicts(color, u, v):
    if u.size == 0:
        return 0
    return int(np.count_nonzero(color[u] == color[v]))

def _counts(n, k, color, nbr, row_ids):
    counts = np.zeros((n, k), dtype=np.int32)
    if row_ids.size:
        np.add.at(counts, (row_ids, color[nbr]), 1)
    return counts

def _conf_state(color, u, v, n):
    if u.size == 0:
        return np.zeros(0, dtype=bool), np.zeros(n, dtype=np.int32), 0
    conf_e = color[u] == color[v]
    conflict = int(np.count_nonzero(conf_e))
    cvc = np.zeros(n, dtype=np.int32)
    if conflict:
        endpoints = np.concatenate([u[conf_e], v[conf_e]])
        cvc = np.bincount(endpoints, minlength=n).astype(np.int32)
    return conf_e, cvc, conflict

def _tabucol(color, n, k, u, v, nbr, indptr, row_ids, enbr, eptr, deadline, rng, tenure_base=10):
    color = color.copy()
    if u.size == 0:
        return color, 0
    counts = _counts(n, k, color, nbr, row_ids)
    conf_e, cvc, conflict = _conf_state(color, u, v, n)
    best = color.copy()
    best_conf = conflict
    if best_conf == 0:
        return best, 0
    tabu = np.zeros((n, k), dtype=np.int32)
    it = 0
    while conflict > 0 and time.perf_counter() < deadline:
        for _ in range(CHUNK):
            it += 1
            active = np.nonzero(cvc > 0)[0]
            if active.size == 0:
                break
            old = color[active]
            cnt = counts[active]
            ar = np.arange(active.size)
            oldcnt = cnt[ar, old]
            delta = cnt - oldcnt[:, None]
            delta[ar, old] = BIG
            tabu_mask = tabu[active] > it
            aspir = (conflict + delta) < best_conf
            valid = (~tabu_mask) | aspir
            valid[ar, old] = False
            if not np.any(valid):
                valid = np.ones_like(delta, dtype=bool)
                valid[ar, old] = False
            d = np.where(valid, delta, BIG)
            minval = d.min()
            if minval >= BIG:
                break
            idx = np.argwhere(d == minval)
            if idx.shape[0] > 1:
                pick = int(rng.integers(0, idx.shape[0]))
                vi = int(idx[pick, 0])
                ci = int(idx[pick, 1])
            else:
                vi = int(idx[0, 0])
                ci = int(idx[0, 1])
            vv = int(active[vi])
            oldc = int(old[vi])
            newc = int(ci)
            color[vv] = newc
            s = int(indptr[vv])
            e = int(indptr[vv + 1])
            if e > s:
                nb = nbr[s:e]
                np.add.at(counts, (nb, oldc), -1)
                np.add.at(counts, (nb, newc), 1)
            s2 = int(eptr[vv])
            e2 = int(eptr[vv + 1])
            if e2 > s2:
                eids = enbr[s2:e2]
                aa = u[eids]
                bb = v[eids]
                new_conf = color[aa] == color[bb]
                old_conf = conf_e[eids]
                diff = new_conf.astype(np.int8) - old_conf.astype(np.int8)
                if np.any(diff):
                    conf_e[eids] = new_conf
                    conflict += int(diff.sum())
                    np.add.at(cvc, aa, diff)
                    np.add.at(cvc, bb, diff)
            ten = int(tenure_base) + int(rng.integers(0, 10)) + int(0.6 * active.size)
            tabu[vv, oldc] = it + ten
            if conflict < best_conf:
                best_conf = conflict
                best = color.copy()
                if best_conf == 0:
                    break
        if best_conf == 0:
            break
    return best, best_conf

def _greedy(n, k, nbr, indptr, rng, mode):
    if k <= 0:
        return np.zeros(n, dtype=np.int32)
    deg = indptr[1:] - indptr[:-1]
    if mode == 0:
        order = np.argsort(-deg + rng.random(n) * 0.01)
    else:
        order = rng.permutation(n)
    color = np.full(n, -1, dtype=np.int32)
    for vv in order:
        vv = int(vv)
        nb = nbr[indptr[vv]:indptr[vv + 1]]
        if nb.size == 0:
            color[vv] = int(rng.integers(0, k))
        else:
            nbc = color[nb]
            nbc = nbc[nbc >= 0]
            if nbc.size == 0:
                color[vv] = int(rng.integers(0, k))
            else:
                cnt = np.bincount(nbc, minlength=k)
                minc = cnt.min()
                cand = np.nonzero(cnt == minc)[0]
                if cand.size > 1:
                    color[vv] = int(cand[int(rng.integers(0, cand.size))])
                else:
                    color[vv] = int(cand[0])
    return color

def _perturb(color, n, k, u, v, rng, strength):
    color = color.copy()
    if n == 0:
        return color
    conf_e = color[u] == color[v]
    if np.any(conf_e):
        active = np.unique(np.concatenate([u[conf_e], v[conf_e]]))
    else:
        active = np.empty(0, dtype=np.int32)
    q_rand = max(1, int(strength * n))
    q_rand = min(n, q_rand)
    chosen = rng.choice(n, size=q_rand, replace=False)
    if active.size > 0:
        q_act = max(1, int(0.35 * active.size))
        q_act = min(active.size, q_act)
        chosen = np.concatenate([chosen, rng.choice(active, size=q_act, replace=False)])
    chosen = np.unique(chosen.astype(np.int32))
    if chosen.size == 0:
        return color
    old = color[chosen]
    if k > 1:
        r = rng.integers(0, k - 1, size=chosen.size, dtype=np.int32)
        new = r + (r >= old).astype(np.int32)
        color[chosen] = new
    else:
        color[chosen] = 0
    return color

def solve(data):
    colorings = []
    insts = data['instances']
    for idx, inst in enumerate(insts):
        t0 = time.perf_counter()
        deadline = t0 + BUDGET
        n = int(inst['n_vertices'])
        k = int(inst['target_k'])
        edges_raw = inst.get('edges', [])
        edges = [(int(e[0]), int(e[1])) for e in edges_raw]
        m = len(edges)
        if n <= 0:
            colorings.append([])
            continue
        if k <= 1:
            colorings.append([0] * n)
            continue
        if m == 0:
            colorings.append([0] * n)
            continue
        if n * k > MEM_LIMIT:
            adj = L.build_adj(n, edges)
            left = max(1.0, deadline - time.perf_counter())
            col, _ = L.reference_tabucol(n, adj, k, SEED + idx * 97, left, max_iters=int(inst.get('ref_max_iters', 10 ** 9)))
            colorings.append([int(x) for x in col])
            continue
        eu, ev, nbr, indptr, row_ids, enbr, eptr = _build(n, edges)
        rng = np.random.default_rng(SEED + idx * 1000003 + n * 17 + k * 101)
        best = rng.integers(0, k, size=n, dtype=np.int32)
        best_conf = _conflicts(best, eu, ev)
        if n <= 6000:
            for mode in (0, 1):
                g = _greedy(n, k, nbr, indptr, rng, mode)
                c = _conflicts(g, eu, ev)
                if c < best_conf:
                    best_conf = c
                    best = g.copy()
                    if best_conf == 0:
                        break
        if best_conf == 0:
            colorings.append([int(x) for x in best])
            continue
        now = time.perf_counter()
        total_left = deadline - now
        if total_left > 8.0 and m <= 500000:
            ref_alloc = min(18.0, max(6.0, 0.45 * total_left))
            ref_deadline = min(deadline - 2.0, now + ref_alloc)
            if ref_deadline > now + 1.0:
                try:
                    adj = L.build_adj(n, edges)
                    seed_ref = SEED + idx * 97 + 17
                    col_ref, _ = L.reference_tabucol(n, adj, k, seed_ref, ref_deadline - now, max_iters=int(inst.get('ref_max_iters', 10 ** 9)))
                    arr = np.asarray(col_ref, dtype=np.int32)
                    if arr.size == n:
                        c = _conflicts(arr, eu, ev)
                        if c < best_conf:
                            best_conf = c
                            best = arr.copy()
                            if best_conf == 0:
                                colorings.append([int(x) for x in best])
                                continue
                except Exception:
                    pass
        if best_conf > 0:
            avgdeg = (2.0 * m) / max(1, n)
            if n <= 800:
                slice_len = 2.0
                seeds = 4
            elif n <= 3000:
                slice_len = 4.0
                seeds = 3
            elif n <= 10000:
                slice_len = 6.0
                seeds = 2
            else:
                slice_len = 10.0
                seeds = 1
            seeds_done = 0
            while seeds_done < seeds and best_conf > 0 and time.perf_counter() < deadline - 0.5:
                now = time.perf_counter()
                remain = deadline - now
                if remain < 1.0:
                    break
                if seeds_done == 0:
                    start_col = best.copy()
                elif n <= 6000 and seeds_done % 2 == 1:
                    start_col = _greedy(n, k, nbr, indptr, rng, seeds_done % 2)
                else:
                    start_col = rng.integers(0, k, size=n, dtype=np.int32)
                sl = min(slice_len, max(0.5, remain / max(1, seeds - seeds_done + 1)))
                sd = min(deadline - 0.3, time.perf_counter() + sl)
                ten_base = 5 + 5 * (seeds_done % 3)
                cand, cc = _tabucol(start_col, n, k, eu, ev, nbr, indptr, row_ids, enbr, eptr, sd, rng, tenure_base=ten_base)
                if cc < best_conf:
                    best_conf = cc
                    best = cand.copy()
                    if best_conf == 0:
                        break
                seeds_done += 1
            cycle = 0
            while best_conf > 0 and time.perf_counter() < deadline - 0.5:
                now = time.perf_counter()
                remain = deadline - now
                if remain < 0.8:
                    break
                if n <= 1000:
                    sl = 1.5 + (cycle % 3) * 0.5
                elif n <= 5000:
                    sl = 2.5 + (cycle % 3) * 0.8
                else:
                    sl = 4.0 + (cycle % 3) * 1.5
                sl = min(sl, remain - 0.2)
                if sl < 0.5:
                    break
                sd = time.perf_counter() + sl
                if cycle == 0:
                    start_col = best.copy()
                else:
                    strength = 0.01 + 0.004 * (cycle % 5) + min(0.03, 0.2 * avgdeg / max(1.0, k * 10.0))
                    start_col = _perturb(best, n, k, eu, ev, rng, strength)
                ten_base = 8 + (cycle % 4) * 3
                cand, cc = _tabucol(start_col, n, k, eu, ev, nbr, indptr, row_ids, enbr, eptr, sd, rng, tenure_base=ten_base)
                if cc < best_conf:
                    best_conf = cc
                    best = cand.copy()
                    if best_conf == 0:
                        break
                cycle += 1
        colorings.append([int(x) for x in best])
    return {'colorings': colorings}