"""Motor do simulador do Vanguarda 44.

Joga partidas inteiras com as regras do Livro de Regras. Só usa a biblioteca padrão do Python.
Cada unidade é um ponto na mesa com uma lista de homens. Distâncias em centímetros.
O que fica de fora está no README.md.
"""

import random, math
from functools import lru_cache
from math import comb

W, H = (183.0, 122.0)  # mesa
BASE = 5.0  # desconto de centro a centro para base a base

# Tabela de Armas: alcance e dados
RANGE = {"pistol": 10, "rifle": 60, "smg": 20, "lmg": 75, "bar": 75, "hmg": 90, "sniper": 100}
DICE = {"pistol": 1, "rifle": 1, "smg": 2, "lmg": 4, "bar": 3, "hmg": 5, "sniper": 1}
HEAVY = {"lmg", "bar", "hmg"}
# Por Qualidade de Tropa (Inexperiente, Regular, Veterana): Teste de Dano e Teste de Ordem
DMG = {"I": 3, "R": 4, "V": 5}
ORD = {"I": 4, "R": 3, "V": 2}


def phit(need):
    """Chance de acertar com o número necessário, contando a confirmação do 6."""
    if need <= 2:
        return 5 / 6
    if need <= 6:
        return (7 - need) / 6
    return {7: 1 / 12, 8: 1 / 18}.get(need, 1 / 36)


def roll_hit(r, need):
    """Rola um Teste de Acerto."""
    d = r.randint(1, 6)
    if d == 1:
        return False
    if need <= 6:
        return d >= need
    if d < 6:
        return False
    return r.randint(1, 6) >= {7: 4, 8: 5}.get(need, 6)


# Regras fáceis de trocar para teste. Os valores são os do livro.
# Na linha de comando: python3 simulador/rodar.py captura --regra smg_corpo_a_corpo=1
REGRAS = dict(
    smg_corpo_a_corpo=2,  # dados por miniatura com SMG no Corpo a Corpo
    diferenca_que_destroi=3,  # baixas de diferença que destroem quem perdeu o Corpo a Corpo
    morteiro=(6, 5, 4),  # Ajuste de Mira: 1º tiro, 2º tiro, 3º em diante
    dados_hmg=5,
    carga_em_dificil=True,  # carga por Terreno Difícil, com no máximo 15cm
    fogo_de_marcha=True,  # Regra do Exército americano
    fogo_continuo=True,  # Regra do Exército alemão
    desempate_por_unidades=True,  # empate em PV: vence quem perdeu menos unidades
    aniquilar_vence=True,  # no Corpo a Corpo, quem fica sozinho de pé vence, sem recuo nem Stress
    municiador_atira=False,  # o Municiador da LMG ou da BAR atira no mesmo ataque que ela
    dados_lmg=4,
    dados_bar=3,
    assalto_smg=True,  # quem carrega com maioria de SMG sofre reação com -2 e rola 3 dados por SMG
    # Irmãos de Armas. "partida": cada esquadrão ignora o Stress de 1 ataque na partida inteira;
    # "turno": 1 nível por turno; "um": 1 nível por turno, em só 1 esquadrão
    airborne="partida",
    arame_encerra=True,  # cruzar o arame farpado encerra o movimento
    beira_livre=True,  # quem atira a até 5cm da beira do bosque não dá cobertura ao alvo no aberto
    reagrupar_livre=False,  # quem está sem Stress também pode Reagrupar
    homens_por_abertura=4,  # quantos atiram por uma porta ou janela (None: todos)
    homens_na_fenda=6,  # quantos atiram pela fenda da frente de um Bunker
    andar_inteiro=True,  # a carga contra um edifício é contra todas as unidades inimigas dentro dele
    destruido_perde=True,  # quem perde todas as unidades perde a partida, seja qual for o cenário
)

# Tipos de terreno e a cobertura que cada um dá
COVER = {"wood": 1, "fence": 1, "wall": 2, "bld": 2, "ruin": 2, "trench": 2, "bunker": 3, "crater": 1}


class Ter:
    """Um terreno circular: tipo, centro e raio."""

    __slots__ = ("k", "x", "y", "r")

    def __init__(self, k, x, y, r):
        self.k, self.x, self.y, self.r = (k, x, y, r)

    def has(self, p):
        return (p[0] - self.x) ** 2 + (p[1] - self.y) ** 2 <= self.r * self.r


def chord(t, p, q):
    """Quantos cm da linha p-q passam por dentro do terreno."""
    dx, dy = (q[0] - p[0], q[1] - p[1])
    L = math.hypot(dx, dy)
    if L < 1e-06:
        return 0.0
    fx, fy = (p[0] - t.x, p[1] - t.y)
    b = (fx * dx + fy * dy) / L
    c = fx * fx + fy * fy - t.r * t.r
    disc = b * b - c
    if disc <= 0:
        return 0.0
    s = math.sqrt(disc)
    a0 = max(0, -b - s)
    a1 = min(L, -b + s)
    return max(0.0, a1 - a0)


# Esquadrões prontos, todos com 10 slots. "ast" é o Municiador.
SQ = {
    "linha": ["sgt_smg"] + ["rifle"] * 8,
    "parede": ["sgt_rifle"] + ["rifle"] * 9,
    "choque": ["sgt_smg"] + ["smg"] * 4,
    "base": ["sgt_rifle", "lmg", "ast"] + ["rifle"] * 4,
    "padrao": ["sgt_smg", "lmg", "ast"] + ["rifle"] * 3,
    "bar": ["sgt_rifle", "bar", "ast"] + ["rifle"] * 5,
    "bar2": ["sgt_rifle", "bar", "ast", "bar", "ast"] + ["rifle"],
    "base_med": ["sgt_rifle", "lmg", "ast", "medic"] + ["rifle"] * 3,
    "parede_med": ["sgt_rifle", "medic"] + ["rifle"] * 8,
    "eng": ["sgt_smg", "eng", "eng"] + ["rifle"] * 4,
    # os dois esquadrões americanos da Seção pronta do livro (os alemães são "padrao" e "base")
    "bar_smg": ["sgt_smg", "bar", "ast"] + ["rifle"] * 4,
    "linha_med": ["sgt_smg", "medic"] + ["rifle"] * 7,
}
WEAP = {
    "sgt_smg": "smg",
    "sgt_rifle": "rifle",
    "rifle": "rifle",
    "smg": "smg",
    "lmg": "lmg",
    "bar": "bar",
    "ast": "rifle",
    "medic": "pistol",
    "eng": "smg",
    "off": "pistol",
    "aux": "rifle",
    "hmg": "hmg",
    "hast": None,
    "sniper": "sniper",
    "obs": None,
    "mort": None,
    "mast": None,
}
# Quem assume a arma quando o Operador morre
ASSUME = {"lmg": "ast", "bar": "ast", "hmg": "hast", "sniper": "obs", "mort": "mast"}
# Ordem em que o defensor escolhe as próprias baixas
LOSS = [
    "rifle",
    "smg",
    "aux",
    "eng",
    "hast",
    "obs",
    "mast",
    "ast",
    "sgt_rifle",
    "sgt_smg",
    "off",
    "bar",
    "lmg",
    "hmg",
    "sniper",
    "mort",
    "medic",
]


class Unit:
    """Uma unidade em campo. side: 0 é o primeiro lado (o Atacante), 1 é o outro."""

    __slots__ = (
        "side",
        "type",
        "men",
        "q",
        "stress",
        "down",
        "amb",
        "pos",
        "acted",
        "alive",
        "ign",
        "dot",
        "nat",
        "name",
        "aimt",
        "aimn",
        "moved",
        "medused",
        "lostsgt",
        "cap",
        "val",
        "obj",
        "out",
        "fired_amb",
        "man0",
        "demo",
    )

    def __init__(self, side, type, men, q, nat, name):
        self.side, self.type, self.men, self.q, self.nat, self.name = (side, type, list(men), q, nat, name)
        self.stress = 0
        self.down = self.amb = self.acted = False
        self.alive = True
        self.ign = 0
        self.pos = (0, 0)
        self.aimt = None
        self.aimn = 0
        self.moved = False
        self.medused = False
        self.lostsgt = False
        self.obj = None
        self.out = False
        self.fired_amb = False
        self.val = {"squad": 5, "hq": 5, "hmg": 4, "sniper": 3, "lmort": 3, "hmort": 4}[type]
        self.man0 = len(self.men)
        self.demo = sum((m == "eng" for m in men))
        self.cap = False

    def hassgt(self):
        return any((m.startswith("sgt") for m in self.men))


def mk_support(k, side, q, nat, n):
    """Cria uma Unidade de Suporte."""
    m = {
        "hmg": ["hmg", "hast"],
        "sniper": ["sniper", "obs"],
        "lmort": ["mort", "mast"],
        "hmort": ["mort", "mast", "mast"],
    }[k]
    return Unit(side, k, m, q, nat, f"{k}{n}")


@lru_cache(None)
def binom(n, p6):
    """Distribuição binomial com chance p6/6."""
    p = p6 / 6
    return tuple((comb(n, k) * p**k * (1 - p) ** (n - k) for k in range(n + 1)))


@lru_cache(None)
def cqc_odds(na, pa, nd, pd, da, dd, diff=3, sozinho=True):
    """Chances de um Corpo a Corpo: (destrói, vence, empata, perde, é destruído)."""
    A = binom(da, pa)
    D = binom(dd, pd)
    k = w = t = l = kd = 0
    for i, x in enumerate(A):
        ci = min(i, nd)
        for j, y in enumerate(D):
            cj = min(j, na)
            pr = x * y
            if sozinho and ci >= nd and cj < na:
                k += pr
            elif sozinho and cj >= na and ci < nd:
                kd += pr
            elif ci > cj:
                if ci - cj >= diff or ci >= nd:
                    k += pr
                else:
                    w += pr
            elif ci == cj:
                if ci >= nd:
                    k += pr
                t += pr
            elif cj - ci >= diff or cj >= na:
                kd += pr
            else:
                l += pr
    return (k, w, t, l, kd)


class Game:
    """Uma partida. O cenário (cenarios.py) monta a mesa e define metas e vitória."""

    def __init__(self, seed, scen, forces, rules=None, policy=(1.0, 1.0), log=None, maxturn=6):
        self.r = random.Random(seed)
        self.R = dict(REGRAS)
        self.R.update(rules or {})
        self.log = log
        self.units = []
        self.ter = []
        self.barr = []
        self.brechas = []  # onde os Engenheiros já cortaram o arame
        self.turn = 0
        self.maxturn = maxturn
        self.vp = [0, 0]
        self.policy = policy
        self.pc = [0, 0]
        self.spc = [0, 0]
        self.rush = [False, False]
        self.assault = [False, False]
        self.stats = dict(
            act=0, cause={}, cas={}, fail=0, first=None, charges=0, chwin=0, stress_kill=0, regroup=0
        )
        self.nolevel6 = [False, False]
        self.usou_irmaos = []  # esquadrões Airborne que já gastaram a regra
        self.bonus = None
        self.over = None
        self.objs = []
        self.goal = None
        self.pre = False
        self.shots_left = None
        self.noInterv = [False, False]
        self.maioria = False
        self.halfrange = False
        self.woodlos = 10
        self.blocked = None
        self.loscache = {}
        self.scen = scen
        self.killed = [0, 0]
        self.exit_edge = None
        scen(self, forces)
        pass

    def say(self, *a):
        """Anota uma linha no registro da partida."""
        if self.log is not None:
            self.log.append(" ".join((str(x) for x in a)))

    def cover(self, p, frm=None):
        """Cobertura de quem está em p: 0, 1, 2 ou 3."""
        c = 0
        for t in self.ter:
            if t.has(p):
                c = max(c, COVER[t.k])
            elif frm is not None and t.k == "wood":
                d = chord(t, frm, p)
                # quem atira da beira do bosque não dá cobertura ao alvo lá fora
                if d > (5 if self.R["beira_livre"] and t.has(frm) else 0):
                    c = max(c, 1)
        return c

    def cobre_carga(self, p, q):
        """Cobertura de quem carrega de q até p, no ponto do caminho mais perto de p."""
        L = math.hypot(q[0] - p[0], q[1] - p[1]) or 1
        x = (p[0] + (q[0] - p[0]) / L * BASE, p[1] + (q[1] - p[1]) / L * BASE)
        # muro, trincheira ou parede do alvo não protege quem chega nele
        return max((COVER[t.k] for t in self.ter if t.k in ("wood", "ruin", "crater") and t.has(x)), default=0)

    def los(self, p, q):
        """Existe Linha de Visão entre p e q?"""
        k = (round(p[0]), round(p[1]), round(q[0]), round(q[1]))
        v = self.loscache.get(k)
        if v is None:
            wood = 0
            v = True
            for t in self.ter:
                if t.k in ("bld", "bunker"):
                    dp, dq = t.has(p), t.has(q)
                    if not dp and not dq and chord(t, p, q) > 1:
                        v = False
                        break
                    # o Bunker só vê e é visto pela frente e pelos fundos
                    if t.k == "bunker" and dp != dq and abs((q if dp else p)[1] - t.y) < 5:
                        v = False
                        break
                elif t.k == "wood":
                    wood += chord(t, p, q)
            if wood > self.woodlos:
                v = False
            self.loscache[k] = v
        return v

    def dist(self, p, q):
        """Distância de base a base."""
        return max(0, math.hypot(p[0] - q[0], p[1] - q[1]) - BASE)

    def path(self, p, q, M, run):
        """Anda de p até q com M cm e devolve a posição final."""
        L = math.hypot(q[0] - p[0], q[1] - p[1])
        if L < 0.5 or M <= 0:
            return p
        diff = False
        cost = 0
        parada = 2
        for t in self.ter:
            c = chord(t, p, q)
            if c > 0 or t.has(p):
                if t.k in ("wood", "ruin") and c > 0.5:
                    diff = True
                if t.k in ("wall", "fence", "bld", "bunker", "trench") and (not (t.has(p) and t.has(q))):
                    cost += 5
        for y, x0, x1, kind in self.barr:
            if (p[1] - y) * (q[1] - y) < 0:
                f = (y - p[1]) / (q[1] - p[1])
                x = p[0] + f * (q[0] - p[0])
                if x0 <= x <= x1:
                    if kind == "wire":
                        diff = True
                        if self.R["arame_encerra"] and not run and f < parada:
                            parada = f
                        if run:
                            q = (
                                p[0] + (q[0] - p[0]) * max(0, f - 0.02),
                                p[1] + (q[1] - p[1]) * max(0, f - 0.02),
                            )
                            L = math.hypot(q[0] - p[0], q[1] - p[1])
                            if L < 0.5:
                                return p
                    else:
                        cost += 5
        if diff and run:
            M = max(0, M - 15)  # 15cm no máximo, menos o desconto do Stress
        M -= cost
        if M <= 0:
            return p
        f = min(1, M / L)
        if f > parada:
            f = min(f, parada + 1 / L)
        n = (p[0] + f * (q[0] - p[0]), p[1] + f * (q[1] - p[1]))
        n = (min(W - 1, max(1, n[0])), min(H - 1, max(1, n[1])))
        if self.blocked and self.blocked(p, n):
            return p
        return n

    def mvmax(self, u, run):
        """Movimento máximo, já com o desconto do Stress."""
        m = 30 if run else 15
        if u.stress >= 6:
            return 0
        return m - (10 if u.stress >= 3 else 5 if u.stress >= 1 else 0)

    def en(self, side):
        """Unidades inimigas em campo."""
        return [u for u in self.units if u.alive and u.side != side]

    def al(self, side):
        """Unidades amigas em campo."""
        return [u for u in self.units if u.alive and u.side == side]

    def predio(self, u):
        """O edifício ou Bunker em que a unidade está, se houver."""
        return next((t for t in self.ter if t.k in ("bld", "bunker") and t.has(u.pos)), None)

    def atiradores(self, u, d, apos, tpos):
        """Quem consegue atirar: pelas aberturas de um edifício só cabem alguns homens."""
        t = next((t for t in self.ter if t.k in ("bld", "bunker") and t.has(apos)), None)
        n = self.R["homens_por_abertura"]
        if n is None or t is None or t.has(tpos):
            return u.men
        if t.k == "bunker" and tpos[1] < t.y:
            n = self.R["homens_na_fenda"]
        armas = any(m in ("lmg", "bar") for m in u.men)

        def forca(m):
            w = WEAP[m]
            if w is None or d > RANGE[w] or (m == "ast" and armas):
                return 0
            return self.R.get("dados_" + w, DICE[w])

        return sorted(u.men, key=forca, reverse=True)[:n]

    def groups(self, u, mode, d, apos=None, tpos=None):
        """Dados e modificadores de cada arma que alcança o alvo.

        mode: 'fire' Atirar, 'adv' Avançar, 'fm' Fogo e Movimento, 'react' Fogo de Reação, 'amb' Emboscada."""
        g = {}
        if mode == "react":
            d = min(d, 2)
        solo = not any((m in ("ast", "hast", "obs") for m in u.men))
        assists = sum((m == "ast" for m in u.men))
        guns = sum((m in ("lmg", "bar") for m in u.men))
        for m in u.men if tpos is None else self.atiradores(u, d, apos or u.pos, tpos):
            w = WEAP[m]
            if w is None:
                continue
            if m == "ast" and guns and not self.R["municiador_atira"]:
                continue
            R = RANGE[w]
            if self.halfrange and w != "sniper" and (w != "pistol"):
                R /= 2
            if d > R:
                continue
            mod = 0
            ld = d > R / 2 and w != "sniper"
            if ld:
                if u.stress >= 3:
                    continue
                mod -= 1
            if u.stress >= 3:
                mod -= 1
            if (
                mode == "adv"
                and w not in ("smg",)
                and (not (w == "rifle" and u.nat.startswith("us") and (not self.R["fogo_de_marcha"])))
                and (not (w == "lmg" and u.nat.startswith("uk")))
            ):
                mod -= 1
            if (
                mode == "fm"
                and w == "rifle"
                and (self.R["fogo_de_marcha"] or not u.nat.startswith("us"))
                and (m != "ast")
            ):
                mod -= 1
            if mode == "react":
                mod -= 1
            if mode == "amb":
                mod += 1
            n = self.R.get("dados_" + w, DICE[w])
            if w in ("lmg", "hmg") and u.nat.startswith("de") and (not self.R["fogo_continuo"]):
                n += 1
            if w in ("lmg", "bar", "hmg") and (solo or (w != "hmg" and assists < guns)):
                if mode == "adv":
                    continue
                mod -= 2 if u.nat.startswith("de") else 1
            if w == "hmg" and mode in ("adv", "fm"):
                continue
            if w == "sniper":
                if mode == "adv":
                    mod -= 1
            if u.type == "hq" and len(u.men) == 1:
                mod -= 1
            g[w, mod] = g.get((w, mod), 0) + n
        return [(n, w, mod) for (w, mod), n in g.items()]

    def cont(self, a, w, mode):
        """Fogo Contínuo vale para este disparo?"""
        return (
            self.R["fogo_continuo"]
            and w in ("lmg", "hmg")
            and a.nat.startswith("de")
            and (mode in ("fire", "fm"))
        )

    def marrr(self, a, w, mode):
        """Fogo de Marcha: rola de novo 1 dado de Rifle?"""
        return (
            self.R["fogo_de_marcha"]
            and a.nat.startswith("us")
            and (a.type == "squad")
            and (w == "rifle")
            and (mode in ("adv", "fm"))
        )

    def marcha(self, a, w, mode):
        """Fogo de Marcha: o acerto de Rifle causa 2 de Stress?"""
        return (
            self.R["fogo_de_marcha"]
            and a.nat.startswith("us")
            and (a.type == "squad")
            and (w == "rifle")
            and (mode in ("adv", "fm"))
        )

    def assalto(self, u):
        """A carga desta unidade é um Assalto (maioria dos homens com SMG)?"""
        return self.R["assalto_smg"] and 2 * sum(WEAP[m] == "smg" for m in u.men) > len(u.men)

    def extra(self, a, t, mode):
        """Bônus no Acerto: regra do cenário e Fogo de Reação contra um Assalto."""
        b = self.bonus(self, a, t, mode) if self.bonus else 0
        return b - (1 if mode == "react" and self.assalto(t) else 0)

    def ev(self, a, apos, t, mode, tpos=None, auto=False):
        """Valor esperado de um disparo: (baixas, chance de acertar, Stress)."""
        tpos = tpos or t.pos
        d = self.dist(apos, tpos)
        if a.type in ("lmort", "hmort"):
            return (0, 0, 0)
        if not self.los(apos, tpos):
            return (0, 0, 0)
        cov = (self.cobre_carga(apos, tpos) if mode == "react" else self.cover(tpos, apos)) + (1 if t.down else 0)
        ex = self.extra(a, t, mode) - (1 if auto else 0)
        pk = (7 - DMG[t.q]) / 6
        e = 0
        miss = 1
        hv = False
        for n, w, mod in self.groups(a, mode, d, apos, tpos):
            if w == "sniper":
                p = phit(5 + cov - mod - ex)
                p = p + (1 - p) * p if "obs" in a.men else p
                return (p, p, 1)
            p = phit(4 + cov - mod - ex)
            e += n * p * pk
            miss *= (1 - p) ** n
            if self.cont(a, w, mode):
                e += p * pk * (1 - p**n)
            if self.marrr(a, w, mode):
                e += p * pk * min(1, n * (1 - p))
            if w in HEAVY or self.marcha(a, w, mode):
                hv = True
        return (e, 1 - miss, 2 if hv else 1)

    def fval(self, a, apos, t, mode, tpos=None, auto=False):
        """Nota que o jogador automático dá a um disparo."""
        e, p, st = self.ev(a, apos, t, mode, tpos, auto)
        if p <= 0:
            return 0
        n = len(t.men)
        v = min(e, n) * 1.0 + p * st * 0.55
        if a.type == "sniper" and p > 0:
            v = p * (
                4 if "off" in t.men else 2.6 if any((m in ("lmg", "bar", "hmg") for m in t.men)) else 1.6
            )
        if t.stress + st >= 6:
            v += p * t.val
        elif e >= n * 0.8:
            v += t.val * 0.6
        v *= 1 + 0.15 * (t.stress >= 2)
        return v

    def addstress(self, u, n, why):
        """Sobe o Stress da unidade e trata o Nível 6."""
        if not u.alive or n <= 0:
            return
        if u.nat == "us_ab" and u.type == "squad" and u not in self.usou_irmaos:
            if self.R["airborne"] == "partida":
                if u.stress + n - u.ign >= 4:
                    self.usou_irmaos.append(u)
                    self.say(f"   {u.name}: Irmãos de Armas, ignora o Stress")
                    return
            elif self.R["airborne"] == "turno" or not any(x.side == u.side for x in self.usou_irmaos):
                self.usou_irmaos.append(u)
                n -= 1
        k = min(n, u.ign)
        u.ign -= k
        n -= k
        if n <= 0:
            return
        u.stress = min(6, u.stress + n)
        self.say(f"   {u.name} sobe para Stress {u.stress}")
        if u.stress >= 6:
            if u.nat == "de_fj" and u.type == "squad" and (self.r.randint(1, 6) >= 4):
                self.say(f"   {u.name}: Até o Último Homem, fica")
                return
            if self.nolevel6[u.side] and len(self.al(u.side)) > 1:
                return
            self.kill(u, "stress:" + why)

    def burn(self, u):
        """Tira do saco o dado de quem foi destruído, ou gastou a Emboscada, antes de agir."""
        if not u.acted and u.side in getattr(self, "bag", []):
            self.bag.remove(u.side)
        u.acted = True

    def kill(self, u, why):
        """Remove a unidade do jogo."""
        if not u.alive:
            return
        u.alive = False
        self.killed[u.side] += 1
        self.burn(u)
        self.stats["cause"][why] = self.stats["cause"].get(why, 0) + 1
        self.say(f"   ** {u.name} fora de combate ({why})")
        if "off" in u.men:
            self.pc[u.side] = 0

    def wound(self, u, n, why, medic=True, pick=None):
        """Aplica baixas, com o teste do Médico e a troca de comando."""
        self.stats["cas"][why] = self.stats["cas"].get(why, 0) + n
        for _ in range(n):
            if not u.men or not u.alive:
                break
            if medic:
                md = [
                    x
                    for x in self.al(u.side)
                    if "medic" in x.men and (not x.medused) and (self.dist(x.pos, u.pos) <= 15)
                ]
                if md:
                    md[0].medused = True
                    if self.r.randint(1, 6) >= 5:
                        self.say("   Médico salva 1")
                        continue
            m = pick if pick in u.men else min(u.men, key=LOSS.index)
            pick = None
            u.men.remove(m)
            if ASSUME.get(m) in u.men:
                u.men[u.men.index(ASSUME[m])] = m
            if m.startswith("sgt") and u.men:
                if u.nat == "de_heer":
                    for x in ("rifle", "smg", "ast"):
                        if x in u.men:
                            u.men[u.men.index(x)] = "sgt_rifle" if x != "smg" else "sgt_smg"
                            break
                else:
                    u.lostsgt = True
                    self.addstress(u, 1, why)
            if m == "off":
                self.pc[u.side] = 0
        if u.alive and (not u.men):
            self.kill(u, "baixas:" + why)

    def fire(self, a, t, mode, auto=False):
        """Resolve um disparo inteiro (Passos A, B e C)."""
        d = self.dist(a.pos, t.pos)
        cov = (self.cobre_carga(a.pos, t.pos) if mode == "react" else self.cover(t.pos, a.pos)) + (1 if t.down else 0)
        ex = self.extra(a, t, mode) - (1 if auto else 0)
        tag = {"react": "reação", "amb": "emboscada"}.get(mode, "")
        if a.type == "sniper":
            mod = [g for g in self.groups(a, mode, d, a.pos, t.pos)]
            if not mod:
                return
            need = 5 + cov - mod[0][2] - ex
            h = roll_hit(self.r, need) or ("obs" in a.men and roll_hit(self.r, need))
            self.say(f"   {a.name} mira {t.name} ({need}+): {('acerta' if h else 'erra')}")
            if h:
                pick = (
                    "off"
                    if "off" in t.men
                    else next((m for m in ("hmg", "mort", "sniper", "lmg", "bar") if m in t.men), None)
                    or next((m for m in t.men if m.startswith("sgt")), None)
                )
                self.wound(t, 1, "sniper", False, pick)
                if t.alive:
                    self.addstress(t, 1, "sniper")
            return
        hits = {}
        tot = 0
        for n, w, mod in self.groups(a, mode, d, a.pos, t.pos):
            need = 4 + cov - mod - ex
            h = sum((roll_hit(self.r, need) for _ in range(n)))
            tot += n
            if h < n and self.cont(a, w, mode):
                h += roll_hit(self.r, need)
            if self.marrr(a, w, mode):
                h += sum((roll_hit(self.r, need) for _ in range(min(1, n - h))))
            if h:
                hits[w] = hits.get(w, 0) + h
        if not hits:
            self.say(f"   {a.name} atira em {t.name} a {d:.0f}cm: {tot} dados, nenhum acerto")
            return
        k = 0
        for w, h in hits.items():
            c = sum((self.r.randint(1, 6) >= DMG[t.q] for _ in range(h)))
            k += c
            if c:
                self.stats["cas"][w] = self.stats["cas"].get(w, 0) + c
        self.say(
            f"   {a.name} atira em {t.name} a {d:.0f}cm: {tot} dados, {sum(hits.values())} acertos, {k} baixas"
        )
        why = ("hmg" if "hmg" in hits else "esq") + (":" + tag if tag else "")
        hv = any((w in HEAVY or self.marcha(a, w, mode) for w in hits))
        base = self.stats["cas"].get(why, 0)
        self.wound(t, k, why)
        self.stats["cas"][why] = base
        if t.alive:
            st = 2 if hv else 1
            self.addstress(t, st, why)

    def mortar(self, a, t, auto):
        """Resolve um tiro de morteiro, com Ajuste de Mira."""
        a.aimn = a.aimn + 1 if a.aimt is t else 1
        a.aimt = t
        need = self.R["morteiro"][min(a.aimn, 3) - 1] + (1 if auto else 0) + (0 if "mast" in a.men else 1)
        h = roll_hit(self.r, need)
        if not h and a.nat == "us_reg" and (not self.stats.get("rr%d" % self.turn)):
            self.stats["rr%d" % self.turn] = 1
            h = roll_hit(self.r, need)
        self.say(f"   {a.name} dispara em {t.name} (tiro {a.aimn}, {need}+): {('acerta' if h else 'erra')}")
        if h:
            n = (self.r.randint(1, 6) + 1) // 2 if a.type == "lmort" else self.r.randint(1, 6)
            c = sum((self.r.randint(1, 6) >= DMG[t.q] for _ in range(n)))
            self.wound(t, c, a.type, False)
            if t.alive:
                self.addstress(t, 1 if a.type == "lmort" else 2, a.type)

    def cdice(self, u, carga=False):
        """Dados que a unidade rola no Corpo a Corpo."""
        smg = self.R["smg_corpo_a_corpo"] + (1 if carga and self.assalto(u) else 0)
        return sum((smg if WEAP[m] == "smg" else 1 for m in u.men))

    def p6(self, a, t):
        """Faces do dado que causam baixa no alvo."""
        return min(5, 7 - DMG[t.q] + (1 if a.nat.startswith("su") and a.type == "squad" else 0))

    def charge(self, a, t):
        """Resolve uma carga: Fogo de Reação, combate e recuo."""
        self.stats["charges"] += 1
        self.say(f"   {a.name} carrega {t.name}")
        casa = self.predio(t) if self.R["andar_inteiro"] else None
        alvos = [t] + [x for x in self.al(t.side) if casa and x is not t and casa.has(x.pos)]
        for x in alvos:
            if not x.down and a.alive:
                self.fire(x, a, "react")
        if not a.alive:
            return
        na, nd = len(a.men), sum(len(x.men) for x in alvos)
        ka = sum((self.r.randint(1, 6) >= 7 - self.p6(a, t) for _ in range(self.cdice(a, True))))
        kd = sum((self.r.randint(1, 6) >= 7 - self.p6(x, a) for x in alvos for _ in range(self.cdice(x))))
        ka = min(ka, nd)
        kd = min(kd, na)
        self.say(f"   Corpo a corpo: {a.name} causa {ka}, {' e '.join(x.name for x in alvos)} causa {kd}")
        v = (t.pos[0] - a.pos[0], t.pos[1] - a.pos[1])
        L = math.hypot(*v) or 1
        v = (v[0] / L, v[1] / L)
        a.pos = (t.pos[0] - v[0] * BASE, t.pos[1] - v[1] * BASE)
        falta = ka
        for x in alvos:  # o dono reparte as baixas
            k = min(falta, len(x.men))
            falta -= k
            if k:
                self.wound(x, k, "cqc", False)
        self.wound(a, kd, "cqc", False)
        vivos = [x for x in alvos if x.alive]

        def back(u, sg, n):
            p = (u.pos[0] + sg * v[0] * n, u.pos[1] + sg * v[1] * n)
            if not (0 <= p[0] <= W and 0 <= p[1] <= H):
                self.kill(u, "cqc")
                return
            u.pos = p

        if self.R["aniquilar_vence"] and a.alive != bool(vivos):
            if a.alive:
                self.stats["chwin"] += 1
                a.pos = t.pos
        elif ka > kd:
            self.stats["chwin"] += 1
            for x in vivos:
                if ka - kd >= self.R["diferenca_que_destroi"]:
                    self.kill(x, "cqc")
                else:
                    back(x, 1, 10)
                    self.addstress(x, 2, "cqc")
            if a.alive and not any(x.alive for x in alvos):
                a.pos = t.pos
        elif kd > ka:
            if a.alive:
                if kd - ka >= self.R["diferenca_que_destroi"]:
                    self.kill(a, "cqc")
                else:
                    back(a, -1, 10)
                    self.addstress(a, 2, "cqc")
        else:
            if a.alive:
                back(a, -1, 5)
                self.addstress(a, 1, "cqc")
            for x in vivos:
                self.addstress(x, 1, "cqc")
        for x in alvos:
            x.amb = False
            self.resetaim(x)

    def incoming(self, u, pos, down=False):
        """Perigo esperado de ficar numa posição."""
        o = u.down
        u.down = down
        v = []
        for e in self.en(u.side):
            if e.type in ("lmort", "hmort"):
                continue
            x = self.fval(e, e.pos, u, "fire", pos)
            if x:
                v.append(x)
            if (
                e.type == "squad"
                and self.dist(e.pos, pos) <= 25
                and (len(e.men) >= len(u.men))
                and (not self.difficult(e.pos, pos))
            ):
                v.append(1.5)
        u.down = o
        v.sort(reverse=True)
        return sum(v[:2]) + 0.3 * sum(v[2:])

    def difficult(self, p, q):
        """A carga está proibida por causa do terreno?"""
        return not self.R["carga_em_dificil"] and self.terdif(p, q)

    def wired(self, p, q):
        """O caminho cruza arame farpado?"""
        return any((k == "wire" and (p[1] - y) * (q[1] - y) < 0 for y, _, _, k in self.barr))

    def terdif(self, p, q):
        """O caminho cruza Terreno Difícil?"""
        if any((t.k in ("wood", "ruin") and chord(t, p, q) > 0.5 for t in self.ter)):
            return True
        return any((k == "wire" and (p[1] - y) * (q[1] - y) < 0 for y, _, _, k in self.barr))

    def cands(self, u, M, run):
        """Posições candidatas para onde a unidade pode ir."""
        p = u.pos
        c = []
        tg = []
        g = self.goal(self, u) if self.goal else None
        if g:
            tg.append(g)
        es = self.en(u.side)
        if self.rushing(u):
            for z in sorted(es, key=lambda e: self.dist(e.pos, p))[:3]:
                tg.append(z.pos)
        if es:
            e = min(es, key=lambda e: self.dist(e.pos, p))
            tg.append(e.pos)
            away = (p[0] * 2 - e.pos[0], p[1] * 2 - e.pos[1])
            if u.type != "squad":
                tg.append(away)
        for t in self.ter:
            if math.hypot(t.x - p[0], t.y - p[1]) < M + t.r + 8:
                q = (t.x, t.y)
                if es and t.k in ("wood", "ruin"):
                    L = math.hypot(e.pos[0] - t.x, e.pos[1] - t.y) or 1
                    q = (t.x + (e.pos[0] - t.x) / L * (t.r - 4), t.y + (e.pos[1] - t.y) / L * (t.r - 4))
                tg.append(q)
        for x, y in self.brechas:
            if abs(y - p[1]) < M and abs(x - p[0]) < M:
                tg.append((x, y + (12 if u.side == 0 else -12)))
        for q in tg:
            n = self.path(p, q, M, run)
            if n != p:
                c.append(n)
        return c

    def rushing(self, u):
        """O lado está em modo de assalto corpo a corpo?"""
        return (
            self.rush[u.side]
            and u.type == "squad"
            and (self.turn < self.maxturn - 1)
            and bool(self.en(u.side))
        )

    def goalv(self, u, pos):
        """Quanto vale estar perto do objetivo."""
        if self.rushing(u):
            c = [e for e in self.en(u.side)]
            e = min(
                c,
                key=lambda e: math.hypot(e.pos[0] - u.pos[0], e.pos[1] - u.pos[1])
                + (0 if e.type == "squad" else 15)
                + 20 * self.difficult(u.pos, e.pos),
            )
            return -0.22 * max(0, math.hypot(pos[0] - e.pos[0], pos[1] - e.pos[1]) - 14)
        if not self.goal:
            return 0
        g = self.goal(self, u)
        if not g:
            return 0
        d = max(0, math.hypot(pos[0] - g[0], pos[1] - g[1]) - 5)
        left = self.maxturn - self.turn
        w = 0.1 if left > 2 else 0.16
        if u.type != "squad":
            w *= 0.4
        elif self.assault[u.side] == "corrida":
            w = 0.4
        elif self.assault[u.side]:
            w = 0.24
        return -w * d

    def holdv(self, u, pos, down, stress):
        """Quanto vale segurar o objetivo no fim."""
        if not self.objs or down or stress >= 3:
            return 0
        left = self.maxturn - self.turn
        if left > 1:
            return 0
        for o in self.objs:
            if math.hypot(pos[0] - o[0], pos[1] - o[1]) <= 7.5 + 8:
                return 7 if left == 0 else 3
        return 0

    def plan(self, u):
        """Escolhe a melhor ordem para a unidade: é aqui que o jogador automático pensa."""
        aggr = self.policy[u.side]
        dw = 0.55 / aggr
        rush = self.rushing(u)
        if self.assault[u.side] == "corrida" and u.type != "hq":
            dw *= 0.25
        if rush:
            dw *= 0.35
        if self.assault[u.side] and u.type == "squad":
            dw *= 0.35
            aggr *= 1.6
        pp = min(1, (7 - ORD[u.q] - (1 if u.lostsgt else 0)) / 6)
        auto = False
        if u.type in ("hmg", "sniper", "lmort", "hmort"):
            auto = not self.canpc(u)
        en = self.en(u.side)
        inc0 = self.incoming(u, u.pos, False)
        incD = self.incoming(u, u.pos, True)
        gv0 = self.goalv(u, u.pos)
        best = []

        def add(v, failv, o, *a):
            best.append((v * pp + failv * (1 - pp), o, a))

        failv = gv0 - dw * incD + self.holdv(u, u.pos, True, u.stress)
        base = failv
        L6 = u.stress >= 6
        if not auto or True:
            best.append((failv, "down", ()))
        if not auto and (u.stress or self.R["reagrupar_livre"]):
            red = sum((min(u.stress, k) for k in range(1, 7))) / 6
            v = red * 0.65 + (1.2 if u.stress >= 3 else 0) + (2.2 * min(1, inc0 / 2) if u.stress >= 4 else 0)
            best.append(
                (v + gv0 - dw * inc0 + self.holdv(u, u.pos, False, max(0, u.stress - 3)), "regroup", ())
            )
        limited = self.shots_left is not None and u.side == 1 and (self.shots_left.get(id(u), 3) <= 0)
        h0 = self.holdv(u, u.pos, False, u.stress)
        if u.type in ("lmort", "hmort"):
            fr = self.al(u.side)
            for t in en:
                d = self.dist(u.pos, t.pos)
                if d < (30 if u.type == "lmort" else 50) or (u.type == "lmort" and d > 60):
                    continue
                if not any((self.los(f.pos, t.pos) for f in fr)):
                    continue
                n = u.aimn + 1 if u.aimt is t else 1
                p = phit(self.R["morteiro"][min(n, 3) - 1] + (1 if auto else 0))
                e = (2 if u.type == "lmort" else 3.5) * (7 - DMG[t.q]) / 6
                v = p * (e + 0.6 * (1 if u.type == "lmort" else 2)) + 0.3 * (n > 1) + 0.15
                add(v + gv0 - dw * inc0, failv, "fire", t)
        elif not limited:
            for t in en:
                v = self.fval(u, u.pos, t, "fire", auto=auto)
                if v > 0:
                    add(v + gv0 - dw * inc0 + h0, failv, "fire", t)
        if L6 or auto:
            return max(best, key=lambda b: b[0])
        M = self.mvmax(u, False)
        fm = (
            u.type == "squad"
            and any((m in ("lmg", "bar") for m in u.men))
            and any((m == "ast" for m in u.men))
            and u.hassgt()
        )
        for n in self.cands(u, M, False):
            ex = self.exitv(u, n)
            pv = self.goalv(u, n) - dw * self.incoming(u, n) + self.holdv(u, n, False, u.stress) + ex
            bt = None
            bv = 0
            if u.type not in ("hmg", "hmort"):
                for t in en:
                    v = self.fval(u, n, t, "fm" if fm else "adv")
                    if v > bv:
                        bv, bt = (v, t)
            add(bv + pv, failv, "fm" if fm else "adv", n, bt)
        if "eng" in u.men and u.hassgt():
            for i, (y, x0, x1, kind) in enumerate(self.barr):
                dy = y - u.pos[1]
                if kind != "wire" or not x0 + 3 < u.pos[0] < x1 - 3 or not 0 < dy * (1 - 2 * u.side) <= M + 2:
                    continue
                n = (u.pos[0], y - (2 if dy > 0 else -2))
                # vale o caminho livre que abre para quem vem atrás
                v = self.goalv(u, (n[0], y + dy / abs(dy) * 10)) - dw * self.incoming(u, n)
                add(v, failv, "eng", n, i)
        M = self.mvmax(u, True)
        for n in self.cands(u, M, True):
            ex = self.exitv(u, n)
            add(
                self.goalv(u, n) - dw * self.incoming(u, n) + self.holdv(u, n, False, u.stress) + ex,
                failv,
                "run",
                n,
            )
        if u.type == "squad":
            for t in en:
                d = self.dist(u.pos, t.pos)
                if (
                    self.R["carga_em_dificil"]
                    and self.terdif(u.pos, t.pos)
                    and (d > self.mvmax(u, False) or self.wired(u.pos, t.pos))
                ):
                    continue
                if d > M or not self.los(u.pos, t.pos) or self.difficult(u.pos, t.pos):
                    continue
                cost = 5 * sum(
                    (
                        1
                        for x in self.ter
                        if x.k in ("wall", "fence", "bld", "bunker", "trench")
                        and x.has(t.pos)
                        and (not x.has(u.pos))
                    )
                )
                if d + cost > M:
                    continue
                if self.blocked and self.blocked(u.pos, t.pos):
                    continue
                e = 0
                if not t.down:
                    e = self.ev(t, t.pos, u, "react")[0]
                na = max(0, round(len(u.men) - e))
                if na == 0:
                    continue
                k, w, ti, l, kd = cqc_odds(
                    na,
                    self.p6(u, t),
                    len(t.men),
                    self.p6(t, u),
                    max(1, round(self.cdice(u, True) * na / len(u.men))),
                    self.cdice(t),
                    self.R["diferenca_que_destroi"],
                    self.R["aniquilar_vence"],
                )
                v = k * (t.val + len(t.men) * 0.6) + w * 3 - l * 3 - kd * (u.val + 2) - e * 1.0
                add(v * aggr + self.goalv(u, t.pos) - dw * 0.5 * inc0, failv, "charge", t)
        if not limited and u.type in ("squad", "hmg") and en:
            tnow = max([self.fval(u, u.pos, t, "fire") for t in en], default=0)
            near = min((self.dist(u.pos, e.pos) for e in en))
            if tnow < 0.4 and near < 70:
                add(0.9 + gv0 - dw * inc0 * 0.7 + h0, failv, "amb")
        return max(best, key=lambda b: b[0])

    def exitv(self, u, n):
        """Quanto vale sair pela borda da mesa."""
        if not self.exit_edge:
            return 0
        return 8 if self.exit_edge(self, u, n) else 0

    def canpc(self, u):
        """Há PC disponível para ativar esta Unidade de Suporte?"""
        hq = next((x for x in self.al(u.side) if "off" in x.men), None)
        if (
            hq
            and self.pc[u.side] > 0
            and (
                self.dist(hq.pos, u.pos) <= (30 if hq.cap else 15)
                or self.radio(hq, u)
            )
        ):
            return True
        return self.spc[u.side] > 0

    def radio(self, hq, u):
        """O Operador de Rádio está vivo e esta unidade tem Equipamento de Rádio (1, ou 2 com Capitão)?"""
        if "aux" not in hq.men:
            return False
        sup = [x for x in self.units if x.side == u.side and x.type in ("hmg", "sniper", "lmort", "hmort")]
        return u.nat == "us_reg" or sup.index(u) < (2 if hq.cap else 1)

    def paypc(self, u):
        """Gasta 1 PC."""
        if self.spc[u.side] > 0:
            self.spc[u.side] -= 1
        else:
            self.pc[u.side] -= 1

    def activate(self, side):
        """Um dado foi sorteado: escolhe e ativa uma unidade do lado."""
        c = [u for u in self.al(side) if not u.acted]
        if not c:
            return
        pl = []
        for u in c:
            b = self.plan(u)
            idle = self.goalv(u, u.pos) - 0.55 / self.policy[side] * self.incoming(u, u.pos, u.down)
            pl.append((b[0] - idle + self.r.random() * 0.05, u, b))
        _, u, (v, o, a) = max(pl, key=lambda x: x[0])
        self.execute(u, o, a)

    def order_test(self, u, o):
        """Teste de Ordem, com a Intervenção do Oficial quando sobra PC."""
        if o in ("down", "regroup"):
            return True
        hq = next((x for x in self.al(u.side) if "off" in x.men), None)
        spare = 0
        if (
            hq
            and hq is not u
            and (not self.noInterv[u.side])
            and (self.dist(hq.pos, u.pos) <= (30 if hq.cap else 15))
        ):
            sup = sum(
                (
                    1
                    for x in self.al(u.side)
                    if x.type in ("hmg", "sniper", "lmort", "hmort") and (not x.acted)
                )
            )
            spare = self.pc[u.side] - sup
        if spare > 0:
            self.pc[u.side] -= 1
            self.say("   Oficial gasta 1 PC: ordem garantida")
            return True
        d = self.r.randint(1, 6)
        ok = d - (1 if u.lostsgt else 0) >= ORD[u.q]
        self.say(f"   Teste de Ordem: {d} -> {('passa' if ok else 'falha, Abaixada')}")
        return ok

    def execute(self, u, o, a):
        """Executa a ordem escolhida."""
        u.acted = True
        u.down = False
        u.amb = False
        self.stats["act"] += 1
        if "medic" in u.men and u.stress:
            u.stress -= 1
        auto = False
        if u.type in ("hmg", "sniper", "lmort", "hmort"):
            if self.canpc(u):
                self.paypc(u)
            else:
                auto = True
        nm = {
            "fire": "Atirar",
            "adv": "Avançar",
            "fm": "Fogo e Movimento",
            "run": "Correr",
            "charge": "Correr (carga)",
            "amb": "Emboscada",
            "down": "Abaixar",
            "regroup": "Reagrupar",
            "eng": "Engenharia",
        }[o]
        self.say(f" {u.name} [{len(u.men)}h, S{u.stress}] {nm}{(' (autônomo)' if auto else '')}")
        if not self.order_test(u, o):
            u.down = True
            self.stats["fail"] += 1
            return
        if o == "down":
            u.down = True
        elif o == "regroup":
            self.stats["regroup"] += 1
            d = self.r.randint(1, 6)
            u.stress = max(0, u.stress - d)
            self.say(f"   Reagrupa {d}: Stress {u.stress}")
        elif o == "amb":
            u.amb = True
        elif o == "fire":
            t = a[0]
            if self.shots_left is not None and u.side == 1:
                self.shots_left[id(u)] = self.shots_left.get(id(u), 3) - 1
            self.react_ambush(u, t)
            if not u.alive:
                return
            if u.type in ("lmort", "hmort"):
                self.mortar(u, t, auto)
            else:
                self.fire(u, t, "fire", auto)
        elif o == "eng":
            y, x0, x1, kind = self.barr[a[1]]
            self.moveto(u, a[0], False)
            self.react_ambush(u, None)
            if u.alive and "eng" in u.men:
                x = u.pos[0]
                self.barr[a[1] : a[1] + 1] = [(y, x0, x - 7.5, kind), (y, x + 7.5, x1, kind)]
                self.brechas.append((x, y))
                self.say("   corta 15cm de arame")
        elif o in ("adv", "fm", "run"):
            self.moveto(u, a[0], o == "run")
            if self.exit_edge and self.exit_edge(self, u, u.pos):
                u.alive = False
                u.out = True
                self.vp[u.side] += self.exitvp
                self.say(f"   {u.name} sai da mesa")
                return
            self.react_ambush(u, None)
            if u.alive and o != "run" and (a[1] is not None) and a[1].alive:
                self.fire(u, a[1], o)
        elif o == "charge":
            t = a[0]
            self.resetaim(u)
            self.charge(u, t)
            for x in (u, t):
                self.resetaim(x)
            if u.alive:
                self.react_ambush(u, None)
        self.post(u)

    def post(self, u):
        pass

    def resetaim(self, u):
        """Alvo se moveu: o Ajuste de Mira recomeça."""
        for x in self.units:
            if x.aimt is u:
                x.aimt = None
                x.aimn = 0

    def moveto(self, u, n, run):
        """Move a unidade e testa os campos minados."""
        if self.dist(u.pos, n) < 200 and n != u.pos:
            self.resetaim(u)
        old = u.pos
        u.pos = n
        self.say(f"   vai de ({old[0]:.0f},{old[1]:.0f}) a ({n[0]:.0f},{n[1]:.0f})")
        if hasattr(self, "mines"):
            for m in self.mines:
                if m.has(n) or chord(m, old, n) > 1:
                    k = sum((self.r.randint(1, 6) == 1 for _ in u.men))
                    if k:
                        self.wound(u, k, "mina", False)
                        self.addstress(u, 1, "mina")

    def react_ambush(self, u, t):
        """Dispara as Emboscadas que valem a pena."""
        for e in self.en(u.side):
            if e.amb and u.alive and (self.fval(e, e.pos, u, "amb") > 0.7):
                e.amb = False
                self.burn(e)
                self.say(f"  ! {e.name} dispara a Emboscada")
                self.fire(e, u, "amb")

    def control(self, o, r=7.5):
        """Quem controla o objetivo: 0, 1 ou None."""
        h = [0, 0]
        for u in self.units:
            if (
                u.alive
                and (not u.down)
                and (u.stress < 3)
                and (math.hypot(u.pos[0] - o[0], u.pos[1] - o[1]) <= r + 8)
            ):
                h[u.side] += 1
        if self.maioria:
            return None if h[0] == h[1] else 0 if h[0] > h[1] else 1
        if h[0] and (not h[1]):
            return 0
        if h[1] and (not h[0]):
            return 1
        return None

    def play(self):
        """Joga a partida inteira."""
        for self.turn in range(1, self.maxturn + 1):
            self.say(f"== Turno {self.turn} ==")
            for side in (0, 1):
                al = self.al(side)
                hq = next((x for x in al if "off" in x.men), None)
                self.pc[side] = 0 if not hq else 3 if hq.cap else 2
                self.spc[side] = (
                    1 if getattr(self, "platsgt", [0, 0])[side] and any((x.type == "hq" for x in al)) else 0
                )
            if self.scen_turn:
                self.scen_turn(self)
            if self.R["airborne"] != "partida":
                self.usou_irmaos = []
            bag = []
            for u in self.units:
                if not u.alive:
                    continue
                u.acted = False
                u.medused = False
                u.ign = 1 if u.q == "V" else 0
                if u.amb and (
                    u.stress >= 3
                    or self.turn >= self.maxturn - 1
                    or (not any((self.los(u.pos, e.pos) for e in self.en(u.side))))
                ):
                    u.amb = False
                bag.append(u.side)
            self.r.shuffle(bag)
            if self.stats["first"] is None and bag:
                self.stats["first"] = bag[0]
            self.bag = bag
            while self.bag:
                b = self.bag.pop(0)
                self.activate(b)
                if self.over is not None:
                    break
            if self.end_turn:
                self.end_turn(self)
            if self.over is not None:
                break
            if not self.al(0) or not self.al(1):
                break
        self.finish(self)
        if self.R["destruido_perde"]:
            for side in (0, 1):
                # quem saiu da mesa pela regra do cenário não conta como destruído
                if all(not u.alive and not u.out for u in self.units if u.side == side) and self.al(1 - side):
                    self.over = 1 - side
        self.stats["turns"] = self.turn
        return self

    scen_turn = None
    end_turn = None
    exitvp = 0

    def win_vp(self):
        """Vencedor pelos PV, com desempate por unidades perdidas."""
        if self.vp[0] != self.vp[1] or not self.R["desempate_por_unidades"]:
            return 0 if self.vp[0] > self.vp[1] else 1 if self.vp[1] > self.vp[0] else None
        return 0 if self.killed[0] < self.killed[1] else 1 if self.killed[1] < self.killed[0] else None


def force(side, nat, q, squads, sup=(), cap=False, platsgt=False):
    """Monta uma força: esquadrões, QG e apoio."""
    f = [Unit(side, "squad", SQ[k], q, nat, f"{'AB'[side]}{i + 1}-{k}") for i, k in enumerate(squads)]
    h = Unit(side, "hq", ["off", "aux", "aux"], q, nat, f"{'AB'[side]}-QG")
    h.cap = cap
    f.append(h)
    for i, k in enumerate(sup):
        if k == "psgt":
            continue
        if k in SQ:
            f.append(
                Unit(side, "squad", SQ[k], q, nat, f"{'AB'[side]}{sum(u.type == 'squad' for u in f) + 1}-{k}")
            )
        else:
            f.append(mk_support(k, side, q, nat, f" {'AB'[side]}{i + 1}"))
    return f
