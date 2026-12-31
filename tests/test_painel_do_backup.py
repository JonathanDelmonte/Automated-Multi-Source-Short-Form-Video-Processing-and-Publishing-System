"""O backup no painel (etapa 7.12).

As regras de `lib/backup.js` rodam no `node` de verdade (sem node, pula) contra o
motor: os codigos que a tela traduz sao os que `copias.py`, `copias_fora.py` e o
`app.py` mandam, lidos na fonte -- um codigo sem frase seria "nao deu certo" na
hora em que a pessoa mais precisa saber o que houve. A resposta de verdade do
`/api/backup` passa por elas em `test_backup_no_motor.py`, onde o motor sobe.
O resto e a forma das telas, lida na fonte.
"""
import ast
import json
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

import copias
import copias_fora

RAIZ = Path(__file__).resolve().parent.parent
SRC = RAIZ / "dashboard" / "src"
NODE = shutil.which("node")
precisa_node = pytest.mark.skipif(not NODE, reason="sem node nesta maquina")

HOJE = "2026-12-31"
#: A tela conta como o Windows: 1 GB sao 1024 MB.
MB, GB = 1024 ** 2, 1024 ** 3
#: O relogio da tela e o do navegador; o teste fixa Brasilia.
BRASIL = "{ agora: new Date('2026-12-31T15:00:00Z'), fusoMin: -180 }"


def _js(expressao):
    caminho = (SRC / "lib" / "backup.js").as_uri()
    codigo = (f"import * as m from {json.dumps(caminho)};\n"
              f"const r = {expressao};\n"
              f"console.log(JSON.stringify(r === undefined ? null : r));\n")
    saida = subprocess.run([NODE, "--input-type=module", "-e", codigo],
                           capture_output=True, encoding="utf-8", check=True, timeout=60).stdout
    return json.loads(saida)


def _fonte(*partes):
    return SRC.joinpath(*partes).read_text(encoding="utf-8")


def _telas():
    return {p.name: p.read_text(encoding="utf-8")
            for p in sorted((SRC / "components" / "backup").glob("*.jsx"))}


# --------------------------------------------------------------------------- #
# Todo codigo do motor tem frase
# --------------------------------------------------------------------------- #

def _constantes(no):
    if isinstance(no, ast.Constant) and isinstance(no.value, str):
        return {no.value}
    if isinstance(no, ast.IfExp):
        return _constantes(no.body) | _constantes(no.orelse)
    return set()


def _codigos_de(arquivo, *chamadas):
    """O primeiro argumento, quando e texto, de cada chamada a estes nomes."""
    saida = set()
    for no in ast.walk(ast.parse((RAIZ / arquivo).read_text(encoding="utf-8"))):
        if isinstance(no, ast.Call) and no.args:
            nome = getattr(no.func, "attr", None) or getattr(no.func, "id", None)
            if nome in chamadas:
                saida |= _constantes(no.args[0])
    return saida


def _o_que_devolve(arquivo, funcao):
    """Os textos de cada `return` da funcao."""
    for no in ast.walk(ast.parse((RAIZ / arquivo).read_text(encoding="utf-8"))):
        if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)) and no.name == funcao:
            return set().union(*(_constantes(r.value) for r in ast.walk(no)
                                 if isinstance(r, ast.Return) and r.value is not None))
    raise AssertionError(f"{funcao} saiu de {arquivo}")


AO_FAZER = _codigos_de("copias.py", "CopiaFalhou") | _codigos_de("app.py", "CopiaFalhou")
IMPEDIMENTOS = _o_que_devolve("app.py", "_por_que_nao_volta")
SITUACOES = (_o_que_devolve("copias_fora.py", "situacao")
             | _o_que_devolve("app.py", "_situacao_do_lugar"))
CODIGOS = (AO_FAZER | IMPEDIMENTOS | (SITUACOES - {"ok"})
           | _codigos_de("copias.py", "CopiaInvalida") | _codigos_de("app.py", "CopiaInvalida")
           | _codigos_de("copias_fora.py", "LugarInvalido")
           | _codigos_de("app.py", "_recusa_do_backup"))


def test_a_leitura_da_fonte_achou_os_codigos():
    """Se a forma do motor mudar e a leitura passar a nao achar nada, os testes de
    baixo ficariam verdes sem conferir nada."""
    assert {"nao_e_copia", "corrompida", "versao_nova", "banco_quebrado", "relativo",
            "pelo_atalho", "faltam", "trazendo", "sem_marca", "demorou", "sem_acesso",
            "postando"} <= CODIGOS
    assert AO_FAZER == {"banco_quebrado", "sem_espaco", "gravar"}
    assert IMPEDIMENTOS == {"voltando", "banco_externo", "jobs", "postando", "automacao",
                            "atualizando"}
    assert SITUACOES == {"ok", "sem_lugar", "sumiu", "sem_marca", "demorou", "erro"}


@precisa_node
def test_todo_codigo_do_motor_tem_a_frase_dele():
    erros = _js("m.ERROS")
    assert CODIGOS <= set(erros), CODIGOS - set(erros)
    for codigo, frase in erros.items():
        assert frase[0].isupper() and frase.endswith("."), (codigo, frase)
    # E a tela os le dentro do `detail`, que e onde o motor os poe.
    for codigo in sorted(CODIGOS):
        assert _js(f"m.mensagemDoErro({{ erro: {json.dumps(codigo)} }})") == erros[codigo]


@precisa_node
def test_a_recusa_que_a_tela_nao_conhece_ainda_diz_alguma_coisa():
    assert _js("[m.mensagemDoErro({ erro: 'novidade' }), m.mensagemDoErro(undefined), "
               "m.mensagemDoErro('Mande o arquivo .zip da cópia.')]") == [
        "Não deu certo. Tente de novo.", "Não deu certo. Tente de novo.",
        "Mande o arquivo .zip da cópia."]


@precisa_node
def test_o_banco_com_defeito_e_o_de_agora_ou_o_da_copia():
    """O mesmo codigo, em duas horas: fazendo a copia, e o banco do programa que esta
    quebrado; conferindo uma, e o de dentro dela."""
    fazer = _js("m.mensagemDoErro({ erro: 'banco_quebrado' }, { aoFazer: true })")
    conferir = _js("m.mensagemDoErro({ erro: 'banco_quebrado' })")
    assert "banco do programa" in fazer and "dentro desta cópia" in conferir
    for codigo in sorted(AO_FAZER):
        resumo = _js(f"m.resumoDasCopias({{ horas: 6, copias: [], erro: {{ codigo: '{codigo}' }} }})")
        assert resumo["nivel"] == "problema"
        assert resumo["texto"] == _js(f"m.mensagemDoErro({{ erro: '{codigo}' }}, {{ aoFazer: true }})")


@precisa_node
def test_todo_impedimento_diz_o_que_esperar():
    for codigo in sorted(IMPEDIMENTOS):
        assert _js(f"m.fraseDoImpedimento('{codigo}')") == _js(f"m.IMPEDIMENTOS['{codigo}']")
    assert _js("m.fraseDoImpedimento(null)") is None
    assert "Tente de novo" in _js("m.fraseDoImpedimento('novidade')")


# --------------------------------------------------------------------------- #
# As copias deste computador
# --------------------------------------------------------------------------- #

@precisa_node
def test_o_nome_de_cada_motivo():
    assert set(_js("m.MOTIVOS")) == set(copias.MOTIVOS)


@precisa_node
@pytest.mark.parametrize("copia, esperado", [
    ({"dia": "2026-12-31", "hora": "14:03:22"}, "hoje às 14:03"),
    ({"dia": "2026-12-30", "hora": "09:00:00"}, "ontem às 09:00"),
    ({"dia": "2026-12-12", "hora": "23:59:59"}, "12/12 às 23:59"),
    ({"dia": "2025-12-31", "hora": "08:15:00"}, "31/12/2025 às 08:15"),
    # A que veio num arquivo traz a hora escrita, no relogio de quem a fez.
    ({"hora_local": "30/12/2026 07:05"}, "ontem às 07:05"),
    ({"hora_local": None, "feita_em": "2026-12-30T10:05:00Z"}, ""),
    ({}, ""),
])
def test_quando_a_copia_foi_feita(copia, esperado):
    assert _js(f"m.quandoDaCopia({json.dumps(copia)}, '{HOJE}')") == esperado


@precisa_node
def test_a_hora_da_lista_e_a_do_nome_do_arquivo():
    """O nome ja esta no relogio de quem usa: converter de novo, na tela, tiraria
    tres horas de quem esta em Brasilia."""
    nome = copias.nome_da_copia(datetime(2026, 12, 31, 17, 3, 22, tzinfo=timezone.utc),
                                timezone.utc, "mao")
    lida = copias.ler_nome(nome)
    assert _js(f"m.quandoDaCopia({json.dumps(lida)}, '{HOJE}')") == "hoje às 17:03"


@precisa_node
def test_o_resumo_diz_a_ultima_copia_ou_por_que_nao_ha():
    ultima = {"dia": HOJE, "hora": "14:03:22", "bytes": 2 * MB, "motivo": "dia"}
    casos = _js(f"""[
        m.resumoDasCopias({{ horas: 6, copias: [{json.dumps(ultima)}] }}, '{HOJE}'),
        m.resumoDasCopias({{ horas: 6, copias: [] }}, '{HOJE}'),
        m.resumoDasCopias({{ horas: 0, copias: [] }}, '{HOJE}'),
        m.resumoDasCopias({{ horas: 0, copias: [{json.dumps(ultima)}] }}, '{HOJE}'),
    ]""")
    assert casos[0] == {"nivel": "ok", "texto": "Última cópia: hoje às 14:03 (2 MB)."}
    assert casos[1]["nivel"] == "espera"
    # Desligada: quem desligou precisa saber que so ha as que ele fizer.
    assert [c["nivel"] for c in casos[2:]] == ["atencao", "atencao"]
    assert all("BACKUP_HORAS=0" in c["texto"] for c in casos[2:])
    assert "BACKUP_HORAS" in (RAIZ / "app.py").read_text(encoding="utf-8")


@precisa_node
def test_no_docker_o_caminho_do_container_nao_aparece():
    tela = json.dumps({"pasta": "/app/data/backup"})
    assert _js(f"m.ondeFicam({tela}, 'docker')") == "data\\backup, dentro da pasta do projeto"
    assert _js(f"m.ondeFicam({tela}, 'ajudante')") == "/app/data/backup"


# --------------------------------------------------------------------------- #
# O segundo lugar
# --------------------------------------------------------------------------- #

def _lugar(situacao="ok", volta=None, **mais):
    return {"situacao": situacao, "mostrar": "D:\\Backup", "por": "site", "ultima_volta": volta,
            "opcoes": {"segredos": False, "projetos": False, "originais": False},
            "levando": False, "feitos": 0, "total": 0, "mesmo_disco": False, **mais}


def _estado(lugar):
    return _js(f"m.estadoDoLugar({json.dumps(lugar)}, {BRASIL})")


@precisa_node
def test_toda_situacao_do_lugar_tem_frase_propria():
    frases = {s: _estado(_lugar(s))["texto"] for s in sorted(SITUACOES)}
    assert len(set(frases.values())) == len(SITUACOES), frases
    assert "só neste computador" in frases["sem_lugar"]
    assert _estado(_lugar("sem_marca"))["nivel"] == "problema"


@precisa_node
def test_quem_escolheu_pelo_atalho_volta_a_ele():
    for situacao, arquivo in (("sumiu", "subir.bat"), ("sem_marca", "backup.bat")):
        assert arquivo in _estado(_lugar(situacao, por="atalho"))["texto"]
        assert ".bat" not in _estado(_lugar(situacao))["texto"]
        assert (RAIZ / "atalhos" / arquivo).exists()


@precisa_node
def test_a_ultima_visita_ao_lugar():
    volta = {"quando": "2026-12-31T14:59:30+00:00", "situacao": "ok", "copias": 12,
             "livre": 10**10}
    assert _estado(_lugar(volta=volta)) == {
        "nivel": "ok", "texto": "12 cópias guardadas lá. Conferida agora há pouco."}
    assert _estado(_lugar(volta={**volta, "copias": 1}))["texto"].startswith("1 cópia guardada lá.")
    assert _estado(_lugar())["nivel"] == "espera"
    ruins = {s: _estado(_lugar(volta={**volta, "situacao": s}))
             for s in ("sem_espaco", "so_leitura", "erro", "sumiu")}
    assert [ruins[s]["nivel"] for s in ("sem_espaco", "so_leitura", "erro")] == [
        "problema", "problema", "atencao"]
    # Sumiu na ultima visita, e agora esta la: voltou.
    assert ruins["sumiu"]["nivel"] == "espera"


@precisa_node
def test_o_video_que_nao_cabe_nao_e_a_copia_que_nao_foi(tmp_path):
    """`do_espelho`: as copias chegaram. "A pasta esta cheia" faria a pessoa achar
    que esta sem backup."""
    volta = {"quando": "2026-12-31T14:59:30+00:00", "situacao": "sem_espaco", "copias": 12,
             "do_espelho": True, "livre": 5 * 10**8,
             "espelho": {"situacao": "sem_espaco", "projetos": 9, "em_dia": 4}}
    lugar = _lugar(volta=volta, opcoes={"segredos": False, "projetos": True, "originais": False})
    assert _estado(lugar)["nivel"] == "ok"
    espelho = _js(f"m.estadoDoEspelho({json.dumps(lugar)})")
    assert espelho == {"nivel": "problema", "texto": "Os cortes não cabem mais lá: 4 de 9 projetos foram."}
    # Quem deixa a marca e o motor.
    assert "do_espelho=True" in (RAIZ / "copias_fora.py").read_text(encoding="utf-8")
    inicio = _js(f"m.assuntoDoInicio({{ lugar: {json.dumps(lugar)} }}, {BRASIL})")
    assert inicio["nivel"] == "problema" and "cortes não cabem" in inicio["texto"]


@precisa_node
def test_o_espelho_so_fala_quando_a_pessoa_o_ligou():
    com = {"segredos": False, "projetos": True, "originais": False}
    volta = {"quando": "2026-12-31T14:59:30+00:00", "situacao": "ok", "copias": 3}

    def espelho(**mais):
        lugar = _lugar(volta={**volta, **mais.pop("volta", {})}, **{"opcoes": com, **mais})
        return _js(f"m.estadoDoEspelho({json.dumps(lugar)})")
    assert espelho(opcoes={**com, "projetos": False}) is None
    assert espelho(situacao="sumiu") is None
    assert espelho(levando=True, feitos=2, total=9)["texto"] == "Levando os cortes: projeto 3 de 9."
    assert espelho(levando=True, feitos=9, total=9)["texto"] == "Levando os cortes: projeto 9 de 9."
    assert espelho()["nivel"] == "espera"
    situacoes = {}
    for s in ("ok", "pausado", "sem_espaco", "so_leitura", "sumiu", "sem_marca", "erro"):
        situacoes[s] = espelho(volta={"espelho": {"situacao": s, "projetos": 9, "em_dia": 4}})
    assert situacoes["ok"] == {"nivel": "espera", "texto": "Os cortes de 4 de 9 projetos estão lá. "
                                                          "Os outros vão na próxima volta."}
    novo = espelho(volta={"espelho": {"situacao": "ok", "projetos": 1, "em_dia": 0}})
    assert novo == {"nivel": "espera", "texto": "Os cortes vão na próxima volta."}
    assert situacoes["pausado"]["nivel"] == "espera"
    assert situacoes["sem_espaco"]["nivel"] == situacoes["so_leitura"]["nivel"] == "problema"
    assert situacoes["erro"]["nivel"] == "atencao"
    tudo = espelho(volta={"espelho": {"situacao": "ok", "projetos": 9, "em_dia": 9}})
    assert tudo == {"nivel": "ok", "texto": "Os cortes de 9 projetos estão lá."}


@precisa_node
def test_as_opcoes_sao_as_do_motor_e_o_original_pede_o_corte():
    opcoes = _js("m.OPCOES")
    assert {o["id"] for o in opcoes} == set(copias_fora.OPCOES)
    assert [o.get("precisa") for o in opcoes if o["id"] == "originais"] == ["projetos"]
    segredos = next(o for o in opcoes if o["id"] == "segredos")
    assert "publicar nas suas contas" in segredos["descricao"]
    # O que ela diz do projeto apagado e o prazo do motor.
    projetos = next(o for o in opcoes if o["id"] == "projetos")
    dias = re.search(r"por (\d+) dias", projetos["descricao"]).group(1)
    assert int(dias) == copias_fora.DIAS_DO_APAGADO


@precisa_node
def test_o_espaco_antes_de_marcar_os_videos():
    medido = json.dumps({"projetos": 9, "bytes": int(3.4 * GB), "bytes_originais": 0})
    assert _js(f"m.tamanhoDaOpcao('projetos', {medido})") == "3,4 GB"
    assert _js(f"m.tamanhoDaOpcao('originais', {medido})") is None
    assert _js("m.tamanhoDaOpcao('projetos', null)") is None
    com = {"segredos": False, "projetos": True, "originais": False}
    nuvem = _lugar(mostrar="C:\\Users\\User\\OneDrive\\Backup", mesmo_disco=True, opcoes=com)
    assert "conta" in _js(f"m.avisoDoEspaco({json.dumps(nuvem)}, {medido})")
    # A pasta da nuvem fica no disco daqui E na nuvem: o aviso do disco nao e dela.
    assert _js(f"m.avisoDoMesmoDisco({json.dumps(nuvem)})") is None
    assert "mesmo disco" in _js(f"m.avisoDoMesmoDisco({json.dumps(_lugar(mesmo_disco=True))})")
    cheio = _lugar(volta={"situacao": "ok", "livre": GB}, opcoes=com)
    assert _js(f"m.avisoDoEspaco({json.dumps(cheio)}, {medido})") == "Há 1 GB livres lá."


@precisa_node
def test_as_sugestoes_viram_botoes():
    lugares = [{"nome": "OneDrive", "pasta": "C:\\Users\\eu\\OneDrive", "tipo": "nuvem"},
               {"nome": "Disco D:", "pasta": "D:\\", "tipo": "externo", "livre": 500 * GB}]
    assert [s["detalhe"] for s in _js(f"m.sugestoes({json.dumps(lugares)})")] == [
        "nuvem", "disco externo · 500 GB livres"]
    # Todo tipo que o motor sabe achar tem nome aqui.
    tipos = set(re.findall(r'"(nuvem|externo|rede|disco)"',
                           (RAIZ / "copias_fora.py").read_text(encoding="utf-8")))
    assert tipos == {"nuvem", "externo", "rede", "disco"}
    for tipo in tipos:
        assert _js(f"m.sugestoes([{{ tipo: '{tipo}' }}])[0].detalhe")


# --------------------------------------------------------------------------- #
# O que da para trazer de volta
# --------------------------------------------------------------------------- #

@precisa_node
def test_as_copias_de_outra_instalacao_e_as_daqui_que_so_estao_la():
    a, b = ({"nome": f"virtu-clips_2026-12-{d}_10-00-00_dia.zip"} for d in (30, 31))
    grupos = _js(f"""m.paraVoltar([
        {{ id: 'desde-2026-12-31-aa11', esta: true, daqui: true, copias: [{json.dumps(b)}, {json.dumps(a)}], projetos: 4 }},
        {{ id: 'desde-2026-09-12-bb22', daqui: false, copias: [{json.dumps(a)}], projetos: 8 }},
        {{ id: 'desde-2026-10-01-cc33', daqui: false, copias: [], projetos: 2 }},
        {{ id: 'desde-2026-10-02-dd44', daqui: false, copias: [], projetos: 0 }},
        {{ id: 'desde-2026-10-03-ee55', esta: false, daqui: true, copias: [{json.dumps(b)}], projetos: 3 }},
    ], [{json.dumps(b)}])""")
    assert [(g["id"][-4:], g["nome"], len(g["copias"]), g["projetos"]) for g in grupos] == [
        ("aa11", "deste computador", 1, 4), ("bb22", "instalação de 12/09/2026", 1, 8),
        ("cc33", "instalação de 01/10/2026", 0, 2)]
    # Todas aqui: o grupo deste computador nao tem o que oferecer. Nem o nome que ele
    # tinha antes de trazer a copia de outro (ee55).
    assert _js(f"m.paraVoltar([{{ id: 'x', daqui: true, copias: [{json.dumps(a)}], projetos: 4 }}], "
               f"[{json.dumps(a)}])") == []
    # Dois computadores podem copiar no mesmo segundo: o nome igual nao e a mesma copia.
    (de_outro,) = _js(f"m.paraVoltar([{{ id: 'y', daqui: false, copias: [{json.dumps(a)}] }}], [{json.dumps(a)}])")
    assert len(de_outro["copias"]) == 1


@precisa_node
def test_o_nome_da_instalacao_sai_do_que_o_motor_escreve(tmp_path):
    id_ = copias.instalacao(str(tmp_path))
    ano, mes, dia = re.match(r"desde-(\d{4})-(\d{2})-(\d{2})-", id_).groups()
    assert _js(f"m.nomeDaInstalacao({{ id: '{id_}' }})") == f"instalação de {dia}/{mes}/{ano}"
    assert _js("m.nomeDaInstalacao({ id: 'x', daqui: true })") == "deste computador"


@precisa_node
def test_os_projetos_que_faltam_aqui():
    projetos = [{"id": "a", "aqui": True, "bytes": 9}, {"id": "b", "aqui": False, "bytes": GB},
                {"id": "c", "aqui": False, "bytes": None}]
    falta = _js(f"m.faltamAqui({json.dumps(projetos)})")
    assert [p["id"] for p in falta["projetos"]] == ["b", "c"]
    assert falta["texto"] == "2 projetos guardados lá não estão neste computador (1 GB)."
    assert falta["aviso"] is None
    assert _js("m.faltamAqui([])")["texto"] is None


@precisa_node
def test_o_projeto_que_nao_terminou_de_ir_e_dito_antes_de_trazer():
    def aviso(*incompletos, aqui=False):
        lista = [{"id": str(i), "aqui": aqui, "incompleto": x} for i, x in enumerate(incompletos)]
        return _js(f"m.faltamAqui({json.dumps(lista)})")["aviso"]
    assert aviso(True) == "Ele não terminou de ser guardado: volta com o que chegou lá."
    assert aviso(True, False) == "1 deles não terminou de ser guardado: volta com o que chegou lá."
    assert aviso(True, True, False) == (
        "2 deles não terminaram de ser guardados: voltam com o que chegou lá.")
    assert aviso(False, False) is None
    assert aviso(True, aqui=True) is None       # este computador tem o inteiro


@precisa_node
def test_o_andamento_de_quem_volta():
    def frase(**t):
        return _js(f"m.fraseDeTrazer({json.dumps(t)})")
    assert frase(rodando=True, feitos=2, total=9)["texto"] == "Trazendo: 3 de 9."
    feito = {"situacao": "ok", "trazidos": 1, "ja_estavam": 0, "faltaram": 0}
    assert frase(rodando=False, resultado=feito) == {"nivel": "ok", "texto": "1 projeto voltou."}
    assert frase(rodando=False, resultado={**feito, "trazidos": 0, "ja_estavam": 3})["texto"] == \
        "Todos já estavam aqui."
    faltou = frase(rodando=False, resultado={**feito, "situacao": "sem_espaco", "trazidos": 2,
                                             "faltaram": 5})
    assert faltou == {"nivel": "problema", "texto": "2 projetos voltaram. 5 não vieram: não há "
                                                    "espaço neste disco."}
    # O computador novo, com os vídeos ainda só na nuvem: a frase diz o que fazer.
    ilegiveis = frase(rodando=False, resultado={**feito, "situacao": "erro", "trazidos": 0,
                                                "faltaram": 5})["texto"]
    assert ilegiveis.startswith("5 não vieram: os arquivos não puderam ser lidos. Se a pasta é")
    assert "“Sempre manter neste dispositivo”" in ilegiveis
    assert frase(rodando=False, resultado=None) is None and _js("m.fraseDeTrazer(null)") is None


# --------------------------------------------------------------------------- #
# Voltar
# --------------------------------------------------------------------------- #

@precisa_node
def test_a_comparacao_usa_o_que_o_motor_conta(tmp_path):
    import sqlite3
    banco = tmp_path / "vazio.db"
    sqlite3.connect(banco).close()
    contadas = set(copias.contar(str(banco)))
    linhas = _js("m.comparar({ canais: 3, contas: 2 }, { canais: 3, contas: 4 })")
    assert {l["id"] for l in linhas} <= contadas and "com_senha" in contadas
    por_id = {l["id"]: l for l in linhas}
    assert por_id["canais"]["muda"] is False and por_id["contas"]["muda"] is True
    # O banco daqui nao abriu: "0" seria mentira.
    assert {l["agora"] for l in _js("m.comparar({ canais: 3 }, null)")} == {None}


@precisa_node
def test_os_avisos_antes_de_voltar():
    com = {"contagens": {"com_senha": 0}, "segredos": True}

    def avisos(copia, agora=None, outra=False):
        agora = {"com_senha": 0} if agora is None else agora
        resumo = {"copia": copia, "agora": agora or None, "de_outra": outra}
        return _js(f"m.avisosDaVolta({json.dumps(resumo)})")
    assert avisos(com) == []
    assert "feche o programa lá" in avisos(com, outra=True)[0]
    senha = avisos({**com, "contagens": {"com_senha": 1}})
    assert len(senha) == 1 and "pede o e-mail e a senha" in senha[0]
    # Quem ja tem senha fica com a dele: nada a avisar.
    assert avisos({**com, "contagens": {"com_senha": 1}}, agora={"com_senha": 1}) == []
    assert "não leva as chaves" in avisos({**com, "segredos": False})[0]
    assert any("não abriu" in a for a in avisos(com, agora={}))


@precisa_node
def test_o_que_o_programa_nao_tem_como_saber():
    """O banco daqui abre num computador novo, vazio: quem decide e de quem e a copia."""
    def avisos(pendentes=1, leu=True, outra=False):
        c = {"pendentes": [{"id": "p"}] * pendentes, "leu_o_de_agora": leu, "de_outra": outra}
        return _js(f"m.avisosDaConferencia({json.dumps(c)})")
    assert avisos() == []
    (nao_leu,) = avisos(leu=False)
    assert "olhe cada conta" in nao_leu
    olhe, feche = avisos(outra=True)
    assert olhe == nao_leu and "feche-o lá" in feche
    # Sem post nenhum com a hora passada nao ha o que olhar; o outro ainda postaria.
    assert avisos(pendentes=0, outra=True) == [feche] and avisos(pendentes=0, leu=False) == []


@precisa_node
def test_os_posts_sem_o_video_no_computador_novo():
    def frase(agenda, lista, tem_la=False):
        c = {"agenda": {"sem_video": [{"id": str(i)} for i in range(agenda)]},
             "pendentes": [{"id": "a", "tem_video": True}] + [
                 {"id": f"l{i}", "tem_video": False} for i in range(lista)]}
        return _js(f"m.fraseSemVideo(m.postsSemVideo({json.dumps(c)}), "
                   f"{{ temLa: {json.dumps(tem_la)} }})")
    assert frase(0, 0) is None
    assert frase(16, 5, True) == (
        "16 posts da agenda estão sem o vídeo neste computador, e sem ele o post falha na hora. "
        "Traga os projetos antes de terminar.")
    assert frase(1, 0).startswith("1 post da agenda está sem o vídeo")
    assert "escolha a pasta aqui embaixo" in frase(1, 0)
    assert frase(0, 1, True).startswith("1 post desta lista está sem o vídeo")
    assert frase(0, 2, True).startswith("2 posts desta lista estão sem o vídeo")
    assert _js("m.fraseSemVideo(m.postsSemVideo(null))") is None, "a lista ainda nao chegou"


@precisa_node
def test_o_que_a_tela_diz_enquanto_o_programa_volta():
    def frase(etapa, **mais):
        return _js(f"m.fraseDaVolta({json.dumps(etapa)}, {json.dumps(mais)})")
    assert "Guardando" in frase("guardando")
    assert "Feche o programa e abra de novo" in frase("esperando")
    assert "recarrega sozinha" in frase("reiniciando")
    assert "menu Iniciar" in frase("reiniciando", origem="ajudante", demorou=True)
    assert "subir.bat" in frase("reiniciando", origem="docker", demorou=True)
    # As tres etapas que o motor escreve.
    fonte = (RAIZ / "app.py").read_text(encoding="utf-8")
    assert all(f'"{e}"' in fonte for e in ("guardando", "reiniciando", "esperando"))


@precisa_node
@pytest.mark.parametrize("visto, resposta, esperado", [
    # A primeira resposta da pagina, com ou sem uma volta no passado.
    ({"etapa": None}, {"ok": True, "data": {}}, "aplicar"),
    ({"etapa": None}, {"ok": True, "data": {"restauracao": {"quando": "t1"}}}, "aplicar"),
    ({"etapa": None, "ultimaVolta": "t1"}, {"ok": True, "data": {"restauracao": {"quando": "t1"}}},
     "aplicar"),
    # Outra aba voltou uma copia: o que esta pagina sabe e do banco de antes.
    ({"etapa": None, "ultimaVolta": None}, {"ok": True, "data": {"restauracao": {"quando": "t1"}}},
     "recarregar"),
    ({"etapa": "reiniciando", "ultimaVolta": None}, {"ok": True, "data": {"voltando": None}},
     "recarregar"),
    ({"etapa": "reiniciando", "ultimaVolta": None},
     {"ok": True, "data": {"voltando": {"etapa": "reiniciando"}}}, "aplicar"),
    # Guardando, e nao deu: a tela so volta ao normal.
    ({"etapa": "guardando", "ultimaVolta": None}, {"ok": True, "data": {"voltando": None}},
     "aplicar"),
    # O motor saiu do ar (0 no site, 500 pelo proxy do painel do Docker).
    ({"etapa": "guardando", "ultimaVolta": None}, {"ok": False, "status": 0}, "reiniciando"),
    ({"etapa": "reiniciando", "ultimaVolta": None}, {"ok": False, "status": 500}, "reiniciando"),
    ({"etapa": "reiniciando", "ultimaVolta": None}, {"ok": False, "status": 401}, "recarregar"),
    ({"etapa": "reiniciando", "ultimaVolta": None}, {"ok": False, "status": 409}, "esperar"),
    # Sem volta nenhuma em curso.
    ({"etapa": None}, {"ok": False, "status": 404}, "motor-antigo"),
    ({"etapa": None}, {"ok": False, "status": 403}, "sem-acesso"),
    ({"etapa": None}, {"ok": False, "status": 0}, "erro"),
])
def test_a_pagina_recarrega_quando_o_banco_e_outro(visto, resposta, esperado):
    assert _js(f"m.oQueFazer({json.dumps(visto)}, {json.dumps(resposta)})") == esperado


@precisa_node
def test_a_volta_que_nao_entrou_e_noticia_por_tres_dias():
    nome = "virtu-clips_2026-12-30_09-15-00_dia.zip"
    volta = {"quando": "2026-12-31T14:00:00Z", "copia": nome, "ok": False, "detalhe": "OSError: x"}

    def frase(**mais):
        return _js(f"m.voltaQueNaoEntrou({json.dumps({'restauracao': {**volta, **mais}})}, "
                   f"new Date('2026-12-31T15:00:00Z'))")
    assert frase()["texto"].startswith("Não deu para voltar para a cópia de ontem às 09:15. Nada mudou")
    assert frase()["detalhe"] == "OSError: x"
    assert frase(ok=True) is None and frase(quando="2026-12-28T14:00:00Z") is None
    assert _js("m.voltaQueNaoEntrou({ restauracao: null })") is None


# --------------------------------------------------------------------------- #
# A conferencia, e o Inicio
# --------------------------------------------------------------------------- #

@precisa_node
def test_a_conferencia_em_palavras():
    c = {"copia": {"hora_local": "30/12/2026 09:15"}, "levadas": 4,
         "agenda": {"total": 3, "primeira": "2027-01-01T14:02:00+00:00"}}
    assert _js(f"m.fraseDaConferencia({json.dumps(c)}, '{HOJE}')") == (
        "O programa voltou para a cópia de ontem às 09:15. Os posts e a automação estão parados "
        "até você terminar aqui.")
    assert _js("[0, 1, 4].map(m.fraseDasLevadas)") == [
        None, "Um post que saiu depois dela já foi anotado, sozinho.",
        "4 posts que saíram depois dela já foram anotados, sozinhos."]
    assert _js(f"m.fraseDaAgenda({json.dumps(c['agenda'])}, {BRASIL})") == \
        "3 posts continuam na agenda; o próximo, amanhã às 11:02."
    assert _js("m.fraseDaAgenda({ total: 0 })") == "Não há outros posts na agenda."
    # Os que a pessoa mandou tirar ali mesmo ja nao contam, e o proximo pode ser um deles.
    assert _js(f"[1, 2, 3].map((saindo) => m.fraseDaAgenda({json.dumps(c['agenda'])}, {{ saindo }}))") == [
        "2 posts continuam na agenda.", "Um post continua na agenda.", "A agenda fica vazia."]
    assert _js("[0, 1, 5].map(m.fraseDoQueFalta)") == [
        "Falta só confirmar.", "Falta conferir um post.", "Falta conferir 5 posts."]


@precisa_node
@pytest.mark.parametrize("iso, esperado", [
    ("2026-12-31T22:12:00+00:00", "hoje às 19:12"),
    ("2027-01-01T01:30:00+00:00", "hoje às 22:30"),       # ja e amanha em Londres
    ("2027-01-01T14:03:00+00:00", "amanhã às 11:03"),
    ("2026-12-30T18:00:00+00:00", "ontem às 15:00"),
    ("2026-12-12T18:00:00+00:00", "12/12 às 15:00"),
    (None, ""),
])
def test_a_hora_marcada_no_relogio_de_quem_olha(iso, esperado):
    assert _js(f"m.horaDoPost({json.dumps(iso)}, {BRASIL})") == esperado


@precisa_node
def test_o_inicio_so_fala_do_backup_quando_ele_pede_alguem():
    ok = {"quando": "2026-12-31T14:59:30+00:00", "situacao": "ok", "copias": 12}

    def assunto(tela, tem_algo=True):
        return _js(f"m.assuntoDoInicio({json.dumps(tela)}, "
                   f"{{ agora: new Date('2026-12-31T15:00:00Z'), temAlgo: {json.dumps(tem_algo)} }})")
    assert assunto(None) is None
    assert assunto({"lugar": _lugar(volta=ok)}) is None
    sem = {"lugar": _lugar("sem_lugar")}
    assert assunto(sem)["id"] == "so_aqui" and assunto(sem, tem_algo=False) is None
    # O aviso da conferencia ja esta em toda tela.
    assert assunto({**sem, "conferencia": {"pendentes": 2}}) is None
    assert assunto({**sem, "erro": {"codigo": "sem_espaco"}})["nivel"] == "problema"
    # Um HD externo passa dias desligado: so depois de tres vira assunto.
    hd = _lugar("sumiu", volta={**ok, "situacao": "sumiu", "ruim_desde": "2026-12-29T15:00:00Z"})
    assert assunto({"lugar": hd}) is None
    hd["ultima_volta"]["ruim_desde"] = "2026-12-28T14:00:00Z"
    assert assunto({"lugar": hd})["texto"] == "Há 3 dias o backup não chega ao segundo lugar."
    hd["ultima_volta"]["do_espelho"] = True
    assert "os cortes não chegam" in assunto({"lugar": hd})["texto"]
    assert assunto({"lugar": _lugar("sem_marca")})["nivel"] == "problema"
    dias = re.search(r"DIAS_SEM_O_SEGUNDO_LUGAR = timedelta\(days=(\d+)\)",
                     (RAIZ / "app.py").read_text(encoding="utf-8")).group(1)
    assert f"DIAS_PARA_INCOMODAR = {dias};" in _fonte("lib", "backup.js")


@precisa_node
def test_a_tela_so_pergunta_depressa_enquanto_algo_anda():
    ok = {"situacao": "ok", "copias": 3}
    com = {"segredos": False, "projetos": True, "originais": False}

    def ritmo(tela):
        return _js(f"m.intervaloDaTela({json.dumps(tela)})")
    assert ritmo(None) is None
    parado = {"lugar": _lugar(volta=ok)}
    assert ritmo(parado) == ritmo({"lugar": _lugar("sem_lugar")}) == 60000
    for anda in ({**parado, "fazendo": True}, {**parado, "voltando": {"etapa": "guardando"}},
                 {**parado, "trazendo": {"rodando": True}}, {"lugar": _lugar(volta=ok, levando=True)},
                 {"lugar": _lugar()}, {"lugar": _lugar(volta=ok, opcoes=com)}):
        assert ritmo(anda) == 3000, anda
    # Esperando um video terminar, sao horas: nao de tres em tres segundos.
    esperando = {**ok, "espelho": {"situacao": "pausado"}}
    assert ritmo({"lugar": _lugar(volta=esperando, opcoes=com)}) == 60000


def test_uma_aba_esquecida_nao_fica_perguntando():
    """Toda pergunta do painel conta como uso, e o ajudante so se atualiza sozinho
    com o programa parado ha 5 minutos. E cada uma olha a pasta do backup: um HD
    externo nao dormiria nunca."""
    app = (RAIZ / "app.py").read_text(encoding="utf-8")
    assert "/api/backup" not in re.search(r"_SEM_ATIVIDADE = \((.*?)\)", app).group(1)
    fonte = _telas()["Backup.jsx"]
    chamadas = [fonte[m.end():m.end() + 120] for m in re.finditer(r"setInterval\(", fonte)]
    assert chamadas and all("document.visibilityState === 'visible'" in c for c in chamadas)
    # E a volta para a aba pergunta na hora.
    assert "visibilitychange" in _fonte("lib", "backupNoMotor.js")


# --------------------------------------------------------------------------- #
# A forma das telas
# --------------------------------------------------------------------------- #

def test_o_leia_me_da_copia_manda_a_um_botao_que_existe():
    """O texto mora DENTRO de cada copia: a pessoa o le num computador novo, sem
    mais ninguem para perguntar."""
    botao = re.search(r'clique em "([^"]+)"', copias._LEIA_ME).group(1)
    assert f"'{botao}'" in _telas()["TrazerDeVolta.jsx"]
    assert "vá em Configurações, na parte Backup" in copias._LEIA_ME
    assert "{ id: 'backup', rotulo: 'backup'" in _fonte("pages", "Configuracoes.jsx")


def test_o_painel_so_chama_o_que_o_motor_tem():
    fonte = _fonte("lib", "backupNoMotor.js")
    chamadas = set(re.findall(r"/api/backup[a-z/]*", fonte))
    app = (RAIZ / "app.py").read_text(encoding="utf-8")
    rotas = set(re.findall(r'@app\.(?:get|post|put|delete)\("(/api/backup[a-z/]*)"', app))
    assert chamadas == rotas
    # Quem muda alguma coisa manda JSON, ou o motor recusa (415).
    for linha in fonte.splitlines():
        if "'POST'" in linha or "'PUT'" in linha:
            assert re.search(r"'(POST|PUT)', [\w{]", linha) or "/enviar" in linha, linha


def test_nenhuma_tela_fala_com_o_motor_por_fora():
    for nome, fonte in _telas().items():
        assert "apiFetch" not in fonte and "fetch(" not in fonte, nome
    # O arquivo de uma copia nao sai num link solto: ele nao levaria a sessao.
    assert "href={getApiUrl" not in "".join(_telas().values())


def test_a_espera_e_o_aviso_valem_em_toda_tela():
    app = _fonte("App.jsx")
    # O segundo argumento e o que refaz a conta de projetos de cada canal quando eles vem.
    assert "useBackup(sessaoPronta, canais.carregar)" in app and "<VoltandoUmaCopia" in app
    assert "!(ativa === 'configuracoes' && sub === 'backup') && <AvisoDaConferencia" in app
    # A segunda conta da instalacao nao tem a parte, e o aviso ela tem.
    assert "backup.parado" in _telas()["AvisoDaConferencia.jsx"]
    assert "backup.situacao !== 'sem-acesso' && (" in _fonte("pages", "Configuracoes.jsx")


def test_o_aviso_do_motor_abre_a_parte_certa():
    app = (RAIZ / "app.py").read_text(encoding="utf-8")
    assert 'painel="/configuracoes/backup"' in app
    assert "#/configuracoes/backup" in (RAIZ / "atalhos" / "backup.bat").read_text(encoding="utf-8")
    for tela in ("AvisoDaConferencia.jsx", "BackupNoInicio.jsx"):
        assert "hrefDe('/configuracoes/backup')" in _telas()[tela]


def test_nada_termina_com_resposta_faltando():
    fonte = _telas()["Conferencia.jsx"]
    assert "disabled={ocupado || faltam > 0} data-terminar" in fonte
    # As tres respostas sao os campos que o motor le.
    app = (RAIZ / "app.py").read_text(encoding="utf-8")
    for campo in ("sairam", "nao_sairam", "tirar"):
        assert f"id: '{campo}'" in fonte and f"{campo}: com('{campo}')" in fonte
        assert f'pedidos("{campo}")' in app
