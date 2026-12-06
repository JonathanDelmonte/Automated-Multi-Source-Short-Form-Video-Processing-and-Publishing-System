"""O que se escolhe na criacao (etapa 7.2): o estilo da legenda e o modelo de IA
que lidera a deteccao -- so naquele job, e sem tirar a reserva."""
import asyncio
import json
import os

import httpx
import pytest

import llm_cascade


# --------------------------------------------------------------------------- #
# O modelo na frente da cascata
# --------------------------------------------------------------------------- #

@pytest.fixture()
def chaves(monkeypatch):
    for nome in list(os.environ):
        if nome.endswith("_API_KEY") or nome in ("LLM_CASCADE", "OLLAMA_BASE_URL",
                                                 llm_cascade.VARIAVEL_DO_PRIMEIRO):
            monkeypatch.delenv(nome, raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "gsk_teste")
    monkeypatch.setenv("GEMINI_API_KEY", "AIza_teste")
    monkeypatch.setenv("MISTRAL_API_KEY", "m_teste")
    return monkeypatch


def _ids(duracao=None):
    return [p.id for p in llm_cascade.cascade(duracao)]


def test_o_escolhido_vai_na_frente_e_os_outros_ficam_de_reserva(chaves):
    padrao = _ids()
    assert padrao[:2] == ["groq", "gemini"]
    chaves.setenv(llm_cascade.VARIAVEL_DO_PRIMEIRO, "mistral")
    escolhido = _ids()
    assert escolhido[0] == "mistral"
    assert escolhido[1:] == [i for i in padrao if i != "mistral"]
    # Vale tambem para a fonte longa, que comeca no Gemini.
    assert _ids(3 * 3600)[0] == "mistral"


def test_escolher_quem_nao_tem_chave_nao_inventa_provedor(chaves):
    padrao = _ids()
    chaves.setenv(llm_cascade.VARIAVEL_DO_PRIMEIRO, "nvidia")      # sem NVIDIA_API_KEY
    assert _ids() == padrao
    chaves.setenv(llm_cascade.VARIAVEL_DO_PRIMEIRO, "inexistente")
    assert _ids() == padrao


def test_a_ordem_imposta_pelo_ambiente_nao_ganha_quem_ficou_de_fora(chaves):
    chaves.setenv("LLM_CASCADE", "gemini,groq")
    chaves.setenv(llm_cascade.VARIAVEL_DO_PRIMEIRO, "mistral")
    assert _ids() == ["gemini", "groq"]
    chaves.setenv(llm_cascade.VARIAVEL_DO_PRIMEIRO, "groq")
    assert _ids() == ["groq", "gemini"]


# --------------------------------------------------------------------------- #
# Pelo /api/process
# --------------------------------------------------------------------------- #

@pytest.fixture()
def motor(tmp_path, monkeypatch):
    app = pytest.importorskip("app")
    db = pytest.importorskip("db")
    db_seed = pytest.importorskip("db_seed")
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path}/t.db")
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "dados"))
    saida = tmp_path / "saida"
    saida.mkdir()
    monkeypatch.setattr(app, "OUTPUT_DIR", str(saida))
    monkeypatch.setattr(app, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(app, "jobs", {})
    monkeypatch.setattr(app, "_enqueue_job", lambda job_id, priority=2: None)

    async def _probe(url):
        return {"max_height": 1080, "duration": 600, "origem": None}

    async def _chave(request):
        return "chave-de-teste"
    monkeypatch.setattr(app, "_probe_youtube_quality", _probe)
    monkeypatch.setattr(app, "resolve_gemini", _chave)
    db.reset_engine()
    asyncio.run(db_seed.seed())
    yield app, saida
    db.reset_engine()


def _chama(app, metodo, url, corpo=None):
    async def _do():
        transport = httpx.ASGITransport(app=app.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as c:
            return await c.request(metodo, url, json=corpo)
    return asyncio.run(_do())


BASE = {"url": "https://www.youtube.com/watch?v=abcdefghijk", "acknowledged": True}


def test_o_modelo_escolhido_vira_variavel_do_job(motor):
    app, _ = motor
    r = _chama(app, "POST", "/api/process", {**BASE, "modelo_ia": "Mistral"})
    assert r.status_code == 200, r.text
    assert app.jobs[r.json()["job_id"]]["env"][llm_cascade.VARIAVEL_DO_PRIMEIRO] == "mistral"
    assert llm_cascade.VARIAVEL_DO_PRIMEIRO in app.ENV_DO_JOB
    r = _chama(app, "POST", "/api/process", {**BASE, "modelo_ia": "auto"})
    assert llm_cascade.VARIAVEL_DO_PRIMEIRO not in app.jobs[r.json()["job_id"]]["env"]
    r = _chama(app, "POST", "/api/process", {**BASE, "modelo_ia": "gpt-9"})
    assert r.status_code == 400 and "Modelo" in r.json()["detail"]


def _template_do_job(app, saida, job_id):
    caminho = app.jobs[job_id]["env"].get("CAPTION_TEMPLATE_FILE")
    assert caminho and caminho.startswith(str(saida / job_id))
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def test_o_estilo_escolhido_vai_para_a_legenda_do_job(motor):
    app, saida = motor
    r = _chama(app, "POST", "/api/process", {**BASE, "estilo_legenda": "limpo"})
    assert r.status_code == 200, r.text
    spec = _template_do_job(app, saida, r.json()["job_id"])
    assert spec["captions"] == {"preset": "limpo"}
    import template
    assert template.kwargs_de_legenda(spec)["font_name"] == "Verdana"
    r = _chama(app, "POST", "/api/process", {**BASE, "estilo_legenda": "neon"})
    assert r.status_code == 400 and "Estilo" in r.json()["detail"]
    r = _chama(app, "POST", "/api/process", BASE)
    assert "CAPTION_TEMPLATE_FILE" not in app.jobs[r.json()["job_id"]]["env"]


def test_com_um_template_o_estilo_troca_so_a_legenda_dele(motor):
    app, saida = motor
    r = _chama(app, "POST", "/api/templates", {
        "name": "Meu canal", "spec": {"name": "Meu canal",
                                      "captions": {"preset": "karaoke_box", "sizePt": 60},
                                      "safeArea": {"topPct": 10, "bottomPct": 25},
                                      "cuts": {"removeSilence": True}}})
    assert r.status_code == 200, r.text
    template_id = r.json()["template"]["id"] if "template" in r.json() else r.json()["id"]
    r = _chama(app, "POST", "/api/process",
               {**BASE, "template_id": template_id, "estilo_legenda": "centro"})
    assert r.status_code == 200, r.text
    spec = _template_do_job(app, saida, r.json()["job_id"])
    assert spec["captions"] == {"preset": "centro"}
    assert spec["safeArea"] == {"topPct": 10, "bottomPct": 25}
    assert spec["cuts"]["removeSilence"] is True


def test_o_site_sabe_o_que_este_motor_oferece(motor):
    app, _ = motor
    qualidade = _chama(app, "GET", "/api/config").json()["qualidade"]
    import template
    assert qualidade["modelo"] is True
    assert qualidade["estilos"] == list(template.PRESETS_DE_LEGENDA)
