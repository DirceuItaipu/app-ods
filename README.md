# App ODS — Aderência de Programas aos ODS

Aplicativo web, gratuito e de código aberto, para avaliar a aderência de programas e ações
de empresas e instituições aos **Objetivos de Desenvolvimento Sustentável (ODS)**.

O app automatiza uma metodologia baseada em aprendizado de máquina não supervisionado
(análise de correspondência e clusterização), aplicada na Itaipu nos ciclos 2023 e 2024:
coleta das respostas dos gestores, limpeza, concordância entre respondentes, teste de
significância, classificação automática, revisão, agregação por nível hierárquico e relatórios.

> **Status:** em desenvolvimento (fase 0 — estrutura do projeto).

## Estrutura

| Pasta | Conteúdo |
|---|---|
| `src/ods_core/` | Núcleo metodológico, independente de interface (também usado pela linha de comando) |
| `src/ods_app/` | Interface web (Streamlit) |
| `tests/` | Testes automáticos |
| `docs/` | Documentação e especificação |

## Como rodar (Docker)

Requer o [Docker Desktop](https://www.docker.com/products/docker-desktop/) aberto.

```bash
docker compose up -d --build   # constrói e liga o app
```

Acesse <http://localhost:8501>. Para desligar: `docker compose down`.

## Como desenvolver

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[app,dev]"
.venv/bin/pytest          # testes
.venv/bin/ruff check .    # lint
```

## Base de referência

As metas nacionais e os indicadores vêm da [Plataforma ODS Brasil](https://odsbrasil.gov.br),
mantida pelo IBGE. A extração revisada acompanha o app em `src/ods_core/referencia/`
(data no nome da pasta) e pode ser refeita com `scripts/extrair_ods_brasil.py`.

```bash
ods banco atualizar
ods referencia importar padrao
```

## Licença

- Código: [GNU AGPL v3](LICENSE).
- Documentação e nota metodológica: CC BY-SA 4.0.
