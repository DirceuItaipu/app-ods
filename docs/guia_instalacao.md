# Guia de instalação

Para quem nunca instalou um aplicativo com Docker. Leva cerca de 20 minutos.

> Documentação licenciada sob [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.pt-br).

## 1. O que você precisa

| Item | Para quê | Onde obter |
|---|---|---|
| **Docker Desktop** (Windows/Mac) ou Docker Engine (Linux) | roda o app numa "caixa" isolada, igual em qualquer computador | <https://www.docker.com/products/docker-desktop/> |
| **Git** (opcional) | baixar e atualizar o código | <https://git-scm.com/downloads> |
| 4 GB de memória livres e 3 GB de disco | a imagem do app tem cerca de 1,8 GB (inclui o LibreOffice para gerar PDFs) | — |

O app **não precisa de internet** para funcionar e **não envia dados para fora**.

## 2. Baixar o app

Com Git:

```bash
git clone https://github.com/<organizacao>/app-ods.git
cd app-ods
```

Sem Git: baixe o ZIP na página do repositório (botão **Code → Download ZIP**), descompacte e
abra um terminal dentro da pasta.

## 3. Ligar

Abra o Docker Desktop e espere o ícone da baleia ficar parado. No terminal, dentro da pasta:

```bash
docker compose up -d --build
```

A primeira vez demora alguns minutos (baixa e monta a imagem). Depois, abra
<http://localhost:8501>.

## 4. Primeiro acesso

Crie o administrador. A senha é digitada por você e não aparece na tela:

```bash
docker compose exec app ods admin criar
```

O comando pede o nome da organização, o seu nome, o e-mail (usado no login) e a senha
(mínimo de 10 caracteres, com letras e números).

Quer ver o app funcionando antes de cadastrar seus dados? Carregue a demonstração
(respostas reais anonimizadas):

```bash
docker compose exec app ods demo carregar
```

## 5. Onde ficam os dados

O banco (SQLite) fica num **volume do Docker** chamado `app-ods_dados_ods`. Ele sobrevive a
`docker compose down` e às atualizações do app.

> **Não** troque o volume por uma pasta do computador: no Docker para Windows/Mac as travas de
> arquivo do SQLite não funcionam entre processos e o banco pode se corromper.

## 6. Backup

Cópia consistente, mesmo com o app em uso:

```bash
docker compose exec app ods banco backup /app/backups
```

O arquivo aparece na pasta `backups/` do projeto. Guarde-o em local seguro (ele contém os
dados da organização). Recomendação: um backup antes de cada atualização e um por semana
durante a coleta.

**Restaurar** um backup (apaga também os arquivos auxiliares `-wal` e `-shm` do SQLite, que
pertencem ao banco antigo):

```bash
docker compose down
docker compose run --rm -v "$PWD/backups:/origem:ro" app sh -c "rm -f /app/dados/ods.db-wal /app/dados/ods.db-shm && cp /origem/ARQUIVO.db /app/dados/ods.db"
docker compose up -d
```

## 7. Atualizar o app

```bash
docker compose exec app ods banco backup /app/backups   # sempre antes
git pull                                                # ou baixe o ZIP novo
docker compose up -d --build
```

As mudanças no banco (migrações) são aplicadas automaticamente ao ligar.

## 8. PostgreSQL (opcional)

O SQLite atende bem uma organização. Para usar um PostgreSQL já existente:

1. instale o driver no `pyproject.toml` (dependência `psycopg[binary]`) e reconstrua a imagem;
2. defina a variável no `docker-compose.yml`:
   `ODS_BANCO_URL: postgresql+psycopg://usuario:senha@servidor:5432/ods`
   (prefira passar a senha por um arquivo `.env`, que fica fora do Git);
3. `docker compose up -d --build` — as tabelas são criadas na primeira execução.

Backup no PostgreSQL: `pg_dump -Fc ods > ods_AAAA-MM-DD.dump` (restauração com `pg_restore`).

## 9. Acesso pela rede da empresa (HTTPS)

Por segurança o app só aceita conexões do próprio computador (`127.0.0.1:8501`). Para outros
usuários acessarem, coloque-o atrás de um **proxy reverso com HTTPS** (nginx, Caddy, IIS ou o
balanceador da empresa) apontando para a porta 8501 e defina o endereço público para os links
dos gestores:

```yaml
environment:
  ODS_ENDERECO_APP: https://ods.suaempresa.com.br
```

O Streamlit usa WebSocket: o proxy precisa repassar os cabeçalhos `Upgrade` e `Connection`.

## 10. Problemas comuns

| Sintoma | Solução |
|---|---|
| `Cannot connect to the Docker daemon` | abra o Docker Desktop e espere iniciar |
| A página não abre | `docker compose ps` deve mostrar `healthy`; veja `docker compose logs app` |
| Atualizar a página desconecta | comportamento do Streamlit: entre de novo (gestores: clique no link) |
| "Acesso temporariamente bloqueado" | 5 senhas erradas bloqueiam por 15 minutos |
| Link do gestor inválido | links valem até o prazo da coleta e são substituídos ao gerar a lista de novo |
