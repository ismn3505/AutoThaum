"""Подбор цепочек: соединить все стоящие на поле аспекты в одну сеть."""
import heapq, random
from . import aspects as A
from . import layout as L


class Solution:
    def __init__(self, placed, fixed, edges, uses, crafts, cost):
        self.placed = placed      # {(q,r): (aspect, 'have'|'craft')}
        self.fixed = fixed        # {(q,r): aspect}
        self.edges = edges        # [((q,r),(q,r))] все соединения между соседями
        self.uses = uses          # {aspect: сколько штук нужно из запаса}
        self.crafts = crafts      # [(aspect, comp1, comp2)]
        self.cost = cost

    def key(self):
        return tuple(sorted((c, a) for c, (a, _) in self.placed.items()))


def _neighbors(cell, cells):
    q, r = cell
    for dq, dr in L.NEIGH:
        n = (q + dq, r + dr)
        if n in cells:
            yield n


def _all_edges(layout):
    edges = []
    cells = list(layout)
    for c in cells:
        for n in _neighbors(c, layout):
            if c < n and A.related(layout[c], layout[n]):
                edges.append((c, n))
    return edges


def _can_craft(a, rem):
    comp = A.components(a)
    if not comp or comp[0] is None or comp[1] is None:
        return False
    c1, c2 = comp
    if c1 == c2:
        return rem.get(c1, 0) >= 2
    return rem.get(c1, 0) >= 1 and rem.get(c2, 0) >= 1


def _build(cells, fixed, inv, rng, noise, partners):
    """Один проход: Прим-подобное наращивание дерева кратчайшими цепочками."""
    rem = dict(inv)
    tree = dict(fixed_first(fixed, rng))
    pending = {c: a for c, a in fixed.items() if c not in tree}
    placed = {}
    crafts = []
    while pending:
        # Дейкстра по состояниям (клетка, аспект)
        dist, prev = {}, {}
        pq = []
        for c, a in tree.items():
            dist[(c, a)] = 0.0
            heapq.heappush(pq, (0.0, c, a))
        goal = None
        while pq:
            d, c, a = heapq.heappop(pq)
            if d > dist.get((c, a), 1e18):
                continue
            for n in _neighbors(c, cells):
                if n in tree:
                    continue
                if n in pending:
                    if A.related(a, pending[n]):
                        goal = (d, c, a, n)
                        break
                    continue
                if n in placed:
                    continue
                for b in partners[a]:
                    have = rem.get(b, 0)
                    if have >= 1:
                        w = 1.0 + 1.2 / have
                    elif _can_craft(b, rem):
                        w = 5.0
                    else:
                        continue
                    w *= 1.0 + noise * rng.random()
                    nd = d + w
                    if nd < dist.get((n, b), 1e18):
                        dist[(n, b)] = nd
                        prev[(n, b)] = (c, a)
                        heapq.heappush(pq, (nd, n, b))
            if goal:
                break
        if not goal:
            return None
        d, c, a, target = goal
        # восстановить путь
        path = []
        cur = (c, a)
        while cur in prev:
            path.append(cur)
            cur = prev[cur]
        for (pc, pa) in path:
            if pc in tree or pc in placed:
                return None
            if rem.get(pa, 0) >= 1:
                rem[pa] -= 1
                placed[pc] = (pa, "have")
            elif _can_craft(pa, rem):
                c1, c2 = A.components(pa)
                rem[c1] -= 1
                rem[c2] -= 1
                placed[pc] = (pa, "craft")
                crafts.append((pa, c1, c2))
            else:
                return None
            tree[pc] = pa
        tree[target] = pending.pop(target)
    return placed, crafts


def fixed_first(fixed, rng):
    cells = sorted(fixed)
    c = rng.choice(cells)
    return [(c, fixed[c])]


def solve(cells, fixed, inventory, tries=150, want=4, seed=1, progress=None):
    """cells: множество существующих клеток; fixed: {клетка: аспект}; inventory: {аспект: кол-во}.
    Возвращает список Solution (лучшие, разные)."""
    cells = {c: None for c in cells}
    rng = random.Random(seed)
    names = [a for a in A.ALL if (A.components(a) is not None or a in A.PRIMALS) and a not in A.LOCKED]
    partners = {a: [b for b in names if A.related(a, b)] for a in A.ALL}
    sols = {}
    if len(fixed) <= 1:
        return []
    for i in range(tries):
        if progress:
            progress(i, tries)
        noise = 0.0 if i == 0 else 0.6
        r = _build(cells, fixed, inventory, rng, noise, partners)
        if not r:
            continue
        placed, crafts = r
        layout = dict(fixed)
        layout.update({c: a for c, (a, _) in placed.items()})
        edges = _all_edges(layout)
        uses = {}
        for c, (a, mode) in placed.items():
            if mode == "have":
                uses[a] = uses.get(a, 0) + 1
        for a, c1, c2 in crafts:
            uses[c1] = uses.get(c1, 0) + 1
            uses[c2] = uses.get(c2, 0) + 1
        if any(uses[a] > inventory.get(a, 0) for a in uses):
            continue
        # проверка связности итоговой сети
        if not _connected(layout, edges, set(fixed)):
            continue
        cost = len(placed) + 3 * len(crafts)
        sol = Solution(placed, dict(fixed), edges, uses, crafts, cost)
        k = sol.key()
        if k not in sols or sols[k].cost > cost:
            sols[k] = sol
    out = sorted(sols.values(), key=lambda s: (s.cost, sum(1.0 / max(inventory.get(a, 1), 1) * n for a, n in s.uses.items())))
    return out[:want]


def _connected(layout, edges, terminals):
    adj = {c: [] for c in layout}
    for a, b in edges:
        adj[a].append(b)
        adj[b].append(a)
    start = next(iter(terminals))
    seen = {start}
    st = [start]
    while st:
        c = st.pop()
        for n in adj[c]:
            if n not in seen:
                seen.add(n)
                st.append(n)
    return terminals <= seen


def solve_auto(cells, fixed, inventory, same_links=None, **kw):
    """Сначала строгие правила; если решений нет, пробует правило «одинаковые аспекты рядом соединяются».
    same_links: True/False — принудительно; None — автоматически. Возвращает (решения, режим)."""
    old = A.SAME_LINKS
    try:
        if same_links is not None:
            A.SAME_LINKS = bool(same_links)
            return solve(cells, fixed, inventory, **kw), ("same" if same_links else "strict")
        A.SAME_LINKS = False
        sols = solve(cells, fixed, inventory, **kw)
        if sols:
            return sols, "strict"
        A.SAME_LINKS = True
        return solve(cells, fixed, inventory, **kw), "same"
    finally:
        A.SAME_LINKS = old


def diagnose(cells, fixed, same_links=False, limit=3):
    """Почему нет решения: (может ли оно существовать, объяснение)."""
    rel = (lambda a, b: A.related(a, b) or (same_links and a == b))
    cellset = set(cells)
    usable = set(A.ALL) - A.LOCKED | set(fixed.values())
    links = {x: frozenset(y for y in usable if rel(x, y)) for x in A.ALL}

    def reachable(c1, c2):
        # с тесного конца перебор короткий, поэтому пробуем с обоих; невозможность доказана, если хоть один завершён
        return walk(c1, c2) and walk(c2, c1)

    def walk(c1, c2, budget=4000):
        """Есть ли цепочка от c1 до c2: путь по свободным клеткам без повторов, на каждой клетке один аспект."""
        goal = links[fixed[c2]]
        if c2 in set(_neighbors(c1, cellset)) and fixed[c1] in goal:
            return True
        stack = [(c1, frozenset([fixed[c1]]), frozenset([c1]))]
        while stack:
            budget -= 1
            if budget < 0:
                return True                      # вариантов слишком много: невозможность не доказана
            c, can, used = stack.pop()
            nxt = frozenset().union(*(links[x] for x in can))
            for n in _neighbors(c, cellset):
                if n in used or n in fixed:
                    continue
                if nxt & goal and c2 in set(_neighbors(n, cellset)):
                    return True
                stack.append((n, nxt, used | {n}))
        return False

    # группы аспектов, между которыми вообще существует путь; больше одной группы = решения точно нет
    fc = sorted(fixed)
    left, groups = set(fc), []
    while left:
        grp, todo = [], [left.pop()]
        while todo:
            c = todo.pop()
            grp.append(c)
            near = [n for n in left if reachable(c, n)]
            left.difference_update(near)
            todo.extend(near)
        groups.append(grp)
    if len(groups) > 1:
        groups.sort(key=len)
        lone = [", ".join(fixed[c] for c in g) for g in groups[:-1]][:limit]
        return False, ("На этом поле решения нет: " + "; ".join(lone) + " никак не соединить с остальными. "
                       "Сверьте поле со скриншотом. Если всё верно, возьмите новую заметку исследования.")
    return True, ("Подходящая схема не нашлась: для всех цепочек сразу не хватает места. "
                  "Сверьте поле со скриншотом, особенно дыры.")


# ---------------------------------------------------------------- кратчайшие схемы
STEP = 1024          # цена одной добавленной клетки; штраф за запас всегда меньше, поэтому длина важнее запаса
PEN = 8              # наибольший штраф за аспект, которого почти нет


def stock_penalty(stock, names):
    """Штраф за каждый аспект: чем больше его в запасе, тем меньше штраф.
    stock: {аспект: количество | None}. Неизвестное количество - средний штраф; пустой запас - штрафов нет."""
    import math
    known = [n for n in (stock or {}).values() if n is not None and n >= 0]
    top = max(known, default=0)
    if top <= 0:
        return {a: 0 for a in names}
    out = {}
    for a in names:
        n = (stock or {}).get(a)
        out[a] = PEN // 2 if n is None or n < 0 else round(PEN * (1 - math.log1p(n) / math.log1p(top)))
    return out


class _Exact:
    """Точный поиск схемы с наименьшим числом добавленных клеток (дерево Штейнера на парах «клетка-аспект»)."""

    def __init__(self, cells, fixed, same_links, stock=None):
        import numpy as np
        self.np = np
        self.names = [a for a in A.ALL if (A.components(a) is not None or a in A.PRIMALS) and a not in A.LOCKED]
        self.names += sorted({a for a in fixed.values()} - set(self.names))
        ix = {a: i for i, a in enumerate(self.names)}
        self.cells = sorted(cells)
        ci = {c: i for i, c in enumerate(self.cells)}
        C, K = len(self.cells), len(self.names)
        self.C, self.K = C, K
        self.fixed = fixed
        rel = [[(A.components(x) or ()).count(y) > 0 or (A.components(y) or ()).count(x) > 0 or (same_links and x == y)
                for y in self.names] for x in self.names]
        self.rel = [np.array([j for j in range(K) if rel[i][j]], dtype=int) for i in range(K)]
        self.nb = np.full((C, 6), C)                       # C - несуществующий сосед
        for c, i in ci.items():
            for k, (dq, dr) in enumerate(L.NEIGH):
                self.nb[i, k] = ci.get((c[0] + dq, c[1] + dr), C)
        pen = stock_penalty(stock, self.names)
        self.w = np.tile(np.array([STEP + pen[a] for a in self.names], dtype=float), (C, 1))
        for a in A.LOCKED & set(self.names):
            self.w[:, ix[a]] = np.inf
        for c, a in fixed.items():
            self.w[ci[c]] = np.inf
            self.w[ci[c], ix[a]] = 0.0
        self.term = [(ci[c], ix[a]) for c, a in sorted(fixed.items())]

    def _pull(self, X):
        """Лучшее значение у соседней клетки с подходящим аспектом."""
        np = self.np
        P = np.vstack([X, np.full((1, self.K), np.inf)])[self.nb].min(1)
        return np.stack([P[:, r].min(1) if len(r) else np.full(self.C, np.inf) for r in self.rel], axis=1)

    def table(self, w):
        np = self.np
        n = len(self.term) - 1
        D = [None] * (1 << n)
        w0 = np.where(np.isinf(w), 0.0, w)
        for S in range(1, 1 << n):
            X = np.full((self.C, self.K), np.inf)
            if S & (S - 1) == 0:
                X[self.term[S.bit_length() - 1]] = 0.0
            else:
                low, sub = S & -S, (S - 1) & S
                while sub:
                    if sub & low:
                        np.minimum(X, D[sub] + D[S ^ sub] - w0, out=X)
                    sub = (sub - 1) & S
            while True:
                Y = np.minimum(X, self._pull(X) + w)
                if np.array_equal(Y, X):
                    break
                X = Y
            D[S] = X
        return D

    def trace(self, D, w, rng):
        """Случайная схема наименьшей стоимости: множество состояний (клетка, аспект)."""
        np = self.np
        used, st = set(), [((1 << (len(self.term) - 1)) - 1, self.term[-1])]
        while st:
            S, v = st.pop()
            used.add(v)
            d, wv, opts = D[S][v], w[v], []
            if S & (S - 1) == 0 and self.term[S.bit_length() - 1] == v:
                continue
            for n in self.nb[v[0]]:
                if n < self.C:
                    for b in self.rel[v[1]]:
                        if D[S][n, b] + wv == d:
                            opts.append(((S, (int(n), int(b))),))
            sub = (S - 1) & S
            while sub:
                if sub > S ^ sub and D[sub][v] + D[S ^ sub][v] - wv == d:
                    opts.append(((sub, v), (S ^ sub, v)))
                sub = (sub - 1) & S
            st.extend(rng.choice(opts))
            if len(used) > self.C * 2:
                break
        return used


def solve_shortest(cells, fixed, same_links=False, want=4, seed=1, limit=12.0, stock=None):
    """Только кратчайшие схемы; из них первыми идут те, что больше расходуют аспекты, которых много в запасе.
    Возвращает (решения, доказано). доказано=True: короче не бывает (а если решений нет - их нет вовсе)."""
    import time
    if len(fixed) < 2:
        return [], False
    if len(fixed) > 10:
        return [], False
    t0, rng = time.time(), random.Random(seed)
    ex = _Exact(cells, fixed, same_links, stock)
    best, sols, num, heap, seen = None, {}, 0, [], set()

    def push(ban):
        nonlocal num
        if ban in seen:
            return
        seen.add(ban)
        w = ex.w.copy()
        for v in ban:
            w[v] = ex.np.inf
        D = ex.table(w)
        lb = float(D[-1][ex.term[-1]])
        if lb < float("inf") and (best is None or lb // STEP == best // STEP):
            num += 1
            heapq.heappush(heap, (lb, num, ban, D, w))

    push(frozenset())
    while heap and len(sols) < want:
        if time.time() - t0 > limit:
            return _finish(sols, fixed, want, same_links, ex), best is not None
        lb, _, ban, D, w = heapq.heappop(heap)
        if best is not None and lb // STEP > best // STEP:
            break
        clash, new = None, []
        for _ in range(60):
            used = ex.trace(D, w, rng)
            by = {}
            for c, a in used:
                by.setdefault(c, []).append(a)
            bad = sorted(c for c, v in by.items() if len(v) > 1)
            if bad:
                clash = (bad[0], sorted(by[bad[0]])[:2])
                continue
            if best is None:
                best = lb
            k = tuple(sorted((ex.cells[c], ex.names[a]) for c, a in used))
            if k not in sols:
                sols[k] = (lb, dict(k))
                new.append(used)
            if len(sols) >= want * 3:
                break
        if not new and clash:                  # одна клетка занята дважды: запрещаем по очереди каждый из вариантов
            c, (a1, a2) = clash
            push(ban | {(c, a1)})
            push(ban | {(c, a2)})
        for used in new[:2]:                   # другие схемы той же длины: по очереди запрещаем аспекты найденной
            if len(sols) >= want:
                break
            for v in sorted(used):
                if ex.cells[v[0]] not in fixed and time.time() - t0 < limit / 2:
                    push(ban | {v})
    return _finish(sols, fixed, want, same_links, ex), True


def _finish(sols, fixed, want, same_links, ex=None):
    out = []
    for _lb, lay in sorted(sols.values(), key=lambda v: (v[0], sorted(v[1].items()))):
        placed = {c: (a, "have") for c, a in lay.items() if c not in fixed}
        full = dict(fixed)
        full.update({c: a for c, (a, _) in placed.items()})
        edges = []
        for c in full:
            for n in _neighbors(c, full):
                x, y = full[c], full[n]
                if c < n and (y in (A.components(x) or ()) or x in (A.components(y) or ()) or (same_links and x == y)):
                    edges.append((c, n))
        uses = {}
        for a, _ in placed.values():
            uses[a] = uses.get(a, 0) + 1
        out.append(Solution(placed, dict(fixed), edges, uses, [], len(placed)))
    return out[:want]
