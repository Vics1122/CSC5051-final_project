import time
import itertools
import numpy as np
import gc_lib as L

SEED = 20240617
WALL_MARGIN = 4.5
MAX_DENSE = 12000000
POP_SIZE = 4
MAX_CAND = 2048
BIG = 1000000000

def _build_graph(n, edges):
    m = len(edges)
    if m == 0:
        return (np.zeros(0, dtype=np.int32), np.zeros(0, dtype=np.int32), np.zeros(0, dtype=np.int32), np.zeros(n + 1, dtype=np.int64))
    E = np.asarray(edges, dtype=np.int64)
    u = E[:, 0].astype(np.int32)
    v = E[:, 1].astype(np.int32)
    src = np.concatenate((u, v))
    dst = np.concatenate((v, u))
    order = np.argsort(src, kind='stable')
    dst_sorted = dst[order]
    deg = np.bincount(src, minlength=n).astype(np.int64)
    indptr = np.zeros(n + 1, dtype=np.int64)
    indptr[1:] = np.cumsum(deg)
    adj_idx = dst_sorted.astype(np.int32)
    return u, v, adj_idx, indptr

def _build_gamma(colors, n, k, adj_idx, indptr):
    if n == 0:
        return np.zeros((0, k), dtype=np.int32)
    deg = np.diff(indptr)
    rows = np.repeat(np.arange(n, dtype=np.int64), deg)
    if rows.size == 0:
        return np.zeros((n, k), dtype=np.int32)
    flat = rows * k + colors[adj_idx].astype(np.int64)
    gamma = np.bincount(flat, minlength=n * k).reshape(n, k).astype(np.int32)
    return gamma

def _conflicts(colors, u, v):
    if u.size == 0:
        return 0
    return int(np.count_nonzero(colors[u] == colors[v]))

def _greedy_init(n, k, adj_idx, indptr, rng, deadline):
    colors = np.full(n, -1, dtype=np.int32)
    deg = (indptr[1:] - indptr[:-1]).astype(np.float64)
    noise = rng.random(n) * (1.0 + float(deg.mean()) * 0.1)
    order = np.argsort(-(deg + noise))
    for idx, v in enumerate(order):
        if (idx & 4095) == 0 and time.perf_counter() > deadline:
            rem = order[idx:]
            if rem.size:
                colors[rem] = rng.integers(0, k, size=rem.size, dtype=np.int32)
            break
        start = indptr[v]
        end = indptr[v + 1]
        if start < end:
            nbrs = adj_idx[start:end]
            cn = colors[nbrs]
            cn = cn[cn >= 0]
            if cn.size:
                counts = np.bincount(cn, minlength=k)
            else:
                counts = np.zeros(k, dtype=np.int32)
        else:
            counts = np.zeros(k, dtype=np.int32)
        mn = counts.min()
        choices = np.flatnonzero(counts == mn)
        colors[v] = choices[rng.integers(0, choices.size)]
    return colors

def _complete_least_conflict(colors, k, adj_idx, indptr, rng):
    colors = colors.copy()
    unassigned = np.flatnonzero(colors < 0)
    if unassigned.size == 0:
        return colors
    order = unassigned.copy()
    rng.shuffle(order)
    for v in order:
        start = indptr[v]
        end = indptr[v + 1]
        if start < end:
            nbrs = adj_idx[start:end]
            cn = colors[nbrs]
            cn = cn[cn >= 0]
            if cn.size:
                counts = np.bincount(cn, minlength=k)
            else:
                counts = np.zeros(k, dtype=np.int32)
        else:
            counts = np.zeros(k, dtype=np.int32)
        mn = counts.min()
        choices = np.flatnonzero(counts == mn)
        colors[v] = choices[rng.integers(0, choices.size)]
    return colors

def _gpx(p1, p2, n, k, adj_idx, indptr, rng):
    child = np.full(n, -1, dtype=np.int32)
    assigned = np.zeros(n, dtype=bool)
    next_color = 0
    turn = 0
    remaining = n
    while next_color < k and remaining > 0:
        parent = p1 if (turn & 1) == 0 else p2
        vals = parent[~assigned]
        counts = np.bincount(vals, minlength=k)
        c = int(np.argmax(counts))
        if counts[c] == 0:
            nz = np.flatnonzero(counts)
            if nz.size == 0:
                break
            c = int(nz[rng.integers(0, nz.size)])
        mask = (~assigned) & (parent == c)
        cnt = int(mask.sum())
        if cnt == 0:
            idx = np.flatnonzero(~assigned)
            if idx.size == 0:
                break
            v = int(idx[rng.integers(0, idx.size)])
            mask = np.zeros(n, dtype=bool)
            mask[v] = True
            cnt = 1
        child[mask] = next_color
        assigned[mask] = True
        remaining -= cnt
        next_color += 1
        turn += 1
    if remaining > 0:
        child = _complete_least_conflict(child, k, adj_idx, indptr, rng)
    return child

def _tabu_search(colors, n, k, adj_idx, indptr, u, v, rng, deadline, max_iters=None):
    colors = colors.astype(np.int32, copy=True)
    gamma = _build_gamma(colors, n, k, adj_idx, indptr)
    ar = np.arange(n, dtype=np.int64)
    conf_count = gamma[ar, colors].astype(np.int32)
    total = int(conf_count.sum() // 2)
    best_total = total
    best_colors = colors.copy()
    if total == 0:
        return best_colors, 0
    tabu = np.zeros((n, k), dtype=np.int32)
    conf_set = set(np.flatnonzero(conf_count > 0).tolist())
    iter_count = 0
    while True:
        if (iter_count & 63) == 0 and time.perf_counter() > deadline:
            break
        if max_iters is not None and iter_count >= max_iters:
            break
        if not conf_set:
            best_total = 0
            best_colors = colors.copy()
            break
        cset = len(conf_set)
        if cset > MAX_CAND:
            conf_idx = np.fromiter(itertools.islice(conf_set, MAX_CAND), dtype=np.int64, count=MAX_CAND)
            C = MAX_CAND
        else:
            conf_idx = np.fromiter(conf_set, dtype=np.int64, count=cset)
            C = cset
        cur = colors[conf_idx]
        g = gamma[conf_idx]
        delta = g - g[np.arange(C, dtype=np.int64), cur][:, None]
        delta[np.arange(C, dtype=np.int64), cur] = BIG
        tabu_mask = tabu[conf_idx] > iter_count
        allowed = (~tabu_mask) | ((total + delta) < best_total)
        allowed &= delta < BIG
        if not allowed.any():
            allowed = delta < BIG
        masked = np.where(allowed, delta, BIG)
        min_delta = int(masked.min())
        if min_delta >= BIG:
            flat = int(np.argmin(delta))
            min_delta = int(delta.flat[flat])
        else:
            pos = np.flatnonzero(masked == min_delta)
            if pos.size > 1:
                flat = int(pos[rng.integers(0, pos.size)])
            else:
                flat = int(pos[0])
        vidx = flat // k
        new_color = flat % k
        vtx = int(conf_idx[vidx])
        old_color = int(colors[vtx])
        total += min_delta
        new_conf_v = int(gamma[vtx, new_color])
        colors[vtx] = new_color
        conf_count[vtx] = new_conf_v
        if new_conf_v > 0:
            conf_set.add(vtx)
        else:
            conf_set.discard(vtx)
        tenure = 5 + int(rng.integers(0, 10)) + int(0.6 * min(cset, 100))
        tabu[vtx, old_color] = iter_count + tenure
        start = indptr[vtx]
        end = indptr[vtx + 1]
        if start < end:
            nbrs = adj_idx[start:end]
            gamma[nbrs, old_color] -= 1
            gamma[nbrs, new_color] += 1
            mask_old = (colors[nbrs] == old_color)
            mask_new = (colors[nbrs] == new_color)
            if mask_old.any():
                affected = nbrs[mask_old]
                conf_count[affected] -= 1
                for uu in affected.tolist():
                    if conf_count[uu] > 0:
                        conf_set.add(uu)
                    else:
                        conf_set.discard(uu)
            if mask_new.any():
                affected = nbrs[mask_new]
                conf_count[affected] += 1
                for uu in affected.tolist():
                    if conf_count[uu] > 0:
                        conf_set.add(uu)
                    else:
                        conf_set.discard(uu)
        iter_count += 1
        if total < best_total:
            best_total = total
            best_colors = colors.copy()
            if best_total == 0:
                break
    return best_colors, best_total

def solve(data):
    colorings = []
    instances = data.get('instances', [])
    for idx, inst in enumerate(instances):
        n = int(inst['n_vertices'])
        k = int(inst['target_k'])
        edges = [(int(e[0]), int(e[1])) for e in inst['edges']]
        start = time.perf_counter()
        deadline = start + 40.5
        if n == 0:
            colorings.append([])
            continue
        if k <= 1:
            colorings.append([0] * n)
            continue
        seed = (SEED + n * 1000003 + k * 1009 + len(edges) * 9176 + idx * 131) & 0xffffffff
        rng = np.random.default_rng(seed)
        try:
            u, v, adj_idx, indptr = _build_graph(n, edges)
        except Exception:
            color = rng.integers(0, k, size=n, dtype=np.int32).tolist()
            colorings.append([int(x) for x in color])
            continue
        if u.size == 0:
            colorings.append([0] * n)
            continue
        if n * k > MAX_DENSE:
            try:
                adj = L.build_adj(n, edges)
                wall = max(0.5, deadline - time.perf_counter())
                color, _ = L.reference_tabucol(n, adj, k, seed, wall, max_iters=int(inst.get('ref_max_iters', 10 ** 9)))
                if len(color) != n:
                    color = [0] * n
                colorings.append([int(x) for x in color])
            except Exception:
                colorings.append([0] * n)
            continue
        best_colors = None
        best_conf = 10 ** 18
        pop = []
        def add_pop(conf, col):
            nonlocal best_colors, best_conf
            col = np.asarray(col, dtype=np.int32)
            conf = int(conf)
            if conf < best_conf:
                best_conf = conf
                best_colors = col.copy()
            for c0, col0 in pop:
                if np.array_equal(col0, col):
                    return
            pop.append((conf, col.copy()))
            pop.sort(key=lambda x: x[0])
            if len(pop) > POP_SIZE:
                pop.pop()
        greedy_deadline = min(deadline - 2.0, time.perf_counter() + max(1.0, (deadline - time.perf_counter()) * 0.15))
        greedy = _greedy_init(n, k, adj_idx, indptr, rng, greedy_deadline)
        rand1 = rng.integers(0, k, size=n, dtype=np.int32)
        rand2 = rng.integers(0, k, size=n, dtype=np.int32)
        candidates = [greedy, rand1, rand2]
        init_budget = min(deadline - time.perf_counter() - 2.0, max(2.0, (deadline - start) * 0.30))
        if init_budget > 0:
            per = init_budget / len(candidates)
            for cand in candidates:
                if time.perf_counter() > deadline - 1.0:
                    break
                slice_deadline = min(deadline - 1.0, time.perf_counter() + per)
                col, conf = _tabu_search(cand, n, k, adj_idx, indptr, u, v, rng, slice_deadline)
                add_pop(conf, col)
                if best_conf == 0:
                    break
        if best_conf == 0:
            colorings.append([int(x) for x in best_colors])
            continue
        if not pop:
            col = rng.integers(0, k, size=n, dtype=np.int32)
            conf = _conflicts(col, u, v)
            add_pop(conf, col)
        loop_count = 0
        while time.perf_counter() < deadline - 1.0 and best_conf > 0:
            remaining = deadline - time.perf_counter()
            if remaining < 1.0:
                break
            if len(pop) >= 2:
                p1 = pop[0][1]
                j = rng.integers(1, len(pop))
                p2 = pop[j][1]
            else:
                p1 = pop[0][1]
                p2 = rng.integers(0, k, size=n, dtype=np.int32)
            child = _gpx(p1, p2, n, k, adj_idx, indptr, rng)
            slice_len = remaining / 4.0
            if slice_len < 2.0:
                slice_len = min(remaining, 2.0)
            if slice_len > 8.0:
                slice_len = 8.0
            slice_deadline = min(deadline - 1.0, time.perf_counter() + slice_len)
            col, conf = _tabu_search(child, n, k, adj_idx, indptr, u, v, rng, slice_deadline)
            add_pop(conf, col)
            if best_conf == 0:
                break
            loop_count += 1
            if loop_count % 3 == 0 and time.perf_counter() < deadline - 2.0:
                strength = max(1, min(n, int(0.02 * n) + 10))
                pert = best_colors.copy()
                idxs = rng.choice(n, size=strength, replace=False)
                pert[idxs] = rng.integers(0, k, size=strength, dtype=np.int32)
                slice_deadline = min(deadline - 1.0, time.perf_counter() + min(3.0, remaining / 5.0))
                col2, conf2 = _tabu_search(pert, n, k, adj_idx, indptr, u, v, rng, slice_deadline)
                add_pop(conf2, col2)
                if best_conf == 0:
                    break
        if best_conf > 0 and time.perf_counter() < deadline - 0.5:
            final_deadline = deadline - 0.5
            col, conf = _tabu_search(best_colors, n, k, adj_idx, indptr, u, v, rng, final_deadline)
            if conf < best_conf:
                best_conf = conf
                best_colors = col
        if best_colors is None:
            best_colors = rng.integers(0, k, size=n, dtype=np.int32)
        colorings.append([int(x) for x in best_colors])
    return {'colorings': colorings}