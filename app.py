"""Interface web (Streamlit) da calculadora de gasto veicular.

Para abrir:
    python -m streamlit run app.py

Reaproveita combustivel.py (cálculo) e rota.py (endereço -> distância e tempo).
"""

from __future__ import annotations

import importlib
from pathlib import Path

import pandas as pd
import pydeck as pdk
import streamlit as st

import combustivel as comb
import navegador as nav
import pedagio
import preferencias as pref
import rota as r

# Publicar no Streamlit Cloud troca os arquivos, mas o servidor pode manter na memória a versão antiga
# dos módulos já importados (só o app.py é relido a cada execução). Cada módulo anota a data do próprio
# arquivo ao carregar; se ela não bate com a do disco (ou falta, em versões antigas), ele é recarregado.
# O navegador.py fica de fora: recarregá-lo registraria o componente de novo.
for _modulo in (comb, pedagio, r, pref):
    if getattr(_modulo, "_MTIME_CARREGADO", None) != Path(_modulo.__file__).stat().st_mtime:
        importlib.reload(_modulo)

st.set_page_config(page_title="Calculadora de gasto veicular", page_icon="⛽", layout="wide")

st.markdown(
    """
    <style>
      footer, #MainMenu { visibility: hidden; }
      /* some a dica "Press Enter to apply" dentro dos campos */
      [data-testid="InputInstructions"] { display: none !important; }
      h1 { font-size: 1.9rem !important; }
      /* página larga para o mapa caber ao lado, mas com o conteúdo centralizado */
      [data-testid="stMainBlockContainer"] { max-width: 1320px; margin: 0 auto; }
      /* o custo total é a resposta da página: maior e na cor do tema */
      .st-key-resultado [data-testid="stMetricValue"] { font-size: 3rem; font-weight: 700; color: #6D4AFF; }
    </style>
    """,
    unsafe_allow_html=True,
)

ss = st.session_state


def _carregar_veiculos() -> dict:
    return comb.carregar_veiculos(comb.ARQUIVO_VEICULOS, comb.ARQUIVO_EXTRAS)


VEICULOS = _carregar_veiculos()
PRACAS = pedagio.carregar_pracas()
PRACAS_COM_TARIFA = {x.id: x for x in PRACAS if x.tarifa is not None}


# --------------------------------------------------------------------------
# Estado e callbacks
# Os campos numéricos só aceitam valores "na grade" do passo (ex.: passo 0,01 não aceita 12,526).
# Por isso tudo que a página preenche sozinha é arredondado para o passo do campo.
# --------------------------------------------------------------------------
def _consumo_do_cadastro_km_l() -> float:
    return comb.consumo_do_veiculo(VEICULOS[ss.veiculo], ss.percurso)


def _preencher_consumo() -> None:
    """Veículo ou percurso mudou: volta o consumo para o valor do cadastro."""
    ss.consumo = round(comb.consumo_na_unidade(_consumo_do_cadastro_km_l(), ss.unidade), 2)


def _trocar_unidade() -> None:
    """Unidade mudou: converte o número que está na tela (100/x vale nos dois sentidos)."""
    if ss.consumo > 0:
        ss.consumo = round(100 / ss.consumo, 2)


def _adicionar_veiculo() -> None:
    """Roda ao clicar em 'Incluir veículo' (antes de a página ser redesenhada)."""
    global VEICULOS
    try:
        id_, dados = comb.criar_veiculo(
            ss.novo_nome, ss.novo_cidade, ss.novo_estrada, existentes=VEICULOS.keys()
        )
        comb.salvar_veiculo(id_, dados, comb.ARQUIVO_EXTRAS)
    except comb.EntradaInvalida as erro:
        ss.msg_veiculo = ("erro", str(erro))
        return
    except OSError as erro:
        ss.msg_veiculo = ("erro", f"Não foi possível salvar o veículo: {erro}")
        return
    VEICULOS = _carregar_veiculos()
    ss.veiculo = id_
    _preencher_consumo()
    ss.novo_nome = ""
    ss.msg_veiculo = ("ok", f"{dados['nome']} incluído e selecionado.")


def _carregar_preferencias() -> None:
    """O navegador devolveu as preferências salvas: aplica o que for válido."""
    prefs = pref.limpar_preferencias(nav.lido(ss), veiculos=VEICULOS, pracas=PRACAS_COM_TARIFA)
    ss.update(prefs)
    if "consumo" not in prefs:
        _preencher_consumo()
    ss.prefs_carregadas = True


if "inicializado" not in ss:
    ss.veiculo = comb.VEICULO_PADRAO if comb.VEICULO_PADRAO in VEICULOS else next(iter(VEICULOS))
    ss.percurso = "misto"
    ss.unidade = "km/l"
    ss.consumo = round(_consumo_do_cadastro_km_l(), 2)
    ss.distancia = 0.0
    ss.preco = 6.50  # valor de exemplo: ajuste conforme o posto
    ss.ida_volta = False
    ss.origem_txt = ""
    ss.destino_txt = ""
    ss.rota = None
    ss.par_consultado = None
    ss.erro_rota = None
    ss.pracas_sel = []
    ss.fim_de_semana = False
    ss.novo_nome = ""
    ss.prefs_carregadas = False  # vira True quando o navegador devolve o que tinha salvo
    ss.inicializado = True


# Suba este número quando o formato do resultado mudar (ex.: a rota passou a trazer o trajeto).
# Ele entra na chave do cache: consultas guardadas pela versão anterior do site não são reaproveitadas.
VERSAO_ROTA = 2


@st.cache_data(ttl=3600, show_spinner=False)
def consultar_rota(origem: str, destino: str, versao: int):
    """Guarda por 1 h o resultado de cada par de endereços, para poupar a cota gratuita."""
    chave = r.carregar_chave()
    local_origem, local_destino = r.geocodificar_par(origem, destino, chave)
    return local_origem, local_destino, r.calcular_rota(local_origem, local_destino, chave)


# --------------------------------------------------------------------------
# Página
# --------------------------------------------------------------------------
def _md(texto: str) -> str:
    """Em Markdown, dois "R$" na mesma linha viram fórmula; o cifrão precisa de escape."""
    return texto.replace("$", "\\$")


URL_INMETRO = (
    "https://www.gov.br/inmetro/pt-br/assuntos/avaliacao-da-conformidade/programa-brasileiro-de-etiquetagem/"
    "tabelas-de-eficiencia-energetica/veiculos-automotivos-pbe-veicular"
)
VERDE, VERMELHO, ROXO = [33, 195, 84], [255, 75, 75], [109, 74, 255]
LARANJA, LARANJA_ESCURO = [245, 158, 11], [194, 65, 12]
VISTA_RIO = pdk.ViewState(latitude=-22.92, longitude=-43.35, zoom=9.5)


def _camadas_pracas(escolhidas: set[str]) -> list[pdk.Layer]:
    """Praças de pedágio com local conhecido; as escolhidas na seção Pedágio ficam maiores e mais escuras.

    Cuidado: o pydeck transforma qualquer texto em fórmula ("@@="). Por isso o tamanho é fixado em
    pixels com radius_min/max_pixels (números), e não com radius_units="pixels".
    """
    def pontos(selecionadas: bool) -> list[dict]:
        dados = []
        for x in PRACAS:
            if x.lat is None or x.lon is None or (x.id in escolhidas) != selecionadas:
                continue
            tarifa = comb.brl(x.tarifa) if x.tarifa is not None else "tarifa a confirmar"
            dados.append({"id": x.id, "posicao": [x.lon, x.lat], "nome": f"Pedágio · {x.nome} · {tarifa}"})
        return dados

    def camada(id_: str, dados: list[dict], cor: list[int], pixels: int) -> pdk.Layer:
        return pdk.Layer(
            "ScatterplotLayer", id=id_, data=dados, get_position="posicao", get_fill_color=cor,
            get_line_color=[255, 255, 255], stroked=True, line_width_min_pixels=2,
            get_radius=40, radius_min_pixels=pixels, radius_max_pixels=pixels, pickable=True,
        )

    return [camada("pracas", pontos(False), LARANJA, 6), camada("pracas_escolhidas", pontos(True), LARANJA_ESCURO, 9)]


def _mapa(rota, pracas_escolhidas: set[str]) -> pdk.Deck:
    """Mapa do Rio com as praças de pedágio; com rota, o caminho calculado e os pontos de origem e destino."""
    if not rota:
        return pdk.Deck(
            layers=_camadas_pracas(pracas_escolhidas), initial_view_state=VISTA_RIO, map_style="light",
            tooltip={"text": "{nome}"},
        )
    local_origem, local_destino, trajeto = rota
    pontos = [[local_origem.lon, local_origem.lat], [local_destino.lon, local_destino.lat]]
    caminho = [list(ponto) for ponto in trajeto.trajeto]
    camadas = []
    if caminho:
        camadas.append(pdk.Layer(
            "PathLayer", data=[{"path": caminho}], get_path="path", get_color=ROXO,
            width_min_pixels=5, cap_rounded=True, joint_rounded=True,
        ))
    camadas.extend(_camadas_pracas(pracas_escolhidas))  # entre o caminho e os pontos de origem e destino
    camadas.append(pdk.Layer(
        "ScatterplotLayer", id="origem_destino",
        data=[
            {"posicao": pontos[0], "nome": "Origem", "cor": VERDE},
            {"posicao": pontos[1], "nome": "Destino", "cor": VERMELHO},
        ],
        get_position="posicao", get_fill_color="cor", get_line_color=[255, 255, 255],
        stroked=True, line_width_min_pixels=3, get_radius=80, radius_min_pixels=10, radius_max_pixels=16,
        pickable=True,
    ))
    vista = pdk.data_utils.compute_view(caminho or pontos, view_proportion=1)
    return pdk.Deck(layers=camadas, initial_view_state=vista, map_style="light", tooltip={"text": "{nome}"})


st.title("Calculadora de gasto veicular")
st.caption("Rio de Janeiro · distância e tempo pela rota, custo pelo consumo do seu carro")

col_esquerda, col_mapa = st.columns([3, 2], gap="large")

with col_esquerda:
    # --- Topo: o que muda a cada consulta ---------------------------------------
    col_origem, col_destino = st.columns(2)
    col_origem.text_input(
        "Origem", key="origem_txt", placeholder="Ex.: Rua Visconde de Pirajá, 500, Ipanema"
    )
    col_destino.text_input("Destino", key="destino_txt", placeholder="Ex.: Praça Mauá, Rio de Janeiro")
    with st.container(horizontal=True, vertical_alignment="bottom"):
        st.number_input(
            "Preço do litro (R$)", min_value=0.0, step=0.01, format="%.2f", key="preco", width=200,
            help="Valor de exemplo: troque pelo preço do posto.",
        )
        st.toggle("Ida e volta", key="ida_volta")
        clicou = st.button("Calcular", type="primary", key="calcular")

    # A rota é consultada sozinha quando origem e destino mudam; "Calcular" força uma nova tentativa.
    origem = ss.origem_txt.strip()
    destino = ss.destino_txt.strip()
    if origem and destino:
        if clicou or (origem, destino) != ss.par_consultado:
            # Mexer em outro campo durante a consulta interrompe esta execução. Por isso o par só é
            # marcado como consultado depois que o resultado (ou o erro) já foi guardado: senão a
            # próxima execução não consultaria de novo e a tela ficaria com a viagem anterior.
            try:
                with st.spinner("Calculando a rota..."):
                    nova_rota = consultar_rota(origem, destino, VERSAO_ROTA)
            except r.ErroRota as erro:
                ss.rota = None
                ss.distancia = 0.0
                ss.erro_rota = str(erro)
            else:
                ss.rota = nova_rota
                ss.distancia = round(float(nova_rota[2].distancia_km), 1)
                ss.erro_rota = None
            ss.par_consultado = (origem, destino)
    else:
        ss.par_consultado = None
        ss.erro_rota = None
        if clicou:
            st.warning("Preencha a origem e o destino.")
    if ss.erro_rota:
        st.error(ss.erro_rota)

    ss.pracas_sel = [i for i in ss.pracas_sel if i in PRACAS_COM_TARIFA]  # ids que sumiram do cadastro
    selecionadas = [PRACAS_COM_TARIFA[i] for i in ss.pracas_sel]
    valor_pedagio = pedagio.total_pedagio(selecionadas, ss.fim_de_semana, ss.ida_volta)

    # --- Resultado ---------------------------------------------------------------
    with st.container(border=True, key="resultado"):
        # Sem distância ainda não há viagem; o pedágio sozinho continua visível no título da seção Pedágio.
        if ss.distancia <= 0:
            st.markdown("Digite a origem e o destino para ver o custo da viagem.")
        else:
            try:
                km_l = comb.consumo_para_km_l(ss.consumo, ss.unidade)
                res = comb.calcular_combustivel(ss.distancia, km_l, ss.preco, ss.ida_volta)
            except comb.EntradaInvalida as erro:
                st.error(str(erro))
            else:
                st.metric("Custo total da viagem", comb.brl(res.custo + valor_pedagio))
                partes = [
                    f"Combustível **{comb.brl(res.custo)}**",
                    f"Pedágio **{comb.brl(valor_pedagio)}**",
                    f"{comb.numero_br(res.distancia_km, 1)} km",
                ]
                # O tempo só vale enquanto a distância for a da rota calculada.
                if ss.rota and round(ss.distancia, 1) == round(ss.rota[2].distancia_km, 1):
                    partes.append(r.formatar_duracao(ss.rota[2].duracao_min * (2 if ss.ida_volta else 1)))
                st.markdown(_md(" · ".join(partes)))
                st.caption(_md(f"{comb.numero_br(res.litros)} l · {comb.brl(res.custo_por_km)} por km"))
                if ss.rota:
                    st.caption(f"{ss.rota[0].nome}  →  {ss.rota[1].nome}")
                if ss.ida_volta and selecionadas:
                    st.caption(
                        "Pedágio de ida e volta: praças dos dois sentidos contam 2×; as que cobram "
                        "só em um sentido contam 1×."
                    )
                st.caption("Tempo estimado sem trânsito. O consumo real do carro varia com o uso.")

    # --- Ajustes que raramente mudam: recolhidos, com resumo no título ----------
    rotulo_veiculo = (
        f"Veículo, consumo e distância · {VEICULOS[ss.veiculo]['nome']} · "
        f"{comb.numero_br(ss.consumo)} {ss.unidade} · {comb.numero_br(ss.distancia, 1)} km"
    )
    with st.expander(rotulo_veiculo, key="exp_veiculo"):
        st.number_input(
            "Distância (km)", min_value=0.0, step=0.1, format="%.1f", key="distancia",
            help="Preenchida pela rota, mas você pode digitar qualquer valor.",
        )
        col_veiculo, col_percurso = st.columns([3, 2])
        col_veiculo.selectbox(
            "Veículo", list(VEICULOS), format_func=lambda k: VEICULOS[k]["nome"],
            key="veiculo", on_change=_preencher_consumo,
        )
        col_percurso.selectbox(
            "Percurso", comb.PERCURSOS, format_func=str.capitalize,
            key="percurso", on_change=_preencher_consumo,
        )
        campo_consumo, campo_unidade = st.columns([3, 2])
        campo_consumo.number_input(
            "Consumo médio", min_value=0.01, step=0.01, format="%.2f", key="consumo"
        )
        campo_unidade.selectbox(
            "Unidade", comb.UNIDADES_CONSUMO, key="unidade", on_change=_trocar_unidade
        )
        st.caption(f"De onde vem o consumo: {VEICULOS[ss.veiculo].get('fonte', 'sem fonte registrada.')}")

        with st.popover("Incluir veículo", type="primary", icon=":material/add:"):
            st.markdown(
                "Encontre o consumo do seu carro (gasolina, em km/l, na cidade e na estrada) "
                "na tabela oficial do Inmetro e preencha abaixo."
            )
            st.link_button(
                "Consultar a tabela do Inmetro (PBE Veicular)", URL_INMETRO, icon=":material/open_in_new:"
            )
            st.caption("A tabela tem um arquivo por ano: abra o do ano do seu carro e procure a marca e o modelo.")
            with st.form("form_veiculo"):
                st.text_input("Nome do veículo", key="novo_nome", placeholder="Ex.: Fiat Argo 1.3 2020")
                c_cidade, c_estrada = st.columns(2)
                c_cidade.number_input(
                    "Consumo na cidade (km/l)", min_value=0.01, value=10.0, step=0.01, format="%.2f", key="novo_cidade"
                )
                c_estrada.number_input(
                    "Consumo na estrada (km/l)", min_value=0.01, value=12.0, step=0.01, format="%.2f", key="novo_estrada"
                )
                st.form_submit_button("Incluir veículo", on_click=_adicionar_veiculo)
        resposta = ss.pop("msg_veiculo", None)
        if resposta:
            (st.success if resposta[0] == "ok" else st.error)(resposta[1])

    if not selecionadas:
        resumo_pedagio = "nenhuma praça"
    elif len(selecionadas) == 1:
        resumo_pedagio = f"{selecionadas[0].nome} · {comb.brl(valor_pedagio)}"
    else:
        resumo_pedagio = f"{len(selecionadas)} praças · {comb.brl(valor_pedagio)}"
    with st.expander(f"Pedágio · {resumo_pedagio}", key="exp_pedagio"):
        col_pracas, col_fds = st.columns([4, 2])
        col_pracas.multiselect(
            "Praças no trajeto", list(PRACAS_COM_TARIFA), format_func=lambda i: PRACAS_COM_TARIFA[i].nome,
            key="pracas_sel", placeholder="Escolha as praças por onde você vai passar",
        )
        col_fds.toggle(
            "Fim de semana ou feriado", key="fim_de_semana",
            help="Algumas praças, como as da Rio–Santos, cobram mais nesses dias.",
        )
        for x in selecionadas:
            if x.observacao:
                st.caption(_md(f"**{x.nome}:** {x.observacao}"))
        if st.toggle("Ver tarifas, fontes e vigência", key="ver_tarifas"):
            st.caption(
                "Carro de passeio (categoria 1). Tarifas mudam todo ano: confira a fonte antes de viajar. "
                "Praças \"a confirmar\" não entram no cálculo."
            )
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Praça": x.nome,
                            "Carro": comb.brl(x.tarifa) if x.tarifa is not None else "a confirmar",
                            "Fim de semana": comb.brl(x.tarifa_fim_de_semana) if x.tarifa_fim_de_semana is not None else "—",
                            "Cobra em": "um sentido" if x.um_sentido else "dois sentidos",
                            "Vigência": x.vigencia or "—",
                            "Fonte": x.fonte,
                            "Observação": x.observacao,
                        }
                        for x in PRACAS
                    ]
                ),
                hide_index=True,
            )

# --- Mapa: ao lado do resultado; o caminho aparece sozinho quando a rota chega ------
with col_mapa:
    st.pydeck_chart(
        _mapa(ss.rota, set(ss.pracas_sel)), height=560,
        alt="Mapa com o caminho da rota" if ss.rota else "Mapa do Rio de Janeiro",
    )
    legenda = ":orange[●] Praça de pedágio (passe o mouse para ver a tarifa)"
    if ss.rota:
        legenda = f":green[●] Origem  ·  :red[●] Destino  ·  :violet[━] Caminho da rota  ·  {legenda}"
    st.caption(legenda)

# Lembra as preferências no navegador e seleciona o texto ao clicar em Origem, Destino e Preço.
nav.navegador(ss.prefs_carregadas, pref.extrair_preferencias(ss), on_lido_change=_carregar_preferencias)
