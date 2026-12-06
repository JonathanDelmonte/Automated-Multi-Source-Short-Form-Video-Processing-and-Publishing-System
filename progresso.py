"""O carregamento com numero de verdade -- etapa 7.2.

A regra continua a de 13-set-2026 (`app._stage_view`): **barra que mente e pior
que barra nenhuma, e sem medida nao ha numero.** O que mudou e que agora ha duas
medidas, e so elas viram numero:

- **os quadros do enquadramento de cada corte.** O ffmpeg do reenquadramento
  diz quantos quadros ja codificou (`-progress`), e o motor ja sabe quantos o
  corte tem. E a parte longa de cada corte -- e a unica que tem porcentagem. As
  outras etapas do corte (cortar, tirar silencios, gancho, legenda) aparecem
  pelo NOME, sem numero inventado;
- **o tempo do job inteiro, pela media desta maquina.** O fator de tempo real
  (parede / duracao da fonte) dos ultimos videos que ela processou, o mesmo do
  `/api/tempo`, vezes a duracao deste. Com menos de `MINIMO_DE_JOBS` medidos,
  nao ha estimativa: um numero tirado de um job so e chute com casa decimal.

O canal e o de sempre entre o `main.py` e o `app.py`: o stdout, com linhas que o
`app.py` consome e descarta (como o `__STAGE__` do `job_metrics` e o
`CLIP_READY`). Cada marcador sai so quando a variavel `VARIAVEL` esta ligada --
o `app.py` a liga no job; um recorte do editor de cortes, que roda o mesmo
reenquadramento dentro do servidor, nao enche o log do servidor com eles.
"""
from __future__ import annotations

import os
import statistics
import threading
import time
from typing import Iterable, Optional

VARIAVEL = "CORTES_PROGRESSO"
MARCADOR_FONTE = "__FONTE__"
MARCADOR_FASE = "__CORTE__"
MARCADOR_QUADROS = "__QUADROS__"

#: As etapas de um corte, na ordem em que acontecem. "pronto" vem do
#: `CLIP_READY`, que ja existia.
FASES = ("corte", "enquadramento", "silencios", "gancho", "legenda")

#: De quanto em quanto tempo o ffmpeg avisa: o painel pergunta a cada poucos
#: segundos, e uma linha por quadro encheria o cano a toa.
INTERVALO_S = 1.0

#: Quantos jobs medidos a estimativa pede, e quantos ela usa (os mais recentes).
MINIMO_DE_JOBS = 3
ULTIMOS_JOBS = 10

_trava = threading.Lock()


def ligado() -> bool:
    return os.environ.get(VARIAVEL) == "1"


def _dizer(linha: str) -> None:
    if ligado():
        with _trava:
            print(linha, flush=True)


# --------------------------------------------------------------------------- #
# Do lado do main.py
# --------------------------------------------------------------------------- #

def fonte(segundos, serie: bool = False) -> None:
    """A duracao da fonte, assim que o estagio 02 a mede."""
    try:
        s = float(segundos or 0)
    except (TypeError, ValueError):
        return
    if s > 0:
        _dizer(f"{MARCADOR_FONTE} {s:.1f}{' serie' if serie else ''}")


def fase(numero: int, nome: str) -> None:
    """O corte `numero` (1, 2, 3...) entrou na etapa `nome`."""
    if nome in FASES:
        _dizer(f"{MARCADOR_FASE} {int(numero)} {nome}")


class Quadros:
    """Quem o ffmpeg do enquadramento chama a cada `frame=N`: avisa no maximo
    uma vez por `INTERVALO_S`, e sempre no ultimo quadro. `base` soma os
    quadros dos lotes anteriores, quando o corte e renderizado em lotes."""

    def __init__(self, numero: int, total: int, base: int = 0, relogio=time.monotonic):
        self.numero, self.total, self.base = int(numero), int(total), int(base)
        self._relogio = relogio
        self._ultimo = None

    def __call__(self, feitos: int) -> None:
        agora = self._relogio()
        feitos = min(self.total, self.base + max(0, int(feitos)))
        if (self._ultimo is not None and agora - self._ultimo < INTERVALO_S
                and feitos < self.total):
            return
        self._ultimo = agora
        _dizer(f"{MARCADOR_QUADROS} {self.numero} {feitos} {self.total}")


def ler_progresso_do_ffmpeg(linha: str) -> Optional[int]:
    """O `frame=N` do `-progress` do ffmpeg, ou None."""
    linha = (linha or "").strip()
    if linha.startswith("frame="):
        try:
            return int(linha.split("=", 1)[1])
        except ValueError:
            return None
    return None


# --------------------------------------------------------------------------- #
# Do lado do app.py
# --------------------------------------------------------------------------- #

def ler(linha: str) -> Optional[tuple]:
    """Um marcador desta etapa, ja interpretado, ou None (nao e marcador).

    ("fonte", segundos, serie) | ("fase", numero, nome) |
    ("quadros", numero, feitos, total) | ("invalido",)
    """
    linha = (linha or "").strip()
    try:
        if linha.startswith(MARCADOR_FONTE + " "):
            partes = linha.split()
            return ("fonte", float(partes[1]), "serie" in partes[2:])
        if linha.startswith(MARCADOR_FASE + " "):
            _, numero, nome = linha.split()
            return ("fase", int(numero), nome) if nome in FASES else ("invalido",)
        if linha.startswith(MARCADOR_QUADROS + " "):
            _, numero, feitos, total = linha.split()
            return ("quadros", int(numero), int(feitos), int(total))
    except (ValueError, IndexError):
        return ("invalido",)
    return None


def aplicar(cortes: dict, evento: tuple) -> None:
    """Leva um evento de corte (fase ou quadros) ao estado do job."""
    if evento[0] == "fase":
        _, numero, nome = evento
        c = cortes.setdefault(numero, {})
        c["fase"] = nome
    elif evento[0] == "quadros":
        _, numero, feitos, total = evento
        if total > 0:
            c = cortes.setdefault(numero, {})
            c["feitos"], c["total"] = min(feitos, total), total


def vista(cortes: dict, prontos: Iterable[int] = ()) -> list:
    """O que o `/api/status` devolve, um item por corte, em ordem.

    `porcentagem` so existe com quadros medidos, e so e do ENQUADRAMENTO: depois
    dele o corte ainda tem gancho e legenda, que nao tem numero. `prontos` sao
    os indices (0, 1, 2...) que ja mandaram `CLIP_READY`."""
    prontos = {int(i) + 1 for i in prontos}
    saida = []
    for numero in sorted(set(cortes) | prontos):
        c = cortes.get(numero, {})
        total, feitos = c.get("total"), c.get("feitos")
        saida.append({
            "corte": numero,
            "fase": "pronto" if numero in prontos else c.get("fase"),
            "quadros_feitos": feitos,
            "quadros_total": total,
            "porcentagem": (int(feitos * 100 // total) if total and feitos is not None
                            else None),
        })
    return saida


def fator_de(timings) -> Optional[tuple]:
    """(fator de tempo real, era serie) de um job medido, ou None."""
    if not isinstance(timings, dict):
        return None
    fatos = timings.get("facts") or {}
    try:
        parede = float(timings.get("wall_seconds") or 0)
        fonte_s = float(fatos.get("source_seconds") or 0)
    except (TypeError, ValueError):
        return None
    if parede <= 0 or fonte_s <= 0:
        return None
    return parede / fonte_s, "serie_partes" in fatos


def previsao(timings_recentes: Iterable, fonte_s, serie: bool = False,
             minimo: int = MINIMO_DE_JOBS, ultimos: int = ULTIMOS_JOBS) -> Optional[dict]:
    """Quanto o job deve levar, pela mediana desta maquina, ou None.

    `timings_recentes` do mais recente para o mais antigo (o `/api/tempo` ja os
    ordena assim). So entram jobs do mesmo tipo: uma serie renderiza o video
    inteiro, um job de cortes so os trechos escolhidos, e os dois na mesma conta
    errariam os dois. A mediana, e nao a media: um job que esperou a fila ou
    bateu num 503 do Gemini nao arrasta a estimativa dos outros.
    """
    try:
        fonte_s = float(fonte_s or 0)
    except (TypeError, ValueError):
        return None
    if fonte_s <= 0:
        return None
    fatores = _fatores(timings_recentes, serie, ultimos)
    if len(fatores) < minimo:
        return None
    return {"total_s": round(statistics.median(fatores) * fonte_s),
            "base_jobs": len(fatores)}


def _fatores(timings_recentes: Iterable, serie: bool, ultimos: int) -> list:
    fatores = []
    for t in timings_recentes:
        f = fator_de(t)
        if f and f[1] == bool(serie):
            fatores.append(f[0])
        if len(fatores) >= ultimos:
            break
    return fatores


def medidos(timings_recentes: Iterable, serie: bool = False,
            ultimos: int = ULTIMOS_JOBS) -> int:
    """Quantos jobs do mesmo tipo a estimativa tem para usar. Sem estimativa,
    e o que deixa a tela dizer "aparece com 3 videos processados (1 ate agora)"
    em vez de simplesmente nao mostrar nada -- que pareceria defeito."""
    return len(_fatores(timings_recentes, serie, ultimos))


def restante(prevista: Optional[dict], decorrido_s: float) -> Optional[dict]:
    """A previsao no relogio de agora. Passou da conta: `passou` e o painel diz
    "passou da estimativa", em vez de um numero negativo."""
    if not prevista:
        return None
    falta = prevista["total_s"] - max(0.0, float(decorrido_s or 0))
    return {**prevista, "restante_s": max(0, round(falta)), "passou": falta < 0}
