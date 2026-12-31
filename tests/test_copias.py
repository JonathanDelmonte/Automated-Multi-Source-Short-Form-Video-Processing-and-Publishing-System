"""A copia de seguranca e a volta dela (`copias.py`, etapa 7.12).

Os bancos daqui sao do schema DE VERDADE (`db_models`), porque o que se protege
e a relacao entre as tabelas: o post que ja saiu, a conta que so existe num dos
dois bancos, a regra que o banco antigo ainda nao tem.
"""
import json
import os
import shutil
import sqlite3
import stat
import sys
import threading
import time
import zipfile
from datetime import datetime, timedelta, timezone

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

import copias                                                # noqa: E402
import copias_fatos                                          # noqa: E402
import db                                                    # noqa: E402
import db_models                                             # noqa: E402

sqlalchemy = pytest.importorskip("sqlalchemy")

T = db.SELF_HOST_TENANT_ID
BRASILIA = timezone(timedelta(hours=-3))
#: 31-dez-2026, 14:32:05 em Brasilia.
AGORA = datetime(2026, 12, 31, 17, 32, 5, tzinfo=timezone.utc)


def _hora(quando):
    return quando.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")


def criar_banco(caminho, cortes=("c1", "c2", "c3", "c4"), contas=("a1", "a2")):
    motor = sqlalchemy.create_engine(f"sqlite:///{caminho}")
    db_models.Base.metadata.create_all(motor)
    motor.dispose()
    con = sqlite3.connect(caminho)
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("INSERT INTO tenants (id, plan) VALUES (?, 'self_host')", (T,))
    con.execute("INSERT INTO users (id, email, role, tenant_id) VALUES "
                "('u1', 'self-host@localhost', 'owner', ?)", (T,))
    for i, conta in enumerate(contas):
        con.execute("INSERT INTO accounts (id, platform, handle, credentials_ref, driver_pref, "
                    "tenant_id) VALUES (?, 'youtube', ?, ?, 'auto', ?)",
                    (conta, f"canal{i}", f"vault://local/youtube/canal{i}", T))
    con.execute("INSERT INTO channels (id, name, language, requires_approval, tenant_id) "
                "VALUES ('k1', 'Gatos', 'pt-BR', 0, ?)", (T,))
    con.execute("INSERT INTO sources (id, adapter, input, tenant_id) VALUES "
                "('s1', 'youtube', 'https://youtu.be/x', ?)", (T,))
    con.execute("INSERT INTO jobs (id, source_id, stage, status, tenant_id) VALUES "
                "('j1', 's1', 'publish', 'completed', ?)", (T,))
    for corte in cortes:
        con.execute("INSERT INTO clips (id, job_id, tenant_id) VALUES (?, 'j1', ?)", (corte, T))
    con.commit()
    con.close()


def publicar(caminho, pub, corte, conta="a1", status="scheduled", quando=None,
             remoto=None, postado=None, driver="manual"):
    con = sqlite3.connect(caminho)
    con.execute("INSERT INTO publications (id, clip_id, account_id, driver, scheduled_at, status, "
                "remote_id, tenant_id) VALUES (?,?,?,?,?,?,?,?)",
                (pub, corte, conta, driver, _hora(quando) if quando else None, status, remoto, T))
    if postado:
        con.execute("INSERT INTO publication_posts (id, publication_id, posted_at, url, tenant_id) "
                    "VALUES (?,?,?,?,?)",
                    (f"post-{pub}", pub, _hora(postado), f"https://youtu.be/{remoto}", T))
    con.commit()
    con.close()


def consultar(caminho, sql, *args):
    con = sqlite3.connect(caminho)
    try:
        return con.execute(sql, args).fetchall()
    finally:
        con.close()


def escrever(data, rel, conteudo):
    caminho = os.path.join(str(data), *rel.split("/"))
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    modo = "wb" if isinstance(conteudo, bytes) else "w"
    with open(caminho, modo, **({} if modo == "wb" else {"encoding": "utf-8"})) as f:
        f.write(conteudo if isinstance(conteudo, (bytes, str)) else json.dumps(conteudo))
    return caminho


@pytest.fixture
def data(tmp_path):
    """Um DATA_DIR como o de quem usa: banco, segredos e o resto."""
    pasta = tmp_path / "data"
    pasta.mkdir()
    criar_banco(str(pasta / "cortes.db"))
    escrever(pasta, "chaves.json", {"GEMINI_API_KEY": "chave-do-site"})
    escrever(pasta, "vault/youtube/canal0.json", {"refresh_token": "segredo"})
    escrever(pasta, "avisos.json", {"topico": "gato-rio-lua-sol-42"})
    escrever(pasta, "fuso.json", {"x": 1})
    escrever(pasta, "estilos/e1/p1-abcdef.png", b"\x89PNG\n\x1a\nimagem\n\x00")
    escrever(pasta, "avisos/t1.jsonl", "{}\n")
    escrever(pasta, "frota/limite.json", {})
    escrever(pasta, "frota/ap1/execucoes/e1/01-tela.jpg", b"foto")
    escrever(pasta, "entrada/gatos/video.mp4", b"0" * 5000)
    escrever(pasta, ".session_secret", "nao pode sair")
    escrever(pasta, ".auth_ativa", "")
    escrever(pasta, "cortes.db.antes-do-acerto-20261201", "copia velha do banco")
    escrever(pasta, "chaves.json.tmp", "metade")
    return str(pasta)


def _banco(data):
    return os.path.join(data, "cortes.db")


def _fazer(data, **opcoes):
    opcoes.setdefault("agora", AGORA)
    opcoes.setdefault("tz", BRASILIA)
    return copias.fazer(data, _banco(data), **opcoes)


def _nomes(caminho):
    with zipfile.ZipFile(caminho) as z:
        return set(z.namelist())


# --------------------------------------------------------------------------- #
# O que entra na copia
# --------------------------------------------------------------------------- #

def test_o_nome_leva_a_hora_de_quem_usa(data):
    feita = _fazer(data)
    assert feita["nome"] == "virtu-clips_2026-12-31_14-32-05_dia.zip"
    assert copias.ler_nome(feita["nome"]) == {
        "nome": feita["nome"], "dia": "2026-12-31", "hora": "14:32:05", "motivo": "dia"}


def test_entra_tudo_menos_o_que_esta_na_lista_de_fora(data):
    nomes = _nomes(_fazer(data)["caminho"])
    assert nomes == {
        "manifesto.json", "LEIA-ME.txt", "banco.db",
        "dados/fuso.json", "dados/estilos/e1/p1-abcdef.png", "dados/avisos/t1.jsonl",
        "dados/frota/limite.json",
        "segredos/chaves.json", "segredos/vault/youtube/canal0.json", "segredos/avisos.json"}


def test_arquivo_novo_no_data_dir_entra_sozinho(data):
    """A lista e do que FICA DE FORA: um modulo futuro que guarde algo aqui nao
    pode depender de alguem lembrar da copia."""
    escrever(data, "coisa-nova/estado.json", {"a": 1})
    assert "dados/coisa-nova/estado.json" in _nomes(_fazer(data)["caminho"])


def test_uma_copia_nao_engole_as_anteriores(data):
    primeira = _fazer(data)
    segunda = _fazer(data, agora=AGORA + timedelta(hours=1))
    assert not any("backup" in n for n in _nomes(segunda["caminho"]))
    assert os.path.exists(primeira["caminho"])


def test_as_chaves_do_env_entram_mesmo_sem_estar_no_data_dir(data):
    """Quem usa o `.env` tem a chave FORA do DATA_DIR: sem isto, a copia
    voltaria sem ela, e ninguem saberia ate o dia de restaurar."""
    feita = _fazer(data, segredos_extras={
        "chaves.json": {"GEMINI_API_KEY": "a-que-vale", "GROQ_API_KEY": "do-env"},
        "aplicativos.json": {}})
    with zipfile.ZipFile(feita["caminho"]) as z:
        assert json.loads(z.read("segredos/chaves.json")) == {
            "GEMINI_API_KEY": "a-que-vale", "GROQ_API_KEY": "do-env"}
        assert "segredos/aplicativos.json" not in z.namelist()  # vazio nao vira arquivo
        assert z.testzip() is None


def test_o_banco_da_copia_abre_e_tem_o_mesmo_conteudo(data, tmp_path):
    publicar(_banco(data), "p1", "c1", quando=AGORA + timedelta(hours=1))
    feita = _fazer(data)
    with zipfile.ZipFile(feita["caminho"]) as z:
        z.extract("banco.db", tmp_path)
    solto = str(tmp_path / "banco.db")
    assert consultar(solto, "PRAGMA integrity_check") == [("ok",)]
    assert consultar(solto, "SELECT id FROM clips ORDER BY id") == [
        ("c1",), ("c2",), ("c3",), ("c4",)]
    assert feita["manifesto"]["contagens"] == {
        "canais": 1, "contas": 2, "projetos": 1, "cortes": 4, "receitas": 0, "estilos": 0,
        "agendados": 1, "publicados": 0, "com_senha": False}


def _escrita_no_meio(caminho, comecou, terminar):
    """Uma transacao grande o bastante para ja ter paginas NO DISCO, e que nunca
    chega ao fim. E o estado em que uma copia do arquivo pega lixo."""
    con = sqlite3.connect(caminho, isolation_level=None)
    con.execute("PRAGMA cache_size=2")
    con.execute("BEGIN")
    con.executemany("INSERT INTO clips (id, job_id, tenant_id) VALUES (?, 'j1', ?)",
                    [(f"meio-{i}", T) for i in range(3000)])
    comecou.set()
    terminar.wait(10)
    con.execute("ROLLBACK")
    con.close()


def test_a_foto_do_banco_nao_pega_escrita_pela_metade(data, tmp_path):
    comecou, terminar = threading.Event(), threading.Event()
    linha = threading.Thread(target=_escrita_no_meio, args=(_banco(data), comecou, terminar))
    linha.start()
    assert comecou.wait(10)
    threading.Timer(0.4, terminar.set).start()
    foto = str(tmp_path / "foto.db")
    copias.fotografar_banco(_banco(data), foto)
    linha.join()
    assert consultar(foto, "SELECT count(*) FROM clips") == [(4,)]
    assert consultar(foto, "PRAGMA integrity_check") == [("ok",)]


def test_banco_com_defeito_nao_vira_copia(data):
    """A retencao trocaria as copias boas pelas quebradas ate nao sobrar uma."""
    boa = _fazer(data)
    with open(_banco(data), "r+b") as f:
        f.seek(4096)
        f.write(os.urandom(8192))
    with pytest.raises(copias.CopiaFalhou) as e:
        _fazer(data, agora=AGORA + timedelta(hours=1))
    assert e.value.codigo == "banco_quebrado"
    assert [c["nome"] for c in copias.listar(copias.pasta_das_copias(data))] == [boa["nome"]]


def test_arquivo_que_nao_e_banco_tambem_e_recusado(data):
    escrever(data, "cortes.db", "isto nao e um banco, e um texto qualquer" * 50)
    with pytest.raises(copias.CopiaFalhou) as e:
        _fazer(data)
    assert e.value.codigo == "banco_quebrado"


def test_uma_falha_nao_deixa_resto_nem_copia_pela_metade(data, monkeypatch):
    def explode(*a, **k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(copias, "_ler_com_travas", explode)
    with pytest.raises(copias.CopiaFalhou) as e:
        _fazer(data)
    assert e.value.codigo == "sem_espaco"
    assert sorted(os.listdir(copias.pasta_das_copias(data))) == ["config.json"]


def test_a_copia_e_reaberta_antes_de_valer(data, monkeypatch):
    """Um disco ruim que grava outra coisa e descoberto agora, e nao no dia de
    precisar dela."""
    monkeypatch.setattr(zipfile.ZipFile, "testzip", lambda self: "banco.db")
    with pytest.raises(copias.CopiaFalhou) as e:
        _fazer(data)
    assert e.value.codigo == "gravar"
    assert copias.listar(copias.pasta_das_copias(data)) == []


@pytest.mark.skipif(os.name == "nt", reason="permissao POSIX")
def test_a_copia_nasce_so_para_o_dono(data):
    caminho = _fazer(data)["caminho"]
    assert stat.S_IMODE(os.stat(caminho).st_mode) == 0o600


def test_sem_banco_no_disco_a_copia_diz_que_nao_tem(data):
    """Postgres (DATABASE_URL): a copia do banco e do pg_dump."""
    feita = copias.fazer(data, None, agora=AGORA, tz=BRASILIA)
    assert "banco.db" not in _nomes(feita["caminho"])
    assert copias.conferir(feita["caminho"])["tem_banco"] is False


def test_arquivo_com_nome_que_o_windows_nao_aceita_e_anotado(data):
    if os.name == "nt":
        pytest.skip("o proprio sistema recusa o nome")
    escrever(data, "estilos/e1/uma:coisa.png", b"x")
    feita = _fazer(data)
    assert feita["manifesto"]["recusados"] == ["estilos/e1/uma:coisa.png"]
    copias.conferir(feita["caminho"])  # e a copia continua podendo voltar


def test_as_travas_de_quem_escreve_sao_pegas_em_cada_leitura(data):
    """No Windows, trocar um arquivo que outro tem aberto falha (7.11)."""
    pegas = []

    class Trava:
        def __enter__(self):
            pegas.append(1)

        def __exit__(self, *a):
            return False
    feita = _fazer(data, travas=(t for t in [Trava()]))
    assert len(pegas) == feita["manifesto"]["arquivos"] == 7


def test_duas_copias_ao_mesmo_tempo_nao_se_misturam(data):
    feitas, erros = [], []

    def uma(i):
        try:
            feitas.append(_fazer(data, agora=AGORA + timedelta(seconds=i)))
        except Exception as e:  # noqa: BLE001
            erros.append(e)
    linhas = [threading.Thread(target=uma, args=(i,)) for i in range(4)]
    [x.start() for x in linhas]
    [x.join() for x in linhas]
    assert not erros and len({f["nome"] for f in feitas}) == 4
    for f in feitas:
        assert copias.conferir(f["caminho"])["tem_banco"]
    # E uma instalacao so, sorteada uma vez.
    assert len({f["manifesto"]["instalacao"] for f in feitas}) == 1


def test_o_leia_me_diz_se_tem_segredo(data, tmp_path):
    feita = _fazer(data)
    sem = str(tmp_path / feita["nome"])
    copias.copiar_para(feita["caminho"], sem, com_segredos=False)
    with zipfile.ZipFile(feita["caminho"]) as z:
        com_texto = z.read("LEIA-ME.txt").decode("utf-8-sig")
    with zipfile.ZipFile(sem) as z:
        sem_texto = z.read("LEIA-ME.txt").decode("utf-8-sig")
    assert "ATENÇÃO" in com_texto and "31/12/2026 14:32" in com_texto
    assert "NÃO estão neste arquivo" in sem_texto


def test_a_copia_sem_segredos_nao_tem_segredo_nenhum(data, tmp_path):
    feita = _fazer(data)
    sem = str(tmp_path / feita["nome"])
    copias.copiar_para(feita["caminho"], sem, com_segredos=False)
    assert _nomes(sem) == {n for n in _nomes(feita["caminho"]) if not n.startswith("segredos/")}
    resumo = copias.conferir(sem)
    assert resumo["segredos"] is False and resumo["tem_banco"] is True
    assert copias.conferir(feita["caminho"])["segredos"] is True
    assert not os.path.exists(sem + ".parte")
    with open(sem, "rb") as f:
        bruto = f.read()
    assert b"chave-do-site" not in bruto and b"gato-rio" not in bruto


def test_a_copia_com_segredos_vai_identica(data, tmp_path):
    feita = _fazer(data)
    igual = str(tmp_path / feita["nome"])
    copias.copiar_para(feita["caminho"], igual, com_segredos=True)
    with open(igual, "rb") as a, open(feita["caminho"], "rb") as b:
        assert a.read() == b.read()


# --------------------------------------------------------------------------- #
# Quando copiar, e quanto tempo fica
# --------------------------------------------------------------------------- #

def _copia(dia, hora="12:00:00", motivo="dia"):
    return {"nome": f"virtu-clips_{dia}_{hora.replace(':', '-')}_{motivo}.zip",
            "dia": dia, "hora": hora, "motivo": motivo, "bytes": 1}


def test_copia_na_primeira_vez_do_dia_e_a_cada_seis_horas():
    agora = AGORA
    hoje = _copia("2026-12-31", "08:00:00")
    ontem = _copia("2026-12-30", "23:00:00")
    feita = {"ultima": {"feita_em": (agora - timedelta(hours=2)).isoformat()}}
    na_hora = copias.esta_na_hora
    assert na_hora([], {}, agora, BRASILIA, 6)
    assert na_hora([ontem], feita, agora, BRASILIA, 6)             # outro dia, mesmo ha 2 h
    assert not na_hora([hoje, ontem], feita, agora, BRASILIA, 6)
    velha = {"ultima": {"feita_em": (agora - timedelta(hours=6)).isoformat()}}
    assert na_hora([hoje], velha, agora, BRASILIA, 6)
    assert not na_hora([hoje], velha, agora, BRASILIA, 0)           # BACKUP_HORAS=0 desliga
    assert not na_hora([hoje], {}, agora, BRASILIA, 6)              # sem estado, a de hoje basta


def test_depois_de_um_post_a_copia_nao_espera_as_seis_horas():
    """O que a copia nao sabe que foi ao ar e o que pode sair de novo num
    computador novo."""
    hoje = _copia("2026-12-31", "13:00:00")

    def na_hora(minutos_da_copia, minutos_do_post):
        estado = {"ultima": {"feita_em": (AGORA - timedelta(minutes=minutos_da_copia)).isoformat()}}
        return copias.esta_na_hora([hoje], estado, AGORA, BRASILIA, 6,
                                   AGORA - timedelta(minutes=minutos_do_post))

    assert na_hora(31, 10)                       # saiu um post depois da ultima copia
    assert not na_hora(20, 10)                   # mas uma leva de posts e uma copia so
    assert not na_hora(31, 40)                   # o post ja esta na copia
    assert not copias.esta_na_hora([hoje], {"ultima": {"feita_em": (
        AGORA - timedelta(hours=1)).isoformat()}}, AGORA, BRASILIA, 0, AGORA)    # desligada


def test_terminada_a_conferencia_a_copia_sai_na_hora():
    """As de antes sao do banco que foi trocado, e o que a pessoa acabou de responder
    ("ja saiu") nao esta em nenhuma."""
    hoje = _copia("2026-12-31", "13:00:00")

    def na_hora(copia, volta, conferindo=False, ok=True, horas=6):
        estado = {"restauracao": {"ok": ok, "quando": (AGORA - timedelta(minutes=volta)).isoformat()}}
        if copia is not None:
            estado["ultima"] = {"feita_em": (AGORA - timedelta(minutes=copia)).isoformat()}
        return copias.esta_na_hora([hoje], estado, AGORA, BRASILIA, horas, None, conferindo)

    assert na_hora(20, 10) and na_hora(None, 10)
    assert not na_hora(20, 10, conferindo=True)          # enquanto confere, a lista ainda muda
    assert not na_hora(5, 10)                            # a de depois ja saiu
    assert not na_hora(20, 10, ok=False)                 # a volta nao entrou: nada mudou
    assert not na_hora(20, 10, horas=0)                  # desligada


def test_o_dia_e_o_de_quem_usa():
    """22 h em Brasilia ja e amanha em UTC, que e o relogio do container."""
    noite = datetime(2027, 1, 1, 1, 0, tzinfo=timezone.utc)
    feita = {"ultima": {"feita_em": (noite - timedelta(hours=1)).isoformat()}}
    assert not copias.esta_na_hora([_copia("2026-12-31", "21:00:00")], feita, noite, BRASILIA, 6)
    assert copias.esta_na_hora([_copia("2026-12-31", "21:00:00")], feita, noite, timezone.utc, 6)


def test_depois_de_falhar_espera_meia_hora():
    erro = {"erro": {"quando": (AGORA - timedelta(minutes=10)).isoformat(), "codigo": "gravar"}}
    assert not copias.esta_na_hora([], erro, AGORA, BRASILIA, 6)
    erro["erro"]["quando"] = (AGORA - timedelta(minutes=31)).isoformat()
    assert copias.esta_na_hora([], erro, AGORA, BRASILIA, 6)
    erro["erro"]["quando"] = (AGORA + timedelta(days=2)).isoformat()    # o relogio voltou
    assert copias.esta_na_hora([], erro, AGORA, BRASILIA, 6)


def test_a_ordem_da_lista_nao_e_a_da_pasta(tmp_path, monkeypatch):
    """Duas do mesmo segundo: cada disco devolve os nomes numa ordem, e a tela (e a
    limpeza, que guarda uma por hora) nao pode mudar com ela."""
    nomes = [f"virtu-clips_2026-12-31_{hora}_{motivo}.zip" for hora, motivo in (
        ("10-00-00", "dia"), ("10-00-00", "mao"), ("09-00-00", "dia"))]
    for nome in nomes:
        (tmp_path / nome).write_bytes(b"x")
    ordens = []
    for da_pasta in (nomes, nomes[::-1]):
        monkeypatch.setattr(copias.os, "listdir", lambda _, da_pasta=da_pasta: list(da_pasta))
        ordens.append([c["nome"] for c in copias.listar(str(tmp_path))])
    assert ordens[0] == ordens[1] and ordens[0][-1] == nomes[2]


def test_a_copia_de_antes_de_restaurar_nao_conta_como_a_do_dia():
    assert copias.esta_na_hora([_copia("2026-12-31", motivo="restaurar")], {}, AGORA, BRASILIA, 6)


def test_relogio_que_voltou_no_tempo_nao_para_as_copias():
    futuro = {"ultima": {"feita_em": (AGORA + timedelta(days=400)).isoformat()}}
    assert copias.esta_na_hora([_copia("2026-12-31")], futuro, AGORA, BRASILIA, 6)


def _dias(quantos, passo=1, fim=datetime(2026, 12, 31)):
    return [(fim - timedelta(days=i * passo)).strftime("%Y-%m-%d") for i in range(quantos)]


def _ficam(todas):
    fora = set(copias.a_apagar(todas))
    return [c for c in todas if c["nome"] not in fora]


def test_a_retencao_fica_com_sete_dias_cinco_semanas_e_seis_meses():
    todas = [_copia(dia, hora) for dia in _dias(400) for hora in ("09:00:00", "15:00:00")]
    ficam = _ficam(todas)
    assert [c["dia"] for c in ficam if c["hora"] == "15:00:00"][:7] == _dias(7)
    assert len({c["dia"][:7] for c in ficam}) == 6
    assert len({c["dia"] for c in ficam}) <= 7 + 5 + 6
    # Fora das ultimas horas, so a mais nova de cada dia.
    assert all(c["hora"] == "15:00:00" for c in ficam if c["dia"] < _dias(5)[-1])


def test_o_erro_de_hoje_tem_uma_copia_de_hoje_para_voltar():
    """O canal apagado as 15h: com uma copia so por dia, a das 16h apagaria a
    das 10h, a unica que ainda o tinha."""
    hoje = [_copia("2026-12-31", f"{h:02d}:20:00") for h in range(9, 21)]
    assert [c["hora"][:2] for c in _ficam(hoje)] == [f"{h:02d}" for h in range(13, 21)]
    # Duas na mesma hora sao a mesma vaga: fica a mais nova.
    assert [c["hora"] for c in _ficam([_copia("2026-12-31", "10:05:00"),
                                       _copia("2026-12-31", "10:50:00")])] == ["10:50:00"]


def test_computador_desligado_um_mes_nao_perde_as_copias():
    """A conta e pelos dias que TEM copia, e nao pelo calendario."""
    novembro = [_copia(d) for d in _dias(7, fim=datetime(2026, 11, 20))]
    assert copias.a_apagar(novembro) == []
    com_a_nova = [_copia("2026-12-31")] + novembro
    assert _ficam(com_a_nova) == com_a_nova


def test_a_de_antes_de_restaurar_nao_tira_a_vaga_da_copia_do_dia():
    """Restaurar cria uma copia mais nova no mesmo dia: se ela disputasse a vaga
    do dia, a retencao apagaria justamente a copia para onde a pessoa voltou."""
    do_dia = _copia("2026-12-31", "09:00:00")
    antes = _copia("2026-12-31", "15:00:00", "restaurar")
    assert copias.a_apagar([do_dia, antes]) == []


def test_as_feitas_a_mao_ficam_ate_cinco():
    hoje = [_copia("2026-12-31", f"10:{m:02d}:00", "mao") for m in range(10, 18)]
    assert [c["hora"] for c in _ficam(hoje)] == [
        "10:13:00", "10:14:00", "10:15:00", "10:16:00", "10:17:00"]


def test_o_nome_e_inteiro_ou_nao_e():
    bom = "virtu-clips_2026-12-31_14-32-05_dia.zip"
    assert copias.ler_nome(bom)["motivo"] == "dia"
    for ruim in (bom + "\n", "../" + bom, "x" + bom, bom + ".zip", "", None):
        assert copias.ler_nome(ruim) is None, ruim


def test_podar_so_mexe_no_que_e_copia_nossa(tmp_path):
    pasta = str(tmp_path)
    for c in [_copia("2026-12-31", f"11:{m:02d}:00") for m in range(0, 40, 10)]:
        escrever(pasta, c["nome"], b"x")
    for alheio in ("ferias.zip", "virtu-clips_ontem.zip", "virtu-clips_2026-12-31_dia.zip",
                   "virtu-clips_2026-13-45_10-00-00_dia.zip"):
        escrever(pasta, alheio, b"da pessoa")
    assert len(copias.podar(pasta)) == 3
    assert sorted(os.listdir(pasta)) == [
        "ferias.zip", "virtu-clips_2026-12-31_11-30-00_dia.zip",
        "virtu-clips_2026-12-31_dia.zip", "virtu-clips_2026-13-45_10-00-00_dia.zip",
        "virtu-clips_ontem.zip"]


# --------------------------------------------------------------------------- #
# Conferir um arquivo que chega
# --------------------------------------------------------------------------- #

def _zip(caminho, entradas, manifesto=None):
    padrao = {"programa": "virtu-clips", "formato": 1, "versao": "600"}
    with zipfile.ZipFile(caminho, "w") as z:
        if manifesto is not False:
            z.writestr("manifesto.json", json.dumps({**padrao, **(manifesto or {})}))
        for nome, conteudo in entradas:
            z.writestr(nome, conteudo)
    return str(caminho)


def _codigo(caminho, **opcoes):
    with pytest.raises(copias.CopiaInvalida) as e:
        copias.conferir(str(caminho), **opcoes)
    return e.value.codigo


def test_o_que_nao_e_uma_copia_nossa_e_recusado(tmp_path):
    foto = tmp_path / "foto.png"
    foto.write_bytes(b"\x89PNG")
    assert _codigo(foto) == "nao_e_copia"
    assert _codigo(_zip(tmp_path / "a.zip", [("a.txt", "x")], manifesto=False)) == "nao_e_copia"
    assert _codigo(_zip(tmp_path / "b.zip", [], {"programa": "outro"})) == "outro_programa"
    assert _codigo(_zip(tmp_path / "c.zip", [], {"formato": 2})) == "formato_novo"
    assert _codigo(tmp_path / "nao-existe.zip") == "nao_achei"


@pytest.mark.skipif(not os.path.exists("/proc/self/mem"), reason="so ha no Linux")
def test_o_arquivo_que_nao_da_para_ler_nao_e_chamado_de_outra_coisa(tmp_path):
    """A copia numa pasta de nuvem que ainda nao baixou. Quem ouvisse "nao e uma copia
    do programa" num computador novo desistiria da unica que tem."""
    da_nuvem = tmp_path / "virtu-clips.zip"
    da_nuvem.symlink_to("/proc/self/mem")       # existe, abre, e ler da erro de verdade
    with pytest.raises(OSError):
        da_nuvem.read_bytes()
    assert _codigo(da_nuvem) == "ilegivel"


def test_copia_de_programa_mais_novo_e_recusada(tmp_path):
    """O banco dela pode ter regras que este motor nao conhece."""
    c = _zip(tmp_path / "a.zip", [], {"versao": "700"})
    assert _codigo(c, versao_atual="650") == "versao_nova"
    assert copias.conferir(c, versao_atual="700")["versao"] == "700"
    assert copias.conferir(c, versao_atual=None)["versao"] == "700"


@pytest.mark.parametrize("nome", [
    "dados/../chaves.json", "dados//etc/passwd", "../fora.txt", "/etc/passwd", "outro/coisa.txt",
    "dados/a:b.txt", "dados/con.txt", "dados/fim. ", "dados/..", "segredos/../../x",
    "dados/chaves.json", "segredos/fuso.json", "dados/backup/config.json",
    "dados/.session_secret", "dados/entrada/v.mp4", "dados/backup/docker.yml",
])
def test_nome_que_escreveria_fora_do_lugar_e_recusado(tmp_path, nome):
    assert _codigo(_zip(tmp_path / "a.zip", [(nome, "x")])) == "nome_invalido"


def test_bomba_de_zip_e_recusada_pelo_tamanho_declarado(tmp_path, monkeypatch):
    c = _zip(tmp_path / "a.zip", [("dados/a.bin", b"0" * 5000)])
    monkeypatch.setattr(copias, "MAXIMO_ABERTO", 4000)
    assert _codigo(c) == "grande_demais"
    monkeypatch.setattr(copias, "MAXIMO_ABERTO", 10 ** 9)
    monkeypatch.setattr(copias, "MAXIMO_DE_ARQUIVOS", 1)
    assert _codigo(c) == "grande_demais"


def test_byte_trocado_e_descoberto(data, tmp_path):
    feita = _fazer(data)
    with zipfile.ZipFile(feita["caminho"]) as z:
        onde = z.getinfo("banco.db").header_offset + 200
    with open(feita["caminho"], "rb") as f:
        bruto = bytearray(f.read())
    bruto[onde] ^= 0xFF
    ruim = tmp_path / "ruim.zip"
    ruim.write_bytes(bruto)
    assert _codigo(ruim) == "corrompida"
    cortado = tmp_path / "cortado.zip"
    cortado.write_bytes(bytes(bruto[:len(bruto) // 2]))
    assert _codigo(cortado) in ("nao_e_copia", "corrompida")


def test_zip_perfeito_com_banco_quebrado_e_recusado(tmp_path):
    c = _zip(tmp_path / "a.zip", [("banco.db", b"SQLite format 3\x00" + os.urandom(9000))])
    copias.conferir(c)                                          # sem abrir o banco, passa
    assert _codigo(c, banco_em=str(tmp_path / "area")) == "banco_quebrado"
    assert os.listdir(tmp_path / "area") == []


def test_o_resumo_conta_o_que_esta_no_banco_e_nao_no_manifesto(data, tmp_path):
    feita = _fazer(data)
    resumo = copias.conferir(feita["caminho"], banco_em=str(tmp_path))
    assert resumo["contagens"]["canais"] == 1
    assert resumo["hora_local"] == "31/12/2026 14:32"
    assert resumo["motivo"] == "dia" and copias.instalacao_valida(resumo["instalacao"])


# --------------------------------------------------------------------------- #
# A volta nao reposta nada
# --------------------------------------------------------------------------- #

ONTEM = AGORA - timedelta(days=1)


def _volta(data, copia, **opcoes):
    opcoes.setdefault("agora", AGORA)
    copias.preparar(data, _banco(data), copia, **opcoes)
    return copias.aplicar_pendente(data, _banco(data), agora=opcoes["agora"],
                                   log=lambda *_: None, esperas=(0.0,))


def _estado_da(data, pub):
    return consultar(_banco(data), "SELECT status, remote_id FROM publications WHERE id=?", pub)


def test_o_que_ja_saiu_depois_da_copia_continua_publicado(data):
    banco = _banco(data)
    publicar(banco, "p1", "c1", quando=AGORA - timedelta(hours=5))
    publicar(banco, "p2", "c2", quando=AGORA - timedelta(hours=3))
    publicar(banco, "p3", "c3", quando=AGORA + timedelta(hours=3))
    copia = _fazer(data, agora=ONTEM)["caminho"]
    # Depois da copia: p1 saiu; p2 nao; e um post novo (p4) saiu tambem.
    con = sqlite3.connect(banco)
    con.execute("UPDATE publications SET status='published', remote_id='vid1' WHERE id='p1'")
    con.execute("INSERT INTO publication_posts (id, publication_id, posted_at, url, tenant_id) "
                "VALUES ('x1', 'p1', ?, 'https://youtu.be/vid1', ?)", (_hora(AGORA), T))
    con.commit()
    con.close()
    publicar(banco, "p4", "c4", status="published", remoto="vid4", postado=AGORA)

    feito = _volta(data, copia)
    assert feito["ok"]
    assert _estado_da(data, "p1") == [("published", "vid1")]
    assert _estado_da(data, "p2") == [("scheduled", None)]
    assert _estado_da(data, "p3") == [("scheduled", None)]
    assert _estado_da(data, "p4") == [("published", "vid4")]
    assert consultar(banco, "SELECT publication_id, url FROM publication_posts ORDER BY 1") == [
        ("p1", "https://youtu.be/vid1"), ("p4", "https://youtu.be/vid4")]
    conferencia = copias.conferencia(data)
    assert conferencia["levadas"] == 2
    assert [p["id"] for p in conferencia["pendentes"]] == ["p2"]     # so o que ninguem sabe


def test_noutro_computador_todo_post_vencido_vai_para_a_conferencia(data, tmp_path):
    """Sem o banco de antes, o programa nao tem como saber o que saiu."""
    banco = _banco(data)
    publicar(banco, "p1", "c1", quando=AGORA - timedelta(hours=5))
    publicar(banco, "p2", "c2", status="publishing")
    publicar(banco, "p3", "c3", quando=AGORA + timedelta(hours=3))
    publicar(banco, "p4", "c4")                                      # fila manual: sem hora
    copia = _fazer(data, agora=ONTEM)["caminho"]

    novo = tmp_path / "outro"
    novo.mkdir()
    criar_banco(str(novo / "cortes.db"), cortes=(), contas=())
    _volta(str(novo), copia)
    conferencia = copias.conferencia(str(novo))
    assert {p["id"] for p in conferencia["pendentes"]} == {"p1", "p2"}
    assert all(p["tenant_id"] == T for p in conferencia["pendentes"])
    assert conferencia["levadas"] == 0
    assert _estado_da(str(novo), "p2") == [("scheduled", None)]      # ninguem esta subindo


def test_o_agendador_fica_parado_ate_a_pessoa_terminar(data):
    publicar(_banco(data), "p1", "c1", quando=AGORA - timedelta(hours=5))
    copia = _fazer(data, agora=ONTEM)["caminho"]
    assert not copias.em_conferencia(data)
    _volta(data, copia)
    assert copias.em_conferencia(data)
    assert copias.terminar_conferencia(data) is False                # falta decidir o p1
    assert copias.em_conferencia(data)
    copias.resolver(data, ["p1"])
    assert copias.terminar_conferencia(data) is True
    assert not copias.em_conferencia(data)


def test_a_conferencia_existe_mesmo_sem_post_vencido(data):
    """O computador antigo pode estar ligado: os dois postariam a mesma agenda."""
    copia = _fazer(data)["caminho"]
    _volta(data, copia)
    assert copias.em_conferencia(data) and copias.conferencia(data)["pendentes"] == []
    assert copias.terminar_conferencia(data) is True


def test_copia_de_um_banco_antigo_sem_as_tabelas_novas(data, tmp_path):
    """A copia pode ser de meses atras: sem `publication_posts` e com a regra de
    driver daquela epoca. O que nao cabe nela e pulado, sem derrubar a volta."""
    banco = _banco(data)
    antigo = str(tmp_path / "antigo.db")
    con = sqlite3.connect(antigo)
    con.executescript(f"""
        CREATE TABLE tenants (id TEXT PRIMARY KEY);
        CREATE TABLE accounts (id TEXT PRIMARY KEY, tenant_id TEXT);
        CREATE TABLE clips (id TEXT PRIMARY KEY, tenant_id TEXT);
        CREATE TABLE publications (id TEXT PRIMARY KEY, clip_id TEXT, account_id TEXT,
            driver TEXT CHECK (driver IN ('manual','youtube-api')), scheduled_at TEXT,
            status TEXT, tenant_id TEXT);
        INSERT INTO clips VALUES ('c1','{T}'), ('c2','{T}');
        INSERT INTO accounts VALUES ('a1','{T}');
        INSERT INTO publications VALUES ('p1','c1','a1','manual','{_hora(ONTEM)}',
            'scheduled','{T}');
    """)
    con.commit()
    con.close()
    publicar(banco, "p1", "c1", status="published", remoto="v1", postado=AGORA)
    publicar(banco, "p2", "c2", status="published", remoto="v2", postado=AGORA,
             driver="aparelho")
    with pytest.raises(sqlite3.OperationalError):
        # Sem a plataforma da conta nao da para saber de quem e o post: o banco da
        # copia fica como estava, e ele vai para a conferencia. (No motor o
        # `acertar` do `preparar` leva o banco ao schema de hoje antes disto.)
        con = sqlite3.connect(antigo, isolation_level=None)
        try:
            copias_fatos.levar_os_fatos(con, banco)
        finally:
            con.close()
    feito = copias.conciliar(antigo, banco, AGORA)
    assert feito["levadas"] == 0 and feito["leu_o_de_agora"] is False
    assert feito["pendentes"] == [{"id": "p1", "tenant_id": T}]


def test_post_de_um_driver_que_a_copia_nao_conhece_entra_como_feito_a_mao(data, tmp_path):
    """O post aconteceu. A regra daquela versao nao tem o nome de quem o fez, e
    perder o post por causa disso seria posta-lo de novo."""
    banco = _banco(data)
    copia = _fazer(data, agora=ONTEM)["caminho"]
    with zipfile.ZipFile(copia) as z:
        z.extract("banco.db", tmp_path)
    velho = str(tmp_path / "banco.db")
    con = sqlite3.connect(velho)
    sql = con.execute("SELECT sql FROM sqlite_master WHERE name='publications'").fetchone()[0]
    con.execute("DROP TABLE publications")
    con.execute(sql.replace(", 'aparelho', 'aparelho-auto'", ""))
    con.commit()
    con.close()
    publicar(banco, "p1", "c1", status="published", remoto="v1", postado=AGORA, driver="aparelho")
    publicar(banco, "p2", "c2", status="published", remoto="v2", postado=AGORA)
    assert copias.conciliar(velho, banco, AGORA)["levadas"] == 2
    assert consultar(velho, "SELECT id, driver, status FROM publications ORDER BY id") == [
        ("p1", "manual", "published"), ("p2", "manual", "published")]


def test_a_conta_criada_depois_da_copia_que_ja_postou_fica(data):
    """O post precisa de onde ficar: uma linha apontando para uma conta que nao
    existe derrubaria a primeira consulta com as chaves estrangeiras ligadas."""
    banco = _banco(data)
    copia = _fazer(data, agora=ONTEM)["caminho"]
    con = sqlite3.connect(banco)
    con.executemany(
        "INSERT INTO accounts (id, platform, handle, credentials_ref, driver_pref, tenant_id) "
        "VALUES (?, 'tiktok', ?, 'vault://local/tiktok/x', 'auto', ?)",
        [("nova", "x", T), ("sem-post", "y", T)])
    con.commit()
    con.close()
    publicar(banco, "p1", "c1", conta="nova", status="published", remoto="v1", postado=AGORA)
    _volta(data, copia)
    assert _estado_da(data, "p1") == [("published", "v1")]
    # A que nao postou era uma escolha, e as escolhas voltam.
    assert consultar(banco, "SELECT id FROM accounts WHERE platform='tiktok'") == [("nova",)]
    assert consultar(banco, "PRAGMA foreign_key_check") == []
    assert consultar(banco, "PRAGMA integrity_check") == [("ok",)]


def test_banco_de_agora_quebrado_nao_impede_a_volta(data):
    """E um dos motivos de alguem querer voltar."""
    publicar(_banco(data), "p1", "c1", quando=AGORA - timedelta(hours=5))
    copia = _fazer(data, agora=ONTEM)["caminho"]
    escrever(data, "cortes.db", os.urandom(20000))
    antes = copias.guardar_o_de_agora(data, _banco(data), agora=AGORA, tz=BRASILIA)
    assert antes["defeito"] and os.path.exists(
        os.path.join(copias.pasta_das_copias(data), antes["nome"]))
    assert _volta(data, copia)["ok"]
    assert consultar(_banco(data), "SELECT count(*) FROM clips") == [(4,)]
    assert [p["id"] for p in copias.conferencia(data)["pendentes"]] == ["p1"]


def test_o_banco_que_caiu_no_meio_de_uma_escrita_ainda_conta_o_que_sabe(data, tmp_path):
    """O programa morreu escrevendo, e o banco ficou com o diario ao lado. Lido
    so-leitura ele se recusaria, e os posts de hoje iriam para a conferencia."""
    banco = _banco(data)
    copia = _fazer(data, agora=ONTEM)["caminho"]
    publicar(banco, "p1", "c1", status="published", remoto="v1", postado=AGORA)
    caiu = tmp_path / "caiu"
    caiu.mkdir()
    comecou, terminar = threading.Event(), threading.Event()
    linha = threading.Thread(target=_escrita_no_meio, args=(banco, comecou, terminar))
    linha.start()
    assert comecou.wait(10)
    for nome in ("cortes.db", "cortes.db-journal"):
        shutil.copyfile(os.path.join(data, nome), caiu / nome)
    terminar.set()
    linha.join()
    assert os.path.getsize(caiu / "cortes.db-journal") > 1000
    with zipfile.ZipFile(copia) as z:
        z.extract("banco.db", tmp_path)
    feito = copias.conciliar(str(tmp_path / "banco.db"), str(caiu / "cortes.db"), AGORA)
    assert feito["leu_o_de_agora"] and feito["levadas"] == 1


def test_o_post_que_saiu_entre_o_pedido_e_o_boot_nao_sai_de_novo(data):
    """Quem abre o programa pelo codigo fecha e abre a mao, horas depois do
    pedido. A volta tem de saber do que saiu nesse meio-tempo."""
    banco = _banco(data)
    publicar(banco, "p1", "c1", status="scheduled", quando=AGORA + timedelta(hours=3))
    publicar(banco, "p2", "c2", status="scheduled", quando=AGORA + timedelta(hours=6))
    copia = _fazer(data, agora=ONTEM)["caminho"]
    copias.preparar(data, banco, copia, agora=AGORA)
    con = sqlite3.connect(banco)
    con.execute("UPDATE publications SET status='published', remote_id='v1' WHERE id='p1'")
    con.commit()
    con.close()
    amanha = AGORA + timedelta(days=1)
    assert copias.aplicar_pendente(data, banco, agora=amanha, log=lambda *_: None)["ok"]
    assert _estado_da(data, "p1") == [("published", "v1")]
    assert [p["id"] for p in copias.conferencia(data)["pendentes"]] == ["p2"]


def test_antes_de_voltar_fica_uma_copia_do_que_havia(data):
    antes = copias.guardar_o_de_agora(data, _banco(data), agora=AGORA, tz=BRASILIA)
    assert antes == {"nome": "virtu-clips_2026-12-31_14-32-05_restaurar.zip"}


def test_sem_espaco_para_guardar_o_de_agora_nao_se_volta(data, monkeypatch):
    """So o banco QUEBRADO dispensa a copia: por qualquer outro motivo, voltar
    sem ela seria trocar o banco da pessoa sem ter como desfazer."""
    def cheio(*a, **k):
        raise copias.CopiaFalhou("sem_espaco", "")
    monkeypatch.setattr(copias, "fazer", cheio)
    with pytest.raises(copias.CopiaFalhou):
        copias.guardar_o_de_agora(data, _banco(data), agora=AGORA, tz=BRASILIA)
    pasta = os.path.join(data, "backup")
    assert not os.path.isdir(pasta) or os.listdir(pasta) == []


# --------------------------------------------------------------------------- #
# O que volta, alem do banco
# --------------------------------------------------------------------------- #

def test_o_diario_do_banco_antigo_nao_entra_no_novo(data, tmp_path):
    """O programa morreu no meio de uma escrita e deixou o `-journal` ao lado do
    banco. Trocar so o banco faria o SQLite aplicar aquele diario no NOVO, na
    primeira abertura: paginas de um banco em cima de outro."""
    banco = _banco(data)
    copia = _fazer(data)["caminho"]
    copias.preparar(data, banco, copia, agora=AGORA)
    # A queda: o banco e o diario como estavam no disco no meio da escrita.
    comecou, terminar = threading.Event(), threading.Event()
    linha = threading.Thread(target=_escrita_no_meio, args=(banco, comecou, terminar))
    linha.start()
    assert comecou.wait(10)
    for nome in ("cortes.db", "cortes.db-journal"):
        with open(os.path.join(data, nome), "rb") as f:
            (tmp_path / nome).write_bytes(f.read())
    terminar.set()
    linha.join()
    for nome in ("cortes.db", "cortes.db-journal"):
        escrever(data, nome, (tmp_path / nome).read_bytes())
    assert os.path.getsize(banco + "-journal") > 1000

    assert copias.aplicar_pendente(data, banco, agora=AGORA, log=lambda *_: None)["ok"]
    assert not [n for n in os.listdir(data) if n.startswith("cortes.db-")]
    assert consultar(banco, "PRAGMA integrity_check") == [("ok",)]
    assert consultar(banco, "SELECT count(*) FROM clips") == [(4,)]


@pytest.mark.parametrize("entra", [True, False])
def test_o_diario_anda_sempre_com_o_banco_dele(tmp_path, monkeypatch, entra):
    """A troca sozinha: num banco que ninguem consegue abrir, quem leria o
    diario antes (a conciliacao) nao o le."""
    (tmp_path / "area").mkdir()
    banco, novo = str(tmp_path / "cortes.db"), str(tmp_path / "area" / "novo.db")
    for caminho, conteudo in ((banco, "de agora"), (banco + "-journal", "diario"),
                              (novo, "da copia")):
        with open(caminho, "w") as f:
            f.write(conteudo)
    de_verdade = copias._mover

    def _mover(origem, destino):
        if origem == novo and not entra:
            raise PermissionError(13, "em uso")
        return de_verdade(origem, destino)
    monkeypatch.setattr(copias, "_mover", _mover)
    if entra:
        copias._trocar_o_banco(novo, banco, (0,))
        assert not os.path.exists(banco + "-journal")
        # Uma volta que ja aconteceu nao e desfeita por quem arruma a area.
        copias._repor_o_banco(str(tmp_path / "area" / copias.BANCO_DE_ANTES), banco)
    else:
        with pytest.raises(PermissionError):
            copias._trocar_o_banco(novo, banco, (0,))
        with open(banco + "-journal") as f:
            assert f.read() == "diario"
    with open(banco) as f:
        assert f.read() == ("da copia" if entra else "de agora")


def test_o_que_existe_agora_fica_e_so_o_que_falta_vem(data):
    copia = _fazer(data, segredos_extras={"chaves.json": {
        "GEMINI_API_KEY": "a-de-ontem", "GROQ_API_KEY": "groq"}})["caminho"]
    escrever(data, "chaves.json", {"GEMINI_API_KEY": "a-de-hoje", "MISTRAL_API_KEY": "nova"})
    escrever(data, "vault/youtube/canal0.json", {"refresh_token": "o de hoje"})
    os.remove(os.path.join(data, "avisos.json"))
    os.remove(os.path.join(data, "estilos", "e1", "p1-abcdef.png"))
    feito = _volta(data, copia)
    with open(os.path.join(data, "chaves.json"), encoding="utf-8") as f:
        assert json.load(f) == {"GEMINI_API_KEY": "a-de-hoje", "MISTRAL_API_KEY": "nova",
                                "GROQ_API_KEY": "groq"}
    # O TikTok troca o token a cada uso: o de ontem ja nao vale.
    with open(os.path.join(data, "vault", "youtube", "canal0.json"), encoding="utf-8") as f:
        assert json.load(f) == {"refresh_token": "o de hoje"}
    with open(os.path.join(data, "avisos.json"), encoding="utf-8") as f:
        assert json.load(f)["topico"] == "gato-rio-lua-sol-42"
    with open(os.path.join(data, "estilos", "e1", "p1-abcdef.png"), "rb") as f:
        assert f.read() == b"\x89PNG\n\x1a\nimagem\n\x00"
    assert feito["vieram"] == 3 and feito["falharam"] == 0


@pytest.mark.skipif(os.name == "nt", reason="permissao POSIX")
def test_os_segredos_voltam_so_para_o_dono(data, tmp_path):
    copia = _fazer(data)["caminho"]
    novo = tmp_path / "outro"
    novo.mkdir()
    _volta(str(novo), copia)
    for rel in ("chaves.json", "vault/youtube/canal0.json"):
        assert stat.S_IMODE(os.stat(novo / rel).st_mode) == 0o600


def test_quem_volta_passa_a_ser_aquela_instalacao(data, tmp_path):
    """E o que faz as copias do segundo lugar continuarem na mesma pasta depois
    de formatar o computador."""
    copia = _fazer(data)["caminho"]
    velha = copias.instalacao(data)
    novo = tmp_path / "outro"
    novo.mkdir()
    assert copias.instalacao(str(novo)) != velha
    _volta(str(novo), copia)
    assert copias.instalacao(str(novo)) == velha


def test_a_copia_de_outro_computador_nao_e_a_daqui(data, tmp_path):
    """O banco daqui conhece o que ESTE computador postou depois da copia, e nao o
    que o outro postou: e a diferenca entre "ja anotado" e "olhe cada conta"."""
    de_la = _fazer(data)["caminho"]
    novo = str(tmp_path / "outro")
    os.makedirs(novo)
    shutil.copyfile(_banco(data), _banco(novo))
    antes = _fazer(novo)["caminho"]
    meu, do_outro = copias.instalacao(novo), copias.instalacao(data)
    _volta(novo, de_la)
    conferencia = copias.conferencia(novo)
    assert conferencia["leu_o_de_agora"] and conferencia["de_outra"]
    assert copias.daqui(novo) == {meu, do_outro}
    # Sem terminar a conferencia, a duvida continua: na mesma copia de novo, e na que
    # foi feita aqui no meio, que carrega a agenda do outro.
    for copia in (de_la, _fazer(novo, agora=AGORA + timedelta(hours=1))["caminho"]):
        _volta(novo, copia, agora=AGORA + timedelta(hours=2))
        assert copias.conferencia(novo)["de_outra"] is True
    # Desfazer e voltar para a agenda DESTE computador -- e nao responde pela outra.
    _volta(novo, antes, agora=AGORA + timedelta(hours=2))
    assert copias.conferencia(novo)["de_outra"] is False
    assert copias.instalacao(novo) == meu and copias.daqui(novo) == {meu, do_outro}
    assert copias.terminar_conferencia(novo)
    _volta(novo, de_la, agora=AGORA + timedelta(hours=2))
    assert copias.conferencia(novo)["de_outra"] is True
    # Conferida, dali em diante as dela sao daqui.
    assert copias.terminar_conferencia(novo) and copias.em_duvida(novo) == {}
    _volta(novo, de_la, agora=AGORA + timedelta(hours=2))
    assert copias.conferencia(novo)["de_outra"] is False


def test_trocar_de_copia_antes_de_responder_nao_responde_nada(data, tmp_path, monkeypatch):
    """O computador novo: volta para a copia de hoje, olha a lista, e troca pela de
    ontem, que nem conhece aquele post. Ele pode ter saido -- a pergunta continua, com
    o aviso de que o programa nao tem como saber."""
    ontem = _fazer(data, agora=ONTEM)["caminho"]
    publicar(_banco(data), "p1", "c1", quando=AGORA - timedelta(hours=2))
    publicar(_banco(data), "p2", "c2", quando=AGORA + timedelta(hours=2))
    hoje = _fazer(data, agora=AGORA - timedelta(hours=3))["caminho"]
    novo = str(tmp_path / "novo")
    os.makedirs(novo)

    def pergunta():
        c = copias.conferencia(novo)
        assert c["de_outra"] is True
        return [p["id"] for p in c["pendentes"]]
    _volta(novo, hoje)
    assert pergunta() == ["p1"]
    # A luz cai antes da troca: a segunda tentativa ainda lembra da pergunta.
    copias.preparar(novo, _banco(novo), ontem, agora=AGORA)

    class LuzCaiu(BaseException):
        pass

    def cai(*a, **k):
        raise LuzCaiu
    monkeypatch.setattr(copias, "_trocar_o_banco", cai)
    with pytest.raises(LuzCaiu):
        copias.aplicar_pendente(novo, _banco(novo), agora=AGORA, log=lambda *_: None)
    monkeypatch.undo()
    assert copias.aplicar_pendente(novo, _banco(novo), agora=AGORA, log=lambda *_: None)["ok"]
    assert pergunta() == ["p1"]
    # O p2 era so uma escolha, e a hora dele nao passou: nao veio.
    assert _estado_da(novo, "p1") == [("scheduled", None)] and _estado_da(novo, "p2") == []
    _volta(novo, ontem)
    assert pergunta() == ["p1"]

    # Respondida, ninguem pergunta de novo.
    con = sqlite3.connect(_banco(novo))
    con.execute("UPDATE publications SET status='published' WHERE id='p1'")
    con.commit()
    con.close()
    copias.resolver(novo, ["p1"])
    assert copias.terminar_conferencia(novo)
    _volta(novo, ontem)
    c = copias.conferencia(novo)
    assert c["pendentes"] == [] and c["de_outra"] is False and c["leu_o_de_agora"] is True
    assert _estado_da(novo, "p1") == [("published", None)]


def test_desfazer_nao_traz_as_perguntas_da_copia_que_nao_se_quis(data, tmp_path):
    """Escolheu a copia errada, viu a lista dela e desfez. A agenda que volta e a daqui:
    a conferencia nao pergunta pelos posts da outra, nem eles entram na fila."""
    novo = str(tmp_path / "novo")
    os.makedirs(novo)
    shutil.copyfile(_banco(data), _banco(novo))     # as mesmas contas e projetos
    publicar(_banco(data), "do-outro", "c1", quando=AGORA - timedelta(hours=2))
    publicar(_banco(novo), "daqui", "c2", quando=AGORA + timedelta(hours=2))
    errada = _fazer(data, agora=ONTEM)["caminho"]
    antes = _fazer(novo, motivo="restaurar", agora=AGORA - timedelta(minutes=1))["caminho"]
    _volta(novo, errada, antes=os.path.basename(antes))
    assert [p["id"] for p in copias.conferencia(novo)["pendentes"]] == ["do-outro"]
    _volta(novo, antes, agora=AGORA + timedelta(minutes=5))
    c = copias.conferencia(novo)
    assert c["pendentes"] == [] and c["de_outra"] is False
    assert consultar(_banco(novo), "SELECT id, status FROM publications") == [
        ("daqui", "scheduled")]


def test_o_banco_que_nao_abriu_continua_sem_saber_na_copia_seguinte(data):
    """Este computador, com o banco quebrado: o que ele postou depois da copia ninguem
    sabe, e a segunda copia le um banco bom que tambem nao sabe."""
    copia = _fazer(data, agora=ONTEM)["caminho"]
    with open(_banco(data), "wb") as f:
        f.write(b"isto nao e um banco" * 400)
    _volta(data, copia)
    c = copias.conferencia(data)
    assert c["leu_o_de_agora"] is False and c["de_outra"] is False
    _volta(data, copia)
    c = copias.conferencia(data)
    assert c["leu_o_de_agora"] is False and c["de_outra"] is False
    assert copias.terminar_conferencia(data)
    _volta(data, copia)
    assert copias.conferencia(data)["leu_o_de_agora"] is True


@pytest.mark.parametrize("torto", [None, 7, [], {"x": "outra"}, {"desde-2026-12-31-7f3a": 7}])
def test_a_duvida_torta_no_disco_nao_atrapalha(data, torto):
    copias.gravar_config(data, {**copias.ler_config(data), "em_duvida": torto})
    assert copias.em_duvida(data) == {}
    _volta(data, _fazer(data)["caminho"])
    assert copias.conferencia(data)["de_outra"] is False
    assert copias.terminar_conferencia(data) and not copias.ler_config(data).get("em_duvida")


@pytest.mark.parametrize("cfg", [{}, {"instalacao": 7, "ja_foi": "desde-2026-12-31-7f3a"},
                                 {"ja_foi": 7}, {"ja_foi": [None, "../x"]}])
def test_uma_configuracao_estragada_nao_conhece_copia_nenhuma(data, cfg):
    """Na duvida a pessoa e avisada: calar e que faria um corte sair duas vezes."""
    copias.gravar_config(data, cfg)
    assert copias.daqui(data) == set()


def test_a_volta_e_repetivel_se_a_luz_cair_no_meio(data, monkeypatch):
    copia = _fazer(data)["caminho"]
    con = sqlite3.connect(_banco(data))
    con.execute("DELETE FROM channels")
    con.commit()
    con.close()
    copias.preparar(data, _banco(data), copia, agora=AGORA)

    class LuzCaiu(BaseException):
        pass

    def cai(*a, **k):
        raise LuzCaiu
    monkeypatch.setattr(copias, "_voltar_arquivos", cai)
    with pytest.raises(LuzCaiu):
        copias.aplicar_pendente(data, _banco(data), agora=AGORA, log=lambda *_: None)
    assert copias.em_conferencia(data)           # o banco ja trocou: nada pode ser postado
    monkeypatch.undo()
    feito = copias.aplicar_pendente(data, _banco(data), agora=AGORA, log=lambda *_: None)
    assert feito["ok"] and copias.pendente(data) is None
    assert consultar(_banco(data), "SELECT name FROM channels") == [("Gatos",)]
    assert copias.aplicar_pendente(data, _banco(data), agora=AGORA) is None  # uma vez so


def test_a_luz_caiu_tres_vezes_depois_da_troca(data, monkeypatch):
    """O banco ja e o da copia. Dizer "nada mudou" seria mentira, e desfazer a
    troca levaria o que a pessoa fez entre um boot e outro."""
    copia = _fazer(data)["caminho"]
    con = sqlite3.connect(_banco(data))
    con.execute("DELETE FROM channels")
    con.commit()
    con.close()
    copias.preparar(data, _banco(data), copia, agora=AGORA)

    class LuzCaiu(BaseException):
        pass

    def cai(*a, **k):
        raise LuzCaiu
    monkeypatch.setattr(copias, "_voltar_arquivos", cai)
    for _ in range(copias.TENTATIVAS_DE_APLICAR):
        with pytest.raises(LuzCaiu):
            copias.aplicar_pendente(data, _banco(data), agora=AGORA, log=lambda *_: None)
    recados = []
    feito = copias.aplicar_pendente(data, _banco(data), agora=AGORA, log=recados.append)
    assert feito["ok"] and copias.pendente(data) is None and copias.em_conferencia(data)
    assert consultar(_banco(data), "SELECT name FROM channels") == [("Gatos",)]
    assert copias.ler_estado(data)["restauracao"]["ok"] is True
    assert "nao veio inteiro" in recados[0] and "Nada mudou" not in "".join(recados)


def test_disco_cheio_depois_da_troca_nao_solta_a_conferencia(data, monkeypatch):
    """O banco ja e o de ontem. Dizer "nao deu, o de antes continua valendo" e
    apagar a conferencia deixaria o agendador postar tudo de novo."""
    publicar(_banco(data), "p1", "c1", status="scheduled", quando=AGORA - timedelta(hours=1))
    copia = _fazer(data, agora=ONTEM)["caminho"]
    copias.preparar(data, _banco(data), copia, agora=AGORA)

    def cheio(*a, **k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(copias, "gravar_config", cheio)
    recados = []
    feito = copias.aplicar_pendente(data, _banco(data), agora=AGORA, log=recados.append)
    assert feito["ok"] and copias.pendente(data) is None
    assert [p["id"] for p in copias.conferencia(data)["pendentes"]] == ["p1"]
    assert "nao veio inteiro" in recados[0] and "continua valendo" not in "".join(recados)


def test_volta_que_falha_nao_estraga_a_conferencia_que_estava_aberta(data, monkeypatch):
    """Voltou, viu que era a copia errada, pediu outra, e o banco estava preso:
    a lista de conferir continua sendo a do banco que esta valendo."""
    publicar(_banco(data), "p1", "c1", status="scheduled", quando=AGORA - timedelta(hours=1))
    _volta(data, _fazer(data, agora=ONTEM)["caminho"])
    aberta = copias.conferencia(data)
    assert [p["id"] for p in aberta["pendentes"]] == ["p1"]
    escrever_vazio = sqlite3.connect(_banco(data))
    escrever_vazio.execute("DELETE FROM publications")
    escrever_vazio.commit()
    escrever_vazio.close()
    outra = _fazer(data, agora=ONTEM + timedelta(hours=1))["caminho"]
    copias.preparar(data, _banco(data), outra, agora=AGORA + timedelta(minutes=5))
    monkeypatch.setattr(copias, "_trocar_o_banco", lambda *a: (_ for _ in ()).throw(
        PermissionError(13, "em uso")))
    assert not copias.aplicar_pendente(data, _banco(data), agora=AGORA, log=lambda *_: None)["ok"]
    assert copias.conferencia(data) == aberta


@pytest.mark.parametrize("quedas", [1, copias.TENTATIVAS_DE_APLICAR])
def test_a_luz_e_depois_a_falha_nao_levam_a_conferencia_aberta(data, monkeypatch, quedas):
    """A lista aberta e a do banco que esta valendo, e e ela que segura os posts dele. A
    segunda volta escreve a dela antes de trocar o banco: a luz cai ali, e no boot
    seguinte ela desiste. Sem a primeira de volta, o agendador postaria o que ela ainda
    pergunta."""
    publicar(_banco(data), "p1", "c1", quando=AGORA - timedelta(hours=2))
    _volta(data, _fazer(data, agora=ONTEM)["caminho"])
    aberta = copias.conferencia(data)
    assert [p["id"] for p in aberta["pendentes"]] == ["p1"]
    outra = _fazer(data, agora=AGORA + timedelta(hours=1))["caminho"]
    copias.preparar(data, _banco(data), outra, agora=AGORA + timedelta(hours=2))

    class LuzCaiu(BaseException):
        pass

    def falha(erro):
        def _trocar(*a):
            raise erro
        return _trocar
    monkeypatch.setattr(copias, "_trocar_o_banco", falha(LuzCaiu()))
    for _ in range(quedas):
        with pytest.raises(LuzCaiu):
            copias.aplicar_pendente(data, _banco(data), agora=AGORA, log=lambda *_: None)
    assert copias.conferencia(data)["copia"]["nome"] == os.path.basename(outra)
    monkeypatch.setattr(copias, "_trocar_o_banco", falha(PermissionError(13, "em uso")))
    assert not copias.aplicar_pendente(data, _banco(data), agora=AGORA,
                                       log=lambda *_: None)["ok"]
    assert copias.conferencia(data) == aberta


def test_o_banco_que_ja_trocou_nunca_fica_sem_a_conferencia(data, monkeypatch):
    """A troca aconteceu, o banco da copia ficou preso na area (um antivirus) e a luz
    caiu. No boot seguinte ele continua preso: achar que a volta nao entrou apagaria a
    conferencia, e a agenda da copia sairia toda."""
    publicar(_banco(data), "p1", "c1", quando=AGORA - timedelta(hours=1))
    con = sqlite3.connect(_banco(data))
    copia = _fazer(data, agora=ONTEM)["caminho"]
    con.execute("UPDATE channels SET name='Depois da copia'")
    con.commit()
    con.close()
    copias.preparar(data, _banco(data), copia, agora=AGORA)

    class LuzCaiu(BaseException):
        pass

    def cai(*a, **k):
        raise LuzCaiu

    def preso(*a, **k):
        raise PermissionError(13, "em uso")
    apagar = copias._apagar
    monkeypatch.setattr(copias, "_apagar", lambda c: None if str(c).endswith(
        copias.BANCO_NO_ZIP) else apagar(c))
    with monkeypatch.context() as m:
        m.setattr(copias, "_voltar_arquivos", cai)
        with pytest.raises(LuzCaiu):
            copias.aplicar_pendente(data, _banco(data), agora=AGORA, log=lambda *_: None)
    monkeypatch.setattr(copias.shutil, "copyfile", preso)
    feito = copias.aplicar_pendente(data, _banco(data), agora=AGORA, log=lambda *_: None)
    assert consultar(_banco(data), "SELECT name FROM channels") == [("Gatos",)]
    assert feito["ok"] and copias.pendente(data) is None
    assert [p["id"] for p in copias.conferencia(data)["pendentes"]] == ["p1"]


def test_a_luz_cai_entre_tirar_um_banco_e_por_o_outro(data, monkeypatch):
    """A janela e de milesimos, e e a unica em que nao ha banco no lugar. No boot
    seguinte o de agora volta ANTES de tudo: e ele que sabe o que ja foi postado."""
    banco = _banco(data)
    publicar(banco, "p1", "c1", status="scheduled", quando=AGORA - timedelta(hours=1))
    copia = _fazer(data, agora=ONTEM)["caminho"]
    con = sqlite3.connect(banco)
    con.execute("UPDATE publications SET status='published', remote_id='v1' WHERE id='p1'")
    con.commit()
    con.close()
    copias.preparar(data, banco, copia, agora=AGORA)
    de_verdade = copias._mover

    class LuzCaiu(BaseException):
        pass

    def cai(origem, destino):
        if destino == banco:
            raise LuzCaiu
        return de_verdade(origem, destino)
    monkeypatch.setattr(copias, "_mover", cai)
    with pytest.raises(LuzCaiu):
        copias.aplicar_pendente(data, banco, agora=AGORA, log=lambda *_: None)
    assert not os.path.exists(banco)
    monkeypatch.setattr(copias, "_mover", de_verdade)
    assert copias.aplicar_pendente(data, banco, agora=AGORA, log=lambda *_: None)["ok"]
    assert _estado_da(data, "p1") == [("published", "v1")]
    conferencia = copias.conferencia(data)
    assert conferencia["leu_o_de_agora"] and conferencia["pendentes"] == []


def test_a_conferencia_de_uma_volta_que_nunca_entrou_nao_fica(data, monkeypatch):
    """A luz caiu com a conferencia ja escrita e o banco ainda por trocar; no boot
    seguinte o banco estava preso. Continua valendo o de antes, e ele nao tem nada
    a conferir: a conferencia esquecida ali pararia o agendador para sempre."""
    copias.preparar(data, _banco(data), _fazer(data)["caminho"], agora=AGORA)

    class LuzCaiu(BaseException):
        pass

    def falha(erro):
        def _trocar(*a):
            raise erro
        return _trocar
    monkeypatch.setattr(copias, "_trocar_o_banco", falha(LuzCaiu()))
    with pytest.raises(LuzCaiu):
        copias.aplicar_pendente(data, _banco(data), agora=AGORA, log=lambda *_: None)
    assert copias.em_conferencia(data)
    monkeypatch.setattr(copias, "_trocar_o_banco", falha(PermissionError(13, "em uso")))
    assert not copias.aplicar_pendente(data, _banco(data), agora=AGORA,
                                       log=lambda *_: None)["ok"]
    assert not copias.em_conferencia(data)


def test_quem_trocou_para_um_banco_externo_no_meio_do_caminho(data):
    copias.preparar(data, _banco(data), _fazer(data)["caminho"], agora=AGORA)
    feito = copias.aplicar_pendente(data, None, agora=AGORA, log=lambda *_: None)
    assert feito["ok"] is False and "banco externo" in feito["erro"]
    assert copias.pendente(data) is None and not copias.em_conferencia(data)


def test_banco_preso_por_outro_programa_fica_como_estava(data, monkeypatch):
    """No Windows, um arquivo aberto nao troca. O motor sobe com o banco de
    antes, sem conferencia nenhuma, e a volta acaba ali."""
    copia = _fazer(data)["caminho"]
    con = sqlite3.connect(_banco(data))
    con.execute("UPDATE channels SET name='Gatos de hoje'")
    con.commit()
    con.close()
    copias.preparar(data, _banco(data), copia, agora=AGORA)
    de_verdade = copias._mover
    tentou = []

    def preso(origem, destino):
        if destino == _banco(data) and origem.endswith("banco-que-volta.db"):
            tentou.append(1)
            raise PermissionError(13, "em uso")
        return de_verdade(origem, destino)
    monkeypatch.setattr(copias, "_mover", preso)
    recados = []
    feito = copias.aplicar_pendente(data, _banco(data), agora=AGORA, log=recados.append,
                                    esperas=(0.0, 0.0, 0.0))
    assert feito["ok"] is False and len(tentou) == 3
    assert consultar(_banco(data), "SELECT name FROM channels") == [("Gatos de hoje",)]
    assert not copias.em_conferencia(data)
    assert copias.ler_estado(data)["restauracao"]["ok"] is False
    assert "Nada mudou" in recados[-1]


def test_a_volta_que_falhou_nao_acontece_sozinha_no_dia_seguinte(data, monkeypatch):
    """A pessoa viu "nao deu" e trabalhou o dia inteiro. O boot de amanha nao
    pode trocar o banco dela pela copia de anteontem."""
    copia = _fazer(data)["caminho"]
    copias.preparar(data, _banco(data), copia, agora=AGORA)
    monkeypatch.setattr(copias, "_trocar_o_banco", lambda *a: (_ for _ in ()).throw(
        PermissionError(13, "em uso")))
    assert not copias.aplicar_pendente(data, _banco(data), agora=AGORA, log=lambda *_: None)["ok"]
    monkeypatch.undo()
    con = sqlite3.connect(_banco(data))
    con.execute("UPDATE channels SET name='O trabalho do dia'")
    con.commit()
    con.close()
    amanha = AGORA + timedelta(days=1)
    assert copias.aplicar_pendente(data, _banco(data), agora=amanha) is None
    assert consultar(_banco(data), "SELECT name FROM channels") == [("O trabalho do dia",)]


def test_volta_que_derruba_o_motor_nao_o_impede_de_abrir_para_sempre(data, monkeypatch):
    copia = _fazer(data)["caminho"]
    copias.preparar(data, _banco(data), copia, agora=AGORA)

    class Morto(BaseException):
        pass

    def morre(*a, **k):
        raise Morto
    monkeypatch.setattr(copias, "conciliar", morre)
    for _ in range(copias.TENTATIVAS_DE_APLICAR):
        with pytest.raises(Morto):
            copias.aplicar_pendente(data, _banco(data), agora=AGORA, log=lambda *_: None)
    feito = copias.aplicar_pendente(data, _banco(data), agora=AGORA, log=lambda *_: None)
    assert feito["ok"] is False and copias.pendente(data) is None
    assert consultar(_banco(data), "SELECT name FROM channels") == [("Gatos",)]


@pytest.mark.parametrize("voltou", [True, False])
def test_o_banco_de_agora_nunca_some_com_a_area(data, monkeypatch, voltou):
    """O disco falha na hora de por o novo E na hora de devolver o velho: a area
    guarda a unica copia do banco de agora, e ela nao pode ser apagada."""
    banco = _banco(data)
    copia = _fazer(data)["caminho"]
    con = sqlite3.connect(banco)
    con.execute("UPDATE channels SET name='Gatos de hoje'")
    con.commit()
    con.close()
    copias.preparar(data, banco, copia, agora=AGORA)
    de_verdade, recusas = copias._mover, []

    def disco_ruim(origem, destino):
        # Falha a troca inteira; a devolucao, uma vez ou sempre.
        if destino == banco and (not voltou or len(recusas) < 2):
            recusas.append(1)
            raise OSError(5, "Input/output error")
        return de_verdade(origem, destino)
    monkeypatch.setattr(copias, "_mover", disco_ruim)
    assert not copias.aplicar_pendente(data, banco, agora=AGORA, log=lambda *_: None,
                                       esperas=(0.0,))["ok"]
    if voltou:
        guardado = banco
    else:
        assert not os.path.exists(banco)
        [nome] = [n for n in os.listdir(os.path.join(data, "backup"))
                  if n.startswith("banco-de-antes-")]
        guardado = os.path.join(data, "backup", nome)
    assert consultar(guardado, "SELECT name FROM channels") == [("Gatos de hoje",)]


def test_a_chave_que_ja_esta_no_env_nao_volta_por_cima_dele(data):
    """A copia guarda as chaves que o motor TINHA, inclusive as do .env. Se
    voltassem para o chaves.json, passariam a valer por cima do .env -- e a
    proxima edicao dele nao teria efeito nenhum."""
    chaves = {"GROQ_API_KEY": "a-do-env", "GEMINI_API_KEY": "colada"}
    copia = _fazer(data, segredos_extras={"chaves.json": chaves})["caminho"]
    os.remove(os.path.join(data, "chaves.json"))
    copias.preparar(data, _banco(data), copia, agora=AGORA)
    copias.aplicar_pendente(data, _banco(data), agora=AGORA, log=lambda *_: None,
                            dispensar={"chaves.json": {"GROQ_API_KEY"}})
    with open(os.path.join(data, "chaves.json"), encoding="utf-8") as f:
        assert json.load(f) == {"GEMINI_API_KEY": "colada"}


def test_banco_trancado_por_outro_programa_nao_prende_a_copia_para_sempre(data):
    """O `backup` do sqlite3 espera um banco trancado sem prazo nenhum: um
    programa parado no meio de uma escrita prenderia o boot do motor."""
    dono = sqlite3.connect(_banco(data), isolation_level=None)
    dono.execute("BEGIN EXCLUSIVE")
    try:
        comeco = time.monotonic()
        with pytest.raises(copias.CopiaFalhou) as e:
            copias.fotografar_banco(_banco(data), os.path.join(data, "foto.db"), prazo=0.2)
        assert e.value.codigo == "gravar"        # trancado e passageiro, e nao defeito
        assert time.monotonic() - comeco < 20
    finally:
        dono.execute("ROLLBACK")
        dono.close()


def test_preparo_que_nao_terminou_e_ignorado_no_boot(data):
    escrever(data, "backup/.restaurar/banco.db", b"metade")
    antes = consultar(_banco(data), "SELECT count(*) FROM clips")
    assert copias.aplicar_pendente(data, _banco(data), log=lambda *_: None) is None
    assert not os.path.exists(os.path.join(data, "backup", ".restaurar"))
    assert consultar(_banco(data), "SELECT count(*) FROM clips") == antes


def test_copia_sem_banco_nao_volta(data):
    sem = copias.fazer(data, None, agora=AGORA, tz=BRASILIA)["caminho"]
    with pytest.raises(copias.CopiaInvalida) as e:
        copias.preparar(data, _banco(data), sem)
    assert e.value.codigo == "sem_banco"
    with pytest.raises(copias.CopiaInvalida) as e:
        copias.preparar(data, None, _fazer(data)["caminho"])
    assert e.value.codigo == "banco_externo"
    assert copias.pendente(data) is None


def test_preparar_recusa_o_que_o_conferir_recusa(data):
    copia = _fazer(data, versao="700")["caminho"]
    with pytest.raises(copias.CopiaInvalida) as e:
        copias.preparar(data, _banco(data), copia, versao_atual="699")
    assert e.value.codigo == "versao_nova" and copias.pendente(data) is None


def test_preparo_que_falha_no_meio_nao_deixa_nada(data, monkeypatch):
    copia = _fazer(data)["caminho"]

    def cheio(*a, **k):
        raise OSError(28, "No space left on device")
    with pytest.raises(copias.CopiaFalhou) as e:
        copias.preparar(data, _banco(data), copia, acertar=cheio)
    assert e.value.codigo == "sem_espaco"
    assert not os.path.exists(os.path.join(data, "backup", ".restaurar"))


def test_preparar_nao_mexe_no_que_vale(data):
    publicar(_banco(data), "p1", "c1", quando=AGORA - timedelta(hours=5))
    copia = _fazer(data)["caminho"]
    with open(_banco(data), "rb") as f:
        antes = f.read()
    copias.preparar(data, _banco(data), copia, agora=AGORA)
    with open(_banco(data), "rb") as f:
        assert f.read() == antes
    assert not copias.em_conferencia(data)
    copias.desistir(data)
    assert copias.pendente(data) is None


@pytest.mark.parametrize("modulo,nosso", [("copias.py", {"copias_fatos"}),
                                          ("copias_fatos.py", set())])
def test_so_a_stdlib(modulo, nosso):
    """O boot aplica a volta antes de tudo, e o CI confere a copia sem o motor."""
    import ast
    with open(os.path.join(REPO, modulo), encoding="utf-8") as f:
        arvore = ast.parse(f.read())
    nomes = {n.split(".")[0] for no in ast.walk(arvore) for n in (
        [a.name for a in no.names] if isinstance(no, ast.Import)
        else [no.module or ""] if isinstance(no, ast.ImportFrom) else [])}
    assert nomes <= set(sys.stdlib_module_names) | {"__future__"} | nosso
