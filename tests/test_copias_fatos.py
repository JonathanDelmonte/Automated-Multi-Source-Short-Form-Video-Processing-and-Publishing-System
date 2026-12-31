"""O que ja aconteceu nao volta no tempo (7.12, `copias_fatos.py`).

O defeito que estes testes guardam: voltar para a copia de ontem e o programa
postar de novo o que saiu hoje. Cada um monta DOIS bancos com o schema de verdade
-- o da copia e o de agora -- e confere o que o da copia passou a saber.
"""
import json
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

import copias_fatos as fatos

sqlalchemy = pytest.importorskip("sqlalchemy")
db = pytest.importorskip("db")
db_acerto = pytest.importorskip("db_acerto")
db_models = pytest.importorskip("db_models")

T = db.SELF_HOST_TENANT_ID
AGORA = datetime(2026, 12, 31, 17, 32, tzinfo=timezone.utc)
ONTEM = AGORA - timedelta(days=1)
#: Depois da copia, e antes de agora.
HOJE = AGORA - timedelta(hours=4)


class Banco:
    """Um SQLite com o schema do modelo. `por` insere como o motor insere: com
    os valores padrao do proprio modelo."""

    def __init__(self, caminho, vazio=False):
        self.caminho = str(caminho)
        self.motor = sqlalchemy.create_engine(f"sqlite:///{self.caminho}")
        db_models.Base.metadata.create_all(self.motor)
        if not vazio:
            self.por("tenants", id=T, plan="self_host")

    def por(self, tabela, **valores):
        t = db_models.Base.metadata.tables[tabela]
        if "tenant_id" in t.columns:
            valores.setdefault("tenant_id", T)
        with self.motor.begin() as c:
            c.execute(t.insert().values(**valores))
        return self

    def rodar(self, sql, *args):
        con = sqlite3.connect(self.caminho)
        try:
            achado = con.execute(sql, args).fetchall()
            con.commit()
            return achado
        finally:
            con.close()

    def fotografar(self, destino):
        con, alvo = sqlite3.connect(self.caminho), sqlite3.connect(str(destino))
        try:
            con.backup(alvo)
        finally:
            alvo.close()
            con.close()
        copia = Banco.__new__(Banco)
        copia.caminho = str(destino)
        copia.motor = sqlalchemy.create_engine(f"sqlite:///{destino}")
        return copia

    # --- atalhos

    def projeto(self, job, url="https://www.youtube.com/watch?v=abcdefghijk", cortes=2,
                status="completed", prefixo="", chave=None):
        self.por("sources", id=f"fonte-{job}", adapter="youtube", input=url)
        if chave:
            self.por("source_licenses", source_id=f"fonte-{job}", key=chave, license="cc-by",
                     declared_by="plataforma")
        self.por("jobs", id=job, source_id=f"fonte-{job}", stage="publish", status=status,
                 finished_at=HOJE if status == "completed" else None)
        for i in range(cortes):
            self.por("clips", id=f"{prefixo}{job}-c{i}", job_id=job,
                     rubric_json={"clip_index": i, "video_title_for_youtube_short": f"corte {i}"})
        return self

    def conta(self, id_, handle, plataforma="youtube"):
        return self.por("accounts", id=id_, platform=plataforma, handle=handle)

    def post(self, id_, corte, conta, status="scheduled", quando=None, remoto=None, saiu=None,
             url=None):
        self.por("publications", id=id_, clip_id=corte, account_id=conta, driver="manual",
                 status=status, scheduled_at=quando, remote_id=remoto)
        if saiu:
            self.por("publication_posts", id=f"post-{id_}", publication_id=id_, posted_at=saiu,
                     url=url)
        return self

    def posts(self):
        return {(c, a): (i, s, r) for i, c, a, s, r in self.rodar(
            "SELECT id, clip_id, account_id, status, remote_id FROM publications")}

    def inteiro(self):
        assert self.rodar("PRAGMA foreign_key_check") == []
        assert self.rodar("PRAGMA integrity_check") == [("ok",)]


@pytest.fixture
def mundo(tmp_path):
    """O banco de sempre: um canal com receita, uma conta e um projeto."""
    agora = Banco(tmp_path / "agora.db")
    agora.por("channels", id="canal", name="Gatos", requires_approval=False)
    agora.conta("yt", "GatosHD").por("channel_accounts", channel_id="canal", account_id="yt")
    agora.por("recipes", id="receita", channel_id="canal", kind="cortes", active=True,
              spec_json={}, state_json={"ultima_volta": "2026-12-30T17:00:00+00:00"})
    agora.projeto("velho", url="https://www.youtube.com/watch?v=velhovelho1")
    agora.fotografa = lambda: agora.fotografar(tmp_path / "copia.db")
    return agora


def _conciliar(copia, agora):
    feito = fatos.conciliar(copia.caminho, agora.caminho if agora else None, AGORA)
    copia.inteiro()
    return feito


# --------------------------------------------------------------------------- #
# A automacao nao refaz o que ja fez
# --------------------------------------------------------------------------- #

def _candidata(banco, status="novo", quando=None, job=None, id_="cand", chave="youtube:abc",
               motivo=None):
    return banco.por("candidates", id=id_, recipe_id="receita", key=chave, status=status,
                     url="https://www.youtube.com/watch?v=abcdefghijk", decided_at=quando,
                     job_id=job, reason=motivo)


def test_o_video_cortado_e_postado_depois_da_copia_nao_sai_de_novo(mundo):
    """A copia tem o video como "novo". Sem os fatos, a receita o cortaria outra
    vez, com cortes de ids novos, e o canal postaria tudo de novo."""
    _candidata(mundo)
    copia = mundo.fotografa()
    mundo.projeto("novo", chave="youtube:abc", cortes=3)
    mundo.por("channel_jobs", channel_id="canal", job_id="novo")
    mundo.rodar("UPDATE candidates SET status='processado', job_id='novo', decided_at=?",
                fatos.hora_do_sqlite(HOJE))
    mundo.post("p0", "novo-c0", "yt", "published", quando=HOJE, remoto="vid0", saiu=HOJE)
    mundo.post("p1", "novo-c1", "yt", "scheduled", quando=AGORA + timedelta(hours=2))

    feito = _conciliar(copia, mundo)
    assert feito == {"levadas": 1, "projetos": ["novo"], "leu_o_de_agora": True,
                     "pendentes": []}
    # O corte que saiu continua saido; o agendado de hoje era uma escolha.
    assert copia.posts() == {("novo-c0", "yt"): ("p0", "published", "vid0")}
    # O video esta entre os ja usados, por qualquer dos caminhos que a busca olha.
    assert copia.rodar("SELECT key FROM source_licenses") == [("youtube:abc",)]
    assert ("https://www.youtube.com/watch?v=abcdefghijk",) in copia.rodar(
        "SELECT input FROM sources")
    # E a automacao termina o servico: agenda de novo o que ainda nao saiu.
    assert copia.rodar("SELECT status, job_id FROM candidates") == [("processando", "novo")]
    assert copia.rodar("SELECT channel_id, job_id FROM channel_jobs") == [("canal", "novo")]


def test_a_candidata_achada_depois_da_copia_vem_junto(mundo):
    copia = mundo.fotografa()
    _candidata(mundo, "recusado", HOJE, motivo="a pessoa tirou da fila")
    mundo.projeto("novo")
    _candidata(mundo, "processado", HOJE, "novo", id_="outra", chave="youtube:xyz")
    _conciliar(copia, mundo)
    assert copia.rodar("SELECT id, status FROM candidates ORDER BY id") == [
        ("cand", "recusado"), ("outra", "processando")]


def test_o_banco_mais_velho_nao_desfaz_a_decisao_da_copia(mundo, tmp_path):
    """Quem trabalha ora no PC, ora no notebook: a copia do notebook e mais nova
    que o banco do PC. O "escolhido" daqui nao pode apagar o "processado" de la."""
    _candidata(mundo, "escolhido", ONTEM)
    mundo.rodar("UPDATE recipes SET state_json=?", json.dumps(
        {"ultima_volta": "2026-11-30T10:00:00+00:00", "feitas": ["ideia antiga"], "situacao": "velha"}))
    notebook = mundo.fotografar(tmp_path / "notebook.db")
    notebook.projeto("novo")
    notebook.rodar("UPDATE candidates SET status='processado', job_id='novo', decided_at=?",
                   fatos.hora_do_sqlite(HOJE))
    notebook.rodar("UPDATE recipes SET state_json=?", json.dumps(
        {"ultima_volta": "2026-12-31T10:00:00+00:00", "feitas": ["ideia nova"], "situacao": "nova"}))
    _conciliar(notebook, mundo)
    assert notebook.rodar("SELECT status FROM candidates") == [("processado",)]
    estado = json.loads(notebook.rodar("SELECT state_json FROM recipes")[0][0])
    assert estado["situacao"] == "nova" and estado["feitas"] == ["ideia nova", "ideia antiga"]


def test_a_ideia_que_virou_video_depois_da_copia_nao_vira_outro(mundo):
    mundo.rodar("UPDATE recipes SET kind='ia'")
    copia = mundo.fotografa()
    mundo.rodar("UPDATE recipes SET state_json=?", json.dumps(
        {"ultima_volta": "2026-12-31T10:00:00+00:00", "feitas": ["o gato astronauta"],
         "puladas": ["o gato pirata"], "hoje": {"dia": "2026-12-31", "criados": 1}}))
    _conciliar(copia, mundo)
    estado = json.loads(copia.rodar("SELECT state_json FROM recipes")[0][0])
    assert estado["feitas"] == ["o gato astronauta"] and estado["puladas"] == ["o gato pirata"]
    assert estado["hoje"] == {"dia": "2026-12-31", "criados": 1}      # o limite do dia tambem


def _cortado_hoje(mundo):
    """Um video cortado depois da copia, com os tres cortes aprovados: o p0 tinha a hora
    ja passada quando a pessoa voltou para a copia de hoje, e ninguem respondeu por ele."""
    mundo.projeto("novo", chave="youtube:abc", cortes=3)
    mundo.por("channel_jobs", channel_id="canal", job_id="novo")
    mundo.rodar("UPDATE candidates SET status='processado', job_id='novo', decided_at=?",
                fatos.hora_do_sqlite(HOJE))
    for i in range(3):
        mundo.por("clip_approvals", id=f"a{i}", clip_id=f"novo-c{i}", channel_id="canal",
                  status="aprovado", decided_at=HOJE)
    mundo.post("p0", "novo-c0", "yt", quando=HOJE)
    mundo.post("p1", "novo-c1", "yt", quando=AGORA + timedelta(hours=2))


def test_o_que_ninguem_respondeu_nao_vira_outro_post(mundo):
    """No computador novo, a pessoa volta para a copia de hoje, nao responde a lista e
    troca pela de ontem, que nao conhece o video. O banco de agora tambem nao sabe se o
    corte da manha saiu: sem a duvida, a automacao o agendaria outra vez."""
    _candidata(mundo)
    ontem = mundo.fotografa()
    _cortado_hoje(mundo)
    feito = fatos.conciliar(ontem.caminho, mundo.caminho, AGORA, duvidas=["p0", "sumiu"])
    ontem.inteiro()
    assert feito["pendentes"] == [{"id": "p0", "tenant_id": T}] and feito["levadas"] == 0
    # A linha dele existe: agendar o corte de novo e recusado. O p1 nao saiu, e e a
    # automacao que o agenda outra vez.
    assert ontem.posts() == {("novo-c0", "yt"): ("p0", "scheduled", None)}
    assert ontem.rodar("SELECT status FROM candidates") == [("processando",)]
    # O que esta na conferencia nao volta tambem para a caixa de aprovacao.
    assert dict(ontem.rodar("SELECT id, status FROM clip_approvals")) == {
        "a0": "aprovado", "a1": "esperando", "a2": "esperando"}


def test_ao_desfazer_a_duvida_fica_para_a_pessoa(mundo):
    """Desfazer uma volta nao traz a lista dela: a agenda era a que nao se quis. Mas o
    corte pode ter saido, e a automacao nao decide no escuro, nem a caixa o oferece."""
    _candidata(mundo)
    daqui = mundo.fotografa()
    _cortado_hoje(mundo)
    feito = fatos.conciliar(daqui.caminho, mundo.caminho, AGORA, duvidas=["p0"],
                            perguntar=False)
    daqui.inteiro()
    assert feito["pendentes"] == [] and daqui.posts() == {}
    assert daqui.rodar("SELECT status, reason FROM candidates") == [
        ("processado", fatos.CONFIRA)]
    assert dict(daqui.rodar("SELECT id, status FROM clip_approvals")) == {
        "a0": "aprovado", "a1": "esperando", "a2": "esperando"}


def test_a_copia_de_outra_pessoa_nao_deixa_perguntas(mundo):
    """Aberta sem querer, e trocada por uma daqui. As contas dela que ja postaram ficam,
    com o historico; as perguntas sobre a agenda dela, nao."""
    copia = mundo.fotografa()
    mundo.conta("de-fora", "Vizinho").projeto("alheio")
    mundo.post("v0", "alheio-c0", "de-fora", "published", quando=ONTEM, remoto="x", saiu=ONTEM)
    mundo.post("v1", "alheio-c1", "de-fora", quando=HOJE)
    mundo.post("v2", "velho-c0", "yt", quando=HOJE)
    feito = fatos.conciliar(copia.caminho, mundo.caminho, AGORA, duvidas=["v1", "v2"])
    copia.inteiro()
    assert [p["id"] for p in feito["pendentes"]] == ["v2"]
    assert copia.posts() == {("alheio-c0", "de-fora"): ("v0", "published", "x"),
                             ("velho-c0", "yt"): ("v2", "scheduled", None)}


def test_a_duvida_ja_respondida_noutra_tela_nao_e_mais_duvida(mundo):
    """Tirou o post da fila, e a conferencia ainda nao tinha notado."""
    copia = mundo.fotografa()
    mundo.post("p1", "velho-c0", "yt", "cancelled", quando=HOJE)
    feito = fatos.conciliar(copia.caminho, mundo.caminho, AGORA, duvidas=["p1"])
    assert feito["pendentes"] == [] and copia.posts() == {}


def test_a_duvida_sobre_um_post_que_a_copia_conhece_nao_o_duplica(mundo):
    mundo.post("p1", "velho-c0", "yt", quando=ONTEM)
    copia = mundo.fotografa()
    feito = fatos.conciliar(copia.caminho, mundo.caminho, AGORA, duvidas=["p1"])
    assert [p["id"] for p in feito["pendentes"]] == ["p1"]
    assert copia.posts() == {("velho-c0", "yt"): ("p1", "scheduled", None)}


def test_sem_o_banco_de_agora_o_que_estava_no_meio_fica_para_a_pessoa(mundo):
    """Computador novo: o corte que rodava na hora da copia terminou, e ninguem
    sabe se ja foi postado. A automacao nao pode agenda-lo no escuro."""
    mundo.projeto("novo")
    _candidata(mundo, "processando", ONTEM, "novo")
    mundo.por("channels", id="canal2", name="IA", requires_approval=False)
    mundo.por("recipes", id="ia", channel_id="canal2", kind="ia", active=True, spec_json={},
              state_json={"criando": {"job_id": "x", "ideia": "o gato astronauta"},
                          "feitas": ["outra"]})
    copia = mundo.fotografa()
    feito = _conciliar(copia, None)
    assert feito["leu_o_de_agora"] is False
    assert copia.rodar("SELECT status, reason FROM candidates") == [("processado", fatos.CONFIRA)]
    estado = json.loads(copia.rodar("SELECT state_json FROM recipes WHERE id='ia'")[0][0])
    assert "criando" not in estado and estado["feitas"] == ["outra", "o gato astronauta"]


def test_com_o_banco_de_agora_o_que_estava_no_meio_segue_sozinho(mundo):
    mundo.projeto("novo", status="running", cortes=0)
    _candidata(mundo, "processando", ONTEM, "novo")
    copia = mundo.fotografa()
    mundo.rodar("UPDATE jobs SET status='completed', stage='publish', finished_at=? "
                "WHERE id='novo'", fatos.hora_do_sqlite(HOJE))
    mundo.por("clips", id="novo-c0", job_id="novo", rubric_json={"clip_index": 0})
    mundo.rodar("UPDATE candidates SET status='processado', decided_at=?, reason='1 post'",
                fatos.hora_do_sqlite(HOJE))
    _conciliar(copia, mundo)
    assert copia.rodar("SELECT status FROM jobs WHERE id='novo'") == [("completed",)]
    assert copia.rodar("SELECT id FROM clips WHERE job_id='novo'") == [("novo-c0",)]
    assert copia.rodar("SELECT status, reason FROM candidates") == [("processando", "1 post")]


def test_o_que_ninguem_sabe_continua_sem_ninguem_saber(mundo):
    """Voltou de um computador novo (marcada "confira") e depois voltou de novo:
    a segunda volta nao pode transformar a duvida em permissao de postar."""
    mundo.projeto("novo")
    _candidata(mundo, "processado", ONTEM, "novo", motivo=fatos.CONFIRA)
    copia = mundo.fotografa()
    _conciliar(copia, mundo)
    assert copia.rodar("SELECT status FROM candidates") == [("processado",)]
    vazia = mundo.fotografar(copia.caminho + ".vazia")
    vazia.rodar("DELETE FROM candidates")
    _conciliar(vazia, mundo)
    assert vazia.rodar("SELECT status FROM candidates") == [("processado",)]


# --------------------------------------------------------------------------- #
# O post e o corte na conta, e nao um id
# --------------------------------------------------------------------------- #

def test_cancelar_e_agendar_de_novo_nao_engana(mundo):
    """Depois da copia a pessoa cancelou o post de amanha e o agendou para hoje:
    outro id, o mesmo corte na mesma conta. Ja saiu."""
    mundo.post("p1", "velho-c0", "yt", quando=AGORA + timedelta(days=1))
    copia = mundo.fotografa()
    mundo.rodar("DELETE FROM publications")
    mundo.post("p2", "velho-c0", "yt", "published", quando=HOJE, remoto="vid", saiu=HOJE,
               url="https://youtu.be/vid")
    mundo.por("metrics", id="m1", publication_id="p2", views=1200, collected_at=HOJE)
    mundo.por("metric_details", metric_id="m1", likes=30)
    mundo.por("publication_flags", publication_id="p2", kind="recusado")
    feito = _conciliar(copia, mundo)
    assert feito["levadas"] == 1 and feito["pendentes"] == []
    assert copia.posts() == {("velho-c0", "yt"): ("p1", "published", "vid")}
    # O link, as medidas e a marca mudam de id junto.
    assert copia.rodar("SELECT publication_id, url FROM publication_posts") == [
        ("p1", "https://youtu.be/vid")]
    assert copia.rodar("SELECT publication_id, views FROM metrics") == [("p1", 1200)]
    assert copia.rodar("SELECT likes FROM metric_details") == [(30,)]
    assert copia.rodar("SELECT publication_id FROM publication_flags") == [("p1",)]


def test_o_projeto_registrado_outra_vez_e_o_mesmo_projeto(mundo, tmp_path):
    """Os mesmos cortes com ids novos (o projeto voltou do segundo lugar e foi
    registrado a partir da pasta). O numero do corte no projeto e que diz qual e."""
    mundo.post("p1", "velho-c1", "yt", quando=AGORA + timedelta(hours=3))
    copia = mundo.fotografa()
    mundo.rodar("DELETE FROM publications")
    mundo.rodar("DELETE FROM clips")
    for i in range(2):
        mundo.por("clips", id=f"outro-{i}", job_id="velho", rubric_json={"clip_index": i})
    mundo.post("p9", "outro-1", "yt", "published", quando=HOJE, remoto="vid", saiu=HOJE)
    _conciliar(copia, mundo)
    assert copia.posts() == {("velho-c1", "yt"): ("p1", "published", "vid")}
    assert {i for (i,) in copia.rodar("SELECT id FROM clips")} == {"velho-c0", "velho-c1"}


def test_a_conta_refeita_e_a_mesma_conta(mundo):
    mundo.post("p1", "velho-c0", "yt", quando=AGORA + timedelta(hours=3))
    copia = mundo.fotografa()
    mundo.rodar("DELETE FROM publications")
    mundo.rodar("DELETE FROM channel_accounts")
    mundo.rodar("DELETE FROM accounts")
    mundo.conta("yt-2", "gatoshd")
    mundo.post("p9", "velho-c0", "yt-2", "published", quando=HOJE, remoto="vid", saiu=HOJE)
    _conciliar(copia, mundo)
    assert copia.posts() == {("velho-c0", "yt"): ("p1", "published", "vid")}
    assert copia.rodar("SELECT id FROM accounts") == [("yt",)]


def test_o_corte_que_mudou_de_conta_nao_sai_nas_duas(mundo):
    """Depois da copia a pessoa cancelou o corte numa conta e o postou noutra da MESMA
    plataforma. A agenda da copia ainda tem a primeira, e "o mesmo corte nao vai duas
    vezes, nem entre canais" -- o motor recusaria agenda-lo ali hoje."""
    mundo.conta("yt-b", "OutroCanal").conta("tk", "gatoshd", "tiktok")
    mundo.post("p1", "velho-c0", "yt", quando=AGORA + timedelta(days=1))
    mundo.post("p2", "velho-c0", "tk", quando=AGORA + timedelta(days=1))
    mundo.post("p3", "velho-c1", "yt", quando=AGORA + timedelta(days=2))
    copia = mundo.fotografa()
    mundo.rodar("UPDATE publications SET status='cancelled' WHERE id='p1'")
    mundo.post("p4", "velho-c0", "yt-b", "published", quando=HOJE, remoto="vid", saiu=HOJE)
    _conciliar(copia, mundo)
    assert copia.posts() == {
        ("velho-c0", "yt"): ("p1", "cancelled", None),
        ("velho-c0", "yt-b"): ("p4", "published", "vid"),
        ("velho-c0", "tk"): ("p2", "scheduled", None),      # outra plataforma e o desenho
        ("velho-c1", "yt"): ("p3", "scheduled", None)}


def test_o_corte_que_hoje_esta_nas_duas_contas_fica_nas_duas(mundo):
    """De antes da regra, ou porque a pessoa quis: hoje ele saiu numa e espera na
    outra. Voltar nao decide por ela."""
    mundo.conta("yt-b", "OutroCanal")
    mundo.post("p1", "velho-c0", "yt", quando=AGORA + timedelta(days=1))
    mundo.post("p2", "velho-c0", "yt-b", quando=AGORA + timedelta(hours=-5))
    copia = mundo.fotografa()
    mundo.rodar("UPDATE publications SET status='published', remote_id='vid' WHERE id='p2'")
    assert _conciliar(copia, mundo)["pendentes"] == []
    assert copia.posts() == {("velho-c0", "yt"): ("p1", "scheduled", None),
                             ("velho-c0", "yt-b"): ("p2", "published", "vid")}


def test_o_link_colado_depois_da_copia_fica(mundo):
    """Sem ele o post nao e medido."""
    mundo.post("p1", "velho-c0", "yt", "published", quando=ONTEM, saiu=ONTEM)
    copia = mundo.fotografa()
    mundo.rodar("UPDATE publication_posts SET url='https://youtu.be/vid'")
    mundo.rodar("UPDATE publications SET remote_id='vid'")
    feito = _conciliar(copia, mundo)
    assert feito["levadas"] == 0                       # a copia ja sabia que saiu
    assert copia.rodar("SELECT url FROM publication_posts") == [("https://youtu.be/vid",)]
    assert copia.posts() == {("velho-c0", "yt"): ("p1", "published", "vid")}


def test_o_que_so_a_copia_sabe_fica_nela(mundo):
    """O post da copia que o banco de agora nao tem (a conta foi apagada, e e por
    isso que a pessoa esta voltando) nao pode sumir."""
    mundo.post("p1", "velho-c0", "yt", "published", quando=ONTEM, remoto="vid", saiu=ONTEM)
    copia = mundo.fotografa()
    mundo.rodar("DELETE FROM publication_posts")
    mundo.rodar("DELETE FROM publications")
    mundo.rodar("DELETE FROM channel_accounts")
    mundo.rodar("DELETE FROM accounts")
    mundo.rodar("DELETE FROM recipes")
    mundo.rodar("DELETE FROM channels")
    _conciliar(copia, mundo)
    assert copia.posts() == {("velho-c0", "yt"): ("p1", "published", "vid")}
    assert copia.rodar("SELECT name FROM channels") == [("Gatos",)]


def test_a_serie_e_a_playlist_dela_continuam(mundo):
    """Sem a playlist que ja existe no YouTube, o programa criaria outra."""
    copia = mundo.fotografa()
    mundo.projeto("live", cortes=2)
    mundo.por("series", id="s", job_id="live", name="A live", part_seconds=60, total_parts=2)
    for i in range(2):
        mundo.por("series_parts", series_id="s", clip_id=f"live-c{i}", part=i + 1)
    mundo.post("p1", "live-c0", "yt", "published", quando=HOJE, remoto="v1", saiu=HOJE)
    mundo.por("series_playlists", id="lista", series_id="s", account_id="yt", playlist_id="PL1")
    mundo.por("series_playlist_items", series_playlist_id="lista", publication_id="p1",
              item_id="it")
    _conciliar(copia, mundo)
    assert copia.rodar("SELECT playlist_id FROM series_playlists") == [("PL1",)]
    assert copia.rodar("SELECT publication_id FROM series_playlist_items") == [("p1",)]
    assert copia.rodar("SELECT count(*) FROM series_parts") == [(2,)]


# --------------------------------------------------------------------------- #
# A caixa de aprovacao
# --------------------------------------------------------------------------- #

def test_a_caixa_de_aprovacao_so_volta_a_perguntar_o_que_ainda_nao_saiu(mundo):
    mundo.conta("tk", "gatos", "tiktok")
    mundo.projeto("caixa", cortes=6)
    for i in range(6):
        mundo.por("clip_approvals", id=f"a{i}", clip_id=f"caixa-c{i}", channel_id="canal",
                  status="esperando")
    copia = mundo.fotografa()
    mundo.rodar("UPDATE clip_approvals SET status='aprovado' WHERE id IN ('a0', 'a1', 'a4', 'a5')")
    mundo.rodar("UPDATE clip_approvals SET status='recusado' WHERE id='a2'")
    mundo.post("p0", "caixa-c0", "yt", "published", quando=HOJE, saiu=HOJE)
    mundo.post("p1", "caixa-c1", "yt", quando=AGORA + timedelta(hours=1))
    mundo.post("p4", "caixa-c4", "yt", "published", quando=HOJE, saiu=HOJE)
    mundo.post("p5", "caixa-c4", "tk", quando=AGORA + timedelta(hours=2))
    mundo.post("p6", "caixa-c5", "yt", "published", quando=HOJE, saiu=HOJE)
    mundo.post("p7", "caixa-c5", "tk", "cancelled", quando=AGORA + timedelta(hours=2))
    # E um projeto que a copia nao conhece, com um corte aprovado e nao postado.
    mundo.projeto("depois", cortes=2)
    mundo.por("clip_approvals", id="b0", clip_id="depois-c0", channel_id="canal",
              status="aprovado", decided_at=HOJE)
    mundo.por("clip_approvals", id="b1", clip_id="depois-c1", channel_id="canal",
              status="recusado", decided_at=HOJE)
    _conciliar(copia, mundo)
    assert dict(copia.rodar("SELECT id, status FROM clip_approvals")) == {
        "a0": "aprovado",       # ja saiu inteiro
        "a1": "esperando",      # a agenda que a aprovacao criou ficou para tras
        "a2": "recusado", "a3": "esperando",
        "a4": "esperando",      # saiu numa conta, e faltava a outra
        "a5": "aprovado",       # saiu numa, e a pessoa tirou a outra da fila
        "b0": "esperando", "b1": "recusado"}
    assert copia.rodar("SELECT decided_at FROM clip_approvals WHERE id='b0'") == [(None,)]


# --------------------------------------------------------------------------- #
# Quem usa, e os bancos de outra epoca
# --------------------------------------------------------------------------- #

def test_quem_ganhou_acesso_depois_da_copia_continua_entrando(mundo):
    """Os projetos dele estao no disco com o nome dele: sem a linha, ninguem os
    veria mais. Um usuario a mais no tenant que a copia conhece e escolha."""
    copia = mundo.fotografa()
    outro = "11111111-1111-1111-1111-111111111111"
    mundo.por("tenants", id=outro, plan="self_host")
    mundo.por("users", id="u2", email="b@x", role="editor", password_hash="h", tenant_id=outro)
    mundo.por("users", id="u3", email="c@x", role="owner")
    mundo.por("sources", id="f2", adapter="upload", input="v.mp4", tenant_id=outro)
    mundo.por("jobs", id="j2", source_id="f2", stage="publish", status="completed",
              tenant_id=outro)
    _conciliar(copia, mundo)
    assert copia.rodar("SELECT id FROM users") == [("u2",)]
    assert copia.rodar("SELECT tenant_id FROM jobs WHERE id='j2'") == [(outro,)]


def _senha(banco, id_="dono"):
    return banco.rodar("SELECT email, password_hash, token_version FROM users WHERE id = ?", id_)


def test_a_senha_de_agora_vale_mais_que_a_da_copia(mundo):
    """Trocou a senha porque alguem a sabia. Voltar para a copia de ontem nao
    pode devolver a senha antiga -- nem as sessoes que a troca encerrou."""
    mundo.por("users", id="dono", email="eu@casa", password_hash="antiga", token_version=1)
    copia = mundo.fotografa()
    mundo.rodar("UPDATE users SET email='eu@nova', password_hash='nova', token_version=3")
    _conciliar(copia, mundo)
    assert _senha(copia) == [("eu@nova", "nova", 3)]


def test_a_copia_de_antes_da_senha_nao_destranca_o_programa(mundo):
    mundo.por("users", id="dono", email="self-host@localhost")
    copia = mundo.fotografa()
    mundo.rodar("UPDATE users SET email='eu@casa', password_hash='nova', token_version=2")
    _conciliar(copia, mundo)
    assert _senha(copia) == [("eu@casa", "nova", 2)]


def test_no_computador_novo_vale_a_senha_da_copia(mundo, tmp_path):
    """La o programa acabou de ser instalado, e ninguem tem senha: sem a da
    copia, a instalacao voltaria aberta."""
    mundo.por("users", id="dono", email="eu@casa", password_hash="a-minha", token_version=4)
    copia = mundo.fotografa()
    novo = Banco(tmp_path / "novo.db")
    novo.por("users", id="dono", email="self-host@localhost")
    _conciliar(copia, novo)
    assert _senha(copia) == [("eu@casa", "a-minha", 4)]


def test_o_email_que_a_copia_ja_da_a_outro_nao_impede_a_senha(mundo):
    mundo.por("users", id="dono", email="eu@casa", password_hash="antiga")
    mundo.por("users", id="outro", email="nosso@casa", role="viewer")
    copia = mundo.fotografa()
    mundo.rodar("DELETE FROM users WHERE id='outro'")
    mundo.rodar("UPDATE users SET email='nosso@casa', password_hash='nova', token_version=2")
    _conciliar(copia, mundo)
    assert _senha(copia) == [("eu@casa", "nova", 2)]


def test_a_copia_de_uma_versao_antiga_recebe_os_fatos_das_tabelas_novas(mundo, tmp_path):
    """Sem levar o banco ao schema de hoje antes, o link do post nao teria tabela
    onde ficar, e o driver de hoje seria recusado pela regra de ontem."""
    copia = mundo.fotografa()
    for tabela in ("publication_posts", "publication_flags", "metric_details",
                   "series_playlist_items", "series_playlists", "source_licenses"):
        copia.rodar(f"DROP TABLE {tabela}")
    regras = [s for (s,) in copia.rodar(
        "SELECT sql FROM sqlite_master WHERE tbl_name='publications' AND sql IS NOT NULL "
        "ORDER BY type DESC")]
    copia.rodar("DROP TABLE publications")
    for regra in regras:                                        # a tabela, e os indices
        copia.rodar(regra.replace(", 'aparelho', 'aparelho-auto'", ""))
    mundo.projeto("novo", chave="youtube:abc")
    mundo.post("p1", "novo-c0", "yt", "published", quando=HOJE, remoto="v", saiu=HOJE,
               url="https://youtu.be/v")
    mundo.rodar("UPDATE publications SET driver='aparelho'")

    feito = db_acerto.atualizar_arquivo(copia.caminho, lambda _: None)
    assert feito["erro"] is None and set(feito["reconstruidas"]) == {"publications"}
    _conciliar(copia, mundo)
    assert copia.rodar("SELECT driver, status FROM publications") == [("aparelho", "published")]
    assert copia.rodar("SELECT url FROM publication_posts") == [("https://youtu.be/v",)]
    assert copia.rodar("SELECT key FROM source_licenses") == [("youtube:abc",)]
    assert db_acerto.diagnosticar(sqlite3.connect(copia.caminho)) == {}


def test_ou_entra_tudo_ou_nao_entra_nada(mundo, monkeypatch):
    """Um erro no meio nao pode deixar metade: o post sem a candidata seria um
    video "novo" com os cortes ja postados."""
    _candidata(mundo)
    copia = mundo.fotografa()
    mundo.projeto("novo")
    mundo.post("p1", "novo-c0", "yt", "published", quando=HOJE, remoto="v", saiu=HOJE)

    def quebra(*a):
        raise sqlite3.OperationalError("disco")
    monkeypatch.setattr(fatos, "_levar_a_automacao", quebra)
    feito = _conciliar(copia, mundo)
    assert feito["leu_o_de_agora"] is False and feito["levadas"] == 0
    assert copia.rodar("SELECT id FROM jobs") == [("velho",)]
    assert copia.posts() == {}


def test_voltar_duas_vezes_da_no_mesmo(mundo, tmp_path):
    _candidata(mundo)
    copia = mundo.fotografa()
    mundo.projeto("novo", chave="youtube:abc")
    mundo.post("p1", "novo-c0", "yt", "published", quando=HOJE, remoto="v", saiu=HOJE)
    mundo.por("metrics", publication_id="p1", views=5, collected_at=HOJE)
    _conciliar(copia, mundo)

    def tudo():
        return {t: sorted(map(repr, copia.rodar(f"SELECT * FROM {t}")))
                for t in db_models.Base.metadata.tables}
    primeira = tudo()
    segunda = _conciliar(copia, mundo)
    assert segunda["levadas"] == 0 and segunda["projetos"] == []
    assert tudo() == primeira


@pytest.mark.parametrize("texto", [None, "", "null", "[1]", "{quebrado", '"x"'])
def test_estado_de_receita_torto_nao_derruba_a_volta(mundo, texto):
    copia = mundo.fotografa()
    if texto is not None:
        copia.rodar("UPDATE recipes SET state_json=?", texto)
        mundo.rodar("UPDATE recipes SET state_json=?", texto)
    assert _conciliar(copia, mundo)["leu_o_de_agora"] is True


# --------------------------------------------------------------------------- #
# Toda tabela tem dono: fato ou escolha
# --------------------------------------------------------------------------- #

#: O que a volta desfaz de proposito.
ESCOLHAS = {"templates", "channels", "channel_accounts", "channel_settings", "recipes",
            "creation_styles", "devices", "device_accounts", "device_scripts", "fleet_settings"}


def test_tabela_nova_tem_de_dizer_se_e_fato_ou_escolha():
    """Uma tabela que ninguem classificou voltaria no tempo calada -- e se ela
    disser o que ja foi postado, o programa posta de novo."""
    with open(os.path.join(REPO, "copias_fatos.py"), encoding="utf-8") as f:
        codigo = f.read()
    for tabela in db_models.Base.metadata.tables:
        citada = f'"{tabela}"' in codigo or f"main.{tabela}" in codigo
        assert citada or tabela in ESCOLHAS, (
            f"{tabela}: leve os fatos dela em copias_fatos.py, ou ponha em ESCOLHAS")
