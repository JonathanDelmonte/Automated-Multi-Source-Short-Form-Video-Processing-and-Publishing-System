"""Emojis sugeridos na legenda (etapa 7.2).

O que os testes prendem, em ordem de importancia:

1. **o emoji nunca cobre a legenda.** Com ffmpeg de verdade, a caixa do emoji
   termina acima do bloco da legenda -- de uma linha ou de varias, embaixo ou no
   meio do quadro.
2. **a legenda nunca se perde por causa dele**: uma queima que cai com os
   emojis tenta de novo sem eles, e um template com `captions.emojis` nao vira
   argumento estranho do `generate_ass`.
3. a escolha: o dicionario so casa palavras de verdade (e nao as figuras de
   linguagem que ele deixou de fora), espalha os emojis pelo corte e e a mesma
   toda vez.
"""
import ast
import asyncio
import json
import os
import pathlib
import shutil
import subprocess

import pytest

import emojis
import subtitles
import template

RAIZ = pathlib.Path(__file__).resolve().parent.parent


def _transcricao(palavras, idioma="pt", passo=0.5, fala=0.4, inicio=0.0):
    words, t = [], inicio
    for p in palavras:
        words.append({"word": " " + p, "start": round(t, 3), "end": round(t + fala, 3)})
        t += passo
    return {"language": idioma, "segments": [
        {"start": inicio, "end": t, "text": " ".join(palavras), "words": words}]}


# --------------------------------------------------------------------------- #
# O dicionario
# --------------------------------------------------------------------------- #

def test_nenhuma_forma_aponta_para_dois_emojis_no_mesmo_idioma():
    for lingua in emojis.IDIOMAS:
        vistos = {}
        for emoji, formas in emojis.CONCEITOS:
            assert set(formas) <= set(emojis.IDIOMAS), emoji
            for forma in (formas.get(lingua) or "").split():
                assert forma not in vistos, f"{lingua}: '{forma}' em {vistos.get(forma)} e {emoji}"
                vistos[forma] = emoji


def test_as_formas_ja_estao_como_a_palavra_chega():
    for emoji, formas in emojis.CONCEITOS:
        for texto in formas.values():
            for forma in texto.split():
                for parte in forma.split("_"):
                    assert emojis.normalizar(parte) == parte, (emoji, forma)


def test_nenhum_emoji_que_o_windows_desenharia_errado():
    """Bandeira no Windows sao duas letras; tom de pele e emoji composto (ZWJ)
    dependem da versao da fonte. Nada disso entra."""
    for emoji, _ in emojis.CONCEITOS:
        for ch in emoji:
            cp = ord(ch)
            assert not 0x1F1E6 <= cp <= 0x1F1FF, f"bandeira: {emoji}"
            assert not 0x1F3FB <= cp <= 0x1F3FF, f"tom de pele: {emoji}"
            assert cp != 0x200D, f"composto: {emoji}"


@pytest.mark.parametrize("palavras", [
    "todo mundo viu".split(),          # "mundo" seria 🌎
    "meu deus do céu".split(),         # exclamacao, nao reza
    "olha isso aqui".split(),          # muleta, nao olhar
    "ele bebe agua".split(),           # o verbo, nao o bebê
    "ao mesmo tempo".split(),          # "tempo" seria ⏰
    "eu ia sair".split(),              # "ia" e verbo, nao IA
    "o jogo acabou".split(),           # jogo: partida ou videogame?
])
def test_as_figuras_de_linguagem_ficam_de_fora(palavras):
    assert emojis.sugerir(_transcricao(palavras), 0, 10) == []


def test_casa_a_palavra_com_pontuacao_maiuscula_e_em_pedacos():
    t = _transcricao(["Olha", "o", "Dinheiro!"])
    assert [s["emoji"] for s in emojis.sugerir(t, 0, 10)] == ["💰"]
    # O whisper as vezes entrega a palavra em dois pedacos (o segundo sem o
    # espaco na frente); a legenda os junta, e o dicionario tambem.
    pedacos = {"language": "pt", "segments": [{"start": 0, "end": 2, "text": "x", "words": [
        {"word": " o", "start": 0.0, "end": 0.2},
        {"word": " dinhe", "start": 0.3, "end": 0.6},
        {"word": "iro", "start": 0.6, "end": 0.9}]}]}
    assert [s["palavra"] for s in emojis.sugerir(pedacos, 0, 10)] == ["dinheiro"]


def test_o_idioma_da_transcricao_decide_o_dicionario():
    assert emojis.sugerir(_transcricao(["minha", "casa"], "pt"), 0, 10)[0]["emoji"] == "🏠"
    assert emojis.sugerir(_transcricao(["mi", "casa"], "es"), 0, 10)[0]["emoji"] == "🏠"
    assert emojis.sugerir(_transcricao(["casa", "blanca"], "en"), 0, 10) == []
    # Sem idioma conhecido, os tres dicionarios.
    assert emojis.sugerir(_transcricao(["money"], None), 0, 10)[0]["emoji"] == "💰"


def test_a_expressao_vence_a_palavra_sozinha():
    t = _transcricao("a inteligência artificial chegou".split())
    s = emojis.sugerir(t, 0, 10)
    assert [(x["emoji"], x["palavra"]) for x in s] == [("🤖", "inteligência artificial")]
    assert s[0]["fim"] == 1.4          # o fim da segunda palavra


def test_espalha_pelo_corte_e_varia():
    frase = ("hoje eu ganhei muito dinheiro na praia com meu cachorro e foi incrível "
             "obrigado pessoal pela inteligência artificial de graça").split()
    t = _transcricao(frase * 2)
    duracao = len(frase) * 2 * 0.5
    s = emojis.sugerir(t, 0, duracao)
    assert len(s) == int(duracao // emojis.SEGUNDOS_POR_EMOJI)
    inicios = [x["inicio"] for x in s]
    assert all(b - a >= emojis.ESPACO_MINIMO_S for a, b in zip(inicios, inicios[1:]))
    assert all(a["emoji"] != b["emoji"] for a, b in zip(s, s[1:]))
    assert len({x["emoji"] for x in s}) == len(s), "com opcao, nao repete"
    # Um emoji por fatia: o ultimo esta na segunda metade do corte.
    assert inicios[-1] > duracao / 2
    assert emojis.sugerir(t, 0, duracao) == s, "deterministico"


def test_teto_por_corte_e_repeticao():
    variadas = ("dinheiro praia cachorro pizza futebol café chuva foguete "
                "chocolate violão").split()
    t = _transcricao(variadas * 20, passo=1.5)
    s = emojis.sugerir(t, 0, 300)
    assert len(s) == emojis.MAXIMO_POR_CORTE, "um corte longo nao vira um mural"
    # Com so duas palavras no corte, a repeticao e que limita: cada uma no
    # maximo REPETICOES_MAXIMAS vezes, e nunca a mesma duas vezes seguidas.
    duas = _transcricao(["dinheiro", "praia"] * 100, passo=1.5)
    s = emojis.sugerir(duas, 0, 300)
    assert len(s) == 2 * emojis.REPETICOES_MAXIMAS
    for emoji in {x["emoji"] for x in s}:
        assert sum(x["emoji"] == emoji for x in s) <= emojis.REPETICOES_MAXIMAS
    assert all(a["emoji"] != b["emoji"] for a, b in zip(s, s[1:]))
    # Corte curto: um so.
    assert len(emojis.sugerir(duas, 0, 3)) == 1


def test_os_tempos_sao_do_corte():
    t = _transcricao(["a", "praia", "linda"], inicio=100.0)
    s = emojis.sugerir(t, 100.0, 110.0)
    assert s[0]["inicio"] == 0.5 and s[0]["emoji"] == "🏖️"
    assert emojis.sugerir(t, 0.0, 50.0) == []


# --------------------------------------------------------------------------- #
# Ligado ou nao
# --------------------------------------------------------------------------- #

def test_o_job_liga_pela_escolha_ou_pelo_template(tmp_path):
    assert emojis.ligado_no_job({}) is False
    assert emojis.ligado_no_job({emojis.VARIAVEL_DO_JOB: "1"}) is True
    arquivo = tmp_path / "caption_template.json"
    arquivo.write_text(json.dumps({"name": "x", "captions": {"emojis": True}}))
    assert emojis.ligado_no_job({"CAPTION_TEMPLATE_FILE": str(arquivo)}) is True
    arquivo.write_text(json.dumps({"name": "x", "captions": {"preset": "limpo"}}))
    assert emojis.ligado_no_job({"CAPTION_TEMPLATE_FILE": str(arquivo)}) is False
    assert emojis.ligado_no_job({"CAPTION_TEMPLATE_FILE": str(tmp_path / "nada")}) is False


def test_o_template_valida_e_nao_passa_o_interruptor_ao_gerador(tmp_path):
    with pytest.raises(template.TemplateInvalido):
        template.normalizar({"name": "x", "captions": {"emojis": "sim"}})
    kwargs = template.kwargs_de_legenda({"name": "x", "captions": {"emojis": True}})
    assert "emojis" not in kwargs
    # A prova: o gerador aceita o que o template entrega.
    assert subtitles.generate_ass(_transcricao(["oi"]), 0, 5, str(tmp_path / "a.ass"), **kwargs)


# --------------------------------------------------------------------------- #
# A geometria
# --------------------------------------------------------------------------- #

def test_as_metricas_da_anton():
    """E por esta soma que a libass dimensiona a letra (medido: 1,73 em)."""
    soma = emojis._metricas_win(str(RAIZ / "fonts" / "Anton-Regular.ttf"))
    assert soma == pytest.approx(3550 / 2048)
    assert emojis._metricas_win(str(RAIZ / "nao-existe.ttf")) is None


def test_quebra_em_linhas_como_a_libass():
    class _Medidor:
        def largura(self, texto):
            return 10.0 * len(texto)
    m = _Medidor()
    folga = emojis.FOLGA_DA_LARGURA
    assert emojis.linhas(["abc", "def"], m, 100) == 1
    assert emojis.linhas(["abcdef", "ghijkl"], m, 100) == 2
    assert emojis.linhas(["a" * 5] * 3, m, 5 * 10 * folga + 1) == 3


def test_fonte_desconhecida_e_estimada_pelo_lado_largo():
    m = emojis.Medidor("Comic Sans", 100)
    assert m.largura("ABCDE") == pytest.approx(5 * emojis.LARGURA_ESTIMADA * 100)


def _posicao(estilo, palavras, largura=1080, altura=1920, **kw):
    t = _transcricao(palavras, **kw)
    s = emojis.sugerir(t, 0, 30)
    return emojis.posicoes(s, t, 0, 30, estilo, largura, altura)


def test_a_caixa_fica_colada_no_bloco_e_centrada():
    estilo = dict(fontsize=44, font_name="Anton", alignment="bottom", max_chars=16,
                  max_duration=1.4, uppercase=True)
    p = _posicao(estilo, ["olha", "o", "dinheiro"])[0]
    geo = emojis.geometria(1080, 1920, estilo)
    assert p["x"] == (1080 - p["lado"]) // 2
    assert p["y"] == int(1920 - geo["margem_px"] - geo["tamanho_px"] - p["lado"])
    assert p["de"] == 1.0 and p["ate"] >= p["de"] + emojis.DURACAO_MINIMA_S
    # No alto, o emoji vai para baixo do bloco; no meio, acima do centro.
    alto = _posicao({**estilo, "alignment": "top"}, ["olha", "o", "dinheiro"])[0]
    assert alto["y"] == int(geo["margem_px"] + geo["tamanho_px"])
    meio = _posicao({**estilo, "alignment": "middle"}, ["olha", "o", "dinheiro"])[0]
    assert meio["y"] == int(960 - geo["tamanho_px"] / 2 - meio["lado"])
    # Num trecho SPLIT a legenda esta na costura, e o emoji vai junto.
    costura = _posicao({**estilo, "split_ranges": [(0.0, 5.0)]}, ["olha", "o", "dinheiro"])[0]
    assert costura["y"] == meio["y"]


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
    rapido = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-pix_fmt", "yuv420p"]
    monkeypatch.setattr(ffmpeg_utils, "video_encode_args", lambda tier=None: list(rapido))
    monkeypatch.setattr(subtitles, "video_encode_args", lambda tier=None: list(rapido))
    return "ffmpeg"


def _quadrado(emoji, lado, caminho):
    """Um emoji de mentira, magenta: o teste nao depende da fonte de emoji."""
    from PIL import Image
    Image.new("RGBA", (lado, lado), (255, 0, 255, 255)).save(caminho)
    return True


def _clipe_preto(ffmpeg, pasta, largura=540, altura=960, segundos=12):
    caminho = str(pasta / "v_clip_1.mp4")
    subprocess.run([ffmpeg, "-loglevel", "error", "-y",
                    "-f", "lavfi", "-i", f"color=c=black:s={largura}x{altura}:r=30",
                    "-f", "lavfi", "-i", "sine=f=300:r=48000",
                    "-t", str(segundos), "-c:v", "libx264", "-preset", "ultrafast",
                    "-c:a", "aac", "-shortest", caminho], check=True)
    return caminho


def _quadro(ffmpeg, video, t):
    import numpy as np
    from PIL import Image
    import io
    r = subprocess.run([ffmpeg, "-loglevel", "error", "-ss", f"{t:.2f}", "-i", video,
                        "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"],
                       capture_output=True, check=True)
    return np.asarray(Image.open(io.BytesIO(r.stdout)).convert("RGB")).astype(int)


def _letra(quadro):
    """Os pixels da letra da legenda: branca, ou amarela na palavra ativa
    (o realce dos presets). O magenta do emoji de mentira fica de fora."""
    r, g = quadro[..., 0], quadro[..., 1]
    return (r > 180) & (g > 180)


def _caixas(quadro):
    """(linhas do magenta), (linhas da letra)."""
    import numpy as np
    r, g, b = quadro[..., 0], quadro[..., 1], quadro[..., 2]
    magenta = (r > 180) & (g < 90) & (b > 180)
    ym = np.nonzero(magenta.any(axis=1))[0]
    yb = np.nonzero(_letra(quadro).any(axis=1))[0]
    return ym, yb


@pytest.mark.parametrize("preset,palavras", [
    # Uma linha de Anton, embaixo.
    ("karaoke_fill", ["olha", "o", "dinheiro", "aqui"]),
    # Varias linhas numa letra larga, embaixo: o emoji sobe junto.
    ("limpo", ["ganhar", "dinheiro", "trabalhando", "de", "casa", "hoje"]),
    # No meio do quadro.
    ("centro", ["olha", "o", "dinheiro"]),
])
def test_o_emoji_aparece_na_janela_e_nunca_cobre_a_legenda(ffmpeg, tmp_path, preset, palavras):
    video = _clipe_preto(ffmpeg, tmp_path)
    t = _transcricao(palavras, passo=0.45, fala=0.4, inicio=0.0)
    estilo = template.kwargs_de_legenda({"name": "x", "captions": {"preset": preset}})
    estilo["margin_v"] = template.margem_vertical({"name": "x"})
    ass = str(tmp_path / "a.ass")
    assert subtitles.generate_ass(t, 0, 12, ass, **estilo)
    sobre, temporaria = emojis.montar(video, t, 0, 12, estilo, str(tmp_path),
                                      desenhista=_quadrado, log=lambda *_: None)
    assert len(sobre) == 1 and temporaria
    saida = str(tmp_path / "saida.mp4")
    subtitles.burn_subtitles(video, ass, saida, alignment=estilo["alignment"],
                             fontsize=estilo["fontsize"], font_name=estilo["font_name"],
                             sobreposicoes=sobre)
    s = sobre[0]
    ym, yb = _caixas(_quadro(ffmpeg, saida, s["de"] + 0.15))
    assert len(ym), "o emoji tem de estar na tela dentro da janela"
    assert len(yb), "e a legenda tambem"
    assert ym.max() < yb.min(), f"o emoji ({ym.max()}) desceu sobre a legenda ({yb.min()})"
    assert yb.min() - ym.max() < 0.25 * 960, "e fica perto dela, nao solto no quadro"
    fora, _ = _caixas(_quadro(ffmpeg, saida, s["ate"] + 0.3))
    assert not len(fora), "fora da janela, nada de emoji"


def test_uma_queima_que_cai_com_os_emojis_sai_sem_eles(ffmpeg, tmp_path, capsys):
    video = _clipe_preto(ffmpeg, tmp_path, segundos=3)
    t = _transcricao(["olha", "o", "dinheiro"])
    ass = str(tmp_path / "a.ass")
    assert subtitles.generate_ass(t, 0, 3, ass)
    quebrado = [{"png": str(tmp_path / "nao-existe.png"), "x": 0, "y": 0, "de": 0, "ate": 1}]
    saida = str(tmp_path / "saida.mp4")
    subtitles.burn_subtitles(video, ass, saida, sobreposicoes=quebrado)
    assert os.path.getsize(saida) > 0
    assert "a legenda sai sem eles" in capsys.readouterr().out


def test_o_emoji_colorido_sai_da_fonte_do_sistema(tmp_path):
    hooks = pytest.importorskip("hooks")
    if not hooks._load_emoji_font(72):
        pytest.skip("sem fonte de emoji neste computador")
    caminho = str(tmp_path / "e.png")
    assert emojis.desenhar("❤️", 120, caminho)
    from PIL import Image
    img = Image.open(caminho).convert("RGBA")
    assert img.size == (120, 120)
    r, g, b, a = img.getpixel((60, 60))
    assert a > 0 and r > 150 and g < 120, "um coracao vermelho, nao um contorno branco"


def test_a_largura_medida_bate_com_a_da_libass(ffmpeg, tmp_path):
    """A conta da quebra de linha so vale se a largura for a da libass."""
    import numpy as np
    estilo = dict(fontsize=44, font_name="Anton", uppercase=True, border_width=0)
    video = _clipe_preto(ffmpeg, tmp_path, segundos=2)
    t = _transcricao(["dinheiro"], fala=1.5)
    ass = str(tmp_path / "a.ass")
    assert subtitles.generate_ass(t, 0, 2, ass, max_chars=30, **estilo)
    saida = str(tmp_path / "saida.mp4")
    subtitles.burn_subtitles(video, ass, saida)
    quadro = _quadro(ffmpeg, saida, 0.5)
    xs = np.nonzero(_letra(quadro).any(axis=0))[0]
    assert len(xs), "a palavra tem de estar na tela"
    real = xs.max() - xs.min()
    geo = emojis.geometria(540, 960, estilo)
    medido = emojis.Medidor("Anton", geo["tamanho_px"]).largura("DINHEIRO")
    assert medido == pytest.approx(real, rel=0.1)


# --------------------------------------------------------------------------- #
# O motor liga os emojis nos tres caminhos da legenda
# --------------------------------------------------------------------------- #

def test_o_main_passa_os_emojis_a_legenda_e_os_guarda():
    fonte = (RAIZ / "main.py").read_text(encoding="utf-8")
    arvore = ast.parse(fonte)
    funcao = next(n for n in ast.walk(arvore)
                  if isinstance(n, ast.FunctionDef) and n.name == "auto_caption_clip")
    assert "emojis" in [a.arg for a in funcao.args.args]
    chamadas = [n for n in ast.walk(arvore) if isinstance(n, ast.Call)
                and getattr(n.func, "id", None) == "auto_caption_clip"]
    assert chamadas and all(any(k.arg == "emojis" for k in c.keywords) for c in chamadas)
    assert "clip['emojis'] = True" in fonte
    assert '("auto_hook", "layout_ranges", "recipe", "emojis")' in fonte


def test_o_servidor_requeima_com_os_emojis_do_corte():
    fonte = (RAIZ / "app.py").read_text(encoding="utf-8")
    arvore = ast.parse(fonte)
    funcao = next(n for n in ast.walk(arvore)
                  if isinstance(n, ast.FunctionDef) and n.name == "_reapply_captions")
    chamadas = [n for n in ast.walk(funcao) if isinstance(n, ast.Call)
                and getattr(n.func, "attr", None) == "auto_caption_clip"]
    assert len(chamadas) == 2
    assert all(any(k.arg == "emojis" for k in c.keywords) for c in chamadas)


@pytest.fixture()
def job_com_legenda(tmp_path, monkeypatch):
    app = pytest.importorskip("app")
    out = tmp_path / "output"
    out.mkdir()
    monkeypatch.setattr(app, "OUTPUT_DIR", str(out))
    jid = "j-emojis"
    d = out / jid
    d.mkdir()
    t = _transcricao(["olha", "o", "dinheiro"])
    dados = {"transcript": t, "shorts": [{"start": 0.0, "end": 5.0, "emojis": True,
                                          "video_url": f"/videos/{jid}/base_clip_1.mp4"}]}
    (d / "base_metadata.json").write_text(json.dumps(dados))
    (d / "base_clip_1.mp4").write_bytes(b"\0" * 2048)
    app.jobs[jid] = {"status": "completed", "logs": [],
                     "result": {"clips": [{"video_url": f"/videos/{jid}/base_clip_1.mp4"}]}}
    visto = {}

    def _queima(entrada, srt, saida, **kwargs):
        visto["sobreposicoes"] = kwargs.get("sobreposicoes")
        open(saida, "wb").write(b"\0" * 512)

    def _montar(video, transcript, inicio, fim, estilo, pasta, **kw):
        visto["estilo"] = estilo
        temporaria = os.path.join(pasta, "emojis_teste")
        os.makedirs(temporaria, exist_ok=True)
        return [{"png": "e.png", "x": 1, "y": 2, "de": 1.0, "ate": 2.0, "emoji": "💰"}], temporaria

    monkeypatch.setattr(app, "burn_subtitles", _queima)
    monkeypatch.setattr(app.emojis, "montar", _montar)
    monkeypatch.setattr(app, "_archive_clip_edit_bg", lambda *a, **k: None)
    yield app, jid, d, visto
    app.jobs.pop(jid, None)


def _subtitle(app, corpo):
    import httpx

    async def _do():
        transport = httpx.ASGITransport(app=app.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
            return await c.post("/api/subtitle", json=corpo)
    return asyncio.run(_do())


def test_trocar_o_estilo_mantem_os_emojis_do_corte(job_com_legenda):
    app, jid, d, visto = job_com_legenda
    r = _subtitle(app, {"job_id": jid, "clip_index": 0, "style": "karaoke",
                        "font_name": "Anton", "font_size": 40})
    assert r.status_code == 200, r.text
    assert visto["sobreposicoes"] and visto["sobreposicoes"][0]["emoji"] == "💰"
    assert visto["estilo"]["font_name"] == "Anton"
    assert not (d / "emojis_teste").exists(), "a pasta temporaria sai depois da queima"
    meta = json.loads((d / "base_metadata.json").read_text())
    assert meta["shorts"][0]["emojis"] is True


def test_o_modal_pode_tirar_os_emojis(job_com_legenda):
    app, jid, d, visto = job_com_legenda
    r = _subtitle(app, {"job_id": jid, "clip_index": 0, "emojis": False})
    assert r.status_code == 200, r.text
    assert not visto["sobreposicoes"]
    assert json.loads((d / "base_metadata.json").read_text())["shorts"][0]["emojis"] is False


def test_a_legenda_simples_usa_os_blocos_dela(job_com_legenda):
    app, jid, d, visto = job_com_legenda
    _subtitle(app, {"job_id": jid, "clip_index": 0, "style": "classic", "emojis": True})
    assert visto["estilo"]["max_chars"] == 20 and "split_ranges" not in visto["estilo"]


def test_o_pedido_da_criacao_e_da_receita_ligam_os_emojis(tmp_path, monkeypatch):
    app = pytest.importorskip("app")
    assert emojis.VARIAVEL_DO_JOB in app.ENV_DO_JOB
    corpo = app._pedido_de_corte(
        {"edicao": {"cortes_por_video": 3, "duracao_min": 20, "duracao_max": 60,
                    "layout": "auto", "legenda": True, "gancho": False, "emojis": True}},
        "canal", {"url": "https://www.youtube.com/watch?v=abcdefghijk"})
    assert corpo["emojis"] is True
