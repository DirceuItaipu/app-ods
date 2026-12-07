# Manual do usuário

> Documentação licenciada sob [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.pt-br).

O app avalia o quanto cada programa ou ação da organização adere às metas dos 18 Objetivos de
Desenvolvimento Sustentável (ODS), segundo as metas nacionais da Plataforma ODS Brasil.

| Perfil | O que faz |
|---|---|
| **Administrador** | configura o ciclo, cadastra estrutura, programas e gestores, abre e fecha a coleta, importa respostas, processa, resolve pendências, revisa, publica e gera relatórios |
| **Gerência** | acompanha o andamento da coleta e vê os resultados publicados; não edita |
| **Gestor** | responde o questionário dos próprios programas e vê os próprios resultados publicados |
| **Leitor** | vê apenas os resultados publicados |

A sessão expira após 30 minutos sem uso. Atualizar a página (F5) também desconecta.

---

## Gestor

### Entrar
Use o **link individual** recebido por e-mail do administrador. Ele vale até o prazo da coleta
e dá acesso somente aos seus programas. Não encaminhe o link.

### Responder
1. Escolha o **programa** (se você responde por mais de um).
2. Para cada ODS (uma aba por objetivo), leia a meta e escolha o nível de aderência:
   **Alta, Média, Baixa ou Não se Aplica**. Ao escolher, aparece o **critério** daquele nível —
   use-o como guia.
3. **Salvar rascunho** guarda o que já respondeu; você pode voltar depois pelo mesmo link.
4. **Enviar respostas** fica disponível quando todas as metas estão respondidas. Você pode
   reenviar até o prazo: **vale sempre o último envio**.
5. Se todas as respostas forem "Não se Aplica", o app pede confirmação: essa resposta é
   descartada do resultado.

### Avisos
No topo do questionário podem aparecer:
- **Programa reaberto**: as respostas dos gestores do mesmo programa divergiram; combinem e
  enviem **uma resposta conjunta** (ela substitui as anteriores);
- **Resposta não significativa**: o teste estatístico não encontrou associação entre ODS e
  respostas; revise e reenvie enquanto a coleta estiver aberta.

### Resultados
Depois da publicação, o **Painel de resultados** mostra a aderência dos seus programas por ODS,
o mapa perceptual e o dendrograma.

---

## Administrador

### Fluxo de um ciclo
`Rascunho → Coleta aberta → Coleta fechada → Em processamento → Em revisão → Publicado → Arquivado`

1. **Ciclos e cadastros** → *Novo ciclo* (ano, prazo; opcionalmente copiando estrutura,
   programas e gestores de um ciclo anterior). A base ODS Brasil e os critérios padrão são
   carregados automaticamente.
2. **Cadastro em Excel**: baixe o modelo, preencha as abas *unidades* (estrutura livre: diretoria,
   superintendência, departamento…), *gestores* e *programas* (código, nome, unidade, gestor
   efetivo, respondentes, orçamento oficial) e envie. Arquivos fora do padrão são recusados
   **sem gravar nada**, com a lista de erros.
3. Passe o ciclo para **Coleta aberta**.
4. **Links dos gestores** → gere a lista e envie cada link pelo e-mail corporativo (o app não
   envia e-mails). Gerar de novo invalida os links anteriores.
5. Acompanhe em **Andamento**. Alternativa à coleta on-line: **Importar respostas** pelo modelo
   Excel do app.
6. Feche a coleta e use **Processar**: limpeza, concordância, significância (qui-quadrado com
   Monte Carlo), análise de correspondência e clusterização.
7. **Pendências**: códigos inválidos (associe ao programa correto), concordância baixa (reabra
   para resposta conjunta ou registre exceção **com justificativa**), gestor efetivo ausente
   (ajuste o cadastro). Processe de novo.
8. **Revisão e publicação**: calcule a agregação (por unidade até a organização), revise rótulos
   quando necessário (**justificativa obrigatória**; o valor automático é preservado) e publique.
9. **Painel de resultados → Exportar**: relatório técnico (Word e PDF), Excel, CSV e o formato
   do Power BI usado em 2023/2024. Gestores anonimizados por padrão (LGPD).

### Atualizar o painel do Power BI

O app **não gera o arquivo `.pbix`**: esse é um formato fechado da Microsoft, que só o Power BI
Desktop cria com segurança. O app gera os **dados** no mesmo formato dos CSVs usados em
2023/2024, e o seu `.pbix` passa a ler os dados novos:

1. **Painel de resultados → Exportar → Preparar arquivos → Power BI — formato 2023/2024 (zip)**.
   Descompacte o zip numa pasta fixa (ex.: `Documentos\ODS\2025\`). Ele contém
   `ods_programas.csv` e um CSV por nível da estrutura (ex.: `ods_diretoria.csv`), separados
   por **ponto e vírgula**, em UTF-8.
2. Abra o `.pbix` no Power BI Desktop → **Página Inicial → Transformar dados → Configurações da
   fonte de dados**.
3. Selecione cada CSV antigo → **Alterar Fonte… → Procurar** → escolha o CSV novo de mesmo nome
   → **OK** → **Fechar**.
4. **Página Inicial → Atualizar**. Salve o `.pbix` com outro nome (ex.: `ODS_2025.pbix`).

Para mostrar **vários anos** juntos: cada CSV traz a coluna `Ano`. No editor do Power Query,
importe os CSVs de cada ano e use **Página Inicial → Acrescentar consultas** para empilhá-los;
os gráficos podem então filtrar por `Ano`.

### Excluir um ciclo

**Ciclos e cadastros** → (escolha o ciclo na barra lateral) → **Excluir o ciclo AAAA**, no fim
da página. Apaga o ciclo e tudo o que pertence a ele (programas, unidades, respostas,
processamentos, revisões, links); usuários e a base ODS ficam. Para confirmar, digite o ano.
Ciclos **publicados** exigem justificativa. Antes de apagar, o app grava um **backup** do banco
na pasta `backups/` (para desfazer, restaure esse arquivo como no guia de instalação), e a
exclusão fica registrada na trilha de auditoria.

### Usuários
Em **Usuários**, crie contas de gerência e leitor com senha inicial, altere perfis, desative
contas ou redefina senhas. Gestores normalmente entram pelo link e não precisam de senha.

### Ciclos antigos
Os ciclos 2023/2024 do formulário Cognito podem ser reprocessados com as regras atuais,
guardando o resultado publicado na época para comparação:

```bash
docker compose exec app ods historico reprocessar 2024 --respostas EXPORT.xlsx \
    --programas programas.csv --areas areas.csv --diretorias diretorias.csv
```

### Segurança e auditoria
Toda ação relevante (login, cadastros, envios, exceções, revisões, processamentos, publicações,
exportações) fica na trilha de auditoria, que o próprio banco impede de alterar ou apagar.

---

## Gerência e leitor
- **Andamento** (gerência): quem respondeu, quem está em rascunho e quem não começou.
- **Painel de resultados**: aderência por nível da estrutura (organização, diretorias, áreas…),
  por programa e a visão ponderada por orçamento — somente do que foi publicado.
