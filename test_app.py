"""Testes da página (Streamlit AppTest). O serviço de rotas é simulado."""

import json
import sys
import unittest
from dataclasses import dataclass
from unittest import mock

import streamlit as st
from streamlit.testing.v1 import AppTest

import combustivel as comb
import rota as r

A = r.Local("Camorim, Rio de Janeiro", -43.42, -22.97)
B = r.Local("Maracanã, Rio de Janeiro", -43.23, -22.91)
C = r.Local("Barra da Tijuca, Rio de Janeiro", -43.36, -23.0)
TOTAL = "Custo total da viagem"
TRAJETO = ((-43.42, -22.97), (-43.30, -22.94), (-43.23, -22.91))
URL_INMETRO = (
    "https://www.gov.br/inmetro/pt-br/assuntos/avaliacao-da-conformidade/programa-brasileiro-de-etiquetagem/"
    "tabelas-de-eficiencia-energetica/veiculos-automotivos-pbe-veicular"
)


class App(unittest.TestCase):
    def setUp(self):
        st.cache_data.clear()
        self.par = mock.Mock(return_value=(A, B))
        for alvo, novo in (
            ("rota.carregar_chave", mock.Mock(return_value="X")),
            ("rota.geocodificar_par", self.par),
            ("rota.calcular_rota", mock.Mock(return_value=r.Rota(28.9, 30, TRAJETO))),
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

    def mapa(self):
        mapas = self.at.get("deck_gl_json_chart")
        self.assertEqual(len(mapas), 1)
        return json.loads(mapas[0].proto.json)

    def camadas(self, tipo):
        return [c for c in self.mapa()["layers"] if c["@@type"] == tipo]

    def test_mapa_ja_aparece_antes_da_rota(self):
        self.assertEqual(self.camadas("PathLayer"), [])  # sem caminho até haver rota

    def test_mapa_traca_o_caminho_da_rota(self):
        self.preencher()
        caminho = self.camadas("PathLayer")[0]["data"][0]["path"]
        self.assertEqual(caminho, [list(ponto) for ponto in TRAJETO])

    def test_origem_e_destino_com_pontos_grandes(self):
        self.preencher()
        pontos = [c for c in self.mapa()["layers"] if c.get("id") == "origem_destino"][0]
        self.assertEqual(len(pontos["data"]), 2)
        self.assertGreaterEqual(pontos["radiusMinPixels"], 9)

    def camada(self, id_):
        return [c for c in self.mapa()["layers"] if c.get("id") == id_][0]

    def pracas_no_mapa(self):
        return {p["id"]: p for id_ in ("pracas", "pracas_escolhidas") for p in self.camada(id_)["data"]}

    def test_so_os_campos_por_ponto_viram_formula_no_mapa(self):
        # O pydeck transforma texto em fórmula ("@@="). Numa opção que não é por ponto (ex.: unidade do raio),
        # isso quebra o mapa: as bolinhas cobriam o mapa inteiro.
        self.preencher()
        for camada in self.mapa()["layers"]:
            for opcao, valor in camada.items():
                if isinstance(valor, str) and valor.startswith("@@="):
                    self.assertTrue(opcao.startswith("get"), f"{camada.get('id')}.{opcao} = {valor}")

    def test_pracas_de_pedagio_marcadas_no_mapa(self):
        pracas = self.pracas_no_mapa()
        self.assertEqual(len(pracas), 15)  # todas as praças com local conhecido
        self.assertEqual(pracas["linha-amarela"]["posicao"], [-43.30888, -22.90734])
        self.assertIn("Linha Amarela", pracas["linha-amarela"]["nome"])
        self.assertIn("R$ 4,00", pracas["linha-amarela"]["nome"])

    def test_praca_escolhida_fica_em_destaque_no_mapa(self):
        self.preencher()
        self.at.multiselect(key="pracas_sel").select("linha-amarela").run()
        escolhidas, outras = self.camada("pracas_escolhidas"), self.camada("pracas")
        self.assertEqual([p["id"] for p in escolhidas["data"]], ["linha-amarela"])
        self.assertNotIn("linha-amarela", [p["id"] for p in outras["data"]])
        self.assertGreater(escolhidas["radiusMinPixels"], outras["radiusMinPixels"])
        self.assertNotEqual(escolhidas["getFillColor"], outras["getFillColor"])

    def test_incluir_veiculo_em_destaque_com_link_do_inmetro(self):
        botao = [b for b in self.at.get("popover") if b.proto.popover.label == "Incluir veículo"]
        self.assertEqual(botao[0].proto.popover.type, "primary")
        self.assertIn(URL_INMETRO, [link.proto.url for link in self.at.get("link_button")])

    def test_consumo_do_veiculo_novo_comeca_em_10_e_12(self):
        # O painel "Incluir veículo" só monta os campos quando é aberto, e aí vale o padrão do campo,
        # não o valor guardado na sessão. Por isso o padrão precisa ser o valor sugerido.
        self.assertEqual(self.at.number_input(key="novo_cidade").proto.default, 10.0)
        self.assertEqual(self.at.number_input(key="novo_estrada").proto.default, 12.0)

    def test_exemplo_do_destino_e_lido_certo_pelo_servico(self):
        # "Praça Mauá, Centro" vira Praça Floriano no serviço de endereços; com a cidade, ele acerta.
        self.assertEqual(self.at.text_input(key="destino_txt").placeholder, "Ex.: Praça Mauá, Rio de Janeiro")

    def test_modulo_antigo_na_memoria_e_recarregado(self):
        # No Streamlit Cloud, publicar troca os arquivos, mas o servidor pode manter na memória a versão
        # antiga de pedagio.py (sem o local das praças): o mapa quebrava com AttributeError.
        import pedagio

        @dataclass(frozen=True)
        class PracaAntiga:
            id: str
            nome: str
            tarifa: float | None

        with mock.patch.object(pedagio, "Praca", PracaAntiga), \
                mock.patch.object(pedagio, "carregar_pracas", lambda *a, **k: [PracaAntiga("x", "X", 1.0)]), \
                mock.patch.object(pedagio, "_MTIME_CARREGADO", 0.0, create=True):
            sys.modules.pop("navegador", None)  # novo AppTest: o componente precisa ser registrado de novo
            at = AppTest.from_file("app.py", default_timeout=15).run()
        self.assertFalse(at.exception)
        self.assertEqual(len(at.get("deck_gl_json_chart")), 1)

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
