"""Cadastro de referência do ciclo (versão mínima para o núcleo; o banco chega na fase 3)."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Cadastro:
    #: Nomes padronizados dos gestores (usados para corrigir a grafia das respostas).
    gestores: list[str] = field(default_factory=list)
    #: Código do programa → nome do gestor efetivo.
    gestor_efetivo: dict[str, str] = field(default_factory=dict)
    #: Código do programa → orçamento executado oficial.
    orcamento_oficial: dict[str, float] = field(default_factory=dict)
    #: Códigos válidos; ``None`` = validar apenas pelo formato (ver ``Parametros``).
    codigos_validos: set[str] | None = None
