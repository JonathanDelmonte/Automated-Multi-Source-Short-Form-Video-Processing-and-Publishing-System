"""Os avisos no celular (7.11): o canal (ntfy), o historico e o vigia.

Nada aqui fala com o ntfy de verdade: `publicar` e `cancelar` sao trocados por
funcoes que anotam o pedido e respondem o que o teste quer. A forma do pedido
(o JSON na raiz do servidor, `sequence_id`, `delay` em Unix) foi conferida na
documentacao do ntfy e contra o ntfy.sh em 7-dez-2026.
"""
import ast
import json
import os
import stat
import sys
import threading
import time
from datetime import datetime, timedelta, timezone

import pytest

import avisos

T = "00000000-0000-0000-0000-000000000001"
OUTRO = "11111111-2222-3333-4444-555555555555"
AGORA = datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc)
TOPICO = "virtu-gato-ponte-azul-mel-42"


@pytest.fixture(autouse=True)
def isolado(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("AVISOS_POR_DIA", raising=False)
    avisos._fila.clear()
    yield tmp_path
    avisos._fila.clear()


class Ntfy:
    """Um ntfy de mentira: anota os pedidos e responde o que mandarem."""

    def __init__(self, respostas=None):
        self.publicados = []
        self.cancelados = []
        self.respostas = list(respostas or [])

    def publicar(self, servidor, corpo, token=None):
        self.publicados.append({"servidor": servidor, "corpo": corpo, "token": token})
        return self.respostas.pop(0) if self.respostas else (200, '{"id":"x"}')

    def cancelar(self, servidor, topico, sequencia, token=None):
        self.cancelados.append((servidor, topico, sequencia))
        return (200, '{"event":"message_delete"}')


def ligar(**mudancas):
    return avisos.guardar(T, {"topico": TOPICO, "ligado": True, **mudancas}, agora=AGORA)


# --------------------------------------------------------------------------- #
# Validacao e configuracao
# --------------------------------------------------------------------------- #

def test_o_modulo_nao_importa_rede_no_topo():
    """Stdlib pura: o httpx so entra dentro de `_publicar` e `_cancelar`."""
    arvore = ast.parse(open(avisos.__file__, encoding="utf-8").read())
    for no in arvore.body:
        if isinstance(no, (ast.Import, ast.ImportFrom)):
            nomes = [a.name for a in no.names] if isinstance(no, ast.Import) else [no.module]
            for nome in nomes:
                raiz = (nome or "").split(".")[0]
                assert raiz in sys.stdlib_module_names or raiz == "__future__", nome


@pytest.mark.parametrize("valor,esperado", [
    (None, "https://ntfy.sh"),
    ("", "https://ntfy.sh"),
    ("  ", "https://ntfy.sh"),
    ("https://ntfy.sh/", "https://ntfy.sh"),
    ("http://192.168.0.10:8080", "http://192.168.0.10:8080"),
    ("https://avisos.minhacasa.net/ntfy", "https://avisos.minhacasa.net/ntfy"),
])
def test_servidor_aceito(valor, esperado):
    assert avisos.validar_servidor(valor) == esperado


@pytest.mark.parametrize("valor", [
    "ftp://ntfy.sh", "ntfy.sh", "https://user:senha@ntfy.sh", "https://ntfy.sh/?x=1",
    "https://ntfy.sh/#a", "https://nt fy.sh", "https://" + "a" * 200 + ".com", 42,
])
def test_servidor_recusado(valor):
    with pytest.raises(avisos.AvisosInvalidos) as e:
        avisos.validar_servidor(valor)
    assert e.value.codigo == "servidor"


def test_topico_curto_e_recusado_com_codigo_proprio():
    with pytest.raises(avisos.AvisosInvalidos) as e:
        avisos.validar_topico("joao")
    assert e.value.codigo == "topico_curto"
    for ruim in ("com espaco no meio", "acento-é-aqui-x", "barra/no/meio-xx", "a" * 65, None):
        with pytest.raises(avisos.AvisosInvalidos) as e:
            avisos.validar_topico(ruim)
        assert e.value.codigo == "topico"


def test_o_sorteado_e_valido_e_feito_de_palavras_faceis():
    assert len(avisos.PALAVRAS) == 256
    assert len(set(avisos.PALAVRAS)) == 256
    for palavra in avisos.PALAVRAS:
        assert palavra.isascii() and palavra.isalpha() and palavra.islower(), palavra
        assert 3 <= len(palavra) <= 7, palavra
    vistos = set()
    for _ in range(50):
        topico = avisos.sortear_topico()
        assert avisos.validar_topico(topico) == topico
        assert topico.startswith("virtu-")
        partes = topico.split("-")
        assert len(partes) == 6 and all(p in avisos.PALAVRAS for p in partes[1:5])
        assert partes[5].isdigit() and len(partes[5]) == 2
        vistos.add(topico)
    assert len(vistos) > 45


def test_padroes_sem_nada_gravado():
    cfg = avisos.config(T)
    assert cfg["ligado"] is False and cfg["topico"] is None
    assert cfg["servidor"] == "https://ntfy.sh"
    assert set(cfg["eventos"]) == {t.id for t in avisos.TIPOS}
    assert all(cfg["eventos"].values())


def test_ligar_sem_topico_e_recusado_e_nada_e_gravado(isolado):
    with pytest.raises(avisos.AvisosInvalidos) as e:
        avisos.guardar(T, {"ligado": True})
    assert e.value.codigo == "topico"
    assert not os.path.exists(os.path.join(isolado, "avisos.json"))


def test_evento_desconhecido_e_recusado_sem_gravar():
    ligar()
    with pytest.raises(avisos.AvisosInvalidos) as e:
        avisos.guardar(T, {"eventos": {"postou": False, "inventado": True}})
    assert e.value.codigo == "evento"
    assert avisos.config(T)["eventos"]["postou"] is True


def test_o_token_nunca_volta_a_tela_e_o_arquivo_e_privado(isolado):
    token = "tk_abcdefghijklmnopqrstuvwxyz1234"
    ligar(token=token)
    assert avisos.config(T)["token"] == token
    publico = avisos.publico(avisos.config(T))
    assert token not in json.dumps(publico)
    assert publico["token"] == {"tem": True, "final": "1234"}
    tela = avisos.para_a_tela(T, agora=AGORA)
    assert token not in json.dumps(tela)
    if os.name == "posix":
        modo = stat.S_IMODE(os.stat(os.path.join(isolado, "avisos.json")).st_mode)
        assert modo == 0o600
    # None mantem, "" tira.
    avisos.guardar(T, {"token": None})
    assert avisos.config(T)["token"] == token
    avisos.guardar(T, {"token": ""})
    assert avisos.config(T)["token"] is None


def test_cada_tenant_tem_a_sua_configuracao():
    ligar()
    assert avisos.config(OUTRO)["ligado"] is False
    assert avisos.config(OUTRO)["topico"] is None


# --------------------------------------------------------------------------- #
# Avisar: o historico e a fila
# --------------------------------------------------------------------------- #

def test_o_historico_guarda_mesmo_desligado_e_a_fila_nao():
    aviso = avisos.avisar(T, "falhou", "Corte 3 não saiu", "TikTok @canal", agora=AGORA)
    assert aviso["tipo"] == "falhou"
    assert [a["id"] for a in avisos.recentes(T)] == [aviso["id"]]
    assert avisos._fila == {}


def test_ligado_poe_na_fila_so_o_que_esta_marcado():
    ligar(eventos={"postou": False})
    avisos.avisar(T, "postou", "Saiu", agora=AGORA)
    avisos.avisar(T, "falhou", "Não saiu", agora=AGORA)
    assert [i["tipo"] for i in avisos._fila[T]] == ["falhou"]
    assert len(avisos.recentes(T)) == 2


def test_tipo_desconhecido_nao_e_aviso():
    assert avisos.avisar(T, "inventado", "x", agora=AGORA) is None
    assert avisos.recentes(T) == []


def test_o_mesmo_aviso_nao_se_repete_dentro_do_intervalo():
    ligar()
    h = timedelta(hours=12)
    assert avisos.avisar(T, "conexao", "A", chave="conexao:1", intervalo=h, agora=AGORA)
    assert avisos.avisar(T, "conexao", "A", chave="conexao:1", intervalo=h,
                         agora=AGORA + timedelta(hours=1)) is None
    assert avisos.avisar(T, "conexao", "B", chave="conexao:2", intervalo=h, agora=AGORA)
    assert avisos.avisar(T, "conexao", "A", chave="conexao:1", intervalo=h,
                         agora=AGORA + timedelta(hours=13))
    assert len(avisos.recentes(T)) == 3


@pytest.mark.parametrize("link,fica", [
    ("https://youtube.com/shorts/abc123", True),
    ("http://youtube.com/shorts/abc123", False),
    ("https://localhost:8000/videos/x.mp4?mt=abc", False),
    ("https://exemplo.com/?access_token=1", False),
    ("/videos/x.mp4", False),
])
def test_so_link_publico_vai_ao_celular(link, fica):
    aviso = avisos.avisar(T, "postou", "Saiu", link=link, agora=AGORA)
    assert (aviso["link"] == link) is fica


def test_o_painel_so_aceita_caminho_do_proprio_painel():
    assert avisos.avisar(T, "aprovacao", "x", painel="/canais/1/automacao",
                         agora=AGORA)["painel"] == "/canais/1/automacao"
    assert avisos.avisar(T, "aprovacao", "x", painel="https://outro.site",
                         agora=AGORA)["painel"] is None


def test_avisar_nunca_levanta(monkeypatch):
    def quebra(*a, **k):
        raise OSError("disco cheio")
    monkeypatch.setattr(avisos, "_registrar", quebra)
    assert avisos.avisar(T, "falhou", "x", agora=AGORA) is None


def test_recentes_mais_novos_primeiro_e_respeita_o_desde(isolado):
    for i in range(5):
        avisos.avisar(T, "postou", f"post {i}", agora=AGORA + timedelta(hours=i))
    caminho = os.path.join(isolado, "avisos", T + ".jsonl")
    with open(caminho, "a", encoding="utf-8") as f:
        f.write("isto nao e json\n")
    titulos = [a["titulo"] for a in avisos.recentes(T)]
    assert titulos == ["post 4", "post 3", "post 2", "post 1", "post 0"]
    assert [a["titulo"] for a in avisos.recentes(T, limite=2)] == ["post 4", "post 3"]
    desde = AGORA + timedelta(hours=2, minutes=30)
    assert [a["titulo"] for a in avisos.recentes(T, desde=desde)] == ["post 4", "post 3"]


def test_o_historico_encolhe_quando_passa_do_tamanho(isolado, monkeypatch):
    monkeypatch.setattr(avisos, "HISTORICO_MAXIMO_BYTES", 2000)
    for i in range(40):
        avisos.avisar(T, "postou", f"post {i:02d}", agora=AGORA + timedelta(minutes=i))
    caminho = os.path.join(isolado, "avisos", T + ".jsonl")
    assert os.path.getsize(caminho) <= 2000 + 400
    titulos = [a["titulo"] for a in avisos.recentes(T, limite=100)]
    assert titulos[0] == "post 39"
    assert "post 00" not in titulos


# --------------------------------------------------------------------------- #
# Mensagens e o corpo do pedido
# --------------------------------------------------------------------------- #

def _item(tipo, titulo, texto="", link=None):
    return {"id": titulo, "tipo": tipo, "titulo": titulo, "texto": texto, "link": link}


def test_um_aviso_sozinho_sai_como_ele_e():
    [m] = avisos.mensagens([_item("postou", "Corte 1 saiu", "YouTube @canal",
                                  "https://youtube.com/shorts/x")])
    assert m["titulo"] == "Corte 1 saiu" and m["texto"] == "YouTube @canal"
    assert m["link"] == "https://youtube.com/shorts/x"
    assert m["prioridade"] == 2 and m["tag"] == "white_check_mark"


def test_varios_do_mesmo_tipo_viram_uma_mensagem_e_a_urgente_vem_primeiro():
    ms = avisos.mensagens([_item("postou", "A", "yt"), _item("postou", "B"),
                           _item("falhou", "C", "erro"), _item("postou", "D")])
    assert [m["tipo"] for m in ms] == ["falhou", "postou"]
    postou = ms[1]
    assert postou["titulo"] == "3 posts saíram"
    assert postou["texto"].splitlines() == ["• A — yt", "• B", "• D"]
    assert postou["link"] is None
    assert postou["itens"] == ["A", "B", "D"]


def test_a_linha_e_como_o_aviso_aparece_no_grupo():
    ligar()
    avisos.avisar(T, "postou", "Postou no TikTok", "Gato · @canal",
                  linha="Gato · TikTok @canal", agora=AGORA)
    avisos.avisar(T, "postou", "Postou no YouTube", "Rato · @canal",
                  linha="Rato · YouTube @canal", agora=AGORA)
    assert avisos.na_fila() == 2
    [m] = avisos.mensagens(avisos._fila[T])
    assert m["texto"].splitlines() == ["• Gato · TikTok @canal", "• Rato · YouTube @canal"]
    [sozinho] = avisos.mensagens(avisos._fila[T][:1])
    assert (sozinho["titulo"], sozinho["texto"]) == ("Postou no TikTok", "Gato · @canal")


def test_a_mensagem_agrupada_cabe_no_limite_do_ntfy():
    itens = [_item("postou", f"Corte número {i} com um título bem comprido", "x" * 80)
             for i in range(200)]
    [m] = avisos.mensagens(itens)
    assert len(m["texto"].encode("utf-8")) <= avisos.MAX_BYTES_DO_TEXTO
    assert m["texto"].splitlines()[-1].startswith("… e mais ")


def test_o_corpo_e_o_json_do_ntfy():
    m = {"titulo": "Saiu", "texto": "ok", "prioridade": 4, "tag": "bell",
         "link": "https://youtube.com/shorts/x"}
    c = avisos.corpo(TOPICO, m)
    assert c == {"topic": TOPICO, "title": "Saiu", "message": "ok", "priority": 4,
                 "tags": ["bell"], "click": "https://youtube.com/shorts/x"}
    quando = AGORA + timedelta(hours=2)
    c = avisos.corpo(TOPICO, m, sequencia="seq", quando=quando)
    assert c["sequence_id"] == "seq"
    assert c["delay"] == str(int(quando.timestamp()))


def test_o_titulo_e_cortado_em_bytes_sem_partir_caractere():
    m = {"titulo": "ação " * 200, "texto": "", "prioridade": 3, "tag": None}
    c = avisos.corpo(TOPICO, m)
    assert len(c["title"].encode("utf-8")) <= avisos.MAX_BYTES_DO_TITULO
    assert c["title"].endswith("…")
    c["title"].encode("utf-8").decode("utf-8")
    assert c["message"] == c["title"] or c["message"].startswith("ação")


@pytest.mark.parametrize("status,texto,codigo", [
    (200, "", "ok"), (0, "ConnectError", "rede"),
    (429, '{"code":42908,"http":429,"error":"limit reached: daily message quota reached"}',
     "limite_do_dia"),
    (429, '{"code":42901,"http":429,"error":"limit reached: too many requests"}', "limite"),
    (401, "", "recusado"), (403, "", "recusado"), (400, "", "invalido"),
    (413, "", "invalido"), (502, "", "servidor"),
])
def test_classificar(status, texto, codigo):
    assert avisos.classificar(status, texto) == codigo


# --------------------------------------------------------------------------- #
# Despachar
# --------------------------------------------------------------------------- #

def test_despachar_manda_agrupado_e_conta_no_dia():
    ligar()
    ntfy = Ntfy()
    for i in range(3):
        avisos.avisar(T, "postou", f"Corte {i}", agora=AGORA)
    avisos.avisar(T, "falhou", "Corte 9", "a conta caiu", agora=AGORA)
    feito = avisos.despachar(agora=AGORA, publicar=ntfy.publicar)
    assert feito["mensagens"] == 2
    assert [p["corpo"]["title"] for p in ntfy.publicados] == ["Corte 9", "3 posts saíram"]
    assert all(p["servidor"] == "https://ntfy.sh" for p in ntfy.publicados)
    assert all(p["corpo"]["topic"] == TOPICO for p in ntfy.publicados)
    assert avisos.para_a_tela(T, agora=AGORA)["envio"]["hoje"] == 2
    assert avisos._fila == {}
    assert avisos.despachar(agora=AGORA, publicar=ntfy.publicar)["mensagens"] == 0


def test_o_token_vai_no_pedido():
    ligar(token="tk_abcdefghijklmnopqrstuvwxyz1234")
    ntfy = Ntfy()
    avisos.avisar(T, "falhou", "x", agora=AGORA)
    avisos.despachar(agora=AGORA, publicar=ntfy.publicar)
    assert ntfy.publicados[0]["token"] == "tk_abcdefghijklmnopqrstuvwxyz1234"


def test_desligar_antes_do_envio_descarta_a_fila():
    ligar()
    avisos.avisar(T, "falhou", "x", agora=AGORA)
    avisos.guardar(T, {"ligado": False})
    ntfy = Ntfy()
    avisos.despachar(agora=AGORA, publicar=ntfy.publicar)
    assert ntfy.publicados == []
    assert avisos._fila == {}


def test_falha_de_rede_tenta_de_novo_ate_o_limite_de_tentativas():
    ligar()
    ntfy = Ntfy(respostas=[(0, "ConnectError")] * 10)
    avisos.avisar(T, "falhou", "x", agora=AGORA)
    for _ in range(5):
        avisos.despachar(agora=AGORA, publicar=ntfy.publicar)
    assert len(ntfy.publicados) == avisos.TENTATIVAS
    assert avisos.para_a_tela(T, agora=AGORA)["envio"]["ultimo_erro"]["codigo"] == "rede"


def test_aviso_velho_na_fila_e_descartado():
    ligar()
    avisos.avisar(T, "falhou", "x", agora=AGORA)
    ntfy = Ntfy()
    avisos.despachar(agora=AGORA + avisos.VALIDADE_NA_FILA + timedelta(minutes=1),
                     publicar=ntfy.publicar)
    assert ntfy.publicados == []


def test_o_429_do_dia_para_ate_a_meia_noite_utc():
    ligar()
    corpo_429 = '{"code":42908,"http":429,"error":"limit reached: daily message quota reached"}'
    ntfy = Ntfy(respostas=[(429, corpo_429)])
    avisos.avisar(T, "falhou", "a", agora=AGORA)
    avisos.avisar(T, "postou", "b", agora=AGORA)
    avisos.despachar(agora=AGORA, publicar=ntfy.publicar)
    assert len(ntfy.publicados) == 1, "a mesma rodada nao insiste depois do 429"
    envio = avisos.para_a_tela(T, agora=AGORA)["envio"]
    assert envio["bloqueado_ate"] == "2026-12-08T00:00:00+00:00"
    assert envio["ultimo_erro"]["codigo"] == "limite_do_dia"
    avisos.avisar(T, "falhou", "c", agora=AGORA + timedelta(minutes=5))
    avisos.despachar(agora=AGORA + timedelta(minutes=5), publicar=ntfy.publicar)
    assert len(ntfy.publicados) == 1
    # No dia seguinte o bloqueio acabou (e a fila velha ja venceu).
    amanha = datetime(2026, 12, 8, 0, 1, tzinfo=timezone.utc)
    avisos.avisar(T, "falhou", "d", agora=amanha)
    avisos.despachar(agora=amanha, publicar=ntfy.publicar)
    assert [p["corpo"]["title"] for p in ntfy.publicados] == ["a", "d"]
    assert avisos.para_a_tela(T, agora=amanha)["envio"]["ultimo_erro"] is None


def test_o_429_de_rajada_espera_dois_minutos():
    ligar()
    ntfy = Ntfy(respostas=[(429, '{"code":42901}')])
    avisos.avisar(T, "falhou", "a", agora=AGORA)
    avisos.despachar(agora=AGORA, publicar=ntfy.publicar)
    avisos.despachar(agora=AGORA + timedelta(minutes=1), publicar=ntfy.publicar)
    assert len(ntfy.publicados) == 1
    avisos.despachar(agora=AGORA + timedelta(minutes=3), publicar=ntfy.publicar)
    assert len(ntfy.publicados) == 2


def test_o_teto_do_dia_termina_com_o_aviso_de_limite(monkeypatch):
    monkeypatch.setenv("AVISOS_POR_DIA", "3")
    ligar()
    ntfy = Ntfy()
    for tipo in ("postou", "falhou", "aprovacao", "video_pronto", "disco"):
        avisos.avisar(T, tipo, tipo, agora=AGORA)
    avisos.despachar(agora=AGORA, publicar=ntfy.publicar)
    titulos = [p["corpo"]["title"] for p in ntfy.publicados]
    assert len(titulos) == 3
    assert titulos[-1] == "Chegou ao limite de avisos de hoje"
    # O resto do dia so vai para o historico.
    avisos.avisar(T, "falhou", "mais um", agora=AGORA + timedelta(hours=1))
    avisos.despachar(agora=AGORA + timedelta(hours=1), publicar=ntfy.publicar)
    assert len(ntfy.publicados) == 3
    assert avisos.recentes(T)[0]["titulo"] == "mais um"


def test_o_teto_e_limitado_ao_do_ntfy(monkeypatch):
    monkeypatch.setenv("AVISOS_POR_DIA", "100000")
    assert avisos.por_dia() < avisos.LIMITE_DO_NTFY
    monkeypatch.setenv("AVISOS_POR_DIA", "lixo")
    assert avisos.por_dia() == avisos.POR_DIA_PADRAO
    monkeypatch.setenv("AVISOS_POR_DIA", "0")
    assert avisos.por_dia() == 1


def test_despachar_nunca_levanta():
    ligar()
    avisos.avisar(T, "falhou", "x", agora=AGORA)

    def explode(*a, **k):
        raise RuntimeError("bum")
    feito = avisos.despachar(agora=AGORA, publicar=explode)
    assert feito["erros"]


# --------------------------------------------------------------------------- #
# Testar
# --------------------------------------------------------------------------- #

def test_testar_sem_topico():
    assert avisos.testar(T, agora=AGORA, publicar=Ntfy().publicar)["codigo"] == "sem_topico"


def test_testar_funciona_antes_de_ligar_e_conta_no_dia():
    avisos.guardar(T, {"topico": TOPICO})
    ntfy = Ntfy()
    r = avisos.testar(T, agora=AGORA, publicar=ntfy.publicar)
    assert r == {"ok": True, "codigo": "ok", "http": 200}
    assert ntfy.publicados[0]["corpo"]["topic"] == TOPICO
    assert avisos.para_a_tela(T, agora=AGORA)["envio"]["hoje"] == 1


def test_testar_diz_quando_o_servidor_recusa():
    ligar()
    r = avisos.testar(T, agora=AGORA, publicar=Ntfy(respostas=[(403, "forbidden")]).publicar)
    assert r["ok"] is False and r["codigo"] == "recusado"
    r = avisos.testar(T, agora=AGORA, publicar=Ntfy().publicar)
    assert r["ok"] is True
    assert avisos.para_a_tela(T, agora=AGORA)["envio"]["ultimo_erro"] is None


def test_testar_respeita_o_nosso_teto(monkeypatch):
    monkeypatch.setenv("AVISOS_POR_DIA", "1")
    ligar()
    ntfy = Ntfy()
    assert avisos.testar(T, agora=AGORA, publicar=ntfy.publicar)["ok"] is True
    assert avisos.testar(T, agora=AGORA, publicar=ntfy.publicar)["codigo"] == "limite_nosso"
    assert len(ntfy.publicados) == 1


# --------------------------------------------------------------------------- #
# O vigia
# --------------------------------------------------------------------------- #

def _alvo(horas=2, pub_id="p1", titulo="Gato pula o muro"):
    return {"quando": AGORA + timedelta(hours=horas), "pub_id": pub_id,
            "plataforma": "tiktok", "plataforma_nome": "TikTok", "handle": "canal",
            "titulo": titulo}


def test_o_vigia_agenda_o_aviso_meia_hora_depois_do_post():
    import fuso
    fuso.guardar(T, "America/Sao_Paulo", -180)
    ligar()
    ntfy = Ntfy()
    assert avisos.vigiar(T, _alvo(), agora=AGORA, publicar=ntfy.publicar,
                         cancelar=ntfy.cancelar) == "agendado"
    [pedido] = ntfy.publicados
    c = pedido["corpo"]
    assert c["sequence_id"] == avisos.SEQUENCIA_DO_VIGIA
    assert c["delay"] == str(int((AGORA + timedelta(hours=2, minutes=30)).timestamp()))
    assert c["priority"] == 5 and c["tags"] == ["sos"]
    # 17:00 UTC e 14:00 em Sao Paulo.
    assert c["title"] == "O post das 14:00 não saiu"
    assert "Gato pula o muro (TikTok @canal)" in c["message"]
    tela = avisos.para_a_tela(T, agora=AGORA)
    assert tela["vigia"]["dispara_em"] == "2026-12-07T17:30:00+00:00"


def test_o_mesmo_alvo_nao_gasta_pedido():
    ligar()
    ntfy = Ntfy()
    avisos.vigiar(T, _alvo(), agora=AGORA, publicar=ntfy.publicar, cancelar=ntfy.cancelar)
    for minuto in range(1, 10):
        assert avisos.vigiar(T, _alvo(), agora=AGORA + timedelta(minutes=minuto),
                             publicar=ntfy.publicar, cancelar=ntfy.cancelar) == "mantido"
    assert len(ntfy.publicados) == 1


def test_o_post_seguinte_substitui_o_aviso_pela_mesma_sequencia():
    ligar()
    ntfy = Ntfy()
    avisos.vigiar(T, _alvo(2, "p1"), agora=AGORA, publicar=ntfy.publicar,
                  cancelar=ntfy.cancelar)
    depois = AGORA + timedelta(hours=2, minutes=1)
    assert avisos.vigiar(T, _alvo(6, "p2"), agora=depois, publicar=ntfy.publicar,
                         cancelar=ntfy.cancelar) == "agendado"
    assert [p["corpo"]["sequence_id"] for p in ntfy.publicados] == [
        avisos.SEQUENCIA_DO_VIGIA, avisos.SEQUENCIA_DO_VIGIA]
    assert ntfy.cancelados == []
    assert avisos.recentes(T) == [], "substituir nao e o motor ter voltado"


def test_sem_proximo_post_o_aviso_e_cancelado():
    ligar()
    ntfy = Ntfy()
    avisos.vigiar(T, _alvo(), agora=AGORA, publicar=ntfy.publicar, cancelar=ntfy.cancelar)
    assert avisos.vigiar(T, None, agora=AGORA + timedelta(hours=2, minutes=1),
                         publicar=ntfy.publicar, cancelar=ntfy.cancelar) == "cancelado"
    assert ntfy.cancelados == [("https://ntfy.sh", TOPICO, avisos.SEQUENCIA_DO_VIGIA)]
    assert avisos.para_a_tela(T, agora=AGORA)["vigia"] is None
    assert avisos.vigiar(T, None, agora=AGORA + timedelta(hours=3),
                         publicar=ntfy.publicar, cancelar=ntfy.cancelar) == "nada"
    assert len(ntfy.cancelados) == 1


def test_desligar_o_tipo_cancela_o_vigia():
    ligar()
    ntfy = Ntfy()
    avisos.vigiar(T, _alvo(), agora=AGORA, publicar=ntfy.publicar, cancelar=ntfy.cancelar)
    avisos.guardar(T, {"eventos": {"desligado": False}})
    assert avisos.vigiar(T, _alvo(), agora=AGORA, publicar=ntfy.publicar,
                         cancelar=ntfy.cancelar) == "cancelado"


def test_post_longe_demais_nao_e_agendado():
    ligar()
    ntfy = Ntfy()
    assert avisos.vigiar(T, _alvo(horas=24 * 4), agora=AGORA, publicar=ntfy.publicar,
                         cancelar=ntfy.cancelar) == "longe"
    assert ntfy.publicados == []


def test_trocar_o_topico_tira_o_aviso_do_topico_antigo():
    ligar()
    ntfy = Ntfy()
    avisos.vigiar(T, _alvo(), agora=AGORA, publicar=ntfy.publicar, cancelar=ntfy.cancelar)
    avisos.guardar(T, {"topico": "virtu-lobo-mesa-sol-rio-77"})
    assert avisos.vigiar(T, _alvo(), agora=AGORA, publicar=ntfy.publicar,
                         cancelar=ntfy.cancelar) == "agendado"
    assert ntfy.cancelados == [("https://ntfy.sh", TOPICO, avisos.SEQUENCIA_DO_VIGIA)]
    assert ntfy.publicados[-1]["corpo"]["topic"] == "virtu-lobo-mesa-sol-rio-77"


def test_o_aviso_saiu_com_o_motor_fora_e_ele_avisa_que_voltou():
    # A hora do texto e a do relogio de quem usa: fixa aqui, para o teste nao
    # depender do fuso da maquina que o roda.
    import fuso
    fuso.guardar(T, "UTC", 0)
    ligar()
    ntfy = Ntfy()
    avisos.vigiar(T, _alvo(2, "p1"), agora=AGORA, publicar=ntfy.publicar,
                  cancelar=ntfy.cancelar)
    # O motor ficou fora das 16h as 20h: o aviso das 17:30 chegou sozinho.
    volta = AGORA + timedelta(hours=5)
    assert avisos.vigiar(T, _alvo(8, "p2"), agora=volta, publicar=ntfy.publicar,
                         cancelar=ntfy.cancelar) == "agendado"
    [voltou] = avisos.recentes(T)
    assert voltou["tipo"] == "voltou"
    assert "17:00" in voltou["texto"]
    # Uma vez so.
    avisos.vigiar(T, _alvo(8, "p2"), agora=volta + timedelta(minutes=1),
                  publicar=ntfy.publicar, cancelar=ntfy.cancelar)
    assert len(avisos.recentes(T)) == 1


def test_o_vigia_respeita_o_teto_do_dia(monkeypatch):
    monkeypatch.setenv("AVISOS_POR_DIA", "1")
    ligar()
    ntfy = Ntfy()
    avisos.testar(T, agora=AGORA, publicar=ntfy.publicar)
    assert avisos.vigiar(T, _alvo(), agora=AGORA, publicar=ntfy.publicar,
                         cancelar=ntfy.cancelar) == "sem_cota"
    assert len(ntfy.publicados) == 1


def test_o_vigia_nunca_levanta():
    ligar()

    def explode(*a, **k):
        raise RuntimeError("bum")
    assert avisos.vigiar(T, _alvo(), agora=AGORA, publicar=explode,
                         cancelar=explode) == "erro"


def test_hora_local_com_data_quando_nao_e_hoje():
    import fuso
    fuso.guardar(T, "America/Sao_Paulo", -180)
    assert avisos.hora_local(T, AGORA, AGORA) == "12:00"
    assert avisos.hora_local(T, AGORA + timedelta(days=1), AGORA) == "08/12 12:00"


def test_a_tela_lista_os_tipos_na_ordem_e_sem_segredo():
    ligar()
    tela = avisos.para_a_tela(T, agora=AGORA)
    assert [t["id"] for t in tela["tipos"]] == [t.id for t in avisos.TIPOS]
    assert tela["config"]["topico"] == TOPICO
    assert tela["envio"] == {"hoje": 0, "por_dia": avisos.POR_DIA_PADRAO,
                             "bloqueado_ate": None, "ultimo_envio": None, "ultimo_erro": None}


# --------------------------------------------------------------------------- #
# O teto do dia so conta o que chegou ao servidor, e o vigia espera depois de
# uma resposta ruim
# --------------------------------------------------------------------------- #

def test_sem_rede_o_pedido_nao_conta_no_teto():
    """O pedido que nem saiu (status 0) o ntfy nao contou. Contar aqui so
    bloquearia os avisos de verdade quando a rede voltasse."""
    ligar()
    avisos.avisar(T, "falhou", "Não saiu", "x", agora=AGORA)
    feito = avisos.despachar(agora=AGORA, publicar=Ntfy([(0, "ConnectError")]).publicar)
    assert feito["erros"] == ["rede"]
    estado = avisos._estado(T)
    assert avisos.enviados_hoje(estado, AGORA) == 0
    assert estado["ultimo_erro"]["codigo"] == "rede"
    # E o aviso volta para a fila, para a proxima volta.
    assert avisos.na_fila() == 1


def test_o_vigia_espera_depois_de_uma_resposta_ruim():
    """Ele roda a cada minuto: com o token recusado, tentar de novo a cada
    minuto gastaria as 250 do dia do ntfy sem mudar nada."""
    ligar()
    ruim = Ntfy([(403, "forbidden")])
    assert avisos.vigiar(T, _alvo(), agora=AGORA, publicar=ruim.publicar,
                         cancelar=ruim.cancelar) == "erro"
    bom = Ntfy()
    depois = AGORA + timedelta(minutes=1)
    assert avisos.vigiar(T, _alvo(), agora=depois, publicar=bom.publicar,
                         cancelar=bom.cancelar) == "espera"
    assert bom.publicados == []
    passou = AGORA + avisos.ESPERA_DO_VIGIA + timedelta(seconds=1)
    assert avisos.vigiar(T, _alvo(), agora=passou, publicar=bom.publicar,
                         cancelar=bom.cancelar) == "agendado"
    assert "vigia_espera" not in avisos._estado(T)


def test_mexer_na_configuracao_tira_a_espera_do_vigia():
    """Quem acabou de trocar o token quer ver o vigia tentar agora."""
    ligar()
    ruim = Ntfy([(403, "forbidden")])
    avisos.vigiar(T, _alvo(), agora=AGORA, publicar=ruim.publicar, cancelar=ruim.cancelar)
    avisos.guardar(T, {"token": "tk_novo_token_123"}, agora=AGORA)
    bom = Ntfy()
    assert avisos.vigiar(T, _alvo(), agora=AGORA + timedelta(minutes=1),
                         publicar=bom.publicar, cancelar=bom.cancelar) == "agendado"


def test_os_tenants_que_configuraram():
    """Os que desligaram continuam na lista: o vigia precisa passar por eles
    para tirar o aviso agendado."""
    assert avisos.tenants() == []
    ligar()
    avisos.guardar(OUTRO, {"topico": "outro-topico-bem-longo", "ligado": False}, agora=AGORA)
    assert avisos.tenants() == sorted([T, OUTRO])


def test_a_leitura_espera_quem_esta_gravando():
    """No Windows (o ajudante), o `os.replace` de quem grava falha com
    PermissionError se outra thread tem o arquivo aberto para ler. Por isso
    toda leitura passa pela mesma trava das escritas: com ela presa, nenhuma
    das tres termina; solta, as tres terminam."""
    ligar()
    avisos.avisar(T, "postou", "Postou no TikTok", agora=AGORA)
    presa, soltar = threading.Event(), threading.Event()

    def segurar():
        with avisos._trava:
            presa.set()
            soltar.wait(10)

    dono = threading.Thread(target=segurar)
    dono.start()
    assert presa.wait(10)
    lidos = []
    leitores = [threading.Thread(target=lambda f=f: lidos.append(f()))
                for f in (lambda: avisos.config(T), lambda: avisos.recentes(T),
                          avisos.tenants)]
    try:
        for leitor in leitores:
            leitor.start()
        time.sleep(0.3)
        assert lidos == []
    finally:
        soltar.set()
        for leitor in leitores:
            leitor.join(10)
        dono.join(10)
    assert len(lidos) == 3
