from __future__ import annotations
import time
import numpy as np

SEED = 20240617
HARD_CAP = 40.5

def _conflicts(colors, eu, ev):
    if eu.size == 0:
        return 0
    return int(np.count_nonzero(colors[eu] == colors[ev]))

def _perturb(colors, n, k, rng, strength):
    new = colors.copy()
    num = int(n * strength)
    if num < 1:
        num = 1
    if num >= n:
        num = max(1, n // 2)
    verts = rng.choice(n, size=num, replace=False)
    new[verts] = rng.integers(0, k, size=num, dtype=np.int32)
    return new

def _greedy(n, k, adj_start, adj, deg, rng, deadline, strategy=0):
    colors = np.empty(n, dtype=np.int32)
    colors.fill(-1)
    if n == 0:
        return colors
    if strategy == 0:
        jitter = rng.random(n)
        order = np.lexsort((jitter, -deg))
    elif strategy == 1:
        order = rng.permutation(n)
    else:
        jitter = rng.random(n)
        order = np.lexsort((-jitter, -deg))
    usage = np.zeros(k, dtype=np.int32)
    for idx, v in enumerate(order):
        if (idx & 2047) == 0 and time.monotonic() > deadline:
            rest = np.flatnonzero(colors < 0)
            if rest.size:
                colors[rest] = rng.integers(0, k, size=rest.size, dtype=np.int32)
            break
        s = adj_start[v]
        e = adj_start[v + 1]
        if e > s:
            nb = adj[s:e]
            cn = colors[nb]
            cn = cn[cn >= 0]
            if cn.size:
                if k <= 4096:
                    b = np.bincount(cn, minlength=k)
                    mn = b.min()
                    cand = np.flatnonzero(b == mn)
                else:
                    vals, counts = np.unique(cn, return_counts=True)
                    if vals.size < k:
                        seen = set(vals.tolist())
                        while True:
                            c = int(rng.integers(k))
                            if c not in seen:
                                break
                        colors[v] = c
                        usage[c] += 1
                        continue
                    mn = counts.min()
                    cand = vals[counts == mn]
            else:
                cand = np.arange(k, dtype=np.int32)
        else:
            cand = np.arange(k, dtype=np.int32)
        if cand.size > 1:
            u = usage[cand]
            mu = u.min()
            cand = cand[u == mu]
        c = int(cand[rng.integers(cand.size)])
        colors[v] = c
        usage[c] += 1
    return colors

def _tabucol_search(init_colors, n, k, adj_start, adj, eu, ev, cnt_dtype, deadline, stall_time, best_colors, best_conf, rng):
    colors = init_colors.astype(np.int32, copy=True)
    cnt = np.zeros((n, k), dtype=cnt_dtype)
    if eu.size:
        np.add.at(cnt, (eu, colors[ev]), 1)
        np.add.at(cnt, (ev, colors[eu]), 1)
    ar = np.arange(n, dtype=np.int64)
    conf = cnt[ar, colors].astype(np.int32, copy=False)
    total = int(conf.sum()) // 2
    if total < best_conf:
        best_conf = total
        best_colors = colors.copy()
    if best_conf == 0:
        return best_colors, best_conf
    tabu = np.zeros((n, k), dtype=np.int32)
    it = 0
    last_improve_time = time.monotonic()
    BIG = 10 ** 9
    while True:
        now = time.monotonic()
        if now >= deadline:
            break
        if now - last_improve_time > stall_time:
            break
        C_full = np.flatnonzero(conf > 0)
        num_conf = C_full.size
        if num_conf == 0:
            best_conf = 0
            best_colors = colors.copy()
            break
        max_cand = max(128, min(8192, int(1000000 // max(1, k)) if k > 0 else 8192))
        if num_conf > max_cand:
            C = C_full[rng.choice(num_conf, size=max_cand, replace=False)]
        else:
            C = C_full
        m = C.size
        old = colors[C]
        cur = cnt[C]
        cur32 = cur.astype(np.int32, copy=False)
        oldcnt = cur32[np.arange(m), old]
        deltas = cur32 - oldcnt[:, None]
        deltas[np.arange(m), old] = BIG
        active_tabu = tabu[C] > it
        allowed = (~active_tabu) | ((total + deltas) < best_conf)
        masked = np.where(allowed, deltas, BIG)
        minv = int(masked.min())
        if minv >= BIG:
            masked = deltas
            minv = int(masked.min())
        flat = masked.ravel()
        choices = np.flatnonzero(flat == minv)
        if choices.size == 0:
            break
        pick = int(choices[rng.integers(choices.size)])
        local_v = pick // k
        newc = pick - local_v * k
        v = int(C[local_v])
        oldc = int(colors[v])
        if newc == oldc:
            continue
        if num_conf > 20 and rng.random() < 0.015:
            v = int(C[rng.integers(m)])
            oldc = int(colors[v])
            newc = int(rng.integers(k - 1))
            if newc >= oldc:
                newc += 1
        tenure = int(0.6 * num_conf) + int(rng.integers(0, 10))
        if tenure < 1:
            tenure = 1
        tabu[v, oldc] = it + tenure
        s = adj_start[v]
        e = adj_start[v + 1]
        nbrs = adj[s:e]
        old_conf_v = int(cnt[v, oldc])
        if nbrs.size:
            cnt[nbrs, oldc] -= 1
            cnt[nbrs, newc] += 1
        colors[v] = newc
        if nbrs.size:
            conf[nbrs] = cnt[nbrs, colors[nbrs]]
        new_conf_v = int(cnt[v, newc])
        conf[v] = new_conf_v
        total += new_conf_v - old_conf_v
        it += 1
        if total < best_conf:
            best_conf = total
            best_colors = colors.copy()
            last_improve_time = time.monotonic()
            if best_conf == 0:
                break
        if (it & 255) == 0:
            if time.monotonic() >= deadline:
                break
    return best_colors, best_conf

def solve(data):
    out = []
    instances = data.get('instances', []) if isinstance(data, dict) else []
    for idx, inst in enumerate(instances):
        t_start = time.monotonic()
        n = int(inst.get('n_vertices', 0))
        k = int(inst.get('target_k', 0))
        if n == 0:
            out.append([])
            continue
        if k <= 1:
            out.append([0] * n)
            continue
        if k >= n:
            out.append(list(range(n)))
            continue
        raw = inst.get('edges', [])
        if raw is None or len(raw) == 0:
            eu = np.empty(0, dtype=np.int64)
            ev = np.empty(0, dtype=np.int64)
        else:
            e = np.asarray(raw, dtype=np.int64)
            if e.ndim == 1:
                if e.size % 2 == 0:
                    e = e.reshape(-1, 2)
                else:
                    e = e[: (e.size // 2) * 2].reshape(-1, 2)
            else:
                if e.ndim != 2:
                    e = e.reshape(-1, 2)
                elif e.shape[1] < 2:
                    e = e.reshape(-1, 2)
            eu = e[:, 0].copy()
            ev = e[:, 1].copy()
        if eu.size:
            all_u = np.concatenate([eu, ev])
            all_v = np.concatenate([ev, eu])
            order = np.argsort(all_u, kind='mergesort')
            adj = all_v[order].astype(np.int64, copy=False)
            deg = np.bincount(all_u, minlength=n).astype(np.int64)
        else:
            adj = np.empty(0, dtype=np.int64)
            deg = np.zeros(n, dtype=np.int64)
        adj_start = np.empty(n + 1, dtype=np.int64)
        adj_start[0] = 0
        adj_start[1:] = np.cumsum(deg)
        if eu.size == 0:
            out.append([0] * n)
            continue
        deadline = t_start + HARD_CAP
        rng = np.random.default_rng(SEED + idx * 1000003)
        colors0 = np.arange(n, dtype=np.int32) % k
        best_conf = _conflicts(colors0, eu, ev)
        best_colors = colors0
        if best_conf == 0:
            out.append(best_colors.tolist())
            continue
        if time.monotonic() >= deadline - 0.5:
            out.append(best_colors.tolist())
            continue
        rc = np.arange(n, dtype=np.int32) % k
        rng.shuffle(rc)
        cconf = _conflicts(rc, eu, ev)
        if cconf < best_conf:
            best_conf = cconf
            best_colors = rc
            if best_conf == 0:
                out.append(best_colors.tolist())
                continue
        for gs in (0, 1, 2, 0):
            if time.monotonic() >= deadline - 1.0:
                break
            gdl = min(deadline - 1.0, time.monotonic() + 0.8)
            gc = _greedy(n, k, adj_start, adj, deg, rng, gdl, strategy=gs)
            gconf = _conflicts(gc, eu, ev)
            if gconf < best_conf:
                best_conf = gconf
                best_colors = gc
                if best_conf == 0:
                    break
        if best_conf == 0:
            out.append(best_colors.tolist())
            continue
        max_deg = int(deg.max()) if n else 0
        if n * k > 25000000:
            out.append(best_colors.tolist())
            continue
        if n * k <= 20000000:
            cnt_dtype = np.int32
        else:
            cnt_dtype = np.int16 if max_deg < 30000 else np.int32
        restart = 0
        while time.monotonic() < deadline - 0.1:
            if best_conf == 0:
                break
            remaining = deadline - time.monotonic()
            if remaining <= 0.15:
                break
            if restart == 0:
                init = best_colors.copy()
            else:
                r = rng.random()
                if r < 0.35:
                    gdl = min(deadline - 0.1, time.monotonic() + max(0.05, min(0.8, remaining * 0.15)))
                    init = _greedy(n, k, adj_start, adj, deg, rng, gdl, strategy=int(rng.integers(0, 3)))
                elif r < 0.70:
                    strength = rng.uniform(0.01, 0.18)
                    init = _perturb(best_colors, n, k, rng, strength)
                elif r < 0.90:
                    init = np.arange(n, dtype=np.int32) % k
                    rng.shuffle(init)
                else:
                    init = np.arange(n, dtype=np.int32) % k
                    rng.shuffle(init)
                    init = _perturb(init, n, k, rng, rng.uniform(0.05, 0.30))
            if remaining > 2.0:
                if restart == 0:
                    budget = min(remaining - 0.1, max(2.0, remaining * 0.35))
                else:
                    budget = min(remaining - 0.1, max(1.0, min(6.0, remaining * 0.28)))
            else:
                budget = max(0.05, remaining - 0.05)
            if budget < 0.2:
                break
            ep_deadline = min(deadline - 0.05, time.monotonic() + budget)
            stall = min(12.0, max(0.6, budget * 0.55))
            new_colors, new_conf = _tabucol_search(
                init, n, k, adj_start, adj, eu, ev, cnt_dtype,
                ep_deadline, stall, best_colors, best_conf, rng
            )
            if new_conf < best_conf:
                best_conf = new_conf
                best_colors = new_colors
                if best_conf == 0:
                    break
            restart += 1
        out.append(best_colors.tolist())
    return {'colorings': out}
