"""
solvers_comparativo.py
Comparação Gurobi (comercial) x SCIP (livre) para a alocação em gôndolas.

Formulação (idêntica nos dois solvers):
    min   sum_j y_j
    s.a.  sum_j x_ij = 1                         para todo i      (cobertura)
          sum_i w_i x_ijp <= C_p y_j             para toda prateleira
          sum_p x_ijp <= t_j  (i Alimento)       para todo i, j   (sanitária)
          sum_p x_ijp <= 1-t_j (i Limpeza)       para todo i, j   (sanitária)
          y_j >= y_{j+1}                         para todo j      (quebra de simetria)
          x, y, t binárias

Higiene Pessoal pode compartilhar gôndola com qualquer uma das outras
categorias; Alimento e Limpeza permanecem incompatíveis.
"""

import math
import os
import random
import time
from collections import defaultdict

import pandas as pd
import gurobipy as gp
from gurobipy import GRB
from pyscipopt import Model as SCIPModel, quicksum

from data import df_filtrado
from heuristica import (
    CAPACIDADE_GONDOLA,
    CAPACIDADE_PRATELEIRA,
    NUM_PRATELEIRAS,
    empacotar_ffd,
)

# ----------------------------------------------------------------
# 0. CONFIGURAÇÃO
# ----------------------------------------------------------------
TEMPO_LIMITE = 60             # segundos, igual para os dois solvers
SEMENTE = 42                  # reprodutibilidade dos subconjuntos
CAT_ALIMENTO = "Alimento"
CAT_LIMPEZA = "Limpeza"
CAT_HIGIENE = "Higiene Pessoal"

# (número de itens, NUM_FRENTES). Mais frentes = itens mais largos = problema mais difícil.
INSTANCIAS = [(20, 3), (40, 3), (65, 3)]
DETALHAR = (65, 3)             # instância cuja alocação é impressa por extenso

PASTA_INSTANCIAS = "instancias"
ARQUIVO_CSV = "resultados_solvers.csv"


# ----------------------------------------------------------------
# 1. DADOS E INSTÂNCIAS
# ----------------------------------------------------------------
def carregar_itens(df):
    itens = []
    for _, row in df.reset_index(drop=True).iterrows():
        itens.append({
            "id": int(row["Aisle ID"]),
            "nome": row["Product family"],
            "categoria": row["Categoria"],
            "largura_un": float(row["Largura_cm"]),
        })
    return itens


def montar_instancia(base, n, frentes, semente=SEMENTE):
    """Subconjunto estratificado que preserva a proporção entre categorias."""
    if n >= len(base):
        sel = list(base)
    else:
        por_categoria = defaultdict(list)
        for item in base:
            por_categoria[item["categoria"]].append(item)

        exatos = {
            categoria: n * len(itens) / len(base)
            for categoria, itens in por_categoria.items()
        }
        quantidades = {
            categoria: math.floor(valor)
            for categoria, valor in exatos.items()
        }
        restantes = n - sum(quantidades.values())
        ordem = sorted(
            exatos,
            key=lambda categoria: exatos[categoria] - quantidades[categoria],
            reverse=True,
        )
        for categoria in ordem[:restantes]:
            quantidades[categoria] += 1

        rng = random.Random(semente)
        sel = [
            item
            for categoria, itens in por_categoria.items()
            for item in rng.sample(itens, quantidades[categoria])
        ]
        rng.shuffle(sel)

    itens = [{**it, "largura": it["largura_un"] * frentes} for it in sel]

    for it in itens:
        if it["categoria"] not in (CAT_ALIMENTO, CAT_LIMPEZA, CAT_HIGIENE):
            raise ValueError(f"Categoria inesperada: {it}")
        if it["largura"] > CAPACIDADE_PRATELEIRA:
            raise ValueError(f"Item maior que uma prateleira: {it}")
    return itens


def salvar_instancia(itens, nome):
    os.makedirs(PASTA_INSTANCIAS, exist_ok=True)
    pd.DataFrame(itens).to_csv(
        os.path.join(PASTA_INSTANCIAS, f"{nome}.csv"), index=False, encoding="utf-8-sig"
    )


# ----------------------------------------------------------------
# 2. LIMITES (LB por volume e UB via First-Fit Decreasing)
# ----------------------------------------------------------------
def limites(itens):
    total = sum(item["largura"] for item in itens)
    alimentos = sum(
        item["largura"] for item in itens if item["categoria"] == CAT_ALIMENTO
    )
    limpeza = sum(
        item["largura"] for item in itens if item["categoria"] == CAT_LIMPEZA
    )
    lb_volume = math.ceil(total / CAPACIDADE_GONDOLA - 1e-9)
    lb_categorias = (
        math.ceil(alimentos / CAPACIDADE_GONDOLA - 1e-9)
        + math.ceil(limpeza / CAPACIDADE_GONDOLA - 1e-9)
    )
    ub = len(empacotar_ffd(itens))
    return max(lb_volume, lb_categorias), ub


def tamanho_modelo(itens, M):
    n = len(itens)
    n_categorias_restritas = sum(
        item["categoria"] in (CAT_ALIMENTO, CAT_LIMPEZA) for item in itens
    )
    n_vars = n * M * NUM_PRATELEIRAS + 2 * M
    n_cons = n + M * NUM_PRATELEIRAS + M * n_categorias_restritas + M - 1
    return n_vars, n_cons


# ----------------------------------------------------------------
# 3. SOLVERS
# ----------------------------------------------------------------
def resultado(status, obj=None, bound=None, nos=None, tempo=None, alocacao=None):
    return {"status": status, "obj": obj, "bound": bound,
            "nos": nos, "tempo": tempo, "alocacao": alocacao}


def resolver_ffd(itens):
    inicio = time.perf_counter()
    gondolas = empacotar_ffd(itens)
    tempo = time.perf_counter() - inicio

    alocacao = {i: [] for i in range(len(itens))}
    for j, gondola in enumerate(gondolas):
        for p, prateleira in enumerate(gondola):
            for i in prateleira:
                alocacao[i] = [(j, p)]

    return resultado(
        "Factível",
        obj=len(gondolas),
        tempo=tempo,
        alocacao=alocacao,
    )


def indices_por_categoria(itens):
    I = range(len(itens))
    A = [i for i in I if itens[i]["categoria"] == CAT_ALIMENTO]
    L = [i for i in I if itens[i]["categoria"] == CAT_LIMPEZA]
    return A, L


def resolver_gurobi(itens, M, env):
    inicio = time.perf_counter()
    n = len(itens)
    I, J, P = range(n), range(M), range(NUM_PRATELEIRAS)
    A, L = indices_por_categoria(itens)

    m = gp.Model("BPP_Gondolas_Gurobi", env=env)
    m.setParam("TimeLimit", TEMPO_LIMITE)
    m.setParam("Threads", 1)
    m.setParam("MIPGap", 0.0)

    y = m.addVars(J, vtype=GRB.BINARY, name="y")
    t = m.addVars(J, vtype=GRB.BINARY, name="t")        # 1 = gôndola de alimentos
    x = m.addVars(I, J, P, vtype=GRB.BINARY, name="x")

    m.setObjective(gp.quicksum(y[j] for j in J), GRB.MINIMIZE)

    m.addConstrs(
        (gp.quicksum(x[i, j, p] for j in J for p in P) == 1 for i in I),
        name="cobertura",
    )
    m.addConstrs(
        (
            gp.quicksum(itens[i]["largura"] * x[i, j, p] for i in I)
            <= CAPACIDADE_PRATELEIRA * y[j]
            for j in J
            for p in P
        ),
        name="capacidade",
    )
    m.addConstrs(
        (gp.quicksum(x[i, j, p] for p in P) <= t[j] for i in A for j in J),
        name="sanitaria_alim",
    )
    m.addConstrs(
        (gp.quicksum(x[i, j, p] for p in P) <= 1 - t[j] for i in L for j in J),
        name="sanitaria_limp",
    )
    m.addConstrs((y[j] >= y[j + 1] for j in range(M - 1)), name="simetria")

    try:
        m.optimize()
    except gp.GurobiError as e:
        return resultado(f"Erro Gurobi: {e}", tempo=time.perf_counter() - inicio)

    tem_sol = m.SolCount > 0
    if m.Status == GRB.OPTIMAL:
        status = "Ótima"
    elif m.Status == GRB.TIME_LIMIT:
        status = "Factível (timeout)" if tem_sol else "Timeout sem solução"
    elif m.Status == GRB.INFEASIBLE:
        status = "Infactível"
    else:
        status = f"Outro (código {m.Status})"

    obj = bound = alocacao = None
    if tem_sol:
        obj = m.ObjVal
        alocacao = {
            i: [
                (j, p)
                for j in J
                for p in P
                if x[i, j, p].X > 0.5
            ]
            for i in I
        }
    if m.Status in (GRB.OPTIMAL, GRB.TIME_LIMIT):
        bound = m.ObjBound

    tempo = time.perf_counter() - inicio
    return resultado(status, obj, bound, int(m.NodeCount), tempo, alocacao)


def resolver_scip(itens, M):
    inicio = time.perf_counter()
    n = len(itens)
    I, J, P = range(n), range(M), range(NUM_PRATELEIRAS)
    A, L = indices_por_categoria(itens)

    m = SCIPModel("BPP_Gondolas_SCIP")
    m.hideOutput()
    m.setParam("limits/time", float(TEMPO_LIMITE))
    m.setParam("limits/gap", 0.0)
    m.setParam("parallel/minnthreads", 1)
    m.setParam("parallel/maxnthreads", 1)

    y = {j: m.addVar(vtype="B", name=f"y_{j}") for j in J}
    t = {j: m.addVar(vtype="B", name=f"t_{j}") for j in J}        # 1 = gôndola de alimentos
    x = {
        (i, j, p): m.addVar(vtype="B", name=f"x_{i}_{j}_{p}")
        for i in I
        for j in J
        for p in P
    }

    m.setObjective(quicksum(y[j] for j in J), "minimize")

    for i in I:
        m.addCons(quicksum(x[i, j, p] for j in J for p in P) == 1)
    for j in J:
        for p in P:
            m.addCons(
                quicksum(itens[i]["largura"] * x[i, j, p] for i in I)
                <= CAPACIDADE_PRATELEIRA * y[j]
            )
    for j in J:
        for i in A:
            m.addCons(quicksum(x[i, j, p] for p in P) <= t[j])
        for i in L:
            m.addCons(quicksum(x[i, j, p] for p in P) <= 1 - t[j])
    for j in range(M - 1):
        m.addCons(y[j] >= y[j + 1])

    m.optimize()

    st = m.getStatus()
    tem_sol = m.getNSols() > 0
    if st == "optimal":
        status = "Ótima"
    elif st == "timelimit":
        status = "Factível (timeout)" if tem_sol else "Timeout sem solução"
    elif st == "infeasible":
        status = "Infactível"
    else:
        status = f"Outro ({st})"

    obj = bound = alocacao = None
    if tem_sol:
        sol = m.getBestSol()
        obj = m.getSolObjVal(sol)
        alocacao = {
            i: [
                (j, p)
                for j in J
                for p in P
                if m.getSolVal(sol, x[i, j, p]) > 0.5
            ]
            for i in I
        }
    if st in ("optimal", "timelimit"):
        bound = m.getDualbound()

    tempo = time.perf_counter() - inicio
    return resultado(status, obj, bound, int(m.getNNodes()), tempo, alocacao)


# ----------------------------------------------------------------
# 4. VALIDAÇÃO E RELATÓRIO
# ----------------------------------------------------------------
def validar_solucao(itens, alocacao):
    """Confere a solução de forma independente do solver.
    Retorna (ok, número de gôndolas usadas)."""
    por_gondola = defaultdict(list)
    por_prateleira = defaultdict(list)
    for i in range(len(itens)):
        posicoes = alocacao.get(i, [])
        if len(posicoes) != 1:
            return False, None
        j, p = posicoes[0]
        if j < 0 or j >= len(alocacao) or p < 0 or p >= NUM_PRATELEIRAS:
            return False, len(por_gondola)
        por_gondola[j].append(i)
        por_prateleira[j, p].append(i)

    for idxs in por_prateleira.values():
        if sum(itens[i]["largura"] for i in idxs) > CAPACIDADE_PRATELEIRA + 1e-6:
            return False, len(por_gondola)
    for idxs in por_gondola.values():
        categorias = {itens[i]["categoria"] for i in idxs}
        if CAT_ALIMENTO in categorias and CAT_LIMPEZA in categorias:
            return False, len(por_gondola)
    return True, len(por_gondola)


def calcular_gap(obj, bound):
    """Gap (%) = (melhor inteira - bound) / melhor inteira, igual para os dois solvers."""
    if obj is None or bound is None:
        return None
    if abs(obj) < 1e-9:
        return 0.0
    return max(0.0, (obj - bound) / abs(obj) * 100)


def imprimir_alocacao(itens, alocacao):
    por_gondola = defaultdict(lambda: defaultdict(list))
    for i, posicoes in alocacao.items():
        j, p = posicoes[0]
        por_gondola[j][p].append(i)

    for numero, j in enumerate(sorted(por_gondola), start=1):
        indices = [
            i
            for itens_prateleira in por_gondola[j].values()
            for i in itens_prateleira
        ]
        categorias = sorted({itens[i]["categoria"] for i in indices})
        print(f"\n  Gôndola #{numero} [{', '.join(categorias)}]")
        for p in range(NUM_PRATELEIRAS):
            indices_prateleira = por_gondola[j].get(p, [])
            ocupacao = sum(itens[i]["largura"] for i in indices_prateleira)
            print(
                f"    Prateleira {p + 1}: "
                f"{ocupacao:.1f} / {CAPACIDADE_PRATELEIRA:.0f} cm"
            )
            for i in indices_prateleira:
                print(
                    f"      - {itens[i]['nome']} "
                    f"({itens[i]['categoria']}): {itens[i]['largura']:.1f} cm"
                )


def montar_linha(nome_inst, n, frentes, solver, res, itens, lb, ub):
    valida = None
    if res["alocacao"] is not None:
        ok, usadas = validar_solucao(itens, res["alocacao"])
        valida = ok and usadas == round(res["obj"])
    gap = calcular_gap(res["obj"], res["bound"])
    return {
        "Instância": nome_inst,
        "Itens": n,
        "Frentes": frentes,
        "Solver": solver,
        "Status": res["status"],
        "Gôndolas": None if res["obj"] is None else round(res["obj"]),
        "Bound": None if res["bound"] is None else round(res["bound"], 3),
        "Gap (%)": None if gap is None else round(gap, 4),
        "Tempo (s)": None if res["tempo"] is None else round(res["tempo"], 4),
        "Nós": res["nos"],
        "LB": lb,
        "UB (FFD)": ub,
        "Solução válida": valida,
    }


# ----------------------------------------------------------------
# 5. EXECUÇÃO
# ----------------------------------------------------------------
def main():
    base = carregar_itens(df_filtrado)
    try:
        env = gp.Env(empty=True)
        env.setParam("OutputFlag", 0)
        env.start()
        gurobi_disponivel = True
    except gp.GurobiError as exc:
        env = None
        gurobi_disponivel = False
        print(f"Gurobi indisponível: {exc}")

    linhas = []
    for n, frentes in INSTANCIAS:
        nome_inst = f"I{n}_F{frentes}"
        itens = montar_instancia(base, n, frentes)
        salvar_instancia(itens, nome_inst)

        lb, ub = limites(itens)
        M = ub                       # FFD garante que ub gôndolas bastam
        n_vars, n_cons = tamanho_modelo(itens, M)
        n_alim, n_limp = (len(v) for v in indices_por_categoria(itens))
        n_higiene = sum(item["categoria"] == CAT_HIGIENE for item in itens)

        print(f"\n=== {nome_inst}: {len(itens)} itens "
              f"({n_alim} alimentos, {n_limp} limpeza, {n_higiene} higiene) "
              f"| LB={lb} UB(FFD)={ub} "
              f"| {n_vars} vars, {n_cons} restrições ===", flush=True)

        res_ffd = resolver_ffd(itens)
        linhas.append(
            montar_linha(
                nome_inst, len(itens), frentes, "FFD", res_ffd, itens, lb, ub
            )
        )

        # Gurobi
        if not gurobi_disponivel:
            res_g = resultado("Gurobi indisponível")
        else:
            print("  Gurobi...", flush=True)
            res_g = resolver_gurobi(itens, M, env)
        linhas.append(montar_linha(nome_inst, len(itens), frentes, "Gurobi", res_g, itens, lb, ub))

        # SCIP
        print("  SCIP...", flush=True)
        res_s = resolver_scip(itens, M)
        linhas.append(montar_linha(nome_inst, len(itens), frentes, "SCIP", res_s, itens, lb, ub))

        if (n, frentes) == DETALHAR and res_g["alocacao"] is not None:
            print("\n  --- Alocação (Gurobi) ---")
            imprimir_alocacao(itens, res_g["alocacao"])

    df = pd.DataFrame(linhas)
    df.to_csv(ARQUIVO_CSV, index=False, encoding="utf-8-sig")

    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", None)
    print("\n" + "=" * 100)
    print("TABELA COMPARATIVA DE SOLVERS")
    print("=" * 100)
    print(df.to_string(index=False))
    print("=" * 100)
    print(f"Resultados salvos em {ARQUIVO_CSV}; instâncias em ./{PASTA_INSTANCIAS}/")
    if env is not None:
        env.dispose()


if __name__ == "__main__":
    main()