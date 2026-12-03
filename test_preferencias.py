import unittest

import preferencias as pref

VEIC = {"fiesta-1.6-powershift-2014"}
PRACAS = {"linha-amarela", "ponte-rio-niteroi"}


def limpar(bruto):
    return pref.limpar_preferencias(bruto, veiculos=VEIC, pracas=PRACAS)


class Limpeza(unittest.TestCase):
    def test_preferencias_validas_passam(self):
        bruto = {
            "origem_txt": " Rua A, 1 ", "preco": 6.499, "ida_volta": True,
            "veiculo": "fiesta-1.6-powershift-2014", "percurso": "misto", "unidade": "km/l",
            "consumo": 12.534, "pracas_sel": ["linha-amarela"],
        }
        self.assertEqual(limpar(bruto), {**bruto, "origem_txt": "Rua A, 1", "preco": 6.5, "consumo": 12.53})

    def test_nao_objeto_vira_vazio(self):
        for bruto in (None, [], "x", 3):
            self.assertEqual(limpar(bruto), {})

    def test_campos_invalidos_somem_um_a_um(self):
        resultado = limpar({"origem_txt": "Rua A", "preco": "6,50", "veiculo": "carro-removido", "ida_volta": "sim"})
        self.assertEqual(resultado, {"origem_txt": "Rua A"})

    def test_preco_fora_da_faixa_e_bool(self):
        for preco in (0, -1, 51, True):
            self.assertNotIn("preco", limpar({"preco": preco}))

    def test_consumo_so_com_unidade_valida(self):
        self.assertNotIn("consumo", limpar({"consumo": 12.5}))
        self.assertNotIn("consumo", limpar({"consumo": 12.5, "unidade": "mpg"}))
        self.assertEqual(limpar({"consumo": 8, "unidade": "l/100 km"})["consumo"], 8)

    def test_pracas_removidas_ou_repetidas(self):
        resultado = limpar({"pracas_sel": ["linha-amarela", "praca-velha", 7, "linha-amarela"]})
        self.assertEqual(resultado["pracas_sel"], ["linha-amarela"])

    def test_origem_vazia_ou_longa(self):
        self.assertNotIn("origem_txt", limpar({"origem_txt": "   "}))
        self.assertNotIn("origem_txt", limpar({"origem_txt": "x" * 201}))

    def test_extrair_pega_so_os_campos(self):
        estado = {"origem_txt": "A", "preco": 6.5, "destino_txt": "B", "pracas_sel": ("linha-amarela",)}
        self.assertEqual(
            pref.extrair_preferencias(estado),
            {"origem_txt": "A", "preco": 6.5, "pracas_sel": ["linha-amarela"]},
        )


if __name__ == "__main__":
    unittest.main()
