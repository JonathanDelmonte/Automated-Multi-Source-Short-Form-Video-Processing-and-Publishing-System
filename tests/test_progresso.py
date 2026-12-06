"""O carregamento com numero de verdade (etapa 7.2).

A regra e a de 13-set-2026: barra que mente e pior que barra nenhuma. Os testes
prendem as duas medidas que viram numero -- os quadros do enquadramento de cada
corte e o tempo do job pela mediana desta maquina -- e o que NAO vira: etapa sem
quadros nao ganha porcentagem, e menos de tres jobs medidos nao ganham
estimativa.
"""
import ast
import asyncio
import io
import json
import os
import pathlib
import shutil
import subprocess
import time

import httpx
import pytest

import progresso

RAIZ = pathlib.Path(__file__).resolve().parent.parent


# --------------------------------------------------------------------------- #
# Os marcadores
# --------------------------------------------------------------------------- #

def test_o_marcador_so_sai_com_a_variavel_ligada(monkeypatch, capsys):
    monkeypatch.delenv(progresso.VARIAVEL, raising=False)
    progresso.fonte(600)
    progresso.fase(1, "corte")
    progresso.Quadros(1, 90)(90)
    assert capsys.readouterr().out == ""
    monkeypatch.setenv(progresso.VARIAVEL, "1")
    progresso.fonte(600, serie=True)
    progresso.fase(2, "legenda")
    assert capsys.readouterr().out.splitlines() == [
        "__FONTE__ 600.0 serie", "__CORTE__ 2 legenda"]


def test_os_marcadores_vao_e_voltam(monkeypatch, capsys):
    monkeypatch.setenv(progresso.VARIAVEL, "1")
    progresso.fonte(612.34)
    progresso.fase(3, "enquadramento")
    progresso.Quadros(3, 900)(450)
    linhas = capsys.readouterr().out.splitlines()
    assert [progresso.ler(l) for l in linhas] == [
        ("fonte", 612.3, False),
        ("fase", 3, "enquadramento"),
        ("quadros", 3, 450, 900),
    ]


def test_linha_comum_nao_e_marcador_e_marcador_estragado_nao_vaza():
    assert progresso.ler("🎬 corte 1: 13 cena(s)") is None
    assert progresso.ler("") is None
    assert progresso.ler("__CORTE__ 1 inventada") == ("invalido",)
    assert progresso.ler("__QUADROS__ um dois tres") == ("invalido",)
    assert progresso.ler("__FONTE__ muito") == ("invalido",)


def test_etapa_fora_da_lista_nao_e_anunciada(monkeypatch, capsys):
    monkeypatch.setenv(progresso.VARIAVEL, "1")
    progresso.fase(1, "inventada")
    progresso.fonte(0)
    progresso.fonte("nada")
    assert capsys.readouterr().out == ""


def test_os_quadros_avisam_uma_vez_por_intervalo_e_sempre_no_fim(monkeypatch, capsys):
    monkeypatch.setenv(progresso.VARIAVEL, "1")
    relogio = [100.0]
    aviso = progresso.Quadros(1, 90, relogio=lambda: relogio[0])
    for feitos, agora in ((10, 100.0), (20, 100.3), (30, 100.9), (40, 101.1),
                          (90, 101.2)):
        relogio[0] = agora
        aviso(feitos)
    saida = [progresso.ler(l) for l in capsys.readouterr().out.splitlines()]
    # 20 e 30 cairam dentro do intervalo; o ultimo quadro sai sempre.
    assert saida == [("quadros", 1, 10, 90), ("quadros", 1, 40, 90),
                     ("quadros", 1, 90, 90)]


def test_os_quadros_de_um_lote_somam_os_dos_anteriores(monkeypatch, capsys):
    monkeypatch.setenv(progresso.VARIAVEL, "1")
    progresso.Quadros(2, 100, base=60)(500)        # o ffmpeg nunca passa do total
    assert progresso.ler(capsys.readouterr().out.strip()) == ("quadros", 2, 100, 100)


def test_le_o_frame_do_progress_do_ffmpeg():
    assert progresso.ler_progresso_do_ffmpeg("frame=42\n") == 42
    assert progresso.ler_progresso_do_ffmpeg("fps=30.0") is None
    assert progresso.ler_progresso_do_ffmpeg("frame=N/A") is None


# --------------------------------------------------------------------------- #
# O estado de cada corte
# --------------------------------------------------------------------------- #

def test_a_vista_de_cada_corte():
    cortes = {}
    for evento in (("fase", 1, "corte"), ("fase", 1, "enquadramento"),
                   ("quadros", 1, 45, 90), ("fase", 2, "corte"),
                   ("quadros", 3, 5, 0)):           # total zero nao vira conta
        progresso.aplicar(cortes, evento)
    # O CLIP_READY usa o indice do main.py (0, 1, 2...); o painel, o numero.
    vista = progresso.vista(cortes, prontos=[3])
    assert vista == [
        {"corte": 1, "fase": "enquadramento", "quadros_feitos": 45,
         "quadros_total": 90, "porcentagem": 50},
        {"corte": 2, "fase": "corte", "quadros_feitos": None,
         "quadros_total": None, "porcentagem": None},
        {"corte": 4, "fase": "pronto", "quadros_feitos": None,
         "quadros_total": None, "porcentagem": None},
    ]


# --------------------------------------------------------------------------- #
# O tempo estimado
# --------------------------------------------------------------------------- #

def _timings(parede, fonte, serie=False):
    fatos = {"source_seconds": fonte}
    if serie:
        fatos["serie_partes"] = 12
    return {"wall_seconds": parede, "facts": fatos, "stages": {}}


def test_a_estimativa_e_a_mediana_dos_jobs_do_mesmo_tipo():
    recentes = [_timings(300, 600),            # 0,5
                _timings(2000, 1000, serie=True),
                _timings(6000, 600),           # 10: esperou fila, nao arrasta
                _timings(420, 600),            # 0,7
                _timings(330, 600),            # 0,55
                _timings(360, 600)]            # 0,6
    # A media daria 2.470 s; a mediana fica nos jobs normais.
    assert progresso.previsao(recentes, 1000) == {"total_s": 600, "base_jobs": 5}
    # Uma serie so se compara com series -- e aqui so ha uma.
    assert progresso.previsao(recentes, 1000, serie=True) is None


def test_quantos_jobs_a_estimativa_tem():
    recentes = [_timings(300, 600), _timings(100, 0), _timings(400, 600)]
    assert progresso.medidos(recentes) == 2
    assert progresso.medidos(recentes, serie=True) == 0
    assert progresso.medidos([_timings(300, 600)] * 50) == progresso.ULTIMOS_JOBS


def test_sem_tres_jobs_medidos_nao_ha_numero():
    criacao = {"wall_seconds": 90, "facts": {"spoken_seconds": 40}}
    assert progresso.previsao([_timings(300, 600), _timings(400, 600), criacao,
                               {"wall_seconds": 10}, None, "lixo"], 600) is None
    assert progresso.previsao([_timings(300, 600)] * 3, 0) is None


def test_vale_so_o_historico_recente():
    antigos = [_timings(6000, 600)] * 20
    recentes = [_timings(300, 600)] * 10
    assert progresso.previsao(recentes + antigos, 600)["total_s"] == 300


def test_o_restante_nunca_fica_negativo():
    prevista = {"total_s": 300, "base_jobs": 3}
    assert progresso.restante(prevista, 100) == {**prevista, "restante_s": 200,
                                                  "passou": False}
    assert progresso.restante(prevista, 400) == {**prevista, "restante_s": 0,
                                                  "passou": True}
    assert progresso.restante(None, 100) is None


# --------------------------------------------------------------------------- #
# Com ffmpeg de verdade
# --------------------------------------------------------------------------- #

@pytest.fixture()
def ffmpeg(tmp_path, monkeypatch):
    """Um `ffmpeg` no PATH: o do sistema, ou o do imageio-ffmpeg (CI)."""
    if shutil.which("ffmpeg"):
        return "ffmpeg"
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
    return "ffmpeg"


@pytest.fixture()
def reframe_v2():
    return pytest.importorskip("reframe_v2")


def test_o_ffmpeg_conta_os_quadros_ate_o_ultimo(ffmpeg, reframe_v2):
    vistos = []
    reframe_v2._run_com_progresso(
        [ffmpeg, "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=64x64:r=30",
         "-t", "3", "-f", "null", "-"], vistos.append, prazo_s=60)
    assert vistos and vistos[-1] == 90
    assert vistos == sorted(vistos)


def test_o_ffmpeg_que_falha_levanta_com_o_erro_dele(ffmpeg, reframe_v2, tmp_path):
    with pytest.raises(subprocess.CalledProcessError) as erro:
        reframe_v2._run_com_progresso(
            [ffmpeg, "-i", str(tmp_path / "nao-existe.mp4"), "-f", "null", "-"],
            lambda n: None, prazo_s=60)
    assert b"nao-existe.mp4" in erro.value.stderr


def test_o_ffmpeg_que_passa_do_prazo_e_morto(ffmpeg, reframe_v2):
    inicio = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired):
        reframe_v2._run_com_progresso(
            [ffmpeg, "-re", "-f", "lavfi", "-i", "testsrc2=s=64x64:r=30",
             "-t", "60", "-f", "null", "-"], lambda n: None, prazo_s=0.5)
    assert time.monotonic() - inicio < 20


@pytest.mark.skipif(os.name == "nt", reason="o atalho aqui e um script de shell; no "
                    "Windows o teste de cima ja roda por um (o shim do Chocolatey)")
def test_o_prazo_vale_mesmo_com_um_atalho_que_abre_o_ffmpeg(ffmpeg, reframe_v2, tmp_path):
    """No CI do Windows o `ffmpeg` do PATH e o shim do Chocolatey, que abre o de
    verdade como FILHO: matar so o shim deixava o filho vivo, segurando os
    canos, e o prazo de 0,5 s virava o video inteiro (60 s, 6-dez-2026). Aqui o
    atalho e um script que faz o mesmo, e o filho nao morre com ele -- o que
    segura o tempo e parar de ler no prazo."""
    real = shutil.which(ffmpeg)
    neto = tmp_path / "neto.pid"
    atalho = tmp_path / "ffmpeg-atalho"
    atalho.write_text(f'#!/bin/sh\n"{real}" "$@" &\necho $! > "{neto}"\nwait\n')
    atalho.chmod(0o755)
    inicio = time.monotonic()
    try:
        with pytest.raises(subprocess.TimeoutExpired):
            reframe_v2._run_com_progresso(
                [str(atalho), "-re", "-f", "lavfi", "-i", "testsrc2=s=64x64:r=30",
                 "-t", "60", "-f", "null", "-"], lambda n: None, prazo_s=0.5)
        assert time.monotonic() - inicio < 20
    finally:
        try:
            os.kill(int(neto.read_text()), 9)
        except (OSError, ValueError):
            pass


def test_um_aviso_que_quebra_nao_derruba_o_render(ffmpeg, reframe_v2):
    def _quebra(n):
        raise RuntimeError("o painel nao importa aqui")
    reframe_v2._run_com_progresso(
        [ffmpeg, "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=64x64:r=30",
         "-t", "1", "-f", "null", "-"], _quebra, prazo_s=60)


@pytest.fixture()
def clipe(ffmpeg, tmp_path):
    caminho = tmp_path / "clipe.mp4"
    subprocess.run([
        ffmpeg, "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", "testsrc2=s=320x180:r=30",
        "-f", "lavfi", "-i", "sine=f=440:r=48000",
        "-t", "3", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30",
        "-c:a", "aac", "-shortest", str(caminho),
    ], check=True)
    return caminho


@pytest.mark.parametrize("ramos_por_passada", [40, 1], ids=["uma-passada", "em-lotes"])
def test_o_enquadramento_avisa_os_quadros_do_corte(
        ffmpeg, reframe_v2, clipe, tmp_path, monkeypatch, capsys, ramos_por_passada):
    """O numero do corte vem do nome do arquivo (`_clip_2.mp4`), e em lotes a
    conta continua de onde o lote anterior parou -- nunca volta para tras."""
    monkeypatch.setenv(progresso.VARIAVEL, "1")
    monkeypatch.setattr(reframe_v2, "video_encode_args",
                        lambda _tier: ["-c:v", "libx264", "-preset", "ultrafast"])
    monkeypatch.setattr(reframe_v2, "_RAMOS_POR_PASSADA", ramos_por_passada)
    grafo = "[0:v]scale=108:192,setsar=1[v]"
    trechos = [(0, 40, "TRACK"), (40, 90, "TRACK")]
    trabalho = tmp_path / "trabalho"
    trabalho.mkdir()
    reframe_v2._render_numa_passada(str(clipe), str(tmp_path / "video_clip_2.mp4"),
                                    trechos, [grafo, grafo], 30.0, str(trabalho))
    eventos = [progresso.ler(l) for l in capsys.readouterr().out.splitlines()]
    quadros = [e for e in eventos if e and e[0] == "quadros"]
    assert quadros and quadros[-1] == ("quadros", 2, 90, 90)
    assert all(e[1] == 2 and e[3] == 90 for e in quadros)
    feitos = [e[2] for e in quadros]
    assert feitos == sorted(feitos)


def test_sem_numero_no_nome_o_enquadramento_nao_avisa(
        ffmpeg, reframe_v2, clipe, tmp_path, monkeypatch, capsys):
    """O editor de cortes renderiza pelo mesmo caminho, dentro do servidor: sem
    `_clip_N` no nome nao ha de quem falar, e nada vai para o log do servidor."""
    monkeypatch.setenv(progresso.VARIAVEL, "1")
    monkeypatch.setattr(reframe_v2, "video_encode_args",
                        lambda _tier: ["-c:v", "libx264", "-preset", "ultrafast"])
    reframe_v2._render_numa_passada(str(clipe), str(tmp_path / "recorte.mp4"),
                                    [(0, 90, "TRACK")], ["[0:v]scale=108:192,setsar=1[v]"],
                                    30.0, str(tmp_path))
    assert "__QUADROS__" not in capsys.readouterr().out


# --------------------------------------------------------------------------- #
# O main.py anuncia cada etapa
# --------------------------------------------------------------------------- #

def test_o_main_anuncia_todas_as_etapas_e_so_elas():
    arvore = ast.parse((RAIZ / "main.py").read_text(encoding="utf-8"))
    fases, fontes = set(), 0
    for no in ast.walk(arvore):
        if (isinstance(no, ast.Call) and isinstance(no.func, ast.Attribute)
                and isinstance(no.func.value, ast.Name) and no.func.value.id == "progresso"):
            if no.func.attr == "fase":
                assert isinstance(no.args[1], ast.Constant)
                fases.add(no.args[1].value)
            elif no.func.attr == "fonte":
                fontes += 1
    assert fases == set(progresso.FASES)
    assert fontes == 1


# --------------------------------------------------------------------------- #
# Do lado do servidor
# --------------------------------------------------------------------------- #

@pytest.fixture()
def motor(tmp_path, monkeypatch):
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "OUTPUT_DIR", str(tmp_path))
    monkeypatch.setattr(app, "jobs", {})
    perguntas = []

    async def _sem_banco():
        perguntas.append(1)
        return []
    monkeypatch.setattr(app, "_timings_do_banco", _sem_banco)
    app._perguntas_ao_banco = perguntas
    return app


def _chama(app, caminho):
    async def _do():
        transporte = httpx.ASGITransport(app=app.app)
        async with httpx.AsyncClient(transport=transporte, base_url="http://t") as c:
            return await c.get(caminho)
    return asyncio.run(_do())


ID = "0f0e0d0c-0b0a-4000-8000-000000000001"


def _job_medido(app, pasta_raiz, n, parede, fonte):
    job_id = f"0f0e0d0c-0b0a-4000-8000-00000000010{n}"
    pasta = pathlib.Path(pasta_raiz) / job_id
    pasta.mkdir()
    (pasta / "v.timings.json").write_text(json.dumps(_timings(parede, fonte)))
    return job_id


def test_os_marcadores_movem_o_estado_e_nao_chegam_ao_log(motor):
    app = motor
    app.jobs[ID] = {"status": "processing", "logs": app.LinhasDoLog()}
    saida = io.BytesIO(b"\n".join([
        b"linha que a pessoa le",
        b"__FONTE__ 600.0",
        b"__CORTE__ 1 corte",
        b"__CORTE__ 1 enquadramento",
        b"__QUADROS__ 1 45 90",
        b"__CORTE__ 2 corte",
        b"__QUADROS__ estragado",
        b"CLIP_READY 0 v_clip_1.mp4",
    ]) + b"\n")
    app.enqueue_output(saida, ID)
    job = app.jobs[ID]
    assert list(job["logs"]) == ["linha que a pessoa le"]
    assert job["fonte_s"] == 600.0 and job["serie_job"] is False
    assert job["cortes_progresso"] == {1: {"fase": "enquadramento", "feitos": 45, "total": 90},
                                       2: {"fase": "corte"}}
    assert job["ready_files"] == {0: "v_clip_1.mp4"}


def test_o_status_traz_cada_corte_e_o_tempo_estimado(motor, tmp_path):
    app = motor
    for n, parede in enumerate((300, 360, 420)):            # fatores 0,5 / 0,6 / 0,7
        _job_medido(app, tmp_path, n, parede, 600)
    app.jobs[ID] = {"status": "processing", "logs": app.LinhasDoLog(),
                    "fonte_s": 1000.0, "serie_job": False,
                    "inicio_processamento": time.time() - 100,
                    "cortes_progresso": {1: {"fase": "enquadramento", "feitos": 30, "total": 120}},
                    "ready_files": {1: "v_clip_2.mp4"}}
    corpo = _chama(app, f"/api/status/{ID}").json()
    assert corpo["cortes"] == [
        {"corte": 1, "fase": "enquadramento", "quadros_feitos": 30,
         "quadros_total": 120, "porcentagem": 25},
        {"corte": 2, "fase": "pronto", "quadros_feitos": None,
         "quadros_total": None, "porcentagem": None},
    ]
    previsao = corpo["previsao"]
    assert previsao["total_s"] == 600 and previsao["base_jobs"] == 3
    assert 495 <= previsao["restante_s"] <= 500 and previsao["passou"] is False
    assert corpo["sem_previsao"] is None

    # Calculada uma vez por job: a segunda pergunta so refaz a conta do relogio.
    _chama(app, f"/api/status/{ID}")
    assert len(app._perguntas_ao_banco) == 1


def test_o_proprio_job_e_o_mesmo_job_no_banco_e_no_disco_contam_uma_vez(motor, tmp_path,
                                                                         monkeypatch):
    app = motor
    medidos = [_job_medido(app, tmp_path, n, 300, 600) for n in range(2)]
    # O proprio job ja tem sidecar (uma retomada) e com fator absurdo.
    (tmp_path / ID).mkdir()
    (tmp_path / ID / "v.timings.json").write_text(json.dumps(_timings(60000, 600)))

    async def _banco():
        return [(medidos[0], _timings(300, 600))]
    monkeypatch.setattr(app, "_timings_do_banco", _banco)
    app.jobs[ID] = {"status": "processing", "logs": app.LinhasDoLog(),
                    "fonte_s": 600.0, "inicio_processamento": time.time()}
    # Dois jobs distintos (um no banco E no disco): ainda nao da para estimar,
    # e a tela fica sabendo quantos faltam.
    corpo = _chama(app, f"/api/status/{ID}").json()
    assert corpo["previsao"] is None
    assert corpo["sem_previsao"] == {"motivo": "historico",
                                     "minimo": progresso.MINIMO_DE_JOBS, "medidos": 2}


def test_sem_a_duracao_da_fonte_a_tela_espera_calada(motor):
    """Antes do estagio 02 medir a fonte nao ha o que estimar -- e isso nao e
    falta de historico. (Video de IA e compilacao nunca mandam a duracao.)"""
    app = motor
    app.jobs[ID] = {"status": "processing", "logs": app.LinhasDoLog(),
                    "inicio_processamento": time.time()}
    corpo = _chama(app, f"/api/status/{ID}").json()
    assert corpo["previsao"] is None and corpo["sem_previsao"] == {"motivo": "fonte"}


def test_historico_ilegivel_nao_vira_zero_medidos(motor, monkeypatch):
    app = motor

    def _quebrado():
        raise OSError("disco fora do ar")
    monkeypatch.setattr(app, "_timings_do_disco", _quebrado)
    app.jobs[ID] = {"status": "processing", "logs": app.LinhasDoLog(),
                    "fonte_s": 600.0, "inicio_processamento": time.time()}
    corpo = _chama(app, f"/api/status/{ID}").json()
    assert corpo["previsao"] is None and corpo["sem_previsao"] is None


def test_fora_do_processamento_nao_ha_carregamento(motor):
    app = motor
    app.jobs[ID] = {"status": "completed", "logs": app.LinhasDoLog(),
                    "cortes_progresso": {1: {"fase": "legenda"}}, "fonte_s": 600.0}
    corpo = _chama(app, f"/api/status/{ID}").json()
    assert corpo["cortes"] == [] and corpo["previsao"] is None
    assert corpo["sem_previsao"] is None


def test_o_job_liga_os_marcadores_e_marca_o_comeco(motor, tmp_path, monkeypatch):
    """O `run_job` liga a variavel no ambiente do subprocesso e zera o que uma
    execucao anterior do mesmo job deixou."""
    app = motor
    vistos = {}

    class _Popen:
        def __init__(self, cmd, **kw):
            vistos["env"] = kw["env"]
            self.stdout = io.BytesIO(b"")
            self.returncode = 1

        def poll(self):
            return 1

    async def _nada(*a, **k):
        return None
    monkeypatch.setattr(app.subprocess, "Popen", _Popen)
    monkeypatch.setattr(app.job_registry, "marcar_job", _nada)
    monkeypatch.setattr(app.asr_residente, "garantir", lambda *a: None)
    app.jobs[ID] = {"status": "queued", "logs": app.LinhasDoLog(),
                    "previsao": {"total_s": 1, "base_jobs": 3}, "medidos": 3,
                    "cortes_progresso": {1: {"fase": "legenda"}}}
    antes = time.time()
    try:
        asyncio.run(app.run_job(ID, {"cmd": ["x"], "env": {"A": "1"},
                                     "output_dir": str(tmp_path)}))
    except Exception:
        pass
    assert vistos["env"][progresso.VARIAVEL] == "1" and vistos["env"]["A"] == "1"
    job = app.jobs[ID]
    assert job["inicio_processamento"] >= antes
    assert "previsao" not in job and "cortes_progresso" not in job
    assert "medidos" not in job


def test_o_site_sabe_que_este_motor_mostra_o_carregamento(motor):
    assert _chama(motor, "/api/config").json()["qualidade"]["progresso"] is True
