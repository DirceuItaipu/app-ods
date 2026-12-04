"""Categorias de resposta e funções de normalização de texto."""

from __future__ import annotations

import unicodedata

ALTA = "Alta"
MEDIA = "Média"
BAIXA = "Baixa"
NAO_SE_APLICA = "Não se Aplica"

#: Domínio de respostas, na ordem usada em tabelas e relatórios.
CATEGORIAS: tuple[str, ...] = (ALTA, MEDIA, BAIXA, NAO_SE_APLICA)

#: Escore ordinal (§6.6, item 8) — também usado nos pesos do kappa ponderado.
ESCORE_ORDINAL: dict[str, int] = {ALTA: 3, MEDIA: 2, BAIXA: 1, NAO_SE_APLICA: 0}


def chave_texto(valor: object) -> str:
    """Forma canônica para comparar textos: sem acentos, minúsculas, espaços únicos."""
    if valor is None:
        return ""
    texto = unicodedata.normalize("NFKD", str(valor))
    texto = texto.encode("ascii", "ignore").decode("ascii")
    return " ".join(texto.casefold().split())


_SINONIMOS: dict[str, str] = {chave_texto(c): c for c in CATEGORIAS}
_SINONIMOS.update(
    {
        "nao aplica": NAO_SE_APLICA,
        "nao se aplica.": NAO_SE_APLICA,
        "n/a": NAO_SE_APLICA,
    }
)


def normalizar_categoria(valor: object) -> str | None:
    """Devolve a categoria padronizada, ou ``None`` se o valor for irreconhecível."""
    if valor is None or (isinstance(valor, float) and valor != valor):  # NaN
        return None
    return _SINONIMOS.get(chave_texto(valor))


_PARTICULAS = {"da", "das", "de", "do", "dos", "e"}


def formatar_nome(nome: object) -> str:
    """Padroniza a grafia de um nome próprio quando não há cadastro de referência.

    Nomes inteiramente em maiúsculas ou minúsculas passam a ter só as iniciais em
    maiúscula (partículas como "de" e "da" ficam em minúsculas). Os demais são
    mantidos, apenas com espaços normalizados.
    """
    texto = " ".join(str(nome).split())
    if texto.isupper() or texto.islower():
        palavras = texto.lower().split(" ")
        texto = " ".join(
            p if (i > 0 and p in _PARTICULAS) else p.capitalize() for i, p in enumerate(palavras)
        )
    return texto
