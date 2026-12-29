"""Roda partidas do Vanguarda 44 e mostra quem vence.

    python3 simulador/rodar.py                      os 6 cenários do livro
    python3 simulador/rodar.py defesa romper        só os que você escolher
    python3 simulador/rodar.py minilivros           os 8 cenários dos mini-livros
    python3 simulador/rodar.py esquadroes exercitos comparações de listas e de exércitos
    python3 simulador/rodar.py tudo                 tudo o que está acima
    python3 simulador/rodar.py captura --narrar     narra uma partida, turno a turno

Veja também --ajuda e o README.md.
"""

import argparse
import ast
import json
import os
import sys
import time
from collections import Counter
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cenarios
from motor import REGRAS, SQ, Game, force

PASTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resultados")

# Estrutura de Força do livro: esquadrões, Escolhas de Apoio usadas e Capitão
ESTRUTURAS = {
    "secao": (2, ("hmg",), False),
    "pelotao": (3, ("hmg", "sniper"), False),
    "reforcado": (5, ("hmg", "hmg", "sniper", "lmort"), True),
}
# Reforços que o Atacante recebe em cada cenário do livro
REFORCOS = {
    "defesa": dict(secao=3, pelotao=4, reforcado=5),
    "romper": dict(secao=1, pelotao=2, reforcado=4),
    "retirada": dict(secao=1, pelotao=1, reforcado=1),
}
# Exército: código da doutrina no motor e esquadrão típico
EXERCITOS = {
    "EUA": ("us_reg", "bar"),
    "Airborne": ("us_ab", "bar"),
    "Alemanha": ("de_heer", "base"),
    "Fallschirmjäger": ("de_fj", "base"),
    "Britânicos": ("uk_l", "base"),
    "Soviéticos": ("su_x", "base"),
    "sem doutrina": ("xx", "base"),
}
# Como o Atacante joga. O resultado de um cenário de ataque é o do melhor plano.
PLANOS = {"cauteloso": False, "assalto": True, "corrida": "corrida"}


def lista(exercito, qualidade="R", estrutura="pelotao", reforcos=0, esquadroes=None, apoio=None):
    """Monta a lista de um lado. Cada Reforço vira um esquadrão típico a mais."""
    codigo, tipico = EXERCITOS[exercito]
    n, padrao, capitao = ESTRUTURAS[estrutura]
    return dict(
        side=0,
        nat=codigo,
        q=qualidade,
        squads=esquadroes or [tipico] * n,
        sup=(padrao if apoio is None else apoio) + (tipico,) * reforcos,
        cap=capitao,
    )


def partidas_do(nome, op):
    """Devolve [(título, cenário, lista A, lista B, é ataque?)] para um nome da linha de comando."""
    e = op.estrutura
    ref = lambda padrao: padrao if op.reforcos is None else op.reforcos
    caixa = dict(apoio=())  # Caminho Seguro: o Defensor não tem Escolhas de Apoio
    eua, ale = "EUA", "Alemanha"
    if nome in ("encontro", "captura"):
        return [(f"{nome}: EUA x Alemanha", nome, lista(eua, estrutura=e), lista(ale, estrutura=e), False)]
    if nome in ("defesa", "romper", "retirada"):
        extra = ref(REFORCOS[nome][e])
        q = "V" if nome == "retirada" else "R"
        return [
            (f"{nome}: {a} ataca", nome, lista(a, "R", e, extra), lista(d, q, e), True)
            for a, d in ((eua, ale), (ale, eua))
        ]
    if nome == "caminho":
        return [
            (
                f"caminho: {a} ataca",
                nome,
                lista(a, esquadroes=["eng", "eng", EXERCITOS[a][1], EXERCITOS[a][1]], apoio=("hmg", "lmort")),
                lista(d, esquadroes=["base", "base"], **caixa),
                True,
            )
            for a, d in ((eua, ale), (ale, eua))
        ]
    if nome == "prontas":
        # o livro manda jogar a primeira partida sem Doutrinas
        saida = []
        for nome, x, y in (("sem Doutrinas", "sem doutrina", "sem doutrina"), ("com Doutrinas", eua, ale)):
            a = lista(x, estrutura="secao", esquadroes=["bar_smg", "linha_med"], apoio=("hmg",))
            b = lista(y, estrutura="secao", esquadroes=["padrao", "base"], apoio=("sniper",))
            saida += [(f"prontas {nome}, {c}", c, a, b, False) for c in ("encontro", "captura")]
        return saida
    if nome == "esquadroes":
        b = lista("sem doutrina")
        return [
            (f"3 x {k} contra 3 x base", "captura", lista("sem doutrina", esquadroes=[k] * 3), b, False)
            for k in ("parede", "linha", "padrao", "bar", "choque", "eng", "base_med")
        ]
    if nome == "exercitos":
        pares = [
            (eua, ale),
            ("Airborne", ale),
            (eua, "Fallschirmjäger"),
            (eua, "sem doutrina"),
            (ale, "sem doutrina"),
        ]
        return [
            (f"{a} x {d}, {c}", c, lista(a), lista(d), False)
            for a, d in pares
            for c in ("encontro", "captura")
        ]
    # mini-livros, como estão escritos hoje
    M = {
        "omaha": (lista(eua, reforcos=ref(2)), lista(ale)),
        "carentan": (lista("Airborne", "V", reforcos=ref(0)), lista("Fallschirmjäger", "V")),
        "caen": (lista("Britânicos", reforcos=ref(2)), lista(ale, "V")),
        "aachen": (lista(eua, reforcos=ref(0)), lista(ale)),
        "hurtgen": (lista(eua), lista(ale)),
        "bastogne": (lista(ale, reforcos=ref(2)), lista("Airborne", "V")),
        "stalin": (lista(ale, "V", reforcos=ref(0)), lista("Soviéticos", reforcos=2)),
        "pavlov": (
            lista(ale, reforcos=ref(1)),
            lista("Soviéticos", "V", "secao", apoio=("hmg", "lmort")),
        ),
    }
    a, b = M[nome]
    return [(nome, nome, a, b, nome != "hurtgen")]


LIVRO = ["encontro", "captura", "defesa", "romper", "retirada", "caminho"]
MINILIVROS = ["omaha", "carentan", "caen", "aachen", "hurtgen", "bastogne", "stalin", "pavlov"]
GRUPOS = {
    "livro": LIVRO,
    "minilivros": MINILIVROS,
    "tudo": LIVRO + ["prontas", "exercitos", "esquadroes"] + MINILIVROS,
}
NOMES = LIVRO + MINILIVROS + ["prontas", "exercitos", "esquadroes"]


def joga(tarefa):
    """Joga uma partida. Com troca, as listas mudam de lado da mesa para não favorecer ninguém."""
    semente, cenario, a, b, regras, plano, troca, narrar, turnos = tarefa
    um = force(**dict(a, side=1 if troca else 0))
    dois = force(**dict(b, side=0 if troca else 1))
    registro = [] if narrar else None
    g = Game(
        semente,
        getattr(cenarios, cenario),
        (dois, um) if troca else (um, dois),
        rules=regras,
        policy=(1.6, 1.6),
        log=registro,
    )
    if turnos:
        g.maxturn = turnos
    g.assault = [False, plano] if troca else [plano, False]
    g.play()
    v = g.over
    if v is not None and troca:
        v = 1 - v
    if narrar:
        return registro, v, g
    return v


def mede(pool, titulo, cenario, a, b, ataque, op):
    """Joga o lote e devolve as vitórias em %, por plano do Atacante."""
    saida = []
    for plano in PLANOS if ataque else ["cauteloso"]:
        tarefas = [
            (op.semente + i, cenario, a, b, op.regras, PLANOS[plano], not ataque and i % 2 == 1, False, op.turnos)
            for i in range(op.partidas)
        ]
        c = Counter(pool.map(joga, tarefas, chunksize=10))
        pct = lambda x: round(100 * c[x] / op.partidas, 1)
        saida.append(dict(plano=plano, A=pct(0), B=pct(1), empate=pct(None)))
    melhor = max(saida, key=lambda r: r["A"])
    return dict(
        titulo=titulo,
        cenario=cenario,
        partidas_por_plano=op.partidas,
        A=melhor["A"],
        B=melhor["B"],
        empate=melhor["empate"],
        plano=melhor["plano"] if ataque else None,
        planos=saida if ataque else None,
    )


def narra(op, nomes):
    """Mostra uma partida inteira, dado a dado."""
    titulo, cenario, a, b, ataque = partidas_do(nomes[0], op)[0]
    plano = PLANOS["assalto"] if ataque else False
    registro, v, g = joga((op.semente, cenario, a, b, op.regras, plano, False, True, op.turnos))
    print(f"{titulo} (semente {op.semente}). A é o primeiro lado, B é o outro.\n")
    print("\n".join(registro))
    print("\nResultado:", {0: "vence A", 1: "vence B", None: "empate"}[v], f"(PV {g.vp[0]} a {g.vp[1]})")


def regra(texto):
    nome, _, valor = texto.partition("=")
    if nome not in REGRAS or not valor:
        raise argparse.ArgumentTypeError(f"use nome=valor, com um destes nomes: {', '.join(REGRAS)}")
    try:
        valor = ast.literal_eval(valor)
    except (ValueError, SyntaxError):
        raise argparse.ArgumentTypeError(f"valor inválido em {texto}: use um número, True, False ou (6,5,4)")
    if type(valor) is not type(REGRAS[nome]):
        raise argparse.ArgumentTypeError(f"{nome} precisa ser do mesmo tipo que {REGRAS[nome]!r}")
    return nome, valor


def main():
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, add_help=False
    )
    p.add_argument(
        "nomes", nargs="*", default=["livro"], metavar="nome", help=", ".join(list(GRUPOS) + NOMES)
    )
    p.add_argument("--partidas", type=int, default=200, help="partidas por plano (padrão: 200)")
    p.add_argument(
        "--estrutura", choices=ESTRUTURAS, default="pelotao", help="tamanho da força (padrão: pelotao)"
    )
    p.add_argument("--reforcos", type=int, help="troca o número de Reforços do Atacante")
    p.add_argument("--turnos", type=int, help="troca a duração do cenário")
    p.add_argument(
        "--regra", type=regra, action="append", default=[], metavar="nome=valor", help="troca uma regra"
    )
    p.add_argument("--narrar", action="store_true", help="narra uma partida do primeiro cenário pedido")
    p.add_argument("--semente", type=int, default=0, help="muda os dados sorteados")
    p.add_argument("--processos", type=int, default=os.cpu_count(), help="partidas em paralelo")
    p.add_argument("--ajuda", "-h", "--help", action="help", help="mostra esta ajuda")
    op = p.parse_args()
    op.regras = dict(op.regra)
    if op.partidas < 1:
        p.error("--partidas precisa ser 1 ou mais")
    nomes = []
    for n in op.nomes:
        if n not in GRUPOS and n not in NOMES:
            p.error(f"não conheço '{n}'. Use: {', '.join(list(GRUPOS) + NOMES)}")
        nomes += [x for x in GRUPOS.get(n, [n]) if x not in nomes]
    if op.narrar:
        return narra(op, nomes)
    inicio = time.time()
    print(f"{'':44s}{'A':>7s}{'B':>7s}{'empate':>8s}   melhor plano do Atacante")
    saida = []
    with Pool(op.processos) as pool:
        for nome in nomes:
            for titulo, cenario, a, b, ataque in partidas_do(nome, op):
                r = mede(pool, titulo, cenario, a, b, ataque, op)
                saida.append(r)
                print(
                    f"{titulo:44s}{r['A']:6.1f}%{r['B']:6.1f}%{r['empate']:7.1f}%   {r['plano'] or ''}",
                    flush=True,
                )
    os.makedirs(PASTA, exist_ok=True)
    arquivo = os.path.join(
        PASTA, time.strftime("%Y-%m-%d_%Hh%Mm%S") + "_" + "-".join(op.nomes)[:60] + ".json"
    )
    dados = dict(
        comando=" ".join(sys.argv[1:]),
        estrutura=op.estrutura,
        semente=op.semente,
        regras={**REGRAS, **op.regras},
        resultados=saida,
    )
    with open(arquivo, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    print(f"\n{time.time() - inicio:.0f}s. Salvo em {os.path.relpath(arquivo)}")


if __name__ == "__main__":
    main()
