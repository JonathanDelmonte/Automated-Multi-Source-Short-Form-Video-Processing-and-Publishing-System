"""A fila de publicacao: contas, publicar, e o que ja foi -- Fase 3, bloco 3.5.

Junta as tres metades que os blocos anteriores deixaram prontas: o resolvedor
da secao 6 (`publishers`), as linhas de `clips` que o pipeline passou a gravar
(`job_registry`) e as contas de plataforma do schema. O resultado e a linha de
`publications` -- que e onde "este corte foi para este canal por este driver"
passa a existir fora da cabeca de quem publicou.

**Quem escolhe o driver e o resolvedor, nunca o chamador.** O endpoint aceita
`account_id`, e nao `driver`: deixar o painel mandar o driver seria reabrir
por fora exatamente a porta que o ADR-010 fechou -- bastaria um `driver:
"browser"` num corpo de requisicao. A conta e um endereco; o driver e uma
consequencia.

**A linha nasce antes do upload e e fechada depois.** `publishing` enquanto
sobe; `published` ou `failed` no fim. Gravar so no sucesso deixaria um upload
que morreu no meio sem rastro nenhum -- e a unicidade `(clip, conta)` e o que
impede o retry de publicar duas vezes.

Tudo falha aberto **menos a publicacao em si**: sem banco nao ha como impedir
post duplicado, e um corte publicado duas vezes no mesmo canal e pior que um
corte nao publicado. Aqui, ao contrario do `job_registry`, o erro sobe.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional

import db
import db_models
import plataformas
import publishers
import series


def _utc(quando: Optional[datetime]) -> Optional[datetime]:
    """O SQLite devolve datetime sem fuso; tudo o que vai para o banco e UTC."""
    if quando is None:
        return None
    return quando if quando.tzinfo else quando.replace(tzinfo=timezone.utc)


class FilaError(RuntimeError):
    """Erro que o painel mostra como texto: conta inexistente, corte sem
    arquivo, publicacao repetida."""


# --------------------------------------------------------------------------- #
# Contas
# --------------------------------------------------------------------------- #

def conta_para_driver(linha, aparelho=None) -> publishers.Account:
    """A linha de `accounts` na forma que os drivers leem.

    `aparelho` e o da frota, quando a conta mora num (7.9). O consentimento
    para o driver arriscado sai DAQUI, e so daqui: modo automatico no banco
    exige a hora do consentimento (o CHECK de `device_accounts`), entao modo
    automatico e consentimento sao a mesma coisa (ADR-016)."""
    consentimentos = (frozenset({"aparelho-auto"})
                      if aparelho is not None and aparelho.modo == "automatico"
                      else frozenset())
    return publishers.Account(
        id=linha.id, platform=linha.platform, handle=linha.handle,
        credentials_ref=linha.credentials_ref, driver_pref=linha.driver_pref,
        aparelho=aparelho, consentimentos=consentimentos)


async def _aparelhos(t) -> dict:
    """Os aparelhos da frota de cada conta. Falha aberto: com a frota ilegivel,
    a conta segue pelo caminho de antes -- a fila manual e o piso."""
    try:
        import frota
        return await frota.aparelhos_das_contas(t)
    except Exception as e:
        print(f"⚠️  Frota ilegivel ({e}); as contas seguem sem os aparelhos.")
        return {}


async def _conta_do_driver(account_row) -> publishers.Account:
    async with db.tenant() as t:
        aparelho = (await _aparelhos(t)).get(account_row.id)
    return conta_para_driver(account_row, aparelho)


def _conexao(linha) -> dict:
    """O que a conta tem conectado (etapa 7.3): a credencial de publicar (o
    endereco que o driver le) e a de medir (a que o coletor procura). Sem rede:
    e so ver se o cofre responde.

    No Instagram (7.4) medir e um token colado, que vence: `medir_vencido` diz
    que ha um, mas o Instagram o recusou -- a tela pede outro.

    `tipos` (e `token`, no Instagram) diz o que ESTE motor sabe conectar: o
    site e publicado antes de o programa de quem usa ser atualizado, e um
    botao que o motor nao conhece so daria erro no clique. Sem o campo (motor
    anterior a 7.4), o site cai no que a 7.3 conectava e manda atualizar."""
    import conexoes
    import vault
    tipos = list(conexoes.TIPOS_DE.get(linha.platform, ()))
    if linha.platform == "tiktok":
        import metricas_tiktok
        from publishers import tiktok_api
        conta = conta_para_driver(linha)
        ref = tiktok_api.ref_de(conta)
        tem = vault.existe(ref, tiktok_api.CAMPOS)
        venceu = tem and publishers.vencida(ref)
        medir = metricas_tiktok.situacao(linha.handle)
        # `*_vencido` (7.11): a plataforma recusou a credencial guardada, e a
        # tela pede para conectar de novo em vez de oferecer "conectar".
        return {"publicar": tem and not venceu, "publicar_vencido": venceu,
                "medir": medir == "conectado", "medir_vencido": medir == "vencido",
                "tipos": tipos}
    if linha.platform == "instagram":
        import metricas_instagram
        situacao = metricas_instagram.situacao(linha.handle)
        return {"publicar": False, "medir": situacao == "conectado",
                "medir_vencido": situacao == "vencido", "tipos": tipos, "token": True}
    if linha.platform != "youtube":
        return {"publicar": False, "medir": False, "tipos": tipos}
    import metrics_collector
    import playlists_youtube
    tem = vault.existe(linha.credentials_ref, vault.CAMPOS)
    venceu = tem and publishers.vencida(linha.credentials_ref)
    medir = metrics_collector.situacao_de_leitura(linha.handle)
    return {"publicar": tem and not venceu, "publicar_vencido": venceu,
            "medir": medir == "conectado", "medir_vencido": medir == "vencido",
            # A playlist de cada serie (7.6): a terceira conexao, opcional.
            "organizar": playlists_youtube.credencial(linha.handle) is not None,
            "tipos": tipos}


def _conta_json(linha, canal_id: Optional[str] = None, aparelho=None) -> dict:
    conta = conta_para_driver(linha, aparelho)
    return {
        "id": linha.id,
        "platform": linha.platform,
        "handle": linha.handle,
        "driver_pref": linha.driver_pref,
        # O endereco do cofre, nunca o segredo. Ver `db_models.vault_ref`.
        "credentials_ref": linha.credentials_ref,
        "driver_agora": publishers.resolve(linha.platform, conta).id,
        "capabilities": publishers.capabilities_de(conta),
        # O canal a que a conta pertence (Fase 7), ou None se esta solta.
        "channel_id": canal_id,
        "conexao": _conexao(linha),
        # O aparelho da frota em que ela mora (7.9), ou None.
        "aparelho": ({"device_id": aparelho.device_id, "nome": aparelho.nome,
                      "modo": aparelho.modo, "limite": aparelho.limite}
                     if aparelho is not None else None),
    }


async def listar_contas() -> list:
    """As contas na ordem da tela: por plataforma (a de `plataformas.py`) e,
    dentro dela, pelo nome. Na ordem do banco, com sete plataformas (7.10), a
    lista saia embaralhada."""
    async with db.tenant() as t:
        linhas = await t.all(db_models.Account)
        canal_de = {l.account_id: l.channel_id
                    for l in await t.all(db_models.ChannelAccount)}
        aparelho_de = await _aparelhos(t)
    linhas = sorted(linhas, key=lambda l: (plataformas.ordem(l.platform), l.handle.lower()))
    return [_conta_json(l, canal_de.get(l.id), aparelho_de.get(l.id)) for l in linhas]


#: As plataformas de uma conta: as de `plataformas.py`, que o CHECK do banco
#: repete (`db_models.PLATFORMS`). As chinesas entraram na 7.10.
PLATAFORMAS = plataformas.IDS


def validar_conta(platform: str, handle: str, driver_pref: str = "auto",
                  credentials_ref: Optional[str] = None) -> None:
    """As regras de uma conta nova, num lugar so: quem cria conta pela fila e
    quem cria pelo canal (`canais.py`) recusam exatamente as mesmas coisas."""
    if platform not in PLATAFORMAS:
        raise FilaError(f"plataforma desconhecida: {platform}")
    if driver_pref not in db_models.DRIVER_PREFS:
        raise FilaError(f"preferencia de driver desconhecida: {driver_pref}")
    if not (handle or "").strip():
        raise FilaError("a conta precisa de um handle")
    if credentials_ref:
        # Valida na criacao, e nao na hora de publicar: um endereco torto
        # descoberto no meio de um lote e um corte que nao subiu por um erro de
        # digitacao feito dias antes.
        import vault
        try:
            vault.partes(credentials_ref)
        except vault.VaultError as e:
            raise FilaError(str(e))


async def acrescentar_conta(t, platform: str, handle: str, driver_pref: str = "auto",
                            credentials_ref: Optional[str] = None):
    """Valida e acrescenta a conta DENTRO da sessao de quem chama, sem commit:
    o canal cria as contas dele e as ligacoes na mesma transacao."""
    validar_conta(platform, handle, driver_pref, credentials_ref)
    existentes = await t.all(db_models.Account,
                             db_models.Account.platform == platform,
                             db_models.Account.handle == handle.strip())
    if existentes:
        raise FilaError(f"ja existe uma conta {platform}/{handle}")
    return t.add(db_models.Account(
        platform=platform, handle=handle.strip(), driver_pref=driver_pref,
        credentials_ref=credentials_ref or db_models.vault_ref(
            "env", platform, handle.strip())))


async def criar_conta(platform: str, handle: str, driver_pref: str = "auto",
                      credentials_ref: Optional[str] = None) -> dict:
    async with db.tenant() as t:
        linha = await acrescentar_conta(t, platform, handle, driver_pref, credentials_ref)
        await t.commit()
        return _conta_json(linha)


async def apagar_conta(account_id: str) -> Optional[dict]:
    """Apaga a conta e devolve o que foi junto, ou None se nao existia.

    A FK de `publications` e `ON DELETE CASCADE` (secao 7), entao apagar uma
    conta leva o historico de publicacao dela. Isso e o desenho, mas quem clica
    precisa saber: o numero volta na resposta para o painel poder perguntar
    antes, como ja faz ao apagar um projeto (que leva os cortes junto).
    """
    async with db.tenant() as t:
        linha = await t.get(db_models.Account, account_id)
        if linha is None:
            return None
        publicacoes = await t.all(
            db_models.Publication,
            db_models.Publication.account_id == account_id)
        resumo = {"handle": linha.handle, "platform": linha.platform,
                  "publicacoes_apagadas": len(publicacoes)}
        await t.session.delete(linha)
        await t.commit()
        return resumo


# --------------------------------------------------------------------------- #
# Publicar
# --------------------------------------------------------------------------- #

async def _repetido_na_plataforma(t, clip_row, account_row) -> Optional[str]:
    """A conta da MESMA plataforma que ja tem este corte, ou None.

    **Nao repetir** (etapa 7.5): "a mesma fonte ou o mesmo corte nao vai duas
    vezes, nem entre canais". O galho e um por PLATAFORMA -- o mesmo corte no
    YouTube e no TikTok e o desenho --, mas o mesmo corte em duas contas do
    YouTube e conteudo repetido nas contas de quem usa, que e o que as
    plataformas punem. O que falhou ou foi cancelado nao conta: nao foi ao ar.
    """
    from sqlalchemy import and_, select as _select
    P, A = db_models.Publication, db_models.Account
    achada = (await t.session.execute(
        _select(A.platform, A.handle)
        .select_from(P)
        .join(A, and_(A.id == P.account_id, A.tenant_id == P.tenant_id))
        .where(P.tenant_id == t.tenant_id)
        .where(P.clip_id == clip_row.id)
        .where(P.account_id != account_row.id)
        .where(A.platform == account_row.platform)
        .where(P.status.not_in(("failed", "cancelled"))))).first()
    if achada is None:
        return None
    return f"{achada[0]}/{achada[1]}"


def _recusa_da_mesma_conta(linha, account_row, como: str) -> FilaError:
    """O corte ja tem publicacao nesta conta. A que a pessoa tirou da fila nao volta
    sozinha -- nem quando ela agenda o projeto inteiro de novo: quem tirou, tirou."""
    conta = f"{account_row.platform}/{account_row.handle}"
    if linha.status == "cancelled":
        return FilaError(f"este corte foi tirado da fila de {conta}; para ele voltar, "
                         "use “pôr de volta na fila”, na Agenda")
    return FilaError(f"este corte {como} para {conta} (status: {linha.status})")


def _recusa_de_repetido(outra: str) -> FilaError:
    return FilaError(
        f"este corte ja foi para {outra}: o mesmo corte nao vai duas vezes na "
        "mesma plataforma, nem em outro canal")


async def _enviar(driver, clip, meta, opts, conta, account_row) -> tuple:
    """`driver.publish` no executor. Devolve `(resultado, driver, vencida)`.

    **A conexao que vence no meio nao perde o post** (7.11). O driver que
    descobre que a plataforma recusou a credencial a marca antes de levantar
    `ConexaoVencida`; com a marca, a cascata ja nao o escolhe, e o post vai
    para o proximo -- no fim, a fila manual, onde espera a pessoa. So quando
    nada chegou a plataforma: com o envio comecado, cair na fila manual
    poderia fazer o mesmo corte sair duas vezes, e a recusa sobe como erro.
    `vencida` e a mensagem da recusa, para quem chamou avisar.
    """
    loop = asyncio.get_event_loop()
    try:
        return (await loop.run_in_executor(None, driver.publish, clip, meta, opts, conta),
                driver, None)
    except publishers.ConexaoVencida as e:
        if not e.nada_enviado:
            raise
        outro = publishers.resolve(account_row.platform, conta)
        if outro.id == driver.id:
            raise
        resultado = await loop.run_in_executor(None, outro.publish, clip, meta, opts, conta)
        return resultado, outro, str(e)


async def publicar(clip_row, account_row, caminho_do_arquivo: str,
                   meta: publishers.PostMeta,
                   opts: Optional[publishers.PublishOptions] = None) -> dict:
    """Publica um corte numa conta e devolve a linha de `publications`.

    O driver sai de `publishers.resolve`, que so devolve driver de risco zero
    (ADR-010). O chamador nao escolhe.
    """
    opts = opts or publishers.PublishOptions()
    conta = await _conta_do_driver(account_row)
    driver = publishers.resolve(account_row.platform, conta)

    async with db.tenant() as t:
        repetida = await t.all(
            db_models.Publication,
            db_models.Publication.clip_id == clip_row.id,
            db_models.Publication.account_id == account_row.id)
        if repetida:
            raise _recusa_da_mesma_conta(repetida[0], account_row, "ja foi")
        outra = await _repetido_na_plataforma(t, clip_row, account_row)
        if outra:
            raise _recusa_de_repetido(outra)
        linha = t.add(db_models.Publication(
            clip_id=clip_row.id, account_id=account_row.id,
            driver=driver.id, status="publishing",
            scheduled_at=None))
        await t.commit()
        pub_id = linha.id

    clip = publishers.RenderedClip(
        path=caminho_do_arquivo,
        job_id=clip_row.job_id,
        index=int((clip_row.rubric_json or {}).get("clip_index") or 0),
        title=meta.title,
        clip_id=clip_row.id)

    try:
        # `publish()` e sincrono de proposito (ADR-010) e sobe um arquivo pela
        # rede. Roda-lo no loop travaria o polling de todo mundo durante o
        # upload; o executor e o mesmo recurso que o ZIP do pacote usa.
        #
        # E so ELE vai para a thread: o resto desta funcao fala com o banco, e
        # o engine async esta preso ao loop que o criou -- um `asyncio.run`
        # dentro da thread criaria um segundo loop e a conexao pertenceria ao
        # errado.
        EM_VOO.add(pub_id)
        resultado, driver, vencida = await _enviar(driver, clip, meta, opts, conta, account_row)
    except publishers.PublisherError as e:
        await _fechar(pub_id, status="failed")
        raise FilaError(str(e)) from e
    except Exception as e:
        await _fechar(pub_id, status="failed")
        raise FilaError(f"{type(e).__name__}: {e}") from e
    finally:
        EM_VOO.discard(pub_id)

    await _fechar(pub_id, status=resultado.status,
                  remote_id=resultado.remote_id, url=resultado.url, driver=driver.id)
    return {
        "id": pub_id,
        "driver": driver.id,
        "status": resultado.status,
        "ok": resultado.ok,
        "remote_id": resultado.remote_id,
        "url": resultado.url,
        "detail": resultado.detail,
        "artifacts": list(resultado.artifacts),
        "conexao_vencida": vencida,
    }


# --------------------------------------------------------------------------- #
# Agendar (Fase 4, bloco 4.4)
# --------------------------------------------------------------------------- #

async def agendar(clip_row, account_row, quando) -> dict:
    """Enfileira um corte para publicar mais tarde, em vez de agora.

    A linha nasce `scheduled` com `scheduled_at` preenchido -- que e a coluna
    que a secao 7 poe ali exatamente para isto. **`scheduled_at` nulo continua
    significando "fila manual"**: o driver `manual` termina em `scheduled` sem
    data porque espera uma pessoa, e nao um horario. Duas esperas diferentes no
    mesmo status, distinguidas pela data, sem inventar um status novo.
    """
    async with db.tenant() as t:
        repetida = await t.all(
            db_models.Publication,
            db_models.Publication.clip_id == clip_row.id,
            db_models.Publication.account_id == account_row.id)
        if repetida:
            raise _recusa_da_mesma_conta(repetida[0], account_row, "ja esta na fila")
        outra = await _repetido_na_plataforma(t, clip_row, account_row)
        if outra:
            raise _recusa_de_repetido(outra)
        conta = conta_para_driver(account_row, (await _aparelhos(t)).get(account_row.id))
        driver = publishers.resolve(account_row.platform, conta)
        linha = t.add(db_models.Publication(
            clip_id=clip_row.id, account_id=account_row.id,
            driver=driver.id, status="scheduled", scheduled_at=quando))
        await t.commit()
        return {"id": linha.id, "driver": driver.id,
                "scheduled_at": quando.isoformat()}


async def devidas(agora) -> list:
    """As publicacoes agendadas cuja hora chegou, da mais antiga para a mais
    nova.

    **Atravessa os tenants de proposito** (`db.session`, nao `db.tenant()`): o
    laco e do servidor, nao de uma requisicao, e nao ha sessao de onde tirar um
    escopo. Quem devolve cada linha ao tenant dela e o chamador, antes de
    publicar -- e e por isso que o `tenant_id` volta junto.
    """
    from sqlalchemy import select as _select
    async with db.session() as s:
        achadas = await s.execute(
            _select(db_models.Publication)
            .where(db_models.Publication.status == "scheduled")
            .where(db_models.Publication.scheduled_at.is_not(None))
            .where(db_models.Publication.scheduled_at <= agora)
            .order_by(db_models.Publication.scheduled_at))
        return [{"id": p.id, "tenant_id": p.tenant_id, "clip_id": p.clip_id,
                 "account_id": p.account_id, "driver": p.driver,
                 "scheduled_at": _utc(p.scheduled_at)}
                for p in achadas.scalars().all()]


#: Quanto para tras os posts de uma conta contam para a agenda. O espacamento
#: e de horas e o teto e do dia local, entao dois dias cobrem os dois.
JANELA_DOS_POSTS_RECENTES = timedelta(hours=48)


async def ocupados_das_contas(conta_ids: Iterable[str], agora: datetime,
                              tenant_id: Optional[str] = None) -> dict:
    """`{conta: [horarios]}`: o que cada conta ja tem, para a agenda respeitar.

    Tres coisas contam: o post de verdade dos ultimos dois dias
    (`publication_posts`), o que esta subindo agora (`publishing`, contado como
    agora) e o agendado que ainda nao venceu. O vencido nao entra: e ele que
    esta sendo decidido.

    **Sessao crua, e por isso o filtro e explicito**: o laco do agendador e do
    servidor e atravessa os tenants, como `devidas()`; quem chama de uma
    requisicao passa o `tenant_id` dela.
    """
    from sqlalchemy import and_, or_, select as _select
    ids = [c for c in dict.fromkeys(conta_ids) if c]
    if not ids:
        return {}
    agora = _utc(agora)
    P, Post = db_models.Publication, db_models.PublicationPost
    abertas = (_select(P.account_id, P.status, P.scheduled_at)
               .where(P.account_id.in_(ids))
               .where(or_(P.status == "publishing",
                          and_(P.status == "scheduled",
                               P.scheduled_at.is_not(None),
                               P.scheduled_at > agora))))
    postadas = (_select(P.account_id, Post.posted_at)
                .join(Post, and_(Post.publication_id == P.id,
                                 Post.tenant_id == P.tenant_id))
                .where(P.account_id.in_(ids))
                .where(Post.posted_at >= agora - JANELA_DOS_POSTS_RECENTES))
    if tenant_id:
        abertas = abertas.where(P.tenant_id == tenant_id)
        postadas = postadas.where(P.tenant_id == tenant_id)
    ocupados: dict = {}
    async with db.session() as s:
        for conta, status, marcada in (await s.execute(abertas)).all():
            quando = agora if status == "publishing" else _utc(marcada)
            ocupados.setdefault(conta, []).append(quando)
        for conta, postada in (await s.execute(postadas)).all():
            ocupados.setdefault(conta, []).append(_utc(postada))
    return ocupados


async def reagendar(pub_id: str, quando: datetime) -> bool:
    """Muda a hora de uma publicacao que ainda espera.

    UPDATE condicional, como `reservar()`: se a outra instancia ja pegou a
    linha para publicar, a hora nova nao a desfaz.
    """
    from sqlalchemy import update as _update
    async with db.session() as s:
        r = await s.execute(
            _update(db_models.Publication)
            .where(db_models.Publication.id == pub_id)
            .where(db_models.Publication.status == "scheduled")
            .values(scheduled_at=_utc(quando).astimezone(timezone.utc)))
        await s.commit()
        return (r.rowcount or 0) > 0


async def reservar(pub_id: str, agora: Optional[datetime] = None) -> bool:
    """Marca a publicacao como `publishing` **so se ainda estava `scheduled`**.

    E um UPDATE condicional, e nao um leia-e-escreva, porque durante um deploy
    ha DUAS instancias com o mesmo banco e o mesmo laco. Quem conseguir mudar a
    linha publica; a outra recebe zero linhas afetadas e segue. Sem isto o mesmo
    corte subiria duas vezes -- e a unicidade `(corte, conta)` nao pega esse
    caso, porque a linha e a mesma.

    Com `agora`, so reserva o que de fato venceu: se a triagem da outra
    instancia acabou de reespalhar a linha para amanha, ela nao sai hoje.
    """
    from sqlalchemy import update as _update
    consulta = (_update(db_models.Publication)
                .where(db_models.Publication.id == pub_id)
                .where(db_models.Publication.status == "scheduled"))
    if agora is not None:
        consulta = consulta.where(db_models.Publication.scheduled_at <= _utc(agora))
    async with db.session() as s:
        r = await s.execute(consulta.values(status="publishing"))
        await s.commit()
        return (r.rowcount or 0) > 0


async def publicar_reservada(pub_id: str, clip_row, account_row,
                             caminho_do_arquivo: str,
                             meta: publishers.PostMeta,
                             opts: Optional[publishers.PublishOptions] = None) -> dict:
    """Executa uma publicacao que `reservar()` ja marcou como `publishing`.

    Nao cria linha nem confere repeticao: as duas coisas aconteceram no
    `agendar()`, dias antes. O que resta e chamar o driver e fechar a linha.
    """
    opts = opts or publishers.PublishOptions()
    conta = await _conta_do_driver(account_row)
    driver = publishers.resolve(account_row.platform, conta)
    clip = publishers.RenderedClip(
        path=caminho_do_arquivo, job_id=clip_row.job_id,
        index=int((clip_row.rubric_json or {}).get("clip_index") or 0),
        title=meta.title, clip_id=clip_row.id)
    EM_VOO.add(pub_id)
    try:
        resultado, driver, vencida = await _enviar(driver, clip, meta, opts, conta, account_row)
    except publishers.PublisherError as e:
        await _fechar(pub_id, status="failed")
        raise FilaError(str(e)) from e
    except Exception as e:
        await _fechar(pub_id, status="failed")
        raise FilaError(f"{type(e).__name__}: {e}") from e
    finally:
        EM_VOO.discard(pub_id)
    await _fechar(pub_id, status=resultado.status,
                  remote_id=resultado.remote_id, url=resultado.url, driver=driver.id)
    return {"id": pub_id, "driver": driver.id, "status": resultado.status,
            "ok": resultado.ok, "url": resultado.url, "detail": resultado.detail,
            "conexao_vencida": vencida}


async def _registrar_post(t, pub_id: str, url: Optional[str] = None,
                          quando: Optional[datetime] = None) -> None:
    """Grava que a publicacao foi ao ar, agora (ou em `quando`), com o link se
    houver.

    Uma linha por publicacao: um segundo "ja publiquei" corrige o link, nao
    cria outro post -- e nao muda a hora, que e o que a trava do agendador le.
    """
    existentes = await t.all(db_models.PublicationPost,
                             db_models.PublicationPost.publication_id == pub_id)
    if existentes:
        if url:
            existentes[0].url = url
        return
    hora = {"posted_at": _utc(quando)} if quando is not None else {}
    t.add(db_models.PublicationPost(publication_id=pub_id, url=url or None, **hora))


async def _fechar(pub_id: str, status: str,
                  remote_id: Optional[str] = None,
                  url: Optional[str] = None,
                  driver: Optional[str] = None) -> None:
    async with db.tenant() as t:
        linha = await t.get(db_models.Publication, pub_id)
        if linha is None:
            return
        linha.status = status if status in db_models.PUB_STATUSES else "failed"
        # O driver que DE FATO publicou: o agendado e escolhido no dia de
        # agendar, e a conta pode ter ido para um aparelho da frota depois.
        if driver in db_models.DRIVERS:
            linha.driver = driver
        if remote_id:
            linha.remote_id = remote_id
        if linha.status == "scheduled":
            # O driver entregou a fila manual: a linha agora espera uma
            # PESSOA, nao uma hora -- e `scheduled_at` nulo e o que diz isso.
            # Com a hora antiga ainda marcada, o laco a veria vencida de novo
            # no minuto seguinte e entregaria outra vez, a cada minuto, para
            # sempre. Foi o que acontecia ate a etapa 7.3.
            linha.scheduled_at = None
        elif linha.status == "published":
            await _registrar_post(t, pub_id, url)
        await t.commit()


async def marcar_publicado(pub_id: str, remote_id: Optional[str] = None,
                           url: Optional[str] = None,
                           quando: Optional[datetime] = None) -> bool:
    """O botao "ja publiquei" da fila manual.

    O driver `manual` termina em `scheduled` porque nao tem como saber que a
    pessoa apertou publicar. Este e o unico caminho que move a linha para
    `published`, e ele e humano de proposito.

    Desde a 7.3 ele guarda o link do post (`publication_posts`): sem ele, o que
    se posta a mao nunca e medido. Repetir o botao numa linha ja publicada
    corrige o link.

    `quando` e de quem confere uma copia restaurada (7.12): o post saiu na hora
    da agenda, dias atras, e nao agora -- e a hora de agora faria a trava do
    agendador segurar o proximo a toa.
    """
    async with db.tenant() as t:
        linha = await t.get(db_models.Publication, pub_id)
        if linha is None:
            return False
        linha.status = "published"
        if remote_id:
            linha.remote_id = remote_id
        await _registrar_post(t, pub_id, url, quando)
        await t.commit()
        return True


async def plataforma_da_publicacao(pub_id: str) -> Optional[str]:
    """A plataforma da conta desta publicacao, ou None se ela nao existe."""
    async with db.tenant() as t:
        linha = await t.get(db_models.Publication, pub_id)
        if linha is None:
            return None
        conta = await t.get(db_models.Account, linha.account_id)
        return conta.platform if conta else None


#: As publicacoes que ESTE processo esta enviando agora. Uma linha `publishing`
#: fora daqui por muito tempo ficou presa: o motor reiniciou no meio do envio,
#: e ninguem mais vai fecha-la (`destravar_presas`).
EM_VOO: set = set()
#: Quanto tempo uma publicacao pode ficar `publishing` sem ninguem deste
#: processo cuidando dela. Um corte sobe em segundos; o dreno de um deploy
#: termina em 14 minutos -- trinta e folga para os dois.
PRESA_APOS = timedelta(minutes=30)
_VISTA_SUBINDO: dict = {}


async def destravar_presas(agora: datetime) -> list:
    """Vira `failed` a publicacao presa em `publishing` (7.6), e devolve quais.

    Um reinicio no meio do envio deixava a linha "subindo" para sempre: a fila
    mostrava "subindo" dias depois, e uma serie parava inteira atras dela, sem
    botao nenhum que a destravasse. `failed` e o estado que pede a pessoa --
    tentar de novo ou pular --, e nunca e automatico: o envio pode ter chegado
    ao YouTube antes do reinicio, e so quem olha o canal sabe.

    A contagem e da primeira vez que ESTE processo viu a linha subindo sem
    estar enviando-a, e nao de um relogio no banco (nao ha coluna para isso).
    Sessao crua: o laco atravessa tenants.
    """
    from sqlalchemy import select as _select, update as _update
    P = db_models.Publication
    async with db.session() as s:
        subindo = [r[0] for r in (await s.execute(
            _select(P.id).where(P.status == "publishing"))).all()]
    for pid in list(_VISTA_SUBINDO):
        if pid not in subindo or pid in EM_VOO:
            _VISTA_SUBINDO.pop(pid, None)
    presas = []
    for pid in subindo:
        if pid in EM_VOO:
            continue
        desde = _VISTA_SUBINDO.setdefault(pid, agora)
        if agora - desde >= PRESA_APOS:
            presas.append(pid)
    if not presas:
        return []
    async with db.session() as s:
        await s.execute(_update(P).where(P.id.in_(presas))
                        .where(P.status == "publishing").values(status="failed"))
        await s.commit()
    for pid in presas:
        _VISTA_SUBINDO.pop(pid, None)
    print(f"⚠️  Agendador: {len(presas)} publicacao(oes) presa(s) subindo ha mais de "
          f"{int(PRESA_APOS.total_seconds() // 60)} min viraram 'falhou' (o motor "
          "reiniciou no meio do envio?). Confira na plataforma antes de tentar de novo.")
    return presas


async def conta_da_tirada(pub_id: str) -> Optional[str]:
    """A conta de um corte que a pessoa tirou da fila, e que volta como quem agenda:
    na proxima janela livre dela. None para o resto, que volta com a hora de agora --
    o que falhou ja tinha a vez dele, e a parte de uma serie segura as seguintes."""
    async with db.tenant() as t:
        linha = await t.get(db_models.Publication, pub_id)
        if linha is None or linha.status != "cancelled":
            return None
        parte = await t.all(db_models.SeriesPart,
                            db_models.SeriesPart.clip_id == linha.clip_id)
        return None if parte else linha.account_id


async def tentar_de_novo(pub_id: str, quando: datetime) -> Optional[dict]:
    """O que falhou (7.6), ou o que a pessoa tirou da fila (7.12), volta para ela
    na hora `quando`, e o agendador a leva pela trava de sempre -- e, numa serie,
    na ordem das partes. None quando nao existe.

    Sem isto nao havia volta: a unicidade (corte, conta) recusa agendar de novo,
    e numa serie isso era um buraco para sempre. A decisao e da pessoa, e nao
    automatica, pelo mesmo motivo de `destravar_presas`: o envio pode ter chegado
    a plataforma.
    """
    async with db.tenant() as t:
        linha = await t.get(db_models.Publication, pub_id)
        if linha is None:
            return None
        if linha.status not in ("failed", "cancelled"):
            raise FilaError("só volta para a fila o que falhou ou foi tirado dela")
        # Enquanto estava fora da fila, o corte pode ter ido para outra conta.
        outra = await _repetido_na_plataforma(
            t, await t.get(db_models.Clip, linha.clip_id),
            await t.get(db_models.Account, linha.account_id))
        if outra:
            raise _recusa_de_repetido(outra)
        linha.status = "scheduled"
        linha.scheduled_at = _utc(quando)
        await t.commit()
        return {"id": linha.id, "status": "scheduled",
                "scheduled_at": _utc(quando).isoformat()}


async def linhas_das_series(pendentes: list) -> list:
    """As publicacoes das series que tem parte entre `pendentes`, nas contas
    delas (7.6): o que `series.planos` le para decidir a ordem.

    Sessao crua, como `devidas()`: o laco do agendador atravessa os tenants.
    """
    from sqlalchemy import and_, select as _select
    clip_ids = {p["clip_id"] for p in pendentes if p.get("clip_id")}
    if not clip_ids:
        return []
    SP, P = db_models.SeriesPart, db_models.Publication
    async with db.session() as s:
        series_ids = {r[0] for r in (await s.execute(
            _select(SP.series_id).where(SP.clip_id.in_(clip_ids)))).all()}
        if not series_ids:
            return []
        contas = {p["account_id"] for p in pendentes}
        achadas = (await s.execute(
            _select(P.id, P.tenant_id, P.clip_id, P.account_id, P.status,
                    P.scheduled_at, SP.series_id, SP.part)
            .join(SP, and_(SP.clip_id == P.clip_id, SP.tenant_id == P.tenant_id))
            .where(SP.series_id.in_(series_ids))
            .where(P.account_id.in_(contas)))).all()
    return [{"id": i, "tenant_id": t, "clip_id": c, "account_id": a, "status": st,
             "scheduled_at": _utc(q), "serie_id": se, "parte": pa}
            for (i, t, c, a, st, q, se, pa) in achadas]


# --------------------------------------------------------------------------- #
# A playlist de cada serie no YouTube (7.6)
# --------------------------------------------------------------------------- #
#
# Sessao crua, como `devidas()`: quem arruma as playlists e o laco do agendador,
# que atravessa os tenants. Quem grava repoe o tenant de cada linha.

async def partes_no_youtube() -> list:
    """As publicacoes de partes de series em contas do YouTube, com o que a
    playlist precisa: a conta, o id do video, a parte e a serie."""
    from sqlalchemy import and_, select as _select
    P, SP, S, A = (db_models.Publication, db_models.SeriesPart, db_models.Series,
                   db_models.Account)
    async with db.session() as s:
        achadas = (await s.execute(
            _select(P.id, P.tenant_id, P.account_id, A.handle, P.status, P.remote_id,
                    SP.series_id, SP.part, S.name, S.language)
            .join(SP, and_(SP.clip_id == P.clip_id, SP.tenant_id == P.tenant_id))
            .join(S, and_(S.id == SP.series_id, S.tenant_id == SP.tenant_id))
            .join(A, and_(A.id == P.account_id, A.tenant_id == P.tenant_id))
            .where(A.platform == "youtube"))).all()
    return [{"id": i, "tenant_id": t, "account_id": a, "handle": h, "status": st,
             "remote_id": r, "serie_id": se, "parte": pa, "nome": n, "idioma": lg}
            for (i, t, a, h, st, r, se, pa, n, lg) in achadas]


async def playlists_e_itens() -> tuple:
    """`({(tenant, serie, conta): (linha, playlist_id)}, {publicacoes que ja
    estao numa playlist})`."""
    from sqlalchemy import select as _select
    SPL, SPI = db_models.SeriesPlaylist, db_models.SeriesPlaylistItem
    async with db.session() as s:
        listas = (await s.execute(_select(SPL.tenant_id, SPL.series_id, SPL.account_id,
                                          SPL.id, SPL.playlist_id))).all()
        itens = (await s.execute(_select(SPI.publication_id))).all()
    return ({(t, se, a): (i, pl) for (t, se, a, i, pl) in listas},
            {r[0] for r in itens})


async def gravar_playlist(tenant_id: str, serie_id: str, account_id: str,
                          playlist_id: str) -> str:
    async with db.tenant(tenant_id) as t:
        linha = t.add(db_models.SeriesPlaylist(series_id=serie_id, account_id=account_id,
                                               playlist_id=playlist_id))
        await t.commit()
        return linha.id


async def gravar_item_da_playlist(tenant_id: str, playlist_row: str, pub_id: str,
                                  item_id: Optional[str]) -> None:
    async with db.tenant(tenant_id) as t:
        t.add(db_models.SeriesPlaylistItem(series_playlist_id=playlist_row,
                                           publication_id=pub_id, item_id=item_id or None))
        await t.commit()


async def esquecer_playlist(tenant_id: str, playlist_row: str) -> None:
    """A playlist foi apagada no YouTube: sai daqui (e os itens com ela, pelo
    CASCADE), e a proxima volta cria outra com as partes que ja sairam."""
    async with db.tenant(tenant_id) as t:
        linha = await t.get(db_models.SeriesPlaylist, playlist_row)
        if linha is not None:
            await t.session.delete(linha)
            await t.commit()


async def cancelar(pub_id: str) -> bool:
    async with db.tenant() as t:
        linha = await t.get(db_models.Publication, pub_id)
        if linha is None:
            return False
        if linha.status == "published":
            raise FilaError("o que ja foi publicado nao volta para a fila; "
                            "apague o post na plataforma")
        linha.status = "cancelled"
        await t.commit()
        return True


# --------------------------------------------------------------------------- #
# Metricas (Fase 5)
# --------------------------------------------------------------------------- #

def duracao_do_corte(rubrica: Optional[dict]) -> Optional[float]:
    """A duracao do corte em segundos, pelos segundos exatos da rubrica."""
    try:
        inicio = float((rubrica or {}).get("start_s"))
        fim = float((rubrica or {}).get("end_s"))
    except (TypeError, ValueError):
        return None
    return round(fim - inicio, 3) if fim > inicio else None


async def publicadas_com_remote_id() -> list:
    """As publicacoes que existem na plataforma e podem ser medidas.

    **Atravessa os tenants** (`db.session`), como `devidas()`: o coletor e do
    servidor e nao tem sessao de onde tirar escopo. O `tenant_id` volta junto
    para quem chamar devolver cada linha ao tenant dela antes de gravar.

    So `published` e so com `remote_id`: uma linha na fila manual nao tem video
    do outro lado para medir, e medir o que nao foi publicado registraria zero
    views como se fosse resultado.

    A plataforma vem junto porque e ELA que diz de onde medir, e nao o driver:
    um video do YouTube postado a mao, com o link registrado no "ja
    publiquei", mede igual a um que subiu pela API. O `@` da conta diz qual
    credencial usar, e a duracao do corte e o que faz do tempo medio assistido
    do Instagram uma retencao (7.4).
    """
    from sqlalchemy import and_, select as _select
    P, A, C = db_models.Publication, db_models.Account, db_models.Clip
    async with db.session() as s:
        achadas = await s.execute(
            _select(P, A.platform, A.handle, C.rubric_json)
            .join(A, and_(A.id == P.account_id, A.tenant_id == P.tenant_id))
            .join(C, and_(C.id == P.clip_id, C.tenant_id == P.tenant_id))
            .where(P.status == "published")
            .where(P.remote_id.is_not(None)))
        return [{"id": p.id, "tenant_id": p.tenant_id, "driver": p.driver,
                 "remote_id": p.remote_id, "account_id": p.account_id,
                 "platform": plataforma, "handle": handle,
                 "duracao_s": duracao_do_corte(rubrica),
                 # O titulo, para o aviso de um video recusado (7.11).
                 "titulo": (rubrica or {}).get("video_title_for_youtube_short")}
                for p, plataforma, handle, rubrica in achadas.all()]


#: Os numeros de uma leitura alem de views e retencao (`metric_details`, 7.4).
DETALHES = ("likes", "comments", "shares", "saves", "avg_watch_s")


def _nao_negativo(valor, tipo=int):
    """O numero, ou None. Negativo tambem vira None: o CHECK da coluna o
    recusaria, e uma resposta estranha da plataforma derrubaria a gravacao."""
    if valor is None or isinstance(valor, bool):
        return None
    try:
        numero = tipo(valor)
    except (TypeError, ValueError):
        return None
    return numero if numero >= 0 else None


async def gravar_metrica(publication_id: str, views=None,
                         retention_pct=None, **detalhes) -> Optional[str]:
    """Acrescenta uma leitura. **Nunca atualiza a anterior.**

    `metrics` e serie temporal, nao cache: retencao matura em dias, e o valor de
    24 h depois e uma informacao diferente do de uma semana depois. A secao 7 poe
    `collected_at` na tabela e NAO poe unicidade por publicacao exatamente por
    isso -- sobrescrever jogaria fora a unica dimensao que torna a tabela util.

    Uma leitura sem nenhum numero nao vira linha: ela nao diz nada e sujaria a
    media com uma amostra vazia.

    `detalhes` sao os de `DETALHES` (curtidas, comentarios, compartilhamentos,
    salvamentos, tempo medio assistido), gravados em `metric_details` na mesma
    transacao. Nome fora da lista levanta: um numero que o coletor mede e
    ninguem guarda e um bug, nao um detalhe.
    """
    desconhecidos = set(detalhes) - set(DETALHES)
    if desconhecidos:
        raise TypeError(f"detalhe desconhecido: {', '.join(sorted(desconhecidos))}")
    views = _nao_negativo(views)
    retention_pct = _nao_negativo(retention_pct, float)
    if retention_pct is not None:
        retention_pct = min(100.0, retention_pct)
    extra = {k: _nao_negativo(v, float if k == "avg_watch_s" else int)
             for k, v in detalhes.items()}
    extra = {k: v for k, v in extra.items() if v is not None}
    if views is None and retention_pct is None and not extra:
        return None
    async with db.tenant() as t:
        linha = t.add(db_models.Metric(publication_id=publication_id,
                                       views=views, retention_pct=retention_pct))
        if extra:
            await t.flush()
            t.add(db_models.MetricDetail(metric_id=linha.id, **extra))
        await t.commit()
        return linha.id


async def galhos_publicados() -> list:
    """Os galhos que foram ao ar, cada um com as leituras dele (7.4).

    Um item por publicacao `published` deste tenant: o corte (titulo, score,
    job), a conta (plataforma, @), o canal da conta, quando foi ao ar e o link,
    e todas as leituras de `metrics` com os detalhes de `metric_details`, da
    mais antiga para a mais nova. E a materia-prima do `analises.py`, que e
    puro. Seis consultas, uma por tabela -- e nao uma por publicacao.
    """
    async with db.tenant() as t:
        publicacoes = await t.all(db_models.Publication,
                                  db_models.Publication.status == "published")
        cortes = {c.id: c for c in await t.all(db_models.Clip)}
        contas = {a.id: a for a in await t.all(db_models.Account)}
        canal_de = {l.account_id: l.channel_id
                    for l in await t.all(db_models.ChannelAccount)}
        posts = {p.publication_id: p for p in await t.all(db_models.PublicationPost)}
        leituras = await t.all(db_models.Metric)
        detalhes = {d.metric_id: d for d in await t.all(db_models.MetricDetail)}

    por_publicacao: dict = {}
    for m in leituras:
        d = detalhes.get(m.id)
        por_publicacao.setdefault(m.publication_id, []).append({
            "views": m.views, "retention_pct": m.retention_pct,
            **{campo: getattr(d, campo) if d else None for campo in DETALHES},
            "collected_at": _utc(m.collected_at).isoformat() if m.collected_at else None,
        })

    saida = []
    for pub in publicacoes:
        corte = cortes.get(pub.clip_id)
        conta = contas.get(pub.account_id)
        rubrica = (corte.rubric_json or {}) if corte else {}
        post = posts.get(pub.id)
        # Sem linha em `publication_posts` (publicado antes da 7.3), a hora do
        # post e a da publicacao: e o que se sabe.
        postado = post.posted_at if post and post.posted_at else pub.created_at
        linhas = sorted(por_publicacao.get(pub.id, []), key=lambda l: l["collected_at"] or "")
        saida.append({
            "publication_id": pub.id,
            "clip_id": pub.clip_id,
            "job_id": corte.job_id if corte else None,
            "clip_index": rubrica.get("clip_index"),
            "titulo": rubrica.get("video_title_for_youtube_short"),
            "score": corte.score if corte else None,
            "account_id": pub.account_id,
            "platform": conta.platform if conta else None,
            "handle": conta.handle if conta else None,
            "channel_id": canal_de.get(pub.account_id),
            "posted_at": _utc(postado).isoformat() if postado else None,
            "url": post.url if post else None,
            "remote_id": pub.remote_id,
            "leituras": linhas,
        })
    return saida


# --------------------------------------------------------------------------- #
# O que a plataforma marcou num post (7.11)
# --------------------------------------------------------------------------- #

async def marcar_situacao(pub_id: str, situacao: Optional[dict],
                          agora: Optional[datetime] = None) -> Optional[str]:
    """Grava o que a plataforma disse de um post ja publicado
    (`publication_flags`). Devolve o que mudou:

    - `"nova"`: a marca e nova, ou trocou de motivo -- e o que vira aviso;
    - `"mesma"`: a mesma marca de antes (so `seen_at` anda);
    - `"limpa"`: o video voltou a ficar de pe (a reivindicacao foi retirada);
    - None: nada a gravar.
    """
    agora = _utc(agora or datetime.now(timezone.utc))
    F = db_models.PublicationFlag
    async with db.tenant() as t:
        existentes = await t.all(F, F.publication_id == pub_id)
        linha = existentes[0] if existentes else None
        if not situacao or situacao.get("kind") not in db_models.FLAG_KINDS:
            if linha is not None and linha.cleared_at is None:
                linha.cleared_at = agora
                await t.commit()
                return "limpa"
            return None
        kind, reason = situacao["kind"], (situacao.get("reason") or None)
        if linha is None:
            t.add(F(publication_id=pub_id, kind=kind, reason=reason,
                    first_seen_at=agora, seen_at=agora))
            await t.commit()
            return "nova"
        mudou = (linha.kind, linha.reason) != (kind, reason) or linha.cleared_at is not None
        linha.kind, linha.reason, linha.seen_at = kind, reason, agora
        if mudou:
            linha.first_seen_at, linha.cleared_at = agora, None
        await t.commit()
        return "nova" if mudou else "mesma"


async def marcas_ativas() -> list:
    """As marcas de pe (sem `cleared_at`) deste tenant, com o post e a conta."""
    F, P = db_models.PublicationFlag, db_models.Publication
    async with db.tenant() as t:
        marcas = await t.all(F, F.cleared_at.is_(None))
        if not marcas:
            return []
        publicacoes = {p.id: p for p in await t.all(
            P, P.id.in_([m.publication_id for m in marcas]))}
        cortes = {c.id: c for c in await t.all(db_models.Clip)}
        posts = {p.publication_id: p for p in await t.all(db_models.PublicationPost)}
    saida = []
    for m in marcas:
        pub = publicacoes.get(m.publication_id)
        if pub is None:
            continue
        corte = cortes.get(pub.clip_id)
        post = posts.get(pub.id)
        saida.append({
            "publication_id": pub.id, "account_id": pub.account_id,
            "kind": m.kind, "reason": m.reason,
            "titulo": ((corte.rubric_json or {}).get("video_title_for_youtube_short")
                       if corte else None),
            "url": post.url if post else None,
            "desde": _utc(m.first_seen_at).isoformat() if m.first_seen_at else None,
        })
    saida.sort(key=lambda x: x["desde"] or "", reverse=True)
    return saida


async def resumo_por_conta(agora: Optional[datetime] = None, dias: int = 7) -> dict:
    """`{account_id: {...}}`: o ultimo post de cada conta e o que falhou nos
    ultimos `dias` (7.11, a saude das contas). Uma consulta por tabela."""
    agora = _utc(agora or datetime.now(timezone.utc))
    desde = agora - timedelta(days=dias)
    P, Post = db_models.Publication, db_models.PublicationPost
    async with db.tenant() as t:
        publicacoes = await t.all(P)
        posts = {p.publication_id: p for p in await t.all(Post)}
    saida: dict = {}
    for pub in publicacoes:
        conta = saida.setdefault(pub.account_id, {
            "ultimo_post": None, "url_do_ultimo": None, "falhas": 0,
            "na_fila": 0, "agendadas": 0})
        post = posts.get(pub.id)
        if post is not None and post.posted_at:
            quando = _utc(post.posted_at)
            if conta["ultimo_post"] is None or quando.isoformat() > conta["ultimo_post"]:
                conta["ultimo_post"], conta["url_do_ultimo"] = quando.isoformat(), post.url
        if pub.status == "failed":
            # A publicacao nao guarda quando falhou: vale a hora marcada, ou a
            # de criacao -- o que se sabe.
            quando = _utc(pub.scheduled_at or pub.created_at)
            if quando and quando >= desde:
                conta["falhas"] += 1
        elif pub.status == "scheduled":
            if pub.scheduled_at is None:
                conta["na_fila"] += 1
            else:
                conta["agendadas"] += 1
    return saida


async def proximas_agendadas(agora: Optional[datetime] = None) -> dict:
    """`{tenant_id: alvo}`: o proximo post AGENDADO de cada tenant, o mais cedo
    que ainda nao venceu -- o que o vigia dos avisos vigia (7.11).

    Sessao crua, como `devidas()`: o laco do agendador atravessa os tenants.
    """
    from sqlalchemy import select as _select
    agora = _utc(agora or datetime.now(timezone.utc))
    P, A, C = db_models.Publication, db_models.Account, db_models.Clip
    async with db.session() as s:
        linhas = (await s.execute(
            _select(P.id, P.tenant_id, P.scheduled_at, A.platform, A.handle, C.rubric_json)
            .join(A, (A.id == P.account_id) & (A.tenant_id == P.tenant_id))
            .join(C, (C.id == P.clip_id) & (C.tenant_id == P.tenant_id))
            .where(P.status == "scheduled")
            .where(P.scheduled_at.is_not(None))
            .where(P.scheduled_at > agora)
            .order_by(P.scheduled_at))).all()
    saida: dict = {}
    for pub_id, tenant, quando, plataforma, handle, rubrica in linhas:
        if tenant in saida:
            continue
        saida[tenant] = {"quando": _utc(quando), "pub_id": pub_id, "plataforma": plataforma,
                         "handle": handle,
                         "titulo": (rubrica or {}).get("video_title_for_youtube_short")}
    return saida


async def agenda_inteira() -> list:
    """Todo post com hora marcada desta instalacao, do mais cedo ao mais tarde: o
    que a pessoa confere depois que uma copia volta (7.12). Sessao crua, como
    `devidas()`: a copia e da instalacao inteira, e nao de um tenant."""
    from sqlalchemy import select as _select
    P, A, C = db_models.Publication, db_models.Account, db_models.Clip
    async with db.session() as s:
        linhas = (await s.execute(
            _select(P.id, P.tenant_id, P.scheduled_at, A.platform, A.handle,
                    C.job_id, C.rubric_json)
            .join(A, (A.id == P.account_id) & (A.tenant_id == P.tenant_id))
            .join(C, (C.id == P.clip_id) & (C.tenant_id == P.tenant_id))
            .where(P.status == "scheduled")
            .where(P.scheduled_at.is_not(None))
            .order_by(P.scheduled_at))).all()
    return [{"id": i, "tenant_id": tenant, "quando": _utc(quando), "plataforma": plataforma,
             "handle": handle, "job_id": job_id, "corte": (rubrica or {}).get("clip_index"),
             "titulo": (rubrica or {}).get("video_title_for_youtube_short")}
            for i, tenant, quando, plataforma, handle, job_id, rubrica in linhas]


async def ultimo_post() -> Optional[datetime]:
    """Quando foi ao ar o post mais recente desta instalacao, de qualquer
    tenant: a copia de seguranca sai logo depois de um (7.12). None sem nenhum."""
    from sqlalchemy import func as _func, select as _select
    async with db.session() as s:
        quando = (await s.execute(
            _select(_func.max(db_models.PublicationPost.posted_at)))).scalar()
    return _utc(quando) if quando else None


async def descrever(pub_ids: Iterable[str]) -> dict:
    """`{pub_id: {tenant_id, account_id, plataforma, handle, titulo}}`: o que
    um aviso precisa dizer de publicacoes que so se conhece pelo id (as presas
    que `destravar_presas` soltou, por exemplo). Sessao crua: atravessa os
    tenants, como quem chama."""
    from sqlalchemy import select as _select
    ids = [i for i in pub_ids if i]
    if not ids:
        return {}
    P, A, C = db_models.Publication, db_models.Account, db_models.Clip
    async with db.session() as s:
        linhas = (await s.execute(
            _select(P.id, P.tenant_id, P.account_id, A.platform, A.handle, C.rubric_json)
            .join(A, (A.id == P.account_id) & (A.tenant_id == P.tenant_id))
            .join(C, (C.id == P.clip_id) & (C.tenant_id == P.tenant_id))
            .where(P.id.in_(ids)))).all()
    return {pub_id: {"tenant_id": tenant, "account_id": conta, "plataforma": plataforma,
                     "handle": handle,
                     "titulo": (rubrica or {}).get("video_title_for_youtube_short")}
            for pub_id, tenant, conta, plataforma, handle, rubrica in linhas}


async def cruzamento() -> list:
    """Um item por corte PUBLICADO: o que o modelo previu e o que deu.

    Junta `clips` (score e rubrica), `publications` (o elo), `accounts` (a
    plataforma, desde a 7.4) e `metrics` (o resultado). Uma volta ao banco por
    tabela -- e nao uma consulta por corte, que com algumas centenas de cortes
    seria o relatorio inteiro travando o loop.

    **Vale o ULTIMO numero conhecido de cada publicacao**, campo a campo,
    porque `metrics` e serie temporal: somar todas as leituras contaria o mesmo
    video uma vez por coleta e daria peso maior ao que foi publicado ha mais
    tempo. Campo a campo porque uma leitura pode vir sem a retencao (o
    Analytics recusou naquela volta), e o buraco dela nao apaga a de ontem.

    So `published` (7.4): ate ali entravam a fila e as que falharam, e o
    relatorio as contava como "publicadas".
    """
    async with db.tenant() as t:
        publicacoes = await t.all(db_models.Publication,
                                  db_models.Publication.status == "published")
        cortes = {c.id: c for c in await t.all(db_models.Clip)}
        contas = {a.id: a for a in await t.all(db_models.Account)}
        canal_de = {l.account_id: l.channel_id
                    for l in await t.all(db_models.ChannelAccount)}
        leituras = await t.all(db_models.Metric)

    conhecido: dict = {}
    for m in sorted(leituras, key=lambda m: _utc(m.collected_at)
                    or datetime.min.replace(tzinfo=timezone.utc)):
        atual = conhecido.setdefault(m.publication_id,
                                     {"views": None, "retention_pct": None, "medido_em": None})
        if m.views is not None:
            atual["views"] = m.views
        if m.retention_pct is not None:
            atual["retention_pct"] = m.retention_pct
        atual["medido_em"] = m.collected_at

    saida = []
    for pub in publicacoes:
        corte = cortes.get(pub.clip_id)
        if corte is None:
            continue
        medida = conhecido.get(pub.id) or {}
        conta = contas.get(pub.account_id)
        rubrica = corte.rubric_json or {}
        saida.append({
            "publication_id": pub.id,
            "clip_id": corte.id,
            "job_id": corte.job_id,
            "titulo": rubrica.get("video_title_for_youtube_short"),
            "score": corte.score,
            "visual": rubrica.get("visual"),
            "status": pub.status,
            "platform": conta.platform if conta else None,
            "channel_id": canal_de.get(pub.account_id),
            "views": medida.get("views"),
            "retention_pct": medida.get("retention_pct"),
            "medido_em": (_utc(medida["medido_em"]).isoformat()
                          if medida.get("medido_em") else None),
        })
    return saida


async def historico(publication_id: Optional[str] = None) -> list:
    """As leituras, da mais recente para a mais antiga."""
    async with db.tenant() as t:
        if publication_id:
            linhas = await t.all(
                db_models.Metric,
                db_models.Metric.publication_id == publication_id)
        else:
            linhas = await t.all(db_models.Metric)
        detalhes = {d.metric_id: d for d in await t.all(db_models.MetricDetail)}
    saida = []
    for m in linhas:
        d = detalhes.get(m.id)
        saida.append({
            "id": m.id, "publication_id": m.publication_id, "views": m.views,
            "retention_pct": m.retention_pct,
            **{campo: getattr(d, campo) if d else None for campo in DETALHES},
            "collected_at": _utc(m.collected_at).isoformat() if m.collected_at else None,
        })
    saida.sort(key=lambda m: m.get("collected_at") or "", reverse=True)
    return saida


# --------------------------------------------------------------------------- #
# Listar
# --------------------------------------------------------------------------- #

async def listar(status: Optional[str] = None) -> list:
    """As publicacoes, da mais recente para a mais antiga.

    Junta o corte e a conta na mesma linha porque e sempre assim que o painel
    vai desenhar -- tres consultas separadas para montar uma lista seriam tres
    idas ao banco por render.
    """
    async with db.tenant() as t:
        linhas = await t.all(db_models.Publication)
        cortes = {c.id: c for c in await t.all(db_models.Clip)}
        contas = {a.id: a for a in await t.all(db_models.Account)}
        posts = {p.publication_id: p for p in await t.all(db_models.PublicationPost)}
        canal_de = {l.account_id: l.channel_id
                    for l in await t.all(db_models.ChannelAccount)}
        # A serie em partes (7.6): qual parte e cada corte, e o nome da serie.
        parte_de = {p.clip_id: p for p in await t.all(db_models.SeriesPart)}
        series_por_id = {s.id: s for s in await t.all(db_models.Series)}
        playlist_de = {(pl.series_id, pl.account_id): pl.playlist_id
                       for pl in await t.all(db_models.SeriesPlaylist)}
        # O que o aparelho fez com cada corte (7.9): so se ha publicacao dele.
        da_frota = any(l.driver in ("aparelho", "aparelho-auto") for l in linhas)
        aparelho_da_conta = ({l.account_id: l.device_id
                              for l in await t.all(db_models.DeviceAccount)}
                             if da_frota else {})
        nome_do_aparelho = ({d.id: d.name for d in await t.all(db_models.Device)}
                            if da_frota else {})
    execucoes = _execucoes_da_frota(set(aparelho_da_conta.values()))

    saida = []
    for linha in linhas:
        if status and linha.status != status:
            continue
        corte = cortes.get(linha.clip_id)
        conta = contas.get(linha.account_id)
        rubrica = (corte.rubric_json or {}) if corte else {}
        saida.append({
            "id": linha.id,
            "status": linha.status,
            "driver": linha.driver,
            "remote_id": linha.remote_id,
            # Sempre com o fuso (`_utc`): o SQLite devolve a hora sem ele, e o
            # navegador le "2026-09-26T14:00:00" como hora LOCAL -- a agenda
            # aparecia com a diferenca do fuso (3 h no Brasil) ate a 7.3.
            "created_at": _utc(linha.created_at).isoformat() if linha.created_at else None,
            # Nulo aqui significa "fila manual, esperando uma pessoa"; com data,
            # "agendada, esperando a hora". Ver `agendar()`.
            "scheduled_at": (_utc(linha.scheduled_at).isoformat()
                             if linha.scheduled_at else None),
            # Quando foi ao ar e o link, quando ja foi (`publication_posts`).
            "posted_at": (_utc(posts[linha.id].posted_at).isoformat()
                          if linha.id in posts and posts[linha.id].posted_at else None),
            "url": posts[linha.id].url if linha.id in posts else None,
            "clip": {
                "id": linha.clip_id,
                "job_id": corte.job_id if corte else None,
                "index": rubrica.get("clip_index"),
                "title": rubrica.get("video_title_for_youtube_short"),
                "score": corte.score if corte else None,
                "render_key": corte.render_key if corte else None,
            },
            "account": {
                "id": linha.account_id,
                "platform": conta.platform if conta else None,
                "handle": conta.handle if conta else None,
                "channel_id": canal_de.get(linha.account_id),
            },
            "serie": _serie_da_publicacao(parte_de.get(linha.clip_id), series_por_id,
                                          playlist_de, linha.account_id),
            "aparelho": _o_que_o_aparelho_fez(linha, conta, aparelho_da_conta,
                                              nome_do_aparelho, execucoes),
        })
    # A parte parada porque uma anterior, na mesma conta, falhou ou ficou
    # presa subindo (7.6): a fila diz qual, para a pessoa tentar de novo ou
    # pular. A espera normal pela parte de antes nao e noticia.
    paradas = series.paradas(
        {"id": p["id"], "account_id": p["account"]["id"], "status": p["status"],
         "scheduled_at": p["scheduled_at"], "serie_id": (p["serie"] or {}).get("id"),
         "parte": (p["serie"] or {}).get("parte")} for p in saida)
    for p in saida:
        p["parada"] = paradas.get(p["id"])
    saida.sort(key=lambda p: p.get("created_at") or "", reverse=True)
    return saida


def _execucoes_da_frota(aparelhos: set) -> dict:
    """{(aparelho, corte, @conta): a execucao mais recente}, do historico em
    disco de cada aparelho (`frota_registro`)."""
    if not aparelhos:
        return {}
    import frota_registro
    saida = {}
    for device_id in aparelhos:
        try:
            ultimas = frota_registro.ultimas(device_id, frota_registro.MAXIMO)
        except ValueError:
            continue
        for e in ultimas:  # da mais nova para a mais velha: a primeira vence
            saida.setdefault((device_id, e.get("corte"), e.get("conta")), e)
    return saida


def _o_que_o_aparelho_fez(linha, conta, aparelho_da_conta: dict, nome_do_aparelho: dict,
                          execucoes: dict) -> Optional[dict]:
    """O que a fila mostra de uma publicacao que passou por um aparelho: em
    qual, e o que aconteceu la (entregue, publicado, parou e por que)."""
    if linha.driver not in ("aparelho", "aparelho-auto") or conta is None:
        return None
    device_id = aparelho_da_conta.get(linha.account_id)
    if device_id is None:
        return None
    e = execucoes.get((device_id, linha.clip_id, conta.handle)) or {}
    return {"device_id": device_id, "nome": nome_do_aparelho.get(device_id),
            "situacao": e.get("situacao"), "detalhe": e.get("detalhe"),
            "execucao": e.get("id"), "quando": e.get("fim")}


def _serie_da_publicacao(parte, series_por_id: dict, playlist_de: dict,
                         account_id: str) -> Optional[dict]:
    if parte is None:
        return None
    import playlists_youtube
    serie = series_por_id.get(parte.series_id)
    playlist = playlist_de.get((parte.series_id, account_id))
    return {"id": parte.series_id, "parte": parte.part,
            "nome": serie.name if serie else None,
            "partes": serie.total_parts if serie else None,
            # A playlist da serie nesta conta do YouTube, quando ja existe.
            "playlist": (playlists_youtube.URL_DA_PLAYLIST + playlist) if playlist else None}
