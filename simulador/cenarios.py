"""Os cenários do livro e dos mini-livros: mesa, implantação, metas e vitória.

Lado 0 é o Atacante, lado 1 é o Defensor. A mesa tem 183cm (x) por 122cm (y).
"""

from motor import *


def clear(jogo, x, y, r, gap=3):
    """Há espaço livre para um terreno aqui?"""
    return all((math.hypot(t.x - x, t.y - y) > t.r + r + gap for t in jogo.ter))


def scatter(jogo, kinds, y0=8, y1=114, x0=8, x1=175):
    """Espalha terrenos ao acaso, sem sobrepor."""
    for k, r in kinds:
        for _ in range(60):
            x, y = (jogo.r.uniform(x0, x1), jogo.r.uniform(y0, y1))
            if clear(jogo, x, y, r):
                jogo.ter.append(Ter(k, x, y, r))
                break


STD = [
    ("wood", 12),
    ("wood", 11),
    ("wood", 12),
    ("bld", 9),
    ("bld", 9),
    ("wall", 8),
    ("wall", 8),
    ("fence", 8),
]


def deploy(jogo, units, y0, y1, x0=15, x1=168, front=None, cover=True):
    """Implanta as unidades na zona, preferindo cobertura."""
    sq = [u for u in units if u.type == "squad"]
    ot = [u for u in units if u.type != "squad"]
    top = units[0].side == 1
    fy = y0 if top else y1
    by = y1 if top else y0
    if front is not None:
        fy = front
    used = []

    def put(u, x, y, snap):
        p = (x, y)
        if snap and cover:
            c = []
            for t in jogo.ter:
                if t in used:
                    continue
                q = (
                    (
                        t.x,
                        min(
                            max(
                                t.y + (t.r - 4 if not top else -(t.r - 4) if t.k in ("wood", "ruin") else 0),
                                y0,
                            ),
                            y1,
                        ),
                    )
                    if t.k in ("wood", "ruin")
                    else (t.x, t.y)
                )
                if t.has(q) and y0 <= q[1] <= y1 and (x0 - 8 <= q[0] <= x1 + 8):
                    c.append((math.hypot(q[0] - x, q[1] - y), q, t))
            if c:
                d, q, t = min(c, key=lambda z: z[0])
                if d < 30:
                    p = q
                    used.append(t)
        u.pos = p

    n = len(sq)
    for i, u in enumerate(sq):
        put(u, x0 + (x1 - x0) * (i + 0.5) / n, fy, True)
    m = len(ot)
    cx = (x0 + x1) / 2
    for i, u in enumerate(ot):
        put(
            u,
            min(x1, max(x0, cx + (i - (m - 1) / 2) * 13)),
            fy * 0.4 + by * 0.6 if u.type in ("hq", "lmort", "hmort") else fy,
            u.type != "hq",
        )
    jogo.units += units


def near_enemy(jogo, u):
    """Meta: chegar perto do inimigo mais próximo."""
    es = jogo.en(u.side)
    if not es or u.type in ("hq", "lmort", "hmort", "hmg", "sniper"):
        return None
    e = min(es, key=lambda e: jogo.dist(e.pos, u.pos))
    d = jogo.dist(e.pos, u.pos)
    return e.pos if d > 28 else None


def vp_units(jogo):
    """1 PV por unidade inimiga destruída."""
    jogo.vp[0] += jogo.killed[1]
    jogo.vp[1] += jogo.killed[0]


def obj_goal(jogo, u):
    """Meta: cada esquadrão vai ao objetivo mais próximo ainda livre."""
    if u.type not in ("squad", "hq") or not jogo.objs:
        return None
    if u.type == "hq":
        return None
    al = [x for x in jogo.al(u.side) if x.type == "squad"]
    ob = list(jogo.objs)
    best = None
    if u.obj is None or jogo.turn != getattr(jogo, "_gt", {}).get(u.side):
        jogo._gt = getattr(jogo, "_gt", {})
        jogo._gt[u.side] = jogo.turn
        free = list(al)
        k = 0
        while free:
            for o in ob:
                if not free:
                    break
                x = min(free, key=lambda z: math.hypot(z.pos[0] - o[0], z.pos[1] - o[1]))
                x.obj = o
                free.remove(x)
    return u.obj


def encontro(jogo, F):
    """Batalha de Encontro (Livro de Regras)."""
    scatter(jogo, STD)
    jogo.r.shuffle(jogo.ter)
    deploy(jogo, F[0], 2, 30)
    deploy(jogo, F[1], 92, 120)
    jogo.goal = near_enemy
    jogo.finish = lambda jogo: (vp_units(jogo), setattr(jogo, "over", jogo.win_vp()))


def captura(jogo, F):
    """Captura de Objetivos (Livro de Regras)."""
    jogo.objs = [(91.5, 61), (46.5, 61), (136.5, 61)]
    scatter(jogo, STD)
    jogo.ter = [t for t in jogo.ter if not (t.k == "bld" and any((t.has(o) for o in jogo.objs)))]
    deploy(jogo, F[0], 2, 30)
    deploy(jogo, F[1], 92, 120)
    jogo.goal = obj_goal

    def fin(jogo):
        vp_units(jogo)
        jogo.oc = [jogo.control(o) for o in jogo.objs]
        for c in jogo.oc:
            if c is not None:
                jogo.vp[c] += 3
        jogo.over = jogo.win_vp()

    jogo.finish = fin


def hold_goal(o):
    """Meta: ir para um ponto fixo."""

    def g(jogo, u):
        if u.type != "squad":
            return None
        return o

    return g


def defesa(jogo, F):
    """Defesa de Posição (Livro de Regras)."""
    o = (91.5, 91.5)
    jogo.objs = [o]
    jogo.maxturn = 7 if any(u.cap for u in F[1]) else 6
    jogo.maioria = True
    jogo.ter = [
        Ter("bld", *o, 10),
        Ter("fence", 70, 85, 8),
        Ter("fence", 113, 85, 8),
        Ter("wood", 91.5, 113, 8),
    ]
    scatter(jogo, [("wood", 12), ("wood", 11), ("wall", 8), ("bld", 9), ("fence", 8)], y1=70)
    d = F[1]
    sq = [u for u in d if u.type == "squad"]
    ot = [u for u in d if u.type != "squad"]
    P = [(91.5, 90), (70, 83), (113, 83), (91.5, 111), (50, 95), (133, 95)]
    for i, u in enumerate(sq):
        u.pos = P[i]
    for i, u in enumerate(ot):
        u.pos = (91.5 + (i - 1) * 16, 113) if u.type != "hmg" else (113, 86)
    half = len(d) // 2
    for u in (sq + [x for x in ot if x.type == "hmg"])[:half]:
        u.amb = True
    jogo.units += d
    deploy(jogo, F[0], 2, 35 if len(sq) == 2 else 30)  # numa Seção, o Atacante começa mais perto
    jogo.goal = lambda jogo, u: (
        o
        if u.type == "squad"
        and (u.side == 0 or math.hypot(u.pos[0] - o[0], u.pos[1] - o[1]) > 30 or jogo.turn >= jogo.maxturn - 1)
        else None
    )
    jogo.finish = lambda jogo: setattr(jogo, "over", 0 if jogo.control(o) == 0 else 1)


def romper(jogo, F):
    """Romper a Linha (Livro de Regras)."""
    jogo.maxturn = 7
    jogo.exitvp = 3
    jogo.barr = [(61, 0, 30, "wall"), (61, 42, 80, "wall"), (61, 92, 130, "wall"), (61, 142, 183, "wall")]
    scatter(jogo, [("wood", 12), ("wood", 11), ("bld", 9), ("bld", 9), ("fence", 8), ("wall", 8)])
    deploy(jogo, F[1], 82, 120)
    deploy(jogo, F[0], 2, 20)
    jogo.exit_edge = lambda jogo, u, p: u.side == 0 and p[1] >= H - 2.5
    jogo.goal = lambda jogo, u: (u.pos[0], H) if u.side == 0 and u.type in ("squad", "hq", "lmort") else None

    def fin(jogo):
        jogo.vp[1] += jogo.killed[0]
        jogo.over = jogo.win_vp()

    jogo.finish = fin


def retirada(jogo, F):
    """Retirada (Livro de Regras)."""
    jogo.maxturn = 6
    jogo.exitvp = 2
    scatter(jogo, STD)
    a, d = (F[0], F[1])
    for i, u in enumerate(a):
        u.pos = (jogo.r.uniform(8, 19), 8 + 106 * (i + 0.5) / len(a))
    for i, u in enumerate(d):
        an = jogo.r.uniform(0, 6.28)
        u.pos = (61.5 + jogo.r.uniform(0, 30), 61 + 26 * (2 * (i + 0.5) / len(d) - 1))
    jogo.units += a + d
    jogo.exit_edge = lambda jogo, u, p: u.side == 1 and p[0] >= W - 2.5
    jogo.goal = lambda jogo, u: (W, u.pos[1]) if u.side == 1 else near_enemy(jogo, u)

    def fin(jogo):
        jogo.vp[0] += jogo.killed[1] + len(jogo.al(1))
        jogo.over = jogo.win_vp()

    jogo.finish = fin


# Bosques e crateras do mapa do Caminho Seguro: tipo, x, y e raio
CAMINHO = [
    ("wood", 61.5, 28, 9),
    ("wood", 121.5, 28, 9),
    ("crater", 91.5, 30, 7.5),
    ("crater", 76.5, 47.5, 7.5),
    ("crater", 111.5, 47.5, 7.5),
    ("crater", 91.5, 62.5, 7.5),
    ("crater", 106.5, 78, 7.5),
]


def caminho(jogo, F):
    """O Caminho Seguro (Livro de Regras)."""
    o = (91.5, 91.5)
    jogo.objs = [o]
    jogo.maxturn = 10
    jogo.maioria = True
    jogo.ter = [Ter("bunker", *o, 8), Ter("trench", 71.5, 85, 8)]
    jogo.ter += [Ter(*t) for t in CAMINHO]
    jogo.barr = [(40, 0, 183, "wire"), (55, 0, 183, "wire"), (70, 0, 183, "wire")]
    jogo.mines = [Ter("mine", 91.5, 47.5, 7.5), Ter("mine", 61.5, 47.5, 7.5)]
    sq = [u for u in F[1] if u.type == "squad"]
    hq = [u for u in F[1] if u.type == "hq"][0]
    sq[0].pos = (91.5, 90)
    sq[1].pos = (71.5, 85)
    hq.pos = (91.5, 108)
    jogo.units += F[1]
    deploy(jogo, F[0], 2, 30, 60, 125)
    jogo.goal = lambda jogo, u: (
        (o[0] + (18 if u.pos[1] < 80 else 0), o[1] - 10) if u.side == 0 and u.type == "squad" else None
    )

    def post(u):
        if (
            u.side == 0
            and u.alive
            and (u.type == "squad")
            and u.demo
            and (not u.down)
            and (math.hypot(u.pos[0] - o[0], u.pos[1] - o[1]) <= 10 + 8 + BASE)
            and any((m == "eng" for m in u.men))
        ):
            while u.demo:
                u.demo -= 1
                h = jogo.r.randint(1, 6)
                jogo.say(f"   Carga de Demolição: {h}")
                if h >= 4:
                    jogo.over = 0
                    jogo.boom = True
                    return

    jogo.post = post
    jogo.finish = lambda jogo: setattr(jogo, "over", 0 if jogo.over == 0 or jogo.control(o, 1) == 0 else 1)


def omaha(jogo, F):
    """Praia de Omaha (mini-livro Normandia)."""
    jogo.maxturn = 8
    B = [(55, 95), (91.5, 95), (128, 95)]
    jogo.objs = B
    jogo.ter = [Ter("bunker", x, y, 7) for x, y in B] + [Ter("trench", 73, 95, 7), Ter("trench", 110, 95, 7)]
    scatter(jogo, [("fence", 7)] * 5, y0=8, y1=38)
    sq = [u for u in F[1] if u.type == "squad"]
    ot = [u for u in F[1] if u.type != "squad"]
    for i, u in enumerate(sq):
        u.pos = (B + [(73, 95), (110, 95)])[i]
    for i, u in enumerate(ot):
        u.pos = [(73, 95), (110, 95), (91.5, 110)][i % 3]
    jogo.units += F[1]
    a = sorted(F[0], key=lambda u: u.type != "squad")
    h = (len(a) + 1) // 2
    jogo.wave = a[h:]

    def land(us):
        for i, u in enumerate(us):
            u.pos = (20 + 143 * (i + 0.5) / len(us), 1)
            jogo.units.append(u)

    land(a[:h])

    def st(jogo):
        if jogo.turn == 2:
            land(jogo.wave)

    jogo.scen_turn = st
    jogo.bonus = lambda jogo, a, t, m: (
        1 if a.side == 1 and jogo.turn <= 3 and (t.pos[1] <= 40) and (jogo.cover(a.pos) == 3) else 0
    )
    jogo.goal = lambda jogo, u: obj_goal(jogo, u) if u.side == 0 else None
    jogo.finish = lambda jogo: setattr(
        jogo, "over", 0 if sum((jogo.control(o) == 0 for o in B)) * 2 >= len(B) else 1
    )


def carentan(jogo, F):
    """Carentan (mini-livro Normandia)."""
    jogo.maxturn = 8
    o = (91.5, 91.5)
    jogo.objs = [o]
    jogo.ter = [
        Ter("bld", 91.5, 74, 8),
        Ter("bld", 70, 82, 9),
        Ter("bld", 113, 82, 9),
        Ter("bld", 60, 105, 9),
        Ter("bld", 122, 105, 9),
        Ter("ruin", 91.5, 95, 9),
    ]

    def road(p, q):
        for f in (0.33, 0.66, 1):
            x = p[0] + f * (q[0] - p[0])
            y = p[1] + f * (q[1] - p[1])
            if y < 61 and abs(x - 91.5) > 5:
                return True
        return False

    jogo.blocked = road
    a = F[0]
    for i, u in enumerate(a):
        u.pos = (91.5, 20 - 3 * i)
    d = F[1]
    sq = [u for u in d if u.type == "squad"]
    ot = [u for u in d if u.type != "squad"]
    P = [(91.5, 72), (70, 81), (113, 81), (91.5, 95), (60, 105)]
    for i, u in enumerate(sq):
        u.pos = P[i]
    for i, u in enumerate(ot):
        u.pos = [(91.5, 97), (72, 83), (111, 83)][i % 3]
    jogo.units += a + d
    jogo.moved = set()
    jogo.bonus = lambda jogo, a, t, m: 1 if a.side == 1 and id(t) in jogo.moved else 0
    jogo.scen_turn = lambda jogo: jogo.moved.clear()
    mv = jogo.moveto

    def m2(u, n, run):
        jogo.moved.add(id(u))
        mv(u, n, run)

    jogo.moveto = m2
    jogo.goal = lambda jogo, u: (
        ((91.5, 64) if u.pos[1] < 60 else o) if u.side == 0 and u.type == "squad" else None
    )
    jogo.finish = lambda jogo: setattr(jogo, "over", 0 if jogo.control(o) == 0 else 1)


def urban(jogo, n=16, kinds=("bld", "ruin"), pts=()):
    """Quarteirão de edifícios e ruínas."""
    for p in pts:
        jogo.ter.append(Ter("bld", *p, 10))
    for i in range(n):
        for _ in range(40):
            x, y = (jogo.r.uniform(10, 173), jogo.r.uniform(8, 114))
            if clear(jogo, x, y, 9, 2):
                jogo.ter.append(Ter(jogo.r.choice(kinds), x, y, 9))
                break


def zone_count(jogo, test):
    """Quem tem mais unidades na zona."""
    h = [0, 0]
    for u in jogo.units:
        if u.alive and (not u.down) and (u.stress < 3) and test(u.pos):
            h[u.side] += 1
    return None if h[0] == h[1] else 0 if h[0] > h[1] else 1


def caen(jogo, F):
    """Caen (mini-livro Normandia)."""
    jogo.maxturn = 8
    Z = [(40, 72), (91.5, 72), (143, 72), (65, 102), (118, 102)]
    jogo.objs = Z
    urban(jogo, 13, pts=Z)
    deploy(jogo, F[0], 2, 20)
    d = F[1]
    sq = [u for u in d if u.type == "squad"]
    ot = [u for u in d if u.type != "squad"]
    for i, u in enumerate(sq):
        u.pos = Z[i % 5]
    for i, u in enumerate(ot):
        u.pos = [(65, 102), (118, 102), (91.5, 72)][i % 3]
    jogo.units += d
    jogo.goal = lambda jogo, u: obj_goal(jogo, u) if u.side == 0 else None
    jogo.finish = lambda jogo: setattr(
        jogo,
        "over",
        (
            0
            if sum(
                (zone_count(jogo, lambda p, z=z: math.hypot(p[0] - z[0], p[1] - z[1]) <= 10) == 0 for z in Z)
            )
            >= 3
            else 1
        ),
    )


def aachen(jogo, F):
    """Aachen (mini-livro Ardenas)."""
    jogo.maxturn = 8
    urban(jogo, 17)
    deploy(jogo, F[0], 2, 20)
    deploy(jogo, F[1], 61, 120)
    jogo.nolevel6[1] = True
    Q = [(45, 30), (137, 30), (45, 80), (137, 80)]
    jogo.objs = []

    def g(jogo, u):
        if u.type != "squad":
            return None
        c = [q for q in Q[2:]]
        i = [x for x in jogo.al(u.side) if x.type == "squad"].index(u)
        if u.side == 0:
            return Q[2] if i != 0 else Q[1]
        return c[i % 2]

    jogo.goal = g

    def fin(jogo):
        if not jogo.al(1):
            jogo.over = 0
            return
        z = [
            zone_count(jogo, lambda p, a=a, b=b: (p[0] > 91.5) == a and (p[1] > 61) == b)
            for a in (0, 1)
            for b in (0, 1)
        ]
        jogo.over = 0 if sum((x == 0 for x in z)) >= 3 else 1

    jogo.finish = fin


def hurtgen(jogo, F):
    """Floresta de Hürtgen (mini-livro Ardenas)."""
    jogo.maxturn = 8
    jogo.halfrange = True
    jogo.woodlos = 20
    o = (91.5, 61)
    jogo.objs = [o]
    jogo.ter = [Ter("wood", 91.5, 61, 200)]
    deploy(jogo, F[0], 2, 30, cover=False)
    deploy(jogo, F[1], 92, 120, cover=False)
    jogo.goal = obj_goal

    def fin(jogo):
        vp_units(jogo)
        c = jogo.control(o)
        if c is not None:
            jogo.vp[c] += 3
        jogo.over = jogo.win_vp()

    jogo.finish = fin


def bastogne(jogo, F):
    """Bastogne (mini-livro Ardenas)."""
    jogo.maxturn = 8
    o = (91.5, 61)
    jogo.objs = [o]
    jogo.ter = [
        Ter("bld", 91.5, 61, 9),
        Ter("bld", 74, 72, 8),
        Ter("bld", 109, 72, 8),
        Ter("bld", 74, 50, 8),
        Ter("bld", 109, 50, 8),
    ]
    scatter(jogo, [("wood", 11)] * 6)
    d = F[1]
    sq = [u for u in d if u.type == "squad"]
    ot = [u for u in d if u.type != "squad"]
    P = [(74, 50), (109, 72), (91.5, 61), (109, 50), (74, 72)]
    for i, u in enumerate(sq):
        u.pos = P[i]
    for i, u in enumerate(ot):
        u.pos = [(91.5, 63), (74, 72), (109, 50)][i % 3]
    jogo.units += d
    E = [(60, 8), (120, 114), (8, 61), (175, 61), (120, 8), (60, 114), (91, 8), (91, 114)]
    for i, u in enumerate(F[0]):
        u.pos = E[i % 8]
    jogo.units += F[0]
    jogo.noInterv[1] = True
    jogo.shots_left = {}
    jogo.goal = lambda jogo, u: o if u.side == 0 and u.type == "squad" else None

    def et(jogo):
        if 4 <= jogo.turn < 8 and jogo.control(o) == 0:
            jogo.over = 0

    jogo.end_turn = et

    def fin(jogo):
        if jogo.over == 0:
            return
        c = jogo.control(o)
        jogo.over = 1 if c == 1 else None if c is None else 0
        jogo.draw = c is None

    jogo.finish = fin


def stalin(jogo, F):
    """Stalingrado (mini-livro Frente Leste)."""
    jogo.maxturn = 8
    Z = [(45, 85), (91.5, 85), (138, 85)]
    jogo.objs = Z
    urban(jogo, 14, pts=Z)
    deploy(jogo, F[0], 2, 20)
    d = F[1]
    sq = [u for u in d if u.type == "squad"]
    ot = [u for u in d if u.type != "squad"]
    for i, u in enumerate(sq):
        u.pos = Z[i % 3] if i < 3 else (Z[i % 3][0] + 3, Z[i % 3][1] + 4)
    for i, u in enumerate(ot):
        u.pos = (Z[i % 3][0] - 3, Z[i % 3][1] + 3)
    jogo.units += d
    jogo.goal = lambda jogo, u: obj_goal(jogo, u) if u.side == 0 else None
    jogo.finish = lambda jogo: setattr(jogo, "over", 0 if all((jogo.control(z) == 0 for z in Z)) else 1)


def pavlov(jogo, F):
    """Casa de Pavlov (mini-livro Frente Leste)."""
    jogo.maxturn = 7
    o = (91.5, 61)
    jogo.objs = [o]
    jogo.ter = [Ter("bunker", *o, 12)]
    for _ in range(10):
        for _ in range(40):
            x, y = (jogo.r.uniform(10, 173), jogo.r.uniform(8, 114))
            if math.hypot(x - 91.5, y - 61) > 41 and clear(jogo, x, y, 9, 2):
                jogo.ter.append(Ter("ruin", x, y, 9))
                break
    jogo.barr = [(41, 60, 123, "wire"), (81, 60, 123, "wire")]
    jogo.mines = [Ter("mine", 70, 61, 7.5)]
    for i, u in enumerate(F[1]):
        u.pos = (91.5 + (i % 3 - 1) * 5, 61 + i // 3 * 4 - 2)
    jogo.units += F[1]
    E = [(60, 8), (120, 114), (91, 8), (91, 114), (130, 8), (50, 114), (8, 61), (175, 61)]
    for i, u in enumerate(F[0]):
        u.pos = E[i % 8]
    jogo.units += F[0]
    jogo.goal = lambda jogo, u: o if u.side == 0 and u.type == "squad" else None
    jogo.spcalways = True

    def et(jogo):
        if jogo.control(o) == 0:
            jogo.over = 0

    jogo.end_turn = et
    jogo.finish = lambda jogo: setattr(jogo, "over", 0 if jogo.over == 0 else 1)
