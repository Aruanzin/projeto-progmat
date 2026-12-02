"""Heurísticas FFD e BFD para o problema das gôndolas."""

from __future__ import annotations

import argparse
import math
import time
from collections import defaultdict

from data import df_filtrado

CAPACIDADE_GONDOLA = 400.0


def carregar_itens(frentes: int) -> list[dict]:
    itens = []
    for _, row in df_filtrado.reset_index(drop=True).iterrows():
        largura = float(row["Largura_cm"]) * frentes
        if largura > CAPACIDADE_GONDOLA:
            raise ValueError(
                f"Item {row['Product family']!r} excede a capacidade da gôndola."
            )
        itens.append(
            {
                "id": int(row["Aisle ID"]),
                "nome": row["Product family"],
                "categoria": row["Categoria"],
                "largura": largura,
            }
        )
    return itens


def empacotar(itens: list[dict], metodo: str) -> list[list[int]]:
    """Empacota separadamente por categoria usando FFD ou BFD."""
    por_categoria = defaultdict(list)
    for indice, item in enumerate(itens):
        por_categoria[item["categoria"]].append(indice)

    gondolas: list[list[int]] = []
    for categoria in sorted(por_categoria):
        abertas: list[tuple[list[int], float]] = []
        indices = sorted(
            por_categoria[categoria],
            key=lambda indice: itens[indice]["largura"],
            reverse=True,
        )
        for indice in indices:
            largura = itens[indice]["largura"]
            candidatas = [
                (pos, restante)
                for pos, (_, restante) in enumerate(abertas)
                if restante >= largura - 1e-9
            ]
            if metodo == "bfd" and candidatas:
                pos = min(candidatas, key=lambda candidato: candidato[1])[0]
                abertas[pos][0].append(indice)
                abertas[pos] = (
                    abertas[pos][0],
                    abertas[pos][1] - largura,
                )
            elif candidatas:
                pos = candidatas[0][0]
                abertas[pos][0].append(indice)
                abertas[pos] = (
                    abertas[pos][0],
                    abertas[pos][1] - largura,
                )
            else:
                abertas.append(([indice], CAPACIDADE_GONDOLA - largura))
        gondolas.extend(itens_da_gondola for itens_da_gondola, _ in abertas)
    return gondolas


def validar(itens: list[dict], gondolas: list[list[int]]) -> None:
    alocados = [indice for gondola in gondolas for indice in gondola]
    if sorted(alocados) != list(range(len(itens))):
        raise ValueError("A heurística não alocou cada item exatamente uma vez.")
    for gondola in gondolas:
        categorias = {itens[indice]["categoria"] for indice in gondola}
        ocupacao = sum(itens[indice]["largura"] for indice in gondola)
        if len(categorias) > 1 or ocupacao > CAPACIDADE_GONDOLA + 1e-6:
            raise ValueError("A solução heurística violou uma restrição.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frentes", type=int, default=3)
    parser.add_argument("--metodo", choices=("ffd", "bfd"), default="ffd")
    args = parser.parse_args()

    itens = carregar_itens(args.frentes)
    inicio = time.perf_counter()
    gondolas = empacotar(itens, args.metodo)
    tempo = time.perf_counter() - inicio
    validar(itens, gondolas)
    limite_inferior = math.ceil(
        sum(item["largura"] for item in itens) / CAPACIDADE_GONDOLA
    )

    print(f"Método: {args.metodo.upper()}")
    print(f"Itens: {len(itens)} | Frentes: {args.frentes}")
    print(f"Gôndolas: {len(gondolas)}")
    print(f"Limite inferior agregado: {limite_inferior}")
    print(f"Tempo: {tempo:.6f} s")
    for numero, gondola in enumerate(gondolas, start=1):
        ocupacao = sum(itens[indice]["largura"] for indice in gondola)
        categoria = itens[gondola[0]]["categoria"]
        print(f"\nGôndola {numero} [{categoria}] - {ocupacao:.1f}/{CAPACIDADE_GONDOLA:.0f} cm")
        for indice in gondola:
            print(f"  - {itens[indice]['nome']} (ID {itens[indice]['id']})")


if __name__ == "__main__":
    main()
