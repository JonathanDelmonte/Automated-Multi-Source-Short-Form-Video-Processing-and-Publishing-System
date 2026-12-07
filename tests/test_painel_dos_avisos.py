"""Os avisos, a saude das contas e o uso no painel (etapa 7.11).

As regras puras de `lib/avisos.js`, `lib/saude.js`, `lib/uso.js` e
`lib/conexoes.js` rodam no `node` de verdade (sem node, pula) e sao conferidas
contra o motor: os codigos que a tela traduz sao os que `saude.py`,
`avisos.py` e `metrics_collector.py` devolvem, e os numeros saem das formas
que `/api/uso` monta. O motor manda codigos; a tela escreve as frases -- um
codigo sem frase seria uma linha em branco na tela. O resto e a forma das
telas, lida na fonte.
"""
import json
import re
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import avisos
import llm_cascade
import metrics_collector
import saude
from publishers import quota

RAIZ = Path(__file__).resolve().parent.parent
SRC = RAIZ / "dashboard" / "src"
NODE = shutil.which("node")
precisa_node = pytest.mark.skipif(not NODE, reason="sem node nesta maquina")

AGORA = datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc)
TENANT = "00000000-0000-0000-0000-000000000001"


def _js(expressao, modulo):
    caminho = (SRC / "lib" / modulo).as_uri()
    codigo = (f"import * as m from {json.dumps(caminho)};\n"
              f"const r = {expressao};\n"
              f"console.log(JSON.stringify(r === undefined ? null : r));\n")
    saida = subprocess.run([NODE, "--input-type=module", "-e", codigo],
                           capture_output=True, encoding="utf-8", check=True, timeout=60).stdout
    return json.loads(saida)


def _fonte(*partes):
    return SRC.joinpath(*partes).read_text(encoding="utf-8")


def _quando(dias=0, horas=0, minutos=0):
    return (AGORA - timedelta(days=dias, hours=horas, minutes=minutos)).isoformat()


# Brasilia, como o autor: o relogio da tela e o do navegador, e o teste fixa um.
BRASIL = "{ agora: new Date('2026-12-07T15:00:00Z'), fusoMin: -180 }"


# --------------------------------------------------------------------------- #
# A saude: todo codigo que o motor devolve tem frase
# --------------------------------------------------------------------------- #

def _conta(id_="c1", plataforma="youtube", **conexao):
    return {"id": id_, "platform": plataforma, "handle": f"@{id_}", "channel_id": "canal-1",
            "conexao": {"publicar": False, "medir": True, **conexao}}


def _galho(conta, postado, leituras):
    return {"publication_id": f"{conta}-{postado}", "account_id": conta,
            "posted_at": _quando(dias=postado),
            "leituras": [{"collected_at": _quando(dias=d), "views": v} for d, v in leituras]}


def _todas_as_saidas():
    """Uma conta para cada coisa que `saude.da_conta` sabe dizer."""
    marca = {"publication_id": "p1", "account_id": "c3", "kind": "recusado",
             "reason": "copyright", "titulo": "Gato pula o muro", "url": "https://youtu.be/x",
             "desde": AGORA.isoformat()}
    # Uma semana com 1.000 visualizacoes novas e a seguinte com 100.
    galhos = [_galho("c5", 13, [(13, 0), (7, 1000), (0, 1100)])]
    cota = {"cabe_mais_um": False, "zera_em": "2026-12-08T08:00:00+00:00"}
    return [
        saude.da_conta(_conta("c1", publicar_vencido=True, medir_vencido=True), agora=AGORA),
        saude.da_conta(_conta("c2", publicar=True, medir=False), agora=AGORA, cota=cota),
        saude.da_conta(_conta("c3"), agora=AGORA, marcas=[marca]),
        saude.da_conta(_conta("c4"), agora=AGORA, resumo={"falhas": 3}),
        saude.da_conta(_conta("c5"), agora=AGORA, galhos=galhos),
    ]


def test_o_motor_sabe_dizer_tudo_o_que_a_tela_traduz():
    """Se esta lista mudar, o teste de baixo e a tela mudam junto."""
    codigos = {i["codigo"] for c in _todas_as_saidas() for i in c["itens"]}
    assert codigos == {"publicar_vencido", "medir_vencido", "sem_medir", "cota", "marcado",
                       "falhas", "queda"}


@precisa_node
def test_todo_item_da_saude_tem_frase_e_lugar():
    saidas = _todas_as_saidas()
    codigos = {i["codigo"] for c in saidas for i in c["itens"]}
    assert set(_js("m.CODIGOS", "saude.js")) == codigos
    frases = _js(f"{json.dumps(saidas)}.flatMap((c) => c.itens.map((i) => "
                 f"[i.codigo, m.fraseDoItem(i, c, {BRASIL}), m.ondeResolver(i, c)]))", "saude.js")
    por_codigo = {codigo: (frase, onde) for codigo, frase, onde in frases}
    assert all(frase for frase, _ in por_codigo.values()), por_codigo
    # As frases dizem o que o motor mediu, no relogio de quem olha.
    assert "zera às 05:00 de amanhã" in por_codigo["cota"][0]
    assert por_codigo["marcado"][0].startswith("“Gato pula o muro”: recusado pelo YouTube: direitos autorais")
    assert por_codigo["falhas"][0].startswith("3 posts falharam")
    assert "caiu 90%" in por_codigo["queda"][0] and "100 visualizações novas" in por_codigo["queda"][0]
    # E levam onde se resolve: a conexao nas contas, o video na plataforma, a
    # falha na agenda do canal, a queda nas analises dele.
    assert por_codigo["publicar_vencido"][1]["href"] == "/configuracoes/contas"
    assert por_codigo["marcado"][1] == {"href": "https://youtu.be/x", "externo": True, "rotulo": "ver o vídeo"}
    assert por_codigo["falhas"][1]["href"] == "/canais/canal-1/agenda"
    assert por_codigo["queda"][1]["href"] == "/canais/canal-1/analises"
    assert por_codigo["cota"][1] is None


@precisa_node
def test_codigo_novo_do_motor_nao_vira_linha_em_branco():
    """Um motor mais novo que o site pode mandar um codigo que a tela nao
    conhece: ele fica de fora, em vez de virar um item sem frase."""
    conta = {"platform": "youtube", "itens": [{"codigo": "inventado", "nivel": "problema"},
                                              {"codigo": "falhas", "n": 1, "nivel": "atencao"}]}
    assert _js(f"m.itensPara({json.dumps(conta)}).map((i) => i.codigo)", "saude.js") == ["falhas"]


@precisa_node
def test_os_motivos_do_youtube_sao_os_do_motor():
    assert _js("m.MOTIVOS_DO_YOUTUBE", "saude.js") == metrics_collector.MOTIVOS
    casos = [(k, r) for k in ("recusado", "apagado", "falhou", "sumiu")
             for r in (*metrics_collector.MOTIVOS, None, "motivoNovo")]
    frases = _js(f"{json.dumps(casos)}.map(([k, r]) => m.fraseDaSituacao(k, r))", "saude.js")
    assert frases == [metrics_collector.frase_da_situacao(k, r) for k, r in casos]


@precisa_node
def test_o_resumo_da_saude():
    def resumo(contas):
        return _js(f"m.resumoDaSaude({json.dumps(saude.das_contas(contas, agora=AGORA))})", "saude.js")

    ok = [_conta(f"ok{i}") for i in range(3)]
    assert resumo(ok)["texto"] == "As 3 contas estão em dia."
    assert resumo(ok[:1]) == {"nivel": "ok", "texto": "A conta está em dia."}
    assert resumo([])["texto"] == "Nenhuma conta ainda."
    misto = [_conta("a", publicar_vencido=True), _conta("b", medir_vencido=True),
             _conta("c", medir=False), _conta("d")]
    assert resumo(misto) == {"nivel": "problema",
                             "texto": "2 contas com problema e 1 conta pedindo atenção."}
    saida = saude.das_contas(misto, agora=AGORA)
    assert _js(f"m.contasComAlgo({json.dumps(saida)}).map((c) => c.handle)", "saude.js") == ["@a", "@b", "@c"]


@precisa_node
def test_na_lista_de_contas_a_conexao_vencida_nao_se_repete():
    """O cartao da conta ja diz a conexao vencida, com o botao ao lado."""
    c = saude.da_conta(_conta("c1", publicar_vencido=True, medir=False), agora=AGORA,
                       resumo={"falhas": 1})
    assert _js(f"m.itensPara({json.dumps(c)}, {{ semVencido: true }}).map((i) => i.codigo)",
               "saude.js") == ["sem_medir", "falhas"]
    assert _js(f"m.itensPara({json.dumps(c)}, {{ semConexao: true }}).map((i) => i.codigo)",
               "saude.js") == ["falhas"]


@precisa_node
def test_o_ritmo_da_conta():
    conta = {"ultimo_post": "2026-12-06T17:03:00+00:00", "agendadas": 3, "na_fila": 1}
    assert _js(f"m.ritmoDaConta({json.dumps(conta)}, {BRASIL})", "saude.js") == \
        "último post ontem às 14:03 · 3 agendados · 1 esperando você postar"
    assert _js("m.ritmoDaConta({ agendadas: 1 })", "saude.js") == "1 agendado"
    assert _js("m.ritmoDaConta({})", "saude.js") is None


# --------------------------------------------------------------------------- #
# As horas: no relogio de quem olha
# --------------------------------------------------------------------------- #

@precisa_node
def test_hora_local_e_quando_foi():
    def hora(iso):
        return _js(f"m.horaLocal({json.dumps(iso)}, {BRASIL})", "saude.js")

    def foi(iso):
        return _js(f"m.quandoFoi({json.dumps(iso)}, {BRASIL})", "avisos.js")

    assert hora("2026-12-07T20:30:00Z") == "às 17:30"
    assert hora("2026-12-08T08:00:00Z") == "às 05:00 de amanhã"
    assert hora("2026-12-10T08:00:00Z") == "às 05:00 de 10/12"
    assert hora(None) == ""
    assert foi(_quando(minutos=1)) == "agora há pouco"
    assert foi(_quando(minutos=30)) == "há 30 min"
    assert foi(_quando(horas=3)) == "há 3 h"
    # 15:00 UTC sao 12:00 em Brasilia: oito horas antes ainda e hoje.
    assert foi(_quando(horas=8)) == "hoje às 04:00"
    assert foi(_quando(dias=1)) == "ontem às 12:00"
    assert foi(_quando(dias=3)) == "04/12 às 12:00"


# --------------------------------------------------------------------------- #
# Os avisos: a tela e o motor
# --------------------------------------------------------------------------- #

@pytest.fixture()
def pasta(tmp_path, monkeypatch):
    monkeypatch.delenv("AVISOS_POR_DIA", raising=False)
    yield str(tmp_path)
    avisos._fila.clear()


@precisa_node
def test_toda_resposta_do_ntfy_tem_frase():
    respostas = [(200, ""), (0, ""), (400, ""), (401, ""), (403, ""), (404, ""), (413, ""),
                 (429, '{"code":42908,"error":"daily quota reached"}'), (429, "slow down"),
                 (500, ""), (502, ""), (503, "")]
    codigos = {avisos.classificar(s, t) for s, t in respostas} | {"sem_topico", "limite_nosso"}
    assert codigos <= set(_js("Object.keys(m.RESULTADOS)", "avisos.js"))
    assert _js("m.fraseDoResultado('inventado')", "avisos.js") == "Não deu para mandar o aviso."


@precisa_node
def test_toda_recusa_do_formulario_tem_frase():
    fonte = (RAIZ / "avisos.py").read_text(encoding="utf-8")
    codigos = set(re.findall(r'AvisosInvalidos\("([a-z_]+)"', fonte))
    assert codigos and codigos <= set(_js("Object.keys(m.MENSAGENS)", "avisos.js"))
    # A recusa chega a tela em `detail.erro`, que e de onde ela le.
    app = (RAIZ / "app.py").read_text(encoding="utf-8")
    assert 'content={"detail": {"erro": e.codigo}}' in app
    assert "mensagemDoErro(data?.detail?.erro)" in _fonte("components", "AvisosNoCelular.jsx")


@precisa_node
def test_os_tipos_de_aviso_sao_os_do_motor(pasta):
    ids = [t.id for t in avisos.TIPOS]
    assert sorted(_js("Object.keys(m.TOM_DO_TIPO)", "avisos.js")) == sorted(ids)
    # Cada tipo tem icone no Inicio.
    inicio = _fonte("components", "AvisosRecentes.jsx")
    bloco = inicio[inicio.index("const ICONE_DO_TIPO"):inicio.index("};", inicio.index("const ICONE_DO_TIPO"))]
    assert sorted(re.findall(r"^\s+(\w+): \w+,$", bloco, re.M)) == sorted(ids)
    # O formulario mostra os tipos na ordem do motor, marcados como o padrao.
    tela = avisos.para_a_tela(TENANT, agora=AGORA, data_dir=pasta)
    marcados = _js(f"m.tiposParaMarcar({json.dumps(tela)}).map((t) => [t.id, t.marcado])", "avisos.js")
    assert marcados == [[t.id, avisos.eventos_padrao()[t.id]] for t in avisos.TIPOS]


@precisa_node
def test_a_caixa_muda_antes_de_o_motor_responder(pasta):
    """A escolha aparece na hora, e so a de ligar e a dos tipos: servidor e
    token esperam o motor dizer se valeram."""
    avisos.guardar(TENANT, {"topico": "virtu-teste-abc123", "ligado": True}, data_dir=pasta)
    tela = avisos.para_a_tela(TENANT, agora=AGORA, data_dir=pasta)
    r = _js(f"""(() => {{
      const t = {json.dumps(tela)};
      const sem = m.comEscolha(t, {{ eventos: {{ postou: false }} }});
      const desligado = m.comEscolha(t, {{ ligado: false }});
      const servidor = m.comEscolha(t, {{ servidor: 'https://outro.exemplo' }});
      return {{
        postou: m.tiposParaMarcar(sem).find((x) => x.id === 'postou').marcado,
        outros: m.tiposParaMarcar(sem).filter((x) => x.id !== 'postou').map((x) => x.marcado),
        original: t.config.eventos.postou,
        ligado: desligado.config.ligado,
        servidor: servidor.config.servidor,
        vazio: m.comEscolha(null, {{ ligado: true }}),
      }};
    }})()""", "avisos.js")
    padrao = avisos.eventos_padrao()
    assert r["postou"] is False
    assert r["outros"] == [padrao[t.id] for t in avisos.TIPOS if t.id != "postou"]
    assert r["original"] is True  # a tela de antes nao e mexida
    assert r["ligado"] is False
    assert r["servidor"] == tela["config"]["servidor"]
    assert r["vazio"] is None
    # E o formulario a usa, voltando atras quando o motor recusa.
    fonte = _fonte("components", "AvisosNoCelular.jsx")
    assert "setTela((t) => comEscolha(t, mudancas))" in fonte
    assert "if (!data) setTela(antes)" in fonte


@precisa_node
def test_a_tela_dos_avisos_com_o_motor_de_verdade(pasta):
    vazia = avisos.para_a_tela(TENANT, agora=AGORA, data_dir=pasta)
    assert _js(f"m.situacaoDosAvisos({json.dumps(vazia)})", "avisos.js") == "sem-topico"
    assert _js("m.situacaoDosAvisos(null)", "avisos.js") == "motor-antigo"

    avisos.guardar(TENANT, {"topico": "virtu-teste-abc123", "ligado": True}, data_dir=pasta)
    avisos.avisar(TENANT, "postou", "Postou no YouTube", "Gato pula o muro · @canal",
                  link="https://youtube.com/shorts/abc", agora=AGORA - timedelta(minutes=30),
                  data_dir=pasta)
    avisos.avisar(TENANT, "falhou", "Um post não saiu", "Gato pula o muro · @canal",
                  painel="/canais/x/agenda", agora=AGORA - timedelta(minutes=10), data_dir=pasta)
    tela = avisos.para_a_tela(TENANT, agora=AGORA, data_dir=pasta)
    r = _js(f"""(() => {{
      const t = {json.dumps(tela)};
      return {{
        situacao: m.situacaoDosAvisos(t),
        link: m.linkDoTopico(t.config.servidor, t.config.topico),
        envio: m.resumoDoEnvio(t.envio),
        recentes: m.avisosDoInicio(t, 5).map((a) => [a.tipo, m.destinoDoAviso(a)]),
      }};
    }})()""", "avisos.js")
    assert r["situacao"] == "ligado"
    assert r["link"] == "https://ntfy.sh/virtu-teste-abc123"
    assert r["envio"] == f"0 de {avisos.POR_DIA_PADRAO} avisos hoje"
    # O mais novo primeiro; o que tem tela do painel leva a ela, o post leva ao post.
    assert r["recentes"] == [["falhou", {"href": "/canais/x/agenda", "externo": False}],
                             ["postou", {"href": "https://youtube.com/shorts/abc", "externo": True}]]
    # O token nunca volta para a tela.
    avisos.guardar(TENANT, {"token": "tk-" + "a" * 30}, data_dir=pasta)
    tela = avisos.para_a_tela(TENANT, agora=AGORA, data_dir=pasta)
    assert "tk-" not in json.dumps(tela)
    assert tela["config"]["token"] == {"tem": True, "final": "aaaa"}


@precisa_node
def test_o_destino_do_aviso_so_aceita_o_que_e_seguro():
    casos = [{"painel": "//outro.site/x"}, {"painel": "canais/x"}, {"link": "http://youtu.be/x"},
             {"link": "javascript:alert(1)"}, {}]
    assert _js(f"{json.dumps(casos)}.map((a) => m.destinoDoAviso(a))", "avisos.js") == [None] * 5
    # O "postou" traz o post e a Agenda: quem toca quer ver o post no ar. Um
    # link que nao e https cai na tela do painel.
    ambos = [{"painel": "/agenda", "link": "https://youtube.com/shorts/x"},
             {"painel": "/agenda", "link": "http://youtube.com/shorts/x"}]
    assert _js(f"{json.dumps(ambos)}.map((a) => m.destinoDoAviso(a))", "avisos.js") == [
        {"href": "https://youtube.com/shorts/x", "externo": True},
        {"href": "/agenda", "externo": False}]


@precisa_node
def test_o_envio_e_o_vigia_em_frases():
    envio = {"hoje": 80, "por_dia": 80, "bloqueado_ate": "2026-12-08T00:00:00+00:00",
             "ultimo_erro": {"codigo": "limite_do_dia"}}
    assert _js(f"m.resumoDoEnvio({json.dumps(envio)}, {BRASIL})", "avisos.js") == \
        "80 de 80 avisos hoje; o envio volta às 21:00"
    assert _js(f"m.fraseDoUltimoErro({json.dumps(envio)})", "avisos.js") == \
        _js("m.RESULTADOS.limite_do_dia", "avisos.js")
    vigia = {"alvo_em": "2026-12-07T22:00:00+00:00", "dispara_em": "2026-12-07T22:30:00+00:00",
             "titulo": "Gato pula o muro", "plataforma": "youtube", "handle": "canal"}
    assert _js(f"m.fraseDoVigia({json.dumps(vigia)}, {BRASIL})", "avisos.js") == (
        "Se o programa não estiver rodando às 19:00, na hora de “Gato pula o muro” no YouTube "
        "@canal, o celular recebe o aviso às 19:30, mesmo com este computador desligado.")
    assert "Sem post agendado" in _js("m.fraseDoVigia(null)", "avisos.js")


# --------------------------------------------------------------------------- #
# Uso e limites, com as formas que o motor monta
# --------------------------------------------------------------------------- #

@precisa_node
def test_as_ias_com_os_numeros_da_cascata(tmp_path, monkeypatch):
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path))
    monkeypatch.setenv("GROQ_API_KEY", "gsk_teste")
    monkeypatch.setenv("GEMINI_API_KEY", "teste")
    for var in ("LLM_CASCADE", llm_cascade.VARIAVEL_DO_PRIMEIRO):
        monkeypatch.delenv(var, raising=False)
    provedores = llm_cascade.describe()["providers"]
    linhas = {l["id"]: l for l in _js(f"m.linhasDaIA({json.dumps(provedores)})", "uso.js")}
    groq = next(p for p in provedores if p["id"] == "groq")
    # "200 mil": o numero grande sai compacto, como nas analises.
    teto = _js(f"m.numero({groq['tokens_per_day']})", "uso.js")
    assert linhas["groq"]["texto"] == f"0 de {teto} tokens"
    # O Gemini nao publica teto: a linha diz so o que foi usado.
    assert linhas["gemini"]["texto"] == "0 chamadas hoje, sem teto publicado"
    assert linhas["gemini"]["treina"] is True and linhas["groq"]["treina"] is False
    assert all(l["nivel"] == "ok" for l in linhas.values())


@precisa_node
def test_a_linha_da_ia_e_a_do_teto_mais_perto_de_acabar():
    """O Groq conta tokens E chamadas por dia, e quem tira a IA do dia e o que
    acaba primeiro. O `ready` falso pelo teto POR MINUTO nao pinta a barra."""
    p = {"id": "groq", "label": "Groq", "tokens_today": 20000, "tokens_per_day": 200000,
         "calls_today": 900, "calls_per_day": 1000, "ready": False, "trains_on_data": False}
    linha = _js(f"m.linhasDaIA([{json.dumps(p)}])[0]", "uso.js")
    assert linha["unidade"] == "chamadas" and linha["texto"] == "900 de 1.000 chamadas"
    assert linha["nivel"] == "quase"
    calmo = {**p, "calls_today": 10}
    assert _js(f"m.linhasDaIA([{json.dumps(calmo)}])[0].nivel", "uso.js") == "ok"
    cheio = {**p, "tokens_today": 200000, "calls_today": 10}
    assert _js(f"m.linhasDaIA([{json.dumps(cheio)}])[0].nivel", "uso.js") == "cheio"


@precisa_node
def test_quem_pode_treinar_sai_numa_frase_so(tmp_path, monkeypatch):
    """A frase das IAs que treinam com o que se manda vem do `trains_on_data`
    da cascata, com "e" antes do ultimo nome."""
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path))
    for var in ("GROQ_API_KEY", "GEMINI_API_KEY", "MISTRAL_API_KEY"):
        monkeypatch.setenv(var, "teste")
    for var in ("LLM_CASCADE", llm_cascade.VARIAVEL_DO_PRIMEIRO):
        monkeypatch.delenv(var, raising=False)
    provedores = llm_cascade.describe()["providers"]
    treinam = [p["label"] for p in provedores if p["trains_on_data"]]
    assert len(treinam) >= 3  # os dois Gemini e o Mistral
    frase = _js(f"m.fraseDosQueTreinam(m.linhasDaIA({json.dumps(provedores)}))", "uso.js")
    assert frase == f"{', '.join(treinam[:-1])} e {treinam[-1]} podem usar o que você manda para treinar."
    assert _js("m.emLista(['A'])", "uso.js") == "A"
    assert _js("m.emLista(['A', 'B'])", "uso.js") == "A e B"
    assert _js("m.emLista([])", "uso.js") == ""
    um = [{"nome": "Mistral", "treina": True}, {"nome": "Groq", "treina": False}]
    assert _js(f"m.fraseDosQueTreinam({json.dumps(um)})", "uso.js") == \
        "Mistral pode usar o que você manda para treinar."
    assert _js("m.fraseDosQueTreinam([{ nome: 'Groq', treina: false }])", "uso.js") is None


@precisa_node
def test_o_youtube_com_a_cota_de_verdade(tmp_path, monkeypatch):
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path))
    for var in ("YOUTUBE_UPLOADS_DAILY", "YOUTUBE_QUOTA_DAILY"):
        monkeypatch.delenv(var, raising=False)
    estado = quota.estado()
    linhas = _js(f"m.linhasDoYouTube({json.dumps(estado)})", "uso.js")
    assert [l["id"] for l in linhas] == ["envios", "buscas", "unidades"]
    assert linhas[0]["texto"] == f"0 de {estado['uploads_por_dia']} vídeos"
    assert estado["teto"] == 10_000
    assert linhas[2]["texto"] == "0 de 10 mil unidades"
    # A hora em que a cota zera vem pronta do motor.
    assert _js(f"m.horaLocal({json.dumps(estado['zera_em'])})", "saude.js")


@precisa_node
def test_o_disco_e_os_numeros():
    GB = 1024 ** 3
    pouco = _js(f"m.resumoDoDisco({{ livre: {2 * GB}, total: {100 * GB}, projetos: {int(3.5 * GB)}, "
                "minimo_gb: 5 })", "uso.js")
    assert pouco["pouco"] is True and pouco["nivel"] == "cheio"
    assert pouco["texto"] == "2 GB livres de 100 GB"
    assert pouco["minimo"] == "5 GB" and pouco["projetos"] == "os projetos ocupam 3,5 GB"
    folga = _js(f"m.resumoDoDisco({{ livre: {60 * GB}, total: {100 * GB}, minimo_gb: 2.5 }})", "uso.js")
    assert folga["pouco"] is False and folga["nivel"] == "ok" and folga["minimo"] == "2,5 GB"
    assert _js("m.resumoDoDisco({ livre: null })", "uso.js") is None
    numeros = _js("[m.numero(1284), m.numero(12900), m.numero(4200000), m.numero(null), "
                  f"m.bytes({830 * 1024 ** 2}), m.bytes({int(1.2 * GB)}), m.bytes(2048)]", "uso.js")
    assert numeros == ["1.284", "12,9 mil", "4,2 mi", "—", "830 MB", "1,2 GB", "2 KB"]


# --------------------------------------------------------------------------- #
# A conexao vencida no cartao da conta
# --------------------------------------------------------------------------- #

@precisa_node
def test_a_conexao_vencida_vira_conectar_de_novo():
    contas = [
        {"platform": "youtube", "conexao": {"publicar": False, "publicar_vencido": True, "medir": True,
                                            "medir_vencido": False, "organizar": False,
                                            "tipos": ["publicar", "medir", "organizar"]}},
        {"platform": "tiktok", "conexao": {"publicar": False, "publicar_vencido": True, "medir": False,
                                           "medir_vencido": True, "tipos": ["publicar", "medir"]}},
        # O Instagram tem o dele, no token colado.
        {"platform": "instagram", "conexao": {"publicar": False, "medir": False, "medir_vencido": True,
                                              "tipos": ["medir"], "token": True}},
        # Um programa de antes da 7.11 nao manda `*_vencido`.
        {"platform": "youtube", "conexao": {"publicar": False, "medir": False}},
    ]
    assert _js(f"{json.dumps(contas)}.map((c) => m.tiposVencidos(c))", "conexoes.js") == \
        [["publicar"], ["publicar", "medir"], [], []]
    frase = _js("m.fraseDoVencido('publicar', 'YouTube')", "conexoes.js")
    assert frase.startswith("O YouTube recusou a autorização de publicar") and "fila manual" in frase
    assert _js("m.fraseDoVencido('organizar', 'YouTube')", "conexoes.js") is None
    # As chaves sao as que o motor manda.
    fila = (RAIZ / "publish_queue.py").read_text(encoding="utf-8")
    assert '"publicar_vencido": venceu' in fila and '"medir_vencido": medir == "vencido"' in fila


# --------------------------------------------------------------------------- #
# As telas
# --------------------------------------------------------------------------- #

def test_as_configuracoes_tem_os_avisos_e_o_uso_de_verdade():
    pagina = _fonte("pages", "Configuracoes.jsx")
    assert "{ id: 'avisos', rotulo: 'avisos no celular', icone: Bell }" in pagina
    assert '<Secao id="avisos"' in pagina and "<AvisosNoCelular />" in pagina
    assert "import UsoELimites from '../components/UsoELimites';" in pagina
    # O "em breve" do uso saiu: os numeros chegaram.
    assert "EmBreve" not in pagina
    uso = _fonte("components", "UsoELimites.jsx")
    assert "apiFetch('/api/uso')" in uso and "res.status === 404" in uso


def test_o_inicio_mostra_a_saude_e_os_avisos():
    inicio = _fonte("pages", "Inicio.jsx")
    assert "<SaudeNoInicio />" in inicio and "<AvisosRecentes />" in inicio
    assert "apiFetch('/api/saude')" in _fonte("components", "SaudeNoInicio.jsx")
    assert "apiFetch('/api/avisos')" in _fonte("components", "AvisosRecentes.jsx")


def test_a_lista_de_contas_pede_a_saude_so_onde_mostra():
    tab = _fonte("components", "PublicacoesTab.jsx")
    assert "const querSaude = secoes.includes('contas');" in tab
    assert "querSaude ? apiFetch('/api/saude')" in tab
    assert "itensPara(daSaude, { semVencido: true })" in tab
    assert "tiposVencidos(conta)" in _fonte("components", "ConexaoDaConta.jsx")


def test_as_ferramentas_levam_ao_estilo_do_canal():
    """O "em breve" dos estilos de criacao ficou para tras quando a 7.7 chegou."""
    ferramentas = _fonte("pages", "Ferramentas.jsx")
    assert "EmBreve" not in ferramentas
    assert 'aba="criar"' in ferramentas and 'aba="automacao"' in ferramentas
    assert "hrefDe(`/canais/${c.id}/${aba}`)" in ferramentas


def test_os_enderecos_que_a_tela_chama_existem_no_motor():
    app = pytest.importorskip("app")
    rotas = {getattr(r, "path", None) for r in app.app.routes}
    for caminho in ("/api/avisos", "/api/avisos/sortear", "/api/avisos/testar", "/api/saude", "/api/uso"):
        assert caminho in rotas, caminho
    componentes = "".join(_fonte("components", nome) for nome in (
        "AvisosNoCelular.jsx", "AvisosRecentes.jsx", "SaudeNoInicio.jsx", "UsoELimites.jsx"))
    chamados = set(re.findall(r"['`](/api/[a-z/]+)['`]", componentes))
    assert chamados <= rotas | {"/api/contas"}, chamados - rotas
