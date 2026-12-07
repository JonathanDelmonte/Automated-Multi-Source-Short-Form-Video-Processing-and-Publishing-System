"""Os avisos que o motor dispara (7.11): onde cada evento vira aviso.

`tests/test_avisos.py` cobre o canal (o ntfy, a fila, o teto, o vigia em si).
Aqui, os ganchos: o post que saiu, o que espera a pessoa e o que falhou; a
conexao que a plataforma recusou; a cota que acabou; o projeto que ficou pronto
ou parou; a publicacao presa; o disco; o video que o YouTube marcou; e as duas
telas novas, `/api/saude` e `/api/uso`.

Dois cuidados valem para todos: o aviso vai a um servidor de terceiros, entao
nada de token, de `mt=` ou de caminho de arquivo nele; e o que e ESTADO (uma
conexao vencida, a cota, o disco) avisa uma vez, e nao a cada volta do laco.
"""
import asyncio
import collections
import json
import os
import types
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest

app_module = pytest.importorskip("app")
auth = pytest.importorskip("auth")
db = pytest.importorskip("db")
db_models = pytest.importorskip("db_models")
db_seed = pytest.importorskip("db_seed")
job_registry = pytest.importorskip("job_registry")
publish_queue = pytest.importorskip("publish_queue")
import avisos
import metrics_collector
import publishers
import vault

T = db.SELF_HOST_TENANT_ID


def corre(coro_fn):
    return asyncio.run(coro_fn())


@pytest.fixture()
def ambiente(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path}/t.db")
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "dados"))
    saida = tmp_path / "saida"
    saida.mkdir()
    monkeypatch.setenv("OUTPUT_DIR", str(saida))
    monkeypatch.setattr(app_module, "OUTPUT_DIR", str(saida))
    monkeypatch.setattr(app_module, "jobs", {})
    monkeypatch.setattr(app_module, "_avisou_sem_credencial", set())
    monkeypatch.setattr(app_module, "_ultima_olhada_no_disco", {"quando": None})
    monkeypatch.setattr(app_module, "_tamanho_dos_projetos", {"quando": None, "bytes": None})
    for nome in list(os.environ):
        if nome.startswith(("YOUTUBE_", "AVISO")):
            monkeypatch.delenv(nome, raising=False)
    avisos._fila.clear()
    publish_queue._VISTA_SUBINDO.clear()
    auth.esquecer_segredo()
    db.reset_engine()
    asyncio.run(db_seed.seed())
    yield saida
    avisos._fila.clear()
    publish_queue._VISTA_SUBINDO.clear()
    db.reset_engine()
    auth.esquecer_segredo()
    db.usar_tenant(T)


def _chama(metodo, url, corpo=None):
    async def _do():
        transport = httpx.ASGITransport(app=app_module.app)
        async with httpx.AsyncClient(transport=transport,
                                     base_url="http://testserver") as client:
            return await client.request(metodo, url, json=corpo)
    return asyncio.run(_do())


def _avisos(tipo=None):
    lista = avisos.recentes(T, limite=100)
    return [a for a in lista if tipo is None or a["tipo"] == tipo]


def _projeto(raiz, quantos=1, titulo="Gato pula o muro"):
    job_id = str(uuid.uuid4())
    pasta = raiz / job_id
    pasta.mkdir()
    shorts = []
    for i in range(quantos):
        shorts.append({"start": float(i), "end": float(i) + 30.0,
                       "video_title_for_youtube_short": f"{titulo} {i + 1}",
                       "video_description_for_tiktok": "d"})
        (pasta / f"v_clip_{i + 1}.mp4").write_bytes(b"\x00" * 64)
    (pasta / "v_metadata.json").write_text(json.dumps(
        {"shorts": shorts, "transcript": {"language": "none", "segments": []}}))

    async def _t():
        src = await job_registry.registrar_fonte("upload", "v.mp4")
        await job_registry.registrar_job(job_id, src)
        await job_registry.registrar_clipes(job_id, shorts)
    corre(_t)
    return job_id


def _agendada_vencida(raiz, handle="canal", plataforma="youtube"):
    """Uma publicacao agendada cuja hora ja passou. Devolve (job, conta, pub)."""
    job_id = _projeto(raiz)
    conta = _chama("POST", "/api/contas", {"platform": plataforma, "handle": handle}).json()
    assert _chama("POST", "/api/agendar",
                  {"job_id": job_id, "account_id": conta["id"]}).json()["agendados"] == 1

    async def _t():
        async with db.tenant() as t:
            (linha,) = await t.all(db_models.Publication)
            linha.scheduled_at = datetime.now(timezone.utc) - timedelta(minutes=1)
            await t.commit()
            return linha.id
    return job_id, conta, corre(_t)


def _conta(plataforma="youtube", handle="canal", id_="c1"):
    return types.SimpleNamespace(platform=plataforma, handle=handle, id=id_)


# --------------------------------------------------------------------------- #
# O que sai de uma mensagem de erro
# --------------------------------------------------------------------------- #

class TestMotivoCurto:

    def test_tira_a_query_de_um_endereco(self):
        """E na query que o Instagram poe o `access_token`."""
        texto = ("GET https://graph.instagram.com/v21.0/me/media?fields=id&"
                 "access_token=IGQVJsegredo123 respondeu 400")
        curto = app_module._motivo_curto(texto)
        assert "IGQVJsegredo123" not in curto and "access_token" not in curto
        assert "https://graph.instagram.com/v21.0/me/media" in curto

    def test_tira_o_portador_e_o_token_solto(self):
        curto = app_module._motivo_curto(
            "Authorization: Bearer ya29.a0AfH6SM-xyz recusado; refresh_token=1//0gABC e "
            "client_secret=GOCSPX-abc api_key=AIzaSyX", limite=500)
        for segredo in ("ya29", "1//0gABC", "GOCSPX", "AIzaSyX"):
            assert segredo not in curto, segredo
        assert "Bearer …" in curto
        assert "client_secret=…" in curto and "api_key=…" in curto

    def test_tira_o_segredo_de_um_corpo_json(self):
        curto = app_module._motivo_curto(
            'resposta 400: {"access_token": "act.9f8e7d", "client_key":"aw1x", '
            '"error": "invalid_grant"}', limite=500)
        assert "act.9f8e7d" not in curto and "aw1x" not in curto
        assert '"error": "invalid_grant"' in curto

    def test_nao_estraga_a_frase_comum(self):
        frase = "o YouTube recusou o envio: quotaExceeded (a cota do dia acabou)"
        assert app_module._motivo_curto(frase) == frase

    @pytest.mark.parametrize("caminho", [
        "/app/output/7f3a/v_clip_1.mp4",
        "/home/jonathan/projetos/x.mp4",
        r"C:\Users\Jonathan\Videos\corte.mp4",
        r"\\SERVIDOR\videos\corte.mp4",
    ])
    def test_tira_o_caminho_de_arquivo(self, caminho):
        """No Windows o caminho diz o nome de quem usa."""
        curto = app_module._motivo_curto(f"FileNotFoundError: {caminho} nao existe")
        assert "Jonathan" not in curto and "jonathan" not in curto
        assert "v_clip_1" not in curto and "corte.mp4" not in curto
        assert curto.startswith("FileNotFoundError:")

    def test_curto_e_sem_quebra_de_linha(self):
        curto = app_module._motivo_curto("linha um\n\n   linha dois " + "x" * 400)
        assert "\n" not in curto and "  " not in curto
        assert len(curto) <= 160 and curto.endswith("…")

    def test_vazio(self):
        assert app_module._motivo_curto(None) == ""
        assert app_module._nome_do_corte("  ") == "Um corte"


# --------------------------------------------------------------------------- #
# O post da agenda
# --------------------------------------------------------------------------- #

class TestPostDaAgenda:

    def test_a_fila_manual_avisa_que_e_hora_de_postar(self, ambiente):
        _agendada_vencida(ambiente)
        corre(lambda: app_module._uma_volta_do_agendador(datetime.now(timezone.utc)))
        (aviso,) = _avisos("hora_de_postar")
        assert aviso["titulo"] == "Hora de postar no YouTube"
        assert aviso["texto"].startswith("Gato pula o muro 1 · @canal")
        assert "prontos na Agenda" in aviso["texto"]
        assert aviso["painel"] == "/agenda"

    def test_o_post_que_saiu_leva_o_link(self, ambiente, monkeypatch):
        _agendada_vencida(ambiente)

        async def _publicou(pub_id, corte, conta, caminho, meta):
            await publish_queue._fechar(pub_id, status="published")
            return {"status": "published", "driver": "youtube-api", "detail": "ok",
                    "url": "https://youtube.com/shorts/abcdefghijk"}

        monkeypatch.setattr(publish_queue, "publicar_reservada", _publicou)
        corre(lambda: app_module._uma_volta_do_agendador(datetime.now(timezone.utc)))
        (aviso,) = _avisos("postou")
        assert aviso["titulo"] == "Postou no YouTube"
        assert aviso["link"] == "https://youtube.com/shorts/abcdefghijk"
        assert _avisos("hora_de_postar") == []

    def test_o_link_com_portador_de_midia_nao_sai(self, ambiente):
        app_module._aviso_do_post("postou", "youtube", "canal", "Gato",
                                  link="https://x.com/videos/a.mp4?mt=segredo", tenant_id=T)
        assert _avisos("postou")[0]["link"] is None

    def test_o_arquivo_sumido_avisa_que_falhou(self, ambiente):
        job_id, _, _ = _agendada_vencida(ambiente)
        for arquivo in (ambiente / job_id).glob("*.mp4"):
            os.remove(arquivo)
        corre(lambda: app_module._uma_volta_do_agendador(datetime.now(timezone.utc)))
        (aviso,) = _avisos("falhou")
        assert aviso["titulo"] == "Não saiu no YouTube"
        assert "não existe mais neste computador" in aviso["texto"]
        assert str(ambiente) not in json.dumps(aviso)

    def test_corte_sumido_avisa_sem_explodir(self, ambiente):
        _, _, pub_id = _agendada_vencida(ambiente)
        corre(lambda: publish_queue.reservar(pub_id))
        fantasma = {"id": pub_id, "tenant_id": T, "clip_id": str(uuid.uuid4()),
                    "account_id": str(uuid.uuid4()), "driver": "manual"}
        corre(lambda: app_module._publicar_uma_agendada(fantasma))
        (aviso,) = _avisos("falhou")
        assert aviso["titulo"] == "Um post agendado não saiu"
        assert "apagado" in aviso["texto"]

    def test_a_falha_do_driver_vai_sem_segredo(self, ambiente):
        app_module._avisos_do_resultado(
            {"status": "failed", "driver": "tiktok-api",
             "detail": "POST https://open.tiktokapis.com/v2/post?access_token=act.123 deu 500"},
            _conta("tiktok"), "Gato", tenant_id=T)
        (aviso,) = _avisos("falhou")
        assert aviso["titulo"] == "Não saiu no TikTok"
        assert "act.123" not in json.dumps(aviso)

    def test_o_celular_diz_que_falta_tocar_em_publicar(self, ambiente):
        app_module._avisos_do_resultado({"status": "scheduled", "driver": "aparelho"},
                                        _conta("instagram"), "Gato", tenant_id=T)
        (aviso,) = _avisos("hora_de_postar")
        assert "já está no celular" in aviso["texto"]


# --------------------------------------------------------------------------- #
# A conexao recusada e a cota
# --------------------------------------------------------------------------- #

class TestEstadosAvisamUmaVez:

    def test_a_conexao_vencida_avisa_uma_vez(self, ambiente):
        """O agendador tenta a cada minuto: sem o intervalo, uma autorizacao
        revogada viraria um aviso por post, o dia inteiro."""
        resultado = {"status": "scheduled", "driver": "manual", "conexao_vencida": True}
        for _ in range(3):
            app_module._avisos_do_resultado(resultado, _conta(), "Gato", tenant_id=T)
        (aviso,) = _avisos("conexao")
        assert aviso["titulo"] == "Conecte @canal de novo"
        assert "fila manual" in aviso["texto"]
        assert aviso["painel"] == "/configuracoes/contas"
        # O post em si continua avisando: ele e um evento, nao um estado.
        assert len(_avisos("hora_de_postar")) == 3

    def test_publicar_e_medir_sao_avisos_diferentes(self, ambiente):
        app_module._aviso_de_conexao("youtube", "canal", "c1", "publicar", tenant_id=T)
        app_module._aviso_de_conexao("youtube", "canal", "c1", "medir", tenant_id=T)
        app_module._aviso_de_conexao("youtube", "outro", "c2", "medir", tenant_id=T)
        assert len(_avisos("conexao")) == 3

    def test_o_instagram_pede_um_token_novo(self, ambiente):
        app_module._aviso_de_conexao("instagram", "perfil", "c9", "medir", tenant_id=T)
        assert "token novo" in _avisos("conexao")[0]["texto"]

    def test_a_cota_que_acabou_avisa_uma_vez_por_dia(self, ambiente, monkeypatch):
        monkeypatch.setenv("YOUTUBE_UPLOADS_DAILY", "1")
        publishers.quota.registrar_upload()
        monkeypatch.setattr(publish_queue, "_conexao", lambda linha: {"publicar": True})
        for _ in range(2):
            app_module._avisos_do_resultado({"status": "scheduled", "driver": "manual"},
                                            _conta(), "Gato", tenant_id=T)
        (aviso,) = _avisos("cota")
        assert aviso["titulo"] == "A cota do YouTube acabou por hoje"
        assert "Os 1 envios do dia já foram" in aviso["texto"]
        assert "às " in aviso["texto"]

    def test_quem_posta_a_mao_nao_ouve_falar_de_cota(self, ambiente, monkeypatch):
        """A conta sem a conexao de publicar sempre foi da fila manual: a cota
        nunca foi o motivo."""
        monkeypatch.setenv("YOUTUBE_UPLOADS_DAILY", "1")
        publishers.quota.registrar_upload()
        monkeypatch.setattr(publish_queue, "_conexao", lambda linha: {"publicar": False})
        app_module._avisos_do_resultado({"status": "scheduled", "driver": "manual"},
                                        _conta(), "Gato", tenant_id=T)
        assert _avisos("cota") == []

    def test_com_cota_nao_ha_aviso_de_cota(self, ambiente, monkeypatch):
        monkeypatch.setattr(publish_queue, "_conexao", lambda linha: {"publicar": True})
        app_module._avisos_do_resultado({"status": "scheduled", "driver": "manual"},
                                        _conta(), "Gato", tenant_id=T)
        assert _avisos("cota") == []


# --------------------------------------------------------------------------- #
# A publicacao presa subindo
# --------------------------------------------------------------------------- #

def test_a_publicacao_presa_avisa_para_conferir(ambiente):
    _, _, pub_id = _agendada_vencida(ambiente)

    async def _subindo():
        async with db.tenant() as t:
            linha = await t.get(db_models.Publication, pub_id)
            linha.status = "publishing"
            await t.commit()
    corre(_subindo)
    agora = datetime.now(timezone.utc)
    corre(lambda: app_module._uma_volta_do_agendador(agora))
    assert _avisos("falhou") == []
    corre(lambda: app_module._uma_volta_do_agendador(
        agora + publish_queue.PRESA_APOS + timedelta(minutes=1)))
    (aviso,) = _avisos("falhou")
    assert "confira na plataforma" in aviso["texto"]
    assert aviso["texto"].startswith("Gato pula o muro 1 · @canal")


# --------------------------------------------------------------------------- #
# O fim de um projeto
# --------------------------------------------------------------------------- #

class TestFimDoProjeto:

    def _job(self, ambiente, status, **extra):
        job_id = str(uuid.uuid4())
        (ambiente / job_id).mkdir()
        app_module.jobs[job_id] = {"status": status, "tenant_id": T, "logs": [], **extra}
        return job_id

    def test_pronto_diz_quantos_cortes(self, ambiente):
        clipes = [{"video_title_for_youtube_short": "Gato pula o muro"}, {}, {}]
        job_id = self._job(ambiente, "completed", result={"clips": clipes})
        corre(lambda: app_module._aviso_do_fim_do_job(job_id))
        (aviso,) = _avisos("video_pronto")
        assert aviso["texto"] == "Gato pula o muro: 3 cortes prontos, nos projetos."
        assert aviso["painel"] == f"/projetos/{job_id}"

    def test_um_corte_so(self, ambiente):
        job_id = self._job(ambiente, "completed", result={"clips": [{"title": "Gato"}]})
        corre(lambda: app_module._aviso_do_fim_do_job(job_id))
        assert _avisos("video_pronto")[0]["texto"] == "Gato: 1 corte pronto, nos projetos."

    def test_parou_diz_o_motivo_sem_o_caminho(self, ambiente):
        job_id = self._job(ambiente, "failed",
                           error=f"Sem espaco ao gravar {ambiente}/{uuid.uuid4()}/v.mp4")
        corre(lambda: app_module._aviso_do_fim_do_job(job_id))
        (aviso,) = _avisos("video_parou")
        assert aviso["texto"].startswith("O vídeo que você mandou processar parou: Sem espaco")
        assert str(ambiente) not in json.dumps(aviso)

    @pytest.mark.parametrize("status", ["cancelled", "processing", "queued"])
    def test_cancelado_ou_rodando_nao_avisa(self, ambiente, status):
        job_id = self._job(ambiente, status)
        corre(lambda: app_module._aviso_do_fim_do_job(job_id))
        assert _avisos() == []

    def test_o_que_a_automacao_fez_tem_os_avisos_dela(self, ambiente, monkeypatch):
        """O corte da receita vira aprovacao ou post na agenda; "um video ficou
        pronto" a cada video da receita seria barulho."""
        async def _da_receita(job_id):
            return object()
        monkeypatch.setattr(app_module.automacao, "candidato_do_job", _da_receita)
        job_id = self._job(ambiente, "completed", result={"clips": [{}]})
        corre(lambda: app_module._aviso_do_fim_do_job(job_id))
        assert _avisos() == []

    def test_nunca_levanta(self, ambiente, monkeypatch):
        def _quebra(*a, **k):
            raise RuntimeError("disco sumiu")
        monkeypatch.setattr(app_module, "_resumo_do_job", _quebra)
        job_id = self._job(ambiente, "completed", result={"clips": [{}]})
        corre(lambda: app_module._aviso_do_fim_do_job(job_id))
        assert _avisos() == []


# --------------------------------------------------------------------------- #
# A caixa de aprovacao e a automacao
# --------------------------------------------------------------------------- #

def test_o_aviso_de_aprovacao(ambiente):
    canal = {"name": "Fatos"}
    app_module._aviso_de_aprovacao(canal, "abc", 0, "Video", tenant_id=T)
    assert _avisos() == []
    app_module._aviso_de_aprovacao(canal, "abc", 2, "O sapo e a lua", tenant_id=T)
    (aviso,) = _avisos("aprovacao")
    assert aviso["titulo"] == "2 cortes de Fatos para aprovar"
    assert aviso["texto"].startswith("2 cortes de O sapo e a lua esperando")
    assert aviso["painel"] == "/canais/abc/automacao"


def test_a_automacao_que_falha_avisa_uma_vez_por_problema(ambiente):
    for _ in range(3):
        app_module._aviso_da_automacao({"name": "Fatos"}, "abc", "busca",
                                       "a busca falhou: sem rede", receita_id="r1", tenant_id=T)
    app_module._aviso_da_automacao({"name": "Fatos"}, "abc", "corte",
                                   "o corte falhou", receita_id="r1", tenant_id=T)
    lista = _avisos("automacao")
    assert len(lista) == 2
    assert lista[0]["titulo"] == "A automação de Fatos precisa de você"


# --------------------------------------------------------------------------- #
# O que o YouTube marcou (pela coleta de metricas)
# --------------------------------------------------------------------------- #

def _publicada(ambiente, remote_id="VIDEO1"):
    job_id = _projeto(ambiente)

    async def _t():
        async with db.tenant() as t:
            existentes = await t.all(db_models.Account, db_models.Account.handle == "canal")
            conta = existentes[0] if existentes else t.add(
                db_models.Account(platform="youtube", handle="canal"))
            await t.flush()
            corte = [c for c in await t.all(db_models.Clip) if c.job_id == job_id][0]
            pub = t.add(db_models.Publication(clip_id=corte.id, account_id=conta.id,
                                              driver="youtube-api", status="published",
                                              remote_id=remote_id))
            await t.commit()
            return pub.id
    pub_id = corre(_t)
    vault.gravar(metrics_collector.ref_de_leitura("canal"),
                 {"client_id": "i", "client_secret": "s", "refresh_token": "r"})
    return pub_id


class TestMarcasDaPlataforma:

    def test_video_recusado_avisa_uma_vez(self, ambiente, monkeypatch):
        pub_id = _publicada(ambiente)
        situacao = {"kind": "recusado", "reason": "copyright"}
        monkeypatch.setattr(metrics_collector, "medir",
                            lambda vid, handle: {"views": 10, "situacao": situacao})
        corre(app_module.coletar_metricas)
        corre(app_module.coletar_metricas)
        (aviso,) = _avisos("recusado")
        assert aviso["titulo"] == "O YouTube marcou um vídeo de @canal"
        assert "direitos autorais" in aviso["texto"]
        marcas = corre(publish_queue.marcas_ativas)
        assert [(m["publication_id"], m["kind"]) for m in marcas] == [(pub_id, "recusado")]

    def test_o_video_que_volta_limpa_a_marca(self, ambiente, monkeypatch):
        _publicada(ambiente)
        respostas = [{"views": 1, "situacao": {"kind": "sumiu", "reason": None}},
                     {"views": 2, "situacao": None}]
        monkeypatch.setattr(metrics_collector, "medir", lambda vid, h: respostas.pop(0))
        corre(app_module.coletar_metricas)
        assert len(corre(publish_queue.marcas_ativas)) == 1
        corre(app_module.coletar_metricas)
        assert corre(publish_queue.marcas_ativas) == []
        assert len(_avisos("recusado")) == 1

    def test_trocar_de_motivo_e_aviso_novo(self, ambiente, monkeypatch):
        _publicada(ambiente)
        respostas = [{"situacao": {"kind": "recusado", "reason": "copyright"}},
                     {"situacao": {"kind": "recusado", "reason": "termsOfUse"}}]
        monkeypatch.setattr(metrics_collector, "medir", lambda vid, h: respostas.pop(0))
        corre(app_module.coletar_metricas)
        corre(app_module.coletar_metricas)
        assert len(_avisos("recusado")) == 2

    def test_a_conexao_de_medir_recusada_avisa(self, ambiente, monkeypatch):
        _publicada(ambiente)

        def _recusa(vid, handle):
            raise publishers.ConexaoVencida("o Google recusou o refresh token (invalid_grant)")
        monkeypatch.setattr(metrics_collector, "medir", _recusa)
        assert corre(app_module.coletar_metricas)["erros"] == 1
        (aviso,) = _avisos("conexao")
        assert "medir" in aviso["texto"] and "@canal" in aviso["texto"]


# --------------------------------------------------------------------------- #
# O disco
# --------------------------------------------------------------------------- #

Uso = collections.namedtuple("Uso", "total used free")
GB = 1024 ** 3


class TestDisco:

    def test_pouco_espaco_avisa_o_dono_uma_vez_por_dia(self, ambiente, monkeypatch):
        monkeypatch.setattr(app_module.shutil, "disk_usage",
                            lambda caminho: Uso(100 * GB, 98 * GB, 2 * GB))
        agora = datetime.now(timezone.utc)
        assert app_module._olhar_o_disco(agora) == pytest.approx(2.0)
        app_module._olhar_o_disco(agora + timedelta(hours=1))
        (aviso,) = _avisos("disco")
        assert aviso["texto"].startswith("Sobram 2,0 GB na pasta dos projetos")
        assert aviso["painel"] == "/projetos"

    def test_com_espaco_nao_avisa(self, ambiente, monkeypatch):
        monkeypatch.setattr(app_module.shutil, "disk_usage",
                            lambda caminho: Uso(100 * GB, 50 * GB, 50 * GB))
        app_module._olhar_o_disco()
        assert _avisos() == []

    def test_sem_resposta_do_disco(self, ambiente, monkeypatch):
        def _quebra(caminho):
            raise OSError("sem permissao")
        monkeypatch.setattr(app_module.shutil, "disk_usage", _quebra)
        assert app_module._olhar_o_disco() is None

    def test_olha_de_meia_em_meia_hora(self, ambiente, monkeypatch):
        monkeypatch.setattr(app_module.shutil, "disk_usage",
                            lambda caminho: Uso(100 * GB, 50 * GB, 50 * GB))
        agora = datetime.now(timezone.utc)
        assert app_module._hora_de_olhar_o_disco(agora)
        app_module._olhar_o_disco(agora)
        assert not app_module._hora_de_olhar_o_disco(agora + timedelta(minutes=10))
        assert app_module._hora_de_olhar_o_disco(agora + app_module.INTERVALO_DO_DISCO)

    def test_o_minimo_vem_do_ambiente(self, monkeypatch):
        monkeypatch.setenv("AVISO_DISCO_MIN_GB", "12,5")
        assert app_module._numero_do_ambiente("AVISO_DISCO_MIN_GB", 5) == 5
        monkeypatch.setenv("AVISO_DISCO_MIN_GB", "12.5")
        assert app_module._numero_do_ambiente("AVISO_DISCO_MIN_GB", 5) == 12.5
        monkeypatch.setenv("AVISO_DISCO_MIN_GB", "-1")
        assert app_module._numero_do_ambiente("AVISO_DISCO_MIN_GB", 5) == 5


# --------------------------------------------------------------------------- #
# O vigia, pelo motor
# --------------------------------------------------------------------------- #

class TestVigiaPeloMotor:

    def test_sem_ninguem_configurado_nao_le_nada(self, ambiente, monkeypatch):
        async def _nao(*a, **k):
            raise AssertionError("nao devia ler a agenda")
        monkeypatch.setattr(publish_queue, "proximas_agendadas", _nao)
        assert corre(app_module._vigiar_os_posts) == {}

    def test_deixa_o_aviso_do_proximo_post_agendado(self, ambiente, monkeypatch):
        avisos.guardar(T, {"topico": avisos.sortear_topico(), "ligado": True})
        job_id = _projeto(ambiente)
        conta = _chama("POST", "/api/contas", {"platform": "tiktok", "handle": "canal"}).json()
        _chama("POST", "/api/agendar", {"job_id": job_id, "account_id": conta["id"]})
        enviados = []

        def _publicar(servidor, corpo, token=None, **k):
            enviados.append(corpo)
            return 200, "{}"
        monkeypatch.setattr(avisos, "_publicar", _publicar)
        feito = corre(app_module._vigiar_os_posts)
        assert feito == {T: "agendado"}
        (corpo,) = enviados
        assert corpo["sequence_id"] == avisos.SEQUENCIA_DO_VIGIA
        assert "TikTok" in json.dumps(corpo, ensure_ascii=False)
        # A volta seguinte, com o mesmo alvo, nao gasta pedido nenhum.
        assert corre(app_module._vigiar_os_posts) == {T: "mantido"}
        assert len(enviados) == 1


# --------------------------------------------------------------------------- #
# As duas telas novas
# --------------------------------------------------------------------------- #

class TestTelas:

    def test_saude_das_contas(self, ambiente):
        _chama("POST", "/api/contas", {"platform": "youtube", "handle": "canal"})
        _chama("POST", "/api/contas", {"platform": "bilibili", "handle": "up"})
        r = _chama("GET", "/api/saude")
        assert r.status_code == 200, r.text
        corpo = r.json()
        por_plataforma = {c["platform"]: c for c in corpo["contas"]}
        # O YouTube mede, e esta conta nao esta conectada para medir.
        assert por_plataforma["youtube"]["estado"] == "atencao"
        assert [i["codigo"] for i in por_plataforma["youtube"]["itens"]] == ["sem_medir"]
        # O Bilibili nao e medido: nao ha o que pedir.
        assert por_plataforma["bilibili"]["estado"] == "ok"
        assert corpo["contagem"] == {"ok": 1, "atencao": 1, "problema": 0}

    def test_a_falha_aparece_na_saude(self, ambiente):
        job_id, _, _ = _agendada_vencida(ambiente)
        for arquivo in (ambiente / job_id).glob("*.mp4"):
            os.remove(arquivo)
        corre(lambda: app_module._uma_volta_do_agendador(datetime.now(timezone.utc)))
        (conta,) = _chama("GET", "/api/saude").json()["contas"]
        assert {"codigo": "falhas", "nivel": "atencao", "n": 1} in conta["itens"]

    def test_uso_e_limites(self, ambiente):
        r = _chama("GET", "/api/uso")
        assert r.status_code == 200, r.text
        corpo = r.json()
        assert set(corpo) == {"ia", "midia", "youtube", "avisos", "disco"}
        assert corpo["youtube"]["uploads_por_dia"] == publishers.quota.uploads_por_dia()
        assert corpo["youtube"]["zera_em"]
        assert corpo["disco"]["minimo_gb"] == app_module.DISCO_MINIMO_GB
        assert corpo["disco"]["livre"] > 0 and corpo["disco"]["projetos"] >= 0
        assert corpo["avisos"]["ligado"] is False
        assert datetime.fromisoformat(corpo["ia"]["zera_em"]).hour == 0
        assert "imagens_configuradas" in corpo["midia"]

    def test_a_tela_dos_avisos_do_zero_ao_teste(self, ambiente, monkeypatch):
        """O caminho da tela, pelo HTTP: criar o topico, desmarcar um tipo,
        desligar, sortear outro e mandar o teste. (O PUT chegou a sair com
        500: um `_corpo_json` novo tinha o nome de um que ja existia, e o de
        baixo, assincrono, vencia.)"""
        enviados = []

        def _publicar(servidor, corpo_json, token=None, timeout=15.0):
            enviados.append((servidor, corpo_json, token))
            return 200, "{}"
        monkeypatch.setattr(avisos, "_publicar", _publicar)

        r = _chama("GET", "/api/avisos")
        assert r.status_code == 200, r.text
        assert r.json()["config"]["topico"] is None
        assert r.json()["config"]["ligado"] is False
        # "Criar meu topico" sorteia e liga.
        r = _chama("POST", "/api/avisos/sortear", {})
        assert r.status_code == 200, r.text
        topico = r.json()["config"]["topico"]
        assert r.json()["config"]["ligado"] is True
        assert len(topico) >= avisos.TOPICO_MINIMO
        # Desmarcar um tipo grava esse e deixa os outros.
        r = _chama("PUT", "/api/avisos", {"eventos": {"postou": False}})
        assert r.status_code == 200, r.text
        eventos = _chama("GET", "/api/avisos").json()["config"]["eventos"]
        assert eventos["postou"] is False
        assert eventos["falhou"] is True
        # Sortear outro com os avisos desligados nao os liga.
        r = _chama("PUT", "/api/avisos", {"ligado": False})
        assert r.status_code == 200 and r.json()["config"]["ligado"] is False
        r = _chama("POST", "/api/avisos/sortear", {})
        assert r.json()["config"]["ligado"] is False
        assert r.json()["config"]["topico"] != topico
        # O teste vai ao servidor guardado, no topico novo, sem token.
        r = _chama("POST", "/api/avisos/testar", {})
        assert r.status_code == 200, r.text
        assert r.json()["teste"] == {"ok": True, "codigo": "ok", "http": 200}
        ((servidor, corpo_json, token),) = enviados
        assert servidor == avisos.SERVIDOR_PADRAO
        assert corpo_json["topic"] == r.json()["config"]["topico"]
        assert token is None
        # E o token nunca volta inteiro para a tela.
        r = _chama("PUT", "/api/avisos", {"token": "tk-segredo-de-teste-123"})
        assert r.status_code == 200, r.text
        assert "tk-segredo-de-teste-123" not in r.text
        assert r.json()["config"]["token"]["tem"] is True

    def test_a_recusa_dos_avisos_e_um_codigo(self, ambiente):
        r = _chama("PUT", "/api/avisos", {"token": "com espaco"})
        assert r.status_code == 422
        assert r.json() == {"detail": {"erro": "token"}}
        assert _chama("PUT", "/api/avisos", {"topico": "curto"}).json()["detail"]["erro"] == "topico_curto"
        assert _chama("PUT", "/api/avisos", {"eventos": {"nada": True}}).json()["detail"]["erro"] == "evento"
        # Ligar sem topico nao liga.
        assert _chama("PUT", "/api/avisos", {"ligado": True}).json()["detail"]["erro"] == "topico"
        # Campo fora da lista nao vira configuracao.
        r = _chama("PUT", "/api/avisos", {"historico": [1]})
        assert r.status_code == 200, r.text
        assert "historico" not in avisos.config(T)

        async def _cru(conteudo, tipo):
            transport = httpx.ASGITransport(app=app_module.app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as c:
                return await c.put("/api/avisos", content=conteudo, headers={"Content-Type": tipo})
        # So JSON (o `fetch` sem preflight de outro site manda texto), e objeto.
        assert asyncio.run(_cru(b'{"ligado": false}', "text/plain")).status_code == 415
        assert asyncio.run(_cru(b"[1, 2]", "application/json")).status_code == 400
        assert asyncio.run(_cru(b"{", "application/json")).status_code == 400

    def test_sem_topico_o_teste_nao_sai(self, ambiente, monkeypatch):
        monkeypatch.setattr(avisos, "_publicar", lambda *a, **k: pytest.fail("mandou sem topico"))
        r = _chama("POST", "/api/avisos/testar", {})
        assert r.status_code == 200, r.text
        assert r.json()["teste"] == {"ok": False, "codigo": "sem_topico"}

    def test_o_tamanho_dos_projetos_e_guardado(self, ambiente):
        (ambiente / "a.bin").write_bytes(b"\x00" * 1000)
        agora = datetime.now(timezone.utc)
        assert app_module._disco_para_a_tela(agora)["projetos"] == 1000
        (ambiente / "b.bin").write_bytes(b"\x00" * 1000)
        assert app_module._disco_para_a_tela(agora + timedelta(minutes=1))["projetos"] == 1000
        depois = agora + app_module.VALIDADE_DO_TAMANHO_DOS_PROJETOS + timedelta(seconds=1)
        assert app_module._disco_para_a_tela(depois)["projetos"] == 2000
