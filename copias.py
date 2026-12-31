"""A copia de seguranca automatica, e a volta dela (Fase 7, etapa 7.12).

Tudo o que o programa sabe mora num computador so: o banco (canais, contas, a
agenda, o que ja foi postado, as medidas), as imagens dos personagens, as chaves
e as conexoes. Um disco que morre, um Windows formatado ou um canal apagado sem
querer levava tudo embora. Este modulo faz uma copia num ZIP, sozinho, varias
vezes por dia, e sabe voltar para ela. O segundo lugar (outro disco, a pasta da
nuvem) e o espelho dos projetos estao em `copias_fora.py`.

**O que entra.** O `DATA_DIR` inteiro, MENOS uma lista curta (`_FORA`): lista de
exclusao, e nao de inclusao, porque um arquivo novo que alguem criar ali tem de
entrar sozinho -- esquecido numa lista de inclusao, so faria falta no dia de
restaurar. Os videos ficam de fora (sao GBs): deles cuida o espelho.

- **O banco sai pelo backup do proprio SQLite**, e nao por copia do arquivo:
  copiar um banco em uso pega metade de uma escrita. A foto passa pelo
  `integrity_check` antes de virar copia, e **banco com defeito nao vira copia**:
  a retencao iria trocando as copias boas pelas quebradas ate nao sobrar uma.
- **Os segredos vao numa pasta propria do ZIP** (`segredos/`): as chaves de IA, o
  cadastro dos aplicativos, as conexoes das contas e o topico dos avisos (que e
  a senha dele). E isso que deixa tira-los da copia que vai para outro lugar.
- O segredo das sessoes e a marca da auth nao vao nunca: sem o primeiro, quem
  restaura so entra de novo; com ele, quem abre o ZIP forja uma sessao.

**A volta tem uma armadilha, e ela e o motivo de metade desta etapa.** O banco
de ontem ACHA que os posts de hoje ainda estao na agenda. Voltar para ele e
deixar o agendador rodar postaria tudo de novo. Entao:

1. o que o banco de AGORA sabe que ja aconteceu -- os posts, os projetos, o que a
   automacao cortou -- vai para o banco que volta (`copias_fatos.py`), quando o
   de agora existe e abre;
2. o resto dos posts com a hora passada vira uma lista para a pessoa conferir;
3. e **o agendador e a automacao ficam parados** ate ela terminar
   (`em_conferencia`). Mesmo sem nenhum post vencido: se o computador antigo
   ainda estiver ligado, os dois postariam a mesma agenda.

**Restaurar acontece no BOOT** (`aplicar_pendente`, no topo do `app.py`, antes de
qualquer coisa ler o `DATA_DIR`), e nao ao vivo: o motor tem o banco aberto, as
chaves no ambiente e meia duzia de lacos em memoria. O pedido so prepara a area
(`preparar`) e reinicia.

**So o banco volta no tempo.** Dos arquivos, o que existe agora fica, e da copia
vem so o que falta. As chaves e as conexoes de hoje sao mais novas que as de
ontem -- o TikTok troca o token a cada uso, e o de ontem ja nao vale --, e a
imagem de um personagem tem nome unico: ou e a mesma, ou faltava.

Stdlib pura: o CI exercita a copia, a retencao e a volta sem o servidor.
"""
from __future__ import annotations

import contextlib
import errno
import hashlib
import json
import os
import re
import secrets
import shutil
import sqlite3
import threading
import time
import uuid
import zipfile
import zlib
from datetime import datetime, timedelta, timezone, tzinfo
from typing import Callable, Iterable, Mapping, Optional

from copias_fatos import colunas, conciliar, tem_tabela

#: Onde as copias deste computador moram, dentro do `DATA_DIR`.
PASTA = "backup"
PROGRAMA = "virtu-clips"
#: Sobe quando a FORMA do ZIP mudar de um jeito que o programa de antes nao le.
FORMATO = 1

MANIFESTO = "manifesto.json"
LEIA_ME = "LEIA-ME.txt"
BANCO_NO_ZIP = "banco.db"
DADOS_NO_ZIP = "dados/"
SEGREDOS_NO_ZIP = "segredos/"

#: `dia` e a automatica; `mao`, o botao; `versao`, a de antes de uma versao nova
#: do programa mexer no banco; `restaurar`, o que havia antes de voltar outra.
MOTIVOS = ("dia", "mao", "versao", "restaurar")

_NOME = re.compile(r"^virtu-clips_(\d{4}-\d{2}-\d{2})_(\d{2}-\d{2}-\d{2})_("
                   + "|".join(MOTIVOS) + r")\.zip$")

CONFIG = "config.json"
ESTADO = "estado.json"
CONFERENCIA = "conferencia.json"
#: A volta preparada, esperando o proximo boot.
AREA = ".restaurar"
PEDIDO = "pedido.json"
RECEBIDAS = "recebidas"

#: O que nunca entra numa copia, pelo caminho dentro do `DATA_DIR`. `backup` e a
#: propria pasta, e a escolha do segundo lugar, que e deste computador, mora nela;
#: `entrada` sao os videos que a automacao le (GBs, e da pessoa); o segredo da
#: sessao e a marca da auth estao explicados no topo.
_FORA = (PASTA, "entrada", ".session_secret", ".auth_ativa")
#: As telas que a frota fotografou: evidencia de cada post, e nao estado.
_FORA_DA_FROTA = re.compile(r"^frota/[^/]+/execucoes(/|$)")
_SEGREDOS = ("chaves.json", "aplicativos.json", "avisos.json", "vault")

#: Os documentos de segredo que se juntam CHAVE a chave ao voltar; o resto vai
#: arquivo a arquivo.
_JUNTAR = ("chaves.json", "aplicativos.json", "avisos.json")

#: Tetos de um ZIP que chega de fora: uma copia de verdade tem dezenas de
#: arquivos e poucos MB. Acima disto ou e outra coisa, ou e uma bomba.
MAXIMO_DE_ARQUIVOS = 20000
MAXIMO_ABERTO = 4 * 1024 ** 3
MAXIMO_RECEBIDO = 1024 ** 3

#: As copias regulares (`dia` e `mao`) que ficam: a mais nova de cada uma das
#: ultimas 8 horas, 7 dias, 5 semanas e 6 meses QUE TEM COPIA. Pelos dias que tem,
#: e nao pelo calendario: um PC desligado por um mes nao pode voltar e apagar as
#: ultimas copias boas porque "passaram de 7 dias". As horas sao para o erro de
#: hoje: com uma copia so por dia, a das 16h apagaria a das 10h -- a unica com o
#: canal que alguem apagou as 15h.
HORAS, DIAS, SEMANAS, MESES = 8, 7, 5, 6
#: E, por motivo, as mais novas de cada um dos que nao sao a rotina.
POR_MOTIVO = {"mao": 5, "versao": 3, "restaurar": 3}

#: O que o Python levanta lendo um ZIP estragado. O `zlib.error` nao e nem
#: `OSError` nem `BadZipFile`: um byte trocado no meio passaria por fora.
_ZIP_ESTRAGADO = (zipfile.BadZipFile, zlib.error, EOFError)

_trava = threading.RLock()
#: Uma copia de cada vez neste processo.
_trava_de_fazer = threading.Lock()


class CopiaFalhou(RuntimeError):
    """`codigo`: banco_quebrado | sem_espaco | gravar. O detalhe vai para o log."""

    def __init__(self, codigo: str, detalhe: str = ""):
        super().__init__(f"{codigo}: {detalhe}" if detalhe else codigo)
        self.codigo = codigo
        self.detalhe = detalhe


class CopiaInvalida(ValueError):
    """`codigo`: nao_e_copia | outro_programa | formato_novo | versao_nova |
    corrompida | nome_invalido | grande_demais | banco_quebrado | sem_banco |
    banco_externo | nao_achei | ilegivel."""

    def __init__(self, codigo: str, detalhe: str = ""):
        super().__init__(f"{codigo}: {detalhe}" if detalhe else codigo)
        self.codigo = codigo
        self.detalhe = detalhe


# --------------------------------------------------------------------------- #
# Miudezas
# --------------------------------------------------------------------------- #

def _agora(agora: Optional[datetime] = None) -> datetime:
    agora = agora or datetime.now(timezone.utc)
    return agora if agora.tzinfo else agora.replace(tzinfo=timezone.utc)


def _iso(quando: datetime) -> str:
    return _agora(quando).astimezone(timezone.utc).isoformat(timespec="seconds")


def _de_iso(texto) -> Optional[datetime]:
    try:
        return _agora(datetime.fromisoformat(texto))
    except (TypeError, ValueError):
        return None


def pasta_das_copias(data_dir: str) -> str:
    return os.path.join(data_dir, PASTA)


def _ler_json(caminho: str) -> dict:
    try:
        with open(caminho, encoding="utf-8") as f:
            dados = json.load(f)
    except (OSError, ValueError):
        return {}
    return dados if isinstance(dados, dict) else {}


def _abrir_privado(caminho: str):
    """Um arquivo novo, binario e 0600 desde a criacao. O `O_BINARY` nao e
    enfeite: no Windows, sem ele, cada byte 0x0A do ZIP viraria dois."""
    fd = os.open(caminho, os.O_RDWR | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0),
                 0o600)
    return os.fdopen(fd, "w+b")


def _gravar_json(caminho: str, dados: dict) -> None:
    os.makedirs(os.path.dirname(caminho) or ".", exist_ok=True)
    temporario = caminho + ".tmp"
    with _abrir_privado(temporario) as f:
        f.write(json.dumps(dados, ensure_ascii=False, indent=2).encode("utf-8"))
        f.flush()
        os.fsync(f.fileno())
    os.replace(temporario, caminho)


def _sem_espaco(erro: BaseException) -> bool:
    if isinstance(erro, OSError) and erro.errno == errno.ENOSPC:
        return True
    return isinstance(erro, sqlite3.Error) and "full" in str(erro).lower()


def _apagar(caminho: Optional[str]) -> None:
    if not caminho:
        return
    with contextlib.suppress(OSError):
        os.remove(caminho)


def _mover(origem: str, destino: str) -> None:
    """`os.replace`, que tambem funciona quando o banco mora noutro disco
    (`DATABASE_URL`): ali copia ao lado do destino e troca."""
    os.makedirs(os.path.dirname(destino) or ".", exist_ok=True)
    try:
        os.replace(origem, destino)
    except OSError as e:
        if e.errno != errno.EXDEV:
            raise
        novo = destino + ".novo"
        shutil.copyfile(origem, novo)
        os.replace(novo, destino)
        _apagar(origem)


# --------------------------------------------------------------------------- #
# O nome e a lista
# --------------------------------------------------------------------------- #

def nome_da_copia(agora: datetime, tz: Optional[tzinfo], motivo: str) -> str:
    """O nome diz tudo o que a lista precisa -- o dia, a hora de quem usa e o
    motivo. De proposito: na pasta da nuvem, abrir vinte ZIPs so para listar
    faria a nuvem baixar os vinte de volta."""
    local = _agora(agora).astimezone(tz) if tz else _agora(agora).astimezone()
    return f"virtu-clips_{local.strftime('%Y-%m-%d_%H-%M-%S')}_{motivo}.zip"


def ler_nome(nome: str) -> Optional[dict]:
    m = _NOME.fullmatch(nome or "")
    if not m:
        return None
    try:
        datetime.strptime(m.group(1), "%Y-%m-%d")
    except ValueError:
        return None
    return {"nome": nome, "dia": m.group(1), "hora": m.group(2).replace("-", ":"),
            "motivo": m.group(3)}


def listar(pasta: str) -> list:
    """As copias de uma pasta, a mais nova primeiro. So pelo nome e o tamanho."""
    try:
        nomes = os.listdir(pasta)
    except OSError:
        return []
    saida = []
    for nome in nomes:
        dados = ler_nome(nome)
        if not dados:
            continue
        try:
            dados["bytes"] = os.path.getsize(os.path.join(pasta, nome))
        except OSError:
            continue
        saida.append(dados)
    # O nome desempata duas do mesmo segundo: a ordem da pasta muda de disco a disco.
    saida.sort(key=lambda c: (c["dia"], c["hora"], c["nome"]), reverse=True)
    return saida


def a_apagar(copias: Iterable[dict]) -> list:
    """Os nomes que a retencao tira. Pura: recebe o que `listar` devolve.

    So as regulares (`dia` e `mao`) disputam as vagas de hora, dia, semana e mes:
    se a de antes de restaurar contasse, ela tomaria a vaga do dia e apagaria
    justamente a copia para a qual a pessoa acabou de voltar.
    """
    em_ordem = sorted(copias, key=lambda c: (c["dia"], c["hora"]), reverse=True)
    ficam = set()

    def _vagas(chave: Callable[[dict], object], quantas: int) -> None:
        vistas = []
        for c in em_ordem:
            if c["motivo"] not in ("dia", "mao"):
                continue
            k = chave(c)
            if k in vistas:
                continue
            if len(vistas) >= quantas:
                break
            vistas.append(k)
            ficam.add(c["nome"])

    def _semana(c: dict):
        return datetime.strptime(c["dia"], "%Y-%m-%d").isocalendar()[:2]

    _vagas(lambda c: (c["dia"], c["hora"][:2]), HORAS)
    _vagas(lambda c: c["dia"], DIAS)
    _vagas(_semana, SEMANAS)
    _vagas(lambda c: c["dia"][:7], MESES)
    for motivo, quantas in POR_MOTIVO.items():
        ficam.update(c["nome"] for c in
                     [c for c in em_ordem if c["motivo"] == motivo][:quantas])
    return [c["nome"] for c in em_ordem if c["nome"] not in ficam]


#: Depois de uma falha, quanto esperar antes de tentar de novo sozinho.
ESPERA_DEPOIS_DA_FALHA = timedelta(minutes=30)
#: Depois de um post, a copia seguinte sai com este intervalo da anterior, e nao
#: com o de sempre. Num computador novo, o que a copia nao sabe que foi ao ar e o
#: que pode sair de novo: quanto menor a janela, menos ha para lembrar.
DEPOIS_DE_UM_POST = timedelta(minutes=30)


def esta_na_hora(copias: Iterable[dict], estado: dict, agora: datetime,
                 tz: Optional[tzinfo], horas: float,
                 ultimo_post: Optional[datetime] = None,
                 conferindo: bool = False) -> bool:
    """Se a copia automatica deve sair agora: a primeira de cada dia, assim que
    o programa abre, uma a cada `horas`, uma depois de cada leva de posts
    (`DEPOIS_DE_UM_POST`) e uma quando a pessoa termina de conferir uma volta
    (`conferindo`: ainda nao). `horas` <= 0 desliga.

    Pela lista e pelo estado em DISCO, e nao por um relogio em memoria: o motor
    reinicia (uma atualizacao, o PC que desligou) e nao pode nem esquecer que ja
    copiou, nem esquecer que falta."""
    if horas <= 0:
        return False
    agora = _agora(agora)
    falha = _de_iso((estado.get("erro") or {}).get("quando"))
    if falha and timedelta(0) <= agora - falha < ESPERA_DEPOIS_DA_FALHA:
        return False
    regulares = [c for c in copias if c["motivo"] in ("dia", "mao")]
    hoje = (agora.astimezone(tz) if tz else agora.astimezone()).strftime("%Y-%m-%d")
    if not any(c["dia"] == hoje for c in regulares):
        return True
    ultima = _de_iso((estado.get("ultima") or {}).get("feita_em"))
    # As copias daqui sao do banco de antes da volta, e o que a pessoa respondeu na
    # conferencia ainda nao esta em nenhuma.
    volta = estado.get("restauracao") or {}
    voltou_em = _de_iso(volta.get("quando")) if volta.get("ok") else None
    if voltou_em and not conferindo and (ultima is None or ultima <= voltou_em):
        return True
    # Sem a hora da ultima (o estado se perdeu), a de hoje que a lista mostra
    # basta. Hora no futuro e o relogio do computador que voltou: copia.
    if ultima is None:
        return False
    espera = timedelta(hours=horas)
    if ultimo_post is not None and _agora(ultimo_post) > ultima:
        espera = min(espera, DEPOIS_DE_UM_POST)
    return not timedelta(0) <= agora - ultima < espera


def podar(pasta: str) -> list:
    """Aplica a retencao numa pasta. O que nao sai agora sai na proxima."""
    tiradas = []
    for nome in a_apagar(listar(pasta)):
        try:
            os.remove(os.path.join(pasta, nome))
            tiradas.append(nome)
        except OSError:
            continue
    return tiradas


# --------------------------------------------------------------------------- #
# O que entra
# --------------------------------------------------------------------------- #

#: Nomes que o Windows nao aceita: uma copia feita no Docker tem de poder voltar
#: num ajudante, e um nome destes num ZIP de fora e tentativa de escrever em
#: outro lugar (`arquivo:fluxo`, `..`, `CON`).
_PROIBIDOS = re.compile(r'[\x00-\x1f<>:"|?*\\]')
_RESERVADOS = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)(\..*)?$", re.IGNORECASE)


def caminho_seguro(rel: str) -> bool:
    """Um caminho relativo que so sabe descer: vale igual para o que se guarda
    e para o que se aceita de volta."""
    if not rel or rel.startswith("/") or len(rel) > 400:
        return False
    for parte in rel.split("/"):
        if (not parte or parte in (".", "..") or parte != parte.strip()
                or parte.endswith(".") or _PROIBIDOS.search(parte)
                or _RESERVADOS.match(parte)):
            return False
    return True


def _de_fora(rel: str) -> bool:
    raiz = rel.split("/", 1)[0]
    return raiz in _FORA or bool(_FORA_DA_FROTA.match(rel))


def _e_segredo(rel: str) -> bool:
    return rel.split("/", 1)[0] in _SEGREDOS


def _e_do_banco(caminho: str, banco: Optional[str]) -> bool:
    """O banco e o que mora em volta dele: o diario, o `-wal` e as copias que o
    `db_acerto` deixa ao lado."""
    if not banco:
        return False
    return os.path.abspath(caminho).startswith(os.path.abspath(banco))


def arquivos(data_dir: str, banco: Optional[str]) -> tuple:
    """`([(rel, caminho)], [rel que nao da para guardar])` do `DATA_DIR`."""
    achados, recusados = [], []
    for raiz, pastas, nomes in os.walk(data_dir):
        rel = os.path.relpath(raiz, data_dir).replace(os.sep, "/")
        rel = "" if rel == "." else rel + "/"
        pastas[:] = sorted(p for p in pastas if not _de_fora(rel + p)
                           and not os.path.islink(os.path.join(raiz, p)))
        for nome in sorted(nomes):
            caminho = os.path.join(raiz, nome)
            if (_de_fora(rel + nome) or nome.endswith(".tmp")
                    or _e_do_banco(caminho, banco) or os.path.islink(caminho)):
                continue
            if caminho_seguro(rel + nome):
                achados.append((rel + nome, caminho))
            else:
                recusados.append(rel + nome)
    return achados, recusados


# --------------------------------------------------------------------------- #
# O banco
# --------------------------------------------------------------------------- #

def _conferir_banco(con) -> Optional[str]:
    """None quando esta inteiro; senao, a primeira queixa do SQLite."""
    linha = con.execute("PRAGMA integrity_check(1)").fetchone()
    return None if linha and str(linha[0]).lower() == "ok" else str(linha and linha[0])


#: Quanto a foto espera por um banco que outro programa esta segurando.
PRAZO_DA_FOTO_S = 45
#: SQLITE_BUSY e SQLITE_LOCKED: o modulo `sqlite3` so da nome a eles no 3.11.
_TRANCADO = (5, 6)


def fotografar_banco(banco: str, destino: str, prazo: float = PRAZO_DA_FOTO_S) -> None:
    """Uma foto consistente do banco em uso, ja conferida. Levanta `CopiaFalhou`.

    O `backup` do sqlite3 tenta PARA SEMPRE enquanto o banco esta trancado: sem o
    prazo, um programa parado no meio de uma escrita prenderia o boot do motor
    (a copia de antes de uma versao nova) sem uma linha de log."""
    ate = time.monotonic() + prazo

    def _no_prazo(estado, _faltam, _total):
        if estado in _TRANCADO and time.monotonic() > ate:
            raise sqlite3.OperationalError("database is locked")

    try:
        origem = sqlite3.connect(banco, timeout=5)
        try:
            alvo = sqlite3.connect(destino)
            try:
                origem.backup(alvo, progress=_no_prazo)
                # Um arquivo so, sem `-wal` ao lado.
                alvo.execute("PRAGMA journal_mode=DELETE")
                queixa = _conferir_banco(alvo)
            finally:
                alvo.close()
        finally:
            origem.close()
    except sqlite3.DatabaseError as e:
        if _sem_espaco(e):
            raise CopiaFalhou("sem_espaco", str(e))
        # "locked" e passageiro; malformado, nao. Os dois sao OperationalError ou
        # DatabaseError, e quem distingue e o texto do proprio SQLite.
        codigo = "gravar" if "locked" in str(e).lower() or "busy" in str(e).lower() \
            else "banco_quebrado"
        raise CopiaFalhou(codigo, str(e))
    if queixa:
        raise CopiaFalhou("banco_quebrado", queixa)


#: O que a tela mostra de uma copia: "3 canais, 7 contas, 12 posts na agenda".
_CONTAR = {"canais": "channels", "contas": "accounts", "projetos": "jobs",
           "cortes": "clips", "receitas": "recipes", "estilos": "creation_styles"}


def contar(banco: str) -> dict:
    saida = {}
    con = sqlite3.connect(banco)
    try:
        for nome, tabela in _CONTAR.items():
            saida[nome] = (con.execute(f'SELECT count(*) FROM "{tabela}"').fetchone()[0]
                           if tem_tabela(con, tabela) else 0)
        saida["agendados"] = saida["publicados"] = 0
        if tem_tabela(con, "publications"):
            saida["agendados"] = con.execute(
                "SELECT count(*) FROM publications WHERE status='scheduled' "
                "AND scheduled_at IS NOT NULL").fetchone()[0]
            saida["publicados"] = con.execute(
                "SELECT count(*) FROM publications WHERE status='published'").fetchone()[0]
        saida["com_senha"] = bool(
            tem_tabela(con, "users") and "password_hash" in colunas(con, "users")
            and con.execute("SELECT count(*) FROM users WHERE password_hash IS NOT NULL")
            .fetchone()[0])
    finally:
        con.close()
    return saida


# --------------------------------------------------------------------------- #
# Fazer a copia
# --------------------------------------------------------------------------- #

_LEIA_ME = """Virtu Clips: cópia de segurança de {quando}

O que tem aqui: o banco (canais, contas, a agenda, o que já foi postado e as
medidas) e os arquivos do programa. Os vídeos não estão neste arquivo.

Para voltar para esta cópia:
1. abra o Virtu Clips (instale de novo, se for outro computador);
2. vá em Configurações, na parte Backup;
3. clique em "tenho o arquivo de uma cópia" e escolha este arquivo .zip.

Não é preciso descompactar.

{segredos}
"""
_COM_SEGREDOS = """ATENÇÃO: este arquivo tem as chaves de IA e as conexões das contas. Quem o
abrir consegue publicar nelas. Guarde como se guarda uma senha."""
_SEM_SEGREDOS = """As chaves de IA e as conexões das contas NÃO estão neste arquivo, de propósito:
depois de voltar para ele, cole as chaves e conecte as contas de novo."""


def _entrada(nome: str, local: datetime) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(nome, date_time=max(local.timetuple()[:6], (1980, 1, 1, 0, 0, 0)))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o600 << 16
    return info


def _texto_do_leia_me(manifesto: dict) -> bytes:
    return _LEIA_ME.format(
        quando=manifesto.get("hora_local") or manifesto.get("feita_em"),
        segredos=_COM_SEGREDOS if manifesto.get("segredos") else _SEM_SEGREDOS,
    ).replace("\n", "\r\n").encode("utf-8-sig")  # o Bloco de Notas antigo agradece


def _resumo_do_arquivo(caminho: str) -> tuple:
    h, tamanho = hashlib.sha256(), 0
    with open(caminho, "rb") as f:
        for pedaco in iter(lambda: f.read(1024 * 1024), b""):
            h.update(pedaco)
            tamanho += len(pedaco)
    return h.hexdigest(), tamanho


def _varrer_temporarios(pasta: str) -> None:
    """O que uma copia interrompida deixou: so os nossos, e so os velhos."""
    try:
        nomes = os.listdir(pasta)
    except OSError:
        return
    for nome in nomes:
        if nome.startswith(".") and nome.endswith(".tmp"):
            caminho = os.path.join(pasta, nome)
            with contextlib.suppress(OSError):
                if time.time() - os.path.getmtime(caminho) > 3600:
                    os.remove(caminho)


@contextlib.contextmanager
def _todas(travas: Iterable):
    with contextlib.ExitStack() as pilha:
        for trava in travas:
            pilha.enter_context(trava)
        yield


def _ler_com_travas(caminho: str, travas: Iterable) -> bytes:
    """Le o arquivo inteiro, depressa, com as travas de quem o escreve.

    No Windows o `os.replace` de quem grava falha enquanto alguem tem o arquivo
    aberto (a licao da 7.11): sem as travas, a copia derrubaria um aviso."""
    with _todas(travas), open(caminho, "rb") as f:
        return f.read()


def fazer(data_dir: str, banco: Optional[str], *, motivo: str = "dia",
          agora: Optional[datetime] = None, tz: Optional[tzinfo] = None,
          versao: Optional[str] = None, segredos_extras: Optional[dict] = None,
          travas: Iterable = ()) -> dict:
    """Faz uma copia e devolve `{"nome", "caminho", "bytes", "manifesto"}`.

    `segredos_extras` (`{"chaves.json": {...}}`) sao os documentos que o motor
    monta: as chaves que ele tem DE FATO, venham do site ou do `.env` -- que nao
    mora no `DATA_DIR` e sumiria com o disco. Vencem o arquivo de mesmo nome.

    Escreve num temporario ao lado, reabre, confere cada byte pelo CRC e so
    entao poe o nome final: uma copia pela metade nunca aparece na lista.
    Levanta `CopiaFalhou`.
    """
    if motivo not in MOTIVOS:
        raise ValueError(f"motivo desconhecido: {motivo}")
    travas = tuple(travas)
    agora = _agora(agora)
    local = agora.astimezone(tz) if tz else agora.astimezone()
    pasta = pasta_das_copias(data_dir)
    nome = nome_da_copia(agora, tz, motivo)
    temporario = os.path.join(pasta, f".{nome}.tmp")
    foto = os.path.join(pasta, f".banco-{uuid.uuid4().hex[:8]}.tmp")
    with _trava_de_fazer:
        try:
            os.makedirs(pasta, exist_ok=True)
            _varrer_temporarios(pasta)
            tem_banco = bool(banco) and os.path.exists(banco)
            manifesto = {
                "programa": PROGRAMA, "formato": FORMATO, "feita_em": _iso(agora),
                "hora_local": local.strftime("%d/%m/%Y %H:%M"), "motivo": motivo,
                "versao": versao, "instalacao": instalacao(data_dir, agora, tz),
                "segredos": True, "banco": None, "contagens": {},
            }
            if tem_banco:
                fotografar_banco(banco, foto)
                resumo, tamanho = _resumo_do_arquivo(foto)
                manifesto["banco"] = {"sha256": resumo, "bytes": tamanho}
                manifesto["contagens"] = contar(foto)
            achados, recusados = arquivos(data_dir, banco)
            extras = {n: json.dumps(v, ensure_ascii=False, indent=2, sort_keys=True)
                      .encode("utf-8") for n, v in (segredos_extras or {}).items() if v}
            guardados = 0
            with _abrir_privado(temporario) as f:
                with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
                    if tem_banco:
                        with open(foto, "rb") as origem, \
                                z.open(_entrada(BANCO_NO_ZIP, local), "w",
                                       force_zip64=True) as alvo:
                            shutil.copyfileobj(origem, alvo, 1024 * 1024)
                    for rel, caminho in achados:
                        if rel in extras:
                            continue
                        try:
                            conteudo = _ler_com_travas(caminho, travas)
                        except FileNotFoundError:
                            continue  # sumiu entre a lista e a leitura
                        prefixo = SEGREDOS_NO_ZIP if _e_segredo(rel) else DADOS_NO_ZIP
                        z.writestr(_entrada(prefixo + rel, local), conteudo)
                        guardados += 1
                    for rel, conteudo in sorted(extras.items()):
                        z.writestr(_entrada(SEGREDOS_NO_ZIP + rel, local), conteudo)
                        guardados += 1
                    manifesto["arquivos"] = guardados
                    if recusados:
                        manifesto["recusados"] = recusados[:50]
                    z.writestr(_entrada(LEIA_ME, local), _texto_do_leia_me(manifesto))
                    # Por ultimo: um ZIP sem manifesto e um ZIP que nao terminou.
                    z.writestr(_entrada(MANIFESTO, local),
                               json.dumps(manifesto, ensure_ascii=False, indent=2))
                f.flush()
                os.fsync(f.fileno())
            with zipfile.ZipFile(temporario) as z:
                ruim = z.testzip()
            if ruim:
                raise CopiaFalhou("gravar", f"{ruim} saiu diferente do que entrou")
            destino = os.path.join(pasta, nome)
            os.replace(temporario, destino)
        except CopiaFalhou:
            raise
        except (OSError, sqlite3.Error, ValueError, *_ZIP_ESTRAGADO) as e:
            raise CopiaFalhou("sem_espaco" if _sem_espaco(e) else "gravar",
                              f"{type(e).__name__}: {e}")
        finally:
            _apagar(temporario)
            _apagar(foto)
    return {"nome": nome, "caminho": destino, "bytes": os.path.getsize(destino),
            "manifesto": manifesto}


def copiar_para(origem: str, destino: str, com_segredos: bool) -> None:
    """A copia que sai deste computador: igual, ou sem a pasta `segredos/`.

    Escreve num `.parte` ao lado do destino e troca o nome no fim: a pasta da
    nuvem nunca ve (nem sobe) metade de um ZIP."""
    parte = destino + ".parte"
    try:
        if com_segredos:
            with open(origem, "rb") as de, _abrir_privado(parte) as para:
                shutil.copyfileobj(de, para, 1024 * 1024)
                para.flush()
                os.fsync(para.fileno())
        else:
            with zipfile.ZipFile(origem) as de, _abrir_privado(parte) as f:
                with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as para:
                    manifesto = json.loads(de.read(MANIFESTO))
                    manifesto["segredos"] = False
                    for info in de.infolist():
                        if info.filename.startswith(SEGREDOS_NO_ZIP) \
                                or info.filename in (MANIFESTO, LEIA_ME):
                            continue
                        novo = zipfile.ZipInfo(info.filename, info.date_time)
                        novo.compress_type = zipfile.ZIP_DEFLATED
                        novo.external_attr = info.external_attr
                        with de.open(info) as a, para.open(novo, "w", force_zip64=True) as b:
                            shutil.copyfileobj(a, b, 1024 * 1024)
                    quando = datetime.now()
                    para.writestr(_entrada(LEIA_ME, quando), _texto_do_leia_me(manifesto))
                    para.writestr(_entrada(MANIFESTO, quando),
                                  json.dumps(manifesto, ensure_ascii=False, indent=2))
                f.flush()
                os.fsync(f.fileno())
        os.replace(parte, destino)
    finally:
        _apagar(parte)


# --------------------------------------------------------------------------- #
# Esta instalacao, a configuracao e o estado
# --------------------------------------------------------------------------- #

_INSTALACAO = re.compile(r"^desde-\d{4}-\d{2}-\d{2}-[0-9a-f]{4,8}$")


def instalacao_valida(valor) -> bool:
    return isinstance(valor, str) and bool(_INSTALACAO.match(valor))


def instalacao(data_dir: str, agora: Optional[datetime] = None,
               tz: Optional[tzinfo] = None) -> str:
    """O nome desta instalacao, sorteado uma vez: `desde-2026-12-31-7f3a`.

    E a pasta dela no segundo lugar. Duas instalacoes (o PC e o notebook, ou o
    antes e o depois de formatar) que apontem para a mesma pasta nao se
    misturam nem apagam as copias uma da outra. Sem nome do computador nem da
    pessoa: a pasta pode estar numa nuvem. Quem volta para uma copia passa a
    ser aquela instalacao (`aplicar_pendente`)."""
    with _trava:
        cfg = ler_config(data_dir)
        if instalacao_valida(cfg.get("instalacao")):
            return cfg["instalacao"]
        local = _agora(agora).astimezone(tz) if tz else _agora(agora).astimezone()
        cfg["instalacao"] = f"desde-{local.strftime('%Y-%m-%d')}-{secrets.token_hex(2)}"
        gravar_config(data_dir, cfg)
        return cfg["instalacao"]


def daqui(data_dir: str) -> set:
    """O nome desta instalacao e os que ela ja teve: voltar a copia de outro
    computador troca o nome, e as copias de antes continuam sendo deste."""
    cfg = ler_config(data_dir)
    ja_foi = cfg.get("ja_foi")
    nomes = [cfg.get("instalacao"), *(ja_foi if isinstance(ja_foi, list) else [])]
    return {n for n in nomes if instalacao_valida(n)}


#: O que falta saber de uma instalacao cuja copia voltou aqui, ate a pessoa terminar
#: a conferencia: o que o OUTRO computador postou depois dela, ou o que este postou
#: (o banco dele nao abriu).
DUVIDAS = ("outra", "banco")


def em_duvida(data_dir: str) -> dict:
    """`{instalacao: "outra" | "banco"}`. Voltar para uma copia, olhar e trocar por
    outra antes de terminar nao responde nada: sem isto, a segunda volta ja acharia
    que a instalacao e daqui, e a tela diria que o programa sabe o que nao sabe."""
    guardadas = ler_config(data_dir).get("em_duvida")
    if not isinstance(guardadas, dict):
        return {}
    return {n: d for n, d in guardadas.items() if instalacao_valida(n) and d in DUVIDAS}


def e_de_outra(data_dir: str, nome) -> bool:
    """Se a copia traz a agenda de outro computador, e ninguem conferiu ainda."""
    return nome not in daqui(data_dir) or em_duvida(data_dir).get(nome) == "outra"


def _virar(data_dir: str, nome: str, duvida: Optional[str] = None) -> None:
    with _trava:
        cfg = ler_config(data_dir)
        cfg.update(ja_foi=sorted(daqui(data_dir) - {nome}), instalacao=nome)
        if duvida:
            cfg["em_duvida"] = {**em_duvida(data_dir), nome: duvida}
        gravar_config(data_dir, cfg)


def _sem_duvida(data_dir: str, nome) -> None:
    """A pessoa conferiu: dali em diante o banco daqui sabe."""
    with _trava:
        restam = {n: d for n, d in em_duvida(data_dir).items() if n != nome}
        cfg = ler_config(data_dir)
        if "em_duvida" not in cfg:
            return
        cfg.pop("em_duvida")
        gravar_config(data_dir, {**cfg, "em_duvida": restam} if restam else cfg)


def ler_config(data_dir: str) -> dict:
    with _trava:
        return _ler_json(os.path.join(pasta_das_copias(data_dir), CONFIG))


def gravar_config(data_dir: str, cfg: dict) -> None:
    with _trava:
        _gravar_json(os.path.join(pasta_das_copias(data_dir), CONFIG), cfg)


def ler_estado(data_dir: str) -> dict:
    with _trava:
        return _ler_json(os.path.join(pasta_das_copias(data_dir), ESTADO))


def mudar_estado(data_dir: str, **campos) -> dict:
    """Le, muda e grava o estado de uma vez. `None` tira o campo."""
    with _trava:
        estado = ler_estado(data_dir)
        for campo, valor in campos.items():
            if valor is None:
                estado.pop(campo, None)
            else:
                estado[campo] = valor
        _gravar_json(os.path.join(pasta_das_copias(data_dir), ESTADO), estado)
        return estado


# --------------------------------------------------------------------------- #
# Conferir uma copia
# --------------------------------------------------------------------------- #

def _entradas_validas(z: zipfile.ZipFile) -> list:
    infos = z.infolist()
    if len(infos) > MAXIMO_DE_ARQUIVOS or sum(i.file_size for i in infos) > MAXIMO_ABERTO:
        raise CopiaInvalida("grande_demais")
    vistos = set()
    for info in infos:
        nome = info.filename
        if nome in vistos:
            raise CopiaInvalida("nome_invalido", f"{nome} aparece duas vezes")
        vistos.add(nome)
        if nome in (MANIFESTO, LEIA_ME, BANCO_NO_ZIP):
            continue
        for prefixo in (DADOS_NO_ZIP, SEGREDOS_NO_ZIP):
            if nome.startswith(prefixo):
                rel = nome[len(prefixo):]
                break
        else:
            raise CopiaInvalida("nome_invalido", nome[:80])
        # As mesmas regras da ida: nada que suba de pasta, nada nas areas que
        # uma copia nunca tem (a propria pasta das copias, a senha das sessoes).
        if (not caminho_seguro(rel) or _de_fora(rel)
                or _e_segredo(rel) != (prefixo == SEGREDOS_NO_ZIP)):
            raise CopiaInvalida("nome_invalido", nome[:80])
    return infos


def _ler_inteiro(caminho: str) -> None:
    """Do comeco ao fim, sem guardar nada. Numa pasta de nuvem o arquivo pode estar so
    na internet, e e ler que o traz. Sem isto, a falha dessa leitura sairia como "nao e
    uma copia": o `zipfile` engole o erro e so ve um arquivo sem o fim de um ZIP."""
    with open(caminho, "rb") as f:
        while f.read(1024 * 1024):
            pass


def conferir(caminho: str, *, versao_atual: Optional[str] = None,
             banco_em: Optional[str] = None) -> dict:
    """Le uma copia inteira e devolve o resumo dela. Levanta `CopiaInvalida`.

    Nada e gravado fora de `banco_em`, uma pasta onde o banco e aberto para o
    `integrity_check` -- um ZIP perfeito pode carregar um banco quebrado.
    """
    if not os.path.isfile(caminho):
        raise CopiaInvalida("nao_achei")
    try:
        _ler_inteiro(caminho)
    except OSError as e:
        raise CopiaInvalida("ilegivel", f"{type(e).__name__}: {e}")
    try:
        if not zipfile.is_zipfile(caminho):
            raise CopiaInvalida("nao_e_copia")
        with zipfile.ZipFile(caminho) as z:
            nomes = set(z.namelist())
            if MANIFESTO not in nomes:
                raise CopiaInvalida("nao_e_copia")
            if z.getinfo(MANIFESTO).file_size > 1024 * 1024:
                raise CopiaInvalida("nao_e_copia")
            try:
                manifesto = json.loads(z.read(MANIFESTO))
            except ValueError:
                raise CopiaInvalida("corrompida")
            if not isinstance(manifesto, dict) or manifesto.get("programa") != PROGRAMA:
                raise CopiaInvalida("outro_programa")
            formato = manifesto.get("formato")
            if not isinstance(formato, int) or formato > FORMATO:
                raise CopiaInvalida("formato_novo")
            versao = str(manifesto.get("versao") or "")
            if (versao.isdigit() and str(versao_atual or "").isdigit()
                    and int(versao) > int(versao_atual)):
                raise CopiaInvalida("versao_nova", versao)
            infos = _entradas_validas(z)
            if z.testzip():
                raise CopiaInvalida("corrompida")
            contagens = manifesto.get("contagens")
            if banco_em is not None and BANCO_NO_ZIP in nomes:
                contagens = _conferir_o_banco_do_zip(z, banco_em)
    except CopiaInvalida:
        raise
    except (OSError, NotImplementedError, RuntimeError, *_ZIP_ESTRAGADO) as e:
        # `RuntimeError`: arquivo com senha. `NotImplementedError`: compressao
        # que este Python nao sabe. Nenhum dos dois saiu deste programa.
        raise CopiaInvalida("corrompida", f"{type(e).__name__}: {e}")
    return {
        "nome": os.path.basename(caminho), "bytes": os.path.getsize(caminho),
        "feita_em": manifesto.get("feita_em"), "hora_local": manifesto.get("hora_local"),
        "motivo": manifesto.get("motivo") if manifesto.get("motivo") in MOTIVOS else None,
        "versao": versao or None,
        "instalacao": (manifesto["instalacao"]
                       if instalacao_valida(manifesto.get("instalacao")) else None),
        "segredos": any(i.filename.startswith(SEGREDOS_NO_ZIP) for i in infos),
        "tem_banco": BANCO_NO_ZIP in nomes,
        "contagens": contagens if isinstance(contagens, dict) else {},
    }


def _conferir_o_banco_do_zip(z: zipfile.ZipFile, pasta: str) -> dict:
    os.makedirs(pasta, exist_ok=True)
    temporario = os.path.join(pasta, f".conferir-{uuid.uuid4().hex[:8]}.tmp")
    try:
        with z.open(BANCO_NO_ZIP) as de, _abrir_privado(temporario) as para:
            shutil.copyfileobj(de, para, 1024 * 1024)
        con = sqlite3.connect(temporario)
        try:
            if _conferir_banco(con):
                raise CopiaInvalida("banco_quebrado")
        finally:
            con.close()
        return contar(temporario)
    except sqlite3.DatabaseError as e:
        raise CopiaInvalida("banco_quebrado", str(e))
    finally:
        _apagar(temporario)


# --------------------------------------------------------------------------- #
# Voltar: preparar
# --------------------------------------------------------------------------- #

def guardar_o_de_agora(data_dir: str, banco: Optional[str], **opcoes) -> dict:
    """O que existe agora, guardado antes de voltar outra copia.

    Se o banco de agora esta quebrado -- que e um dos motivos de alguem querer
    voltar --, a copia normal e recusada, e fica o arquivo do banco como ele
    esta, ao lado das copias: ainda da para tentar tirar algo dele."""
    try:
        return {"nome": fazer(data_dir, banco, motivo="restaurar", **opcoes)["nome"]}
    except CopiaFalhou as e:
        if e.codigo != "banco_quebrado" or not banco or not os.path.exists(banco):
            raise
        nome = f"banco-com-defeito-{time.strftime('%Y-%m-%d_%H-%M-%S')}.db"
        shutil.copyfile(banco, os.path.join(pasta_das_copias(data_dir), nome))
        return {"nome": nome, "defeito": True}


def _area(data_dir: str) -> str:
    return os.path.join(pasta_das_copias(data_dir), AREA)


def pendente(data_dir: str) -> Optional[dict]:
    """A volta preparada que ainda nao aconteceu, ou None."""
    return _ler_json(os.path.join(_area(data_dir), PEDIDO)) or None


def desistir(data_dir: str) -> None:
    """Joga fora a volta preparada. So antes do boot: ate ali nada foi trocado."""
    shutil.rmtree(_area(data_dir), ignore_errors=True)


def preparar(data_dir: str, banco: Optional[str], copia: str, *,
             agora: Optional[datetime] = None, versao_atual: Optional[str] = None,
             antes: Optional[str] = None,
             acertar: Optional[Callable[[str], object]] = None) -> dict:
    """Deixa a volta pronta para o proximo boot e devolve o pedido.

    Nada do que esta valendo e tocado aqui. O `pedido.json` e gravado por
    ultimo: uma area sem ele e um preparo que nao terminou, e o boot a apaga.

    `acertar` leva o banco da copia as tabelas e as regras de agora
    (`db_acerto`): numa copia de meses atras, a tabela que ainda nao existia nao
    teria onde guardar o que aconteceu depois. Os fatos so entram na hora da
    troca (`aplicar_pendente`): entre uma coisa e outra o programa ainda posta.
    """
    agora = _agora(agora)
    if not banco:
        raise CopiaInvalida("banco_externo")
    resumo = conferir(copia, versao_atual=versao_atual, banco_em=pasta_das_copias(data_dir))
    if not resumo["tem_banco"]:
        raise CopiaInvalida("sem_banco")
    area = _area(data_dir)
    shutil.rmtree(area, ignore_errors=True)
    os.makedirs(area, exist_ok=True)
    try:
        with zipfile.ZipFile(copia) as z:
            for info in _entradas_validas(z):
                if info.filename in (MANIFESTO, LEIA_ME):
                    continue
                destino = os.path.join(area, *info.filename.split("/"))
                os.makedirs(os.path.dirname(destino), exist_ok=True)
                with z.open(info) as de, _abrir_privado(destino) as para:
                    shutil.copyfileobj(de, para, 1024 * 1024)
        if acertar is not None:
            acertar(os.path.join(area, BANCO_NO_ZIP))
        pedido = {"id": uuid.uuid4().hex, "copia": resumo, "preparado_em": _iso(agora),
                  "antes": antes, "tentativas": 0}
        _gravar_json(os.path.join(area, PEDIDO), pedido)
        return pedido
    except CopiaInvalida:
        desistir(data_dir)
        raise
    except (OSError, sqlite3.Error, *_ZIP_ESTRAGADO) as e:
        desistir(data_dir)
        raise CopiaFalhou("sem_espaco" if _sem_espaco(e) else "gravar",
                          f"{type(e).__name__}: {e}")


# --------------------------------------------------------------------------- #
# Voltar: aplicar, no boot
# --------------------------------------------------------------------------- #

#: Quantos boots recomecam uma volta INTERROMPIDA (a luz caiu, o processo foi
#: morto) antes de desistir: uma volta que derruba o motor nao pode impedi-lo de
#: abrir para sempre. A que FALHOU desiste na hora (`_volta_que_nao_entrou`).
TENTATIVAS_DE_APLICAR = 3
#: O banco de agora, na area, enquanto a troca acontece.
BANCO_DE_ANTES = "banco-de-antes.db"
#: O da copia ja com os fatos, pronto para entrar. A troca e ele mudando de lugar.
RASCUNHO = "banco-que-volta.db"


def _trocar_o_banco(novo: str, banco: str, esperas: Iterable[float]) -> None:
    """Poe o `novo` no lugar do banco de agora. Levanta OSError sem estragar
    nada: o de agora sai para o lado ANTES (no Windows e isso que falha, quando
    alguem o tem aberto), e volta se o novo nao entrar.

    O diario (`-journal`, `-wal`) sai junto com o banco dele. Deixado ali, o
    SQLite o aplicaria no banco NOVO na primeira abertura -- escreveria paginas
    de um banco em cima de outro.
    """
    guardado = os.path.join(os.path.dirname(novo), BANCO_DE_ANTES)
    ultimo: Optional[OSError] = None
    for espera in esperas:
        if espera:
            time.sleep(espera)
        try:
            if os.path.exists(banco):
                _mover(banco, guardado)
            for sufixo in ("-journal", "-wal", "-shm"):
                if os.path.exists(banco + sufixo):
                    _mover(banco + sufixo, guardado + sufixo)
            _mover(novo, banco)
            return
        except OSError as e:
            ultimo = e
            _repor_o_banco(guardado, banco)
    raise ultimo or OSError("nao deu para trocar o banco")


def _repor_o_banco(guardado: str, banco: str) -> None:
    """O banco que saiu para o lado volta ao lugar, se o lugar esta vazio: a
    troca falhou no meio, ou a luz caiu entre as duas metades dela. Sem isto o
    boot seguinte nao acharia o banco de agora, e perderia o que so ele sabe."""
    if os.path.exists(banco) or not os.path.exists(guardado):
        return
    with contextlib.suppress(OSError):
        _mover(guardado, banco)
    for sufixo in ("-journal", "-wal", "-shm"):
        if os.path.exists(guardado + sufixo):
            with contextlib.suppress(OSError):
                _mover(guardado + sufixo, banco + sufixo)


def juntar(atual: dict, da_copia: dict) -> dict:
    """O documento de agora com o que faltava. O que ja existe fica."""
    return {**da_copia, **atual}


def _voltar_arquivos(area: str, data_dir: str, log: Callable,
                     dispensar: Optional[Mapping] = None) -> dict:
    """Os arquivos da copia: so os que faltam. Devolve quantos vieram."""
    vieram, falharam, dispensar = 0, 0, dispensar or {}
    for prefixo in (DADOS_NO_ZIP, SEGREDOS_NO_ZIP):
        base = os.path.join(area, prefixo.rstrip("/"))
        for raiz, _pastas, nomes in os.walk(base):
            for nome in sorted(nomes):
                origem = os.path.join(raiz, nome)
                rel = os.path.relpath(origem, base).replace(os.sep, "/")
                destino = os.path.join(data_dir, *rel.split("/"))
                try:
                    if rel in _JUNTAR:
                        atual = _ler_json(destino)
                        junto = juntar(atual, {k: v for k, v in _ler_json(origem).items()
                                               if k not in dispensar.get(rel, ())})
                        if junto != atual:
                            _gravar_json(destino, junto)
                            vieram += 1
                    elif not os.path.exists(destino):
                        _mover(origem, destino)
                        vieram += 1
                except OSError as e:
                    falharam += 1
                    log(f"⚠️  Backup: {rel} nao voltou ({type(e).__name__}).")
    return {"vieram": vieram, "falharam": falharam}


def aplicar_pendente(data_dir: str, banco: Optional[str], *,
                     agora: Optional[datetime] = None, log: Callable = print,
                     dispensar: Optional[Mapping] = None,
                     esperas: Iterable[float] = (0.0, 0.5, 1.0, 2.0, 4.0, 6.0)
                     ) -> Optional[dict]:
    """Aplica a volta preparada, se houver. Roda no boot, antes de qualquer
    leitura do `DATA_DIR`, e nunca levanta: o motor sobe de qualquer jeito.

    A ordem importa, e cada passo pode ser repetido se a luz cair no meio: os
    fatos de agora num rascunho do banco que volta, a conferencia (ele nunca fica
    valendo sem ela), a troca, os arquivos, e so no fim a area some.

    **Os fatos sao lidos aqui, e nao no `preparar`**: entre o pedido e o boot o
    programa ainda pode ter postado (quem abre pelo codigo fecha e abre a mao, e
    leva o tempo que levar).

    **A volta que falhou nao fica para o proximo boot.** Ele pode ser amanha, e
    o banco voltaria sozinho para a copia, levando um dia inteiro de escolhas de
    quem achou que ela nao tinha dado certo. Quem quiser pede de novo.

    **Trocado o banco, a volta aconteceu**: o que falhar dali em diante (um
    arquivo, o disco cheio) e um aviso, e nunca solta a conferencia.

    `dispensar` (`{"chaves.json": {nomes}}`) sao os segredos que esta maquina ja
    tem por outro caminho, o `.env`: vindos da copia, passariam por cima dele, e
    a edicao seguinte do `.env` nao teria efeito nenhum.
    """
    area = _area(data_dir)
    if not os.path.isdir(area):
        return None
    pedido = pendente(data_dir)
    if not pedido:
        _apagar_a_area(data_dir, banco)
        return None
    agora = _agora(agora)
    copia = pedido.get("copia") or {}
    quando = copia.get("hora_local") or copia.get("feita_em") or "?"
    # O banco da copia sai da area depois da troca (e o `preparar` nao aceita copia
    # sem ele): area sem banco e uma volta que ja aconteceu e parou nos arquivos. Se ele
    # ficou (preso por um antivirus), quem diz e o rascunho, que sai no instante dela.
    ja_trocou = not os.path.exists(os.path.join(area, BANCO_NO_ZIP)) or (
        not os.path.exists(os.path.join(area, RASCUNHO))
        and _conferencia_desta_volta(data_dir, pedido) is not None)
    problema: Optional[Exception] = None
    try:
        tentativas = int(pedido.get("tentativas") or 0) + 1
        if tentativas > TENTATIVAS_DE_APLICAR:
            raise RuntimeError(f"a volta parou no meio {TENTATIVAS_DE_APLICAR} vezes")
        _gravar_json(os.path.join(area, PEDIDO), {**pedido, "tentativas": tentativas})
        if not ja_trocou:
            _voltar_o_banco(data_dir, banco, pedido, agora, esperas)
    except Exception as e:  # noqa: BLE001 -- o motor sobe com o que havia
        if not ja_trocou:
            return _volta_que_nao_entrou(data_dir, banco, pedido, quando, agora, e, log)
        problema = e
    arquivos_ = {"vieram": 0, "falharam": 0}
    if problema is None:
        try:
            arquivos_ = _voltar_arquivos(area, data_dir, log, dispensar)
            if instalacao_valida(copia.get("instalacao")):
                _virar(data_dir, copia["instalacao"], _o_que_falta_saber(data_dir))
        except Exception as e:  # noqa: BLE001
            problema = e
    if problema is not None:
        log(f"⚠️  Backup: o banco voltou, mas o resto da copia nao veio inteiro "
            f"({type(problema).__name__}: {problema}).")
    with contextlib.suppress(Exception):
        mudar_estado(data_dir, restauracao={
            "quando": _iso(agora), "copia": copia.get("nome"), "ok": True}, erro=None)
    shutil.rmtree(area, ignore_errors=True)
    log(f"⏪ Backup: o banco voltou para a copia de {quando}; "
        f"{arquivos_['vieram']} arquivo(s) que faltavam vieram junto. Nada e postado "
        "ate a conferencia no painel.")
    return {"ok": True, "copia": copia, **arquivos_}


def _conferencia_desta_volta(data_dir: str, pedido: dict) -> Optional[dict]:
    """A que esta volta ja escreveu (antes da troca), se escreveu."""
    c = conferencia(data_dir)
    return c if c and pedido.get("id") and c.get("pedido") == pedido["id"] else None


def _o_que_falta_saber(data_dir: str) -> Optional[str]:
    """A duvida desta volta, pela conferencia que ela abriu."""
    c = conferencia(data_dir)
    if c is None:
        return None
    if c.get("de_outra"):
        return "outra"
    return None if c.get("leu_o_de_agora") else "banco"


def _apagar_a_area(data_dir: str, banco: Optional[str]) -> None:
    """A area sai -- menos o banco de agora, se ele nao conseguiu voltar ao lugar
    (o disco falhou nas duas mudancas): ele vai para junto das copias."""
    area = _area(data_dir)
    guardado = os.path.join(area, BANCO_DE_ANTES)
    if banco:
        _repor_o_banco(guardado, banco)
    if os.path.exists(guardado) and not (banco and os.path.exists(banco)):
        salvo = os.path.join(pasta_das_copias(data_dir),
                             f"banco-de-antes-{time.strftime('%Y-%m-%d_%H-%M-%S')}.db")
        try:
            os.replace(guardado, salvo)
        except OSError:
            return              # nem isso: a area fica, com o banco dentro
    shutil.rmtree(area, ignore_errors=True)


def _voltar_o_banco(data_dir: str, banco: Optional[str], pedido: dict, agora: datetime,
                    esperas: Iterable[float]) -> None:
    """Os fatos, a conferencia e a troca. Levanta se o banco nao trocou."""
    if not banco:
        raise OSError("esta instalacao usa um banco externo")
    area = _area(data_dir)
    _repor_o_banco(os.path.join(area, BANCO_DE_ANTES), banco)
    guardado = os.path.join(area, BANCO_NO_ZIP)
    # A conferencia que alguem deixou aberta. Se a luz caiu numa tentativa desta mesma
    # volta, ela esta dentro da que a tentativa escreveu.
    desta = _conferencia_desta_volta(data_dir, pedido)
    aberta = (desta.get("de_antes") if desta else conferencia(data_dir)) or {}
    # Num rascunho: a tentativa seguinte recomeca da copia como ela e.
    rascunho = os.path.join(area, RASCUNHO)
    copia = pedido.get("copia") or {}
    shutil.copyfile(guardado, rascunho)
    # O que ninguem respondeu nela continua sendo pergunta -- menos para quem esta
    # desfazendo aquela volta: a agenda das perguntas e a que a pessoa nao quis.
    feito = conciliar(rascunho, banco, agora,
                      duvidas=[p["id"] for p in aberta.get("pendentes") or []],
                      perguntar=not copia.get("nome") or copia["nome"] != aberta.get("antes"))
    if em_duvida(data_dir).get(copia.get("instalacao")) == "banco":
        feito["leu_o_de_agora"] = False
    nova = {"desde": _iso(agora), "pedido": pedido.get("id"),
            "copia": copia, "antes": pedido.get("antes"),
            # A de outro computador: o banco daqui nao sabe o que ELE postou depois.
            "de_outra": e_de_outra(data_dir, copia.get("instalacao")),
            **feito, "registrar": True}
    if aberta:
        nova["de_antes"] = {c: v for c, v in aberta.items() if c != "de_antes"}
    _gravar_json(os.path.join(pasta_das_copias(data_dir), CONFERENCIA), nova)
    _trocar_o_banco(rascunho, banco, esperas)
    _apagar(guardado)


def _devolver_a_conferencia(data_dir: str, pedido: dict) -> None:
    """A volta nao entrou, e o banco continua o de antes: a conferencia tambem. Sem a
    que estava aberta, o agendador postaria o que ela ainda pergunta; e a de uma volta
    que nunca entrou o pararia para sempre."""
    desta = _conferencia_desta_volta(data_dir, pedido)
    if desta is None:
        return
    caminho = os.path.join(pasta_das_copias(data_dir), CONFERENCIA)
    if desta.get("de_antes"):
        with contextlib.suppress(OSError):      # na pior, fica a desta: tambem segura
            _gravar_json(caminho, desta["de_antes"])
    else:
        _apagar(caminho)


def _volta_que_nao_entrou(data_dir: str, banco: Optional[str], pedido: dict, quando: str,
                          agora: datetime, erro: Exception, log: Callable) -> dict:
    _devolver_a_conferencia(data_dir, pedido)
    _apagar_a_area(data_dir, banco)
    with contextlib.suppress(Exception):
        mudar_estado(data_dir, restauracao={
            "quando": _iso(agora), "copia": (pedido.get("copia") or {}).get("nome"),
            "ok": False, "detalhe": f"{type(erro).__name__}: {erro}"[:300]})
    log(f"⚠️  Backup: nao deu para voltar para a copia de {quando} "
        f"({type(erro).__name__}: {erro}). Nada mudou: continua valendo o que havia.")
    return {"ok": False, "erro": f"{type(erro).__name__}: {erro}"}


# --------------------------------------------------------------------------- #
# A conferencia: nada e postado ate a pessoa olhar
# --------------------------------------------------------------------------- #

def em_conferencia(data_dir: str) -> bool:
    """Se o agendador e a automacao estao parados esperando a conferencia.
    Barato de proposito (um `stat`): e perguntado a cada volta de cada laco."""
    return os.path.exists(os.path.join(pasta_das_copias(data_dir), CONFERENCIA))


def conferencia(data_dir: str) -> Optional[dict]:
    with _trava:
        if not em_conferencia(data_dir):
            return None
        dados = _ler_json(os.path.join(pasta_das_copias(data_dir), CONFERENCIA))
    pendentes = [p for p in dados.get("pendentes") or []
                 if isinstance(p, dict) and p.get("id")]
    return {**dados, "pendentes": pendentes}


def mudar_conferencia(data_dir: str, **campos) -> Optional[dict]:
    with _trava:
        dados = conferencia(data_dir)
        if dados is None:
            return None
        dados.update(campos)
        _gravar_json(os.path.join(pasta_das_copias(data_dir), CONFERENCIA), dados)
        return dados


def resolver(data_dir: str, ids: Iterable[str]) -> Optional[dict]:
    """Tira da lista os posts que a pessoa ja decidiu."""
    decididos = set(ids)
    with _trava:
        dados = conferencia(data_dir)
        if dados is None:
            return None
        return mudar_conferencia(data_dir, pendentes=[
            p for p in dados["pendentes"] if p["id"] not in decididos])


def terminar_conferencia(data_dir: str) -> bool:
    """Solta o agendador e a automacao. So com a lista vazia."""
    with _trava:
        dados = conferencia(data_dir)
        if dados is None:
            return True
        if dados["pendentes"]:
            return False
        _apagar(os.path.join(pasta_das_copias(data_dir), CONFERENCIA))
        if em_conferencia(data_dir):
            return False
        with contextlib.suppress(OSError):      # na pior, a proxima volta pergunta mais
            _sem_duvida(data_dir, (dados.get("copia") or {}).get("instalacao"))
        return True
