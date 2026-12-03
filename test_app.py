"""Testes da página (Streamlit AppTest). O serviço de rotas é simulado."""

import sys
import unittest
from unittest import mock

import streamlit as st
from streamlit.testing.v1 import AppTest

import combustivel as comb
import rota as r

A = r.Local("Camorim, Rio de Janeiro", -43.42, -22.97)
B = r.Local("Maracanã, Rio de Janeiro", -43.23, -22.91)
C = r.Local("Barra da Tijuca, Rio de Janeiro", -43.36, -23.0)
TOTAL = "Custo total da viagem"


class App(unittest.TestCase):
    def setUp(self):
        st.cache_data.clear()
        self.par = mock.Mock(return_value=(A, B))
        for alvo, novo in (
            ("rota.carregar_chave", mock.Mock(return_value="X")),
            ("rota.geocodificar_par", self.par),
            ("rota.calcular_rota", mock.Mock(return_value=r.Rota(28.9, 30))),
            ("viagem.carregar_config", mock.Mock(return_value={"origem": "Rua Secreta, 1"})),
        ):
            p = mock.patch(alvo, novo)
            p.start()
            self.addCleanup(p.stop)
        # O registro do componente pertence a cada execução de teste: reimportar o módulo o registra de novo.
        sys.modules.pop("navegador", None)
        self.at = AppTest.from_file("app.py", default_timeout=15).run()

    def preencher(self, origem="Camorim", destino="Maracanã"):
        self.at.text_input(key="origem_txt").set_value(origem).run()
        self.at.text_input(key="destino_txt").set_value(destino).run()

    def total(self):
        return [m.value for m in self.at.metric if m.label == TOTAL]

    def esperado(self, km=28.9, preco=6.5, pedagio=0.0):
        custo = comb.calcular_combustivel(km, self.at.session_state["consumo"], preco, False).custo
        return comb.brl(custo + pedagio)

    def test_comeca_sem_total(self):
        self.assertEqual(self.total(), [])
        self.assertTrue(any("Digite a origem e o destino" in m.value for m in self.at.markdown))

    def test_calcula_ao_preencher_os_enderecos(self):
        self.preencher()
        self.par.assert_called_once_with("Camorim", "Maracanã", "X")
        self.assertEqual(self.total(), [self.esperado()])

    def test_mudar_preco_nao_consulta_de_novo(self):
        self.preencher()
        self.at.number_input(key="preco").set_value(7.0).run()
        self.assertEqual(self.par.call_count, 1)
        self.assertEqual(self.total(), [self.esperado(preco=7.0)])

    def test_falha_nao_mostra_total_antigo(self):
        self.preencher()
        self.par.side_effect = r.ErroRota("Endereço não encontrado no RJ: 'Lugar nenhum'.")
        self.at.text_input(key="destino_txt").set_value("Lugar nenhum").run()
        self.assertEqual(self.total(), [])
        self.assertTrue(self.at.error)
        self.at.number_input(key="preco").set_value(7.0).run()  # o erro continua à vista
        self.assertTrue(self.at.error)

    def test_origem_vazia_nao_usa_origem_do_servidor(self):
        self.at.text_input(key="destino_txt").set_value("Maracanã").run()
        self.at.button(key="calcular").click().run()
        self.par.assert_not_called()
        self.assertIn("Preencha a origem e o destino", self.at.warning[0].value)

    def test_pedagio_lembrado_sem_rota_nao_mostra_total(self):
        # Com a praça lembrada, a página abre sem destino: o total ainda não existe.
        self.at.multiselect(key="pracas_sel").select("linha-amarela").run()
        self.assertEqual(self.total(), [])
        self.assertTrue(any("Digite a origem e o destino" in m.value for m in self.at.markdown))

    def test_observacao_da_praca_nao_vira_formula(self):
        # Dois "R$" na mesma legenda viram fórmula (LaTeX) no Markdown se o cifrão não tiver escape.
        self.at.multiselect(key="pracas_sel").select("linha-amarela").run()
        legendas = [c.value for c in self.at.caption if "Linha Amarela" in c.value]
        self.assertTrue(legendas)
        for texto in legendas:
            self.assertNotRegex(texto, r"(?<!\\)\$")

    def test_funciona_sem_memoria_do_navegador(self):
        # O AppTest não executa JavaScript: é como um navegador que não devolve as preferências.
        self.assertFalse(self.at.session_state["prefs_carregadas"])
        self.preencher()
        self.assertEqual(self.total(), [self.esperado()])
        self.assertFalse(self.at.exception)

    def interromper_na_primeira_consulta(self, destino, resposta):
        """Mexer em outro campo durante a consulta faz o Streamlit interromper a execução."""
        interrompeu = []

        def par(origem, destino_, chave):
            if destino_ == destino and not interrompeu:
                interrompeu.append(True)
                st.rerun()
            if isinstance(resposta, Exception):
                raise resposta
            return resposta

        self.par.side_effect = par
        self.at.text_input(key="destino_txt").set_value(destino).run()
        self.assertTrue(interrompeu)

    def test_consulta_interrompida_nao_deixa_a_viagem_anterior(self):
        self.preencher()
        self.interromper_na_primeira_consulta("Barra", (A, C))
        self.assertTrue(any("Barra da Tijuca" in c.value for c in self.at.caption))
        self.assertFalse(any("Maracanã, Rio" in c.value for c in self.at.caption))

    def test_consulta_interrompida_que_falha_mostra_o_erro(self):
        self.preencher()
        self.interromper_na_primeira_consulta("Lugar nenhum", r.ErroRota("Endereço não encontrado no RJ."))
        self.assertEqual(self.total(), [])
        self.assertTrue(self.at.error)

    def test_resumos_nos_titulos(self):
        def rotulos():
            return [e.label for e in self.at.expander]

        self.assertTrue(any(x.startswith("Veículo") and "Ford Fiesta" in x for x in rotulos()))
        self.assertIn("Pedágio · nenhuma praça", rotulos())
        self.preencher()
        self.at.multiselect(key="pracas_sel").select("linha-amarela").run()
        self.assertIn("Pedágio · Linha Amarela · R$ 4,00", rotulos())
        self.assertEqual(self.total(), [self.esperado(pedagio=4.0)])


if __name__ == "__main__":
    unittest.main()
