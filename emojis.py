"""Emojis sugeridos na legenda -- etapa 7.2.

O pedido veio do Brevidy (ver "As ferramentas de referencia" no plano da
plataforma): uma caixinha "sugerir emojis" na criacao. Aqui ela poe um emoji
COLORIDO logo acima da legenda, no momento em que a palavra e dita, e ele some
quando o bloco da legenda troca.

Tres decisoes, cada uma com o motivo:

- **Quem escolhe e um dicionario, nao o modelo de IA.** Palavra concreta ->
  emoji (dinheiro -> 💰, praia -> 🏖️), em portugues, ingles e espanhol, os
  idiomas dos canais. E gratis, nao gasta cota, da a mesma resposta toda vez
  (entao trocar o estilo da legenda depois nao troca os emojis) e vale tambem
  para a serie em partes, que nao chama IA nenhuma. O que fica de fora e
  deliberado: palavra que vive de figura ("todo mundo", "meu Deus", "olha"),
  bandeiras (o Windows nao tem emoji de bandeira: sairiam duas letras) e emoji
  novo demais para a fonte do Windows 10.
- **O emoji e uma imagem por cima, e nao texto da legenda.** Medido em
  6-dez-2026: a libass, que desenha a legenda, poe o emoji em branco com a
  borda preta (e serrilhado, na fonte de bitmap) -- nao ha emoji colorido por
  ela. Entao o Pillow desenha o emoji com a fonte de emoji do sistema (a mesma
  do `hooks.py`), e o ffmpeg o sobrepoe na MESMA passada que queima a legenda:
  nenhum encode a mais.
- **A posicao e a do bloco da legenda, medida.** O emoji fica logo acima do
  bloco (abaixo, quando a legenda esta no alto), e o bloco pode ter uma ou duas
  linhas. A conta e a da libass: a letra tem o tamanho da soma das metricas
  "win" da fonte (OS/2), e a largura util e a do quadro menos as margens do
  estilo. Errar para MAIS linhas so deixa um respiro a mais; errar para menos
  poria o emoji em cima das palavras -- por isso, sem a fonte em disco, a
  largura de cada letra e estimada pelo lado largo.

O que se guarda no metadata do corte e so `emojis: true`: os emojis sao
recalculados da transcricao a cada queima, entao acompanham o corte refeito no
editor, os silencios tirados e as palavras corrigidas no modal.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import string
import struct
import subprocess
import unicodedata
import uuid
from typing import Iterable, Optional

VARIAVEL_DO_JOB = "CAPTION_EMOJIS"

#: Um emoji a cada tantos segundos de corte, no maximo, e o teto por corte.
SEGUNDOS_POR_EMOJI = 6.0
MAXIMO_POR_CORTE = 8
#: Nunca dois emojis mais perto que isto.
ESPACO_MINIMO_S = 2.5
#: Quanto o emoji fica na tela: ate o fim do bloco da legenda, entre estes.
DURACAO_MINIMA_S = 0.7
DURACAO_MAXIMA_S = 2.0
#: O mesmo emoji, no maximo, tantas vezes por corte (e nunca dois seguidos).
REPETICOES_MAXIMAS = 2

#: O lado do emoji, em fracao do tamanho da letra da legenda, e o teto em
#: fracao da largura do quadro.
LADO_DO_EMOJI = 0.75
LADO_MAXIMO = 0.22

# A geometria da legenda, como `subtitles.generate_ass` a escreve: PlayResY 288
# sem PlayResX, que a libass completa como 384 (4:3), e margens laterais de 10.
PLAY_RES_Y = 288
PLAY_RES_X = 384
MARGEM_LATERAL = 10

#: Sem a fonte em disco, quanto cada caractere ocupa, em fracao do tamanho da
#: letra. 0,62 e o de uma sem-serifa negrito larga em maiusculas: estimar largo
#: erra para o lado seguro (mais linhas, emoji mais alto).
LARGURA_ESTIMADA = 0.62
#: Folga sobre a largura medida: a palavra ativa cresce com o efeito "pop".
FOLGA_DA_LARGURA = 1.1

# (emoji, formas por idioma). Formas separadas por espaco, exatas e em
# minusculas, com acento onde a palavra tem ("bebê" e o nenem; "bebe" e o verbo,
# e fica de fora). "_" junta uma expressao de duas palavras.
CONCEITOS = (
    ("💰", {"pt": "dinheiro dinheiros grana", "en": "money cash",
            "es": "dinero dineros plata"}),
    ("🤑", {"pt": "milionário milionária milionários bilionário bilionária fortuna",
            "en": "millionaire millionaires billionaire billionaires fortune",
            "es": "millonario millonaria millonarios fortuna"}),
    ("💸", {"pt": "gastei gastar gastando gastou dívida dívidas caro",
            "en": "expensive spent spending debt debts",
            "es": "gasté gastar gastando deuda deudas caro"}),
    ("🔥", {"pt": "fogo incêndio incêndios", "en": "fire fires flames",
            "es": "fuego incendio incendios"}),
    ("❤️", {"pt": "amor amo apaixonado apaixonada coração",
             "en": "love loved lovely heart",
             "es": "amor corazón enamorado enamorada"}),
    ("😂", {"pt": "risada risadas rindo engraçado engraçada piada piadas hilário hilária",
            "en": "laugh laughing laughed funny joke jokes hilarious",
            "es": "risa risas riendo gracioso graciosa chiste chistes broma bromas"}),
    ("😱", {"pt": "medo assustado assustada susto chocado chocada chocante",
            "en": "scared afraid shocked shocking terrified scary",
            "es": "miedo asustado asustada susto impactante aterrador"}),
    ("🤯", {"pt": "inacreditável surreal absurdo", "en": "unbelievable insane mindblowing",
            "es": "alucinante surrealista absurdo"}),
    ("🤩", {"pt": "incrível incríveis sensacional espetacular",
            "en": "amazing incredible awesome spectacular",
            "es": "increíble increíbles espectacular genial"}),
    ("💡", {"pt": "ideia ideias dica dicas", "en": "idea ideas tip tips",
            "es": "idea ideas consejo consejos truco trucos"}),
    ("⏰", {"pt": "relógio prazo prazos atrasado atrasada pressa",
            "en": "clock deadline deadlines hurry", "es": "reloj plazo plazos prisa"}),
    ("🚗", {"pt": "carro carros", "en": "car cars", "es": "carro carros coche coches"}),
    ("✈️", {"pt": "avião aviões viagem viagens viajar viajando voo",
             "en": "plane airplane flight travel traveling travelling trip",
             "es": "avión aviones viaje viajes viajar viajando vuelo"}),
    ("🏠", {"pt": "casa lar", "en": "house home", "es": "casa hogar"}),
    ("🍔", {"pt": "comida comer fome lanche hambúrguer",
            "en": "food eat eating hungry burger burgers",
            "es": "comida comer hambre hamburguesa hamburguesas"}),
    ("🍕", {"pt": "pizza pizzas", "en": "pizza pizzas", "es": "pizza pizzas"}),
    ("☕", {"pt": "café", "en": "coffee", "es": "café"}),
    ("🍺", {"pt": "cerveja cervejas", "en": "beer beers", "es": "cerveza cervezas"}),
    ("🍷", {"pt": "vinho vinhos", "en": "wine wines"}),
    ("🎵", {"pt": "música músicas canção cantar cantando",
            "en": "music song songs sing singing",
            "es": "música canción canciones cantar cantando"}),
    ("🎮", {"pt": "videogame videogames gamer gamers",
            "en": "videogame videogames gaming gamer gamers",
            "es": "videojuego videojuegos gamer gamers"}),
    ("⚽", {"pt": "futebol gol gols", "en": "soccer football", "es": "fútbol gol goles"}),
    ("🏀", {"pt": "basquete", "en": "basketball", "es": "baloncesto básquet"}),
    ("🏆", {"pt": "campeão campeões campeã vitória troféu venceu vencemos venci",
            "en": "champion champions winner winners victory trophy",
            "es": "campeón campeones campeona victoria trofeo ganador ganadores"}),
    ("🥇", {"pt": "medalha medalhas primeiro_lugar", "en": "medal medals first_place",
            "es": "medalla medallas primer_lugar"}),
    ("💪", {"pt": "força forte treino treinar academia músculo músculos",
            "en": "strong strength workout gym muscle muscles",
            "es": "fuerza fuerte entrenamiento entrenar gimnasio músculo músculos"}),
    ("🧠", {"pt": "cérebro inteligente inteligência gênio",
            "en": "brain smart genius intelligent intelligence",
            "es": "cerebro inteligente inteligencia genio"}),
    ("🤖", {"pt": "robô robôs robótica inteligência_artificial chatgpt",
            "en": "robot robots robotics ai artificial_intelligence chatgpt",
            "es": "robot robots robótica inteligencia_artificial chatgpt"}),
    ("📱", {"pt": "celular celulares telefone iphone smartphone",
            "en": "phone phones iphone smartphone cellphone",
            "es": "celular celulares teléfono móvil iphone smartphone"}),
    ("💻", {"pt": "computador computadores notebook laptop",
            "en": "computer computers laptop",
            "es": "computadora computadoras ordenador laptop"}),
    ("📈", {"pt": "crescimento crescer lucro lucros investimento investimentos investir",
            "en": "growth profit profits investment investments invest investing",
            "es": "crecimiento crecer ganancia ganancias inversión inversiones invertir"}),
    ("📉", {"pt": "prejuízo crise falência faliu",
            "en": "loss losses crash recession bankrupt",
            "es": "pérdida pérdidas crisis quiebra bancarrota"}),
    ("😴", {"pt": "dormir dormindo sono cansado cansada",
            "en": "sleep sleeping asleep tired",
            "es": "dormir durmiendo sueño cansado cansada"}),
    ("😭", {"pt": "chorar chorando chorei triste tristeza",
            "en": "cry crying cried sad sadness",
            "es": "llorar llorando lloré triste tristeza"}),
    ("😡", {"pt": "raiva irritado irritada furioso furiosa", "en": "angry furious rage",
            "es": "enojado enojada furioso furiosa rabia"}),
    ("🎉", {"pt": "festa festas comemorar comemorando celebrar",
            "en": "party parties celebrate celebrating celebration",
            "es": "fiesta fiestas celebrar celebrando celebración"}),
    ("👏", {"pt": "parabéns aplausos palmas", "en": "congrats congratulations applause",
            "es": "felicidades felicitaciones aplausos"}),
    ("🎂", {"pt": "aniversário", "en": "birthday", "es": "cumpleaños"}),
    ("👶", {"pt": "bebê bebês neném", "en": "baby babies", "es": "bebé bebés"}),
    ("🐶", {"pt": "cachorro cachorros cachorrinho cão cães",
            "en": "dog dogs puppy puppies", "es": "perro perros perrito cachorro"}),
    ("🐱", {"pt": "gato gatos gatinho", "en": "cat cats kitten kittens",
            "es": "gato gatos gatito"}),
    ("🐴", {"pt": "cavalo cavalos", "en": "horse horses", "es": "caballo caballos"}),
    ("🐟", {"pt": "peixe peixes", "en": "fish", "es": "pez peces pescado"}),
    ("🎣", {"pt": "pescar pescaria pescando", "en": "fishing", "es": "pescar pescando"}),
    ("🌎", {"pt": "planeta mundial global", "en": "world planet global",
            "es": "planeta mundial global"}),
    ("☀️", {"pt": "sol verão", "en": "sun sunny summer", "es": "sol verano"}),
    ("🏖️", {"pt": "praia praias", "en": "beach beaches", "es": "playa playas"}),
    ("🌧️", {"pt": "chuva chuvas chovendo", "en": "rain raining rainy",
              "es": "lluvia lluvias lloviendo"}),
    ("❄️", {"pt": "frio neve gelado gelada gelo", "en": "cold snow freezing frozen ice",
             "es": "frío nieve helado helada hielo"}),
    ("🥵", {"pt": "calor quente", "en": "hot heat", "es": "calor caliente"}),
    ("🚀", {"pt": "foguete foguetes lançamento decolar decolou",
            "en": "rocket rockets launch launched skyrocket",
            "es": "cohete cohetes lanzamiento despegar despegó"}),
    ("⚡", {"pt": "rápido rápida energia velocidade", "en": "fast quick quickly energy speed",
            "es": "rápido rápida energía velocidad"}),
    ("🐢", {"pt": "devagar lento lenta", "en": "slow slowly", "es": "despacio lento lenta"}),
    ("✅", {"pt": "correto correta aprovado aprovada consegui conseguimos",
            "en": "correct approved nailed",
            "es": "correcto correcta aprobado aprobada logré logramos"}),
    ("❌", {"pt": "errado errada erro erros proibido proibida",
            "en": "wrong mistake mistakes forbidden banned",
            "es": "equivocado equivocada error errores prohibido prohibida"}),
    ("⚠️", {"pt": "cuidado perigo perigoso perigosa atenção alerta",
             "en": "careful danger dangerous warning attention alert",
             "es": "cuidado peligro peligroso peligrosa atención alerta"}),
    ("❓", {"pt": "pergunta perguntas dúvida dúvidas", "en": "question questions",
            "es": "pregunta preguntas duda dudas"}),
    ("🤔", {"pt": "pensando reflexão refletir curioso curiosa curiosidade",
            "en": "wondering curious curiosity",
            "es": "pensando reflexión reflexionar curioso curiosa curiosidad"}),
    ("🤫", {"pt": "segredo segredos", "en": "secret secrets", "es": "secreto secretos"}),
    ("👀", {"pt": "spoiler escondido escondida", "en": "spoiler spoilers hidden",
            "es": "spoiler escondido escondida"}),
    ("💯", {"pt": "perfeito perfeita cem 100", "en": "perfect perfectly hundred 100",
            "es": "perfecto perfecta cien 100"}),
    ("🙏", {"pt": "obrigado obrigada gratidão amém rezar",
            "en": "thanks thank grateful pray praying amen",
            "es": "gracias agradecido agradecida amén rezar"}),
    ("😍", {"pt": "lindo linda lindos lindas maravilhoso maravilhosa",
            "en": "beautiful gorgeous stunning",
            "es": "hermoso hermosa precioso preciosa lindo linda"}),
    ("🤢", {"pt": "nojo nojento nojenta", "en": "disgusting gross",
            "es": "asco asqueroso asquerosa"}),
    ("🆓", {"pt": "grátis gratuito gratuita de_graça", "en": "free",
            "es": "gratis gratuito gratuita"}),
    ("🏃", {"pt": "correr correndo corrida maratona", "en": "running jogging marathon",
            "es": "correr corriendo maratón"}),
    ("📚", {"pt": "livro livros estudar estudando estudo escola faculdade",
            "en": "book books study studying school college university",
            "es": "libro libros estudiar estudiando escuela universidad"}),
    ("🎓", {"pt": "formatura diploma", "en": "graduation graduate diploma",
            "es": "graduación diploma"}),
    ("💼", {"pt": "trabalho emprego chefe empresa empresas",
            "en": "job jobs boss company business office",
            "es": "trabajo empleo jefe empresa empresas negocio negocios"}),
    ("🏥", {"pt": "hospital médico médica", "en": "hospital doctor doctors",
            "es": "hospital médico médica"}),
    ("🤒", {"pt": "doente doença febre gripe", "en": "sick illness fever flu",
            "es": "enfermo enferma enfermedad fiebre gripe"}),
    ("💊", {"pt": "remédio remédios pílula", "en": "medicine pill pills",
            "es": "medicina medicamento pastilla pastillas"}),
    ("🎬", {"pt": "filme filmes cinema", "en": "movie movies film cinema",
            "es": "película películas cine"}),
    ("📸", {"pt": "foto fotos fotografia câmera", "en": "photo photos picture pictures camera",
            "es": "foto fotos fotografía cámara"}),
    ("📺", {"pt": "televisão tv", "en": "tv television", "es": "televisión tv"}),
    ("🎤", {"pt": "microfone podcast", "en": "microphone mic podcast",
            "es": "micrófono podcast"}),
    ("🤝", {"pt": "parceria parcerias acordo", "en": "deal partnership agreement",
            "es": "acuerdo trato alianza"}),
    ("🔑", {"pt": "chave", "en": "key", "es": "llave clave"}),
    ("🔒", {"pt": "senha senhas segurança bloqueado bloqueada",
            "en": "password passwords security locked blocked",
            "es": "contraseña contraseñas seguridad bloqueado bloqueada"}),
    ("😎", {"pt": "estiloso maneiro", "en": "cool", "es": "chévere"}),
    ("🙌", {"pt": "finalmente", "en": "finally", "es": "finalmente por_fin"}),
    ("🎯", {"pt": "meta metas objetivo objetivos foco focado focada alvo",
            "en": "goal goals target focus focused",
            "es": "meta metas objetivo objetivos enfoque enfocado enfocada"}),
    ("🛒", {"pt": "compras comprar comprei", "en": "shopping",
            "es": "compras comprar compré"}),
    ("📦", {"pt": "entrega pacote encomenda", "en": "delivery package shipping",
            "es": "entrega paquete envío"}),
    ("🧪", {"pt": "ciência experimento experimentos", "en": "science experiment experiments",
            "es": "ciencia experimento experimentos"}),
    ("👑", {"pt": "rei rainha coroa", "en": "king queen crown", "es": "rey reina corona"}),
    ("💎", {"pt": "diamante diamantes valioso valiosa luxo",
            "en": "diamond diamonds valuable luxury",
            "es": "diamante diamantes valioso valiosa lujo"}),
    ("🌱", {"pt": "planta plantas semente sementes natureza",
            "en": "plant plants seed seeds nature",
            "es": "planta plantas semilla semillas naturaleza"}),
    ("🍫", {"pt": "chocolate chocolates", "en": "chocolate chocolates",
            "es": "chocolate chocolates"}),
    ("🍰", {"pt": "bolo bolos sobremesa", "en": "cake cakes dessert",
            "es": "pastel pasteles postre"}),
    ("🎸", {"pt": "violão guitarra", "en": "guitar", "es": "guitarra"}),
    ("🎨", {"pt": "arte pintura desenho desenhar", "en": "art painting drawing",
            "es": "arte pintura dibujo dibujar"}),
    ("✍️", {"pt": "escrever escrevendo escrevi", "en": "write writing wrote",
             "es": "escribir escribiendo escribí"}),
    ("🌙", {"pt": "noite madrugada lua", "en": "night midnight moon",
            "es": "noche madrugada luna"}),
    ("💀", {"pt": "morri morto morta morte", "en": "dead died death dying",
            "es": "muerto muerta muerte morí"}),
    ("👻", {"pt": "fantasma fantasmas assombrado assombrada", "en": "ghost ghosts haunted",
            "es": "fantasma fantasmas embrujado embrujada"}),
    ("🎁", {"pt": "presentes brinde sorteio", "en": "gift gifts giveaway",
            "es": "regalo regalos sorteo"}),
    ("🤞", {"pt": "sorte", "en": "luck lucky", "es": "suerte"}),
    ("🌈", {"pt": "arco-íris", "en": "rainbow", "es": "arcoíris arco_iris"}),
    ("😬", {"pt": "nervoso nervosa ansioso ansiosa ansiedade vergonha",
            "en": "nervous anxious anxiety awkward embarrassing",
            "es": "nervioso nerviosa ansioso ansiosa ansiedad vergüenza"}),
    ("🍿", {"pt": "pipoca fofoca treta polêmica drama", "en": "popcorn drama gossip",
            "es": "palomitas chisme drama polémica"}),
    ("🧹", {"pt": "limpar limpeza faxina", "en": "cleaning", "es": "limpiar limpieza"}),
    ("🧘", {"pt": "calma relaxar meditação paz", "en": "calm relax relaxing meditation peace",
            "es": "calma tranquilo tranquila relajar meditación paz"}),
    ("🏙️", {"pt": "cidade cidades", "en": "city cities", "es": "ciudad ciudades"}),
    ("💔", {"pt": "separação divórcio coração_partido",
            "en": "breakup heartbreak heartbroken divorce",
            "es": "ruptura divorcio corazón_roto"}),
    ("💍", {"pt": "casamento casar noiva noivo aliança",
            "en": "wedding marry married marriage engaged",
            "es": "boda casarse casamiento"}),
    ("🔊", {"pt": "barulho barulhos", "en": "loud noise", "es": "ruido ruidos"}),
    ("🦷", {"pt": "dente dentes dentista", "en": "tooth teeth dentist",
            "es": "diente dientes dentista"}),
    ("🌅", {"pt": "manhã amanhecer", "en": "morning sunrise", "es": "amanecer"}),
)

IDIOMAS = ("pt", "en", "es")

_PONTUACAO = string.punctuation + "¿¡…“”‘’«»–—"


def normalizar(palavra: str) -> str:
    """Como a palavra entra no dicionario: minuscula, NFC, sem pontuacao nas
    pontas. O acento fica -- e ele que separa "bebê" de "bebe"."""
    texto = unicodedata.normalize("NFC", str(palavra or "")).strip().lower()
    return texto.strip(_PONTUACAO)


def _indice(idioma: Optional[str]):
    """{forma: emoji} e {(a, b): emoji} para o idioma (ou os tres, sem ele)."""
    codigo = (idioma or "").strip().lower()[:2]
    idiomas = (codigo,) if codigo in IDIOMAS else IDIOMAS
    simples, duplas = {}, {}
    for emoji, formas in CONCEITOS:
        for lingua in idiomas:
            for forma in (formas.get(lingua) or "").split():
                if "_" in forma:
                    a, b = forma.split("_", 1)
                    duplas.setdefault((a, b), emoji)
                else:
                    simples.setdefault(forma, emoji)
    return simples, duplas


def _palavras(transcript, inicio: float, fim: float) -> list:
    """As palavras do trecho, no tempo do corte (0 = inicio do corte), com os
    pedacos de palavra juntados como a legenda os junta -- senao "dinheiro"
    transcrito em dois pedacos nunca casaria."""
    from subtitles import merge_continuation_words
    brutas = []
    for seg in (transcript or {}).get("segments") or []:
        brutas.extend(seg.get("words") or [])
    saida = []
    for w in merge_continuation_words(brutas):
        try:
            s, e = float(w.get("start")), float(w.get("end"))
        except (TypeError, ValueError):
            continue
        if e > inicio and s < fim:
            saida.append({"palavra": normalizar(w.get("word")),
                          "inicio": max(0.0, s - inicio), "fim": max(0.0, e - inicio)})
    return [p for p in saida if p["palavra"]]


def sugerir(transcript, inicio: float, fim: float, idioma: Optional[str] = None) -> list:
    """Os emojis de um corte: `[{"emoji", "palavra", "inicio", "fim"}]`, no tempo
    do corte, em ordem. Determinístico: o mesmo trecho da sempre a mesma lista."""
    if idioma is None:
        idioma = (transcript or {}).get("language")
    simples, duplas = _indice(idioma)
    palavras = _palavras(transcript, inicio, fim)
    candidatos = []
    i = 0
    while i < len(palavras):
        p = palavras[i]
        if i + 1 < len(palavras) and (p["palavra"], palavras[i + 1]["palavra"]) in duplas:
            seg = palavras[i + 1]
            candidatos.append((p["inicio"], seg["fim"],
                               duplas[(p["palavra"], seg["palavra"])],
                               f"{p['palavra']} {seg['palavra']}"))
            i += 2
            continue
        if p["palavra"] in simples:
            candidatos.append((p["inicio"], p["fim"], simples[p["palavra"]], p["palavra"]))
        i += 1

    # O corte e dividido em fatias iguais, uma por emoji possivel, e cada fatia
    # da no maximo um: e o que os espalha pelo corte inteiro, em vez de gastar
    # o teto nos primeiros segundos. Dentro da fatia vence o emoji que ainda
    # nao apareceu (e, entre eles, o primeiro dito).
    duracao = max(0.0, float(fim) - float(inicio))
    maximo = min(MAXIMO_POR_CORTE, max(1, int(duracao // SEGUNDOS_POR_EMOJI)))
    fatia = duracao / maximo if maximo else 0.0
    escolhidos, vezes = [], {}
    for k in range(maximo):
        a, b = k * fatia, (k + 1) * fatia if k < maximo - 1 else float("inf")
        possiveis = [
            c for c in candidatos
            if a <= c[0] < b
            and vezes.get(c[2], 0) < REPETICOES_MAXIMAS
            and not (escolhidos and (c[0] - escolhidos[-1]["inicio"] < ESPACO_MINIMO_S
                                     or escolhidos[-1]["emoji"] == c[2]))
        ]
        if not possiveis:
            continue
        t0, t1, emoji, palavra = min(possiveis, key=lambda c: (vezes.get(c[2], 0), c[0]))
        escolhidos.append({"emoji": emoji, "palavra": palavra,
                           "inicio": round(t0, 3), "fim": round(t1, 3)})
        vezes[emoji] = vezes.get(emoji, 0) + 1
    return escolhidos


# --------------------------------------------------------------------------- #
# Ligado ou nao, neste job
# --------------------------------------------------------------------------- #

def ligado_no_job(ambiente=None) -> bool:
    """O job pediu emojis: pela escolha da criacao (`CAPTION_EMOJIS=1`) ou pelo
    template da legenda (`captions.emojis`)."""
    amb = os.environ if ambiente is None else ambiente
    if str(amb.get(VARIAVEL_DO_JOB, "")).strip() == "1":
        return True
    caminho = amb.get("CAPTION_TEMPLATE_FILE")
    if not caminho:
        return False
    try:
        with open(caminho, encoding="utf-8") as fh:
            spec = json.load(fh)
    except (OSError, ValueError):
        return False
    return emojis_do_template(spec)


def emojis_do_template(spec) -> bool:
    legendas = (spec or {}).get("captions") if isinstance(spec, dict) else None
    return isinstance(legendas, dict) and legendas.get("emojis") is True


# --------------------------------------------------------------------------- #
# Onde o emoji fica
# --------------------------------------------------------------------------- #

_TAMANHO_RE = re.compile(r"Video:.*?\b(\d{2,5})x(\d{2,5})\b")


def tamanho_do_video(caminho: str) -> Optional[tuple]:
    """(largura, altura) pelo `ffmpeg -i`: o ffprobe pode nao existir."""
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(caminho)],
                           capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    for linha in (r.stderr or "").splitlines():
        if "Stream" in linha and "Video:" in linha:
            m = _TAMANHO_RE.search(linha)
            if m:
                return int(m.group(1)), int(m.group(2))
    return None


_PASTA_DAS_FONTES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")

#: Onde achar, para medir, a fonte que a libass vai usar. As do projeto vem
#: primeiro; as do sistema seguem o mapa do `fonts/openshorts-fontmap.conf`
#: (Verdana e Arial viram Liberation Sans na imagem) e o Windows do ajudante.
_ARQUIVOS_DE_FONTE = {
    "anton": [os.path.join(_PASTA_DAS_FONTES, "Anton-Regular.ttf")],
    "impact": [os.path.join(_PASTA_DAS_FONTES, "Anton-Regular.ttf")],
    "verdana": ["C:\\Windows\\Fonts\\verdanab.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"],
    "arial": ["C:\\Windows\\Fonts\\arialbd.ttf",
              "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"],
    "helvetica": ["/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"],
    "georgia": ["C:\\Windows\\Fonts\\georgiab.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf"],
}


def _metricas_win(caminho: str) -> Optional[float]:
    """(usWinAscent + usWinDescent) / unitsPerEm, lidos das tabelas da fonte.

    E por esta soma que a libass dimensiona a letra (compatibilidade com o
    VSFilter): o "tamanho" da legenda e a altura da linha, nao o em. Na Anton
    ela e 1,73 em -- medir pelo em daria 73% de largura a mais."""
    try:
        with open(caminho, "rb") as fh:
            dados = fh.read()
        tabelas = {}
        for i in range(struct.unpack(">H", dados[4:6])[0]):
            tag, _soma, inicio, tam = struct.unpack(">4sIII", dados[12 + 16 * i:28 + 16 * i])
            tabelas[tag] = (inicio, tam)
        inicio, _ = tabelas[b"head"]
        upem = struct.unpack(">H", dados[inicio + 18:inicio + 20])[0]
        inicio, _ = tabelas[b"OS/2"]
        sobe, desce = struct.unpack(">HH", dados[inicio + 74:inicio + 78])
        return (sobe + desce) / upem if upem else None
    except (OSError, KeyError, struct.error, IndexError):
        return None


class Medidor:
    """A largura de um texto na letra da legenda, em pixels do video."""

    def __init__(self, fonte: str, tamanho_px: float):
        self.tamanho_px = float(tamanho_px)
        self._fonte = None
        for caminho in _ARQUIVOS_DE_FONTE.get(str(fonte or "").strip().lower(), []):
            if not os.path.exists(caminho):
                continue
            soma = _metricas_win(caminho)
            if not soma:
                continue
            try:
                from PIL import ImageFont
                self._fonte = ImageFont.truetype(caminho, 100)
                self._em_por_100 = self.tamanho_px / soma / 100.0
                break
            except Exception:
                self._fonte = None

    def largura(self, texto: str) -> float:
        if self._fonte is None:
            return len(texto) * LARGURA_ESTIMADA * self.tamanho_px
        return self._fonte.getlength(texto) * self._em_por_100


def linhas(textos: Iterable[str], medidor: Medidor, largura_util: float) -> int:
    """Em quantas linhas a libass quebra as palavras (quebra por palavra, como o
    WrapStyle 0 dela: o numero de linhas e o da quebra gulosa)."""
    n, atual = 1, 0.0
    espaco = medidor.largura(" ")
    for palavra in textos:
        w = medidor.largura(palavra) * FOLGA_DA_LARGURA
        if atual and atual + espaco + w > largura_util:
            n += 1
            atual = w
        else:
            atual = atual + espaco + w if atual else w
    return n


def _alinhamento(estilo: dict) -> str:
    return str(estilo.get("alignment") or "bottom").strip().lower()


def geometria(largura: int, altura: int, estilo: dict) -> dict:
    """O que a libass faz com o estilo, em pixels deste video."""
    from subtitles import SAFE_MARGIN_V, _clamp_number
    escala_y = altura / PLAY_RES_Y
    tamanho = max(10, int(_clamp_number(estilo.get("fontsize", 16), 10, 200, 16) * 0.85))
    margem = int(_clamp_number(estilo.get("margin_v", SAFE_MARGIN_V), 0, 200, SAFE_MARGIN_V))
    return {
        "tamanho_px": tamanho * escala_y,
        "margem_px": margem * escala_y,
        "largura_util": largura * (PLAY_RES_X - 2 * MARGEM_LATERAL) / PLAY_RES_X,
    }


def posicoes(sugestoes: list, transcript, inicio: float, fim: float, estilo: dict,
             largura: int, altura: int) -> list:
    """Cada sugestao com a janela na tela e a caixa do emoji:
    `[{..., "de", "ate", "x", "y", "lado"}]`.

    A janela vai da palavra ate o fim do bloco da legenda em que ela esta
    (entre `DURACAO_MINIMA_S` e `DURACAO_MAXIMA_S`), e a caixa fica colada no
    bloco: acima dele, ou abaixo quando a legenda esta no alto. Num trecho
    SPLIT a legenda esta na costura (meio do quadro), e o emoji tambem."""
    from subtitles import _collect_word_blocks
    blocos = _collect_word_blocks(transcript, inicio, fim,
                                  estilo.get("max_chars", 20), estilo.get("max_duration", 2.0))
    if not blocos:
        return []
    geo = geometria(largura, altura, estilo)
    medidor = Medidor(estilo.get("font_name"), geo["tamanho_px"])
    maiusculas = bool(estilo.get("uppercase"))
    costuras = [(float(a), float(b)) for a, b in (estilo.get("split_ranges") or [])]
    lado = int(min(geo["tamanho_px"] * LADO_DO_EMOJI, largura * LADO_MAXIMO))
    duracao_do_corte = max(0.0, float(fim) - float(inicio))

    def _linhas_do(bloco):
        textos = [(w["word"].upper() if maiusculas else w["word"]) for w in bloco]
        return linhas(textos, medidor, geo["largura_util"])

    saida = []
    for s in sugestoes:
        t = float(s["inicio"])
        dono = next((b for b in blocos if b[0]["start"] <= t <= b[-1]["end"] + 0.05), None)
        fim_do_bloco = dono[-1]["end"] if dono else t
        ate = min(max(fim_do_bloco, t + DURACAO_MINIMA_S), t + DURACAO_MAXIMA_S)
        if duracao_do_corte:
            ate = min(ate, duracao_do_corte)
        if ate - t < 0.2:
            continue
        # O bloco mais alto que divide a tela com o emoji manda na altura.
        na_tela = [b for b in blocos if b[0]["start"] < ate and b[-1]["end"] > t] or (
            [dono] if dono else [])
        n = max((_linhas_do(b) for b in na_tela), default=1)
        altura_do_bloco = n * geo["tamanho_px"]
        alinhamento = "middle" if any(a <= t < b for a, b in costuras) else _alinhamento(estilo)
        if alinhamento == "top":
            y = geo["margem_px"] + altura_do_bloco
        elif alinhamento == "middle":
            y = altura / 2 - altura_do_bloco / 2 - lado
        else:
            y = altura - geo["margem_px"] - altura_do_bloco - lado
        y = int(max(0, min(altura - lado, y)))
        saida.append({**s, "de": round(t, 3), "ate": round(ate, 3),
                      "x": int((largura - lado) / 2), "y": y, "lado": lado})
    return saida


# --------------------------------------------------------------------------- #
# A imagem do emoji e a queima
# --------------------------------------------------------------------------- #

def desenhar(emoji: str, lado: int, caminho: str) -> bool:
    """O emoji colorido num PNG quadrado e transparente. Sem fonte de emoji no
    sistema, False -- e a legenda sai sem emoji, nunca sem legenda."""
    try:
        from PIL import Image
        import hooks
    except Exception:
        return False
    texto = emoji.replace("\ufe0f", "")
    fonte = hooks._load_emoji_font(max(16, int(lado)))
    if not fonte:
        return False
    try:
        img = hooks._render_emoji_chunk(texto, fonte, 1.0, (255, 255, 255, 255))
        if img is None:
            return False
        caixa = img.getbbox()
        if not caixa:
            return False
        img = img.crop(caixa)
        escala = lado / max(img.width, img.height)
        img = img.resize((max(1, int(img.width * escala)), max(1, int(img.height * escala))),
                         Image.LANCZOS)
        quadro = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
        quadro.alpha_composite(img, ((lado - img.width) // 2, (lado - img.height) // 2))
        quadro.save(caminho)
        return True
    except Exception:
        return False


def montar(video: str, transcript, inicio: float, fim: float, estilo: dict,
           pasta: str, idioma: Optional[str] = None, desenhista=None,
           log=print) -> tuple:
    """As sobreposicoes de um corte, prontas para o `burn_subtitles`, e a pasta
    temporaria delas (que quem chama apaga depois de queimar).

    `([{"png", "x", "y", "de", "ate", "emoji"}], pasta_temporaria)`. Falha
    aberto: qualquer problema devolve `([], None)` e a legenda sai como antes.
    """
    try:
        sugestoes = sugerir(transcript, inicio, fim, idioma)
        if not sugestoes:
            return [], None
        tamanho = tamanho_do_video(video)
        if not tamanho:
            log("   ⚠️ Emojis: não consegui medir o vídeo; a legenda sai sem eles.")
            return [], None
        colocadas = posicoes(sugestoes, transcript, inicio, fim, estilo, *tamanho)
        if not colocadas:
            return [], None
        temporaria = os.path.join(pasta, f"emojis_{uuid.uuid4().hex[:8]}")
        os.makedirs(temporaria, exist_ok=True)
        desenhista = desenhista or desenhar
        saida, feitos = [], {}
        for k, c in enumerate(colocadas):
            chave = (c["emoji"], c["lado"])
            if chave not in feitos:
                png = os.path.join(temporaria, f"e{k:02d}.png")
                feitos[chave] = png if desenhista(c["emoji"], c["lado"], png) else None
            if feitos[chave]:
                saida.append({"png": feitos[chave], "x": c["x"], "y": c["y"],
                              "de": c["de"], "ate": c["ate"], "emoji": c["emoji"]})
        if not saida:
            shutil.rmtree(temporaria, ignore_errors=True)
            log("   ⚠️ Emojis: nenhuma fonte de emoji neste computador; "
                "a legenda sai sem eles.")
            return [], None
        log("   😀 Emojis: " + ", ".join(
            f"{s['emoji']} aos {s['de']:.1f} s" for s in saida).replace(".", ","))
        return saida, temporaria
    except Exception as e:
        log(f"   ⚠️ Emojis: {type(e).__name__}: {e} -- a legenda sai sem eles.")
        return [], None


def grafo(filtro_da_legenda: str, sobreposicoes: list) -> str:
    """O `-filter_complex` da queima: a legenda e, por cima, cada emoji na
    janela dele. A entrada 0 e o video; a k-esima sobreposicao e a entrada k."""
    partes = [f"[0:v]{filtro_da_legenda}[s0]"]
    for k, s in enumerate(sobreposicoes, start=1):
        partes.append(
            f"[s{k - 1}][{k}:v]overlay=x={int(s['x'])}:y={int(s['y'])}:"
            f"enable='between(t,{float(s['de']):.3f},{float(s['ate']):.3f})'[s{k}]")
    return ";".join(partes)
