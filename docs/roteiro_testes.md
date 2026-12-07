# Roteiro de testes — ciclo 2025 fictício

> Teste completo do app com dados **fictícios** (`demo/teste_2025/`), num **ambiente de teste
> separado**: o banco real (com 2023, 2024 e 2026) não é tocado. Marque cada item:
> ✅ ok · ❌ diferente do esperado (anote o que apareceu e tire um print).
>
> Os resultados esperados são conferidos automaticamente por
> [`tests/test_roteiro_2025.py`](../tests/test_roteiro_2025.py): se o app mudar e o
> resultado mudar, o teste falha e este roteiro precisa ser atualizado.

**Tempo estimado:** 2 a 3 horas. Os blocos podem ser feitos em dias diferentes; o
ambiente de teste guarda o que já foi feito.

## Os arquivos de teste

Pasta `demo/teste_2025/` do projeto (gerados por `scripts/gerar_teste_2025.py`):

| Arquivo | Para quê |
|---|---|
| `cadastro_2025.xlsx` | Estrutura, 12 gestores e 12 programas — **correto** |
| `cadastro_2025_com_erros.xlsx` | Deve ser **recusado** (3 erros) |
| `respostas_2025.xlsx` | 15 respostas no modelo Excel do app — **correto** |
| `respostas_2025_com_erros.xlsx` | Deve ser **recusado** (3 erros) |

**Estrutura:** `DTA` (Diretoria de Testes A) → `STA1` (Superintendência) → `DEP1` e `DEP2`
(Departamentos); `DTB` (Diretoria de Testes B) → `AREB1` (Área).
**Gestores:** "Gestor Teste 01" a "Gestor Teste 12", e-mails `teste01@exemplo.org` …
`teste12@exemplo.org`.

**Cada programa testa uma regra:**

| Programa | Unidade | Respondentes | Cenário | Resultado esperado (1º processamento) |
|---|---|---|---|---|
| 990000001 a 990000005 | vários | 1 | normal | Incluído |
| 990000006 | AREB1 | Gestor 01 | gestor com **2 programas** (01 e 06) | Incluído |
| 990000007 | DEP1 | Gestor 06 | respostas quase aleatórias | **Excluído (não significativo)**, p ≈ 0,36 |
| 990000008 | DEP2 | Gestores 07 e 08 | dois gestores **concordam** (94,4%) | Incluído, vale a do **gestor efetivo** (07) |
| 990000009 | DEP2 | Gestores 09 e 10 | dois gestores **discordam** (55,3%) | **Pendente** |
| 990000010 | AREB1 | Gestores 11, 12 e 02 | três respondentes, um diverge (71,5%) | **Pendente** |
| 990000011 | DEP1 | Gestor 03 | tudo "Não se Aplica" | **Descartado** (não entra no resultado) |
| 990000012 | STA1 | Gestor 04 | **sem resposta no arquivo** | Você responde pelo app (bloco 5) |

---

## Bloco 0 — Preparação (uma vez)

1. Abra o **Docker Desktop** e espere ficar verde.
2. No Terminal, entre na pasta do projeto e garanta que a imagem está na versão mais nova
   (rápido se nada mudou; não reinicia o app real):

   ```bash
   cd ~/Projetos/app-ods
   ```

   ```bash
   docker compose build
   ```

3. Suba o **ambiente de teste** (porta 8502, banco próprio):

   ```bash
   docker compose -p ods-teste -f docker-compose.teste.yml up -d
   ```

4. Crie o administrador **do teste** (pode usar outro e-mail, ex.: `admin@exemplo.org`; a senha
   precisa de 10+ caracteres com letras e números):

   ```bash
   docker compose -p ods-teste -f docker-compose.teste.yml exec app ods admin criar
   ```

5. Abra <http://localhost:8502> e entre.

- [ ] O app de teste abre em **8502**; o real continua em **8501** com 2023, 2024 e 2026.

> **Atenção:** confira sempre a porta na barra de endereço: **8502 = teste**, 8501 = real.

---

## Bloco 1 — Ciclo e cadastro

Página **Ciclos e cadastros**.

| # | Ação | Esperado | ✅/❌ |
|---|---|---|---|
| 1.1 | *Novo ciclo*: ano **2025**, prazo daqui a 30 dias, copiar de "— nenhum —" → **Criar ciclo** | Ciclo 2025 em **Rascunho**. (A base ODS e os critérios são carregados sozinhos.) | |
| 1.2 | Enviar `cadastro_2025_com_erros.xlsx` → **Importar cadastro** | **Recusado, nada gravado**, com 3 erros: linha 2 código inválido `'12345'`; linha 3 unidade `'NAO_EXISTE'` não listada; linha 4 gestor `'fantasma@exemplo.org'` não listado | |
| 1.3 | Confirme que nada entrou (baixe o modelo de cadastro preenchido, ou veja **Andamento**) | Nenhum programa no ciclo | |
| 1.4 | Enviar `cadastro_2025.xlsx` → **Importar cadastro** | Sucesso: **6 unidades, 12 gestores, 12 programas** | |
| 1.5 | **Passar para: Coleta aberta** | Ciclo em **Coleta aberta** | |
| 1.6 | Barra lateral, seletor **Ciclo** | 2025 aparece e está selecionado | |

---

## Bloco 2 — Usuários e segurança

Página **Usuários** (só administrador).

| # | Ação | Esperado | ✅/❌ |
|---|---|---|---|
| 2.1 | Criar **"Gerência Teste"**, `gerencia@exemplo.org`, perfil **gerencia**, senha inicial | Conta criada | |
| 2.2 | Criar **"Leitor Teste"**, `leitor@exemplo.org`, perfil **leitor** | Conta criada | |
| 2.3 | Tentar criar uma senha fraca (ex.: `abc123`) | Recusada: mínimo 10 caracteres, letras e números | |
| 2.4 | Sair. Entrar como gerência | Menu só com **Andamento**, **Painel de resultados** e **Minha conta** (sem Ciclos, Importar, Processar…) | |
| 2.5 | Sair. Entrar como leitor | Menu só com **Painel de resultados** e **Minha conta**. Painel: "Ainda não há resultados publicados" | |
| 2.6 | Leitor → **Minha conta** → trocar a senha | "Senha alterada."; a senha nova funciona no próximo login | |
| 2.7 | Sair. Errar a senha do leitor **5 vezes** | Na 5ª, conta **bloqueada por 15 minutos** (mesmo com a senha certa) | |
| 2.8 | Entrar como admin → abrir qualquer página → apertar **F5** | Volta à tela de login (a sessão não sobrevive ao recarregar) | |
| 2.9 | (opcional) Ficar **30 min** sem usar e clicar em algo | Pede login de novo | |

---

## Bloco 3 — Links dos gestores

Página **Links dos gestores**.

| # | Ação | Esperado | ✅/❌ |
|---|---|---|---|
| 3.1 | Conferir o endereço | `http://localhost:8502` | |
| 3.2 | **Gerar links de todos os respondentes** → **Baixar lista (Excel)** | **12 links**, um por gestor. Gestor 01: programas 990000001 e 990000006; Gestor 02: 990000002 e 990000010; Gestor 03: 990000003 e 990000011; Gestor 04: 990000004 e 990000012 | |
| 3.3 | Abrir o link do **Gestor 04** numa **janela anônima** (⌘+Shift+N no Chrome) | Entra direto, **sem senha**, no **Questionário**; só vê os programas **990000004** e **990000012** | |
| 3.4 | Na janela anônima, trocar o código do link (mudar 1 letra) | "Link inválido, expirado ou revogado. Peça um novo link ao administrador." | |
| 3.5 | Gerar os links **de novo** e tentar o link antigo do Gestor 04 | Link antigo **não funciona** mais (use os novos daqui em diante) | |

---

## Bloco 4 — Importação das respostas em Excel

Página **Importar respostas** (seção *Modelo Excel do app*).

| # | Ação | Esperado | ✅/❌ |
|---|---|---|---|
| 4.1 | **Baixar modelo de coleta** e abrir no Excel | Abas com `programa_codigo`, `gestor_email`, `orcamento_executado` e uma coluna por meta (1.1 … 18.x) | |
| 4.2 | Enviar `respostas_2025_com_erros.xlsx` → **Importar respostas** | **Arquivo recusado. Nada foi gravado.** 3 erros: linha 2 programa `'990009999'` não cadastrado; linha 3 resposta inválida na meta **1.1** ("Talvez"); linha 4 resposta vazia na meta **1.a** | |
| 4.3 | Enviar `respostas_2025.xlsx` → **Importar respostas** | **15 resposta(s) importada(s).** | |
| 4.4 | Página **Andamento** | **16 linhas** (uma por programa × respondente): **15 "enviado"** e **1 "não iniciado"** (990000012, Gestor 04) | |
| 4.5 | **Baixar em Excel** no Andamento | Planilha com as mesmas 16 linhas | |

---

## Bloco 5 — Questionário on-line (gestor)

Use o link **novo** do **Gestor 04** na janela anônima.

| # | Ação | Esperado | ✅/❌ |
|---|---|---|---|
| 5.1 | Escolher **990000012 – Programa Teste 12** | Abas ODS 1 a ODS 18, barra "0 de 179 metas respondidas" | |
| 5.2 | Clicar numa categoria de uma meta | Aparece o **critério** daquela categoria (texto explicativo) | |
| 5.3 | Responder umas 10 metas → **Salvar rascunho** → fechar a janela → abrir o link de novo | "Rascunho salvo"; as 10 respostas continuam marcadas | |
| 5.4 | Antes de terminar, olhar o botão **Enviar respostas** | Desabilitado: "Responda todas as metas para enviar." | |
| 5.5 | Completar todas as metas: **ODS 13 = Alta**, **ODS 11 = Média**, **ODS 15 = Baixa**, todas as demais = **Não se Aplica** → **Enviar respostas** | "Respostas do programa 990000012 enviadas. Obrigado!" | |
| 5.6 | Admin → **Andamento** | 990000012 agora **enviado** (16 de 16) | |
| 5.7 | (opcional) No programa **990000004** do mesmo gestor, marcar **tudo** "Não se Aplica" | Aparece a caixa "Confirmo que **nenhuma** meta se aplica…"; sem marcá-la, não envia. **Não envie** (salve rascunho ou feche), para não mudar os resultados do roteiro | |

> O 5.5 tem 179 metas e leva uns 10 minutos. O padrão sugerido é o usado no teste
> automático; com ele, o 990000012 será **Incluído** no bloco 7.

---

## Bloco 6 — Processar e Pendências (1ª rodada)

| # | Ação | Esperado | ✅/❌ |
|---|---|---|---|
| 6.1 | **Processar** → **Processar agora** (pode levar ~1 min) | **Incluídos 8** (inclui o 990000012 do bloco 5), **Excluídos (não significativos) 1** (990000007), **Pendentes 2**, e o aviso "Há programas pendentes". *(Se o bloco 5 não foi feito, Incluídos = 7.)* | |
| 6.2 | Prévia dos rótulos | 990000007 (excluído), 990000009/010 (pendentes) e 990000011 (descartado) **não** aparecem | |
| 6.3 | **Pendências** | **2 abertas**: 990000009 (concordância 55,3% < 80%) e 990000010 (71,5% < 80%) | |
| 6.4 | No 990000010, clicar **Seguir sem reenvio (exceção)** com a justificativa **vazia** | Recusado: justificativa obrigatória | |
| 6.5 | No 990000010, justificativa "Teste: divergência conhecida" → **Seguir sem reenvio (exceção)** | "Resolução registrada…"; vai para **Já resolvidas** com status *excecao* | |
| 6.6 | No 990000009, **Reabrir para resposta conjunta** | Vai para **Já resolvidas**; em **Andamento**, o 990000009 aparece com **reaberto = sim** | |

### Resposta conjunta do 990000009

| # | Ação | Esperado | ✅/❌ |
|---|---|---|---|
| 6.7 | Abrir o link do **Gestor 09** (janela anônima) | Aviso de que o programa **990000009 foi reaberto** para resposta conjunta | |
| 6.8 | Responder e **Enviar**: **ODS 6 = Alta**, **ODS 15 = Média**, **ODS 14 = Baixa**, demais = **Não se Aplica** | Enviado. Em **Andamento**, o 990000009 deixa de aparecer como *reaberto*; Gestor 09 = **enviado** e Gestor 10 = **não iniciado** (a resposta conjunta substitui as duas anteriores — anote se isso confundir; dá para mostrar "coberto pela conjunta") | |

---

## Bloco 7 — Processar de novo (2ª rodada)

| # | Ação | Esperado | ✅/❌ |
|---|---|---|---|
| 7.1 | **Processar** → **Processar de novo** | **Incluídos 10**, **Excluídos 1**, **Pendentes 0** | |
| 7.2 | **Pendências** | "Nenhuma pendência no último processamento" (as anteriores em *Já resolvidas* não aparecem mais como abertas) | |
| 7.3 | Página **Processar** depois de sair e voltar | Mostra "Último processamento: nº 2 … 10 incluído(s), 1 excluído(s), 0 pendente(s)" | |

---

## Bloco 8 — Revisão, agregação e publicação

Página **Revisão e publicação**.

| # | Ação | Esperado | ✅/❌ |
|---|---|---|---|
| 8.1 | Método **Rótulos dos filhos (padrão)** → **Calcular / recalcular agregação** | **7 níveis**: DEP1, DEP2, STA1, DTA, AREB1, DTB e a organização | |
| 8.2 | *Revisar rótulos de programas* → **990000001**, ODS 7 | Automático **Baixa** (o gestor marcou Alta no ODS 7; o app sinaliza "rótulo abaixo do escore médio") | |
| 8.3 | Mudar o novo rótulo para **Alta** **sem** justificativa → **Salvar** | Recusado: justificativa obrigatória | |
| 8.4 | Mesmo, com justificativa "Teste de revisão manual" → **Salvar** | Salvo; coluna *automático* continua **Baixa**, *atual* vira **Alta** | |
| 8.5 | *Revisar rótulos agregados*: escolher **DEP1**, revisar um ODS com justificativa | Salvo; o automático é preservado | |
| 8.6 | Recalcular a agregação | As revisões do 8.5 **continuam** | |
| 8.7 | **Avançar o ciclo até 'Em revisão'** | Ciclo em **Em revisão** | |
| 8.8 | Marcar "Confirmo a publicação do processamento nº 2" → **Publicar** | "Resultados publicados."; ciclo **Publicado** | |

---

## Bloco 9 — Painel e visibilidade por perfil

| # | Ação | Esperado | ✅/❌ |
|---|---|---|---|
| 9.1 | Admin → **Painel de resultados** | Abas **Níveis, Programas, Orçamento, Exportar**; contadores 10 / 1 / 0 | |
| 9.2 | Aba **Níveis**: trocar entre os níveis (Diretoria, Superintendência, Departamento, Área, Organização) | Mapa de calor ODS × unidade; DEP1 mostra a revisão do 8.5 | |
| 9.3 | Aba **Orçamento** | Valores dos programas aderentes por ODS e rótulo (orçamentos de 60 mil a 850 mil) | |
| 9.4 | Entrar como **leitor** | Vê o painel publicado (sem a aba Exportar) | |
| 9.5 | Entrar como **gerência** | Vê o painel **com** a aba Exportar | |
| 9.6 | Link do **Gestor 01** | Só a aba **Programas**, só com **990000001** e **990000006** | |

---

## Bloco 10 — Exportações e relatório

Admin → **Painel de resultados** → **Exportar**.

| # | Ação | Esperado | ✅/❌ |
|---|---|---|---|
| 10.1 | Deixar **Anonimizar gestores (LGPD)** marcado → **Preparar arquivos** | Botões: Relatório técnico (Word), Relatório técnico (PDF), Excel, CSV (zip), Power BI 2023/2024 (zip) | |
| 10.2 | Baixar e abrir o **Word** e o **PDF** | Relatório com método, parâmetros, resultados e gráficos; **nenhum** "Gestor Teste NN" aparece | |
| 10.3 | Abrir o **Excel** | Programas e rótulos (com a revisão do 8.4), situação de cada programa (990000007 excluído); gestores anonimizados | |
| 10.4 | Abrir o zip do **Power BI** | Mesmas colunas dos CSVs publicados em 2023/2024 | |
| 10.5 | Desmarcar a anonimização → Preparar → baixar o Excel | Agora os nomes "Gestor Teste NN" aparecem | |

---

## Bloco 11 — Backup e restauração (no ambiente de teste)

| # | Ação | Esperado | ✅/❌ |
|---|---|---|---|
| # | Ação | Esperado | ✅/❌ |
|---|---|---|---|
| 11.1 | Fazer o backup (comando A abaixo) | Arquivo novo `ods_AAAA-MM-DD_HHMMSS.db` em `backups/teste/` | |
| 11.2 | No app de teste, criar um usuário "Apagar Depois" (perfil leitor) | Criado | |
| 11.3 | Restaurar o backup do 11.1 (comandos B abaixo, trocando ARQUIVO pelo nome do 11.1) | O app volta; "Apagar Depois" **sumiu**; o ciclo 2025 publicado continua lá | |

Comando A — backup:

```bash
docker compose -p ods-teste -f docker-compose.teste.yml exec app ods banco backup /app/backups
```

Comandos B — restaurar (um de cada vez):

```bash
docker compose -p ods-teste -f docker-compose.teste.yml down
```

```bash
docker compose -p ods-teste -f docker-compose.teste.yml run --rm -v "$PWD/backups/teste:/origem:ro" app sh -c "rm -f /app/dados/ods.db-wal /app/dados/ods.db-shm && cp /origem/ARQUIVO.db /app/dados/ods.db"
```

```bash
docker compose -p ods-teste -f docker-compose.teste.yml up -d
```

---

## Bloco 12 — App real (só leitura, porta 8501)

No app **real** (<http://localhost:8501>), **sem alterar nada**:

| # | Ação | Esperado | ✅/❌ |
|---|---|---|---|
| 12.1 | **Ciclos e cadastros** | Tabela com 2023, 2024 (histórico) e 2026 | |
| 12.2 | Ciclo **2024** → **Processar** | "Último processamento … (reprocessamento histórico)" | |
| 12.3 | Ciclo 2024 → **Painel de resultados** | Abre com o aviso **Prévia (não publicada)** — 2024 ainda não foi publicado no app | |
| 12.4 | Ciclo **2023** → **Pendências** | Abre **sem erro**; mostra as pendências do export oficial | |

---

## Bloco 13 — Correções de 07/12/2026 (reteste)

Antes, atualize os dois apps: rode `docker compose up -d --build`, que reconstrói a imagem
e reinicia o app real. Depois reinicie o de teste:

```bash
docker compose -p ods-teste -f docker-compose.teste.yml up -d --force-recreate
```

| # | Ação | Esperado | ✅/❌ |
|---|---|---|---|
| 13.1 | Link do Gestor 04: abrir o 990000004, trocar para o 990000012, voltar para o 990000004 | As respostas continuam na tela e a barra mostra o número certo (erro 1 corrigido) | |
| 13.2 | App real, ciclo 2024 → **Painel → Programas** | Nomes longos cortados com "…" e o nome completo ao passar o mouse; o gráfico não fica espremido | |
| 13.3 | Ambiente de teste → **Ciclos e cadastros** → ciclo 2025 → **Excluir o ciclo 2025**, digitando **2024** | Recusado: "digite o ano do ciclo (2025)" | |
| 13.4 | Mesmo, digitando 2025 **sem** justificativa | Recusado: ciclo publicado exige justificativa | |
| 13.5 | Com justificativa e ano 2025 | "Ciclo 2025 excluído. Backup: ods_….db"; o arquivo aparece em `backups/teste/` | |
| 13.6 | (opcional) Restaurar esse backup (bloco 11, comandos B) | O ciclo 2025 volta inteiro | |

---

## Ao terminar

- Parar o ambiente de teste (os dados de teste ficam guardados para outro dia):

  ```bash
  docker compose -p ods-teste -f docker-compose.teste.yml down
  ```

- Ou apagar **tudo** do teste para recomeçar do zero (só o banco **de teste**; o real não é
  afetado):

  ```bash
  docker compose -p ods-teste -f docker-compose.teste.yml down -v
  ```

- Anote os ❌ com prints e me mostre: corrijo, e o item vira um teste automático.
