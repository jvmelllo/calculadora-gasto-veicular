import unittest

import navegador as nav


class DadosDoComponente(unittest.TestCase):
    def test_nao_salva_antes_de_ler(self):
        dados = nav.dados_componente(False, {"preco": 6.5})
        self.assertIsNone(dados["salvar"])
        self.assertFalse(dados["carregado"])

    def test_salva_depois_de_ler(self):
        self.assertEqual(nav.dados_componente(True, {"preco": 6.5})["salvar"], {"preco": 6.5})

    def test_chave_e_rotulos(self):
        dados = nav.dados_componente(True, {})
        self.assertEqual(dados["chave"], "calculadora-gasto-veicular:preferencias")
        self.assertIn("Preço do litro (R$)", dados["rotulos"])

    def test_lido_sem_componente(self):
        self.assertIsNone(nav.lido({}))


if __name__ == "__main__":
    unittest.main()
