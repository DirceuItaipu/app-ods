# Publicação do repositório (AGPL v3)

> Roteiro do mantenedor para tornar o repositório público. Decisão registrada na
> especificação (§14): a publicação não depende de autorização jurídica prévia; recomenda-se
> manter a chefia ciente.

## Antes de publicar

1. **Varredura do histórico** — o que entrou uma vez no Git continua no histórico:

   ```bash
   .venv/bin/python scripts/verificar_historico.py dados_privados/*.xlsx \
       --publicados dados_privados/publicados_2023_2024.csv
   ```

   Revise cada arquivo apontado. Situação em 04/12/2026: nenhum código de programa real nem
   e-mail; nomes fictícios dos testes ("Ana Souza", "Beto Lima"…) coincidem com sobrenomes
   comuns; duas siglas reais de área/subárea em versões antigas (de 04/12/2026) de um teste e
   da documentação do reprocessamento — já substituídas por siglas genéricas na versão atual,
   mas presentes no histórico; menções à Itaipu mantidas por decisão do mantenedor (a
   metodologia já foi apresentada publicamente). Nenhum dado pessoal.
2. **`dados_privados/`, `dados/`, `backups/`** nunca podem estar no histórico
   (`git log --all -- dados_privados` deve voltar vazio).
3. CI verde no último commit.

## Publicar

No GitHub: **Settings → General → Danger Zone → Change repository visibility → Public**.
Ou, no terminal:

```bash
gh repo edit --visibility public --accept-visibility-change-consequences
```

Depois de público, qualquer pessoa vê o código **e todo o histórico**.

## Depois de publicar

- Em **About** (página do repositório), informe a descrição e os tópicos (`ods`, `agenda-2030`,
  `streamlit`, `analise-de-correspondencia`).
- Ative **Issues** para receber relatos de outras organizações.
- Crie uma *release* `v0.1.0` com o resumo da [nota metodológica](nota_metodologica.md).
- Licenças: código **GNU AGPL v3 ou posterior** ([LICENSE](../LICENSE)); documentação e nota
  metodológica **CC BY-SA 4.0**.
