# Especificação — App de Aderência de Programas aos ODS

**Versão:** 0.2 (pendências resolvidas; versão pública, sem códigos de programas) · **Data:** 04/12/2026 · **Responsável:** Dirceu de Menezes Machado Júnior
**Base metodológica:** TCC "Machine learning não supervisionado na análise da aderência de variáveis qualitativas em programas socioambientais" (USP/ESALQ, 2025) e Relatório de Execução ODS (Itaipu, ciclos 2023 e 2024).

---

## 1. Objetivo

Transformar a metodologia de avaliação de aderência de programas e ações aos Objetivos de Desenvolvimento Sustentável — hoje executada manualmente (formulário Cognito → planilhas → scripts Python/R → Postgres → Power BI) — em um **aplicativo web instalável, gratuito e de código aberto (AGPL v3)**, que qualquer empresa ou instituição possa usar para:

1. cadastrar o ciclo anual (estrutura organizacional, programas, gestores, orçamentos);
2. coletar as respostas dos gestores pelo próprio app;
3. processar automaticamente limpeza, concordância, significância, análise de correspondência (ANACOR) e clusterização;
4. permitir revisão final pelo administrador, com trilha de auditoria;
5. agregar resultados em todos os níveis da hierarquia;
6. gerar relatórios, painéis e exportações.

## 2. Contexto e premissas

- Metodologia aplicada na Itaipu em 2023 e 2024 (Diretoria de Coordenação; Responsabilidade Social em 2023/2024) e apresentada em congresso em out/2026; outras empresas solicitaram a metodologia.
- Desenvolvimento original financiado pela empresa (curso). Intenção: distribuição gratuita sob AGPL v3 (ver §14).
- Mantenedor inicial: Dirceu. Por isso a documentação técnica é entregável obrigatório.
- Programas e gestores mudam a cada ano → tudo é cadastro por ciclo, nada fixo em código.

## 3. Perfis de usuário

| Perfil | Permissões |
|---|---|
| **Administrador** | Configura o app e a organização; cadastra ciclos, estrutura, programas, gestores, orçamentos e critérios; abre/fecha coleta; importa Excel; resolve pendências; processa; revisa rótulos (com justificativa); publica resultados; gera relatórios; gerencia usuários. |
| **Gerência** | Visualiza resultados consolidados e por área, andamento do ciclo (quem respondeu, pendências). Sem edição. |
| **Gestor** | Responde o questionário somente dos programas atribuídos a ele; vê seus próprios resultados publicados. |
| **Leitor** | Vê somente resultados publicados (pode ser anonimizado). |

## 4. Fluxo de um ciclo

```
[1 Configurar ciclo] → [2 Cadastrar estrutura/programas/gestores/orçamento]
 → [3 Abrir coleta: links/usuários] → [4 Gestores respondem (editável até o prazo)]
 → [5 Fechar coleta] → [6 Validação e limpeza] → [7 Concordância (multi-respondentes)]
   ├─ concordância baixa → lista de pendências → reabertura para resposta conjunta → volta a 6
 → [8 Significância (qui² Monte Carlo)] → não significativos: excluídos + aviso ao gestor (pode reresponder no prazo)
 → [9 ANACOR + clusterização + rótulo automático] → [10 Revisão do administrador]
 → [11 Agregação por nível] → [12 Publicação] → [13 Relatórios, painel, exportações]
```

Estados do ciclo: `rascunho → coleta_aberta → coleta_fechada → em_processamento → em_revisão → publicado → arquivado`. Cada transição registrada no log de auditoria.

## 5. Base de referência: metas e indicadores (ODS Brasil)

- **Fonte oficial:** Plataforma ODS Brasil (IBGE), https://odsbrasil.gov.br/objetivo/objetivo?n=1 … n=18.
- Estrutura observada na plataforma, por objetivo:
  - meta global (ex.: `1.2`) e **meta nacional adaptada** (ex.: `1.2N`, às vezes marcada "igual ao global");
  - indicadores globais (ex.: `1.2.1`) e indicadores substitutos/nacionais (ex.: `P1.1.1`).
- **Regra do app:** o texto exibido ao gestor é a **meta nacional (N)**; o código da meta global é mantido como chave, para comparabilidade entre ciclos e com o histórico 2023/2024. Metas nacionais sem equivalente global também entram. Os indicadores (globais e nacionais) alimentam os critérios de "Alta".
- **ODS 18 incluído** (Igualdade étnico-racial). Nos ciclos 2023/2024 reprocessados, o ODS 18 aparece como "não avaliado" (não como "Não aderente") para não distorcer a série histórica.
- A base de referência é uma **tabela versionada** (versão + data de extração), importável/atualizável pelo administrador a partir de arquivo (XLSX/CSV) — o app não depende de acesso à internet.

### 5.1 Critérios por nível (texto de apoio ao gestor)

- Cada meta tem texto de apoio para **Alta, Média, Baixa e Não se Aplica**, **editável por organização** e versionado por ciclo.
- **Padrão de fábrica = textos do formulário Itaipu 2024**: Alta específico por meta (citando o indicador ODS Brasil); Média, Baixa e Não se Aplica genéricos (idênticos nas 169 metas).
- Correções a aplicar no padrão:
  - meta 1.4: cabeçalho com o texto da 1.3 concatenado;
  - propor textos distintos para os pares com Alta idêntico: 4.a/4.b, 8.4/12.2, 15.7/15.c, 17.9/17.10;
  - meta 11.c: incluir referência ao indicador;
  - links: apontar para a página do objetivo correspondente (hoje todos apontam para o mesmo endereço).
- Recomendação metodológica (opcional por organização): critérios específicos por meta também para **Média**, para reduzir a confusão Média×Baixa observada nos clusters e na concordância.

## 6. Requisitos funcionais

### 6.1 Cadastros (por ciclo)
- **Organização** (nome, logotipo, idioma padrão).
- **Estrutura hierárquica livre** (árvore de N níveis, ex.: Diretoria → Superintendência → Departamento → Divisão), versionada por ciclo; permite várias diretorias no mesmo ciclo.
- **Programas/ações**: código, nome, unidade gestora, **gestor efetivo**, gestores adicionais (respondentes), orçamento executado oficial (USD ou moeda configurável), ano de execução, ativo/inativo.
- **Gestores/usuários**: nome padronizado, e-mail, perfil.
- Cópia de um ciclo para o seguinte (estrutura, programas e gestores) para edição.
- Importação/exportação dos cadastros em Excel (modelo gerado pelo app).

### 6.2 Coleta
- Questionário gerado a partir do cadastro e da base de referência: identificação pré-preenchida (programa escolhido de lista; sem digitação de código), 1 página por ODS, meta nacional + critérios do nível selecionado exibidos dinamicamente.
- Salvamento parcial e edição até o prazo; **vale sempre o envio mais recente** (histórico preservado).
- Confirmação antes de enviar resposta 100% "Não se Aplica".
- Status de preenchimento por programa/gestor visível ao administrador e à gerência.
- **Alternativa: importação de Excel** no modelo padrão gerado pelo app (não há formato Cognito). O app valida estrutura (colunas, códigos de meta, domínio de respostas) e recusa arquivos fora do padrão, com relatório de erros.
- Importador opcional de histórico (exports antigos do Cognito da Itaipu) apenas para migração/reprocessamento de 2023–2024.

### 6.3 Validação e limpeza (automática, com log)
| Regra | Ação |
|---|---|
| Domínio de respostas fora de {Alta, Média, Baixa, Não se Aplica} (inclui espaços/caixa) | normaliza; se irreconhecível → pendência |
| Mesmo gestor, mesmo programa, vários envios | usa o mais recente |
| Resposta 100% "Não se Aplica" | descarta, com alerta |
| Resposta sem nenhum "Não se Aplica" | alerta para revisão, sem bloquear |
| Programa sem código válido (importação) | bloqueia → pendência |
| Nome de gestor fora do padrão | padroniza pelo cadastro |
| Orçamento informado ≠ orçamento oficial | alerta; usa o oficial |

### 6.4 Concordância (programas com 2+ respondentes)
- Métrica de decisão: **concordância absoluta (% de metas com a mesma resposta)**, calculada **por par** de respondentes.
- Corte padrão **80%**, configurável por organização.
- **Regra:** todos os pares ≥ corte → usa a resposta do **gestor efetivo**; qualquer par < corte → **pendência de reenvio**: o programa é reaberto para resposta conjunta dos gestores (o app gera o aviso; o administrador envia pelo e-mail corporativo).
- A resposta conjunta substitui as anteriores (histórico preservado).
- **Exceção** (seguir sem reenvio) permitida apenas ao administrador, com justificativa obrigatória (auditada).
- Métricas informativas no relatório: Kappa de Cohen, Kappa ponderado, Fleiss (3+), Gwet AC1.

### 6.5 Significância
- Teste qui-quadrado de independência ODS × resposta para cada resposta válida; **p-valor por Monte Carlo** (semente fixa, nº de simulações configurável, padrão 10.000); valor assintótico também registrado.
- Nível de significância **α = 0,05**.
- p ≥ 0,05 → programa **excluído** do resultado do ciclo e gestor avisado (pode reresponder enquanto a coleta estiver aberta).
- Respostas com uma única categoria (sem variação) → não testáveis → tratadas como não significativas, com alerta.

### 6.6 ANACOR e classificação automática (por programa)
1. Tabela de contingência ODS (18 linhas; 17 nos ciclos históricos) × categorias (até 4 colunas). Opção configurável: **proporções por ODS** (padrão) ou contagens (método original).
2. Análise de correspondência simples; coordenadas das 2 primeiras dimensões de linhas e colunas.
3. Clusterização hierárquica **Ward** sobre as coordenadas + **consolidação k-means** (equivalente ao `HCPC` do FactoMineR — reproduzir o pré-processamento interno do HCPC e validar contra o R).
4. **k automático** entre 3 e 5 por critério objetivo (gap statistic ou silhueta, configurável); k escolhido registrado.
5. **Rótulo:** cada ODS recebe a categoria presente no seu cluster. Cluster com 2+ categorias → desempate pela maior frequência da categoria no programa (critério do relatório). Cluster sem categoria → categoria de centróide mais próximo.
6. Caso de **uma só dimensão** (≤ 2 categorias respondidas): rótulo direto pela categoria associada na dimensão única (regra explícita, sem cluster).
7. "Não se Aplica" no resultado é rotulado **"Não aderente"**.
8. Validação paralela (não decisória): **escore ordinal** por ODS (Alta=3…NA=0; média e máximo) para comparação e alertas de divergência.
9. Artefatos salvos: tabela de contingência, resíduos padronizados ajustados, autovalores/inércia, coordenadas, dendrograma, mapa perceptual, composição dos clusters.

### 6.7 Revisão final
- Administrador pode alterar o rótulo de qualquer ODS de qualquer programa ou agregado, com **justificativa obrigatória**; valor automático e revisado ficam ambos guardados.

### 6.8 Agregação
- Níveis: todos os da hierarquia cadastrada (programa → … → organização).
- **Método padrão (continuidade com 2023/2024):** tabela de contingência do nível = contagem dos rótulos dos filhos por ODS → ANACOR + clusterização (mesmo procedimento do §6.6).
- **Método alternativo (configurável):** agregação direta das respostas dos programas.
- **Visão complementar ponderada por orçamento.**

### 6.9 Saídas
- **Painel no app** (por perfil): resultados por programa/área/diretoria, treemaps, mapa ODS × nível, orçamento × ODS, status do ciclo.
- **Relatório técnico em Word** (modelo do Relatório de Execução), com mapas perceptuais e dendrogramas, + PDF.
- **Exportações:** Excel e CSV dos resultados; conexão direta ao banco para Power BI (modelo .pbix opcional, compatível com o esquema atual `ods programas`, `ods areas`, `ods diretorias`).
- **Opção de anonimização** de gestores (LGPD) nas saídas.
- Série histórica: resultados de ciclos anteriores comparáveis.

### 6.10 Reprocessamento histórico (Itaipu)
- Reprocessar 2023 e 2024 com as regras padronizadas, guardando também o resultado originalmente publicado.

## 7. Requisitos não funcionais

### 7.1 Arquitetura
- **Python 3.11+.**
- Núcleo metodológico em pacote independente (`ods_core`) sem dependência de interface — testável e reutilizável por linha de comando.
- Interface web: **Streamlit** (v1), atrás de proxy reverso com HTTPS.
- Linha de comando (CLI) para processamento em lote.
- Persistência via **SQLAlchemy + Alembic** (migrações); **SQLite (padrão, modo WAL)** ou **PostgreSQL (opcional)** por configuração.
- Bibliotecas de referência: pandas, numpy, scipy, statsmodels, scikit-learn, prince (ou implementação própria de CA validada), matplotlib/plotly, python-docx, openpyxl.
- **Empacotamento em Docker** (docker-compose com app + opcional Postgres); guia de instalação para iniciantes.
- **Internacionalização:** pt-BR padrão; estrutura pronta para inglês (arquivos de tradução).

### 7.2 Segurança (padrão empresarial)
- Autenticação própria: usuário e senha geridos pelo administrador; senhas com hash **Argon2/bcrypt**; política mínima de senha; bloqueio após tentativas falhas; expiração de sessão.
- **Link individual de acesso para gestores**: token aleatório, uso restrito aos programas do gestor, validade até o prazo do ciclo, revogável.
- **O app não envia e-mails.** Gera a lista de links/avisos (por gestor, copiável e exportável em Excel) para o administrador enviar pelo e-mail corporativo próprio. Avisos de pendência, reabertura e exclusão aparecem também na tela do gestor ao acessar o link.
- SSO corporativo (OIDC: Microsoft/Google) previsto como extensão futura.
- Autorização por perfil em todas as telas e consultas (checagem no servidor).
- **Trilha de auditoria** imutável: login, cadastros, envios, exceções, revisões, processamentos, publicações.
- Segredos por variáveis de ambiente; nenhum dado enviado para fora da instalação; app funciona sem internet.
- Backup: rotina documentada (cópia do arquivo SQLite / dump Postgres).
- Qualidade de código: dependências fixadas, `pip-audit`, `bandit`, lint e testes em CI.
- LGPD: dados pessoais mínimos (nome, e-mail), anonimização nas saídas, exclusão de usuário sob solicitação.

### 7.3 Reprodutibilidade
- Sementes fixas; parâmetros metodológicos versionados por ciclo e gravados junto com cada resultado (versão do app, versão da base de referência, parâmetros).

## 8. Modelo de dados (resumo)

`organizacao` · `usuario` (perfil, hash, status) · `ciclo` (ano, estado, parâmetros JSON, versão_referência) · `unidade` (árvore: id, pai, nível, sigla, nome, ciclo) · `programa` (código, nome, unidade, gestor_efetivo, orçamento_oficial, ciclo) · `programa_gestor` (respondentes) · `ref_objetivo` · `ref_meta` (código_global, código_nacional, texto_global, texto_nacional, versão) · `ref_indicador` (código, nome, meta, tipo global/nacional) · `criterio_nivel` (meta, nível, texto, organização, versão) · `link_acesso` (token hash, gestor, validade) · `resposta` (programa, gestor, enviado_em, origem app/excel, status) · `resposta_item` (resposta, meta, nível) · `pendencia` (tipo, programa, detalhe, status, resolução) · `concordancia` (programa, par, %, kappas) · `significancia` (resposta, qui², p_assint, p_mc) · `resultado_programa` (ciclo, programa, ODS, rótulo_auto, rótulo_final, justificativa) · `resultado_unidade` (ciclo, unidade, ODS, rótulo, método) · `artefato` (gráficos/tabelas por processamento) · `auditoria`.

## 9. Testes e validação

1. **Regressão 2024 (significância):** sobre o export bruto 2024 (93 respostas), reproduzir a exclusão dos 14 programas não significativos e a inclusão dos 69 publicados.
2. **Paridade R × Python:** para uma amostra de programas 2023/2024, ANACOR (coordenadas e inércia) e clusterização (HCPC) devem coincidir com as saídas dos scripts R originais.
3. **Comparação de rótulos:** classificação automática × rótulos publicados 2023/2024 (relatório de divergências; esperado < 100% por haver decisões manuais nos ciclos originais).
4. **Comparação de métodos:** ANACOR+cluster × escore ordinal nos dados 2024 (relatório para decisão).
5. Testes unitários de cada regra de limpeza, concordância (2 e 3+ respondentes), desempates e casos de uma dimensão.
6. Testes de permissão por perfil e de expiração de links.

## 10. Dados de demonstração
- Dados reais 2023/2024 **anonimizados**: sem nomes de gestores, códigos/nomes de programas substituídos, orçamentos substituídos por valores sintéticos. Respostas mantidas para preservar o comportamento estatístico.

## 11. Documentação (entregáveis)
1. **Manual do usuário** (por perfil).
2. **Guia de instalação** (Docker para iniciantes; SQLite e Postgres; backup).
3. **Guia do desenvolvedor** (arquitetura, como alterar a metodologia/parâmetros, como atualizar a base ODS Brasil, como rodar testes, como contribuir).
4. **Nota metodológica** (versão pública do método, com referências ao TCC).

## 12. Fases de implementação (no Claude Code)

| Fase | Entrega |
|---|---|
| 0 | Repositório Git, estrutura do projeto, Docker básico, CI (guiado passo a passo) |
| 1 | `ods_core`: leitura do export 2024, limpeza, concordância, significância + testes de regressão |
| 2 | ANACOR + clusterização + rótulo automático; paridade com R; comparação com escore ordinal |
| 3 | Banco (SQLAlchemy/Alembic), cadastros, base de referência ODS Brasil e critérios |
| 4 | Interface: autenticação, perfis, coleta, importação Excel, pendências |
| 5 | Agregação, revisão, painel, relatórios Word/PDF, exportações |
| 6 | Reprocessamento 2023/2024, dados de demonstração anonimizados, documentação, empacotamento e publicação AGPL |

## 13. Achados nos dados atuais (insumo para regras e testes)

- Rótulos inconsistentes nas planilhas: "Não aderente"/"Não Aderente"/"Baixa ".
- Export 2024: envios duplicados do mesmo gestor (3 programas); resposta 100% "Não se Aplica" (1 programa); orçamento claramente fora do padrão (1 programa); orçamento 0 com código truncado (1 programa); programa identificado por número de contrato; nomes em caixa alta; erro de digitação em nome.
- Programas multirrespondentes 2024 cuja publicação diverge da regra padronizada: 4 programas (padronização daqui em diante).
- Scripts originais: corte p ≤ 0,051 no R (padronizado em 0,05); escolha manual de programa, k e rótulos; `filter(clust != 1)` assume semântica do cluster 1; concordância de 3 avaliadores calculada como unanimidade (`irr::agree`) — divergente do relatório (média de pares) — padronizado para "todos os pares ≥ corte".
- Qui-quadrado: ~80% das células com frequência esperada < 5; Monte Carlo altera a decisão em 1 de 92 respostas (2024).
- Formulário: apenas o critério "Alta" é específico por meta.

## 14. Licença e governança
- Código: **GNU AGPL v3**. Documentação e nota metodológica: **CC BY-SA 4.0**.
- Observação: licenças livres não proíbem venda; a AGPL obriga quem distribuir ou oferecer como serviço uma versão modificada a liberar o código-fonte sob a mesma licença, tornando a revenda fechada inviável.
- Decisão do responsável: a publicação **não depende** de autorização jurídica prévia. Registro de risco: pela Lei 9.609/98, art. 4º, software desenvolvido no vínculo de trabalho pode pertencer ao empregador; recomenda-se manter a chefia ciente da liberação.

## 15. Registro de decisões

| # | Decisão |
|---|---|
| 1 | Importação de Excel valida estrutura e recusa fora do padrão |
| 2 | Várias diretorias por ciclo; hierarquia livre |
| 3–5 | Cadastros por ciclo no app (programas, gestor efetivo, hierarquia, orçamento oficial) |
| 6 | Envio mais recente prevalece |
| 7 | 100% "Não se Aplica" → descarte com alerta |
| 8 | Sem "Não se Aplica" → alerta sem bloqueio |
| 9 | Coleta no app elimina digitação de código; importação bloqueia código inválido |
| 10 | Nomes padronizados pelo cadastro |
| 11 | Concordância absoluta, corte 80% (configurável); kappas informativos |
| 12 | 3+ respondentes: todos os pares ≥ corte |
| 13–14 | Concordância baixa → pendência → resposta conjunta substitui anteriores |
| 15 | Exceção com justificativa só pelo administrador |
| 16 | p-valor Monte Carlo, semente fixa |
| 17 | Não significativo → excluído, gestor avisado |
| 18–22 | ANACOR + cluster automático; escore ordinal como validação; proporções; desempates; rótulo "Não aderente" |
| 23–25 | Agregação padrão pelos rótulos dos filhos (alternativa: respostas); ponderação por orçamento complementar; todos os níveis |
| 26, 47 | Painel próprio; Power BI opcional; exportação Excel/CSV |
| 27–28 | Relatório Word/PDF; reprocessar 2023/2024 guardando original |
| 30, 36 | App web + CLI, Docker (com guia para iniciante) |
| 31 | Sem restrições de tecnologia |
| 32 | Anonimização opcional (LGPD) |
| 33 | Mantenedor: Dirceu; documentação completa como entregável |
| 34, 40 | Metas e indicadores com base na ODS Brasil (metas nacionais), versionados; critérios editáveis por organização |
| 35, 49 | Corrigir meta 1.4; propor textos para metas com Alta duplicado |
| 37 | Coleta no app; alternativa Excel em modelo próprio (sem Cognito) |
| 38 | Licença AGPL v3 (código) e CC BY-SA 4.0 (documentação) |
| 39 | Português padrão; preparado para inglês |
| 41 | Perfis: Administrador, Gerência, Gestor, Leitor |
| 42 | Demonstração com dados reais anonimizados |
| 43 | SQLite padrão; PostgreSQL opcional |
| 44 | Critérios por meta e nível editáveis; padrão = textos Itaipu |
| 45 | α = 0,05 |
| 46 | Revisão final do rótulo permitida, com justificativa |
| 48 | Login/senha próprios + link individual para gestores; SSO como extensão futura |

## 16. Pendências resolvidas (v0.2)

| # | Decisão |
|---|---|
| P1 | ODS 18 incluído; ciclos históricos com ODS 18 "não avaliado" |
| P2 | Texto exibido = meta nacional (N); metas só nacionais entram |
| P3 | Sem SMTP: links e avisos enviados pelo administrador via e-mail corporativo; app gera a lista |
| P4 | Publicação não condicionada à autorização jurídica (risco registrado em §14) |

**Próxima ação:** extração da base de referência ODS Brasil (18 objetivos: metas N + indicadores) e dos critérios "Alta" do formulário 2024 → tabelas iniciais; início da fase 0 no Claude Code.
