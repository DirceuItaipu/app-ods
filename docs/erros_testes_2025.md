# Erros encontrados nos testes (roteiro 2025)

Lista acumulada durante os testes de [roteiro_testes.md](roteiro_testes.md).

**Situação em 07/12/2026: tudo corrigido/implementado**, cada item com teste automático
(`tests/test_interface.py`, `tests/test_painel_graficos.py`, `tests/test_exclusao.py`).

| # | Item do roteiro | O que acontece | Causa provável | Gravidade |
|---|---|---|---|---|
| 1 | 5.3 (Questionário) | Ao trocar de programa no seletor e depois voltar, as respostas já salvas (rascunho ou enviadas) somem da tela e a barra mostra "0 de 179". Colar o link de novo mostra tudo certo | `paginas/questionario.py`: as respostas salvas são carregadas só uma vez por programa (marcador `carregado_<id>`). Quando o programa sai da tela, o Streamlit descarta os valores dos botões dele, mas o marcador continua lá e impede o novo carregamento | **Alta**: os dados continuam no banco, mas se o gestor clicar em **Salvar rascunho** com a tela vazia, o rascunho salvo pode ser sobrescrito |

## Melhorias pedidas

| # | Onde | Pedido | Proposta |
|---|---|---|---|
| M1 | Painel → Programas (mapa de calor) | Um nome de programa muito longo espreme o gráfico | Encurtar o rótulo do eixo (ex.: 45 caracteres + "…") e mostrar o nome completo ao passar o mouse; aplicar também às outras matrizes |
| M2 | Painel → Exportar → Power BI | Não gera um arquivo `.pbix` | O `.pbix` é um formato fechado da Microsoft e não pode ser gerado com segurança fora do Power BI Desktop. Proposta: manter os CSVs no formato 2023/2024 e documentar como apontar o `.pbix` atual para eles (Transformar dados → Configurações da fonte de dados → Atualizar) |
| M3 | Ciclos e cadastros | Poder **apagar um ciclo** (rascunho errado, ciclo antigo com problema) | Só o administrador; confirmação digitando o ano; **backup automático** antes; a trilha de auditoria registra a exclusão (e continua sem poder ser apagada). A definir: liberar também para ciclos publicados ou só para os não publicados (para publicados, "Arquivar" já existe) |
