"""O backup ligado ao motor (7.12): o laco, a pausa, o reinicio e as telas.

As regras de cada peca tem os testes delas (`test_copias.py`, a copia e a troca
no boot; `test_copias_fatos.py`, o que nao volta no tempo; `test_copias_fora.py`,
o segundo lugar). Aqui, o que so existe com o motor em volta:

* abrir o programa ja faz a copia do dia, sem ninguem pedir;
* **depois de uma copia voltar, nada e postado ate a pessoa conferir** -- o pior
  defeito que um backup pode ter aqui e repostar o que ja foi ao ar;
* nenhum aviso leva caminho, e nenhuma tela leva uma chave;
* tudo e do dono da instalacao.
"""
import asyncio
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import uuid
import zipfile
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

app_module = pytest.importorskip("app")
auth = pytest.importorskip("auth")
db = pytest.importorskip("db")
db_models = pytest.importorskip("db_models")
db_seed = pytest.importorskip("db_seed")
job_registry = pytest.importorskip("job_registry")
publish_queue = pytest.importorskip("publish_queue")
import aplicativos
import avisos
import chaves_ia
import copias
import copias_fora

T = db.SELF_HOST_TENANT_ID
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def corre(coro_fn):
    """Fecha as conexoes no laco em que nasceram, como o fim do processo faria: a
    que sobra aberta prende o arquivo do banco, e no Windows ele nao se troca nem
    se apaga assim."""
    async def _t():
        try:
            return await coro_fn()
        finally:
            if db._engine is not None:
                await db._engine.dispose()
    return asyncio.run(_t())


@pytest.fixture()
def motor(tmp_path, monkeypatch):
    """Um computador com o programa aberto, na versao 600, sem segundo lugar."""
    class Motor:
        dados, saida, envios, tmp = (tmp_path / "dados", tmp_path / "saida",
                                     tmp_path / "envios", tmp_path)
    for pasta in (Motor.dados, Motor.saida, Motor.envios):
        pasta.mkdir()
    for nome in list(os.environ):
        if nome.startswith(("BACKUP_", "YOUTUBE_", "TIKTOK_", "AVISO")) or nome in (
                "DATABASE_URL", "CORTES_SEM_BACKUP", "CORTES_PEDIDO_DE_ATUALIZACAO"):
            monkeypatch.delenv(nome, raising=False)
    monkeypatch.setenv("DATA_DIR", str(Motor.dados))
    monkeypatch.setenv("OUTPUT_DIR", str(Motor.saida))
    monkeypatch.setattr(app_module, "OUTPUT_DIR", str(Motor.saida))
    monkeypatch.setattr(app_module, "UPLOAD_DIR", str(Motor.envios))
    monkeypatch.setattr(app_module, "jobs", {})
    monkeypatch.setattr(app_module, "_MOTOR", {"versao": "600", "origem": "codigo"})
    monkeypatch.setattr(app_module, "CHAVES", chaves_ia.Chaves(
        str(Motor.dados), environ={"GROQ_API_KEY": "gsk_do_env_1234567890"}))
    monkeypatch.setattr(app_module, "APLICATIVOS",
                        aplicativos.Aplicativos(str(Motor.dados), environ={}))
    monkeypatch.setattr(app_module, "_reinicio_pedido", False)
    monkeypatch.setattr(app_module, "_volta_do_backup", {"etapa": None, "copia": None})
    monkeypatch.setattr(app_module, "_backup", {"evento": None, "fazendo": False})
    monkeypatch.setattr(app_module, "_segundo_lugar", {
        "tarefa": None, "parar": False, "pedida": False, "feitos": 0, "total": 0,
        "parado_desde": None, "olhando": None, "raiz": None})
    monkeypatch.setattr(app_module, "_trazendo", {
        "tarefa": None, "instalacao": None, "feitos": 0, "total": 0, "resultado": None})
    monkeypatch.setattr(app_module, "_tamanho_do_espelho", {"quando": None, "valor": None})
    avisos._fila.clear()
    publish_queue.EM_VOO.clear()
    auth.esquecer_segredo()
    db.reset_engine()
    corre(db_seed.seed)
    yield Motor
    avisos._fila.clear()
    publish_queue.EM_VOO.clear()
    db.reset_engine()
    auth.esquecer_segredo()
    db.usar_tenant(T)


async def _pede(metodo, url, corpo=None, token=None, **opcoes):
    transporte = httpx.ASGITransport(app=app_module.app)
    cabecalhos = {**({"Authorization": f"Bearer {token}"} if token else {}),
                  **opcoes.pop("headers", {})}
    async with httpx.AsyncClient(transport=transporte, base_url="http://testserver") as c:
        if corpo is not None:
            opcoes["json"] = corpo
        return await c.request(metodo, url, headers=cabecalhos, **opcoes)


def _chama(metodo, url, corpo=None, **opcoes):
    return corre(lambda: _pede(metodo, url, corpo, **opcoes))


def _codigo(resposta):
    return resposta.json()["detail"]["erro"]


def _copias(motor):
    return copias.listar(copias.pasta_das_copias(str(motor.dados)))


def _estado(motor):
    return copias.ler_estado(str(motor.dados))


def _avisos():
    return [a for a in avisos.recentes(T, limite=100) if a["tipo"] == "backup"]


def _projeto(motor, quantos=1, titulo="Gato", no_banco=True, canal=None):
    job_id = str(uuid.uuid4())
    pasta = motor.saida / job_id
    pasta.mkdir()
    shorts = [{"start": float(i), "end": float(i) + 30.0,
               "video_title_for_youtube_short": f"{titulo} {i + 1}",
               "video_description_for_tiktok": "d"} for i in range(quantos)]
    for i in range(quantos):
        (pasta / f"v_clip_{i + 1}.mp4").write_bytes(b"\x00" * 64)
    (pasta / "v_metadata.json").write_text(json.dumps(
        {"shorts": shorts, "transcript": {"language": "none", "segments": []}}))
    if canal:
        (pasta / ".canal").write_text(canal)

    async def _t():
        fonte = await job_registry.registrar_fonte("upload", "v.mp4")
        await job_registry.registrar_job(job_id, fonte)
        await job_registry.marcar_job(job_id, status="completed")
        await job_registry.registrar_clipes(job_id, [
            {**s, "clip_index": i} for i, s in enumerate(shorts)])
        if canal:
            await app_module.canais.ligar_job(job_id, canal)
    if no_banco:
        corre(_t)
    app_module._recover_jobs_from_disk()
    return job_id


def _assentar(motor, job_id):
    """O espelho nao pega projeto em que alguem mexeu ha menos de um minuto."""
    ha_pouco = time.time() - 300
    for pasta, _, nomes in os.walk(motor.saida / job_id):
        for nome in nomes:
            os.utime(os.path.join(pasta, nome), (ha_pouco, ha_pouco))


def _agendar(job_id, handle="canal", plataforma="youtube", daqui_a=timedelta(minutes=-5)):
    """Agenda os cortes do projeto e poe a hora de cada um. Devolve os ids."""
    contas = _chama("GET", "/api/contas").json()["contas"]
    conta = next((c for c in contas if c["handle"] == handle), None) or _chama(
        "POST", "/api/contas", {"platform": plataforma, "handle": handle}).json()
    r = _chama("POST", "/api/agendar", {"job_id": job_id, "account_id": conta["id"]})
    assert r.status_code == 200, r.text

    async def _t():
        async with db.tenant() as t:
            clipes = {c.id for c in await t.all(db_models.Clip)
                      if c.job_id == job_id}
            linhas = [p for p in await t.all(db_models.Publication)
                      if p.clip_id in clipes and p.account_id == conta["id"]]
            for i, linha in enumerate(linhas):
                linha.scheduled_at = datetime.now(timezone.utc) + daqui_a + timedelta(seconds=i)
            await t.commit()
            return [p.id for p in linhas]
    return corre(_t)


def _publicacao(pub_id):
    async def _t():
        async with db.tenant() as t:
            return await t.get(db_models.Publication, pub_id)
    return corre(_t)


def _canal(nome="Gatos"):
    r = _chama("POST", "/api/canais", {"name": nome, "niche": "animais",
                                       "requires_approval": False})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _copiar():
    r = _chama("POST", "/api/backup/agora", {})
    assert r.status_code == 200, r.text
    return r.json()["copias"][0]["nome"]


def _voltar(motor, nome, esperado=202):
    r = _chama("POST", "/api/backup/restaurar", {"nome": nome})
    assert r.status_code == esperado, r.text
    return r


def _reabrir(motor):
    """Fechar e abrir o programa: o que o boot faz, na ordem em que faz."""
    db.reset_engine()
    feito = copias.aplicar_pendente(str(motor.dados), app_module._banco_em_disco(),
                                    esperas=(0,))
    app_module._volta_do_backup.update(etapa=None, copia=None)
    app_module.jobs.clear()
    app_module._recover_jobs_from_disk()

    async def _boot():
        await db_seed.seed()
        await app_module._depois_da_volta()
    corre(_boot)
    return feito


# --------------------------------------------------------------------------- #
# A copia que sai sozinha
# --------------------------------------------------------------------------- #

class TestLaco:

    def _volta(self, daqui_a=timedelta(0)):
        return corre(lambda: app_module._uma_volta_do_backup(
            datetime.now(timezone.utc) + daqui_a))["copia"]

    def test_abrir_o_programa_faz_a_copia_do_dia(self, motor):
        nome = self._volta()
        assert nome and [c["nome"] for c in _copias(motor)] == [nome]
        assert _estado(motor)["ultima"]["nome"] == nome
        assert self._volta() is None, "uma por dia basta"
        assert self._volta(timedelta(hours=5)) is None

    def test_com_o_programa_aberto_o_dia_inteiro_sai_outra(self, motor):
        self._volta()
        assert self._volta(timedelta(hours=6, minutes=1))

    def test_depois_de_um_post_ela_sai_logo(self, motor):
        """O que a copia mais precisa saber e o que ja foi ao ar."""
        (pub,) = _agendar(_projeto(motor))
        self._volta()
        assert _chama("POST", f"/api/publicacoes/{pub}/publicado", {}).status_code == 200
        assert self._volta(timedelta(minutes=10)) is None
        assert self._volta(timedelta(minutes=31))

    def test_zero_horas_desliga_so_a_automatica(self, motor, monkeypatch):
        monkeypatch.setattr(app_module, "BACKUP_HORAS", 0.0)
        assert self._volta() is None and _copias(motor) == []
        assert _copiar()

    @pytest.mark.parametrize("texto,horas", [
        (None, 6.0), ("", 6.0), ("12", 12.0), ("0", 0.0), ("-1", 6.0), ("seis", 6.0)])
    def test_as_horas_do_env(self, texto, horas):
        assert app_module._horas_do_backup(texto) == horas

    def test_a_chave_que_so_existe_no_env_vai_na_copia(self, motor):
        """O `.env` mora na pasta do codigo e nao entra na copia: sem isto, quem
        perdeu o computador perderia as chaves."""
        self._volta()
        (copia,) = _copias(motor)
        with zipfile.ZipFile(os.path.join(
                copias.pasta_das_copias(str(motor.dados)), copia["nome"])) as z:
            guardadas = json.loads(z.read("segredos/chaves.json"))
        assert guardadas == {"GROQ_API_KEY": "gsk_do_env_1234567890"}

    def test_a_falha_avisa_na_segunda_vez_e_nao_diz_o_caminho(self, motor, monkeypatch):
        def _falha(*a, **k):
            raise copias.CopiaFalhou("sem_espaco", f"{motor.dados}/backup/x: disco cheio")
        monkeypatch.setattr(copias, "fazer", _falha)
        assert self._volta() is None
        assert _estado(motor)["erro"]["codigo"] == "sem_espaco" and _avisos() == []
        assert self._volta(timedelta(minutes=5)) is None
        assert _estado(motor)["erro"]["vezes"] == 1, "logo depois da falha ele espera"
        self._volta(timedelta(minutes=31))
        assert _estado(motor)["erro"]["vezes"] == 2
        (aviso,) = _avisos()
        assert "espaço" in aviso["texto"] and aviso["painel"] == "/configuracoes/backup"
        assert str(motor.tmp) not in json.dumps(aviso, ensure_ascii=False)
        # Uma vez por dia, e nao a cada tentativa.
        self._volta(timedelta(minutes=62))
        assert len(_avisos()) == 1
        monkeypatch.undo()

    def test_o_banco_com_defeito_avisa_na_primeira(self, motor, monkeypatch):
        """Esse nao passa sozinho."""
        db.reset_engine()
        banco = motor.dados / "cortes.db"
        with open(banco, "r+b") as f:
            f.seek(4096)
            f.write(os.urandom(20000))
        assert self._volta() is None
        assert _estado(motor)["erro"]["codigo"] == "banco_quebrado"
        assert [a["titulo"] for a in _avisos()] == ["A cópia de segurança não saiu"]

    def test_uma_copia_boa_apaga_o_erro(self, motor):
        copias.mudar_estado(str(motor.dados), erro={
            "quando": "2020-01-01T00:00:00+00:00", "codigo": "gravar", "vezes": 3})
        self._volta()
        assert "erro" not in _estado(motor)

    def test_as_velhas_saem_sozinhas(self, motor):
        pasta = copias.pasta_das_copias(str(motor.dados))
        os.makedirs(pasta)
        hoje = datetime.now(timezone.utc)
        for dias in range(1, 200):
            dia = (hoje - timedelta(days=dias)).strftime("%Y-%m-%d")
            open(os.path.join(pasta, f"virtu-clips_{dia}_10-00-00_dia.zip"), "wb").close()
        self._volta()
        assert len(_copias(motor)) < 30

    def test_o_laco_acorda_na_hora_em_que_alguem_pede(self, motor, monkeypatch):
        """Escolher a pasta nao pode esperar os cinco minutos do laco."""
        voltas = []

        async def _volta():
            voltas.append(1)
        monkeypatch.setattr(app_module, "_uma_volta_do_backup", _volta)
        monkeypatch.setattr(app_module, "ATRASO_INICIAL_DO_BACKUP", 0)
        monkeypatch.setattr(app_module, "INTERVALO_DO_BACKUP", 3600)

        async def _t():
            laco = asyncio.create_task(app_module._laco_do_backup())
            for esperado in (1, 2):
                for _ in range(200):
                    await asyncio.sleep(0.005)
                    if len(voltas) >= esperado:
                        break
                assert len(voltas) == esperado
                app_module._acordar_o_backup()
            laco.cancel()
        corre(_t)


class TestVersaoNova:

    def _boot(self):
        corre(app_module._copiar_antes_da_versao_nova)

    def test_uma_copia_antes_de_cada_versao(self, motor, monkeypatch):
        feitas, de_verdade = [], copias.fazer

        def _fazer(*a, **k):
            feitas.append(k["versao"])
            return de_verdade(*a, **k)
        monkeypatch.setattr(copias, "fazer", _fazer)
        self._boot()
        assert [c["motivo"] for c in _copias(motor)] == ["versao"]
        self._boot()
        assert feitas == ["600"], "a mesma versao nao copia de novo"
        app_module._MOTOR["versao"] = "601"
        self._boot()
        assert feitas == ["600", "601"]
        assert _estado(motor)["versao"] == "601"

    def test_na_primeira_vez_do_programa_nao_ha_o_que_copiar(self, motor):
        db.reset_engine()
        os.remove(motor.dados / "cortes.db")
        self._boot()
        assert _copias(motor) == [] and _estado(motor)["versao"] == "600"

    def test_a_falha_nao_impede_o_programa_de_abrir_e_fica_para_o_proximo(
            self, motor, monkeypatch):
        def _falha(*a, **k):
            raise copias.CopiaFalhou("gravar", "x")
        monkeypatch.setattr(copias, "fazer", _falha)
        self._boot()
        assert "versao" not in _estado(motor)

    def test_a_copia_que_demora_nao_segura_o_boot(self, motor, monkeypatch):
        monkeypatch.setattr(app_module, "PRAZO_DA_COPIA_DO_BOOT_S", 0.05)
        monkeypatch.setattr(copias, "fazer", lambda *a, **k: time.sleep(0.4))

        async def _t():
            inicio = time.monotonic()
            await app_module._copiar_antes_da_versao_nova()
            return time.monotonic() - inicio
        assert corre(_t) < 0.35
        assert "versao" not in _estado(motor)

    def test_sem_saber_a_versao_nao_inventa(self, motor):
        app_module._MOTOR["versao"] = None
        self._boot()
        assert _copias(motor) == []


# --------------------------------------------------------------------------- #
# As telas
# --------------------------------------------------------------------------- #

class TestTelas:

    def test_do_zero(self, motor):
        r = _chama("GET", "/api/backup")
        assert r.status_code == 200, r.text
        corpo = r.json()
        assert corpo["copias"] == [] and corpo["banco"] == "arquivo"
        assert corpo["lugar"]["situacao"] == "sem_lugar"
        assert corpo["lugar"]["atalho"] is False
        assert corpo["voltando"] is None and corpo["conferencia"] is None
        assert corpo["restauracao"] is None and corpo["trazendo"] is None
        assert _chama("GET", "/api/config").json()["backup"] is True

    def test_fazer_agora(self, motor):
        r = _chama("POST", "/api/backup/agora", {})
        assert r.status_code == 200, r.text
        (copia,) = r.json()["copias"]
        assert copia["motivo"] == "mao" and copia["bytes"] > 0
        assert r.json()["ultima"]["nome"] == copia["nome"]

    def test_fazer_agora_diz_por_que_nao_deu(self, motor, monkeypatch):
        def _falha(*a, **k):
            raise copias.CopiaFalhou("sem_espaco", "x")
        monkeypatch.setattr(copias, "fazer", _falha)
        r = _chama("POST", "/api/backup/agora", {})
        assert r.status_code == 507 and _codigo(r) == "sem_espaco"

    def test_o_download_vai_sem_as_chaves(self, motor):
        nome = _copiar()
        r = _chama("GET", f"/api/backup/baixar?nome={nome}")
        assert r.status_code == 200, r.text
        assert nome in r.headers["content-disposition"]
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            nomes = z.namelist()
            tudo = b"".join(z.read(n) for n in nomes if n != "banco.db")
        assert "banco.db" in nomes and not [n for n in nomes if n.startswith("segredos/")]
        assert b"gsk_do_env" not in tudo
        # E o temporario do download nao fica para tras.
        pasta = copias.pasta_das_copias(str(motor.dados))
        assert not [n for n in os.listdir(pasta) if n.endswith(".tmp")]

    @pytest.mark.parametrize("nome", [
        "../chaves.json", "estado.json", "virtu-clips_2026-13-45_10-00-00_dia.zip", "",
        "virtu-clips_2020-01-01_10-00-00_dia.zip"])
    def test_o_download_so_aceita_nome_de_copia(self, motor, nome):
        _copiar()
        assert _chama("GET", "/api/backup/baixar", params={"nome": nome}).status_code == 404

    def test_o_que_muda_exige_json(self, motor):
        """Um formulario de outro site e um pedido simples: sem isto, ele faria o
        motor voltar uma copia sem que ninguem pedisse."""
        for metodo, url in (("POST", "/api/backup/agora"), ("PUT", "/api/backup/fora"),
                            ("POST", "/api/backup/restaurar"),
                            ("POST", "/api/backup/conferir"),
                            ("POST", "/api/backup/desistir"),
                            ("POST", "/api/backup/conferencia"),
                            ("POST", "/api/backup/projetos"),
                            ("POST", "/api/backup/enviar")):
            r = _chama(metodo, url, content=b"{}", headers={"Content-Type": "text/plain"})
            assert r.status_code == 415, (metodo, url, r.status_code)


class TestSoODono:

    ROTAS = (("GET", "/api/backup"), ("POST", "/api/backup/agora"),
             ("GET", "/api/backup/baixar?nome=x"), ("PUT", "/api/backup/fora"),
             ("GET", "/api/backup/fora"), ("GET", "/api/backup/lugares"),
             ("POST", "/api/backup/conferir"), ("POST", "/api/backup/restaurar"),
             ("POST", "/api/backup/desistir"), ("GET", "/api/backup/conferencia"),
             ("POST", "/api/backup/conferencia"), ("GET", "/api/backup/projetos"),
             ("POST", "/api/backup/projetos"))

    def test_a_segunda_conta_nao_ve_nem_mexe(self, motor):
        """A copia tem tudo, de todas as contas, e a chave que entra em cada uma."""
        senha = "uma-senha-bem-comprida"
        dono = _chama("POST", "/api/auth/bootstrap",
                      {"email": "eu@exemplo.com", "senha": senha}).json()["token"]
        r = _chama("POST", "/api/usuarios",
                   {"email": "outra@exemplo.com", "senha": senha}, token=dono)
        assert r.status_code == 200, r.text
        outra = _chama("POST", "/api/auth/login",
                       {"email": "outra@exemplo.com", "senha": senha}).json()["token"]
        for metodo, url in self.ROTAS:
            corpo = {} if metodo != "GET" else None
            assert _chama(metodo, url, corpo).status_code == 401, url
            assert _chama(metodo, url, corpo, token=outra).status_code == 403, url
        r = _chama("POST", "/api/backup/enviar", content=b"PK", token=outra,
                   headers={"Content-Type": "application/zip"})
        assert r.status_code == 403
        assert _chama("GET", "/api/backup", token=dono).status_code == 200

    def test_a_segunda_conta_sabe_so_que_os_posts_dela_estao_parados(self, voltou):
        """A conferencia segura os posts de todas as contas, e so o dono confere: sem
        isto a outra veria a agenda atrasar sem nenhuma explicacao."""
        senha = "uma-senha-bem-comprida"
        dono = _chama("POST", "/api/auth/bootstrap",
                      {"email": "eu@exemplo.com", "senha": senha}).json()["token"]
        _chama("POST", "/api/usuarios",
               {"email": "outra@exemplo.com", "senha": senha}, token=dono)
        outra = _chama("POST", "/api/auth/login",
                       {"email": "outra@exemplo.com", "senha": senha}).json()["token"]
        r = _chama("GET", "/api/backup", token=outra)
        assert (r.status_code, r.json()) == (
            403, {"detail": {"erro": "sem_acesso", "parado": True}})
        copias.resolver(str(voltou.dados), voltou.pubs)
        assert copias.terminar_conferencia(str(voltou.dados))
        assert _chama("GET", "/api/backup", token=outra).json()["detail"]["parado"] is False

    def test_nem_troca_as_chaves_nem_reinicia_o_motor(self, motor):
        """O motor e um so para todas as contas. A segunda nasce `owner` do espaco
        DELA, e olhar so o papel a deixava trocar as chaves de IA do dono."""
        senha = "uma-senha-bem-comprida"
        dono = _chama("POST", "/api/auth/bootstrap",
                      {"email": "eu@exemplo.com", "senha": senha}).json()["token"]
        _chama("POST", "/api/usuarios",
               {"email": "outra@exemplo.com", "senha": senha}, token=dono)
        outra = _chama("POST", "/api/auth/login",
                       {"email": "outra@exemplo.com", "senha": senha}).json()["token"]
        for url in ("/api/chaves", "/api/aplicativos", "/api/motor/atualizar"):
            assert _chama("POST", url, {}, token=outra).status_code == 403, url
            assert _chama("POST", url, {}, token=dono).status_code != 403, url
        # O espaco dela continua dela: pode criar gente nele.
        r = _chama("POST", "/api/usuarios", {"email": "tres@exemplo.com", "senha": senha,
                                             "tenant": "mesmo", "role": "editor"}, token=outra)
        assert r.status_code == 200, r.text

    def test_a_lista_de_rotas_acima_esta_completa(self):
        existentes = {(m, r.path) for r in app_module.app.routes
                      if getattr(r, "path", "").startswith("/api/backup")
                      for m in r.methods if m != "HEAD"}
        daqui = {(m, u.split("?")[0]) for m, u in self.ROTAS} | {("POST", "/api/backup/enviar")}
        assert existentes == daqui


# --------------------------------------------------------------------------- #
# Voltar
# --------------------------------------------------------------------------- #

class TestVoltar:

    def test_conferir_mostra_a_copia_e_o_de_agora_lado_a_lado(self, motor):
        _canal("Gatos")
        nome = _copiar()
        _canal("Cachorros")
        r = _chama("POST", "/api/backup/conferir", {"nome": nome})
        assert r.status_code == 200, r.text
        corpo = r.json()
        assert corpo["copia"]["contagens"]["canais"] == 1 and corpo["agora"]["canais"] == 2
        assert corpo["impedimento"] is None and corpo["de_outra"] is False
        assert _chama("GET", "/api/backup").json()["voltando"] is None, "nada mudou"

    def test_a_volta_inteira(self, motor):
        gatos = _canal("Gatos")
        nome = _copiar()
        _canal("Cachorros")
        _chama("PATCH", f"/api/canais/{gatos}", {"name": "Gatos renomeado"})
        r = _voltar(motor, nome)
        assert r.json()["voltando"]["etapa"] == "esperando", "sem ajudante nem Docker"
        # O que havia antes ficou guardado.
        assert "restaurar" in [c["motivo"] for c in _copias(motor)]
        assert _reabrir(motor)["ok"] is True
        nomes = [c["name"] for c in _chama("GET", "/api/canais").json()["canais"]]
        assert nomes == ["Gatos"]
        corpo = _chama("GET", "/api/backup").json()
        assert corpo["restauracao"]["ok"] is True
        assert corpo["voltando"] is None
        assert corpo["conferencia"]["pendentes"] == 0

    def test_a_copia_de_antes_de_uma_tabela_nova_guarda_o_que_saiu_depois(self, motor):
        """Uma copia de meses atras nao tem a tabela do link dos posts. Sem ela, o
        post que ja foi ao ar voltaria para a agenda."""
        (pub,) = _agendar(_projeto(motor), daqui_a=timedelta(hours=3))
        db.reset_engine()
        con = sqlite3.connect(motor.dados / "cortes.db")
        con.execute("DROP TABLE publication_posts")
        con.commit()
        con.close()
        nome = _copiar()
        db.reset_engine()
        corre(db_seed.seed)
        assert _chama("POST", f"/api/publicacoes/{pub}/publicado",
                      {"url": "https://youtu.be/abcdefghijk"}).status_code == 200
        _voltar(motor, nome)
        assert _reabrir(motor)["ok"] is True
        assert _publicacao(pub).status == "published"

        async def _links():
            async with db.tenant() as t:
                return [p.url for p in await t.all(db_models.PublicationPost)]
        assert corre(_links) == ["https://www.youtube.com/watch?v=abcdefghijk"]

    def test_enquanto_volta_nada_que_mudaria_o_banco_passa(self, motor):
        nome = _copiar()
        _voltar(motor, nome)
        for metodo, url in (("POST", "/api/canais"), ("PATCH", "/api/canais/x"),
                            ("DELETE", "/api/canais/x"), ("POST", "/api/publicar"),
                            ("POST", "/api/process"), ("PUT", "/api/avisos")):
            r = _chama(metodo, url, {"name": "Novo"})
            assert r.status_code == 409, (url, r.status_code)
            assert "cópia de segurança" in r.json()["detail"]
        assert _chama("GET", "/api/canais").status_code == 200, "ler pode"
        _voltar(motor, nome, 409)
        assert _chama("GET", "/api/backup").json()["voltando"]["copia"]["nome"] == nome

    def test_desistir_solta_tudo(self, motor):
        gatos = _canal("Gatos")
        nome = _copiar()
        _voltar(motor, nome)
        r = _chama("POST", "/api/backup/desistir", {})
        assert r.status_code == 200 and r.json()["voltando"] is None
        assert _chama("PATCH", f"/api/canais/{gatos}", {"name": "Outro"}).status_code == 200
        assert _reabrir(motor) is None, "nada para aplicar"

    def test_com_o_reinicio_a_caminho_ja_nao_da_para_desistir(self, motor):
        app_module._volta_do_backup.update(etapa="reiniciando")
        r = _chama("POST", "/api/backup/desistir", {})
        assert r.status_code == 409 and _codigo(r) == "voltando"

    def test_nao_volta_com_video_na_fila_nem_no_meio_de_um_post(self, motor, monkeypatch):
        nome = _copiar()
        app_module.jobs["x"] = {"status": "processing", "logs": []}
        assert _codigo(_voltar(motor, nome, 409)) == "jobs"
        app_module.jobs.clear()
        publish_queue.EM_VOO.add("p1")
        assert _codigo(_voltar(motor, nome, 409)) == "postando"
        assert "restaurar" not in [c["motivo"] for c in _copias(motor)], "nem comecou"
        publish_queue.EM_VOO.clear()
        monkeypatch.setattr(app_module, "_reinicio_pedido", True)
        assert _codigo(_voltar(motor, nome, 409)) == "atualizando"
        monkeypatch.setattr(app_module, "_reinicio_pedido", False)
        monkeypatch.setenv("DATABASE_URL", "postgresql://u:s@h/b")
        assert _codigo(_voltar(motor, nome, 409)) == "banco_externo"
        monkeypatch.delenv("DATABASE_URL")

        async def _com_a_automacao():
            async with app_module._TRAVA_DA_AUTOMACAO:
                return await _pede("POST", "/api/backup/restaurar", {"nome": nome})
        assert _codigo(corre(_com_a_automacao)) == "automacao"
        assert not app_module._voltando_uma_copia()

    def test_o_post_que_comecou_a_subir_no_meio_do_preparo_vence(self, motor, monkeypatch):
        """O arquivo dele esta indo para o YouTube: trocar o banco agora perderia
        a unica linha que sabe disso."""
        nome = _copiar()
        de_verdade = copias.preparar

        def _preparar(*a, **k):
            publish_queue.EM_VOO.add("p1")
            return de_verdade(*a, **k)
        monkeypatch.setattr(copias, "preparar", _preparar)
        assert _codigo(_voltar(motor, nome, 409)) == "postando"
        assert not app_module._voltando_uma_copia()
        assert copias.pendente(str(motor.dados)) is None

    @pytest.mark.parametrize("corpo", [
        {}, {"nome": "../../etc/passwd"}, {"nome": 7}, {"nome": ["a"]},
        {"nome": "virtu-clips_2020-01-01_10-00-00_dia.zip"}, {"nome": "estado.json"},
        {"origem": "recebida", "nome": "../x.zip"},
        {"origem": "fora", "nome": "virtu-clips_2020-01-01_10-00-00_dia.zip", "instalacao": "../.."},
        {"origem": "de-lugar-nenhum", "nome": "x"}])
    def test_so_nome_que_nos_gravamos(self, motor, corpo):
        _copiar()
        pasta = copias.pasta_das_copias(str(motor.dados))
        os.makedirs(os.path.join(pasta, "recebidas"), exist_ok=True)
        assert os.path.exists(os.path.join(pasta, "estado.json"))
        for caminho in (os.path.join(pasta, "x.zip"), motor.tmp / "etc" / "passwd"):
            os.makedirs(os.path.dirname(caminho), exist_ok=True)
            open(caminho, "wb").close()
        for rota in ("conferir", "restaurar"):
            r = _chama("POST", f"/api/backup/{rota}", corpo)
            assert r.status_code == 422 and _codigo(r) == "nao_achei", (rota, corpo, r.text)
        assert not app_module._voltando_uma_copia()

    def test_a_copia_de_um_programa_mais_novo_e_recusada(self, motor):
        app_module._MOTOR["versao"] = "700"
        nome = _copiar()
        app_module._MOTOR["versao"] = "600"
        assert _codigo(_voltar(motor, nome, 422)) == "versao_nova"
        assert "restaurar" not in [c["motivo"] for c in _copias(motor)], (
            "a recusa vem antes de guardar o de agora: tres enganos seguidos "
            "tirariam as copias boas do lugar")

    def test_a_copia_estragada_e_recusada_e_nada_fica_preso(self, motor):
        nome = _copiar()
        caminho = os.path.join(copias.pasta_das_copias(str(motor.dados)), nome)
        with open(caminho, "r+b") as f:
            f.truncate(os.path.getsize(caminho) // 2)
        r = _chama("POST", "/api/backup/restaurar", {"nome": nome})
        assert r.status_code == 422 and _codigo(r) in ("corrompida", "nao_e_copia")
        assert _chama("PUT", "/api/avisos", {"ligado": False}).status_code == 200

    def test_enviar_o_arquivo_de_outro_computador(self, motor):
        _canal("Gatos")
        nome = _copiar()
        with open(os.path.join(copias.pasta_das_copias(str(motor.dados)), nome), "rb") as f:
            conteudo = f.read()
        copias.gravar_config(str(motor.dados), {})      # daqui em diante, outra instalacao
        r = _chama("POST", "/api/backup/enviar", content=conteudo,
                   headers={"Content-Type": "application/zip"})
        assert r.status_code == 200, r.text
        assert r.json()["copia"]["contagens"]["canais"] == 1 and r.json()["de_outra"] is True
        recebida = r.json()["nome"]
        r = _chama("POST", "/api/backup/restaurar", {"origem": "recebida", "nome": recebida})
        assert r.status_code == 202, r.text
        _reabrir(motor)
        # O banco daqui abriu, e mesmo assim nao sabe o que o outro postou.
        c = _chama("GET", "/api/backup/conferencia").json()["conferencia"]
        assert c["de_outra"] is True and c["leu_o_de_agora"] is True

    def test_o_que_nao_e_copia_nao_fica_no_disco(self, motor, monkeypatch):
        recebidas = os.path.join(copias.pasta_das_copias(str(motor.dados)), "recebidas")
        r = _chama("POST", "/api/backup/enviar", content=b"nao sou um zip",
                   headers={"Content-Type": "application/zip"})
        assert r.status_code == 422 and _codigo(r) == "nao_e_copia"
        monkeypatch.setattr(copias, "MAXIMO_RECEBIDO", 10)
        r = _chama("POST", "/api/backup/enviar", content=b"x" * 11,
                   headers={"Content-Type": "application/octet-stream"})
        assert r.status_code == 422 and _codigo(r) == "grande_demais"
        assert os.listdir(recebidas) == []

    def test_a_copia_enviada_e_esquecida_sai_sozinha(self, motor):
        pasta = os.path.join(copias.pasta_das_copias(str(motor.dados)), "recebidas")
        os.makedirs(pasta)
        for nome, idade in (("velha.zip", 25 * 3600), ("nova.zip", 60)):
            caminho = os.path.join(pasta, nome)
            open(caminho, "wb").close()
            os.utime(caminho, (time.time() - idade,) * 2)
        corre(app_module._uma_volta_do_backup)
        assert os.listdir(pasta) == ["nova.zip"]


class TestReinicio:

    def test_no_ajudante_o_motor_sai_e_a_bandeja_o_abre(self, motor, monkeypatch):
        saidas = []
        monkeypatch.setattr(app_module, "_encerrar_o_processo", lambda: saidas.append(1))
        monkeypatch.setitem(app_module._MOTOR, "origem", "ajudante")
        monkeypatch.setenv("CORTES_PEDIDO_DE_ATUALIZACAO", str(motor.dados / ".pedido"))

        async def _t():
            assert app_module._reiniciar_para_a_copia() == "reiniciando"
            assert saidas == [], "a resposta tem de chegar ao navegador antes"
            await asyncio.sleep(1.7)
        corre(_t)
        assert saidas == [1]

    def test_no_docker_e_o_mesmo_reinicio_do_atualizar(self, motor, monkeypatch):
        sinais = []
        monkeypatch.setattr(app_module, "_sinal_ao_processo_1", lambda: sinais.append(1))
        monkeypatch.setattr(app_module.atualizar_motor, "subiu_pelo_compose", lambda: True)
        monkeypatch.setitem(app_module._MOTOR, "origem", "docker")

        async def _t():
            assert app_module._reiniciar_para_a_copia() == "reiniciando"
            await asyncio.sleep(1.2)
        corre(_t)
        assert sinais == [1] and app_module._reinicio_pedido is True

    def test_num_docker_sem_o_nosso_compose_quem_reinicia_e_a_pessoa(self, motor, monkeypatch):
        """Sem a politica de restart, parar o processo seria desligar o motor."""
        monkeypatch.setattr(app_module.atualizar_motor, "subiu_pelo_compose", lambda: False)
        monkeypatch.setitem(app_module._MOTOR, "origem", "docker")

        async def _t():
            return app_module._reiniciar_para_a_copia()
        assert corre(_t) == "esperando"

    def test_o_reinicio_que_nao_veio_pede_a_pessoa(self, motor):
        app_module._volta_do_backup.update(etapa="reiniciando")
        app_module._o_reinicio_nao_veio()
        assert app_module._volta_do_backup["etapa"] == "esperando"
        app_module._volta_do_backup.update(etapa=None)
        app_module._o_reinicio_nao_veio()
        assert app_module._volta_do_backup["etapa"] is None


# --------------------------------------------------------------------------- #
# Depois de voltar: nada e postado ate a pessoa conferir
# --------------------------------------------------------------------------- #

@pytest.fixture()
def voltou(motor):
    """Tres posts agendados na copia, com a hora de dois ja passada; um saiu depois
    da copia, e o programa sabe. O programa ja reabriu."""
    job_id = _projeto(motor, quantos=3)
    pubs = _agendar(job_id, daqui_a=timedelta(minutes=-5))

    async def _no_futuro():
        async with db.tenant() as t:
            linha = await t.get(db_models.Publication, pubs[2])
            linha.scheduled_at = datetime.now(timezone.utc) + timedelta(hours=3)
            await t.commit()
    corre(_no_futuro)
    nome = _copiar()
    assert _chama("POST", f"/api/publicacoes/{pubs[0]}/publicado",
                  {"url": "https://youtu.be/abcdefghijk"}).status_code == 200
    _voltar(motor, nome)
    assert _reabrir(motor)["ok"] is True
    motor.job, motor.pubs = job_id, pubs
    return motor


class TestConferencia:

    def _tela(self):
        r = _chama("GET", "/api/backup/conferencia")
        assert r.status_code == 200, r.text
        return r.json()["conferencia"]

    def test_o_que_o_programa_sabe_que_saiu_nao_volta_para_a_agenda(self, voltou):
        assert _publicacao(voltou.pubs[0]).status == "published"
        tela = self._tela()
        assert [p["id"] for p in tela["pendentes"]] == [voltou.pubs[1]]
        assert tela["levadas"] == 1 and tela["leu_o_de_agora"] is True
        assert copias.ler_nome(tela["antes"])["motivo"] == "restaurar", "da para desfazer"
        (pendente,) = tela["pendentes"]
        assert pendente["titulo"] == "Gato 2" and pendente["handle"] == "canal"
        assert pendente["plataforma"] == "youtube" and pendente["tem_video"] is True
        assert tela["agenda"]["total"] == 1 and tela["agenda"]["sem_video"] == []

    def test_o_agendador_e_a_automacao_esperam(self, voltou, monkeypatch):
        """O laco de verdade, com o relogio acelerado."""
        voltas = {"agendador": 0, "automacao": 0, "vigia": []}

        async def _agendador():
            voltas["agendador"] += 1

        async def _automacao():
            voltas["automacao"] += 1

        async def _vigia(agora=None, parado=False):
            voltas["vigia"].append(parado)

        async def _playlists():
            return 0
        monkeypatch.setattr(app_module, "_uma_volta_do_agendador", _agendador)
        monkeypatch.setattr(app_module, "_uma_volta_da_automacao", _automacao)
        monkeypatch.setattr(app_module, "_vigiar_os_posts", _vigia)
        monkeypatch.setattr(app_module, "_arrumar_playlists", _playlists)
        monkeypatch.setattr(app_module, "INTERVALO_DO_AGENDADOR", 0.01)
        monkeypatch.setattr(app_module, "INTERVALO_DA_AUTOMACAO", 0.01)
        monkeypatch.setattr(app_module, "ATRASO_INICIAL_DA_AUTOMACAO", 0)

        async def _por_um_instante():
            tarefas = [asyncio.create_task(app_module._laco_do_agendador()),
                       asyncio.create_task(app_module._laco_da_automacao())]
            await asyncio.sleep(0.15)
            for t in tarefas:
                t.cancel()
        corre(_por_um_instante)
        assert voltas["agendador"] == voltas["automacao"] == 0
        assert voltas["vigia"] and all(voltas["vigia"]), (
            "o post segurado de proposito viraria 'o post nao saiu' no celular")
        r = _chama("POST", "/api/backup/conferencia", {"nao_sairam": [voltou.pubs[1]],
                                                       "terminar": True})
        assert r.status_code == 200 and r.json()["conferencia"] is None, r.text
        corre(_por_um_instante)
        assert voltas["agendador"] and voltas["automacao"]
        assert voltas["vigia"][-1] is False

    def test_ja_saiu_vira_publicado_na_hora_da_agenda(self, voltou):
        marcado = _publicacao(voltou.pubs[1]).scheduled_at
        r = _chama("POST", "/api/backup/conferencia", {"sairam": [voltou.pubs[1]]})
        assert r.status_code == 200, r.text
        assert r.json()["conferencia"]["pendentes"] == []
        assert _publicacao(voltou.pubs[1]).status == "published"

        async def _posts():
            async with db.tenant() as t:
                return {p.publication_id: p.posted_at
                        for p in await t.all(db_models.PublicationPost)}
        assert corre(_posts)[voltou.pubs[1]] == marcado, (
            "com a hora de agora, a trava seguraria o proximo post a toa")

    def test_nao_saiu_volta_para_a_agenda_e_so_depois_de_terminar(self, voltou):
        r = _chama("POST", "/api/backup/conferencia", {"nao_sairam": [voltou.pubs[1]]})
        assert r.json()["conferencia"]["pendentes"] == []
        assert _publicacao(voltou.pubs[1]).status == "scheduled"
        assert app_module._parado_pelo_backup(), "falta a pessoa dizer que terminou"

    def test_o_que_a_pessoa_respondeu_vai_para_uma_copia_assim_que_termina(self, voltou):
        """As copias do dia sao de antes da volta: sem uma nova, um disco que morresse
        nas horas seguintes levaria o "ja saiu" junto, e o corte sairia de novo."""
        dados, agora = str(voltou.dados), datetime.now(timezone.utc)
        pasta = Path(copias.pasta_das_copias(dados))
        (antiga,) = pasta.glob("*_mao.zip")              # a de antes, e nao a deste segundo
        antiga.rename(pasta / f"{antiga.name[:23]}00-00-00_mao.zip")
        copias.mudar_estado(
            dados, ultima={"feita_em": (agora - timedelta(minutes=9)).isoformat()},
            restauracao={"ok": True, "quando": (agora - timedelta(minutes=5)).isoformat()})

        def volta():
            return corre(app_module._uma_volta_do_backup)["copia"]
        assert volta() is None, "enquanto a pessoa confere, a lista ainda muda"
        evento = app_module._backup["evento"] = threading.Event()
        try:
            r = _chama("POST", "/api/backup/conferencia",
                       {"sairam": [voltou.pubs[1]], "terminar": True})
        finally:
            app_module._backup["evento"] = None
        assert r.status_code == 200 and evento.is_set(), "nao espera a proxima volta do laco"
        nome = volta()
        assert nome and volta() is None, "uma so"
        with zipfile.ZipFile(pasta / nome) as z:
            solto = z.extract(copias.BANCO_NO_ZIP, voltou.tmp)
        with closing(sqlite3.connect(solto)) as con:
            (status,) = con.execute("SELECT status FROM publications WHERE id=?",
                                    (voltou.pubs[1],)).fetchone()
        assert status == "published"

    def test_nao_termina_com_post_sem_resposta(self, voltou):
        r = _chama("POST", "/api/backup/conferencia", {"terminar": True})
        assert r.status_code == 409 and r.json()["detail"] == {"erro": "faltam", "faltam": 1}
        assert app_module._parado_pelo_backup()

    def test_tirar_da_agenda_vale_para_os_futuros_tambem(self, voltou):
        r = _chama("POST", "/api/backup/conferencia", {"tirar": voltou.pubs[1:]})
        tela = r.json()["conferencia"]
        assert tela["pendentes"] == [] and tela["agenda"]["total"] == 0
        assert {_publicacao(p).status for p in voltou.pubs[1:]} == {"cancelled"}

    def test_o_que_a_pessoa_resolve_noutra_tela_sai_da_lista(self, voltou):
        assert _chama("POST", f"/api/publicacoes/{voltou.pubs[1]}/publicado",
                      {}).status_code == 200
        assert self._tela()["pendentes"] == []
        assert _chama("GET", "/api/backup").json()["conferencia"]["pendentes"] == 0

    def test_o_post_cujo_video_ficou_no_computador_antigo(self, voltou):
        """A copia nao leva os videos: na hora de postar, so falharia."""
        shutil.rmtree(voltou.saida / voltou.job)
        app_module.jobs.clear()
        tela = self._tela()
        assert [p["id"] for p in tela["agenda"]["sem_video"]] == [voltou.pubs[2]]
        assert tela["pendentes"][0]["tem_video"] is False
        assert tela["pendentes"][0]["titulo"] == "Gato 2", "o titulo esta no banco"

    def test_ids_estranhos_nao_mexem_em_nada(self, voltou):
        """`sairam` so vale para o que esta na lista: um futuro nao pode virar
        'publicado' por engano da tela."""
        for corpo in ({"sairam": [voltou.pubs[2], "x", 7, None]}, {"sairam": "tudo"},
                      {"nao_sairam": [voltou.pubs[2]]}):
            assert _chama("POST", "/api/backup/conferencia", corpo).status_code == 200
        assert _publicacao(voltou.pubs[2]).status == "scheduled"
        assert len(self._tela()["pendentes"]) == 1

    def test_verificar_agora_da_receita_explica_a_espera(self, voltou):
        canal = _canal("Receita")
        assert _chama("PUT", f"/api/canais/{canal}/receita", {
            "spec": {"fonte": {"tipo": "links", "links": ["https://youtu.be/abcdefghijk"]}},
            "ativa": True, "confirmar_direitos": True}).status_code == 200
        r = _chama("POST", f"/api/canais/{canal}/receita/rodar", {})
        assert r.status_code == 409 and "Backup" in r.json()["detail"]

    def test_o_lembrete_vem_depois_de_seis_horas_e_uma_vez_por_dia(self, voltou):
        agora = datetime.now(timezone.utc)

        def _olhar(horas):
            corre(lambda: app_module._uma_volta_do_backup(agora + timedelta(hours=horas)))
            return [a["titulo"] for a in _avisos()]
        assert _olhar(1) == []
        assert _olhar(7) == ["Os posts estão parados esperando você"]
        assert len(_olhar(8)) == 1

    def test_as_copias_continuam_saindo(self, voltou):
        copia = corre(lambda: app_module._uma_volta_do_backup(
            datetime.now(timezone.utc) + timedelta(hours=7)))["copia"]
        assert copia

    def test_o_vigia_parado_cancela_o_aviso_que_estava_agendado(self, voltou, monkeypatch):
        """O ntfy avisaria 'o post nao saiu' de um post segurado de proposito."""
        alvos = []
        monkeypatch.setattr(avisos, "tenants", lambda: [T])
        monkeypatch.setattr(avisos, "vigiar",
                            lambda tenant, alvo, agora=None: alvos.append(alvo))
        corre(app_module._vigiar_os_posts)
        corre(lambda: app_module._vigiar_os_posts(parado=True))
        assert alvos[0]["plataforma"] == "youtube" and alvos[1] is None

    def test_os_posts_das_outras_contas_da_instalacao_tambem(self, motor):
        """A copia e da instalacao inteira: a pessoa que a volta responde por
        todas as contas dela."""
        outro = db_models.new_id()

        async def _t():
            async with db.session() as s:
                s.add(db_models.Tenant(id=outro, plan="self_host"))
                await s.commit()
        corre(_t)
        ficha = db.usar_tenant(outro)
        try:
            job_id = _projeto(motor, quantos=2)
            app_module.jobs[job_id]["tenant_id"] = outro
            (motor.saida / job_id / ".tenant").write_text(outro)
            pubs = _agendar(job_id, handle="da-outra")
        finally:
            db.restaurar_tenant(ficha)
        _voltar(motor, _copiar())
        _reabrir(motor)
        tela = self._tela()
        assert {p["id"] for p in tela["pendentes"]} == set(pubs)
        r = _chama("POST", "/api/backup/conferencia", {
            "sairam": pubs[:1], "tirar": pubs[1:], "terminar": True})
        assert r.status_code == 200 and r.json()["conferencia"] is None, r.text
        ficha = db.usar_tenant(outro)
        try:
            assert [_publicacao(p).status for p in pubs] == ["published", "cancelled"]
        finally:
            db.restaurar_tenant(ficha)

    def test_sem_conferencia_nao_ha_o_que_responder(self, motor):
        r = _chama("POST", "/api/backup/conferencia", {"terminar": True})
        assert r.status_code == 409 and _codigo(r) == "sem_conferencia"
        assert _chama("GET", "/api/backup/conferencia").json() == {"conferencia": None}

    def test_o_fim_dos_videos_da_automacao_e_refeito_ao_terminar(self, voltou, monkeypatch):
        """Os cortes que ela fez depois da copia perderam a agenda que tinham."""
        canal = _canal("Receita")
        _chama("PUT", f"/api/canais/{canal}/receita", {
            "spec": {"fonte": {"tipo": "links", "links": ["https://youtu.be/abcdefghijk"]}},
            "ativa": True, "confirmar_direitos": True})

        async def _t():
            async with db.tenant() as t:
                (receita,) = await t.all(db_models.Recipe)
                for i, status in enumerate(("processando", "processado", "processando")):
                    t.add(db_models.Candidate(
                        recipe_id=receita.id, key=f"youtube:{i}", url="https://youtu.be/x",
                        license="cc-by", status=status, job_id=voltou.job))
                await t.commit()
        corre(_t)
        vistos = []

        async def _conferir(candidato):
            vistos.append((candidato.key, db.tenant_atual()))
            if candidato.key == "youtube:0":
                raise RuntimeError("um nao para o outro")
        monkeypatch.setattr(app_module, "_conferir_em_andamento", _conferir)
        r = _chama("POST", "/api/backup/conferencia", {
            "nao_sairam": [voltou.pubs[1]], "terminar": True})
        assert r.status_code == 200, r.text
        assert sorted(vistos) == [("youtube:0", T), ("youtube:2", T)]


    def test_trocar_de_copia_sem_responder_nao_posta_de_novo(self, motor):
        """O caso inteiro, com a automacao: o banco quebrou; a pessoa volta para a copia
        de hoje, ve a lista, e sem responder troca pela de ontem -- que tem o video ainda
        como "novo". Os cortes dele podem ter saido, e a automacao os agendaria outra vez."""
        canal = _canal("Receita")
        conta = _chama("POST", "/api/contas", {"platform": "youtube", "handle": "canal"}).json()
        assert _chama("PATCH", f"/api/canais/{canal}",
                      {"contas": [conta["id"]]}).status_code == 200
        assert _chama("PUT", f"/api/canais/{canal}/receita", {
            "spec": {"fonte": {"tipo": "links", "links": ["https://youtu.be/abcdefghijk"]}},
            "ativa": True, "confirmar_direitos": True}).status_code == 200

        async def _candidato(**campos):
            async with db.tenant() as t:
                achados = await t.all(db_models.Candidate)
                if not achados:
                    (receita,) = await t.all(db_models.Recipe)
                    achados = [t.add(db_models.Candidate(
                        recipe_id=receita.id, key="youtube:abcdefghijk", license="cc-by",
                        url="https://youtu.be/abcdefghijk", status="novo"))]
                for campo, valor in campos.items():
                    setattr(achados[0], campo, valor)
                await t.commit()
                return achados[0].status
        corre(_candidato)
        pasta = copias.pasta_das_copias(str(motor.dados))
        ontem = f"virtu-clips_{datetime.now() - timedelta(days=1):%Y-%m-%d}_10-00-00_mao.zip"
        os.replace(os.path.join(pasta, _copiar()), os.path.join(pasta, ontem))
        job_id = _projeto(motor, quantos=3, canal=canal)
        pubs = _agendar(job_id, daqui_a=timedelta(minutes=-5))
        corre(lambda: _candidato(status="processado", job_id=job_id,
                                 decided_at=datetime.now(timezone.utc)))
        hoje = _copiar()
        db.reset_engine()
        with open(app_module._banco_em_disco(), "wb") as f:
            f.write(b"isto nao e um banco" * 400)

        for nome in (hoje, ontem):
            _voltar(motor, nome)
            assert _reabrir(motor)["ok"] is True
            tela = self._tela()
            assert sorted(p["id"] for p in tela["pendentes"]) == sorted(pubs)
            assert tela["leu_o_de_agora"] is False, "a tela manda olhar cada conta"
        r = _chama("POST", "/api/backup/conferencia", {
            "sairam": pubs[:2], "nao_sairam": pubs[2:], "terminar": True})
        assert r.status_code == 200 and r.json()["conferencia"] is None, r.text
        assert corre(_candidato) == "processado", "a automacao terminou o servico dela"

        async def _todas():
            async with db.tenant() as t:
                return {p.id: p.status for p in await t.all(db_models.Publication)}
        assert corre(_todas) == {pubs[0]: "published", pubs[1]: "published",
                                 pubs[2]: "scheduled"}


# --------------------------------------------------------------------------- #
# Os projetos do disco e o banco que voltou
# --------------------------------------------------------------------------- #

class TestProjetosDepoisDaVolta:

    def test_o_projeto_feito_depois_da_copia_continua_podendo_ser_agendado(self, motor):
        nome = _copiar()
        job_id = _projeto(motor, quantos=2)
        _voltar(motor, nome)
        _reabrir(motor)
        tela = _chama("GET", "/api/backup/conferencia").json()["conferencia"]
        assert [p["id"] for p in tela["projetos_de_depois"]] == [job_id]
        assert len(_agendar(job_id)) == 2

    def test_o_projeto_que_nenhum_banco_conhece_ganha_registro(self, motor):
        """Trazido de outro computador, com a pasta e mais nada."""
        job_id = _projeto(motor, quantos=2, no_banco=False)
        novos = corre(app_module._registrar_projetos_que_faltam)
        assert novos == [job_id]
        assert corre(lambda: job_registry.no_banco(job_id)) == {
            "status": "completed", "cortes": 2}
        assert corre(app_module._registrar_projetos_que_faltam) == [], "uma vez so"

    def test_o_canal_apagado_volta_com_os_projetos_dele(self, motor):
        """Apagar o canal tira o canal da pasta de cada projeto, e e da pasta que
        a lista le: sem o acerto, ele voltaria vazio."""
        canal = _canal("Gatos")
        job_id = _projeto(motor, canal=canal)
        data = time.time() - 3600
        nome = _copiar()
        assert _chama("DELETE", f"/api/canais/{canal}").status_code == 200
        assert not (motor.saida / job_id / ".canal").exists()
        os.utime(motor.saida / job_id, (data, data))
        _voltar(motor, nome)
        _reabrir(motor)
        (projeto,) = _chama("GET", f"/api/jobs?canal={canal}").json()["jobs"]
        assert projeto["job_id"] == job_id
        assert abs(os.stat(motor.saida / job_id).st_mtime - data) < 1, (
            "a lista ordena por essa data")

    def test_a_pasta_vence_enquanto_o_canal_dela_existe(self, motor):
        gatos, caes = _canal("Gatos"), _canal("Cachorros")
        job_id = _projeto(motor, canal=gatos)
        nome = _copiar()
        _chama("PUT", f"/api/jobs/{job_id}/canal", {"channel_id": caes})
        _voltar(motor, nome)
        _reabrir(motor)
        assert (motor.saida / job_id / ".canal").read_text() == caes
        existem, no_banco = corre(app_module.canais.canal_de_cada_projeto)
        assert existem == {gatos, caes} and no_banco[job_id] == caes

    def test_a_marca_de_um_canal_que_a_copia_nao_tem_sai(self, motor):
        nome = _copiar()
        novo = _canal("Novo")
        job_id = _projeto(motor, canal=novo)
        _voltar(motor, nome)
        _reabrir(motor)
        assert not (motor.saida / job_id / ".canal").exists()

    def test_com_o_banco_fora_do_ar_fica_para_o_proximo_boot(self, motor, monkeypatch):
        nome = _copiar()
        _voltar(motor, nome)
        quebrado = [True]
        de_verdade = job_registry.no_banco

        async def _no_banco(job_id):
            if quebrado[0]:
                raise OSError("banco fora do ar")
            return await de_verdade(job_id)
        monkeypatch.setattr(job_registry, "no_banco", _no_banco)
        _projeto(motor, no_banco=False)
        _reabrir(motor)
        assert copias.conferencia(str(motor.dados))["registrar"] is True
        quebrado[0] = False
        corre(app_module._depois_da_volta)
        assert copias.conferencia(str(motor.dados))["registrar"] is False

    def test_a_pasta_de_um_projeto_a_caminho_nao_e_projeto(self, motor):
        meio = motor.saida / f"{copias_fora.TRAZENDO}{uuid.uuid4()}"
        meio.mkdir()
        (meio / "v_metadata.json").write_text('{"shorts": []}')
        app_module._recover_jobs_from_disk()
        assert app_module.jobs == {}


# --------------------------------------------------------------------------- #
# O segundo lugar
# --------------------------------------------------------------------------- #

@pytest.fixture()
def nuvem(motor):
    motor.nuvem = motor.tmp / "OneDrive"
    motor.nuvem.mkdir()
    return motor


def _escolher(motor, **opcoes):
    """Escolhe a pasta pela tela e espera a volta que isso dispara."""
    async def _t():
        r = await _pede("PUT", "/api/backup/fora", {"pasta": str(motor.nuvem), **opcoes})
        await app_module._cuidar_do_segundo_lugar(False, datetime.now(timezone.utc))
        if app_module._segundo_lugar["tarefa"]:
            await app_module._segundo_lugar["tarefa"]
        return r
    r = corre(_t)
    assert r.status_code == 200, r.text
    return r.json()


class TestSegundoLugar:

    def test_escolher_a_pasta_leva_as_copias_na_hora(self, nuvem):
        nome = _copiar()
        lugar = _escolher(nuvem)["lugar"]
        assert lugar["situacao"] == "ok" and lugar["por"] == "site"
        achadas = copias_fora.instalacoes(str(nuvem.nuvem),
                                          copias.instalacao(str(nuvem.dados)))
        assert [(i["esta"], [c["nome"] for c in i["copias"]]) for i in achadas] == [
            (True, [nome])]
        (dela,) = _chama("GET", "/api/backup/fora").json()["instalacoes"]
        assert dela["esta"] is True and dela["daqui"] is True
        # Trouxe a copia de outro computador: o que era deste continua sendo.
        copias._virar(str(nuvem.dados), "desde-2026-09-12-bb22")
        (dela,) = _chama("GET", "/api/backup/fora").json()["instalacoes"]
        assert dela["esta"] is False and dela["daqui"] is True
        corpo = _chama("GET", "/api/backup").json()["lugar"]
        assert corpo["ultima_volta"]["situacao"] == "ok"
        assert corpo["ultima_volta"]["copias"] == 1 and corpo["levando"] is False

    def test_a_copia_feita_a_mao_vai_junto(self, nuvem):
        _escolher(nuvem)

        async def _t():
            r = await _pede("POST", "/api/backup/agora", {})
            await app_module._segundo_lugar["tarefa"]
            return r.json()["copias"][0]["nome"]
        nome = corre(_t)
        r = _chama("GET", "/api/backup/fora").json()
        assert r["situacao"] == "ok"
        assert [c["nome"] for c in r["instalacoes"][0]["copias"]] == [nome]

    @pytest.mark.parametrize("pasta,codigo", [
        ("OneDrive\\Backup", "relativo"), ("{tmp}/nao-existe", "nao_existe"),
        ("{tmp}/dados", "do_programa"), ("{tmp}/saida/dentro", "do_programa"),
        (7, "vazio")])
    def test_a_pasta_que_nao_serve_diz_por_que(self, nuvem, pasta, codigo):
        (nuvem.saida / "dentro").mkdir()
        if isinstance(pasta, str):
            pasta = pasta.replace("{tmp}", str(nuvem.tmp))
        r = _chama("PUT", "/api/backup/fora", {"pasta": pasta})
        assert r.status_code == 422 and _codigo(r) == codigo, r.text
        assert _chama("GET", "/api/backup").json()["lugar"]["situacao"] == "sem_lugar"

    def test_esquecer_a_pasta(self, nuvem):
        _escolher(nuvem)
        r = _chama("PUT", "/api/backup/fora", {"pasta": None})
        assert r.json()["lugar"]["situacao"] == "sem_lugar"

        async def _t():
            await app_module._cuidar_do_segundo_lugar(True, datetime.now(timezone.utc))
        corre(_t)
        assert "fora" not in _estado(nuvem)
        assert (nuvem.nuvem / copias_fora.NOSSA_PASTA).is_dir(), "as copias de la ficam"

    def test_no_docker_a_pasta_e_pelo_atalho(self, nuvem, monkeypatch):
        """O site so saberia dar um caminho de dentro do container."""
        monkeypatch.setitem(app_module._MOTOR, "origem", "docker")
        r = _chama("PUT", "/api/backup/fora", {"pasta": str(nuvem.nuvem)})
        assert r.status_code == 409 and _codigo(r) == "pelo_atalho"
        assert _chama("GET", "/api/backup").json()["lugar"]["atalho"] is True
        assert _chama("GET", "/api/backup/lugares").json()["lugares"] == []
        r = _chama("PUT", "/api/backup/fora", {"projetos": True})
        assert r.status_code == 200 and r.json()["lugar"]["opcoes"]["projetos"] is True

    def test_a_pasta_do_atalho_aparece_com_o_nome_do_windows(self, nuvem, monkeypatch):
        copias_fora.preparar_lugar(str(nuvem.nuvem))
        monkeypatch.setenv("BACKUP_FORA", str(nuvem.nuvem))
        monkeypatch.setenv("BACKUP_FORA_NO_WINDOWS", r"C:\Users\User\OneDrive")
        lugar = _chama("GET", "/api/backup").json()["lugar"]
        assert lugar["mostrar"] == r"C:\Users\User\OneDrive" and lugar["por"] == "atalho"
        assert lugar["situacao"] == "ok" and lugar["mesmo_disco"] is False

    def test_a_pasta_presa_numa_rede_morta_nao_prende_a_tela(self, nuvem, monkeypatch):
        _escolher(nuvem)
        monkeypatch.setattr(app_module, "PRAZO_DO_LUGAR_S", 0.05)
        chamadas = []

        def _presa(raiz):
            chamadas.append(1)
            time.sleep(0.4)
            return "ok"
        monkeypatch.setattr(copias_fora, "situacao", _presa)

        async def _t():
            return [await app_module._situacao_do_lugar(str(nuvem.nuvem)) for _ in range(3)]
        assert corre(_t) == ["demorou"] * 3
        assert len(chamadas) == 1, "uma pergunta de cada vez: cada uma prende uma thread"

    def test_a_tela_nao_pergunta_ao_disco_no_fio_do_motor(self, nuvem, monkeypatch):
        """Com uma pasta de rede desligada, um `stat` leva meio minuto. No fio do laco
        de eventos, o motor inteiro pararia a cada pergunta do painel."""
        _escolher(nuvem)
        do_laco, perguntou = [], []

        def _mesmo_disco(*_):
            perguntou.append(threading.get_ident())
            return True
        monkeypatch.setattr(copias_fora, "mesmo_disco", _mesmo_disco)

        async def _t():
            do_laco.append(threading.get_ident())
            return (await app_module._backup_para_a_tela())["lugar"]
        assert corre(_t)["mesmo_disco"] is True
        assert perguntou and not set(perguntou) & set(do_laco)

        # A que nao responde: nem pergunta.
        perguntou.clear()
        monkeypatch.setattr(app_module, "PRAZO_DO_LUGAR_S", 0.05)
        monkeypatch.setattr(copias_fora, "situacao", lambda raiz: time.sleep(0.4) or "ok")
        lugar = corre(_t)
        assert lugar["situacao"] == "demorou" and lugar["mesmo_disco"] is False
        assert perguntou == []

    @pytest.mark.parametrize("fora,espera", [
        ({}, True),
        ({"mostrar": "outra", "quando": 0, "situacao": "ok"}, True),
        ({"quando": -30, "situacao": "ok"}, False),
        ({"quando": -61, "situacao": "ok"}, True),
        ({"quando": 30, "situacao": "ok"}, True),       # o relogio voltou
        ({"quando": -1, "situacao": "sumiu"}, True),
        ({"quando": -1, "situacao": "sem_marca"}, True),
        ({"quando": -1, "situacao": "erro"}, False),
        ({"quando": -1, "situacao": "ok", "espelho": {"situacao": "pausado"}}, True)])
    def test_quando_visitar_o_segundo_lugar(self, fora, espera):
        agora = datetime(2026, 12, 31, 12, tzinfo=timezone.utc)
        if "quando" in fora:
            fora = {"mostrar": "D:\\", **fora,
                    "quando": copias._iso(agora + timedelta(minutes=fora["quando"]))}
        assert app_module._hora_do_segundo_lugar({"fora": fora}, "D:\\", agora) is espera

    def test_o_espelho_cede_a_vez_a_um_video_mas_nao_para_sempre(self, motor):
        assert app_module._espelho_espera() is False
        app_module.jobs["x"] = {"status": "processing", "logs": []}
        assert app_module._espelho_espera() is True
        parado = app_module._segundo_lugar
        parado["parado_desde"] -= timedelta(hours=5)
        assert app_module._espelho_espera() is True
        parado["parado_desde"] -= timedelta(hours=2)
        assert app_module._espelho_espera() is False
        app_module._volta_do_backup["etapa"] = "guardando"
        assert app_module._espelho_espera() is True, "uma copia esta voltando"

    @pytest.mark.parametrize("espelho,recomeca", [("ok", True), ("pausado", False)])
    def test_a_paciencia_so_recomeca_depois_de_uma_volta_inteira(
            self, nuvem, monkeypatch, espelho, recomeca):
        desde = datetime(2026, 1, 1, tzinfo=timezone.utc)
        app_module._segundo_lugar["parado_desde"] = desde
        monkeypatch.setattr(copias_fora, "rodada", lambda *a, **k: {
            "situacao": "ok", "espelho": {"situacao": espelho}})
        corre(app_module._volta_do_segundo_lugar)
        assert app_module._segundo_lugar["parado_desde"] == (None if recomeca else desde)

    def test_a_copia_nova_nao_espera_o_espelho_que_esta_andando(self, nuvem, monkeypatch):
        _escolher(nuvem)
        voltas = []

        def _rodada(*a, so_copias=False, **k):
            voltas.append(so_copias)
            if not so_copias:
                time.sleep(0.3)
            return {"situacao": "ok"}
        monkeypatch.setattr(copias_fora, "rodada", _rodada)

        async def _t():
            agora = datetime.now(timezone.utc) + timedelta(hours=2)
            await app_module._cuidar_do_segundo_lugar(False, agora)
            await asyncio.sleep(0.05)
            await app_module._cuidar_do_segundo_lugar(True, agora)
            assert voltas == [False, True], "uma so das copias, com a outra andando"
            await app_module._segundo_lugar["tarefa"]
        corre(_t)

    def test_trocar_de_pasta_para_o_espelho_e_recomeca_na_nova(self, nuvem, monkeypatch):
        _escolher(nuvem, projetos=True)
        outra = nuvem.tmp / "HD"
        outra.mkdir()
        vistas = []

        def _rodada(dados, *a, parar=None, **k):
            vistas.append(copias_fora.onde(dados)["raiz"])
            for _ in range(1000):       # um espelho de horas, que so para se pedirem
                if len(vistas) > 1 or parar():
                    break
                time.sleep(0.005)
            return {"situacao": "ok"}
        monkeypatch.setattr(copias_fora, "rodada", _rodada)
        monkeypatch.setattr(app_module, "ATRASO_INICIAL_DO_BACKUP", 0)
        monkeypatch.setattr(app_module, "BACKUP_HORAS", 0.0)
        copias.mudar_estado(str(nuvem.dados), fora=None)      # vencido: visita ja

        async def _t():
            laco = asyncio.create_task(app_module._laco_do_backup())
            for _ in range(200):
                await asyncio.sleep(0.005)
                if vistas:
                    break
            r = await _pede("PUT", "/api/backup/fora", {"pasta": str(outra)})
            assert r.status_code == 200, r.text
            for _ in range(400):
                await asyncio.sleep(0.005)
                if len(vistas) > 1:
                    break
            laco.cancel()
        corre(_t)
        assert vistas[:2] == [str(nuvem.nuvem), str(outra)]

    def test_o_aviso_do_lugar_que_sumiu_espera_tres_dias(self, nuvem):
        def _olhar(situacao, dias):
            app_module._avisar_do_segundo_lugar({
                "situacao": situacao, "mostrar": str(nuvem.nuvem), "ruim_desde": copias._iso(
                    datetime.now(timezone.utc) - timedelta(days=dias))})
            return [a["titulo"] for a in _avisos()]
        assert _olhar("sumiu", 2.9) == [] and _olhar("ok", 9) == []
        assert _olhar("sumiu", 3.1) == ["Há 3 dias o backup não chega ao segundo lugar"]
        assert _olhar("sumiu", 4) == ["Há 3 dias o backup não chega ao segundo lugar"], (
            "de tres em tres dias")
        assert str(nuvem.tmp) not in json.dumps(_avisos(), ensure_ascii=False)

    def test_o_lugar_cheio_avisa_na_hora(self, nuvem):
        app_module._avisar_do_segundo_lugar({"situacao": "sem_espaco"})
        assert [a["titulo"] for a in _avisos()] == ["O lugar do backup está cheio"]

    def test_quando_sao_so_os_videos_o_aviso_diz_que_as_copias_vao(self, nuvem):
        """"O backup parou" assustaria quem so esta sem espaco para os cortes."""
        app_module._avisar_do_segundo_lugar({"situacao": "sem_espaco", "do_espelho": True})
        (aviso,) = _avisos()
        assert aviso["titulo"] == "Os cortes não cabem mais no lugar do backup"
        assert "As cópias continuam indo para lá" in aviso["texto"]

    def test_os_videos_que_nao_chegam_ha_tres_dias(self, nuvem):
        app_module._avisar_do_segundo_lugar({
            "situacao": "erro", "do_espelho": True, "ruim_desde": copias._iso(
                datetime.now(timezone.utc) - timedelta(days=3.1))})
        (aviso,) = _avisos()
        assert aviso["titulo"] == "Há 3 dias os cortes não chegam ao segundo lugar"
        assert "As cópias continuam indo para lá" in aviso["texto"]

    @pytest.mark.parametrize("na_lista", [True, False])
    def test_apagar_o_projeto_comeca_a_contagem_dele_la(self, nuvem, na_lista):
        job_id = _projeto(nuvem)
        _assentar(nuvem, job_id)
        _escolher(nuvem, projetos=True)
        la = nuvem.nuvem / copias_fora.NOSSA_PASTA / copias.instalacao(str(nuvem.dados)) \
            / "projetos" / job_id
        assert la.is_dir()
        if not na_lista:            # a segunda tentativa de quem o Windows recusou
            app_module.jobs.clear()
            for arquivo in (nuvem.saida / job_id).glob("*_metadata.json"):
                arquivo.unlink()
        assert _chama("DELETE", f"/api/jobs/{job_id}").status_code == 200
        assert not (nuvem.saida / job_id).exists()

        async def _dias(quantos):
            return await asyncio.to_thread(
                copias_fora.rodada, str(nuvem.dados), str(nuvem.saida), str(nuvem.envios),
                app_module._projetos_para_o_espelho,
                agora=datetime.now(timezone.utc) + timedelta(days=quantos))
        corre(lambda: _dias(29))
        assert la.is_dir(), "trinta dias para mudar de ideia"
        corre(lambda: _dias(31))
        assert not la.exists()

    def test_quanto_o_espelho_ocuparia(self, motor):
        _projeto(motor)
        r = _chama("GET", "/api/backup/lugares").json()
        assert r["espelho"]["projetos"] == 1 and r["espelho"]["bytes"] > 0
        assert isinstance(r["lugares"], list)


class TestTrazerProjetos:

    def _trazer(self, corpo):
        async def _t():
            r = await _pede("POST", "/api/backup/projetos", corpo)
            tarefa = app_module._trazendo["tarefa"]
            if tarefa:
                await tarefa
            return r
        return corre(_t)

    def test_do_computador_formatado_ate_a_agenda(self, nuvem):
        """O caso que o espelho existe para atender."""
        canal = _canal("Gatos")
        job_id = _projeto(nuvem, quantos=2, canal=canal)
        (nuvem.saida / job_id / ".origem.json").write_text(json.dumps({
            "license": "cc-by", "title": "Gatos", "author": "Estudio Livre",
            "url": "https://www.youtube.com/watch?v=abcdefghijk", "declared_by": "plataforma"}))
        _assentar(nuvem, job_id)
        _copiar()
        _escolher(nuvem, projetos=True)
        antiga = copias.instalacao(str(nuvem.dados))
        # Outro computador: nem banco, nem projetos, nem a instalacao de antes.
        db.reset_engine()
        for pasta in (nuvem.dados, nuvem.saida):
            shutil.rmtree(pasta)
            pasta.mkdir()
        app_module.jobs.clear()
        corre(db_seed.seed)
        _escolher(nuvem)
        (daqui,) = [i for i in _chama("GET", "/api/backup/fora").json()["instalacoes"]
                    if i["id"] == antiga]
        assert daqui["esta"] is False and daqui["projetos"] == 1
        r = _chama("GET", f"/api/backup/projetos?instalacao={antiga}").json()
        assert [(p["id"], p["aqui"]) for p in r["projetos"]] == [(job_id, False)]
        r = self._trazer({"instalacao": antiga})
        assert r.status_code == 202, r.text
        feito = _chama("GET", "/api/backup").json()["trazendo"]
        assert feito["rodando"] is False
        assert feito["resultado"] == {"situacao": "ok", "trazidos": 1, "ja_estavam": 0,
                                      "faltaram": 0}
        # O projeto esta na lista, no banco, com a licenca, e pode ir para a agenda. O
        # canal dele nao existe neste computador: a marca saiu.
        (projeto,) = _chama("GET", "/api/jobs").json()["jobs"]
        assert projeto["job_id"] == job_id and projeto["channel_id"] is None
        assert len(_agendar(job_id)) == 2

        async def _fontes():
            async with db.tenant() as t:
                return ([(f.adapter, f.input) for f in await t.all(db_models.Source)],
                        [l.license for l in await t.all(db_models.SourceLicense)])
        fontes, licencas = corre(_fontes)
        assert fontes == [("youtube", "https://www.youtube.com/watch?v=abcdefghijk")]
        assert licencas == ["cc-by"]

    def test_uma_vez_de_cada_vez(self, nuvem):
        _escolher(nuvem)
        app_module._trazendo["tarefa"] = object()
        r = _chama("POST", "/api/backup/projetos", {})
        assert r.status_code == 409 and _codigo(r) == "trazendo"

    def test_sem_o_lugar_diz_o_motivo(self, nuvem):
        r = _chama("POST", "/api/backup/projetos", {})
        assert r.status_code == 409 and _codigo(r) == "sem_lugar"
        assert _chama("GET", "/api/backup/projetos").json() == {
            "situacao": "sem_lugar", "projetos": [], "trazendo": None}

    def test_a_falha_aparece_na_tela(self, nuvem, monkeypatch):
        _projeto(nuvem)
        _escolher(nuvem, projetos=True)

        def _quebra(*a, **k):
            raise RuntimeError("x")
        monkeypatch.setattr(copias_fora, "trazer", _quebra)
        self._trazer({"ids": ["a", "b", 7]})
        assert _chama("GET", "/api/backup").json()["trazendo"]["resultado"] == {
            "situacao": "erro", "trazidos": 0, "ja_estavam": 0, "faltaram": 2}


# --------------------------------------------------------------------------- #
# O programa de verdade, do comeco ao fim
# --------------------------------------------------------------------------- #

# --------------------------------------------------------------------------- #
# As regras da tela leem ESTE motor
# --------------------------------------------------------------------------- #

NODE = shutil.which("node")


def _na_tela(expressao, **dados):
    """Uma regra de `lib/backup.js`, no `node`, com o que o motor respondeu."""
    modulo = Path(REPO, "dashboard", "src", "lib", "backup.js").as_uri()
    codigo = (f"import * as m from {json.dumps(modulo)};\n"
              f"const d = {json.dumps(dados)};\n"
              f"const r = {expressao};\n"
              "console.log(JSON.stringify(r === undefined ? null : r));\n")
    saida = subprocess.run([NODE, "--input-type=module", "-e", codigo], check=True, timeout=60,
                           capture_output=True, encoding="utf-8").stdout
    return json.loads(saida)


@pytest.mark.skipif(not NODE, reason="sem node nesta maquina")
class TestNaTela:
    """As regras tem os testes delas (`test_painel_do_backup.py`) com respostas
    escritas a mao; aqui elas leem as de verdade, para um campo renomeado no motor
    nao virar uma linha vazia na tela."""

    def test_as_copias_e_o_segundo_lugar(self, nuvem):
        antes = _chama("GET", "/api/backup").json()
        assert _na_tela("m.resumoDasCopias(d.t)", t=antes)["nivel"] == "espera"
        assert _na_tela("m.estadoDoLugar(d.t.lugar)", t=antes)["nivel"] == "atencao"
        job_id = _projeto(nuvem)
        _assentar(nuvem, job_id)
        _copiar()
        _escolher(nuvem, projetos=True)
        tela = _chama("GET", "/api/backup").json()
        assert _na_tela("m.resumoDasCopias(d.t)", t=tela)["texto"].startswith("Última cópia: ")
        assert _na_tela("m.estadoDoLugar(d.t.lugar)", t=tela)["texto"].startswith(
            "1 cópia guardada lá.")
        assert _na_tela("m.estadoDoEspelho(d.t.lugar)", t=tela) == {
            "nivel": "ok", "texto": "Os cortes de 1 projeto estão lá."}
        assert _na_tela("m.assuntoDoInicio(d.t)", t=tela) is None
        assert _na_tela("m.intervaloDaTela(d.t)", t=tela) == 60000
        medido = _chama("GET", "/api/backup/lugares").json()["espelho"]
        assert _na_tela("m.tamanhoDaOpcao('projetos', d.e)", e=medido)
        # O projeto que so esta la, e a copia que nao esta mais aqui.
        shutil.rmtree(nuvem.saida / job_id)
        projetos = _chama("GET", "/api/backup/projetos").json()["projetos"]
        falta = _na_tela("m.faltamAqui(d.p)", p=projetos)
        assert [p["id"] for p in falta["projetos"]] == [job_id] and falta["bytes"] > 0
        la = _chama("GET", "/api/backup/fora").json()["instalacoes"]
        assert _na_tela("m.paraVoltar(d.la, d.t.copias)", la=la, t=tela) == []
        assert _na_tela("m.paraVoltar(d.la, [])", la=la)[0]["daqui"] is True

    def test_conferir_voltar_e_a_lista(self, voltou):
        nome = next(c["nome"] for c in _chama("GET", "/api/backup").json()["copias"]
                    if c["motivo"] == "mao")
        resumo = _chama("POST", "/api/backup/conferir", {"nome": nome}).json()
        linhas = {l["id"]: l for l in _na_tela("m.comparar(d.copia.contagens, d.agora)", **resumo)}
        assert (linhas["contas"]["copia"], linhas["contas"]["agora"]) == (1, 1)
        assert linhas["agendados"]["copia"] == 3 and linhas["agendados"]["agora"] == 2
        assert _na_tela("m.quandoDaCopia(d.copia)", **resumo).startswith(("hoje às", "ontem às"))
        assert _na_tela("m.avisosDaVolta(d)", **resumo) == []
        assert _na_tela("m.fraseDoImpedimento(d.impedimento)", **resumo) is None
        tela = _chama("GET", "/api/backup").json()
        assert _na_tela("m.voltaQueNaoEntrou(d.t)", t=tela) is None, "ela entrou"
        assert _na_tela("m.fraseDoQueFalta(d.t.conferencia.pendentes)", t=tela) == (
            "Falta conferir um post.")
        c = _chama("GET", "/api/backup/conferencia").json()["conferencia"]
        assert " de hoje às " in _na_tela("m.fraseDaConferencia(d.c)", c=c) or (
            " de ontem às " in _na_tela("m.fraseDaConferencia(d.c)", c=c))
        assert _na_tela("m.fraseDasLevadas(d.c.levadas)", c=c).startswith("Um post")
        assert _na_tela("m.fraseDaAgenda(d.c.agenda)", c=c).startswith("Um post continua na agenda, ")
        assert all(_na_tela("d.c.pendentes.map((p) => m.horaDoPost(p.quando))", c=c))
        assert _na_tela("m.avisosDaConferencia(d.c)", c=c) == [], "a copia e daqui"
        assert _na_tela("m.fraseSemVideo(m.postsSemVideo(d.c))", c=c) is None
        # A pagina que ja estava aberta percebe que o banco e outro.
        assert _na_tela("m.oQueFazer({ etapa: null, ultimaVolta: null }, { ok: true, data: d.t })",
                        t=tela) == "recarregar"
        r = _chama("POST", "/api/backup/conferencia", {
            "sairam": [], "nao_sairam": [], "tirar": [], "terminar": True})
        assert _na_tela("m.mensagemDoErro(d.detail)", **r.json()) == "Ainda há posts para conferir."

    def test_a_agenda_que_voltou_antes_dos_videos(self, voltou):
        """O computador novo: a copia trouxe a agenda, e os projetos ainda nao vieram."""
        app_module.jobs.clear()
        c = _chama("GET", "/api/backup/conferencia").json()["conferencia"]
        sem = _na_tela("m.postsSemVideo(d.c)", c=c)
        assert (len(sem["daAgenda"]), len(sem["daLista"])) == (1, 1)
        frase = _na_tela("m.fraseSemVideo(m.postsSemVideo(d.c), { temLa: true })", c=c)
        assert frase.startswith("1 post da agenda está sem o vídeo neste computador")
        assert frase.endswith("Traga os projetos antes de terminar.")


def test_a_ordem_do_boot():
    """Cada um depende do de antes: a lista sem as pastas pela metade, a copia antes
    de a versao nova mexer nas tabelas, e o acerto com as tabelas ja la."""
    import inspect
    fonte = inspect.getsource(app_module.lifespan)
    passos = ["limpar_provisorias", "    _recover_jobs_from_disk()",
              "await _copiar_antes_da_versao_nova()", "await db_seed.seed()",
              "await _depois_da_volta()", "create_task(_laco_do_backup())"]
    onde = [fonte.index(p) for p in passos]
    assert onde == sorted(onde)
    assert fonte.count("if _faz_backup():") == 3, "o MCP por stdio roda o mesmo lifespan"

def test_o_programa_de_verdade_copia_volta_e_reabre(tmp_path):
    """`uvicorn app:app`, como no ajudante e no Docker: a copia sai sozinha ao abrir,
    a volta e pedida pela tela, o programa fecha e abre, e a troca aconteceu ANTES
    de o motor ler as chaves e o banco."""
    porta = 20000 + os.getpid() % 20000
    dados = tmp_path / "dados"
    ambiente = {k: v for k, v in os.environ.items()
                if not k.startswith(("BACKUP_", "AVISO", "YOUTUBE_")) and k not in (
                    "DATABASE_URL", "CORTES_SEM_BACKUP", "PROXY_URL",
                    *chaves_ia.VARIAVEIS)}
    ambiente.update(DATA_DIR=str(dados), OUTPUT_DIR=str(tmp_path / "saida"),
                    BACKUP_FIRST_TICK_SECONDS="0", ASR_RESIDENTE="0",
                    PROXY_DRAIN_SECONDS="0", PYTHONIOENCODING="utf-8")
    dados.mkdir()
    (dados / "chaves.json").write_text(json.dumps({
        "GROQ_API_KEY": "gsk_da_copia_123456789", "MISTRAL_API_KEY": "da-copia-1234567890"}))
    # Um projeto que ainda estava voltando do segundo lugar quando a luz caiu.
    provisoria = tmp_path / "saida" / f"{copias_fora.TRAZENDO}{uuid.uuid4()}"
    provisoria.mkdir(parents=True)
    log = open(tmp_path / "motor.log", "ab")
    base = f"http://127.0.0.1:{porta}"

    def _abrir():
        proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app:app", "--host", "127.0.0.1",
             "--port", str(porta)], cwd=REPO, env=ambiente, stdout=log, stderr=log)
        for _ in range(900):
            try:
                httpx.get(f"{base}/api/config", timeout=5)
                return proc
            except httpx.HTTPError:
                assert proc.poll() is None, (tmp_path / "motor.log").read_text(
                    encoding="utf-8", errors="replace")[-3000:]
                time.sleep(0.1)
        raise AssertionError("o motor nao abriu")

    def _fechar(proc):
        proc.kill()
        proc.wait(timeout=30)

    proc = _abrir()
    try:
        for _ in range(300):
            guardadas = httpx.get(f"{base}/api/backup", timeout=30).json()["copias"]
            if guardadas:
                break
            time.sleep(0.1)
        assert guardadas and guardadas[0]["motivo"] == "dia", "abriu e nao copiou"
        assert not provisoria.exists()
        # Um projeto que o programa cortou depois da copia, sem registro no banco.
        job_id = str(uuid.uuid4())
        (tmp_path / "saida" / job_id).mkdir()
        (tmp_path / "saida" / job_id / "v_clip_1.mp4").write_bytes(b"x")
        (tmp_path / "saida" / job_id / "v_metadata.json").write_text(json.dumps(
            {"shorts": [{"start": 0, "end": 30, "video_title_for_youtube_short": "Novo"}]}))
        r = httpx.post(f"{base}/api/canais", timeout=30, json={
            "name": "Depois da copia", "niche": "x", "requires_approval": False})
        assert r.status_code == 200, r.text
        (dados / "chaves.json").unlink()
        r = httpx.post(f"{base}/api/backup/restaurar", timeout=60,
                       json={"nome": guardadas[0]["nome"]})
        assert r.status_code == 202, r.text
        assert r.json()["voltando"]["etapa"] == "esperando"
        _fechar(proc)
        ambiente["MISTRAL_API_KEY"] = "do-env-desta-maquina-9999"
        proc = _abrir()
        corpo = httpx.get(f"{base}/api/backup", timeout=30).json()
        assert corpo["restauracao"]["ok"] is True and corpo["conferencia"], corpo
        assert httpx.get(f"{base}/api/canais", timeout=30).json()["canais"] == []
        tela = httpx.get(f"{base}/api/backup/conferencia", timeout=30).json()["conferencia"]
        assert [p["titulo"] for p in tela["projetos_de_depois"]] == ["Novo"]
        chaves = httpx.get(f"{base}/api/chaves", timeout=30).json()["variaveis"]
        assert chaves["GROQ_API_KEY"]["configurada"] is True, (
            "a chave da copia nao chegou ao motor")
        assert chaves["MISTRAL_API_KEY"] == {
            "configurada": True, "origem": "arquivo", "final": "9999"}, (
            "a da copia passou por cima do `.env` desta maquina")
        r = httpx.post(f"{base}/api/backup/conferencia", timeout=30, json={"terminar": True})
        assert r.status_code == 200 and r.json()["conferencia"] is None, r.text
    finally:
        _fechar(proc)
        log.close()


def test_o_mcp_ao_lado_do_motor_nao_mexe_no_backup(tmp_path):
    """O `mcp_stdio.py` importa a mesma app com o motor aberto: aplicar uma volta
    ali trocaria o banco debaixo dele."""
    dados = tmp_path / "dados"
    area = dados / copias.PASTA / copias.AREA
    area.mkdir(parents=True)
    (area / copias.PEDIDO).write_text('{"copia": {}}')
    r = subprocess.run(
        [sys.executable, "-c", "import mcp_stdio, os, app; "
         "print(os.environ['CORTES_SEM_BACKUP'], app._faz_backup())"],
        cwd=REPO, capture_output=True, text=True, timeout=300, encoding="utf-8",
        env={**{k: v for k, v in os.environ.items() if k != "CORTES_SEM_BACKUP"},
             "DATA_DIR": str(dados), "PYTHONIOENCODING": "utf-8"})
    assert "1 False" in r.stdout + r.stderr, r.stderr[-2000:]
    assert (area / copias.PEDIDO).exists()
