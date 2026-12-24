from __future__ import annotations
import time
import random
import numpy as np

SEED_BASE = 20240617
GRAPH_BUDGET = 39.0
BIG = 100000000

def build_adj(n, edges):
    adj = [[] for _ in range(n)]
    for u, v in edges:
        adj[u].append(v)
        adj[v].append(u)
    return [np.asarray(x, dtype=np.int32) for x in adj]

def total_conflicts(col, edges_arr):
    if edges_arr.size == 0:
        return 0
    a = edges_arr[:, 0]
    b = edges_arr[:, 1]
    return int(np.count_nonzero(col[a] == col[b]))

def compute_conf_count(n, k, col, edges_arr):
    conf = np.zeros((n, k), dtype=np.int32)
    if edges_arr.size:
        a = edges_arr[:, 0]
        b = edges_arr[:, 1]
        np.add.at(conf, (a, col[b]), 1)
        np.add.at(conf, (b, col[a]), 1)
    return conf

def greedy_coloring(n, k, adj, rng, mode='dsatur'):
    col = np.full(n, -1, dtype=np.int32)
    if mode in ('degree', 'random'):
        order = list(range(n))
        rng.shuffle(order)
        if mode == 'degree':
            order.sort(key=lambda v: len(adj[v]), reverse=True)
        cnt = np.zeros((n, k), dtype=np.int32)
        for v in order:
            counts = cnt[v]
            mn = int(counts.min())
            cand = np.flatnonzero(counts == mn)
            c = int(cand[rng.randrange(int(cand.size))])
            col[v] = c
            for u in adj[v]:
                if col[u] < 0:
                    cnt[u, c] += 1
        return col
    if n > 5000:
        return greedy_coloring(n, k, adj, rng, 'degree')
    cnt = np.zeros((n, k), dtype=np.int32)
    sat = np.zeros(n, dtype=np.int32)
    deg = np.fromiter((len(x) for x in adj), dtype=np.int32, count=n)
    uncolored = np.ones(n, dtype=bool)
    for _ in range(n):
        cand = np.flatnonzero(uncolored)
        ms = int(sat[cand].max())
        cand = cand[sat[cand] == ms]
        if cand.size > 1:
            md = int(deg[cand].max())
            cand = cand[deg[cand] == md]
        v = int(cand[rng.randrange(int(cand.size))])
        counts = cnt[v]
        mn = int(counts.min())
        cc = np.flatnonzero(counts == mn)
        c = int(cc[rng.randrange(int(cc.size))])
        col[v] = c
        uncolored[v] = False
        for u in adj[v]:
            if uncolored[u]:
                if cnt[u, c] == 0:
                    sat[u] += 1
                cnt[u, c] += 1
    return col

def rlf_coloring(n, k, adj, rng):
    col = np.full(n, -1, dtype=np.int32)
    uncolored = np.ones(n, dtype=bool)
    c = 0
    while uncolored.any():
        cand = np.flatnonzero(uncolored)
        md = max(len(adj[v]) for v in cand)
        cand2 = cand[[len(adj[v]) == md for v in cand]]
        v = int(cand2[rng.randrange(int(cand2.size))])
        cls = [v]
        uncolored[v] = False
        forbidden = np.zeros(n, dtype=bool)
        forbidden[adj[v]] = True
        while True:
            cand = np.flatnonzero(uncolored & (~forbidden))
            if cand.size == 0:
                break
            scores = np.fromiter((int(np.count_nonzero(forbidden[adj[u]])) for u in cand), dtype=np.int32, count=int(cand.size))
            ms = int(scores.max())
            cc = cand[scores == ms]
            u = int(cc[rng.randrange(int(cc.size))])
            cls.append(u)
            uncolored[u] = False
            forbidden[adj[u]] = True
        cv = c % k
        for v in cls:
            col[v] = cv
        c += 1
    return col

def greedy_partial(n, k, adj, rng, mode='degree'):
    col = np.full(n, -1, dtype=np.int32)
    order = list(range(n))
    rng.shuffle(order)
    if mode == 'degree':
        order.sort(key=lambda v: len(adj[v]), reverse=True)
    for v in order:
        neigh = adj[v]
        colored = neigh[col[neigh] >= 0]
        if colored.size:
            cnt = np.bincount(col[colored], minlength=k)[:k]
        else:
            cnt = np.zeros(k, dtype=np.int32)
        zero = np.flatnonzero(cnt == 0)
        if zero.size:
            c = int(zero[rng.randrange(int(zero.size))])
            col[v] = c
    return col

def make_partial_proper(col_in, n, k, edges_arr):
    col = np.array(col_in, dtype=np.int32, copy=True)
    if edges_arr.size:
        a = edges_arr[:, 0]
        b = edges_arr[:, 1]
        same = (col[a] == col[b]) & (col[a] >= 0)
        if np.any(same):
            bad = np.unique(np.concatenate((a[same], b[same])))
            col[bad] = -1
    return col

def complete_partial(col_in, n, k, adj, rng):
    col = np.array(col_in, dtype=np.int32, copy=True)
    uncolored = np.flatnonzero(col < 0)
    if uncolored.size == 0:
        return col
    order = uncolored.tolist()
    order.sort(key=lambda v: len(adj[v]), reverse=True)
    for v in order:
        neigh = adj[v]
        colored = neigh[col[neigh] >= 0]
        if colored.size:
            cnt = np.bincount(col[colored], minlength=k)[:k]
        else:
            cnt = np.zeros(k, dtype=np.int32)
        mn = int(cnt.min())
        cand = np.flatnonzero(cnt == mn)
        c = int(cand[rng.randrange(int(cand.size))])
        col[v] = c
    return col

def partial_search(col_in, n, k, adj, edges_arr, deadline, rng):
    col = make_partial_proper(col_in, n, k, edges_arr)
    best = col.copy()
    best_u = int(np.sum(col < 0))
    it = 0
    while time.perf_counter() < deadline:
        uncolored = np.flatnonzero(col < 0)
        ucount = int(uncolored.size)
        if ucount == 0:
            return col, 0
        if ucount < best_u:
            best_u = ucount
            best = col.copy()
        if ucount > 8:
            idxs = [rng.randrange(ucount) for _ in range(6)]
            cand_v = uncolored[np.asarray(idxs, dtype=np.int32)]
        else:
            cand_v = uncolored
        best_v = -1
        best_key = None
        best_cnt = None
        for vv in cand_v:
            v = int(vv)
            neigh = adj[v]
            colored = neigh[col[neigh] >= 0]
            if colored.size:
                cnt = np.bincount(col[colored], minlength=k)[:k]
            else:
                cnt = np.zeros(k, dtype=np.int32)
            mn = int(cnt.min())
            key = (mn, -len(adj[v]), rng.random())
            if best_key is None or key < best_key:
                best_key = key
                best_v = v
                best_cnt = cnt
        if best_v < 0:
            break
        v = best_v
        cnt = best_cnt
        mn = int(cnt.min())
        cand = np.flatnonzero(cnt == mn)
        c = int(cand[rng.randrange(int(cand.size))])
        neigh = adj[v]
        bad = neigh[col[neigh] == c]
        if bad.size:
            col[bad] = -1
        col[v] = c
        it += 1
        if (it & 127) == 0 and time.perf_counter() >= deadline:
            break
    return best, best_u

def perturb(col, n, k, edges_arr, rng, strength):
    out = np.array(col, dtype=np.int32, copy=True)
    if edges_arr.size and rng.random() < 0.7:
        a = edges_arr[:, 0]
        b = edges_arr[:, 1]
        bad = np.flatnonzero(out[a] == out[b])
        if bad.size:
            verts = np.unique(edges_arr[bad].reshape(-1))
        else:
            verts = np.arange(n, dtype=np.int32)
    else:
        verts = np.arange(n, dtype=np.int32)
    m = min(int(verts.size), max(1, int(strength)))
    if m <= 0:
        return out
    sel = rng.sample(verts.tolist(), m)
    for v in sel:
        out[int(v)] = rng.randrange(k)
    return out

def tabu_search(col0, n, k, adj, edges_arr, deadline, rng):
    col = np.array(col0, dtype=np.int32, copy=True)
    conf = compute_conf_count(n, k, col, edges_arr)
    ar = np.arange(n, dtype=np.int32)
    total = int(np.sum(conf[ar, col]) // 2)
    best = col.copy()
    best_total = total
    if total == 0:
        return best, best_total
    tabu = np.zeros((n, k), dtype=np.int32)
    in_conf = conf[ar, col] > 0
    it = 0
    while total > 0:
        if time.perf_counter() > deadline:
            break
        V = np.flatnonzero(in_conf)
        if V.size == 0:
            break
        old = col[V]
        cur = conf[V, old].astype(np.int32)
        deltas = conf[V, :].astype(np.int32) - cur[:, None]
        rows = np.arange(V.size, dtype=np.int32)
        deltas[rows, old] = BIG
        tabu_mask = tabu[V, :] > it
        aspiration = (total + deltas) < best_total
        allowed = (~tabu_mask) | aspiration
        masked = np.where(allowed, deltas, BIG)
        bd = int(masked.min())
        if bd >= BIG:
            masked = deltas
            bd = int(masked.min())
        cand = np.flatnonzero(masked == bd)
        pick = int(cand[rng.randrange(int(cand.size))])
        r = pick // k
        c = pick - r * k
        v = int(V[r])
        old_c = int(old[r])
        tenure = 4 + rng.randrange(10) + int(0.7 * V.size)
        if total <= best_total:
            tenure += 2
        tabu[v, old_c] = it + tenure
        neigh = adj[v]
        if neigh.size:
            conf[neigh, old_c] -= 1
            conf[neigh, c] += 1
        col[v] = c
        total += bd
        in_conf[v] = conf[v, c] > 0
        if neigh.size:
            in_conf[neigh] = conf[neigh, col[neigh]] > 0
        if total < best_total:
            best_total = total
            best = col.copy()
            if best_total == 0:
                break
        it += 1
    return best, best_total

def solve(data):
    colorings = []
    for inst_idx, inst in enumerate(data['instances']):
        start = time.perf_counter()
        deadline = start + GRAPH_BUDGET
        n = int(inst['n_vertices'])
        k = int(inst['target_k'])
        edges = [(int(e[0]), int(e[1])) for e in inst['edges']]
        if n == 0:
            colorings.append([])
            continue
        if k <= 1:
            colorings.append([0] * n)
            continue
        if not edges:
            colorings.append([0] * n)
            continue
        adj = build_adj(n, edges)
        edges_arr = np.asarray(edges, dtype=np.int32)
        rng = random.Random(SEED_BASE + inst_idx * 1000003)
        inits = []
        inits.append(greedy_coloring(n, k, adj, rng, 'dsatur'))
        if time.perf_counter() < deadline - 2.0:
            inits.append(greedy_coloring(n, k, adj, rng, 'degree'))
        if time.perf_counter() < deadline - 2.0:
            inits.append(greedy_coloring(n, k, adj, rng, 'random'))
        if n <= 1800 and time.perf_counter() < deadline - 2.0:
            inits.append(rlf_coloring(n, k, adj, rng))
        best_col = None
        best_conf = 10 ** 18
        for col in inits:
            cf = total_conflicts(col, edges_arr)
            if cf < best_conf:
                best_conf = cf
                best_col = col.copy()
            if best_conf == 0:
                break
        if best_conf == 0:
            colorings.append([int(x) if 0 <= int(x) < k else 0 for x in best_col])
            continue
        if time.perf_counter() < deadline - 2.0:
            td0 = min(deadline - 1.0, time.perf_counter() + max(1.0, (deadline - time.perf_counter()) * 0.18))
            bc, bcf = tabu_search(best_col, n, k, adj, edges_arr, td0, rng)
            if bcf < best_conf:
                best_conf = bcf
                best_col = bc.copy()
        if best_conf == 0:
            colorings.append([int(x) if 0 <= int(x) < k else 0 for x in best_col])
            continue
        restart = 0
        last_best = best_conf
        no_imp = 0
        while time.perf_counter() < deadline - 0.6:
            if best_conf == 0:
                break
            now = time.perf_counter()
            rem = deadline - now
            if rem <= 0.6:
                break
            slice_len = max(0.6, min(6.0, rem * 0.32))
            mode = restart % 10
            if mode == 0:
                col0 = greedy_coloring(n, k, adj, rng, 'dsatur')
            elif mode == 1:
                col0 = greedy_coloring(n, k, adj, rng, 'degree')
            elif mode == 2:
                col0 = perturb(best_col, n, k, edges_arr, rng, max(2, int(n * 0.10)))
            elif mode == 3:
                col0 = greedy_partial(n, k, adj, rng, 'degree')
                pd = min(deadline - 0.6, time.perf_counter() + max(0.8, slice_len * 0.8))
                pc, _ = partial_search(col0, n, k, adj, edges_arr, pd, rng)
                if np.all(pc >= 0):
                    col0 = pc
                else:
                    col0 = complete_partial(pc, n, k, adj, rng)
            elif mode == 4:
                col0 = perturb(best_col, n, k, edges_arr, rng, max(2, int(n * 0.22)))
            elif mode == 5:
                col0 = np.random.default_rng(SEED_BASE + inst_idx * 1000003 + restart).integers(0, k, size=n, dtype=np.int32)
            elif mode == 6:
                part = make_partial_proper(best_col, n, k, edges_arr)
                pd = min(deadline - 0.6, time.perf_counter() + max(0.8, slice_len * 0.8))
                pc, _ = partial_search(part, n, k, adj, edges_arr, pd, rng)
                col0 = complete_partial(pc, n, k, adj, rng)
            elif mode == 7:
                col0 = greedy_partial(n, k, adj, rng, 'random')
                pd = min(deadline - 0.6, time.perf_counter() + max(0.8, slice_len * 0.8))
                pc, _ = partial_search(col0, n, k, adj, edges_arr, pd, rng)
                if np.all(pc >= 0):
                    col0 = pc
                else:
                    col0 = complete_partial(pc, n, k, adj, rng)
            elif mode == 8:
                col0 = perturb(best_col, n, k, edges_arr, rng, max(2, int(n * 0.35)))
            else:
                col0 = greedy_coloring(n, k, adj, rng, 'random')
            cf0 = total_conflicts(col0, edges_arr)
            if cf0 < best_conf:
                best_conf = cf0
                best_col = col0.copy()
                if best_conf == 0:
                    break
            if time.perf_counter() < deadline - 0.5:
                td = min(deadline - 0.4, time.perf_counter() + slice_len)
                bc, bcf = tabu_search(col0, n, k, adj, edges_arr, td, rng)
                if bcf < best_conf:
                    best_conf = bcf
                    best_col = bc.copy()
            if best_conf == 0:
                break
            if (restart % 3) == 0 and time.perf_counter() < deadline - 1.2:
                part = make_partial_proper(best_col, n, k, edges_arr)
                pd = min(deadline - 0.6, time.perf_counter() + max(0.8, slice_len * 0.8))
                pc, _ = partial_search(part, n, k, adj, edges_arr, pd, rng)
                comp = complete_partial(pc, n, k, adj, rng)
                cfc = total_conflicts(comp, edges_arr)
                if cfc < best_conf:
                    best_conf = cfc
                    best_col = comp.copy()
                    if best_conf == 0:
                        break
                if time.perf_counter() < deadline - 0.5:
                    td = min(deadline - 0.4, time.perf_counter() + slice_len)
                    bc, bcf = tabu_search(comp, n, k, adj, edges_arr, td, rng)
                    if bcf < best_conf:
                        best_conf = bcf
                        best_col = bc.copy()
                if best_conf == 0:
                    break
            if best_conf == last_best:
                no_imp += 1
            else:
                last_best = best_conf
                no_imp = 0
            if no_imp >= 2 and time.perf_counter() < deadline - 0.8:
                col0 = perturb(best_col, n, k, edges_arr, rng, max(2, int(n * 0.30)))
                td = min(deadline - 0.4, time.perf_counter() + slice_len)
                bc, bcf = tabu_search(col0, n, k, adj, edges_arr, td, rng)
                if bcf < best_conf:
                    best_conf = bcf
                    best_col = bc.copy()
                if best_conf == 0:
                    break
                no_imp = 0
            restart += 1
        if best_conf > 0 and time.perf_counter() < deadline - 0.2:
            bc, bcf = tabu_search(best_col, n, k, adj, edges_arr, deadline - 0.1, rng)
            if bcf < best_conf:
                best_conf = bcf
                best_col = bc.copy()
        out = [int(x) for x in best_col]
        out = [x if 0 <= x < k else 0 for x in out]
        colorings.append(out)
    return {'colorings': colorings}