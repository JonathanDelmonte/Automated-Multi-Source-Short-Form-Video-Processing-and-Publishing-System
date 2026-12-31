"""Os avisos no celular (Fase 7, etapa 7.11).

O plano da plataforma pos "avisos no celular" -- "postou", "falhou", "strike",
"motor desligado" -- entre as funcoes essenciais, para a 7.3, e a etapa fechou
sem eles. Com a automacao (7.5) o canal posta sozinho, com o PC ligado e
ninguem olhando: sem aviso, quem usa so descobre que um post falhou, que a
conexao venceu ou que o PC desligou na hora do post quando abre o painel.

**O canal e o ntfy** (ntfy.sh, ou um servidor proprio), escolhido pelos quatro
avisos do plano:

- gratis e sem conta: o app (Android e iPhone) assina um TOPICO, e o motor faz
  um POST com JSON -- sem cadastro, sem chave e sem biblioteca nova;
- e o unico gratuito que sabe avisar "o PC desligou": um aviso AGENDADO no
  servidor dele, que o motor substitui enquanto esta vivo (mesmo
  `sequence_id`) e que chega sozinho quando ele para. E o "dead man's switch"
  da documentacao do ntfy (versao 2.16, jan-2026). Bot do Telegram e webhook
  do Discord nao agendam: com eles, o aviso de que o motor parou teria de sair
  do motor parado. Ver `vigiar`.

**O topico e a senha** -- a documentacao do ntfy diz isso com estas palavras:
quem souber o nome le os avisos. Por isso o motor sorteia um nome longo, de
palavras sem acento (da para digitar no celular sem errar), e recusa um topico
curto escolhido a mao.

**Os numeros do ntfy.sh**, conferidos em 7-dez-2026 na documentacao e na
pratica: 250 mensagens por dia por IP (o 429 chega com `"code": 42908`), 4.096
bytes por mensagem, titulo ate 1 KB. O motor tem um teto proprio abaixo disso
(`POR_DIA_PADRAO`), junta numa mensagem so os avisos do mesmo tipo que chegam
juntos e, quando o ntfy responde 429, para ate o dia seguinte -- e a tela diz
por que.

**O historico mora no motor**: cada aviso e uma linha em
`DATA_DIR/avisos/<tenant>.jsonl`, que o Inicio do painel mostra. Ligado ou nao o
celular, o aviso existe.

**O que vai no aviso**: titulo do corte, plataforma, @conta, canal e hora.
Nunca token, nunca link com `mt=`, nunca caminho de arquivo -- a mensagem passa
pelo servidor do ntfy e fica 12 horas no cache dele.

Stdlib pura, com a rede isolada em `_publicar` e `_cancelar`: o CI exercita as
regras sem ntfy nenhum.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional
from urllib.parse import quote, urlsplit

ARQUIVO = "avisos.json"           # a configuracao, de todos os tenants
PASTA = "avisos"                  # o historico e o estado, um par por tenant
SERVIDOR_PADRAO = "https://ntfy.sh"

#: O teto do ntfy.sh por IP e por dia. O nosso fica abaixo dele: o IP da casa
#: pode servir a mais de um tenant, e a outro programa que tambem use o ntfy.
LIMITE_DO_NTFY = 250
POR_DIA_PADRAO = 80
#: O ntfy aceita ate 4.096 bytes de mensagem (acima vira anexo) e 1 KB de
#: titulo. Folga dos dois lados.
MAX_BYTES_DO_TEXTO = 3800
MAX_BYTES_DO_TITULO = 240

#: `[-_A-Za-z0-9]`, ate 64 caracteres: a regra do ntfy para o nome do topico.
_TOPICO = re.compile(r"^[-_A-Za-z0-9]{1,64}$")
#: Abaixo disto o nome se adivinha: "joao", "meucanal". O sorteado tem ~30.
TOPICO_MINIMO = 12
#: O token de acesso de um servidor proprio (ou de um topico reservado no
#: ntfy.sh): vai num cabecalho `Authorization`, entao nada de espaco nem quebra.
_TOKEN = re.compile(r"^[A-Za-z0-9._~+/=-]{8,200}$")

#: Passando deste tamanho, o historico fica so com a metade mais nova das
#: linhas. Por tamanho, e nao por contagem: contar exigiria ler o arquivo
#: inteiro a cada aviso.
HISTORICO_MAXIMO_BYTES = 1_000_000
#: Quanto um aviso pode esperar na fila do envio antes de desistir dele (o
#: historico fica com ele de qualquer jeito).
VALIDADE_NA_FILA = timedelta(minutes=30)
TENTATIVAS = 3

#: O vigia (ver `vigiar`): o aviso de "o post nao saiu" chega tanto tempo
#: depois da hora do post. Trinta minutos: o laco do agendador roda a cada
#: minuto, um envio leva segundos, e um reinicio do programa (atualizacao) leva
#: menos que isso -- sem alarme falso no dia normal.
SEQUENCIA_DO_VIGIA = "virtu-clips-vigia"
FOLGA_DO_VIGIA = timedelta(minutes=30)
#: O ntfy agenda ate 3 dias adiante. Uma hora de folga para o relogio.
ADIANTE_MAXIMO = timedelta(days=3) - timedelta(hours=1)
#: Depois de uma resposta ruim do servidor (sem rede, token recusado), o vigia
#: espera isto antes de tentar de novo. Ele roda a cada minuto, e cada tentativa
#: que chega ao servidor conta nos 250 pedidos do dia dele.
ESPERA_DO_VIGIA = timedelta(minutes=15)

#: Para sortear o topico: 256 palavras de 3 a 7 letras, sem acento na grafia
#: certa (o corretor do celular nao troca "gato" por nada), nenhuma ofensiva.
#: Quatro palavras e dois digitos: ~38 bits, contra um ntfy que deixa tentar
#: um nome a cada 5 segundos.
PALAVRAS = (
    "gato", "rato", "sapo", "pato", "galo", "boi", "lobo", "urso", "tigre", "zebra",
    "cobra", "peixe", "polvo", "lula", "siri", "foca", "baleia", "tucano", "arara",
    "coruja", "pombo", "corvo", "cisne", "ganso", "abelha", "vespa", "mosca", "grilo",
    "lesma", "ovelha", "cabra", "cavalo", "porco", "coelho", "tatu", "lhama", "camelo",
    "macaco", "mico", "ema", "girafa", "hiena", "puma", "lontra", "castor", "alce",
    "panda", "coala", "bode", "touro", "morsa", "orca", "truta", "atum", "bagre",
    "carpa", "ostra", "kiwi", "lagarto", "jabuti", "pinguim", "sol", "lua", "mar",
    "rio", "lago", "ilha", "praia", "areia", "pedra", "rocha", "monte", "serra",
    "vale", "campo", "bosque", "mata", "selva", "neve", "gelo", "chuva", "vento",
    "nuvem", "raio", "brisa", "onda", "fonte", "gruta", "duna", "flor", "rosa",
    "cravo", "folha", "galho", "raiz", "tronco", "musgo", "grama", "pinho", "cedro",
    "palma", "cacto", "trigo", "milho", "arroz", "soja", "uva", "pera", "banana",
    "manga", "caju", "coco", "figo", "ameixa", "cereja", "goiaba", "caqui", "jaca",
    "mesa", "cama", "porta", "janela", "chave", "livro", "caneta", "papel", "copo",
    "prato", "garfo", "faca", "colher", "panela", "bota", "meia", "luva", "anel",
    "colar", "sino", "apito", "bola", "pipa", "dado", "carta", "mapa", "globo", "lupa",
    "piano", "flauta", "tambor", "harpa", "gaita", "banco", "ponte", "torre", "muro",
    "casa", "vila", "barco", "navio", "remo", "vela", "trem", "carro", "moto", "pneu",
    "roda", "motor", "farol", "cesta", "caixa", "bolsa", "sacola", "tenda", "rede",
    "corda", "fita", "agulha", "linha", "pincel", "tinta", "quadro", "cofre", "moeda",
    "joia", "cristal", "ouro", "prata", "ferro", "cobre", "bronze", "vidro", "barro",
    "tijolo", "telha", "bolo", "doce", "mel", "leite", "queijo", "sopa", "caldo",
    "massa", "molho", "sal", "suco", "pudim", "torta", "pipoca", "pastel", "farofa",
    "cuscuz", "bife", "ovo", "cometa", "astro", "nave", "cosmo", "azul", "verde",
    "roxo", "cinza", "preto", "branco", "vinho", "bege", "ocre", "norte", "leste",
    "oeste", "sul", "pena", "asa", "bico", "casco", "garra", "ninho", "toca", "trilha",
    "radar", "sinal", "ritmo", "samba", "frevo", "tango", "valsa", "jazz", "rock",
    "blues", "estrela", "planeta", "foguete", "escada", "morango", "laranja", "canoa",
    "lagoa",
)


@dataclass(frozen=True)
class Tipo:
    """Um tipo de aviso: o que o dispara, como ele chega e se nasce ligado."""
    id: str
    rotulo: str          # o nome curto na tela
    descricao: str       # o que dispara, para a caixa de marcar
    prioridade: int      # 1 a 5 do ntfy: 2 nao toca, 4 toca, 5 insiste
    tag: str             # o emoji do ntfy (os nomes da lista dele)
    plural: str          # o titulo quando varios saem juntos: "{n} posts saíram"
    padrao: bool = True


TIPOS = (
    Tipo("postou", "postou", "Cada post que saiu sozinho, pela agenda.",
         2, "white_check_mark", "{n} posts saíram"),
    Tipo("hora_de_postar", "hora de postar",
         "Um post da fila manual, ou de um celular da frota, chegou na hora: falta você "
         "tocar em publicar.", 4, "bell", "{n} posts esperando você postar"),
    Tipo("falhou", "falhou", "Um post agendado que não saiu.", 4, "x", "{n} posts falharam"),
    Tipo("aprovacao", "aprovação", "Cortes de uma receita esperando a sua aprovação.",
         3, "eyes", "Cortes esperando a sua aprovação"),
    Tipo("video_pronto", "vídeo pronto", "Um vídeo que você mandou processar terminou.",
         3, "clapper", "{n} vídeos prontos"),
    Tipo("video_parou", "vídeo parou", "Um vídeo que você mandou processar parou com erro.",
         4, "warning", "{n} vídeos pararam"),
    Tipo("automacao", "automação",
         "A automação de um canal não conseguiu buscar ou cortar um vídeo.",
         4, "robot", "{n} avisos da automação"),
    Tipo("conexao", "conexão", "A autorização de uma conta venceu: é preciso conectar de novo.",
         4, "key", "{n} contas para conectar de novo"),
    Tipo("recusado", "recusado",
         "O YouTube recusou, tirou do ar ou apagou um vídeo que o programa publicou.",
         5, "rotating_light", "{n} vídeos recusados pelo YouTube"),
    Tipo("cota", "cota", "A cota de envios do dia acabou, e os posts foram para a fila manual.",
         3, "hourglass", "{n} avisos de cota"),
    Tipo("disco", "disco", "O disco deste computador está quase cheio.",
         4, "floppy_disk", "{n} avisos de disco"),
    Tipo("backup", "backup",
         "A cópia de segurança falhou, ou o programa está parado esperando você conferir "
         "uma cópia que voltou.", 4, "package", "{n} avisos do backup"),
    Tipo("desligado", "programa desligado",
         "Um post não saiu porque o programa não estava rodando. Este aviso sai do próprio "
         "ntfy, com o PC desligado.", 5, "sos", "{n} posts perdidos"),
    Tipo("voltou", "programa voltou",
         "O programa voltou depois de perder a hora de um post.",
         3, "electric_plug", "{n} avisos de volta"),
)
TIPOS_POR_ID = {t.id: t for t in TIPOS}


class AvisosInvalidos(ValueError):
    """`codigo`: servidor | topico | topico_curto | token | evento | ligado.

    O painel escreve a frase; o motor so diz o codigo (como em `chaves_ia`)."""

    def __init__(self, codigo: str, detalhe: str = ""):
        super().__init__(detalhe or codigo)
        self.codigo = codigo


# --------------------------------------------------------------------------- #
# Validacao
# --------------------------------------------------------------------------- #

def validar_servidor(valor) -> str:
    """O endereco do servidor ntfy, sem barra no fim. Vazio = o ntfy.sh.

    So http(s), sem usuario e senha na URL (o token tem campo proprio), sem
    `?` nem `#`: o motor monta `<servidor>/<topico>/<sequencia>` em cima dele.
    """
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return SERVIDOR_PADRAO
    if not isinstance(valor, str) or len(valor.strip()) > 200:
        raise AvisosInvalidos("servidor")
    texto = valor.strip().rstrip("/")
    try:
        partes = urlsplit(texto)
    except ValueError:
        raise AvisosInvalidos("servidor") from None
    if partes.scheme not in ("http", "https") or not partes.hostname:
        raise AvisosInvalidos("servidor")
    if partes.username or partes.password or partes.query or partes.fragment:
        raise AvisosInvalidos("servidor")
    if any(c.isspace() for c in texto):
        raise AvisosInvalidos("servidor")
    return texto


def validar_topico(valor) -> str:
    if not isinstance(valor, str) or not _TOPICO.match(valor.strip()):
        raise AvisosInvalidos("topico")
    topico = valor.strip()
    if len(topico) < TOPICO_MINIMO:
        raise AvisosInvalidos("topico_curto")
    return topico


def validar_token(valor) -> str:
    if not isinstance(valor, str) or not _TOKEN.match(valor.strip()):
        raise AvisosInvalidos("token")
    return valor.strip()


def sortear_topico(sorteio=None) -> str:
    """`virtu-gato-ponte-azul-mel-42`: quatro palavras e dois digitos."""
    sorteio = sorteio or secrets.SystemRandom()
    palavras = [sorteio.choice(PALAVRAS) for _ in range(4)]
    return "virtu-" + "-".join(palavras) + f"-{sorteio.randint(10, 99)}"


# --------------------------------------------------------------------------- #
# Disco
# --------------------------------------------------------------------------- #

#: Toda leitura e escrita dos arquivos daqui passa por ela, e nunca a rede. No
#: Windows (o ajudante), o `os.replace` de quem grava falha com PermissionError
#: enquanto outra thread tem o arquivo aberto para ler: sem a trava na leitura,
#: o painel lendo a configuracao derrubaria o "salvar" que chegasse junto.
_trava = threading.RLock()


def _base(data_dir: Optional[str] = None) -> str:
    return data_dir or (os.environ.get("DATA_DIR") or "").strip() or "data"


def _seguro(tenant_id) -> str:
    """O tenant vira nome de arquivo: e um UUID, e qualquer outra coisa sai."""
    return re.sub(r"[^0-9A-Za-z-]", "", str(tenant_id or ""))[:64] or "self-host"


def _caminho_config(data_dir: Optional[str] = None) -> str:
    return os.path.join(_base(data_dir), ARQUIVO)


def _caminho(tenant_id, sufixo: str, data_dir: Optional[str] = None) -> str:
    return os.path.join(_base(data_dir), PASTA, _seguro(tenant_id) + sufixo)


def _ler_json(caminho: str) -> dict:
    try:
        with open(caminho, encoding="utf-8") as f:
            dados = json.load(f)
    except (OSError, ValueError):
        return {}
    return dados if isinstance(dados, dict) else {}


def _gravar_json(caminho: str, dados: dict, privado: bool = False) -> None:
    os.makedirs(os.path.dirname(caminho) or ".", exist_ok=True)
    temporario = caminho + ".tmp"
    if privado:
        # Criado ja 0600: o topico e a senha dos avisos, e o token, de um
        # servidor proprio. Como o `chaves.json`.
        fd = os.open(temporario, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, indent=2)
    else:
        with open(temporario, "w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, indent=2)
    os.replace(temporario, caminho)


def _agora(agora: Optional[datetime] = None) -> datetime:
    agora = agora or datetime.now(timezone.utc)
    return agora if agora.tzinfo else agora.replace(tzinfo=timezone.utc)


def _iso(quando: datetime) -> str:
    return _agora(quando).astimezone(timezone.utc).isoformat(timespec="seconds")


def _de_iso(texto) -> Optional[datetime]:
    if not isinstance(texto, str) or not texto:
        return None
    try:
        quando = datetime.fromisoformat(texto)
    except ValueError:
        return None
    return quando if quando.tzinfo else quando.replace(tzinfo=timezone.utc)


# --------------------------------------------------------------------------- #
# Configuracao
# --------------------------------------------------------------------------- #

def por_dia() -> int:
    """`AVISOS_POR_DIA`, entre 1 e o teto do ntfy.sh menos uma folga."""
    try:
        valor = int(os.environ.get("AVISOS_POR_DIA") or POR_DIA_PADRAO)
    except ValueError:
        valor = POR_DIA_PADRAO
    return max(1, min(LIMITE_DO_NTFY - 10, valor))


def eventos_padrao() -> dict:
    return {t.id: t.padrao for t in TIPOS}


def config(tenant_id, data_dir: Optional[str] = None) -> dict:
    """A configuracao do tenant, com os padroes onde ele nao escolheu.

    Inclui o token: e para uso do motor. A tela recebe `publico()`."""
    with _trava:
        registro = _ler_json(_caminho_config(data_dir)).get(str(tenant_id))
    registro = registro if isinstance(registro, dict) else {}
    eventos = eventos_padrao()
    for chave, valor in (registro.get("eventos") or {}).items():
        if chave in eventos and isinstance(valor, bool):
            eventos[chave] = valor
    try:
        servidor = validar_servidor(registro.get("servidor"))
    except AvisosInvalidos:
        servidor = SERVIDOR_PADRAO
    try:
        topico = validar_topico(registro.get("topico")) if registro.get("topico") else None
    except AvisosInvalidos:
        topico = None
    try:
        token = validar_token(registro.get("token")) if registro.get("token") else None
    except AvisosInvalidos:
        token = None
    return {"ligado": bool(registro.get("ligado")) and topico is not None,
            "servidor": servidor, "topico": topico, "token": token, "eventos": eventos,
            "atualizado_em": registro.get("atualizado_em")}


def publico(cfg: dict) -> dict:
    """A configuracao para a tela: o token nunca volta, so se ha um e o final."""
    token = cfg.get("token")
    return {"ligado": cfg["ligado"], "servidor": cfg["servidor"], "topico": cfg["topico"],
            "eventos": dict(cfg["eventos"]),
            "token": {"tem": bool(token),
                      "final": token[-4:] if token and len(token) >= 16 else None},
            "padrao": cfg["servidor"] == SERVIDOR_PADRAO}


def guardar(tenant_id, mudancas: dict, data_dir: Optional[str] = None,
            agora: Optional[datetime] = None) -> dict:
    """Aplica as mudancas validadas e devolve a configuracao nova (com token).

    `token`: ausente ou None mantem o que havia, "" tira, texto troca.
    Levanta `AvisosInvalidos` sem gravar nada."""
    if not isinstance(mudancas, dict):
        raise AvisosInvalidos("ligado")
    with _trava:
        tudo = _ler_json(_caminho_config(data_dir))
        atual = tudo.get(str(tenant_id))
        atual = dict(atual) if isinstance(atual, dict) else {}
        novo = dict(atual)
        if "servidor" in mudancas:
            novo["servidor"] = validar_servidor(mudancas["servidor"])
        if "topico" in mudancas:
            valor = mudancas["topico"]
            novo["topico"] = validar_topico(valor) if valor else None
        if "token" in mudancas and mudancas["token"] is not None:
            novo["token"] = validar_token(mudancas["token"]) if mudancas["token"] else None
        if "eventos" in mudancas:
            eventos = mudancas["eventos"]
            if not isinstance(eventos, dict):
                raise AvisosInvalidos("evento")
            junto = dict(atual.get("eventos") or {})
            for chave, valor in eventos.items():
                if chave not in TIPOS_POR_ID or not isinstance(valor, bool):
                    raise AvisosInvalidos("evento", str(chave))
                junto[chave] = valor
            novo["eventos"] = junto
        if "ligado" in mudancas:
            if not isinstance(mudancas["ligado"], bool):
                raise AvisosInvalidos("ligado")
            novo["ligado"] = mudancas["ligado"]
        if novo.get("ligado") and not novo.get("topico"):
            raise AvisosInvalidos("topico")
        novo["atualizado_em"] = _iso(_agora(agora))
        tudo[str(tenant_id)] = novo
        _gravar_json(_caminho_config(data_dir), tudo, privado=True)
        # Quem mexeu na configuracao (o token, o topico) quer ver o vigia
        # tentar de novo agora, e nao daqui a quinze minutos.
        estado = _estado(tenant_id, data_dir)
        if estado.pop("vigia_espera", None) is not None:
            _gravar_estado(tenant_id, estado, data_dir)
    return config(tenant_id, data_dir)


def quer(cfg: dict, tipo: str) -> bool:
    """O celular recebe este tipo? Precisa estar ligado e o tipo marcado."""
    return bool(cfg.get("ligado") and cfg.get("topico")
                and cfg.get("eventos", {}).get(tipo, False))


# --------------------------------------------------------------------------- #
# Estado (contagem do dia, bloqueio, ultimo erro, vigia)
# --------------------------------------------------------------------------- #

def _estado(tenant_id, data_dir: Optional[str] = None) -> dict:
    return _ler_json(_caminho(tenant_id, ".estado.json", data_dir))


def _gravar_estado(tenant_id, estado: dict, data_dir: Optional[str] = None) -> None:
    _gravar_json(_caminho(tenant_id, ".estado.json", data_dir), estado)


def _dia(agora: datetime) -> str:
    # O dia UTC, que e quando o ntfy.sh zera a conta dele.
    return _agora(agora).astimezone(timezone.utc).strftime("%Y-%m-%d")


def enviados_hoje(estado: dict, agora: datetime) -> int:
    return int(estado.get("enviados") or 0) if estado.get("dia") == _dia(agora) else 0


def _contar(estado: dict, agora: datetime, n: int = 1, status: int = 200) -> None:
    """Conta um pedido no teto do dia. `status` 0 e o pedido que nem chegou ao
    servidor (sem rede): o ntfy nao o contou, e contar aqui so bloquearia os
    avisos de verdade quando a rede voltasse."""
    if not status:
        return
    if estado.get("dia") != _dia(agora):
        estado["dia"], estado["enviados"] = _dia(agora), 0
    estado["enviados"] = int(estado.get("enviados") or 0) + n


def bloqueado(estado: dict, agora: datetime) -> bool:
    ate = _de_iso(estado.get("bloqueado_ate"))
    return ate is not None and _agora(agora) < ate


def _proxima_meia_noite_utc(agora: datetime) -> datetime:
    dia = _agora(agora).astimezone(timezone.utc)
    return (dia + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)


def classificar(status: int, texto: str) -> str:
    """O que a resposta do ntfy quer dizer, num codigo que a tela traduz."""
    if 200 <= status < 300:
        return "ok"
    if status == 0:
        return "rede"
    if status == 429:
        corpo = (texto or "").lower()
        return "limite_do_dia" if ("42908" in corpo or "daily" in corpo) else "limite"
    if status in (401, 403):
        return "recusado"
    if status in (400, 404, 413):
        return "invalido"
    return "servidor"


def _anotar_resposta(estado: dict, codigo: str, detalhe: str, agora: datetime) -> None:
    if codigo == "ok":
        # Um envio que passou encerra o erro anterior: a tela so mostra o que
        # ainda esta de pe.
        estado["ultimo_envio"] = _iso(agora)
        estado.pop("ultimo_erro", None)
        estado.pop("bloqueado_ate", None)
        return
    estado["ultimo_erro"] = {"quando": _iso(agora), "codigo": codigo,
                             "detalhe": (detalhe or "")[:200]}
    if codigo == "limite_do_dia":
        # O ntfy so conta de novo no dia seguinte: insistir so gastaria pedidos.
        estado["bloqueado_ate"] = _iso(_proxima_meia_noite_utc(agora))
    elif codigo == "limite":
        estado["bloqueado_ate"] = _iso(_agora(agora) + timedelta(minutes=2))


# --------------------------------------------------------------------------- #
# Historico
# --------------------------------------------------------------------------- #

def _registrar(tenant_id, aviso: dict, data_dir: Optional[str] = None) -> None:
    caminho = _caminho(tenant_id, ".jsonl", data_dir)
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "a", encoding="utf-8") as f:
        f.write(json.dumps(aviso, ensure_ascii=False) + "\n")
    try:
        if os.path.getsize(caminho) <= HISTORICO_MAXIMO_BYTES:
            return
        with open(caminho, encoding="utf-8") as f:
            linhas = f.readlines()
    except OSError:
        return
    temporario = caminho + ".tmp"
    with open(temporario, "w", encoding="utf-8") as f:
        f.writelines(linhas[len(linhas) // 2:])
    os.replace(temporario, caminho)


def recentes(tenant_id, limite: int = 20, desde: Optional[datetime] = None,
             data_dir: Optional[str] = None) -> list:
    """Os avisos mais novos primeiro. Linha ilegivel fica de fora."""
    try:
        with _trava, open(_caminho(tenant_id, ".jsonl", data_dir), encoding="utf-8") as f:
            linhas = f.readlines()
    except OSError:
        return []
    saida = []
    for linha in reversed(linhas):
        try:
            aviso = json.loads(linha)
        except ValueError:
            continue
        if not isinstance(aviso, dict) or aviso.get("tipo") not in TIPOS_POR_ID:
            continue
        if desde is not None:
            quando = _de_iso(aviso.get("quando"))
            if quando is None or quando < desde:
                break
        saida.append(aviso)
        if len(saida) >= limite:
            break
    return saida


# --------------------------------------------------------------------------- #
# Avisar e despachar
# --------------------------------------------------------------------------- #

#: Os avisos que ainda vao para o celular, por tenant. Em memoria: um reinicio
#: perde no maximo os ultimos segundos, e o historico em disco fica com eles.
_fila: dict = {}


def avisar(tenant_id, tipo: str, titulo: str, texto: str = "", *,
           linha: Optional[str] = None, painel: Optional[str] = None,
           link: Optional[str] = None, chave: Optional[str] = None,
           intervalo: Optional[timedelta] = None, agora: Optional[datetime] = None,
           data_dir: Optional[str] = None) -> Optional[dict]:
    """Registra um aviso e, se o celular quer este tipo, poe na fila do envio.

    `titulo` e `texto` sao a notificacao quando ela sai sozinha ("Postou no
    TikTok" / "Gato pula o muro · @canal"); `linha` e como o aviso aparece
    quando sai junto com outros do mesmo tipo, debaixo do titulo no plural
    ("Gato pula o muro · TikTok @canal"). Sem `linha`, titulo e texto.

    `chave` + `intervalo`: o mesmo aviso nao se repete dentro do intervalo
    (uma conexao vencida nao vira um aviso por minuto). `painel` e a tela do
    painel que resolve (`/canais/<id>/automacao`); `link`, um endereco publico
    que abre no celular (o post). Nunca levanta: aviso e efeito colateral, e
    quem chama esta no meio de outra coisa."""
    try:
        if tipo not in TIPOS_POR_ID:
            return None
        agora = _agora(agora)
        with _trava:
            if chave and intervalo:
                estado = _estado(tenant_id, data_dir)
                ja = dict(estado.get("ja") or {})
                ultimo = _de_iso(ja.get(chave))
                if ultimo is not None and agora - ultimo < intervalo:
                    return None
                ja[chave] = _iso(agora)
                limite = agora - timedelta(days=8)
                estado["ja"] = {k: v for k, v in ja.items()
                                if (_de_iso(v) or agora) >= limite}
                _gravar_estado(tenant_id, estado, data_dir)
            aviso = {"id": uuid.uuid4().hex[:12], "quando": _iso(agora), "tipo": tipo,
                     "titulo": _cortar(titulo or TIPOS_POR_ID[tipo].rotulo, MAX_BYTES_DO_TITULO),
                     "texto": _cortar(texto or "", 1000),
                     "linha": _cortar(linha, 600) if linha else None,
                     "painel": painel if isinstance(painel, str) and painel.startswith("/") else None,
                     "link": link if _link_publico(link) else None}
            _registrar(tenant_id, aviso, data_dir)
            if quer(config(tenant_id, data_dir), tipo):
                _fila.setdefault(str(tenant_id), []).append(
                    {**aviso, "_tentativas": 0, "_data_dir": data_dir})
        return aviso
    except Exception as e:  # noqa: BLE001 -- o aviso nunca derruba quem avisou
        print(f"⚠️  Aviso '{tipo}' nao registrado: {type(e).__name__}: {e}")
        return None


def _link_publico(link) -> bool:
    """So https, e sem o portador de midia: o link vai ao servidor do ntfy."""
    if not isinstance(link, str) or not link.startswith("https://") or len(link) > 500:
        return False
    return "mt=" not in link and "token" not in link.lower()


def _cortar(texto: str, max_bytes: int) -> str:
    """Corta em bytes UTF-8 sem partir um caractere, com reticencias."""
    texto = str(texto or "")
    dados = texto.encode("utf-8")
    if len(dados) <= max_bytes:
        return texto
    return dados[:max(0, max_bytes - 3)].decode("utf-8", errors="ignore").rstrip() + "…"


def na_fila() -> int:
    """Quantos avisos esperam o envio, de todos os tenants."""
    with _trava:
        return sum(len(itens) for itens in _fila.values())


def mensagens(itens: list) -> list:
    """Os avisos da fila viram mensagens: uma por tipo, a mais urgente primeiro.

    Um aviso sozinho sai como ele e (com o link de clique, se houver). Varios do
    mesmo tipo saem numa mensagem so -- titulo no plural e uma linha por aviso
    --, porque cinco cortes aprovados de uma vez nao sao cinco toques no bolso.
    """
    grupos: dict = {}
    for item in itens:
        grupos.setdefault(item["tipo"], []).append(item)
    saida = []
    for tipo, grupo in grupos.items():
        definicao = TIPOS_POR_ID[tipo]
        if len(grupo) == 1:
            unico = grupo[0]
            saida.append({"tipo": tipo, "titulo": unico["titulo"],
                          "texto": unico["texto"] or unico["titulo"],
                          "link": unico.get("link"), "prioridade": definicao.prioridade,
                          "tag": definicao.tag, "itens": [unico["id"]]})
            continue
        linhas, usados = [], 0
        for item in grupo:
            linha = "• " + (item.get("linha") or (
                item["titulo"] + (f" — {item['texto']}" if item["texto"] else "")))
            tamanho = len(linha.encode("utf-8")) + 1
            if usados + tamanho > MAX_BYTES_DO_TEXTO - 60:
                linhas.append(f"… e mais {len(grupo) - len(linhas)} no painel.")
                break
            linhas.append(linha)
            usados += tamanho
        saida.append({"tipo": tipo, "titulo": definicao.plural.format(n=len(grupo)),
                      "texto": "\n".join(linhas), "link": None,
                      "prioridade": definicao.prioridade, "tag": definicao.tag,
                      "itens": [i["id"] for i in grupo]})
    saida.sort(key=lambda m: -m["prioridade"])
    return saida


def corpo(topico: str, mensagem: dict, *, sequencia: Optional[str] = None,
          quando: Optional[datetime] = None) -> dict:
    """O JSON que o ntfy recebe na raiz (`POST <servidor>/`).

    JSON e nao cabecalho: o titulo vai com acento, e "nem toda biblioteca
    manda UTF-8 em cabecalho", diz a documentacao do ntfy."""
    c = {"topic": topico,
         "title": _cortar(mensagem["titulo"], MAX_BYTES_DO_TITULO),
         "message": _cortar(mensagem.get("texto") or mensagem["titulo"], MAX_BYTES_DO_TEXTO),
         "priority": int(mensagem.get("prioridade") or 3),
         "tags": [mensagem["tag"]] if mensagem.get("tag") else []}
    if mensagem.get("link"):
        c["click"] = mensagem["link"]
    if sequencia:
        c["sequence_id"] = sequencia
    if quando is not None:
        # Unix timestamp: o ntfy aceita, e nao depende de fuso.
        c["delay"] = str(int(_agora(quando).timestamp()))
    return c


def _publicar(servidor: str, corpo_json: dict, token: Optional[str] = None,
              timeout: float = 15.0) -> tuple:
    """(status HTTP, texto da resposta). 0 quando nem chegou ao servidor."""
    try:
        import httpx
        cabecalhos = {"Content-Type": "application/json",
                      "User-Agent": "virtu-clips-avisos"}
        if token:
            cabecalhos["Authorization"] = f"Bearer {token}"
        r = httpx.post(servidor.rstrip("/") + "/", json=corpo_json, headers=cabecalhos,
                       timeout=timeout)
        return r.status_code, r.text[:400]
    except Exception as e:  # noqa: BLE001 -- rede fora do ar e resposta, nao erro
        return 0, f"{type(e).__name__}: {e}"[:400]


def _cancelar(servidor: str, topico: str, sequencia: str, token: Optional[str] = None,
              timeout: float = 15.0) -> tuple:
    """Cancela o aviso agendado (`DELETE /<topico>/<sequencia>`)."""
    try:
        import httpx
        cabecalhos = {"User-Agent": "virtu-clips-avisos"}
        if token:
            cabecalhos["Authorization"] = f"Bearer {token}"
        r = httpx.delete(f"{servidor.rstrip('/')}/{quote(topico)}/{quote(sequencia)}",
                         headers=cabecalhos, timeout=timeout)
        return r.status_code, r.text[:400]
    except Exception as e:  # noqa: BLE001
        return 0, f"{type(e).__name__}: {e}"[:400]


MENSAGEM_DO_LIMITE = {
    "tipo": "teste", "titulo": "Chegou ao limite de avisos de hoje",
    "texto": "Os próximos avisos de hoje ficam só no painel (Início). O celular volta a "
             "receber amanhã.", "link": None, "prioridade": 3, "tag": "no_entry_sign",
    "itens": [],
}


def despachar(agora: Optional[datetime] = None,
              publicar: Optional[Callable] = None) -> dict:
    """Manda o que esta na fila, tenant a tenant. Sincrono (rede): o servidor
    chama numa thread. Nunca levanta.

    Respeita o teto do dia (o ultimo envio possivel vira o "chegou ao limite")
    e o bloqueio depois de um 429. Um envio que falhou volta para a fila ate
    `TENTATIVAS` vezes; o historico fica com o aviso de qualquer jeito."""
    publicar = publicar or _publicar
    agora = _agora(agora)
    feito = {"mensagens": 0, "erros": []}
    with _trava:
        pendentes = {t: list(itens) for t, itens in _fila.items() if itens}
        _fila.clear()
    for tenant_id, itens in pendentes.items():
        data_dir = itens[0].get("_data_dir")
        try:
            sobra = _despachar_tenant(tenant_id, itens, agora, publicar, data_dir, feito)
        except Exception as e:  # noqa: BLE001
            feito["erros"].append(f"{type(e).__name__}: {e}")
            sobra = []
        if sobra:
            with _trava:
                _fila.setdefault(tenant_id, [])[:0] = sobra
    return feito


def _despachar_tenant(tenant_id, itens: list, agora: datetime, publicar: Callable,
                      data_dir: Optional[str], feito: dict) -> list:
    cfg = config(tenant_id, data_dir)
    itens = [i for i in itens if quer(cfg, i["tipo"])
             and agora - (_de_iso(i["quando"]) or agora) <= VALIDADE_NA_FILA]
    if not itens:
        return []
    with _trava:
        estado = _estado(tenant_id, data_dir)
    if bloqueado(estado, agora):
        # Um 429 de rajada passa em minutos: os avisos esperam. O do dia so
        # passa amanha, e ai a validade da fila os descarta.
        return itens
    a_mandar = mensagens(itens)
    cabem = por_dia() - enviados_hoje(estado, agora)
    if cabem <= 0:
        return []
    if len(a_mandar) > cabem:
        a_mandar = a_mandar[:cabem - 1] + [MENSAGEM_DO_LIMITE]
    sobra = []
    por_id = {i["id"]: i for i in itens}
    for mensagem in a_mandar:
        status, texto = publicar(cfg["servidor"], corpo(cfg["topico"], mensagem), cfg["token"])
        codigo = classificar(status, texto)
        with _trava:
            estado = _estado(tenant_id, data_dir)
            _contar(estado, agora, status=status)
            if mensagem is MENSAGEM_DO_LIMITE:
                estado["enviados"] = max(estado["enviados"], por_dia())
            _anotar_resposta(estado, codigo, texto, agora)
            _gravar_estado(tenant_id, estado, data_dir)
        if codigo == "ok":
            feito["mensagens"] += 1
            continue
        feito["erros"].append(codigo)
        if codigo in ("rede", "servidor", "limite"):
            for item_id in mensagem["itens"]:
                item = por_id.get(item_id)
                if item and item["_tentativas"] + 1 < TENTATIVAS:
                    sobra.append({**item, "_tentativas": item["_tentativas"] + 1})
        if codigo in ("limite", "limite_do_dia", "recusado"):
            # O resto da rodada levaria a mesma resposta.
            break
    return sobra


def testar(tenant_id, agora: Optional[datetime] = None, data_dir: Optional[str] = None,
           publicar: Optional[Callable] = None) -> dict:
    """Manda um aviso de teste agora, fora da fila: e o "chegou?" da tela.

    Conta no teto do dia como qualquer outro."""
    publicar = publicar or _publicar
    agora = _agora(agora)
    cfg = config(tenant_id, data_dir)
    if not cfg.get("topico"):
        return {"ok": False, "codigo": "sem_topico"}
    with _trava:
        estado = _estado(tenant_id, data_dir)
    if enviados_hoje(estado, agora) >= por_dia():
        return {"ok": False, "codigo": "limite_nosso"}
    mensagem = {"titulo": "Os avisos do Virtu Clips chegam aqui",
                "texto": "Pronto: quando um post sair, falhar ou esperar você, o aviso "
                         "aparece neste celular.",
                "prioridade": 3, "tag": "tada", "link": None}
    status, texto = publicar(cfg["servidor"], corpo(cfg["topico"], mensagem), cfg["token"])
    codigo = classificar(status, texto)
    with _trava:
        estado = _estado(tenant_id, data_dir)
        _contar(estado, agora, status=status)
        _anotar_resposta(estado, codigo, texto, agora)
        _gravar_estado(tenant_id, estado, data_dir)
    return {"ok": codigo == "ok", "codigo": codigo, "http": status}


# --------------------------------------------------------------------------- #
# O vigia: o aviso de "o post nao saiu", que chega com o PC desligado
# --------------------------------------------------------------------------- #

def hora_local(tenant_id, quando: datetime, agora: Optional[datetime] = None,
               data_dir: Optional[str] = None) -> str:
    """"15:00" no fuso de quem usa; com a data quando nao e hoje."""
    try:
        import fuso
        tz = fuso.tz_do_tenant(tenant_id, data_dir)
    except Exception:  # noqa: BLE001
        tz = timezone.utc
    local = _agora(quando).astimezone(tz)
    hoje = _agora(agora).astimezone(tz).date()
    return local.strftime("%H:%M") if local.date() == hoje else local.strftime("%d/%m %H:%M")


def texto_do_vigia(tenant_id, alvo: dict, data_dir: Optional[str] = None) -> dict:
    # A hora sem a data: o aviso chega meia hora depois do post, e "o post das
    # 23:45" continua sendo o de ontem a noite para quem le a 00:15.
    hora = hora_local(tenant_id, alvo["quando"], alvo["quando"], data_dir)
    onde = " ".join(p for p in (alvo.get("plataforma_nome") or alvo.get("plataforma") or "",
                                f"@{alvo['handle']}" if alvo.get("handle") else "") if p)
    titulo_do_corte = alvo.get("titulo") or "um corte"
    return {"titulo": f"O post das {hora} não saiu",
            "texto": (f"{titulo_do_corte}{f' ({onde})' if onde else ''}: o Virtu Clips não "
                      "estava rodando neste computador na hora do post. Ligue o PC ou abra o "
                      "programa: o post sai quando ele voltar, sem sair tudo de uma vez."),
            "prioridade": 5, "tag": "sos", "link": None}


def _anotar_espera(estado: dict, codigo: str, agora: datetime) -> None:
    if codigo == "ok":
        estado.pop("vigia_espera", None)
    else:
        estado["vigia_espera"] = _iso(_agora(agora) + ESPERA_DO_VIGIA)


def tenants(data_dir: Optional[str] = None) -> list:
    """Os tenants que ja configuraram os avisos, ligados ou nao: o vigia
    precisa passar tambem pelos que desligaram, para tirar o aviso agendado."""
    with _trava:
        return sorted(str(t) for t in _ler_json(_caminho_config(data_dir)))


def vigiar(tenant_id, alvo: Optional[dict], agora: Optional[datetime] = None,
           data_dir: Optional[str] = None, publicar: Optional[Callable] = None,
           cancelar: Optional[Callable] = None) -> str:
    """Deixa agendado no ntfy o aviso do proximo post perdido. Nunca levanta.

    `alvo` e o proximo post AGENDADO do tenant (o mais cedo que ainda nao
    venceu): `{"quando", "pub_id", "plataforma", "handle", "titulo"}`, ou None
    quando nao ha nenhum. O aviso fica marcado para `quando + FOLGA_DO_VIGIA`
    com um `sequence_id` fixo: enquanto o motor esta vivo, cada post que passa
    muda o alvo, e o aviso e SUBSTITUIDO pelo do post seguinte -- o anterior
    some do servidor sem nunca chegar. Se o motor parar antes da hora, ninguem
    substitui, e o ntfy entrega sozinho.

    So se publica quando o alvo muda (o ntfy.sh conta cada pedido nas 250 do
    dia), e o post atrasado nao e alvo: ele ja esta nas maos da trava.

    Depois de uma resposta ruim, espera `ESPERA_DO_VIGIA` antes de tentar de
    novo: ele roda a cada minuto.

    Devolve o que aconteceu: agendado | mantido | cancelado | nada | longe |
    sem_cota | espera | erro.
    """
    publicar = publicar or _publicar
    cancelar = cancelar or _cancelar
    agora = _agora(agora)
    try:
        cfg = config(tenant_id, data_dir)
        with _trava:
            estado = _estado(tenant_id, data_dir)
        atual = estado.get("vigia") if isinstance(estado.get("vigia"), dict) else None

        # 1. O aviso anterior ja chegou ao celular: o motor ficou fora na hora
        #    de um post. Agora que voltou, diz isso -- uma vez.
        if atual and (_de_iso(atual.get("dispara_em")) or agora) <= agora:
            alvo_antigo = _de_iso(atual.get("alvo_em"))
            hora = hora_local(tenant_id, alvo_antigo, agora, data_dir) if alvo_antigo else "?"
            avisar(tenant_id, "voltou", "O Virtu Clips voltou",
                   f"Ele não estava rodando às {hora}, e o aviso do post perdido já tinha "
                   "saído. Os posts atrasados saem agora, um de cada vez, pela trava.",
                   painel="/agenda", agora=agora, data_dir=data_dir)
            with _trava:
                estado = _estado(tenant_id, data_dir)
                estado.pop("vigia", None)
                _gravar_estado(tenant_id, estado, data_dir)
            atual = None

        espera = _de_iso(estado.get("vigia_espera"))
        if espera is not None and agora < espera:
            return "espera"

        quer_vigia = quer(cfg, "desligado")
        dispara = (_agora(alvo["quando"]) + FOLGA_DO_VIGIA) if alvo else None
        if not quer_vigia or alvo is None or dispara - agora > ADIANTE_MAXIMO:
            if atual is None:
                return "nada" if (alvo is None or not quer_vigia) else "longe"
            status, texto = cancelar(atual.get("servidor") or cfg["servidor"],
                                     atual.get("topico") or cfg["topico"] or "",
                                     SEQUENCIA_DO_VIGIA, cfg["token"])
            codigo = classificar(status, texto)
            if codigo == "invalido":
                # 404: o aviso ja nao estava la. Para o vigia, da no mesmo.
                codigo = "ok"
            with _trava:
                estado = _estado(tenant_id, data_dir)
                _contar(estado, agora, status=status)
                _anotar_resposta(estado, codigo, texto, agora)
                _anotar_espera(estado, codigo, agora)
                if codigo == "ok":
                    estado.pop("vigia", None)
                _gravar_estado(tenant_id, estado, data_dir)
            return "cancelado" if codigo == "ok" else "erro"

        assinatura = {"alvo_em": _iso(alvo["quando"]), "pub_id": alvo.get("pub_id"),
                      "topico": cfg["topico"], "servidor": cfg["servidor"]}
        if atual and all(atual.get(k) == v for k, v in assinatura.items()):
            return "mantido"
        if bloqueado(estado, agora):
            return "sem_cota"
        if enviados_hoje(estado, agora) >= por_dia():
            return "sem_cota"
        if atual and (atual.get("topico"), atual.get("servidor")) != (cfg["topico"], cfg["servidor"]):
            # Trocou de topico ou de servidor: o aviso velho ficaria la, e
            # chegaria ao celular antigo. Tenta tirar; nao tirar nao impede.
            cancelar(atual.get("servidor") or "", atual.get("topico") or "",
                     SEQUENCIA_DO_VIGIA, cfg["token"])
        mensagem = texto_do_vigia(tenant_id, alvo, data_dir)
        status, texto = publicar(cfg["servidor"],
                                 corpo(cfg["topico"], mensagem, sequencia=SEQUENCIA_DO_VIGIA,
                                       quando=dispara),
                                 cfg["token"])
        codigo = classificar(status, texto)
        with _trava:
            estado = _estado(tenant_id, data_dir)
            _contar(estado, agora, status=status)
            _anotar_resposta(estado, codigo, texto, agora)
            _anotar_espera(estado, codigo, agora)
            if codigo == "ok":
                estado["vigia"] = {**assinatura, "dispara_em": _iso(dispara),
                                   "titulo": alvo.get("titulo"),
                                   "plataforma": alvo.get("plataforma"),
                                   "handle": alvo.get("handle")}
            _gravar_estado(tenant_id, estado, data_dir)
        return "agendado" if codigo == "ok" else "erro"
    except Exception as e:  # noqa: BLE001
        print(f"⚠️  Vigia dos avisos: {type(e).__name__}: {e}")
        return "erro"


# --------------------------------------------------------------------------- #
# A tela
# --------------------------------------------------------------------------- #

def para_a_tela(tenant_id, agora: Optional[datetime] = None,
                data_dir: Optional[str] = None, limite: int = 30) -> dict:
    """Tudo o que a parte "avisos no celular" e o Inicio desenham."""
    agora = _agora(agora)
    cfg = config(tenant_id, data_dir)
    with _trava:
        estado = _estado(tenant_id, data_dir)
    vigia = estado.get("vigia") if isinstance(estado.get("vigia"), dict) else None
    return {
        "config": publico(cfg),
        "tipos": [{"id": t.id, "rotulo": t.rotulo, "descricao": t.descricao,
                   "padrao": t.padrao, "prioridade": t.prioridade} for t in TIPOS],
        "recentes": recentes(tenant_id, limite=limite, desde=agora - timedelta(days=7),
                             data_dir=data_dir),
        "envio": {"hoje": enviados_hoje(estado, agora), "por_dia": por_dia(),
                  "bloqueado_ate": estado.get("bloqueado_ate") if bloqueado(estado, agora) else None,
                  "ultimo_envio": estado.get("ultimo_envio"),
                  "ultimo_erro": estado.get("ultimo_erro")},
        "vigia": ({"alvo_em": vigia.get("alvo_em"), "dispara_em": vigia.get("dispara_em"),
                   "titulo": vigia.get("titulo"), "plataforma": vigia.get("plataforma"),
                   "handle": vigia.get("handle")} if vigia else None),
    }
