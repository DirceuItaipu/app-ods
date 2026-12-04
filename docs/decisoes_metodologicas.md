# Decisões metodológicas

Registro das decisões tomadas durante a implementação que detalham ou complementam a
[especificação](especificacao.md). Cada uma vale a partir da data indicada e está
refletida no código e nos testes.

## Fase 1 — limpeza, concordância e significância

| # | Data | Decisão |
|---|---|---|
| M1 | 04/12/2026 | Envios duplicados do mesmo gestor são resolvidos **antes** da regra 100% "Não se Aplica": vale o envio mais recente, mesmo que um envio anterior fosse 100% NA. |
| M2 | 04/12/2026 | Concordância exatamente igual ao corte é aceita (tolerância de 10⁻⁹ para arredondamento). |
| M3 | 04/12/2026 | Sem gestor efetivo cadastrado, programa multirrespondente fica **pendente** (não há escolha automática de respondente). |
| M4 | 04/12/2026 | Monte Carlo: tabelas aleatórias com as margens fixas (como o `chisq.test(simulate.p.value = TRUE)` do R), p = (1 + nº de estatísticas ≥ observada) / (B + 1), semente derivada da semente do ciclo e do **conteúdo** da resposta — o resultado de uma resposta não depende das demais nem do identificador (reimportar a mesma planilha dá os mesmos p-valores). Com B = 10.000, a resposta limítrofe de 2024 (p ≈ 0,047) é estável; com B = 2.000 (padrão do R) ela muda de lado em ~12% das sementes. |

## Fase 2 — ANACOR, clusterização e rótulo

| # | Data | Decisão |
|---|---|---|
| M5 | 04/12/2026 | A clusterização usa as **2 primeiras dimensões** da ANACOR (como o script por programa). |
| M6 | 04/12/2026 | Só os ODS (linhas) são agrupados, como no HCPC. Cada **categoria pertence ao grupo de centróide mais próximo** no mapa perceptual; daí seguem as regras da §6.6.5 (1 categoria → ela; 2+ → a mais frequente no programa; nenhuma → a categoria mais próxima do centróide). |
| M7 | 04/12/2026 | Empate de frequência entre categorias do mesmo grupo → a mais próxima do centróide; persistindo, a ordem Alta, Média, Baixa, Não se Aplica. |
| M8 | 04/12/2026 | Uma só dimensão (2 categorias): o ODS recebe a categoria do mesmo lado do eixo; coordenada zero → a mais frequente. |
| M9 | 04/12/2026 | Reprodução do HCPC: Ward com pesos = total da linha, pontos ordenados pela 1ª coordenada, consolidação por **k-means de Hartigan-Wong** (o padrão do R) sem pesos, até 10 iterações, grupos numerados pela 1ª coordenada do centro. Paridade verificada contra o FactoMineR 2.12 (coordenadas, autovalores e grupos idênticos). |
| M11 | 04/12/2026 | Se o 2º autovalor empata com o 3º (ex.: cada ODS respondeu uma só categoria em todas as metas), o plano 2D não é único e o resultado dependeria da biblioteca numérica. Nesse caso a clusterização usa todas as dimensões empatadas (distâncias invariantes à rotação); o mapa perceptual continua em 2D e o caso é registrado. Coordenadas arredondadas a 10⁻¹⁰ antes de agrupar. Nenhum programa de 2024 cai nesse caso. |
| M12 | 04/12/2026 | Configuração padrão mantida como na especificação: **proporções por ODS + escolha de k pela silhueta**. Motivo: com proporções cada ODS pesa igual, independentemente do número de metas (com contagens o ODS 17, de 19 metas, pesaria quase 4× o ODS 7, de 5). A maior concordância das contagens com 2024 (+2 pontos) reflete continuidade com decisões manuais, não maior acerto. As demais configurações seguem disponíveis por organização. |
| M10 | 04/12/2026 | Escore ordinal (validação, não decide): alerta quando o rótulo fica acima da maior resposta dada ao ODS ou abaixo da média do ODS arredondada para baixo. |

## Fase 3 — base de referência ODS Brasil

| # | Data | Decisão |
|---|---|---|
| M13 | 04/12/2026 | **Uma pergunta por meta global** (chave = código global). Metas nacionais desdobradas (2.5 → 2.5N1 e 2.5N2; 5.b → 5.bN1 a 5.bN3) aparecem juntas no item da meta global. Mantém as 169 metas dos ODS 1–17 comparáveis com 2023/2024. |
| M14 | 04/12/2026 | Metas globais **sem adaptação nacional** (8.a, 17.2, 17.8) entram com o texto global e a nota "Meta global sem adaptação nacional". |
| M15 | 04/12/2026 | ODS 18: as 10 metas nacionais (18.1–18.10) entram com o próprio código. Total do questionário: 179 itens. Indicador ODS Brasil extraído da API pública da plataforma (`objetivo/MetadadosAPIMeta`), com data de extração registrada na versão. |
| M16 | 04/12/2026 | **Critérios padrão de fábrica** = textos do formulário 2024 (169 metas × 4 níveis, extraídos do formulário público por leitura, sem envio), com as correções da §5.1: "Alta" reescrito para 4.a, 4.b, 8.4, 12.2, 15.7, 15.c, 17.9 e 17.10 (antes idênticos em pares; quando o indicador oficial é o mesmo, o texto distingue o foco de cada meta); 11.c passa a citar o indicador 11.c.1; links apontam para a página de cada objetivo. ODS 18: "Alta" novo citando os dois primeiros indicadores de cada meta; Média, Baixa e Não se Aplica genéricos. O título da meta 1.4 vem da base ODS Brasil (o erro era do formulário). Revisado e aprovado pelo mantenedor. |

## Fase 5 — agregação, revisão, publicação e saídas

| # | Data | Decisão |
|---|---|---|
| M17 | 04/12/2026 | Agregação padrão: os **filhos diretos** de cada unidade são os programas ligados a ela e as suas subunidades (com o rótulo efetivo de cada uma); a organização agrega as unidades-raiz e os programas sem unidade. Vale o rótulo revisado, quando houver. |
| M18 | 04/12/2026 | Nível com **um só filho herda os rótulos** dele (regra `filho_unico`); tabela em que todos os filhos têm o mesmo rótulo em todos os ODS recebe esse rótulo (`categoria_unica`), sem ANACOR. |
| M19 | 04/12/2026 | Recalcular a agregação **preserva as revisões** já feitas nos agregados (mesma unidade, ODS e método). |
| M20 | 04/12/2026 | Visibilidade: o administrador vê o último processamento (prévia); gerência, leitor e gestor veem apenas o **publicado** — o gestor, só os próprios programas. |
| M21 | 04/12/2026 | Relatório técnico segue a estrutura do Relatório de Execução ODS (coleta, limpeza, concordância, significância, ANACOR e clusterização por unidade, quadro geral por nível), acrescido de orçamento, revisões e anexo de parâmetros; gestores anonimizados por padrão; PDF gerado pelo LibreOffice na imagem Docker. |

## Fase 6 — reprocessamento histórico

| # | Data | Decisão |
|---|---|---|
| M22 | 04/12/2026 | Ciclos históricos montados a partir das tabelas publicadas (programas, áreas, diretorias): diretoria → áreas, identificando a diretoria pelo prefixo da sigla ("RS", "RS.XX" → RS; demais → DC); programas que responderam mas não foram publicados (ex.: excluídos) também entram no cadastro; sem código válido → código interno `H<ano><nº>` e associação da resposta pelo nome; programa publicado com várias linhas (um por gestor) fica sem gestor efetivo e, pela regra padronizada, pendente. ODS 18 "não avaliado" (17 ODS). |
| M23 | 04/12/2026 | O resultado publicado na época é guardado ao lado do reprocessado (`resultado_historico`) e comparado nível a nível. DC 2023: export oficial do Cognito (82 respostas brutas). A planilha de trabalho da época (64 respostas) já era uma versão limpa à mão e não é usada. |

## Resultados de referência (reprocessamento)

- Agregação a partir dos rótulos **publicados** dos programas × áreas publicadas (2023 + 2024, 19 áreas): 86,1% (padrão); diretoria DC: 73,5%.
- Reprocessamento completo de 2024 (DC + RS): programas 89,2% (1.167/1.309 células), áreas 72,1%, diretorias 61,8%.
- Reprocessamento completo de 2023 (DC + RS, export oficial): 50 incluídos, 17 excluídos, 8 pendentes (7 por concordância baixa — resolvidos manualmente na época —, 1 sem gestor efetivo), 2 duplicidades e 4 respostas 100% NA descartadas, 2 códigos inválidos; programas 88,4% (751/850), áreas 76,5% (9/10), diretorias 61,8%.

## Resultados de referência (ciclo 2024)

- Inclusão/exclusão: 69 de 69 programas decididos coincidem com a publicação; 14 exclusões por não significância.
- Rótulos automáticos × publicados (55 programas, 935 células programa × ODS):

| Configuração | Concordância | Diferença ≤ 1 nível |
|---|---|---|
| proporções + silhueta | 90,7% | 97,1% |
| proporções + inércia (critério do HCPC) | 91,4% | 97,0% |
| proporções + gap | 91,1% | 97,6% |
| contagens + silhueta | 92,1% | 98,4% |
| contagens + inércia (mais próximo do método original) | 92,8% | 98,3% |
| escore ordinal (média arredondada), para comparação | 79,3% | — |
