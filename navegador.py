"""O que a página faz no navegador de quem usa (componente Streamlit CCv2, sem nada visível).

1. Lembra as preferências no localStorage do navegador, e não no servidor: no Streamlit
   Cloud, um arquivo no servidor valeria para todos os visitantes.
2. Ao clicar em Origem, Destino ou Preço, seleciona o texto: o que você digitar o substitui.

Fluxo da memória: na primeira execução o Python ainda não sabe o que está salvo, então não
manda nada para gravar (senão os valores padrão apagariam o que estava salvo). O navegador lê
o que tem e devolve no estado "lido". Daí em diante, cada execução manda as preferências
atuais para gravar.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping

import streamlit as st

CHAVE_ARMAZENAMENTO = "calculadora-gasto-veicular:preferencias"
CHAVE_COMPONENTE = "navegador"
ROTULOS_SELECIONAR = ("Origem", "Destino", "Preço do litro (R$)")

_JS = """
function instalarSelecionarAoFocar(rotulos) {
  if (document.__calcSelecionarAoFocar) return;
  document.__calcSelecionarAoFocar = true;
  let recemFocado = null;
  const alvo = (el) => el && el.tagName === "INPUT" && rotulos.includes(el.getAttribute("aria-label"));
  document.addEventListener("focusin", (e) => {
    if (!alvo(e.target)) return;
    const el = e.target;
    const textoInicial = el.value;
    recemFocado = el;
    el.select();
    // Reforço após o clique, mas só se você ainda não digitou nada.
    setTimeout(() => { if (el.value === textoInicial) el.select(); }, 0);
  });
  // Soltar o mouse logo após o foco colocaria o cursor no texto e desfaria a seleção.
  document.addEventListener("mouseup", (e) => {
    if (recemFocado && e.target === recemFocado) e.preventDefault();
    recemFocado = null;
  }, true);
}

export default function (component) {
  const { data, setStateValue } = component;
  try { instalarSelecionarAoFocar(data.rotulos || []); } catch (e) {}

  if (!data.carregado) {
    let lido = {};
    try { lido = JSON.parse(localStorage.getItem(data.chave) || "{}") || {}; } catch (e) {}
    setStateValue("lido", lido);  // sempre envia, mesmo vazio: é o sinal de "já li"
    return;
  }
  if (data.salvar) {
    try {
      const texto = JSON.stringify(data.salvar);
      if (localStorage.getItem(data.chave) !== texto) localStorage.setItem(data.chave, texto);
    } catch (e) {}
  }
}
"""

_COMPONENTE = st.components.v2.component("calculadora_navegador", html="<div></div>", js=_JS)


def dados_componente(carregado: bool, prefs: dict) -> dict:
    """O que vai para o navegador. Antes de ler o que está salvo, nada é gravado."""
    return {
        "chave": CHAVE_ARMAZENAMENTO,
        "rotulos": list(ROTULOS_SELECIONAR),
        "carregado": carregado,
        "salvar": prefs if carregado else None,
    }


def lido(estado: Mapping) -> object:
    """O que o navegador devolveu como salvo, ou None se ainda não respondeu."""
    resultado = estado.get(CHAVE_COMPONENTE) if hasattr(estado, "get") else None
    if resultado is None:
        return None
    try:
        return resultado["lido"]
    except (KeyError, TypeError):
        return getattr(resultado, "lido", None)


def navegador(carregado: bool, prefs: dict, *, on_lido_change: Callable[[], None]) -> None:
    _COMPONENTE(
        key=CHAVE_COMPONENTE,
        data=dados_componente(carregado, prefs),
        height=0,
        on_lido_change=on_lido_change,
    )
