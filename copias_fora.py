"""O segundo lugar do backup: outro disco, um HD externo ou a pasta da nuvem (7.12).

As copias de `copias.py` moram no mesmo disco do programa: salvam de um canal
apagado, nao de um disco que morre. Aqui elas vao para uma pasta que a pessoa
escolhe, junto com um espelho dos projetos (os cortes prontos e, se ela quiser,
os videos originais). Se a pasta e a do OneDrive ou do Google Drive, quem poe na
nuvem e o programa deles: nenhuma conta, nenhuma chave, nenhum custo.

**So se escreve onde a nossa marca esta** (`.pasta-do-backup`). Quem a cria e
quem sabe que a pasta e aquela: o script do Windows, no Docker, ou o motor, na
hora em que a pessoa escolhe a pasta. Dai em diante, sem a marca, nada e
gravado. O motivo sao dois enganos silenciosos:

- HD externo desligado: a letra `E:` some, ou vira a de outro disco;
- Docker: quando a pasta nao pode ser montada (nuvem fechada, unidade que o
  Docker nao enxerga), o container sobe com uma pasta VAZIA no lugar, dentro da
  maquina virtual dele. O programa copiaria GBs para um lugar que ninguem ve, e
  diria que esta tudo bem.

**O espelho nunca apaga na hora.** Um projeto que sumiu daqui e exatamente o que
se quer ter do outro lado: so sai de la o que a pessoa apagou pelo programa, e 30
dias depois. O arquivo que sumiu de DENTRO de um projeto (a legenda trocada, mas
tambem o video apagado sem querer) espera os mesmos 30 dias.

Stdlib pura, como o `copias.py`.
"""
from __future__ import annotations

import contextlib
import errno
import glob
import os
import re
import shutil
import threading
import uuid
from datetime import datetime, timedelta
from typing import Callable, Iterable, Mapping, Optional

import copias

NOSSA_PASTA = "Virtu Clips"
MARCA = ".pasta-do-backup"
LEIA_ME = "LEIA-ME.txt"
#: Dentro da pasta da instalacao: as copias, os projetos e a lista deles.
COPIAS = "backup"
PROJETOS = "projetos"
LISTA = "projetos.json"
#: Os videos enviados (que aqui moram em `uploads/`, fora da pasta do projeto).
ENVIADOS = ".enviado"
#: O que ja foi espelhado, na memoria DESTE computador. Ha pasta de nuvem que
#: nao guarda a data do arquivo: comparando so com o que esta la, cada volta
#: mandaria tudo de novo.
ESPELHO = "espelho.json"
#: Um projeto que esta voltando, ate estar inteiro.
TRAZENDO = ".trazendo-"

#: Dias que um projeto (ou um arquivo dele) apagado aqui continua la.
DIAS_DO_APAGADO = 30
#: Espaco que o espelho deixa livre no destino, e que "trazer" deixa aqui.
RESERVA = 1024 ** 3
#: Arquivo mexido ha menos que isto pode estar no meio de uma edicao.
ASSENTADO_S = 60
PEDACO = 4 * 1024 * 1024

_PROJETO = re.compile(r"^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$")

#: O que uma pasta de projeto tem de passageiro. Lista de EXCLUSAO, como a do
#: `copias.py`: o arquivo que uma etapa futura criar entra sozinho.
_PASSAGEIRO = re.compile(
    r"^(temp_|previewsrc_|preview_|scenes_|montando_|clips_\d+\.zip$|\.audio16k\.wav$"
    r"|\.resume\.json$|\.restoring)"
    r"|\.(part|ytdl|tmp|parte)$|\.part-Frag\d+$")

#: O que faz de uma pasta do `output/` um projeto que a lista mostra.
_DE_PROJETO = ("criacao.json", "compilacao.json")


class LugarInvalido(ValueError):
    """`codigo`: vazio | relativo | nao_existe | nao_e_pasta | do_programa |
    sem_permissao | ilegivel."""

    def __init__(self, codigo: str):
        super().__init__(codigo)
        self.codigo = codigo


class Pausa(Exception):
    """Um video comecou a ser processado: o disco e dele agora."""


class _SemEspaco(Exception):
    pass


def _longo(caminho: str) -> str:
    """No Windows, um caminho de mais de 260 letras so abre com o prefixo. Os
    cortes levam o titulo do video no nome, e a pasta da nuvem ja e comprida."""
    if os.name != "nt" or len(caminho) < 200 or caminho.startswith("\\\\?\\"):
        return caminho
    inteiro = os.path.abspath(caminho)
    if inteiro.startswith("\\\\"):
        return "\\\\?\\UNC\\" + inteiro[2:]
    return "\\\\?\\" + inteiro


# --------------------------------------------------------------------------- #
# Onde
# --------------------------------------------------------------------------- #

OPCOES = ("segredos", "projetos", "originais")


def onde(data_dir: str, environ: Mapping = os.environ) -> dict:
    """`{"raiz", "mostrar", "por"}`: a pasta que vale, como o programa a ve e
    como a pessoa a conhece.

    No Docker quem escolhe e o atalho do Windows (`atalhos\\backup.bat`): o
    container so enxerga o que foi montado, e a pasta chega por `BACKUP_FORA`."""
    montada = (environ.get("BACKUP_FORA") or "").strip()
    if montada:
        return {"raiz": montada, "por": "atalho",
                "mostrar": (environ.get("BACKUP_FORA_NO_WINDOWS") or "").strip() or montada}
    escolhida = (copias.ler_config(data_dir).get("fora") or {}).get("pasta")
    if isinstance(escolhida, str) and escolhida.strip():
        return {"raiz": escolhida, "mostrar": escolhida, "por": "site"}
    return {"raiz": None, "mostrar": None, "por": None}


def opcoes(data_dir: str) -> dict:
    """O que vai para la. Nada disto vem ligado: os segredos porque a pasta
    pode ser de uma nuvem, os videos porque sao GBs."""
    fora = copias.ler_config(data_dir).get("fora") or {}
    return {nome: bool(fora.get(nome)) for nome in OPCOES}


def mudar(data_dir: str, **campos) -> dict:
    """Muda a pasta (`pasta`) e as opcoes. `pasta=None` esquece o lugar."""
    with copias._trava:
        cfg = copias.ler_config(data_dir)
        fora = dict(cfg.get("fora") or {})
        for nome in OPCOES:
            if nome in campos:
                fora[nome] = bool(campos[nome])
        if "pasta" in campos:
            if campos["pasta"]:
                fora["pasta"] = campos["pasta"]
            else:
                fora.pop("pasta", None)
        cfg["fora"] = fora
        copias.gravar_config(data_dir, cfg)
    return opcoes(data_dir)


def ler_marca(raiz: str) -> Optional[str]:
    """O id da pasta de backup, ou None se a marca nao esta la."""
    try:
        with open(os.path.join(raiz, NOSSA_PASTA, MARCA), "rb") as f:
            texto = f.read(4096)
    except OSError:
        return None
    # O PowerShell do Windows grava com BOM, e as vezes em UTF-16.
    for codificacao in ("utf-8-sig", "utf-16"):
        with contextlib.suppress(UnicodeError):
            palavras = re.findall(r"[0-9A-Za-z-]{8,64}", texto.decode(codificacao))
            if palavras:
                return palavras[0]
    return "sem-id"


def tem_marca(raiz: str) -> bool:
    """A marca esta la, mesmo que nao de para ler agora."""
    return os.path.lexists(os.path.join(raiz, NOSSA_PASTA, MARCA))


def situacao(raiz: Optional[str]) -> str:
    """`sem_lugar` | `sumiu` | `sem_marca` | `erro` | `ok`. So olha: gravar um
    arquivo de teste a cada volta seria um arquivo a mais para a nuvem subir e
    apagar. A pasta trancada aparece na primeira copia (`_motivo`)."""
    if not raiz:
        return "sem_lugar"
    if not os.path.isdir(raiz):
        return "sumiu"
    if ler_marca(raiz) is not None:
        return "ok"
    # A pasta e a certa, e quem falhou foi a leitura: a nuvem fechada, com o arquivo
    # so na internet. Dizer "nao e a sua pasta" mandaria escolher outra.
    return "erro" if tem_marca(raiz) else "sem_marca"


def _motivo(erro: BaseException, raiz: str) -> str:
    """O que uma falha ao gravar la quer dizer para a pessoa."""
    if isinstance(erro, _SemEspaco) or copias._sem_espaco(erro):
        return "sem_espaco"
    agora = situacao(raiz)
    if agora != "ok":
        return agora
    if getattr(erro, "errno", None) in (errno.EACCES, errno.EPERM, errno.EROFS):
        return "so_leitura"
    return "erro"


_TEXTO_DA_PASTA = """Virtu Clips: a pasta do backup

O programa guarda aqui, sozinho, as cópias de segurança e (se você marcou a
opção) os cortes prontos dos seus projetos.

- Não mude o nome desta pasta nem apague o arquivo .pasta-do-backup: é por ele
  que o programa sabe que está no lugar certo.
- Cada pasta "desde-..." é uma instalação do programa. Se você trocar de
  computador, a antiga continua aqui.

Para recuperar tudo num computador novo: instale o Virtu Clips, vá em
Configurações, na parte Backup, e escolha esta mesma pasta.
"""


def preparar_lugar(raiz: str) -> str:
    """Cria a nossa pasta e a marca dentro da escolhida, e devolve o id dela.
    Uma marca que ja existe fica: e a pasta de antes, com as copias de antes."""
    try:
        os.makedirs(os.path.join(raiz, NOSSA_PASTA), exist_ok=True)
        marca = ler_marca(raiz)
        if marca is None and tem_marca(raiz):
            raise LugarInvalido("ilegivel")     # uma nova por cima seria outra pasta
        if marca is None:
            marca = uuid.uuid4().hex
            with open(os.path.join(raiz, NOSSA_PASTA, MARCA), "w", encoding="utf-8") as f:
                f.write(marca + "\n")
        leia_me = os.path.join(raiz, NOSSA_PASTA, LEIA_ME)
        # Sempre, e nao so quando falta: e a prova de que da para gravar numa
        # pasta que ja tinha a marca de antes.
        with open(leia_me, "w", encoding="utf-8-sig", newline="\r\n") as f:
            f.write(_TEXTO_DA_PASTA)
    except OSError:
        raise LugarInvalido("sem_permissao")
    return marca


def _dentro(filho: str, pai: str) -> bool:
    try:
        filho, pai = (os.path.normcase(os.path.realpath(c)) for c in (filho, pai))
        return os.path.commonpath([filho, pai]) == pai
    except ValueError:      # discos diferentes, no Windows
        return False


def validar_pasta(texto, do_programa: Iterable[str] = ()) -> str:
    """O caminho que a pessoa colou, pronto para usar. Levanta `LugarInvalido`."""
    if not isinstance(texto, str) or not texto.strip():
        raise LugarInvalido("vazio")
    caminho = texto.strip().strip('"').strip()     # "Copiar como caminho" poe aspas
    if not os.path.isabs(caminho):
        raise LugarInvalido("relativo")
    caminho = os.path.normpath(caminho)
    if not os.path.exists(caminho):
        raise LugarInvalido("nao_existe")
    if not os.path.isdir(caminho):
        raise LugarInvalido("nao_e_pasta")
    # Escolheu a nossa pasta, e nao a de cima: vale a de cima.
    pai = os.path.dirname(caminho)
    if os.path.basename(caminho) == NOSSA_PASTA and tem_marca(pai):
        caminho = pai
    if any(p and _dentro(caminho, p) for p in do_programa):
        raise LugarInvalido("do_programa")
    return caminho


def mesmo_disco(raiz: str, data_dir: str) -> bool:
    try:
        return os.stat(raiz).st_dev == os.stat(data_dir).st_dev
    except OSError:
        return False


# --------------------------------------------------------------------------- #
# Sugestoes de lugar (so no Windows, sem Docker)
# --------------------------------------------------------------------------- #

def pastas_de_nuvem(environ: Mapping = os.environ,
                    unidades: Iterable[dict] = ()) -> list:
    """As pastas de nuvem deste computador: `[{"nome", "pasta", "tipo"}]`."""
    achadas = []

    def poe(nome: str, pasta) -> None:
        if isinstance(pasta, str) and pasta and os.path.isdir(pasta) \
                and not any(os.path.normcase(a["pasta"]) == os.path.normcase(pasta)
                            for a in achadas):
            achadas.append({"nome": nome, "pasta": pasta, "tipo": "nuvem"})

    poe("OneDrive", environ.get("OneDriveConsumer"))
    poe("OneDrive", environ.get("OneDrive"))
    poe("OneDrive da empresa", environ.get("OneDriveCommercial"))
    for unidade in unidades:
        if "google drive" in (unidade.get("nome") or "").lower():
            for sub in ("Meu Drive", "My Drive", "Mi unidad"):
                poe("Google Drive", os.path.join(unidade["raiz"], sub))
    casa = environ.get("USERPROFILE") or ""
    if casa:
        for sub in ("Meu Drive", "My Drive", "Google Drive"):
            poe("Google Drive", os.path.join(casa, sub))
        poe("iCloud Drive", os.path.join(casa, "iCloudDrive"))
    for base in (environ.get("LOCALAPPDATA"), environ.get("APPDATA")):
        if base:
            dados = copias._ler_json(os.path.join(base, "Dropbox", "info.json"))
            for conta in ("personal", "business"):
                poe("Dropbox", (dados.get(conta) or {}).get("path")
                    if isinstance(dados.get(conta), dict) else None)
    return achadas


def unidades_do_windows() -> list:
    """`[{"raiz": "D:\\\\", "nome": "Backup", "tipo": 2|3|4, "livre": bytes}]`.
    Vazia fora do Windows."""
    if os.name != "nt":
        return []
    import ctypes
    k32 = ctypes.windll.kernel32
    saida = []
    # Sem isto, perguntar a um leitor de cartao vazio abre uma caixa do Windows
    # "insira um disco", numa janela que ninguem esta vendo.
    antes = k32.SetErrorMode(0x0001)
    try:
        mapa = k32.GetLogicalDrives()
        for i in range(26):
            if not mapa & (1 << i):
                continue
            raiz = f"{chr(65 + i)}:\\"
            tipo = k32.GetDriveTypeW(raiz)
            if tipo not in (2, 3, 4):     # removivel, fixo, rede
                continue
            nome = ctypes.create_unicode_buffer(261)
            if not k32.GetVolumeInformationW(raiz, nome, 261, None, None, None, None, 0):
                continue
            with contextlib.suppress(OSError):
                saida.append({"raiz": raiz, "nome": nome.value, "tipo": tipo,
                              "livre": shutil.disk_usage(raiz).free})
    finally:
        k32.SetErrorMode(antes)
    return saida


def lugares(data_dir: str, environ: Mapping = os.environ,
            unidades: Optional[list] = None) -> list:
    """Onde guardar, em ordem: as nuvens (sobrevivem ao computador inteiro) e
    os outros discos. O disco do programa nao entra: nao protege de nada."""
    unidades = unidades_do_windows() if unidades is None else unidades
    nuvens = pastas_de_nuvem(environ, unidades)
    # Repetido aqui: "tipo" 4 e a unidade do Google Drive ou uma pasta de rede.
    letra = os.path.splitdrive(os.path.abspath(data_dir))[0].upper()
    discos = []
    for u in unidades:
        if u["raiz"].rstrip("\\").upper() == letra \
                or any(_dentro(n["pasta"], u["raiz"]) and "google" in n["nome"].lower()
                       for n in nuvens):
            continue
        discos.append({
            "nome": f"{u['nome'] or 'Disco'} ({u['raiz'][:2]})", "pasta": u["raiz"],
            "tipo": {2: "externo", 4: "rede"}.get(u["tipo"], "disco"), "livre": u["livre"]})
    return nuvens + discos


# --------------------------------------------------------------------------- #
# Levar as copias
# --------------------------------------------------------------------------- #

def pasta_da_instalacao(raiz: str, instalacao: str) -> str:
    if not copias.instalacao_valida(instalacao):
        raise ValueError("instalacao invalida")
    return os.path.join(raiz, NOSSA_PASTA, instalacao)


def _livre(pasta: str) -> Optional[int]:
    """Bytes livres, ou None quando o disco nao sabe dizer (unidade virtual).

    Do segundo lugar, sempre com a NOSSA pasta: no Docker so ela e montada, e a
    de cima e do disco do container."""
    try:
        uso = shutil.disk_usage(pasta)
    except OSError:
        return None
    return uso.free if uso.total else None


def levar_copias(data_dir: str, raiz: str, instalacao: str, com_segredos: bool) -> dict:
    """Poe la os ZIPs que faltam e tira os que a retencao nao guarda mais.

    So vai o que ficaria la de qualquer jeito: sem essa conta, a copia que a
    poda acabou de tirar seria mandada de novo na volta seguinte, para sempre.
    `com_chaves` no estado diz quais foram com os segredos: desmarcada a opcao,
    os que ja estao la perdem a pasta `segredos/`."""
    daqui = copias.pasta_das_copias(data_dir)
    la = os.path.join(pasta_da_instalacao(raiz, instalacao), COPIAS)
    os.makedirs(la, exist_ok=True)
    for resto in glob.glob(os.path.join(glob.escape(la), "*.parte")):
        copias._apagar(resto)
    presentes = {c["nome"]: c for c in copias.listar(la)}
    locais = {c["nome"]: c for c in copias.listar(daqui)}
    saem = set(copias.a_apagar({**locais, **presentes}.values()))
    com_chaves = set((copias.ler_estado(data_dir).get("com_chaves") or []))
    levadas = []
    try:
        for nome, copia in sorted(locais.items(), reverse=True):   # a mais nova primeiro
            if nome in presentes or nome in saem:
                continue
            livre = _livre(la)
            if livre is not None and livre < copia["bytes"] + 1024 * 1024:
                raise _SemEspaco
            try:
                copias.copiar_para(os.path.join(daqui, nome), os.path.join(la, nome),
                                   com_segredos)
            except FileNotFoundError:
                continue        # a poda daqui a tirou agora mesmo
            levadas.append(nome)
            (com_chaves.add if com_segredos else com_chaves.discard)(nome)
        if not com_segredos:
            for nome in sorted(com_chaves & set(presentes) - saem):
                de = os.path.join(daqui, nome)
                de = de if os.path.exists(de) else os.path.join(la, nome)
                copias.copiar_para(de, os.path.join(la, nome), False)
                com_chaves.discard(nome)
        tiradas = copias.podar(la)
    finally:
        ficaram = {c["nome"] for c in copias.listar(la)}
        copias.mudar_estado(data_dir, com_chaves=sorted(com_chaves & ficaram) or None)
    guardadas = copias.listar(la)
    return {"levadas": levadas, "tiradas": tiradas, "copias": len(guardadas),
            "ultima": guardadas[0]["nome"] if guardadas else None}


# --------------------------------------------------------------------------- #
# O espelho dos projetos
# --------------------------------------------------------------------------- #

def _ler_espelho(data_dir: str, marca: str) -> dict:
    dados = copias._ler_json(os.path.join(copias.pasta_das_copias(data_dir), ESPELHO))
    # Outra pasta (ou outro HD na mesma letra): o que esta la e outra historia.
    if dados.get("marca") != marca or not isinstance(dados.get("projetos"), dict):
        return {"marca": marca, "projetos": {}}
    return dados


def _gravar_espelho(data_dir: str, espelho: dict) -> None:
    copias._gravar_json(os.path.join(copias.pasta_das_copias(data_dir), ESPELHO), espelho)


def _original(pasta: str, anotado: Optional[dict]) -> tuple:
    """`(nome do video original na pasta | None, anotacao)`.

    Mora no metadata, que carrega a transcricao inteira: so e aberto de novo
    quando o arquivo muda."""
    metas = sorted(glob.glob(os.path.join(glob.escape(pasta), "*_metadata.json")))
    if not metas:
        return None, {}
    try:
        st = os.stat(metas[0])
    except OSError:
        return None, {}
    chave = [st.st_size, st.st_mtime_ns]
    if anotado and anotado.get("meta") == chave:
        return anotado.get("nome"), anotado
    nome = copias._ler_json(metas[0]).get("source_video")
    nome = os.path.basename(nome) if isinstance(nome, str) and nome else None
    return nome, {"meta": chave, "nome": nome}


def _diz_que_e_projeto(rel: str) -> bool:
    """O arquivo que faz de uma pasta um projeto, e que aponta para os outros."""
    return "/" not in rel and (rel.endswith("_metadata.json") or rel in _DE_PROJETO)


def e_projeto(pasta: str) -> bool:
    return bool(glob.glob(os.path.join(glob.escape(pasta), "*_metadata.json"))
                or any(os.path.isfile(os.path.join(pasta, n)) for n in _DE_PROJETO))


def arquivos_do_projeto(pasta: str, enviados: Iterable[str] = (), *, originais: bool,
                        nome_do_original: Optional[str] = None) -> list:
    """`[(rel, caminho, tamanho, mtime_ns)]` do que um projeto leva para la."""
    saida = []

    def poe(rel: str, caminho: str) -> None:
        with contextlib.suppress(OSError):
            st = os.stat(caminho)
            saida.append((rel, caminho, st.st_size, st.st_mtime_ns))

    for raiz, pastas, nomes in os.walk(pasta):
        rel = os.path.relpath(raiz, pasta).replace(os.sep, "/")
        rel = "" if rel == "." else rel + "/"
        pastas[:] = sorted(p for p in pastas if not _PASSAGEIRO.search(p)
                           and not os.path.islink(os.path.join(raiz, p)))
        for nome in sorted(nomes):
            caminho = os.path.join(raiz, nome)
            if _PASSAGEIRO.search(nome) or os.path.islink(caminho):
                continue
            if not originais and not rel and nome == nome_do_original:
                continue
            poe(rel + nome, caminho)
    if originais:
        for caminho in sorted(enviados):
            poe(f"{ENVIADOS}/{os.path.basename(caminho)}", caminho)
    return saida


def _enviados(uploads_dir: str, job_id: str) -> list:
    return [c for c in glob.glob(os.path.join(glob.escape(uploads_dir), f"{job_id}_*"))
            if not _PASSAGEIRO.search(os.path.basename(c))]


def medir(output_dir: str, uploads_dir: str) -> dict:
    """Quanto o espelho ocuparia: `{"projetos", "bytes", "bytes_originais"}`."""
    total = {"projetos": 0, "bytes": 0, "bytes_originais": 0}
    try:
        nomes = os.listdir(output_dir)
    except OSError:
        return total
    for job_id in nomes:
        pasta = os.path.join(output_dir, job_id)
        if not _PROJETO.match(job_id) or not os.path.isdir(pasta) or not e_projeto(pasta):
            continue
        nome, _ = _original(pasta, None)
        todos = arquivos_do_projeto(pasta, _enviados(uploads_dir, job_id), originais=True)
        total["projetos"] += 1
        for rel, _caminho, tamanho, _ in todos:
            original = rel == nome or rel.startswith(ENVIADOS + "/")
            total["bytes_originais" if original else "bytes"] += tamanho
    return total


def _copiar_arquivo(origem: str, destino: str, parar: Callable[[], bool]) -> tuple:
    """Copia por pedacos e so entao poe o nome certo. Devolve `(tamanho, mtime)`
    da origem. Levanta `Pausa` se um video comecou no meio."""
    origem, destino = _longo(origem), _longo(destino)
    antes = os.stat(origem)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    parte = destino + ".parte"
    try:
        with open(origem, "rb") as de, open(parte, "wb") as para:
            while True:
                if parar():
                    raise Pausa
                pedaco = de.read(PEDACO)
                if not pedaco:
                    break
                para.write(pedaco)
            para.flush()
            with contextlib.suppress(OSError):
                os.fsync(para.fileno())
        depois = os.stat(origem)
        if (depois.st_size, depois.st_mtime_ns) != (antes.st_size, antes.st_mtime_ns):
            raise OSError("o arquivo mudou durante a copia")
        if os.path.getsize(parte) != antes.st_size:
            raise OSError("a copia saiu com outro tamanho")
        with contextlib.suppress(OSError):
            os.utime(parte, ns=(antes.st_atime_ns, antes.st_mtime_ns))
        os.replace(parte, destino)
    finally:
        copias._apagar(parte)
    return antes.st_size, antes.st_mtime_ns


def _ja_esta_la(destino: str, tamanho: int, mtime_ns: int, anotado) -> bool:
    """Se o arquivo de la e este. Pela anotacao DAQUI e pelo tamanho de la; sem
    anotacao (computador novo, espelho perdido), pela data, com os 2 s que um
    pendrive em FAT arredonda."""
    try:
        la = os.stat(_longo(destino))
    except OSError:
        return False
    if la.st_size != tamanho:
        return False
    if anotado is not None:
        return list(anotado) == [tamanho, mtime_ns]
    return abs(la.st_mtime - mtime_ns / 1e9) <= 2


#: Espelhar e trazer mexem na mesma anotacao, e o espelho pode levar horas: quem
#: quer trazer pede a vez (`_quer_a_vez`), e o espelho para no pedaco seguinte.
_trava_do_espelho = threading.Lock()
_quer_a_vez = threading.Event()


def espelhar(data_dir: str, output_dir: str, uploads_dir: str, raiz: str, instalacao: str,
             projetos: Iterable[dict], *, originais: bool, vivos: Iterable[str] = (),
             parar: Callable[[], bool] = lambda: False, agora: Optional[datetime] = None,
             avancar: Callable[[int, int], None] = lambda feitos, total: None) -> dict:
    """Leva os projetos para o segundo lugar, so o que mudou.

    `projetos` e `[{"id", "titulo", "criado_em"}]` na ordem em que vao (o mais
    novo primeiro: e o que faria mais falta). Devolve o resumo da volta, com a
    `situacao` `ok`, `pausado`, `sem_espaco`, `so_leitura`, `sumiu`, `sem_marca`
    ou `erro`."""
    with _trava_do_espelho:
        return _espelhar(data_dir, output_dir, uploads_dir, raiz, instalacao, projetos,
                         originais, set(vivos), lambda: parar() or _quer_a_vez.is_set(),
                         copias._agora(agora), avancar)


def _espelhar(data_dir, output_dir, uploads_dir, raiz, instalacao, projetos, originais,
              vivos, parar, agora, avancar) -> dict:
    marca = ler_marca(raiz)
    if marca is None:
        return {"situacao": situacao(raiz), "projetos": 0, "em_dia": 0, "arquivos": 0,
                "bytes": 0}
    base = os.path.join(pasta_da_instalacao(raiz, instalacao), PROJETOS)
    espelho = _ler_espelho(data_dir, marca)
    projetos = [p for p in projetos if _PROJETO.match(p.get("id") or "")
                and e_projeto(os.path.join(output_dir, p["id"]))]
    feito = {"situacao": "ok", "projetos": len(projetos), "em_dia": 0, "arquivos": 0,
             "bytes": 0}
    seguidas = 0
    for i, projeto in enumerate(projetos):
        avancar(i, len(projetos))
        job_id = projeto["id"]
        if job_id in vivos:
            continue
        pasta = os.path.join(output_dir, job_id)
        anotado = espelho["projetos"].get(job_id) or {}
        nome, anotacao = _original(pasta, anotado.get("original"))
        todos = arquivos_do_projeto(pasta, _enviados(uploads_dir, job_id),
                                    originais=originais, nome_do_original=nome)
        # `abs`: com a data no futuro (o relogio do computador estava errado no dia),
        # "ha menos de um minuto" seria verdade ate aquele dia chegar.
        if any(abs(agora.timestamp() - m / 1e9) < ASSENTADO_S for _r, _c, _t, m in todos):
            continue        # alguem esta mexendo nele agora
        destino = os.path.join(base, job_id)
        ja = dict(anotado.get("arquivos") or {})
        sumidos = dict(anotado.get("sumidos") or {})
        try:
            faltam = [(rel, caminho, t) for rel, caminho, t, m in todos
                      if not _ja_esta_la(os.path.join(destino, *rel.split("/")), t, m,
                                         ja.get(rel))]
            if faltam:
                if parar():
                    raise Pausa
                livre = _livre(os.path.join(raiz, NOSSA_PASTA))
                if livre is not None and livre < sum(t for _r, _c, t in faltam) + RESERVA:
                    raise _SemEspaco
            # Se o computador morrer no meio, o que chegou ainda vale. Num projeto que
            # la nao existe, o metadata vai na frente: sem ele os cortes seriam uma
            # pasta que lista nenhuma mostra. Num que so mudou, vai por ultimo: ate la
            # vale o de antes, que aponta para arquivos que estao la.
            novo_la = not e_projeto(destino)
            faltam.sort(key=lambda f: _diz_que_e_projeto(f[0]) != novo_la)
            if novo_la:
                _anotar_na_lista(base, job_id, projeto, None)       # indo, com o nome
            for rel, caminho, _t in faltam:
                ja[rel] = list(_copiar_arquivo(
                    caminho, os.path.join(destino, *rel.split("/")), parar))
                feito["arquivos"] += 1
                feito["bytes"] += ja[rel][0]
            for rel, _caminho, t, m in todos:
                ja.setdefault(rel, [t, m])      # ja estava la antes da anotacao
            _esperar_os_que_sumiram(destino, ja, sumidos, {r for r, *_ in todos}, nome, agora)
            novo = {"arquivos": ja, "sumidos": sumidos, "original": anotacao}
            if novo != anotado:
                _anotar_na_lista(base, job_id, projeto, todos)
                espelho["projetos"][job_id] = novo
                _gravar_espelho(data_dir, espelho)
            feito["em_dia"] += 1
            seguidas = 0
        except Pausa:
            _guardar_parcial(data_dir, espelho, job_id, ja, sumidos, anotacao)
            return {**feito, "situacao": "pausado"}
        except (_SemEspaco, OSError) as e:
            _guardar_parcial(data_dir, espelho, job_id, ja, sumidos, anotacao)
            motivo = _motivo(e, raiz)
            if motivo not in ("erro", "so_leitura"):
                return {**feito, "situacao": motivo}
            seguidas += 1
            feito["falhas"] = feito.get("falhas", 0) + 1
            print(f"⚠️  Backup: o projeto {job_id} nao foi para o segundo lugar "
                  f"({type(e).__name__}: {e}).")
            # Um arquivo preso e do projeto; tres projetos seguidos sao do lugar.
            if seguidas >= 3:
                return {**feito, "situacao": motivo}
    avancar(len(projetos), len(projetos))
    if feito.get("falhas"):
        feito["situacao"] = "erro"
    return feito


def _guardar_parcial(data_dir, espelho, job_id, ja, sumidos, original) -> None:
    """O que ja foi, foi: a proxima volta continua dali. `parcial`: quando ele
    terminar, a lista de la muda, mesmo que nao falte nenhum arquivo."""
    if ja:
        espelho["projetos"][job_id] = {"arquivos": ja, "sumidos": sumidos,
                                       "original": original, "parcial": True}
        with contextlib.suppress(OSError):
            _gravar_espelho(data_dir, espelho)


def _esperar_os_que_sumiram(destino: str, ja: dict, sumidos: dict, presentes: set,
                            original: Optional[str], agora: datetime) -> None:
    """O arquivo que nao existe mais aqui sai de la 30 dias depois de sumir.

    Menos o video original: a pessoa pode te-lo tirado daqui de proposito, para
    ganhar espaco, ou desmarcado a opcao."""
    for rel in list(ja):
        if rel in presentes or rel == original or rel.startswith(ENVIADOS + "/"):
            sumidos.pop(rel, None)
            continue
        desde = copias._de_iso(sumidos.get(rel))
        if desde is None:
            sumidos[rel] = copias._iso(agora)
        elif agora - desde >= timedelta(days=DIAS_DO_APAGADO):
            caminho = _longo(os.path.join(destino, *rel.split("/")))
            copias._apagar(caminho)
            if not os.path.exists(caminho):
                del ja[rel], sumidos[rel]


def _ler_lista(base: str) -> dict:
    dados = copias._ler_json(os.path.join(base, LISTA))
    return dados if isinstance(dados.get("projetos"), dict) else {"projetos": {}}


def _anotar_na_lista(base: str, job_id: str, projeto: Optional[dict],
                     todos: Optional[list]) -> None:
    """A lista do lado de la: num computador novo, os titulos saem dela, sem
    baixar da nuvem o metadata de cada projeto. Sem `todos`, ele ainda esta indo.
    Sem `projeto`, sai da lista."""
    lista = _ler_lista(base)
    if projeto is None:
        lista["projetos"].pop(job_id, None)
    else:
        lista["projetos"][job_id] = {
            "titulo": projeto.get("titulo"), "criado_em": projeto.get("criado_em"),
            **({"incompleto": True} if todos is None else
               {"arquivos": len(todos), "bytes": sum(t for _r, _c, t, _m in todos)})}
    copias._gravar_json(os.path.join(base, LISTA), lista)


# --------------------------------------------------------------------------- #
# O que foi apagado aqui
# --------------------------------------------------------------------------- #

def anotar_apagado(data_dir: str, job_id: str, agora: Optional[datetime] = None) -> None:
    """A pessoa apagou o projeto pelo programa: conta os 30 dias do lado de la."""
    if not _PROJETO.match(job_id or ""):
        return
    with copias._trava:
        apagados = dict(copias.ler_estado(data_dir).get("apagados") or {})
        apagados[job_id] = copias._iso(copias._agora(agora))
        copias.mudar_estado(data_dir, apagados=apagados)


def _desmarcar_apagado(data_dir: str, job_id: str) -> None:
    with copias._trava:
        apagados = dict(copias.ler_estado(data_dir).get("apagados") or {})
        if apagados.pop(job_id, None) is not None:
            copias.mudar_estado(data_dir, apagados=apagados or None)


def tirar_apagados(data_dir: str, output_dir: str, raiz: str, instalacao: str,
                   agora: Optional[datetime] = None) -> list:
    """Tira de la os projetos apagados aqui ha mais de `DIAS_DO_APAGADO` dias."""
    with _trava_do_espelho:
        return _tirar_apagados(data_dir, output_dir, raiz, instalacao, copias._agora(agora))


def _tirar_apagados(data_dir, output_dir, raiz, instalacao, agora) -> list:
    apagados = copias.ler_estado(data_dir).get("apagados") or {}
    base = os.path.join(pasta_da_instalacao(raiz, instalacao), PROJETOS)
    tirados = []
    for job_id, quando in list(apagados.items()):
        momento = copias._de_iso(quando)
        if not _PROJETO.match(job_id) or momento is None:
            _desmarcar_apagado(data_dir, job_id)
            continue
        if os.path.isdir(os.path.join(output_dir, job_id)):
            _desmarcar_apagado(data_dir, job_id)      # voltou por outro caminho
            continue
        if agora - momento < timedelta(days=DIAS_DO_APAGADO) or ler_marca(raiz) is None:
            continue
        pasta = os.path.join(base, job_id)
        shutil.rmtree(_longo(pasta), ignore_errors=True)
        if os.path.exists(pasta):
            continue                                  # preso: fica para a proxima
        with contextlib.suppress(OSError):
            _anotar_na_lista(base, job_id, None, None)
        espelho = copias._ler_json(os.path.join(copias.pasta_das_copias(data_dir), ESPELHO))
        if (espelho.get("projetos") or {}).pop(job_id, None) is not None:
            _gravar_espelho(data_dir, espelho)
        _desmarcar_apagado(data_dir, job_id)
        tirados.append(job_id)
    return tirados


# --------------------------------------------------------------------------- #
# O que ha do lado de la, e trazer de volta
# --------------------------------------------------------------------------- #

def instalacoes(raiz: str, esta: Optional[str] = None, daqui: Iterable[str] = ()) -> list:
    """O que ha no segundo lugar, por instalacao: a deste programa primeiro, e
    depois as de outros computadores (ou deste, antes de formatar). `daqui`: os
    nomes que este programa ja teve (`copias.daqui`)."""
    daqui = {*daqui, esta}
    base = os.path.join(raiz, NOSSA_PASTA)
    try:
        nomes = os.listdir(base)
    except OSError:
        return []
    saida = []
    for nome in nomes:
        if not copias.instalacao_valida(nome) or not os.path.isdir(os.path.join(base, nome)):
            continue
        guardadas = copias.listar(os.path.join(base, nome, COPIAS))
        projetos = projetos_de_la(raiz, nome)
        if guardadas or projetos:
            saida.append({"id": nome, "esta": nome == esta, "daqui": nome in daqui,
                          "copias": guardadas, "projetos": len(projetos)})
    saida.sort(key=lambda i: (i["esta"], (i["copias"] or [{}])[0].get("dia") or "", i["id"]),
               reverse=True)
    return saida


def copia_de_la(raiz: str, instalacao: str, nome: str) -> Optional[str]:
    """O caminho de uma copia do segundo lugar, ou None. Os dois pedacos vem de
    um pedido do site: so passam os que tem a forma que nos gravamos."""
    if not copias.instalacao_valida(instalacao) or not copias.ler_nome(nome):
        return None
    caminho = os.path.join(raiz, NOSSA_PASTA, instalacao, COPIAS, nome)
    return caminho if os.path.isfile(caminho) else None


def projetos_de_la(raiz: str, instalacao: str) -> list:
    """`[{"id", "titulo", "criado_em", "arquivos", "bytes", "incompleto"}]`, do mais
    novo ao mais velho. Quem manda e a pasta; a lista so da os nomes, e diz quem
    ainda estava indo quando o programa parou."""
    base = os.path.join(pasta_da_instalacao(raiz, instalacao), PROJETOS)
    try:
        nomes = [n for n in os.listdir(base) if _PROJETO.match(n)
                 and os.path.isdir(os.path.join(base, n))]
    except OSError:
        return []
    lista = _ler_lista(base)["projetos"]
    saida = []
    for nome in nomes:
        dados = lista.get(nome) if isinstance(lista.get(nome), dict) else {}
        criado = dados.get("criado_em")
        if not isinstance(criado, (int, float)):
            with contextlib.suppress(OSError):
                criado = os.path.getmtime(os.path.join(base, nome))
        saida.append({"id": nome, "titulo": dados.get("titulo"), "criado_em": criado,
                      "arquivos": dados.get("arquivos"), "bytes": dados.get("bytes"),
                      "incompleto": bool(dados.get("incompleto")
                                         or (lista and nome not in lista))})
    saida.sort(key=lambda p: p["criado_em"] or 0, reverse=True)
    return saida


def trazer(data_dir: str, output_dir: str, uploads_dir: str, raiz: str, instalacao: str,
           ids: Iterable[str], *, parar: Callable[[], bool] = lambda: False,
           avancar: Callable[[int, int], None] = lambda feitos, total: None) -> dict:
    """Traz projetos do segundo lugar. **Nunca por cima de um que existe aqui.**

    Cada um chega numa pasta provisoria DENTRO do `output/` (no Docker ele e
    outro disco, e so ali a troca de nome e de uma vez) e so aparece na lista
    quando esta inteiro. Devolve `{"situacao", "trazidos", "ja_estavam",
    "faltaram"}`."""
    _quer_a_vez.set()
    try:
        with _trava_do_espelho:
            return _trazer(data_dir, output_dir, uploads_dir, raiz, instalacao, ids,
                           parar, avancar)
    finally:
        _quer_a_vez.clear()


def _trazer(data_dir, output_dir, uploads_dir, raiz, instalacao, ids, parar, avancar) -> dict:
    base = os.path.join(pasta_da_instalacao(raiz, instalacao), PROJETOS)
    de_la = {p["id"]: p for p in projetos_de_la(raiz, instalacao)}
    ids = [i for i in dict.fromkeys(ids) if i in de_la]
    feito = {"situacao": "ok", "trazidos": [], "ja_estavam": [], "faltaram": []}
    os.makedirs(output_dir, exist_ok=True)
    os.makedirs(uploads_dir, exist_ok=True)
    marca = ler_marca(raiz)
    for i, job_id in enumerate(ids):
        avancar(i, len(ids))
        final = os.path.join(output_dir, job_id)
        if os.path.exists(final):
            feito["ja_estavam"].append(job_id)
            continue
        provisoria = os.path.join(output_dir, TRAZENDO + job_id)
        shutil.rmtree(_longo(provisoria), ignore_errors=True)
        try:
            todos = arquivos_do_projeto(os.path.join(base, job_id), originais=True)
            if not todos:
                raise OSError("a pasta dele no segundo lugar esta vazia")
            livre = _livre(output_dir)
            if livre is not None and livre < sum(t for _r, _c, t, _m in todos) + RESERVA:
                raise _SemEspaco
            ja = {}
            for rel, caminho, _t, _m in todos:
                if rel.startswith(ENVIADOS + "/"):
                    nome = rel.split("/")[-1]
                    if nome.startswith(f"{job_id}_"):
                        destino = os.path.join(uploads_dir, nome)
                        if not os.path.exists(destino):
                            _copiar_arquivo(caminho, destino, parar)
                        st = os.stat(destino)
                        ja[rel] = [st.st_size, st.st_mtime_ns]
                    continue
                destino = os.path.join(provisoria, *rel.split("/"))
                _copiar_arquivo(caminho, destino, parar)
                st = os.stat(_longo(destino))
                ja[rel] = [st.st_size, st.st_mtime_ns]
            os.makedirs(provisoria, exist_ok=True)
            os.rename(provisoria, final)
            # A lista de projetos ordena pela data da pasta.
            criado = de_la[job_id]["criado_em"]
            if isinstance(criado, (int, float)):
                with contextlib.suppress(OSError):
                    os.utime(final, (criado, criado))
        except Pausa:
            shutil.rmtree(_longo(provisoria), ignore_errors=True)
            feito["situacao"] = "pausado"
            feito["faltaram"] = ids[i:]
            return feito
        except (_SemEspaco, OSError) as e:
            shutil.rmtree(_longo(provisoria), ignore_errors=True)
            feito["faltaram"].append(job_id)
            if isinstance(e, _SemEspaco) or copias._sem_espaco(e):
                feito["situacao"] = "sem_espaco"
                feito["faltaram"] += ids[i + 1:]
                return feito
            print(f"⚠️  Backup: o projeto {job_id} nao voltou ({type(e).__name__}: {e}).")
            feito["situacao"] = "erro"
            continue
        feito["trazidos"].append(job_id)
        _desmarcar_apagado(data_dir, job_id)
        # Ele acabou de vir de la: a proxima volta do espelho nao o manda de novo.
        if marca:
            with contextlib.suppress(OSError):
                espelho = _ler_espelho(data_dir, marca)
                espelho["projetos"][job_id] = {"arquivos": ja, "sumidos": {}, "original": {}}
                _gravar_espelho(data_dir, espelho)
    avancar(len(ids), len(ids))
    return feito


def limpar_provisorias(output_dir: str) -> None:
    """As pastas de um "trazer" que o programa nao terminou (fechou no meio)."""
    for pasta in glob.glob(os.path.join(glob.escape(output_dir), TRAZENDO + "*")):
        shutil.rmtree(_longo(pasta), ignore_errors=True)


# --------------------------------------------------------------------------- #
# Uma volta inteira
# --------------------------------------------------------------------------- #

#: Uma volta das copias de cada vez: a do dia nao espera o espelho, que pode
#: levar horas na primeira vez, e passa na frente dele (`so_copias`).
_trava_das_copias = threading.Lock()


def rodada(data_dir: str, output_dir: str, uploads_dir: str,
           projetos: Callable[[], Iterable[dict]], *,
           vivos: Callable[[], Iterable[str]] = tuple,
           parar: Callable[[], bool] = lambda: False, agora: Optional[datetime] = None,
           environ: Mapping = os.environ,
           avancar: Callable[[int, int], None] = lambda feitos, total: None,
           so_copias: bool = False) -> dict:
    """As copias, o espelho e os apagados, com o estado gravado para a tela.

    Nunca levanta por causa do lugar: HD desligado, nuvem fechada e disco cheio
    sao situacoes, e cada uma tem um nome que a tela explica. `so_copias` leva so
    os ZIPs: e a volta que cabe enquanto outra esta espelhando."""
    agora = copias._agora(agora)
    lugar = onde(data_dir, environ)
    raiz = lugar["raiz"]
    estado = {"quando": copias._iso(agora), "situacao": situacao(raiz),
              "mostrar": lugar["mostrar"]}
    if estado["situacao"] == "sem_lugar":
        copias.mudar_estado(data_dir, fora=None)
        return estado
    escolhas = opcoes(data_dir)
    espelha = escolhas["projetos"] and not so_copias
    if estado["situacao"] == "ok":
        try:
            instalacao = copias.instalacao(data_dir, agora)
            with _trava_das_copias:
                estado.update(levar_copias(data_dir, raiz, instalacao, escolhas["segredos"]))
            estado["livre"] = _livre(os.path.join(raiz, NOSSA_PASTA))
            if espelha:
                # As copias ja estao la: a tela sabe disso sem esperar o espelho.
                _anotar_a_rodada(data_dir, dict(estado), do_espelho=False)
                estado["espelho"] = espelhar(
                    data_dir, output_dir, uploads_dir, raiz, instalacao, projetos(),
                    originais=escolhas["originais"], vivos=vivos(), parar=parar,
                    agora=agora, avancar=avancar)
            if not so_copias:
                tirar_apagados(data_dir, output_dir, raiz, instalacao, agora)
        except (_SemEspaco, OSError, *copias._ZIP_ESTRAGADO) as e:
            estado["situacao"] = _motivo(e, raiz)
            estado["detalhe"] = f"{type(e).__name__}: {e}"[:300]
            print(f"⚠️  Backup: o segundo lugar falhou ({estado['detalhe']}).")
    return _anotar_a_rodada(data_dir, estado, do_espelho=not so_copias)


def _anotar_a_rodada(data_dir: str, estado: dict, *, do_espelho: bool) -> dict:
    """Grava o que esta volta viu, sem apagar o que outra sabe melhor: a das
    copias nao fala do espelho, e a do espelho, que comecou ha horas, nao fala das
    copias que passaram na frente dela."""
    with copias._trava:
        antes = copias.ler_estado(data_dir).get("fora") or {}
        if antes.get("mostrar") != estado["mostrar"]:
            antes = {}      # mudou de pasta: a historia da outra nao conta
        if (antes.get("quando") or "") > estado["quando"]:
            estado.update({c: antes[c] for c in ("quando", "copias", "ultima", "livre")
                           if c in antes})
        _com_a_historia(estado, antes, do_espelho)
        copias.mudar_estado(data_dir, fora=estado)
    return estado


def _com_a_historia(estado: dict, antes: dict, do_espelho: bool) -> None:
    """Desde quando o lugar esta (ou nao esta) em dia: um HD externo passa dias
    desligado, e so depois de um tempo isso vira aviso.

    O espelho tem a historia dele (`ruim`): so uma volta que foi ate o fim diz que
    ele ficou bom. A das copias nao olhou para ele, e a que cedeu a vez a um video
    parou no meio -- com o "ok" de qualquer uma delas, a contagem recomecaria a
    cada hora e o aviso nunca sairia."""
    espelho_de_antes = antes.get("espelho") or {}
    ruim_de_antes = espelho_de_antes.get("ruim")
    if not do_espelho and espelho_de_antes:
        estado.setdefault("espelho", espelho_de_antes)
    elif do_espelho and estado.get("espelho"):
        espelho = estado["espelho"]
        if espelho["situacao"] == "pausado":
            if ruim_de_antes:
                espelho["ruim"] = ruim_de_antes
        elif espelho["situacao"] != "ok":
            espelho["ruim"] = {"situacao": espelho["situacao"],
                               "desde": (ruim_de_antes or {}).get("desde") or estado["quando"]}
    if estado["situacao"] != "ok":
        estado["ruim_desde"] = antes.get("ruim_desde") or estado["quando"]
    elif (estado.get("espelho") or {}).get("ruim"):
        # `do_espelho`: as copias chegaram, e quem nao coube (ou nao foi) sao os
        # videos. Sao frases diferentes, no aviso e na tela.
        ruim = estado["espelho"]["ruim"]
        estado.update(situacao=ruim["situacao"], ruim_desde=ruim["desde"], do_espelho=True)
    else:
        estado["em_dia_desde"] = estado["quando"]
        return
    for campo in ("em_dia_desde", "copias", "ultima", "espelho"):
        if campo not in estado and antes.get(campo) is not None:
            estado[campo] = antes[campo]


# --------------------------------------------------------------------------- #
# A conferencia do atalho, de dentro do container
# --------------------------------------------------------------------------- #

def conferir_o_montado(environ: Mapping = os.environ) -> tuple:
    """`(deu certo, frase)`. O `atalhos\\backup.bat` roda `python copias_fora.py`
    dentro do container depois de montar a pasta: so daqui se ve se ela e mesmo a
    do Windows (a marca que o script pos la aparece) e se da para gravar nela.

    Frases sem acento: saem no console do Windows."""
    lugar = onde(environ.get("DATA_DIR") or "data", environ)
    estado = situacao(lugar["raiz"])
    if estado == "ok":
        try:
            preparar_lugar(lugar["raiz"])
        except LugarInvalido as e:
            estado = e.codigo
    return estado == "ok", {
        "ok": "A pasta chegou ao Docker, e da para gravar nela.",
        "sem_lugar": "Nenhuma pasta chegou ao Docker.",
        "sumiu": "A pasta nao chegou ao Docker.",
        "sem_marca": "O Docker pos uma pasta vazia no lugar da sua.",
        "erro": "A pasta chegou, mas o Docker nao consegue ler o que ha nela.",
    }.get(estado, "A pasta chegou, mas o Docker nao consegue gravar nela.")


if __name__ == "__main__":
    _deu_certo, _frase = conferir_o_montado()
    print(_frase)
    raise SystemExit(0 if _deu_certo else 1)
