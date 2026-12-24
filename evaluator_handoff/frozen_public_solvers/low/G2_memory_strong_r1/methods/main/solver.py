'''Vectorized iterated-local-search coloring solver.'''
from __future__ import annotations

import time

import numpy as np

import gc_lib as L  # noqa: F401

SEED_BASE = 20240617
TOTAL_CAP = 45.0
HEADROOM = 4.0


def _adjacency(n, eu, ev):
    src = np.concatenate([eu, ev])
    dst = np.concatenate([ev, eu])
    order = np.argsort(src, kind='stable')
    src_sorted = src[order]
    dst_sorted = dst[order]
    counts = np.bincount(src_sorted, minlength=n)
    ptr = np.zeros(n + 1, dtype=np.int64)
    np.cumsum(counts, out=ptr[1:])
    return ptr, dst_sorted.astype(np.int64)


def _rebuild(n, k, c, eu, ev):
    count_vc = np.zeros((n, k), dtype=np.int32)
    if eu.size:
        flat_u = eu.astype(np.int64) * k + c[ev].astype(np.int64)
        flat_v = ev.astype(np.int64) * k + c[eu].astype(np.int64)
        bc = np.bincount(flat_u, minlength=n * k).astype(np.int32)
        bc += np.bincount(flat_v, minlength=n * k).astype(np.int32)
        count_vc += bc.reshape(n, k)
    ar = np.arange(n, dtype=np.int64)
    gamma = count_vc[ar, c.astype(np.int64)]
    total = int(gamma.sum()) // 2
    return count_vc, gamma, total


def _greedy(n, k, ptr, adj, rng):
    deg = (ptr[1:] - ptr[:-1]).astype(np.float64)
    order = np.lexsort((rng.random(n), -deg))
    c = -np.ones(n, dtype=np.int32)
    counts = np.zeros((n, k), dtype=np.int32)
    for v in order:
        v = int(v)
        row = counts[v]
        m = int(row.min())
        cand = np.flatnonzero(row == m)
        col = int(cand[rng.integers(cand.size)])
        c[v] = col
        nb = adj[ptr[v]:ptr[v + 1]]
        if nb.size:
            uncol = nb[c[nb] < 0]
            if uncol.size:
                counts[uncol, col] += 1
    return c


def _solve_one(n, k, eu, ev, deadline, rng):
    ptr, adj = _adjacency(n, eu, ev)
    c = _greedy(n, k, ptr, adj, rng)
    count_vc, gamma, total = _rebuild(n, k, c, eu, ev)
    best_c = c.copy()
    best_conf = total
    best_gamma = gamma.copy()
    if best_conf == 0:
        return best_c
    if time.monotonic() > deadline:
        return best_c
    tabu_until = np.zeros((n, k), dtype=np.int64)
    stall = 0
    perturb_radius = 1
    it = 0
    stall_limit = 1500 + 5 * n
    while True:
        if (it & 31) == 0 and time.monotonic() > deadline:
            break
        it += 1
        conf = np.nonzero(gamma > 0)[0]
        if conf.size == 0:
            return c
        if conf.size > 4000:
            conf = conf[rng.choice(conf.size, size=4000, replace=False)]
        d = count_vc[conf].astype(np.float64) - gamma[conf].astype(np.float64)[:, None]
        cc = c[conf].astype(np.int64)
        d[np.arange(conf.size), cc] = np.inf
        tm = tabu_until[conf] > it
        asp = (total + d) < best_conf
        adm = (~tm) | asp
        if not adm.any():
            v = int(conf[rng.integers(conf.size)])
            old = int(c[v])
            new = int(rng.integers(k - 1))
            if new >= old:
                new += 1
        else:
            dd = np.where(adm, d, np.inf)
            dd += rng.random(dd.shape) * 1e-6
            flat = int(np.argmin(dd))
            v = int(conf[flat // k])
            new = int(flat % k)
        old = int(c[v])
        old_g = int(gamma[v])
        nb = adj[ptr[v]:ptr[v + 1]]
        if nb.size:
            count_vc[nb, old] -= 1
            count_vc[nb, new] += 1
            gamma[nb] = count_vc[nb, c[nb]]
        c[v] = new
        new_g = int(count_vc[v, new])
        gamma[v] = new_g
        total += new_g - old_g
        tenure = 5 + int(0.6 * conf.size) + int(rng.integers(0, 10))
        tabu_until[v, old] = it + tenure
        if total < best_conf:
            best_conf = total
            best_c[:] = c
            best_gamma[:] = gamma
            stall = 0
            perturb_radius = 1
            if best_conf == 0:
                break
        else:
            stall += 1
        if stall > stall_limit:
            c[:] = best_c
            conf2 = np.nonzero(best_gamma > 0)[0]
            if conf2.size:
                m = max(2, int(perturb_radius * max(3, conf2.size // 2)))
                m = min(m, max(2, n // 2))
                n_from_conf = min(conf2.size, max(1, m // 2))
                idx_conf = conf2[rng.choice(conf2.size, size=n_from_conf, replace=False)]
                remaining = m - n_from_conf
                if remaining > 0:
                    pool = np.setdiff1d(np.arange(n, dtype=np.int64), idx_conf, assume_unique=True)
                    if pool.size:
                        idx_rand = pool[rng.choice(pool.size, size=min(remaining, pool.size), replace=False)]
                        idx = np.concatenate([idx_conf, idx_rand])
                    else:
                        idx = idx_conf
                else:
                    idx = idx_conf
                for vv in idx:
                    vv = int(vv)
                    o = int(c[vv])
                    nw = int(rng.integers(k - 1))
                    if nw >= o:
                        nw += 1
                    c[vv] = nw
            count_vc, gamma, total = _rebuild(n, k, c, eu, ev)
            tabu_until.fill(0)
            stall = 0
            perturb_radius = min(perturb_radius + 1, 10)
            if perturb_radius >= 7 and rng.random() < 0.3:
                c[:] = rng.integers(0, k, size=n).astype(np.int32)
                count_vc, gamma, total = _rebuild(n, k, c, eu, ev)
                tabu_until.fill(0)
                perturb_radius = 1
    return best_c


def solve(data):
    colorings = []
    for inst in data['instances']:
        n = int(inst['n_vertices'])
        k = int(inst['target_k'])
        edges = inst['edges']
        t0 = time.monotonic()
        deadline = t0 + TOTAL_CAP - HEADROOM
        if n == 0:
            colorings.append([])
            continue
        if k <= 1:
            colorings.append([0] * n)
            continue
        if len(edges) == 0:
            colorings.append([0] * n)
            continue
        e = np.asarray(edges, dtype=np.int64)
        if e.ndim != 2:
            e = e.reshape(-1, 2)
        mask = e[:, 0] != e[:, 1]
        e = e[mask]
        if e.size == 0:
            colorings.append([0] * n)
            continue
        e = np.unique(e, axis=0)
        eu = e[:, 0].copy()
        ev = e[:, 1].copy()
        seed = (SEED_BASE ^ (n * 1000003) ^ (k * 10007) ^ (eu.size * 79)) & 0xFFFFFFFF
        rng = np.random.default_rng(seed)
        best_c = _solve_one(n, k, eu, ev, deadline, rng)
        colorings.append([int(x) for x in best_c])
    return {'colorings': colorings}
