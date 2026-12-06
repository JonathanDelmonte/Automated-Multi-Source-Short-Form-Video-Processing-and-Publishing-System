"""Tirar os silencios de um corte -- etapa 7.2, o `cuts.removeSilence` do
template (secao 5), que o documento previa desde a Fase 2 e ninguem fazia.

Uma pausa longa entre duas falas vira uma pausa curta: o corte fica mais denso
sem perder palavra. **So sai o que e silencio nas DUAS medidas**: a lacuna entre
duas palavras da transcricao E o trecho em que o audio fica abaixo do limiar
(`silencedetect` do ffmpeg). A transcricao sozinha cortaria um riso, uma musica
ou uma palavra que o whisper nao escreveu; o audio sozinho cortaria a pausa de
quem fala baixo. E o inicio e o fim do corte nunca saem: o respiro antes da
primeira palavra e depois da ultima e o que o `clip_selection` deixou de
proposito.

**A pausa nao some, encolhe.** O `maxGapMs` do template e a pausa mais longa
que fica: uma de 1,4 s com o padrao de 400 ms vira 400 ms, metade de cada lado.
Cortar a pausa inteira faria a fala grudar e soar editada.

**O resultado tem a forma de um recorte do editor de cortes** (`recut`): os
trechos que ficam, no tempo da FONTE, no `recipe` do corte, e o video novo como
`recut_<ts>_<id>_<corte>.mp4`, feito a partir do corte enquadrado -- que fica no
disco intacto, como em todo recorte. E por isso que legenda, troca de estilo,
gancho, o editor e a compilacao (7.8) ja funcionam com ele sem codigo novo: todos
leem o `recipe`. E pelo mesmo motivo os limites sao os do editor: no maximo 12
trechos (`recut.MAX_SEGMENTS`), cada um com pelo menos 0,5 s.

**Um ffmpeg so, cortado por QUADRO.** O recorte do editor codifica cada trecho
num processo e junta copiando; aqui e um grafo `trim`/`atrim` -> `concat`, na
qualidade de sempre do pipeline, com as emendas no quadro exato. Sem alinhar ao
quadro, cada emenda arredondaria a imagem para o quadro mais proximo e o som
nao: com onze emendas, a boca descolaria da voz -- o defeito que o render por
trecho do reenquadramento tinha (`reframe_v2`, 22-set-2026).

Tudo falha aberto: sem palavras, sem silencio que passe nas duas medidas, ou
qualquer erro do ffmpeg, o corte segue como saiu do enquadramento.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
import uuid
from fractions import Fraction
from typing import Optional

#: Os limites do editor de cortes: o resultado tem de poder ser aberto nele.
MAX_TRECHOS = 12
MIN_TRECHO_S = 0.5
#: Uma emenda que tira menos que isto nao vale o pulo na imagem.
MIN_CORTE_S = 0.25
#: Os padroes do template (`template.PADRAO["cuts"]`).
LIMIAR_DB_PADRAO = -35.0
PAUSA_MAX_S_PADRAO = 0.4

#: A variavel que o `/api/process` poe no ambiente do job quando quem pediu
#: marcou "remover silencios" (e que o manifesto de resume guarda).
VARIAVEL_DO_JOB = "REMOVE_SILENCE"

#: O ffmpeg nao tem por que demorar: e uma leitura do audio do corte.
PRAZO_S = 600


# --------------------------------------------------------------------------- #
# O que o job pediu
# --------------------------------------------------------------------------- #

def config_do_job(ambiente=None) -> Optional[dict]:
    """O que tirar neste job, ou None (o padrao: nada).

    Liga pelo pedido do job (`REMOVE_SILENCE=1`, a caixa da criacao e a receita)
    OU pelo template de legenda escolhido (`cuts.removeSilence`). Os numeros vem
    do template quando ha um; senao, os padroes dele.
    """
    ambiente = os.environ if ambiente is None else ambiente
    pedido = str(ambiente.get(VARIAVEL_DO_JOB, "")).strip() == "1"
    cortes = _cortes_do_template(ambiente.get("CAPTION_TEMPLATE_FILE"))
    if not pedido and not cortes.get("removeSilence"):
        return None
    return {"limiar_db": _numero(cortes.get("thresholdDb"), LIMIAR_DB_PADRAO, -90.0, -10.0),
            "pausa_max_s": _numero(cortes.get("maxGapMs"), PAUSA_MAX_S_PADRAO * 1000,
                                   100.0, 3000.0) / 1000.0}


def _cortes_do_template(caminho) -> dict:
    if not caminho:
        return {}
    try:
        with open(caminho, encoding="utf-8") as f:
            spec = json.load(f)
    except (OSError, ValueError):
        return {}
    cortes = spec.get("cuts") if isinstance(spec, dict) else None
    return cortes if isinstance(cortes, dict) else {}


def _numero(valor, padrao, minimo, maximo) -> float:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return float(padrao)
    return float(min(maximo, max(minimo, valor)))


# --------------------------------------------------------------------------- #
# A regra (pura: o CI a exercita sem ffmpeg)
# --------------------------------------------------------------------------- #

def palavras_do_corte(transcript, inicio, fim) -> list[tuple[float, float]]:
    """(inicio, fim) de cada palavra que cai no corte, no tempo da fonte, em
    ordem."""
    saida = []
    for seg in (transcript or {}).get("segments", []) or []:
        for w in seg.get("words", []) or []:
            try:
                s, e = float(w["start"]), float(w["end"])
            except (KeyError, TypeError, ValueError):
                continue
            if e > inicio and s < fim and e >= s:
                saida.append((max(s, inicio), min(e, fim)))
    saida.sort()
    return saida


def ler_silencedetect(texto: str, duracao: Optional[float] = None) -> list[tuple[float, float]]:
    """Os trechos de silencio que o `silencedetect` escreve no stderr.

    Um silencio que comeca e nao termina vai ate o fim do arquivo -- e so entra
    com a `duracao` dele.
    """
    saida, aberto = [], None
    for linha in (texto or "").splitlines():
        m = re.search(r"silence_start:\s*(-?[\d.]+)", linha)
        if m:
            aberto = max(0.0, float(m.group(1)))
            continue
        m = re.search(r"silence_end:\s*(-?[\d.]+)", linha)
        if m and aberto is not None:
            fim = float(m.group(1))
            if fim > aberto:
                saida.append((aberto, fim))
            aberto = None
    if aberto is not None and duracao is not None and duracao > aberto:
        saida.append((aberto, float(duracao)))
    return saida


def cortes(palavras, silencios, inicio, fim, pausa_max_s=PAUSA_MAX_S_PADRAO,
           min_corte_s=MIN_CORTE_S, max_trechos=MAX_TRECHOS,
           min_trecho_s=MIN_TRECHO_S) -> list[tuple[float, float]]:
    """Os pedacos que saem do corte, no tempo da fonte, em ordem.

    Cada um mora numa lacuna ENTRE duas palavras e dentro de um silencio do
    audio, e deixa `pausa_max_s / 2` de silencio de cada lado. So entra o que
    tira pelo menos `min_corte_s`. Com mais que `max_trechos - 1` candidatos,
    ficam os que tiram mais; e um trecho que ficaria com menos de
    `min_trecho_s` (uma palavra solta entre duas pausas) junta com o vizinho,
    abrindo mao da menor das duas emendas.
    """
    metade = max(0.0, float(pausa_max_s)) / 2.0
    candidatos = []
    for (_, fim_a), (ini_b, _) in zip(palavras, palavras[1:]):
        if ini_b - fim_a < pausa_max_s:
            continue
        for s_ini, s_fim in silencios:
            a, b = max(fim_a, s_ini), min(ini_b, s_fim)
            a, b = a + metade, b - metade
            if b - a >= min_corte_s and a > inicio and b < fim:
                candidatos.append((round(a, 3), round(b, 3)))
    candidatos = sorted(set(candidatos))
    # Dois silencios que o detector partiu na mesma lacuna podem se sobrepor
    # depois da folga: fica o maior.
    sem_sobrepor = []
    for c in candidatos:
        if sem_sobrepor and c[0] < sem_sobrepor[-1][1]:
            if c[1] - c[0] > sem_sobrepor[-1][1] - sem_sobrepor[-1][0]:
                sem_sobrepor[-1] = c
            continue
        sem_sobrepor.append(c)

    escolhidos = sorted(sorted(sem_sobrepor, key=lambda c: c[0] - c[1])[:max(0, max_trechos - 1)])
    while escolhidos:
        curto = _trecho_curto(inicio, fim, escolhidos, min_trecho_s)
        if curto is None:
            break
        # O trecho `curto` fica entre a emenda curto-1 e a emenda curto: some a
        # menor das duas que existem.
        vizinhas = [i for i in (curto - 1, curto) if 0 <= i < len(escolhidos)]
        menor = min(vizinhas, key=lambda i: escolhidos[i][1] - escolhidos[i][0])
        escolhidos.pop(menor)
    return escolhidos


def _trecho_curto(inicio, fim, emendas, min_trecho_s) -> Optional[int]:
    for i, t in enumerate(trechos(inicio, fim, emendas)):
        if t["end"] - t["start"] < min_trecho_s - 1e-9:
            return i
    return None


def trechos(inicio, fim, emendas) -> list[dict]:
    """O que fica: o corte inteiro menos as `emendas`, no tempo da fonte."""
    saida, cursor = [], float(inicio)
    for a, b in emendas:
        saida.append({"start": round(cursor, 3), "end": round(a, 3)})
        cursor = float(b)
    saida.append({"start": round(cursor, 3), "end": round(float(fim), 3)})
    return saida


def no_quadro(trechos_da_fonte, inicio, fps) -> list[tuple[int, int]]:
    """Cada trecho em QUADROS do arquivo do corte (que comeca em `inicio`),
    [primeiro, ultimo+1). E o que deixa imagem e som cortados no mesmo lugar."""
    saida = []
    for t in trechos_da_fonte:
        q0 = int(round((t["start"] - inicio) * fps))
        q1 = int(round((t["end"] - inicio) * fps))
        if q1 > q0:
            saida.append((q0, q1))
    return saida


def grafo(quadros, fps) -> str:
    """O `-filter_complex`: cada trecho cortado por quadro (imagem) e pelo mesmo
    instante (som), com o relogio zerado, e os dois em ordem num `concat`."""
    partes, entradas = [], []
    for i, (q0, q1) in enumerate(quadros):
        t0, t1 = q0 / fps, q1 / fps
        partes.append(f"[0:v]trim=start_frame={q0}:end_frame={q1},setpts=PTS-STARTPTS[v{i}]")
        partes.append(f"[0:a]atrim=start={t0:.6f}:end={t1:.6f},asetpts=PTS-STARTPTS[a{i}]")
        entradas.append(f"[v{i}][a{i}]")
    partes.append(f"{''.join(entradas)}concat=n={len(quadros)}:v=1:a=1[v][a]")
    return ";".join(partes)


def trechos_no_quadro(quadros, inicio, fps) -> list[dict]:
    """Os trechos de volta no tempo da fonte, agora no quadro exato -- e o que
    vai para o `recipe` (e para a legenda, que tem de bater com a imagem)."""
    return [{"start": round(inicio + q0 / fps, 3), "end": round(inicio + q1 / fps, 3)}
            for q0, q1 in quadros]


def relativos(trechos_da_fonte, inicio) -> list[dict]:
    """Os trechos no tempo do ARQUIVO do corte: o que o `layout_ranges.remap`
    recebe."""
    return [{"start": round(t["start"] - inicio, 3), "end": round(t["end"] - inicio, 3)}
            for t in trechos_da_fonte]


# --------------------------------------------------------------------------- #
# O ffmpeg
# --------------------------------------------------------------------------- #

def detectar(caminho, limiar_db, min_s, duracao=None) -> list[tuple[float, float]]:
    """Os silencios do audio do arquivo, no tempo dele. Erro vira lista vazia:
    sem medida, nada sai."""
    comando = ["ffmpeg", "-hide_banner", "-nostats", "-i", caminho, "-map", "0:a:0",
               "-af", f"silencedetect=noise={limiar_db:g}dB:d={min_s:g}", "-f", "null", "-"]
    try:
        r = subprocess.run(comando, capture_output=True, timeout=PRAZO_S)
    except (OSError, subprocess.TimeoutExpired):
        return []
    if r.returncode != 0:
        return []
    return ler_silencedetect(r.stderr.decode("utf-8", "replace"), duracao)


#: As taxas NTSC, que o `ffmpeg -i` escreve arredondadas ("29.97 fps"): o
#: arredondado viraria 2997/100, e a taxa de verdade e 30000/1001.
_NTSC = (Fraction(24000, 1001), Fraction(30000, 1001), Fraction(60000, 1001))


def ler_taxa(texto: str) -> Optional[str]:
    """A taxa de quadros do primeiro video, exata, do que o `ffmpeg -i` escreve
    ("..., 30 fps, 30 tbr, ..."). So o ffmpeg: o ffprobe nem sempre vem junto
    (o `compilacao.sondar` pelo mesmo motivo)."""
    for linha in (texto or "").splitlines():
        if not re.search(r"Stream #\S+.*?: Video:", linha):
            continue
        achou = re.search(r"(\d+(?:\.\d+)?)\s*fps", linha)
        if not achou:
            return None
        valor = float(achou.group(1))
        if valor <= 0:
            return None
        q = next((n for n in _NTSC if abs(float(n) - valor) < 0.01),
                 Fraction(valor).limit_denominator(1001))
        return f"{q.numerator}/{q.denominator}"
    return None


def taxa_do_arquivo(caminho) -> Optional[str]:
    """A taxa de quadros do video, exata (`30000/1001`), ou None."""
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-i", caminho],
                           capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return ler_taxa(r.stderr.decode("utf-8", "replace"))


def comando(entrada, quadros, fps, taxa, saida) -> list[str]:
    from ffmpeg_utils import METADATA_SCRUB, QUALITY, video_encode_args

    return ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", entrada,
            "-filter_complex", grafo(quadros, fps), "-map", "[v]", "-map", "[a]",
            *video_encode_args(QUALITY), "-r", taxa,
            # O som do corte ja foi normalizado no corte da fonte: aqui ele so
            # e cortado e emendado, sem um segundo `loudnorm`.
            "-c:a", "aac",
            *METADATA_SCRUB, "-movflags", "+faststart", saida]


def tirar(caminho, transcript, inicio, fim, config, log=print) -> Optional[dict]:
    """Tira os silencios do corte em `caminho` (o arquivo enquadrado, que
    comeca em `inicio` da fonte). Devolve o que fez -- o arquivo novo, os
    trechos no tempo da fonte e as contas -- ou None, e o corte segue como
    esta."""
    try:
        inicio, fim = float(inicio), float(fim)
        palavras = palavras_do_corte(transcript, inicio, fim)
        if len(palavras) < 2:
            return None
        pausa = config["pausa_max_s"]
        silencios = [(inicio + a, inicio + b) for a, b in
                     detectar(caminho, config["limiar_db"], pausa, fim - inicio)]
        emendas = cortes(palavras, silencios, inicio, fim, pausa)
        if not emendas:
            log("   🤫 Silêncios: nenhuma pausa longa para tirar.")
            return None
        taxa = taxa_do_arquivo(caminho)
        if not taxa:
            return None
        fps = float(Fraction(taxa))
        quadros = no_quadro(trechos(inicio, fim, emendas), inicio, fps)
        if len(quadros) < 2:
            return None
        pasta, nome = os.path.split(caminho)
        saida = os.path.join(pasta, f"recut_{int(time.time())}_{uuid.uuid4().hex[:6]}_{nome}")
        r = subprocess.run(comando(caminho, quadros, fps, taxa, saida),
                           capture_output=True, timeout=PRAZO_S * 3)
        if r.returncode != 0 or not os.path.exists(saida):
            fim_do_erro = r.stderr.decode("utf-8", "replace").strip()[-300:]
            log(f"   ⚠️ Silêncios: o ffmpeg falhou ({fim_do_erro}); o corte segue com eles.")
            if os.path.exists(saida):
                os.remove(saida)
            return None
        fica = trechos_no_quadro(quadros, inicio, fps)
        import layout_ranges

        layout_ranges.write(saida, [
            (r_["start"], r_["end"], r_["layout"]) for r_ in
            layout_ranges.remap(layout_ranges.read(caminho), relativos(fica, inicio))])
        antes = fim - inicio
        depois = round(sum(t["end"] - t["start"] for t in fica), 3)
        log(f"   🤫 Silêncios: {len(emendas)} pausa(s) encurtada(s), "
            f"{antes - depois:.1f} s a menos ({antes:.1f} s -> {depois:.1f} s).")
        return {"arquivo": saida, "trechos": fica, "quadros": quadros,
                "pausas": len(emendas), "antes_s": round(antes, 3), "depois_s": depois}
    except Exception as e:  # nunca custa o corte
        log(f"   ⚠️ Silêncios: {type(e).__name__}: {e}; o corte segue com eles.")
        return None
