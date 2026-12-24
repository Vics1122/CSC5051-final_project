from __future__ import annotations
import time
import numpy as np

SEED = 20240617
HARD_LIMIT = 45.0
SAFETY = 4.5
GRAPH_LIMIT = HARD_LIMIT - SAFETY
MAX_EVAL = 1024
BIG = 100000000


def _build_csr(n, u, v):
    m = int(u.size)
    if m == 0:
        return np.zeros(n + 1, dtype=np.int64), np.empty(0, dtype=np.int32)
    all_u = np.concatenate((u, v)).astype(np.int32, copy=False)
    all_v = np.concatenate((v, u)).astype(np.int32, copy=False)
    order = np.argsort(all_u, kind='stable')
    indices = all_v[order].astype(np.int32, copy=False)
    deg = np.bincount(all_u, minlength=n).astype(np.int64)
    indptr = np.empty(n + 1, dtype=np.int64)
    indptr[0] = 0
    np.cumsum(deg, out=indptr[1:])
    return indptr, indices


def _build_counts(n, k, colors, u, v):
    C = np.zeros((n, k), dtype=np.int32)
    if u.size:
        all_u = np.concatenate((u, v))
        all_c = np.concatenate((colors[v], colors[u])).astype(np.int64, copy=False)
        if n * k <= 25000000:
            flat = all_u.astype(np.int64) * k + all_c
            C = np.bincount(flat, minlength=n * k).reshape(n, k).astype(np.int32)
        else:
            np.add.at(C, (all_u, all_c), 1)
    return C


def _edge_conflicts(colors, u, v):
    if u.size == 0:
        return 0
    return int(np.count_nonzero(colors[u] == colors[v]))


def _ensure_complete(colors, n, k, rng):
    bad = (colors < 0) | (colors >= k)
    if np.any(bad):
        colors[bad] = rng.integers(0, k, size=int(np.count_nonzero(bad))).astype(np.int32)
    return colors


def _greedy_coloring(n, k, indptr, indices, deg, rng, mode, deadline):
    colors = np.full(n, -1, dtype=np.int32)
    if n == 0:
        return colors
    if mode == 0:
        key = -deg.astype(np.float64) + rng.random(n) * 0.75
    elif mode == 1:
        key = rng.random(n)
    elif mode == 2:
        key = deg.astype(np.float64) + rng.random(n) * 0.75
    else:
        key = -deg.astype(np.float64) * 0.5 + rng.random(n) * 2.0
    order = np.argsort(key, kind='stable')
    usage = np.zeros(k, dtype=np.int32)
    for pos, v in enumerate(order):
        if (pos & 1023) == 0 and time.monotonic() > deadline:
            rem = order[pos:]
            if rem.size:
                colors[rem] = rng.integers(0, k, size=rem.size).astype(np.int32)
            break
        v = int(v)
        start = int(indptr[v])
        end = int(indptr[v + 1])
        nbrs = indices[start:end]
        if nbrs.size:
            nc = colors[nbrs]
            valid = nc >= 0
            if np.any(valid):
                counts = np.bincount(nc[valid], minlength=k)
                minc = counts.min()
                cand = np.flatnonzero(counts == minc)
                if mode == 3:
                    uvals = usage[cand]
                    cand = cand[uvals == uvals.min()]
                c = int(cand[rng.integers(cand.size)])
            else:
                c = int(rng.integers(k))
        else:
            c = int(rng.integers(k))
        colors[v] = c
        usage[c] += 1
    neg = np.flatnonzero(colors < 0)
    if neg.size:
        colors[neg] = rng.integers(0, k, size=neg.size).astype(np.int32)
    return colors


def _least_conflict_completion(n, k, indptr, indices, deg, colors, rng, deadline):
    colors = colors.astype(np.int32, copy=True)
    un = np.flatnonzero(colors < 0)
    if un.size == 0:
        return colors
    key = -deg[un].astype(np.float64) + rng.random(un.size) * 0.75
    order = un[np.argsort(key, kind='stable')]
    usage = np.bincount(colors[colors >= 0], minlength=k).astype(np.int64) if np.any(colors >= 0) else np.zeros(k, dtype=np.int64)
    for pos, v in enumerate(order):
        if (pos & 1023) == 0 and time.monotonic() > deadline:
            rem = order[pos:]
            if rem.size:
                colors[rem] = rng.integers(0, k, size=rem.size).astype(np.int32)
            break
        v = int(v)
        start = int(indptr[v])
        end = int(indptr[v + 1])
        nbrs = indices[start:end]
        if nbrs.size:
            nc = colors[nbrs]
            valid = (nc >= 0) & (nc < k)
            if np.any(valid):
                counts = np.bincount(nc[valid], minlength=k)
                minc = counts.min()
                cand = np.flatnonzero(counts == minc)
                uvals = usage[cand]
                cand = cand[uvals == uvals.min()]
                c = int(cand[rng.integers(cand.size)])
            else:
                minu = usage.min()
                cand = np.flatnonzero(usage == minu)
                c = int(cand[rng.integers(cand.size)])
        else:
            minu = usage.min()
            cand = np.flatnonzero(usage == minu)
            c = int(cand[rng.integers(cand.size)])
        colors[v] = c
        usage[c] += 1
    bad = (colors < 0) | (colors >= k)
    if np.any(bad):
        colors[bad] = rng.integers(0, k, size=int(np.count_nonzero(bad))).astype(np.int32)
    return colors


def _gpx_crossover(n, k, parent_a, parent_b, indptr, indices, deg, rng, deadline):
    child = np.full(n, -1, dtype=np.int32)
    U = np.ones(n, dtype=bool)
    used_a = np.zeros(k, dtype=bool)
    used_b = np.zeros(k, dtype=bool)
    slot = 0
    while slot < k:
        if (slot & 15) == 0 and time.monotonic() > deadline:
            break
        if not np.any(U):
            break
        rem_a = np.bincount(parent_a[U], minlength=k)
        rem_b = np.bincount(parent_b[U], minlength=k)
        rem_a[used_a] = 0
        rem_b[used_b] = 0
        max_a = int(rem_a.max()) if rem_a.size else 0
        max_b = int(rem_b.max()) if rem_b.size else 0
        if max_a == 0 and max_b == 0:
            break
        if max_a > max_b or (max_a == max_b and rng.random() < 0.5):
            cand = np.flatnonzero(rem_a == max_a)
            c = int(cand[rng.integers(cand.size)])
            used_a[c] = True
            S = U & (parent_a == c)
        else:
            cand = np.flatnonzero(rem_b == max_b)
            c = int(cand[rng.integers(cand.size)])
            used_b[c] = True
            S = U & (parent_b == c)
        child[S] = slot
        U[S] = False
        slot += 1
    if np.any(child < 0):
        child = _least_conflict_completion(n, k, indptr, indices, deg, child, rng, deadline)
    bad = (child < 0) | (child >= k)
    if np.any(bad):
        child[bad] = rng.integers(0, k, size=int(np.count_nonzero(bad))).astype(np.int32)
    return child


def _tabu_polish(n, k, u, v, indptr, indices, colors, rng, deadline):
    colors = colors.astype(np.int32, copy=True)
    if n == 0:
        return colors, 0
    bad = (colors < 0) | (colors >= k)
    if np.any(bad):
        colors[bad] = rng.integers(0, k, size=int(np.count_nonzero(bad))).astype(np.int32)
    C = _build_counts(n, k, colors, u, v)
    ar = np.arange(n, dtype=np.int64)
    conflict = C[ar, colors].astype(np.int32)
    total = int(conflict.sum()) // 2
    best_total = total
    best_colors = colors.copy()
    if total == 0:
        return best_colors, 0
    tabu = None
    if n * k <= 60000000:
        tabu = np.zeros((n, k), dtype=np.int32)
    iter_count = 0
    stall = 0
    stall_limit = max(1000, min(50000, 10 * n))
    perturb_count = 0
    base_strength = max(1, n // 200)
    max_strength = max(2, n // 5)
    while total > 0:
        if (iter_count & 127) == 0 and time.monotonic() > deadline:
            break
        conf_v = np.flatnonzero(conflict > 0)
        if conf_v.size == 0:
            total = 0
            best_total = 0
            best_colors = colors.copy()
            break
        if conf_v.size > MAX_EVAL:
            cv = conf_v[rng.choice(conf_v.size, size=MAX_EVAL, replace=False)]
        else:
            cv = conf_v
        nc = int(cv.size)
        cvc = colors[cv]
        base = C[cv, cvc].astype(np.int32)
        sub = C[cv]
        rows = np.arange(nc)
        sub[rows, cvc] = BIG
        if tabu is not None:
            tab = tabu[cv] > iter_count
            if np.any(tab):
                scores = sub - base[:, None]
                mask = tab & (total + scores >= best_total)
                sub[mask] = BIG
        best_d = np.argmin(sub, axis=1)
        best_c = sub[rows, best_d]
        if np.any(best_c >= BIG // 2):
            sub = C[cv]
            sub[rows, cvc] = BIG
            best_d = np.argmin(sub, axis=1)
            best_c = sub[rows, best_d]
        delta_arr = best_c.astype(np.int32) - base
        min_delta = int(delta_arr.min())
        cand = np.flatnonzero(delta_arr == min_delta)
        if cand.size > 1:
            idx = int(cand[rng.integers(cand.size)])
        else:
            idx = int(cand[0])
        vtx = int(cv[idx])
        old = int(colors[vtx])
        new = int(best_d[idx])
        if new == old:
            cnt = C[vtx].copy()
            cnt[old] = BIG
            new = int(np.argmin(cnt))
        start = int(indptr[vtx])
        end = int(indptr[vtx + 1])
        nbrs = indices[start:end]
        old_conf = int(C[vtx, old])
        new_conf = int(C[vtx, new])
        delta = new_conf - old_conf
        if nbrs.size:
            C[nbrs, old] -= 1
            C[nbrs, new] += 1
        colors[vtx] = new
        if nbrs.size:
            nbr_colors = colors[nbrs]
            conflict[nbrs] = C[nbrs, nbr_colors]
        conflict[vtx] = new_conf
        total += delta
        tenure = int(0.6 * max(1, total)) + 1 + int(rng.integers(10))
        if tenure > 2000:
            tenure = 2000
        if tabu is not None:
            tabu[vtx, old] = iter_count + tenure
        iter_count += 1
        if total < best_total:
            best_total = total
            best_colors = colors.copy()
            stall = 0
            perturb_count = 0
            if total == 0:
                break
        else:
            stall += 1
        if stall > stall_limit:
            colors = best_colors.copy()
            C = _build_counts(n, k, colors, u, v)
            conflict = C[ar, colors].astype(np.int32)
            total = int(conflict.sum()) // 2
            if tabu is not None:
                tabu.fill(0)
            stall = 0
            perturb_count += 1
            strength = min(max_strength, base_strength + perturb_count * max(1, base_strength))
            if rng.random() < 0.5:
                conf = np.flatnonzero(conflict > 0)
                if conf.size:
                    p = min(int(conf.size), max(1, int(strength)), 10000)
                    chosen = rng.choice(conf, size=p, replace=False)
                else:
                    chosen = np.empty(0, dtype=np.int64)
            else:
                cclass = int(rng.integers(k))
                cls = np.flatnonzero(colors == cclass)
                if cls.size:
                    p = min(int(cls.size), max(1, int(strength)), 10000)
                    chosen = rng.choice(cls, size=p, replace=False)
                else:
                    chosen = np.empty(0, dtype=np.int64)
            for vv in chosen:
                vv = int(vv)
                old = int(colors[vv])
                if k <= 1:
                    continue
                r = int(rng.integers(k - 1))
                if r >= old:
                    r += 1
                new = r
                start = int(indptr[vv])
                end = int(indptr[vv + 1])
                nbrs = indices[start:end]
                old_conf = int(C[vv, old])
                new_conf = int(C[vv, new])
                if nbrs.size:
                    C[nbrs, old] -= 1
                    C[nbrs, new] += 1
                colors[vv] = new
                if nbrs.size:
                    nbr_colors = colors[nbrs]
                    conflict[nbrs] = C[nbrs, nbr_colors]
                conflict[vv] = new_conf
                total += new_conf - old_conf
                if tabu is not None:
                    tabu[vv, :] = 0
            total = int(conflict.sum()) // 2
            if total < best_total:
                best_total = total
                best_colors = colors.copy()
                if total == 0:
                    break
    return best_colors, best_total


def _solve_graph(n, k, u, v, deadline, rng):
    if n == 0:
        return []
    if k <= 1:
        return [0] * n
    if k >= n:
        return list(range(n))
    if u.size == 0:
        return [0] * n
    indptr, indices = _build_csr(n, u, v)
    deg = (indptr[1:] - indptr[:-1]).astype(np.int64)
    pop_size = 6 if n <= 5000 else 4
    pop = []
    for i in range(pop_size):
        if time.monotonic() > deadline:
            break
        col = _greedy_coloring(n, k, indptr, indices, deg, rng, i % 4, deadline)
        tot = _edge_conflicts(col, u, v)
        pop.append((tot, col))
        if tot == 0:
            return col.tolist()
    if not pop:
        col = rng.integers(0, k, size=n).astype(np.int32)
        return col.tolist()
    pop.sort(key=lambda x: x[0])
    best_total = pop[0][0]
    best_colors = pop[0][1].copy()
    if best_total == 0:
        return best_colors.tolist()
    now = time.monotonic()
    rem = max(0.0, deadline - now)
    init_budget = min(rem * 0.28, 10.0)
    per = init_budget / max(1, len(pop))
    for i in range(len(pop)):
        now = time.monotonic()
        if now >= deadline:
            break
        slice_deadline = min(deadline, now + per)
        col, tot = _tabu_polish(n, k, u, v, indptr, indices, pop[i][1], rng, slice_deadline)
        pop[i] = (tot, col)
        if tot < best_total:
            best_total = tot
            best_colors = col.copy()
            if best_total == 0:
                return best_colors.tolist()
    pop.sort(key=lambda x: x[0])
    while True:
        now = time.monotonic()
        if now >= deadline:
            break
        m = len(pop)
        if m == 0:
            break
        if m >= 2:
            take = min(3, m)
            idxs = rng.choice(m, size=take, replace=False)
            vals = [pop[int(j)][0] for j in idxs]
            i1 = int(idxs[int(np.argmin(vals))])
            tries = 0
            while True:
                idxs2 = rng.choice(m, size=take, replace=False)
                vals2 = [pop[int(j)][0] for j in idxs2]
                i2 = int(idxs2[int(np.argmin(vals2))])
                if i2 != i1 or tries > 4:
                    break
                tries += 1
            p1 = pop[i1][1]
            p2 = pop[i2][1]
        else:
            p1 = pop[0][1]
            p2 = pop[0][1]
        child = _gpx_crossover(n, k, p1, p2, indptr, indices, deg, rng, deadline)
        child_tot = _edge_conflicts(child, u, v)
        if child_tot < best_total:
            best_total = child_tot
            best_colors = child.copy()
            if best_total == 0:
                return best_colors.tolist()
        now = time.monotonic()
        remaining = deadline - now
        if remaining <= 0.02:
            break
        if child_tot <= best_total + 2:
            frac = 0.25
            cap = 5.0
        else:
            frac = 0.12
            cap = 2.5
        slice_budget = max(0.10, min(remaining * frac, cap))
        slice_budget = min(slice_budget, max(0.05, remaining - 0.02))
        slice_deadline = time.monotonic() + slice_budget
        col, tot = _tabu_polish(n, k, u, v, indptr, indices, child, rng, slice_deadline)
        if tot < best_total:
            best_total = tot
            best_colors = col.copy()
            if best_total == 0:
                return best_colors.tolist()
        pop.sort(key=lambda x: x[0])
        worst = pop[-1][0]
        if tot < worst:
            pop[-1] = (tot, col)
        elif tot == worst and rng.random() < 0.35:
            pop[-1] = (tot, col)
        pop.sort(key=lambda x: x[0])
    now = time.monotonic()
    if best_total > 0 and now < deadline:
        col, tot = _tabu_polish(n, k, u, v, indptr, indices, best_colors, rng, deadline)
        if tot < best_total:
            best_total = tot
            best_colors = col
    return best_colors.tolist()


def solve(data):
    out = []
    instances = data.get('instances', []) if isinstance(data, dict) else []
    for inst in instances:
        n = int(inst['n_vertices'])
        k = int(inst['target_k'])
        edges = inst.get('edges', [])
        if edges is None:
            edges = []
        if len(edges) > 0:
            e = np.asarray(edges, dtype=np.int64)
            u = e[:, 0].astype(np.int64, copy=False)
            v = e[:, 1].astype(np.int64, copy=False)
        else:
            u = np.empty(0, dtype=np.int64)
            v = np.empty(0, dtype=np.int64)
        start = time.monotonic()
        deadline = start + GRAPH_LIMIT
        rng = np.random.default_rng(SEED + len(out) * 1009)
        coloring = _solve_graph(n, k, u, v, deadline, rng)
        if len(coloring) != n:
            coloring = [0] * n
        out.append([int(c) for c in coloring])
    return {'colorings': out}
