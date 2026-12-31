"""O segundo lugar do backup e o espelho dos projetos (`copias_fora.py`, 7.12)."""
import json
import os
import shutil
import sys
import threading
import time
from datetime import datetime, timedelta, timezone

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

import copias                                                # noqa: E402
import copias_fora as fora                                   # noqa: E402

AGORA = datetime(2026, 12, 31, 17, 32, 5, tzinfo=timezone.utc)
#: Os arquivos dos projetos de teste foram escritos ha uma hora.
MEXIDO = AGORA.timestamp() - 3600
A = "aaaaaaaa-0000-4000-8000-000000000001"
B = "bbbbbbbb-0000-4000-8000-000000000002"


def escrever(caminho, conteudo=b"x", quando=MEXIDO):
    os.makedirs(os.path.dirname(str(caminho)), exist_ok=True)
    with open(caminho, "wb") as f:
        f.write(conteudo if isinstance(conteudo, bytes) else json.dumps(conteudo).encode())
    os.utime(caminho, (quando, quando))
    return str(caminho)


@pytest.fixture
def casa(tmp_path):
    """Um computador com dois projetos, e uma pasta escolhida para o backup."""
    class Casa:
        data = str(tmp_path / "data")
        saida = str(tmp_path / "output")
        envios = str(tmp_path / "uploads")
        raiz = str(tmp_path / "OneDrive")
        ambiente = {}

        def projeto(self, job_id, titulo="Gatos", original=b"o video inteiro " * 100):
            pasta = os.path.join(self.saida, job_id)
            escrever(os.path.join(pasta, "Gatos_metadata.json"),
                     {"source_video": "Gatos.mp4", "shorts": [{"title": titulo}]})
            escrever(os.path.join(pasta, "Gatos_clip_1.mp4"), b"corte 1")
            escrever(os.path.join(pasta, "subtitled_1_Gatos_clip_1.mp4"), b"legendado")
            escrever(os.path.join(pasta, ".tenant"), b"t1")
            escrever(os.path.join(pasta, "referencias", "p1.png"), b"imagem")
            if original:
                escrever(os.path.join(pasta, "Gatos.mp4"), original)
            return pasta

        def lista(self):
            return [{"id": j, "titulo": f"Projeto {j[:1]}", "criado_em": MEXIDO - i}
                    for i, j in enumerate(sorted(os.listdir(self.saida)))
                    if not j.startswith(".")]

        def rodar(self, agora=AGORA, vivos=(), **opcoes):
            return fora.rodada(self.data, self.saida, self.envios, self.lista,
                               vivos=lambda: vivos, agora=agora, environ=self.ambiente,
                               **opcoes)

        def escolher(self, **opcoes):
            fora.preparar_lugar(self.raiz)
            fora.mudar(self.data, pasta=self.raiz, **opcoes)

        def de_la(self, *partes):
            return os.path.join(self.raiz, fora.NOSSA_PASTA,
                                copias.instalacao(self.data), *partes)

        def arvore(self, *partes):
            base = self.de_la(*partes)
            return sorted(os.path.relpath(os.path.join(r, n), base).replace(os.sep, "/")
                          for r, _p, ns in os.walk(base) for n in ns)

        def copia(self, quando=AGORA):
            escrever(os.path.join(self.data, "chaves.json"), {"GEMINI_API_KEY": "segredo-meu"})
            escrever(os.path.join(self.data, "fuso.json"), {"x": 1})
            return copias.fazer(self.data, None, agora=quando, tz=timezone.utc)["nome"]

    os.makedirs(tmp_path / "OneDrive")
    os.makedirs(tmp_path / "data")
    os.makedirs(tmp_path / "output")
    os.makedirs(tmp_path / "uploads")
    casa = Casa()
    casa.projeto(A)
    casa.projeto(B, original=None)
    escrever(os.path.join(casa.envios, f"{B}_ferias.mov"), b"enviado " * 50)
    return casa


COMUNS = [".tenant", "Gatos_clip_1.mp4", "Gatos_metadata.json", "referencias/p1.png",
          "subtitled_1_Gatos_clip_1.mp4"]


# --------------------------------------------------------------------------- #
# So onde a nossa marca esta
# --------------------------------------------------------------------------- #

def test_sem_lugar_escolhido_nada_acontece(casa):
    assert casa.rodar()["situacao"] == "sem_lugar"
    assert "fora" not in copias.ler_estado(casa.data)


def test_pasta_sem_a_marca_nao_recebe_nada(casa):
    """No Docker, uma pasta que nao pode ser montada vira uma pasta VAZIA dentro
    da maquina virtual: sem isto, o programa copiaria GBs para la e diria que
    esta tudo bem."""
    casa.copia()
    casa.ambiente = {"BACKUP_FORA": casa.raiz, "BACKUP_FORA_NO_WINDOWS": "E:\\Backup"}
    fora.mudar(casa.data, projetos=True)
    estado = casa.rodar()
    assert estado["situacao"] == "sem_marca" and estado["mostrar"] == "E:\\Backup"
    assert os.listdir(casa.raiz) == []


@pytest.mark.skipif(not os.path.exists("/proc/self/mem"), reason="so ha no Linux")
def test_a_marca_que_nao_da_para_ler_nao_e_a_pasta_errada(casa):
    """A nuvem fechada, com os arquivos so na internet: a marca esta la, e ler falha.
    Dizer que a pasta e outra mandaria a pessoa escolher outra -- e a marca nova por
    cima da de antes faria o programa estranhar o que ele mesmo guardou."""
    casa.copia()
    casa.escolher()
    marca = os.path.join(casa.raiz, fora.NOSSA_PASTA, fora.MARCA)
    os.remove(marca)
    os.symlink("/proc/self/mem", marca)         # existe, abre, e ler da erro de verdade
    assert fora.situacao(casa.raiz) == "erro"
    assert casa.rodar()["situacao"] == "erro"
    assert not os.path.exists(casa.de_la())
    with pytest.raises(fora.LugarInvalido) as e:
        fora.preparar_lugar(casa.raiz)
    assert e.value.codigo == "ilegivel" and os.path.islink(marca)
    # Escolheu a nossa pasta em vez da de cima: continua valendo a de cima.
    assert fora.validar_pasta(os.path.join(casa.raiz, fora.NOSSA_PASTA)) == casa.raiz
    deu, frase = fora.conferir_o_montado({"BACKUP_FORA": casa.raiz, "DATA_DIR": casa.data})
    assert deu is False and "nao consegue ler" in frase


def test_hd_desligado_no_meio_do_caminho(casa):
    casa.copia()
    casa.escolher()
    assert casa.rodar()["situacao"] == "ok"
    shutil.move(casa.raiz, casa.raiz + "-desligado")
    estado = casa.rodar(agora=AGORA + timedelta(days=1))
    assert estado["situacao"] == "sumiu"
    assert not os.path.exists(casa.raiz)                          # e nao recria a pasta
    # Lembra de quando estava em dia, e desde quando nao esta.
    assert estado["em_dia_desde"] == copias._iso(AGORA)
    assert estado["ruim_desde"] == copias._iso(AGORA + timedelta(days=1))
    depois = casa.rodar(agora=AGORA + timedelta(days=4))
    assert depois["ruim_desde"] == estado["ruim_desde"]
    shutil.move(casa.raiz + "-desligado", casa.raiz)
    volta = casa.rodar(agora=AGORA + timedelta(days=5))
    assert volta["situacao"] == "ok" and "ruim_desde" not in volta


@pytest.mark.parametrize("texto", [
    b"0f6a1c9b2d\n", b"\xef\xbb\xbf0f6a1c9b2d\r\nnao apague",
    "0f6a1c9b2d\r\nnão apague".encode("utf-16")])
def test_a_marca_do_windows_e_lida_em_qualquer_codificacao(casa, texto):
    escrever(os.path.join(casa.raiz, fora.NOSSA_PASTA, fora.MARCA), texto)
    assert fora.ler_marca(casa.raiz) == "0f6a1c9b2d"


def test_escolher_de_novo_a_mesma_pasta_guarda_a_marca(casa):
    primeira = fora.preparar_lugar(casa.raiz)
    assert fora.preparar_lugar(casa.raiz) == primeira
    assert fora.situacao(casa.raiz) == "ok"


def test_o_atalho_do_windows_vence_a_pasta_do_site(casa):
    fora.mudar(casa.data, pasta="/outra")
    lugar = fora.onde(casa.data, {"BACKUP_FORA": "/fora", "BACKUP_FORA_NO_WINDOWS": "D:\\B"})
    assert lugar == {"raiz": "/fora", "mostrar": "D:\\B", "por": "atalho"}
    assert fora.onde(casa.data, {}) == {"raiz": "/outra", "mostrar": "/outra", "por": "site"}


# --------------------------------------------------------------------------- #
# As copias
# --------------------------------------------------------------------------- #

def test_as_copias_vao_sem_os_segredos(casa):
    nome = casa.copia()
    casa.escolher()
    estado = casa.rodar()
    assert estado["situacao"] == "ok" and estado["copias"] == 1 and estado["ultima"] == nome
    resumo = copias.conferir(casa.de_la("backup", nome))
    assert resumo["segredos"] is False
    assert casa.arvore() == [f"backup/{nome}"]                    # nenhum projeto sem pedir


def test_com_a_caixa_marcada_vao_com_os_segredos_e_desmarcar_os_tira(casa):
    nome = casa.copia()
    casa.escolher(segredos=True)
    casa.rodar()
    la = casa.de_la("backup", nome)
    assert copias.conferir(la)["segredos"] is True
    fora.mudar(casa.data, segredos=False)
    casa.rodar(agora=AGORA + timedelta(hours=1))
    assert copias.conferir(la)["segredos"] is False
    assert "com_chaves" not in copias.ler_estado(casa.data)


def test_desmarcar_tira_os_segredos_mesmo_da_copia_que_ja_saiu_daqui(casa):
    nome = casa.copia()
    casa.escolher(segredos=True)
    casa.rodar()
    os.remove(os.path.join(copias.pasta_das_copias(casa.data), nome))
    fora.mudar(casa.data, segredos=False)
    casa.rodar()
    assert copias.conferir(casa.de_la("backup", nome))["segredos"] is False


def test_nao_reenvia_a_copia_que_a_retencao_tirou(casa):
    """Sem a conta de antes, a volta seguinte mandaria tudo de novo, para sempre."""
    nomes = [casa.copia(AGORA - timedelta(minutes=m)) for m in (0, 10, 20)]
    casa.escolher()
    mandadas = []
    de_verdade = copias.copiar_para

    def contar(origem, destino, com):
        mandadas.append(os.path.basename(destino))
        return de_verdade(origem, destino, com)
    fora.copias.copiar_para = contar
    try:
        casa.rodar()
        casa.rodar(agora=AGORA + timedelta(hours=1))
    finally:
        fora.copias.copiar_para = de_verdade
    assert mandadas == [nomes[0]]
    assert [c["nome"] for c in copias.listar(casa.de_la("backup"))] == [nomes[0]]


def test_duas_instalacoes_na_mesma_pasta_nao_se_misturam(casa, tmp_path):
    antiga = casa.copia()
    casa.escolher(projetos=True)
    casa.rodar()
    # Outro computador, com a mesma pasta da nuvem.
    outro = str(tmp_path / "outro")
    escrever(os.path.join(outro, "fuso.json"), {})
    copias.fazer(outro, None, agora=AGORA + timedelta(days=1), tz=timezone.utc)
    fora.preparar_lugar(casa.raiz)
    fora.mudar(outro, pasta=casa.raiz)
    fora.rodada(outro, str(tmp_path / "vazio"), casa.envios, list, agora=AGORA, environ={})
    achadas = fora.instalacoes(casa.raiz, esta=copias.instalacao(outro))
    assert [(i["esta"], i["daqui"]) for i in achadas] == [(True, True), (False, False)]
    assert [c["nome"] for c in achadas[1]["copias"]] == [antiga]
    assert achadas[1]["projetos"] == 2 and achadas[0]["projetos"] == 0
    # Depois de voltar a copia de la, os dois nomes sao deste computador.
    achadas = fora.instalacoes(casa.raiz, copias.instalacao(casa.data),
                               {copias.instalacao(casa.data), copias.instalacao(outro)})
    assert [(i["esta"], i["daqui"]) for i in achadas] == [(True, True), (False, True)]


def test_copia_de_la_so_aceita_nome_que_nos_gravamos(casa):
    nome = casa.copia()
    casa.escolher()
    casa.rodar()
    esta = copias.instalacao(casa.data)
    assert fora.copia_de_la(casa.raiz, esta, nome) == casa.de_la("backup", nome)
    for instalacao, pedido in ((esta, "../../x.zip"), ("..", nome), (esta, "outro.zip"),
                               ("desde-2026-12-31-7f3a/..", nome), (None, nome), (esta, None)):
        assert fora.copia_de_la(casa.raiz, instalacao, pedido) is None


# --------------------------------------------------------------------------- #
# O espelho
# --------------------------------------------------------------------------- #

def test_o_espelho_leva_os_cortes_e_deixa_o_original(casa):
    casa.escolher(projetos=True)
    espelho = casa.rodar()["espelho"]
    assert espelho["situacao"] == "ok" and espelho["em_dia"] == espelho["projetos"] == 2
    assert casa.arvore("projetos", A) == COMUNS
    assert casa.arvore("projetos", B) == COMUNS
    with open(casa.de_la("projetos", A, "Gatos_clip_1.mp4"), "rb") as f:
        assert f.read() == b"corte 1"


def test_com_os_originais_vao_o_baixado_e_o_enviado(casa):
    casa.escolher(projetos=True, originais=True)
    casa.rodar()
    assert casa.arvore("projetos", A) == sorted(COMUNS + ["Gatos.mp4"])
    assert casa.arvore("projetos", B) == sorted(COMUNS + [f".enviado/{B}_ferias.mov"])


def test_arquivo_passageiro_e_pasta_que_nao_e_projeto_ficam(casa):
    pasta = os.path.join(casa.saida, A)
    for nome in ("temp_Gatos_clip_2.mp4", "previewsrc_9.mp4", "preview_9_Gatos.mp4",
                 "scenes_x.mp4", "montando_a.mp4", "clips_1735000000.zip", ".audio16k.wav",
                 ".resume.json", "Gatos.mp4.part", "Gatos.f137.mp4.ytdl", "a.json.tmp",
                 "Gatos.mp4.part-Frag12"):
        escrever(os.path.join(pasta, nome), b"passageiro")
    escrever(os.path.join(casa.saida, "cccccccc-0000-4000-8000-000000000003", "video.mp4.part"))
    escrever(os.path.join(casa.saida, "thumbnails", "Gatos_metadata.json"), b"{}")
    casa.escolher(projetos=True)
    assert casa.rodar()["espelho"]["projetos"] == 2
    assert casa.arvore("projetos", A) == COMUNS


def test_a_segunda_volta_nao_copia_nada(casa):
    casa.escolher(projetos=True, originais=True)
    primeira = casa.rodar()["espelho"]
    segunda = casa.rodar(agora=AGORA + timedelta(hours=1))["espelho"]
    assert primeira["arquivos"] == 12 and segunda["arquivos"] == 0
    assert segunda["em_dia"] == 2


def _sem_datas(casa):
    """Ha unidade virtual de nuvem que carimba a hora da gravacao."""
    for raiz, _p, nomes in os.walk(casa.de_la("projetos")):
        for nome in nomes:
            os.utime(os.path.join(raiz, nome), (1, 1))


def test_nuvem_que_nao_guarda_a_data_nao_faz_reenviar_tudo(casa):
    """Comparando com a data de LA, cada volta mandaria de novo todos os GBs."""
    casa.escolher(projetos=True)
    casa.rodar()
    _sem_datas(casa)
    assert casa.rodar(agora=AGORA + timedelta(hours=1))["espelho"]["arquivos"] == 0


def test_so_o_que_mudou_vai_de_novo(casa):
    casa.escolher(projetos=True)
    casa.rodar()
    escrever(os.path.join(casa.saida, A, "subtitled_1_Gatos_clip_1.mp4"), b"LEGENDADO",
             MEXIDO + 60)                                          # mesmo tamanho, outro conteudo
    espelho = casa.rodar(agora=AGORA + timedelta(hours=1))["espelho"]
    assert espelho["arquivos"] == 1
    with open(casa.de_la("projetos", A, "subtitled_1_Gatos_clip_1.mp4"), "rb") as f:
        assert f.read() == b"LEGENDADO"


def test_arquivo_apagado_sem_querer_continua_la_por_trinta_dias(casa):
    casa.escolher(projetos=True)
    casa.rodar()
    os.remove(os.path.join(casa.saida, A, "Gatos_clip_1.mp4"))
    la = casa.de_la("projetos", A, "Gatos_clip_1.mp4")
    casa.rodar(agora=AGORA + timedelta(hours=1))
    casa.rodar(agora=AGORA + timedelta(days=30))
    assert os.path.exists(la)
    casa.rodar(agora=AGORA + timedelta(days=30, hours=2))
    assert not os.path.exists(la)
    assert casa.arvore("projetos", A) == [n for n in COMUNS if n != "Gatos_clip_1.mp4"]


def test_arquivo_que_volta_recomeca_a_contagem(casa):
    casa.escolher(projetos=True)
    casa.rodar()
    corte = os.path.join(casa.saida, A, "Gatos_clip_1.mp4")
    os.rename(corte, corte + ".guardado")
    casa.rodar(agora=AGORA + timedelta(days=1))
    os.rename(corte + ".guardado", corte)
    casa.rodar(agora=AGORA + timedelta(days=2))
    os.remove(corte)
    casa.rodar(agora=AGORA + timedelta(days=20))
    casa.rodar(agora=AGORA + timedelta(days=45))
    assert os.path.exists(casa.de_la("projetos", A, "Gatos_clip_1.mp4"))


def test_o_original_tirado_daqui_para_ganhar_espaco_fica_la(casa):
    casa.escolher(projetos=True, originais=True)
    casa.rodar()
    os.remove(os.path.join(casa.saida, A, "Gatos.mp4"))
    os.remove(os.path.join(casa.envios, f"{B}_ferias.mov"))
    fora.mudar(casa.data, originais=False)
    for dias in (1, 40, 80):
        casa.rodar(agora=AGORA + timedelta(days=dias))
    assert os.path.exists(casa.de_la("projetos", A, "Gatos.mp4"))
    assert os.path.exists(casa.de_la("projetos", B, ".enviado", f"{B}_ferias.mov"))


def test_projeto_que_sumiu_da_pasta_nao_sai_de_la(casa):
    """E exatamente o caso em que o backup serve."""
    casa.escolher(projetos=True)
    casa.rodar()
    shutil.rmtree(os.path.join(casa.saida, A))
    for dias in (1, 40, 400):
        casa.rodar(agora=AGORA + timedelta(days=dias))
    assert casa.arvore("projetos", A) == COMUNS


def test_projeto_apagado_pelo_programa_sai_depois_de_trinta_dias(casa):
    casa.escolher(projetos=True)
    casa.rodar()
    shutil.rmtree(os.path.join(casa.saida, A))
    fora.anotar_apagado(casa.data, A, AGORA)
    casa.rodar(agora=AGORA + timedelta(days=29))
    assert casa.arvore("projetos", A) == COMUNS
    casa.rodar(agora=AGORA + timedelta(days=31))
    assert not os.path.exists(casa.de_la("projetos", A))
    assert [p["id"] for p in fora.projetos_de_la(casa.raiz, copias.instalacao(casa.data))] == [B]
    assert "apagados" not in copias.ler_estado(casa.data)


def test_projeto_em_andamento_ou_recem_mexido_espera(casa):
    casa.escolher(projetos=True)
    escrever(os.path.join(casa.saida, B, "novo.json"), b"{}", AGORA.timestamp() - 5)
    espelho = casa.rodar(vivos={A})["espelho"]
    assert espelho["situacao"] == "ok" and espelho["em_dia"] == 0 and espelho["projetos"] == 2
    assert not os.path.exists(casa.de_la("projetos"))


def test_a_data_no_futuro_nao_deixa_o_projeto_de_fora(casa):
    """O relogio do computador estava errado no dia em que o projeto saiu: "mexido ha
    menos de um minuto" seria verdade ate aquela data chegar, sem uma linha de log."""
    casa.escolher(projetos=True)
    futuro = (AGORA + timedelta(days=400)).timestamp()
    os.utime(os.path.join(casa.saida, A, "Gatos_clip_1.mp4"), (futuro, futuro))
    assert casa.rodar()["espelho"]["em_dia"] == 2
    assert os.path.isfile(casa.de_la("projetos", A, "Gatos_clip_1.mp4"))


def test_um_video_comecando_para_o_espelho_e_ele_continua_depois(casa):
    casa.escolher(projetos=True)
    voltas = []

    def parar():
        voltas.append(1)
        return len(voltas) > 5
    primeiro = casa.rodar(parar=parar)["espelho"]
    assert primeiro["situacao"] == "pausado" and 0 < primeiro["arquivos"] < 10
    assert not [n for n in casa.arvore() if n.endswith(".parte")]
    _sem_datas(casa)
    segundo = casa.rodar(agora=AGORA + timedelta(hours=1))["espelho"]
    assert segundo["situacao"] == "ok"
    assert primeiro["arquivos"] + segundo["arquivos"] == 10       # nada foi duas vezes


def _parar_depois_de(monkeypatch, quantos):
    """O computador morre depois de `quantos` arquivos chegarem la."""
    copiar, feitos = fora._copiar_arquivo, []

    def contado(origem, destino, parar):
        if len(feitos) >= quantos:
            raise fora.Pausa
        feitos.append(os.path.basename(destino))
        return copiar(origem, destino, parar)
    monkeypatch.setattr(fora, "_copiar_arquivo", contado)
    return feitos


def test_o_projeto_que_parou_no_meio_volta_com_o_que_chegou(casa, tmp_path, monkeypatch):
    """Sem o metadata, os cortes que chegaram seriam uma pasta que a lista nao mostra:
    na primeira vez de um projeto, ele vai na frente."""
    casa.escolher(projetos=True)
    feitos = _parar_depois_de(monkeypatch, 7)       # o primeiro inteiro (5) e mais dois
    assert casa.rodar()["espelho"]["situacao"] == "pausado"
    assert feitos[0] == feitos[5] == "Gatos_metadata.json"
    monkeypatch.undo()
    de_la = {p["id"]: p for p in fora.projetos_de_la(casa.raiz, copias.instalacao(casa.data))}
    assert (de_la[A]["incompleto"], de_la[B]["incompleto"]) == (False, True)
    assert de_la[B]["titulo"] == f"Projeto {B[:1]}"
    assert de_la[B]["bytes"] is None, "o tamanho dele inteiro nao e o que volta"
    novo = _computador_novo(casa, tmp_path)
    assert sorted(_trazer(casa, novo, [A, B])["trazidos"]) == [A, B]
    assert fora.e_projeto(os.path.join(novo["saida"], B))
    # A volta seguinte termina o que faltava, e ele deixa de estar pela metade.
    casa.rodar(agora=AGORA + timedelta(hours=1))
    assert not any(p["incompleto"] for p in
                   fora.projetos_de_la(casa.raiz, copias.instalacao(casa.data)))


def test_o_projeto_inteiro_cuja_lista_nao_gravou_nao_fica_incompleto(casa, monkeypatch):
    """Os arquivos chegaram todos, e a nuvem caiu na hora de anotar."""
    casa.escolher(projetos=True)
    anotar = fora._anotar_na_lista

    def cai(base, job_id, projeto, todos):
        if todos is not None:
            raise OSError(5, "caiu")
        return anotar(base, job_id, projeto, todos)
    with monkeypatch.context() as m:
        m.setattr(fora, "_anotar_na_lista", cai)
        casa.rodar()
    de_la = fora.projetos_de_la(casa.raiz, copias.instalacao(casa.data))
    assert de_la and all(p["incompleto"] for p in de_la)
    casa.rodar(agora=AGORA + timedelta(hours=1))
    de_la = fora.projetos_de_la(casa.raiz, copias.instalacao(casa.data))
    assert not any(p["incompleto"] for p in de_la) and all(p["bytes"] for p in de_la)


def test_a_mudanca_que_parou_no_meio_nao_estraga_o_que_ja_estava_la(casa, monkeypatch):
    """Uma legenda nova: o metadata novo aponta para o arquivo novo. La, ate esse
    arquivo chegar, vale o metadata de antes -- com o novo na frente, o corte sumiria
    do projeto trazido de volta."""
    casa.escolher(projetos=True)
    casa.rodar()
    pasta = os.path.join(casa.saida, A)
    escrever(os.path.join(pasta, "subtitled_2_Gatos_clip_1.mp4"), b"legenda nova",
             MEXIDO + 600)
    escrever(os.path.join(pasta, "Gatos_metadata.json"),
             {"source_video": "Gatos.mp4", "shorts": [{"title": "novo"}]}, MEXIDO + 600)
    feitos = _parar_depois_de(monkeypatch, 1)
    casa.rodar(agora=AGORA + timedelta(hours=1))
    assert feitos == ["subtitled_2_Gatos_clip_1.mp4"]
    with open(casa.de_la("projetos", A, "Gatos_metadata.json"), encoding="utf-8") as f:
        assert json.load(f)["shorts"] == [{"title": "Gatos"}]
    assert not [p for p in fora.projetos_de_la(casa.raiz, copias.instalacao(casa.data))
                if p["incompleto"]]


def test_sem_espaco_para_antes_de_encher_o_disco(casa, monkeypatch):
    casa.copia()
    casa.escolher(projetos=True)
    monkeypatch.setattr(fora, "_livre", lambda pasta: fora.RESERVA + 5)
    estado = casa.rodar()
    assert estado["situacao"] == "sem_espaco"
    assert estado["copias"] == 1                                   # a copia pequena foi
    assert not os.path.exists(casa.de_la("projetos", A))
    monkeypatch.setattr(fora, "_livre", lambda pasta: None)        # unidade virtual: nao sabe
    assert casa.rodar()["situacao"] == "ok"


@pytest.mark.skipif(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                    reason="o root ignora a permissao")
def test_pasta_trancada_tem_nome_proprio_de_verdade(casa):
    casa.copia()
    casa.escolher()
    os.chmod(os.path.join(casa.raiz, fora.NOSSA_PASTA), 0o500)
    try:
        assert casa.rodar()["situacao"] == "so_leitura"
    finally:
        os.chmod(os.path.join(casa.raiz, fora.NOSSA_PASTA), 0o700)


def test_cada_falha_tem_o_nome_que_a_tela_explica(casa, monkeypatch):
    casa.copia()
    casa.escolher()
    for numero, nome in ((13, "so_leitura"), (30, "so_leitura"), (28, "sem_espaco"),
                         (5, "erro")):
        def falha(*a, numero=numero, **k):
            raise OSError(numero, "falhou")
        monkeypatch.setattr(copias, "copiar_para", falha)
        estado = casa.rodar()
        assert estado["situacao"] == nome and "falhou" in estado["detalhe"]
        assert copias.ler_estado(casa.data)["fora"]["situacao"] == nome


def test_um_arquivo_preso_nao_para_os_outros_projetos(casa, monkeypatch):
    casa.escolher(projetos=True)
    de_verdade = fora._copiar_arquivo

    def preso(origem, destino, parar):
        if A in origem and origem.endswith("Gatos_clip_1.mp4"):
            raise PermissionError(13, "em uso")
        return de_verdade(origem, destino, parar)
    monkeypatch.setattr(fora, "_copiar_arquivo", preso)
    estado = casa.rodar()
    assert estado["espelho"]["em_dia"] == 1 and estado["espelho"]["falhas"] == 1
    assert casa.arvore("projetos", B) == COMUNS
    monkeypatch.undo()
    assert casa.rodar()["espelho"]["em_dia"] == 2


@pytest.mark.parametrize("tamanho", [100, 300])
def test_arquivo_que_muda_no_meio_da_copia_nao_fica_pela_metade(tmp_path, tamanho):
    """Inclusive para o MESMO tamanho: um metadata editado troca uma letra."""
    origem = escrever(tmp_path / "a.mp4", b"1" * 100)
    destino = str(tmp_path / "b.mp4")

    def mexe():
        escrever(origem, b"2" * tamanho, MEXIDO + 9)
        return False
    with pytest.raises(OSError):
        fora._copiar_arquivo(origem, destino, mexe)
    assert not os.path.exists(destino) and not os.path.exists(destino + ".parte")


def test_trocar_de_pasta_comeca_do_zero(casa, tmp_path):
    casa.escolher(projetos=True)
    casa.rodar()
    casa.raiz = str(tmp_path / "HD")
    os.makedirs(casa.raiz)
    casa.escolher(projetos=True)
    assert casa.rodar()["espelho"]["arquivos"] == 10
    assert casa.arvore("projetos", A) == COMUNS


def test_quem_reveza_dois_hds_tem_os_dois_em_dia(casa, tmp_path):
    """A anotacao daqui e de UMA pasta. Valendo para a outra, o HD que passou a
    semana na gaveta ficaria com a versao velha -- do mesmo tamanho -- para
    sempre."""
    hds = [casa.raiz, str(tmp_path / "HD2")]
    os.makedirs(hds[1])
    for hd in reversed(hds):
        casa.raiz = hd
        casa.escolher(projetos=True)
        casa.rodar()
    escrever(os.path.join(casa.saida, A, "Gatos_clip_1.mp4"), b"CORTE 1", MEXIDO + 60)
    for horas, hd in enumerate(hds, start=1):
        casa.raiz = hd
        casa.escolher(projetos=True)
        casa.rodar(agora=AGORA + timedelta(hours=horas))
        with open(casa.de_la("projetos", A, "Gatos_clip_1.mp4"), "rb") as f:
            assert f.read() == b"CORTE 1", hd


def test_quanto_o_espelho_ocuparia(casa):
    medida = fora.medir(casa.saida, casa.envios)
    assert medida["projetos"] == 2
    assert medida["bytes_originais"] == len(b"o video inteiro " * 100) + len(b"enviado " * 50)
    todos = sum(t for j in (A, B) for _r, _c, t, _m in fora.arquivos_do_projeto(
        os.path.join(casa.saida, j), originais=False, nome_do_original="Gatos.mp4"))
    assert medida["bytes"] == todos


# --------------------------------------------------------------------------- #
# Trazer de volta
# --------------------------------------------------------------------------- #

def _computador_novo(casa, tmp_path):
    novo = {"data": str(tmp_path / "data2"), "saida": str(tmp_path / "output2"),
            "envios": str(tmp_path / "uploads2")}
    os.makedirs(novo["data"])
    return novo


def _trazer(casa, novo, ids, **opcoes):
    return fora.trazer(novo["data"], novo["saida"], novo["envios"], casa.raiz,
                       copias.instalacao(casa.data), ids, **opcoes)


def test_os_projetos_voltam_num_computador_novo(casa, tmp_path):
    casa.escolher(projetos=True, originais=True)
    casa.rodar()
    novo = _computador_novo(casa, tmp_path)
    de_la = fora.projetos_de_la(casa.raiz, copias.instalacao(casa.data))
    assert [(p["id"], p["titulo"]) for p in de_la] == [(A, "Projeto a"), (B, "Projeto b")]
    feito = _trazer(casa, novo, [A, B])
    assert feito == {"situacao": "ok", "trazidos": [A, B], "ja_estavam": [], "faltaram": []}
    for job_id in (A, B):
        de, para = os.path.join(casa.saida, job_id), os.path.join(novo["saida"], job_id)
        assert sorted(os.listdir(de)) == sorted(os.listdir(para))
        for nome in ("Gatos_clip_1.mp4", "referencias/p1.png"):
            with open(os.path.join(de, nome), "rb") as a, open(os.path.join(para, nome), "rb") as b:
                assert a.read() == b.read()
            # O pacote do dia agrupa pela data do arquivo.
            assert os.path.getmtime(os.path.join(para, nome)) == pytest.approx(MEXIDO, abs=1)
    assert os.path.getmtime(os.path.join(novo["saida"], B)) == pytest.approx(MEXIDO - 1, abs=1)
    assert os.listdir(novo["envios"]) == [f"{B}_ferias.mov"]


def test_o_que_veio_de_la_nao_e_mandado_de_novo(casa, tmp_path):
    casa.escolher(projetos=True, originais=True)
    casa.rodar()
    novo = _computador_novo(casa, tmp_path)
    copias.gravar_config(novo["data"], {"instalacao": copias.instalacao(casa.data)})
    fora.mudar(novo["data"], pasta=casa.raiz, projetos=True, originais=True)
    _trazer(casa, novo, [A, B])
    _sem_datas(casa)
    estado = fora.rodada(novo["data"], novo["saida"], novo["envios"],
                         lambda: [{"id": A}, {"id": B}], agora=AGORA, environ={})
    assert estado["espelho"]["arquivos"] == 0 and estado["espelho"]["em_dia"] == 2


def test_nunca_por_cima_de_um_projeto_daqui(casa):
    casa.escolher(projetos=True)
    casa.rodar()
    escrever(os.path.join(casa.saida, A, "Gatos_clip_1.mp4"), b"editado hoje")
    feito = _trazer(casa, {"data": casa.data, "saida": casa.saida, "envios": casa.envios}, [A])
    assert feito["ja_estavam"] == [A] and feito["trazidos"] == []
    with open(os.path.join(casa.saida, A, "Gatos_clip_1.mp4"), "rb") as f:
        assert f.read() == b"editado hoje"


def test_trazer_um_apagado_cancela_os_trinta_dias(casa):
    casa.escolher(projetos=True)
    casa.rodar()
    shutil.rmtree(os.path.join(casa.saida, A))
    fora.anotar_apagado(casa.data, A, AGORA)
    _trazer(casa, {"data": casa.data, "saida": casa.saida, "envios": casa.envios}, [A])
    assert "apagados" not in copias.ler_estado(casa.data)
    casa.rodar(agora=AGORA + timedelta(days=60))
    assert casa.arvore("projetos", A) == COMUNS


def test_so_aparece_na_lista_quando_esta_inteiro(casa, tmp_path):
    """O projeto pela metade nao pode ficar com o nome do projeto."""
    casa.escolher(projetos=True)
    casa.rodar()
    novo = _computador_novo(casa, tmp_path)
    vistos = []

    def parar():
        vistos.append(sorted(os.listdir(novo["saida"])))
        return len(vistos) > 4
    feito = _trazer(casa, novo, [A, B], parar=parar)
    assert feito["situacao"] == "pausado" and feito["faltaram"] == [A, B]
    assert all(n.startswith(".trazendo-") for nomes in vistos for n in nomes)
    assert os.listdir(novo["saida"]) == []
    # O programa fechou no meio: o resto sai no boot.
    escrever(os.path.join(novo["saida"], ".trazendo-" + A, "a.mp4"))
    fora.limpar_provisorias(novo["saida"])
    assert os.listdir(novo["saida"]) == []


def test_sem_espaco_aqui_nao_enche_o_disco(casa, tmp_path, monkeypatch):
    casa.escolher(projetos=True)
    casa.rodar()
    novo = _computador_novo(casa, tmp_path)
    monkeypatch.setattr(fora, "_livre", lambda pasta: fora.RESERVA)
    feito = _trazer(casa, novo, [A, B])
    assert feito["situacao"] == "sem_espaco" and feito["faltaram"] == [A, B]
    assert os.listdir(novo["saida"]) == []


def test_id_que_nao_esta_la_e_ignorado(casa):
    casa.escolher(projetos=True)
    casa.rodar()
    feito = _trazer(casa, {"data": casa.data, "saida": casa.saida, "envios": casa.envios},
                    ["../..", "cccccccc-0000-4000-8000-000000000003", "x"])
    assert feito["trazidos"] == [] and feito["faltaram"] == []


def test_sem_a_lista_os_projetos_ainda_aparecem(casa):
    casa.escolher(projetos=True)
    casa.rodar()
    os.remove(casa.de_la("projetos", "projetos.json"))
    de_la = fora.projetos_de_la(casa.raiz, copias.instalacao(casa.data))
    assert {p["id"] for p in de_la} == {A, B} and de_la[0]["titulo"] is None
    # A lista que se perdeu nao diz que os projetos estao pela metade.
    assert not any(p["incompleto"] for p in de_la)


def _com_prazo(funcao, segundos=20):
    """Preso atras de outro, o teste falha em vez de pendurar a volta inteira."""
    saida = []
    linha = threading.Thread(target=lambda: saida.append(funcao()), daemon=True)
    linha.start()
    linha.join(segundos)
    assert saida, "a volta das copias ficou presa atras do espelho"
    return saida[0]


def test_a_copia_do_dia_nao_espera_o_espelho_terminar(casa):
    """A primeira vez leva horas. A copia feita nesse meio-tempo vai na hora, e a
    volta comprida, ao terminar, nao diz que a ultima copia e a do comeco dela."""
    casa.escolher(projetos=True)
    casa.copia()
    no_meio, vistos = [], []

    def avancar(feitos, total):
        if feitos == 1 and not no_meio:       # entre um projeto e outro
            nova = casa.copia(AGORA + timedelta(minutes=30))
            so = _com_prazo(lambda: casa.rodar(agora=AGORA + timedelta(minutes=30),
                                               so_copias=True))
            assert so["ultima"] == nova and so["copias"] == 2
            no_meio.append(nova)
            vistos.append(copias.ler_estado(casa.data)["fora"])
    fim = casa.rodar(avancar=avancar)
    assert os.path.isfile(casa.de_la("backup", no_meio[0]))
    assert fim["ultima"] == no_meio[0] and fim["copias"] == 2
    guardado = copias.ler_estado(casa.data)["fora"]
    assert guardado["espelho"]["situacao"] == "ok" and guardado["ultima"] == no_meio[0]
    assert guardado["quando"] == copias._iso(AGORA + timedelta(minutes=30))


def test_a_volta_so_das_copias_nao_esquece_o_espelho(casa):
    casa.escolher(projetos=True)
    casa.rodar()
    casa.copia()
    so = casa.rodar(agora=AGORA + timedelta(hours=1), so_copias=True)
    assert so["copias"] == 1 and so["espelho"]["em_dia"] == 2
    # Desmarcado o espelho, a volta inteira para de falar dele.
    fora.mudar(casa.data, projetos=False)
    assert "espelho" not in casa.rodar(agora=AGORA + timedelta(hours=2))


def test_enquanto_espelha_a_tela_mostra_a_copia_nova_e_o_espelho_de_antes(casa):
    casa.escolher(projetos=True)
    casa.rodar()
    nova, vistos = casa.copia(AGORA + timedelta(hours=1)), []
    casa.rodar(agora=AGORA + timedelta(hours=1), avancar=lambda *_: vistos.append(
        copias.ler_estado(casa.data)["fora"]))
    assert vistos[0]["espelho"]["em_dia"] == 2 and vistos[0]["ultima"] == nova


def test_a_pasta_nova_comeca_a_propria_historia(casa, tmp_path):
    """O HD antigo estava fora ha semanas. A pasta escolhida agora nao pode nascer
    com semanas de atraso, nem dizer que ja tem copias."""
    casa.escolher()
    casa.copia()
    casa.rodar()
    shutil.rmtree(casa.raiz)
    assert casa.rodar(agora=AGORA + timedelta(days=1))["ruim_desde"]
    (tmp_path / "Dropbox").mkdir()
    fora.mudar(casa.data, pasta=str(tmp_path / "Dropbox"))
    agora = AGORA + timedelta(days=22)
    estado = casa.rodar(agora=agora)
    assert (estado["situacao"], estado["ruim_desde"]) == ("sem_marca", copias._iso(agora))
    assert "ultima" not in estado and "em_dia_desde" not in estado


def _estado_de_fora(casa):
    return copias.ler_estado(casa.data)["fora"]


def _espelho_que_responde(monkeypatch, *situacoes):
    """O espelho de cada volta, na ordem."""
    fila = list(situacoes)
    monkeypatch.setattr(fora, "espelhar", lambda *a, **k: {
        "situacao": fila.pop(0), "projetos": 2, "em_dia": 0, "arquivos": 0, "bytes": 0,
        "falhas": 0})


def test_o_espelho_que_falha_ha_dias_nao_recomeca_a_contagem_a_cada_hora(casa, monkeypatch):
    casa.escolher(projetos=True)
    _espelho_que_responde(monkeypatch, "erro", "erro", "pausado", "erro", "ok")
    casa.rodar()
    desde = copias._iso(AGORA)
    for hora in (1, 2, 3):
        estado = casa.rodar(agora=AGORA + timedelta(hours=hora))
        assert (estado["situacao"], estado["ruim_desde"]) == ("erro", desde), hora
        # E o que fica gravado, que e o que o aviso le.
        assert _estado_de_fora(casa)["ruim_desde"] == desde, hora
        # A volta so das copias nao olhou para o espelho.
        casa.rodar(agora=AGORA + timedelta(hours=hora, minutes=5), so_copias=True)
        assert _estado_de_fora(casa)["ruim_desde"] == desde, hora
    final = casa.rodar(agora=AGORA + timedelta(hours=4))
    assert final["situacao"] == "ok" and "ruim_desde" not in final
    assert "ruim" not in final["espelho"]


def test_quem_nao_coube_foram_as_copias_ou_os_videos(casa, monkeypatch):
    """Sao dois avisos: o lugar cheio, e o lugar em que so os videos nao cabem."""
    casa.escolher(projetos=True)
    _espelho_que_responde(monkeypatch, "sem_espaco", "sem_espaco", "ok")
    estado = casa.rodar()
    assert estado["situacao"] == "sem_espaco" and estado["do_espelho"] is True
    casa.rodar(agora=AGORA + timedelta(minutes=5), so_copias=True)
    assert _estado_de_fora(casa)["do_espelho"] is True, "a volta das copias nao o desmente"
    # Agora sao as copias que nao cabem: a culpa deixa de ser dos videos.
    casa.copia(AGORA + timedelta(minutes=30))
    with monkeypatch.context() as m:
        m.setattr(fora, "_livre", lambda pasta: 10)
        estado = casa.rodar(agora=AGORA + timedelta(hours=1))
    assert estado["situacao"] == "sem_espaco" and "do_espelho" not in _estado_de_fora(casa)
    casa.rodar(agora=AGORA + timedelta(hours=2))
    assert casa.rodar(agora=AGORA + timedelta(hours=3))["situacao"] == "ok"
    assert "do_espelho" not in _estado_de_fora(casa)


def test_sem_o_espelho_ligado_a_falha_dele_nao_fica_para_tras(casa, monkeypatch):
    casa.escolher(projetos=True)
    _espelho_que_responde(monkeypatch, "erro")
    casa.rodar()
    fora.mudar(casa.data, projetos=False)
    estado = casa.rodar(agora=AGORA + timedelta(hours=1))
    assert estado["situacao"] == "ok" and "espelho" not in estado


def test_o_espelho_que_so_cedeu_a_vez_nao_e_problema(casa, monkeypatch):
    casa.escolher(projetos=True)
    _espelho_que_responde(monkeypatch, "pausado")
    estado = casa.rodar()
    assert estado["situacao"] == "ok" and "ruim_desde" not in estado
    assert estado["espelho"]["situacao"] == "pausado"


def test_quem_quer_trazer_passa_na_frente_do_espelho(casa, monkeypatch):
    """O espelho da primeira vez leva horas: a pessoa que clicou em "trazer" nao
    pode esperar por ele -- nem os dois podem gravar a mesma anotacao juntos."""
    casa.escolher(projetos=True)
    casa.rodar()
    shutil.rmtree(os.path.join(casa.saida, B))
    for i in range(40):
        escrever(os.path.join(casa.saida, A, f"extra_{i:02d}.mp4"), b"z")
    de_verdade = fora._copiar_arquivo

    def devagar(*a):
        time.sleep(0.05)
        return de_verdade(*a)
    monkeypatch.setattr(fora, "_copiar_arquivo", devagar)
    saida = {}
    linha = threading.Thread(target=lambda: saida.update(
        casa.rodar(agora=AGORA + timedelta(hours=1))))
    linha.start()
    time.sleep(0.25)
    feito = _trazer(casa, {"data": casa.data, "saida": casa.saida, "envios": casa.envios}, [B])
    linha.join()
    assert feito["trazidos"] == [B]
    assert saida["espelho"]["situacao"] == "pausado" and saida["situacao"] == "ok"
    monkeypatch.undo()
    casa.rodar(agora=AGORA + timedelta(hours=2))
    with open(os.path.join(copias.pasta_das_copias(casa.data), fora.ESPELHO),
              encoding="utf-8") as f:
        anotado = json.load(f)["projetos"]
    assert set(anotado) == {A, B} and len(anotado[A]["arquivos"]) == len(COMUNS) + 40


# --------------------------------------------------------------------------- #
# Escolher a pasta
# --------------------------------------------------------------------------- #

def _codigo(texto, do_programa=()):
    with pytest.raises(fora.LugarInvalido) as e:
        fora.validar_pasta(texto, do_programa)
    return e.value.codigo


def test_a_pasta_escolhida_e_conferida(casa, tmp_path):
    arquivo = escrever(tmp_path / "arquivo.txt")
    assert _codigo("") == "vazio" and _codigo(None) == "vazio"
    assert _codigo("Backup") == "relativo"
    assert _codigo(str(tmp_path / "nao-existe")) == "nao_existe"
    assert _codigo(arquivo) == "nao_e_pasta"
    assert _codigo(casa.data, [casa.data]) == "do_programa"
    dentro = os.path.join(casa.data, "vault")
    os.makedirs(dentro)
    assert _codigo(dentro, [casa.saida, casa.data]) == "do_programa"
    # "Copiar como caminho", no Windows, poe aspas.
    assert fora.validar_pasta(f'  "{casa.raiz}" ', [casa.data]) == casa.raiz


def test_escolher_a_nossa_propria_pasta_vale_a_de_cima(casa):
    fora.preparar_lugar(casa.raiz)
    assert fora.validar_pasta(os.path.join(casa.raiz, fora.NOSSA_PASTA)) == casa.raiz


def test_sugestoes_as_nuvens_primeiro_e_nunca_o_disco_do_programa(tmp_path):
    casa_dela = tmp_path / "User"
    for pasta in ("OneDrive", "iCloudDrive", "Dropbox"):
        os.makedirs(casa_dela / pasta)
    os.makedirs(tmp_path / "G" / "Meu Drive")
    os.makedirs(tmp_path / "D")
    escrever(tmp_path / "Local" / "Dropbox" / "info.json",
             {"personal": {"path": str(casa_dela / "Dropbox")}})
    ambiente = {"USERPROFILE": str(casa_dela), "OneDrive": str(casa_dela / "OneDrive"),
                "OneDriveConsumer": str(casa_dela / "OneDrive"),
                "LOCALAPPDATA": str(tmp_path / "Local")}
    unidades = [{"raiz": str(tmp_path / "D"), "nome": "Backup", "tipo": 2, "livre": 10},
                {"raiz": str(tmp_path / "G"), "nome": "Google Drive", "tipo": 3, "livre": 5}]
    lugares = fora.lugares(str(tmp_path / "data"), ambiente, unidades)
    assert [(l["nome"].split(" (")[0], l["tipo"]) for l in lugares] == [
        ("OneDrive", "nuvem"), ("Google Drive", "nuvem"), ("iCloud Drive", "nuvem"),
        ("Dropbox", "nuvem"), ("Backup", "externo")]
    assert lugares[1]["pasta"] == str(tmp_path / "G" / "Meu Drive")


def test_fora_do_windows_nao_ha_sugestao_de_unidade():
    if os.name == "nt":
        achadas = fora.unidades_do_windows()
        assert any(u["raiz"].upper().startswith("C:") for u in achadas)
        assert all(u["tipo"] in (2, 3, 4) and u["livre"] >= 0 for u in achadas)
    else:
        assert fora.unidades_do_windows() == []


def test_mesmo_disco(casa):
    assert fora.mesmo_disco(casa.raiz, casa.data) is True
    assert fora.mesmo_disco(casa.raiz + "-nao-existe", casa.data) is False


def test_caminho_comprido_de_nuvem(casa, tmp_path):
    """O corte leva o titulo do video no nome, e a pasta da nuvem ja e comprida.
    No Windows, passar de 260 letras so funciona com o prefixo."""
    titulo = "um titulo de video bem comprido como os do YouTube costumam ser " * 2
    escrever(fora._longo(os.path.join(casa.saida, A, f"{titulo}_clip_1.mp4")))
    fundo = os.path.join(casa.raiz, "Uma pasta de nome comprido", "E outra dentro dela")
    os.makedirs(fundo)
    casa.raiz = fundo
    casa.escolher(projetos=True)
    estado = casa.rodar()
    assert estado["espelho"]["em_dia"] == 2, estado
    assert os.path.exists(fora._longo(casa.de_la("projetos", A, f"{titulo}_clip_1.mp4")))


def test_so_a_stdlib():
    import ast
    with open(os.path.join(REPO, "copias_fora.py"), encoding="utf-8") as f:
        arvore = ast.parse(f.read())
    nomes = {n.split(".")[0] for no in ast.walk(arvore) for n in (
        [a.name for a in no.names] if isinstance(no, ast.Import)
        else [no.module or ""] if isinstance(no, ast.ImportFrom) else [])}
    assert nomes <= set(sys.stdlib_module_names) | {"__future__", "copias"}
