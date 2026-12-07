"""Driver `youtube-api` -- o canal proprio, de graca, 100 por dia. Bloco 3.4.

O unico driver da secao 6 que publica sozinho sem custo e sem risco de conta: e
a API oficial, com o token do dono do canal. O limite nao e dinheiro, e quota:
desde jun-2026 o `videos.insert` tem cota propria, de 100 chamadas por dia por
projeto no Google Cloud (ate ali, 1.600 das 10.000 unidades: 6 por dia). O
contador esta em `publishers/quota.py` e o motivo de ele existir e que o envio
que nao cabe **caia na fila manual**, nao vire um job vermelho.

**HTTP direto, sem `google-api-python-client`.** Sao tres requisicoes (renovar o
token, abrir a sessao de upload, mandar o arquivo) e o cliente oficial traz
`google-auth`, `googleapis-common-protos` e amigos para dentro de uma imagem que
ja carrega torch e mediapipe. O `httpx` ja e dependencia e faz as tres.

**O que fala com a rede esta isolado em funcoes pequenas** (`_token_de_acesso`,
`_abrir_sessao`, `_enviar_arquivo`, `_put`) e o que decide esta em funcoes
puras (`corpo_do_video`, `privacidade`, `erro_da_resposta`, `proximo_byte`). Nao
e gosto por camadas: a parte de rede deste driver nao tem como ser exercitada no
CI, e a parte que decide tem -- separadas, o teste alcanca tudo o que da para
alcancar.

**O video longo (7.8) sobe em pedacos, com retomada** (`_enviar_em_pedacos`):
um episodio de 10 minutos tem centenas de megabytes, e um PUT so, numa conexao
de casa, perde tudo na primeira queda. O Short continua no PUT unico, o caminho
que ja funcionava.
"""
from __future__ import annotations

import json
import os
import re
import time

from . import quota
from .base import (Account, ConexaoVencida, Cost, PostMeta, PublishOptions,
                   PublishResult, Publisher, PublisherError, QuotaEsgotada,
                   RenderedClip, com_credito, marcar_vencida, vencida)

URL_TOKEN = "https://oauth2.googleapis.com/token"
URL_UPLOAD = ("https://www.googleapis.com/upload/youtube/v3/videos"
              "?uploadType=resumable&part=snippet,status")
URL_ASSISTIR = "https://www.youtube.com/watch?v="

#: Limites publicados do proprio YouTube. Cortar aqui e melhor que receber 400
#: depois de subir o arquivo inteiro.
MAX_TITULO = 100
MAX_DESCRICAO = 5000
MAX_TAGS_CHARS = 500

#: O endereco de cofre padrao quando a conta nao tem um. `env` porque o caso
#: real do projeto e uma conta so, entregue por `docker compose`.
REF_PADRAO = "vault://env/youtube/{handle}"

PRIVACIDADES = ("public", "private", "unlisted")

#: Acima disto o envio e em pedacos, com retomada (7.8). Um Short tem alguns
#: megabytes e continua num PUT so.
LIMITE_DE_UM_PUT = 64 * 1024 * 1024
#: O pedaco do envio retomavel: a API exige multiplo de 256 KiB.
PEDACO = 8 * 1024 * 1024
#: Quantas quedas seguidas no MESMO ponto do arquivo antes de desistir. Cada
#: pedaco que chega zera a conta: uma conexao ruim, mas que anda, termina.
TENTATIVAS_POR_PEDACO = 6


def ref_de(account: Account) -> str:
    return account.credentials_ref or REF_PADRAO.format(handle=account.handle or "conta")


def privacidade(visibilidade: str) -> str:
    """`privacyStatus` a partir do `visibility` das opcoes.

    Qualquer coisa fora da lista vira `private`. **A queda e para o valor mais
    fechado de proposito**: um erro de digitacao num campo de visibilidade nao
    pode ser o que publica um corte para o mundo.
    """
    valor = (visibilidade or "").strip().lower()
    return valor if valor in PRIVACIDADES else "private"


def _tags(meta: PostMeta) -> list:
    """As hashtags viram tags, sem a cerquilha e dentro do teto de 500 chars.

    O teto e do YouTube e conta a soma; estourar faz a API recusar o video
    inteiro por causa de uma tag a mais.
    """
    tags = []
    total = 0
    for bruta in meta.hashtags:
        tag = (bruta or "").strip().lstrip("#").strip()
        if not tag:
            continue
        if total + len(tag) > MAX_TAGS_CHARS:
            break
        tags.append(tag)
        total += len(tag)
    return tags


def corpo_do_video(meta: PostMeta, opts: PublishOptions) -> dict:
    """O JSON de `videos.insert`. Funcao pura -- e onde moram as regras.

    O titulo perde `<` e `>` porque a API recusa os dois, e a recusa vem depois
    do upload do arquivo: um envio da cota do dia gasto para descobrir que um
    hook trazia uma seta.
    """
    titulo = (meta.title or "").replace("<", "").replace(">", "").strip()
    titulo = titulo[:MAX_TITULO] or "Corte"
    descricao = com_credito(meta.description_for("youtube"), meta.credit, MAX_DESCRICAO)
    corpo = {
        "snippet": {
            "title": titulo,
            "description": descricao,
            "categoryId": os.environ.get("YOUTUBE_CATEGORY_ID", "22"),
        },
        "status": {
            "privacyStatus": privacidade(opts.visibility),
            # Declaracao obrigatoria desde a COPPA, e a lei americana nao a deixa
            # opcional: o canal infantil marca todo envio (etapa 7.5,
            # `receitas.feito_para_criancas`). Deixar o campo fora faz a API
            # assumir o pior.
            "selfDeclaredMadeForKids": bool(meta.made_for_kids),
        },
    }
    tags = _tags(meta)
    if tags:
        corpo["snippet"]["tags"] = tags
    if meta.language:
        corpo["snippet"]["defaultLanguage"] = meta.language
    if opts.scheduled_at and corpo["status"]["privacyStatus"] == "private":
        # O YouTube so aceita agendamento em video privado -- e ele vira
        # publico sozinho na hora marcada. Mandar `publishAt` num video ja
        # publico e erro 400.
        corpo["status"]["publishAt"] = opts.scheduled_at
    return corpo


def conexao_recusada(texto: str) -> bool:
    """O Google recusou o refresh token (`invalid_grant`): venceu, foi
    revogado, ou a senha da conta mudou. So conectar de novo resolve.

    Com o app em "Teste" na tela de consentimento isso acontece a cada 7 dias
    -- o motivo de o cadastro mandar por o app "Em produção"."""
    try:
        dados = json.loads(texto or "{}")
    except ValueError:
        return "invalid_grant" in (texto or "")
    return isinstance(dados, dict) and dados.get("error") == "invalid_grant"


def erro_da_resposta(status: int, texto: str) -> Exception:
    """Traduz a resposta da API na excecao certa.

    Separar `quotaExceeded` do resto e a decisao aqui: quota estourada nao e
    falha do corte, e o sinal de que os proximos vao para a fila manual.
    """
    razao = ""
    try:
        dados = json.loads(texto or "{}")
        erros = (dados.get("error") or {}).get("errors") or []
        if erros and isinstance(erros[0], dict):
            razao = erros[0].get("reason") or ""
        mensagem = (dados.get("error") or {}).get("message") or texto
    except (ValueError, AttributeError):
        mensagem = texto
    if razao in ("quotaExceeded", "dailyLimitExceeded", "rateLimitExceeded"):
        return QuotaEsgotada(f"quota do YouTube esgotada ({razao}): {mensagem}")
    return PublisherError(f"YouTube respondeu {status}: {mensagem}")


# --------------------------------------------------------------------------- #
# Rede -- as tres funcoes que o CI nao alcanca
# --------------------------------------------------------------------------- #

def _token_de_acesso(segredo: dict) -> str:
    import httpx

    resposta = httpx.post(URL_TOKEN, timeout=30.0, data={
        "client_id": segredo["client_id"],
        "client_secret": segredo["client_secret"],
        "refresh_token": segredo["refresh_token"],
        "grant_type": "refresh_token",
    })
    if resposta.status_code != 200:
        # A resposta de erro do OAuth nao carrega o segredo, so o motivo
        # (`invalid_grant`), entao pode ir para a mensagem.
        if conexao_recusada(resposta.text):
            raise ConexaoVencida(
                "a conexao com o YouTube venceu ou foi revogada (invalid_grant). "
                "Conecte a conta de novo; ate la, os posts dela vao para a fila manual.")
        raise erro_da_resposta(resposta.status_code, resposta.text)
    token = (resposta.json() or {}).get("access_token")
    if not token:
        raise PublisherError("o Google nao devolveu access_token")
    return token


def _abrir_sessao(token: str, corpo: dict, tamanho: int) -> str:
    import httpx

    resposta = httpx.post(URL_UPLOAD, timeout=60.0, json=corpo, headers={
        "Authorization": f"Bearer {token}",
        "X-Upload-Content-Length": str(tamanho),
        "X-Upload-Content-Type": "video/*",
    })
    if resposta.status_code not in (200, 201):
        raise erro_da_resposta(resposta.status_code, resposta.text)
    destino = resposta.headers.get("location")
    if not destino:
        raise PublisherError("o YouTube aceitou a sessao e nao mandou Location")
    return destino


def proximo_byte(range_header) -> int:
    """De onde o proximo pedaco comeca: o `Range: bytes=0-N` da resposta 308
    diz o que o YouTube ja guardou (N inclusive). Sem o cabecalho, nada foi
    guardado ainda."""
    achou = re.match(r"\s*bytes=0-(\d+)\s*$", str(range_header or ""))
    return int(achou.group(1)) + 1 if achou else 0


def _put(destino: str, dados: bytes, cabecalhos: dict) -> tuple:
    """Um PUT na sessao de envio: `(status, cabecalhos em minusculas, texto)`."""
    import httpx

    resposta = httpx.put(destino, content=dados, timeout=600.0, headers=cabecalhos)
    return (resposta.status_code, {k.lower(): v for k, v in resposta.headers.items()},
            resposta.text)


def _enviar_em_pedacos(destino: str, caminho: str, put=None, esperar=time.sleep) -> dict:
    """O envio retomavel do YouTube, pedaco a pedaco.

    Cada pedaco vai com `Content-Range: bytes a-b/total`; o 308 responde ate
    onde o YouTube guardou, e o proximo parte dali (ele pode ter guardado menos
    do que recebeu). Uma queda de rede, um 5xx, 408 ou 429 pergunta onde parou
    (`bytes */total`, sem corpo) e retoma, esperando mais a cada queda seguida.
    O 404/410 da pergunta e a sessao que expirou (ela dura uma semana): ai nao
    ha o que retomar, e o erro sobe para a publicacao tentar de novo inteira.
    """
    put = put or _put
    total = os.path.getsize(caminho)
    inicio, quedas = 0, 0
    with open(caminho, "rb") as fh:
        while True:
            fh.seek(inicio)
            dados = fh.read(PEDACO)
            fim = inicio + len(dados) - 1
            try:
                status, cabecalhos, texto = put(destino, dados, {
                    "Content-Length": str(len(dados)),
                    "Content-Range": f"bytes {inicio}-{fim}/{total}"})
            except Exception as e:                   # rede
                status, cabecalhos, texto = 0, {}, str(e)
            if status in (200, 201):
                return json.loads(texto or "{}") if texto else {}
            if status == 308:
                inicio, quedas = proximo_byte(cabecalhos.get("range")), 0
                continue
            if status and status < 500 and status not in (408, 429):
                raise erro_da_resposta(status, texto)
            # Caiu no meio: pergunta ao YouTube quanto chegou e retoma dali.
            while True:
                quedas += 1
                if quedas > TENTATIVAS_POR_PEDACO:
                    raise PublisherError(
                        f"o envio parou em {inicio // (1024 * 1024)} de "
                        f"{total // (1024 * 1024)} MB depois de {TENTATIVAS_POR_PEDACO} "
                        f"quedas ({status or 'rede'}: {str(texto)[:120]})")
                esperar(min(60, 2 ** quedas))
                try:
                    status, cabecalhos, texto = put(destino, b"", {
                        "Content-Length": "0", "Content-Range": f"bytes */{total}"})
                except Exception as e:
                    status, cabecalhos, texto = 0, {}, str(e)
                if status in (200, 201):
                    return json.loads(texto or "{}") if texto else {}
                if status == 308:
                    inicio = proximo_byte(cabecalhos.get("range"))
                    break
                if status in (404, 410):
                    raise PublisherError("a sessao de envio do YouTube expirou; a publicacao "
                                         "precisa ser tentada de novo")


def _enviar_arquivo(destino: str, caminho: str) -> dict:
    """Manda o arquivo: num PUT so ate `LIMITE_DE_UM_PUT` (o Short, que tem
    alguns megabytes -- o caminho que ja funcionava), e em pedacos com retomada
    acima disso (o video longo da 7.8)."""
    import httpx

    tamanho = os.path.getsize(caminho)
    if tamanho > LIMITE_DE_UM_PUT:
        return _enviar_em_pedacos(destino, caminho)
    with open(caminho, "rb") as fh:
        resposta = httpx.put(destino, content=fh, timeout=1800.0, headers={
            "Content-Type": "video/*",
            "Content-Length": str(tamanho),
        })
    if resposta.status_code not in (200, 201):
        raise erro_da_resposta(resposta.status_code, resposta.text)
    return resposta.json() or {}


# --------------------------------------------------------------------------- #
# O driver
# --------------------------------------------------------------------------- #

class YouTubeApiPublisher(Publisher):
    id = "youtube-api"
    label = "YouTube (API oficial)"
    platforms = ("youtube",)

    def _segredo(self, account: Account) -> dict:
        import vault
        return vault.resolve(ref_de(account),
                             exigir=("client_id", "client_secret", "refresh_token"))

    def disponivel(self, account: Account) -> bool:
        """`ifQuotaLeft()` da secao 6, mais a credencial.

        As duas perguntas juntas porque as duas tem a mesma resposta pratica:
        o corte vai para a fila manual. Sem credencial isso e permanente ate
        alguem configurar; sem quota e ate meia-noite no Pacifico.
        """
        if account.platform != "youtube":
            return False
        import vault
        if not vault.existe(ref_de(account),
                            ("client_id", "client_secret", "refresh_token")):
            return False
        # A credencial que o Google ja recusou nao volta a valer sozinha: ate
        # conectar de novo, a conta e da fila manual (7.11).
        if vencida(ref_de(account)):
            return False
        return quota.cabe()

    def capability(self, account: Account) -> str:
        if account.platform != "youtube":
            return "none"
        import vault
        if not vault.existe(ref_de(account),
                            ("client_id", "client_secret", "refresh_token")):
            return "none"
        if vencida(ref_de(account)) or not quota.cabe():
            return "none"
        # Um app OAuth que ainda nao passou pela verificacao do Google sobe
        # video trancado em privado. Nao da para saber isso antes de tentar,
        # entao quem sabe e a instalacao -- e o driver conta no `detail` o que
        # o YouTube respondeu de verdade.
        if os.environ.get("YOUTUBE_APP_UNVERIFIED") == "1":
            return "private_only"
        return "public"

    def cost(self, n: int) -> Cost:
        # Na cota do envio a unidade e a chamada: `n` cortes gastam `n` das 100.
        return Cost(risk_score=0.0, usd=0.0, quota_units=max(0, int(n)))

    def publish(self, clip: RenderedClip, meta: PostMeta,
                opts: PublishOptions, account: Account) -> PublishResult:
        if not os.path.exists(clip.path):
            return PublishResult(ok=False, driver=self.id, status="failed",
                                 detail=f"O arquivo do corte nao existe: {clip.path}")
        if not quota.cabe():
            raise QuotaEsgotada(
                f"a cota de envios do YouTube de hoje acabou ({quota.uploads_hoje()}"
                f" de {quota.uploads_por_dia()}). O corte fica na fila manual ate "
                "a meia-noite no Pacifico.")

        corpo = corpo_do_video(meta, opts)
        pedida = corpo["status"]["privacyStatus"]
        if opts.dry_run:
            return PublishResult(ok=True, driver=self.id, status="scheduled",
                                 detail=f"dry-run: {json.dumps(corpo, ensure_ascii=False)}")

        segredo = self._segredo(account)
        # O token vem do Google, e nao do YouTube: pedir um nao gasta cota. Por
        # isso antes do debito -- uma conexao vencida nao pode custar um envio.
        try:
            token = _token_de_acesso(segredo)
        except ConexaoVencida:
            marcar_vencida(ref_de(account), segredo)
            raise
        # Debita ANTES de chamar: o YouTube cobra a quota quando aceita a
        # requisicao, e um upload que morre no meio ja gastou o envio. Contar
        # so no sucesso deixaria o contador abaixo da verdade justamente no dia
        # ruim, que e quando ele precisa estar certo.
        quota.registrar_upload()

        destino = _abrir_sessao(token, corpo, os.path.getsize(clip.path))
        resposta = _enviar_arquivo(destino, clip.path)

        video_id = resposta.get("id") or ""
        entregue = ((resposta.get("status") or {}).get("privacyStatus")
                    or pedida)
        detalhe = f"publicado como {entregue}"
        if entregue != pedida:
            # Acontece com app OAuth nao verificado: pede-se `public` e o video
            # sobe `private`. Dizer isso e a diferenca entre "publiquei" e
            # "subiu, mas ninguem ve".
            detalhe = (f"pedimos {pedida} e o YouTube publicou como {entregue}"
                       " -- o app OAuth provavelmente ainda nao foi verificado")
        return PublishResult(
            ok=True, driver=self.id, status="published",
            remote_id=video_id or None,
            url=(URL_ASSISTIR + video_id) if video_id else None,
            detail=f"{detalhe} · restam {quota.uploads_restantes()} envio(s) hoje")
