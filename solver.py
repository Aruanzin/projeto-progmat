import time

import pulp

from data import df_filtrado
from heuristica import (
    CAPACIDADE_PRATELEIRA,
    NUM_PRATELEIRAS,
    empacotar_ffd,
)

NUM_FRENTES = 3
TEMPO_LIMITE = 60

itens = []
for _, row in df_filtrado.reset_index(drop=True).iterrows():
    itens.append(
        {
            "id": int(row["Aisle ID"]),
            "nome": str(row["Product family"]),
            "categoria": str(row["Categoria"]),
            "largura": float(row["Largura_cm"]) * NUM_FRENTES,
        }
    )

for item in itens:
    if item["largura"] > CAPACIDADE_PRATELEIRA:
        raise ValueError(
            f"Item {item['nome']!r} excede a prateleira "
            f"de {CAPACIDADE_PRATELEIRA:.0f} cm."
        )

# FFD constrói uma alocação válida e fornece um limite superior para o modelo.
max_gondolas = len(empacotar_ffd(itens))
G = range(max_gondolas)
P = range(NUM_PRATELEIRAS)
I = range(len(itens))

prob = pulp.LpProblem("BinPacking_Gondolas", pulp.LpMinimize)

y = {j: pulp.LpVariable(f"y_{j}", cat="Binary") for j in G}
x = {
    (i, j, p): pulp.LpVariable(f"x_{i}_{j}_{p}", cat="Binary")
    for i in I
    for j in G
    for p in P
}
t = {j: pulp.LpVariable(f"t_{j}", cat="Binary") for j in G}

prob += pulp.lpSum(y[j] for j in G)

# Cada família ocupa exatamente uma prateleira de uma única gôndola.
for i in I:
    prob += pulp.lpSum(x[i, j, p] for j in G for p in P) == 1

# A capacidade é aplicada individualmente a cada prateleira.
for j in G:
    for p in P:
        prob += (
            pulp.lpSum(itens[i]["largura"] * x[i, j, p] for i in I)
            <= CAPACIDADE_PRATELEIRA * y[j]
        )

alimentos = [i for i in I if itens[i]["categoria"] == "Alimento"]
limpeza = [i for i in I if itens[i]["categoria"] == "Limpeza"]

# Higiene Pessoal pode compartilhar gôndola com qualquer uma das categorias.
for j in G:
    for i in alimentos:
        prob += pulp.lpSum(x[i, j, p] for p in P) <= t[j]
    for i in limpeza:
        prob += pulp.lpSum(x[i, j, p] for p in P) <= 1 - t[j]

for j in range(max_gondolas - 1):
    prob += y[j] >= y[j + 1]

inicio = time.perf_counter()
prob.solve(pulp.PULP_CBC_CMD(msg=False, timeLimit=TEMPO_LIMITE, threads=1))
tempo_execucao = time.perf_counter() - inicio

status = pulp.LpStatus[prob.status]
solution_status = pulp.LpSolution[prob.sol_status]
print("=" * 54)
print("RESULTADOS DA OTIMIZAÇÃO")
print("=" * 54)
if prob.sol_status == pulp.LpSolutionOptimal:
    status_resultado = "Ótima"
elif prob.sol_status == pulp.LpSolutionIntegerFeasible:
    status_resultado = "Factível (ótimo não provado)"
else:
    raise RuntimeError(
        f"O CBC não encontrou solução utilizável: "
        f"{status} / {solution_status}."
    )
print(f"Status da solução     : {status_resultado}")
print(f"Status do solver      : {status} / {solution_status}")

print(f"Famílias alocadas     : {len(itens)}")
print(f"Estrutura da gôndola  : {NUM_PRATELEIRAS} x {CAPACIDADE_PRATELEIRA:.0f} cm")
print(f"Gôndolas utilizadas   : {round(pulp.value(prob.objective))}")
print(f"Tempo de processamento: {tempo_execucao:.4f} s")
if prob.sol_status != pulp.LpSolutionOptimal:
    print("O número de gôndolas é uma solução factível, não um ótimo certificado.")
print("=" * 54)

for numero, j in enumerate(G, start=1):
    if pulp.value(y[j]) <= 0.5:
        continue

    categorias = {
        itens[i]["categoria"]
        for i in I
        for p in P
        if pulp.value(x[i, j, p]) > 0.5
    }
    print(f"\nGôndola {numero} [{', '.join(sorted(categorias))}]")
    for p in P:
        itens_prateleira = [
            itens[i] for i in I if pulp.value(x[i, j, p]) > 0.5
        ]
        ocupacao = sum(item["largura"] for item in itens_prateleira)
        print(
            f"  Prateleira {p + 1}: "
            f"{ocupacao:.1f}/{CAPACIDADE_PRATELEIRA:.0f} cm"
        )
        for item in itens_prateleira:
            print(
                f"    - {item['nome']} ({item['categoria']}): "
                f"{item['largura']:.1f} cm"
            )
