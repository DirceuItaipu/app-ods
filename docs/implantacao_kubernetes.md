# Implantação em Kubernetes — guia para a equipe de TI

> Para quem vai hospedar o App ODS no ambiente institucional. Os arquivos de exemplo estão em
> [`deploy/kubernetes/`](../deploy/kubernetes/). Para instalação num computador só (Docker
> Compose), veja o [guia de instalação](guia_instalacao.md).

## 1. O que é o app, em uma tabela

| Item | Valor |
|---|---|
| Tipo | Aplicação web em Python 3.12 (Streamlit), **um único contêiner** |
| Imagem | Gerada pelo [`Dockerfile`](../Dockerfile) do repositório (~1,8 GB, inclui LibreOffice para gerar PDF) |
| Porta | 8501 (HTTP; HTTPS fica no Ingress) |
| Saúde | `GET /_stcore/health` → 200 |
| Usuário | Sem privilégios: UID/GID 1000 |
| Banco | **SQLite** num volume persistente (padrão) |
| Rede de saída | Nenhuma: o app não envia e-mails nem estatísticas de uso |
| Persistência | `/app/dados` (banco) e `/app/backups` (cópias de segurança) |
| Licença | GNU AGPL v3 — código em <https://github.com/DirceuItaipu/app-ods> |

## 2. Decisões antes de começar

1. **Login.** O app tem usuários e senhas próprios (senhas com Argon2, bloqueio após 5
   tentativas, sessão expira em 30 min sem uso). Os gestores entram por **link individual**,
   sem senha. **Não há integração com AD/LDAP/SSO.** Se a política exigir login corporativo,
   isso é um desenvolvimento novo, a combinar com o mantenedor.
2. **Banco e réplicas.** Com o SQLite (padrão), o app roda com **exatamente 1 réplica**, o que
   atende uma organização inteira: o uso é leve (coleta concentrada em poucas semanas por ano). Para
   alta disponibilidade ou banco corporativo, veja a §5 (PostgreSQL ainda **não** está pronto).
3. **Endereço.** Defina o nome (ex.: `ods.empresa.org`) e o certificado HTTPS. O endereço vai
   dentro dos links enviados aos gestores, então deve ser o definitivo.

## 3. Passo a passo

### 3.1 Gerar a imagem

Use sempre uma versão marcada (tag), não a ramificação principal:

```bash
git clone --branch v0.1.1 https://github.com/DirceuItaipu/app-ods.git
cd app-ods
docker build -t registro.empresa.org/app-ods:0.1.1 .
docker push registro.empresa.org/app-ods:0.1.1
```

O CI do repositório já constrói a imagem e roda os testes, a análise de segurança (bandit) e a
auditoria de dependências (pip-audit) a cada mudança.

### 3.2 Ajustar os manifestos

Em `deploy/kubernetes/`, troque os valores marcados com `AJUSTE`:

| Arquivo | O que ajustar |
|---|---|
| `deployment.yaml` | Imagem (nos **dois** contêineres: `app` e `backup-diario`) |
| `configmap.yaml` | `ODS_ENDERECO_APP` (endereço público com `https://`) |
| `volumes.yaml` | `storageClassName` de disco de **bloco** (ver §4) e tamanhos |
| `ingress.yaml` | `ingressClassName`, host e o segredo do certificado |

### 3.3 Aplicar

```bash
kubectl apply -k deploy/kubernetes
kubectl -n app-ods create secret tls app-ods-tls --cert=certificado.crt --key=certificado.key
kubectl -n app-ods rollout status deploy/app-ods
```

Na primeira inicialização o app cria as tabelas do banco sozinho.

### 3.4 Criar o primeiro administrador

Comando interativo (pede organização, nome, e-mail e senha):

```bash
kubectl -n app-ods exec -it deploy/app-ods -c app -- ods admin criar
```

Depois, o administrador cria os demais usuários pela própria interface (página **Usuários**).

### 3.5 Conferir

- `https://ods.empresa.org` abre a tela de login e o login funciona;
- a página continua respondendo depois de alguns minutos parada (WebSocket ok, §6);
- **Links dos gestores** gera links com o endereço público;
- **Painel → Exportar → Preparar arquivos** gera o PDF (LibreOffice ok).

Para um teste completo com dados fictícios, siga o [roteiro de testes](roteiro_testes.md).

## 4. Banco e volumes (SQLite)

- **Disco de bloco, `ReadWriteOnce`.** Nunca NFS, SMB/CIFS ou outro sistema de arquivos de
  rede: o SQLite (modo WAL) depende de travas de arquivo que não funcionam neles, e o banco pode
  se corromper.
- **1 réplica e estratégia `Recreate`** (já configuradas): numa atualização o pod antigo para
  antes de o novo subir; nunca há dois processos gravando o mesmo banco. A indisponibilidade
  numa atualização é de cerca de um minuto.
- **Tamanho:** um banco com três ciclos de cerca de 100 programas cada ocupa ~6 MB; 5 GiB
  sobram por muitos anos. Os backups diários de 30 dias ocupam ~30 vezes o tamanho do banco.

## 5. PostgreSQL (opcional, ainda não pronto)

O código foi escrito para funcionar também com PostgreSQL (variável `ODS_BANCO_URL`), mas a
imagem **não traz o driver** e essa combinação **nunca foi testada** com um servidor real.
Se for requisito, peça ao mantenedor: é preciso incluir o driver, testar as migrações e o app
inteiro contra o PostgreSQL e documentar o backup (`pg_dump`). Com PostgreSQL, o app pode ter
mais de uma réplica, desde que o Ingress use **sessão fixa** (afinidade por cookie), porque
cada usuário mantém uma conexão WebSocket com um pod.

## 6. Rede e Ingress

- **HTTPS** no Ingress; o app fala HTTP com o Ingress.
- **WebSocket** liberado e **tempo limite longo** (o exemplo usa 3600 s): o Streamlit mantém
  uma conexão aberta por usuário enquanto a página está aberta.
- **Tamanho de envio** de pelo menos 50 MB (importação de planilhas).
- O exemplo é para o **ingress-nginx**. Em Traefik, OpenShift Route, F5 etc., aplique o
  equivalente.
- Se o acesso for só pela rede interna, nada precisa ser exposto à internet; os gestores
  acessam os links de dentro da rede.

## 7. Backup e restauração

**Backup automático.** O contêiner `backup-diario` (no mesmo pod) faz uma cópia consistente do
banco a cada 24 h em `/app/backups` (volume `app-ods-backups`) e apaga as cópias com mais de 30
dias. A cópia usa a API de backup do SQLite e é segura com o app no ar. O app também grava uma
cópia nessa pasta **antes de excluir um ciclo**.

> O volume de backups fica no mesmo cluster. **Inclua-o na rotina de backup da empresa** (cópia
> para fora do cluster ou snapshot do volume).

Backup na hora, quando quiser (por exemplo, antes de uma atualização):

```bash
kubectl -n app-ods exec deploy/app-ods -c app -- ods banco backup /app/backups
kubectl -n app-ods exec deploy/app-ods -c app -- ls -l /app/backups
```

**Restauração** (com o app parado), usando [`restauracao.yaml`](../deploy/kubernetes/restauracao.yaml):

```bash
kubectl -n app-ods scale deploy/app-ods --replicas=0
# edite restauracao.yaml: imagem e ARQUIVO (nome do backup)
kubectl -n app-ods apply -f deploy/kubernetes/restauracao.yaml
kubectl -n app-ods logs -f pod/app-ods-restauracao        # deve terminar com "Restaurado"
kubectl -n app-ods delete pod/app-ods-restauracao
kubectl -n app-ods scale deploy/app-ods --replicas=1
```

O pod de restauração guarda o banco atual como `antes_da_restauracao_<data>.db` antes de
substituí-lo e remove os arquivos auxiliares do SQLite (`ods.db-wal`, `ods.db-shm`).

## 8. Atualização de versão

```bash
kubectl -n app-ods exec deploy/app-ods -c app -- ods banco backup /app/backups   # sempre antes
# gere e publique a imagem da nova tag (§3.1), depois:
kubectl -n app-ods set image deploy/app-ods app=registro.empresa.org/app-ods:NOVA \
    backup-diario=registro.empresa.org/app-ods:NOVA
kubectl -n app-ods rollout status deploy/app-ods
```

As mudanças de estrutura do banco (migrações) são aplicadas automaticamente quando o app sobe.

## 9. Segurança e LGPD

- Contêiner sem privilégios (UID 1000, sem escalonamento, todas as *capabilities* removidas).
- Sem chamadas para fora: estatísticas de uso do Streamlit desligadas; o app não envia
  e-mails (os links dos gestores são enviados pelo administrador, pelo e-mail corporativo).
- Dados pessoais guardados: nome e e-mail de usuários e gestores, e as respostas dos
  questionários. Exportações e relatórios anonimizam os gestores por padrão.
- Trilha de auditoria **imutável** (o próprio banco recusa alteração ou exclusão): login,
  cadastros, envios, processamentos, revisões, publicações, exportações e exclusões.
- Links dos gestores valem até o fim do prazo da coleta e podem ser revogados (gerando novos).
- Senhas com Argon2; bloqueio de 15 min após 5 tentativas; sessão expira em 30 min sem uso.

## 10. Recursos

| Contêiner | Pedido | Limite |
|---|---|---|
| `app` | 250m CPU, 512 Mi | 2 CPU, 2 Gi (processamento estatístico e geração do PDF) |
| `backup-diario` | 10m CPU, 64 Mi | 500m CPU, 256 Mi |

## 11. Lista de verificação

- [ ] Decidido: login próprio do app (ou pedido de integração com AD/SSO)
- [ ] Decidido: SQLite com 1 réplica (ou pedido de suporte a PostgreSQL)
- [ ] Imagem da tag gerada e publicada no registro interno
- [ ] Classe de armazenamento de **bloco** (não NFS) nos dois volumes
- [ ] Endereço e certificado HTTPS; Ingress com WebSocket e tempo limite longo
- [ ] `ODS_ENDERECO_APP` com o endereço definitivo
- [ ] Volume de backups incluído na rotina de backup da empresa
- [ ] Primeiro administrador criado
- [ ] Conferência da §3.5 feita (login, WebSocket, links, PDF)
- [ ] Teste de restauração feito uma vez (§7)
