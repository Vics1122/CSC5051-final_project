from __future__ import annotations
import math
import time
import numpy as np

SEED = 20240617
GRAPH_CAP = 40.5
BIG = 1 << 30


def _build_adj(n, edges):
    adj = [[] for _ in range(n)]
    for a, b in edges:
        if a == b:
            continue
        if a < 0 or b < 0 or a >= n or b >= n:
            continue
        adj[a].append(b)
        adj[b].append(a)
    return [np.asarray(x, dtype=np.int32) for x in adj]


def _init_cnt_from_color(n, k, adj, color):
    cnt = np.zeros((n, k), dtype=np.int32)
    for v in range(n):
        c = int(color[v])
        if 0 <= c < k:
            nb = adj[v]
            if nb.size:
                cnt[nb, c] += 1
    return cnt


def _eval(n, k, adj, color, cnt=None):
    if cnt is None:
        cnt = _init_cnt_from_color(n, k, adj, color)
    idx = np.arange(n, dtype=np.int32)
    cd = cnt[idx, color].astype(np.int32)
    total = int(cd.sum()) // 2
    return cd, total, cnt


def _greedy_complete(n, k, adj, rng, order, use_balance=True):
    color = np.full(n, -1, dtype=np.int32)
    cnt = np.zeros((n, k), dtype=np.int32)
    usage = np.zeros(k, dtype=np.int32)
    for vv in order:
        v = int(vv)
        row = cnt[v, :k]
        mn = int(row.min())
        choices = np.flatnonzero(row == mn)
        if choices.size > 1 and use_balance:
            minu = int(usage[choices].min())
            choices = choices[usage[choices] == minu]
        c = int(choices[int(rng.integers(len(choices)))])
        color[v] = c
        usage[c] += 1
        nb = adj[v]
        if nb.size:
            cnt[nb, c] += 1
    cd, total, _ = _eval(n, k, adj, color, cnt)
    return color, cnt, cd, total


def _initial_partial(n, k, adj, rng, order=None):
    if order is None:
        deg = np.asarray([len(a) for a in adj], dtype=np.int32)
        noise = rng.random(n).astype(np.float32)
        order = np.lexsort((noise, -deg))
    color = np.full(n, -1, dtype=np.int32)
    cnt = np.zeros((n, k), dtype=np.int32)
    usage = np.zeros(k, dtype=np.int32)
    for vv in order:
        v = int(vv)
        row = cnt[v, :k]
        mn = int(row.min())
        if mn == 0:
            choices = np.flatnonzero(row == 0)
            if choices.size > 1:
                minu = int(usage[choices].min())
                choices = choices[usage[choices] == minu]
            c = int(choices[int(rng.integers(len(choices)))])
            color[v] = c
            usage[c] += 1
            nb = adj[v]
            if nb.size:
                cnt[nb, c] += 1
    uncolored = np.flatnonzero(color < 0).tolist()
    if len(uncolored) > 1:
        perm = rng.permutation(len(uncolored))
        uncolored = [uncolored[int(i)] for i in perm]
    pos = np.full(n, -1, dtype=np.int32)
    for i, v in enumerate(uncolored):
        pos[v] = i
    return color, cnt, uncolored, pos


def _partialcol(n, k, adj, color, cnt, uncolored, pos, deadline, rng):
    tabu_until = np.zeros((n, k), dtype=np.int32)
    base_ten = max(5, int(math.sqrt(max(1, n))))
    it = 0
    while True:
        n_un = len(uncolored)
        if n_un == 0:
            return color, cnt, True
        if (it & 31) == 0 and time.perf_counter() > deadline:
            return color, cnt, False
        if n_un <= 256:
            S = np.asarray(uncolored, dtype=np.int32)
        else:
            idx = rng.integers(0, n_un, size=256)
            S = np.asarray([uncolored[int(i)] for i in idx], dtype=np.int32)
        if rng.random() < 0.03:
            v = int(uncolored[int(rng.integers(0, n_un))])
            row = cnt[v, :k]
            mn = int(row.min())
            choices = np.flatnonzero(row == mn)
            c = int(choices[int(rng.integers(len(choices)))])
        else:
            vals = cnt[S].copy()
            tabu_mask = tabu_until[S] > it
            vals[tabu_mask] += 1000000
            row_best = vals.min(axis=1).astype(np.float64)
            row_best += rng.random(len(row_best)) * 1e-3
            best_row = int(np.argmin(row_best))
            v = int(S[best_row])
            row_vals = vals[best_row]
            mn = int(row_vals.min())
            if mn >= 1000000:
                row_vals = cnt[v, :k]
                mn = int(row_vals.min())
            choices = np.flatnonzero(row_vals == mn)
            c = int(choices[int(rng.integers(len(choices)))])
        idxv = int(pos[v])
        last = uncolored[-1]
        uncolored[idxv] = last
        pos[last] = idxv
        uncolored.pop()
        pos[v] = -1
        color[v] = c
        nb = adj[v]
        if nb.size:
            cnt[nb, c] += 1
            conf = nb[color[nb] == c]
        else:
            conf = np.empty(0, dtype=np.int32)
        ten = base_ten + int(rng.integers(0, 10))
        for uu in conf:
            u = int(uu)
            if color[u] != c:
                continue
            color[u] = -1
            nbrs = adj[u]
            if nbrs.size:
                cnt[nbrs, c] -= 1
            if pos[u] == -1:
                pos[u] = len(uncolored)
                uncolored.append(u)
            tabu_until[u, c] = it + ten
        it += 1


def _complete(color, cnt, adj, n, k, rng):
    color = color.copy()
    cnt = cnt.copy()
    uncolored = np.flatnonzero(color < 0).tolist()
    uncolored.sort(key=lambda v: len(adj[v]), reverse=True)
    colored = color[color >= 0]
    usage = np.bincount(colored, minlength=k).astype(np.int32) if colored.size else np.zeros(k, dtype=np.int32)
    for v in uncolored:
        row = cnt[v, :k]
        mn = int(row.min())
        choices = np.flatnonzero(row == mn)
        if choices.size > 1:
            minu = int(usage[choices].min())
            choices = choices[usage[choices] == minu]
        c = int(choices[int(rng.integers(len(choices)))])
        color[v] = c
        usage[c] += 1
        nb = adj[v]
        if nb.size:
            cnt[nb, c] += 1
    cd, total, _ = _eval(n, k, adj, color, cnt)
    return color, cnt, cd, total


def _perturb(color, n, k, adj, rng, stagn_events, mode=0):
    cnt = _init_cnt_from_color(n, k, adj, color)
    idx = np.arange(n, dtype=np.int32)
    cd = cnt[idx, color].astype(np.int32)
    conflicts = np.flatnonzero(cd > 0)
    base = max(6, min(n, int(0.02 * n) + 8 + min(200, stagn_events * 3)))
    if mode == 1:
        color2 = color.copy()
        cnt2 = cnt.copy()
        if n <= base:
            sel = np.arange(n, dtype=np.int32)
        else:
            sel = rng.choice(n, size=base, replace=False).astype(np.int32)
        for vv in sel:
            v = int(vv)
            old = int(color2[v])
            c = int(rng.integers(0, k))
            if c == old:
                c = (c + 1) % k
            nb = adj[v]
            if nb.size:
                cnt2[nb, old] -= 1
                cnt2[nb, c] += 1
            color2[v] = c
        cd2 = cnt2[idx, color2].astype(np.int32)
        total = int(cd2.sum()) // 2
        return color2, cnt2, cd2, total
    if conflicts.size > 0:
        if conflicts.size <= base:
            sel = conflicts.copy()
        else:
            sel = rng.choice(conflicts, size=base, replace=False).astype(np.int32)
        extra_n = max(4, base // 2)
        neigh_list = []
        for vv in sel:
            nb = adj[int(vv)]
            if nb.size:
                neigh_list.append(nb)
        if neigh_list:
            allnb = np.concatenate(neigh_list)
            if allnb.size > 0:
                take = min(extra_n, allnb.size)
                extra = rng.choice(allnb, size=take, replace=True).astype(np.int32)
                sel = np.unique(np.concatenate([sel, extra]))
    else:
        take = min(n, base)
        if take < n:
            sel = rng.choice(n, size=take, replace=False).astype(np.int32)
        else:
            sel = np.arange(n, dtype=np.int32)
    sel = np.asarray(sel, dtype=np.int32)
    color2 = color.copy()
    cnt2 = cnt.copy()
    for vv in sel:
        v = int(vv)
        old = int(color2[v])
        if old >= 0:
            nb = adj[v]
            if nb.size:
                cnt2[nb, old] -= 1
            color2[v] = -1
    order = sel[rng.permutation(len(sel))]
    for vv in order:
        v = int(vv)
        if color2[v] >= 0:
            continue
        row = cnt2[v, :k]
        mn = int(row.min())
        choices = np.flatnonzero(row == mn)
        c = int(choices[int(rng.integers(len(choices)))])
        color2[v] = c
        nb = adj[v]
        if nb.size:
            cnt2[nb, c] += 1
    cd2 = cnt2[idx, color2].astype(np.int32)
    total = int(cd2.sum()) // 2
    return color2, cnt2, cd2, total


def _tabu_search(n, k, adj, color, cnt, deadline, best_color, best_total, rng):
    color = color.copy()
    cnt = cnt.copy()
    idx = np.arange(n, dtype=np.int32)
    cd, total, _ = _eval(n, k, adj, color, cnt)
    if total < best_total:
        best_total = total
        best_color = color.copy()
    if best_total == 0:
        return best_color, best_total
    tabu_until = np.zeros((n, k), dtype=np.int32)
    it = 0
    last_improve = 0
    last_improve_time = time.perf_counter()
    stagn_events = 0
    C = max(64, min(512, 32768 // max(1, k)))
    stagn_limit = max(2000, min(40000, n * 8))
    while True:
        if (it & 63) == 0:
            now_t = time.perf_counter()
            if now_t > deadline:
                break
            time_trigger = (now_t - last_improve_time) > 1.0
        else:
            time_trigger = False
        if total == 0:
            best_total = 0
            best_color = color.copy()
            break
        conflict = np.flatnonzero(cd > 0)
        if conflict.size == 0:
            best_total = 0
            best_color = color.copy()
            break
        if time_trigger or (it - last_improve > stagn_limit):
            mode = stagn_events & 1
            color, cnt, cd, total = _perturb(best_color, n, k, adj, rng, stagn_events, mode)
            if total < best_total:
                best_total = total
                best_color = color.copy()
                if best_total == 0:
                    break
            tabu_until.fill(0)
            it = 0
            last_improve = 0
            last_improve_time = time.perf_counter()
            stagn_events += 1
            continue
        if conflict.size > C:
            cand = rng.choice(conflict, size=C, replace=False).astype(np.int32)
        else:
            cand = conflict.astype(np.int32)
        extra = rng.integers(0, n, size=8, dtype=np.int32)
        cand = np.unique(np.concatenate([cand, extra]))
        sub_cnt = cnt[cand]
        vals = sub_cnt - cd[cand][:, None]
        old = color[cand]
        rows = np.arange(len(cand), dtype=np.int32)
        vals[rows, old] = BIG
        tabu_mask = tabu_until[cand] > it
        if tabu_mask.any():
            asp = (total + vals) < best_total
            forbidden = tabu_mask & (~asp)
            vals[forbidden] = BIG
        minv = int(vals.min())
        if minv >= BIG // 2:
            v = int(conflict[int(rng.integers(0, conflict.size))])
            oldc = int(color[v])
            c = int(rng.integers(0, k))
            if c == oldc:
                c = (c + 1) % k
        else:
            flat = np.flatnonzero(vals.ravel() == minv)
            fj = int(flat[int(rng.integers(len(flat)))])
            r = fj // k
            c = fj % k
            v = int(cand[r])
            oldc = int(color[v])
        delta = int(cnt[v, c] - cd[v])
        oldc = int(color[v])
        nb = adj[v]
        if nb.size:
            col_u = color[nb]
            m_old = col_u == oldc
            m_new = col_u == c
            if m_old.any():
                cd[nb[m_old]] -= 1
            if m_new.any():
                cd[nb[m_new]] += 1
            cnt[nb, oldc] -= 1
            cnt[nb, c] += 1
        cd[v] = cnt[v, c]
        color[v] = c
        total += delta
        if total < 0:
            total = int(cd.sum()) // 2
        ten = max(5, int(0.6 * conflict.size) + int(rng.integers(0, 10)))
        tabu_until[v, oldc] = it + ten
        if total < best_total:
            best_total = total
            best_color = color.copy()
            last_improve = it
            last_improve_time = time.perf_counter()
            stagn_events = 0
            if best_total == 0:
                break
        it += 1
    return best_color, best_total


def solve(data):
    rng = np.random.default_rng(SEED)
    out = []
    for inst in data['instances']:
        t0 = time.perf_counter()
        n = int(inst['n_vertices'])
        k = int(inst['target_k'])
        if n == 0:
            out.append([])
            continue
        if k <= 1:
            out.append([0] * n)
            continue
        edges = [(int(e[0]), int(e[1])) for e in inst['edges']]
        adj = _build_adj(n, edges)
        deg = np.asarray([len(a) for a in adj], dtype=np.int32)
        global_deadline = t0 + GRAPH_CAP
        best_color = None
        best_total = 10 ** 9
        noise = rng.random(n).astype(np.float32)
        orders = [
            np.argsort(-deg),
            np.lexsort((noise, -deg)),
            np.lexsort((rng.random(n).astype(np.float32), -deg)),
            rng.permutation(n).astype(np.int32),
        ]
        for order in orders:
            color, cnt, cd, total = _greedy_complete(n, k, adj, rng, order, True)
            if total < best_total:
                best_total = total
                best_color = color.copy()
            if best_total == 0:
                break
        if best_total == 0:
            out.append([int(x) for x in best_color])
            continue
        m = len(edges)
        density = (2.0 * m) / (n * (n - 1)) if n > 1 else 0.0
        now = time.perf_counter()
        remaining = global_deadline - now
        if remaining > 1.2:
            frac = 0.45
            if k <= 4:
                frac += 0.10
            elif k <= 6:
                frac += 0.05
            if density > 0.25:
                frac += 0.05
            if k > max(8, n // 8):
                frac -= 0.15
            frac = min(0.65, max(0.25, frac))
            if n > 20000:
                frac = min(frac, 0.45)
            partial_budget = max(0.5, remaining * frac)
            partial_deadline = min(global_deadline - 1.0, now + partial_budget)
            order = np.lexsort((rng.random(n).astype(np.float32), -deg))
            color_p, cnt_p, uncolored, pos = _initial_partial(n, k, adj, rng, order)
            if len(uncolored) == 0:
                best_color = color_p
                best_total = 0
            else:
                color_p, cnt_p, done = _partialcol(n, k, adj, color_p, cnt_p, uncolored, pos, partial_deadline, rng)
                if done:
                    best_color = color_p
                    best_total = 0
                else:
                    color_c, cnt_c, cd_c, total_c = _complete(color_p, cnt_p, adj, n, k, rng)
                    if total_c < best_total:
                        best_total = total_c
                        best_color = color_c.copy()
        if best_total == 0:
            out.append([int(x) for x in best_color])
            continue
        now2 = time.perf_counter()
        if now2 < global_deadline - 0.2:
            cnt_best = _init_cnt_from_color(n, k, adj, best_color)
            best_color, best_total = _tabu_search(
                n, k, adj, best_color, cnt_best, global_deadline - 0.2,
                best_color, best_total, rng
            )
        out.append([int(x) for x in best_color])
    return {'colorings': out}
