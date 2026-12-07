"""A saude das contas (etapa 7.11): o que cada conta precisa de alguem.

Puro, como o `analises.py`: recebe o que o motor ja sabe -- a conexao de cada
conta, o resumo das publicacoes dela, as marcas que a plataforma pos nos
videos, as leituras de views e a cota do YouTube -- e devolve CODIGOS. Quem
escreve as frases e o painel (`dashboard/src/lib/saude.js`), como em todo o
resto da Fase 7.

Tres niveis, e a conta fica com o pior dos itens dela:

- `problema`: algo parou e so a pessoa destrava -- a plataforma recusou a
  autorizacao, um video foi recusado ou tirado do ar, os posts estao falhando;
- `atencao`: funciona, mas pede um olhar -- a conta nao e medida, a cota do dia
  acabou, o alcance caiu, um post falhou;
- `ok`: nada a fazer.

**A queda de alcance e a unica conclusao tirada de numero**, e por isso tem as
travas do resto do projeto (o `MINIMO_POR_HORARIO` das analises, o
`MINIMO_PARA_CORRELACAO` da calibracao): so com base de `BASE_MINIMA` views na
semana anterior, e so com uma queda de `QUEDA_MINIMA` ou mais. Sem a base, uma
conta nova com 30 views numa semana e 10 na outra "cairia 67%". E o item diz
quantos posts sairam em cada semana: cair porque se postou menos e outra
conversa que cair postando o mesmo, e o painel separa as duas.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Iterable, Optional

import analises
import plataformas

NIVEIS = ("ok", "atencao", "problema")

#: A janela da comparacao de alcance: a ultima semana contra a anterior.
JANELA_DO_ALCANCE = timedelta(days=7)
#: O quanto as views ganhas tem de cair para virar item: metade ou mais.
QUEDA_MINIMA = 0.5
#: As views ganhas na semana anterior abaixo das quais nao se fala em queda.
BASE_MINIMA = 500
#: A partir de quantos posts falhados (nos ultimos 7 dias) a conta esta com
#: problema, e nao so pedindo atencao: um falha por acaso, tres e um padrao.
FALHAS_PARA_PROBLEMA = 3


def _nivel(itens: Iterable[dict]) -> str:
    pior = 0
    for item in itens:
        pior = max(pior, NIVEIS.index(item.get("nivel", "ok")))
    return NIVEIS[pior]


def alcance(galhos: Iterable[dict], agora: datetime,
            janela: timedelta = JANELA_DO_ALCANCE) -> Optional[dict]:
    """As views ganhas na ultima janela e na anterior, e se a queda conta.

    None quando uma das duas janelas nao tem base: sem leitura antes dela, um
    post velho nao "ganha" a vida inteira numa semana (a regra do
    `analises.ganho_no_periodo`)."""
    galhos = list(galhos)
    meio, comeco = agora - janela, agora - 2 * janela

    def soma(de: datetime, ate: datetime) -> Optional[float]:
        valores = [v for v in (analises.ganho_no_periodo(g, "views", de, ate) for g in galhos)
                   if v is not None]
        return sum(valores) if valores else None

    def postados(de: datetime, ate: datetime) -> int:
        n = 0
        for g in galhos:
            momento = analises.quando(g.get("posted_at"))
            if momento is not None and de <= momento < ate:
                n += 1
        return n

    agora_v, antes_v = soma(meio, agora), soma(comeco, meio)
    if agora_v is None or antes_v is None:
        return None
    queda = antes_v >= BASE_MINIMA and agora_v <= antes_v * (1 - QUEDA_MINIMA)
    return {"views": int(agora_v), "views_antes": int(antes_v),
            "posts": postados(meio, agora), "posts_antes": postados(comeco, meio),
            "variacao_pct": round((agora_v - antes_v) / antes_v * 100) if antes_v else None,
            "queda": queda}


def da_conta(conta: dict, *, agora: datetime, resumo: Optional[dict] = None,
             marcas: Iterable[dict] = (), galhos: Iterable[dict] = (),
             cota: Optional[dict] = None) -> dict:
    """A saude de uma conta.

    `conta` e a de `publish_queue.listar_contas()` (com `conexao`); `resumo`, a
    linha dela em `publish_queue.resumo_por_conta()`; `marcas`, as de
    `publish_queue.marcas_ativas()` desta conta; `galhos`, os publicados dela
    (`publish_queue.galhos_publicados()`); `cota`, o `quota.estado()`."""
    plataforma = conta.get("platform")
    conexao = conta.get("conexao") or {}
    resumo = resumo or {}
    itens: list = []

    if conexao.get("publicar_vencido"):
        itens.append({"codigo": "publicar_vencido", "nivel": "problema"})
    if conexao.get("medir_vencido"):
        itens.append({"codigo": "medir_vencido", "nivel": "problema"})
    elif plataforma in plataformas.MEDIDAS and not conexao.get("medir"):
        itens.append({"codigo": "sem_medir", "nivel": "atencao"})

    for marca in marcas:
        itens.append({"codigo": "marcado", "nivel": "problema",
                      "kind": marca.get("kind"), "reason": marca.get("reason"),
                      "titulo": marca.get("titulo"), "url": marca.get("url"),
                      "desde": marca.get("desde"),
                      "publication_id": marca.get("publication_id")})

    falhas = int(resumo.get("falhas") or 0)
    if falhas:
        itens.append({"codigo": "falhas", "n": falhas,
                      "nivel": "problema" if falhas >= FALHAS_PARA_PROBLEMA else "atencao"})

    if (plataforma == "youtube" and conexao.get("publicar") and cota
            and not cota.get("cabe_mais_um", True)):
        itens.append({"codigo": "cota", "nivel": "atencao", "zera_em": cota.get("zera_em")})

    medida = alcance(galhos, agora) if plataforma in plataformas.MEDIDAS else None
    if medida and medida["queda"]:
        itens.append({"codigo": "queda", "nivel": "atencao", **medida})

    return {"account_id": conta.get("id"), "platform": plataforma,
            "handle": conta.get("handle"), "channel_id": conta.get("channel_id"),
            "estado": _nivel(itens), "itens": itens,
            "ultimo_post": resumo.get("ultimo_post"),
            "url_do_ultimo": resumo.get("url_do_ultimo"),
            "na_fila": int(resumo.get("na_fila") or 0),
            "agendadas": int(resumo.get("agendadas") or 0),
            "alcance": medida}


def das_contas(contas: Iterable[dict], *, agora: datetime, resumos: Optional[dict] = None,
               marcas: Iterable[dict] = (), galhos: Iterable[dict] = (),
               cota: Optional[dict] = None) -> dict:
    """A saude de todas as contas, e a contagem por nivel (o selo do menu).

    As contas com problema vem primeiro, depois as que pedem atencao; dentro
    do nivel, a ordem de quem chamou (a das plataformas)."""
    resumos = resumos or {}
    marcas_de: dict = {}
    for marca in marcas:
        marcas_de.setdefault(marca.get("account_id"), []).append(marca)
    galhos_de: dict = {}
    for galho in galhos:
        galhos_de.setdefault(galho.get("account_id"), []).append(galho)
    lista = [da_conta(c, agora=agora, resumo=resumos.get(c.get("id")),
                      marcas=marcas_de.get(c.get("id"), ()),
                      galhos=galhos_de.get(c.get("id"), ()), cota=cota)
             for c in contas]
    ordem = {nivel: -i for i, nivel in enumerate(NIVEIS)}
    lista = sorted(enumerate(lista), key=lambda par: (ordem[par[1]["estado"]], par[0]))
    contas_ordenadas = [c for _, c in lista]
    contagem = {nivel: sum(1 for c in contas_ordenadas if c["estado"] == nivel)
                for nivel in NIVEIS}
    return {"contas": contas_ordenadas, "contagem": contagem,
            "estado": _nivel({"nivel": c["estado"]} for c in contas_ordenadas)}
