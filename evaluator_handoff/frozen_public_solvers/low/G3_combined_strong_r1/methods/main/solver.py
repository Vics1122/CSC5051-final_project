from __future__ import annotations
import time
import numpy as np

SEED = 20240617
WALL_HEADROOM = 4.0
CAP_SECONDS = 45.0
DENSE_LIMIT = 30000000
MAX_POP = 8

def build_csr(n, edges):
    if edges.size == 0:
        return np.zeros(n + 1, dtype=np.int64), np.empty(0, dtype=np.int64)
    u = edges[:, 0].astype(np.int64, copy=False)
    v = edges[:, 1].astype(np.int64, copy=False)
    src = np.concatenate((u, v))
    dst = np.concatenate((v, u))
    order = np.argsort(src, kind='stable')
    indices = dst[order].astype(np.int64, copy=False)
    deg = np.bincount(src, minlength=n)
    indptr = np.empty(n + 1, dtype=np.int64)
    indptr[0] = 0
    np.cumsum(deg, out=indptr[1:])
    return indptr, indices

def compute_total(edges, colors):
    if edges.size == 0:
        return 0
    u = edges[:, 0].astype(np.int64, copy=False)
    v = edges[:, 1].astype(np.int64, copy=False)
    return int(np.count_nonzero(colors[u] == colors[v]))

def make_random_colors(n, k, rng, balanced):
    if k <= 1:
        return np.zeros(n, dtype=np.int32)
    if balanced:
        colors = np.empty(n, dtype=np.int32)
        perm = rng.permutation(n)
        colors[perm] = (np.arange(n, dtype=np.int32) % k)
        return colors
    return rng.integers(0, k, size=n, dtype=np.int32)

def greedy_colors(n, k, indptr, indices, rng, degree_order, deadline):
    colors = np.full(n, -1, dtype=np.int32)
    if n == 0:
        return colors
    if degree_order:
        deg = np.diff(indptr)
        order = np.argsort(-deg, kind='stable')
    else:
        order = rng.permutation(n)
    for pos, vv in enumerate(order):
        if (pos & 1023) == 0 and time.monotonic() >= deadline:
            uncolored = colors < 0
            cnt = int(uncolored.sum())
            if cnt:
                colors[uncolored] = rng.integers(0, k, size=cnt, dtype=np.int32)
            break
        v = int(vv)
        start = int(indptr[v])
        end = int(indptr[v + 1])
        if start == end:
            colors[v] = int(rng.integers(0, k))
            continue
        nb = indices[start:end]
        nb_col = colors[nb]
        nb_col = nb_col[nb_col >= 0]
        if nb_col.size == 0:
            colors[v] = int(rng.integers(0, k))
            continue
        if k <= 8192:
            cnt = np.bincount(nb_col, minlength=k)
            minc = int(cnt.min())
            choices = np.flatnonzero(cnt == minc)
        else:
            uniq, cnts = np.unique(nb_col, return_counts=True)
            if uniq.size < k:
                chosen = -1
                if uniq[0] > 0:
                    chosen = 0
                else:
                    diffs = np.diff(uniq)
                    gaps = np.flatnonzero(diffs > 1)
                    if gaps.size:
                        chosen = int(uniq[int(gaps[0])] + 1)
                    elif int(uniq[-1]) + 1 < k:
                        chosen = int(uniq[-1]) + 1
                if chosen < 0:
                    chosen = int(rng.integers(0, k))
                choices = np.array([chosen], dtype=np.int32)
            else:
                minc = int(cnts.min())
                choices = uniq[cnts == minc]
        colors[v] = int(choices[int(rng.integers(choices.size))])
    return colors

def build_counts_dense(n, k, edges, colors):
    c = np.zeros((n, k), dtype=np.int32)
    if edges.size == 0:
        return c
    u = edges[:, 0].astype(np.int64, copy=False)
    v = edges[:, 1].astype(np.int64, copy=False)
    if n * k <= 8000000:
        idx1 = u * k + colors[v]
        idx2 = v * k + colors[u]
        c1 = np.bincount(idx1, minlength=n * k)
        c2 = np.bincount(idx2, minlength=n * k)
        return (c1 + c2).reshape(n, k).astype(np.int32)
    np.add.at(c, (u, colors[v].astype(np.int64)), 1)
    np.add.at(c, (v, colors[u].astype(np.int64)), 1)
    return c

def tabucol_ex(n, k, indptr, indices, edges, colors, deadline, rng, global_best_color, global_best_total, max_iters):
    c = build_counts_dense(n, k, edges, colors)
    row = np.arange(n, dtype=np.int64)
    conf = c[row, colors].astype(np.int32)
    total = int(conf.sum()) // 2
    local_best_color = colors.copy()
    local_best_total = total
    if total < global_best_total:
        global_best_total = total
        global_best_color = colors.copy()
    if total == 0:
        return global_best_color, global_best_total, local_best_color, local_best_total, 0
    tabu = np.zeros((n, k), dtype=np.int32)
    it = 0
    while it < max_iters:
        if time.monotonic() >= deadline:
            break
        conflict_vertices = np.flatnonzero(conf > 0)
        m = int(conflict_vertices.size)
        if m == 0:
            break
        old = colors[conflict_vertices]
        cv = conflict_vertices
        deltas = c[cv, :] - conf[cv, None]
        admissible = (tabu[cv, :] <= it) | ((total + deltas) < global_best_total)
        rows = np.arange(m, dtype=np.int64)
        admissible[rows, old] = False
        masked = np.where(admissible, deltas, 1000000000)
        min_delta = int(masked.min())
        if min_delta >= 1000000000:
            masked2 = deltas.copy()
            masked2[rows, old] = 1000000000
            min_delta = int(masked2.min())
            if min_delta >= 1000000000:
                break
            flat = np.flatnonzero(masked2 == min_delta)
        else:
            flat = np.flatnonzero(masked == min_delta)
        pick = int(flat[int(rng.integers(flat.size))])
        v_idx = pick // k
        new_color = pick % k
        v = int(cv[v_idx])
        old_color = int(old[v_idx])
        delta = int(c[v, new_color] - c[v, old_color])
        start = int(indptr[v])
        end = int(indptr[v + 1])
        neigh = indices[start:end]
        if neigh.size:
            c[neigh, old_color] -= 1
            c[neigh, new_color] += 1
            neigh_colors = colors[neigh]
            mask_old = neigh_colors == old_color
            if mask_old.any():
                conf[neigh[mask_old]] -= 1
            mask_new = neigh_colors == new_color
            if mask_new.any():
                conf[neigh[mask_new]] += 1
        colors[v] = new_color
        conf[v] = c[v, new_color]
        total += delta
        tenure = 5 + int(0.6 * m) + int(rng.integers(0, 10))
        tabu[v, old_color] = it + tenure
        if total < local_best_total:
            local_best_total = total
            local_best_color = colors.copy()
        if total < global_best_total:
            global_best_total = total
            global_best_color = colors.copy()
            if global_best_total == 0:
                break
        it += 1
    return global_best_color, global_best_total, local_best_color, local_best_total, it

def color_classes(colors, k):
    n = int(colors.size)
    if n == 0:
        return []
    order = np.argsort(colors, kind='stable')
    sc = colors[order]
    if n == 1:
        return [(int(sc[0]), order.copy())]
    changes = np.flatnonzero(sc[1:] != sc[:-1]) + 1
    starts = np.concatenate((np.array([0], dtype=np.int64), changes))
    ends = np.concatenate((changes, np.array([n], dtype=np.int64)))
    res = []
    for s, e in zip(starts, ends):
        res.append((int(sc[int(s)]), order[int(s):int(e)].astype(np.int64, copy=False)))
    return res

def gpx_crossover(n, k, p1, p2, rng, deadline):
    child = np.full(n, -1, dtype=np.int32)
    unassigned = np.ones(n, dtype=bool)
    if n == 0 or k <= 0:
        return child, unassigned
    classes = (color_classes(p1, k), color_classes(p2, k))
    next_color = 0
    max_colors = min(k, 256)
    while next_color < max_colors and unassigned.any():
        if time.monotonic() >= deadline:
            break
        best_size = -1
        best_arr = None
        for pi in range(2):
            for col, arr in classes[pi]:
                if arr.size <= best_size:
                    continue
                cnt = int(np.count_nonzero(unassigned[arr]))
                if cnt > best_size:
                    best_size = cnt
                    best_arr = arr
        if best_size <= 0 or best_arr is None:
            break
        verts = best_arr[unassigned[best_arr]]
        if verts.size == 0:
            break
        child[verts] = next_color
        unassigned[verts] = False
        next_color += 1
    return child, unassigned

def complete_coloring(n, k, indptr, indices, child, rng, deadline):
    uncol = np.flatnonzero(child < 0)
    if uncol.size == 0:
        return child
    deg = np.diff(indptr)
    order = uncol[np.argsort(-deg[uncol], kind='stable')]
    for pos, vv in enumerate(order):
        if (pos & 1023) == 0 and time.monotonic() >= deadline:
            rest = order[pos:]
            child[rest] = rng.integers(0, k, size=rest.size, dtype=np.int32)
            break
        v = int(vv)
        start = int(indptr[v])
        end = int(indptr[v + 1])
        if start == end:
            child[v] = int(rng.integers(0, k))
            continue
        nb = indices[start:end]
        nbc = child[nb]
        valid = nbc >= 0
        if not np.any(valid):
            child[v] = int(rng.integers(0, k))
            continue
        vals = nbc[valid]
        if k <= 8192:
            cnt = np.bincount(vals, minlength=k)
            minc = int(cnt.min())
            choices = np.flatnonzero(cnt == minc)
        else:
            uniq, cnts = np.unique(vals, return_counts=True)
            if uniq.size < k:
                chosen = -1
                if uniq[0] > 0:
                    chosen = 0
                else:
                    diffs = np.diff(uniq)
                    gaps = np.flatnonzero(diffs > 1)
                    if gaps.size:
                        chosen = int(uniq[int(gaps[0])] + 1)
                    elif int(uniq[-1]) + 1 < k:
                        chosen = int(uniq[-1]) + 1
                if chosen < 0:
                    chosen = int(rng.integers(0, k))
                choices = np.array([chosen], dtype=np.int32)
            else:
                minc = int(cnts.min())
                choices = uniq[cnts == minc].astype(np.int32)
        child[v] = int(choices[int(rng.integers(choices.size))])
    return child

def fallback_large(n, k, edges, indptr, indices, deadline, rng):
    best_color = make_random_colors(n, k, rng, True)
    best_total = compute_total(edges, best_color)
    if best_total == 0:
        return [int(x) for x in best_color]
    if n <= 50000 and edges.shape[0] <= 500000 and k <= 8192 and time.monotonic() < deadline - 1.0:
        for degree_order in (False, True):
            if time.monotonic() >= deadline - 0.5:
                break
            colors = greedy_colors(n, k, indptr, indices, rng, degree_order, deadline - 0.5)
            total = compute_total(edges, colors)
            if total < best_total:
                best_total = total
                best_color = colors.copy()
            if best_total == 0:
                return [int(x) for x in best_color]
    colors = best_color.copy()
    cur_total = best_total
    while time.monotonic() < deadline - 0.1:
        if k <= 1 or n <= 0:
            break
        v = int(rng.integers(0, n))
        new = int(rng.integers(0, k))
        old_color = int(colors[v])
        if new == old_color:
            continue
        start = int(indptr[v])
        end = int(indptr[v + 1])
        nb = indices[start:end]
        if nb.size == 0:
            colors[v] = new
            continue
        nb_col = colors[nb]
        old_conf = int(np.count_nonzero(nb_col == old_color))
        new_conf = int(np.count_nonzero(nb_col == new))
        delta = new_conf - old_conf
        if delta <= 0 or rng.random() < 0.001:
            colors[v] = new
            cur_total += delta
            if cur_total < best_total:
                best_total = cur_total
                best_color = colors.copy()
                if best_total == 0:
                    break
    return [int(x) for x in best_color]

def solve_instance(n, k, edges, deadline, max_total_iters, rng):
    if n == 0:
        return []
    if k <= 1:
        return [0] * n
    indptr, indices = build_csr(n, edges)
    if n * k > DENSE_LIMIT:
        return fallback_large(n, k, edges, indptr, indices, deadline, rng)
    best_color = make_random_colors(n, k, rng, True)
    best_total = compute_total(edges, best_color)
    if best_total == 0:
        return [int(x) for x in best_color]
    pop = []
    seen = set()
    def add_pop(colors, total):
        nonlocal best_color, best_total
        if total < best_total:
            best_total = total
            best_color = colors.copy()
        key = colors.tobytes()
        if key not in seen:
            seen.add(key)
            pop.append((total, colors.copy()))
            if len(pop) > MAX_POP:
                pop.sort(key=lambda x: x[0])
                del pop[MAX_POP:]
                seen.clear()
                for _, cc in pop:
                    seen.add(cc.tobytes())
    allow_greedy = n <= 30000 and edges.shape[0] <= 500000
    inits = []
    inits.append(make_random_colors(n, k, rng, True))
    inits.append(make_random_colors(n, k, rng, False))
    if allow_greedy and time.monotonic() < deadline - 0.8:
        inits.append(greedy_colors(n, k, indptr, indices, rng, False, deadline - 0.5))
    if allow_greedy and time.monotonic() < deadline - 0.8:
        inits.append(greedy_colors(n, k, indptr, indices, rng, True, deadline - 0.5))
    for init in inits:
        if time.monotonic() >= deadline - 0.4:
            break
        total = compute_total(edges, init)
        add_pop(init, total)
        if best_total == 0:
            return [int(x) for x in best_color]
        now = time.monotonic()
        rem = deadline - now
        if rem <= 0.4:
            break
        slice_len = min(2.0, max(0.25, rem * 0.12))
        sd = min(deadline - 0.2, now + slice_len)
        best_color, best_total, local_color, local_total, used = tabucol_ex(
            n, k, indptr, indices, edges, init.copy(), sd, rng,
            best_color, best_total, min(max_total_iters, 250000)
        )
        add_pop(local_color, local_total)
        if best_total == 0:
            return [int(x) for x in best_color]
    iters = 0
    stag = 0
    local_color = best_color.copy()
    local_total = best_total
    while time.monotonic() < deadline - 0.2 and iters < max_total_iters:
        if best_total == 0:
            break
        if len(pop) < 2:
            colors = make_random_colors(n, k, rng, rng.random() < 0.5)
            total = compute_total(edges, colors)
            add_pop(colors, total)
            if best_total == 0:
                break
            if len(pop) < 2 and time.monotonic() < deadline - 0.5:
                now = time.monotonic()
                sd = min(deadline - 0.2, now + 0.5)
                best_color, best_total, local_color, local_total, used = tabucol_ex(
                    n, k, indptr, indices, edges, colors.copy(), sd, rng,
                    best_color, best_total, min(max_total_iters, 100000)
                )
                add_pop(local_color, local_total)
                if best_total == 0:
                    break
            iters += 1
            continue
        pop.sort(key=lambda x: x[0])
        top = min(len(pop), 3)
        i1 = int(rng.integers(0, top))
        candidates = [j for j in range(len(pop)) if j != i1]
        if candidates:
            j2 = int(rng.integers(0, len(candidates)))
            j3 = int(rng.integers(0, len(candidates)))
            i2 = candidates[j2] if pop[candidates[j2]][0] <= pop[candidates[j3]][0] else candidates[j3]
        else:
            i2 = i1
        p1 = pop[i1][1]
        p2 = pop[i2][1]
        if rng.random() < 0.85 and n <= 100000:
            child, unassigned = gpx_crossover(n, k, p1, p2, rng, deadline - 0.15)
        else:
            mask = rng.random(n) < 0.5
            child = np.where(mask, p1, p2).astype(np.int32)
        if np.any(child < 0):
            child = complete_coloring(n, k, indptr, indices, child, rng, deadline - 0.1)
        total = compute_total(edges, child)
        add_pop(child, total)
        if best_total == 0:
            break
        now = time.monotonic()
        rem = deadline - now
        local_color = child.copy()
        local_total = total
        if rem > 0.35:
            slice_len = min(3.0, max(0.25, rem * 0.18))
            sd = min(deadline - 0.15, now + slice_len)
            best_color, best_total, local_color, local_total, used = tabucol_ex(
                n, k, indptr, indices, edges, child.copy(), sd, rng,
                best_color, best_total, min(max_total_iters, 400000)
            )
            add_pop(local_color, local_total)
            if best_total == 0:
                break
        stag += 1
        if stag % 4 == 0 and time.monotonic() < deadline - 0.4:
            base = best_color.copy() if rng.random() < 0.5 else local_color.copy()
            if edges.size:
                u = edges[:, 0].astype(np.int64, copy=False)
                v = edges[:, 1].astype(np.int64, copy=False)
                mask = base[u] == base[v]
                if np.any(mask):
                    bad = np.unique(np.concatenate((u[mask], v[mask])))
                    if bad.size:
                        m = min(max(1, int(bad.size) // 8), max(1, n // 20))
                        if bad.size > m:
                            bad = rng.choice(bad, size=m, replace=False)
                        for vv in bad:
                            vv = int(vv)
                            old = int(base[vv])
                            new = int(rng.integers(0, k))
                            if new == old and k > 1:
                                new = (new + 1) % k
                            base[vv] = new
                else:
                    m = min(max(1, n // 100), 100)
                    idxs = rng.choice(n, size=m, replace=False)
                    for vv in idxs:
                        base[int(vv)] = int(rng.integers(0, k))
            total2 = compute_total(edges, base)
            add_pop(base, total2)
            if best_total == 0:
                break
        iters += 1
    return [int(x) for x in best_color]

def solve(data):
    colorings = []
    for inst in data['instances']:
        n = int(inst['n_vertices'])
        k = int(inst['target_k'])
        raw = inst['edges']
        if len(raw) == 0:
            edges = np.empty((0, 2), dtype=np.int64)
        else:
            edges = np.asarray(raw, dtype=np.int64)
        max_total_iters = int(inst.get('ref_max_iters', 1000000000))
        start = time.monotonic()
        deadline = start + CAP_SECONDS - WALL_HEADROOM
        seed = SEED ^ (n * 1000003) ^ (k * 1009) ^ (edges.shape[0] * 9176) ^ (len(colorings) * 2654435761)
        rng = np.random.default_rng(seed)
        color = solve_instance(n, k, edges, deadline, max_total_iters, rng)
        colorings.append(color)
    return {'colorings': colorings}
