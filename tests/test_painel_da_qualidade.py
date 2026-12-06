"""A qualidade dos cortes no painel (etapa 7.2).

As regras puras de `lib/qualidade.js` rodam no `node` de verdade (sem node,
pula) e sao conferidas contra o motor: os estilos sao os do `template.py`, os
numeros que a tela diz sao os do `silencios.py` e do `emojis.py`, as etapas de
cada corte sao as do `progresso.py`, e o que o formulario manda e o que o
`/api/process` le. O resto e a forma das telas, lida na fonte.
"""
import asyncio
import json
import shutil
import subprocess
from pathlib import Path

import httpx
import pytest

import emojis
import progresso
import silencios
import template

RAIZ = Path(__file__).resolve().parent.parent
SRC = RAIZ / "dashboard" / "src"
NODE = shutil.which("node")
precisa_node = pytest.mark.skipif(not NODE, reason="sem node nesta maquina")


def _js(expressao, modulo="qualidade.js"):
    caminho = (SRC / "lib" / modulo).as_uri()
    codigo = (f"import * as m from {json.dumps(caminho)};\n"
              f"const r = {expressao};\n"
              f"console.log(JSON.stringify(r === undefined ? null : r));\n")
    saida = subprocess.run([NODE, "--input-type=module", "-e", codigo],
                           capture_output=True, encoding="utf-8", check=True, timeout=60).stdout
    return json.loads(saida)


def _fonte(*partes):
    return SRC.joinpath(*partes).read_text(encoding="utf-8")


@pytest.fixture()
def config():
    """O `/api/config` deste motor, de verdade."""
    app = pytest.importorskip("app")

    async def _do():
        transporte = httpx.ASGITransport(app=app.app)
        async with httpx.AsyncClient(transport=transporte, base_url="http://t") as c:
            return (await c.get("/api/config")).json()
    return asyncio.run(_do())


# --------------------------------------------------------------------------- #
# A tela e o motor falam das mesmas coisas
# --------------------------------------------------------------------------- #

@precisa_node
def test_os_estilos_e_os_numeros_sao_os_do_motor():
    assert sorted(_js("Object.keys(m.ESTILOS_DE_LEGENDA)")) == sorted(template.PRESETS_DE_LEGENDA)
    # O padrao do motor e o primeiro da lista, o que nao manda nada.
    assert _js("m.ESTILO_PADRAO") == template.PADRAO["captions"]["preset"]
    assert _js("m.PAUSA_MAX_S") == silencios.PAUSA_MAX_S_PADRAO
    assert _js("m.SEGUNDOS_POR_EMOJI") == emojis.SEGUNDOS_POR_EMOJI
    assert sorted(_js("Object.keys(m.FASES_DO_CORTE)")) == sorted(progresso.FASES + ("pronto",))


@precisa_node
def test_o_que_este_motor_oferece_chega_inteiro_a_tela(config):
    opcoes = _js(f"m.opcoesDoMotor({json.dumps(config['qualidade'])})")
    assert opcoes == {"silencios": True, "modelo": True,
                      "estilos": list(template.PRESETS_DE_LEGENDA),
                      "progresso": True, "emojis": True}


@precisa_node
def test_motor_antigo_nao_ganha_opcao_nenhuma():
    """Um motor de antes da 7.2 ignora os campos novos em silencio: sem a marca,
    a tela nao oferece nada -- e o pedido sai identico ao de antes."""
    vazio = {"silencios": False, "modelo": False, "estilos": [], "progresso": False, "emojis": False}
    assert _js("m.opcoesDoMotor(undefined)") == vazio
    assert _js("m.opcoesDoMotor({silencios: 'sim', estilos: 'limpo'})") == vazio
    escolhas = {"removerSilencios": True, "estilo": "estilo:limpo", "modelo": "groq", "emojis": True}
    assert _js(f"m.camposDoPedido({json.dumps(escolhas)}, m.opcoesDoMotor(null), "
               "{modelos: [{id: 'groq'}]})") == {}


# --------------------------------------------------------------------------- #
# O que vai no /api/process
# --------------------------------------------------------------------------- #

OPCOES = ("m.opcoesDoMotor({silencios: true, modelo: true, emojis: true, progresso: true, "
          f"estilos: {json.dumps(list(template.PRESETS_DE_LEGENDA))}}})")


def _campos(escolhas, modelos=(), templates=()):
    return _js(f"m.camposDoPedido({json.dumps(escolhas)}, {OPCOES}, "
               f"{{modelos: {json.dumps(list(modelos))}, templates: {json.dumps(list(templates))}}})")


@precisa_node
def test_nada_escolhido_nada_enviado():
    assert _campos(_js("m.ESCOLHAS_PADRAO")) == {}
    # O padrao escolhido de proposito tambem nao viaja: e o mesmo que nada.
    assert _campos({"estilo": "estilo:karaoke_fill", "modelo": "auto"}) == {}


@precisa_node
def test_o_que_foi_escolhido_vai_com_os_nomes_do_motor():
    campos = _campos({"removerSilencios": True, "estilo": "estilo:limpo", "modelo": "mistral",
                      "emojis": True}, modelos=[{"id": "mistral"}])
    assert campos == {"remover_silencios": "1", "estilo_legenda": "limpo",
                      "modelo_ia": "mistral", "emojis": "1"}
    assert _campos({"estilo": "template:abc"}, templates=[{"id": "abc"}]) == {"template_id": "abc"}


@precisa_node
def test_o_que_sumiu_volta_ao_padrao_em_vez_de_virar_erro():
    """Um template apagado, um estilo que o motor nao tem e uma IA sem chave
    seriam um 400 no envio -- e o video nao comecaria."""
    assert _campos({"estilo": "template:apagado"}, templates=[{"id": "outro"}]) == {}
    assert _campos({"estilo": "estilo:neon"}) == {}
    assert _campos({"modelo": "nvidia"}, modelos=[{"id": "groq"}]) == {}


def _processa(app, corpo):
    async def _do():
        transporte = httpx.ASGITransport(app=app.app)
        async with httpx.AsyncClient(transport=transporte, base_url="http://t") as c:
            return await c.post("/api/process", json=corpo)
    return asyncio.run(_do())


@precisa_node
def test_o_motor_entende_o_que_o_formulario_manda(tmp_path, monkeypatch):
    app = pytest.importorskip("app")
    import llm_cascade
    monkeypatch.setattr(app, "OUTPUT_DIR", str(tmp_path))
    monkeypatch.setattr(app, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(app, "jobs", {})
    monkeypatch.setattr(app, "_enqueue_job", lambda job_id, priority=2: None)

    async def _probe(url):
        return {"max_height": 1080, "duration": 600, "origem": None}

    async def _chave(request):
        return "chave-de-teste"
    monkeypatch.setattr(app, "_probe_youtube_quality", _probe)
    monkeypatch.setattr(app, "resolve_gemini", _chave)
    monkeypatch.setenv("GROQ_API_KEY", "gsk_teste")
    campos = _campos({"removerSilencios": True, "estilo": "estilo:centro", "modelo": "groq",
                      "emojis": True}, modelos=[{"id": "groq"}])
    r = _processa(app, {"url": "https://www.youtube.com/watch?v=abcdefghijk",
                        "acknowledged": True, **campos})
    assert r.status_code == 200, r.text
    env = app.jobs[r.json()["job_id"]]["env"]
    assert env[silencios.VARIAVEL_DO_JOB] == "1"
    assert env[emojis.VARIAVEL_DO_JOB] == "1"
    assert env[llm_cascade.VARIAVEL_DO_PRIMEIRO] == "groq"
    with open(env["CAPTION_TEMPLATE_FILE"], encoding="utf-8") as fh:
        assert json.load(fh)["captions"] == {"preset": "centro"}


@precisa_node
def test_as_escolhas_guardadas_sobrevivem_a_lixo():
    padrao = _js("m.ESCOLHAS_PADRAO")
    assert _js("m.lerEscolhas(null)") == padrao
    assert _js("m.lerEscolhas('{quebrado')") == padrao
    assert _js("m.lerEscolhas('[1,2]')")["modelo"] == "auto"
    guardado = {"removerSilencios": True, "estilo": "estilo:limpo", "modelo": "groq", "emojis": True}
    assert _js(f"m.lerEscolhas({json.dumps(json.dumps(guardado))})") == guardado
    assert _js("m.lerEscolhas(JSON.stringify({removerSilencios: 'sim', modelo: ''}))") == padrao


@precisa_node
def test_so_as_ias_prontas_entram_na_lista():
    local_llm = {"provider": "cascade", "cascade": {"providers": [
        {"id": "groq", "label": "Groq", "ready": True, "trains_on_data": False},
        {"id": "gemini", "label": "Gemini Flash", "ready": True, "trains_on_data": True},
        {"id": "mistral", "label": "Mistral", "ready": False, "trains_on_data": True},
    ]}}
    assert _js(f"m.modelosParaEscolher({json.dumps(local_llm)})") == [
        {"id": "groq", "nome": "Groq", "treina": False},
        {"id": "gemini", "nome": "Gemini Flash", "treina": True},
    ]
    # Um modelo local (LLM_BASE_URL) nao passa pela cascata: nada a escolher.
    assert _js("m.modelosParaEscolher({provider: 'openai', model: 'llama'})") == []
    assert _js("m.modelosParaEscolher(null)") == []


# --------------------------------------------------------------------------- #
# O carregamento
# --------------------------------------------------------------------------- #

@precisa_node
def test_cada_corte_diz_a_etapa_e_so_o_enquadramento_tem_numero():
    vista = progresso.vista({1: {"fase": "enquadramento", "feitos": 45, "total": 100},
                             2: {"fase": "legenda", "feitos": 90, "total": 90},
                             3: {"fase": "corte"}}, prontos=[3])
    linhas = _js(f"m.linhasDosCortes({json.dumps(vista)})")
    assert [(l["rotulo"], l["estado"], l["porcentagem"], l["pronto"]) for l in linhas] == [
        ("corte 1", "enquadrando 45%", 45, False),
        ("corte 2", "pondo a legenda", None, False),
        ("corte 3", "cortando", None, False),
        ("corte 4", "pronto", None, True),
    ]
    serie = _js(f"m.linhasDosCortes({json.dumps(vista)}, {{serie: true}})")
    assert serie[0]["rotulo"] == "parte 1"
    assert _js("m.linhasDosCortes(undefined)") == []
    assert _js("m.linhasDosCortes([{corte: 2, fase: 'inventada'}])")[0]["estado"] == "começando"


@precisa_node
def test_o_tempo_estimado_em_frases():
    previsao = progresso.restante({"total_s": 600, "base_jobs": 5}, 100)
    texto = _js(f"m.textoDaPrevisao({json.dumps(previsao)})")
    assert texto["principal"] == "faltam cerca de 8 min" and texto["passou"] is False
    assert "10 min no total" in texto["detalhe"] and "5 vídeos" in texto["detalhe"]
    passou = _js(f"m.textoDaPrevisao({json.dumps(progresso.restante({'total_s': 600, 'base_jobs': 3}, 700))})")
    assert passou["principal"] == "passou da estimativa" and passou["passou"] is True
    assert "10 min" in passou["detalhe"]
    poucos = _js("m.textoDaPrevisao(null, {motivo: 'historico', minimo: 3, medidos: 1})")
    assert poucos["principal"] is None and "3 vídeos" in poucos["detalhe"] and "1 até agora" in poucos["detalhe"]
    # Sem a duracao da fonte, a tela espera calada.
    assert _js("m.textoDaPrevisao(null, {motivo: 'fonte'})") is None
    assert _js("m.textoDaPrevisao(null, null)") is None


@precisa_node
def test_a_duracao_e_arredondada_de_proposito():
    valores = [0, 59, 60, 89, 90, 600, 3599, 3600, 3900, 7200, None]
    assert _js(f"{json.dumps(valores)}.map(m.duracaoAproximada)") == [
        "menos de 1 min", "menos de 1 min", "1 min", "1 min", "2 min", "10 min",
        "1 h", "1 h", "1 h 5 min", "2 h", "menos de 1 min"]


# --------------------------------------------------------------------------- #
# As telas
# --------------------------------------------------------------------------- #

def test_o_formulario_manda_a_qualidade_pelo_envio_de_sempre():
    criar = _fonte("components", "MediaInput.jsx")
    assert "camposDoPedido(escolhas, opcoes, { modelos, templates })" in criar
    assert "CHAVE_DAS_ESCOLHAS" in criar and "opcoesDoMotor(qualidadeNoMotor)" in criar
    assert "...(dados.qualidade || {})" in _fonte("lib", "processar.js")
    assert "qualidadeNoMotor: config.qualidade || null" in _fonte("contexts", "AuthContext.jsx")


def test_o_projeto_mostra_o_carregamento_menos_no_video_de_ia():
    projeto = _fonte("pages", "Projeto.jsx")
    assert "<CarregamentoDosCortes" in projeto
    assert "{!criacao && !compilacao && (" in projeto
    assert "data?.sem_previsao" in projeto


def test_o_modal_e_o_aplicar_a_todos_levam_os_emojis():
    cartao = _fonte("components", "ResultCard.jsx")
    assert "emojisNoMotor={emojisNoMotor}" in cartao and "emojisDoCorte={emojisDoCorte}" in cartao
    # Com emojis, nunca o desenho no navegador: so o servidor os poe.
    assert "!hasServerBurns && !options.emojis" in cartao
    projeto = _fonte("pages", "Projeto.jsx")
    assert "emojis: typeof options.emojis === 'boolean' ? options.emojis : undefined" in projeto
    assert "template: options.template || null" in projeto


def test_a_receita_oferece_as_pausas_e_os_emojis_so_com_o_motor_novo():
    receita = _fonte("components", "automacao", "ReceitaDoCanal.jsx")
    assert "opcoes.silencios && (" in receita and "opcoes.emojis && edicao.legenda && (" in receita
    assert "mudarEdicao('remover_silencios', v)" in receita and "mudarEdicao('emojis', v)" in receita
