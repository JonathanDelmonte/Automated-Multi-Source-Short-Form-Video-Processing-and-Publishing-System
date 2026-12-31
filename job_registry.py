"""O pipeline escrevendo no banco: `sources`, `jobs` e `clips` (Fase 3, bloco 3.3).

Ate aqui o schema da secao 7 existia e so `templates` era escrita por um
caminho do pipeline. Este modulo fecha a pendencia registrada no fim da Fase 1
-- e nao e arrumacao: `publications` tem **FK composta para `clips`**, entao
sem linha de corte no banco nao ha publicacao a gravar, e a Fase 3 inteira
ficaria sem memoria.

**Tudo aqui falha aberto, sem excecao.** O banco e o registro do pipeline, nao
um participante dele: um SQLite corrompido, um Postgres fora do ar ou um schema
desatualizado nao podem derrubar um job que produziria cortes. Mesma postura do
`db_seed.seed()` no lifespan, e pelo mesmo motivo -- o pipeline funciona sem
banco, e sempre funcionou. Cada funcao devolve `None`/`False` e imprime uma
linha; nenhuma levanta.

**O indice de palavra e derivado, e a secao 2 previa o contrario.** Ela desenhou
o LLM devolvendo contagem de item em lista ("LLM erra aritmetica de tempo; nao
erra contagem de item em lista"), e o pipeline herdado pede segundos. A
derivacao a partir da transcricao e exata e devolve a coluna ao seu
significado; o unico caso sem resposta e o video sem fala, onde nao ha palavra
nenhuma -- e por isso as colunas sao anulaveis desde a migracao `4a7e1c30d8b2`.
Os segundos exatos, que sao a saida real do modelo, ficam no `rubric_json`.
"""
from __future__ import annotations

import os
from typing import Optional

import db
import db_models

#: `PIPELINE_STAGES` do `app.py` nomeia os estagios com o numero da secao 4
#: (`01_ingest`); `db_models.STAGES` usa o nome curto da secao 7. Sao as duas
#: metades da mesma lista e a traducao mora aqui, com um teste de paridade que
#: quebra se um marcador novo aparecer sem destino.
#:
#: `05_06_render` cai em `reframe` porque o pipeline emite UM marcador para os
#: estagios 05 (cortar) e 06 (reenquadrar) juntos -- eles rodam na mesma funcao.
ESTAGIO_DO_MARCADOR = {
    "01_ingest": "ingest",
    "02_probe": "probe",
    "03_transcribe": "transcribe",
    "04_detect": "detect",
    "05_06_render": "reframe",
    # O video criado por IA (7.7): escrever o roteiro e a escolha do que dizer,
    # como a deteccao; a legenda passa pelo whisper; o resto e compor.
    "c1_roteiro": "detect",
    "c2_imagens": "compose",
    "c3_voz": "compose",
    "c4_legenda": "transcribe",
    "c5_montagem": "compose",
    # A compilacao dos cortes (7.8): separar os trechos e ler as fontes; a
    # legenda vem da transcricao dos projetos; o resto e compor.
    "k1_trechos": "ingest",
    "k2_legenda": "transcribe",
    "k3_montagem": "compose",
}


def _avisar(erro: Exception, o_que: str) -> None:
    print(f"⚠️  Banco ({o_que}): {erro}")


# --------------------------------------------------------------------------- #
# Derivacao do indice de palavra
# --------------------------------------------------------------------------- #

def palavras_do_transcript(transcript) -> list:
    """A lista plana de palavras da transcricao, ou vazia.

    A transcricao do pipeline e `{"language": ..., "segments": [...]}` e cada
    segmento traz `words` com `{'word','start','end'}`. Um video mudo chega
    aqui como `{"language": "none", "segments": []}`, que e o caso em que a
    faixa de palavras nao existe.
    """
    if not isinstance(transcript, dict):
        return []
    palavras = []
    for segmento in transcript.get("segments") or []:
        if not isinstance(segmento, dict):
            continue
        for palavra in segmento.get("words") or []:
            if isinstance(palavra, dict) and "start" in palavra and "end" in palavra:
                palavras.append(palavra)
    return palavras


def faixa_de_palavras(palavras: list, inicio_s: float, fim_s: float):
    """`(start_word_idx, end_word_idx)` para um corte em segundos, ou
    `(None, None)`.

    **Fim exclusivo**, como fatia de lista: `palavras[inicio:fim]` e o texto do
    corte. Nao e detalhe -- o CHECK da tabela exige `end > start`, e com fim
    inclusivo um corte de uma palavra so teria `end == start` e seria recusado.

    Uma palavra entra se ela **encosta** no intervalo, e nao se esta contida
    nele: o corte e feito em segundos e quase nunca cai na fronteira exata de
    uma palavra, entao exigir contencao cortaria a primeira e a ultima de todo
    corte.
    """
    if not palavras:
        return None, None
    try:
        inicio_s = float(inicio_s)
        fim_s = float(fim_s)
    except (TypeError, ValueError):
        return None, None

    primeiro = None
    ultimo = None
    for i, palavra in enumerate(palavras):
        try:
            p_inicio = float(palavra["start"])
            p_fim = float(palavra["end"])
        except (TypeError, ValueError, KeyError):
            continue
        if p_fim <= inicio_s or p_inicio >= fim_s:
            continue
        if primeiro is None:
            primeiro = i
        ultimo = i
    if primeiro is None:
        # Corte num trecho sem fala de um video que fala em outros trechos.
        return None, None
    return primeiro, ultimo + 1


def _score(clip: dict):
    """O `predicted_score` do modelo, preso em 0..100.

    Preso, e nao validado: o CHECK da coluna recusa fora da faixa, e um modelo
    que devolveu 120 derrubaria a gravacao dos OUTROS cortes do mesmo job.
    Melhor um numero no teto que um job sem registro nenhum.
    """
    bruto = clip.get("predicted_score")
    if bruto is None:
        return None
    try:
        return max(0.0, min(100.0, float(bruto)))
    except (TypeError, ValueError):
        return None


def _rubrica(clip: dict, visual: bool, indice: int = 0) -> dict:
    """Tudo o que se sabe do corte e que a secao 7 nao deu coluna.

    Os **segundos exatos** entram aqui. A secao 7 nao tem coluna de tempo por
    decisao (a secao 2 escolheu indice de palavra), e inventar uma seria
    desfazer essa escolha por conveniencia -- mas `start`/`end` sao literalmente
    a saida do modelo sobre este corte, que e o que `rubric_json` guarda. Sem
    eles, o corte exato que gerou o arquivo so existiria no arquivo.

    `clip_index` e a posicao do corte no job -- o "Clip 3" do painel, do nome do
    arquivo e da URL. Sem ele, ligar uma linha de `clips` ao corte que a pessoa
    esta vendo dependeria de ordenar por `created_at` e contar, que funciona
    ate dois inserts caírem no mesmo microssegundo. Uma publicacao apontando
    para o corte errado e o tipo de erro que so se descobre depois de publicado.
    """
    rubrica = {"visual": visual, "clip_index": int(indice)}
    for origem, destino in (("start", "start_s"), ("end", "end_s")):
        try:
            rubrica[destino] = round(float(clip.get(origem)), 3)
        except (TypeError, ValueError):
            pass
    for campo in ("source_window_id", "viral_hook_text",
                  "video_title_for_youtube_short"):
        valor = clip.get(campo)
        if valor:
            rubrica[campo] = valor
    return rubrica


# --------------------------------------------------------------------------- #
# Escrita
# --------------------------------------------------------------------------- #

async def registrar_fonte(adapter: str, entrada: str,
                          duration_ms: Optional[int] = None,
                          storage_key: Optional[str] = None) -> Optional[str]:
    """Cria a linha de `sources` e devolve o id, ou None se nao deu."""
    try:
        async with db.tenant() as t:
            fonte = t.add(db_models.Source(
                adapter=adapter, input=entrada,
                duration_ms=duration_ms if duration_ms and duration_ms > 0 else None,
                storage_key=storage_key))
            await t.commit()
            return fonte.id
    except Exception as e:
        _avisar(e, f"registrar fonte {adapter}")
        return None


async def registrar_licenca(source_id: Optional[str], origem: Optional[dict]) -> bool:
    """A origem e a licenca da fonte (etapa 7.5), numa linha de
    `source_licenses`. Falha aberto como o resto: a pasta do projeto guarda a
    mesma origem (`.origem.json`), e e dali que o credito sai."""
    if not source_id or not origem:
        return False
    try:
        from datetime import datetime as _dt, timezone as _tz

        import licencas

        limpa = licencas.limpar_origem(origem)
        publicado = licencas._data(limpa.get("published_at"))
        async with db.tenant() as t:
            t.add(db_models.SourceLicense(
                source_id=source_id, key=limpa.get("key"),
                license=limpa["license"], license_text=limpa.get("license_text"),
                title=(limpa.get("title") or "")[:300] or None,
                author=(limpa.get("author") or "")[:200] or None,
                author_url=limpa.get("author_url"), url=limpa.get("url"),
                published_at=(_dt(publicado.year, publicado.month, publicado.day,
                                  tzinfo=_tz.utc) if publicado else None),
                declared_by=limpa["declared_by"]))
            await t.commit()
            return True
    except Exception as e:
        _avisar(e, f"registrar a licenca da fonte {source_id}")
        return False


async def no_banco(job_id: str) -> Optional[dict]:
    """`{"status", "cortes": quantos}` do projeto, ou None se o banco nao o
    conhece. **Levanta se o banco nao responde**, ao contrario do resto do modulo:
    quem pergunta (7.12) registraria de novo o que so nao conseguiu ler."""
    from sqlalchemy import func as _func, select as _select
    async with db.tenant() as t:
        job = await t.get(db_models.Job, job_id)
        if job is None:
            return None
        cortes = (await t.session.execute(
            _select(_func.count()).select_from(db_models.Clip)
            .where(db_models.Clip.tenant_id == t.tenant_id)
            .where(db_models.Clip.job_id == job_id))).scalar()
        return {"status": job.status, "cortes": int(cortes or 0)}


async def registrar_job(job_id: str, source_id: str) -> bool:
    """Cria a linha de `jobs` com o **mesmo id do pipeline**.

    `db_models.new_id` ja previa isto: o `job_id` que o `app.py` gera e um
    uuid4, entao a tabela aceita sem conversao e o id do painel, o da pasta em
    disco e o do banco sao o mesmo. Um id proprio aqui obrigaria a manter um
    mapa e a traduzir em todo lugar que junta as duas metades.
    """
    if not source_id:
        return False
    try:
        async with db.tenant() as t:
            t.add(db_models.Job(id=job_id, source_id=source_id,
                                stage="ingest", status="queued"))
            await t.commit()
            return True
    except Exception as e:
        _avisar(e, f"registrar job {job_id}")
        return False


async def marcar_job(job_id: str, *, status: Optional[str] = None,
                     marcador: Optional[str] = None,
                     error: Optional[str] = None,
                     timings: Optional[dict] = None) -> bool:
    """Atualiza a linha do job. Um job que nunca foi gravado nao e erro."""
    estagio = ESTAGIO_DO_MARCADOR.get(marcador or "")
    try:
        async with db.tenant() as t:
            job = await t.get(db_models.Job, job_id)
            if job is None:
                return False
            if status:
                job.status = status
            if estagio:
                job.stage = estagio
            if error is not None:
                # A coluna e Text, mas um traceback inteiro num campo de erro e
                # log no lugar errado -- o log do job ja tem tudo.
                job.error = error[:2000]
            if timings is not None:
                job.timings_json = timings
            if status in ("completed", "failed"):
                job.finished_at = db_models._now()
            await t.commit()
            return True
    except Exception as e:
        _avisar(e, f"atualizar job {job_id}")
        return False


async def registrar_clipes(job_id: str, shorts: list, transcript=None,
                           arquivos: Optional[dict] = None) -> int:
    """Grava os cortes de um job e devolve quantos entraram.

    `arquivos` mapeia indice -> nome do arquivo renderizado, que vira
    `render_key`. Vem de fora porque quem sabe qual e a versao ATUAL de um
    corte (limpo, com legenda, recortado) e o `app.py`.

    Idempotente por job: se ja ha corte gravado para este job, nao grava de
    novo. Um job retomado depois de um redeploy roda o fim do pipeline outra
    vez, e sem isto o mesmo corte apareceria duas vezes no banco -- e
    `publications` tem unicidade por corte, nao por conteudo.

    **O indice de cada corte vem dele (`clip_index`), e nao da posicao na
    lista** (7.6). A lista que chega aqui e a dos cortes que renderizaram: com
    o terceiro de cinco falhando, o quarto era gravado como "corte 3" -- e a
    publicacao do corte 3 subia o arquivo do 4. Numa serie, isso e a Parte 4
    indo ao ar com o titulo da Parte 3.
    """
    if not shorts:
        return 0
    palavras = palavras_do_transcript(transcript)
    arquivos = arquivos or {}
    try:
        async with db.tenant() as t:
            job = await t.get(db_models.Job, job_id)
            if job is None:
                return 0
            ja_tem = await t.all(db_models.Clip,
                                 db_models.Clip.job_id == job_id)
            if ja_tem:
                return 0
            gravados = 0
            for i, clip in enumerate(shorts):
                if not isinstance(clip, dict):
                    continue
                inicio, fim = faixa_de_palavras(palavras, clip.get("start"),
                                                clip.get("end"))
                t.add(db_models.Clip(
                    job_id=job_id,
                    start_word_idx=inicio, end_word_idx=fim,
                    score=_score(clip),
                    rubric_json=_rubrica(clip, visual=not palavras,
                                         indice=indice_do_corte(clip, i)),
                    render_key=arquivos.get(i)))
                gravados += 1
            await t.commit()
            return gravados
    except Exception as e:
        _avisar(e, f"registrar cortes de {job_id}")
        return 0


def indice_do_corte(clip: dict, posicao: int) -> int:
    """O indice do corte no metadata: o `clip_index` que o `app.py` pendura em
    cada corte do resultado, ou a posicao, quando a lista e a do metadata
    inteira (um job recuperado do disco)."""
    indice = clip.get("clip_index") if isinstance(clip, dict) else None
    if isinstance(indice, int) and not isinstance(indice, bool) and indice >= 0:
        return indice
    return int(posicao)


async def registrar_serie(job_id: str, serie: Optional[dict], shorts: list) -> int:
    """Grava a serie em partes (7.6) e qual corte e qual parte; devolve
    quantas partes entraram.

    Roda depois de `registrar_clipes`, no fim do job, e so liga as partes que
    tem corte no banco -- a que nao renderizou nao vira linha, e sem linha nao
    ha como agenda-la: o buraco fica visivel no projeto, e nao escondido na
    agenda. Idempotente: a serie e as partes ja gravadas ficam como estao.
    """
    if not isinstance(serie, dict) or not serie.get("id") or not shorts:
        return 0
    try:
        async with db.tenant() as t:
            if await t.get(db_models.Job, job_id) is None:
                return 0
            if await t.get(db_models.Series, serie["id"]) is None:
                t.add(db_models.Series(
                    id=serie["id"], job_id=job_id,
                    name=(str(serie.get("nome") or "").strip() or "Série")[:200],
                    language=serie.get("idioma") or None,
                    part_seconds=float(serie.get("duracao_parte_s") or 60),
                    total_parts=max(1, int(serie.get("partes") or len(shorts)))))
                await t.flush()
            cortes = await t.all(db_models.Clip, db_models.Clip.job_id == job_id)
            por_indice = {int((c.rubric_json or {}).get("clip_index") or 0): c
                          for c in cortes}
            ja = {p.clip_id for p in await t.all(
                db_models.SeriesPart, db_models.SeriesPart.series_id == serie["id"])}
            gravadas = 0
            for i, clip in enumerate(shorts):
                if not isinstance(clip, dict):
                    continue
                parte = (clip.get("serie") or {}).get("parte")
                corte = por_indice.get(indice_do_corte(clip, i))
                if not parte or corte is None or corte.id in ja:
                    continue
                t.add(db_models.SeriesPart(series_id=serie["id"], clip_id=corte.id,
                                           part=int(parte)))
                gravadas += 1
            await t.commit()
            return gravadas
    except Exception as e:
        _avisar(e, f"registrar a serie de {job_id}")
        return 0


async def apagar_job(job_id: str) -> bool:
    """Apaga o registro de um projeto que a pessoa apagou: job, cortes e fonte.

    Os cortes saem pelo ON DELETE CASCADE da FK composta (no SQLite, so com o
    `PRAGMA foreign_keys=ON` que o `db.py` liga por engine), e a fonte sai junto
    quando nenhum outro job a usa. Devolve True quando apagou.

    **Um corte ja PUBLICADO segura o registro inteiro.** O video dele esta na
    plataforma, e `publications` e `metrics` sao o historico que a calibracao da
    Fase 5 le -- a tabela que a secao 7 chama de "a mais valiosa do projeto". O
    cascade levaria as duas junto. Apagar o projeto tira os ARQUIVOS do disco
    sempre; o registro do que ja foi ao ar fica.
    """
    try:
        async with db.tenant() as t:
            job = await t.get(db_models.Job, job_id)
            if job is None:
                return False
            ids = [c.id for c in await t.all(db_models.Clip,
                                             db_models.Clip.job_id == job_id)]
            if ids and await t.all(db_models.Publication,
                                   db_models.Publication.clip_id.in_(ids)):
                print(f"   ℹ️  Projeto {job_id}: tem corte publicado, entao o "
                      f"registro fica no banco (os arquivos saem do disco).")
                return False
            fonte_id = job.source_id
            await t.session.delete(job)
            await t.flush()
            if fonte_id and not await t.all(db_models.Job,
                                            db_models.Job.source_id == fonte_id):
                fonte = await t.get(db_models.Source, fonte_id)
                if fonte is not None:
                    await t.session.delete(fonte)
            await t.commit()
            return True
    except Exception as e:
        _avisar(e, f"apagar job {job_id}")
        return False


def adapter_de(url: Optional[str], caminho: Optional[str] = None) -> str:
    """O id de adapter para a coluna `sources.adapter`.

    Import tardio do `sources` pelo mesmo motivo de sempre: manter este modulo
    leve. Uma URL que nenhum adapter reconhece cai em `direct`, que e o que o
    `DirectUrlAdapter` faria -- recusar aqui transformaria um registro
    impossivel numa fonte nao gravada.
    """
    if not url:
        return "upload"
    try:
        import sources
        return sources.resolve(url).id
    except Exception:
        return "direct"


async def clipe_do_job(job_id: str, indice: int):
    """A linha de `clips` do corte numero `indice` deste job, ou None.

    Procura por `rubric_json.clip_index` em vez de contar por `created_at`:
    uma publicacao apontando para o corte errado nao da erro nenhum, so publica
    o video errado.
    """
    try:
        async with db.tenant() as t:
            cortes = await t.all(db_models.Clip,
                                 db_models.Clip.job_id == job_id)
            for corte in cortes:
                if (corte.rubric_json or {}).get("clip_index") == int(indice):
                    return corte
            return None
    except Exception as e:
        _avisar(e, f"achar corte {indice} de {job_id}")
        return None


async def atualizar_render_key(clip_id: str, render_key: str) -> bool:
    """Aponta a linha do corte para o arquivo ATUAL.

    O `render_key` foi gravado no fim do job; desde entao o corte pode ter
    ganhado legenda ou sido recortado, e e o arquivo novo que vai ser
    publicado. Atualizar no momento de publicar deixa a linha descrevendo o que
    foi ao ar, e nao o que existia quando o job acabou.
    """
    if not render_key:
        return False
    try:
        async with db.tenant() as t:
            corte = await t.get(db_models.Clip, clip_id)
            if corte is None:
                return False
            corte.render_key = render_key
            await t.commit()
            return True
    except Exception as e:
        _avisar(e, f"atualizar render_key de {clip_id}")
        return False
