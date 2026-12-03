# Caminho curto até o valor — design

Data: 2026-12-03 · Aprovado pelo usuário na conversa.

## Por quê

Hoje demora até ver o custo da viagem. A consulta típica é Camorim (Jacarepaguá) → Maracanã,
ajustando o preço do litro. Veículo, percurso e pedágio quase nunca mudam. O custo total fica
no fim da página, depois de três blocos, e a consulta de rota leva cerca de 4 s (três chamadas
em sequência: busca da origem 1,1 s, busca do destino 1,4 s, rota 1,3 s).

Além disso, "Lembrar esta origem neste computador" grava em `config.local.json` no servidor. Na
versão publicada (Streamlit Community Cloud), a origem salva por um visitante vale para todos e
expõe o endereço dele.

## Objetivos

- Do abrir a página ao valor com o mínimo de passos, rolagem e espera.
- Cada pessoa tem as próprias preferências lembradas, no próprio navegador.

## Fora do escopo

- Trocar cores e fontes do tema (o roxo fica).
- Detectar praças de pedágio pela geometria da rota.
- Tempo com trânsito; desenhar a rota no mapa.
- Mudar as contas (`combustivel.py`, `pedagio.py`).

## Abordagens consideradas

- **A. Caminho curto no topo (escolhida).** Campos usados sempre em cima, total logo abaixo, o
  resto recolhido com resumo. Muda a cara da página, mas não as contas.
- **B. Ordem atual + barra fixa do total.** Menor mudança, mas o preço continua no meio da página,
  e a barra depende de CSS frágil a atualizações do Streamlit e ocupa espaço no celular.
- **Descartada: duas colunas (campos | resultado).** No celular o Streamlit empilha as colunas e o
  resultado volta para o fim.

## Desenho

1. **Topo:** Origem, Destino, Preço/litro, Ida e volta, botão Calcular. Enter também calcula.
2. **Resultado logo abaixo:** total em destaque; linha com combustível · pedágio · km · tempo;
   litros e custo por km menores. Antes de calcular, orientação curta no lugar do total. Com
   distância digitada à mão (sem rota), o cálculo continua funcionando.
3. **Recolhidos, com resumo no título:** "Veículo e consumo" (veículo, percurso, consumo,
   unidade, origem do consumo, incluir veículo), "Pedágio" (praças, fim de semana, tabela de
   tarifas) e "Mapa". A distância editável fica acessível (no resumo/ajustes).
4. **Lembrado no navegador de cada pessoa:** origem, preço, ida e volta, veículo, percurso,
   consumo/unidade e praças. Ao abrir, a página volta como a pessoa deixou. O app web deixa de
   ler e gravar `config.local.json`; a caixa "Lembrar esta origem" sai. O terminal
   (`viagem.py`) continua usando `config.local.json`.
5. **Consulta mais rápida:** as duas buscas de endereço em paralelo. Revisão no planejamento:
   o cache por endereço saiu, porque com as buscas em paralelo a da origem já corre junto com a
   do destino e guardá-la à parte não reduz a espera. Fica o cache atual por par de endereços.
   Espera esperada: de ~4 s para ~2,5–3 s (a maior busca + a rota).

## Escolhas de quem implementa (marcadas como decisão do Claude)

- Lembrar também as praças: o pedágio aparece no resumo do total, então dá para conferir.
- Mecanismo de armazenamento no navegador (componente Streamlit lendo/gravando `localStorage`)
  e os detalhes de CSS do cartão de resultado.
