# Caminho curto até o valor — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reorganizar `app.py` para que origem, destino e preço fiquem no topo e o custo total logo abaixo, lembrar as preferências no navegador de cada pessoa e acelerar a consulta de rota.

**Architecture:** As buscas de endereço passam a correr em paralelo (`rota.geocodificar_par`). Um componente Streamlit CCv2 (`navegador.py`) lê e grava as preferências no `localStorage` e substitui o script v1 de "selecionar ao focar". A limpeza das preferências vindas do navegador fica em `preferencias.py`, que não depende do Streamlit. `app.py` deixa de usar `config.local.json`.

**Tech Stack:** Python 3.12, Streamlit ≥ 1.65 (`st.components.v2`, `st.container(horizontal=True)`, `st.expander(key=...)`, `st.popover`), `unittest`, `streamlit.testing.v1.AppTest`.

**Spec:** `docs/superpowers/specs/2026-12-03-caminho-curto-design.md`

## Global Constraints

- Textos da interface em português do Brasil, com só a primeira letra maiúscula; valores sempre por `comb.brl` / `comb.numero_br`.
- As contas não mudam: `combustivel.py` e `pedagio.py` ficam intocados.
- O app web não lê nem grava `config.local.json` (`v.carregar_config` / `v.salvar_origem`). O terminal (`viagem.py`) continua igual.
- Chave no `localStorage`: `"calculadora-gasto-veicular:preferencias"`.
- Campos lembrados (nomes das chaves de `st.session_state`): `origem_txt`, `preco`, `ida_volta`, `veiculo`, `percurso`, `unidade`, `consumo`, `pracas_sel`. Destino e fim de semana não são lembrados.
- Nada de `st.components.v1` em código novo; o script v1 atual sai.
- Tema (`.streamlit/config.toml`) inalterado; CSS novo só para o destaque do total.
- Nenhuma dependência nova; `requirements.txt` passa a `streamlit>=1.65`.
- `python -m unittest` passa ao fim de cada tarefa.
- Trabalho no branch `caminho-curto`, criado a partir de `main`.

## Review Focus

1. **Preferências salvas corrompidas ou antigas** (veículo ou praça removidos do cadastro, preço como texto, número negativo, JSON que não é objeto): cada campo inválido é ignorado sozinho, e a página abre normalmente. → testes na Tarefa 2.
2. **Navegador sem `localStorage` ou JS que não roda** (aba anônima com bloqueio, AppTest): a página funciona com os valores padrão e nunca grava os padrões por cima do que estava salvo antes de ler. → teste de `dados_componente` na Tarefa 4.
3. **Nova consulta falha depois de uma que deu certo:** o total antigo não aparece como se fosse da viagem nova, e o erro continua à vista até os endereços mudarem ou a pessoa clicar em Calcular. → teste na Tarefa 3.
4. **Seção aberta cujo resumo muda** (abrir "Veículo…" e trocar o carro): a seção continua aberta. → expanders com `key=` fixa na Tarefa 3; conferido no navegador na Tarefa 5.
5. **As duas buscas caem no Nominatim ao mesmo tempo:** respeita 1 consulta por segundo. → teste na Tarefa 1.

---

### Task 1: Buscas de endereço em paralelo

**Files:**
- Modify: `rota.py` (nova função após `geocodificar`; trava em `_geocodificar_nominatim`)
- Test: `test_rota.py`

**Interfaces:**
- Produces: `rota.geocodificar_par(origem: str, destino: str, chave: str, requisitar=None) -> tuple[Local, Local]`

- [ ] **Step 1: Criar o branch e registrar spec e plano**

```bash
git switch -c caminho-curto
git add docs/superpowers
git commit -m "Adiciona design e plano do caminho curto até o valor"
```

- [ ] **Step 2: Escrever os testes que falham** (em `test_rota.py`, classe nova `BuscaEmPar`)

```python
class ServicoLento(ServicoFalso):
    def __call__(self, metodo, url, **kw):
        time.sleep(0.3)
        return super().__call__(metodo, url, **kw)

class BuscaEmPar(unittest.TestCase):
    def test_devolve_na_ordem_origem_destino(self):
        o, d = r.geocodificar_par("casa", "centro", CHAVE, ServicoFalso())
        self.assertIn("Tijuca", o.nome); self.assertIn("Centro", d.nome)

    def test_buscas_correm_ao_mesmo_tempo(self):
        t0 = time.perf_counter()
        r.geocodificar_par("casa", "centro", CHAVE, ServicoLento())
        self.assertLess(time.perf_counter() - t0, 0.5)   # em sequência levaria 0,6 s

    def test_erro_da_origem_tem_prioridade(self):
        with self.assertRaises(r.ErroRota) as ctx:
            r.geocodificar_par("lugar nenhum", "outro nenhum", CHAVE, ServicoFalso())
        self.assertIn("lugar nenhum", str(ctx.exception))

    def test_erro_do_destino(self):
        with self.assertRaises(r.ErroRota) as ctx:
            r.geocodificar_par("casa", "outro nenhum", CHAVE, ServicoFalso())
        self.assertIn("outro nenhum", str(ctx.exception))

    def test_nominatim_espera_um_segundo_entre_consultas(self):
        relogio = [100.0]; esperas = []
        with mock.patch.object(r, "_agora", lambda: relogio[0]), \
             mock.patch.object(r, "_dormir", lambda s: (esperas.append(s), relogio.__setitem__(0, relogio[0] + s))), \
             mock.patch.object(r, "_nominatim_ultimo", 0.0):
            servico = lambda *a, **k: [{"display_name": "X", "lon": "-43.2", "lat": "-22.9"}]
            r._geocodificar_nominatim("a", servico)
            r._geocodificar_nominatim("b", servico)
        self.assertEqual(len(esperas), 1)
        self.assertAlmostEqual(esperas[0], 1.0)
```

(Adicionar `import time` no topo de `test_rota.py`.)

- [ ] **Step 3: Rodar e ver falhar**

Run: `python -m unittest test_rota.BuscaEmPar -v`
Expected: FAIL / ERROR com `AttributeError: module 'rota' has no attribute 'geocodificar_par'`

- [ ] **Step 4: Implementar**
  - `geocodificar_par`: `concurrent.futures.ThreadPoolExecutor(max_workers=2)` chamando `geocodificar` para cada texto. Ler `.result()` da origem primeiro, para o erro dela ter prioridade.
  - Em `rota.py`, nível de módulo: `_INTERVALO_NOMINATIM = 1.0`, `_nominatim_trava = threading.Lock()`, `_nominatim_ultimo = 0.0`, `_agora = time.monotonic`, `_dormir = time.sleep`. Em `_geocodificar_nominatim`, sob a trava: se `_agora() - _nominatim_ultimo < _INTERVALO_NOMINATIM`, chamar `_dormir(resto)`; depois atualizar `_nominatim_ultimo = _agora()` (via `global`) antes da requisição.

- [ ] **Step 5: Rodar a suíte inteira**

Run: `python -m unittest -v`
Expected: todos OK

- [ ] **Step 6: Commit**

```bash
git add rota.py test_rota.py
git commit -m "Busca origem e destino em paralelo e espaça consultas ao Nominatim"
```

---

### Task 2: Limpeza das preferências vindas do navegador

**Files:**
- Create: `preferencias.py`
- Test: `test_preferencias.py`

**Interfaces:**
- Produces:
  - `preferencias.CAMPOS: tuple[str, ...]` = os oito nomes de Global Constraints, nessa ordem.
  - `preferencias.limpar_preferencias(bruto: object, *, veiculos: Iterable[str], pracas: Iterable[str]) -> dict` devolve só os campos válidos, já no formato dos widgets.
  - `preferencias.extrair_preferencias(estado: Mapping) -> dict` devolve `{campo: estado[campo]}` para cada campo de `CAMPOS` presente; `pracas_sel` sai como `list`.

Regras de `limpar_preferencias` (cada campo independente; inválido = ausente do resultado):
- `bruto` que não é `dict` → `{}`.
- `origem_txt`: `str`, sem espaços nas pontas e não vazia; até 200 caracteres.
- `preco`: `int`/`float` (nunca `bool`), `0 < x <= 50`; arredondado a 2 casas.
- `ida_volta`: `bool`.
- `veiculo` ∈ `veiculos`; `percurso` ∈ `comb.PERCURSOS`; `unidade` ∈ `comb.UNIDADES_CONSUMO`.
- `consumo`: número (não `bool`) com `0.01 <= x <= 1000`, arredondado a 2 casas, **e só quando `unidade` também for válida**.
- `pracas_sel`: `list`; mantém só os `str` ∈ `pracas`, sem repetidos, na ordem.

- [ ] **Step 1: Escrever os testes que falham** (`test_preferencias.py`, classe `Limpeza`)

```python
VEIC = {"fiesta-1.6-powershift-2014"}; PRACAS = {"linha-amarela", "ponte-rio-niteroi"}
limpar = lambda b: pref.limpar_preferencias(b, veiculos=VEIC, pracas=PRACAS)

def test_preferencias_validas_passam(self):
    b = {"origem_txt": " Rua A, 1 ", "preco": 6.499, "ida_volta": True, "veiculo": "fiesta-1.6-powershift-2014",
         "percurso": "misto", "unidade": "km/l", "consumo": 12.534, "pracas_sel": ["linha-amarela"]}
    self.assertEqual(limpar(b), {**b, "origem_txt": "Rua A, 1", "preco": 6.5, "consumo": 12.53})

def test_nao_objeto_vira_vazio(self):
    for b in (None, [], "x", 3): self.assertEqual(limpar(b), {})

def test_campos_invalidos_somem_um_a_um(self):
    r = limpar({"origem_txt": "Rua A", "preco": "6,50", "veiculo": "carro-removido", "ida_volta": "sim"})
    self.assertEqual(r, {"origem_txt": "Rua A"})

def test_preco_fora_da_faixa_e_bool(self):
    for p in (0, -1, 51, True): self.assertNotIn("preco", limpar({"preco": p}))

def test_consumo_so_com_unidade_valida(self):
    self.assertNotIn("consumo", limpar({"consumo": 12.5}))
    self.assertNotIn("consumo", limpar({"consumo": 12.5, "unidade": "mpg"}))
    self.assertEqual(limpar({"consumo": 8, "unidade": "l/100 km"})["consumo"], 8)

def test_pracas_removidas_ou_repetidas(self):
    r = limpar({"pracas_sel": ["linha-amarela", "praca-velha", 7, "linha-amarela"]})
    self.assertEqual(r["pracas_sel"], ["linha-amarela"])

def test_origem_vazia_ou_longa(self):
    self.assertNotIn("origem_txt", limpar({"origem_txt": "   "}))
    self.assertNotIn("origem_txt", limpar({"origem_txt": "x" * 201}))

def test_extrair_pega_so_os_campos(self):
    estado = {"origem_txt": "A", "preco": 6.5, "destino_txt": "B", "pracas_sel": ("linha-amarela",)}
    self.assertEqual(pref.extrair_preferencias(estado), {"origem_txt": "A", "preco": 6.5, "pracas_sel": ["linha-amarela"]})
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `python -m unittest test_preferencias -v`
Expected: ERROR `ModuleNotFoundError: No module named 'preferencias'`

- [ ] **Step 3: Implementar `preferencias.py`** com as regras acima (só biblioteca padrão + `combustivel`).

- [ ] **Step 4: Rodar a suíte inteira**

Run: `python -m unittest -v`
Expected: todos OK

- [ ] **Step 5: Commit**

```bash
git add preferencias.py test_preferencias.py
git commit -m "Valida as preferências lidas do navegador campo a campo"
```

---

### Task 3: Nova página — topo, total em destaque e seções recolhidas

**Files:**
- Modify: `app.py` (reescrita da seção "Página" e do estado inicial)
- Test: `test_app.py` (novo, com `AppTest`)

**Interfaces:**
- Consumes: `rota.geocodificar_par` (Task 1).
- Produces (usado na Task 4): chaves de estado `origem_txt`, `destino_txt`, `preco`, `ida_volta`, `veiculo`, `percurso`, `unidade`, `consumo`, `distancia`, `pracas_sel`, `fim_de_semana`, `rota`, `par_consultado: tuple[str, str] | None`, `erro_rota: str | None`. A função `_preencher_consumo()` continua existindo.

Layout, de cima para baixo:
1. Título e legenda atuais.
2. `st.columns(2)`: `text_input("Origem", key="origem_txt")` e `text_input("Destino", key="destino_txt")`, com os placeholders atuais. **Sem `st.form`.**
3. `st.container(horizontal=True, vertical_alignment="bottom")`: `number_input("Preço do litro (R$)", key="preco", min_value=0.0, step=0.01, format="%.2f")`, `toggle("Ida e volta", key="ida_volta")`, `button("Calcular", type="primary", key="calcular")`.
4. **Consulta automática:** com `origem` e `destino` (após `strip()`) preenchidos, consulta quando `(origem, destino) != ss.par_consultado` **ou** quando "Calcular" foi clicado. Depois de cada tentativa, `ss.par_consultado = (origem, destino)`. Sucesso: `ss.rota`, `ss.distancia = round(km, 1)`, `ss.erro_rota = None`. Falha: `ss.rota = None`, `ss.distancia = 0.0`, `ss.erro_rota = str(erro)`. Mostrar `st.error(ss.erro_rota)` enquanto ele existir. Clicar em "Calcular" com um dos campos vazio mostra `st.warning("Preencha a origem e o destino.")`. `consultar_rota` passa a usar `r.geocodificar_par`. O spinner atual fica.
5. **Resultado:** `st.container(border=True, key="resultado")`.
   - Sem distância e sem pedágio: `st.markdown("Digite a origem e o destino para ver o custo da viagem.")`.
   - Com valores:
     - `st.metric("Custo total da viagem", brl(combustível + pedágio))`.
     - `st.markdown` com `Combustível **R$ x** · Pedágio **R$ y** · N km · T`. O tempo só entra se a distância for a da rota (regra atual).
     - `st.caption` com `L l · R$ z por km`.
     - Com rota: `st.caption(f"{origem.nome} → {destino.nome}")`.
     - As legendas atuais sobre ida e volta no pedágio e sobre trânsito/consumo.
   - Erro de `comb.EntradaInvalida` continua como `st.error`.
   - CSS (no bloco `<style>` atual): `.st-key-resultado [data-testid="stMetricValue"] { font-size: 3rem; font-weight: 700; color: #6D4AFF; }`.
6. **`st.expander(..., key="exp_veiculo")`** com o rótulo `f"Veículo, consumo e distância · {nome} · {consumo} {unidade} · {km} km"`. Os números saem por `comb.numero_br`. Contém, nesta ordem:
   - `number_input("Distância (km)", key="distancia", ...)`, com o `help` atual;
   - veículo, percurso, consumo e unidade, com os mesmos callbacks;
   - `st.caption` com a fonte do consumo (não é mais um expander aninhado);
   - `st.popover("Incluir veículo")` com o formulário atual.
7. **`st.expander(..., key="exp_pedagio")`** com o rótulo `f"Pedágio · {resumo}"`. O resumo é:
   - `"nenhuma praça"`, sem praças;
   - `"{nome} · {brl(total)}"`, com 1 praça;
   - `"{n} praças · {brl(total)}"`, com mais de uma.

   Contém o multiselect, o toggle de fim de semana, as observações e `st.toggle("Ver tarifas, fontes e vigência", key="ver_tarifas")`, que mostra a tabela atual quando ligado.
8. Com rota: `st.expander("Mapa", key="exp_mapa")` com o `st.map` atual.

Sai: a caixa "Lembrar esta origem" (`ss.lembrar`), toda chamada a `v.carregar_config` e `v.salvar_origem`, e o `import viagem as v` se ficar sem uso. O `components.html(SELECIONAR_AO_FOCAR)` fica até a Task 4; só acrescente `"Preço do litro (R$)"` à lista de rótulos.

- [ ] **Step 1: Escrever os testes que falham** (`test_app.py`)

```python
from streamlit.testing.v1 import AppTest
A = r.Local("Camorim, Rio de Janeiro", -43.42, -22.97); B = r.Local("Maracanã, Rio de Janeiro", -43.23, -22.91)

class App(unittest.TestCase):
    def setUp(self):
        st.cache_data.clear()
        self.par = mock.Mock(return_value=(A, B))
        for alvo, novo in (("rota.carregar_chave", mock.Mock(return_value="X")),
                           ("rota.geocodificar_par", self.par),
                           ("rota.calcular_rota", mock.Mock(return_value=r.Rota(28.9, 30))),
                           ("viagem.carregar_config", mock.Mock(return_value={"origem": "Rua Secreta, 1"}))):
            p = mock.patch(alvo, novo); p.start(); self.addCleanup(p.stop)
        self.at = AppTest.from_file("app.py", default_timeout=15).run()

    def preencher(self, origem="Camorim", destino="Maracanã"):
        self.at.text_input(key="origem_txt").set_value(origem).run()
        self.at.text_input(key="destino_txt").set_value(destino).run()

    def total(self):
        return [m.value for m in self.at.metric if m.label == "Custo total da viagem"]

    def esperado(self, km=28.9, preco=6.5, pedagio=0.0):
        c = comb.calcular_combustivel(km, self.at.session_state["consumo"], preco, False).custo
        return comb.brl(c + pedagio)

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
        self.at.number_input(key="preco").set_value(7.0).run()   # erro continua à vista
        self.assertTrue(self.at.error)

    def test_origem_vazia_nao_usa_origem_do_servidor(self):
        self.at.text_input(key="destino_txt").set_value("Maracanã").run()
        self.at.button(key="calcular").click().run()
        self.par.assert_not_called()
        self.assertIn("Preencha a origem e o destino", self.at.warning[0].value)

    def test_resumos_nos_titulos(self):
        rotulos = lambda: [e.label for e in self.at.expander]
        self.assertTrue(any(l.startswith("Veículo") and "Ford Fiesta" in l for l in rotulos()))
        self.assertIn("Pedágio · nenhuma praça", rotulos())
        self.preencher()
        self.at.multiselect(key="pracas_sel").select("linha-amarela").run()
        self.assertIn("Pedágio · Linha Amarela · R$ 4,00", rotulos())
        self.assertEqual(self.total(), [self.esperado(pedagio=4.0)])
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `python -m unittest test_app -v`
Expected: FAIL. Os testes de total falham porque hoje o cálculo depende do formulário, e não existem as chaves `calcular` e `exp_*`.

- [ ] **Step 3: Implementar o layout em `app.py`** como descrito acima.

- [ ] **Step 4: Rodar a suíte inteira**

Run: `python -m unittest -v`
Expected: todos OK

- [ ] **Step 5: Commit**

```bash
git add app.py test_app.py
git commit -m "Coloca origem, destino e preço no topo e o custo total logo abaixo"
```

---

### Task 4: Lembrar preferências no navegador

**Files:**
- Create: `navegador.py`
- Modify: `app.py` (estado inicial, callback de carga, montagem do componente no fim; sai o script v1)
- Modify: `requirements.txt` (`streamlit>=1.65`), `README.md`
- Test: `test_navegador.py`, `test_app.py`

**Interfaces:**
- Consumes: `preferencias.limpar_preferencias`, `preferencias.extrair_preferencias` (Task 2); chaves de estado (Task 3).
- Produces:
  - `navegador.CHAVE_ARMAZENAMENTO = "calculadora-gasto-veicular:preferencias"`
  - `navegador.CHAVE_COMPONENTE = "navegador"`
  - `navegador.ROTULOS_SELECIONAR = ("Origem", "Destino", "Preço do litro (R$)")`
  - `navegador.dados_componente(carregado: bool, prefs: dict) -> dict`, que devolve `{"chave": CHAVE_ARMAZENAMENTO, "rotulos": list(ROTULOS_SELECIONAR), "carregado": carregado, "salvar": prefs if carregado else None}`
  - `navegador.navegador(carregado: bool, prefs: dict, *, on_lido_change: Callable[[], None]) -> None`, que monta o componente com `key=CHAVE_COMPONENTE`
  - `navegador.lido(estado: Mapping) -> object`, que devolve o valor de estado `lido` do componente (ou `None`)

O componente é registrado uma vez, no import, com `st.components.v2.component("calculadora_navegador", html=..., js=...)`, sem nada visível. O JS faz duas coisas, nesta ordem, sempre dentro de `try/catch`:

```js
export default function ({ data, setStateValue }) {
  // 1) selecionar ao focar (uma vez por documento): mesmo comportamento do script v1 atual,
  //    usando `document` (CCv2 roda na página, sem iframe) e os rótulos de data.rotulos.
  // 2) memória
  if (!data.carregado) {
    let lido = {};
    try { lido = JSON.parse(localStorage.getItem(data.chave) || "{}") || {}; } catch (e) {}
    setStateValue("lido", lido);          // sempre envia, mesmo vazio: é o sinal de "já li"
    return;
  }
  if (data.salvar) {
    try {
      const s = JSON.stringify(data.salvar);
      if (localStorage.getItem(data.chave) !== s) localStorage.setItem(data.chave, s);
    } catch (e) {}
  }
}
```

Em `app.py`:
- Estado inicial: `ss.prefs_carregadas = False`.
- Callback `_carregar_preferencias()`:
  1. Faz `prefs = pref.limpar_preferencias(nav.lido(ss), veiculos=VEICULOS, pracas=PRACAS_COM_TARIFA)` e depois `ss.update(prefs)`.
  2. Se `"consumo"` não estiver em `prefs`, chama `_preencher_consumo()`.
  3. Faz `ss.prefs_carregadas = True`.
- Última linha do script: `nav.navegador(ss.prefs_carregadas, pref.extrair_preferencias(ss), on_lido_change=_carregar_preferencias)`. Sai `components.html(...)`, a constante `SELECIONAR_AO_FOCAR` e o import de `components`.

- [ ] **Step 1: Escrever os testes que falham**

`test_navegador.py`:
```python
def test_nao_salva_antes_de_ler(self):
    d = nav.dados_componente(False, {"preco": 6.5})
    self.assertIsNone(d["salvar"]); self.assertFalse(d["carregado"])

def test_salva_depois_de_ler(self):
    self.assertEqual(nav.dados_componente(True, {"preco": 6.5})["salvar"], {"preco": 6.5})

def test_chave_e_rotulos(self):
    d = nav.dados_componente(True, {})
    self.assertEqual(d["chave"], "calculadora-gasto-veicular:preferencias")
    self.assertIn("Preço do litro (R$)", d["rotulos"])

def test_lido_sem_componente(self):
    self.assertIsNone(nav.lido({}))
```

E em `test_app.py`, um teste de que a página funciona sem o JS (o AppTest não executa JS):
```python
def test_funciona_sem_memoria_do_navegador(self):
    self.assertFalse(self.at.session_state["prefs_carregadas"])
    self.preencher()
    self.assertEqual(self.total(), [self.esperado()])
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `python -m unittest test_navegador test_app -v`
Expected: ERROR `ModuleNotFoundError: No module named 'navegador'` e `KeyError`/falha em `prefs_carregadas`

- [ ] **Step 3: Implementar `navegador.py` e ligar em `app.py`**. Atualizar `requirements.txt`. No `README.md`, em "O que faz", acrescentar: "a página lembra, no seu navegador, a origem, o preço, o veículo e as praças da última consulta; nada fica guardado no servidor".

- [ ] **Step 4: Rodar a suíte inteira**

Run: `python -m unittest -v`
Expected: todos OK

- [ ] **Step 5: Commit**

```bash
git add navegador.py test_navegador.py app.py test_app.py requirements.txt README.md
git commit -m "Lembra origem, preço e ajustes no navegador de cada pessoa"
```

---

### Task 5: Conferir no navegador

**Files:** nenhum, a não ser correções que a conferência revelar. Cada correção vem com um teste quando der para testar sem navegador.

- [ ] **Step 1: Subir o app** pelo painel do navegador (`.claude/launch.json` com `python -m streamlit run app.py --server.port 8501 --server.headless true`).
- [ ] **Step 2: Consulta típica, com a API de verdade.** Origem `Camorim - Jacarepaguá, Rio de Janeiro`, destino `Maracanã` e Enter.
  - Esperado: total visível sem rolar, numa janela de 1280×800.
  - Esperado: "origem → destino" logo abaixo.
  - Esperado: sem nenhum aviso de JS no console.
- [ ] **Step 3: Memória.** Mudar o preço para 6,29, ligar "Ida e volta", escolher Linha Amarela e recarregar a página.
  - Esperado: origem, 6,29, ida e volta e Linha Amarela voltam.
  - Esperado: o destino volta vazio.
  - Esperado: `localStorage["calculadora-gasto-veicular:preferencias"]` tem exatamente os oito campos.
- [ ] **Step 4: Selecionar ao focar.** Clicar em Preço deixa o valor todo selecionado.
- [ ] **Step 5: Review Focus 4.** Abrir "Veículo, consumo e distância" e trocar o percurso.
  - Esperado: o título muda e a seção continua aberta.
- [ ] **Step 6: Celular.** Em 375×812, o total aparece logo após os campos do topo, sem rolagem lateral.
- [ ] **Step 7: Suíte final**

Run: `python -m unittest -v`
Expected: todos OK
