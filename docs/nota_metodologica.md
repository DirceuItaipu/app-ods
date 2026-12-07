# Nota metodológica — aderência de programas aos ODS

> Licenciada sob [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.pt-br).
> Base: MACHADO JÚNIOR, D. M. *Machine learning não supervisionado na análise da aderência de
> variáveis qualitativas em programas socioambientais*. Trabalho de conclusão de curso (MBA em
> Data Science e Analytics) — USP/ESALQ, 2025. Orientadora: Jéssica Eloá Poletto.
> [PDF do TCC](https://github.com/DirceuItaipu/app-ods/releases/download/v0.1.0/TCC_Machado_Junior_2025.pdf). Aplicada na Itaipu Binacional nos ciclos 2023 e 2024.

## 1. Pergunta

Quanto cada programa ou ação de uma organização contribui para cada um dos Objetivos de
Desenvolvimento Sustentável? A resposta direta do gestor ("meu programa é muito aderente ao
ODS 6") é subjetiva e pouco comparável. O método transforma respostas meta a meta em um
rótulo por objetivo, com critério estatístico explícito e reprodutível.

## 2. Coleta

O gestor de cada programa avalia **cada meta** dos ODS (texto da meta nacional da Plataforma
ODS Brasil/IBGE) numa escala de quatro níveis: **Alta, Média, Baixa, Não se Aplica**. Para cada
meta e nível há um critério de apoio (o de "Alta" cita os indicadores da meta). São 179 itens
(169 metas globais dos ODS 1–17 e 10 metas nacionais do ODS 18).

## 3. Limpeza e concordância

- Normalização do domínio de respostas; o envio mais recente de cada gestor prevalece; respostas
  100% "Não se Aplica" são descartadas; códigos, nomes e orçamentos padronizados pelo cadastro.
- Programas com mais de um respondente: **concordância absoluta** (percentual de metas com a
  mesma resposta) entre cada par. Todos os pares acima do corte (padrão 80%) → vale a resposta
  do gestor efetivo; caso contrário, resposta conjunta. Kappa de Cohen (simples e ponderado),
  Kappa de Fleiss e AC1 de Gwet são informativos.

## 4. Significância

Para cada resposta, a tabela de contingência **ODS × nível** é testada pelo qui-quadrado de
independência. Como a maioria das células tem frequência esperada pequena, a decisão usa o
**p-valor de Monte Carlo** (10.000 tabelas aleatórias com as mesmas margens, semente fixa),
ao nível de 5%. Respostas sem associação significativa — preenchimento sem critério ou ausência
real de aderência diferenciada — são excluídas e o gestor é avisado.

## 5. Análise de correspondência e clusterização

1. A tabela ODS × nível (em **proporções por ODS**, para que objetivos com mais metas não pesem
   mais) é submetida à **análise de correspondência simples (ANACOR)**.
2. Os ODS são agrupados nas duas primeiras dimensões por **Ward** (pesos = massa de cada linha)
   com **consolidação k-means**, reproduzindo o `HCPC` do pacote FactoMineR. O número de grupos
   *k* (entre 3 e 5) é escolhido pela **silhueta** média.
3. Cada nível de resposta pertence ao grupo de centróide mais próximo no mapa perceptual; cada
   ODS recebe o nível do seu grupo (empates: o nível mais frequente no programa; grupo sem
   nível: o nível mais próximo do centróide). "Não se Aplica" é publicado como **Não aderente**.
4. Validação paralela: escore ordinal por ODS (Alta = 3 … Não se Aplica = 0), com alerta quando
   o rótulo destoa das respostas dadas.

A implementação em Python reproduz **exatamente** o FactoMineR (coordenadas, autovalores e
grupos idênticos em 600 casos de teste).

## 6. Agregação

Para cada unidade da estrutura (área, departamento, diretoria, organização), a tabela de
contingência é a **contagem dos rótulos dos filhos** por ODS, submetida ao mesmo procedimento.
Uma visão complementar pondera os rótulos pelo orçamento executado dos programas.

## 7. Revisão e transparência

O administrador pode alterar qualquer rótulo, com justificativa obrigatória; o valor
automático é preservado ao lado e a alteração fica na trilha de auditoria. Cada resultado
publicado registra os parâmetros, a versão do aplicativo e a versão da base de referência.

## 8. Resultados de referência (2024)

| Comparação com o publicado (decisões manuais na época) | Concordância |
|---|---|
| Inclusão/exclusão por significância | 69 de 69 programas |
| Rótulos por programa e ODS (classificação automática) | 90,7% |
| Rótulos por área, a partir dos rótulos publicados dos programas (2023–2024) | 86,1% |

As divergências concentram-se onde a decisão original foi manual — justamente o que a
padronização pretende tornar explícito e reprodutível.

## 9. Limitações

- A escala é ordinal e autodeclarada; os critérios reduzem, mas não eliminam, a subjetividade
  (há confusão frequente entre Média e Baixa).
- Programas com respostas pouco variadas podem não ser testáveis ou ter uma só dimensão na
  ANACOR (tratados por regra explícita).
- O rótulo de um nível agregado depende da estrutura cadastrada.

Todas as decisões de implementação estão em [decisoes_metodologicas.md](decisoes_metodologicas.md).
