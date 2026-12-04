"""Clusterização hierárquica de Ward + consolidação k-means (§6.6, itens 3 e 4).

Reproduz o ``HCPC`` do FactoMineR aplicado a um ``CA`` (``cluster.CA = "rows"``):

* pontos = coordenadas das linhas (ODS) nas dimensões retidas;
* pesos = total de cada linha da tabela analisada;
* dissimilaridade inicial = d² · (wᵢ·wⱼ / W) / (wᵢ + wⱼ) — o ganho de inércia de Ward;
* agregação de Ward (Lance–Williams) com esses pesos;
* corte em k grupos e consolidação por k-means (sem pesos, como no R), partindo
  dos centros dos grupos e com no máximo ``iter_max`` iterações;
* grupos numerados pela 1ª coordenada do centro, em ordem crescente.

O número de grupos é escolhido automaticamente entre ``k_min`` e ``k_max``.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

# ---------------------------------------------------------------------------
# Ward ponderado
# ---------------------------------------------------------------------------


@dataclass
class Arvore:
    """Sequência de fusões: ``fusoes[i] = (a, b, altura)`` sobre ids de grupos.

    Os pontos têm ids 0…n−1; a i-ésima fusão cria o grupo de id n+i.
    ``alturas`` = ganho de inércia de cada fusão, em ordem crescente de criação.
    """

    n: int
    fusoes: list[tuple[int, int, float]]
    #: Posição original de cada ponto da árvore (a agregação usa os pontos ordenados
    #: pela 1ª coordenada, como o HCPC). ``None`` = mesma ordem da entrada.
    ordem: list[int] | None = None

    @property
    def alturas(self) -> np.ndarray:
        return np.array([h for _, _, h in self.fusoes])

    def matriz_ligacao(self, pesos: np.ndarray) -> np.ndarray:
        """Formato do ``scipy.cluster.hierarchy`` (para desenhar o dendrograma).

        ``pesos`` na ordem ORIGINAL dos pontos; as folhas seguem ``self.ordem``.
        """
        pesos = np.asarray(pesos, dtype=float)
        if self.ordem is not None:
            pesos = pesos[self.ordem]
        tamanho = {i: float(p) for i, p in enumerate(pesos)}
        linhas = []
        for i, (a, b, h) in enumerate(self.fusoes):
            tamanho[self.n + i] = tamanho[a] + tamanho[b]
            linhas.append([a, b, h, tamanho[self.n + i]])
        return np.array(linhas, dtype=float)

    def cortar(self, k: int) -> np.ndarray:
        """Grupo (0…k−1, na ordem de aparecimento) de cada ponto com k grupos."""
        pai = list(range(2 * self.n))

        def raiz(x: int) -> int:
            while pai[x] != x:
                pai[x] = pai[pai[x]]
                x = pai[x]
            return x

        for i, (a, b, _) in enumerate(self.fusoes[: self.n - k]):
            pai[raiz(a)] = self.n + i
            pai[raiz(b)] = self.n + i
        raizes = [raiz(i) for i in range(self.n)]
        mapa: dict[int, int] = {}
        return np.array([mapa.setdefault(r, len(mapa)) for r in raizes])


def ward_ponderado(x: np.ndarray, pesos: np.ndarray) -> Arvore:
    """Agregação de Ward com pesos (equivalente a ``flashClust::hclust(…, members = pesos)``)."""
    x = np.asarray(x, dtype=float)
    w = np.asarray(pesos, dtype=float)
    n = len(x)
    d2 = ((x[:, None, :] - x[None, :, :]) ** 2).sum(axis=2)
    delta = d2 * np.outer(w, w) / w.sum() / (w[:, None] + w[None, :])

    ativos = list(range(n))
    ids = list(range(n))
    peso = list(w)
    fusoes: list[tuple[int, int, float]] = []
    D = {(i, j): delta[i, j] for i in range(n) for j in range(i + 1, n)}

    def dist(i: int, j: int) -> float:
        return D[(i, j)] if i < j else D[(j, i)]

    for passo in range(n - 1):
        # menor ganho de inércia; empate → menor par (posição) — determinístico
        par, melhor = None, np.inf
        for ii, i in enumerate(ativos):
            for j in ativos[ii + 1 :]:
                d = dist(i, j)
                if d < melhor - 1e-15:
                    par, melhor = (i, j), d
        i, j = par
        fusoes.append((ids[i], ids[j], float(melhor)))
        wi, wj = peso[i], peso[j]
        for k in ativos:
            if k in (i, j):
                continue
            wk = peso[k]
            novo = ((wi + wk) * dist(k, i) + (wj + wk) * dist(k, j) - wk * melhor) / (wi + wj + wk)
            D[(min(k, i), max(k, i))] = novo
        peso[i] = wi + wj
        ids[i] = n + passo
        ativos.remove(j)
    return Arvore(n=n, fusoes=fusoes)


# ---------------------------------------------------------------------------
# Consolidação k-means
# ---------------------------------------------------------------------------


def hartigan_wong(
    x: np.ndarray, centros: np.ndarray, iter_max: int = 10
) -> tuple[np.ndarray, np.ndarray]:
    """k-means de Hartigan & Wong (1979, algoritmo AS 136) — o padrão do ``kmeans`` do R.

    Tradução direta da rotina ``kmns`` usada pelo R (etapas de transferência ótima
    e rápida). Os índices seguem a rotina original (pontos numerados a partir de 1)
    para preservar as comparações com o "conjunto vivo". Devolve (grupos 0…k−1, centros).
    """
    a = np.asarray(x, dtype=float)
    c = np.array(centros, dtype=float)
    m, k = a.shape[0], c.shape[0]
    grande = 1e30
    if k == 1:
        return np.zeros(m, dtype=int), a.mean(axis=0, keepdims=True)
    if k >= m:
        raise ValueError("número de grupos deve ser menor que o de pontos")

    def dist2(i: int, g: int) -> float:
        diff = a[i - 1] - c[g]
        return float(diff @ diff)

    ic1 = np.zeros(m + 1, dtype=int)
    ic2 = np.zeros(m + 1, dtype=int)
    d = np.zeros(m + 1)
    for i in range(1, m + 1):
        dt = [dist2(i, 0), dist2(i, 1)]
        ic1[i], ic2[i] = 0, 1
        if dt[0] > dt[1]:
            ic1[i], ic2[i] = 1, 0
            dt = [dt[1], dt[0]]
        for g in range(2, k):
            db = dist2(i, g)
            if db < dt[1]:
                if db < dt[0]:
                    dt[1], ic2[i] = dt[0], ic1[i]
                    dt[0], ic1[i] = db, g
                else:
                    dt[1], ic2[i] = db, g

    nc = np.zeros(k, dtype=int)
    c[:] = 0.0
    for i in range(1, m + 1):
        nc[ic1[i]] += 1
        c[ic1[i]] += a[i - 1]
    if (nc == 0).any():
        raise ValueError("grupo vazio na inicialização do k-means")
    c /= nc[:, None]
    an2 = nc / (nc + 1.0)
    an1 = np.where(nc > 1, nc / np.maximum(nc - 1.0, 1.0), grande)
    itran = np.ones(k, dtype=bool)
    ncp = np.full(k, -1, dtype=int)
    live = np.zeros(k, dtype=int)
    indx = 0

    def transferir(i: int, l1: int, l2: int) -> None:
        al1, al2 = float(nc[l1]), float(nc[l2])
        alw, alt = al1 - 1.0, al2 + 1.0
        c[l1] = (c[l1] * al1 - a[i - 1]) / alw
        c[l2] = (c[l2] * al2 + a[i - 1]) / alt
        nc[l1] -= 1
        nc[l2] += 1
        an2[l1] = alw / al1
        an1[l1] = alw / (alw - 1.0) if alw > 1.0 else grande
        an1[l2] = alt / al2
        an2[l2] = alt / (alt + 1.0)
        ic1[i], ic2[i] = l2, l1

    def otimo() -> bool:
        """Etapa de transferência ótima. Devolve True se convergiu (``indx == m``)."""
        nonlocal indx
        for g in range(k):
            if itran[g]:
                live[g] = m + 1
        for i in range(1, m + 1):
            indx += 1
            l1 = ic1[i]
            if nc[l1] != 1:
                if ncp[l1] != 0:
                    d[i] = dist2(i, l1) * an1[l1]
                l2 = ll = ic2[i]
                r2 = dist2(i, l2) * an2[l2]
                for g in range(k):
                    if (i >= live[l1] and i >= live[g]) or g == l1 or g == ll:
                        continue
                    rr = r2 / an2[g]
                    dc = dist2(i, g)
                    if dc < rr:
                        r2, l2 = dc * an2[g], g
                if r2 >= d[i]:
                    ic2[i] = l2
                else:
                    indx = 0
                    live[l1] = live[l2] = m + i
                    ncp[l1] = ncp[l2] = i
                    transferir(i, l1, l2)
            if indx == m:
                return True
        itran[:] = False
        live[:] -= m
        return False

    def rapido() -> None:
        """Etapa de transferência rápida (até não haver mudança em m passos)."""
        nonlocal indx
        icoun = istep = 0
        limite = 50 * m  # mesmo teto de passos do R (imaxqtr)
        while True:
            for i in range(1, m + 1):
                icoun += 1
                istep += 1
                if istep >= limite:
                    return
                l1, l2 = ic1[i], ic2[i]
                if nc[l1] != 1:
                    if istep <= ncp[l1]:
                        d[i] = dist2(i, l1) * an1[l1]
                    if not (istep >= ncp[l1] and istep >= ncp[l2]):
                        r2 = d[i] / an2[l2]
                        if dist2(i, l2) < r2:
                            icoun = 0
                            indx = 0
                            itran[l1] = itran[l2] = True
                            ncp[l1] = ncp[l2] = istep + m
                            transferir(i, l1, l2)
                if icoun == m:
                    return

    for _ in range(iter_max):
        if otimo():
            break
        rapido()
        if k == 2:
            break
        ncp[:] = 0
    return ic1[1:].copy(), c


def kmeans_consolidar(
    x: np.ndarray, grupos: np.ndarray, iter_max: int = 10
) -> tuple[np.ndarray, np.ndarray]:
    """Consolidação do HCPC: k-means (Hartigan-Wong) partindo dos centros dos grupos."""
    x = np.asarray(x, dtype=float)
    k = int(grupos.max()) + 1
    centros = np.array([x[grupos == g].mean(axis=0) for g in range(k)])
    return hartigan_wong(x, centros, iter_max)


def numerar_pela_primeira_coordenada(
    grupos: np.ndarray, centros: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Renumera os grupos 1…k pela 1ª coordenada do centro (como o HCPC)."""
    usados = np.unique(grupos)
    centros = centros[usados]
    ordem = np.argsort(centros[:, 0], kind="stable")
    nova = {int(usados[o]): i + 1 for i, o in enumerate(ordem)}
    return np.array([nova[int(g)] for g in grupos]), centros[ordem]


# ---------------------------------------------------------------------------
# Escolha de k
# ---------------------------------------------------------------------------


def soma_quadrados_intra(x: np.ndarray, grupos: np.ndarray) -> float:
    return float(
        sum(((x[grupos == g] - x[grupos == g].mean(axis=0)) ** 2).sum() for g in np.unique(grupos))
    )


def silhueta_media(x: np.ndarray, grupos: np.ndarray) -> float:
    """Silhueta média (euclidiana); pontos sozinhos no grupo valem 0."""
    rotulos = np.unique(grupos)
    if len(rotulos) < 2 or len(rotulos) >= len(x):
        return np.nan
    d = np.sqrt(((x[:, None, :] - x[None, :, :]) ** 2).sum(axis=2))
    s = np.zeros(len(x))
    for i in range(len(x)):
        mesmo = grupos == grupos[i]
        if mesmo.sum() <= 1:
            continue
        a = d[i, mesmo].sum() / (mesmo.sum() - 1)
        b = min(d[i, grupos == g].mean() for g in rotulos if g != grupos[i])
        s[i] = 0.0 if max(a, b) == 0 else (b - a) / max(a, b)
    return float(s.mean())


def particionar(x, pesos, k: int, iter_max: int = 10):
    """Ward ponderado → corte em k → consolidação. Devolve (grupos 1…k, centros, árvore).

    Como o HCPC, os pontos entram na agregação ordenados pela 1ª coordenada
    (só faz diferença em empates). A árvore devolvida usa essa ordem.
    """
    x = np.asarray(x, dtype=float)
    ordem = np.argsort(x[:, 0], kind="stable")
    arvore = ward_ponderado(x[ordem], np.asarray(pesos, dtype=float)[ordem])
    arvore.ordem = ordem.tolist()
    # O HCPC também passa os pontos já ordenados ao k-means (Hartigan-Wong depende da ordem).
    grupos_ord, centros = kmeans_consolidar(x[ordem], arvore.cortar(k), iter_max)
    grupos = np.empty(len(x), dtype=int)
    grupos[ordem] = grupos_ord
    grupos, centros = numerar_pela_primeira_coordenada(grupos, centros)
    return grupos, centros, arvore


def k_por_inercia(arvore: Arvore, k_min: int, k_max: int) -> int:
    """Critério automático do HCPC: menor razão intra(k)/intra(k−1)."""
    ganho = arvore.alturas[::-1]  # maior primeiro
    intra = np.cumsum(ganho[::-1])[::-1]  # intra[i] = inércia intra com i+1 grupos
    ks = np.arange(k_min, k_max + 1)
    razao = intra[ks - 1] / intra[ks - 2]
    return int(ks[np.argmin(razao)])


def _log_seguro(valor: float) -> float:
    """log com piso: grupos perfeitamente compactos (dispersão 0) não viram −∞."""
    return float(np.log(max(valor, 1e-12)))


def estatistica_gap(
    x, pesos, ks, iter_max: int, referencias: int, gerador: np.random.Generator
) -> tuple[np.ndarray, np.ndarray]:
    """Gap de Tibshirani: devolve (gap, erro padrão) para cada k (referência uniforme)."""
    x = np.asarray(x, dtype=float)
    minimo, maximo = x.min(axis=0), x.max(axis=0)
    log_w = np.array(
        [_log_seguro(soma_quadrados_intra(x, particionar(x, pesos, k, iter_max)[0])) for k in ks]
    )
    ref = np.empty((referencias, len(ks)))
    for b in range(referencias):
        xb = gerador.uniform(minimo, maximo, size=x.shape)
        for j, k in enumerate(ks):
            ref[b, j] = _log_seguro(
                soma_quadrados_intra(xb, particionar(xb, pesos, k, iter_max)[0])
            )
    gap = ref.mean(axis=0) - log_w
    erro = ref.std(axis=0) * np.sqrt(1 + 1 / referencias)
    return gap, erro


def escolher_k(
    x,
    pesos,
    k_min: int = 3,
    k_max: int = 5,
    criterio: str = "silhueta",
    iter_max: int = 10,
    referencias_gap: int = 50,
    gerador: np.random.Generator | None = None,
) -> tuple[int, dict]:
    """Escolhe k entre ``k_min`` e ``k_max`` (limitados pelo nº de pontos distintos).

    Critérios: ``"silhueta"`` (maior silhueta média; empate → menor k),
    ``"gap"`` (menor k com Gap(k) ≥ Gap(k+1) − s(k+1)) e ``"inercia"`` (HCPC).
    Devolve k e os valores do critério, para registro.
    """
    x = np.asarray(x, dtype=float)
    distintos = len(np.unique(np.round(x, 12), axis=0))
    k_max = min(k_max, distintos)
    k_min = min(k_min, k_max)
    if k_min == k_max:
        return k_max, {"criterio": criterio, "observacao": "k limitado pelos pontos distintos"}

    ks = np.arange(k_min, k_max + 1)
    if criterio == "inercia":
        k = k_por_inercia(ward_ponderado(x, pesos), max(k_min, 2), k_max)
        return k, {"criterio": criterio}
    if criterio == "silhueta":
        valores = [silhueta_media(x, particionar(x, pesos, k, iter_max)[0]) for k in ks]
        valores = [(-1.0 if np.isnan(v) else v) for v in valores]
        k = int(ks[int(np.argmax(valores))])
        return k, {"criterio": criterio, "valores": dict(zip(ks.tolist(), valores, strict=True))}
    if criterio == "gap":
        gerador = gerador or np.random.default_rng(0)
        ks_ext = np.arange(k_min, min(k_max + 1, distintos) + 1)
        gap, erro = estatistica_gap(x, pesos, ks_ext, iter_max, referencias_gap, gerador)
        escolhido = None
        for j in range(len(ks)):
            if j + 1 < len(ks_ext) and gap[j] >= gap[j + 1] - erro[j + 1]:
                escolhido = int(ks_ext[j])
                break
        if escolhido is None:
            escolhido = int(ks[int(np.argmax(gap[: len(ks)]))])
        return escolhido, {
            "criterio": criterio,
            "valores": dict(zip(ks_ext.tolist(), gap.tolist(), strict=True)),
        }
    raise ValueError(f"critério de escolha de k desconhecido: {criterio!r}")
