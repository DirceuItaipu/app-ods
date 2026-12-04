# Guia do desenvolvedor

> Documentação licenciada sob [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.pt-br).
> Código sob [GNU AGPL v3 ou posterior](../LICENSE).

## Arquitetura

```
src/
├── ods_core/              núcleo metodológico — sem interface, testável e usável pela CLI
│   ├── leitura.py         export do Cognito → Coleta (respostas + itens meta a meta)
│   ├── limpeza.py         regras da §6.3 (log de ocorrências)
│   ├── concordancia.py    concordância por par, kappas, Gwet AC1 (§6.4)
│   ├── significancia.py   qui-quadrado com p-valor de Monte Carlo (§6.5)
│   ├── anacor.py          análise de correspondência (= CA do FactoMineR)
│   ├── clusterizacao.py   Ward ponderado + k-means Hartigan-Wong (= HCPC), escolha de k
│   ├── classificacao.py   rótulo automático e escore ordinal (§6.6)
│   ├── agregacao.py       agregação por nível e ponderação por orçamento (§6.8)
│   ├── pipeline.py        encadeia as etapas
│   ├── graficos.py        mapa perceptual, dendrograma (PNG)
│   ├── referencia/        base ODS Brasil e critérios padrão distribuídos com o app
│   └── banco/             persistência (SQLAlchemy + Alembic) e serviços
│       ├── modelos.py     modelo de dados (§8)
│       ├── migracoes/     migrações (cada uma testada com dados)
│       ├── acesso.py      senhas Argon2, bloqueio, permissões, links de gestor
│       ├── cadastros.py   ciclos, estrutura, programas, Excel de cadastro
│       ├── coleta.py      questionário, rascunho/envio, Excel de coleta
│       ├── pendencias.py  resoluções (código, exceção, reabertura)
│       ├── resultados.py  processamento gravado, artefatos, revisão de programas
│       ├── agregacao.py   agregação na hierarquia, revisão de níveis, publicação
│       ├── exportacao.py  Excel, CSV, Power BI
│       ├── relatorio.py   relatório Word/PDF
│       ├── historico.py   reprocessamento de ciclos antigos
│       └── demo.py        carga da demonstração
└── ods_app/               interface Streamlit (uma função por página em paginas/)
```

Princípios:
- **Toda regra metodológica fica em `ods_core`**, nunca na interface.
- **Toda permissão é checada no serviço** (`acesso.exigir`), não só escondida na tela.
- **Tudo que muda de ano para ano é cadastro por ciclo**; parâmetros gravados com cada
  processamento (§7.3).
- **Auditoria imutável**: `banco.auditoria.registrar` em toda ação relevante.

## Ambiente de desenvolvimento

```bash
python3 -m venv .venv
.venv/bin/pip install --prefer-binary -e ".[app,dev]"
.venv/bin/pytest                       # testes
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/bandit -q -r src             # segurança do código
.venv/bin/pip-audit --skip-editable    # vulnerabilidades das dependências
```

Interface local com dados fictícios:

```bash
ODS_BANCO_URL=sqlite:///dados/demo_interface.db .venv/bin/python scripts/semear_demo_local.py
ODS_BANCO_URL=sqlite:///dados/demo_interface.db .venv/bin/streamlit run src/ods_app/app.py
```

## Testes

| Arquivo | O que cobre | Onde roda |
|---|---|---|
| `test_leitura`, `test_limpeza`, `test_concordancia`, `test_significancia` | núcleo da fase 1 | CI |
| `test_anacor_clusterizacao` | ANACOR, Ward, Hartigan-Wong, rótulo | CI |
| `test_paridade_r` | igualdade com o FactoMineR (CA e HCPC) | onde houver R |
| `test_banco`, `test_migracoes` | modelo, migrações **com dados**, backup | CI |
| `test_acesso_coleta`, `test_interface` | segurança, coleta, telas (AppTest) | CI |
| `test_agregacao`, `test_historico`, `test_demo` | agregação, relatório, reprocessamento, demonstração | CI |
| `test_regressao_2024` | dados reais de 2024 (§9) | só com `dados_privados/` |

Regra: **nenhum dado real** (código de programa, nome de gestor) em código, testes ou
comentários. Testes com dados reais comparam apenas contagens.

## Como alterar a metodologia

1. Parâmetros (corte de concordância, α, simulações, proporções × contagens, dimensões, faixa e
   critério de k) ficam em `ods_core/parametros.py` e são gravados em cada ciclo — mudar o
   padrão não altera ciclos já processados.
2. Mudança de regra: altere o módulo correspondente, acrescente teste e **registre a decisão** em
   `docs/decisoes_metodologicas.md` (número, data, motivo).
3. Rode a regressão de 2024 e a paridade com o R antes de publicar.

## Como atualizar a base ODS Brasil

```bash
.venv/bin/python scripts/extrair_ods_brasil.py --baixar --saida dados_privados/revisao_base_nova
```

Revise a planilha gerada, copie os CSVs para `src/ods_core/referencia/ods_brasil_AAAA-MM-DD/`
(a mais recente vira o padrão) e importe nos ciclos novos com `ods referencia importar padrao`.

## Mudanças no banco

1. Altere `banco/modelos.py`.
2. Crie a migração em `banco/migracoes/versions/` (o Alembic pode gerar um rascunho).
3. No SQLite **não recrie tabelas referenciadas** por outras (use `ALTER TABLE … ADD COLUMN`).
4. Faça a migração ser segura para repetir e acrescente um caso em `tests/test_migracoes.py`
   que parte da versão anterior **com dados**.

## Como contribuir

1. Abra uma *issue* descrevendo o problema ou a proposta.
2. Crie um ramo, faça as alterações com testes e decisões registradas.
3. Abra um *pull request*; o CI precisa passar (lint, testes 3.11/3.12, bandit, pip-audit,
   imagem Docker).
4. Ao contribuir, você concorda em licenciar o código sob a AGPL v3 ou posterior.
