# App ODS — Aderência de Programas aos ODS

Aplicativo web, gratuito e de código aberto, para avaliar a aderência de programas e ações
de empresas e instituições aos **Objetivos de Desenvolvimento Sustentável (ODS)**.

O app automatiza uma metodologia baseada em aprendizado de máquina não supervisionado
(análise de correspondência e clusterização), aplicada na Itaipu nos ciclos 2023 e 2024:
coleta das respostas dos gestores, limpeza, concordância entre respondentes, teste de
significância, classificação automática, revisão, agregação por nível hierárquico e relatórios.

A metodologia vem do TCC **"Machine learning não supervisionado na análise da aderência de
variáveis qualitativas em programas socioambientais"** (MBA em Data Science e Analytics,
USP/ESALQ, 2025): [leia o PDF](https://github.com/DirceuItaipu/app-ods/releases/download/v0.1.0/TCC_Machado_Junior_2025.pdf).

> **Status:** versão 0.1 — coleta, processamento, agregação, painel e relatórios completos.

## Documentação

| Documento | Para quem |
|---|---|
| [Guia de instalação](docs/guia_instalacao.md) | quem vai instalar (Docker, passo a passo, backup) |
| [Implantação em Kubernetes](docs/implantacao_kubernetes.md) | equipe de TI que vai hospedar o app no ambiente institucional |
| [Manual do usuário](docs/manual_usuario.md) | administradores, gerência, gestores e leitores |
| [Roteiro de testes](docs/roteiro_testes.md) | testar o app de ponta a ponta com dados fictícios (ciclo 2025) |
| [Nota metodológica](docs/nota_metodologica.md) | quem quer entender o método |
| [Decisões metodológicas](docs/decisoes_metodologicas.md) | registro de cada decisão de implementação |
| [Guia do desenvolvedor](docs/guia_desenvolvedor.md) | quem vai manter ou contribuir |
| [Especificação](docs/especificacao.md) | requisitos originais |
| [Publicação](docs/publicacao.md) | roteiro do mantenedor para publicar (AGPL) |

## Experimente

```bash
docker compose up -d --build
docker compose exec app ods admin criar      # seu usuário administrador
docker compose exec app ods demo carregar    # dados de demonstração anonimizados
```

Abra <http://localhost:8501>.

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

### Primeiro acesso

Crie o primeiro administrador (a senha é digitada por você e não aparece na tela):

```bash
docker compose exec app ods admin criar
```

Depois, no app: **Ciclos e cadastros** → criar ciclo (a base ODS Brasil e os critérios
padrão são carregados automaticamente) → importar o cadastro em Excel → abrir a coleta →
**Links dos gestores** (gera a lista para enviar pelo e-mail corporativo).

### Onde ficam os dados e como fazer backup

O banco fica no volume do Docker `app-ods_dados_ods` (sobrevive a `docker compose down`
e à reconstrução da imagem). Para uma cópia de segurança consistente, mesmo com o app no ar:

```bash
docker compose exec app ods banco backup /app/backups
```

A cópia aparece na pasta `backups/` do projeto (fora do Git). Não monte uma pasta do
computador como `/app/dados`: no Docker para Mac/Windows as travas de arquivo do SQLite
não funcionam entre processos.

### Demonstração local (dados fictícios)

```bash
ODS_BANCO_URL=sqlite:///dados/demo_interface.db .venv/bin/python scripts/semear_demo_local.py
```

As credenciais de teste ficam em `dados/credenciais_demo.txt` (fora do Git).

## Como desenvolver

```bash
python3 -m venv .venv
.venv/bin/pip install --prefer-binary -e ".[app,dev]"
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
