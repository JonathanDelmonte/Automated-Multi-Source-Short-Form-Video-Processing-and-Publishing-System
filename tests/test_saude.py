"""A saude das contas (7.11): a regra, sem banco e sem rede.

`saude.py` recebe o que o motor ja sabe e devolve codigos; o painel escreve as
frases. O que se protege aqui: o nivel de cada coisa, a ordem da lista e a
unica conclusao tirada de numero -- a queda de alcance --, que so existe com
base suficiente.
"""
from datetime import datetime, timedelta, timezone

import saude

AGORA = datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc)


def _conta(id_="c1", plataforma="youtube", **conexao):
    padrao = {"publicar": False, "medir": True}
    padrao.update(conexao)
    return {"id": id_, "platform": plataforma, "handle": f"@{id_}", "channel_id": None,
            "conexao": padrao}


def _galho(conta, postado, leituras):
    """`leituras`: [(dias atras, views)]."""
    return {"publication_id": f"{conta}-{postado}", "account_id": conta,
            "posted_at": (AGORA - timedelta(days=postado)).isoformat(),
            "leituras": [{"collected_at": (AGORA - timedelta(days=d)).isoformat(), "views": v}
                         for d, v in leituras]}


def _itens(resultado):
    return [i["codigo"] for i in resultado["itens"]]


def test_conta_em_dia_esta_ok():
    r = saude.da_conta(_conta(), agora=AGORA)
    assert r["estado"] == "ok"
    assert r["itens"] == []


def test_a_conexao_recusada_e_problema():
    r = saude.da_conta(_conta(publicar_vencido=True, medir_vencido=True), agora=AGORA)
    assert r["estado"] == "problema"
    assert _itens(r) == ["publicar_vencido", "medir_vencido"]


def test_sem_medir_pede_atencao_so_onde_ha_medida():
    """As plataformas chinesas nao sao medidas (7.10): "conecte para medir"
    numa conta do Bilibili seria pedir o impossivel."""
    assert _itens(saude.da_conta(_conta(medir=False), agora=AGORA)) == ["sem_medir"]
    assert saude.da_conta(_conta(medir=False), agora=AGORA)["estado"] == "atencao"
    assert _itens(saude.da_conta(_conta(plataforma="bilibili", medir=False),
                                 agora=AGORA)) == []


def test_o_video_marcado_pela_plataforma_e_problema():
    marca = {"publication_id": "p1", "account_id": "c1", "kind": "recusado",
             "reason": "copyright", "titulo": "Gato", "url": "https://youtu.be/x",
             "desde": AGORA.isoformat()}
    r = saude.da_conta(_conta(), agora=AGORA, marcas=[marca])
    assert r["estado"] == "problema"
    (item,) = r["itens"]
    assert item["codigo"] == "marcado"
    assert item["reason"] == "copyright"
    assert item["url"] == "https://youtu.be/x"


def test_uma_falha_pede_atencao_e_tres_sao_problema():
    um = saude.da_conta(_conta(), agora=AGORA, resumo={"falhas": 1})
    assert um["estado"] == "atencao"
    assert um["itens"][0]["n"] == 1
    tres = saude.da_conta(_conta(), agora=AGORA,
                          resumo={"falhas": saude.FALHAS_PARA_PROBLEMA})
    assert tres["estado"] == "problema"


def test_a_cota_so_e_item_de_quem_publica_pela_api():
    """A cota do YouTube so importa a quem sobe pela API: a conta da fila
    manual nunca dependeu dela."""
    cota = {"cabe_mais_um": False, "zera_em": "2026-12-08T08:00:00+00:00"}
    pela_api = saude.da_conta(_conta(publicar=True), agora=AGORA, cota=cota)
    assert _itens(pela_api) == ["cota"]
    assert pela_api["itens"][0]["zera_em"] == cota["zera_em"]
    assert _itens(saude.da_conta(_conta(publicar=False), agora=AGORA, cota=cota)) == []
    assert _itens(saude.da_conta(_conta(publicar=True), agora=AGORA,
                                 cota={"cabe_mais_um": True})) == []


class TestAlcance:

    def test_queda_com_base(self):
        # Semana anterior: 0 -> 2000 (ganhou 2000). Ultima semana: 2000 -> 2400 (400).
        galho = _galho("c1", 20, [(15, 0), (7, 2000), (0, 2400)])
        r = saude.alcance([galho], AGORA)
        assert r["views_antes"] == 2000
        assert r["views"] == 400
        assert r["queda"] is True
        assert r["variacao_pct"] == -80

    def test_sem_base_nao_ha_queda(self):
        """Uma conta nova com 30 views numa semana e 10 na outra nao "caiu 67%"."""
        galho = _galho("c1", 20, [(15, 0), (7, 30), (0, 40)])
        r = saude.alcance([galho], AGORA)
        assert r["queda"] is False

    def test_queda_pequena_nao_conta(self):
        galho = _galho("c1", 20, [(15, 0), (7, 2000), (0, 3200)])
        assert saude.alcance([galho], AGORA)["queda"] is False

    def test_sem_leitura_antes_da_janela_nao_ha_comparacao(self):
        """Sem leitura antes da semana anterior, um post velho "ganharia" a
        vida inteira nela (a regra do `analises.ganho_no_periodo`)."""
        galho = _galho("c1", 30, [(5, 9000), (0, 9100)])
        assert saude.alcance([galho], AGORA) is None

    def test_conta_quantos_posts_sairam_em_cada_semana(self):
        """Cair postando menos e outra conversa: o painel separa as duas."""
        galhos = [_galho("c1", 20, [(15, 0), (7, 3000), (0, 3100)]),
                  _galho("c1", 10, [(8, 0), (7, 10), (0, 20)]),
                  _galho("c1", 9, [(8, 0), (7, 5), (0, 9)])]
        r = saude.alcance(galhos, AGORA)
        assert r["posts_antes"] == 2
        assert r["posts"] == 0

    def test_a_queda_vira_item_de_atencao(self):
        galho = _galho("c1", 20, [(15, 0), (7, 2000), (0, 2100)])
        r = saude.da_conta(_conta(), agora=AGORA, galhos=[galho])
        assert r["estado"] == "atencao"
        assert _itens(r) == ["queda"]
        assert r["alcance"]["views"] == 100


def test_a_lista_traz_os_problemas_primeiro():
    contas = [_conta("ok"), _conta("aten", medir=False), _conta("prob", publicar_vencido=True)]
    r = saude.das_contas(contas, agora=AGORA)
    assert [c["account_id"] for c in r["contas"]] == ["prob", "aten", "ok"]
    assert r["contagem"] == {"ok": 1, "atencao": 1, "problema": 1}
    assert r["estado"] == "problema"


def test_cada_conta_recebe_so_o_que_e_dela():
    marca = {"publication_id": "p1", "account_id": "b", "kind": "sumiu", "reason": None}
    r = saude.das_contas([_conta("a"), _conta("b")], agora=AGORA, marcas=[marca],
                         resumos={"a": {"falhas": 1, "ultimo_post": "x", "na_fila": 2}})
    por_id = {c["account_id"]: c for c in r["contas"]}
    assert _itens(por_id["a"]) == ["falhas"]
    assert por_id["a"]["ultimo_post"] == "x"
    assert por_id["a"]["na_fila"] == 2
    assert _itens(por_id["b"]) == ["marcado"]


def test_sem_contas():
    assert saude.das_contas([], agora=AGORA) == {
        "contas": [], "contagem": {"ok": 0, "atencao": 0, "problema": 0}, "estado": "ok"}
