"""Compara Gurobi e SCIP em instâncias sintéticas auditáveis."""

from __future__ import annotations

import argparse
import math
import random
from datetime import datetime
from pathlib import Path

import gurobipy as gp
import pandas as pd

import solvers_comparativo as comparativo
from data import df_filtrado
from heuristica import CAPACIDADE_PRATELEIRA


BASE_DIR = Path(__file__).resolve().parent
TAMANHOS_PADRAO = (65, 75, 100)
FRENTES_PADRAO = (3,)
SEMENTES_PADRAO = (42,)


def alocar_quantidades(n: int, proporcoes: dict[str, int]) -> dict[str, int]:
    totais = sum(proporcoes.values())
    exatos = {categoria: n * quantidade / totais for categoria, quantidade in proporcoes.items()}
    quantidades = {categoria: math.floor(valor) for categoria, valor in exatos.items()}
    restantes = n - sum(quantidades.values())
    categorias = sorted(
        proporcoes,
        key=lambda categoria: exatos[categoria] - quantidades[categoria],
        reverse=True,
    )
    for categoria in categorias[:restantes]:
        quantidades[categoria] += 1
    return quantidades


def gerar_base_sintetica(n: int, semente: int) -> list[dict]:
    """Reamostra larguras reais dentro de cada categoria, com reposição."""
    origem = comparativo.carregar_itens(df_filtrado)
    por_categoria = {
        categoria: [item for item in origem if item["categoria"] == categoria]
        for categoria in (
            comparativo.CAT_ALIMENTO,
            comparativo.CAT_LIMPEZA,
            comparativo.CAT_HIGIENE,
        )
    }
    quantidades = alocar_quantidades(
        n, {categoria: len(itens) for categoria, itens in por_categoria.items()}
    )
    rng = random.Random(semente)
    itens = []

    for categoria, quantidade in quantidades.items():
        amostra = rng.choices(por_categoria[categoria], k=quantidade)
        for item_origem in amostra:
            itens.append(
                {
                    "id": len(itens) + 1,
                    "nome": f"Sintético {len(itens) + 1:04d}",
                    "categoria": categoria,
                    "largura_un": item_origem["largura_un"],
                    "id_origem": item_origem["id"],
                    "nome_origem": item_origem["nome"],
                }
            )

    rng.shuffle(itens)
    for indice, item in enumerate(itens, start=1):
        item["id"] = indice
        item["nome"] = f"Sintético {indice:04d}"
        item["semente"] = semente
    return itens


def validar_argumentos(args: argparse.Namespace) -> None:
    if any(n <= 0 for n in args.tamanhos):
        raise ValueError("Os tamanhos devem ser positivos.")
    if any(frentes <= 0 for frentes in args.frentes):
        raise ValueError("O número de frentes deve ser positivo.")
    if any(semente < 0 for semente in args.sementes):
        raise ValueError("As sementes devem ser não negativas.")
    if args.repeticoes <= 0 or args.limite_tempo <= 0:
        raise ValueError("Repetições e limite de tempo devem ser positivos.")


def preparar_itens(base: list[dict], frentes: int) -> list[dict]:
    itens = [{**item, "largura": item["largura_un"] * frentes} for item in base]
    for item in itens:
        if item["largura"] > CAPACIDADE_PRATELEIRA:
            raise ValueError(
                f"Item sintético {item['id']} excede uma prateleira "
                f"com {frentes} frentes."
            )
    return itens


def linha_resultado(
    n: int,
    frentes: int,
    semente: int,
    repeticao: int,
    solver: str,
    res: dict,
    itens: list[dict],
    lb: int,
    ub: int,
    n_vars: int,
    n_cons: int,
    arquivo_base: str,
) -> dict:
    solucao_valida = None
    if res["alocacao"] is not None:
        valida, usadas = comparativo.validar_solucao(itens, res["alocacao"])
        solucao_valida = valida and usadas == round(res["obj"])

    return {
        "Itens": n,
        "Frentes": frentes,
        "Semente": semente,
        "Repetição": repeticao,
        "Threads": 1,
        "Limite de tempo (s)": comparativo.TEMPO_LIMITE,
        "Solver": solver,
        "Status": res["status"],
        "Gôndolas": None if res["obj"] is None else round(res["obj"]),
        "Bound": None if res["bound"] is None else round(res["bound"], 3),
        "Gap (%)": comparativo.calcular_gap(res["obj"], res["bound"]),
        "Tempo (s)": res["tempo"],
        "Nós": res["nos"],
        "LB": lb,
        "UB (FFD)": ub,
        "Solução válida": solucao_valida,
        "Variáveis estimadas": n_vars,
        "Restrições estimadas": n_cons,
        "Arquivo base": arquivo_base,
    }


def resumir(resultados: pd.DataFrame) -> pd.DataFrame:
    chaves = ["Itens", "Frentes", "Semente", "Solver"]
    resumo = (
        resultados.groupby(chaves, dropna=False)
        .agg(
            Repetições=("Tempo (s)", "count"),
            status=("Status", lambda valores: " | ".join(sorted(set(valores)))),
            gondolas=("Gôndolas", "min"),
            gap_mediano=("Gap (%)", "median"),
            tempo_mediano=("Tempo (s)", "median"),
            tempo_minimo=("Tempo (s)", "min"),
            tempo_maximo=("Tempo (s)", "max"),
            solucoes_validas=("Solução válida", "sum"),
            variaveis_estimadas=("Variáveis estimadas", "first"),
            restricoes_estimadas=("Restrições estimadas", "first"),
            threads=("Threads", "first"),
            limite_tempo=("Limite de tempo (s)", "first"),
        )
        .reset_index()
        .rename(
            columns={
                "status": "Status",
                "gondolas": "Gôndolas",
                "gap_mediano": "Gap mediano (%)",
                "tempo_mediano": "Tempo mediano (s)",
                "tempo_minimo": "Tempo mín. (s)",
                "tempo_maximo": "Tempo máx. (s)",
                "solucoes_validas": "Soluções válidas",
                "variaveis_estimadas": "Variáveis estimadas",
                "restricoes_estimadas": "Restrições estimadas",
                "threads": "Threads",
                "limite_tempo": "Limite de tempo (s)",
            }
        )
    )
    return resumo


def executar(args: argparse.Namespace) -> None:
    validar_argumentos(args)
    comparativo.TEMPO_LIMITE = args.limite_tempo

    pasta_saida = BASE_DIR / args.pasta_saida
    identificador = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    pasta_execucao = pasta_saida / f"execucao_{identificador}"
    pasta_dados = pasta_execucao / "dados_sinteticos"
    pasta_dados.mkdir(parents=True, exist_ok=False)
    arquivo_resultados = pasta_execucao / "resultados_brutos.csv"

    env = gp.Env(empty=True)
    env.setParam("OutputFlag", 0)
    env.start()

    linhas = []
    cache_bases = {}
    try:
        for n in args.tamanhos:
            for semente in args.sementes:
                base = gerar_base_sintetica(n, semente)
                nome_base = f"base_n{n}_seed{semente}.csv"
                pd.DataFrame(base).to_csv(
                    pasta_dados / nome_base, index=False, encoding="utf-8-sig"
                )
                cache_bases[(n, semente)] = (base, nome_base)

        for n in args.tamanhos:
            for frentes in args.frentes:
                for semente in args.sementes:
                    base, nome_base = cache_bases[(n, semente)]
                    itens = preparar_itens(base, frentes)
                    lb, ub = comparativo.limites(itens)
                    m = ub
                    n_vars, n_cons = comparativo.tamanho_modelo(itens, m)
                    print(
                        f"\nI{n}_F{frentes}_S{semente}: {n} itens, "
                        f"{n_vars} variáveis, {n_cons} restrições, "
                        f"LB={lb}, UB(FFD)={ub}",
                        flush=True,
                    )

                    resultado_ffd = comparativo.resolver_ffd(itens)
                    linhas.append(
                        linha_resultado(
                            n,
                            frentes,
                            semente,
                            0,
                            "FFD",
                            resultado_ffd,
                            itens,
                            lb,
                            ub,
                            n_vars,
                            n_cons,
                            nome_base,
                        )
                    )

                    for repeticao in range(1, args.repeticoes + 1):
                        ordem = (
                            ("Gurobi", "SCIP")
                            if repeticao % 2
                            else ("SCIP", "Gurobi")
                        )
                        for solver in ordem:
                            print(f"  Repetição {repeticao}: {solver}...", flush=True)
                            if solver == "Gurobi":
                                res = comparativo.resolver_gurobi(itens, m, env)
                            else:
                                res = comparativo.resolver_scip(itens, m)
                            linha = linha_resultado(
                                n,
                                frentes,
                                semente,
                                repeticao,
                                solver,
                                res,
                                itens,
                                lb,
                                ub,
                                n_vars,
                                n_cons,
                                nome_base,
                            )
                            linhas.append(linha)
                            pd.DataFrame(linhas).to_csv(
                                arquivo_resultados,
                                index=False,
                                encoding="utf-8-sig",
                            )
                            print(
                                f"    {res['status']} | tempo={res['tempo']} s "
                                f"| objetivo={res['obj']} | bound={res['bound']}",
                                flush=True,
                            )

        resultados = pd.DataFrame(linhas)
        resumir(resultados).to_csv(
            pasta_execucao / "resumo.csv", index=False, encoding="utf-8-sig"
        )
    finally:
        env.dispose()

    print(f"\nResultados desta execução: {pasta_execucao}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tamanhos", nargs="+", type=int, default=TAMANHOS_PADRAO)
    parser.add_argument("--frentes", nargs="+", type=int, default=FRENTES_PADRAO)
    parser.add_argument("--sementes", nargs="+", type=int, default=SEMENTES_PADRAO)
    parser.add_argument("--repeticoes", type=int, default=3)
    parser.add_argument("--limite-tempo", type=int, default=60)
    parser.add_argument("--pasta-saida", default="experimentos_sinteticos")
    args = parser.parse_args()
    executar(args)


if __name__ == "__main__":
    main()
