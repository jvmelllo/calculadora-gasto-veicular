"""Preferências que a página lembra no navegador de cada pessoa.

O que vem do navegador pode estar velho (um veículo que saiu do cadastro) ou corrompido.
Por isso cada campo é conferido sozinho: o que não passar é ignorado e a página usa o padrão.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path

import combustivel as comb

# Data do arquivo quando este módulo foi carregado: o app.py compara com a do arquivo em disco para
# perceber quando o servidor ficou com uma versão antiga na memória (veja app.py).
_MTIME_CARREGADO = Path(__file__).stat().st_mtime

# Nomes iguais às chaves de st.session_state usadas pelos campos da página.
CAMPOS = ("origem_txt", "preco", "ida_volta", "veiculo", "percurso", "unidade", "consumo", "pracas_sel")

TAMANHO_MAXIMO_ORIGEM = 200
PRECO_MAXIMO = 50.0
CONSUMO_MINIMO, CONSUMO_MAXIMO = 0.01, 1000.0


def _numero(valor) -> bool:
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)


def limpar_preferencias(bruto: object, *, veiculos: Iterable[str], pracas: Iterable[str]) -> dict:
    """Devolve só os campos válidos, já no formato que os campos da página aceitam."""
    if not isinstance(bruto, dict):
        return {}
    veiculos, pracas = set(veiculos), set(pracas)
    limpo = {}

    origem = bruto.get("origem_txt")
    if isinstance(origem, str) and origem.strip() and len(origem.strip()) <= TAMANHO_MAXIMO_ORIGEM:
        limpo["origem_txt"] = origem.strip()

    preco = bruto.get("preco")
    if _numero(preco) and 0 < preco <= PRECO_MAXIMO:
        limpo["preco"] = round(float(preco), 2)

    if isinstance(bruto.get("ida_volta"), bool):
        limpo["ida_volta"] = bruto["ida_volta"]

    for campo, validos in (("veiculo", veiculos), ("percurso", comb.PERCURSOS), ("unidade", comb.UNIDADES_CONSUMO)):
        valor = bruto.get(campo)
        if isinstance(valor, str) and valor in validos:
            limpo[campo] = valor

    # O consumo só faz sentido junto da unidade em que foi digitado.
    consumo = bruto.get("consumo")
    if "unidade" in limpo and _numero(consumo) and CONSUMO_MINIMO <= consumo <= CONSUMO_MAXIMO:
        limpo["consumo"] = round(float(consumo), 2)

    lista = bruto.get("pracas_sel")
    if isinstance(lista, list):
        escolhidas = []
        for id_ in lista:
            if isinstance(id_, str) and id_ in pracas and id_ not in escolhidas:
                escolhidas.append(id_)
        limpo["pracas_sel"] = escolhidas

    return limpo


def extrair_preferencias(estado: Mapping) -> dict:
    """Pega da página os campos que devem ser lembrados."""
    prefs = {campo: estado[campo] for campo in CAMPOS if campo in estado}
    if "pracas_sel" in prefs:
        prefs["pracas_sel"] = list(prefs["pracas_sel"])
    return prefs
