from __future__ import annotations
import time
import numpy as np
import gc_lib as L

SEED = 20240617
TOTAL_LIMIT = 41.0
REF_BUDGET = 25.0

def _valid(color, n, k):
    if color is None:
        return False
    a = np.asarray(color, dtype=np.int32).reshape(-1)
    if a.size != n:
        return False
    return bool(np.all(a >= 0) and np.all(a < k))

def _as_color(color, n, k):
    a = np.asarray(color, dtype=np.int32).reshape(-1)
    return a

def _conflicts(U, V, color):
    if U.size == 0:
        return 0
    return int(np.count_nonzero(color[U] == color[V]))

def _build_csr(n, U, V):
    if U.size == 0:
        return np.zeros(n + 1, dtype=np.int64), np.empty(0, dtype=np.int32)
    src = np.concatenate((U, V)).astype(np.int64)
    dst = np.concatenate((V, U)).astype(np.int32)
    deg = np.bincount(src, minlength=n)
    indptr = np.empty(n + 1, dtype=np.int64)
    indptr[0] = 0
    np.cumsum(deg, out=indptr[1:])
    order = np.argsort(src, kind='stable')
    indices = dst[order]
    return indptr, indices

def _counts_matrix(n, k, U, V, color):
    if U.size == 0:
        return np.zeros((n, k), dtype=np.int32)
    flat = n * k
    idx1 = U.astype(np.int64) * k + color[V]
    idx2 = V.astype(np.int64) * k + color[U]
    b1 = np.bincount(idx1, minlength=flat)
    b2 = np.bincount(idx2, minlength=flat)
    return (b1 + b2).reshape(n, k).astype(np.int32)

def _greedy_color(n, k, indptr, indices, rng):
    color = np.full(n, -1, dtype=np.int32)
    order = rng.permutation(n)
    for v in order:
        start = indptr[v]
        end = indptr[v + 1]
        if start == end:
            color[v] = int(rng.integers(0, k))
            continue
        nb = indices[start:end]
        assigned = color[nb]
        assigned = assigned[assigned >= 0]
        if assigned.size == 0:
            color[v] = int(rng.integers(0, k))
        else:
            counts = np.bincount(assigned, minlength=k)
            mn = counts.min()
            cand = np.flatnonzero(counts == mn)
            color[v] = int(cand[rng.integers(0, cand.size)])
    return color

def _tabucol(n, k, U, V, start_color, deadline, best_color, best_conf, rng):
    if k <= 1:
        z = np.zeros(n, dtype=np.int32)
        return z, _conflicts(U, V, z)
    indptr, indices = _build_csr(n, U, V)
    color = np.array(start_color, dtype=np.int32, copy=True)
    cnt = _counts_matrix(n, k, U, V, color)
    current = _conflicts(U, V, color)
    if current < best_conf:
        best_conf = current
        best_color = color.copy()
    if best_conf == 0:
        return best_color, 0
    tabu = np.zeros((n, k), dtype=np.int32)
    ar = np.arange(n, dtype=np.int64)
    it = 0
    last_improve = 0
    stall_limit = max(800, min(12000, 8 * n + 800))
    while True:
        if (it & 31) == 0:
            if time.perf_counter() >= deadline:
                break
        cur_counts = cnt[ar, color]
        conf_mask = cur_counts > 0
        if not np.any(conf_mask):
            best_conf = 0
            best_color = color.copy()
            break
        rows = np.nonzero(conf_mask)[0]
        d = cnt[rows, :] - cur_counts[rows][:, None]
        rn = rows.size
        d[np.arange(rn), color[rows]] = 1000000000
        tabu_rows = tabu[rows, :] > it
        asp = (current + d) < best_conf
        allow = (~tabu_rows) | asp
        d_masked = np.where(allow, d, 1000000000)
        flat = d_masked.ravel()
        md = flat.min()
        if md >= 1000000000:
            flat = d.ravel()
            md = flat.min()
        idxs = np.flatnonzero(flat == md)
        if idxs.size > 1:
            pick = int(idxs[rng.integers(0, idxs.size)])
        else:
            pick = int(idxs[0])
        v = int(rows[pick // k])
        b = int(pick % k)
        a = int(color[v])
        delta = int(cnt[v, b] - cnt[v, a])
        color[v] = b
        current += delta
        st = indptr[v]
        en = indptr[v + 1]
        if st < en:
            nb = indices[st:en]
            cnt[nb, a] -= 1
            cnt[nb, b] += 1
        tenure = max(7, int(0.6 * current) + int(rng.integers(0, 10)))
        tabu[v, a] = it + tenure
        if current < best_conf:
            best_conf = current
            best_color = color.copy()
            last_improve = it
            if best_conf == 0:
                break
        it += 1
        if it - last_improve > stall_limit:
            color = best_color.copy()
            kick = max(2, min(24, n // 8 + 1))
            ks = rng.choice(n, size=min(kick, n), replace=False)
            color[ks] = rng.integers(0, k, size=ks.size).astype(np.int32)
            cnt = _counts_matrix(n, k, U, V, color)
            current = _conflicts(U, V, color)
            tabu.fill(0)
            last_improve = it
            if current < best_conf:
                best_conf = current
                best_color = color.copy()
                if best_conf == 0:
                    break
    return best_color, best_conf

def solve(data):
    colorings = []
    rng = np.random.default_rng(SEED)
    for inst in data['instances']:
        start = time.perf_counter()
        deadline = start + TOTAL_LIMIT
        n = int(inst['n_vertices'])
        k = int(inst['target_k'])
        edges = inst['edges']
        if len(edges) == 0:
            colorings.append([0] * n)
            continue
        arr = np.asarray(edges, dtype=np.int64)
        if arr.ndim != 2 or arr.shape[1] < 2:
            colorings.append([0] * n)
            continue
        U = arr[:, 0].astype(np.int32)
        V = arr[:, 1].astype(np.int32)
        if k <= 1:
            colorings.append([0] * n)
            continue
        best_color = None
        best_conf = 10 ** 18
        now = time.perf_counter()
        ref_wall = min(REF_BUDGET, max(0.2, deadline - now - 2.0))
        if ref_wall > 0.2:
            try:
                adj = L.build_adj(n, [(int(a), int(b)) for a, b in zip(U, V)])
                max_iters = int(inst.get('ref_max_iters', 10 ** 9))
                ref_color, _ = L.reference_tabucol(n, adj, k, SEED, ref_wall, max_iters=max_iters)
                if _valid(ref_color, n, k):
                    rc = _as_color(ref_color, n, k)
                    best_color = rc.copy()
                    best_conf = _conflicts(U, V, rc)
            except Exception:
                pass
        if best_color is None:
            indptr, indices = _build_csr(n, U, V)
            best_color = _greedy_color(n, k, indptr, indices, rng)
            best_conf = _conflicts(U, V, best_color)
        if best_conf > 0 and time.perf_counter() < deadline - 0.5:
            best_color, best_conf = _tabucol(n, k, U, V, best_color, deadline - 0.1, best_color, best_conf, rng)
        out = [int(x) for x in best_color]
        if len(out) != n:
            out = [0] * n
        else:
            for i, x in enumerate(out):
                if x < 0 or x >= k:
                    out[i] = 0
        colorings.append(out)
    return {'colorings': colorings}
