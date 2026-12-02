"""First-Fit Decreasing (FFD) para alocar famílias nas gôndolas."""

from __future__ import annotations

import argparse
import math
import time
from typing import TypedDict

from data import df_filtrado

NUM_PRATELEIRAS = 4
CAPACIDADE_PRATELEIRA = 120.0
CAPACIDADE_GONDOLA = NUM_PRATELEIRAS * CAPACIDADE_PRATELEIRA
TOLERANCIA = 1e-9
CATEGORIAS = {"Alimento", "Limpeza", "Higiene Pessoal"}


class Item(TypedDict):
    id: int
    nome: str
    categoria: str
    largura: float


Gondola = list[list[int]]
Alocacao = list[Gondola]


def carregar_itens(frentes: int) -> list[Item]:
    if frentes <= 0:
        raise ValueError("O número de frentes deve ser positivo.")

    itens: list[Item] = []
    for _, row in df_filtrado.reset_index(drop=True).iterrows():
        largura = float(row["Largura_cm"]) * frentes
        if largura > CAPACIDADE_PRATELEIRA + TOLERANCIA:
            raise ValueError(
                f"Item {row['Product family']!r} ocupa {largura:.2f} cm "
                f"e excede a prateleira de {CAPACIDADE_PRATELEIRA:.0f} cm."
            )
        itens.append(
            {
                "id": int(row["Aisle ID"]),
                "nome": str(row["Product family"]),
                "categoria": str(row["Categoria"]),
                "largura": largura,
            }
        )
    return itens


def empacotar_ffd(itens: list[Item]) -> Alocacao:
    """Aplica FFD, procurando a primeira prateleira compatível com cada item."""
    for item in itens:
        largura = item["largura"]
        if item["categoria"] not in CATEGORIAS:
            raise ValueError(f"Categoria não suportada: {item['categoria']!r}.")
        if not math.isfinite(largura) or largura <= 0:
            raise ValueError(f"Largura inválida para o item {item['id']}.")
        if largura > CAPACIDADE_PRATELEIRA + TOLERANCIA:
            raise ValueError(
                f"Item {item['id']} excede a capacidade de uma prateleira."
            )

    ordem = sorted(
        range(len(itens)),
        key=lambda indice: itens[indice]["largura"],
        reverse=True,
    )
    gondolas: Alocacao = []
    folgas: list[list[float]] = []
    categorias_gondolas: list[set[str]] = []

    for indice in ordem:
        item = itens[indice]
        categoria = item["categoria"]
        largura = item["largura"]
        colocado = False

        for numero_gondola, gondola in enumerate(gondolas):
            categorias_existentes = categorias_gondolas[numero_gondola]
            if (
                categoria == "Alimento"
                and "Limpeza" in categorias_existentes
            ) or (
                categoria == "Limpeza"
                and "Alimento" in categorias_existentes
            ):
                continue

            for numero_prateleira, folga in enumerate(folgas[numero_gondola]):
                if folga + TOLERANCIA >= largura:
                    gondola[numero_prateleira].append(indice)
                    folgas[numero_gondola][numero_prateleira] -= largura
                    categorias_gondolas[numero_gondola].add(categoria)
                    colocado = True
                    break
            if colocado:
                break

        if not colocado:
            gondolas.append([[indice], [], [], []])
            folgas.append(
                [CAPACIDADE_PRATELEIRA - largura]
                + [CAPACIDADE_PRATELEIRA] * (NUM_PRATELEIRAS - 1)
            )
            categorias_gondolas.append({categoria})

    validar(itens, gondolas)
    return gondolas


def validar(itens: list[Item], gondolas: Alocacao) -> None:
    """Confere atribuição única, limites por prateleira e compatibilidade."""
    alocados = [
        indice
        for gondola in gondolas
        for prateleira in gondola
        for indice in prateleira
    ]
    if sorted(alocados) != list(range(len(itens))):
        raise ValueError("Cada item deve aparecer exatamente uma vez.")

    for gondola in gondolas:
        if len(gondola) != NUM_PRATELEIRAS or not any(gondola):
            raise ValueError("Cada gôndola deve ter quatro prateleiras e ser usada.")

        categorias = {
            itens[indice]["categoria"]
            for prateleira in gondola
            for indice in prateleira
        }
        if "Alimento" in categorias and "Limpeza" in categorias:
            raise ValueError("Alimentos e produtos de limpeza não podem se misturar.")

        for prateleira in gondola:
            ocupacao = sum(itens[indice]["largura"] for indice in prateleira)
            if ocupacao > CAPACIDADE_PRATELEIRA + TOLERANCIA:
                raise ValueError("A heurística excedeu a capacidade de uma prateleira.")


def limite_inferior(itens: list[Item]) -> int:
    """Limite por volume total e pela separação Alimento/Limpeza."""
    largura_total = sum(item["largura"] for item in itens)
    largura_alimentos = sum(
        item["largura"] for item in itens if item["categoria"] == "Alimento"
    )
    largura_limpeza = sum(
        item["largura"] for item in itens if item["categoria"] == "Limpeza"
    )
    por_volume = math.ceil(largura_total / CAPACIDADE_GONDOLA - TOLERANCIA)
    por_categoria = math.ceil(
        largura_alimentos / CAPACIDADE_GONDOLA - TOLERANCIA
    ) + math.ceil(largura_limpeza / CAPACIDADE_GONDOLA - TOLERANCIA)
    return max(por_volume, por_categoria)


def imprimir_resultado(itens: list[Item], gondolas: Alocacao) -> None:
    for numero_gondola, gondola in enumerate(gondolas, start=1):
        categorias = sorted(
            {
                itens[indice]["categoria"]
                for prateleira in gondola
                for indice in prateleira
            }
        )
        nome_categoria = " + ".join(categorias)
        print(f"\nGôndola {numero_gondola} [{nome_categoria}]")

        for numero_prateleira, prateleira in enumerate(gondola, start=1):
            ocupacao = sum(itens[indice]["largura"] for indice in prateleira)
            print(
                f"  Prateleira {numero_prateleira}: "
                f"{ocupacao:.1f}/{CAPACIDADE_PRATELEIRA:.0f} cm"
            )
            for indice in prateleira:
                item = itens[indice]
                print(
                    f"    - {item['nome']} ({item['categoria']}): "
                    f"{item['largura']:.1f} cm"
                )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frentes", type=int, default=3)
    args = parser.parse_args()

    itens = carregar_itens(args.frentes)
    inicio = time.perf_counter()
    gondolas = empacotar_ffd(itens)
    tempo = time.perf_counter() - inicio

    print(f"Método: FFD | Itens: {len(itens)} | Frentes: {args.frentes}")
    print(f"Gôndolas: {len(gondolas)}")
    print(f"Limite inferior: {limite_inferior(itens)}")
    print(f"Tempo: {tempo:.6f} s")
    imprimir_resultado(itens, gondolas)


if __name__ == "__main__":
    main()
