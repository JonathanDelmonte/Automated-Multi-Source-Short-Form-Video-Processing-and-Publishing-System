"""Tirar os silencios do corte (etapa 7.2, o `cuts.removeSilence` do template):
a regra pura, o video de verdade montado pelo ffmpeg, e o caminho do pedido ao
`main.py`.

A regra tem tres promessas, e cada uma tem teste: so sai o que e silencio nas
DUAS medidas (lacuna entre palavras E audio abaixo do limiar); a pausa encolhe
ate o `maxGapMs`, nao some; e o resultado cabe no editor de cortes (no maximo 12
trechos, cada um com pelo menos 0,5 s).
"""
import ast
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import silencios

RAIZ = Path(__file__).resolve().parent.parent


def _palavras(*pares, inicio=0.0):
    return [(inicio + a, inicio + b) for a, b in pares]


# --------------------------------------------------------------------------- #
# A regra
# --------------------------------------------------------------------------- #

def test_a_pausa_longa_encolhe_ate_o_maximo_e_nao_some():
    palavras = _palavras((0.2, 1.0), (2.6, 3.0))
    emendas = silencios.cortes(palavras, [(1.0, 2.6)], 0.0, 3.5, pausa_max_s=0.4)
    assert emendas == [(1.2, 2.4)]
    # Ficam 0,2 s de silencio de cada lado: a pausa de 1,6 s vira 0,4 s.
    t = silencios.trechos(0.0, 3.5, emendas)
    assert t == [{"start": 0.0, "end": 1.2}, {"start": 2.4, "end": 3.5}]


def test_so_sai_o_que_e_silencio_nas_duas_medidas():
    """Uma lacuna sem palavra mas com som (um riso, uma musica, uma palavra que
    o whisper nao escreveu) fica; um silencio no meio de uma palavra, tambem."""
    palavras = _palavras((0.2, 1.0), (2.6, 3.0))
    assert silencios.cortes(palavras, [], 0.0, 3.5) == []
    # O silencio do audio esta DENTRO da segunda palavra, nao na lacuna.
    assert silencios.cortes(palavras, [(2.65, 2.95)], 0.0, 3.5) == []
    # So parte da lacuna e silencio: sai so essa parte, menos a folga.
    assert silencios.cortes(palavras, [(1.5, 2.2)], 0.0, 3.5) == [(1.7, 2.0)]


def test_pausa_curta_ou_emenda_pequena_nao_vale_o_pulo():
    palavras = _palavras((0.2, 1.0), (1.35, 2.0), (2.5, 3.0))
    # 0,35 s e 0,5 s de pausa: a segunda tiraria 0,1 s -- menos que o minimo.
    assert silencios.cortes(palavras, [(1.0, 1.35), (2.0, 2.5)], 0.0, 3.5,
                            pausa_max_s=0.4) == []


def test_inicio_e_fim_do_corte_nunca_saem():
    """O respiro antes da primeira palavra e depois da ultima e de proposito."""
    palavras = _palavras((2.0, 2.5), (2.6, 3.0))
    assert silencios.cortes(palavras, [(0.0, 2.0), (3.0, 6.0)], 0.0, 6.0) == []


def test_no_maximo_doze_trechos_ficando_as_pausas_maiores():
    # 15 palavras com 14 pausas: as de indice par sao maiores.
    pares, t = [], 0.0
    for i in range(15):
        pares.append((t, t + 0.6))
        t += 0.6 + (2.0 if i % 2 == 0 else 1.0)
    palavras = _palavras(*pares)
    silencios_do_audio = [(a[1], b[0]) for a, b in zip(palavras, palavras[1:])]
    emendas = silencios.cortes(palavras, silencios_do_audio, 0.0, t + 1.0)
    assert len(emendas) == silencios.MAX_TRECHOS - 1
    assert len(silencios.trechos(0.0, t + 1.0, emendas)) == silencios.MAX_TRECHOS
    # As sete pausas de 2 s (1,6 s tiradas) entram todas antes das de 1 s.
    assert sum(1 for a, b in emendas if round(b - a, 3) == 1.6) == 7
    assert emendas == sorted(emendas)


def test_trecho_curto_demais_junta_com_o_vizinho():
    """Uma palavra solta entre duas pausas viraria um trecho de 0,45 s (a
    palavra e a folga de cada lado), que o editor recusa: abre-se mao da menor
    das duas emendas."""
    palavras = _palavras((0.0, 1.0), (2.5, 2.55), (4.5, 5.5))
    emendas = silencios.cortes(palavras, [(1.0, 2.5), (2.55, 4.5)], 0.0, 6.0)
    trechos = silencios.trechos(0.0, 6.0, emendas)
    assert all(t["end"] - t["start"] >= silencios.MIN_TRECHO_S for t in trechos)
    assert emendas == [(2.75, 4.3)]         # a maior das duas ficou
    # Com a palavra um pouco maior, o trecho do meio chega a 0,5 s e as duas ficam.
    palavras = _palavras((0.0, 1.0), (2.5, 2.6), (4.5, 5.5))
    assert len(silencios.cortes(palavras, [(1.0, 2.5), (2.6, 4.5)], 0.0, 6.0)) == 2


def test_le_o_que_o_silencedetect_escreve():
    texto = """[silencedetect @ 0x55] silence_start: 1.2021
[silencedetect @ 0x55] silence_end: 2.79 | silence_duration: 1.5879
[silencedetect @ 0x55] silence_start: -0.01
[silencedetect @ 0x55] silence_end: 0.18 | silence_duration: 0.19
[silencedetect @ 0x55] silence_start: 5.5"""
    assert silencios.ler_silencedetect(texto) == [(1.2021, 2.79), (0.0, 0.18)]
    assert silencios.ler_silencedetect(texto, duracao=6.0)[-1] == (5.5, 6.0)


def test_os_trechos_vao_ao_quadro_exato_e_voltam():
    trechos = [{"start": 100.0, "end": 101.21}, {"start": 102.4, "end": 103.5}]
    quadros = silencios.no_quadro(trechos, 100.0, 30.0)
    assert quadros == [(0, 36), (72, 105)]
    assert silencios.trechos_no_quadro(quadros, 100.0, 30.0) == [
        {"start": 100.0, "end": 101.2}, {"start": 102.4, "end": 103.5}]
    grafo = silencios.grafo(quadros, 30.0)
    assert "trim=start_frame=0:end_frame=36" in grafo
    assert "atrim=start=2.400000:end=3.500000" in grafo
    assert grafo.endswith("[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]")


def test_a_taxa_ntsc_sai_exata_do_que_o_ffmpeg_escreve():
    linha = "  Stream #0:0[0x1](und): Video: h264 (High), yuv420p, 1080x1920, 29.97 fps, 29.97 tbr"
    assert silencios.ler_taxa(linha) == "30000/1001"
    assert silencios.ler_taxa("  Stream #0:0: Video: h264, 30 fps, 30 tbr") == "30/1"
    assert silencios.ler_taxa("  Stream #0:0: Audio: aac, 48000 Hz") is None


def test_liga_pelo_pedido_ou_pelo_template(tmp_path):
    assert silencios.config_do_job({}) is None
    assert silencios.config_do_job({"REMOVE_SILENCE": "1"}) == {
        "limiar_db": -35.0, "pausa_max_s": 0.4}
    caminho = tmp_path / "caption_template.json"
    caminho.write_text(json.dumps({"cuts": {"removeSilence": True, "thresholdDb": -40,
                                            "maxGapMs": 600}}), encoding="utf-8")
    assert silencios.config_do_job({"CAPTION_TEMPLATE_FILE": str(caminho)}) == {
        "limiar_db": -40.0, "pausa_max_s": 0.6}
    # O template desligado nao liga; o pedido do job liga com os numeros dele.
    caminho.write_text(json.dumps({"cuts": {"removeSilence": False, "maxGapMs": 600}}),
                       encoding="utf-8")
    assert silencios.config_do_job({"CAPTION_TEMPLATE_FILE": str(caminho)}) is None
    assert silencios.config_do_job({"CAPTION_TEMPLATE_FILE": str(caminho),
                                    "REMOVE_SILENCE": "1"})["pausa_max_s"] == 0.6
    # Numero absurdo fica no limite, em vez de derrubar o corte.
    caminho.write_text(json.dumps({"cuts": {"removeSilence": True, "maxGapMs": 5}}),
                       encoding="utf-8")
    assert silencios.config_do_job({"CAPTION_TEMPLATE_FILE": str(caminho)})["pausa_max_s"] == 0.1


def test_os_limites_sao_os_do_editor_de_cortes():
    """O resultado e um recorte do editor: tem de poder ser aberto nele."""
    import recut
    assert silencios.MAX_TRECHOS == recut.MAX_SEGMENTS
    assert silencios.MIN_TRECHO_S == recut.MIN_SEGMENT_SECONDS


# --------------------------------------------------------------------------- #
# Com ffmpeg de verdade
# --------------------------------------------------------------------------- #

@pytest.fixture()
def ffmpeg(tmp_path, monkeypatch):
    """Um `ffmpeg` no PATH: o do sistema, ou o do imageio-ffmpeg (CI)."""
    if not shutil.which("ffmpeg"):
        try:
            import imageio_ffmpeg
            exe = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            pytest.skip("sem ffmpeg nem imageio-ffmpeg")
        pasta = tmp_path / "bin"
        pasta.mkdir()
        destino = pasta / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
        try:
            destino.symlink_to(exe)
        except OSError:
            shutil.copy(exe, destino)
        monkeypatch.setenv("PATH", f"{pasta}{os.pathsep}{os.environ.get('PATH', '')}")
    import ffmpeg_utils
    rapido = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "32", "-pix_fmt", "yuv420p"]
    monkeypatch.setattr(ffmpeg_utils, "video_encode_args", lambda tier=None: list(rapido))
    return "ffmpeg"


#: Onde ha fala no corte de teste: o resto e silencio de verdade (zeros).
FALAS = ((0.2, 1.2), (2.8, 3.6), (5.0, 5.8))


def _corte(pasta, taxa="30"):
    caminho = str(pasta / "v_clip_1.mp4")
    fala = "+".join(f"between(t,{a},{b})" for a, b in FALAS)
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-f", "lavfi", "-i", f"testsrc=size=320x568:rate={taxa}:duration=6",
         "-f", "lavfi", "-i", f"aevalsrc='if({fala},0.5*sin(2*PI*440*t),0)':s=48000:d=6",
         "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-shortest", caminho], check=True, capture_output=True)
    return caminho


def _medir(caminho):
    """(quadros, duracao do video, duracao do audio) pelo proprio ffmpeg."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", caminho, "-map", "0:v:0", "-f", "null",
                        "-"], capture_output=True, text=True)
    quadros = int(re.findall(r"frame=\s*(\d+)", r.stderr)[-1])
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", caminho, "-map", "0:a:0", "-f", "null",
                        "-"], capture_output=True, text=True)
    h, m, s = re.findall(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)", r.stderr)[-1]
    return quadros, int(h) * 3600 + int(m) * 60 + float(s)


def _transcricao(inicio):
    palavras = []
    for a, b in FALAS:
        meio = (a + b) / 2
        palavras += [{"word": " uma", "start": inicio + a, "end": inicio + meio},
                     {"word": " fala", "start": inicio + meio, "end": inicio + b}]
    return {"language": "pt", "segments": [{"start": inicio, "end": inicio + 6,
                                            "text": "", "words": palavras}]}


@pytest.mark.parametrize("taxa", ["30", "30000/1001"])
def test_o_corte_sai_sem_as_pausas_e_com_o_som_colado_na_imagem(ffmpeg, tmp_path, taxa):
    corte = _corte(tmp_path, taxa)
    import layout_ranges
    layout_ranges.write(corte, [(0.0, 6.0, "split")])
    inicio = 100.0
    feito = silencios.tirar(corte, _transcricao(inicio), inicio, inicio + 6.0,
                            {"limiar_db": -35.0, "pausa_max_s": 0.4}, log=lambda *_: None)
    assert feito is not None
    assert os.path.basename(feito["arquivo"]).startswith("recut_")
    assert feito["arquivo"].endswith("_v_clip_1.mp4")
    assert os.path.exists(corte)                       # o enquadrado fica intacto
    assert feito["pausas"] == 2
    # As duas pausas (1,6 s e 1,4 s) viram 0,4 s cada: saem 2,2 s.
    assert abs(feito["depois_s"] - 3.8) < 0.1
    fps = float(eval(silencios.ler_taxa(subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", corte], capture_output=True, text=True).stderr)))
    quadros, duracao_do_audio = _medir(feito["arquivo"])
    # Os quadros pedidos, ate o ultimo que o corte tem (6 s a 29,97 sao 179).
    no_corte = _medir(corte)[0]
    esperados = sum(min(q1, no_corte) - q0 for q0, q1 in feito["quadros"])
    assert quadros == esperados
    # Som e imagem com a mesma duracao: nenhuma emenda escorregou.
    assert abs(duracao_do_audio - quadros / fps) < 0.05
    # O mapa de camadas acompanhou o recorte.
    cobre = sum(r["end"] - r["start"] for r in layout_ranges.read(feito["arquivo"]))
    assert abs(cobre - feito["depois_s"]) < 0.05
    # E a fala esta onde a conta diz: os silencios que sobraram tem ~0,4 s.
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", feito["arquivo"], "-af",
                        "silencedetect=noise=-35dB:d=0.3", "-f", "null", "-"],
                       capture_output=True, text=True)
    internos = [s for s in silencios.ler_silencedetect(r.stderr)
                if s[0] > 0.5 and s[1] < feito["depois_s"] - 0.5]
    assert len(internos) == 2
    assert all(abs((b - a) - 0.4) < 0.08 for a, b in internos)


def test_sem_pausa_para_tirar_o_corte_segue_como_esta(ffmpeg, tmp_path):
    corte = _corte(tmp_path)
    # A transcricao diz que se fala o tempo todo: nao ha lacuna entre palavras.
    transcricao = {"segments": [{"words": [{"word": " a", "start": 0.0, "end": 3.0},
                                           {"word": " b", "start": 3.0, "end": 6.0}]}]}
    assert silencios.tirar(corte, transcricao, 0.0, 6.0,
                           {"limiar_db": -35.0, "pausa_max_s": 0.4}, log=lambda *_: None) is None
    assert [n for n in os.listdir(tmp_path) if n.startswith("recut_")] == []


# --------------------------------------------------------------------------- #
# O caminho ate o pipeline
# --------------------------------------------------------------------------- #

def _corpo_do_corte():
    arvore = ast.parse((RAIZ / "main.py").read_text(encoding="utf-8"))
    for no in ast.walk(arvore):
        if isinstance(no, ast.FunctionDef) and no.name == "_process_one_clip":
            return ast.get_source_segment((RAIZ / "main.py").read_text(encoding="utf-8"), no)
    raise AssertionError("nao achei o _process_one_clip no main.py")


def test_gancho_e_legenda_queimam_o_recorte_no_tempo_dele():
    """Com o recorte sem silencios, gancho e legenda vao no arquivo NOVO e com as
    palavras no tempo dele -- no arquivo enquadrado, a legenda ficaria na pausa
    que saiu."""
    corpo = _corpo_do_corte()
    assert "silencios.tirar(clip_final_path" in corpo
    assert "auto_hook_clip(clip_final_path" not in corpo
    assert re.search(r"auto_caption_clip\(\s*deliver_path, falas, falas_ini, falas_fim", corpo)
    assert "hook_grounding.reground(deliver_path, clip, falas" in corpo
    assert '"recipe"' in corpo and "virtual_transcript" in corpo


def test_a_receita_manda_remover_silencios():
    import receitas
    spec = receitas.normalizar({"fonte": {"tipo": "busca", "tema": "gatos"},
                                "edicao": {"remover_silencios": True}})
    assert spec["edicao"]["remover_silencios"] is True
    assert receitas.normalizar({"fonte": {"tipo": "busca", "tema": "gatos"}})[
        "edicao"]["remover_silencios"] is False
    with pytest.raises(receitas.ReceitaInvalida):
        receitas.normalizar({"fonte": {"tipo": "busca", "tema": "gatos"},
                             "edicao": {"remover_silencios": "sim"}})
    app = pytest.importorskip("app")
    corpo = app._pedido_de_corte(spec, "canal", {})
    assert corpo["remover_silencios"] is True


@pytest.fixture()
def motor(tmp_path, monkeypatch):
    app = pytest.importorskip("app")
    db = pytest.importorskip("db")
    db_seed = pytest.importorskip("db_seed")
    import asyncio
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
    yield app
    db.reset_engine()


def _pedir(app, corpo):
    import asyncio
    import httpx

    async def _do():
        transport = httpx.ASGITransport(app=app.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as c:
            return await c.post("/api/process", json=corpo)
    return asyncio.run(_do())


def test_o_pedido_liga_para_este_job_e_a_retomada_guarda(motor):
    base = {"url": "https://www.youtube.com/watch?v=abcdefghijk", "acknowledged": True}
    r = _pedir(motor, {**base, "remover_silencios": True})
    assert r.status_code == 200, r.text
    env = motor.jobs[r.json()["job_id"]]["env"]
    assert env[silencios.VARIAVEL_DO_JOB] == "1"
    assert silencios.VARIAVEL_DO_JOB in motor.ENV_DO_JOB
    # Sem pedir, nada liga.
    r = _pedir(motor, base)
    assert silencios.VARIAVEL_DO_JOB not in motor.jobs[r.json()["job_id"]]["env"]
    # O site novo com o programa antigo: e esta marca que deixa oferecer a caixa.
    import asyncio
    assert asyncio.run(motor.get_config())["qualidade"]["silencios"] is True


def test_o_template_recusa_o_que_o_silencios_nao_obedeceria():
    import template
    doc = template.normalizar({"cuts": {"removeSilence": True, "maxGapMs": 600}})
    assert doc["cuts"] == {"removeSilence": True, "thresholdDb": -35, "maxGapMs": 600}
    for ruim in ({"maxGapMs": 50}, {"maxGapMs": 9000}, {"removeSilence": "sim"}):
        with pytest.raises(template.TemplateInvalido):
            template.normalizar({"cuts": ruim})
