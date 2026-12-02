import unittest

from heuristica import (
    CAPACIDADE_PRATELEIRA,
    empacotar_ffd,
    validar,
)
from data import categorizar_produto


def item(indice: int, categoria: str, largura: float) -> dict:
    return {
        "id": indice,
        "nome": f"Item {indice}",
        "categoria": categoria,
        "largura": largura,
    }


class FirstFitDecreasingTests(unittest.TestCase):
    def test_classifies_personal_hygiene(self):
        self.assertEqual(
            categorizar_produto("Oral hygiene"), "Higiene Pessoal"
        )

    def test_respects_four_shelf_capacity(self):
        itens = [item(indice, "Alimento", 60) for indice in range(9)]

        gondolas = empacotar_ffd(itens)

        self.assertEqual(len(gondolas), 2)
        for gondola in gondolas:
            self.assertEqual(len(gondola), 4)
            for prateleira in gondola:
                ocupacao = sum(itens[indice]["largura"] for indice in prateleira)
                self.assertLessEqual(ocupacao, CAPACIDADE_PRATELEIRA)

    def test_hygiene_can_share_with_either_compatible_category(self):
        alimentos = [item(indice, "Alimento", 120) for indice in range(4)]
        limpeza = item(4, "Limpeza", 80)
        higiene = item(5, "Higiene Pessoal", 40)

        gondolas = empacotar_ffd(alimentos + [limpeza, higiene])

        self.assertEqual(len(gondolas), 2)
        categorias_limpeza = {
            (alimentos + [limpeza, higiene])[indice]["categoria"]
            for prateleira in gondolas[1]
            for indice in prateleira
        }
        self.assertEqual(categorias_limpeza, {"Limpeza", "Higiene Pessoal"})

        limpeza = [item(indice, "Limpeza", 120) for indice in range(4)]
        alimento = item(4, "Alimento", 80)
        higiene = item(5, "Higiene Pessoal", 40)
        itens = limpeza + [alimento, higiene]

        gondolas = empacotar_ffd(itens)

        self.assertEqual(len(gondolas), 2)
        categorias_alimento = {
            itens[indice]["categoria"]
            for prateleira in gondolas[1]
            for indice in prateleira
        }
        self.assertEqual(categorias_alimento, {"Alimento", "Higiene Pessoal"})

    def test_rejects_item_wider_than_one_shelf(self):
        with self.assertRaises(ValueError):
            empacotar_ffd([item(0, "Alimento", 120.01)])

    def test_validator_rejects_food_and_cleaning_in_same_gondola(self):
        itens = [item(0, "Alimento", 10), item(1, "Limpeza", 10)]
        gondolas = [[[0, 1], [], [], []]]

        with self.assertRaises(ValueError):
            validar(itens, gondolas)


if __name__ == "__main__":
    unittest.main()
