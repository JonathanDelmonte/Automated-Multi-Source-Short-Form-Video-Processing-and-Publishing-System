import os
import asr_residente
import job_metrics
import job_registry
import llm_backend
import llm_cascade
import versao_do_motor
import atualizar_motor
import sources
import publishers
import publish_queue
import links_de_post
import canais
import auth
import scheduler
import fuso as fuso_de_quem_usa
import avisos
import licencas
import receitas
import automacao
import metrics_collector
import metricas_tiktok
import metricas_instagram
import timings_report
import calibracao
import analises
import saude
import series
import silencios
import progresso
import emojis
import playlists_youtube
import estilos
import midia_ia
import criacoes
import adb_cliente
import capitulos
import compilacao
import frota
import frota_aparelho
import frota_registro
import plataformas
import traducao
import template as template_doc
import copias
import copias_fora
import db
import db_acerto
import db_models
import db_seed
import re
import sys
import uuid
import base64
import subprocess
import threading
import json
import shutil
import glob
import hashlib
import hmac
import time
import zipfile
import math
import itertools
import functools
import asyncio
import signal
import socket
import contextlib
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv
from typing import Any, Dict, Optional, List
from contextlib import asynccontextmanager
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request, Header, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse, Response
from starlette.background import BackgroundTask
from pydantic import BaseModel
import recut
import layout_ranges
import chaves_ia
import aplicativos
import conexoes
import vault

load_dotenv()

# A copia de seguranca que a pessoa mandou voltar (7.12) entra AQUI, antes de
# qualquer coisa ler o DATA_DIR: as chaves (logo abaixo), a senha das sessoes e o
# banco sao lidos uma vez so, e trocar um arquivo que o motor ja abriu e o que o
# Windows recusa. Sem nada preparado, e um `isdir` e pronto. O MCP por stdio roda
# esta mesma app ao lado do motor, e nao mexe nisto.
if not os.environ.get("CORTES_SEM_BACKUP"):
    copias.aplicar_pendente(
        db.data_dir(), db_acerto.caminho_do_banco(db.database_url()),
        # O que esta maquina ja tem pelo `.env` nao vem da copia: colado no
        # `chaves.json`, passaria por cima do `.env` para sempre.
        dispensar={
            "chaves.json": {v for v in chaves_ia.VARIAVEIS
                            if (os.environ.get(v) or "").strip()},
            "aplicativos.json": {p for p, campos in aplicativos.PLATAFORMAS.items()
                                 if all((os.environ.get(v) or "").strip()
                                        for v in campos.values())}})

# As chaves de IA coladas nas Configuracoes do site, por cima das do .env (ver
# chaves_ia.py). Logo depois do .env, antes de qualquer outra coisa ler o
# ambiente: a cascata, o `resolve_gemini` e o `main.py` de cada job as veem
# pelo `os.environ`, sem saber de onde vieram.
CHAVES = chaves_ia.Chaves((os.environ.get("DATA_DIR") or "").strip() or "data")

# O cadastro de aplicativo de cada pessoa (o Client ID do Google dela), colado
# nas Configuracoes -- ver aplicativos.py. E os consentimentos em andamento do
# "Conectar YouTube" (conexoes.py), em memoria de proposito.
APLICATIVOS = aplicativos.Aplicativos((os.environ.get("DATA_DIR") or "").strip() or "data")
PEDIDOS_DE_CONEXAO = conexoes.Pedidos()

# Constants
# Relativas por padrao, como sempre foram (no Docker, dentro de /app). O
# ajudante do Windows (Fase 6.2) aponta as duas para fora da pasta do codigo:
# a atualizacao sozinha troca o codigo inteiro, e os projetos nao podem ir junto.
UPLOAD_DIR = (os.environ.get("UPLOAD_DIR") or "").strip() or "uploads"
OUTPUT_DIR = (os.environ.get("OUTPUT_DIR") or "").strip() or "output"
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

# Configuration
# Default to 1 if not set, but user can set higher for powerful servers
MAX_CONCURRENT_JOBS = int(os.environ.get("MAX_CONCURRENT_JOBS", "5"))
# Teto de um upload. O §4 do Plano Tecnico mira 10GB, e o caminho de escrita ja
# aguenta: o upload e gravado em disco em pedacos de 1MB desde o upstream,
# nunca carregado em memoria -- entao o que limitava era este numero, nao a
# arquitetura.
#
# Configuravel porque disco e a restricao de verdade agora, e ela e da maquina:
# um arquivo de 10GB convive com `UPLOADS_MAX_GB` (15) e com o que o job
# escreve em `output/` sob `OUTPUT_MAX_GB` (25). Quem tiver menos disco baixa o
# teto; quem tiver mais, sobe.
MAX_FILE_SIZE_MB = int(os.environ.get("MAX_FILE_SIZE_MB", "10240"))  # 10GB

# Ceiling for the working directory once it lives on a persistent volume: the
# age-based sweep alone can't stop a burst of long videos from filling the disk.
# 0 disables the cap.
#
# Neste fork o padrao e 0, e nao 25 (22-set-2026). O teto apagava os projetos
# mais antigos, e a justificativa do upstream era que eles ja estavam
# arquivados no R2 e voltavam sob demanda -- "so custa um re-download". O R2
# saiu com o `cloud/` (ADR-001): aqui `output/` e a pasta do repositorio no
# disco de quem usa (bind mount do compose), e apagar dali e perder o trabalho.
# Quem quiser o teto de volta poe o numero no `.env`.
OUTPUT_MAX_GB = int(os.environ.get("OUTPUT_MAX_GB", "0"))
# Same idea for source uploads, which are the biggest single files on disk.
UPLOADS_MAX_GB = int(os.environ.get("UPLOADS_MAX_GB", "15"))
# Pre-flight quality gate: warn before processing a YouTube source below this
# height (0 disables). Only applies to URLs; uploads are whatever the user gave.
QUALITY_GATE_MIN_HEIGHT = int(os.environ.get("QUALITY_GATE_MIN_HEIGHT", "720"))
# Reject sources shorter than this before starting (0 disables). A 24s YouTube
# Short cannot yield 15-60s clips: Gemini returns nothing, the job burns
# managed minutes and dies with "no usable clips" (prod 20-ago: 3 of 5 recent
# failures were exactly this, one user retrying the same 24s video).
MIN_SOURCE_SECONDS = int(os.environ.get("MIN_SOURCE_SECONDS", "45"))
QUALITY_PROBE_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "quality_probe.py")
DISABLE_YOUTUBE_URL = os.environ.get("DISABLE_YOUTUBE_URL", "false").lower() in ("1", "true", "yes")

# Every log line in this module is emoji-prefixed, and a Windows console is
# cp1252 by default. _recover_jobs_from_disk() prints one during startup, so
# without this the server dies before it ever listens:
#
#   UnicodeEncodeError: 'charmap' codec can't encode characters in position 0-1
#   ERROR:    Application startup failed. Exiting.
#
# subtitles._configure_stdio solved this for the transcription path; the server
# needs it too, and needs it before the first print.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

# ---- Cloud billing (paid / managed-keys) integration --------------------------
# All paid-mode code lives in the optional `cloud/` package and is imported ONLY
# when BILLING_ENABLED is set. With the flag off, the app behaves exactly as the
# self-hosted BYOK app does today (no extra dependencies required).
BILLING_ENABLED = os.environ.get("BILLING_ENABLED", "").lower() in ("1", "true", "yes")

# Job/file retention (issue #46). Self-host defaults to 24h: the 1h sweep kept
# deleting finished projects under users who never touched their env, and the
# OUTPUT_MAX_GB / UPLOADS_MAX_GB caps below already bound the disk. Cloud keeps
# the tight default because clips are archived to R2 as soon as a job finishes.
#
# Neste fork o self-host nasce com 0, que quer dizer NUNCA (22-set-2026). As 24h
# do upstream ainda apagavam o projeto de ontem de quem nao mexeu no `.env` --
# o mesmo defeito da issue #46, so que um dia depois. Os cortes sao o trabalho
# da pessoa, no disco dela; quem apaga e ela, pela aba Projetos. Um numero no
# `.env` religa a varredura por idade.
JOB_RETENTION_SECONDS = int(
    os.environ.get("JOB_RETENTION_SECONDS", "3600" if BILLING_ENABLED else "0")
)
# The retained download of a URL job (--keep-original) is the one artifact that
# is a full copy of someone else's video rather than something we made, so it
# can be aged out ahead of the clips it produced. Defaults to the job clock,
# i.e. no change: dropping it earlier costs the clip editor, whose rerender,
# reframe, scenes and EDL endpoints all read that file and answer 409 once it
# is gone. Lower it only if you would rather lose in-session re-edits than
# keep the original around. Uploads are deliberately untouched: that file is
# the user's own content, which they attested to owning.
SOURCE_RETENTION_SECONDS = int(
    os.environ.get("SOURCE_RETENTION_SECONDS", str(JOB_RETENTION_SECONDS))
)
# Force full pipeline logs to the client even under billing (local debugging).
DEBUG_LOGS = os.environ.get("DEBUG_LOGS", "").lower() in ("1", "true", "yes")

if BILLING_ENABLED:
    # O modulo cloud/ foi removido deste fork (ver docs/DECISOES.md, ADR-001):
    # estava sob OpenShorts Commercial License, que proibe oferecer o software
    # a terceiros como servico hospedado pago. Este projeto preve essa virada,
    # entao o carve-out foi retirado em vez de arrastado adiante. Falhar aqui
    # com mensagem clara e melhor que um ImportError cru tres stack frames
    # abaixo, e evita que a decisao seja desfeita por uma variavel de ambiente.
    raise RuntimeError(
        "BILLING_ENABLED esta ligado, mas o modulo cloud/ nao existe neste "
        "fork -- foi removido por decisao de licenca (ADR-001). Rode em modo "
        "self-host (BILLING_ENABLED vazio), que e o padrao. A camada de "
        "publicacao propria e multi-tenancy entram nas Fases 3 e 4."
    )
else:
    cloud = None
    managed_keys = None
    _metering = None
    _cloud_config = None
    _alerts = None

    async def get_current_user_optional(request: Request):
        # No-op dependency in self-host mode: every request is anonymous / BYOK.
        return None


async def _user_from_request(request: Request):
    """Load the authenticated cloud user (or None). Cheap indexed lookup."""
    return await get_current_user_optional(request)


async def resolve_gemini(request: Request) -> Optional[str]:
    """Resolve the Gemini API key for a request.

    Cloud (hosted) is PAID-ONLY: there is no BYOK for the core pipeline, so the
    ``X-Gemini-Key`` header is ignored — an entitled user (active plan or trial)
    gets the managed server key, everyone else gets ``None`` (→ 402, start trial).
    Self-host keeps BYOK: header wins, else the env fallback.
    """
    if BILLING_ENABLED:
        user = await _user_from_request(request)
        if managed_keys.has_active_entitlement(user):
            return managed_keys.gemini_key()
        return None
    header = request.headers.get("X-Gemini-Key")
    if header:
        return header
    return os.environ.get("GEMINI_API_KEY")






def gemini_missing_error():
    """The right 4xx when no Gemini key could be resolved.

    402 for a signed-in-but-not-entitled cloud user (needs a plan); 400 otherwise
    (BYOK header simply missing).
    """
    if BILLING_ENABLED:
        return HTTPException(status_code=402, detail={
            "error": "no_plan",
            "message": "This action needs an active plan. Choose a plan or add your own API key.",
        })
    return HTTPException(status_code=400, detail="Missing X-Gemini-Key header")


# Probe rate limiter. In-memory, resets on restart by design — the hard monthly
# quota lives in the metering ledger; this only stops someone hammering the
# proxy with metadata probes.
_probe_times: dict = {}  # user_id -> [monotonic timestamps]
PROBES_PER_HOUR = 15

# Out-of-minutes upsell email: at most one per user per day (a client may
# retry the same 402 many times).
_last_quota_email: dict = {}
_QUOTA_EMAIL_COOLDOWN = 24 * 3600


def _maybe_send_quota_email(user):
    if user is None or user.plan != "free" or not user.email:
        return
    now = time.monotonic()
    last = _last_quota_email.get(str(user.id))
    if last is not None and now - last < _QUOTA_EMAIL_COOLDOWN:
        return
    _last_quota_email[str(user.id)] = now
    from cloud.emails import send_out_of_minutes_email
    upgrade_url = f"{_cloud_config.settings.frontend_url}/#/pricing"
    asyncio.create_task(send_out_of_minutes_email(user.email, upgrade_url))


def _check_probe_rate(user_id):
    now = time.monotonic()
    times = _probe_times.setdefault(str(user_id), [])
    times[:] = [t for t in times if now - t < 3600]
    if len(times) >= PROBES_PER_HOUR:
        raise HTTPException(status_code=429,
                            detail="Too many requests this hour. Please slow down.")
    times.append(now)


async def reserve_process_minutes(request, url, input_path, job_id):
    """Meter a managed /api/process request.

    Returns (user_id, priority, reservation_id, plan).

    BYOK / self-host requests don't consume minutes (priority 2, no reservation).
    For a managed (entitled, no BYOK header) request this probes the input
    duration, enforces the per-user concurrent-job limit, and reserves minutes —
    raising 402 (quota) or 429 (too many jobs) as needed.

    NOTE: in cloud mode ``resolve_gemini`` ignores ``X-Gemini-Key`` (paid-only,
    no BYOK), so we must NOT skip metering just because that header is present —
    otherwise a client could send a dummy header and run unlimited managed jobs
    on the operator's key for free. Only skip metering when billing is off.
    """
    if not BILLING_ENABLED:
        return None, 2, None, None
    user = await _user_from_request(request)
    if not managed_keys.has_active_entitlement(user):
        return None, 2, None, None  # shouldn't happen (resolve_gemini would have 402'd)

    priority = _cloud_config.PLAN_PRIORITY.get(user.plan, 1)

    # Per-user simultaneous job cap.
    limit = _cloud_config.PLAN_JOB_LIMIT.get(user.plan, 2)
    active = sum(1 for j in jobs.values()
                 if j.get('user_id') == user.id and j.get('status') in ('queued', 'processing'))
    if active >= limit:
        raise HTTPException(status_code=429,
                            detail="You already have the maximum number of jobs running. Please wait.")

    # Out of minutes -> 402 before probing. The probe is a real yt-dlp metadata
    # fetch through the download proxies, and every job costs at least one
    # minute, so a user at zero can be turned away without spending bandwidth on
    # a duration we are about to reject anyway (4 of 12 submissions in the
    # 21-aug-2026 sample were quota 402s that had already paid for their probe).
    balance = await _metering.get_balance(user.id)
    if balance["remaining"] < 1:
        _maybe_send_quota_email(user)
        raise HTTPException(status_code=402, detail={
            "error": "quota_exceeded",
            "minutes_required": 1,
            "minutes_remaining": balance["remaining"],
        })

    # Probe rate limit: probing costs a (cheap) proxied metadata call. The
    # 20-minute monthly quota is the real bound on free usage; there is no daily
    # job cap.
    _check_probe_rate(user.id)

    # Probe input duration (blocking → run in a thread). When today's paid
    # traffic is over budget, the probe (and below, the job itself) runs
    # without the per-GB proxy: statics or nothing.
    try:
        from cloud import proxy_ledger as _pl
        paid_allowed = not await _pl.budget_exceeded()
    except Exception:
        pass
    loop = asyncio.get_event_loop()
    try:
        if url:
            minutes = await loop.run_in_executor(
                None, functools.partial(_metering.probe_url_minutes, url,
                                        allow_paid=paid_allowed))
        else:
            minutes = await loop.run_in_executor(None, _metering.probe_file_minutes, input_path)
    except Exception:
        raise HTTPException(status_code=400,
                            detail="Could not determine the video duration. Try a different source.")
    finally:
        # A probe that had to reach the paid proxy leaves an event behind;
        # record it (DB row + Telegram) whether or not the probe succeeded.
        try:
            from cloud import proxy_ledger as _pl
            await _pl.drain_probe_events()
        except Exception:
            pass
    minutes = max(1, math.ceil(minutes))

    try:
        reservation_id = await _metering.reserve_minutes(user.id, minutes, job_id)
    except _metering.QuotaExceeded as e:
        _maybe_send_quota_email(user)
        raise HTTPException(status_code=402, detail={
            "error": "quota_exceeded",
            "minutes_required": e.required,
            "minutes_remaining": e.remaining,
        })

    return user.id, priority, reservation_id, user.plan


async def reserve_managed_action(request, minutes, job_id, job_type):
    """Reserve quota for a synchronous managed action (e.g. thumbnail image gen).

    Returns a reservation_id to commit/release around the work, or None for
    BYOK / self-host. Raises 402 when the user is out of minutes.
    """
    if not BILLING_ENABLED:
        return None
    if minutes <= 0:
        # Free action (e.g. burning captions). Skip the ledger entirely rather
        # than writing a 0-minute row on every call — the endpoint's own
        # entitlement gate is what bounds it.
        return None
    user = await _user_from_request(request)
    if not managed_keys.has_active_entitlement(user):
        return None  # BYOK header path (self-host) — not metered
    try:
        return await _metering.reserve_minutes(user.id, minutes, job_id, job_type)
    except _metering.QuotaExceeded as e:
        _maybe_send_quota_email(user)
        raise HTTPException(status_code=402, detail={
            "error": "quota_exceeded",
            "minutes_required": e.required,
            "minutes_remaining": e.remaining,
        })


async def require_managed_entitlement(request):
    """Gate a managed compute endpoint that doesn't resolve a Gemini key itself.

    Some endpoints (subtitle/hook FFmpeg re-encodes, render proxy, the thumbnail
    upload that kicks off a YouTube download + Whisper) do expensive server work
    without ever calling ``resolve_gemini``, so nothing was stopping an anonymous
    or non-entitled caller from driving unbounded compute in cloud mode. In cloud
    mode this rejects them with 402; it's a no-op for self-host (BILLING off).
    """
    if not BILLING_ENABLED:
        return None
    user = await _user_from_request(request)
    if not managed_keys.has_active_entitlement(user):
        raise gemini_missing_error()
    return user


async def _owner_id(request):
    """The authenticated cloud user's id to stamp on a new job/session, or None
    for self-host / BYOK / anonymous (BILLING off → nothing to scope)."""
    if not BILLING_ENABLED:
        return None
    user = await _user_from_request(request)
    return user.id if user else None


async def _assert_job_owner(request, record):
    """Rejeita quem nao e dono deste job. Um lugar so, ja chamado por todos.

    Duas guardas moram aqui, e a segunda e a da Fase 4:

    **Tenant** (bloco 4.3). Com a auth ligada, um job so responde para o tenant
    que o submeteu. E aqui, e nao em cada endpoint, porque esta funcao ja e
    chamada por `/api/status`, cancelar, apagar, baixar tudo e por todos os
    endpoints de edicao -- somar a checagem em um lugar protege os nove de uma
    vez, e o endpoint novo nasce protegido.

    **Usuario** (herdado do cloud). No-op fora do modo pago.

    Devolve **404 e nao 403** nos dois casos: 403 confirma que o id existe, e
    quem esta sondando ids alheios ja ganhou metade da resposta com isso.
    """
    if await _auth_ativa():
        dono = record.get("tenant_id") if isinstance(record, dict) else None
        # Job anterior a Fase 4 nao tem carimbo: pertence ao self-host, que era
        # o unico tenant quando ele foi criado.
        if (dono or db.SELF_HOST_TENANT_ID) != db.tenant_atual():
            raise HTTPException(status_code=404, detail="Not found")
    if not BILLING_ENABLED:
        return
    owner = record.get("user_id") if isinstance(record, dict) else None
    if owner is None:
        return
    user = await _user_from_request(request)
    # Compare as strings: live jobs store a uuid.UUID, but jobs recovered from
    # the .owner sidecar store its string form — UUID != str is always True.
    if user is None or str(user.id) != str(owner):
        raise HTTPException(status_code=404, detail="Not found")

# Application State
# PriorityQueue holds (priority, seq, job_id). Lower priority dispatches first:
# pro=0, starter/creator=1, BYOK/anonymous/self-host=2. The seq counter keeps
# FIFO order within a priority and makes the tuples always comparable. With
# BILLING disabled every job enqueues at priority 2 → plain FIFO as before.
job_queue = asyncio.PriorityQueue()
_job_seq = itertools.count()
jobs: Dict[str, Dict] = {}
thumbnail_sessions: Dict[str, Dict] = {}
publish_jobs: Dict[str, Dict] = {}  # {publish_id: {status, result, error}}
# Semester to limit concurrency to MAX_CONCURRENT_JOBS
concurrency_semaphore = asyncio.Semaphore(MAX_CONCURRENT_JOBS)


def _enqueue_job(job_id: str, priority: int = 2):
    job_queue.put_nowait((priority, next(_job_seq), job_id))

def _relocate_root_job_artifacts(job_id: str, job_output_dir: str) -> bool:
    """
    Backward-compat rescue:
    If main.py accidentally wrote metadata/clips into OUTPUT_DIR root (e.g. output/<jobid>_...),
    move them into output/<job_id>/ so the API can find and serve them.
    """
    try:
        os.makedirs(job_output_dir, exist_ok=True)
        root = OUTPUT_DIR
        pattern = os.path.join(root, f"{job_id}_*_metadata.json")
        meta_candidates = sorted(glob.glob(pattern), key=lambda p: os.path.getmtime(p), reverse=True)
        if not meta_candidates:
            return False

        # Move the newest metadata and its associated clips.
        metadata_path = meta_candidates[0]
        base_name = os.path.basename(metadata_path).replace("_metadata.json", "")

        # Move metadata
        dest_metadata = os.path.join(job_output_dir, os.path.basename(metadata_path))
        if os.path.abspath(metadata_path) != os.path.abspath(dest_metadata):
            shutil.move(metadata_path, dest_metadata)

        # Move any clips that match the same base_name into the job folder
        clip_pattern = os.path.join(root, f"{base_name}_clip_*.mp4")
        for clip_path in glob.glob(clip_pattern):
            dest_clip = os.path.join(job_output_dir, os.path.basename(clip_path))
            if os.path.abspath(clip_path) != os.path.abspath(dest_clip):
                shutil.move(clip_path, dest_clip)

        # Also move any temp_ clips that might remain
        temp_clip_pattern = os.path.join(root, f"temp_{base_name}_clip_*.mp4")
        for clip_path in glob.glob(temp_clip_pattern):
            dest_clip = os.path.join(job_output_dir, os.path.basename(clip_path))
            if os.path.abspath(clip_path) != os.path.abspath(dest_clip):
                shutil.move(clip_path, dest_clip)

        return True
    except Exception:
        return False

def _canonical_clip_file(output_dir, base_name, index):
    """The file to serve for clip ``index``, preferring a derived version.

    The pipeline writes the clean reframe as ``<base>_clip_<n>.mp4`` and any
    post-processing (auto-captions, /api/subtitle re-styles, and clip-editor
    recuts) as ``subtitled_<ts>_<clean>.mp4`` / ``recut_<ts>_<clean>.mp4``,
    keeping the original for re-styling. Every place that rebuilds the
    canonical name from disk — restore after a restart, the R2 upload, the
    download bundle — must therefore resolve to the newest derived file, or
    clips silently lose their captions (or their recut) on a redeploy.
    """
    clean = f"{base_name}_clip_{index + 1}.mp4"
    try:
        # subtitled_*_{clean} also matches subtitled_<ts>_recut_<ts>_{clean}
        # and subtitled_<ts>_hooked_<ts>_{clean}, i.e. captioned recuts and
        # captioned hooks; the bare recut_/hooked_/hook_ patterns cover
        # derivations that shipped uncaptioned (hook_ is the legacy manual-
        # hook prefix, kept so old jobs still resolve).
        derived = (glob.glob(os.path.join(output_dir, f"subtitled_*_{clean}"))
                   + glob.glob(os.path.join(output_dir, f"recut_*_{clean}"))
                   + glob.glob(os.path.join(output_dir, f"hooked_*_{clean}"))
                   + glob.glob(os.path.join(output_dir, f"hook_{clean}")))
    except Exception:
        derived = []
    if not derived:
        return clean
    # Highest timestamp wins — that's the most recent styling.
    return os.path.basename(max(derived, key=os.path.getmtime))


def _clips_actually_rendered(job_id, output_dir, base_name, clips):
    """Keep only the clips whose file is really on disk. Returns (kept, missing).

    The metadata JSON is written BEFORE any clip renders, and main.py's worker
    pool swallows a per-clip exception (it only prints "❌ Clip N failed") and
    still exits 0. So ``shorts`` is what Gemini promised, not what ffmpeg
    produced, and ``_canonical_clip_file`` happily returns the name of a file
    that was never written.

    Handing those back as delivered clips is what let a job that rendered
    NOTHING be marked completed: the minutes were committed, ClipsDelivered
    fired, ``archive_job`` skipped every missing file and uploaded the metadata
    alone — which, because it returns before writing the Project row, left the
    job unrestorable and invisible in history — and the dashboard offered clips
    whose only existence was a title, so "download all" answered 404 "No clip
    files found for this job" (ticket #4711, job 89d76bbc, 6-sep-2026).
    Measured over the R2 archive on 7-sep-2026: 195 of 1687 archived jobs held
    a metadata file and not one clip, across 184 users.

    Trust the disk, not the promise.
    """
    # main.py announces the file it actually finished for each clip
    # (CLIP_READY, printed after the whole reframe/watermark/hook/caption
    # chain). Prefer it over rebuilding the name: the marker is what the file
    # IS, _canonical_clip_file is a guess from the naming convention.
    ready_files = (jobs.get(job_id) or {}).get('ready_files') or {}
    kept = []
    for i, clip in enumerate(clips):
        # O indice do corte no metadata vai junto (7.6): a lista devolvida
        # perde os que nao renderizaram, e a posicao nela deixa de ser o
        # indice. Ver `_clip_em_memoria`.
        clip['clip_index'] = i
        clip_filename = (ready_files.get(i)
                         or _canonical_clip_file(output_dir, base_name, i))
        clip_path = os.path.join(output_dir, clip_filename)
        try:
            present = os.path.getsize(clip_path) > 0
        except OSError:
            present = False
        if not present:
            print(f"⚠️  Clip {i + 1} of {job_id} never rendered "
                  f"({clip_filename}) — dropping it from the result.")
            continue
        clip['video_url'] = f"/videos/{job_id}/{clip_filename}"
        kept.append(clip)
    return kept, len(clips) - len(kept)


def _clip_em_memoria(job, indice):
    """O corte de indice `indice` (a posicao dele no metadata) no resultado em
    memoria do job, ou None.

    **A posicao na lista NAO e o indice.** O resultado so traz os cortes que
    renderizaram (`_clips_actually_rendered`): com o terceiro de cinco
    falhando, `result['clips'][2]` era o QUARTO corte -- e trocar a legenda do
    corte 3 mexia no 4, e publicar o corte 3 subia o arquivo do 4. Numa serie
    (7.6), e a Parte 4 indo ao ar com o titulo da 3. Cada corte carrega o
    proprio `clip_index` (o fim do job e a recuperacao do disco anotam, e os
    dois filtram); um resultado sem ele -- de antes da 7.6, que nunca filtrava
    -- usa a posicao, que ali e o indice.
    """
    clips = ((job or {}).get('result') or {}).get('clips') or []
    for posicao, clip in enumerate(clips):
        if isinstance(clip, dict) and job_registry.indice_do_corte(clip, posicao) == indice:
            return clip
    return None


def _strip_burned_captions(output_dir, filename):
    """Walk ``subtitled_<ts>_`` prefixes back to the file without burned captions.

    Returns the name unchanged when there is nothing to strip (or when the
    underlying file is gone, e.g. a library restore that only kept the current
    version).
    """
    while True:
        m = re.match(r'^subtitled_\d+_(.+)$', filename)
        if not m or not os.path.exists(os.path.join(output_dir, m.group(1))):
            return filename
        filename = m.group(1)


def _strip_burned_hook(output_dir, filename):
    """Walk ``hooked_<ts>_`` (and legacy ``hook_``) prefixes back to the file
    without a burned hook. Same fail-safe contract as _strip_burned_captions:
    the name is returned unchanged when there is nothing to strip or the
    underlying file is gone."""
    while True:
        m = re.match(r'^(?:hooked_\d+_|hook_)(.+)$', filename)
        if not m or not os.path.exists(os.path.join(output_dir, m.group(1))):
            return filename
        filename = m.group(1)


def _reapply_captions(job_id, clip_index, video_path):
    """Re-burn the default captions onto a freshly derived file.

    Captions must always be the LAST layer. Editing or hooking a clip that
    already had them burned in produced `edited_subtitled_<...>`, and the next
    subtitle pass then stacked a second caption layer on top of the first —
    visibly doubled and unreadable in real user clips (26-jul-2026). So the
    derivation runs on the clean file and captions go back on afterwards.

    Returns the captioned path, or None if there was nothing to caption.
    """
    try:
        meta_files = glob.glob(os.path.join(OUTPUT_DIR, job_id, "*_metadata.json"))
        if not meta_files:
            return None
        with open(meta_files[0], 'r') as f:
            data = json.load(f)
        transcript = data.get('transcript')
        clips = data.get('shorts', [])
        if not transcript or clip_index >= len(clips):
            return None
        clip = clips[clip_index]
        import main as _main
        # A recut clip is a concatenation of source segments, so the flat
        # start..end window is wrong for it — caption against the clip-relative
        # remapped transcript instead (same trick /api/subtitle uses).
        recipe_segments = (clip.get('recipe') or {}).get('segments')
        # Os emojis (7.2) voltam se o corte os tinha: o metadata so guarda que
        # tinha, e eles sao recalculados no tempo do arquivo novo.
        com_emojis = bool(clip.get('emojis'))
        if recipe_segments:
            v_transcript = recut.virtual_transcript(transcript, recipe_segments)
            return _main.auto_caption_clip(
                video_path, v_transcript, 0.0,
                recut.total_duration(recipe_segments), emojis=com_emojis)
        return _main.auto_caption_clip(video_path, transcript,
                                       clip['start'], clip['end'], emojis=com_emojis)
    except Exception as e:
        print(f"⚠️  Could not re-apply captions to {video_path}: {e}")
        return None


#: O tenant dono de um job, gravado ao lado dos arquivos dele.
#:
#: Existe pelo mesmo motivo do `.owner` que o upstream ja escrevia: o manifesto
#: de resume e apagado quando o job termina, entao um job COMPLETO recuperado do
#: disco depois de um restart nao teria de onde saber de quem e. Sem isto, todo
#: projeto de ontem voltaria pertencendo ao tenant do self-host.
ARQUIVO_TENANT = ".tenant"


def _tenant_do_disco(job_path: str) -> str:
    """O tenant gravado na pasta do job. Um job anterior ao bloco 4.2 nao tem o
    arquivo, e cair no self-host e o certo -- era o unico tenant que existia."""
    try:
        with open(os.path.join(job_path, ARQUIVO_TENANT), encoding="utf-8") as fh:
            return fh.read().strip() or db.SELF_HOST_TENANT_ID
    except OSError:
        return db.SELF_HOST_TENANT_ID


def _gravar_tenant_do_job(job_path: str, tenant_id: str) -> None:
    try:
        os.makedirs(job_path, exist_ok=True)
        with open(os.path.join(job_path, ARQUIVO_TENANT), "w",
                  encoding="utf-8") as fh:
            fh.write(tenant_id)
    except OSError as e:
        print(f"⚠️ Nao consegui gravar o tenant do job em {job_path}: {e}")


#: O canal de um projeto (Fase 7), gravado ao lado dos arquivos dele. Mesmo
#: motivo do `.tenant`: a lista de projetos vem do disco, e o banco falha aberto
#: -- a linha de `channel_jobs` (`canais.ligar_job`) serve as consultas do lado
#: do banco, e esta pasta e quem manda na lista. Sem o arquivo, o projeto foi
#: feito sem canal (todo projeto anterior a Fase 7).
ARQUIVO_CANAL = ".canal"


def _canal_do_disco(job_path: str) -> Optional[str]:
    try:
        with open(os.path.join(job_path, ARQUIVO_CANAL), encoding="utf-8") as fh:
            valor = fh.read().strip()
    except OSError:
        return None
    return valor if canais.id_valido(valor) else None


def _gravar_canal_do_job(job_path: str, canal_id: Optional[str]) -> bool:
    """Grava (ou apaga, com None) o canal do projeto. False se o disco recusou."""
    caminho = os.path.join(job_path, ARQUIVO_CANAL)
    try:
        if canal_id is None:
            if os.path.exists(caminho):
                os.remove(caminho)
            return True
        os.makedirs(job_path, exist_ok=True)
        with open(caminho, "w", encoding="utf-8") as fh:
            fh.write(canal_id)
        return True
    except OSError as e:
        print(f"⚠️ Nao consegui gravar o canal do projeto em {job_path}: {e}")
        return False


def _recover_jobs_from_disk():
    """Rebuild completed jobs from OUTPUT_DIR after a restart (issue #46 / #18).

    Jobs live in memory, so a restart used to orphan finished clips that are
    still on disk: the frontend restores the job_id from localStorage but every
    endpoint answers 404 "Job not found". Rebuild a minimal completed record
    for each job directory that has a metadata JSON.
    """
    recovered = 0
    try:
        entries = os.listdir(OUTPUT_DIR)
    except FileNotFoundError:
        return
    for job_id in entries:
        job_path = os.path.join(OUTPUT_DIR, job_id)
        # Com ponto na frente nao e projeto: e um que ainda esta voltando do
        # segundo lugar do backup (7.12), com metade dos arquivos.
        if job_id.startswith(".") or not os.path.isdir(job_path) or job_id in jobs:
            continue
        json_files = glob.glob(os.path.join(job_path, "*_metadata.json"))
        if not json_files:
            # Um video de IA que parou (7.7): sem metadata e sem manifesto, e a
            # pasta com o que ja saiu. Some da lista, e a tela do projeto diria
            # "nao existe mais", justo no video que so precisa de "continuar".
            sem_manifesto = not os.path.isfile(os.path.join(job_path, _RESUME_FILE))
            if sem_manifesto and os.path.isfile(os.path.join(job_path, ARQUIVO_DA_CRIACAO)):
                jobs[job_id] = _criacao_parada(job_path)
                recovered += 1
            elif sem_manifesto and os.path.isfile(os.path.join(job_path,
                                                               ARQUIVO_DA_COMPILACAO)):
                # A compilacao dos cortes (7.8) que parou: o mesmo caso.
                jobs[job_id] = _compilacao_parada(job_path)
                recovered += 1
            continue
        if (os.path.isfile(os.path.join(job_path, _RESUME_FILE))
                and series.incompleta(job_path)):
            # Uma serie que parou no meio do render (7.6): o metadata e escrito
            # ANTES do render, entao ele existir nao quer dizer que o job
            # acabou. Fica para a retomada, que continua das partes que faltam.
            continue
        try:
            with open(json_files[0], 'r') as f:
                data = json.load(f)
            base_name = os.path.basename(json_files[0]).replace('_metadata.json', '')
            clips = []
            for i, clip in enumerate(data.get('shorts', [])):
                clip['clip_index'] = i
                if not clip.get('video_url'):
                    clip['video_url'] = (
                        f"/videos/{job_id}/"
                        f"{_canonical_clip_file(job_path, base_name, i)}")
                # So o que esta no disco (7.6), como no fim de um job
                # (`_clips_actually_rendered`): o metadata e a promessa. Uma
                # parte de serie que nao renderizou aparecia, depois de um
                # reinicio, como um cartao sem video -- e o projeto contava
                # 8 de 8 partes com a parte 5 faltando. O `clip_index` acima
                # mantem o endereco de cada corte com o buraco na lista.
                arquivo = os.path.basename(clip['video_url'].split('?', 1)[0])
                try:
                    presente = os.path.getsize(os.path.join(job_path, arquivo)) > 0
                except OSError:
                    presente = False
                if presente:
                    clips.append(clip)
            owner = None
            owner_path = os.path.join(job_path, ".owner")
            if os.path.exists(owner_path):
                with open(owner_path) as f:
                    raw = f.read().strip()
                owner = int(raw) if raw.isdigit() else (raw or None)
            jobs[job_id] = {
                'status': 'completed',
                'logs': LinhasDoLog(["♻️ Job recovered from disk after server restart."]),
                'output_dir': job_path,
                'user_id': owner,
                'tenant_id': _tenant_do_disco(job_path),
                'channel_id': _canal_do_disco(job_path),
                'result': {'clips': clips, 'cost_analysis': data.get('cost_analysis')},
            }
            recovered += 1
        except Exception as e:
            print(f"⚠️ Could not recover job {job_id}: {e}")
    if recovered:
        print(f"♻️  Recovered {recovered} completed job(s) from disk.")


# --- Mid-flight job resume (survive a redeploy without losing work) ----------
# A job lives only in memory, so killing the container mid-processing used to
# lose it: the user's clip just stops. We persist a tiny manifest per job and,
# on startup, re-enqueue any that were interrupted — the user sees it resume
# instead of vanish. Bounded by MAX_RESUME_ATTEMPTS so a video that reliably
# crashes the worker can't crashloop the service.
_RESUME_FILE = ".resume.json"
MAX_RESUME_ATTEMPTS = 2

# --- Deploy handover (two instances, one disk) -------------------------------
# Coolify starts the NEW container before it stops the old one (rolling
# update), and both see the same OUTPUT_DIR. Without coordination the new one
# re-enqueued, at startup, the very jobs the old one was still rendering —
# and the old one had 30 s to live anyway. Now:
#   * every instance stamps OUTPUT_DIR/.instance with its id at startup; an
#     instance that sees another id there knows it is the OLD one and DRAINS:
#     it finishes what it is running, starts nothing new, and leaves queued
#     manifests for the new instance to pick up;
#   * a running job writes a heartbeat into its manifest every few seconds,
#     so the new instance skips manifests that are alive elsewhere and resumes
#     only the stale ones (an instance killed mid-job stops heartbeating);
#   * SIGTERM (docker stop) also drains, up to DRAIN_TIMEOUT_SECONDS — keep it
#     under the Coolify stop grace period — before letting uvicorn exit.
INSTANCE_ID = os.environ.get("INSTANCE_ID") or socket.gethostname()
_INSTANCE_MARKER = ".instance"
HEARTBEAT_EVERY = 10                 # seconds between manifest heartbeats
HEARTBEAT_STALE_AFTER = 60           # no heartbeat for this long = nobody has it
RESUME_SCAN_INTERVAL = 30            # seconds between looks for stale manifests
HANDOVER_CHECK_INTERVAL = 5          # seconds between looks at the marker
DRAIN_TIMEOUT_SECONDS = int(os.environ.get("DRAIN_TIMEOUT_SECONDS", "840"))
# After the jobs are drained, keep SERVING this long with /health/ready at 503
# before closing the socket: the proxy only drops a container once its Docker
# healthcheck has failed interval*retries times (15 s with the Coolify
# settings), and closing the socket earlier sends that many seconds of
# requests to a dead port. Measured 2026-08-25: ~60 s of alternating 502/200
# per deploy with retries=12 and no grace at all.
PROXY_DRAIN_SECONDS = float(os.environ.get("PROXY_DRAIN_SECONDS", "20"))
# Once uvicorn has the signal it closes within --timeout-graceful-shutdown
# (15 s), but the interpreter then waits for non-daemon threads, and a
# request cancelled mid-flight can leave an executor thread stuck in a
# network probe (yt-dlp) for as long as that takes. Seen 2026-08-25: "Finished
# server process" printed, container alive until the 900 s SIGKILL, deploy
# stuck in "Removing old containers". So the process is ended outright a
# little after uvicorn was told to stop. Jobs are already drained by then.
HARD_EXIT_SECONDS = float(os.environ.get("HARD_EXIT_SECONDS", "30"))
_draining = False
_stopping = False                    # SIGTERM received: report not-ready so the
                                     # proxy stops routing here before the
                                     # listening socket closes
_running_jobs: set = set()           # job ids with a live subprocess here

#: Handle do Popen de cada job vivo, para que o cancelamento tenha o que matar.
#: Sem isto o `process` so existe como variavel local de `run_job` e nenhum
#: endpoint alcanca: era por isso que nao havia como cancelar.
_job_processes: dict = {}

#: Jobs que o usuario mandou cancelar. Consultado em tres lugares, e os tres
#: importam: `run_job` para nao marcar 'failed' o que foi cancelado de
#: proposito, o scan de resume para nao ressuscitar, e a fila para nao comecar
#: um job cancelado enquanto esperava vaga.
_cancelled_jobs: set = set()

#: Os estagios do pipeline, na ordem, com o nome que o painel mostra. As chaves
#: sao exatamente os nomes que `main.py` passa para `job_metrics.stage()` -- se
#: um estagio novo nascer la sem entrar aqui, ele simplesmente nao move a barra,
#: em vez de quebrar.
PIPELINE_STAGES = [
    ("01_ingest", "recebendo o vídeo"),
    ("02_probe", "preparando o áudio"),
    ("03_transcribe", "transcrevendo"),
    ("04_detect", "escolhendo os melhores momentos"),
    ("05_06_render", "cortando e renderizando"),
]
_STAGE_ORDER = {nome: i for i, (nome, _) in enumerate(PIPELINE_STAGES)}

#: Os estagios do video criado por IA (7.7), na ordem. Os nomes sao os do
#: `criar_video.ESTAGIOS`, e ha teste comparando. A barra escolhe a lista pelo
#: nome do estagio: os dois conjuntos nao se cruzam.
CRIACAO_STAGES = [
    ("c1_roteiro", "escrevendo o roteiro"),
    ("c2_imagens", "desenhando as cenas"),
    ("c3_voz", "gravando a narração"),
    ("c4_legenda", "sincronizando a legenda"),
    ("c5_montagem", "montando o vídeo"),
]
_CRIACAO_ORDER = {nome: i for i, (nome, _) in enumerate(CRIACAO_STAGES)}

#: Os estagios da compilacao dos cortes (7.8), os do `compilacao.ESTAGIOS`.
COMPILACAO_STAGES = [
    ("k1_trechos", "separando os trechos"),
    ("k2_legenda", "preparando a legenda"),
    ("k3_montagem", "montando o vídeo"),
]
_COMPILACAO_ORDER = {nome: i for i, (nome, _) in enumerate(COMPILACAO_STAGES)}

#: Importado, nao redigitado: o produtor do marcador e o `job_metrics`, e duas
#: copias da mesma string divergem no dia em que uma delas mudar.
_STAGE_MARKER = job_metrics.STAGE_MARKER


def _stage_view(job) -> dict:
    """O que o painel precisa para desenhar progresso, a partir do estagio atual.

    Deliberadamente **nao** devolve porcentagem. O pipeline sabe em que estagio
    esta, nao quanto falta dentro dele: a transcricao nao reporta progresso e o
    render varia com o numero de cortes. Uma porcentagem aqui seria inventada, e
    uma barra que mente e pior que barra nenhuma -- ela para de ser informacao e
    vira decoracao. `stage_index` de 4 e honesto e ja responde "esta andando?".
    """
    nome = (job or {}).get('stage')
    tipo = (job or {}).get('kind')
    if nome in _CRIACAO_ORDER or (not nome and tipo == 'criacao'):
        lista, ordem = CRIACAO_STAGES, _CRIACAO_ORDER
    elif nome in _COMPILACAO_ORDER or (not nome and tipo == 'compilacao'):
        lista, ordem = COMPILACAO_STAGES, _COMPILACAO_ORDER
    else:
        lista, ordem = PIPELINE_STAGES, _STAGE_ORDER
    if not nome:
        return {"stage": None, "stage_label": None,
                "stage_index": 0, "stage_total": len(lista)}
    i = ordem.get(nome)
    rotulo = dict(lista).get(nome, nome)
    return {
        "stage": nome,
        "stage_label": rotulo,
        "stage_index": (i + 1) if i is not None else 0,
        "stage_total": len(lista),
    }


def _manifest_path(job_id):
    return os.path.join(OUTPUT_DIR, job_id, _RESUME_FILE)


def _read_manifest(job_id):
    try:
        with open(_manifest_path(job_id)) as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except Exception as e:
        print(f"⚠️ Bad resume manifest for {job_id}: {e}")
        return None


def _touch_manifest(job_id, now=None):
    """Stamp 'this instance is running it, as of now' into the manifest."""
    m = _read_manifest(job_id)
    if m is None:
        return
    m["heartbeat"] = now if now is not None else time.time()
    m["instance"] = INSTANCE_ID
    try:
        with open(_manifest_path(job_id), "w") as f:
            json.dump(m, f)
    except Exception as e:
        print(f"⚠️ Could not heartbeat manifest for {job_id}: {e}")


def _manifest_busy_elsewhere(m, now=None):
    """True when ANOTHER instance heartbeated this job recently. Our own id
    with a fresh heartbeat is a job WE were running before a restart of this
    same container (same hostname) — that one must be resumed, not skipped."""
    now = time.time() if now is None else now
    return (m.get("instance") not in (None, INSTANCE_ID)
            and now - float(m.get("heartbeat") or 0) < HEARTBEAT_STALE_AFTER)


def _write_instance_marker():
    try:
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        with open(os.path.join(OUTPUT_DIR, _INSTANCE_MARKER), "w") as f:
            f.write(INSTANCE_ID)
    except Exception as e:
        print(f"⚠️ Could not write instance marker: {e}")


def _read_instance_marker():
    try:
        with open(os.path.join(OUTPUT_DIR, _INSTANCE_MARKER)) as f:
            return f.read().strip()
    except Exception:
        return None


def _begin_drain(reason):
    global _draining
    if not _draining:
        _draining = True
        print(f"⏸️ Draining ({reason}): finishing {len(_running_jobs)} running job(s), "
              f"starting none.")


def _check_instance_marker():
    """A different id in the marker means a newer instance is up: drain."""
    other = _read_instance_marker()
    if other and other != INSTANCE_ID:
        _begin_drain(f"newer instance {other} is up")
        return True
    return False


async def _handover_watch():
    while not _draining:
        await asyncio.sleep(HANDOVER_CHECK_INTERVAL)
        _check_instance_marker()


async def _resume_scan():
    """Keep looking for manifests nobody is running (the old instance left
    them queued, or was killed at the end of its grace period)."""
    while True:
        await asyncio.sleep(RESUME_SCAN_INTERVAL)
        if _draining:
            continue
        try:
            _resume_interrupted_jobs()
        except Exception as e:
            print(f"⚠️ Resume scan failed: {e}")


async def _drain_then_exit(previous_handler, timeout=None, proxy_grace=None,
                           hard_exit_after=None):
    """Wait for running jobs (bounded), let the proxy notice we are not ready,
    then hand the signal to uvicorn."""
    timeout = DRAIN_TIMEOUT_SECONDS if timeout is None else timeout
    proxy_grace = PROXY_DRAIN_SECONDS if proxy_grace is None else proxy_grace
    hard_exit_after = HARD_EXIT_SECONDS if hard_exit_after is None else hard_exit_after
    deadline = time.time() + timeout
    while _running_jobs and time.time() < deadline:
        await asyncio.sleep(1)
    if _running_jobs:
        print(f"⏱️ Drain timeout after {timeout}s with {len(_running_jobs)} job(s) still "
              f"running — they will resume on the next instance.")
    else:
        print("✅ Drained: no running jobs.")
    if proxy_grace > 0:
        print(f"⏳ Serving {proxy_grace:.0f}s more while the proxy drops this instance.")
        await asyncio.sleep(proxy_grace)
    print("👋 Shutting down.")
    if hard_exit_after > 0:
        import threading
        threading.Timer(hard_exit_after, _hard_exit).start()
    if callable(previous_handler):
        previous_handler(signal.SIGTERM, None)
    else:
        os._exit(0)


def _hard_exit():
    print(f"⛔ Still alive {HARD_EXIT_SECONDS:.0f}s after the stop signal (a thread "
          f"is hanging) — exiting now.", flush=True)
    os._exit(0)


def _install_drain_signal_handler():
    """Replace uvicorn's SIGTERM handler with drain-first. uvicorn's own
    handler closes the listening socket at once, which would make Traefik
    send half the traffic to a refused port for the whole drain."""
    previous = signal.getsignal(signal.SIGTERM)
    loop = asyncio.get_running_loop()

    def on_sigterm():
        global _stopping
        _stopping = True
        _begin_drain("SIGTERM")
        # O reinicio pedido pelo botao do site (`_reiniciar_o_container`) nao
        # tem proxy nenhum a esperar.
        asyncio.ensure_future(_drain_then_exit(
            previous, proxy_grace=0 if _reinicio_pedido else None))

    try:
        loop.add_signal_handler(signal.SIGTERM, on_sigterm)
    except (NotImplementedError, RuntimeError, ValueError) as e:
        print(f"⚠️ Drain-on-SIGTERM unavailable ({e}); jobs will resume on restart instead.")


def _write_resume_manifest(job_id, cmd, priority, user_id, reservation_id, watermark,
                           webhook_url=None, webhook_secret=None, base_url=None,
                           tenant_id=None, env_do_job=None):
    try:
        path = os.path.join(OUTPUT_DIR, job_id, _RESUME_FILE)
        with open(path, "w") as f:
            json.dump({
                "cmd": cmd, "priority": priority,
                "user_id": None if user_id is None else str(user_id),
                "reservation_id": reservation_id,
                "watermark": bool(watermark), "attempts": 0,
                # The caller's webhook must survive a redeploy: a pipeline that
                # relies on the callback would otherwise hang forever on a job
                # that resumed fine. The secret is the caller's own HMAC value,
                # stored next to their video on the same disk — not a server
                # credential (those are rebuilt from os.environ on resume).
                "webhook_url": webhook_url,
                "webhook_secret": webhook_secret,
                "base_url": base_url,
                # Sem isto, um job retomado depois de um deploy gravaria os
                # cortes no tenant do self-host em vez do dono -- e a linha de
                # `clips` no tenant errado nao volta sozinha.
                "tenant_id": tenant_id,
                # As escolhas de quem pediu (7.6): enquadramento, gancho,
                # legenda, template. Lista fechada, sem segredo (`ENV_DO_JOB`).
                "env": dict(env_do_job or {}),
            }, f)
    except Exception as e:
        print(f"⚠️ Could not write resume manifest for {job_id}: {e}")


def _clear_resume_manifest(job_id):
    """Drop the manifest once a job reaches a terminal state, so it is never
    re-run on a later restart. Only an interrupted (still-running) job keeps it."""
    try:
        os.remove(os.path.join(OUTPUT_DIR, job_id, _RESUME_FILE))
    except FileNotFoundError:
        pass
    except Exception as e:
        print(f"⚠️ Could not clear resume manifest for {job_id}: {e}")


def _resume_interrupted_jobs() -> set:
    """Re-enqueue jobs that were mid-processing when the server last stopped.

    Runs after _recover_jobs_from_disk: a job whose clips already finished has a
    metadata JSON and is recovered as 'completed', so we only resume manifests
    with no metadata yet (analysis never finished). Also called periodically
    (_resume_scan): a manifest another instance is heartbeating is left alone
    until that heartbeat goes stale, and a job this instance already holds is
    never enqueued twice.

    Returns the set of reservation ids for every manifest still on disk —
    resumed here or alive on the other instance — so the caller can keep them
    out of the orphaned-reservation refund. Does NO DB work — the DB engine
    isn't up yet at this point in startup. A poison job (too many attempts) is
    simply not resumed; its reservation is then refunded as a normal orphan.
    """
    keep_reservations: set = set()
    try:
        entries = os.listdir(OUTPUT_DIR)
    except FileNotFoundError:
        return keep_reservations
    resumed = 0
    for job_id in entries:
        job_path = os.path.join(OUTPUT_DIR, job_id)
        manifest_path = os.path.join(job_path, _RESUME_FILE)
        if not os.path.isfile(manifest_path):
            continue
        if job_id in _cancelled_jobs:
            # O cancelamento ja apaga o manifesto, entao chegar aqui significa
            # que ele reapareceu (um `_touch_manifest` em voo, por exemplo).
            # Cinto e suspensorio: o sintoma de errar isto e o pior de todos --
            # um job cancelado que volta a processar sozinho.
            _clear_resume_manifest(job_id)
            continue
        if (glob.glob(os.path.join(job_path, "*_metadata.json"))
                and not series.incompleta(job_path)):
            # Finished after all — recovered as completed already. Uma serie
            # parada no meio do render (7.6) tem metadata e NAO acabou: o
            # `main.py` retoma das partes que faltam.
            _clear_resume_manifest(job_id)
            continue
        try:
            with open(manifest_path) as f:
                m = json.load(f)
        except Exception as e:
            print(f"⚠️ Bad resume manifest for {job_id}: {e}")
            continue

        if m.get("reservation_id"):
            keep_reservations.add(str(m["reservation_id"]))
        if job_id in jobs:
            continue  # already ours (queued, running or recovered)
        if _manifest_busy_elsewhere(m):
            continue  # the other instance is on it; we take over if it goes stale

        attempts = int(m.get("attempts", 0)) + 1
        user_id = m.get("user_id")
        reservation_id = m.get("reservation_id")
        if attempts > MAX_RESUME_ATTEMPTS:
            # Poison job: don't resume. Leaving its reservation out of the keep
            # set lets the orphan sweep refund it, and the user can retry by hand.
            print(f"🛑 Job {job_id} exceeded {MAX_RESUME_ATTEMPTS} resume attempts — giving up.")
            _clear_resume_manifest(job_id)
            if reservation_id:
                keep_reservations.discard(str(reservation_id))  # let the sweep refund it
            continue

        # Rebuild env from scratch — the manifest holds no secrets. Managed
        # (cloud) jobs get the server key; self-host falls back to its env key.
        env = os.environ.copy()
        try:
            from cloud import proxy_ledger as _pl
            if BILLING_ENABLED and _pl.budget_exceeded_sync():
                env.pop("PROXY_URL", None)  # daily paid-proxy budget hit
        except Exception:
            pass
        if BILLING_ENABLED and user_id is not None:
            try:
                env["GEMINI_API_KEY"] = managed_keys.gemini_key()
            except Exception:
                pass
        if m.get("watermark"):
            env["WATERMARK"] = "1"
        else:
            env.pop("WATERMARK", None)
        # As escolhas do job (7.6), so as da lista fechada: o manifesto e um
        # arquivo em disco, e o que vem dele nao troca `PATH` nem chave.
        for chave, valor in (m.get("env") or {}).items():
            if chave in ENV_DO_JOB and isinstance(valor, str):
                env[chave] = valor

        m["attempts"] = attempts
        try:
            with open(manifest_path, "w") as f:
                json.dump(m, f)
        except Exception:
            pass

        jobs[job_id] = {
            'status': 'queued',
            'logs': LinhasDoLog([f"♻️ Resuming your video after a server update (attempt {attempts})."]),
            'cmd': m.get("cmd"),
            'env': env,
            'output_dir': job_path,
            'user_id': None if user_id is None else user_id,
            'reservation_id': reservation_id,
            'watermark': bool(m.get("watermark")),
            'webhook_url': m.get("webhook_url"),
            'webhook_secret': m.get("webhook_secret"),
            'base_url': m.get("base_url"),
            # Um manifesto anterior ao bloco 4.2 nao tem o campo; cair no
            # self-host e o certo, porque e o unico tenant que existia quando
            # ele foi escrito.
            'tenant_id': m.get("tenant_id") or db.SELF_HOST_TENANT_ID,
            'channel_id': _canal_do_disco(job_path),
        }
        _enqueue_job(job_id, int(m.get("priority", 2)))
        resumed += 1
    if resumed:
        print(f"♻️  Re-enqueued {resumed} interrupted job(s) after restart.")
    return keep_reservations


def _dir_size(path: str) -> int:
    total = 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def _enforce_uploads_size_cap():
    """Delete the oldest source uploads while UPLOAD_DIR is over UPLOADS_MAX_GB.

    Sources are only needed while a job runs (and for the preview afterwards),
    but they're the biggest files on disk — up to MAX_FILE_SIZE_MB each.
    """
    cap = UPLOADS_MAX_GB * 1024 ** 3
    if cap <= 0:
        return
    used = _dir_size(UPLOAD_DIR)
    if used <= cap:
        return
    files = []
    for name in os.listdir(UPLOAD_DIR):
        p = os.path.join(UPLOAD_DIR, name)
        if os.path.isfile(p):
            try:
                files.append((os.path.getmtime(p), p, os.path.getsize(p)))
            except OSError:
                pass
    files.sort()
    print(f"🧹 Uploads at {used / 1024**3:.1f} GB (cap {UPLOADS_MAX_GB} GB) — trimming.")
    for _mtime, path, size in files:
        if used <= cap:
            break
        try:
            os.remove(path)
            used -= size
            print(f"🧹 Size cap: removed upload {os.path.basename(path)}")
        except OSError:
            pass


def _enforce_output_size_cap():
    """Delete the oldest job dirs while OUTPUT_DIR is over OUTPUT_MAX_GB."""
    cap = OUTPUT_MAX_GB * 1024 ** 3
    if cap <= 0:
        return
    used = _dir_size(OUTPUT_DIR)
    if used <= cap:
        return
    thumbs = os.path.basename(THUMBNAILS_DIR)
    candidates = []
    for job_id in os.listdir(OUTPUT_DIR):
        if job_id == thumbs:
            continue
        p = os.path.join(OUTPUT_DIR, job_id)
        if os.path.isdir(p):
            try:
                candidates.append((os.path.getmtime(p), p, job_id))
            except OSError:
                pass
    candidates.sort()  # oldest first
    print(f"🧹 Output dir at {used / 1024**3:.1f} GB (cap {OUTPUT_MAX_GB} GB) — trimming.")
    for _mtime, path, job_id in candidates:
        if used <= cap:
            break
        size = _dir_size(path)
        shutil.rmtree(path, ignore_errors=True)
        jobs.pop(job_id, None)
        used -= size
        print(f"🧹 Size cap: purged {job_id} ({size / 1024**2:.0f} MB)")


def _sweep_retained_sources(now=None):
    """Delete retained downloads older than SOURCE_RETENTION_SECONDS.

    Only the ``source_video`` a URL job kept in its own directory: an upload is
    the user's own file and ages out with the job like everything else. Yields
    the job ids it emptied. A no-op unless the knob is set below the job clock.
    """
    # 0 e "nunca" nos dois relogios. Comparar so os numeros daria o contrario
    # quando o do job e 0: qualquer valor aqui seria "maior ou igual" e a
    # varredura da fonte, pedida de proposito, nunca rodaria.
    if SOURCE_RETENTION_SECONDS <= 0:
        return
    if 0 < JOB_RETENTION_SECONDS <= SOURCE_RETENTION_SECONDS:
        return
    now = time.time() if now is None else now
    for job_id in os.listdir(OUTPUT_DIR):
        if job_id == os.path.basename(THUMBNAILS_DIR):
            continue
        try:
            metas = glob.glob(os.path.join(OUTPUT_DIR, job_id, "*_metadata.json"))
            if not metas:
                continue
            with open(metas[0]) as f:
                name = json.load(f).get('source_video')
            if not name:
                continue
            src = os.path.join(OUTPUT_DIR, job_id, os.path.basename(name))
            if (os.path.exists(src)
                    and now - os.path.getmtime(src) > SOURCE_RETENTION_SECONDS):
                os.remove(src)
                yield job_id
        except Exception:
            continue


def _limpar_uma_vez(now):
    """Uma volta da limpeza. Separada do laco para que o teste a alcance.

    Com `JOB_RETENTION_SECONDS` em 0 (o padrao do self-host) nenhum projeto e
    nenhum upload sai por idade. A guarda nao e enfeite: sem ela, `now - mtime
    > 0` vale para TODO arquivo, e o 0 que quer dizer "nunca" apagaria tudo na
    primeira volta -- inclusive o upload do job que esta rodando.
    """
    por_idade = JOB_RETENTION_SECONDS > 0

    # Simple directory cleanup based on modification time
    # Check OUTPUT_DIR
    for job_id in os.listdir(OUTPUT_DIR) if por_idade else ():
        # Not a job: the thumbnails dir backs a StaticFiles mount, so
        # deleting it would 500 every /thumbnails request until reboot.
        if job_id == os.path.basename(THUMBNAILS_DIR):
            continue
        job_path = os.path.join(OUTPUT_DIR, job_id)
        if os.path.isdir(job_path):
            if now - os.path.getmtime(job_path) > JOB_RETENTION_SECONDS:
                print(f"🧹 Purging old job: {job_id}")
                shutil.rmtree(job_path, ignore_errors=True)
                if job_id in jobs:
                    del jobs[job_id]

    for job_id in _sweep_retained_sources(now):
        print(f"🧹 Dropped retained source for job {job_id}")

    # Hard disk cap. The time-based sweep above bounds the *age* of what
    # we keep, not its size: a burst of long videos can fill the volume
    # inside one retention window. Drop the oldest jobs until we're back
    # under the cap — clips are already archived to R2 and get restored
    # on demand, so this only costs a re-download.
    # (Neste fork nao ha R2: por isso o OUTPUT_MAX_GB nasce 0. Ver la.)
    _enforce_output_size_cap()
    _enforce_uploads_size_cap()

    # Agent upload slots: expire with their file (the file sweep below
    # removes it; a slot whose file is gone or too old is dropped).
    for uid in _sweep_pending_uploads(now):
        print(f"🧹 Expired agent upload slot {uid}")

    # Cleanup Uploads
    for filename in os.listdir(UPLOAD_DIR) if por_idade else ():
        file_path = os.path.join(UPLOAD_DIR, filename)
        try:
            if now - os.path.getmtime(file_path) > JOB_RETENTION_SECONDS:
                 os.remove(file_path)
        except Exception: pass


async def cleanup_jobs():
    """Background task to remove old jobs and files."""
    import time
    print("🧹 Cleanup task started.")
    while True:
        try:
            await asyncio.sleep(300) # Check every 5 minutes
            _limpar_uma_vez(time.time())
        except Exception as e:
            print(f"⚠️ Cleanup error: {e}")

async def process_queue():
    """Background worker to process jobs from the queue with concurrency limit."""
    print(f"🚀 Job Queue Worker started with {MAX_CONCURRENT_JOBS} concurrent slots.")
    while True:
        try:
            # Wait for a job (priority, seq, job_id) — lowest priority first.
            _priority, _seq, job_id = await job_queue.get()

            if _draining:
                # Leave it on disk for the next instance (manifest, no heartbeat).
                print(f"⏸️ Draining — leaving {job_id} for the next instance.")
                job_queue.task_done()
                continue

            # Acquire semaphore slot (waits if max jobs are running)
            await concurrency_semaphore.acquire()
            if _draining:
                concurrency_semaphore.release()
                job_queue.task_done()
                print(f"⏸️ Draining — leaving {job_id} for the next instance.")
                continue
            if job_id in _cancelled_jobs:
                # Cancelado enquanto esperava vaga. Sem isto ele so morreria
                # depois do Popen, e um video de uma hora comecaria a baixar
                # antes de alguem perceber que ninguem o queria mais.
                concurrency_semaphore.release()
                job_queue.task_done()
                print(f"🛑 Job cancelado antes de comecar: {job_id}")
                continue
            print(f"🔄 Acquired slot for job: {job_id}")
            _running_jobs.add(job_id)
            _touch_manifest(job_id)

            # Process in background task to not block the loop (allowing other slots to fill)
            asyncio.create_task(run_job_wrapper(job_id))
            
        except Exception as e:
            print(f"❌ Queue dispatch error: {e}")
            await asyncio.sleep(1)

# Monthly proxy bandwidth counter (in-memory; an alert threshold, not a bill —
# losing it on a deploy just means the alert re-arms from 0 mid-month).
_proxy_month = {"month": None, "bytes": 0, "alerted": False}
PROXY_ALERT_GB = 100


def _job_source_url(job) -> Optional[str]:
    """The ``-u`` argument of the job's main.py command, if it was a URL job."""
    cmd = list((job or {}).get('cmd') or [])
    # The command is ``python -u main.py -u <url>``: skip past the script
    # name first or the interpreter's own ``-u`` flag is what gets matched.
    start = next((i + 1 for i, a in enumerate(cmd) if str(a).endswith('main.py')), 0)
    for i in range(start, len(cmd) - 1):
        if cmd[i] in ('-u', '--url'):
            return cmd[i + 1]
    return None


async def _track_proxy_usage(job_id):
    job = jobs.get(job_id) or {}
    # Durable trail + Telegram page whenever the per-GB proxy carried bytes
    # (cloud mode only: self-host has no DB and pays nobody per GB).
    if BILLING_ENABLED and job.get('proxy_route'):
        try:
            from cloud import proxy_ledger as _pl
            await _pl.record_download(job_id, job.get('proxy_route'), _job_source_url(job))
        except Exception as e:
            print(f"⚠️ proxy ledger failed for {job_id}: {e}")
    nbytes = job.get('proxy_bytes') or 0
    if not nbytes:
        return
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    if _proxy_month["month"] != month:
        _proxy_month.update(month=month, bytes=0, alerted=False)
    _proxy_month["bytes"] += nbytes
    gb = _proxy_month["bytes"] / 1e9
    if gb >= PROXY_ALERT_GB and not _proxy_month["alerted"] and _alerts:
        _proxy_month["alerted"] = True
        try:
            await _alerts.send_admin_alert(
                "Proxy bandwidth threshold",
                f"Managed downloads have used {gb:.1f} GB of proxy bandwidth in {month} "
                f"(threshold {PROXY_ALERT_GB} GB). Review free-plan usage.",
            )
        except Exception as e:
            print(f"⚠️ Proxy alert failed: {e}")


async def run_job_wrapper(job_id):
    """Wrapper to run job and release semaphore.

    **Repoe o tenant do job antes de qualquer coisa** (bloco 4.2). Esta tarefa
    nasce no worker da fila, e nao na requisicao que submeteu o video -- entao
    ela NAO herda o `ContextVar` que a tranca preencheu, e sem isto todo job
    gravaria `sources`, `jobs` e `clips` no tenant do self-host. Um job do
    segundo tenant apareceria no projeto do primeiro.
    """
    job = jobs.get(job_id)
    db.usar_tenant((job or {}).get('tenant_id') or db.SELF_HOST_TENANT_ID)
    try:
        if job:
            await run_job(job_id, job)
    except Exception as e:
         print(f"❌ Job wrapper error {job_id}: {e}")
    finally:
        # The subprocess returned (success or genuine failure) — a terminal
        # state, so drop the resume manifest. It only survives if the container
        # was killed mid-run, which is exactly when we want to resume.
        _clear_resume_manifest(job_id)
        # Fecha a linha do job e grava os cortes (Fase 3, bloco 3.3). Antes do
        # arquivo em R2 e do webhook porque e o unico passo daqui que a Fase 3
        # precisa que exista: `publications` tem FK composta para `clips`.
        await _fechar_job_no_banco(job_id)
        # O corte que uma receita mandou fazer (7.5): os cortes vao para a
        # caixa de aprovacao do canal, ou direto para a agenda dele.
        await _automacao_depois_do_job(job_id)
        # O video que a receita de IA mandou criar (7.7): mesma caixa, mesma agenda.
        await _ia_depois_do_job(job_id)
        # A serie que pediu "agendar quando ficar pronta" (7.6).
        await _serie_depois_do_job(job_id)
        # O aviso no celular de quem mandou fazer (7.11).
        await _aviso_do_fim_do_job(job_id)
        # Settle the minute reservation (managed jobs only): commit on success,
        # release otherwise so the minutes go back to the user.
        await _settle_reservation(job_id)
        # Archive the completed clips to the user's durable R2 library (history).
        await _archive_managed_job(job_id)
        # Fire the caller's webhook (after archive, so durable links exist).
        await _notify_job_webhook(job_id)
        # Operational alerting for managed jobs (proxy out of credits / failures).
        await _record_job_alert(job_id)
        # Accumulate proxy bandwidth for the monthly cost alert.
        await _track_proxy_usage(job_id)
        # Tell the owner their clips are ready (managed jobs, once per job).
        await _notify_clips_ready(job_id)
        # Telegram pulse for high-signal activity (first clip / paid user).
        await _notify_clip_activity(job_id)
        # Always release semaphore and mark queue task done
        _running_jobs.discard(job_id)
        concurrency_semaphore.release()
        job_queue.task_done()
        print(f"✅ Released slot for job: {job_id}")


#: `jobs.status` do banco a partir do status em memoria. O upstream usa
#: `processing` onde a secao 7 usa `running`, e `cancelled` so entrou na coluna
#: na migracao `6d9f4b12e0c7` -- antes dela um job cancelado teria de ser
#: gravado como `failed`, que e a mentira que o cancelamento existe para nao
#: contar.
_STATUS_NO_BANCO = {
    'completed': 'completed',
    'failed': 'failed',
    'cancelled': 'cancelled',
    'processing': 'running',
    'queued': 'queued',
}


def _transcript_do_job(job_id):
    """A transcricao gravada pelo `main.py` no metadata do job, ou None.

    Um video sem fala grava `{"language": "none", "segments": []}`, que e
    diferente de nao achar o arquivo: no primeiro caso sabemos que nao ha
    palavra a indexar, no segundo nao sabemos nada. Os dois terminam com a
    faixa nula, mas so o primeiro e o desenho.
    """
    try:
        metas = glob.glob(os.path.join(OUTPUT_DIR, job_id, "*_metadata.json"))
        if not metas:
            return None
        with open(metas[0], 'r', encoding='utf-8') as f:
            data = json.load(f)
        return data.get('transcript') if isinstance(data, dict) else None
    except (OSError, ValueError) as e:
        print(f"⚠️  Transcricao de {job_id} ilegivel para o banco: {e}")
        return None


def _ler_json_da_pasta(job_id: str, nome: str) -> Optional[dict]:
    try:
        with open(os.path.join(OUTPUT_DIR, job_id, nome), encoding="utf-8") as f:
            dados = json.load(f)
        return dados if isinstance(dados, dict) else None
    except (OSError, ValueError):
        return None


def _serie_do_job(job_id):
    """O resumo da serie em partes (7.6) que o `main.py` gravou no metadata,
    ou None -- projeto de cortes, ou metadata ilegivel."""
    try:
        metas = glob.glob(os.path.join(OUTPUT_DIR, job_id, "*_metadata.json"))
        if not metas:
            return None
        with open(metas[0], 'r', encoding='utf-8') as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    serie = data.get('serie') if isinstance(data, dict) else None
    return serie if isinstance(serie, dict) and serie.get('id') else None


async def _fechar_job_no_banco(job_id):
    """Grava o desfecho do job e os cortes que ele produziu.

    Roda uma vez por job, no `finally` do wrapper, e nao a cada estagio: o
    marcador de estagio e consumido na **thread** que le o stdout do
    subprocesso, e escrever num engine async a partir dali seria complicar um
    caminho quente para registrar o que a barra de progresso ja mostra ao vivo.
    O que o banco precisa saber e onde o job parou -- e isso se sabe no fim.
    """
    job = jobs.get(job_id)
    if job is None:
        return
    status = _STATUS_NO_BANCO.get(job.get('status') or '', 'failed')
    await job_registry.marcar_job(
        job_id, status=status, marcador=job.get('stage'),
        error=(job.get('error') or None) if status == 'failed' else None,
        timings=_job_timings(job_id))
    if status != 'completed':
        return
    clips = (job.get('result') or {}).get('clips') or []
    if not clips:
        return
    # A transcricao vem do metadata em DISCO, e nao do `result` em memoria:
    # aquele dict e `{'clips', 'cost_analysis'}` e nunca teve transcricao. Com
    # a leitura errada a derivacao do indice de palavra devolveria (None, None)
    # para todo corte -- a coluna aceita nulo (video mudo), entao a tabela
    # encheria de nulo em silencio, sem um erro sequer.
    transcript = _transcript_do_job(job_id)
    arquivos = {i: os.path.basename((c or {}).get('video_url') or '')
                for i, c in enumerate(clips)
                if (c or {}).get('video_url')}
    gravados = await job_registry.registrar_clipes(
        job_id, clips, transcript=transcript, arquivos=arquivos)
    if gravados:
        print(f"🗃️  {gravados} corte(s) de {job_id} no banco")
    # O video de IA (7.7): o titulo e o roteiro, que a automacao le para nao
    # repetir o tema.
    if _e_criacao(job_id):
        roteiro = _ler_json_da_pasta(job_id, "roteiro.json")
        await criacoes.registrar_criacao(
            job_id, job.get('channel_id'), None,
            titulo=(roteiro or {}).get("titulo"), roteiro=roteiro)
    # A serie em partes (7.6): qual corte e qual parte. E o que deixa a agenda
    # postar na ordem e a playlist do YouTube montar a serie.
    serie = _serie_do_job(job_id)
    if serie:
        partes = await job_registry.registrar_serie(job_id, serie, clips)
        if partes:
            print(f"🧩 Serie \"{serie.get('nome') or job_id}\": {partes} parte(s) no banco")


async def _archive_managed_job(job_id):
    if not BILLING_ENABLED:
        return
    job = jobs.get(job_id) or {}
    if not job.get('user_id') or job.get('status') != 'completed':
        return
    clips = (job.get('result') or {}).get('clips') or []
    if not clips:
        return
    try:
        await cloud.videos.archive_job(job['user_id'], job_id, clips, job['output_dir'])
    except Exception as e:
        print(f"⚠️  R2 archive error for {job_id}: {e}")


def _archive_clip_edit_bg(job_id: str, clip_index: int, filename: str):
    """Fire-and-forget R2 re-archive of an edited clip (managed jobs only).

    Keeps the user's durable library (history/projects) pointing at the current
    version of each clip without blocking the edit response."""
    if not BILLING_ENABLED:
        return
    user_id = (jobs.get(job_id) or {}).get('user_id')
    if not user_id:
        return
    output_dir = os.path.join(OUTPUT_DIR, job_id)

    async def _run():
        try:
            await cloud.videos.archive_clip_edit(user_id, job_id, clip_index, output_dir, filename)
        except Exception as e:
            print(f"⚠️  R2 edit archive error for {job_id}: {e}")

    asyncio.create_task(_run())


async def _notify_clips_ready(job_id):
    """Email the owner when their clips finish — processing takes minutes, so
    this lets them close the tab. Once per job (email_sent flag)."""
    if not BILLING_ENABLED:
        return
    job = jobs.get(job_id) or {}
    if not job.get('user_id') or job.get('status') != 'completed' or job.get('email_sent'):
        return
    clips = (job.get('result') or {}).get('clips') or []
    if not clips:
        return
    job['email_sent'] = True
    try:
        from cloud.database import session as cloud_session
        from cloud.models import User
        from cloud.emails import send_clips_ready_email
        async with cloud_session() as s:
            user = await s.get(User, job['user_id'])
        if not user or not user.email:
            return
        title = clips[0].get('video_title_for_youtube_short') or clips[0].get('title') or "Your video"
        # #app opens the app itself. The bare frontend URL showed the marketing
        # landing to anyone whose browser had not already set the skip flag,
        # which is the wrong page for someone clicking "View my clips".
        await send_clips_ready_email(user.email, title, len(clips),
                                     f"{_cloud_config.settings.frontend_url}/#app")
    except Exception as e:
        print(f"⚠️  Clips-ready email error for {job_id}: {e}")


async def _notify_clip_activity(job_id):
    """Telegram pulse when a PAID user's clips are created. Free-tier activity
    (including first clips) is deliberately silent: at current signup volume it
    drowned the ops channel without being actionable.
    Telegram-only (best effort, no email)."""
    if not BILLING_ENABLED:
        return
    job = jobs.get(job_id) or {}
    if not job.get('user_id') or job.get('status') != 'completed':
        return
    clips = (job.get('result') or {}).get('clips') or []
    if not clips:
        return
    try:
        from cloud.database import session as cloud_session
        from cloud.models import User
        from cloud import metering
        async with cloud_session() as s:
            user = await s.get(User, job['user_id'])
            if not user:
                return
            sub = await metering._active_subscription(s, user.id)
        if sub is None:
            return
        title = clips[0].get('video_title_for_youtube_short') or clips[0].get('title') or "video"
        n = len(clips)
        await _alerts.send_telegram(
            f"🎬 Clips created\n{user.email} ({sub.plan}) — “{title}” ({n} clip{'s' if n != 1 else ''})")
    except Exception as e:
        print(f"⚠️  Clip-activity notify error for {job_id}: {e}")


# Markers that identify a line as an actual error rather than progress noise.
# "Error:" (capital E) catches raised exception lines — RuntimeError:,
# DownloadError:, GeminiBlockedError: — which "ERROR:" alone missed, leaving
# alerts with a bare "Traceback ... exit code 1" and no cause (prod 20-ago).
_ERROR_MARKERS = ("❌", "ERROR:", "Error:", "Traceback", "FATAL", "Exception",
                  "Process failed with exit code", "No metadata file generated",
                  "Execution error:",
                  # A clip render dies in two steps: reframe_v2 raises (it has
                  # no False return, only `return True`), main.py prints this
                  # and falls back to the v1 loop, and only if v1 ALSO fails
                  # does "❌ Clip N failed" appear. The ❌ line then carries
                  # v1's exception, not the one that started it, so without
                  # this marker the alert names the fallback and hides the
                  # cause. Both lines are wanted.
                  "Reframe v2 failed")


def _job_error_text(logs) -> str:
    """The lines that explain WHY a job failed, for the alert's classifier.

    The tail of the log is usually progress noise (scene detection, ffmpeg
    banners), which made alerts blame whatever word happened to be nearby —
    a silent upload got reported as a broken download path, and a Gemini blip
    as an ffmpeg problem. Pick the error-bearing lines instead, newest last.
    """
    # Per-attempt download warnings are only noise when a later attempt
    # RECOVERED: HD-direct fails on every job (banned server IP) and a static
    # proxy takes over, yet its "Video unavailable" made whole alerts read as
    # download outages when the job actually died in Gemini. When no attempt
    # succeeded, those lines carry the real cause and must stay.
    recovered = any("Download succeeded" in ln for ln in logs)
    hits = [ln for ln in logs
            if any(m in ln for m in _ERROR_MARKERS)
            and not (recovered and "Download attempt" in ln)]
    if not hits:
        return " ".join(logs[-10:])  # nothing recognisable — fall back to the tail
    return " ".join(hits[-6:])


async def _record_job_alert(job_id):
    if not BILLING_ENABLED:
        return
    job = jobs.get(job_id) or {}
    if not job.get('user_id'):
        return  # only track managed jobs
    ok = job.get('status') == 'completed'
    err = "" if ok else _job_error_text(job.get('logs', []))
    try:
        await _alerts.record_job_outcome(ok, err)
    except Exception as e:
        print(f"⚠️  Alert recording error for {job_id}: {e}")
    await _track_job_outcome(job, ok, err)


async def _track_job_outcome(job, ok, err):
    """Report the job to OpenPanel, with the user's job index.

    The index is what makes the retention question answerable: on 26-jul-2026,
    491 of 564 users who ever processed a video did it exactly once. Counting
    distinct users at index 1 versus index >= 2 measures whether the clip
    quality work moved that, which nothing in the stack could do before.

    Client-side analytics cannot cover this: a render finishes minutes later,
    often after the tab is closed, and ad-blockers eat a share of the rest.
    """
    try:
        from cloud import analytics as _an
        from sqlalchemy import text as _sa_text
        from cloud import database as _db
        user_id = job.get('user_id')
        job_index = None
        try:
            async with _db.session() as s:
                job_index = (await s.execute(_sa_text(
                    "select count(*) from usage_ledger "
                    "where user_id = :uid and job_type = 'process'"),
                    {"uid": user_id})).scalar()
        except Exception:
            pass  # an index we cannot read is not worth failing a job over
        clips = len(((job.get('result') or {}).get('clips')) or [])
        _an.track(
            "ClipsDelivered" if ok else "JobFailed",
            user_id=user_id,
            job_index=job_index,
            clips=clips if ok else None,
            plan=job.get('user_plan'),
            source="url" if job.get('url') else "upload",
            reason=(_alerts._classify_failure(err) if not ok and err else None),
        )
    except Exception as e:
        print(f"⚠️  Analytics error: {e}")


# --- Job completion webhooks --------------------------------------------------
# Agents and pipelines (n8n, cron, MCP clients) need push, not poll: a caller
# passes webhook_url on /api/process and gets one POST when the job reaches a
# terminal state. The URL goes through assert_public_url both at submit and at
# delivery time — the second check is what defeats DNS rebinding between them.
WEBHOOK_TIMEOUT = 10.0
WEBHOOK_RETRY_DELAYS = (0, 10, 60)  # seconds before each attempt


def _sign_webhook(body: bytes, secret: str) -> str:
    import hmac as _hmac
    import hashlib as _hashlib
    return "sha256=" + _hmac.new(secret.encode(), body, _hashlib.sha256).hexdigest()


async def _webhook_clip_entries(job_id, job):
    """The payload's clip list: absolute URLs, plus durable R2 links when the
    job was archived (a webhook consumer usually fetches later, after the
    1-hour local retention would have expired the /videos path)."""
    base = (job.get('base_url') or os.environ.get("PUBLIC_API_URL", "")).rstrip("/")
    clips = (job.get('result') or {}).get('clips') or []
    entries = []
    for i, clip in enumerate(clips):
        rel = clip.get('video_url') or ""
        entries.append({
            "index": i,
            "title": clip.get('title') or clip.get('video_title_for_youtube_short'),
            "video_url": f"{base}{rel}" if rel.startswith("/") and base else rel,
        })
    if BILLING_ENABLED and job.get('user_id'):
        try:
            from sqlalchemy import select as _select
            from cloud.database import session as cloud_session
            from cloud.models import UserVideo
            from cloud import storage as _storage
            async with cloud_session() as s:
                vids = list((await s.execute(
                    _select(UserVideo).where(UserVideo.job_id == job_id)
                )).scalars())
            for v in vids:
                if v.clip_index is not None and v.clip_index < len(entries):
                    entries[v.clip_index]["download_url"] = _storage.presigned_get(
                        v.r2_key, expires=24 * 3600)
        except Exception as e:
            print(f"⚠️ Webhook R2 links failed for {job_id}: {e}")
    return entries


async def _deliver_webhook(url, body: bytes, secret):
    headers = {"Content-Type": "application/json", "User-Agent": "OpenShorts-Webhook/1.0"}
    if secret:
        headers["X-OpenShorts-Signature"] = _sign_webhook(body, secret)
    from security_utils import assert_public_url, UnsafeURLError
    loop = asyncio.get_event_loop()
    for attempt, delay in enumerate(WEBHOOK_RETRY_DELAYS, 1):
        if delay:
            await asyncio.sleep(delay)
        try:
            # Re-resolve on every attempt: the submit-time check is stale by now.
            await loop.run_in_executor(None, assert_public_url, url)
            async with httpx.AsyncClient(timeout=WEBHOOK_TIMEOUT,
                                         follow_redirects=False) as client:
                resp = await client.post(url, content=body, headers=headers)
            if resp.status_code < 300:
                print(f"🪝 Webhook delivered to {url} (attempt {attempt})")
                return
            print(f"⚠️ Webhook attempt {attempt} to {url}: HTTP {resp.status_code}")
        except UnsafeURLError as e:
            print(f"🛑 Webhook URL no longer safe, dropping: {e}")
            return
        except Exception as e:
            print(f"⚠️ Webhook attempt {attempt} to {url} failed: {e}")
    print(f"❌ Webhook to {url} gave up after {len(WEBHOOK_RETRY_DELAYS)} attempts.")


async def _notify_job_webhook(job_id):
    """Fire the caller's webhook for a terminal job. Runs inside run_job_wrapper's
    finally AFTER the R2 archive, so durable links exist; the actual delivery
    (with its retry sleeps) is detached so the worker slot frees immediately."""
    job = jobs.get(job_id) or {}
    url = job.get('webhook_url')
    if not url or job.get('webhook_sent'):
        return
    job['webhook_sent'] = True
    completed = job.get('status') == 'completed'
    payload = {
        "event": "job.completed" if completed else "job.failed",
        "job_id": job_id,
        "status": job.get('status'),
        "clips": (await _webhook_clip_entries(job_id, job)) if completed else [],
    }
    if not completed:
        payload["error"] = _job_error_text(job.get('logs', []))[-500:]
    body = json.dumps(payload).encode()
    asyncio.create_task(_deliver_webhook(url, body, job.get('webhook_secret')))


async def _settle_reservation(job_id):
    if not BILLING_ENABLED:
        return
    job = jobs.get(job_id) or {}
    reservation_id = job.get('reservation_id')
    if not reservation_id:
        return
    try:
        if job.get('status') == 'completed':
            await cloud.metering.commit_reservation(reservation_id)
        else:
            await cloud.metering.release_reservation(reservation_id)
    except Exception as e:
        print(f"⚠️  Reservation settle error for {job_id}: {e}")

def _owned_by(record, uid: str) -> bool:
    owner = record.get('user_id') if isinstance(record, dict) else None
    return owner is not None and str(owner) == uid


def _rm_under(base_dir: str, relative: str):
    """Remove a file or directory, refusing anything that escapes ``base_dir``."""
    target = _safe_under(base_dir, relative)
    if not target or target == os.path.realpath(base_dir):
        return
    if os.path.isdir(target):
        shutil.rmtree(target, ignore_errors=True)
    else:
        try:
            os.remove(target)
        except OSError:
            pass


def _purge_local_jobs_for_user(user_id) -> int:
    """Delete this user's working files and in-memory records from local disk.

    Called by cloud/account.py when an account is erased. The durable copies
    live on R2 and are deleted there; these are the working files on the API's
    own disk, which would otherwise sit around until the one-hour cleanup sweep
    — and thumbnails not even then, because that sweep skips their directory.

    Two stores, because each records ownership differently:
      - clip jobs: the ``.owner`` file every managed job writes, so jobs
        recovered from disk after a restart (no in-memory record) count too;
      - thumbnail sessions (``output/thumbnails/<id>`` plus the source video in
        ``uploads/``): likewise in-memory only.

    Blocking: rmtree over gigabytes of video. Callers must run it in a thread.
    """
    uid = str(user_id)
    removed = 0

    job_ids = {jid for jid, job in list(jobs.items()) if _owned_by(job, uid)}
    thumbs_dir_name = os.path.basename(THUMBNAILS_DIR)
    try:
        entries = os.listdir(OUTPUT_DIR)
    except OSError:
        entries = []
    for job_id in entries:
        # Never a job, and it backs a StaticFiles mount: deleting the directory
        # itself 500s every /thumbnails request until the process restarts.
        if job_id == thumbs_dir_name:
            continue
        try:
            with open(os.path.join(OUTPUT_DIR, job_id, ".owner")) as f:
                if f.read().strip() == uid:
                    job_ids.add(job_id)
        except OSError:
            continue

    for job_id in job_ids:
        _rm_under(OUTPUT_DIR, job_id)
        jobs.pop(job_id, None)
        # Source uploads are named "<job_id>_<filename>" (see /api/process).
        for path in glob.glob(os.path.join(UPLOAD_DIR, f"{glob.escape(job_id)}_*")):
            try:
                os.remove(path)
            except OSError:
                pass
        removed += 1

    for sid, sess in list(thumbnail_sessions.items()):
        if not _owned_by(sess, uid):
            continue
        # Generated thumbnails are served publicly at /thumbnails/<id>/... and
        # nothing else ever deletes them.
        _rm_under(THUMBNAILS_DIR, sid)
        video_path = sess.get('video_path')
        if video_path:
            _rm_under(UPLOAD_DIR, os.path.basename(video_path))
        thumbnail_sessions.pop(sid, None)
        removed += 1

    if removed:
        print(f"🗑️  Purged {removed} local work item(s) for erased user {uid}.")
    return removed


@asynccontextmanager
async def lifespan(app: FastAPI):
    if _faz_backup():
        # Um "trazer" que o programa nao terminou (7.12), antes da lista.
        copias_fora.limpar_provisorias(OUTPUT_DIR)
    # Rehydrate finished jobs from disk before serving (survives restarts).
    _recover_jobs_from_disk()
    # Re-enqueue jobs that were mid-processing when we stopped (redeploy). Their
    # reservations must survive the orphan sweep so the resumed run can settle them.
    _resumed_reservation_ids = _resume_interrupted_jobs()
    # Deploy handover: claim the marker (any older instance sees it and drains),
    # keep watching it in case a newer one appears, keep looking for manifests
    # left behind, and drain instead of dying on docker stop.
    _write_instance_marker()
    _install_drain_signal_handler()
    asyncio.create_task(_handover_watch())
    asyncio.create_task(_resume_scan())
    asyncio.create_task(_laco_do_agendador())
    asyncio.create_task(_laco_de_metricas())
    asyncio.create_task(_laco_da_automacao())
    asyncio.create_task(_laco_dos_avisos())
    # O banco nasce no boot (Fase 2, bloco 2.3). O seed e idempotente e cria o
    # schema, o tenant fixo do self-host e o template padrao -- sem isto, a
    # primeira visita a aba de templates falharia com "no such table" numa
    # instalacao que nunca rodou `python db_seed.py`.
    #
    # **Falha aberto**: um banco quebrado nao pode impedir o resto da API de
    # subir, porque o pipeline inteiro ainda funciona sem ele. Quem for usar
    # templates recebe um 503 que diz o que rodar.
    if _faz_backup():
        await _copiar_antes_da_versao_nova()
    try:
        await db_seed.seed()
    except Exception as e:
        print(f"⚠️ Banco nao inicializado ({e}); a aba de templates vai pedir "
              f"`python db_seed.py`. O resto da API nao depende dele.")
    if _faz_backup():
        await _depois_da_volta()
        asyncio.create_task(_laco_do_backup())

    # Start worker and cleanup
    worker_task = asyncio.create_task(process_queue())
    cleanup_task = asyncio.create_task(cleanup_jobs())
    if BILLING_ENABLED:
        await cloud.setup_async(app, keep_reservation_ids=_resumed_reservation_ids)
        # Account erasure lives in cloud/, which can't import app.py; hand it the
        # one thing only this module can do — wipe the local working files.
        cloud.account.register_local_purge(_purge_local_jobs_for_user)
        # Nag on Telegram while the residential proxy is down/out of credits —
        # a single job-failure alert is easy to miss and ingest stays broken
        # until someone tops the balance up.
        asyncio.create_task(_alerts.proxy_watch_loop())
    yield
    # Cleanup (optional: cancel worker)

app = FastAPI(lifespan=lifespan)

# Cloud mode: attach middleware + routers at import time (before the app serves).
if BILLING_ENABLED:
    cloud.setup_sync(app)

# MCP server (/mcp): the pipeline as agent-callable tools. Works in both modes —
# cloud requires an osk_ API key, self-host keeps BYOK (see mcp_server.py).
import mcp_server as _mcp_server
app.include_router(_mcp_server.router)

# Enable CORS for frontend. Cloud mode locks this down to the configured origins.
#
# O self-host refletia QUALQUER origem, com credenciais, ate o painel ganhar
# endereco publico (Fase 6, 24-set-2026): agora so o site oficial e as paginas
# da propria maquina. A regra e as razoes estao em `origens.py`.
import inspect
import origens as _origens
_cors_extra = {}
# O navegador que ainda faz a pergunta de rede privada por preflight precisa
# ouvir o "pode" -- sem isso o preflight do site volta 400. E o argumento so
# existe no Starlette mais novo: a imagem de quem ja instalou pode ter um
# anterior, e ali ele derrubaria a API no boot, com o painel preso em
# "conectando ao servidor".
if "allow_private_network" in inspect.signature(CORSMiddleware.__init__).parameters:
    _cors_extra["allow_private_network"] = True
_REGEX_DAS_ORIGENS = _origens.regex_das_origens(_origens.origens_do_painel())
# CORS decide quem LE a resposta, nao quem MANDA o pedido: um formulario de
# qualquer site dispara um POST simples, sem preflight, e o `/api/process`
# recebe `Form`. Com a origem estrita, pedido que ALTERA alguma coisa e vem de
# uma pagina fora da lista e recusado antes de chegar ao endpoint (ver
# `tranca_da_api`). O ajudante liga (Fase 6.2): la o motor e so desta maquina,
# e o computador e de alguem que nunca vai ler este comentario. O Docker nao,
# por ora -- o painel aberto de OUTRO aparelho da rede passa pelo proxy do
# Vite com a origem daquele aparelho, que nenhuma lista preve.
_ORIGEM_ESTRITA = os.environ.get("CORTES_ORIGEM_ESTRITA") == "1"
app.add_middleware(
    CORSMiddleware,
    allow_origins=cloud.settings.allowed_origins if BILLING_ENABLED else [],
    allow_origin_regex=None if BILLING_ENABLED else _REGEX_DAS_ORIGENS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # Without this the browser hides them from fetch(), so the clip download had
    # no total to measure against and could not show progress. Safelisted or not,
    # they only become readable to JS once they are named here.
    expose_headers=["Content-Length", "Content-Range", "Accept-Ranges"],
    **_cors_extra,
)

# Mount static files for serving videos. A miss under /videos/<job_id>/ first
# tries to bring the job back from R2 (see restoring_static.py): the players
# of a reopened project used to 404 while the transcript requests were still
# restoring it. Late-bound lambda: the restorer is defined further down.
from restoring_static import RestoringStaticFiles
import media_auth
app.mount("/videos", RestoringStaticFiles(
    directory=OUTPUT_DIR,
    guard=media_auth.is_servable,
    restorer=lambda job_id: _restore_for_public_path(job_id)), name="videos")

# Mount static files for serving thumbnails
THUMBNAILS_DIR = os.path.join(OUTPUT_DIR, "thumbnails")
os.makedirs(THUMBNAILS_DIR, exist_ok=True)
app.mount("/thumbnails", StaticFiles(directory=THUMBNAILS_DIR), name="thumbnails")


def _safe_under(base_dir: str, user_rel_path: str) -> Optional[str]:
    """Resolve ``user_rel_path`` under ``base_dir`` and reject path traversal.

    Returns the absolute path only if it stays inside ``base_dir`` (after
    following ``..``); otherwise None. Used to sanitize client-supplied file
    references so ``../../.env`` can't escape the output directories.
    """
    base = os.path.realpath(base_dir)
    target = os.path.realpath(os.path.join(base, user_rel_path))
    if target == base or target.startswith(base + os.sep):
        return target
    return None

class ProcessRequest(BaseModel):
    url: str

# Masks user:password credentials embedded in any URL (e.g. the residential
# proxy URL that yt-dlp echoes in its verbose debug output) before the line is
# ever printed to the server console or stored in the job log.
_CREDENTIAL_URL_RE = re.compile(r'(\w+://)[^:/@\s]+:[^@/\s]+@')


def _scrub_secrets(line: str) -> str:
    return _CREDENTIAL_URL_RE.sub(r'\1***:***@', line)


# Cloud users don't need (and shouldn't see) implementation details: the ingest
# plumbing (proxy / downloader / cookies) OR which AI model powers it, token
# usage and cost. These are dropped from the client view even when the line is
# emoji-prefixed. Never applied under DEBUG_LOGS (local dev sees everything).
_SENSITIVE_LOG_RE = re.compile(
    # Ingest plumbing
    r'proxy|yt[-_ ]?dlp|youtube-?dl|cookie|residential|po[_ ]?token'
    r'|player_client|extractor|\bdownload|descarg'
    # AI model / provider / cost / pipeline internals
    r'|gemini|openai|anthropic|\bflash\b|\bmodel\b|token|thinking'
    r'|\bcost\b|\$\s*[0-9]|scoring window|shortlist',
    re.IGNORECASE,
)


class LinhasDoLog(list):
    """O log de um job, que lembra QUANDO cada linha chegou.

    O painel carimbava cada linha com `new Date()` NA HORA DE DESENHAR, entao
    todas saiam com a mesma hora -- a de quem estava olhando (22-set-2026: "a
    contagem de minutos nao passa"). A hora certa so existe aqui, no instante em
    que a linha chega do subprocesso; depois disso ela nao esta em lugar nenhum.

    Continua sendo uma lista de texto porque ha leitores que tratam o log assim
    (`_job_error_text`, o MCP, os testes). A hora vai num atributo ao lado, e so
    quem quer le. Uma lista comum posta no lugar desta nao quebra nada: o
    `/api/status` manda `log_times` nulo e a tela mostra a linha sem hora --
    melhor sem hora do que com a hora errada, que era o defeito.
    """

    def __init__(self, linhas=()):
        super().__init__(linhas)
        self.tempos = [time.time()] * len(self)

    def append(self, linha):
        super().append(linha)
        self.tempos.append(time.time())

    def extend(self, linhas):
        linhas = list(linhas)
        super().extend(linhas)
        self.tempos.extend([time.time()] * len(linhas))

    def __iadd__(self, linhas):
        # `+=` numa lista vai direto ao C e nao passaria pelo `extend` acima.
        self.extend(linhas)
        return self

    def __reduce__(self):
        # copy/pickle: sem isto o `copy` repoe o atributo ANTES dos itens, e o
        # `append` acima dobraria a lista de horas -- a da ORIGINAL, que uma
        # copia rasa compartilha.
        return (_linhas_do_log, (list(self), list(self.tempos)))


def _linhas_do_log(linhas, tempos):
    novas = LinhasDoLog(linhas)
    novas.tempos = list(tempos)
    return novas


def _log_com_horas(logs):
    """`(linhas, horas)`, as duas do mesmo tamanho; `horas` e None sem carimbo.

    O log cresce enquanto e lido (a thread do subprocesso continua escrevendo),
    entao as duas saem de UMA foto, e o texto e fotografado primeiro: no
    `append` ele entra antes da hora, logo nunca ha hora de linha que a foto nao
    tem. O contrario acontece -- um poll que caia entre os dois passos ve uma
    linha sem hora -- e ela vai com None nesse poll e ganha a hora no seguinte.
    """
    linhas = list(logs)
    tempos = getattr(logs, "tempos", None)
    if tempos is None:
        return linhas, None
    tempos = [round(t, 1) for t in list(tempos)[:len(linhas)]]
    return linhas, tempos + [None] * (len(linhas) - len(tempos))


def _visible_logs(logs):
    """Logs to surface to the client.

    Self-host (BILLING off) shows the full pipeline output so people running
    their own instance can debug. Cloud shows a curated whitelist view
    (log_view.friendly_logs): plain progress for normal users — transcription
    percentage, clip counters — with no file paths, model names or pipeline
    internals.

    DEBUG_LOGS=true forces the full output even under billing — for local dev
    where you run in paid mode but still want the raw logs.
    """
    if not BILLING_ENABLED or DEBUG_LOGS:
        return logs
    from log_view import friendly_logs
    return friendly_logs(logs)


def enqueue_output(out, job_id):
    """Reads output from a subprocess and appends it to jobs logs."""
    try:
        for line in iter(out.readline, b''):
            # `replace` e nao o estrito: um byte fora do UTF-8 (a saida de um
            # ffmpeg no Windows, um nome de arquivo) levantava aqui, o laco
            # acabava e ninguem mais esvaziava o cano -- o `main.py` travava na
            # proxima escrita, com o job "processando" para sempre.
            decoded_line = _scrub_secrets(line.decode('utf-8', 'replace').strip())
            if decoded_line:
                # Internal marker from main.py's downloader, not a log line.
                # Internal marker: a clip finished its whole chain and this is
                # the file to serve for it. Consumed here like PROXY_BYTES so it
                # never reaches the user's log.
                # Marcadores do carregamento (7.2): a duracao da fonte, a etapa
                # de cada corte e os quadros do enquadramento. Consumidos aqui
                # como o CLIP_READY; um marcador estragado tambem nao chega ao
                # log -- ele so atrapalharia quem le.
                evento = progresso.ler(decoded_line)
                if evento is not None:
                    job = jobs.get(job_id)
                    if job is not None and evento[0] == "fonte":
                        job['fonte_s'], job['serie_job'] = evento[1], evento[2]
                    elif job is not None and evento[0] in ("fase", "quadros"):
                        progresso.aplicar(job.setdefault('cortes_progresso', {}), evento)
                    continue
                if decoded_line.startswith("CLIP_READY "):
                    try:
                        _, index, filename = decoded_line.split(" ", 2)
                        if job_id in jobs:
                            jobs[job_id].setdefault('ready_files', {})[int(index)] = filename
                    except ValueError:
                        pass
                    continue
                if decoded_line.startswith(_STAGE_MARKER):
                    # Marcador de `job_metrics.stage()`, na forma
                    # `__STAGE__BEGIN 01_ingest`. Consumido aqui como o
                    # CLIP_READY: move a barra e nunca chega ao log do usuario.
                    partes = decoded_line[len(_STAGE_MARKER):].split(" ", 1)
                    if len(partes) == 2 and partes[0] == "BEGIN" and job_id in jobs:
                        jobs[job_id]['stage'] = partes[1].strip()
                    continue
                if decoded_line.startswith("PROXY_BYTES="):
                    try:
                        if job_id in jobs:
                            jobs[job_id]['proxy_bytes'] = int(decoded_line.split("=", 1)[1])
                    except ValueError:
                        pass
                    continue
                if decoded_line.startswith("PROXY_ROUTE="):
                    # Which download attempt won and why the free ones failed;
                    # persisted at job end (cloud/proxy_ledger). Not shown to clients.
                    try:
                        from cloud import proxy_ledger as _pl
                        route = _pl.parse_route_line(decoded_line)
                        if route is not None and job_id in jobs:
                            jobs[job_id]['proxy_route'] = route
                    except Exception:
                        pass
                    continue
                print(f"📝 [Job Output] {decoded_line}")
                if job_id in jobs:
                    jobs[job_id]['logs'].append(decoded_line)
    except Exception as e:
        print(f"Error reading output for job {job_id}: {e}")
    finally:
        out.close()

async def run_job(job_id, job_data):
    """Executes the subprocess for a specific job."""
    
    cmd = job_data['cmd']
    env = job_data['env']
    output_dir = job_data['output_dir']
    
    jobs[job_id]['status'] = 'processing'
    jobs[job_id]['logs'].append("Job started by worker.")
    # `processing` na memoria e `running` no banco: a lista da secao 7 e quem
    # nomeia a coluna, e traduzir aqui e mais barato que uma migracao para
    # acomodar o vocabulario do upstream.
    await job_registry.marcar_job(job_id, status='running')
    # O modelo de transcricao sobe na placa enquanto o job ainda baixa o video
    # (ver `asr_residente.py`). Aqui e nao no `/api/process` para cobrir tambem
    # o job retomado depois de um restart e o que esperava vaga na fila.
    await asyncio.to_thread(asr_residente.garantir, "video")
    print(f"🎬 [run_job] Executing command for {job_id}: {' '.join(cmd)}")
    # O carregamento com numero (7.2): o `main.py` so fala dos quadros e das
    # etapas de cada corte com a variavel ligada, e o relogio do tempo estimado
    # comeca aqui -- e o mesmo ponto em que o `job_metrics` do subprocesso
    # comeca a contar a parede que a estimativa usa. Um job retomado recomeca
    # a conta, como recomeca o trabalho.
    env = {**env, progresso.VARIAVEL: "1"}
    jobs[job_id]['inicio_processamento'] = time.time()
    for chave in ('cortes_progresso', 'fonte_s', 'serie_job', 'previsao', 'medidos'):
        jobs[job_id].pop(chave, None)
    
    try:
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, # Merge stderr to stdout
            env=env,
            cwd=os.getcwd(),
            # Grupo de processos proprio: o `main.py` abre ffmpeg, e matar so ele
            # deixava esses filhos orfaos, gravando na pasta de um projeto que
            # acabou de ser cancelado ou apagado. Ver `_terminar_processo`.
            start_new_session=True,
        )
        # Publica o handle para que `/api/jobs/{id}/cancel` tenha o que matar.
        # Um job cancelado enquanto esperava vaga na fila ja chega aqui na lista
        # de cancelados: mata-se antes de deixar processar um video inteiro.
        _job_processes[job_id] = process
        if job_id in _cancelled_jobs:
            _terminar_processo(process)
        
        # We need to capture logs in a thread because Popen isn't async
        t_log = threading.Thread(target=enqueue_output, args=(process.stdout, job_id))
        t_log.daemon = True
        t_log.start()
        
        # Async wait for process with incremental updates
        start_wait = time.time()
        last_heartbeat = time.time()
        while process.poll() is None:
            await asyncio.sleep(2)
            if time.time() - last_heartbeat >= HEARTBEAT_EVERY:
                _touch_manifest(job_id)
                last_heartbeat = time.time()
            
            # Check for partial results every 2 seconds
            # Look for metadata file
            try:
                json_files = glob.glob(os.path.join(output_dir, "*_metadata.json"))
                if json_files:
                    target_json = json_files[0]
                    # Read metadata (it might be being written to, so simple try/except or just read)
                    # Use a lock or just robust read? json.load might fail if file is partial.
                    # Usually main.py writes it once at start (based on my review).
                    if os.path.getsize(target_json) > 0:
                        with open(target_json, 'r') as f:
                            data = json.load(f)
                            
                        base_name = os.path.basename(target_json).replace('_metadata.json', '')
                        clips = data.get('shorts', [])
                        cost_analysis = data.get('cost_analysis')
                        
                        # Check which clips actually exist on disk
                        # Only clips main.py has announced as finished. It names
                        # the file itself, so a clip shows up WITH its hook and
                        # captions instead of as the bare reframe, and it is never
                        # served while ffmpeg is still writing it. A clip whose
                        # marker never arrives (it failed) simply stays hidden
                        # until the job ends and the result is rebuilt from disk.
                        ready_files = (jobs.get(job_id) or {}).get('ready_files') or {}
                        ready_clips = []
                        for i, clip in enumerate(clips):
                             clip['clip_index'] = i
                             clip_filename = ready_files.get(i)
                             if not clip_filename:
                                 continue
                             clip_path = os.path.join(output_dir, clip_filename)
                             if os.path.exists(clip_path) and os.path.getsize(clip_path) > 0:
                                 clip['video_url'] = f"/videos/{job_id}/{clip_filename}"
                                 ready_clips.append(clip)
                        
                        if ready_clips:
                             jobs[job_id]['result'] = {'clips': ready_clips, 'cost_analysis': cost_analysis}
            except Exception as e:
                # Ignore read errors during processing
                pass

        returncode = process.returncode
        
        if returncode == 0:
            jobs[job_id]['status'] = 'completed'
            jobs[job_id]['logs'].append("Process finished successfully.")
            
            # Find result JSON
            json_files = glob.glob(os.path.join(output_dir, "*_metadata.json"))
            if not json_files:
                # Backward-compat rescue if outputs were written to OUTPUT_DIR root
                if _relocate_root_job_artifacts(job_id, output_dir):
                    json_files = glob.glob(os.path.join(output_dir, "*_metadata.json"))
            if json_files:
                target_json = json_files[0] 
                with open(target_json, 'r') as f:
                    data = json.load(f)
                
                # Enhance result with video URLs
                base_name = os.path.basename(target_json).replace('_metadata.json', '')
                clips = data.get('shorts', [])
                cost_analysis = data.get('cost_analysis')

                rendered, missing = _clips_actually_rendered(
                    job_id, output_dir, base_name, clips)
                if not rendered:
                    # Nothing to hand over: fail the job so _settle_reservation
                    # releases the minutes instead of committing them.
                    jobs[job_id]['status'] = 'failed'
                    jobs[job_id]['logs'].append(
                        "No clips could be rendered from this video.")
                else:
                    if missing:
                        jobs[job_id]['logs'].append(
                            f"⚠️ {missing} of {len(clips)} clips failed to render.")
                    jobs[job_id]['result'] = {'clips': rendered, 'cost_analysis': cost_analysis}
            else:
                 jobs[job_id]['status'] = 'failed'
                 jobs[job_id]['logs'].append("No metadata file generated.")
        elif job_id in _cancelled_jobs:
            # Um processo morto por SIGTERM/SIGKILL volta com codigo != 0, o que
            # sem esta ramificacao viraria "falhou" na tela de quem acabou de
            # clicar em cancelar. Cancelado e um desfecho, nao um erro.
            jobs[job_id]['status'] = 'cancelled'
            jobs[job_id]['logs'].append("Job cancelado pelo usuário.")
        else:
            jobs[job_id]['status'] = 'failed'
            jobs[job_id]['logs'].append(_scrub_secrets(f"Process failed with exit code {returncode}"))

    except Exception as e:
        if job_id in _cancelled_jobs:
            jobs[job_id]['status'] = 'cancelled'
            jobs[job_id]['logs'].append("Job cancelado pelo usuário.")
        else:
            jobs[job_id]['status'] = 'failed'
            # Exception text can embed URLs with credentials (e.g. the proxy URL
            # inside a yt-dlp/httpx error) — scrub before it reaches client logs.
            jobs[job_id]['logs'].append(_scrub_secrets(f"Execution error: {str(e)}"))
    finally:
        # O handle morre com o job, em qualquer desfecho. Deixa-lo para tras
        # faria o proximo cancelamento mirar num processo que ja nao existe.
        _job_processes.pop(job_id, None)

#: Pedidos que nao querem dizer "alguem esta usando": o proprio `/health`, o
#: `/api/config` que o ajudante pergunta para saber quem atende a porta, e o
#: aviso que o painel ABERTO manda a cada 2 min para segurar o whisper na
#: placa -- um painel esquecido numa aba nao e alguem trabalhando.
_SEM_ATIVIDADE = ("/health", "/api/config", "/api/asr/aquecer")
_ultima_atividade = time.monotonic()


def _marcar_atividade(caminho: str) -> None:
    global _ultima_atividade
    if not caminho.startswith(_SEM_ATIVIDADE):
        _ultima_atividade = time.monotonic()


def _jobs_ativos() -> int:
    return sum(1 for j in list(jobs.values())
               if j.get('status') in ('queued', 'processing'))


@app.get("/health")
async def health():
    """Lightweight liveness probe for uptime monitoring.

    Diz tambem se da para reiniciar o motor agora (ajudante, Fase 6.2): a
    atualizacao sozinha so troca o codigo com nenhum job na fila e ninguem
    mexendo no painel ha alguns minutos -- um legenda sendo queimada e um
    pedido sincrono, que nao aparece como job.
    """
    return {"status": "ok", "jobs_ativos": _jobs_ativos(),
            "ocioso_s": round(time.monotonic() - _ultima_atividade)}


@app.get("/health/ready")
async def health_ready():
    """Readiness probe for the Docker HEALTHCHECK (Dockerfile). Traefik's docker
    provider drops a container from the load balancer as soon as it turns
    unhealthy, so answering 503 from the moment SIGTERM arrives pulls this
    instance out of rotation while it can still serve, instead of after its
    socket is gone. Only SIGTERM flips it: a drain triggered by the instance
    marker starts while the new container is still booting, and going
    unready then would leave nobody routable."""
    if _stopping:
        return JSONResponse({"status": "stopping"}, status_code=503)
    return {"status": "ready"}

def _cascade_config() -> Optional[dict]:
    """Resumo da cascata de LLM para o painel, ou None quando nao ha nenhuma.

    O painel usa `config.localLlm` para decidir se ainda precisa pedir a chave
    do Gemini (`geminiOk` em App.jsx). Com a cascata configurada por
    qualquer chave de provedor de texto (GROQ_API_KEY, NVIDIA_API_KEY...), ele
    nao precisa.
    """
    try:
        d = llm_cascade.describe()
    except Exception:
        return None
    if not d.get("providers"):
        return None
    first = d["providers"][0]
    return {"provider": "cascade", "model": first["model"],
            "baseUrl": first["label"], "cascade": d}


#: Uma vez, ao subir: e o codigo que SUBIU que importa, e nao o que um `git
#: pull` sem reinicio deixou no disco (ver versao_do_motor.py).
_MOTOR = versao_do_motor.descobrir()


@app.get("/api/config")
async def get_config():
    return {
        "youtubeUrlEnabled": not DISABLE_YOUTUBE_URL,
        "billingEnabled": BILLING_ENABLED,
        # A auth nao tem flag: ela esta ativa quando algum usuario tem senha.
        # O painel usa isto para decidir entre a tela de login e a de bootstrap
        # -- e para nao pedir senha numa instalacao que nunca quis auth.
        "authAtiva": await _auth_ativa(),
        "googleAuthEnabled": bool(BILLING_ENABLED and cloud.settings.google_auth_enabled),
        "jobRetentionSeconds": JOB_RETENTION_SECONDS,
        # Self-host only: tells the dashboard the Gemini key is optional
        # because the moment picker runs on an OpenAI-compatible server.
        "localLlm": None if BILLING_ENABLED else (
            llm_backend.describe() or _cascade_config()),
        # A versao deste motor e de onde ele roda (ajudante, docker, codigo).
        # O site compara com a versao publicada e avisa quando ficou para
        # tras, com o botao que chama `/api/motor/atualizar`.
        "motor": _MOTOR,
        # Se o motor tem chave do Gemini (do .env ou colada nas
        # Configuracoes). O painel bloqueava o YouTube Studio e a edicao por IA
        # quando o NAVEGADOR nao tinha a chave -- e desde as chaves no motor
        # (chaves_ia.py) ela pode morar so aqui.
        "geminiNoMotor": bool((os.environ.get("GEMINI_API_KEY") or "").strip()),
        # Este motor sabe fazer serie em partes (7.6). O site e publicado antes
        # de o programa de quem usa ser atualizado, e um motor de antes da 7.6
        # IGNORA o campo `serie` do `/api/process`: a pessoa pediria 60 partes
        # e receberia cinco cortes escolhidos pela IA, sem erro nenhum. Sem
        # esta marca, o formulario manda atualizar em vez de enviar.
        "series": True,
        # Este motor sabe criar video por IA no estilo do canal (7.7). Um motor
        # anterior responde 404 no `/api/criacoes`; a marca deixa o painel
        # dizer "atualize" antes, na tela, em vez de depois do clique.
        "criacao": True,
        # Este motor sabe fazer video longo (7.8): o episodio de IA horizontal e
        # a compilacao dos cortes. Um motor anterior IGNORA o `formato` do
        # `/api/criacoes` e faria um video curto no lugar do episodio.
        "video_longo": True,
        # Este motor tem a frota de aparelhos (7.9). Um motor anterior responde
        # 404 no `/api/frota`, e a pagina diz para atualizar.
        "frota": True,
        # O que este motor sabe fazer na qualidade do corte (7.2). Um motor
        # anterior IGNORA os campos novos do `/api/process` -- o video sairia
        # com os silencios, sem erro nenhum --, entao o painel so oferece o que
        # esta aqui.
        "qualidade": {"silencios": True, "modelo": True,
                      "estilos": list(template_doc.PRESETS_DE_LEGENDA),
                      # O `/api/status` traz `cortes` e `previsao`.
                      "progresso": True,
                      # `emojis` no `/api/process` e no `/api/subtitle`.
                      "emojis": True},
        # Este motor faz a copia de seguranca (7.12). Um anterior responde 404 no
        # `/api/backup`, e a tela diz para atualizar.
        "backup": True,
    }


# --- As chaves de IA pelas Configuracoes do site (25-set-2026) -------------------
@app.get("/api/chaves")
async def ver_chaves():
    """Que chaves o motor tem, de onde vieram e os ultimos 4 caracteres --
    nunca a chave inteira. Ver `chaves_ia.py`."""
    return {"variaveis": CHAVES.estado()}


@app.post("/api/chaves")
async def trocar_chaves(request: Request):
    """Guarda as chaves coladas no site (texto) e tira as removidas (null).

    Cada chave nova e conferida com o provedor ANTES de ser guardada: a que ele
    recusa (401) nao entra, e o painel diz qual foi. Qualquer outra resposta --
    fila cheia, sem internet, resposta estranha -- guarda mesmo assim e diz que
    nao deu para confirmar: um provedor fora do ar nao pode impedir alguem de
    colar a chave. So JSON (`_exigir_json`); com a auth ativa, so o dono.
    """
    _exigir_json(request)
    if await _auth_ativa():
        await exigir_dono_da_instalacao(request)
    try:
        corpo = await request.json()
    except ValueError:
        raise HTTPException(status_code=400, detail="Corpo invalido.")
    mudancas = corpo.get("chaves") if isinstance(corpo, dict) else None
    if not isinstance(mudancas, dict) or not mudancas:
        return JSONResponse(status_code=422, content={"detail": {"erro": "vazio"}})
    try:
        limpas = chaves_ia.limpar_pedido(mudancas)
    except chaves_ia.ChaveInvalida as e:
        return JSONResponse(status_code=422, content={"detail": {
            "erro": e.codigo, "variavel": e.variavel}})

    como_vao_ficar = {v: CHAVES.valor(v) for v in chaves_ia.VARIAVEIS}
    como_vao_ficar.update({v: (x or "") for v, x in limpas.items()})
    testes = {}
    for variavel in chaves_ia.provedores_a_testar(limpas):
        testes[variavel] = await asyncio.to_thread(
            chaves_ia.testar, variavel, como_vao_ficar)
        if testes[variavel]["resultado"] == "recusada":
            return JSONResponse(status_code=422, content={"detail": {
                "erro": "recusada", "variavel": variavel,
                "status": testes[variavel]["status"]}})
    try:
        CHAVES.trocar(limpas)
    except OSError as e:
        print(f"⚠️ [chaves] nao consegui gravar {CHAVES.arquivo}: {type(e).__name__}", flush=True)
        return JSONResponse(status_code=500, content={"detail": {"erro": "gravar"}})
    guardadas = sorted(v for v, x in limpas.items() if x)
    tiradas = sorted(v for v, x in limpas.items() if not x)
    # Os NOMES das variaveis, nunca os valores.
    print(f"🔑 Chaves de IA pelo site: guardadas {guardadas or '-'}, tiradas {tiradas or '-'}.",
          flush=True)
    return {"variaveis": CHAVES.estado(), "testes": testes}


# --- O motor se atualiza pelo botao do site (25-set-2026) ------------------------
#: O commit com que este motor SUBIU. So no Docker, que tem o git: o botao mede
#: a distancia entre o que RODA e o publicado, e nao entre o disco e o
#: publicado (ver atualizar_motor.py).
_MOTOR_COMMIT = (atualizar_motor.commit_de(versao_do_motor.RAIZ)
                 if _MOTOR.get("origem") == "docker" else None)
_TRAVA_DA_ATUALIZACAO = asyncio.Lock()
#: Posto quando o motor se atualizou e vai reiniciar: o SIGTERM que vem a
#: seguir nao espera os 20 s do proxy (`_install_drain_signal_handler`), que
#: sao do deploy em nuvem -- aqui so ha a pessoa esperando o painel voltar.
_reinicio_pedido = False


def _sinal_ao_processo_1() -> None:
    try:
        os.kill(1, signal.SIGTERM)
    except OSError as e:
        print(f"⚠️ Nao consegui reiniciar o motor ({e}). Rode atalhos\\atualizar.bat "
              f"na pasta do projeto.", flush=True)


def _reiniciar_o_container(
        motivo: str = "Motor atualizado pelo site: reiniciando para valer o codigo novo."
) -> None:
    """Pede ao processo 1 (o uvicorn do compose, ver
    `atualizar_motor.subiu_pelo_compose`) que pare. O `restart: unless-stopped`
    sobe o container de novo, com o codigo novo. Um segundo de folga para a
    resposta chegar ao navegador antes."""
    global _reinicio_pedido
    _reinicio_pedido = True
    print(f"🔄 {motivo}", flush=True)
    asyncio.get_running_loop().call_later(1.0, _sinal_ao_processo_1)


def _exigir_json(request: Request) -> None:
    """So `Content-Type: application/json`, conferido a mao.

    Um pedido JSON de outra origem exige o preflight do CORS, que so as paginas
    do painel passam (`origens.py`). Mas o FastAPI le como JSON um corpo SEM
    tipo -- e um `fetch` `no-cors` de qualquer site consegue manda-lo, sem
    preflight --, entao declarar um corpo nao bastaria."""
    tipo = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
    if tipo != "application/json":
        raise HTTPException(status_code=415, detail="Mande o pedido como JSON.")


def _recusa_da_atualizacao(situacao: str, causa: str, motivo: str, **extra) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": {
        "situacao": situacao, "causa": causa, "motivo": motivo, **extra}})


@app.post("/api/motor/atualizar")
async def atualizar_o_motor(request: Request):
    """O botao "Atualizar agora" do aviso de motor desatualizado.

    No Docker, baixa a `main`, avanca o checkout e reinicia o container; no
    ajudante, deixa o pedido para a bandeja, que troca de versao do jeito de
    sempre (verificacao e volta atras). Ver `atualizar_motor.py`. So aceita
    JSON (`_exigir_json`).
    """
    _exigir_json(request)
    # O motor e um so para todas as contas da instalacao: reinicia-lo e do dono.
    if await _auth_ativa():
        await exigir_dono_da_instalacao(request)

    origem = _MOTOR.get("origem")
    if origem == "ajudante":
        caminho = os.environ.get("CORTES_PEDIDO_DE_ATUALIZACAO")
        if not caminho:
            return _recusa_da_atualizacao(
                "recusado", "sem_bandeja", "este motor nao foi aberto pelo ajudante")
        try:
            atualizar_motor.pedir_ao_ajudante(caminho)
        except OSError as e:
            return _recusa_da_atualizacao(
                "recusado", "sem_pedido", f"nao consegui deixar o pedido ({e})")
        print("🔄 O site pediu para atualizar: o ajudante troca de versao assim que "
              "nenhum video estiver sendo processado.", flush=True)
        return JSONResponse(status_code=202, content={"situacao": "pedido"})
    if origem != "docker":
        return _recusa_da_atualizacao(
            "recusado", "codigo", "este motor roda direto do codigo: atualize com "
            "git pull e reinicie")

    if _reinicio_pedido:
        return JSONResponse(status_code=202, content={"situacao": "reiniciando"})
    if _jobs_ativos():
        return _recusa_da_atualizacao(
            "ocupado", "jobs", "ha video sendo processado; espere terminar")
    if _TRAVA_DA_ATUALIZACAO.locked():
        return _recusa_da_atualizacao(
            "ocupado", "atualizando", "o motor ja esta se atualizando")
    if not atualizar_motor.subiu_pelo_compose():
        return _recusa_da_atualizacao(
            "recusado", "fora_do_compose", "este motor nao foi aberto pelos atalhos do "
            "projeto, e o botao nao sabe reinicia-lo")
    async with _TRAVA_DA_ATUALIZACAO:
        resultado = await asyncio.to_thread(
            atualizar_motor.atualizar_docker, versao_do_motor.RAIZ, _MOTOR_COMMIT)
    situacao = resultado.get("situacao")
    print(f"🔄 Atualizar pelo site: {resultado}", flush=True)
    if situacao == "atualizou":
        _reiniciar_o_container()
        return JSONResponse(status_code=202, content=resultado)
    if situacao == "atualizado":
        return resultado
    return JSONResponse(status_code=409, content={"detail": resultado})

@app.post("/api/asr/aquecer")
async def aquecer_transcricao():
    """Sobe o modelo de transcricao na placa, se ainda nao estiver (24-set-2026).

    O painel chama ao abrir e a cada poucos minutos enquanto esta aberto: e
    esse sinal que segura o modelo carregado, e a falta dele por
    `ASR_RESIDENTE_OCIOSO_MIN` que o solta. Nunca espera a carga -- um ping
    curto e, se ninguem responder, o `Popen` do processo residente. Ver
    `asr_residente.py`.
    """
    return {"estado": await asyncio.to_thread(asr_residente.garantir, "painel aberto")}


async def _probe_youtube_quality(url: str) -> dict:
    """Run quality_probe.py in a worker thread; {} on any failure (fail-open)."""
    def _run():
        try:
            proc = subprocess.run(
                [sys.executable, QUALITY_PROBE_SCRIPT, "--url", url],
                capture_output=True, timeout=75,
            )
            return json.loads(proc.stdout.decode(errors="replace").strip() or "{}")
        except Exception as e:
            print(f"⚠️ Quality probe failed ({e}); starting job without gate.")
            return {}

    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _run)


def _media_duration_seconds(path: str) -> float:
    """Container duration via ffprobe; 0.0 on any failure (fail-open)."""
    try:
        proc = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", path],
            capture_output=True, timeout=30)
        return float(proc.stdout.decode().strip() or 0)
    except Exception:
        return 0.0


def _reject_short_source(duration: float):
    raise HTTPException(status_code=400, detail=(
        f"This video is only {int(duration)}s long — clip generation needs at "
        f"least {MIN_SOURCE_SECONDS}s of material to cut from. It already is "
        f"short-form content."))


# Layouts the caller can let the renderer choose from, mapped to the env var
# each one is gated on. The renderer only ever picks between layouts that are
# switched on here.
#
# This is opt-in per job, not a detector running on every video, because the
# detection is not good enough to be trusted unprompted: measured over the
# 48-clip corpus, routing every video through the on-screen-content check fixed
# 13 clips and spoiled 13 others (talking heads and corner tickers demoted to a
# layout they do not need). Asking the person who knows what they uploaded costs
# them one click and removes that whole class of error. It is also what OpusClip
# does — its "applicable auto layout" panel lets the user pick which layouts the
# AI may apply.
LAYOUT_ENV = {
    "split": "SPLIT_LAYOUT",          # two speakers stacked
    "screencast": "SCREENCAST_LAYOUT",  # slides/screen share over the speaker
    "speaker_cut": "SPEAKER_CUT",     # hard cuts to whoever is talking
    "punch_in": "PUNCH_IN",           # small push on the clip's beats
}

# Stacking and cutting both need to know who is speaking.
LAYOUT_IMPLIES = {
    "split": ["SPEAKER_SIGNAL"],
    "speaker_cut": ["SPEAKER_SIGNAL"],
}

#: As variaveis que o `/api/process` poe no ambiente de UM job -- as escolhas de
#: quem pediu. O manifesto de resume as guarda e a retomada as devolve (7.6).
#: Ate aqui a retomada reconstruia o ambiente do zero ("the manifest holds no
#: secrets") e um job retomado depois de um reinicio perdia o enquadramento
#: escolhido, o gancho, a legenda desligada e o template da receita (7.5). Lista
#: fechada: o manifesto e um arquivo em disco, e o que vem dele nao escolhe
#: `PATH` nem chave nenhuma.
ENV_DO_JOB = frozenset(
    set(LAYOUT_ENV.values())
    | {v for extras in LAYOUT_IMPLIES.values() for v in extras}
    | {"AUTO_LAYOUT", "AUTO_HOOK", "AUTO_HOOK_STYLE", "AUTO_CAPTIONS",
       "CLIP_TARGET_MIN", "CLIP_TARGET_MAX", "CLIP_MIN_SECONDS", "CLIP_MAX_SECONDS",
       template_doc.VARIAVEL_DO_JOB, silencios.VARIAVEL_DO_JOB,
       llm_cascade.VARIAVEL_DO_PRIMEIRO, emojis.VARIAVEL_DO_JOB})


def env_do_job(env: dict) -> dict:
    """O que este job mudou no ambiente, dentro da lista fechada."""
    return {k: str(v) for k, v in (env or {}).items()
            if k in ENV_DO_JOB and isinstance(v, str) and os.environ.get(k) != v}


# --------------------------------------------------------------------------- #
# Agent uploads: a two-step path for callers that hold a video FILE, not a URL
# (an MCP client handed the file by the user). POST reserves an id and returns
# a PUT URL; the client streams the raw bytes there with no auth beyond the
# unguessable id (so `curl -T` works from any agent runtime); /api/process then
# takes the upload_id. Files live in UPLOAD_DIR under the same retention sweep
# as every other source upload, and the owner recorded at POST is checked at
# process time so a leaked id cannot start a job on someone else's account.
# --------------------------------------------------------------------------- #
pending_uploads: Dict[str, Dict] = {}
# Unconsumed slots are gone after this; a consumed one becomes the job's
# input and follows the job's own retention instead.
UPLOAD_TTL_SECONDS = int(os.environ.get("UPLOAD_TTL_SECONDS", str(6 * 3600)))


def _upload_url_base(request):
    return os.environ.get("PUBLIC_API_URL", "").rstrip("/") or str(request.base_url).rstrip("/")


@app.post("/api/uploads")
async def create_upload(request: Request):
    """Reserve an upload slot. Body (JSON, optional): {"filename": "..."}."""
    user_id = await _owner_id(request)
    if BILLING_ENABLED and user_id is None:
        raise HTTPException(status_code=401, detail="Sign in or use an API key to upload")
    try:
        body = await request.json()
    except Exception:
        body = {}
    filename = os.path.basename(str((body or {}).get("filename") or "video.mp4")) or "video.mp4"
    upload_id = str(uuid.uuid4())
    pending_uploads[upload_id] = {
        "user_id": user_id,
        "filename": filename,
        "path": os.path.join(UPLOAD_DIR, f"pending_{upload_id}_{filename}"),
        "created": time.time(),
        "bytes": 0,
        "complete": False,
    }
    return {
        "upload_id": upload_id,
        "upload_url": f"{_upload_url_base(request)}/api/uploads/{upload_id}",
        "method": "PUT",
        "max_mb": MAX_FILE_SIZE_MB,
        "expires_in": UPLOAD_TTL_SECONDS,
        "hint": "PUT the raw video bytes to upload_url (e.g. curl -T video.mp4 <upload_url>), "
                "then call /api/process (or the process_video tool) with this upload_id. "
                "The slot and file are deleted after expires_in seconds if unused, or "
                "DELETE this URL to drop them sooner.",
    }


@app.put("/api/uploads/{upload_id}")
async def put_upload(upload_id: str, request: Request):
    """Receive the raw video body for a reserved slot. Streams to disk, capped
    at MAX_FILE_SIZE_MB; a second PUT replaces the first."""
    slot = pending_uploads.get(upload_id)
    if not slot or time.time() - slot["created"] > UPLOAD_TTL_SECONDS:
        pending_uploads.pop(upload_id, None)
        raise HTTPException(status_code=404, detail="Unknown or expired upload_id")
    limit_bytes = MAX_FILE_SIZE_MB * 1024 * 1024
    size = 0
    with open(slot["path"], "wb") as out:
        async for chunk in request.stream():
            size += len(chunk)
            if size > limit_bytes:
                out.close()
                os.remove(slot["path"])
                raise HTTPException(status_code=413, detail=f"File too large. Max size {MAX_FILE_SIZE_MB}MB")
            out.write(chunk)
    if size == 0:
        os.remove(slot["path"])
        raise HTTPException(status_code=400, detail="Empty body")
    slot.update({"bytes": size, "complete": True})
    duration = await asyncio.get_event_loop().run_in_executor(None, _media_duration_seconds, slot["path"])
    if duration <= 0:
        os.remove(slot["path"])
        slot["complete"] = False
        raise HTTPException(status_code=400, detail="The body is not a readable video file")
    return {"upload_id": upload_id, "bytes": size, "duration_seconds": round(duration, 1),
            "hint": "Now call /api/process with upload_id."}


@app.delete("/api/uploads/{upload_id}")
async def delete_upload(upload_id: str, request: Request):
    """Drop a slot and its file before it expires (owner only in cloud mode)."""
    slot = pending_uploads.get(upload_id)
    if not slot or (BILLING_ENABLED and slot.get("user_id") != await _owner_id(request)):
        raise HTTPException(status_code=404, detail="Unknown or expired upload_id")
    pending_uploads.pop(upload_id, None)
    try:
        os.remove(slot["path"])
    except OSError:
        pass
    return {"deleted": upload_id}


def _sweep_pending_uploads(now=None):
    """Expire agent upload slots older than UPLOAD_TTL_SECONDS (file included).
    Returns the ids removed. Called from the cleanup loop; pure enough to test."""
    now = now or time.time()
    gone = []
    for uid, slot in list(pending_uploads.items()):
        if now - slot["created"] > UPLOAD_TTL_SECONDS:
            pending_uploads.pop(uid, None)
            try:
                os.remove(slot["path"])
            except OSError:
                pass
            gone.append(uid)
    return gone


def _take_pending_upload(upload_id, user_id):
    """The completed upload for this caller, or an HTTPException."""
    slot = pending_uploads.get(upload_id)
    if not slot or (BILLING_ENABLED and slot.get("user_id") != user_id):
        raise HTTPException(status_code=404, detail="Unknown or expired upload_id")
    if not slot.get("complete") or not os.path.exists(slot["path"]):
        raise HTTPException(status_code=409, detail="Upload not received yet: PUT the video to upload_url first")
    return slot


def layout_env(requested):
    """Env overrides for the layouts this job allows. Unknown names are ignored
    rather than rejected: a newer dashboard must not break an older API.

    The special value "auto" hands the choice to Gemini (one call per video).
    It composes with explicit picks: layout_picker only ever adds, so asking for
    "auto,punch_in" means "decide the layout yourself, and punch in regardless".
    "none" is the opposite: it switches the picker OFF for this job even when
    the deployment runs with AUTO_LAYOUT=1, for the user who wants the plain
    single crop and nothing clever.
    """
    env = {}
    for name in requested or []:
        key = str(name).strip().lower()
        if key == "auto":
            env["AUTO_LAYOUT"] = "1"
            continue
        if key == "none":
            env["AUTO_LAYOUT"] = "0"
            continue
        var = LAYOUT_ENV.get(key)
        if not var:
            continue
        env[var] = "1"
        for extra in LAYOUT_IMPLIES.get(key, []):
            env[extra] = "1"
    return env


@app.post("/api/process")
async def process_endpoint(
    request: Request,
    file: Optional[UploadFile] = File(None),
    url: Optional[str] = Form(None),
    acknowledged: Optional[str] = Form(None),
    output_format: Optional[str] = Form(None),
    layouts: Optional[str] = Form(None),
    force_low_quality: Optional[str] = Form(None),
    webhook_url: Optional[str] = Form(None),
    webhook_secret: Optional[str] = Form(None),
    target_clips: Optional[str] = Form(None),
    clip_min_seconds: Optional[str] = Form(None),
    clip_max_seconds: Optional[str] = Form(None),
    auto_hook: Optional[str] = Form(None),
    auto_hook_style: Optional[str] = Form(None),
    thumbnail_session_id: Optional[str] = Form(None),
    captions: Optional[str] = Form(None),
    upload_id: Optional[str] = Form(None),
    channel_id: Optional[str] = Form(None),
    origem: Optional[str] = Form(None),
    template_id: Optional[str] = Form(None),
    serie: Optional[str] = Form(None),
    remover_silencios: Optional[str] = Form(None),
    estilo_legenda: Optional[str] = Form(None),
    modelo_ia: Optional[str] = Form(None),
    emojis_na_legenda: Optional[str] = Form(None, alias="emojis"),
):
    api_key = await resolve_gemini(request)
    text_llm_ok = (llm_backend.active() or llm_cascade.has_text_provider()) and not BILLING_ENABLED

    ack_flag = str(acknowledged).lower() in ("1", "true", "yes")
    # May be lowered by the paid-proxy budget check in the metering block
    # below; self-host never runs that block, so it must default here.
    paid_allowed = True
    force_low = str(force_low_quality).lower() in ("1", "true", "yes")

    # Handle JSON body manually for URL payload
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        body = await request.json()
        url = body.get("url")
        ack_flag = bool(body.get("acknowledged"))
        force_low = bool(body.get("force_low_quality"))
        output_format = body.get("output_format")
        layouts = body.get("layouts")
        webhook_url = body.get("webhook_url")
        webhook_secret = body.get("webhook_secret")
        target_clips = body.get("target_clips")
        clip_min_seconds = body.get("clip_min_seconds")
        clip_max_seconds = body.get("clip_max_seconds")
        auto_hook = body.get("auto_hook")
        auto_hook_style = body.get("auto_hook_style")
        thumbnail_session_id = body.get("thumbnail_session_id")
        captions = body.get("captions")
        upload_id = body.get("upload_id")
        channel_id = body.get("channel_id")
        origem = body.get("origem")
        template_id = body.get("template_id")
        serie = body.get("serie")
        remover_silencios = body.get("remover_silencios")
        estilo_legenda = body.get("estilo_legenda")
        modelo_ia = body.get("modelo_ia")
        emojis_na_legenda = body.get("emojis")

    # Serie em partes (7.6): nada vazio ou "false" pede serie.
    if serie is False or (isinstance(serie, str)
                          and serie.strip().lower() in ("", "0", "false", "null", "no")):
        serie = None

    if not api_key and not text_llm_ok and serie is None:
        # Self-host with an OpenAI-compatible server configured needs no
        # Google key for the core pipeline: the moment picker runs there and
        # the frame-based stages degrade on their own (layout_picker returns
        # "none", silent videos fail with a message that says why).
        # Vale igual para a cascata (llm_cascade): com qualquer chave de
        # provedor de texto (GROQ_API_KEY, NVIDIA_API_KEY...) o detector roda
        # sem chave do Google. E a serie em partes (7.6) nao precisa de IA
        # nenhuma: as partes sao o video inteiro, na ordem, cortado nas pausas.
        raise gemini_missing_error()

    # Normalize output format (auto = keep pipeline default).
    if output_format not in ("vertical", "horizontal", "square"):
        output_format = "auto"

    # Accepts a JSON list or a comma-separated form field.
    if isinstance(layouts, str):
        layouts = [p for p in layouts.split(",") if p.strip()]
    elif not isinstance(layouts, list):
        layouts = []

    # Module handover (issue #68): reuse the Thumbnail Studio source video and
    # its transcript so publishing to YouTube can flow straight into clip
    # generation without re-uploading or re-transcribing.
    thumb_session = None
    if thumbnail_session_id and not url and not file:
        thumb_session = thumbnail_sessions.get(thumbnail_session_id)
        if not thumb_session:
            raise HTTPException(status_code=404, detail="Thumbnail session not found or expired")
        await _assert_job_owner(request, thumb_session)
        src = thumb_session.get("video_path")
        if not src or not os.path.exists(src):
            raise HTTPException(status_code=404, detail="Source video for this session is no longer on disk")

    # Agent upload (POST /api/uploads + PUT): the file is already on disk.
    upload_slot = None
    if upload_id and not url and not file and not thumb_session:
        upload_slot = _take_pending_upload(upload_id, await _owner_id(request))

    if not url and not file and not thumb_session and not upload_slot:
        raise HTTPException(status_code=400, detail="Must provide URL, File or upload_id")

    # Completion callback: reject unsafe targets NOW (clear 400) — delivery
    # re-validates anyway, but failing at submit is the debuggable behavior.
    if webhook_url:
        from security_utils import assert_public_url, UnsafeURLError
        try:
            await asyncio.get_event_loop().run_in_executor(
                None, assert_public_url, webhook_url)
        except UnsafeURLError as e:
            raise HTTPException(status_code=400, detail=f"Invalid webhook_url: {e}")

    if not ack_flag:
        raise HTTPException(status_code=400, detail="You must confirm you own the content or have rights to process it.")

    if url and DISABLE_YOUTUBE_URL:
        raise HTTPException(status_code=403, detail="YouTube URL ingest is disabled on this deployment. Please upload a file you own.")

    # O canal para o qual o projeto e feito (Fase 7). Conferido aqui, antes do
    # probe e do upload, para que um id errado vire um 400 na hora e nao um
    # projeto com canal fantasma. Banco fora do ar NAO impede o video: o
    # pipeline nunca dependeu do banco, e o canal fica gravado na pasta.
    channel_id = (channel_id or "").strip() or None
    if channel_id is not None:
        if not canais.id_valido(channel_id):
            raise HTTPException(status_code=400, detail="channel_id invalido.")
        if await canais.existe(channel_id) is False:
            raise HTTPException(status_code=400, detail="Canal nao encontrado.")

    # A serie em partes (7.6): o documento e validado aqui, antes do probe e
    # do upload, e vai para a pasta do job -- e dali que o `main.py` o le, e e
    # la que ele sobrevive a retomada. O idioma do "Parte N" e o do canal.
    spec_da_serie = None
    if serie is not None:
        try:
            spec_da_serie = series.normalizar_pedido(
                serie, idioma=await canais.idioma(channel_id) if channel_id else None)
        except series.SerieInvalida as e:
            raise HTTPException(status_code=400, detail=str(e))
        if spec_da_serie["agendar"] and not channel_id:
            raise HTTPException(status_code=400,
                                detail="Para agendar a serie quando ficar pronta, "
                                       "escolha o canal.")

    # O tenant desta requisicao, lido UMA vez e carregado junto do job. O worker
    # roda depois da resposta, numa tarefa que nao herda o contexto (bloco 4.2)
    # -- sem isto um job do segundo tenant gravaria os cortes no primeiro. Fica
    # aqui, antes de qualquer ramo, porque e contexto da requisicao e nao
    # resultado de nenhum deles.
    tenant_do_job = db.tenant_atual()

    # Duracao da fonte para `sources.duration_ms` (bloco 3.3). Cada caminho de
    # entrada ja mede a sua -- o probe de qualidade para URL, o ffprobe para
    # upload --, e a variavel so junta as medidas num lugar so em vez de as
    # recalcular. Zero significa "nao medida", e a coluna e anulavel por isso.
    source_seconds_for_db = 0

    # Fonte reconhecida cujo tipo ainda nao tem como ser buscado -- hoje, a live
    # da Twitch. O `main.py` tambem recusa, e recusar aqui e o que faz a
    # diferenca aparecer: no formulario, na hora, em vez de virar um job
    # vermelho no historico dez segundos depois. Tambem poupa o probe de
    # qualidade logo abaixo, que para uma live nao responde nada util.
    if url:
        try:
            sources.resolve(url).assert_fetchable(url)
        except (sources.SourceNotReady, sources.UnknownSource) as e:
            raise HTTPException(status_code=400, detail=str(e))

    # Pre-flight quality gate: probe the offered resolution BEFORE starting, so
    # the user can abort (refresh cookies / update yt-dlp) instead of burning
    # 20 min on a 360p-only source. Fail-open: any probe error starts normally.
    # The probe also runs under force_low_quality so the short-source check
    # can't be bypassed through the quality-gate confirm.
    # A origem pedida (7.5): quem mandou pode dizer de onde o video veio e com
    # que licenca -- a automacao manda o que a busca conferiu; um arquivo da
    # pasta do canal vem "autorizada" pela confirmacao de quem usa. A pagina
    # do video, quando o probe a abre, vence nos fatos (`licencas.juntar`).
    if isinstance(origem, str) and origem.strip():
        try:
            origem = json.loads(origem)
        except ValueError:
            raise HTTPException(status_code=400, detail="origem tem de ser um objeto JSON")
    if origem is not None and not isinstance(origem, dict):
        raise HTTPException(status_code=400, detail="origem tem de ser um objeto JSON")
    origem_da_pagina = None

    if url and (QUALITY_GATE_MIN_HEIGHT > 0 or MIN_SOURCE_SECONDS > 0):
        probe = await _probe_youtube_quality(url)
        origem_da_pagina = probe.get("origem") if isinstance(probe.get("origem"), dict) else None
        # Hard reject, no confirm-and-retry: a too-short source fails the same
        # way on every retry, so letting the user force it just burns the job.
        source_duration = int(probe.get("duration") or 0)
        source_seconds_for_db = source_duration
        if MIN_SOURCE_SECONDS > 0 and 0 < source_duration < MIN_SOURCE_SECONDS:
            _reject_short_source(source_duration)
        max_height = int(probe.get("max_height") or 0)
        if not force_low and QUALITY_GATE_MIN_HEIGHT > 0 \
                and 0 < max_height < QUALITY_GATE_MIN_HEIGHT:
            print(f"⚠️ Quality gate: only {max_height}p available for {url} — asking user first.")
            return JSONResponse({
                "needs_confirmation": True,
                "quality_check": {
                    "max_height": max_height,
                    "min_height": QUALITY_GATE_MIN_HEIGHT,
                    "cookies_invalid": bool(probe.get("cookies_invalid")),
                },
            })

    # Capture attestation context for legal record (IP + timestamp + UA)
    client_ip = request.client.host if request.client else "unknown"
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        client_ip = fwd.split(",")[0].strip()
    user_agent = request.headers.get("user-agent", "")
    attestation = {
        "acknowledged": True,
        "ip": client_ip,
        "user_agent": user_agent,
        "timestamp": time.time(),
        "source": ("thumbnail_session" if thumb_session else "upload_id" if upload_slot
                   else "url" if url else "file"),
    }

    job_id = str(uuid.uuid4())
    job_output_dir = os.path.join(OUTPUT_DIR, job_id)
    os.makedirs(job_output_dir, exist_ok=True)

    # Prepare Command
    # sys.executable, not "python": bare "python" resolves against PATH, which
    # outside Docker is whatever interpreter happens to be first — not the venv
    # running this server. Every job then dies on `import cv2`. The quality
    # probe above already gets this right.
    cmd = [sys.executable, "-u", "main.py"] # -u for unbuffered
    env = os.environ.copy()
    if not paid_allowed:
        # Daily paid-proxy budget hit: this job runs on the free routes only.
        env.pop("PROXY_URL", None)
    if api_key:
        env["GEMINI_API_KEY"] = api_key # Override with key from request
    else:
        env.pop("GEMINI_API_KEY", None)  # local-LLM job: main.py must not find a stale key
    # The stdio fix above only covers this process. main.py prints an emoji on
    # its first line and configures nothing, so on a cp1252 console the child
    # still dies before it renders anything -- the server starts and every job
    # fails instead. setdefault, so an explicit PYTHONIOENCODING still wins.
    env.setdefault("PYTHONIOENCODING", "utf-8")

    # Optional layouts are per job. The renderer reads these at import time in
    # the subprocess, so they must be set before Popen — same path WATERMARK
    # already takes.
    chosen = layout_env(layouts)
    env.update(chosen)
    if chosen:
        print(f"[layouts] job={job_id} enabled={sorted(chosen)}")

    # Auto-hook: burn each clip's Gemini hook text during the render. Off when
    # the field is absent, so API/MCP/webhook callers keep their old output
    # byte-for-byte; the dashboard sends an explicit value either way.
    if str(auto_hook).lower() in ("1", "true", "yes"):
        env["AUTO_HOOK"] = "1"
        from hooks import HOOK_STYLES
        if auto_hook_style in HOOK_STYLES:
            env["AUTO_HOOK_STYLE"] = auto_hook_style
        print(f"[auto-hook] job={job_id} style={env.get('AUTO_HOOK_STYLE', 'classic')}")

    # Manual generation controls (discussion #65): optional clip-count target
    # and duration band, forwarded to the selection prompts via the same env
    # overrides the A/B harness already reads (clip_selection.py). All three
    # are honest TARGETS, not guarantees — the model may return fewer clips
    # when the material doesn't hold them. Bad values 400 instead of silently
    # producing something the user didn't ask for.
    def _gen_control(raw, name, lo, hi, integer=False):
        if raw in (None, ""):
            return None
        try:
            val = float(raw)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail=f"{name} must be a number")
        if integer and val != int(val):
            raise HTTPException(status_code=400, detail=f"{name} must be an integer")
        if not (lo <= val <= hi):
            raise HTTPException(status_code=400,
                                detail=f"{name} must be between {lo:g} and {hi:g}")
        return int(val) if integer else val

    n_clips = _gen_control(target_clips, "target_clips", 1, 15, integer=True)
    min_secs = _gen_control(clip_min_seconds, "clip_min_seconds", 5, 175)
    max_secs = _gen_control(clip_max_seconds, "clip_max_seconds", 10, 180)
    if min_secs is not None and max_secs is not None and max_secs < min_secs + 5:
        raise HTTPException(status_code=400,
                            detail="clip_max_seconds must be at least 5s above clip_min_seconds")
    if n_clips is not None:
        env["CLIP_TARGET_MIN"] = env["CLIP_TARGET_MAX"] = str(n_clips)
    if min_secs is not None:
        env["CLIP_MIN_SECONDS"] = str(min_secs)
    if max_secs is not None:
        env["CLIP_MAX_SECONDS"] = str(max_secs)
    if n_clips is not None or min_secs is not None or max_secs is not None:
        print(f"[gen-controls] job={job_id} clips={n_clips} band={min_secs}-{max_secs}")

    # captions=false: the source already carries burned-in subtitles (or the
    # caller adds its own later), so skip the free auto-caption pass instead
    # of stacking a second layer. Absent → the deployment default (on).
    # Remover silencios (7.2): as pausas longas entre falas encolhem
    # (`silencios.py`). Desligado de padrao; o template da receita tambem liga.
    if remover_silencios is True or str(remover_silencios).strip().lower() in ("1", "true", "yes"):
        env[silencios.VARIAVEL_DO_JOB] = "1"
        print(f"[silencios] job={job_id} remover silencios")
    # Emojis sugeridos na legenda (7.2): `emojis.py`. Desligado de padrao.
    if emojis_na_legenda is True or str(emojis_na_legenda).strip().lower() in ("1", "true", "yes"):
        env[emojis.VARIAVEL_DO_JOB] = "1"
        print(f"[emojis] job={job_id} emojis na legenda")

    if captions is not None and str(captions).lower() in ("0", "false", "no"):
        env["AUTO_CAPTIONS"] = "0"
        print(f"[captions] job={job_id} auto-captions off")

    # O modelo de IA escolhido na criacao (7.2): vai na frente da cascata so
    # neste job, e os outros continuam de reserva (`llm_cascade.cascade`).
    if isinstance(modelo_ia, str) and modelo_ia.strip().lower() not in ("", "auto"):
        if not llm_cascade.id_conhecido(modelo_ia):
            shutil.rmtree(job_output_dir, ignore_errors=True)
            raise HTTPException(status_code=400, detail="Modelo de IA desconhecido")
        env[llm_cascade.VARIAVEL_DO_PRIMEIRO] = modelo_ia.strip().lower()
        print(f"[modelo] job={job_id} {modelo_ia.strip().lower()} na frente da cascata")

    # O estilo de legenda escolhido na criacao (7.2): um dos presets, sem
    # precisar salvar um template. Com um template junto, troca so a legenda
    # dele -- o resto do documento (a area segura, os cortes) continua valendo.
    if estilo_legenda in ("", None):
        estilo_legenda = None
    elif estilo_legenda not in template_doc.PRESETS_DE_LEGENDA:
        shutil.rmtree(job_output_dir, ignore_errors=True)
        raise HTTPException(status_code=400, detail="Estilo de legenda desconhecido")

    # O template de legenda (etapa 7.5): a receita do canal escolhe o estilo, e
    # a legenda que o pipeline ja queima sai nele. O documento vai para a pasta
    # do job -- o `main.py` e outro processo, e nao tem o banco.
    if template_id or estilo_legenda:
        spec = {}
        if template_id:
            spec = await _spec_do_template(str(template_id))
            if spec is None:
                shutil.rmtree(job_output_dir, ignore_errors=True)
                raise HTTPException(status_code=400, detail="Template nao encontrado")
        if estilo_legenda:
            spec = {**spec, "captions": {"preset": estilo_legenda}}
        caminho_do_template = os.path.join(job_output_dir, template_doc.ARQUIVO_DO_JOB)
        with open(caminho_do_template, "w", encoding="utf-8") as f:
            json.dump(spec, f, ensure_ascii=False)
        env[template_doc.VARIAVEL_DO_JOB] = caminho_do_template

    if spec_da_serie is not None:
        series.gravar_spec(job_output_dir, spec_da_serie)
        print(f"[serie] job={job_id} partes de ~{spec_da_serie['duracao_parte_s']:g}s "
              f"rotulo={spec_da_serie['rotulo']}")

    input_path = None
    if url:
        # Keep the downloaded source inside the job dir: the clip editor's
        # re-render path cuts new segments from it, and it ages out with the
        # rest of the job (retention window + OUTPUT_MAX_GB cap) either way.
        cmd.extend(["-u", url, "--keep-original"])
    elif thumb_session:
        # Hardlink (or copy) the session's video under the job's name so source
        # lookup, the clip editor and the preview treat it exactly like a normal
        # upload; the transcript rides along so the pipeline skips Whisper.
        src = thumb_session["video_path"]
        src_duration = _media_duration_seconds(src)
        source_seconds_for_db = src_duration
        if MIN_SOURCE_SECONDS > 0 and 0 < src_duration < MIN_SOURCE_SECONDS:
            shutil.rmtree(job_output_dir, ignore_errors=True)
            _reject_short_source(src_duration)
        input_path = os.path.join(UPLOAD_DIR, f"{job_id}_{os.path.basename(src)}")
        try:
            os.link(src, input_path)
        except OSError:
            shutil.copyfile(src, input_path)
        cmd.extend(["-i", input_path])
        # An empty transcript (e.g. a silent or music-only source) is not worth
        # forwarding: main.py would reject it and retranscribe anyway.
        if thumb_session.get("transcript_ready") and (thumb_session.get("transcript") or {}).get("segments"):
            transcript_path = os.path.join(job_output_dir, "source_transcript.json")
            with open(transcript_path, "w") as f:
                json.dump(thumb_session["transcript"], f)
            cmd.extend(["--transcript", transcript_path])
    elif upload_slot:
        # Move the pre-uploaded file under the job's name so it is cleaned up
        # with the job like any other upload; the slot is consumed.
        src = upload_slot["path"]
        src_duration = _media_duration_seconds(src)
        source_seconds_for_db = src_duration
        if MIN_SOURCE_SECONDS > 0 and 0 < src_duration < MIN_SOURCE_SECONDS:
            shutil.rmtree(job_output_dir, ignore_errors=True)
            _reject_short_source(src_duration)
        input_path = os.path.join(UPLOAD_DIR, f"{job_id}_{upload_slot['filename']}")
        os.replace(src, input_path)
        pending_uploads.pop(upload_id, None)
        cmd.extend(["-i", input_path])
    else:
        # Save uploaded file with size limit check.
        # basename() strips any path components from the client-supplied
        # filename so a name like "../../main.py" can't escape UPLOAD_DIR.
        safe_name = os.path.basename(file.filename or "upload") or "upload"
        input_path = os.path.join(UPLOAD_DIR, f"{job_id}_{safe_name}")

        # Read file in chunks to check size
        size = 0
        limit_bytes = MAX_FILE_SIZE_MB * 1024 * 1024

        grande_demais = False
        with open(input_path, "wb") as buffer:
            while content := await file.read(1024 * 1024): # Read 1MB chunks
                size += len(content)
                if size > limit_bytes:
                    grande_demais = True
                    break
                buffer.write(content)
        if grande_demais:
            # Fora do `with`: o Windows nao apaga arquivo aberto, e o remove
            # la dentro virava um 500 com o pedaco do upload largado no disco.
            os.remove(input_path)
            shutil.rmtree(job_output_dir)
            raise HTTPException(status_code=413, detail=f"File too large. Max size {MAX_FILE_SIZE_MB}MB")

        upload_duration = _media_duration_seconds(input_path)
        source_seconds_for_db = upload_duration
        if MIN_SOURCE_SECONDS > 0 and 0 < upload_duration < MIN_SOURCE_SECONDS:
            os.remove(input_path)
            shutil.rmtree(job_output_dir, ignore_errors=True)
            _reject_short_source(upload_duration)

        cmd.extend(["-i", input_path])

    # Uma serie de partes demais e quase certamente engano (partes curtas num
    # video de horas), e renderizar tudo levaria a tarde inteira: recusada
    # aqui, quando a duracao ja e conhecida, e nao depois do download.
    if spec_da_serie is not None and source_seconds_for_db:
        partes_previstas = series.quantas_partes(source_seconds_for_db, spec_da_serie)
        if partes_previstas <= 0 or partes_previstas > series.MAX_PARTES:
            shutil.rmtree(job_output_dir, ignore_errors=True)
            if input_path and os.path.dirname(os.path.abspath(input_path)) == \
                    os.path.abspath(UPLOAD_DIR):
                try:
                    os.remove(input_path)
                except OSError:
                    pass
            raise HTTPException(
                status_code=400,
                detail=("O trecho escolhido fica fora do video: confira o comeco e o fim."
                        if partes_previstas <= 0 else
                        f"Esta serie teria {partes_previstas} partes, e o limite e "
                        f"{series.MAX_PARTES}. Escolha partes mais longas ou um "
                        f"trecho menor do video."))

    cmd.extend(["-o", job_output_dir])
    if output_format and output_format != "auto":
        cmd.extend(["--format", output_format])

    print(f"[attestation] job={job_id} ip={attestation['ip']} source={attestation['source']} ack=true")

    # Meter + reserve minutes for managed users (no-op for BYOK / self-host).
    user_id, priority, reservation_id, user_plan = await reserve_process_minutes(request, url, input_path, job_id)
    if user_plan == "free":
        # Free-plan clips carry a burned-in watermark (applied by the main.py
        # subprocess after each clip renders).
        env["WATERMARK"] = "1"

    # Absolute-URL base for the webhook payload: explicit env wins (the API may
    # sit behind a proxy whose forwarded headers we can't trust), else what the
    # caller connected to.
    api_base = os.environ.get("PUBLIC_API_URL", "").rstrip("/") or str(request.base_url).rstrip("/")

    # Enqueue Job
    jobs[job_id] = {
        'status': 'queued',
        # Ordena a lista de projetos. Um job recuperado do disco nao passa por
        # aqui, entao `_resumo_do_job` cai na data da pasta -- pior, mas
        # existente, que e o que a ordenacao precisa.
        'created_at': time.time(),
        'logs': LinhasDoLog([f"Job {job_id} queued."]),
        'cmd': cmd,
        'env': env,
        'output_dir': job_output_dir,
        'attestation': attestation,
        'user_id': user_id,
        'reservation_id': reservation_id,
        'watermark': env.get("WATERMARK") == "1",
        'webhook_url': webhook_url,
        'webhook_secret': webhook_secret,
        'base_url': api_base,
        'tenant_id': tenant_do_job,
        'channel_id': channel_id,
    }

    # Registra a fonte e o job no banco (Fase 3, bloco 3.3). Falha aberto: o
    # pipeline nunca dependeu do banco e nao passa a depender agora. O que se
    # perde sem ele e memoria -- e `publications` tem FK para `clips`, entao
    # sem esta linha o job de hoje nao tem como ser publicado pela fila amanha.
    source_id = await job_registry.registrar_fonte(
        adapter=job_registry.adapter_de(url),
        entrada=url or os.path.basename(input_path or "upload"),
        duration_ms=int(source_seconds_for_db * 1000) if source_seconds_for_db else None,
        storage_key=None if url else input_path)
    if source_id and await job_registry.registrar_job(job_id, source_id) and channel_id:
        await canais.ligar_job(job_id, channel_id)

    # A origem e a licenca da fonte (7.5): na pasta (e dali que o credito sai
    # na hora de publicar) e no banco (as consultas e o "nao repetir"). So
    # quando ha o que dizer: um upload sem nada declarado nao ganha origem
    # inventada.
    origem_do_job = licencas.juntar(
        {**(origem_da_pagina or {}), "url": (origem_da_pagina or {}).get("url") or url}
        if origem_da_pagina else None,
        {**(origem or {}), "url": (origem or {}).get("url") or url,
         "found_by": (origem or {}).get("found_by") or "manual"} if (origem or url) else None)
    if origem_do_job:
        origem_do_job["idioma"] = await canais.idioma(channel_id) or origem_do_job.get("idioma")
        licencas.gravar_origem(job_output_dir, origem_do_job)
        await job_registry.registrar_licenca(source_id, origem_do_job)

    # O tenant vai para a pasta do job pelo mesmo motivo do `.owner` logo
    # abaixo: o manifesto de resume some quando o job termina, e um projeto
    # completo recuperado do disco precisa continuar sabendo de quem e.
    _gravar_tenant_do_job(job_output_dir, tenant_do_job)
    if channel_id:
        _gravar_canal_do_job(job_output_dir, channel_id)

    # Persist the owner so recovered jobs keep their multi-tenant guard after a
    # restart (see _recover_jobs_from_disk).
    if user_id is not None:
        try:
            os.makedirs(job_output_dir, exist_ok=True)
            with open(os.path.join(job_output_dir, ".owner"), "w") as f:
                f.write(str(user_id))
        except Exception as e:
            print(f"⚠️ Could not persist job owner for {job_id}: {e}")

    # Resume manifest: enough to re-run this job if the container dies mid-flight
    # (a redeploy). No secrets — the env is rebuilt from os.environ on resume.
    _write_resume_manifest(job_id, cmd, priority, user_id, reservation_id,
                           watermark=jobs[job_id]['watermark'],
                           webhook_url=webhook_url, webhook_secret=webhook_secret,
                           base_url=api_base, tenant_id=tenant_do_job,
                           env_do_job=env_do_job(env))

    _enqueue_job(job_id, priority)

    return {"job_id": job_id, "status": "queued"}

def _job_view_from_disk(job_id):
    """What the disk says about a job this instance does not hold in memory.

    During a deploy handover a poll can land on either instance; the one that
    did not accept the job must still answer from the shared directory: a
    metadata JSON means completed (recovered like at startup), a manifest
    means the other instance has it (heartbeat) or will pick it up (queued).
    """
    job_path = os.path.join(OUTPUT_DIR, job_id)
    if not os.path.isdir(job_path):
        return None
    if glob.glob(os.path.join(job_path, "*_metadata.json")):
        _recover_jobs_from_disk()
        return jobs.get(job_id)
    m = _read_manifest(job_id)
    if m is None:
        return None
    alive = time.time() - float(m.get("heartbeat") or 0) < HEARTBEAT_STALE_AFTER
    owner = m.get("user_id")
    return {
        'status': 'processing' if alive else 'queued',
        'logs': LinhasDoLog(["♻️ The server was updated; your video continues on the new instance."]),
        'user_id': (int(owner) if isinstance(owner, str) and owner.isdigit() else owner),
        # Sem isto, um job em voo visto pela OUTRA instancia durante um deploy
        # apareceria sem dono -- e `_assert_job_owner` deixaria qualquer tenant
        # cancelar ou apagar o video de outro no meio do processamento.
        'tenant_id': m.get("tenant_id") or _tenant_do_disco(job_path),
        'channel_id': _canal_do_disco(job_path),
        'result': None,
    }


def _presented_status(job_id, job):
    """A job we hold as 'queued' while draining is really the next instance's:
    if it has started it, say so instead of showing a queue that never moves."""
    if job.get('status') == 'queued' and _draining:
        m = _read_manifest(job_id)
        if m and _manifest_busy_elsewhere(m):
            return 'processing'
    return job['status']


def _job_timings(job_id: str) -> Optional[dict]:
    """Custo do job por estagio, do sidecar que o main.py grava (bloco 0.5).

    Segundos e tokens por estagio, mais tokens por minuto falado. O resumo ja
    aparece no log do job porque o main.py o imprime no stdout; isto e a versao
    legivel por maquina, com a mesma forma que a coluna `jobs.timings_json` da
    secao 7 vai ter quando a tabela nascer.
    """
    if not _JOB_ID_RE.match(job_id or ""):
        return None
    for path in glob.glob(os.path.join(OUTPUT_DIR, job_id, "*.timings.json")):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return None
    return None


def _terminar_processo(process) -> None:
    """Encerra o subprocesso de um job: SIGTERM, e SIGKILL se ele insistir.

    Os 5 segundos de tolerancia existem porque o `main.py` pode estar no meio de
    um `ffmpeg`; um SIGTERM deixa ele fechar o arquivo em vez de abandonar um
    .mp4 truncado na pasta. Passado esse prazo, a limpeza vale menos que a vaga
    presa na fila.
    """
    if process is None or process.poll() is not None:
        return
    try:
        _sinalizar_grupo(process, signal.SIGTERM)
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            # `signal.SIGKILL` nao existe no Windows: avaliado ali, levantava
            # antes de chegar ao `_sinalizar_grupo`.
            _sinalizar_grupo(process, _SIGKILL)
    except Exception as e:
        print(f"⚠️ Não consegui encerrar o processo do job: {e}")


_SIGKILL = getattr(signal, "SIGKILL", signal.SIGTERM)
_NO_WINDOWS = os.name == "nt"


def _derrubar_arvore_no_windows(process) -> None:
    """O equivalente do `killpg` no Windows, que nao tem grupo de processos.

    `taskkill /T` segue a arvore pelo processo pai -- e por isso tem de vir
    ANTES de qualquer `terminate()`: com o `main.py` morto, os ffmpeg ficam sem
    pai vivo e o `/T` nao os acha mais. No Windows isso importa em dobro, porque
    arquivo aberto nao se apaga: um ffmpeg orfao seguraria o video e o "apagar
    projeto" responderia que nao conseguiu.
    """
    subprocess.run(
        ["taskkill", "/PID", str(process.pid), "/T", "/F"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if process.poll() is None:
        process.kill()


def _sinalizar_grupo(process, sinal) -> None:
    """Manda o sinal ao `main.py` E aos ffmpeg que ele abriu.

    O job nasce em grupo proprio (`start_new_session` no `run_job`), e o grupo e
    o unico jeito de alcancar os netos: o `main.py` morto nao repassa sinal a
    ninguem. Sem isto, apagar um projeto em andamento deixava um ffmpeg orfao
    gravando na pasta recem-apagada -- o arquivo que "voltava" depois.
    Sem grupo (um processo de teste), cai no sinal so para ele. No Windows, a
    arvore inteira cai de uma vez (`_derrubar_arvore_no_windows`).
    """
    if _NO_WINDOWS:
        _derrubar_arvore_no_windows(process)
        return
    try:
        grupo = os.getpgid(process.pid)
        # So o grupo que o proprio job lidera. Um processo que nao nasceu com
        # `start_new_session` esta no grupo do SERVIDOR, e o killpg ali
        # derrubaria o uvicorn junto com o job.
        if grupo != process.pid or grupo == os.getpgrp():
            raise PermissionError("processo sem grupo proprio")
        os.killpg(grupo, sinal)
    except (AttributeError, ProcessLookupError, PermissionError, OSError):
        if sinal == _SIGKILL:
            process.kill()
        else:
            process.terminate()


# Espera antes de cada tentativa de apagar. No Docker Desktop a pasta e do
# Windows, e o Windows nao apaga arquivo aberto: um ffmpeg que ainda nao acabou
# de morrer, o antivirus lendo o mp4 recem-escrito, o Explorer gerando a
# miniatura. Dois segundos costumam bastar; o que sobrar vira erro na tela.
_ESPERAS_PARA_APAGAR = (0.0, 0.5, 1.5)


def _o_que_sobrou(pasta: str) -> list:
    if not os.path.exists(pasta):
        return []
    restos = [os.path.join(raiz, nome)
              for raiz, _pastas, nomes in os.walk(pasta) for nome in nomes]
    return restos or [pasta]


def _apagar_pasta_do_job(job_id: str) -> list:
    """Apaga a pasta do projeto e o video enviado, e devolve o que SOBROU.

    Era um `rmtree(ignore_errors=True)` e pronto: um arquivo preso ficava no
    disco e o painel dizia "apagado". Se o que sobrava era o metadata, o projeto
    voltava sozinho na proxima listagem (`_recover_jobs_from_disk`); se era so
    o video, ninguem mais o via -- ficava ocupando disco sem aparecer em lugar
    nenhum. Bloqueante (dorme entre as tentativas): chamar numa thread.
    """
    path = os.path.join(OUTPUT_DIR, job_id)

    def enviados():
        # O video ENVIADO (nao o baixado, que mora na pasta do job) fica em
        # `uploads/<job_id>_<nome>`. Sem a varredura por idade
        # (JOB_RETENTION_SECONDS = 0), apagar o projeto e a unica coisa que o
        # tira do disco.
        return glob.glob(os.path.join(UPLOAD_DIR, f"{glob.escape(job_id)}_*"))

    sobrou = []
    for espera in _ESPERAS_PARA_APAGAR:
        if espera:
            time.sleep(espera)
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
        for fonte in enviados():
            try:
                os.remove(fonte)
            except OSError:
                pass
        sobrou = _o_que_sobrou(path) + enviados()
        if not sobrou:
            return []
    return sobrou


def _recusar_se_sobrou(job_id: str, sobrou: list) -> None:
    """409 com o motivo, em vez de dizer "apagado" com arquivo no disco."""
    if not sobrou:
        return
    print(f"⚠️ Projeto {job_id}: {len(sobrou)} arquivo(s) não saíram do disco: "
          f"{[os.path.basename(p) for p in sobrou[:3]]}")
    raise HTTPException(status_code=409, detail=(
        f"Não consegui apagar {len(sobrou)} arquivo(s) deste projeto "
        f"(ex.: {os.path.basename(sobrou[0])}). Algum programa está com eles "
        "abertos: um player de vídeo, a pasta aberta no Windows ou o antivírus. "
        "Feche e apague de novo."))


@app.post("/api/jobs/{job_id}/cancel")
async def cancel_job(job_id: str, request: Request):
    """Para um job em andamento.

    Antes disto nao havia como parar nada: o handle do Popen so existia como
    variavel local de `run_job`. Recarregar a pagina nao alcancava o processo, e
    matar o container tambem nao resolvia -- o manifesto de resume o
    ressuscitava no proximo boot. Daí os tres passos, nesta ordem:

    1. marcar como cancelado, para o `run_job` nao chamar isto de falha e para a
       fila nao iniciar um job que ainda esperava vaga;
    2. **apagar o manifesto**, senao o scan de resume o re-enfileira em 30s --
       era exatamente o que fazia um job "cancelado" voltar do nada;
    3. matar o processo, se ja houver um.
    """
    job = jobs.get(job_id) or _job_view_from_disk(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    await _assert_job_owner(request, job)

    if job.get('status') in ('completed', 'failed', 'cancelled'):
        return {"status": job.get('status'), "cancelled": False,
                "detail": "O job já tinha terminado."}

    _cancelled_jobs.add(job_id)
    _clear_resume_manifest(job_id)
    _terminar_processo(_job_processes.get(job_id))

    if job_id in jobs:
        jobs[job_id]['status'] = 'cancelled'
        jobs[job_id].setdefault('logs', LinhasDoLog()).append("Job cancelado pelo usuário.")
    print(f"🛑 Job cancelado pelo usuário: {job_id}")
    return {"status": "cancelled", "cancelled": True}


def _serie_do_projeto(job_id: str, job: dict) -> Optional[dict]:
    """O que a tela mostra de uma serie em partes (7.6), ou None.

    Do documento na pasta (pequeno, e existe desde o pedido) e do primeiro
    corte pronto, que traz o nome ja resolvido -- nunca do metadata inteiro,
    que carrega a transcricao de uma live de horas e seria lido a cada volta
    da lista.
    """
    spec = series.ler_spec(os.path.join(OUTPUT_DIR, job_id)) if _JOB_ID_RE.match(job_id or "") else None
    if spec is None:
        return None
    clipes = (job.get('result') or {}).get('clips') or []
    da_parte = next((c.get('serie') for c in clipes
                     if isinstance(c, dict) and isinstance(c.get('serie'), dict)), None) or {}
    return {
        "id": spec.get("id"),
        "nome": da_parte.get("nome") or spec.get("nome"),
        "partes": da_parte.get("partes"),
        "prontas": len(clipes),
        "duracao_parte_s": spec.get("duracao_parte_s"),
        "rotulo": spec.get("rotulo"),
        "agendar": bool(spec.get("agendar")),
    }


def _resumo_do_job(job_id: str, job: dict) -> dict:
    """Uma linha da lista de projetos. So o que a lista precisa desenhar --
    o log inteiro de um job de uma hora tem milhares de linhas e nao cabe aqui."""
    resultado = job.get('result') or {}
    clipes = resultado.get('clips') or []
    titulo = None
    capa = None
    if clipes:
        primeiro = clipes[0] or {}
        titulo = (primeiro.get('video_title_for_youtube_short')
                  or primeiro.get('title'))
        # A capa do cartao na tela de projetos e o proprio clipe: o navegador
        # baixa so o cabecalho (`preload="metadata"`) e desenha o primeiro
        # quadro. Nao ha campo de thumbnail no pipeline, e cria-lo significaria
        # gerar e guardar uma imagem por clipe para algo que o <video> ja faz.
        capa = primeiro.get('video_url')
    criado = job.get('created_at')
    if criado is None:
        try:
            criado = os.path.getmtime(os.path.join(OUTPUT_DIR, job_id))
        except OSError:
            criado = 0
    # Uma serie (7.6) se chama pelo nome dela, e nao "Nome - Parte 1".
    serie = _serie_do_projeto(job_id, job)
    if serie and serie.get("nome"):
        titulo = serie["nome"]
    # Um video de IA (7.7) ainda sem titulo se chama pela ideia -- ou, no
    # episodio de uma historia (7.8), pela historia e pelo numero.
    criacao = _criacao_do_projeto(job_id)
    if criacao and not titulo:
        titulo = criacao.get("ideia")
        if not titulo and criacao.get("historia"):
            titulo = estilos.titulo_do_episodio(criacao["historia"], criacao.get("episodio"), "")
    # A compilacao dos cortes (7.8) antes de terminar se chama pelo titulo pedido.
    compilacao_do_projeto = _compilacao_do_projeto(job_id)
    if compilacao_do_projeto and not titulo:
        titulo = compilacao_do_projeto.get("titulo")
    return {
        "job_id": job_id,
        "status": _presented_status(job_id, job),
        "title": titulo,
        "serie": serie,
        "criacao": criacao,
        "compilacao": compilacao_do_projeto,
        "source_url": _job_source_url(job),
        "clip_count": len(clipes),
        "first_clip_url": capa,
        "created_at": criado,
        "channel_id": job.get('channel_id'),
        **_stage_view(job),
    }


async def _jobs_do_pedido(request: Request) -> list:
    """(job_id, job) de tudo o que quem pediu pode ver, memoria e disco.

    Junta as duas metades porque as duas sao parciais: a memoria perde tudo num
    restart do container, e o disco nao conhece um job que ainda esta na fila
    (a pasta so nasce quando o `main.py` comeca a escrever).
    """
    _recover_jobs_from_disk()
    vistos = []
    for job_id, job in list(jobs.items()):
        # Era `if BILLING_ENABLED` -- o filtro so valia no modo pago, que nao
        # existe neste fork. Agora vale sempre, porque `_assert_job_owner` ganhou
        # a guarda de tenant e ela e no-op quando nao ha auth.
        try:
            await _assert_job_owner(request, job)
        except HTTPException:
            continue
        vistos.append((job_id, job))
    return vistos


@app.get("/api/jobs")
async def list_jobs(request: Request, canal: Optional[str] = None):
    """Os projetos deste usuario, do mais recente para o mais antigo.

    `?canal=<id>` fica so com os de um canal (Fase 7).
    """
    vistos = [_resumo_do_job(job_id, job)
              for job_id, job in await _jobs_do_pedido(request)
              if not canal or job.get('channel_id') == canal]
    vistos.sort(key=lambda j: j.get('created_at') or 0, reverse=True)
    return {"jobs": vistos}


@app.put("/api/jobs/{job_id}/canal")
async def mover_projeto(job_id: str, request: Request):
    """Poe o projeto num canal, ou tira (`{"channel_id": null}`).

    E o caminho dos projetos feitos antes dos canais existirem: todos nasceram
    sem canal. A pasta muda primeiro, porque e dela que a lista le; o banco
    acompanha falhando aberto, como no submit.
    """
    _exigir_json(request)
    if not _JOB_ID_RE.match(job_id or ""):
        raise HTTPException(status_code=404, detail="Job not found")
    job = jobs.get(job_id) or _job_view_from_disk(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    await _assert_job_owner(request, job)
    try:
        corpo = await request.json()
    except ValueError:
        raise HTTPException(status_code=400, detail="Corpo invalido.")
    if not isinstance(corpo, dict) or "channel_id" not in corpo:
        raise HTTPException(status_code=400, detail="Falta o channel_id (ou null para tirar do canal).")
    canal_id = corpo["channel_id"] or None
    if canal_id is not None:
        if not canais.id_valido(canal_id):
            raise HTTPException(status_code=400, detail="channel_id invalido.")
        existe = await canais.existe(canal_id)
        if existe is None:
            raise _erro_da_fila(RuntimeError("conferir o canal"))
        if not existe:
            raise HTTPException(status_code=404, detail="Canal nao encontrado.")
    pasta = job.get('output_dir') or os.path.join(OUTPUT_DIR, job_id)
    if not _gravar_canal_do_job(pasta, canal_id):
        raise HTTPException(status_code=500, detail="Nao consegui gravar na pasta do projeto.")
    job['channel_id'] = canal_id
    await canais.ligar_job(job_id, canal_id)
    return {"job_id": job_id, "channel_id": canal_id}


@app.delete("/api/jobs/{job_id}")
async def delete_job(job_id: str, request: Request):
    """Apaga um projeto: cancela se estiver rodando, depois remove a pasta.

    Cancelar **antes** de apagar nao e detalhe. Apagar a pasta debaixo de um
    `main.py` vivo deixa o processo escrevendo num diretorio que ja nao existe,
    e o manifesto sobrevive na memoria do scan -- foi assim que um job apagado a
    mao continuou aparecendo como se estivesse rodando.
    """
    job = jobs.get(job_id) or _job_view_from_disk(job_id)
    if job is None:
        # Ja nao existe: apagar o que nao existe e sucesso, nao erro. Mas o que
        # tiver sobrado de uma tentativa anterior sai agora.
        sobrou = await asyncio.to_thread(_apagar_pasta_do_job, job_id)
        jobs.pop(job_id, None)
        _recusar_se_sobrou(job_id, sobrou)
        await asyncio.to_thread(_anotar_projeto_apagado, job_id)
        await job_registry.apagar_job(job_id)
        return {"deleted": True}
    await _assert_job_owner(request, job)

    if job.get('status') in ('processing', 'queued'):
        _cancelled_jobs.add(job_id)
        _clear_resume_manifest(job_id)
        # Numa thread: espera o processo morrer (ate 5 s), e isso no laco do
        # servidor travaria toda requisicao enquanto isso.
        await asyncio.to_thread(_terminar_processo, _job_processes.get(job_id))

    jobs.pop(job_id, None)
    # Numa thread tambem: e rmtree de centenas de MB na pasta do Windows, com
    # espera entre as tentativas.
    sobrou = await asyncio.to_thread(_apagar_pasta_do_job, job_id)
    _recusar_se_sobrou(job_id, sobrou)
    await asyncio.to_thread(_anotar_projeto_apagado, job_id)
    # O registro no banco so sai depois dos arquivos: se o disco recusou, o
    # projeto ainda existe e a pessoa vai tentar de novo.
    await job_registry.apagar_job(job_id)
    print(f"🗑️  Projeto apagado: {job_id}")
    return {"deleted": True}


@app.get("/api/status/{job_id}")
async def get_status(job_id: str, request: Request):
    job = jobs.get(job_id)
    if job is None:
        job = _job_view_from_disk(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")

    await _assert_job_owner(request, job)
    linhas, horas = _log_com_horas(_visible_logs(job['logs']))
    return {
        "status": _presented_status(job_id, job),
        "logs": linhas,
        # A hora em que cada linha NASCEU (epoch), alinhada com `logs`. O
        # painel formata no fuso do navegador: o container roda em UTC e nao
        # sabe o fuso de quem olha.
        "log_times": horas,
        "result": job.get('result'),
        "timings": _job_timings(job_id),
        # O canal do projeto (Fase 7): a tela do projeto mostra de qual canal
        # ele e, e o "novo" dela ja abre o Criar nesse canal.
        "channel_id": job.get('channel_id'),
        # A serie em partes (7.6), quando o projeto e uma; e as partes que
        # nao sairam, quando o job acabou com buraco.
        "serie": _serie_com_faltas(job_id, job),
        # O video criado por IA (7.7): a ideia e, quando o roteiro ja saiu, o
        # titulo. A tela troca "cortes" por "video" e oferece "continuar de
        # onde parou" quando ele falha.
        "criacao": _criacao_do_projeto(job_id, com_titulo=True),
        "compilacao": _compilacao_do_projeto(job_id),
        # O carregamento (7.2): a etapa de cada corte, com a porcentagem do
        # enquadramento quando ha quadros medidos, e o tempo estimado pela
        # mediana desta maquina. So enquanto o job roda.
        **(await _carregamento(job_id, job)),
        **_stage_view(job),
    }


async def _carregamento(job_id: str, job: dict) -> dict:
    """`cortes` e `previsao` do `/api/status`. Fora do processamento, vazio.

    A previsao e calculada UMA vez por job, quando a duracao da fonte chega: o
    painel pergunta a cada poucos segundos, e ler o historico inteiro a cada
    pergunta seria trabalho para dar o mesmo numero. O que muda a cada pergunta
    e so o restante, que e conta de relogio.
    """
    if job.get('status') != 'processing':
        return {"cortes": [], "previsao": None, "sem_previsao": None}
    cortes = progresso.vista(job.get('cortes_progresso') or {},
                             (job.get('ready_files') or {}).keys())
    if job.get('fonte_s') and 'previsao' not in job:
        job['previsao'], job['medidos'] = await _prever_o_job(
            job_id, job['fonte_s'], bool(job.get('serie_job')))
    inicio = job.get('inicio_processamento')
    decorrido = time.time() - inicio if inicio else 0.0
    # Sem estimativa, o motivo: a duracao da fonte ainda nao chegou (o painel
    # espera calado), ou esta maquina ainda nao tem jobs medidos que bastem (o
    # painel diz quantos faltam). Um historico que nao deu para ler fica sem
    # motivo nenhum: dizer "0 medidos" ali seria afirmar o que ninguem leu.
    sem_previsao = None
    if job.get('previsao') is None:
        if not job.get('fonte_s'):
            sem_previsao = {"motivo": "fonte"}
        elif job.get('medidos') is not None:
            sem_previsao = {"motivo": "historico", "minimo": progresso.MINIMO_DE_JOBS,
                            "medidos": job['medidos']}
    return {"cortes": cortes,
            "previsao": progresso.restante(job.get('previsao'), decorrido),
            "sem_previsao": sem_previsao}


async def _prever_o_job(job_id: str, fonte_s: float, serie: bool) -> tuple:
    """`(previsao, medidos)`: quanto este job deve levar, pelos jobs medidos
    deste tenant (os mesmos do `/api/tempo`, sem repetir o job que esta no banco
    e no disco), e quantos jobs do mesmo tipo havia para isso. Falha aberto:
    sem historico legivel e `(None, None)`, e o painel nao mostra numero
    nenhum."""
    try:
        try:
            do_banco = await _timings_do_banco()
        except Exception:
            do_banco = []
        vistos = {job_id}
        recentes = []
        for jid, dados in do_banco:
            if jid not in vistos:
                vistos.add(jid)
                recentes.append(dados)
        for _mtime, jid, dados in await asyncio.to_thread(_timings_do_disco):
            if jid not in vistos:
                vistos.add(jid)
                recentes.append(dados)
        return (progresso.previsao(recentes, fonte_s, serie=serie),
                progresso.medidos(recentes, serie=serie))
    except Exception as e:
        print(f"⚠️  Tempo estimado do job {job_id}: {e}")
        return None, None


def _serie_com_faltas(job_id: str, job: dict) -> Optional[dict]:
    serie = _serie_do_projeto(job_id, job)
    if serie is None or job.get('status') != 'completed':
        return serie
    resumo = _serie_do_job(job_id) or {}
    return {**serie, "partes": resumo.get("partes") or serie.get("partes"),
            "faltando": list(resumo.get("faltando") or [])}


def _locate_source(job_id: str):
    """Find a job's source video on disk, or None.

    Upload jobs keep it in uploads/{job_id}_*; URL jobs keep the download in
    the job dir (--keep-original) under the name recorded as ``source_video``
    in metadata.json. Either way it ages out with the normal retention caps.
    """
    matches = [
        f for f in glob.glob(os.path.join(UPLOAD_DIR, f"{glob.escape(job_id)}_*"))
        if not os.path.basename(f).startswith("thumb_")
    ]
    if matches:
        return matches[0]
    try:
        meta_files = glob.glob(os.path.join(OUTPUT_DIR, job_id, "*_metadata.json"))
        if meta_files:
            with open(meta_files[0], 'r') as f:
                name = json.load(f).get('source_video')
            if name:
                candidate = os.path.join(OUTPUT_DIR, job_id, os.path.basename(name))
                if os.path.exists(candidate):
                    return candidate
    except Exception:
        pass
    return None


# How long a signed source URL stays valid. Long enough to survive an editing
# session and a page reload, short enough that a link leaked through a log, a
# referer or a shared screenshot is dead by the time anyone tries it.
SOURCE_URL_TTL_SECONDS = int(os.environ.get("SOURCE_URL_TTL_SECONDS", "21600"))


def _source_signature(job_id: str, exp: int) -> str:
    """HMAC tying a job id to an expiry, keyed on the app's JWT secret."""
    secret = (_cloud_config.settings.jwt_secret if BILLING_ENABLED else "") or ""
    msg = f"{job_id}:{exp}".encode()
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()[:32]


def _job_record(job_id: str):
    """The in-memory job record, or what the shared disk says about it."""
    return jobs.get(job_id) or _job_view_from_disk(job_id)


def _signed_source_url(job_id: str) -> str:
    """The URL to hand a `<video>` tag for this job's source.

    Every place that returns a source URL to the browser must go through here:
    a caller that builds the bare path instead ships a player that cannot
    authenticate, and the clip editor's source monitor 404s in cloud while
    working perfectly in self-host and in every test.
    """
    if not BILLING_ENABLED:
        return f"/api/source/{job_id}"
    exp = int(time.time()) + SOURCE_URL_TTL_SECONDS
    return f"/api/source/{job_id}?exp={exp}&sig={_source_signature(job_id, exp)}"


@app.get("/api/source-url/{job_id}")
async def get_source_url(job_id: str, request: Request):
    """Mint a short-lived signed URL for this job's source video.

    A `<video src>` cannot carry an Authorization header, which is why
    /api/source was left open in the first place. So the owner asks for a
    capability URL here, with the bearer token, and hands the player that.
    """
    record = _job_record(job_id)
    if record is None:
        # No record means no owner to check, and minting anyway would hand out
        # a working key to whoever asked: the one door in this design that
        # gives a capability without asking who you are. A real job resolves
        # here (metadata recovers it, an in-flight one has a manifest naming
        # its owner), so the only callers this turns away are asking about a
        # job that does not exist. Off billing there is nothing to protect and
        # the self-host preview must keep working.
        if BILLING_ENABLED:
            raise HTTPException(status_code=404, detail="Source not found")
    else:
        await _assert_job_owner(request, record)
    return {"url": _signed_source_url(job_id)}


@app.get("/api/source/{job_id}")
async def get_source_video(job_id: str, request: Request,
                           exp: int = 0, sig: str = ""):
    """Stream a job's original source video for the live-analysis preview and
    the clip editor's source monitor.

    Uploaded sources are blob URLs in the browser and don't survive a reload,
    so the recovered session points the preview here instead.

    This one endpoint serves the untouched original, which for a URL job is the
    file we downloaded. Left open it is a public downloader wearing a UUID, so
    a cloud job with an owner needs either a signed URL from /api/source-url or
    a bearer token on the request. Self-host and ownerless BYOK jobs are
    unchanged: there is no owner to check and no secret to sign with.
    """
    signed = (
        BILLING_ENABLED and sig
        and exp > time.time()
        and hmac.compare_digest(sig, _source_signature(job_id, exp))
    )
    # Gated on BILLING_ENABLED, not just on `signed`: _job_record falls through
    # to _job_view_from_disk, which rescans the whole output directory. Off
    # billing there is no owner to find, so that scan would run on every single
    # preview load and buy nothing.
    if not signed and BILLING_ENABLED:
        record = _job_record(job_id)
        if record is not None:
            await _assert_job_owner(request, record)
    source_path = _locate_source(job_id)
    if not source_path:
        raise HTTPException(status_code=404, detail="Source not found")
    return FileResponse(source_path, media_type="video/mp4")


@app.get("/api/jobs/{job_id}/download-all")
async def download_all_clips(job_id: str, request: Request):
    """Bundle the current version of every clip of a job into one ZIP."""
    await _ensure_job_files(job_id, request)
    if job_id in jobs:
        await _assert_job_owner(request, jobs[job_id])

    output_dir = os.path.join(OUTPUT_DIR, job_id)
    json_files = glob.glob(os.path.join(output_dir, "*_metadata.json"))
    if not json_files:
        raise HTTPException(status_code=404, detail="Job not found")

    with open(json_files[0], 'r', encoding='utf-8') as f:
        data = json.load(f)

    # The metadata file on disk never carries video_url — the pipeline doesn't
    # write it, it's injected into the in-memory job record. So prefer the live
    # record (it also tracks edits like subtitled_/hook_ renames) and fall back
    # to the canonical name a job/restore rebuilds, instead of finding nothing.
    base_name = os.path.basename(json_files[0]).replace('_metadata.json', '')

    files = []
    for i, clip in enumerate(data.get('shorts', [])):
        url = (_clip_em_memoria(jobs.get(job_id), i) or {}).get('video_url')
        url = url or clip.get('video_url')
        filename = (os.path.basename(url.split('/')[-1]) if url
                    else _canonical_clip_file(output_dir, base_name, i))
        path = os.path.join(output_dir, filename)
        if filename and os.path.exists(path):
            files.append((i, path))

    if not files:
        raise HTTPException(status_code=404, detail="No clip files found for this job")

    zip_path = os.path.join(output_dir, f"clips_{int(time.time())}.zip")

    def build_zip():
        # Videos are already compressed; store instead of deflate for speed.
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_STORED) as zf:
            for i, path in files:
                zf.write(path, arcname=f"clip_{i + 1:02d}_{os.path.basename(path)}")

    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, build_zip)

    return FileResponse(
        zip_path,
        media_type="application/zip",
        filename=f"cortes_{job_id[:8]}.zip",
        background=BackgroundTask(os.remove, zip_path),
    )


# --- Fila manual: o pacote do dia (Fase 3, bloco 3.2) -----------------------
# A secao 6 e explicita sobre o driver `manual` nao ser a versao capada: "ele
# automatiza 90% do trabalho... Faca ele entregar um pacote por dia: os cortes
# do dia mais um arquivo de legenda pronta pra colar". Estes dois endpoints sao
# essa entrega. O ZIP e montado por `publishers.pacote`, que nao sabe onde o
# pipeline guarda nada -- quem acha o arquivo atual de cada corte e este
# arquivo, que ja resolve as versoes derivadas em `_canonical_clip_file`.

def _post_meta_do_clip(clip: dict, credito: str = "") -> publishers.PostMeta:
    """O `PostMeta` a partir de um item de `shorts` do metadata.

    **Nao ha `video_description_for_youtube` no prompt de deteccao** -- so
    TikTok e Instagram. Entao a descricao de um Short sai da queda de
    `PostMeta.description_for`, que pega a primeira que existir. E o
    comportamento certo: um texto escrito para vertical curto serve aos tres, e
    nao ter descricao nao pode impedir a publicacao. O video longo (7.8) e o
    que tem a do YouTube -- com os capitulos --, e ela vem por ultimo no dict:
    a queda dos outros continua a de antes.

    `credito` e o que a licenca da fonte exige (7.5), lido da pasta do projeto
    (`.origem.json`) uma vez por job.
    """
    return publishers.PostMeta(
        title=(clip.get('video_title_for_youtube_short')
               or clip.get('title') or '').strip(),
        descriptions={
            'tiktok': clip.get('video_description_for_tiktok') or '',
            'instagram': clip.get('video_description_for_instagram') or '',
            'youtube': clip.get('video_description_for_youtube') or '',
        },
        credit=credito,
    )


def _itens_do_job(job_id: str):
    """Os cortes de um job como itens de pacote, ou lista vazia.

    Falha aberto em tudo: um job cuja pasta sumiu, cujo metadata esta corrompido
    ou que nunca terminou nao pode derrubar o pacote dos outros.
    """
    output_dir = os.path.join(OUTPUT_DIR, job_id)
    try:
        metas = glob.glob(os.path.join(output_dir, "*_metadata.json"))
    except OSError:
        return []
    if not metas:
        return []
    try:
        with open(metas[0], 'r', encoding='utf-8') as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    if not isinstance(data, dict):
        return []

    base_name = os.path.basename(metas[0]).replace('_metadata.json', '')
    # A origem e a licenca da fonte (7.5): o credito vai na descricao de todo
    # corte do projeto, no idioma do canal. Da pasta, e nao do banco: o pacote
    # do dia e a lista de projetos vem do disco.
    origem = licencas.ler_origem(output_dir)
    credito = licencas.credito(origem, (origem or {}).get("idioma"))
    # A compilacao (7.8) junta cortes de varias fontes: o credito de cada uma
    # que pede credito, uma linha por fonte (resolvido quando ela foi pedida).
    pedido_da_compilacao = _ler_json_da_pasta(job_id, ARQUIVO_DA_COMPILACAO) or {}
    creditos = [c for c in pedido_da_compilacao.get("creditos") or [] if isinstance(c, str)]
    if creditos:
        credito = "\n".join(dict.fromkeys(c for c in [credito, *creditos] if c))

    itens = []
    for i, clip in enumerate(data.get('shorts') or []):
        if not isinstance(clip, dict):
            continue
        # Mesma ordem de preferencia do `download_all_clips`: o registro em
        # memoria conhece as reedicoes (legenda, hook, recut), o metadata em
        # disco nunca carrega `video_url`, e o nome canonico e a ultima
        # reserva.
        # Pelo indice do corte, nunca pela posicao no resultado em memoria:
        # ali faltam os que nao renderizaram (`_clip_em_memoria`).
        url = (_clip_em_memoria(jobs.get(job_id), i) or {}).get('video_url')
        url = url or clip.get('video_url')
        filename = (os.path.basename(url.split('/')[-1]) if url
                    else _canonical_clip_file(output_dir, base_name, i))
        try:
            duracao = max(0.0, float(clip.get('end', 0)) - float(clip.get('start', 0)))
        except (TypeError, ValueError):
            duracao = 0.0
        rendered = publishers.RenderedClip(
            path=os.path.join(output_dir, filename), job_id=job_id, index=i,
            title=(clip.get('video_title_for_youtube_short') or '').strip(),
            duration_s=duracao, longo=clip.get('formato') == 'longo')
        itens.append(publishers.pacote.Item(clip=rendered,
                                            meta=_post_meta_do_clip(clip, credito)))
    return itens


async def _cortes_por_dia(request) -> dict:
    """Todos os cortes em disco, agrupados pela data do arquivo do corte.

    A data e a do **arquivo do corte**, e nao a do job: um job de ontem que
    ganhou legenda hoje produz um arquivo de hoje, e o pacote de hoje e onde a
    pessoa vai procurar por ele.

    **Este e o unico caminho da API que atravessa TODOS os jobs de uma vez**, e
    por isso o filtro de dono esta aqui mesmo sendo hoje um no-op (self-host,
    `_assert_job_owner` retorna cedo com `BILLING_ENABLED` falso). Um endpoint
    que junta o disco inteiro num ZIP e exatamente o que nao pode ganhar escopo
    de tenant depois, na pressa da Fase 4 -- o buraco ja teria vazado por
    meses. Mesma forma do `list_jobs`: quem nao e do dono e pulado, nao
    recusado, senao um job de outro derrubaria o pacote inteiro.
    """
    _recover_jobs_from_disk()
    por_dia = {}
    try:
        entradas = os.listdir(OUTPUT_DIR)
    except OSError:
        return por_dia
    # O dia e o de quem usa (7.5): no Docker o processo esta em UTC.
    fuso_do_tenant = fuso_de_quem_usa.tz_do_tenant(db.tenant_atual())
    for job_id in entradas:
        if not _JOB_ID_RE.match(job_id):
            continue
        registro = jobs.get(job_id) or _job_view_from_disk(job_id)
        if registro is None:
            continue
        try:
            await _assert_job_owner(request, registro)
        except HTTPException:
            continue
        for item in _itens_do_job(job_id):
            try:
                dia = publishers.pacote.dia_de(os.path.getmtime(item.clip.path),
                                               fuso_do_tenant)
            except OSError:
                continue
            por_dia.setdefault(dia, []).append(item)
    return por_dia


#: As plataformas que tem pacote do dia, e o nome de cada uma nas frases: todas
#: as do cadastro (`plataformas.py`), as chinesas inclusive (7.10).
PLATAFORMAS_DO_PACOTE = dict(plataformas.NOMES)


def _vai_no_pacote(item, plataforma: str) -> bool:
    """O video longo (7.8) e horizontal e vai so para o YouTube e o Bilibili:
    os pacotes das outras nao o levam -- postado a mao ali, ele sairia
    espremido numa tela em pe."""
    return not getattr(item.clip, "longo", False) or plataforma in PLATAFORMAS_DO_VIDEO_LONGO


# --- O texto do post no idioma da plataforma (7.10) ---------------------------
# As chinesas buscam e recomendam pelo texto do post, em chines. A traducao e
# do `traducao.py`, num subprocesso (ver o docstring de la), e fica guardada na
# pasta de cada projeto: o pacote e a publicacao so esperam por ela da primeira
# vez que um texto aparece.

#: Quanto o pacote e a publicacao esperam a traducao antes de seguir com o texto
#: original. Um provedor travado nao pode prender o download do pacote.
TRADUCAO_TIMEOUT = float(os.environ.get("TRADUCAO_TIMEOUT_SECONDS", "120"))

#: Uma traducao por vez: dois pedidos do mesmo pacote ao mesmo tempo gastariam a
#: cota duas vezes pelo mesmo texto. O segundo espera e acha a do primeiro.
_TRAVA_DA_TRADUCAO = asyncio.Lock()


def _com_traducao_guardada(itens: list, plataforma: str, idioma: str) -> tuple:
    """Os itens com a traducao que ja esta nas pastas, e `[(pasta, origem)]`
    dos que faltam. Le disco: roda fora do loop."""
    import dataclasses
    prontos, faltam = [], []
    for item in itens:
        pasta = os.path.join(OUTPUT_DIR, item.clip.job_id)
        origem = traducao.origem_de(item.meta, plataforma)
        if traducao.ja_esta_no_idioma(origem, idioma):
            prontos.append(dataclasses.replace(
                item, meta=dataclasses.replace(item.meta, language=idioma)))
            continue
        feita = traducao.guardada(pasta, idioma, origem)
        if feita:
            prontos.append(dataclasses.replace(
                item, meta=traducao.aplicar(item.meta, plataforma, feita, idioma)))
            continue
        prontos.append(item)
        faltam.append((pasta, origem))
    return prontos, faltam


def _traduzir_no_subprocesso(pedido: dict) -> None:
    """`python traducao.py` com o pedido na entrada. Nunca levanta: o que nao
    sair traduzido segue no texto original."""
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "traducao.py")
    env = os.environ.copy()
    # O log do subprocesso tem emoji e chines; num cano, o Python do Windows
    # escreveria na pagina de codigo antiga e morreria no primeiro print.
    env.setdefault("PYTHONIOENCODING", "utf-8")
    try:
        feito = subprocess.run(
            [sys.executable, "-u", script], input=json.dumps(pedido).encode("utf-8"),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
            cwd=os.path.dirname(script), timeout=TRADUCAO_TIMEOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        print(f"🈶 Traducao: sem resposta em {TRADUCAO_TIMEOUT:.0f}s; o texto vai no original.")
        return
    except Exception as e:
        print(f"🈶 Traducao: nao consegui rodar ({type(e).__name__}: {e}); o texto vai no original.")
        return
    for linha in (feito.stdout or b"").decode("utf-8", "replace").splitlines():
        if linha.strip():
            print(linha)


async def _na_lingua_da_plataforma(itens: list, plataforma: str) -> tuple:
    """Os itens com o texto no idioma da plataforma, e o conjunto
    `{(job_id, indice)}` dos que ficaram no original.

    Plataforma sem idioma proprio (YouTube, TikTok, Instagram) devolve os itens
    como vieram, sem tocar em disco. Falha aberto em tudo."""
    regra = plataformas.de(plataforma)
    if regra is None or not regra.idioma or not itens:
        return itens, set()
    idioma = regra.idioma
    try:
        prontos, faltam = await asyncio.to_thread(_com_traducao_guardada, itens, plataforma, idioma)
        if faltam:
            async with _TRAVA_DA_TRADUCAO:
                # Quem esperou a vez pode achar tudo pronto pelo pedido anterior.
                prontos, faltam = await asyncio.to_thread(
                    _com_traducao_guardada, itens, plataforma, idioma)
                if faltam:
                    await asyncio.to_thread(_traduzir_no_subprocesso,
                                            traducao.pedido(idioma, faltam))
                    prontos, faltam = await asyncio.to_thread(
                        _com_traducao_guardada, itens, plataforma, idioma)
    except Exception as e:
        print(f"🈶 Traducao: {type(e).__name__}: {e}; o texto vai no original.")
        return itens, {(i.clip.job_id, i.clip.index) for i in itens}
    sem = {(i.clip.job_id, i.clip.index) for i in prontos if i.meta.language != idioma}
    return prontos, sem


#: O que a publicacao diz quando o texto de uma plataforma chinesa foi no original.
SEM_TRADUCAO = ("o texto ficou no idioma original, porque a tradução para o chinês não "
                "saiu: nenhuma IA de texto respondeu a tempo")


@app.get("/api/publicacoes/dias")
async def listar_dias_com_cortes(request: Request):
    """Os dias que tem corte, do mais recente para o mais antigo.

    E o que o painel desenha para oferecer o pacote. `dia` vem no formato ISO
    e no fuso da maquina do servidor (ver `publishers.pacote.dia_de`).
    `por_plataforma` diz quantos vao no pacote de cada uma: o video longo
    (7.8) so vai no do YouTube. `cortes` continua sendo o total (o painel de
    antes le so ele).
    """
    por_dia = await _cortes_por_dia(request)
    dias = [{"dia": dia, "cortes": len(itens),
             "por_plataforma": {p: sum(1 for i in itens if _vai_no_pacote(i, p))
                                for p in PLATAFORMAS_DO_PACOTE}}
            for dia, itens in sorted(por_dia.items(), reverse=True)]
    return {"dias": dias,
            "hoje": publishers.pacote.hoje(fuso_de_quem_usa.tz_do_tenant(db.tenant_atual()))}


@app.get("/api/publicacoes/pacote")
async def baixar_pacote_do_dia(request: Request,
                               dia: Optional[str] = None,
                               plataforma: str = "youtube"):
    """O pacote do dia: os cortes mais a legenda pronta para colar.

    **Sem `dia`, vale o dia mais recente que TEM corte**, e nao "hoje". Pedir o
    pacote as nove da manha e receber um ZIP vazio porque o job da noite caiu no
    dia anterior seria o tipo de precisao que so atrapalha -- e a data vai
    escrita no nome do arquivo e dentro do LEIA-ME, entao nao ha como confundir
    qual dia veio.
    """
    if plataforma not in PLATAFORMAS_DO_PACOTE:
        raise HTTPException(status_code=400,
                            detail=f"Plataforma desconhecida: {plataforma}")

    todos = await _cortes_por_dia(request)
    if not todos:
        raise HTTPException(status_code=404,
                            detail="Nenhum corte em disco para empacotar.")
    # O video longo (7.8) so vai no pacote do YouTube; um dia so com ele nao
    # tem pacote para o TikTok nem para o Instagram.
    por_dia = {d: [i for i in itens if _vai_no_pacote(i, plataforma)]
               for d, itens in todos.items()}
    por_dia = {d: itens for d, itens in por_dia.items() if itens}
    nome_da_plataforma = PLATAFORMAS_DO_PACOTE[plataforma]
    so_longo = plataformas.lista_de_nomes(PLATAFORMAS_DO_VIDEO_LONGO)
    if not por_dia:
        raise HTTPException(status_code=404, detail=(
            f"Nenhum corte para o {nome_da_plataforma} em disco: os vídeos longos vão "
            f"só para {so_longo}."))
    escolhido = dia or max(por_dia)
    itens = por_dia.get(escolhido)
    if not itens:
        raise HTTPException(
            status_code=404,
            detail=(f"Nenhum corte para o {nome_da_plataforma} em {escolhido}"
                    + (f" (os vídeos longos vão só para {so_longo})" if escolhido in todos else "")
                    + f". Dias com corte: {', '.join(sorted(por_dia, reverse=True)[:5])}"))

    if plataforma == "youtube":
        # O LEIA-ME lembra o "feito para criancas" dos cortes de canal infantil
        # (7.5): postando a mao, quem marca e a pessoa.
        import dataclasses
        criancas: dict = {}
        marcados = []
        for item in itens:
            if item.clip.job_id not in criancas:
                try:
                    criancas[item.clip.job_id] = await _para_criancas(item.clip.job_id)
                except Exception:
                    criancas[item.clip.job_id] = False
            marcados.append(dataclasses.replace(
                item, meta=dataclasses.replace(item.meta,
                                               made_for_kids=criancas[item.clip.job_id])))
        itens = marcados

    # O texto no idioma da plataforma (7.10): as chinesas recebem o post em
    # chines. O que nao sair traduzido vai no original, e o LEIA-ME diz qual.
    itens, _sem_traducao = await _na_lingua_da_plataforma(itens, plataforma)

    nome = publishers.pacote.nome_do_pacote(escolhido, plataforma)
    destino = os.path.join(OUTPUT_DIR, f"pacote_{uuid.uuid4().hex[:8]}_{nome}")
    loop = asyncio.get_event_loop()
    resultado = await loop.run_in_executor(
        None, lambda: publishers.pacote.montar(itens, destino, plataforma,
                                               escolhido))
    print(f"📦 Pacote de {resultado.dia} ({plataforma}): "
          f"{resultado.cortes} corte(s)"
          + (f", {len(resultado.faltando)} sem arquivo" if resultado.faltando else ""))
    return FileResponse(destino, media_type="application/zip", filename=nome,
                        background=BackgroundTask(os.remove, destino))


# --- Project restore (paid mode) --------------------------------------------
# Re-hydrates an archived project from R2 back into output/{job_id}/ so every
# edit endpoint works on it again. Restored files land with a fresh mtime, so
# the retention clock restarts; re-restoring after a purge is cheap.
_restore_locks: Dict[str, asyncio.Lock] = {}
# Job ids are uuid4 strings; anything else under /videos is not a job dir
# (thumbnails, stray probes) and must not reach the database.
_JOB_ID_RE = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')


@app.post("/api/projects/{job_id}/restore")
async def restore_project(job_id: str, request: Request):
    if not BILLING_ENABLED:
        raise HTTPException(status_code=404, detail="Not found")
    from sqlalchemy import select
    from cloud.auth import get_current_user_required
    from cloud.models import Project
    from cloud import database as cloud_db, storage as cloud_storage

    user = await get_current_user_required(request)
    async with cloud_db.session() as s:
        proj = (await s.execute(
            select(Project).where(Project.job_id == job_id)
        )).scalar_one_or_none()
    if proj is None or str(proj.user_id) != str(user.id):
        raise HTTPException(status_code=404, detail="Project not found")

    await _restore_job_files(job_id, proj, str(user.id))
    return {
        "job_id": job_id,
        "status": "completed",
        "result": jobs[job_id]['result'],
        "project_state": proj.state,
        "title": proj.title,
    }


async def _restore_job_files(job_id: str, proj, user_id: str) -> bool:
    """Bring a project's working files back from R2 and register the job.

    The ownership check is the caller's job: ``restore_project`` (the
    endpoint) verifies the session, ``_restore_for_public_path`` serves files
    that are public by job id anyway. Returns True when files were actually
    pulled, False on the idempotent fast path (everything already on disk).
    """
    from cloud import storage as cloud_storage

    pulled = False
    # Per-job lock: a double click must not download the project twice.
    lock = _restore_locks.setdefault(job_id, asyncio.Lock())
    async with lock:
        job_dir = os.path.join(OUTPUT_DIR, job_id)

        # Idempotent fast path: everything the project needs is already on disk.
        needed = {os.path.basename(proj.metadata_r2_key)}
        for c in (proj.state or {}).get("clips", []):
            for k in ("original_file", "server_file"):
                if c.get(k):
                    needed.add(c[k])
        if os.path.isdir(job_dir) and all(
            os.path.exists(os.path.join(job_dir, f)) for f in needed
        ):
            os.utime(job_dir, None)  # restart the retention clock
        else:
            prefix = cloud_storage.job_key(user_id, job_id, "")
            keys = await asyncio.to_thread(cloud_storage.list_keys, prefix)
            if not keys:
                raise HTTPException(status_code=502,
                                    detail="Project files are no longer available")
            # Download into a temp dir first so a partial failure never leaves a
            # half-restored job dir that the fast path would mistake for complete.
            tmp_dir = job_dir + ".restoring"
            shutil.rmtree(tmp_dir, ignore_errors=True)
            os.makedirs(tmp_dir, exist_ok=True)
            sem = asyncio.Semaphore(3)

            async def _download(key):
                fname = os.path.basename(key)
                if not fname:
                    return
                async with sem:
                    await asyncio.to_thread(
                        cloud_storage.download_file, key, os.path.join(tmp_dir, fname))

            try:
                await asyncio.gather(*(_download(k) for k in keys))
            except Exception as e:
                shutil.rmtree(tmp_dir, ignore_errors=True)
                raise HTTPException(status_code=502, detail=f"Restore download failed: {e}")
            # Owner sidecar keeps the multi-tenant guard after a server restart.
            with open(os.path.join(tmp_dir, ".owner"), "w") as f:
                f.write(user_id)
            pulled = True
            if os.path.isdir(job_dir):
                for fname in os.listdir(tmp_dir):
                    shutil.move(os.path.join(tmp_dir, fname), os.path.join(job_dir, fname))
                shutil.rmtree(tmp_dir, ignore_errors=True)
                os.utime(job_dir, None)
            else:
                os.rename(tmp_dir, job_dir)

        # Register (or refresh) the in-memory job — same shape as
        # _recover_jobs_from_disk, so every edit endpoint works unchanged.
        json_files = glob.glob(os.path.join(job_dir, "*_metadata.json"))
        if not json_files:
            raise HTTPException(status_code=502, detail="Project metadata missing")
        with open(json_files[0], 'r') as f:
            data = json.load(f)
        base_name = os.path.basename(json_files[0]).replace('_metadata.json', '')
        clips = data.get('shorts', [])
        for i, clip in enumerate(clips):
            if not clip.get('video_url'):
                clip['video_url'] = (
                    f"/videos/{job_id}/"
                    f"{_canonical_clip_file(job_dir, base_name, i)}")
        jobs[job_id] = {
            'status': 'completed',
            'logs': LinhasDoLog(["♻️ Project restored from your library."]),
            'output_dir': job_dir,
            'user_id': user_id,
            'result': {'clips': clips, 'cost_analysis': data.get('cost_analysis')},
        }
    if pulled:
        print(f"♻️  Restored {job_id} from the library (working files were gone).")
    return pulled


async def _restore_for_public_path(job_id: str) -> bool:
    """Restorer for the /videos mount: a miss under /videos/<job_id>/ pulls
    the project back from R2 for its owner, without a session. Those files
    are public by job id already (the mount has no auth), so this grants
    nothing new; it only stops a reopened project's players from 404ing
    while the API side is still restoring it. True means "look again".
    """
    if not BILLING_ENABLED or not _JOB_ID_RE.match(job_id or ""):
        return False
    from sqlalchemy import select
    from cloud.models import Project
    from cloud import database as cloud_db
    async with cloud_db.session() as s:
        proj = (await s.execute(
            select(Project).where(Project.job_id == job_id)
        )).scalar_one_or_none()
    if proj is None:
        return False
    try:
        await _restore_job_files(job_id, proj, str(proj.user_id))
    except HTTPException as e:
        print(f"⚠️  /videos restore of {job_id} failed: {e.detail}")
        return False
    except Exception as e:
        print(f"⚠️  /videos restore of {job_id} failed: {e}")
        return False
    return True


async def _ensure_job_files(job_id: str, request: Request) -> bool:
    """Make a completed job usable again after its working files vanished.

    OUTPUT_DIR is not durable — a container restart or redeploy wipes it — so
    endpoints that read a job's files would 404 on a project the user can still
    see in their library. Pull it back from R2 on demand (same path as the
    explicit /restore), so editing keeps working instead of dead-ending.

    Returns True when the job is available afterwards. Never raises: callers
    keep their own 404s for jobs that genuinely don't exist.
    """
    job_dir = os.path.join(OUTPUT_DIR, job_id)
    if job_id in jobs and glob.glob(os.path.join(job_dir, "*_metadata.json")):
        return True
    if not BILLING_ENABLED:
        return False
    try:
        await restore_project(job_id, request)
        return True
    except HTTPException:
        return False
    except Exception as e:
        print(f"⚠️  Auto-restore failed for {job_id}: {e}")
        return False


from editor import VideoEditor
from subtitles import generate_srt, generate_ass, burn_subtitles, generate_srt_from_video
# `cut_clip` corta o trecho do preview do §5. Vem do `ffmpeg_utils` e nao do
# `main` de proposito: o `ffmpeg_utils` nao traz a pilha de ML junto, e este
# import e de topo -- o `app.py` roda sob o uvicorn.
from ffmpeg_utils import cut_clip
from hooks import add_hook_to_video
from thumbnail import (analyze_video_for_titles, refine_titles, generate_thumbnail,
                       generate_youtube_description, extract_face_frames)

class EditRequest(BaseModel):
    job_id: str
    clip_index: int
    api_key: Optional[str] = None
    input_filename: Optional[str] = None

@app.post("/api/edit")
async def edit_clip(
    req: EditRequest,
    request: Request,
):
    # Cloud (paid) mode disables BYOK: ignore any body api_key so it can't skip
    # the entitlement gate or metering (mirrors resolve_gemini ignoring the
    # header). Self-host keeps BYOK — the body key wins there.
    body_key = None if BILLING_ENABLED else req.api_key
    final_api_key = body_key or await resolve_gemini(request)

    if not final_api_key:
        raise gemini_missing_error()

    await _ensure_job_files(req.job_id, request)
    if req.job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")

    job = jobs[req.job_id]
    await _assert_job_owner(request, job)
    if 'result' not in job or 'clips' not in job['result']:
        raise HTTPException(status_code=400, detail="Job result not available")

    # Meter the managed Gemini call so it can't be looped for free. Skip only for
    # genuine BYOK (self-host body key) — in cloud, body_key is always None.
    edit_minutes = _cloud_config.MANAGED_ANALYSIS_MINUTES if BILLING_ENABLED else 0
    reservation_id = None if body_key else await reserve_managed_action(
        request, edit_minutes, req.job_id, "edit")

    try:
        # Resolve Input Path: Prefer explict input_filename from frontend (chaining edits)
        if req.input_filename:
            # Security: Ensure just a filename, no paths
            safe_name = os.path.basename(req.input_filename)
            input_path = os.path.join(OUTPUT_DIR, req.job_id, safe_name)
            filename = safe_name
        else:
            # Fallback to original clip
            clip = _clip_em_memoria(job, req.clip_index)
            if clip is None or not clip.get('video_url'):
                raise HTTPException(status_code=404, detail="Clip not found")
            filename = clip['video_url'].split('/')[-1]
            input_path = os.path.join(OUTPUT_DIR, req.job_id, filename)
        
        if not os.path.exists(input_path):
             raise HTTPException(status_code=404, detail=f"Video file not found: {input_path}")

        # Edit the clip WITHOUT its burned captions, then put them back on top —
        # otherwise the captions are baked into the edit and the next subtitle
        # pass stacks a second layer over them (see _reapply_captions).
        clean_name = _strip_burned_captions(os.path.join(OUTPUT_DIR, req.job_id), filename)
        had_captions = clean_name != filename
        if had_captions:
            filename = clean_name
            input_path = os.path.join(OUTPUT_DIR, req.job_id, clean_name)

        # Define output path for edited video
        edited_filename = f"edited_{filename}"
        output_path = os.path.join(OUTPUT_DIR, req.job_id, edited_filename)
        
        # Run editing in a thread to avoid blocking main loop
        # Since VideoEditor uses blocking calls (subprocess, API wait)
        def run_edit():
            editor = VideoEditor(api_key=final_api_key)
            
            # SAFE FILE RENAMING STRATEGY (Avoid UnicodeEncodeError in Docker)
            # Create a safe ASCII filename in the same directory
            safe_filename = f"temp_input_{req.job_id}.mp4"
            safe_input_path = os.path.join(OUTPUT_DIR, req.job_id, safe_filename)
            
            # Copy original file to safe path
            # (Copy is safer than rename if something crashes, we keep original)
            shutil.copy(input_path, safe_input_path)
            
            try:
                # 1. Upload (using safe path)
                vid_file = editor.upload_video(safe_input_path)
                
                # 2. Get duration
                import cv2
                cap = cv2.VideoCapture(safe_input_path)
                fps = cap.get(cv2.CAP_PROP_FPS)
                frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
                width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                duration = frame_count / fps if fps else 0
                cap.release()
                
                # Load transcript from metadata
                transcript = None
                try:
                    meta_files = glob.glob(os.path.join(OUTPUT_DIR, req.job_id, "*_metadata.json"))
                    if meta_files:
                        with open(meta_files[0], 'r') as f:
                            data = json.load(f)
                            transcript = data.get('transcript')
                except Exception as e:
                    print(f"⚠️ Could not load transcript for editing context: {e}")

                # 3. Get Plan (Filter String)
                # Zooms would crop burned-in captions/hooks off screen, so tell
                # the editor when the source already carries them. `filename` is
                # the original clip name (safe_input_path is an ASCII temp copy).
                has_captions = ("subtitled_" in filename) or ("hook_" in filename) or ("hooked_" in filename)
                filter_data = editor.get_ffmpeg_filter(vid_file, duration, fps=fps, width=width, height=height, transcript=transcript, has_captions=has_captions)
                
                # 4. Apply
                # Use safe output name first
                safe_output_path = os.path.join(OUTPUT_DIR, req.job_id, f"temp_output_{req.job_id}.mp4")
                editor.apply_edits(safe_input_path, safe_output_path, filter_data)
                
                # Move result to final destination (rename works even if dest name has unicode if filesystem supports it, 
                # but python might still struggle if locale is broken? No, os.rename usually handles it better than subprocess args)
                # Actually, output_path is defined above: f"edited_{filename}"
                # If filename has unicode, output_path has unicode.
                # Let's hope shutil.move / os.rename works.
                if os.path.exists(safe_output_path):
                    shutil.move(safe_output_path, output_path)
                
                return filter_data
            finally:
                # Cleanup temp safe input
                if os.path.exists(safe_input_path):
                    os.remove(safe_input_path)

        # Run in thread pool
        loop = asyncio.get_event_loop()
        plan = await loop.run_in_executor(None, run_edit)

        # Captions back on top, so the clip the user sees keeps them and the
        # clean edited file stays available for a later restyle.
        if had_captions:
            recap = await loop.run_in_executor(
                None, _reapply_captions, req.job_id, req.clip_index, output_path)
            if recap:
                edited_filename = os.path.basename(recap)

        new_video_url = f"/videos/{req.job_id}/{edited_filename}"

        # Persist the new current file like /api/subtitle does: in-memory job
        # result + metadata.json, so reload/recovery/re-archive see this version.
        mem_clip = _clip_em_memoria(job, req.clip_index)
        if mem_clip is not None:
            mem_clip['video_url'] = new_video_url
        try:
            meta_files = glob.glob(os.path.join(OUTPUT_DIR, req.job_id, "*_metadata.json"))
            if meta_files:
                with open(meta_files[0], 'r') as f:
                    meta = json.load(f)
                shorts = meta.get('shorts', [])
                if req.clip_index < len(shorts):
                    shorts[req.clip_index]['video_url'] = new_video_url
                    meta['shorts'] = shorts
                    with open(meta_files[0], 'w') as f:
                        json.dump(meta, f, indent=4)
        except Exception as e:
            print(f"⚠️ Failed to update metadata.json: {e}")

        _archive_clip_edit_bg(req.job_id, req.clip_index, edited_filename)

        if reservation_id:
            await _metering.commit_reservation(reservation_id)
        return {
            "success": True,
            "new_video_url": new_video_url,
            "edit_plan": plan
        }

    except Exception as e:
        if reservation_id:
            await _metering.release_reservation(reservation_id)
        print(f"❌ Edit Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

class CaptionWordIn(BaseModel):
    """One user-edited caption word, clip-relative ms — the same shape the
    /transcript endpoint hands the subtitle modal."""
    text: str
    startMs: int
    endMs: int


class SubtitleRequest(BaseModel):
    job_id: str
    clip_index: int
    position: str = "bottom" # top, middle, bottom
    font_size: int = 16
    font_name: str = "Verdana"
    font_color: str = "#FFFFFF"
    border_color: str = "#000000"
    border_width: int = 2
    bg_color: str = "#000000"
    bg_opacity: float = 0.0
    style: str = "classic"  # classic (uniform color) or karaoke (word highlight)
    highlight_color: str = "#FFD700"
    effect: str = "none"  # none | glow | pop | box (karaoke only)
    base_opacity: float = 1.0  # opacity of non-active words (dimmed modern look)
    uppercase: bool = False
    input_filename: Optional[str] = None
    # User-edited caption words. When present, the burn uses them VERBATIM
    # instead of regenerating from the stored transcript — without this, text
    # edits in the modal were silently discarded on the server render path.
    words: Optional[List[CaptionWordIn]] = None
    # O documento da secao 5 (`template.py`). Quando vem, ele MANDA no estilo:
    # os campos soltos acima sao a sobreposicao por clipe do modal, e o
    # documento e "o meu estilo", escrito uma vez. Misturar os dois -- deixar o
    # modal vencer campo a campo -- tornaria o template decorativo, porque o
    # modal sempre manda todos os campos, preenchidos com os defaults dele.
    template: Optional[dict] = None
    # Preview do §5: queima so os primeiros N segundos, para conferir o estilo
    # sem esperar o clipe inteiro. Nao mexe no metadata -- preview nao e
    # entregavel, e trocar o `video_url` do clipe por um trecho de 3s seria
    # perder o clipe de vista.
    preview_seconds: Optional[float] = None
    # Os emojis sugeridos (7.2) por cima da legenda. None mantem o que o corte
    # ja tinha (ou o que o template diz); um site anterior nunca manda o campo.
    emojis: Optional[bool] = None


@app.get("/api/clip/{job_id}/{clip_index}/transcript")
async def get_clip_transcript(job_id: str, clip_index: int, request: Request):
    """Return word-level captions for a specific clip, formatted for Remotion."""
    await _ensure_job_files(job_id, request)
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")

    await _assert_job_owner(request, jobs[job_id])
    output_dir = os.path.join(OUTPUT_DIR, job_id)
    json_files = glob.glob(os.path.join(output_dir, "*_metadata.json"))

    if not json_files:
        raise HTTPException(status_code=404, detail="Metadata not found")

    with open(json_files[0], 'r') as f:
        data = json.load(f)

    transcript = data.get('transcript')
    if not transcript:
        raise HTTPException(status_code=400, detail="Transcript not found in metadata")

    clips = data.get('shorts', [])
    if clip_index >= len(clips):
        raise HTTPException(status_code=404, detail="Clip not found")

    clip_data = clips[clip_index]

    # Recut clips are concatenations of source segments; remap the transcript
    # onto the clip timeline so every consumer keeps its flat start..end logic.
    recipe_segments = (clip_data.get('recipe') or {}).get('segments')
    if recipe_segments:
        transcript = recut.virtual_transcript(transcript, recipe_segments)
        clip_start, clip_end = 0.0, recut.total_duration(recipe_segments)
    else:
        clip_start = clip_data.get('start', 0)
        clip_end = clip_data.get('end', 0)

    # Extract words within clip range and convert to CaptionWord format
    captions = []
    for segment in transcript.get('segments', []):
        for word_info in segment.get('words', []):
            if word_info['end'] > clip_start and word_info['start'] < clip_end:
                captions.append({
                    "text": word_info.get('word', '').strip(),
                    "startMs": int((max(0, word_info['start'] - clip_start)) * 1000),
                    "endMs": int((max(0, word_info['end'] - clip_start)) * 1000),
                })

    duration_sec = clip_end - clip_start

    return {
        "captions": captions,
        "durationSec": duration_sec,
        "language": transcript.get('language', 'en'),
    }


# --- Clip editor: EDL + re-render ---

# The editor ships the WHOLE source transcript, not a window around the clip:
# the point of the source track is extending a cut into material the clip never
# covered, and you cannot pick a new in-point from words you were not sent.
# Cost is about 7 KB of JSON per minute of speech, fetched once per editor open.


def _source_duration_seconds(path):
    """Probe a video's duration; None when it can't be read."""
    try:
        import cv2
        cap = cv2.VideoCapture(path)
        fps = cap.get(cv2.CAP_PROP_FPS)
        frames = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        cap.release()
        # OpenCV reports -1/-1 for files it can't read — a naive truthiness
        # check would turn that into a phantom 1.0s duration.
        if fps > 0 and frames > 0:
            return round(frames / fps, 3)
    except Exception:
        pass
    return None


def _clip_recipe_parts(clip):
    """(segments, canonical_range) for a clip — synthesized from the flat
    start/end for clips that were never recut."""
    recipe = clip.get('recipe') or {}
    fallback = {"start": float(clip.get('start', 0) or 0),
                "end": float(clip.get('end', 0) or 0)}
    segments = recipe.get('segments') or [dict(fallback)]
    canonical_range = recipe.get('canonical_range') or dict(fallback)
    return segments, canonical_range


@app.get("/api/clip/{job_id}/{clip_index}/edl")
async def get_clip_edl(job_id: str, clip_index: int, request: Request):
    """The clip's editable recipe: which source segments it was cut from, the
    word timeline around them, and whether the source is still available for
    cuts outside the original range."""
    await _ensure_job_files(job_id, request)
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    job = jobs[job_id]
    await _assert_job_owner(request, job)

    output_dir = os.path.join(OUTPUT_DIR, job_id)
    json_files = glob.glob(os.path.join(output_dir, "*_metadata.json"))
    if not json_files:
        raise HTTPException(status_code=404, detail="Metadata not found")
    with open(json_files[0], 'r') as f:
        data = json.load(f)

    clips = data.get('shorts', [])
    if clip_index < 0 or clip_index >= len(clips):
        raise HTTPException(status_code=404, detail="Clip not found")
    clip = clips[clip_index]

    segments, canonical_range = _clip_recipe_parts(clip)
    transcript = data.get('transcript') or {}
    words = recut.transcript_words(transcript)

    source_path = _locate_source(job_id)
    source_duration = _source_duration_seconds(source_path) if source_path else None
    duration_estimated = source_duration is None
    if duration_estimated:
        # Best remaining scale for the source track: the last spoken word or
        # the furthest point any recipe touches.
        candidates = [canonical_range['end']] + [s['end'] for s in segments]
        if words:
            candidates.append(words[-1]['e'])
        source_duration = round(max(candidates), 3)

    words_out = [
        {"w": w["w"], "s": round(w["s"], 3), "e": round(w["e"], 3)}
        for w in words
    ]

    current_file = (clip.get('video_url') or '').split('/')[-1]
    if not current_file:
        base_name = os.path.basename(json_files[0]).replace('_metadata.json', '')
        current_file = _canonical_clip_file(output_dir, base_name, clip_index)

    total = recut.total_duration(segments)
    return {
        "job_id": job_id,
        "clip_index": clip_index,
        "title": clip.get('video_title_for_youtube_short') or '',
        "segments": segments,
        "framing": (clip.get('recipe') or {}).get('framing') or 'auto',
        "canonical_range": canonical_range,
        "duration": total,
        "current_file": current_file,
        "has_captions": bool(re.match(r'^subtitled_\d+_', current_file)),
        "words": words_out,
        "source": {
            "available": bool(source_path),
            "url": _signed_source_url(job_id) if source_path else None,
            "duration": source_duration,
            "duration_estimated": duration_estimated,
        },
        "limits": {
            "max_segments": recut.MAX_SEGMENTS,
            "min_segment_seconds": recut.MIN_SEGMENT_SECONDS,
            "max_total_seconds": recut.MAX_TOTAL_SECONDS,
        },
        "rerender_minutes": (max(1, math.ceil(total / 60.0))
                             if BILLING_ENABLED else 0),
    }


class RerenderSegment(BaseModel):
    start: float
    end: float


class RerenderRequest(BaseModel):
    job_id: str
    clip_index: int
    segments: List[RerenderSegment]
    snap_to_words: bool = False
    reapply_captions: bool = True
    # None = inherit the recipe's framing (so plain trims keep the look);
    # 'auto' resets to the classifier; 'full'/'track' force a layout.
    framing: Optional[str] = None


# Manual framing -> reframe-engine strategy. 'full' shows the whole source
# frame (WIDE: no side-cropping, blurred filler bands); 'track' forces the
# subject-tracking crop. Anything non-auto needs the retained source video.
_FRAMING_STRATEGIES = {"auto": None, "full": "WIDE", "track": "TRACK"}


# One lock per job (same pattern as _restore_locks): rerenders on the same job
# share metadata.json and the canonical files, so they must not interleave.
_rerender_locks: Dict[str, asyncio.Lock] = {}

# Scene-listing builds write stable preview/thumbnail names per job; serialize
# them so overlapping editor opens don't tear each other's files.
_scenes_locks: Dict[str, asyncio.Lock] = {}


@app.post("/api/clip/rerender")
async def rerender_clip(req: RerenderRequest, request: Request):
    """Re-render a clip from an edited EDL (the clip editor's save button).

    Two paths, chosen automatically:
    - FAST: every segment stays inside the range the canonical clip was cut
      from → recut straight from the already-reframed canonical file. No ML,
      no source needed.
    - SOURCE: a segment reaches outside → recut from the retained source and
      re-reframe with the same engine the pipeline used. 409 when the source
      already aged out.
    """
    await require_managed_entitlement(request)
    await _ensure_job_files(req.job_id, request)
    if req.job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    job = jobs[req.job_id]
    await _assert_job_owner(request, job)

    # Serialize rerenders per job: concurrent saves (easy for an MCP agent to
    # produce) would otherwise race on the shared metadata.json
    # read-modify-write below, with the last writer silently reverting the
    # other clip's recipe/video_url.
    lock = _rerender_locks.setdefault(req.job_id, asyncio.Lock())
    async with lock:
        return await _rerender_locked(req, request, job)


async def _rerender_locked(req: RerenderRequest, request: Request, job):
    output_dir = os.path.join(OUTPUT_DIR, req.job_id)
    json_files = glob.glob(os.path.join(output_dir, "*_metadata.json"))
    if not json_files:
        raise HTTPException(status_code=404, detail="Metadata not found")
    with open(json_files[0], 'r') as f:
        data = json.load(f)

    clips = data.get('shorts', [])
    if req.clip_index < 0 or req.clip_index >= len(clips):
        raise HTTPException(status_code=404, detail="Clip not found")
    clip = clips[req.clip_index]
    transcript = data.get('transcript') or {}

    base_name = os.path.basename(json_files[0]).replace('_metadata.json', '')
    clean_name = f"{base_name}_clip_{req.clip_index + 1}.mp4"
    canonical_path = os.path.join(output_dir, clean_name)

    _, canonical_range = _clip_recipe_parts(clip)
    source_path = _locate_source(req.job_id)
    source_duration = _source_duration_seconds(source_path) if source_path else None

    framing = req.framing or (clip.get('recipe') or {}).get('framing') or 'auto'
    if framing not in _FRAMING_STRATEGIES:
        raise HTTPException(status_code=400,
                            detail="framing must be one of: auto, full, track")
    force_strategy = _FRAMING_STRATEGIES[framing]

    try:
        segments = recut.normalize_segments(
            [{"start": s.start, "end": s.end} for s in req.segments],
            source_duration)
        if req.snap_to_words:
            snap_bound = source_duration or max(s['end'] for s in segments)
            segments = recut.snap_segments(segments, transcript, snap_bound)
            if not source_path:
                # Snapping trails into silence and may nudge a boundary past
                # the canonical range; without a source the fast path is the
                # only path, so clamp back instead of failing with a 409.
                segments = [
                    {"start": round(max(s['start'], canonical_range['start']), 3),
                     "end": round(min(s['end'], canonical_range['end']), 3)}
                    for s in segments]
            # Re-validate after snapping/clamping: a segment fully outside the
            # canonical range clamps to an inverted (end < start) window, and
            # snapping can stretch the total past the cap. Without this it
            # reaches ffmpeg and dies as a 500 instead of a clean 400.
            segments = recut.normalize_segments(segments, source_duration)
    except recut.RecutError as e:
        raise HTTPException(status_code=400, detail=str(e))

    # A framing override always re-reframes from the source: the canonical file
    # has the old layout baked into its pixels.
    fast = (force_strategy is None
            and os.path.exists(canonical_path)
            and recut.within_range(segments, canonical_range['start'],
                                   canonical_range['end']))
    if not fast and not source_path:
        raise HTTPException(
            status_code=409,
            detail=("The source video is no longer on the server; changing the "
                    "framing needs it." if force_strategy is not None else
                    "The source video is no longer on the server, so segments "
                    "must stay within the original clip range."))

    total = recut.total_duration(segments)
    rerender_minutes = (max(1, math.ceil(total / 60.0))
                        if BILLING_ENABLED else 0)
    reservation_id = await reserve_managed_action(
        request, rerender_minutes, req.job_id, "rerender")

    v_transcript = (recut.virtual_transcript(transcript, segments)
                    if req.reapply_captions else None)

    def run_recut():
        if fast:
            return recut.perform_recut(
                input_path=canonical_path,
                segments=recut.rebase_segments(
                    segments, canonical_range['start'], canonical_range['end']),
                output_dir=output_dir, clean_name=clean_name,
                reframe=False, captions_transcript=v_transcript)
        return recut.perform_recut(
            input_path=source_path, segments=segments,
            output_dir=output_dir, clean_name=clean_name,
            reframe=True, output_format=data.get('output_format', 'auto'),
            watermark=bool(job.get('watermark')),
            force_strategy=force_strategy,
            captions_transcript=v_transcript)

    try:
        loop = asyncio.get_event_loop()
        served_name, _clean_recut_name = await loop.run_in_executor(None, run_recut)

        new_video_url = f"/videos/{req.job_id}/{served_name}"
        new_recipe = {"v": 1, "segments": segments,
                      "canonical_range": canonical_range}
        if framing != 'auto':
            new_recipe["framing"] = framing
        # Covering range, deliberately not segments[0]/segments[-1]: segments
        # may legally be out of source order, and downstream consumers only
        # need a sane positive window (the recipe is the real timeline).
        new_start = min(s['start'] for s in segments)
        new_end = max(s['end'] for s in segments)

        updates = {'video_url': new_video_url, 'start': new_start,
                   'end': new_end, 'recipe': new_recipe,
                   # The stacked stretches of THIS render (empty on the fast
                   # path, which never reframes): captions follow them.
                   'layout_ranges': layout_ranges.read(
                       os.path.join(output_dir, _clean_recut_name))}
        # Per-scene manual framing is keyed by scene indices of a specific cut;
        # this render neither applied it nor can it survive a changed cut, so
        # clear it rather than let /scenes serve stale overrides against the
        # wrong shots (re-frame after trimming to re-apply by hand).
        if clip.get('crop_overrides'):
            updates['crop_overrides'] = None
        clip.update(updates)
        data['shorts'] = clips
        with open(json_files[0], 'w') as f:
            json.dump(data, f, indent=2)
        mem_clip = _clip_em_memoria(job, req.clip_index)
        if mem_clip is not None:
            mem_clip.update(updates)

        _archive_clip_edit_bg(req.job_id, req.clip_index, served_name)
        if reservation_id:
            await _metering.commit_reservation(reservation_id)
        return {
            "success": True,
            "new_video_url": new_video_url,
            "recipe": new_recipe,
            "framing": framing,
            "start": new_start,
            "end": new_end,
            "duration": total,
            "render_path": "fast" if fast else "source",
        }
    except Exception as e:
        if reservation_id:
            await _metering.release_reservation(reservation_id)
        print(f"❌ Rerender Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# --- Manual framing -----------------------------------------------------------
#
# The reframe engine picks the crop automatically, and on a podcast it is right
# most of the time and grossly wrong occasionally: a wide shot of the whole
# table averages over one face, so the scene falls to GENERAL (letterboxed) or
# tracks the wrong person. There was no way to say "no, frame it here".
#
# The unit is the SCENE, not the clip, because a podcast cuts between a fixed
# close camera and a fixed wide one, and the right crop differs per camera.
# Scene boundaries already are the camera changes: PySceneDetect finds them.
#
# Scenes the user never touches keep the automatic camera, so correcting one
# bad shot cannot spoil the ones the tracker got right.

class ReframeRequest(BaseModel):
    job_id: str
    clip_index: int
    # scene index (string key, JSON-style) -> either a crop centre as a
    # fraction of the source width, or {"top": f, "bottom": f} to stack two
    # regions. Fractions travel instead of pixels so the editor never needs to
    # know the source dimensions.
    crop_overrides: Dict[str, Any]
    reapply_captions: bool = True


def _clip_scene_workfile(source_path, segments, output_dir, token):
    """Cut the clip out of the source so scenes can be detected on it.

    The name is unique per call, unlike the thumbnails and the preview: two
    editor opens on the same clip would otherwise write the same temp file at
    once, and the first to finish deletes it out from under the second.
    """
    work_path = os.path.join(output_dir, f"scenes_{token}.mp4")
    recut.run_cut_concat(source_path, segments, work_path, output_dir)
    return work_path


@app.get("/api/clip/{job_id}/{clip_index}/scenes")
async def get_clip_scenes(job_id: str, clip_index: int, request: Request):
    """Scenes of a clip, each with a SOURCE frame to frame it against.

    The frames come from the uncropped cut, not the delivered clip: the point
    is to show what the automatic crop threw away, which the 9:16 file no
    longer contains.
    """
    # Entitlement too, not just ownership: listing scenes cuts the clip from
    # source, runs scene detection and encodes a preview — real compute.
    await require_managed_entitlement(request)
    await _ensure_job_files(job_id, request)
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    job = jobs[job_id]
    await _assert_job_owner(request, job)

    output_dir = os.path.join(OUTPUT_DIR, job_id)
    json_files = glob.glob(os.path.join(output_dir, "*_metadata.json"))
    if not json_files:
        raise HTTPException(status_code=404, detail="Metadata not found")
    with open(json_files[0], 'r') as f:
        data = json.load(f)

    clips = data.get('shorts', [])
    if clip_index < 0 or clip_index >= len(clips):
        raise HTTPException(status_code=404, detail="Clip not found")

    if data.get('output_format') == 'horizontal':
        raise HTTPException(
            status_code=400,
            detail="Horizontal clips keep the full frame; there is no crop to reframe.")

    clip = clips[clip_index]
    segments, _canonical_range = _clip_recipe_parts(clip)
    # What was applied last time. Without this the editor reopens blank, and
    # since a re-render rebuilds from source using ONLY what it is sent, the
    # next save would silently drop every earlier adjustment.
    saved_overrides = clip.get('crop_overrides') or {}
    source_path = _locate_source(job_id)
    if not source_path:
        raise HTTPException(
            status_code=409,
            detail="The source video is no longer on the server, so the "
                   "framing of this clip can no longer be changed.")

    def build():
        import cv2
        import main as m

        # Stable for the files the browser fetches (no accumulation), unique
        # for the temp cut (no collision between overlapping requests).
        # temp_ prefix keeps these editor-only artifacts out of the self-host
        # S3 backup (it skips temp_*); stable names still avoid accumulation.
        token = str(clip_index)
        work_token = f"{clip_index}_{uuid.uuid4().hex[:8]}"
        preview_name = f"temp_preview_{clip_index}.mp4"
        preview_path = os.path.join(output_dir, preview_name)
        work_path = _clip_scene_workfile(source_path, segments, output_dir, work_token)
        try:
            scenes, fps = m.detect_scenes(work_path)
            fps = float(fps) or 30.0
            orig_w, orig_h = m.get_video_resolution(work_path)

            cap = cv2.VideoCapture(work_path)
            if not scenes:
                total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
                bounds = [(0, total)]
            else:
                bounds = [(s.get_frames(), e.get_frames()) for s, e in scenes]

            out = []
            for idx, (start_f, end_f) in enumerate(bounds):
                mid = (start_f + end_f) // 2
                cap.set(cv2.CAP_PROP_POS_FRAMES, mid)
                ok, frame = cap.read()
                thumb_name = f"temp_scene_{token}_{idx:03d}.jpg"
                suggested = 0.5
                suggested_y = 0.5
                if ok:
                    cv2.imwrite(os.path.join(output_dir, thumb_name), frame,
                                [int(cv2.IMWRITE_JPEG_QUALITY), 80])
                    # Start the rectangle on the biggest face in the shot, so
                    # the common case is a nudge rather than a hunt.
                    try:
                        faces = m.detect_face_candidates(frame)
                        if faces:
                            box = max(faces,
                                      key=lambda f: f['box'][2] * f['box'][3])['box']
                            suggested = min(1.0, max(0.0,
                                                     (box[0] + box[2] / 2) / orig_w))
                            # SPLIT halves crop vertically too, so the face's
                            # height matters there (TRACK ignores it).
                            suggested_y = min(1.0, max(0.0,
                                                       (box[1] + box[3] / 2) / orig_h))
                    except Exception:
                        pass
                else:
                    thumb_name = None

                out.append({
                    "index": idx,
                    "start": round(start_f / fps, 3),
                    "end": round(end_f / fps, 3),
                    "thumbnail_url": (f"/videos/{job_id}/{thumb_name}"
                                      if thumb_name else None),
                    "suggested_center": round(suggested, 4),
                    "suggested_center_y": round(suggested_y, 4),
                })
            cap.release()
            return orig_w, orig_h, out, preview_name
        finally:
            # The uncropped cut becomes a light preview instead of being
            # discarded: judging the framing means knowing who is talking, and
            # the delivered 9:16 file no longer shows the rest of the room.
            try:
                if os.path.exists(work_path):
                    subprocess.run(
                        ["ffmpeg", "-y", "-loglevel", "error", "-i", work_path,
                         "-vf", "scale=640:-2", "-c:v", "libx264", "-preset",
                         "veryfast", "-crf", "30", "-c:a", "aac", "-b:a", "96k",
                         # faststart: the editor's <video> streams the preview;
                         # a tail moov would stall it until fully downloaded.
                         "-movflags", "+faststart",
                         preview_path], check=True, timeout=600)
            except Exception as exc:
                print(f"Scene preview failed: {exc}")
            finally:
                if os.path.exists(work_path):
                    os.remove(work_path)

    # Serialized per job: two overlapping opens would run two ffmpeg writers
    # on the same stable preview/thumbnail names and serve a torn file.
    lock = _scenes_locks.setdefault(job_id, asyncio.Lock())
    async with lock:
        try:
            loop = asyncio.get_event_loop()
            orig_w, orig_h, scenes_out, preview_name = await loop.run_in_executor(None, build)
        except Exception as e:
            print(f"Scene listing error: {e}")
            raise HTTPException(status_code=500, detail=str(e))

    # Width of the crop window as a fraction of the source width: the editor
    # draws the rectangle with it and needs no pixel arithmetic of its own.
    # The aspect follows the job's output format (9:16, or 1:1 for square).
    aspect = 1.0 if data.get('output_format') == 'square' else 9.0 / 16.0
    crop_w = min(orig_w, orig_h * aspect)
    return {
        "job_id": job_id,
        "clip_index": clip_index,
        "source_width": orig_w,
        "source_height": orig_h,
        "crop_width_fraction": round(crop_w / orig_w, 4),
        "preview_url": f"/videos/{job_id}/{preview_name}",
        "saved_overrides": saved_overrides,
        "scenes": scenes_out,
    }


@app.post("/api/clip/reframe")
async def reframe_clip(req: ReframeRequest, request: Request):
    """Re-render a clip with hand-framed scenes, leaving its cut untouched.

    Deliberately separate from /api/clip/rerender: the overrides are keyed by
    scene index, and a scene index only means anything against a given cut. If
    framing rode along with a trim save, changing the trim would silently move
    every override onto the wrong shot.
    """
    await require_managed_entitlement(request)
    await _ensure_job_files(req.job_id, request)
    if req.job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    job = jobs[req.job_id]
    await _assert_job_owner(request, job)

    def _fraction(v):
        return min(1.0, max(0.0, float(v)))

    overrides = {}
    for key, value in (req.crop_overrides or {}).items():
        try:
            idx = int(key)
            if isinstance(value, dict):
                def _half(h):
                    if isinstance(h, dict):
                        return {"x": _fraction(h["x"]), "y": _fraction(h.get("y", 0.5))}
                    return {"x": _fraction(h), "y": 0.5}
                overrides[idx] = {"top": _half(value["top"]),
                                  "bottom": _half(value["bottom"])}
            else:
                overrides[idx] = _fraction(value)
        except (KeyError, TypeError, ValueError):
            continue
    if not overrides:
        raise HTTPException(status_code=400,
                            detail="No scene framing was provided.")

    # Same lock as /rerender: both read-modify-write the job's metadata.json,
    # and the metadata must be read INSIDE the lock or a rerender committing
    # in between gets clobbered by a write of stale data.
    lock = _rerender_locks.setdefault(req.job_id, asyncio.Lock())
    async with lock:
        return await _reframe_locked(req, request, job, overrides)


async def _reframe_locked(req: ReframeRequest, request: Request, job, overrides):
    output_dir = os.path.join(OUTPUT_DIR, req.job_id)
    json_files = glob.glob(os.path.join(output_dir, "*_metadata.json"))
    if not json_files:
        raise HTTPException(status_code=404, detail="Metadata not found")
    with open(json_files[0], 'r') as f:
        data = json.load(f)

    clips = data.get('shorts', [])
    if req.clip_index < 0 or req.clip_index >= len(clips):
        raise HTTPException(status_code=404, detail="Clip not found")
    clip = clips[req.clip_index]

    if data.get('output_format') == 'horizontal':
        raise HTTPException(
            status_code=400,
            detail="Horizontal clips keep the full frame; there is no crop to reframe.")

    segments, canonical_range = _clip_recipe_parts(clip)
    source_path = _locate_source(req.job_id)
    if not source_path:
        raise HTTPException(
            status_code=409,
            detail="The source video is no longer on the server, so the "
                   "framing of this clip can no longer be changed.")

    # Whole-clip framing (recipe.framing, the clip editor's selector) still
    # applies to the scenes the user did NOT hand-position: apply_crop_overrides
    # runs after force_strategy, so a per-scene choice beats the whole-clip one.
    framing = (clip.get('recipe') or {}).get('framing') or 'auto'
    force_strategy = _FRAMING_STRATEGIES.get(framing)

    # A reframe re-renders the full cut from source — same work as a source-path
    # rerender, so it meters the same.
    total = recut.total_duration(segments)
    rerender_minutes = (max(1, math.ceil(total / 60.0))
                        if BILLING_ENABLED else 0)
    reservation_id = await reserve_managed_action(
        request, rerender_minutes, req.job_id, "reframe")

    # Every default clip ships with burned captions; re-rendering without them
    # would silently hand back a caption-less file.
    v_transcript = (recut.virtual_transcript(data.get('transcript') or {}, segments)
                    if req.reapply_captions else None)

    base_name = os.path.basename(json_files[0]).replace('_metadata.json', '')
    # The CLEAN base name, exactly as /api/clip/rerender does — never the
    # current derived file. perform_recut prefixes whatever it is given, so
    # feeding it the newest derivative made every re-render add another
    # recut_<ts>_<hex>_ in front of the previous one. A few rounds of framing
    # and captioning and the path blew past the filesystem limit:
    # "Error opening output ...: File name too long".
    clean_name = f"{base_name}_clip_{req.clip_index + 1}.mp4"

    def run():
        return recut.perform_recut(
            input_path=source_path, segments=segments,
            output_dir=output_dir, clean_name=clean_name,
            reframe=True, output_format=data.get('output_format', 'auto'),
            watermark=bool(job.get('watermark')),
            force_strategy=force_strategy,
            crop_overrides=overrides,
            captions_transcript=v_transcript)

    try:
        loop = asyncio.get_event_loop()
        served_name, _clean = await loop.run_in_executor(None, run)

        new_video_url = f"/videos/{req.job_id}/{served_name}"
        new_recipe = {"v": 1, "segments": segments,
                      "canonical_range": canonical_range}
        if framing != 'auto':
            new_recipe["framing"] = framing
        updates = {
            'video_url': new_video_url,
            'recipe': new_recipe,
            'crop_overrides': {str(k): v for k, v in overrides.items()},
            'layout_ranges': layout_ranges.read(os.path.join(output_dir, _clean)),
        }
        clip.update(updates)
        data['shorts'] = clips
        with open(json_files[0], 'w') as f:
            json.dump(data, f, indent=2)
        mem_clip = _clip_em_memoria(job, req.clip_index)
        if mem_clip is not None:
            mem_clip.update(updates)

        _archive_clip_edit_bg(req.job_id, req.clip_index, served_name)
        if reservation_id:
            await _metering.commit_reservation(reservation_id)
        # The cut is untouched, but the response mirrors /rerender's shape
        # so the dashboard can reuse one handler without clearing the
        # clip's timing fields.
        return {
            "success": True,
            "new_video_url": new_video_url,
            "recipe": new_recipe,
            "start": min(s['start'] for s in segments),
            "end": max(s['end'] for s in segments),
            "framed_scenes": sorted(overrides),
        }
    except Exception as e:
        if reservation_id:
            await _metering.release_reservation(reservation_id)
        print(f"Reframe Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# --- Remotion Render Proxy ---
RENDER_SERVICE_URL = os.getenv("RENDER_SERVICE_URL", "http://renderer:3100")

@app.post("/api/render")
async def proxy_render(request: Request):
    """Proxy render requests to the Node.js Remotion render service."""
    await require_managed_entitlement(request)
    import httpx
    body = await request.json()
    render_minutes = _cloud_config.RENDER_MINUTES if BILLING_ENABLED else 0
    reservation_id = await reserve_managed_action(
        request, render_minutes, str(uuid.uuid4()), "render")
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(f"{RENDER_SERVICE_URL}/render", json=body)
        result = resp.json()
        if reservation_id:
            await _metering.commit_reservation(reservation_id)
        return result
    except Exception as e:
        if reservation_id:
            await _metering.release_reservation(reservation_id)
        raise HTTPException(status_code=502, detail=f"Render service unavailable: {e}")

@app.get("/api/render/{render_id}")
async def proxy_render_status(render_id: str):
    """Proxy render status polling to the Node.js Remotion render service."""
    import httpx
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(f"{RENDER_SERVICE_URL}/render/{render_id}")
            return resp.json()
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Render service unavailable: {e}")


class EffectsGenerateRequest(BaseModel):
    job_id: str
    clip_index: int
    input_filename: Optional[str] = None

@app.post("/api/effects/generate")
async def generate_effects_config(
    req: EffectsGenerateRequest,
    request: Request,
):
    """Generate structured EffectsConfig JSON for Remotion rendering via Gemini AI."""
    final_api_key = await resolve_gemini(request)

    if not final_api_key:
        raise gemini_missing_error()

    await _ensure_job_files(req.job_id, request)
    if req.job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")

    job = jobs[req.job_id]
    await _assert_job_owner(request, job)
    if 'result' not in job or 'clips' not in job['result']:
        raise HTTPException(status_code=400, detail="Job result not available")

    # Meter the managed Gemini call (no-op for self-host).
    fx_minutes = _cloud_config.MANAGED_ANALYSIS_MINUTES if BILLING_ENABLED else 0
    reservation_id = await reserve_managed_action(request, fx_minutes, req.job_id, "effects")

    try:
        # Resolve input path
        if req.input_filename:
            safe_name = os.path.basename(req.input_filename)
            input_path = os.path.join(OUTPUT_DIR, req.job_id, safe_name)
        else:
            clip = _clip_em_memoria(job, req.clip_index)
            if clip is None or not clip.get('video_url'):
                raise HTTPException(status_code=404, detail="Clip not found")
            filename = clip['video_url'].split('/')[-1]
            input_path = os.path.join(OUTPUT_DIR, req.job_id, filename)

        if not os.path.exists(input_path):
            raise HTTPException(status_code=404, detail=f"Video file not found: {input_path}")

        def run_effects_generation():
            editor = VideoEditor(api_key=final_api_key)

            # Create safe ASCII filename to avoid encoding issues
            safe_filename = f"temp_effects_{req.job_id}.mp4"
            safe_input_path = os.path.join(OUTPUT_DIR, req.job_id, safe_filename)
            shutil.copy(input_path, safe_input_path)

            try:
                # Upload video to Gemini
                vid_file = editor.upload_video(safe_input_path)

                # Get video metadata via ffprobe
                probe_cmd = [
                    'ffprobe', '-v', 'error',
                    '-select_streams', 'v:0',
                    '-show_entries', 'stream=width,height,r_frame_rate,duration',
                    '-show_entries', 'format=duration',
                    '-of', 'json',
                    safe_input_path
                ]
                probe_result = subprocess.check_output(probe_cmd).decode().strip()
                probe_data = json.loads(probe_result)

                stream = probe_data.get('streams', [{}])[0]
                width = int(stream.get('width', 1080))
                height = int(stream.get('height', 1920))

                # Parse fps from r_frame_rate (e.g. "30/1")
                r_frame_rate = stream.get('r_frame_rate', '30/1')
                num, den = r_frame_rate.split('/')
                fps = round(int(num) / int(den), 2)

                # Get duration from stream or format
                duration = float(stream.get('duration', 0))
                if duration == 0:
                    duration = float(probe_data.get('format', {}).get('duration', 0))

                # Load transcript from metadata
                transcript = None
                try:
                    meta_files = glob.glob(os.path.join(OUTPUT_DIR, req.job_id, "*_metadata.json"))
                    if meta_files:
                        with open(meta_files[0], 'r') as f:
                            data = json.load(f)
                            transcript = data.get('transcript')
                except Exception as e:
                    print(f"⚠️ Could not load transcript for effects config: {e}")

                # Generate effects config
                effects_config = editor.get_effects_config(
                    vid_file, duration, fps=fps, width=width, height=height, transcript=transcript
                )

                return effects_config
            finally:
                if os.path.exists(safe_input_path):
                    os.remove(safe_input_path)

        loop = asyncio.get_event_loop()
        effects_config = await loop.run_in_executor(None, run_effects_generation)

        if effects_config is None:
            raise HTTPException(status_code=500, detail="Failed to generate effects config from Gemini")

        if reservation_id:
            await _metering.commit_reservation(reservation_id)
        return {"effects": effects_config}

    except HTTPException:
        if reservation_id:
            await _metering.release_reservation(reservation_id)
        raise
    except Exception as e:
        if reservation_id:
            await _metering.release_reservation(reservation_id)
        print(f"❌ Effects Generation Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/subtitle")
async def add_subtitles(req: SubtitleRequest, request: Request):
    await require_managed_entitlement(request)
    await _ensure_job_files(req.job_id, request)
    if req.job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    
    # Reload job data from disk just in case metadata was updated
    job = jobs[req.job_id]
    await _assert_job_owner(request, job)

    # We need to access metadata.json to get the transcript
    output_dir = os.path.join(OUTPUT_DIR, req.job_id)
    json_files = glob.glob(os.path.join(output_dir, "*_metadata.json"))
    
    if not json_files:
        raise HTTPException(status_code=404, detail="Metadata not found")
        
    with open(json_files[0], 'r') as f:
        data = json.load(f)
        
    transcript = data.get('transcript')
    if not transcript:
        raise HTTPException(status_code=400, detail="Transcript not found in metadata. Please process a new video.")
        
    clips = data.get('shorts', [])
    if req.clip_index >= len(clips):
        raise HTTPException(status_code=404, detail="Clip not found")
        
    clip_data = clips[req.clip_index]

    # Recut clips concatenate several source segments, so their caption window
    # is not the flat start..end range — restyle against the clip-relative
    # remapped transcript instead.
    recipe_segments = (clip_data.get('recipe') or {}).get('segments')
    if recipe_segments:
        sub_transcript = recut.virtual_transcript(transcript, recipe_segments)
        sub_start, sub_end = 0.0, recut.total_duration(recipe_segments)
    else:
        sub_transcript = transcript
        sub_start = clip_data.get('start', 0)
        sub_end = clip_data.get('end', 0)

    # User-edited captions win over both: build a synthetic clip-relative
    # transcript from them so the SRT/ASS generators burn the edited words
    # verbatim (issue #69 — edits used to be dropped on this path).
    if req.words:
        if len(req.words) > 2000:
            raise HTTPException(status_code=400, detail="Too many caption words (max 2000).")
        # Leading space = Whisper's word-boundary convention; without it the
        # block collector treats each word as a continuation fragment and
        # glues the whole line together.
        edited = [
            {"word": " " + w.text.strip(), "start": max(0.0, w.startMs / 1000.0),
             "end": max(0.0, w.endMs / 1000.0)}
            for w in req.words if w.text.strip() and w.endMs > w.startMs >= 0
        ]
        if edited:
            edited.sort(key=lambda w: w["start"])
            sub_transcript = {
                "language": (transcript or {}).get("language", "en"),
                "segments": [{
                    "start": edited[0]["start"], "end": edited[-1]["end"],
                    "text": " ".join(w["word"] for w in edited),
                    "words": edited,
                }],
            }
            sub_start, sub_end = 0.0, max(w["end"] for w in edited)

    # Video Path
    if req.input_filename:
        # Use chained file
        filename = os.path.basename(req.input_filename)
    else:
        # Fallback to standard naming
        filename = clip_data.get('video_url', '').split('/')[-1]
        if not filename:
             base_name = os.path.basename(json_files[0]).replace('_metadata.json', '')
             filename = f"{base_name}_clip_{req.clip_index+1}.mp4"

    # Re-subtitling must replace previous subtitles instead of burning over them.
    filename = _strip_burned_captions(output_dir, filename)

    input_path = os.path.join(output_dir, filename)
    if not os.path.exists(input_path):
        # Try looking for edited version if url implied it?
        # Just fail if not found.
        raise HTTPException(status_code=404, detail=f"Video file not found: {input_path}")

    # Define outputs
    generation_id = int(time.time())
    is_karaoke = req.style == "karaoke"
    srt_filename = f"subs_{req.clip_index}_{generation_id}.{'ass' if is_karaoke else 'srt'}"
    srt_path = os.path.join(output_dir, srt_filename)

    # Style options shared by the karaoke ASS generator paths.
    # Stacked (SPLIT) stretches put their captions on the seam. The metadata
    # copy is authoritative; the sidecar covers clips rendered before it was
    # recorded there.
    seam_ranges = layout_ranges.split_ranges(
        clip_data.get('layout_ranges') or layout_ranges.read(input_path))
    karaoke_opts = dict(
        split_ranges=seam_ranges,
        alignment=req.position, fontsize=req.font_size, font_name=req.font_name,
        font_color=req.font_color, border_color=req.border_color,
        border_width=req.border_width, highlight_color=req.highlight_color,
        bg_color=req.bg_color, bg_opacity=req.bg_opacity,
        effect=req.effect, base_opacity=req.base_opacity, uppercase=req.uppercase,
    )

    # O documento da secao 5 manda no estilo quando vem (Fase 2, bloco 2.2).
    # Sempre pelo caminho ASS: e o unico que aceita realce por palavra, efeito,
    # opacidade da base e a legenda na costura de um layout SPLIT -- e o
    # `burn_subtitles` reconhece `.ass` e nao aplica `force_style` em cima, que
    # e o que faz os estilos do documento chegarem intactos ao video.
    if req.template is not None:
        try:
            karaoke_opts.update(template_doc.kwargs_de_legenda(req.template))
            karaoke_opts["margin_v"] = template_doc.margem_vertical(req.template)
        except template_doc.TemplateInvalido as e:
            raise HTTPException(status_code=400, detail=f"Template invalido: {e}")
        # O video longo (7.8) e deitado: o preset do Short sairia com a letra
        # do Short (o ASS mede pela altura), a mesma conta da legenda que o job
        # queimou (`montagem.legenda_horizontal`).
        if clip_data.get('formato') == 'longo':
            import montagem
            karaoke_opts = montagem.legenda_horizontal(karaoke_opts)
        is_karaoke = True
        srt_filename = f"subs_{req.clip_index}_{generation_id}.ass"
        srt_path = os.path.join(output_dir, srt_filename)

    # Emojis sugeridos (7.2): o pedido manda; sem ele, o template; sem os dois,
    # o que o corte ja tinha -- trocar a cor da legenda nao tira os emojis.
    if req.emojis is not None:
        usar_emojis = bool(req.emojis)
    elif req.template is not None and isinstance(
            (req.template.get("captions") or {}).get("emojis"), bool):
        usar_emojis = req.template["captions"]["emojis"]
    else:
        usar_emojis = bool(clip_data.get('emojis'))

    # Preview do §5: "antes de queimar minutos de GPU, renderize so o primeiro
    # trecho com o template aplicado". Corta a ENTRADA, nao a legenda: o ASS
    # cobre o clipe inteiro e os eventos alem do corte simplesmente nunca
    # aparecem, entao nao ha timestamp a remapear.
    preview = None
    if req.preview_seconds is not None:
        preview = max(0.5, min(float(req.preview_seconds), 30.0))
        trecho = os.path.join(output_dir, f"previewsrc_{generation_id}.mp4")
        try:
            await asyncio.get_event_loop().run_in_executor(
                None, cut_clip, input_path, trecho, 0.0, preview, 0)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Nao consegui cortar o preview: {e}")
        input_path = trecho

    # Output video
    # We create a new file "subtitled_..."
    prefixo = "preview" if preview else "subtitled"
    output_filename = f"{prefixo}_{generation_id}_{filename}"
    output_path = os.path.join(output_dir, output_filename)

    # Burning captions is FREE. They're table stakes for short-form — a clip
    # without them barely works on any platform — and the cost is nil: the SRT
    # comes from the transcript already sitting in metadata.json, and the burn is
    # a single short FFmpeg pass (4s on CPU for a 12s clip, 1-2s on the GPU).
    # Charging 2 minutes for that meant 10% of the whole free monthly quota per
    # captioned clip, roughly what generating the clip cost in the first place —
    # so people skipped it: only 9% of delivered clips had captions (prod audit,
    # 25-jul-2026). The endpoint is already gated by require_managed_entitlement
    # above, so this is not an open door.
    #
    # The dubbed path is the exception and keeps the charge: it runs a fresh
    # Whisper transcription over the translated audio, which is real work.
    is_dubbed = filename.startswith("translated_")
    subtitle_minutes = (_cloud_config.subtitle_minutes_for(filename)
                        if BILLING_ENABLED else 0)
    reservation_id = await reserve_managed_action(
        request, subtitle_minutes, req.job_id, "subtitle")

    try:
        # 1. Generate SRT — from the existing transcript, or a fresh
        # transcription when the audio was dubbed (see the metering note above).
        if is_dubbed:
            print(f"🎙️ Dubbed video detected, transcribing audio for subtitles...")
            def run_transcribe_srt():
                if is_karaoke:
                    return generate_srt_from_video(input_path, srt_path, style="karaoke", **karaoke_opts)
                return generate_srt_from_video(input_path, srt_path)

            loop = asyncio.get_event_loop()
            success = await loop.run_in_executor(None, run_transcribe_srt)
        elif is_karaoke:
            success = generate_ass(sub_transcript, sub_start, sub_end, srt_path, **karaoke_opts)
        else:
            success = generate_srt(sub_transcript, sub_start, sub_end, srt_path)

        if not success:
             raise HTTPException(status_code=400, detail="No words found for this clip range.")

        # Os emojis, no tempo e na geometria DESTA legenda. Uma dublagem foi
        # transcrita agora, e a transcricao guardada nao e a dela: sem emojis.
        sobreposicoes, temporaria = [], None
        if usar_emojis and not is_dubbed:
            estilo_emojis = dict(karaoke_opts)
            if not is_karaoke:
                # A SRT queima um alinhamento so, com os blocos padrao dela.
                estilo_emojis.pop("split_ranges", None)
                estilo_emojis.update(max_chars=20, max_duration=2.0)
            sobreposicoes, temporaria = await asyncio.get_event_loop().run_in_executor(
                None, lambda: emojis.montar(input_path, sub_transcript, sub_start, sub_end,
                                            estilo_emojis, output_dir))

        # 2. Burn Subtitles
        # Run in thread pool
        def run_burn():
             burn_subtitles(input_path, srt_path, output_path,
                           alignment=req.position, fontsize=req.font_size,
                           font_name=req.font_name, font_color=req.font_color,
                           border_color=req.border_color, border_width=req.border_width,
                           bg_color=req.bg_color, bg_opacity=req.bg_opacity,
                           sobreposicoes=sobreposicoes)
        
        loop = asyncio.get_event_loop()
        try:
            await loop.run_in_executor(None, run_burn)
        finally:
            if temporaria:
                shutil.rmtree(temporaria, ignore_errors=True)
        
    except Exception as e:
        print(f"❌ Subtitle Error: {e}")
        if reservation_id:
            await _metering.release_reservation(reservation_id)
        raise HTTPException(status_code=500, detail=str(e))

    if reservation_id:
        await _metering.commit_reservation(reservation_id)

    # Preview nao e entregavel: apontar o `video_url` do clipe para um trecho
    # de 3s seria perder o clipe de vista. O arquivo fica no diretorio do job e
    # a varredura horaria o leva embora com o resto.
    if preview:
        try:
            os.remove(os.path.join(output_dir, f"previewsrc_{generation_id}.mp4"))
        except OSError:
            pass
        return {"success": True, "preview": True, "seconds": preview,
                "new_video_url": f"/videos/{req.job_id}/{output_filename}"}

    # 3. Update Result and Metadata
    # Update InMemory Jobs
    mem_clip = _clip_em_memoria(job, req.clip_index)
    if mem_clip is not None:
        mem_clip['video_url'] = f"/videos/{req.job_id}/{output_filename}"
        mem_clip['emojis'] = usar_emojis
    
    # Update Metadata on Disk (Persistence)
    try:
        if req.clip_index < len(clips):
            clips[req.clip_index]['video_url'] = f"/videos/{req.job_id}/{output_filename}"
            # Os emojis ficam como esta legenda os deixou (7.2): o gancho e o
            # editor requeimam a legenda lendo daqui.
            clips[req.clip_index]['emojis'] = usar_emojis
            # Update the main data structure
            data['shorts'] = clips
            
            # Write back
            with open(json_files[0], 'w') as f:
                json.dump(data, f, indent=4)
                print(f"✅ Metadata updated with subtitled video for clip {req.clip_index}")
    except Exception as e:
        print(f"⚠️ Failed to update metadata.json: {e}")
        # Non-critical, but good for persistence

    _archive_clip_edit_bg(req.job_id, req.clip_index, output_filename)

    return {
        "success": True,
        "new_video_url": f"/videos/{req.job_id}/{output_filename}"
    }

# --------------------------------------------------------------------------- #
# Templates (Fase 2, bloco 2.3)
# --------------------------------------------------------------------------- #
#
# Primeiro uso do banco por um caminho do pipeline: ate aqui so os testes de
# schema chamavam `db.tenant()`. A tabela `templates` existe desde a Fase 0.5,
# com `spec_json` e versao.
#
# **Salvar cria uma VERSAO nova, nunca sobrescreve.** A secao 5 chama isto de
# "documento de configuracao versionado", e a tabela ja tem a restricao unica
# em (tenant, nome, versao). Sobrescrever perderia a unica coisa que a versao
# serve para dar: poder voltar ao estilo de antes depois de mexer.

class TemplateIn(BaseModel):
    name: Optional[str] = None
    spec: dict


def _erro_de_banco(e: Exception) -> HTTPException:
    """O banco nasce no boot; se nao nasceu, a mensagem diz o que rodar."""
    print(f"⚠️ Templates: banco indisponivel ({e})")
    return HTTPException(
        status_code=503,
        detail="O banco de templates nao respondeu. Rode `python db_seed.py` "
               "na pasta do projeto e tente de novo.")


async def _spec_do_template(template_id: str) -> Optional[dict]:
    """O documento de um template salvo, ou None (id torto, apagado ou banco
    fora do ar -- quem chama decide o que isso significa)."""
    if not canais.id_valido(template_id):
        return None
    try:
        async with db.tenant() as t:
            linha = await t.get(db_models.Template, template_id)
            return template_doc.normalizar(linha.spec_json) if linha else None
    except Exception as e:
        print(f"⚠️  Template {template_id} ilegivel: {e}")
        return None


@app.get("/api/templates")
async def listar_templates():
    """A ultima versao de cada template, mais os presets de legenda.

    Os presets vao junto de proposito: o painel precisa dos dois para montar a
    tela, e duas chamadas para pintar um seletor sao uma a mais.
    """
    try:
        async with db.tenant() as t:
            linhas = await t.all(db_models.Template)
    except Exception as e:
        raise _erro_de_banco(e)

    ultimas = {}
    for linha in linhas:
        atual = ultimas.get(linha.name)
        if atual is None or linha.version > atual.version:
            ultimas[linha.name] = linha

    return {
        "templates": [
            {"id": l.id, "name": l.name, "version": l.version, "spec": l.spec_json}
            for l in sorted(ultimas.values(), key=lambda x: x.name.lower())
        ],
        "presets": sorted(template_doc.PRESETS_DE_LEGENDA),
        "padrao": template_doc.PADRAO,
    }


@app.post("/api/templates")
async def salvar_template(corpo: TemplateIn):
    """Salva uma versao nova. O nome do corpo vence o do spec, se vier."""
    spec = dict(corpo.spec or {})
    if corpo.name:
        spec["name"] = corpo.name
    try:
        spec = template_doc.normalizar(spec)
    except template_doc.TemplateInvalido as e:
        raise HTTPException(status_code=400, detail=str(e))

    try:
        async with db.tenant() as t:
            anteriores = await t.all(db_models.Template,
                                     db_models.Template.name == spec["name"])
            versao = max((l.version for l in anteriores), default=0) + 1
            linha = t.add(db_models.Template(name=spec["name"], spec_json=spec,
                                             version=versao))
            await t.commit()
            return {"id": linha.id, "name": linha.name, "version": linha.version,
                    "spec": spec}
    except HTTPException:
        raise
    except Exception as e:
        raise _erro_de_banco(e)


@app.delete("/api/templates/{template_id}")
async def apagar_template(template_id: str):
    """Apaga o template inteiro -- **todas** as versoes daquele nome.

    Apagar so uma versao deixaria o template vivo com o estilo antigo, que nao
    e o que alguem quer dizer com "apagar este template".
    """
    try:
        async with db.tenant() as t:
            alvo = await t.get(db_models.Template, template_id)
            if alvo is None:
                raise HTTPException(status_code=404, detail="Template nao encontrado")
            irmas = await t.all(db_models.Template,
                                db_models.Template.name == alvo.name)
            for linha in irmas:
                await t.session.delete(linha)
            await t.commit()
            return {"success": True, "name": alvo.name, "versoes_apagadas": len(irmas)}
    except HTTPException:
        raise
    except Exception as e:
        raise _erro_de_banco(e)


# --- Calibracao: rubrica x resultado (Fase 5) -------------------------------
# O proposito declarado da fase (secao 9): "cruzar a rubrica que o LLM deu"
# com a retencao medida. As duas pontas ja existiam -- `clips.score` desde o
# bloco 3.3, `metrics` desde o 5.1. Isto e a subtracao.


@app.get("/api/calibracao")
async def ver_calibracao(canal: Optional[str] = None, plataforma: Optional[str] = None):
    """O que a rubrica do modelo acertou, ate onde a amostra permite dizer.

    **Abaixo do minimo o relatorio nao publica coeficiente.** Com poucos
    cortes, um rho alto acontece por acaso com frequencia -- e uma vez escrito
    num relatorio, vira a razao de alguem mexer nos pesos. Os dados crus saem
    de qualquer jeito: da para olhar, e olhar e honesto.

    `canal` (ou `sem`) e `plataforma` recortam o cruzamento (7.4).
    """
    try:
        itens = await publish_queue.cruzamento()
    except Exception as e:
        raise _erro_da_fila(e)
    # So as plataformas que o programa mede: o post do Bilibili ou do Douyin
    # (7.10) nunca vai ter numero, e contaria para sempre como "sem numeros".
    itens = [i for i in itens
             if i.get("platform") in plataformas.MEDIDAS
             and (not plataforma or i.get("platform") == plataforma)
             and (not canal or (canal == "sem" and not i.get("channel_id"))
                  or i.get("channel_id") == canal)]
    return {**calibracao.relatorio(itens), "clipes": itens}


# --- Analises por canal (Fase 7, etapa 7.4) ---------------------------------
# As contas sao lidas pelas APIs de cada plataforma (`coletar_metricas`), e as
# telas somam o que foi lido. As regras de COMO somar estao em `analises.py`,
# que e puro; aqui so se busca o que ele precisa.

#: Quantos dias a serie cobre, no maximo. A tela pede 28; o teto existe para
#: que um pedido torto nao vire uma conta de anos.
DIAS_MAXIMOS_DA_SERIE = 120


def _dias(valor: int, padrao: int) -> int:
    try:
        return max(1, min(DIAS_MAXIMOS_DA_SERIE, int(valor)))
    except (TypeError, ValueError):
        return padrao


def _contas_para_medir(contas: list, canal: Optional[str], plataforma: Optional[str]) -> list:
    """As contas do recorte e se cada uma esta conectada para medir -- para a
    tela dizer "conecte para medir" em vez de mostrar zero. So as plataformas
    que o programa mede: numa chinesa (7.10) nao ha o que conectar."""
    saida = []
    for c in contas:
        if c["platform"] not in plataformas.MEDIDAS:
            continue
        if plataforma and c["platform"] != plataforma:
            continue
        if canal == "sem" and c.get("channel_id"):
            continue
        if canal and canal != "sem" and c.get("channel_id") != canal:
            continue
        conexao = c.get("conexao") or {}
        saida.append({"id": c["id"], "platform": c["platform"], "handle": c["handle"],
                      "channel_id": c.get("channel_id"), "medir": bool(conexao.get("medir")),
                      "medir_vencido": bool(conexao.get("medir_vencido"))})
    return saida


@app.get("/api/analises")
async def ver_analises(canal: Optional[str] = None, plataforma: Optional[str] = None,
                       dias: int = 28, fuso_min: int = 0):
    """Os numeros de um canal (ou de todos), no geral ou de uma plataforma.

    `canal`: o id, `sem` (os galhos de contas sem canal) ou nada (tudo).
    `fuso_min`: o fuso do navegador, em minutos a leste de UTC -- o dia e a
    faixa de horario sao os de quem olha, e o motor roda em UTC no Docker.
    """
    if canal and canal != "sem" and not canais.id_valido(canal):
        raise HTTPException(status_code=400, detail="Canal invalido")
    if plataforma and plataforma not in publish_queue.PLATAFORMAS:
        raise HTTPException(status_code=400, detail="Plataforma invalida")
    try:
        galhos = await publish_queue.galhos_publicados()
        contas = await publish_queue.listar_contas()
    except Exception as e:
        raise _erro_da_fila(e)
    recorte = analises.filtrar(galhos, canal, plataforma)
    return {**analises.resumo(recorte, datetime.now(timezone.utc), _dias(dias, 28), fuso_min),
            "filtro": {"canal": canal, "plataforma": plataforma, "dias": _dias(dias, 28)},
            "contas": _contas_para_medir(contas, canal, plataforma)}


def _canal_curto(canal: dict) -> dict:
    # Sem o avatar: ele viaja na lista de canais que o painel ja tem, e aqui
    # seriam ate 200 mil caracteres por canal a cada visita.
    return {"id": canal["id"], "name": canal["name"], "color": canal.get("color")}


@app.get("/api/analises/canais")
async def ver_analises_dos_canais(dias: int = 14, fuso_min: int = 0):
    """Todos os canais lado a lado (Analises, no menu)."""
    try:
        galhos = await publish_queue.galhos_publicados()
        lista = await canais.listar()
    except Exception as e:
        raise _erro_da_fila(e)
    return {"canais": analises.lado_a_lado([_canal_curto(c) for c in lista], galhos,
                                           datetime.now(timezone.utc), _dias(dias, 14),
                                           fuso_min)}


@app.get("/api/analises/hoje")
async def ver_numeros_do_dia(fuso_min: int = 0):
    """Os numeros do dia, para o Inicio."""
    try:
        galhos = await publish_queue.galhos_publicados()
        lista = await canais.listar()
    except Exception as e:
        raise _erro_da_fila(e)
    return analises.hoje([_canal_curto(c) for c in lista], galhos,
                         datetime.now(timezone.utc), fuso_min)


# --- Onde vai o tempo (Fase 5) ----------------------------------------------
# O `job_metrics` mede por estagio desde a Fase 0.5 e o bloco 3.3 grava em
# `jobs.timings_json`, mas ninguem lia isso ENTRE jobs: cada execucao imprimia o
# proprio resumo no log e o numero morria ali.
#
# **Mede, nao conserta.** Diante de "esta lento", a tentacao e abrir o `main.py`
# e procurar o culpado; este projeto vem recusando esse movimento em toda
# decisao. Primeiro o numero.


async def _timings_do_banco() -> list:
    """`(job_id, timings)` deste tenant, do mais recente para o mais antigo.

    O id volta junto porque e ele que permite nao contar o mesmo job duas
    vezes: `jobs.id` E o id da pasta em disco (bloco 3.3), entao casar banco e
    sidecar e comparacao exata, nao heuristica.
    """
    async with db.tenant() as t:
        linhas = await t.all(db_models.Job)
    linhas.sort(key=lambda j: j.created_at or datetime.min.replace(tzinfo=timezone.utc),
                reverse=True)
    return [(j.id, j.timings_json) for j in linhas if j.timings_json]


def _timings_do_disco() -> list:
    """Os sidecars `<base>.timings.json` que o `main.py` deixa na pasta do job.

    **Existem porque o banco nao alcanca tudo.** O sidecar e escrito pelo
    subprocesso em TODO job, desde a Fase 0.5; a linha em `jobs.timings_json` so
    passou a existir no bloco 3.3, e so quando o banco esta de pe (tudo ali
    falha aberto). Ler os dois e o que permite este relatorio responder sobre
    execucoes anteriores ao bloco 3.3 -- inclusive as primeiras, que sao
    justamente as que ninguem mediu.
    """
    achados = []
    try:
        entradas = os.listdir(OUTPUT_DIR)
    except OSError:
        return achados
    for job_id in entradas:
        if not _JOB_ID_RE.match(job_id):
            continue
        pasta = os.path.join(OUTPUT_DIR, job_id)
        if _tenant_do_disco(pasta) != db.tenant_atual():
            continue
        for caminho in glob.glob(os.path.join(pasta, "*.timings.json")):
            try:
                with open(caminho, "r", encoding="utf-8") as fh:
                    dados = json.load(fh)
                if isinstance(dados, dict):
                    achados.append((os.path.getmtime(caminho), job_id, dados))
            except (OSError, ValueError):
                continue
    achados.sort(reverse=True)
    return achados


@app.get("/api/tempo")
async def onde_vai_o_tempo(limite: int = 20):
    """Onde o tempo de processamento foi parar, somando os jobs deste tenant.

    Junta o banco e os sidecars em disco, sem repetir o mesmo job: o sidecar
    existe desde a Fase 0.5 e a coluna so desde o bloco 3.3, entao so os dois
    juntos cobrem o historico inteiro.
    """
    try:
        do_banco = await _timings_do_banco()
    except Exception as e:
        print(f"⚠️  Relatorio de tempo: banco indisponivel ({e})")
        do_banco = []

    # Casar por id, e nao por contagem: o mesmo job somado duas vezes dobraria
    # o tempo de parede e cortaria o fator pela metade -- uma media que mente
    # para os dois lados ao mesmo tempo.
    ja_no_banco = {job_id for job_id, _ in do_banco}
    timings = [dados for _, dados in do_banco]
    do_disco = 0
    for _mtime, job_id, dados in _timings_do_disco():
        if job_id in ja_no_banco:
            continue
        ja_no_banco.add(job_id)
        timings.append(dados)
        do_disco += 1

    return {**timings_report.agregar(timings[:max(1, int(limite))]),
            "fonte": {"banco": len(do_banco), "disco": do_disco}}


# --- Coletor de metricas (Fase 5) -------------------------------------------
# A secao 7 chama `metrics` de "a tabela mais valiosa do projeto": e ela que
# permite trocar a rubrica do LLM por retencao medida. Estava vazia porque nada
# a escrevia. As regras de COMO medir estao em `metrics_collector.py`, que e
# testavel sem rede; aqui esta o laco.

#: De quanto em quanto tempo medir. Seis horas: retencao matura em dias, entao
#: medir de hora em hora so gastaria quota para gravar o mesmo numero.
INTERVALO_DE_METRICAS = int(os.environ.get("METRICS_TICK_SECONDS", str(6 * 3600)))

#: Atraso do primeiro tique depois do boot. Sem ele, um container que reinicia
#: varias vezes num deploy mediria tudo a cada reinicio.
ATRASO_INICIAL_DE_METRICAS = int(os.environ.get("METRICS_FIRST_TICK_SECONDS", "300"))

#: As contas ja avisadas de que falta a conexao de medir, uma vez por processo
#: -- e nao a cada seis horas, que encheria o log de quem escolheu nao medir.
_avisou_sem_credencial: set = set()

#: Os numeros que uma leitura pode trazer, e que `gravar_metrica` guarda.
_NUMEROS_DA_LEITURA = ("views", "retention_pct") + publish_queue.DETALHES


def _falta_para_medir(plataforma: str, handle: str) -> Optional[str]:
    """None se a conta pode ser medida; senao, a frase do que falta."""
    if plataforma in ("youtube", "tiktok"):
        situacao = (metrics_collector.situacao_de_leitura(handle) if plataforma == "youtube"
                    else metricas_tiktok.situacao(handle))
        if situacao == "vencido":
            # A plataforma ja recusou a credencial (7.11): perguntar de novo
            # so repetiria a recusa. O aviso saiu quando ela foi descoberta.
            return "a conexao de medir venceu; conecte a conta de novo"
        if situacao != "conectado":
            return "conecte a conta para medir (botao \"conectar para medir\")"
    elif plataforma == "instagram":
        situacao = metricas_instagram.situacao(handle)
        if situacao == "vencido":
            return "o token de medir venceu; cole um novo na conta"
        if situacao != "conectado":
            return "cole o token de medir na conta"
    else:
        return "plataforma sem coleta"
    return None


def _medir_uma_conta(plataforma: str, handle: str, pubs: list) -> dict:
    """`{publication_id: numeros | PublisherError}` de uma conta. Sincrono: roda
    no executor, porque a rede das tres APIs e sincrona.

    O YouTube mede video a video, e um video que falha vira o erro DELE; o
    TikTok e o Instagram medem a conta de uma vez (ate 20 ids por consulta, e a
    lista de posts do Instagram), e um erro ali e da conta inteira."""
    if plataforma == "youtube":
        saida = {}
        for pub in pubs:
            try:
                saida[pub["id"]] = metrics_collector.medir(pub["remote_id"], handle)
            except publishers.PublisherError as e:
                saida[pub["id"]] = e
        return saida
    if plataforma == "tiktok":
        numeros = metricas_tiktok.medir(handle, [p["remote_id"] for p in pubs])
    else:
        numeros = metricas_instagram.medir(
            handle, [{"id": p["remote_id"], "duracao_s": p.get("duracao_s")} for p in pubs])
    return {p["id"]: numeros[p["remote_id"]] for p in pubs if p["remote_id"] in numeros}


def _conexao_de_medir_recusada(erro) -> bool:
    """A plataforma recusou a credencial de medir (7.11): o Google ou o TikTok
    (`ConexaoVencida`) ou o Instagram (o codigo 190)."""
    return isinstance(erro, (publishers.ConexaoVencida, metricas_instagram.TokenInvalido))


async def _anotar_situacao_do_post(pub: dict, situacao: Optional[dict], tenant_id: str) -> None:
    """Grava o que o YouTube disse do video (`publication_flags`) e avisa
    quando a marca e nova: recusado, apagado, tirado do ar. Uma marca que ja
    estava la nao avisa de novo a cada seis horas. Nunca levanta."""
    try:
        mudou = await publish_queue.marcar_situacao(pub["id"], situacao)
    except Exception as e:  # noqa: BLE001
        print(f"⚠️  Metricas de {pub['id']}: a situacao nao foi gravada ({e})")
        return
    if mudou == "limpa":
        print(f"📊 {pub['id']}: o video voltou a ficar de pe no YouTube.")
    if mudou != "nova" or not situacao:
        return
    frase = metrics_collector.frase_da_situacao(situacao.get("kind"), situacao.get("reason"))
    print(f"🚨 {pub['platform']}/{pub['handle']}: {pub['id']} -- {frase}")
    corte = _nome_do_corte(pub.get("titulo"))
    conta = f"@{pub['handle']}" if pub.get("handle") else ""
    _avisar("recusado", f"O YouTube marcou um vídeo de {conta or 'uma conta'}",
            f"{corte}: {frase}. Confira no YouTube Studio.",
            linha=f"{corte} · {conta}: {frase}" if conta else f"{corte}: {frase}",
            painel="/configuracoes/contas", tenant_id=tenant_id)


async def coletar_metricas() -> dict:
    """Uma rodada de coleta. Devolve o que deu para medir.

    **Falha aberto, por publicacao e por conta.** Um video apagado na
    plataforma, um token vencido ou a API fora do ar nao podem impedir a
    medicao dos outros -- e muito menos derrubar o laco, que e a unica coisa
    alimentando as analises. Conta sem a conexao de medir e pulada, com um
    aviso por conta, e as outras seguem (7.4; ate ali a primeira conta sem
    credencial encerrava a rodada inteira).
    """
    try:
        pendentes = await publish_queue.publicadas_com_remote_id()
    except Exception as e:
        print(f"⚠️  Metricas: nao consegui ler as publicacoes ({e})")
        return {"medidas": 0, "erros": 0}

    # Pela PLATAFORMA, e nao pelo driver: o corte postado a mao, com o link
    # registrado no "ja publiquei", e um video do canal como qualquer outro.
    por_conta: dict = {}
    for pub in pendentes:
        por_conta.setdefault((pub["tenant_id"], pub["account_id"]), []).append(pub)

    medidas = erros = 0
    sem_conexao = []
    loop = asyncio.get_event_loop()
    for (tenant_id, _conta), pubs in por_conta.items():
        db.usar_tenant(tenant_id)
        plataforma, handle = pubs[0].get("platform"), pubs[0].get("handle")
        if not handle:
            continue
        rotulo = f"{plataforma}/{handle}"
        falta = _falta_para_medir(plataforma, handle)
        if falta:
            if plataforma in plataformas.MEDIDAS:
                sem_conexao.append(rotulo)
                if rotulo not in _avisou_sem_credencial:
                    print(f"📊 {rotulo}: {falta}.")
                    _avisou_sem_credencial.add(rotulo)
            continue
        try:
            # A rede e sincrona e o loop e o do servidor: sem o executor, medir
            # dez videos travaria o polling de todo mundo.
            resultados = await loop.run_in_executor(
                None, _medir_uma_conta, plataforma, handle, pubs)
        except publishers.PublisherError as e:
            erros += 1
            print(f"⚠️  Metricas de {rotulo}: {e}")
            if _conexao_de_medir_recusada(e):
                _aviso_de_conexao(plataforma, handle, _conta, "medir", tenant_id=tenant_id)
            continue
        except Exception as e:
            erros += 1
            print(f"⚠️  Metricas de {rotulo}: {type(e).__name__}: {e}")
            continue
        for pub in pubs:
            resultado = resultados.get(pub["id"])
            if resultado is None:
                continue
            if isinstance(resultado, Exception):
                erros += 1
                print(f"⚠️  Metricas de {pub['id']}: {resultado}")
                if _conexao_de_medir_recusada(resultado):
                    _aviso_de_conexao(plataforma, handle, _conta, "medir",
                                      tenant_id=tenant_id)
                continue
            if "situacao" in resultado:
                await _anotar_situacao_do_post(pub, resultado.get("situacao"), tenant_id)
            numeros = {k: v for k, v in resultado.items() if k in _NUMEROS_DA_LEITURA}
            try:
                if await publish_queue.gravar_metrica(pub["id"], **numeros):
                    medidas += 1
            except Exception as e:
                erros += 1
                print(f"⚠️  Metricas de {pub['id']}: {type(e).__name__}: {e}")
    if medidas:
        print(f"📊 {medidas} publicacao(oes) medida(s)"
              + (f", {erros} com erro" if erros else ""))
    resumo = {"medidas": medidas, "erros": erros}
    if sem_conexao:
        resumo["sem_credencial"] = sem_conexao
    return resumo


async def _laco_de_metricas():
    await asyncio.sleep(ATRASO_INICIAL_DE_METRICAS)
    while True:
        if not _draining:
            try:
                await coletar_metricas()
            except Exception as e:
                print(f"⚠️  Laco de metricas: {e}")
        await asyncio.sleep(INTERVALO_DE_METRICAS)


@app.get("/api/metricas")
async def listar_metricas(publication_id: Optional[str] = None):
    """As leituras ja coletadas, da mais recente para a mais antiga.

    `tem_credencial_de_leitura` diz se ALGUMA conta deste painel esta conectada
    para medir -- ate a 7.4 perguntava por uma conta chamada "canal", o nome
    que o `youtube_oauth.py --leitura` usava."""
    try:
        contas = await publish_queue.listar_contas()
        return {"metricas": await publish_queue.historico(publication_id),
                "tem_credencial_de_leitura": any(
                    (c.get("conexao") or {}).get("medir") for c in contas)}
    except Exception as e:
        raise _erro_da_fila(e)


@app.post("/api/metricas/coletar")
async def coletar_metricas_agora():
    """Força uma rodada agora, sem esperar o laço.

    Existe porque o intervalo é de seis horas: descobrir se a credencial de
    leitura está certa não pode custar uma tarde de espera.
    """
    return await coletar_metricas()


# --- Agendador (Fase 4, bloco 4.4, ADR-007) ---------------------------------
# Publica o que chegou a hora. As regras de QUANDO estao no `scheduler.py`, que
# e stdlib pura e testavel sem relogio; aqui esta o laco, que e a parte que
# precisa do banco e do disco.

#: De quanto em quanto tempo o laco olha o relogio. Um minuto: o jitter do
#: ADR-007 e de dezenas de minutos, entao precisao maior que isso nao compra
#: nada e so multiplica consultas.
INTERVALO_DO_AGENDADOR = int(os.environ.get("SCHEDULE_TICK_SECONDS", "60"))


async def _publicar_uma_agendada(pendente: dict) -> None:
    """Uma publicacao vencida, do comeco ao fim.

    **Repoe o tenant antes de tudo.** O laco e do servidor e atravessa os
    tenants; sem isto, ler o corte e a conta usaria o tenant errado -- e o
    `db.tenant()` nao reclamaria, so devolveria None e a publicacao morreria
    dizendo "corte nao encontrado".
    """
    tenant = pendente["tenant_id"]
    db.usar_tenant(tenant)
    async with db.tenant() as t:
        corte = await t.get(db_models.Clip, pendente["clip_id"])
        conta = await t.get(db_models.Account, pendente["account_id"])
    if corte is None or conta is None:
        await publish_queue._fechar(pendente["id"], status="failed")
        print(f"⏰ Agendada {pendente['id']}: corte ou conta sumiu.")
        _aviso_do_post("falhou", conta.platform if conta else None,
                       conta.handle if conta else None, _titulo_da_rubrica(corte),
                       motivo="o corte ou a conta foi apagado", tenant_id=tenant)
        return
    titulo = _titulo_da_rubrica(corte)

    itens = _itens_do_job(corte.job_id)
    indice = int((corte.rubric_json or {}).get("clip_index") or 0)
    item = next((i for i in itens if i.clip.index == indice), None)
    if item is None or not os.path.exists(item.clip.path):
        await publish_queue._fechar(pendente["id"], status="failed")
        print(f"⏰ Agendada {pendente['id']}: o arquivo do corte nao existe "
              "mais (limpeza por idade?).")
        _aviso_do_post("falhou", conta.platform, conta.handle, titulo,
                       motivo="o arquivo do corte não existe mais neste computador",
                       tenant_id=tenant)
        return
    titulo = item.meta.title or titulo

    # O texto no idioma da plataforma (7.10); sem traducao, vai o original.
    traduzidos, sem_traducao = await _na_lingua_da_plataforma([item], conta.platform)
    if sem_traducao:
        print(f"⏰ Agendada {pendente['id']}: {SEM_TRADUCAO}.")
    try:
        meta = await _meta_para_publicar(corte.job_id, traduzidos[0].meta, conta.id)
    except Exception as e:
        # Sem saber se o canal e infantil, o envio nao sai: marcado errado
        # seria pior (COPPA) que atrasado.
        await publish_queue._fechar(pendente["id"], status="failed")
        print(f"⏰ Agendada {pendente['id']}: nao consegui ler o canal ({e}).")
        _aviso_do_post("falhou", conta.platform, conta.handle, titulo,
                       motivo=("não deu para conferir se o canal é infantil, e sem "
                               "isso o post não sai"),
                       tenant_id=tenant)
        return
    try:
        resultado = await publish_queue.publicar_reservada(
            pendente["id"], corte, conta, item.clip.path, meta)
        print(f"⏰ Publicada agendada {pendente['id']} por {resultado['driver']}: "
              f"{resultado['detail']}")
    except publish_queue.FilaError as e:
        print(f"⏰ Agendada {pendente['id']} falhou: {e}")
        _aviso_do_post("falhou", conta.platform, conta.handle, titulo, motivo=str(e),
                       tenant_id=tenant)
        return
    _avisos_do_resultado(resultado, conta, titulo, tenant_id=tenant)


def _teto_do_agendador() -> int:
    """Quantos por dia e por conta: a agenda, sem passar da cota do YouTube."""
    return min(scheduler.por_dia(), publishers.quota.uploads_por_dia())


async def _agendas_das_contas(conta_ids, tenant_id: Optional[str] = None) -> dict:
    """`{conta: AgendaDaConta}` com o teto de cada uma sem passar da cota do
    YouTube (7.5): as janelas e o por-dia do canal da conta, no fuso de quem
    usa. Falha aberto: sem o banco, as contas ficam com as regras da
    instalacao, como antes desta etapa."""
    import dataclasses
    try:
        agendas = await canais.agendas_das_contas(conta_ids, tenant_id)
    except Exception as e:
        print(f"⚠️  Agenda dos canais ilegivel ({e}); usando a da instalacao.")
        return {}
    cota = publishers.quota.uploads_por_dia()
    return {conta: dataclasses.replace(
                agenda, teto=min(agenda.teto or scheduler.por_dia(), cota))
            for conta, agenda in agendas.items()}


async def _uma_volta_do_agendador(agora: Optional[datetime] = None) -> dict:
    """Uma volta do laco: o que venceu passa pela trava e o que sobra sai.

    **A trava do post atrasado** (etapa 7.3): com o PC desligado na hora
    marcada, varios posts vencem juntos, e esta volta publicava todos, um atras
    do outro. Agora `scheduler.triar_vencidas` deixa sair no maximo UM por
    conta -- se o espacamento desde o ultimo post dela e o teto do dia deixarem
    -- e reespalha o resto nas janelas seguintes, com jitter. No dia normal
    nada muda: cada janela vence sozinha.

    **As partes de uma serie saem na ordem** (7.6). A serie numa conta e uma
    fila: `series.planos` diz, por serie e conta, se o dia e normal (a parte
    vencida e a primeira da fila, e segue pela trava de sempre), se a serie
    esta parada atras de uma parte que falhou (nada sai, nada muda, ate a
    pessoa tentar de novo ou pular) ou se a ordem se desfez -- e ai a fila
    INTEIRA ganha horarios novos, na ordem das partes. Antes de tudo, a
    publicacao presa "subindo" por um reinicio vira "falhou"
    (`publish_queue.destravar_presas`), que e o estado que tem botao.

    Devolve `{"publicadas": [...], "reagendadas": {...}, "seguradas": {...}}`
    para o teste e para o log; nunca levanta.
    """
    agora = agora or datetime.now(timezone.utc)
    feito = {"publicadas": [], "reagendadas": {}, "seguradas": {}}
    try:
        await _avisar_presas(await publish_queue.destravar_presas(agora))
        pendentes = await publish_queue.devidas(agora)
        if not pendentes:
            return feito
        linhas_de_serie = await publish_queue.linhas_das_series(pendentes)
        ocupados = await publish_queue.ocupados_das_contas(
            {p["account_id"] for p in pendentes}, agora)
    except Exception as e:
        # Falha aberto e silencioso: o banco fora do ar nao pode encher o
        # log a cada minuto nem derrubar o resto da API.
        print(f"⚠️  Agendador: nao consegui ler a fila ({e})")
        return feito

    # As janelas do reagendamento sao as do canal de cada conta, no fuso de
    # quem usa (7.5): no Docker o processo esta em UTC.
    agendas = await _agendas_das_contas({p["account_id"] for p in pendentes})

    async def _mudar_hora(pub_id, quando):
        try:
            if await publish_queue.reagendar(pub_id, scheduler.para_utc(quando)):
                feito["reagendadas"][pub_id] = quando
                return True
        except Exception as e:
            print(f"⚠️  Agendador: nao consegui reagendar {pub_id} ({e})")
        return False

    # 1. As series (7.6), antes da trava de sempre: o que uma serie decide
    #    ocupa a conta para o resto.
    sair_agora = []
    fora_da_triagem = set()
    por_id = {l["id"]: l for l in linhas_de_serie}
    for (serie_id, conta), plano in series.planos(
            [p["id"] for p in pendentes], linhas_de_serie).items():
        if plano["acao"] == "normal":
            continue
        fora_da_triagem.update(plano["vencidas"])
        if plano["acao"] == "segurar":
            for pub_id in plano["vencidas"]:
                feito["seguradas"][pub_id] = plano["parte_que_segura"]
            continue
        # A fila inteira ganha horarios novos, na ordem das partes. Os
        # horarios dela mesma saem dos ocupados da conta: sao eles que estao
        # sendo refeitos.
        da_fila = [por_id[i]["scheduled_at"] for i in plano["fila"]
                   if por_id[i]["scheduled_at"] and por_id[i]["scheduled_at"] > agora]
        outros = list(ocupados.get(conta, []))
        for quando in da_fila:
            if quando in outros:
                outros.remove(quando)
        sai, horarios = scheduler.replanejar_fila(
            len(plano["fila"]), agora, outros,
            agenda=agendas.get(conta), teto_por_dia=_teto_do_agendador())
        fila = list(plano["fila"])
        if sai:
            primeira = fila.pop(0)
            if await _mudar_hora(primeira, agora):
                feito["reagendadas"].pop(primeira, None)
                sair_agora.append(por_id[primeira])
            outros.append(agora)
        for pub_id, quando in zip(fila, horarios):
            if await _mudar_hora(pub_id, quando):
                outros.append(scheduler.para_utc(quando))
        ocupados[conta] = outros
        print(f"🧩 Serie {serie_id[:8]}: {len(plano['fila'])} parte(s) de novo na "
              f"ordem" + (" -- a proxima sai agora." if sai else "."))
    if feito["seguradas"]:
        novas = set(feito["seguradas"]) - _seguradas_ja_ditas
        if novas:
            partes = sorted(set(feito["seguradas"].values()))
            print(f"⏸️  Serie parada: {len(feito['seguradas'])} parte(s) esperando a "
                  f"parte {', '.join(str(p) for p in partes)}, que falhou ou ficou "
                  "presa subindo. Tente de novo ou pule na fila.")
        _seguradas_ja_ditas.clear()
        _seguradas_ja_ditas.update(feito["seguradas"])

    # 2. A trava de sempre para o resto.
    restantes = [p for p in pendentes if p["id"] not in fora_da_triagem]
    triagem = scheduler.triar_vencidas(restantes, agora, ocupados,
                                       teto_por_dia=_teto_do_agendador(),
                                       agendas=agendas)
    atrasadas = 0
    for pub_id, quando in triagem.reagendar.items():
        atrasadas += await _mudar_hora(pub_id, quando)
    if atrasadas:
        horas = ", ".join(q.strftime("%d/%m %H:%M")
                          for i, q in sorted(feito["reagendadas"].items(),
                                             key=lambda x: x[1])
                          if i in triagem.reagendar)
        print(f"⏰ Trava do post atrasado: {atrasadas} "
              f"publicacao(oes) vencida(s) ficaram para depois ({horas}), "
              "para nao sairem juntas.")

    for pendente in sair_agora + [p for p in restantes if p["id"] in triagem.agora]:
        if _voltando_uma_copia():
            break           # o banco vai ser trocado (7.12): nada mais sai dele
        try:
            if not await publish_queue.reservar(pendente["id"], agora):
                continue        # a outra instancia pegou primeiro
            await _publicar_uma_agendada(pendente)
            feito["publicadas"].append(pendente["id"])
        except Exception as e:
            print(f"⚠️  Agendador: {pendente['id']} explodiu ({e})")
    return feito


#: As partes seguradas que o log ja anunciou: uma serie parada fica parada
#: por dias, e o laco roda a cada minuto.
_seguradas_ja_ditas: set = set()


#: De quanto em quanto tempo o laco arruma as playlists das series (7.6).
#: Cinco minutos: a parte que acabou de sair entra logo, e o custo de uma volta
#: sem nada a fazer e uma consulta.
INTERVALO_DAS_PLAYLISTS = timedelta(minutes=int(os.environ.get("PLAYLIST_TICK_MINUTES", "5")))
_ultima_arrumacao: dict = {"quando": None, "sem_cota": None}


async def _arrumar_playlists(agora: Optional[datetime] = None, forcar: bool = False) -> dict:
    """Uma playlist por serie no YouTube (7.6): cria a da serie quando a
    primeira parte vai ao ar, e poe cada parte publicada nela, na ordem das
    partes (`series.entram_na_playlist`). Nunca levanta.

    So nas contas conectadas para "organizar" (`playlists_youtube`): sem essa
    conexao a serie sai igual, sem playlist. A cota e debitada ANTES de cada
    chamada, como no envio, e o que nao cabe hoje entra amanha -- a playlist se
    completa sozinha. Uma playlist apagada no YouTube e esquecida, e a volta
    seguinte cria outra com as partes que ja sairam.
    """
    agora = agora or datetime.now(timezone.utc)
    feito = {"criadas": [], "itens": [], "sem_cota": False}
    ultima = _ultima_arrumacao["quando"]
    if not forcar and ultima and agora - ultima < INTERVALO_DAS_PLAYLISTS:
        return feito
    _ultima_arrumacao["quando"] = agora
    try:
        linhas = await publish_queue.partes_no_youtube()
        if not linhas:
            return feito
        listas, ja = await publish_queue.playlists_e_itens()
    except Exception as e:
        print(f"⚠️  Playlists: nao consegui ler a fila ({e})")
        return feito
    grupos: dict = {}
    for linha in linhas:
        grupos.setdefault((linha["tenant_id"], linha["serie_id"], linha["account_id"]),
                          []).append(linha)
    cota = publishers.quota
    for (tenant, serie_id, conta), grupo in grupos.items():
        ids = series.entram_na_playlist(grupo, ja)
        if not ids:
            continue
        segredo = playlists_youtube.credencial(grupo[0]["handle"])
        if segredo is None:
            continue
        por_id = {l["id"]: l for l in grupo}
        nome, destino = grupo[0]["nome"], f"youtube/{grupo[0]['handle']}"
        lista = listas.get((tenant, serie_id, conta))
        try:
            token = await asyncio.to_thread(playlists_youtube.token_de_acesso, segredo)
            if lista is None:
                if not cota.cabe_unidades(playlists_youtube.CUSTO_PLAYLIST):
                    feito["sem_cota"] = True
                    break
                cota.registrar_unidades(playlists_youtube.CUSTO_PLAYLIST)
                playlist_id = await asyncio.to_thread(
                    playlists_youtube.criar, token,
                    playlists_youtube.corpo_da_playlist(nome, grupo[0]["idioma"]))
                lista = (await publish_queue.gravar_playlist(tenant, serie_id, conta,
                                                             playlist_id), playlist_id)
                feito["criadas"].append(playlist_id)
                print(f"📂 Playlist da serie \"{nome}\" criada em {destino}")
            for pub_id in ids:
                if not cota.cabe_unidades(playlists_youtube.CUSTO_ITEM):
                    feito["sem_cota"] = True
                    break
                cota.registrar_unidades(playlists_youtube.CUSTO_ITEM)
                item = await asyncio.to_thread(
                    playlists_youtube.inserir, token,
                    playlists_youtube.corpo_do_item(lista[1], por_id[pub_id]["remote_id"]))
                await publish_queue.gravar_item_da_playlist(tenant, lista[0], pub_id, item)
                feito["itens"].append(pub_id)
        except playlists_youtube.PlaylistSumiu:
            await publish_queue.esquecer_playlist(tenant, lista[0])
            print(f"📂 A playlist da serie \"{nome}\" foi apagada em {destino}; "
                  "a proxima volta cria outra.")
        except Exception as e:
            print(f"⚠️  Playlist da serie \"{nome}\" em {destino}: {e}")
        if feito["sem_cota"]:
            break
    if feito["itens"]:
        print(f"📂 {len(feito['itens'])} parte(s) entraram na playlist da serie.")
    if feito["sem_cota"] and _ultima_arrumacao["sem_cota"] != cota.dia_do_youtube():
        _ultima_arrumacao["sem_cota"] = cota.dia_do_youtube()
        print("📂 A cota do YouTube de hoje acabou; o resto das partes entra na "
              "playlist amanha, na ordem.")
    return feito


async def _laco_do_agendador():
    """Acorda, pega o que venceu, publica.

    **Nao roda enquanto a instancia esta drenando.** Durante um deploy ha duas
    com o mesmo banco; a velha ja nao aceita job novo e tambem nao deve comecar
    publicacao nova. E mesmo com as duas ativas por alguns segundos, quem
    publica e quem conseguir `reservar()` -- o UPDATE condicional e a trava de
    verdade, o drain e so a economia.
    """
    while True:
        await asyncio.sleep(INTERVALO_DO_AGENDADOR)
        if _draining:
            continue
        if _parado_pelo_backup():
            # Uma copia voltou e a pessoa ainda nao conferiu (7.12): nada sai. O
            # vigia tambem para -- o post segurado de proposito nao se perdeu.
            await _vigiar_os_posts(parado=True)
            continue
        await _uma_volta_do_agendador()
        # A playlist de cada serie (7.6), depois dos posts: a parte que acabou
        # de sair ja entra.
        await _arrumar_playlists()
        # O vigia do post perdido (7.11), depois dos posts: o que acabou de
        # sair deixa de ser o alvo, e o aviso passa para o seguinte.
        await _vigiar_os_posts()


class AgendarIn(BaseModel):
    job_id: str
    #: A conta, ou o canal -- um dos dois. Com o canal, cada conta ligada a
    #: ele ganha o seu galho (etapa 7.3).
    account_id: Optional[str] = None
    channel_id: Optional[str] = None
    clips: Optional[List[int]] = None


_ORDEM_DAS_PLATAFORMAS = {p: i for i, p in enumerate(plataformas.IDS)}


async def _contas_do_pedido(account_id: Optional[str],
                            channel_id: Optional[str]) -> list:
    """As contas de destino: a conta pedida, ou todas as do canal.

    **O galho por plataforma** (etapa 7.3): num canal ligado, o corte vira uma
    publicacao por conta, cada uma com o texto da plataforma dela e horario
    proprio. A unicidade `(corte, conta)` de `publications` ja era o galho; o
    que faltava era publicar no canal de uma vez.
    """
    if bool(account_id) == bool(channel_id):
        raise HTTPException(status_code=400,
                            detail="Diga a conta (account_id) ou o canal "
                                   "(channel_id) -- um dos dois.")
    try:
        async with db.tenant() as t:
            if account_id:
                conta = await t.get(db_models.Account, account_id)
                contas = [conta] if conta else []
            else:
                if await t.get(db_models.Channel, channel_id) is None:
                    raise HTTPException(status_code=404, detail="Canal nao encontrado")
                ligadas = {l.account_id for l in await t.all(
                    db_models.ChannelAccount,
                    db_models.ChannelAccount.channel_id == channel_id)}
                contas = [c for c in await t.all(db_models.Account) if c.id in ligadas]
    except HTTPException:
        raise
    except Exception as e:
        raise _erro_da_fila(e)
    if account_id and not contas:
        raise HTTPException(status_code=404, detail="Conta nao encontrada")
    if channel_id and not contas:
        raise HTTPException(status_code=400,
                            detail="Este canal ainda nao tem conta ligada. Ligue "
                                   "uma conta nos ajustes do canal.")
    return sorted(contas, key=lambda c: (_ORDEM_DAS_PLATAFORMAS.get(c.platform, 9),
                                         c.handle.lower()))


def _da_conta(conta) -> dict:
    return {"account_id": conta.id, "platform": conta.platform, "handle": conta.handle}


#: Para onde o video longo (7.8) vai: o YouTube e, desde a 7.10, o Bilibili --
#: o do video longo e deitado na China. O painel tem a mesma lista
#: (`lib/publicacoes.js`, `PLATAFORMAS_DO_VIDEO_LONGO`), e o teste compara.
PLATAFORMAS_DO_VIDEO_LONGO = plataformas.VIDEO_LONGO
#: O que a fila responde ao galho que o video longo nao faz.
SO_NO_YOUTUBE = (f"vídeo longo vai só para {plataformas.lista_de_nomes(PLATAFORMAS_DO_VIDEO_LONGO)}: "
                 "é para lá que ele foi feito (horizontal, com capítulos)")


def _fora_do_destino(item, conta) -> Optional[str]:
    """Por que este corte nao vai para esta conta, ou None. O video longo e
    horizontal (7.8) vai so para o YouTube e o Bilibili: as outras sao a tela
    em pe, e no canal com todas as contas ele sai so nesses dois galhos."""
    if getattr(item.clip, "longo", False) and conta.platform not in PLATAFORMAS_DO_VIDEO_LONGO:
        return SO_NO_YOUTUBE
    return None


@app.get("/api/agenda")
async def ver_agenda(canal: Optional[str] = None):
    """A agenda em vigor. E o que o painel mostra antes de agendar, para que
    ninguem descubra o horario depois do post. Com `canal`, a daquele canal
    (as janelas e o por-dia dele, 7.5). O fuso vai junto: as horas valem no
    fuso de quem usa, e a tela diz qual e."""
    agenda = None
    if canal:
        if not canais.id_valido(canal):
            raise HTTPException(status_code=400, detail="canal invalido")
        dados = await canais.obter(canal)
        if dados is None:
            raise HTTPException(status_code=404, detail="Canal nao encontrado")
        efetiva = dados["ajustes"]["agenda_efetiva"]
        agenda = scheduler.AgendaDaConta(horas=tuple(efetiva["janelas"]),
                                         teto=efetiva["por_dia"])
    return {**scheduler.descricao(agenda),
            "fuso": fuso_de_quem_usa.descricao(db.tenant_atual())}


class FusoIn(BaseModel):
    nome: str
    offset_min: int


@app.put("/api/fuso")
async def guardar_fuso(req: FusoIn):
    """O fuso de quem usa, mandado pelo painel a cada vez que abre (7.5).

    E o conserto da agenda no Docker: o container roda em UTC, e "postar as
    11h" e uma frase sobre o relogio de quem usa. Guardado no motor porque a
    trava do agendador e a automacao trabalham sem ninguem olhando.
    """
    try:
        registro = fuso_de_quem_usa.guardar(db.tenant_atual(), req.nome, req.offset_min)
    except fuso_de_quem_usa.FusoInvalido as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"nome": registro["nome"], "offset_min": registro["offset_min"], "origem": "painel"}


# --- Os avisos no celular (7.11) --------------------------------------------------
# O canal e o ntfy (avisos.py): o motor faz um POST, e o app do ntfy no celular
# mostra. Aqui estao a tela (o que mandar, para qual topico) e o laco que envia;
# quem avisa sao os eventos, cada um no seu lugar (`_avisar`).

#: De quanto em quanto tempo o laco manda o que esta na fila. Quinze segundos:
#: o que acontece junto (tres posts na mesma volta do agendador, cinco cortes
#: aprovados de uma vez) sai numa mensagem so, e ninguem espera mais que isso.
INTERVALO_DOS_AVISOS = int(os.environ.get("AVISOS_TICK_SECONDS", "15"))

#: O que o `PUT /api/avisos` aceita. O resto do corpo e ignorado.
CAMPOS_DOS_AVISOS = ("ligado", "servidor", "topico", "token", "eventos")


def _avisar(tipo: str, titulo: str, texto: str = "", *,
            tenant_id: Optional[str] = None, **opcoes) -> Optional[dict]:
    """Um aviso do tenant em curso (ou do `tenant_id` dado). Nunca levanta:
    o aviso e efeito colateral de quem chama, que esta no meio de outra coisa."""
    try:
        return avisos.avisar(tenant_id or db.tenant_atual(), tipo, titulo, texto, **opcoes)
    except Exception as e:  # noqa: BLE001
        print(f"⚠️  Aviso '{tipo}' nao registrado: {type(e).__name__}: {e}")
        return None


#: O que nao sai de uma mensagem de erro para o servidor do ntfy: a query de
#: uma URL (e la que o Instagram poe o `access_token`), o portador de um
#: cabecalho, um `token=` solto e o caminho de um arquivo -- no Windows, o
#: caminho diz o nome do usuario. A mensagem vai a um servidor de terceiros, e
#: o topico e a unica senha dela.
_SEGREDOS_NO_ERRO = (
    (re.compile(r"(https?://[^\s?#'\"]+)[?#][^\s'\"]*"), r"\1"),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+"), "Bearer …"),
    # `client_secret=`, `api_key=`, `refresh_token=`: o nome pode ter prefixo,
    # e entre `_` e a letra seguinte nao ha `\b`.
    (re.compile(r"(?i)\b([a-z_]*?(?:token|key|secret|senha|password|code))"
                r"=[^\s&'\",;]+"), r"\1=…"),
    # O mesmo dentro de um corpo JSON citado no erro.
    (re.compile(r"(?i)(\"[a-z_]*?(?:token|key|secret|senha|password)\"\s*:\s*\")"
                r"[^\"]*\""), "\\1…\""),
    (re.compile(r"(?:\b[A-Za-z]:[\\/]|\\\\[^\s\\]+\\|/(?:app|home|root|tmp|data|output|"
                r"mnt|Users|var|opt|srv|workspace)/)[^\s'\",;]*"), "…"),
)


def _motivo_curto(texto, limite: int = 160) -> str:
    """O motivo de uma falha, curto e sem segredo, para ir num aviso."""
    texto = str(texto or "")
    for padrao, troca in _SEGREDOS_NO_ERRO:
        texto = padrao.sub(troca, texto)
    texto = " ".join(texto.split()).strip(" .:;")
    if len(texto) > limite:
        texto = texto[:limite - 1].rstrip(" .,:;") + "…"
    return texto


def _nome_do_corte(titulo, limite: int = 70) -> str:
    titulo = " ".join(str(titulo or "").split())
    if not titulo:
        return "Um corte"
    return titulo if len(titulo) <= limite else titulo[:limite - 1].rstrip() + "…"


def _titulo_da_rubrica(corte) -> Optional[str]:
    """O titulo do corte guardado no banco (o do detector), ou None."""
    rubrica = (getattr(corte, "rubric_json", None) or {}) if corte is not None else {}
    return rubrica.get("video_title_for_youtube_short") or rubrica.get("title") or None


def _aviso_do_post(tipo: str, plataforma: Optional[str], handle: Optional[str],
                   titulo: Optional[str], *, motivo: Optional[str] = None,
                   link: Optional[str] = None, driver: Optional[str] = None,
                   tenant_id: Optional[str] = None) -> None:
    """O aviso de um post da agenda: `postou`, `hora_de_postar` ou `falhou`.

    O titulo da notificacao diz a plataforma; o texto, o corte e a conta.
    Junto de outros do mesmo tipo (tres posts na mesma volta do agendador),
    cada um vira uma linha com a plataforma no fim, porque o titulo no plural
    ja nao a diz."""
    nome = plataformas.nome(plataforma) if plataforma else ""
    corte = _nome_do_corte(titulo)
    conta = f"@{handle}" if handle else ""
    onde = " ".join(p for p in (nome, conta) if p)
    base = f"{corte} · {conta}" if conta else corte
    linha = f"{corte} · {onde}" if onde else corte
    if tipo == "postou":
        cabeca, texto = (f"Postou no {nome}" if nome else "Postou"), base
    elif tipo == "hora_de_postar":
        cabeca = f"Hora de postar no {nome}" if nome else "Hora de postar"
        if driver and driver.startswith("aparelho"):
            falta = "o vídeo já está no celular, falta tocar em publicar"
        else:
            falta = "o vídeo e a legenda estão prontos na Agenda"
        texto = f"{base}: {falta}."
    else:
        tipo = "falhou"
        cabeca = f"Não saiu no {nome}" if nome else "Um post agendado não saiu"
        porque = _motivo_curto(motivo) if motivo else ""
        texto = f"{base}: {porque}." if porque else f"{base}."
        linha = f"{linha}: {porque}" if porque else linha
    _avisar(tipo, cabeca, texto, linha=linha, link=link, painel="/agenda",
            tenant_id=tenant_id)


#: Uma conexao vencida e um ESTADO, e nao um evento: o laco tenta a cada
#: minuto e as metricas a cada seis horas. Um aviso por conta e por tipo
#: dentro deste intervalo; o resto e a tela de saude da conta.
INTERVALO_DO_AVISO_DE_CONEXAO = timedelta(hours=12)


def _aviso_de_conexao(plataforma: Optional[str], handle: Optional[str],
                      account_id: Optional[str], para: str, *,
                      tenant_id: Optional[str] = None) -> None:
    """A plataforma recusou a autorizacao guardada de uma conta (7.11).
    `para` e "publicar" ou "medir"."""
    nome = plataformas.nome(plataforma) if plataforma else "A plataforma"
    conta = f"@{handle}" if handle else "a conta"
    if plataforma == "instagram":
        texto = (f"O Instagram recusou o token de medir {conta}. Cole um token novo em "
                 "Configurações → contas para os números voltarem às análises.")
    elif para == "publicar":
        texto = (f"O {nome} recusou a autorização de {conta}: ela venceu ou foi revogada. "
                 "Conecte de novo em Configurações → contas. Até lá, os posts dessa conta "
                 "vão para a fila manual, e nada se perde.")
    else:
        texto = (f"O {nome} recusou a autorização de medir {conta}. Conecte de novo em "
                 "Configurações → contas para os números voltarem às análises.")
    _avisar("conexao", f"Conecte {conta} de novo", texto,
            linha=f"{nome} {conta}: {'publicar' if para == 'publicar' else 'medir'}",
            painel="/configuracoes/contas",
            chave=f"conexao:{para}:{account_id or handle}",
            intervalo=INTERVALO_DO_AVISO_DE_CONEXAO, tenant_id=tenant_id)


def _quando_zera_a_cota(tenant_id: str) -> str:
    """"às 05:00 de amanhã", no relogio de quem usa: a cota zera a meia-noite
    no Pacifico, e ninguem no Brasil pensa nesse relogio."""
    zera = publishers.quota.proximo_zero()
    try:
        tz = fuso_de_quem_usa.tz_do_tenant(tenant_id)
    except Exception:  # noqa: BLE001
        tz = timezone.utc
    local = zera.astimezone(tz)
    amanha = local.date() > datetime.now(timezone.utc).astimezone(tz).date()
    return f"às {local.strftime('%H:%M')}" + (" de amanhã" if amanha else "")


def _aviso_de_cota(*, tenant_id: Optional[str] = None) -> None:
    """A cota de envio do YouTube acabou e o post foi para a fila manual. Um
    aviso por dia do YouTube: o primeiro post que nao coube ja diz tudo."""
    tenant = tenant_id or db.tenant_atual()
    quando = _quando_zera_a_cota(tenant)
    _avisar("cota", "A cota do YouTube acabou por hoje",
            f"Os {publishers.quota.uploads_por_dia()} envios do dia já foram. Até a cota "
            f"zerar, {quando}, os posts do YouTube vão para a fila manual.",
            linha=f"YouTube: os envios do dia acabaram; zera {quando}",
            painel="/agenda", chave=f"cota:youtube:{publishers.quota.dia_do_youtube()}",
            intervalo=timedelta(hours=25), tenant_id=tenant)


def _avisos_do_resultado(resultado: dict, conta, titulo: Optional[str], *,
                         tenant_id: Optional[str] = None) -> None:
    """Os avisos de um post que o agendador entregou ao driver: saiu, esta
    esperando a pessoa (fila manual ou celular) ou falhou -- e, junto, a
    conexao que venceu no caminho ou a cota que acabou."""
    if resultado.get("conexao_vencida"):
        _aviso_de_conexao(conta.platform, conta.handle, conta.id, "publicar",
                          tenant_id=tenant_id)
    status = resultado.get("status")
    if status == "published":
        _aviso_do_post("postou", conta.platform, conta.handle, titulo,
                       link=resultado.get("url"), tenant_id=tenant_id)
    elif status == "scheduled":
        _aviso_do_post("hora_de_postar", conta.platform, conta.handle, titulo,
                       driver=resultado.get("driver"), tenant_id=tenant_id)
        try:
            sem_cota = (conta.platform == "youtube" and resultado.get("driver") == "manual"
                        and not resultado.get("conexao_vencida")
                        and not publishers.quota.cabe()
                        and publish_queue._conexao(conta).get("publicar"))
        except Exception:  # noqa: BLE001
            sem_cota = False
        if sem_cota:
            _aviso_de_cota(tenant_id=tenant_id)
    elif status in ("failed", "cancelled"):
        _aviso_do_post("falhou", conta.platform, conta.handle, titulo,
                       motivo=resultado.get("detail"), tenant_id=tenant_id)


#: A automacao que falha costuma falhar de novo na volta seguinte (a busca
#: sem rede, a pasta sem permissao): um aviso por receita e por problema
#: dentro deste intervalo. A situacao de cada volta continua na tela do canal.
INTERVALO_DO_AVISO_DA_AUTOMACAO = timedelta(hours=6)


def _aviso_da_automacao(canal: Optional[dict], canal_id: Optional[str], problema: str,
                        texto: str, *, receita_id: Optional[str] = None,
                        tenant_id: Optional[str] = None) -> None:
    """Um problema da automacao de um canal (7.5/7.7) que pede a pessoa:
    `problema` e a chave do tipo de problema ("busca", "corte", "ideia"...)."""
    nome = (canal or {}).get("name") or "um canal"
    _avisar("automacao", f"A automação de {nome} precisa de você",
            _motivo_curto(texto, 300) + ".",
            linha=f"{nome}: {_motivo_curto(texto, 200)}",
            painel=f"/canais/{canal_id}/automacao" if canal_id else None,
            chave=f"automacao:{problema}:{receita_id or canal_id}",
            intervalo=INTERVALO_DO_AVISO_DA_AUTOMACAO, tenant_id=tenant_id)


async def _canal_ou_nada(canal_id: Optional[str]) -> Optional[dict]:
    """O canal, para o nome dele num aviso; None se nao der para ler."""
    if not canal_id:
        return None
    try:
        return await canais.obter(canal_id)
    except Exception:  # noqa: BLE001
        return None


def _aviso_de_aprovacao(canal: Optional[dict], canal_id: Optional[str], quantos: int,
                        video: Optional[str], *, tenant_id: Optional[str] = None) -> None:
    """Cortes novos na caixa de aprovacao de um canal: sem a pessoa, eles nao
    vao para a agenda -- e a receita para de cortar quando o estoque enche."""
    if quantos <= 0:
        return
    nome = (canal or {}).get("name") or "o canal"
    quais = f"{quantos} corte{'s' if quantos != 1 else ''}"
    de = f" de {_nome_do_corte(video, 60)}" if video else ""
    _avisar("aprovacao", f"{quais} de {nome} para aprovar",
            f"{quais}{de} esperando a sua aprovação. Aprovados, entram na agenda do canal.",
            linha=f"{nome}: {quais}{de}",
            painel=f"/canais/{canal_id}/automacao" if canal_id else None,
            tenant_id=tenant_id)


async def _e_da_automacao(job_id: str) -> bool:
    """Se foi a automacao de um canal que mandou fazer este job (7.5/7.7)."""
    try:
        if _e_criacao(job_id) and (_ler_json_da_pasta(job_id, ARQUIVO_DA_CRIACAO)
                                   or {}).get("receita_id"):
            return True
        return (await automacao.candidato_do_job(job_id)) is not None
    except Exception:  # noqa: BLE001
        return False


async def _aviso_do_fim_do_job(job_id: str) -> None:
    """`video_pronto` / `video_parou` de um video que a PESSOA mandou fazer
    (7.11): cortes, serie, video de IA ou compilacao.

    O que a automacao fez tem os avisos dela (aprovacao, postou, automacao), e
    o cancelado foi escolha de quem cancelou. Nunca levanta: roda no `finally`
    de todo job."""
    try:
        job = jobs.get(job_id) or {}
        status = job.get("status")
        if status not in ("completed", "failed") or await _e_da_automacao(job_id):
            return
        tenant = job.get("tenant_id") or db.tenant_atual()
        resumo = _resumo_do_job(job_id, job)
        painel = f"/projetos/{job_id}"
        nome = resumo.get("title")
        if status == "failed":
            motivo = _motivo_curto(job.get("error") or _job_error_text(job.get("logs") or []), 140)
            sobre = _nome_do_corte(nome, 60) if nome else "O vídeo que você mandou processar"
            _avisar("video_parou", "Um vídeo parou",
                    f"{sobre} parou" + (f": {motivo}." if motivo else ".")
                    + " O log está no projeto.",
                    linha=f"{_nome_do_corte(nome, 60) if nome else 'Um vídeo'}"
                          + (f": {motivo}" if motivo else ""),
                    painel=painel, tenant_id=tenant)
            return
        quantos = int(resumo.get("clip_count") or 0)
        serie = resumo.get("serie")
        if serie:
            total = int(serie.get("partes") or quantos)
            o_que = f"a série está pronta, com {quantos} parte{'s' if quantos != 1 else ''}"
            if total > quantos:
                o_que += f" de {total} (a tela do projeto diz quais faltaram)"
            spec = series.ler_spec(os.path.join(OUTPUT_DIR, job_id)) or {}
            if spec.get("agendada_em"):
                o_que += " e já entrou na agenda do canal"
        elif resumo.get("criacao") or resumo.get("compilacao"):
            o_que = "o vídeo está pronto"
        elif quantos == 1:
            o_que = "1 corte pronto"
        else:
            o_que = f"{quantos} cortes prontos"
        sobre = _nome_do_corte(nome, 60) if nome else "O vídeo que você mandou processar"
        _avisar("video_pronto", "Um vídeo ficou pronto", f"{sobre}: {o_que}, nos projetos.",
                linha=f"{_nome_do_corte(nome, 60) if nome else 'Um vídeo'}: {o_que}",
                painel=painel, tenant_id=tenant)
    except Exception as e:  # noqa: BLE001
        print(f"⚠️  Aviso do fim do projeto {job_id} nao registrado ({e})")


async def _avisar_presas(presas: list) -> None:
    """As publicacoes presas "subindo" que viraram "falhou" (7.6): a pessoa tem
    de conferir na plataforma antes de tentar de novo, e o aviso diz isso."""
    if not presas:
        return
    try:
        descritas = await publish_queue.descrever(presas)
    except Exception as e:  # noqa: BLE001
        print(f"⚠️  Avisos: nao consegui descrever as publicacoes presas ({e})")
        return
    for pub_id in presas:
        d = descritas.get(pub_id)
        if d is None:
            continue
        _aviso_do_post("falhou", d["plataforma"], d["handle"], d["titulo"],
                       motivo=("ficou presa subindo quando o programa reiniciou; confira "
                               "na plataforma antes de tentar de novo"),
                       tenant_id=d["tenant_id"])


def _numero_do_ambiente(nome: str, padrao: float) -> float:
    try:
        valor = float(os.environ.get(nome) or padrao)
    except ValueError:
        return padrao
    return valor if valor > 0 else padrao


#: Abaixo disto livre na pasta dos projetos, um video longo pode parar no meio:
#: o download, o WAV e os cortes de uma live de uma hora passam de alguns GB.
DISCO_MINIMO_GB = _numero_do_ambiente("AVISO_DISCO_MIN_GB", 5)
#: De quanto em quanto tempo olhar o disco. Encher leva horas.
INTERVALO_DO_DISCO = timedelta(minutes=30)
_ultima_olhada_no_disco: dict = {"quando": None}


def _hora_de_olhar_o_disco(agora: datetime) -> bool:
    ultima = _ultima_olhada_no_disco["quando"]
    return ultima is None or agora - ultima >= INTERVALO_DO_DISCO


def _gb(valor: float) -> str:
    return f"{valor:.1f}".replace(".", ",")


def _olhar_o_disco(agora: Optional[datetime] = None) -> Optional[float]:
    """Avisa o dono da instalacao quando a pasta dos projetos esta quase sem
    espaco. Um aviso por dia. Devolve os GB livres, ou None se nao deu para
    perguntar. Sincrono: o servidor chama numa thread."""
    agora = agora or datetime.now(timezone.utc)
    _ultima_olhada_no_disco["quando"] = agora
    try:
        livre = shutil.disk_usage(OUTPUT_DIR).free / 1024 ** 3
    except OSError:
        return None
    if livre < DISCO_MINIMO_GB:
        # O disco e da maquina, e quem cuida dela e o dono: o tenant do
        # self-host, que e o de quem instalou (a auth da senha a ele).
        _avisar("disco", "O disco está quase cheio",
                f"Sobram {_gb(livre)} GB na pasta dos projetos. Abaixo de "
                f"{DISCO_MINIMO_GB:g} GB, um vídeo longo pode parar no meio. Apague "
                "projetos antigos na tela Projetos.",
                linha=f"{_gb(livre)} GB livres na pasta dos projetos",
                painel="/projetos", chave="disco", intervalo=timedelta(hours=24),
                tenant_id=db.SELF_HOST_TENANT_ID)
    return livre


async def _vigiar_os_posts(agora: Optional[datetime] = None, parado: bool = False) -> dict:
    """O vigia do post perdido (7.11): para cada tenant que configurou os
    avisos, deixa agendado no ntfy o aviso do proximo post agendado -- que so
    chega ao celular se o motor nao estiver rodando para substitui-lo. A regra
    esta em `avisos.vigiar`; aqui, o alvo de cada um. `parado` e sem alvo: o que
    estava agendado la e cancelado. Devolve `{tenant: o que aconteceu}`. Nunca
    levanta."""
    feito: dict = {}
    try:
        configurados = await asyncio.to_thread(avisos.tenants)
        if not configurados:
            return feito
        proximos = {} if parado else await publish_queue.proximas_agendadas(agora)
    except Exception as e:  # noqa: BLE001
        print(f"⚠️  Vigia dos avisos: nao consegui ler a agenda ({e})")
        return feito
    for tenant in configurados:
        alvo = proximos.get(tenant)
        if alvo:
            alvo = {**alvo, "plataforma_nome": plataformas.nome(alvo["plataforma"])}
        feito[tenant] = await asyncio.to_thread(avisos.vigiar, tenant, alvo, agora)
    return feito


async def _laco_dos_avisos():
    """Manda o que esta na fila dos avisos e, de tempos em tempos, olha o
    disco. A rede e o disco vao numa thread."""
    while True:
        await asyncio.sleep(INTERVALO_DOS_AVISOS)
        if _hora_de_olhar_o_disco(datetime.now(timezone.utc)):
            try:
                await asyncio.to_thread(_olhar_o_disco)
            except Exception as e:  # noqa: BLE001
                print(f"⚠️  Avisos: nao consegui olhar o disco ({e})")
        if not avisos.na_fila():
            continue
        try:
            feito = await asyncio.to_thread(avisos.despachar)
            if feito["erros"]:
                print(f"⚠️  Avisos no celular: {feito['mensagens']} enviada(s), "
                      f"erro(s): {', '.join(sorted(set(feito['erros'])))}")
        except Exception as e:  # noqa: BLE001
            print(f"⚠️  Laco dos avisos: {type(e).__name__}: {e}")


def _tela_dos_avisos(tenant_id: str) -> dict:
    return avisos.para_a_tela(tenant_id)


@app.get("/api/avisos")
async def ver_avisos():
    """A configuracao dos avisos (sem o token), os tipos, os avisos dos
    ultimos 7 dias, a contagem do dia e o vigia. Ver `avisos.py`."""
    return await asyncio.to_thread(_tela_dos_avisos, db.tenant_atual())


@app.put("/api/avisos")
async def guardar_avisos(request: Request):
    """Liga, desliga, troca o topico, o servidor, o token ou os tipos.

    O painel escreve a frase de cada recusa; aqui sai so o codigo
    (`avisos.AvisosInvalidos`). So JSON (`_corpo_json` confere).
    """
    corpo = await _corpo_json(request)
    mudancas = {c: corpo[c] for c in CAMPOS_DOS_AVISOS if c in corpo}
    tenant = db.tenant_atual()
    try:
        await asyncio.to_thread(avisos.guardar, tenant, mudancas)
    except avisos.AvisosInvalidos as e:
        return JSONResponse(status_code=422, content={"detail": {"erro": e.codigo}})
    return await asyncio.to_thread(_tela_dos_avisos, tenant)


@app.post("/api/avisos/sortear")
async def sortear_topico_dos_avisos(request: Request):
    """Um topico novo, sorteado e ja guardado.

    O primeiro liga os avisos -- e o botao "criar meu topico". Trocar um que ja
    existe (porque vazou, ou para recomecar) mantem ligado ou desligado como
    estava, e o celular deixa de receber ate assinar o novo: o painel pergunta
    antes.
    """
    _exigir_json(request)
    tenant = db.tenant_atual()

    def _sortear():
        atual = avisos.config(tenant)
        ligado = True if not atual["topico"] else atual["ligado"]
        avisos.guardar(tenant, {"topico": avisos.sortear_topico(), "ligado": ligado})
        return _tela_dos_avisos(tenant)

    return await asyncio.to_thread(_sortear)


@app.post("/api/avisos/testar")
async def testar_avisos(request: Request):
    """Manda um aviso agora, fora da fila: o "chegou no celular?" da tela."""
    _exigir_json(request)
    tenant = db.tenant_atual()
    resultado = await asyncio.to_thread(avisos.testar, tenant)
    return {"teste": resultado, **(await asyncio.to_thread(_tela_dos_avisos, tenant))}


@app.get("/api/saude")
async def saude_das_contas():
    """A saude de cada conta (7.11): a conexao que a plataforma recusou, o video
    que ela marcou, os posts que falharam, a cota, a queda de alcance -- em
    codigos que o painel traduz (`saude.py`). As contas com problema vem
    primeiro."""
    agora = datetime.now(timezone.utc)
    try:
        contas = await publish_queue.listar_contas()
        resumos = await publish_queue.resumo_por_conta(agora)
        marcas = await publish_queue.marcas_ativas()
        galhos = await publish_queue.galhos_publicados()
    except Exception as e:
        raise _erro_da_fila(e)
    return saude.das_contas(contas, agora=agora, resumos=resumos, marcas=marcas,
                            galhos=galhos, cota=publishers.quota.estado())


#: O tamanho da pasta dos projetos e uma varredura de milhares de arquivos:
#: medido numa thread e guardado por alguns minutos.
VALIDADE_DO_TAMANHO_DOS_PROJETOS = timedelta(minutes=10)
_tamanho_dos_projetos: dict = {"quando": None, "bytes": None}


def _tamanho_da_pasta(caminho: str) -> int:
    total = 0
    for raiz, _pastas, arquivos in os.walk(caminho):
        for nome in arquivos:
            try:
                total += os.lstat(os.path.join(raiz, nome)).st_size
            except OSError:
                continue
    return total


def _disco_para_a_tela(agora: datetime) -> dict:
    saida = {"livre": None, "total": None, "projetos": None, "minimo_gb": DISCO_MINIMO_GB}
    try:
        uso = shutil.disk_usage(OUTPUT_DIR)
        saida["livre"], saida["total"] = uso.free, uso.total
    except OSError:
        pass
    guardado = _tamanho_dos_projetos
    if guardado["quando"] is None or agora - guardado["quando"] > VALIDADE_DO_TAMANHO_DOS_PROJETOS:
        guardado["bytes"], guardado["quando"] = _tamanho_da_pasta(OUTPUT_DIR), agora
    saida["projetos"] = guardado["bytes"]
    return saida


def _uso_para_a_tela(tenant_id: str, agora: datetime) -> dict:
    ia = llm_cascade.describe()
    zera_ia = (agora + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    token, conta = midia_ia.credenciais_cloudflare()
    tela_dos_avisos = avisos.para_a_tela(tenant_id, agora)
    return {
        # As IAs de texto da cascata (ADR-011), com o que o dia ja gastou de
        # cada uma; os tetos sao os do free tier, e zeram a meia-noite UTC.
        "ia": {"provedores": ia["providers"], "zera_em": zera_ia.isoformat()},
        # As imagens (Cloudflare) e a voz (Gemini) da criacao por IA (7.7).
        "midia": {**_cota_de_midia(), "imagens_configuradas": bool(token and conta),
                  "voz_configurada": bool(midia_ia.chave_gemini())},
        # Os envios, as buscas e as outras chamadas do YouTube (7.3a).
        "youtube": publishers.quota.estado(),
        # Os avisos no celular: o teto nosso, abaixo das 250 do ntfy.sh.
        "avisos": {"ligado": tela_dos_avisos["config"]["ligado"],
                   **tela_dos_avisos["envio"]},
        "disco": _disco_para_a_tela(agora),
    }


@app.get("/api/uso")
async def uso_e_limites():
    """Uso e limites (7.11): o que o dia ja gastou de cada cota gratuita e o
    disco. Os numeros que a tela de Configuracoes prometia desde a 7.1."""
    agora = datetime.now(timezone.utc)
    return await asyncio.to_thread(_uso_para_a_tela, db.tenant_atual(), agora)


def _horarios_livres(quantos: int, agenda: Optional[scheduler.AgendaDaConta],
                     ocupados: list) -> list:
    """Os proximos `quantos` horarios livres de uma conta, no fuso de quem usa."""
    fuso_do_tenant = fuso_de_quem_usa.tz_do_tenant(db.tenant_atual())
    agenda = agenda or scheduler.AgendaDaConta(teto=_teto_do_agendador(), fuso=fuso_do_tenant)
    return scheduler.proximos_horarios(
        quantos, datetime.now(agenda.fuso or fuso_do_tenant),
        horas=agenda.horas, teto_por_dia=agenda.teto or _teto_do_agendador(),
        ocupados=ocupados)


async def _agendar_itens(job_id: str, escolhidos: list, contas: list) -> tuple:
    """Agenda os cortes `escolhidos` de um job em cada conta, nas janelas do
    canal dela e no fuso de quem usa. Devolve `(resultados, agendas)`.

    E o miolo do `/api/agendar`, e o mesmo caminho da automacao (7.5): o corte
    que a receita cortou, ou que a pessoa aprovou, entra na agenda pelas mesmas
    regras de quem agenda a mao.
    """
    # Os horarios que cada conta ja tem entram na conta: agendar dois projetos
    # no mesmo canal nao pode por dois posts na mesma janela.
    ocupados = await publish_queue.ocupados_das_contas(
        [c.id for c in contas], datetime.now(timezone.utc),
        tenant_id=db.tenant_atual())
    # As janelas e o teto do canal de cada conta, no fuso de quem usa (7.5).
    agendas = await _agendas_das_contas([c.id for c in contas], db.tenant_atual())

    resultados = []
    # O corte que nao renderizou nao entra na agenda (7.6): numa serie, e o
    # buraco que o projeto ja mostra, e agenda-lo so faria a publicacao falhar
    # na hora marcada -- e parar as partes seguintes atras dela.
    sem_arquivo = [i for i in escolhidos if not os.path.exists(i.clip.path)]
    escolhidos = [i for i in escolhidos if i not in sem_arquivo]
    for item in sem_arquivo:
        for conta in contas:
            resultados.append({"clip_index": item.clip.index, **_da_conta(conta), "ok": False,
                               "detail": "este corte nao tem arquivo na pasta "
                                         "(ele nao renderizou)"})
    for conta in contas:
        # O video longo (7.8) nao entra na agenda do TikTok e do Instagram.
        da_conta = []
        for item in escolhidos:
            fora = _fora_do_destino(item, conta)
            if fora:
                resultados.append({"clip_index": item.clip.index, **_da_conta(conta),
                                   "ok": False, "pulado": True, "detail": fora})
            else:
                da_conta.append(item)
        # Horario proprio por conta: o jitter e sorteado de novo para cada
        # galho, e o YouTube e o TikTok do mesmo corte nao saem no mesmo minuto.
        horarios = _horarios_livres(len(da_conta), agendas.get(conta.id),
                                    ocupados.get(conta.id, []))
        for item, quando in zip(da_conta, horarios):
            base = {"clip_index": item.clip.index, **_da_conta(conta)}
            corte = await job_registry.clipe_do_job(job_id, item.clip.index)
            if corte is None:
                resultados.append({**base, "ok": False,
                                   "detail": "este corte nao esta no banco; "
                                             "reprocesse o projeto para registra-lo"})
                continue
            try:
                linha = await publish_queue.agendar(
                    corte, conta, scheduler.para_utc(quando))
            except publish_queue.FilaError as e:
                resultados.append({**base, "ok": False, "detail": str(e)})
                continue
            resultados.append({**base, "ok": True, **linha})
    return resultados, agendas


@app.post("/api/agendar")
async def agendar_cortes(req: AgendarIn, request: Request):
    """Agenda os cortes de um projeto em vez de publicar agora.

    O teto por dia e o menor entre a agenda configurada e a quota do YouTube:
    agendar mais envios do que o dia comporta deixaria o excedente falhando a
    cada noite, e a falha apareceria horas depois de quem clicou ter ido
    dormir.
    """
    job = jobs.get(req.job_id) or _job_view_from_disk(req.job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job nao encontrado")
    await _assert_job_owner(request, job)

    itens = _itens_do_job(req.job_id)
    escolhidos = ([i for i in itens if i.clip.index in set(req.clips)]
                  if req.clips else itens)
    if not escolhidos:
        raise HTTPException(status_code=404,
                            detail="Nenhum corte para agendar neste projeto")

    contas = await _contas_do_pedido(req.account_id, req.channel_id)
    try:
        resultados, agendas = await _agendar_itens(req.job_id, escolhidos, contas)
    except Exception as e:
        raise _erro_da_fila(e)

    agendados = sum(1 for r in resultados if r.get("ok"))
    destino = ", ".join(f"{c.platform}/{c.handle}" for c in contas)
    print(f"⏰ {agendados} publicacao(oes) de {req.job_id} agendadas para {destino}")
    primeira = agendas.get(contas[0].id) if contas else None
    return {"resultados": resultados, "agendados": agendados,
            "agenda": {**scheduler.descricao(primeira),
                       "fuso": fuso_de_quem_usa.descricao(db.tenant_atual())}}


# --- O backup (7.12) --------------------------------------------------------------
# A copia de seguranca, a volta dela e o segundo lugar. As regras moram em
# `copias.py` (o ZIP, a retencao, a troca do banco no boot), `copias_fatos.py` (o
# que nao volta no tempo) e `copias_fora.py` (a outra pasta e o espelho dos
# projetos). Aqui esta o que precisa do motor: o laco, a pausa dos posts depois de
# uma volta, o reinicio e as telas.

def _horas_do_backup(texto: Optional[str]) -> float:
    """De quantas em quantas horas; 0 desliga a automatica (o botao continua)."""
    try:
        horas = float(texto) if (texto or "").strip() else 6.0
    except ValueError:
        return 6.0
    return horas if horas >= 0 else 6.0


#: Com o programa aberto o dia inteiro; a primeira do dia sai assim que ele abre.
BACKUP_HORAS = _horas_do_backup(os.environ.get("BACKUP_HORAS"))
INTERVALO_DO_BACKUP = int(os.environ.get("BACKUP_TICK_SECONDS", "300"))
#: Cedo de proposito: quem abre o programa dez minutos por dia tambem precisa da
#: copia do dia.
ATRASO_INICIAL_DO_BACKUP = int(os.environ.get("BACKUP_FIRST_TICK_SECONDS", "20"))
#: Quanto o boot espera pela copia de antes de uma versao nova.
PRAZO_DA_COPIA_DO_BOOT_S = 60
#: De quanto em quanto tempo o segundo lugar e visitado sem novidade nenhuma.
INTERVALO_DO_SEGUNDO_LUGAR = timedelta(hours=1)
#: O espelho para quando um video comeca. Um computador que corta o dia inteiro
#: nunca o deixaria andar: passado este tempo parado, ele segue junto.
PACIENCIA_DO_ESPELHO = timedelta(hours=6)
#: Um HD externo passa dias desligado: so depois disto vira aviso.
DIAS_SEM_O_SEGUNDO_LUGAR = timedelta(days=3)
#: Com os posts parados esperando a conferencia, quando lembrar.
LEMBRAR_DA_CONFERENCIA = timedelta(hours=6)
#: Uma unidade de rede desligada prende o Windows por mais de trinta segundos.
PRAZO_DO_LUGAR_S = 4

#: As frases que saem do motor inteiras, e nao em codigo: quem as recebe e
#: qualquer botao do painel, que mostra o `detail`.
VOLTANDO_UMA_COPIA = ("Uma cópia de segurança está voltando, e o que mudar agora se perderia. "
                      "Espere o programa abrir de novo.")
PARADO_PELO_BACKUP = ("Os posts e a automação estão parados: uma cópia de segurança voltou, e "
                      "falta você conferir. Está em Configurações, na parte Backup.")

#: A copia que esta voltando, do pedido ate o reinicio. `etapa`: None |
#: "guardando" | "reiniciando" | "esperando" (a pessoa fechar e abrir o programa).
_volta_do_backup: dict = {"etapa": None, "copia": None}
#: O laco e o que ele esta fazendo agora. Em memoria: o que precisa durar esta no
#: `estado.json` do `copias.py`.
_backup: dict = {"evento": None, "fazendo": False}
_segundo_lugar: dict = {"tarefa": None, "parar": False, "pedida": False, "feitos": 0,
                        "total": 0, "parado_desde": None, "olhando": None, "raiz": None}
_trazendo: dict = {"tarefa": None, "instalacao": None, "feitos": 0, "total": 0,
                   "resultado": None}
_tamanho_do_espelho: dict = {"quando": None, "valor": None}


def _faz_backup() -> bool:
    return not os.environ.get("CORTES_SEM_BACKUP")


def _banco_em_disco() -> Optional[str]:
    """O arquivo do banco, ou None num Postgres -- que tem o backup dele, e de quem
    a copia leva so os arquivos."""
    return db_acerto.caminho_do_banco(db.database_url())


def _voltando_uma_copia() -> bool:
    return _volta_do_backup["etapa"] is not None


def _parado_pelo_backup() -> bool:
    """Se os posts e a automacao estao parados: uma copia esta voltando, ou voltou
    e a pessoa ainda nao disse o que foi ao ar depois dela."""
    return _voltando_uma_copia() or copias.em_conferencia(db.data_dir())


#: O que ainda passa enquanto uma copia volta: desistir dela, e o sinal que segura o
#: whisper na placa, que nao grava nada.
_PASSA_DURANTE_A_VOLTA = ("/api/backup/desistir", "/api/asr/aquecer")


def _mudaria_algo(request: Request) -> bool:
    return (request.method not in ("GET", "HEAD", "OPTIONS")
            and request.url.path not in _PASSA_DURANTE_A_VOLTA)


async def _so_o_dono(request: Request) -> None:
    """A copia tem tudo de todas as contas da instalacao."""
    if await _auth_ativa():
        await exigir_dono_da_instalacao(request)


def _recusa_do_backup(codigo: str, status: int = 422, **extra) -> JSONResponse:
    """O painel escreve a frase; daqui sai o codigo."""
    return JSONResponse(status_code=status, content={"detail": {"erro": codigo, **extra}})


# As copias ..........................................................................

def _segredos_do_motor() -> dict:
    """As chaves e os aplicativos que o motor TEM, venham do site ou do `.env`: o
    `.env` mora na pasta do codigo, e sumiria com o disco sem estar em copia
    nenhuma."""
    return {
        "chaves.json": {v: CHAVES.valor(v) for v in chaves_ia.VARIAVEIS if CHAVES.valor(v)},
        "aplicativos.json": {p: APLICATIVOS.credenciais(p) for p in aplicativos.PLATAFORMAS
                             if APLICATIVOS.credenciais(p)},
    }


def _opcoes_da_copia() -> dict:
    return {"tz": fuso_de_quem_usa.tz_do_tenant(db.SELF_HOST_TENANT_ID),
            "versao": _MOTOR.get("versao"), "segredos_extras": _segredos_do_motor(),
            "travas": (avisos._trava,)}


def _fazer_copia(motivo: str) -> dict:
    """Uma copia, com a retencao e o estado para a tela. Levanta `CopiaFalhou`.
    Sincrono: o servidor chama numa thread."""
    dados = db.data_dir()
    _backup["fazendo"] = True
    try:
        feita = copias.fazer(dados, _banco_em_disco(), motivo=motivo, **_opcoes_da_copia())
        copias.podar(copias.pasta_das_copias(dados))
        copias.mudar_estado(dados, erro=None, ultima={
            "nome": feita["nome"], "bytes": feita["bytes"],
            "feita_em": feita["manifesto"]["feita_em"]})
        return feita
    except copias.CopiaFalhou as e:
        antes = copias.ler_estado(dados).get("erro") or {}
        print(f"⚠️  Backup: a copia nao saiu ({e}).")
        with contextlib.suppress(OSError):       # o disco cheio tambem recusa este
            copias.mudar_estado(dados, erro={
                "quando": copias._iso(copias._agora()), "codigo": e.codigo,
                "vezes": int(antes.get("vezes") or 0) + 1})
        raise
    finally:
        _backup["fazendo"] = False


#: O que fazer quando a copia nao sai, na frase que chega ao celular.
_FRASE_DA_COPIA_QUE_FALHOU = {
    "banco_quebrado": ("O banco do programa está com defeito. As cópias de antes continuam "
                       "boas: volte para uma delas em Configurações, na parte Backup."),
    "sem_espaco": "Não há espaço no disco. Libere espaço, e o programa tenta de novo sozinho.",
    "gravar": "Não deu para gravar a cópia no disco. O programa tenta de novo sozinho.",
}


def _aviso_do_backup(titulo: str, texto: str, chave: str, intervalo: timedelta) -> None:
    # A copia e da instalacao inteira: quem cuida dela e o dono.
    _avisar("backup", titulo, texto, linha=titulo, painel="/configuracoes/backup",
            chave=f"backup:{chave}", intervalo=intervalo, tenant_id=db.SELF_HOST_TENANT_ID)


def _avisar_que_falhou(codigo: str) -> None:
    """Na segunda falha seguida, porque uma so passa sozinha -- menos o banco com
    defeito, que nao passa."""
    vezes = int((copias.ler_estado(db.data_dir()).get("erro") or {}).get("vezes") or 1)
    if codigo == "banco_quebrado" or vezes >= 2:
        _aviso_do_backup("A cópia de segurança não saiu",
                         _FRASE_DA_COPIA_QUE_FALHOU.get(codigo, ""), "copia",
                         timedelta(hours=24))


async def _copiar_antes_da_versao_nova() -> None:
    """No primeiro boot de cada versao, uma copia ANTES de ela mexer nas tabelas
    (`db_acerto`). Nunca impede o boot, e nao espera alem do prazo."""
    dados, versao = db.data_dir(), _MOTOR.get("versao")
    try:
        if not versao or copias.ler_estado(dados).get("versao") == versao:
            return
        banco = _banco_em_disco()
        if banco and os.path.exists(banco):
            await asyncio.wait_for(asyncio.to_thread(functools.partial(
                copias.fazer, dados, banco, motivo="versao", **_opcoes_da_copia())),
                PRAZO_DA_COPIA_DO_BOOT_S)
        copias.mudar_estado(dados, versao=versao)
    except Exception as e:  # noqa: BLE001
        print(f"⚠️  Backup: a copia de antes da versao {versao} nao saiu "
              f"({type(e).__name__}: {e}).")


# Depois de uma volta ................................................................

async def _registrar_projetos_que_faltam(ids: Optional[set] = None) -> list:
    """Os projetos que estao no disco e o banco nao conhece: os feitos depois da
    copia que voltou, ou trazidos do segundo lugar. Sem a linha, o corte nao pode
    ir para a agenda. Devolve os ids dos novos. Levanta se o banco nao responde."""
    _recover_jobs_from_disk()
    novos = []
    for job_id, job in list(jobs.items()):
        if not _JOB_ID_RE.match(job_id) or (ids is not None and job_id not in ids):
            continue
        ficha = db.usar_tenant(job.get("tenant_id") or db.SELF_HOST_TENANT_ID)
        try:
            visto = await job_registry.no_banco(job_id)
            if visto is None:
                pasta = job.get("output_dir") or os.path.join(OUTPUT_DIR, job_id)
                origem = licencas.ler_origem(pasta)
                url = (origem or {}).get("url") or _job_source_url(job)
                adapter = ("ia" if _e_criacao(job_id) else "compilacao"
                           if _e_compilacao(job_id) else job_registry.adapter_de(url))
                fonte = await job_registry.registrar_fonte(
                    adapter=adapter, entrada=(url or (origem or {}).get("title")
                                              or os.path.basename(_locate_source(job_id) or "")
                                              or adapter)[:500])
                if not (fonte and await job_registry.registrar_job(job_id, fonte)):
                    continue
                if origem:
                    await job_registry.registrar_licenca(fonte, origem)
                novos.append(job_id)
            terminou = job.get("status") not in ("queued", "processing")
            tem_corte = bool((job.get("result") or {}).get("clips"))
            if terminou and (visto is None or visto["status"] in ("queued", "running")
                             or (tem_corte and not visto["cortes"])):
                await _fechar_job_no_banco(job_id)
        finally:
            db.restaurar_tenant(ficha)
    if novos:
        print(f"🗃️  Backup: {len(novos)} projeto(s) do disco ganharam registro no banco.")
    return novos


async def _acertar_os_canais(ids: Optional[set] = None) -> int:
    """O canal de cada projeto, quando a pasta dele e o banco discordam.

    Apagar um canal tira o canal da PASTA dos projetos dele, e e da pasta que a
    lista le: sem isto, o canal voltaria da copia sem nenhum projeto. A pasta
    vence enquanto aponta para um canal que existe -- o projeto nao voltou no
    tempo; senao, vale o que o banco diz. Devolve quantas pastas mudaram."""
    por_tenant: dict = {}
    mudaram = 0
    for job_id, job in list(jobs.items()):
        if not _JOB_ID_RE.match(job_id) or (ids is not None and job_id not in ids):
            continue
        tenant = job.get("tenant_id") or db.SELF_HOST_TENANT_ID
        ficha = db.usar_tenant(tenant)
        try:
            if tenant not in por_tenant:
                por_tenant[tenant] = await canais.canal_de_cada_projeto()
            existem, no_banco = por_tenant[tenant]
            pasta = job.get("output_dir") or os.path.join(OUTPUT_DIR, job_id)
            da_pasta, do_banco = _canal_do_disco(pasta), no_banco.get(job_id)
            if da_pasta in existem:
                if do_banco != da_pasta:
                    await canais.ligar_job(job_id, da_pasta)
            elif da_pasta != do_banco:
                # A lista ordena pela data da pasta, e gravar nela a mudaria.
                data = os.stat(pasta)
                if _gravar_canal_do_job(pasta, do_banco):
                    os.utime(pasta, ns=(data.st_atime_ns, data.st_mtime_ns))
                    job["channel_id"] = do_banco
                    mudaram += 1
        finally:
            db.restaurar_tenant(ficha)
    return mudaram


async def _depois_da_volta() -> None:
    """No boot de uma copia que voltou, com o banco dela ja no lugar. Uma vez; o que
    falhar fica para o boot seguinte."""
    dados = db.data_dir()
    conferencia = await asyncio.to_thread(copias.conferencia, dados)
    if not (conferencia or {}).get("registrar"):
        return
    try:
        novos = await _registrar_projetos_que_faltam()
        await _acertar_os_canais()
        copias.mudar_conferencia(dados, registrar=False, projetos=list(dict.fromkeys(
            [*(conferencia.get("projetos") or []), *novos])))
    except Exception as e:  # noqa: BLE001
        print(f"⚠️  Backup: os projetos do disco nao foram acertados com o banco que "
              f"voltou ({type(e).__name__}: {e}); o proximo boot tenta de novo.")


def _anotar_projeto_apagado(job_id: str) -> None:
    """O segundo lugar guarda por mais 30 dias o projeto que a pessoa apagou aqui.
    Nunca levanta: o projeto ja saiu."""
    try:
        dados = db.data_dir()
        if copias_fora.onde(dados)["raiz"]:
            copias_fora.anotar_apagado(dados, job_id)
    except Exception as e:  # noqa: BLE001
        print(f"⚠️  Backup: nao anotei que o projeto {job_id} foi apagado ({e}).")


# O segundo lugar ....................................................................

def _jobs_vivos() -> list:
    return [i for i, j in list(jobs.items()) if j.get("status") in ("queued", "processing")]


def _projetos_para_o_espelho() -> list:
    """Do mais novo ao mais velho: e o que faria mais falta."""
    lista = []
    for job_id, job in list(jobs.items()):
        try:
            resumo = _resumo_do_job(job_id, job)
        except Exception:  # noqa: BLE001 -- um projeto estranho vai sem titulo
            resumo = {}
        lista.append({"id": job_id, "titulo": resumo.get("title"),
                      "criado_em": resumo.get("created_at") or 0})
    lista.sort(key=lambda p: p["criado_em"], reverse=True)
    return lista


def _espelho_espera() -> bool:
    """Se o espelho deve parar agora: o disco e do video que comecou."""
    if _draining or _segundo_lugar["parar"] or _voltando_uma_copia():
        return True
    if not _jobs_vivos():
        return False
    desde = _segundo_lugar["parado_desde"]
    agora = datetime.now(timezone.utc)
    if desde is None:
        _segundo_lugar["parado_desde"] = agora
        return True
    return agora - desde < PACIENCIA_DO_ESPELHO


async def _rodar_o_segundo_lugar(so_copias: bool = False) -> dict:
    estado = await asyncio.to_thread(functools.partial(
        copias_fora.rodada, db.data_dir(), OUTPUT_DIR, UPLOAD_DIR, _projetos_para_o_espelho,
        vivos=_jobs_vivos, parar=_espelho_espera, so_copias=so_copias,
        avancar=lambda feitos, total: _segundo_lugar.update(feitos=feitos, total=total)))
    if not so_copias and estado.get("espelho", {}).get("situacao") != "pausado":
        _segundo_lugar["parado_desde"] = None
    _avisar_do_segundo_lugar(copias.ler_estado(db.data_dir()).get("fora") or {})
    return estado


async def _volta_do_segundo_lugar() -> None:
    """Uma volta inteira, na tarefa dela: a primeira leva horas."""
    _segundo_lugar.update(parar=False, pedida=False, feitos=0, total=0)
    try:
        await _rodar_o_segundo_lugar()
    except Exception as e:  # noqa: BLE001
        print(f"⚠️  Backup: a volta do segundo lugar parou ({type(e).__name__}: {e}).")
    finally:
        _segundo_lugar["tarefa"] = None
        if _segundo_lugar["pedida"]:
            _acordar_o_backup()


def _espelhando() -> bool:
    tarefa = _segundo_lugar["tarefa"]
    return tarefa is not None and not tarefa.done()


def _hora_do_segundo_lugar(estado: dict, mostrar: str, agora: datetime) -> bool:
    """Se esta na hora de visitar o segundo lugar sem que nada tenha acontecido."""
    fora = estado.get("fora") or {}
    quando = copias._de_iso(fora.get("quando"))
    if fora.get("mostrar") != mostrar or quando is None:
        return True
    # O HD que alguem religou, ou o espelho que cedeu a vez a um video: ja.
    if (fora.get("situacao") in ("sumiu", "sem_marca")
            or (fora.get("espelho") or {}).get("situacao") == "pausado"):
        return True
    return not timedelta(0) <= agora - quando < INTERVALO_DO_SEGUNDO_LUGAR


async def _cuidar_do_segundo_lugar(copia_nova: bool, agora: datetime) -> None:
    dados = db.data_dir()
    lugar = copias_fora.onde(dados)
    estado = copias.ler_estado(dados)
    if lugar["raiz"] is None:
        if estado.get("fora"):
            copias.mudar_estado(dados, fora=None)
        _segundo_lugar["pedida"] = False
        return
    if _espelhando():
        if copia_nova:
            await _rodar_o_segundo_lugar(so_copias=True)
        return
    if copia_nova or _segundo_lugar["pedida"] or _hora_do_segundo_lugar(
            estado, lugar["mostrar"], agora):
        _segundo_lugar["tarefa"] = asyncio.create_task(_volta_do_segundo_lugar())


_FRASE_DO_SEGUNDO_LUGAR = {
    "sumiu": "A pasta não está acessível: o HD está desligado ou a nuvem não abriu.",
    "sem_marca": ("A pasta existe, mas não é a que você escolheu: falta o arquivo que o "
                  "programa deixou nela."),
    "so_leitura": "O programa não tem permissão para gravar na pasta.",
    "erro": "Alguns arquivos não puderam ser copiados.",
}


def _avisar_do_segundo_lugar(fora: dict) -> None:
    situacao, do_espelho = fora.get("situacao"), bool(fora.get("do_espelho"))
    if situacao == "sem_espaco" and do_espelho:
        _aviso_do_backup("Os cortes não cabem mais no lugar do backup",
                         "As cópias continuam indo para lá; os vídeos, não. Libere espaço ou "
                         "desmarque os vídeos em Configurações, na parte Backup.", "cheio",
                         timedelta(days=3))
        return
    if situacao == "sem_espaco":
        _aviso_do_backup("O lugar do backup está cheio",
                         "As cópias novas não cabem mais lá. Libere espaço ou escolha outra "
                         "pasta em Configurações, na parte Backup.", "cheio", timedelta(days=3))
        return
    desde = copias._de_iso(fora.get("ruim_desde"))
    if situacao in _FRASE_DO_SEGUNDO_LUGAR and desde is not None \
            and copias._agora() - desde >= DIAS_SEM_O_SEGUNDO_LUGAR:
        dias = (copias._agora() - desde).days
        _aviso_do_backup(
            f"Há {dias} dias " + ("os cortes não chegam" if do_espelho else
                                  "o backup não chega") + " ao segundo lugar",
            _FRASE_DO_SEGUNDO_LUGAR[situacao] + (
                " As cópias continuam indo para lá." if do_espelho else
                " As cópias continuam saindo neste computador."), "fora", timedelta(days=3))


# O laco .............................................................................

def _acordar_o_backup() -> None:
    evento = _backup["evento"]
    if evento is not None:
        evento.set()


async def _uma_volta_do_backup(agora: Optional[datetime] = None) -> dict:
    """A copia que estiver na hora, o segundo lugar e o lembrete da conferencia.
    Nunca levanta. Devolve `{"copia": nome | None}`."""
    agora = agora or datetime.now(timezone.utc)
    dados, feito = db.data_dir(), {"copia": None}
    try:
        ultimo_post = await publish_queue.ultimo_post()
    except Exception:  # noqa: BLE001 -- o banco com defeito e a copia que vai dizer
        ultimo_post = None
    try:
        guardadas = copias.listar(copias.pasta_das_copias(dados))
        if copias.esta_na_hora(guardadas, copias.ler_estado(dados), agora,
                               fuso_de_quem_usa.tz_do_tenant(db.SELF_HOST_TENANT_ID),
                               BACKUP_HORAS, ultimo_post, copias.em_conferencia(dados)):
            try:
                feito["copia"] = (await asyncio.to_thread(_fazer_copia, "dia"))["nome"]
                print(f"💾 Copia de seguranca feita: {feito['copia']}")
            except copias.CopiaFalhou as e:
                _avisar_que_falhou(e.codigo)
        await _cuidar_do_segundo_lugar(bool(feito["copia"]), agora)
        await asyncio.to_thread(_varrer_recebidas, 24 * 3600)
        conferencia = copias.conferencia(dados)
        desde = copias._de_iso((conferencia or {}).get("desde"))
        if desde is not None and agora - desde >= LEMBRAR_DA_CONFERENCIA:
            _aviso_do_backup("Os posts estão parados esperando você",
                             "Uma cópia de segurança voltou. Confira o que já foi postado em "
                             "Configurações, na parte Backup, e o programa volta a postar.",
                             "conferir", timedelta(hours=24))
    except Exception as e:  # noqa: BLE001
        print(f"⚠️  Backup: a volta do laco parou ({type(e).__name__}: {e}).")
    return feito


async def _laco_do_backup():
    """De tempos em tempos, ou na hora em que alguem pede (`_acordar_o_backup`)."""
    evento = _backup["evento"] = asyncio.Event()
    await asyncio.sleep(ATRASO_INICIAL_DO_BACKUP)
    while True:
        evento.clear()
        if not _draining and not _voltando_uma_copia():
            await _uma_volta_do_backup()
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(evento.wait(), INTERVALO_DO_BACKUP)


# As telas ...........................................................................

def _escolhe_a_pasta_pelo_atalho() -> bool:
    """No Docker o motor so enxerga o que o Windows montou: um caminho digitado no
    site seria um caminho de dentro do container."""
    return _MOTOR.get("origem") == "docker" or bool((os.environ.get("BACKUP_FORA") or "").strip())


async def _situacao_do_lugar(raiz: Optional[str]) -> str:
    """Como o segundo lugar esta AGORA, sem prender a tela. Uma pergunta de cada
    vez: cada uma presa numa unidade de rede e uma thread a menos no motor."""
    if raiz is None:
        return "sem_lugar"
    tarefa = _segundo_lugar["olhando"]
    if tarefa is None or tarefa.done() or _segundo_lugar["raiz"] != raiz:
        tarefa = asyncio.ensure_future(asyncio.to_thread(copias_fora.situacao, raiz))
        _segundo_lugar.update(olhando=tarefa, raiz=raiz)
    try:
        return await asyncio.wait_for(asyncio.shield(tarefa), PRAZO_DO_LUGAR_S)
    except asyncio.TimeoutError:
        return "demorou"
    except Exception:  # noqa: BLE001
        return "erro"


async def _backup_para_a_tela() -> dict:
    dados = db.data_dir()
    estado = copias.ler_estado(dados)
    lugar = copias_fora.onde(dados)
    fora = estado.get("fora") or {}
    conferencia = copias.conferencia(dados)
    situacao = await _situacao_do_lugar(lugar["raiz"])
    # So a pasta que respondeu, e fora do laco de eventos: uma unidade de rede
    # desligada prende a pergunta por meio minuto, e o motor inteiro com ela.
    mesmo_disco = situacao == "ok" and lugar["por"] != "atalho" and await asyncio.to_thread(
        copias_fora.mesmo_disco, lugar["raiz"], dados)
    return {
        "horas": BACKUP_HORAS, "banco": "arquivo" if _banco_em_disco() else "externo",
        "pasta": os.path.abspath(copias.pasta_das_copias(dados)),
        "copias": copias.listar(copias.pasta_das_copias(dados)),
        "ultima": estado.get("ultima"), "erro": estado.get("erro"),
        "fazendo": _backup["fazendo"],
        "lugar": {
            "mostrar": lugar["mostrar"], "por": lugar["por"],
            "atalho": _escolhe_a_pasta_pelo_atalho(),
            "situacao": situacao, "opcoes": copias_fora.opcoes(dados),
            "mesmo_disco": mesmo_disco,
            # A ultima volta de OUTRA pasta nao diz nada desta.
            "ultima_volta": fora if fora and fora.get("mostrar") == lugar["mostrar"] else None,
            "levando": _espelhando(), "feitos": _segundo_lugar["feitos"],
            "total": _segundo_lugar["total"],
        },
        "voltando": _volta_do_backup if _voltando_uma_copia() else None,
        "restauracao": estado.get("restauracao"),
        "conferencia": conferencia and {"desde": conferencia.get("desde"),
                                        "pendentes": len(conferencia["pendentes"])},
        "trazendo": _trazendo_para_a_tela(),
    }


@app.get("/api/backup")
async def ver_backup(request: Request):
    """As copias deste computador, o segundo lugar e o que estiver acontecendo.

    A outra conta da instalacao nao ve nada disto, mas os posts DELA tambem param
    enquanto o dono nao confere: e o unico pedaco que sai para ela."""
    try:
        await _so_o_dono(request)
    except HTTPException as e:
        if e.status_code != 403:
            raise
        return _recusa_do_backup("sem_acesso", 403,
                                 parado=copias.conferencia(db.data_dir()) is not None)
    return await _backup_para_a_tela()


@app.post("/api/backup/agora")
async def copiar_agora(request: Request):
    _exigir_json(request)
    await _so_o_dono(request)
    try:
        feita = await asyncio.to_thread(_fazer_copia, "mao")
    except copias.CopiaFalhou as e:
        return _recusa_do_backup(e.codigo, 507 if e.codigo == "sem_espaco" else 500)
    print(f"💾 Copia de seguranca feita: {feita['nome']}")
    await _cuidar_do_segundo_lugar(True, datetime.now(timezone.utc))
    return await _backup_para_a_tela()


@app.get("/api/backup/baixar")
async def baixar_copia(request: Request, nome: str):
    """Uma copia pelo navegador, sempre SEM as chaves: a pasta de downloads e o
    lugar menos guardado do computador. Inteira, ela esta na pasta das copias."""
    await _so_o_dono(request)
    pasta = copias.pasta_das_copias(db.data_dir())
    origem = os.path.join(pasta, nome)
    if not copias.ler_nome(nome) or not os.path.isfile(origem):
        raise HTTPException(status_code=404, detail="Esta cópia não existe mais.")
    temporario = os.path.join(pasta, f".baixar-{uuid.uuid4().hex[:8]}.tmp")
    try:
        await asyncio.to_thread(copias.copiar_para, origem, temporario, False)
    except (OSError, *copias._ZIP_ESTRAGADO) as e:
        print(f"⚠️  Backup: a copia {nome} nao pode ser baixada ({type(e).__name__}: {e}).")
        return _recusa_do_backup("corrompida", 500)
    return FileResponse(temporario, media_type="application/zip", filename=nome,
                        background=BackgroundTask(copias._apagar, temporario))


# Escolher o segundo lugar ...........................................................

@app.put("/api/backup/fora")
async def escolher_o_segundo_lugar(request: Request):
    """A pasta (`pasta`, ou null para esquecer) e o que vai para la (`segredos`,
    `projetos`, `originais`)."""
    corpo = await _corpo_json(request)
    await _so_o_dono(request)
    dados = db.data_dir()
    mudancas = {n: bool(corpo[n]) for n in copias_fora.OPCOES if n in corpo}
    if "pasta" in corpo:
        if _escolhe_a_pasta_pelo_atalho():
            return _recusa_do_backup("pelo_atalho", 409)
        mudancas["pasta"] = None
        if corpo["pasta"]:
            def _preparar():
                pasta = copias_fora.validar_pasta(
                    corpo["pasta"], (dados, OUTPUT_DIR, UPLOAD_DIR))
                copias_fora.preparar_lugar(pasta)
                return pasta
            try:
                mudancas["pasta"] = await asyncio.wait_for(asyncio.to_thread(_preparar), 20)
            except copias_fora.LugarInvalido as e:
                return _recusa_do_backup(e.codigo)
            except asyncio.TimeoutError:
                return _recusa_do_backup("demorou", 504)
    if not mudancas:
        raise HTTPException(status_code=400, detail="Nada a mudar.")
    await asyncio.to_thread(functools.partial(copias_fora.mudar, dados, **mudancas))
    # O que estiver indo para o lugar de antes (ou com as escolhas de antes) para.
    _segundo_lugar.update(parar=_espelhando(), pedida=True)
    _acordar_o_backup()
    return await _backup_para_a_tela()


@app.get("/api/backup/lugares")
async def sugerir_lugares(request: Request):
    """Onde guardar (as nuvens e os outros discos deste computador) e quanto os
    projetos ocupariam. Sob demanda: medir abre o metadata de cada projeto."""
    await _so_o_dono(request)
    agora = datetime.now(timezone.utc)
    guardado = _tamanho_do_espelho
    if guardado["quando"] is None or agora - guardado["quando"] > VALIDADE_DO_TAMANHO_DOS_PROJETOS:
        guardado["valor"] = await asyncio.to_thread(copias_fora.medir, OUTPUT_DIR, UPLOAD_DIR)
        guardado["quando"] = agora
    lugares = []
    if not _escolhe_a_pasta_pelo_atalho():
        # Uma unidade de rede desligada: sem as sugestoes, resta escrever a pasta.
        with contextlib.suppress(asyncio.TimeoutError):
            lugares = await asyncio.wait_for(
                asyncio.to_thread(copias_fora.lugares, db.data_dir()), 20)
    return {"lugares": lugares, "espelho": guardado["valor"]}


@app.get("/api/backup/fora")
async def ver_o_segundo_lugar(request: Request):
    """As instalacoes e as copias que ha no segundo lugar -- a de antes de formatar
    o computador, a do notebook."""
    await _so_o_dono(request)
    dados = db.data_dir()
    lugar = copias_fora.onde(dados)
    situacao = await _situacao_do_lugar(lugar["raiz"])
    if situacao != "ok":
        return {"situacao": situacao, "instalacoes": []}
    achadas = await asyncio.to_thread(
        copias_fora.instalacoes, lugar["raiz"], copias.instalacao(dados), copias.daqui(dados))
    return {"situacao": situacao, "instalacoes": achadas}


# Voltar .............................................................................

def _varrer_recebidas(idade_s: float) -> None:
    """As copias enviadas pelo navegador que ninguem usou."""
    pasta = os.path.join(copias.pasta_das_copias(db.data_dir()), copias.RECEBIDAS)
    try:
        nomes = os.listdir(pasta)
    except OSError:
        return
    for nome in nomes:
        caminho = os.path.join(pasta, nome)
        with contextlib.suppress(OSError):
            if time.time() - os.path.getmtime(caminho) > idade_s:
                os.remove(caminho)


_RECEBIDA = re.compile(r"^[0-9a-f]{32}\.zip$")


def _caminho_da_copia(corpo: dict) -> str:
    """O arquivo que o pedido aponta: `{"origem": "daqui" | "fora" | "recebida",
    "nome", "instalacao"}`. Levanta `CopiaInvalida`. So nomes que nos gravamos: o
    pedido vem do site, e um caminho livre leria qualquer arquivo."""
    nome, origem = corpo.get("nome"), corpo.get("origem") or "daqui"
    pasta = copias.pasta_das_copias(db.data_dir())
    caminho = None
    if isinstance(nome, str):
        if origem == "daqui" and copias.ler_nome(nome):
            caminho = os.path.join(pasta, nome)
        elif origem == "recebida" and _RECEBIDA.fullmatch(nome):
            caminho = os.path.join(pasta, copias.RECEBIDAS, nome)
        elif origem == "fora":
            raiz = copias_fora.onde(db.data_dir())["raiz"]
            caminho = raiz and copias_fora.copia_de_la(raiz, corpo.get("instalacao"), nome)
    if not caminho or not os.path.isfile(caminho):
        raise copias.CopiaInvalida("nao_achei")
    return caminho


def _por_que_nao_volta() -> Optional[str]:
    """O que impede uma copia de voltar agora, ou None."""
    if _voltando_uma_copia():
        return "voltando"
    if _banco_em_disco() is None:
        return "banco_externo"
    if _jobs_ativos():
        return "jobs"
    if publish_queue.EM_VOO:
        return "postando"
    if _TRAVA_DA_AUTOMACAO.locked():
        return "automacao"
    if _reinicio_pedido or _TRAVA_DA_ATUALIZACAO.locked():
        return "atualizando"
    return None


def _contar_o_de_agora() -> Optional[dict]:
    """O que ha hoje, para a pessoa comparar com a copia. None se nao da para ler."""
    banco = _banco_em_disco()
    try:
        return copias.contar(banco) if banco and os.path.exists(banco) else None
    except Exception:  # noqa: BLE001 -- banco com defeito e um motivo de voltar
        return None


async def _resumo_da_copia(corpo: dict) -> dict:
    """Levanta `CopiaInvalida`."""
    caminho = await asyncio.to_thread(_caminho_da_copia, corpo)
    resumo = await asyncio.to_thread(functools.partial(
        copias.conferir, caminho, versao_atual=_MOTOR.get("versao"),
        banco_em=copias.pasta_das_copias(db.data_dir())))
    return {"copia": resumo, "agora": await asyncio.to_thread(_contar_o_de_agora),
            "de_outra": copias.e_de_outra(db.data_dir(), resumo.get("instalacao")),
            "impedimento": _por_que_nao_volta()}


@app.post("/api/backup/conferir")
async def conferir_copia(request: Request):
    """Abre a copia inteira, confere cada byte e o banco, e diz o que ha nela.
    Nada muda."""
    corpo = await _corpo_json(request)
    await _so_o_dono(request)
    try:
        return await _resumo_da_copia(corpo)
    except copias.CopiaInvalida as e:
        return _recusa_do_backup(e.codigo)


#: Nenhum dos tres passa por pedido "simples": de outra pagina, exigem o preflight
#: que so o painel tem (a razao do `_exigir_json`).
_TIPOS_DE_ZIP = ("application/zip", "application/x-zip-compressed", "application/octet-stream")


@app.post("/api/backup/enviar")
async def enviar_copia(request: Request):
    """O arquivo de uma copia, escolhido no navegador: o corpo do pedido e o ZIP."""
    tipo = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
    if tipo not in _TIPOS_DE_ZIP:
        raise HTTPException(status_code=415, detail="Mande o arquivo .zip da cópia.")
    await _so_o_dono(request)
    pasta = os.path.join(copias.pasta_das_copias(db.data_dir()), copias.RECEBIDAS)
    nome = f"{uuid.uuid4().hex}.zip"
    parte = os.path.join(pasta, nome + ".parte")
    try:
        os.makedirs(pasta, exist_ok=True)
        await asyncio.to_thread(_varrer_recebidas, 3600)
        recebido = 0
        with copias._abrir_privado(parte) as f:
            async for pedaco in request.stream():
                recebido += len(pedaco)
                if recebido > copias.MAXIMO_RECEBIDO:
                    raise copias.CopiaInvalida("grande_demais")
                f.write(pedaco)
        os.replace(parte, os.path.join(pasta, nome))
        resumo = await _resumo_da_copia({"origem": "recebida", "nome": nome})
        return {"nome": nome, **resumo}
    except copias.CopiaInvalida as e:
        copias._apagar(os.path.join(pasta, nome))
        return _recusa_do_backup(e.codigo)
    except OSError as e:
        print(f"⚠️  Backup: a copia enviada nao foi gravada ({type(e).__name__}: {e}).")
        return _recusa_do_backup("sem_espaco" if copias._sem_espaco(e) else "gravar", 507)
    finally:
        copias._apagar(parte)


def _preparar_a_volta(corpo: dict) -> dict:
    """O que ha agora vira uma copia (`antes`), e a escolhida fica pronta para o
    boot. Sincrono. Levanta `CopiaFalhou` ou `CopiaInvalida`."""
    dados, banco, versao = db.data_dir(), _banco_em_disco(), _MOTOR.get("versao")
    caminho = _caminho_da_copia(corpo)
    # Antes de guardar: tres arquivos errados seguidos trocariam pelas copias
    # iguais de hoje as que alguem guardou antes de voltar outra vez.
    copias.conferir(caminho, versao_atual=versao)
    antes = copias.guardar_o_de_agora(dados, banco, **_opcoes_da_copia())
    pedido = copias.preparar(dados, banco, caminho, versao_atual=versao, antes=antes["nome"],
                             acertar=db_acerto.atualizar_arquivo)
    copias.podar(copias.pasta_das_copias(dados))
    return pedido


#: Um reinicio leva poucos segundos. Se o processo ainda esta aqui depois disto, o
#: sinal nao pegou, e quem resolve e a pessoa.
PRAZO_DO_REINICIO_S = 90


def _encerrar_o_processo() -> None:
    os._exit(0)


def _o_reinicio_nao_veio() -> None:
    if _volta_do_backup["etapa"] == "reiniciando":
        print("⚠️  Backup: o reinicio nao aconteceu; feche e abra o motor.", flush=True)
        _volta_do_backup["etapa"] = "esperando"


def _reiniciar_para_a_copia() -> str:
    """Reinicia o motor, que troca o banco ao subir. Devolve a etapa seguinte:
    `reiniciando`, ou `esperando` quando so a pessoa sabe fechar e abrir."""
    origem, laco = _MOTOR.get("origem"), asyncio.get_running_loop()
    if origem == "docker" and atualizar_motor.subiu_pelo_compose():
        _reiniciar_o_container("Uma copia de seguranca vai voltar: reiniciando.")
        laco.call_later(PRAZO_DO_REINICIO_S, _o_reinicio_nao_veio)
        return "reiniciando"
    if origem == "ajudante" and os.environ.get("CORTES_PEDIDO_DE_ATUALIZACAO"):
        # A bandeja ve o motor parado e o abre de novo em segundos.
        print("🔄 Uma copia de seguranca vai voltar: reiniciando.", flush=True)
        laco.call_later(1.5, _encerrar_o_processo)
        laco.call_later(PRAZO_DO_REINICIO_S, _o_reinicio_nao_veio)
        return "reiniciando"
    print("🔄 Uma copia de seguranca esta pronta para voltar: feche e abra o motor.",
          flush=True)
    return "esperando"


@app.post("/api/backup/restaurar")
async def restaurar_copia(request: Request):
    """Volta para uma copia. O que ha agora e guardado antes, e o motor reinicia: a
    troca e no boot (`copias.aplicar_pendente`). Dali ate a pessoa conferir a lista,
    nada e postado."""
    corpo = await _corpo_json(request)
    await _so_o_dono(request)
    impedimento = _por_que_nao_volta()
    if impedimento:
        return _recusa_do_backup(impedimento, 409)
    # Daqui ate o reinicio o middleware recusa o que mudaria o banco.
    _volta_do_backup.update(etapa="guardando", copia=None)
    codigo, status = None, 422
    try:
        pedido = await asyncio.to_thread(_preparar_a_volta, corpo)
        if publish_queue.EM_VOO:        # comecou entre a pergunta e a pausa
            codigo, status = "postando", 409
    except copias.CopiaInvalida as e:
        codigo = e.codigo
    except copias.CopiaFalhou as e:
        print(f"⚠️  Backup: a volta nao foi preparada ({e}).")
        codigo, status = e.codigo, 507 if e.codigo == "sem_espaco" else 500
    except BaseException:
        await _desistir_da_volta()
        raise
    if codigo:
        await _desistir_da_volta()
        return _recusa_do_backup(codigo, status)
    _volta_do_backup.update(etapa=_reiniciar_para_a_copia(), copia=pedido["copia"])
    return JSONResponse(status_code=202, content={"voltando": _volta_do_backup})


async def _desistir_da_volta() -> None:
    try:
        await asyncio.to_thread(copias.desistir, db.data_dir())
    finally:
        _volta_do_backup.update(etapa=None, copia=None)


@app.post("/api/backup/desistir")
async def desistir_da_volta(request: Request):
    """So enquanto a pessoa ainda nao fechou o programa: ate ali nada foi trocado."""
    _exigir_json(request)
    await _so_o_dono(request)
    if _volta_do_backup["etapa"] not in (None, "esperando"):
        return _recusa_do_backup("voltando", 409)
    await _desistir_da_volta()
    return await _backup_para_a_tela()


# A conferencia ......................................................................

async def _conferencia_para_a_tela() -> Optional[dict]:
    """O que a copia que voltou nao sabe: os posts da agenda dela cuja hora ja
    passou, os que perderam o video e os projetos que ficaram fora da agenda."""
    dados = db.data_dir()
    conferencia = copias.conferencia(dados)
    if conferencia is None:
        return None
    agenda = await publish_queue.agenda_inteira()
    na_agenda = {l["id"] for l in agenda}
    # O que a pessoa ja resolveu por outra tela (publicou a mao, tirou da agenda).
    sumiram = [p["id"] for p in conferencia["pendentes"] if p["id"] not in na_agenda]
    if sumiram:
        conferencia = copias.resolver(dados, sumiram) or conferencia
    pendentes = {p["id"] for p in conferencia["pendentes"]}

    def linha(l: dict) -> dict:
        job = jobs.get(l["job_id"])
        titulo = l["titulo"]
        if not titulo and job:
            titulo = _resumo_do_job(l["job_id"], job).get("title")
        return {"id": l["id"], "quando": l["quando"].isoformat(), "plataforma": l["plataforma"],
                "handle": l["handle"], "titulo": titulo, "corte": l["corte"],
                "job_id": l["job_id"], "tem_video": _clip_em_memoria(job, l["corte"]) is not None}

    linhas = [linha(l) for l in agenda]
    futuros = [l for l in linhas if l["id"] not in pendentes]
    return {
        "desde": conferencia.get("desde"), "copia": conferencia.get("copia") or {},
        "antes": conferencia.get("antes"), "levadas": conferencia.get("levadas") or 0,
        "leu_o_de_agora": bool(conferencia.get("leu_o_de_agora")),
        "de_outra": bool(conferencia.get("de_outra")),
        "pendentes": [l for l in linhas if l["id"] in pendentes],
        "agenda": {"total": len(futuros), "primeira": futuros[0]["quando"] if futuros else None,
                   "sem_video": [l for l in futuros if not l["tem_video"]]},
        "projetos_de_depois": [
            {"id": i, "titulo": _resumo_do_job(i, jobs[i]).get("title")}
            for i in conferencia.get("projetos") or [] if i in jobs],
    }


@app.get("/api/backup/conferencia")
async def ver_conferencia(request: Request):
    await _so_o_dono(request)
    try:
        return {"conferencia": await _conferencia_para_a_tela()}
    except Exception as e:
        raise _erro_da_fila(e)


async def _soltar_a_automacao() -> None:
    """O fim dos videos que a automacao cortou depois da copia: a agenda que os
    cortes deles ganharam nao voltou, e e refeita agora -- todos antes de a receita
    cortar outro (`copias_fatos._levar_a_automacao`)."""
    async with _TRAVA_DA_AUTOMACAO:
        for item in await automacao.todos_em_andamento():
            ficha = db.usar_tenant(item["tenant_id"])
            try:
                candidato = await automacao.candidato(item["id"])
                if candidato is not None:
                    await _conferir_em_andamento(candidato)
            except Exception as e:  # noqa: BLE001 -- um nao para os outros
                print(f"⚠️  Backup: o video {item['id']} da automacao nao foi retomado ({e}).")
            finally:
                db.restaurar_tenant(ficha)


@app.post("/api/backup/conferencia")
async def responder_conferencia(request: Request):
    """`sairam` (foi ao ar), `nao_sairam` (volta para a agenda) e `tirar` (sai dela):
    listas de ids. `terminar` solta os posts e a automacao, com a lista vazia."""
    corpo = await _corpo_json(request)
    await _so_o_dono(request)
    dados = db.data_dir()
    conferencia = copias.conferencia(dados)
    if conferencia is None:
        return _recusa_do_backup("sem_conferencia", 409)

    def pedidos(campo: str) -> set:
        valor = corpo.get(campo)
        return {i for i in valor if isinstance(i, str)} if isinstance(valor, list) else set()

    pendentes = {p["id"] for p in conferencia["pendentes"]}
    sairam, tirar = pedidos("sairam") & pendentes, pedidos("tirar")
    try:
        resolvidos = pedidos("nao_sairam") & pendentes
        for post in await publish_queue.agenda_inteira():
            if post["id"] not in sairam | tirar:
                continue
            ficha = db.usar_tenant(post["tenant_id"])
            try:
                if post["id"] in sairam:
                    await publish_queue.marcar_publicado(post["id"], quando=post["quando"])
                else:
                    await publish_queue.cancelar(post["id"])
                resolvidos.add(post["id"])
            finally:
                db.restaurar_tenant(ficha)
        if resolvidos:
            copias.resolver(dados, resolvidos)
        if corpo.get("terminar"):
            na_tela = await _conferencia_para_a_tela()      # tira os ja resolvidos
            if na_tela and na_tela["pendentes"]:
                return _recusa_do_backup("faltam", 409, faltam=len(na_tela["pendentes"]))
            if not copias.terminar_conferencia(dados):
                return _recusa_do_backup("gravar", 500)
            print("▶️  Backup: conferencia terminada; os posts e a automacao voltaram.")
            _acordar_o_backup()
            await _soltar_a_automacao()
        return {"conferencia": await _conferencia_para_a_tela()}
    except Exception as e:
        raise _erro_da_fila(e)


# Trazer os projetos .................................................................

def _trazendo_para_a_tela() -> Optional[dict]:
    tarefa = _trazendo["tarefa"]
    if tarefa is None and _trazendo["resultado"] is None:
        return None
    return {"rodando": tarefa is not None, "feitos": _trazendo["feitos"],
            "total": _trazendo["total"], "instalacao": _trazendo["instalacao"],
            "resultado": _trazendo["resultado"]}


async def _trazer_projetos(raiz: str, instalacao: str, ids: list) -> None:
    try:
        feito = await asyncio.to_thread(functools.partial(
            copias_fora.trazer, db.data_dir(), OUTPUT_DIR, UPLOAD_DIR, raiz, instalacao, ids,
            parar=lambda: _draining or _voltando_uma_copia(),
            avancar=lambda feitos, total: _trazendo.update(feitos=feitos, total=total)))
        if feito["trazidos"]:
            trazidos = set(feito["trazidos"])
            await _registrar_projetos_que_faltam(trazidos)
            await _acertar_os_canais(trazidos)
        print(f"📥 Backup: {len(feito['trazidos'])} projeto(s) voltaram do segundo lugar.")
        _trazendo["resultado"] = {"situacao": feito["situacao"],
                                  **{c: len(feito[c]) for c in ("trazidos", "ja_estavam",
                                                                "faltaram")}}
    except Exception as e:  # noqa: BLE001
        print(f"⚠️  Backup: trazer os projetos parou ({type(e).__name__}: {e}).")
        _trazendo["resultado"] = {"situacao": "erro", "trazidos": 0, "ja_estavam": 0,
                                  "faltaram": len(ids)}
    finally:
        _trazendo["tarefa"] = None


@app.get("/api/backup/projetos")
async def ver_projetos_de_la(request: Request, instalacao: Optional[str] = None):
    """Os projetos que o segundo lugar guarda, e quais ja estao aqui."""
    await _so_o_dono(request)
    dados = db.data_dir()
    lugar = copias_fora.onde(dados)
    situacao = await _situacao_do_lugar(lugar["raiz"])
    instalacao = instalacao or copias.instalacao(dados)
    if situacao != "ok" or not copias.instalacao_valida(instalacao):
        return {"situacao": situacao, "projetos": [], "trazendo": _trazendo_para_a_tela()}
    de_la = await asyncio.to_thread(copias_fora.projetos_de_la, lugar["raiz"], instalacao)
    return {"situacao": situacao, "trazendo": _trazendo_para_a_tela(), "projetos": [
        {**p, "aqui": os.path.isdir(os.path.join(OUTPUT_DIR, p["id"]))} for p in de_la]}


@app.post("/api/backup/projetos")
async def trazer_projetos(request: Request):
    """Traz os projetos de `ids` -- ou, sem a lista, todos os que faltam aqui."""
    corpo = await _corpo_json(request)
    await _so_o_dono(request)
    dados = db.data_dir()
    raiz = copias_fora.onde(dados)["raiz"]
    situacao = await _situacao_do_lugar(raiz)
    if situacao != "ok":
        return _recusa_do_backup(situacao, 409)
    instalacao = corpo.get("instalacao") or copias.instalacao(dados)
    if not copias.instalacao_valida(instalacao):
        return _recusa_do_backup("nao_achei")
    ids = corpo.get("ids")
    if not isinstance(ids, list):
        de_la = await asyncio.to_thread(copias_fora.projetos_de_la, raiz, instalacao)
        ids = [p["id"] for p in de_la if not os.path.isdir(os.path.join(OUTPUT_DIR, p["id"]))]
    if _trazendo["tarefa"] is not None:     # depois das esperas: dois cliques juntos
        return _recusa_do_backup("trazendo", 409)
    _trazendo.update(instalacao=instalacao, feitos=0, total=len(ids), resultado=None,
                     tarefa=asyncio.create_task(_trazer_projetos(
                         raiz, instalacao, [i for i in ids if isinstance(i, str)])))
    return JSONResponse(status_code=202, content={"trazendo": _trazendo_para_a_tela()})


# --- Automacao por canal (Fase 7, etapa 7.5) --------------------------------
# "O canal infantil, com o PC ligado e ninguem mexendo, acha um video com
# licenca, corta, espera a aprovacao (ou nao, se o canal estiver assim) e posta
# nos horarios dele, com o credito na descricao." As regras de cada peca moram
# em `receitas.py` (os documentos), `busca_cc.py` (achar o video e conferir a
# licenca), `licencas.py` (a chave, a origem e o credito) e `automacao.py` (o
# banco: a receita, a caixa de entrada, o estoque e a caixa de aprovacao).
# Aqui esta o laco, que e a parte que precisa da fila de jobs.

#: De quanto em quanto tempo o laco olha as receitas. Cinco minutos: o que a
#: receita espera (o job terminar, a janela do dia, a busca de seis em seis
#: horas) e de minutos para cima.
INTERVALO_DA_AUTOMACAO = int(os.environ.get("AUTOMACAO_TICK_SECONDS", "300"))
#: A primeira volta espera o boot assentar (o seed, o resume dos jobs).
ATRASO_INICIAL_DA_AUTOMACAO = int(os.environ.get("AUTOMACAO_FIRST_TICK_SECONDS", "90"))
BUSCA_CC_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "busca_cc.py")
#: Uma busca pelo yt-dlp abre ate dez paginas de video; cinco minutos e folga.
PRAZO_DA_BUSCA_S = 300
#: Uma volta de cada vez: o "verificar agora" do painel e o laco nao cortam o
#: mesmo candidato duas vezes.
_TRAVA_DA_AUTOMACAO = asyncio.Lock()


async def _para_criancas(job_id: str, account_id: Optional[str] = None) -> bool:
    """Se o envio e "feito para criancas" (COPPA): o canal do PROJETO ou o
    canal da CONTA de destino e infantil. Levanta se o banco nao responde: na
    duvida, o envio nao sai marcado errado.

    Os dois costumam ser o mesmo canal. Quando nao sao -- um projeto sem canal
    publicado na conta do canal infantil --, marcar a mais custa pouco (o
    YouTube desliga os comentarios daquele video) e marcar a menos e o erro que
    a lei americana pune. So o canal do projeto erraria para o lado caro.
    """
    candidatos = [_canal_do_disco(os.path.join(OUTPUT_DIR, job_id))]
    if account_id:
        candidatos.append(await canais.canal_da_conta(account_id))
    for canal_id in dict.fromkeys(c for c in candidatos if c):
        dados = await canais.obter(canal_id)
        if dados and dados["ajustes"]["criancas"]["valor"]:
            return True
    return False


async def _meta_para_publicar(job_id: str, meta: publishers.PostMeta,
                              account_id: Optional[str] = None) -> publishers.PostMeta:
    """O texto do post com o que o canal manda: o "feito para criancas" (7.5).
    O credito da licenca ja vem da pasta (`_itens_do_job`)."""
    import dataclasses
    return dataclasses.replace(meta, made_for_kids=await _para_criancas(job_id, account_id))


async def _token_interno(tenant_id: str) -> Optional[str]:
    """Um token curto do dono do tenant, para a automacao chamar o proprio
    motor como o painel chama. So existe dentro deste processo (a chamada e por
    `ASGITransport`, nunca pela rede) e vale 5 minutos."""
    if not await _auth_ativa():
        return None
    async with db.tenant(tenant_id) as t:
        usuarios = await t.all(db_models.User, db_models.User.password_hash.is_not(None))
    if not usuarios:
        return None
    dono = next((u for u in usuarios if u.role == "owner"), usuarios[0])
    return auth.gerar_token(dono.id, tenant_id, dono.token_version, ttl=300)


async def _chamar_o_motor(metodo: str, caminho: str, tenant_id: str, **kw):
    """A automacao usa o motor pela mesma porta do painel: o `/api/process`
    inteiro (o probe de qualidade, a fonte curta demais, o tenant, o canal, o
    manifesto de resume) vale para o video que ela manda cortar. Mesmo desenho
    do servidor MCP -- e o que impede a automacao de divergir do que a tela faz.
    """
    import httpx as _httpx

    cabecalhos = {"user-agent": "virtu-clips-automacao"}
    token = await _token_interno(tenant_id)
    if token:
        cabecalhos["authorization"] = f"Bearer {token}"
    db.usar_tenant(tenant_id)
    transporte = _httpx.ASGITransport(app=app)
    async with _httpx.AsyncClient(transport=transporte, base_url="http://motor.local",
                                  timeout=None) as cliente:
        return await cliente.request(metodo, caminho, headers=cabecalhos, **kw)


def _vaga_de_upload(caminho: str, nome: str) -> str:
    """Um arquivo da pasta do canal vira uma vaga de upload pronta, como a que
    o `PUT /api/uploads` deixa -- sem passar os bytes pela rede de dentro do
    processo. O original fica na pasta: e da pessoa."""
    upload_id = str(uuid.uuid4())
    seguro = os.path.basename(nome) or "video.mp4"
    destino = os.path.join(UPLOAD_DIR, f"pending_{upload_id}_{seguro}")
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    try:
        os.link(caminho, destino)
    except OSError:
        shutil.copyfile(caminho, destino)
    pending_uploads[upload_id] = {
        "user_id": None, "filename": seguro, "path": destino,
        "created": time.time(), "bytes": os.path.getsize(destino), "complete": True,
    }
    return upload_id


def _pedido_de_corte(spec: dict, canal_id: str, origem: dict) -> dict:
    """O corpo do `/api/process` que a receita manda: como editar vem dela."""
    edicao = spec["edicao"]
    corpo = {
        # A confirmacao de direitos e a da receita: a busca so traz licenca
        # livre CONFERIDA, e links, live e pasta so ligam com a confirmacao de
        # quem usa (`receitas.pronta`).
        "acknowledged": True,
        "channel_id": canal_id,
        "target_clips": edicao["cortes_por_video"],
        "clip_min_seconds": edicao["duracao_min"],
        "clip_max_seconds": edicao["duracao_max"],
        "layouts": [edicao["layout"]],
        "auto_hook": bool(edicao["gancho"]),
        "captions": bool(edicao["legenda"]),
        "origem": origem,
    }
    if edicao.get("template_id"):
        corpo["template_id"] = edicao["template_id"]
    if edicao.get("remover_silencios"):
        corpo["remover_silencios"] = True
    if edicao.get("emojis"):
        corpo["emojis"] = True
    return corpo


def _origem_do_candidato(c, tipo: str) -> dict:
    declarada = c.license in ("autorizada", "propria")
    return {
        "url": c.url if tipo != "pasta" else None,
        "key": c.key, "title": c.title, "author": c.author, "author_url": c.author_url,
        "license": c.license, "license_text": c.license_text,
        "published_at": c.published_at.isoformat() if c.published_at else None,
        "declared_by": "pessoa" if declarada else "plataforma",
        "found_by": tipo,
    }


async def _mandar_cortar(receita, spec: dict, canal: dict, candidato) -> str:
    """Cria o job do candidato. Devolve a frase do que aconteceu."""
    tipo = spec["fonte"]["tipo"]
    corpo = _pedido_de_corte(spec, canal["id"], _origem_do_candidato(candidato, tipo))
    if tipo == "pasta":
        caminho = automacao.caminho_do_arquivo(
            (receita.state_json or {}).get("pasta"), candidato.url)
        if not caminho:
            await automacao.marcar_candidato(candidato.id, "falhou",
                                             motivo="o arquivo saiu da pasta")
            return "o arquivo saiu da pasta antes de ser cortado"
        corpo["upload_id"] = _vaga_de_upload(caminho, candidato.url)
    else:
        corpo["url"] = candidato.url
    resposta = await _chamar_o_motor("POST", "/api/process", receita.tenant_id, json=corpo)
    try:
        dados = resposta.json()
    except ValueError:
        dados = {}
    if resposta.status_code == 200 and dados.get("job_id"):
        await automacao.marcar_candidato(candidato.id, "processando", job_id=dados["job_id"])
        print(f"🤖 Automacao ({canal['name']}): cortando {candidato.title or candidato.url} "
              f"-> projeto {dados['job_id']}")
        return f"cortando {candidato.title or 'o próximo vídeo'}"
    if dados.get("needs_confirmation"):
        altura = (dados.get("quality_check") or {}).get("max_height")
        await automacao.marcar_candidato(
            candidato.id, "recusado",
            motivo=f"o vídeo só existe em {altura}p; a receita não corta abaixo de "
                   f"{QUALITY_GATE_MIN_HEIGHT}p")
        return "o próximo vídeo tinha qualidade baixa e ficou de fora"
    detalhe = dados.get("detail") if isinstance(dados.get("detail"), str) else f"HTTP {resposta.status_code}"
    await automacao.marcar_candidato(candidato.id, "falhou", motivo=detalhe)
    return f"o motor recusou o vídeo: {detalhe}"


async def _contas_do_canal(canal_id: str) -> list:
    async with db.tenant() as t:
        ligadas = {l.account_id for l in await t.all(
            db_models.ChannelAccount, db_models.ChannelAccount.channel_id == canal_id)}
        contas = [c for c in await t.all(db_models.Account) if c.id in ligadas]
    return sorted(contas, key=lambda c: (_ORDEM_DAS_PLATAFORMAS.get(c.platform, 9),
                                         c.handle.lower()))


async def _cortes_do_job(job_id: str) -> list:
    """As linhas de `clips` do job, da maior nota para a menor."""
    async with db.tenant() as t:
        cortes = await t.all(db_models.Clip, db_models.Clip.job_id == job_id)
    return sorted(cortes, key=lambda c: (-(c.score or 0),
                                         int((c.rubric_json or {}).get("clip_index") or 0)))


async def _agendar_cortes_no_canal(canal_id: str, job_id: str, indices: list) -> dict:
    """Os cortes vao para a agenda do canal, um galho por conta."""
    contas = await _contas_do_canal(canal_id)
    if not contas:
        return {"agendados": 0, "falhas": [],
                "aviso": "o canal não tem conta ligada; os cortes ficaram no projeto"}
    itens = {i.clip.index: i for i in _itens_do_job(job_id)}
    escolhidos = [itens[i] for i in indices if i in itens]
    if not escolhidos:
        return {"agendados": 0, "falhas": [], "aviso": "os arquivos dos cortes não estão na pasta"}
    resultados, _ = await _agendar_itens(job_id, escolhidos, contas)
    return {"agendados": sum(1 for r in resultados if r.get("ok")),
            "falhas": [r.get("detail") for r in resultados if not r.get("ok")],
            "aviso": None}


async def _serie_depois_do_job(job_id: str) -> None:
    """A serie que pediu "agendar quando ficar pronta" (7.6) vai para a agenda
    do canal quando o job termina: todas as partes, na ordem, um galho por
    conta, nas janelas do canal.

    E a escolha de quem pediu, entao nao passa pela caixa de aprovacao -- o
    que se agenda a mao ja e a aprovacao (7.5). Uma vez so: o documento da
    serie ganha `agendada_em`, e um job retomado nao agenda de novo. Nunca
    levanta.
    """
    try:
        pasta = os.path.join(OUTPUT_DIR, job_id)
        spec = series.ler_spec(pasta)
        job = jobs.get(job_id) or {}
        if not spec or not spec.get("agendar") or spec.get("agendada_em") \
                or job.get("status") != "completed":
            return
        canal_id = job.get("channel_id") or _canal_do_disco(pasta)
        if not canal_id:
            return
        indices = [i.clip.index for i in _itens_do_job(job_id)]
        feito = await _agendar_cortes_no_canal(canal_id, job_id, indices)
        spec["agendada_em"] = datetime.now(timezone.utc).isoformat()
        spec["agendamento"] = {"agendados": feito["agendados"], "aviso": feito["aviso"],
                               "falhas": [f for f in feito["falhas"] if f][:10]}
        series.gravar_spec(pasta, spec)
        print(f"🧩 Serie {job_id}: " + (feito["aviso"] or
              f"{feito['agendados']} post(s) na agenda do canal, na ordem das partes"))
    except Exception as e:
        print(f"⚠️  Serie {job_id}: nao consegui agendar ({e})")


async def _automacao_depois_do_job(job_id: str) -> None:
    """O fim de um job da automacao: os cortes vao para a caixa de aprovacao
    (canal que pede) ou direto para a agenda do canal.

    Chamado no fim de todo job (`run_job_wrapper`) e pelo laco, que reconcilia
    o job que terminou com o motor fora do ar. Idempotente: a aprovacao e unica
    por corte e a publicacao, por corte e conta. Nunca levanta.
    """
    try:
        candidato = await automacao.candidato_do_job(job_id)
        if candidato is None or candidato.status != "processando":
            return
        job = jobs.get(job_id) or _job_view_from_disk(job_id) or {}
        status = job.get("status")
        if status in ("queued", "processing"):
            return
        receita = await automacao.receita_por_id(candidato.recipe_id)
        if receita is None:
            return
        if status != "completed":
            motivo = _job_error_text(job.get("logs") or []) or (
                "o corte foi cancelado" if status == "cancelled" else "o corte falhou")
            await automacao.marcar_candidato(candidato.id, "falhou", motivo=motivo)
            await automacao.anotar(receita.id, situacao=f"o último corte falhou: {motivo[:200]}")
            if status != "cancelled":
                # Cancelado e escolha de quem cancelou; falhar, nao.
                _aviso_da_automacao(
                    await _canal_ou_nada(receita.channel_id), receita.channel_id, "corte",
                    f"o corte de {_nome_do_corte(candidato.title, 60)} falhou "
                    f"({_motivo_curto(motivo, 120)}); a receita segue com o próximo vídeo",
                    receita_id=receita.id)
            return
        canal = await canais.obter(receita.channel_id)
        spec = receitas.normalizar(receita.spec_json)
        cortes = (await _cortes_do_job(job_id))[:spec["edicao"]["cortes_por_video"]]
        if not cortes:
            await automacao.marcar_candidato(candidato.id, "processado",
                                             motivo="o vídeo não rendeu corte")
            await automacao.anotar(receita.id, situacao="o último vídeo não rendeu corte")
            return
        if canal and canal["requires_approval"]:
            novas = await automacao.criar_aprovacoes(canal["id"], [c.id for c in cortes])
            situacao = f"{novas} corte(s) esperando a sua aprovação"
            _aviso_de_aprovacao(canal, canal["id"], novas, candidato.title)
        else:
            indices = [int((c.rubric_json or {}).get("clip_index") or 0) for c in cortes]
            feito = await _agendar_cortes_no_canal(receita.channel_id, job_id, indices)
            situacao = feito["aviso"] or f"{feito['agendados']} post(s) na agenda do canal"
        await automacao.marcar_candidato(candidato.id, "processado", motivo=situacao)
        await automacao.anotar(receita.id, situacao=situacao,
                               ultimo_video={"titulo": candidato.title, "job_id": job_id,
                                             "quando": datetime.now(timezone.utc).isoformat()})
        print(f"🤖 Automacao: projeto {job_id} pronto -- {situacao}")
    except Exception as e:
        print(f"⚠️  Automacao: o fim do projeto {job_id} nao foi tratado ({e})")


def _rodar_busca_cc(pedido: dict) -> dict:
    """O `busca_cc.py` num subprocesso, como o probe de qualidade: o servidor
    nao importa o yt-dlp, e uma busca travada morre no prazo."""
    try:
        proc = subprocess.run([sys.executable, BUSCA_CC_SCRIPT],
                              input=json.dumps(pedido).encode("utf-8"),
                              capture_output=True, timeout=PRAZO_DA_BUSCA_S)
        return json.loads(proc.stdout.decode("utf-8", errors="replace").strip() or "{}")
    except subprocess.TimeoutExpired:
        return {"erro": f"a busca passou de {PRAZO_DA_BUSCA_S // 60} minutos"}
    except Exception as e:
        return {"erro": f"{type(e).__name__}: {e}"}


async def _busca_pela_api(spec: dict, canal: dict) -> Optional[dict]:
    """A busca pela API do YouTube, quando ha uma conta do YouTube conectada
    para MEDIR (o escopo de leitura) e busca na cota do dia. None: vai pelo
    yt-dlp."""
    import busca_cc
    import metrics_collector as _mc

    if not publishers.quota.cabe_busca():
        return None
    async with db.tenant() as t:
        contas = [c for c in await t.all(db_models.Account)
                  if c.platform == "youtube"]
    do_canal = {c["id"] for c in canal["contas"]}
    contas.sort(key=lambda c: 0 if c.id in do_canal else 1)
    segredo = next((s for s in (_mc.credencial_de_leitura(c.handle) for c in contas) if s), None)
    if segredo is None:
        return None
    laco = asyncio.get_event_loop()
    fonte = spec["fonte"]
    try:
        token = await laco.run_in_executor(None, _mc._token_de_leitura, segredo)
        achados = await laco.run_in_executor(
            None, busca_cc.buscar_pela_api, fonte["tema"], fonte["duracao"],
            canal.get("language"), token, 25, bool(canal["ajustes"]["criancas"]["valor"]))
    except Exception as e:
        print(f"⚠️  Busca pela API do YouTube falhou ({e}); vai pelo yt-dlp.")
        return None
    candidatos, recusados = [], []
    for achado in achados:
        motivo = busca_cc.serve_para_a_busca(achado, fonte["duracao"])
        (recusados.append({**achado, "motivo": motivo}) if motivo else candidatos.append(achado))
    return {"candidatos": candidatos, "recusados": recusados, "avisos": [], "via": "api"}


async def _buscar(receita, spec: dict, canal: dict) -> dict:
    """Busca videos novos para a receita e grava na caixa de entrada."""
    tipo = spec["fonte"]["tipo"]
    laco = asyncio.get_event_loop()
    vistos = sorted(await automacao.chaves_conhecidas(receita.id))
    resultado = None
    if tipo == "busca":
        resultado = await _busca_pela_api(spec, canal)
        if resultado is None:
            resultado = await laco.run_in_executor(None, _rodar_busca_cc, {
                "acao": "busca", "tema": spec["fonte"]["tema"],
                "duracao": spec["fonte"]["duracao"], "vistos": vistos})
            resultado["via"] = "yt-dlp"
    elif tipo == "links":
        resultado = await laco.run_in_executor(None, _rodar_busca_cc, {
            "acao": "links", "links": spec["fonte"]["links"], "vistos": vistos})
        resultado["via"] = "yt-dlp"
    else:
        return {"novos": 0, "via": None, "erro": None}
    agora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if resultado.get("erro"):
        await automacao.anotar(receita.id, ultima_busca=agora, erro_da_busca=resultado["erro"])
        return {"novos": 0, "via": resultado.get("via"), "erro": resultado["erro"]}
    novos = await automacao.acrescentar_candidatos(
        receita.id, resultado.get("candidatos") or [], resultado.get("recusados") or [])
    await automacao.anotar(receita.id, ultima_busca=agora, erro_da_busca=None,
                           via_da_busca=resultado.get("via"), achados_na_busca=novos,
                           recusados_na_busca=len(resultado.get("recusados") or []))
    return {"novos": novos, "via": resultado.get("via"), "erro": None,
            "recusados": len(resultado.get("recusados") or []),
            "avisos": (resultado.get("avisos") or [])[:5]}


def _pode_buscar(estado: dict, agora: datetime) -> bool:
    ultima = (estado or {}).get("ultima_busca")
    if not ultima:
        return True
    try:
        quando = datetime.fromisoformat(ultima)
    except ValueError:
        return True
    if quando.tzinfo is None:
        quando = quando.replace(tzinfo=timezone.utc)
    return agora - quando >= timedelta(hours=automacao.horas_entre_buscas())


async def _conferir_em_andamento(candidato) -> Optional[str]:
    """O candidato que esta sendo cortado: ainda esta? None quando o job ja
    acabou (e foi tratado aqui)."""
    job_id = candidato.job_id
    job = jobs.get(job_id) if job_id else None
    if job and job.get("status") in ("queued", "processing"):
        return f"cortando {candidato.title or 'um vídeo'}"
    if job_id and (job or _job_view_from_disk(job_id)):
        visto = job or _job_view_from_disk(job_id)
        if visto.get("status") in ("queued", "processing"):
            return f"cortando {candidato.title or 'um vídeo'}"
        await _automacao_depois_do_job(job_id)
        return None
    await automacao.marcar_candidato(
        candidato.id, "falhou", motivo="o projeto não terminou (apagado, ou o motor reiniciou no meio)")
    return None


async def _cortar_a_live(receita, spec: dict, canal: dict) -> str:
    """Twitch: se o canal esta no ar, um bloco da live vira um corte."""
    laco = asyncio.get_event_loop()
    endereco = spec["fonte"]["twitch"]
    resposta = await laco.run_in_executor(None, _rodar_busca_cc,
                                          {"acao": "twitch", "url": endereco})
    if resposta.get("erro"):
        return f"não consegui ver a Twitch: {resposta['erro']}"
    if not resposta.get("ao_vivo"):
        return "o canal da Twitch está fora do ar"
    agora = datetime.now(timezone.utc)
    bloco = {"key": f"twitch-live:{licencas.chave(endereco)}:{agora.strftime('%Y%m%dT%H%M')}",
             "url": endereco, "title": resposta.get("titulo") or "live",
             "author": endereco.rstrip("/").rsplit("/", 1)[-1], "author_url": endereco,
             "license": "autorizada"}
    await automacao.acrescentar_candidatos(receita.id, [bloco])
    candidato = await automacao.proximo_candidato(receita.id)
    if candidato is None:
        return "nada para cortar agora"
    return await _mandar_cortar(receita, spec, canal, candidato)


async def _ler_a_pasta(receita) -> int:
    """Os videos novos da pasta do canal viram candidatos."""
    nome = (receita.state_json or {}).get("pasta")
    arquivos = await asyncio.get_event_loop().run_in_executor(
        None, automacao.arquivos_da_pasta, nome)
    return await automacao.acrescentar_candidatos(receita.id, [
        {"key": a["chave"], "url": a["nome"], "title": os.path.splitext(a["nome"])[0],
         "license": "autorizada"} for a in arquivos])


async def _cuidar_da_receita(recipe_id: str, tenant_id: str, *,
                             agora: Optional[datetime] = None,
                             forcar_busca: bool = False) -> str:
    """Uma volta de uma receita. Devolve a frase que a tela mostra."""
    agora = agora or datetime.now(timezone.utc)
    db.usar_tenant(tenant_id)
    receita = await automacao.receita_por_id(recipe_id)
    if receita is None or not receita.active:
        return "a receita está desligada"
    if receita.kind != "ia":
        try:
            spec = receitas.normalizar(receita.spec_json)
        except receitas.ReceitaInvalida as e:
            return f"a receita está inválida: {e}"
        falta = receitas.pronta(spec)
        if falta:
            return f"a receita não pode rodar: {falta}"
    canal = await canais.obter(receita.channel_id)
    if canal is None:
        return "o canal não existe mais"
    if receita.kind == "ia":
        return await _cuidar_da_receita_ia(receita, canal, tenant_id, agora)

    atual = await automacao.em_andamento(receita.id)
    if atual is not None:
        cortando = await _conferir_em_andamento(atual)
        if cortando:
            return cortando

    agenda = canal["ajustes"]["agenda_efetiva"]
    estoque = await automacao.estoque_do_canal(canal["id"], agora)
    limite = max(1, agenda["por_dia"] * automacao.DIAS_DE_ESTOQUE)
    if estoque["total"] >= limite:
        if estoque["esperando_aprovacao"]:
            return (f"{estoque['esperando_aprovacao']} corte(s) esperando a sua "
                    "aprovação; a receita espera antes de cortar mais")
        return (f"{estoque['agendados']} post(s) na agenda: dá para "
                f"{automacao.DIAS_DE_ESTOQUE} dias, a receita espera")

    fuso = fuso_de_quem_usa.tz_do_tenant(tenant_id)
    if await automacao.cortados_hoje(receita.id, fuso, agora) >= spec["ritmo"]["videos_por_dia"]:
        return "já cortou os vídeos de hoje; volta amanhã"

    tipo = spec["fonte"]["tipo"]
    if tipo == "twitch":
        return await _cortar_a_live(receita, spec, canal)
    if tipo == "pasta":
        await _ler_a_pasta(receita)
    candidato = await automacao.proximo_candidato(receita.id)
    if candidato is None and tipo in ("busca", "links"):
        if forcar_busca or _pode_buscar(receita.state_json, agora):
            achou = await _buscar(receita, spec, canal)
            if achou.get("erro"):
                _aviso_da_automacao(canal, canal["id"], "busca",
                                    f"a busca de vídeos falhou ({_motivo_curto(achou['erro'], 140)})",
                                    receita_id=receita.id)
                return f"a busca falhou: {achou['erro']}"
            candidato = await automacao.proximo_candidato(receita.id)
        else:
            return "nenhum vídeo novo na caixa de entrada; a próxima busca é mais tarde"
    if candidato is None:
        return ("a pasta do canal está vazia" if tipo == "pasta"
                else "a busca não achou vídeo novo com licença livre")
    return await _mandar_cortar(receita, spec, canal, candidato)


async def _uma_volta_da_automacao(agora: Optional[datetime] = None) -> dict:
    """Uma volta em todas as receitas ligadas. Nunca levanta: uma receita com
    problema anota o problema e nao para as outras."""
    feito: dict = {}
    async with _TRAVA_DA_AUTOMACAO:
        try:
            ativas = await automacao.receitas_ativas()
        except Exception as e:
            print(f"⚠️  Automacao: nao consegui ler as receitas ({e})")
            return feito
        for r in ativas:
            if _voltando_uma_copia():
                break
            try:
                situacao = await _cuidar_da_receita(r["id"], r["tenant_id"], agora=agora)
            except Exception as e:
                situacao = f"erro: {type(e).__name__}: {e}"
                print(f"⚠️  Automacao: a receita {r['id']} explodiu ({e})")
                db.usar_tenant(r["tenant_id"])
                _aviso_da_automacao(await _canal_ou_nada(r.get("channel_id")),
                                    r.get("channel_id"), "erro",
                                    f"a receita parou com um erro ({_motivo_curto(e, 140)})",
                                    receita_id=r["id"], tenant_id=r["tenant_id"])
            feito[r["id"]] = situacao
            await automacao.anotar(r["id"], situacao=situacao,
                                   ultima_volta=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    return feito


async def _laco_da_automacao():
    """O motor trabalhando sozinho: de tempos em tempos, cada receita ligada
    anda um passo. Nao roda enquanto a instancia drena, como o agendador."""
    await asyncio.sleep(ATRASO_INICIAL_DA_AUTOMACAO)
    while True:
        # Parada tambem enquanto uma copia que voltou espera a conferencia (7.12).
        if not _draining and not _parado_pelo_backup():
            await _uma_volta_da_automacao()
        await asyncio.sleep(INTERVALO_DA_AUTOMACAO)


def _erro_da_automacao(e: Exception) -> HTTPException:
    if isinstance(e, (automacao.AutomacaoError, receitas.ReceitaInvalida)):
        return HTTPException(status_code=400, detail=str(e))
    print(f"⚠️ Automacao: banco indisponivel ({e})")
    return HTTPException(status_code=503,
                         detail="O banco nao respondeu. Rode `python db_seed.py` na pasta do "
                                "projeto e tente de novo.")


async def _receita_para_a_tela(canal_id: str, tipo: str = "cortes") -> dict:
    receita = await automacao.obter_receita(canal_id, tipo)
    if receita is None:
        raise HTTPException(status_code=404, detail="Canal nao encontrado")
    canal = await canais.obter(canal_id)
    estoque = await automacao.estoque_do_canal(canal_id)
    extra = {}
    if tipo == "ia":
        estado = receita["estado"]
        proxima, da_lista = receitas.proxima_ideia(
            receita["spec"], estado.get("feitas") or [], estado.get("puladas") or [])
        extra = {"proxima_ideia": proxima, "proxima_da_lista": da_lista,
                 "estilo_falta": await _estilo_pronto_para_a_receita(canal_id)}
    return {"receita": receita, "estoque": estoque, **extra,
            "agenda": {**canal["ajustes"]["agenda_efetiva"],
                       "fuso": fuso_de_quem_usa.descricao(db.tenant_atual())},
            "criancas": canal["ajustes"]["criancas"],
            "requires_approval": canal["requires_approval"],
            "busca_pela_api": publishers.quota.cabe_busca(),
            "intervalo_min": max(1, INTERVALO_DA_AUTOMACAO // 60),
            "horas_entre_buscas": automacao.horas_entre_buscas()}


def _tipo_da_receita(tipo: Optional[str]) -> str:
    tipo = (tipo or "cortes").strip().lower()
    if tipo not in receitas.TIPOS_ACEITOS:
        raise HTTPException(status_code=400, detail="tipo de receita desconhecido")
    return tipo


@app.get("/api/canais/{canal_id}/receita")
async def ver_receita(canal_id: str, tipo: Optional[str] = None):
    """A receita do canal (a padrao, desligada, quando ainda nao ha), com o
    estoque e a agenda que ela respeita. `?tipo=ia` e a receita de IA (7.7)."""
    if not canais.id_valido(canal_id):
        raise HTTPException(status_code=404, detail="Canal nao encontrado")
    tipo = _tipo_da_receita(tipo)
    try:
        return await _receita_para_a_tela(canal_id, tipo)
    except HTTPException:
        raise
    except Exception as e:
        raise _erro_da_automacao(e)


@app.put("/api/canais/{canal_id}/receita")
async def salvar_receita(canal_id: str, request: Request, tipo: Optional[str] = None):
    """Grava a receita: `{spec, ativa, confirmar_direitos}`."""
    if not canais.id_valido(canal_id):
        raise HTTPException(status_code=404, detail="Canal nao encontrado")
    tipo = _tipo_da_receita(tipo)
    corpo = await _corpo_json(request)
    ativa = corpo.get("ativa")
    if ativa is not None and not isinstance(ativa, bool):
        raise HTTPException(status_code=400, detail="ativa tem de ser true ou false")
    if tipo == "ia":
        try:
            if ativa:
                falta = await _estilo_pronto_para_a_receita(canal_id)
                if falta:
                    raise HTTPException(status_code=400,
                                        detail=f"a receita não pode ser ligada: {falta}")
            salva = await automacao.salvar_receita_ia(canal_id, corpo.get("spec"), ativa=ativa)
            if salva is None:
                raise HTTPException(status_code=404, detail="Canal nao encontrado")
            return await _receita_para_a_tela(canal_id, "ia")
        except HTTPException:
            raise
        except Exception as e:
            raise _erro_da_automacao(e)
    try:
        salva = await automacao.salvar_receita(
            canal_id, corpo.get("spec"), ativa=ativa,
            confirmar_direitos=bool(corpo.get("confirmar_direitos")))
        if salva is None:
            raise HTTPException(status_code=404, detail="Canal nao encontrado")
        return await _receita_para_a_tela(canal_id)
    except HTTPException:
        raise
    except Exception as e:
        raise _erro_da_automacao(e)


async def _receita_do_canal(canal_id: str, tipo: str = "cortes"):
    if not canais.id_valido(canal_id):
        raise HTTPException(status_code=404, detail="Canal nao encontrado")
    receita = await automacao.obter_receita(canal_id, tipo)
    if receita is None:
        raise HTTPException(status_code=404, detail="Canal nao encontrado")
    if not receita["id"]:
        raise HTTPException(status_code=400, detail="Salve a receita do canal primeiro.")
    return receita


@app.post("/api/canais/{canal_id}/receita/buscar")
async def buscar_agora(canal_id: str):
    """"Buscar agora": a busca da receita sem esperar a hora dela."""
    receita = await _receita_do_canal(canal_id)
    if receita["spec"]["fonte"]["tipo"] not in ("busca", "links", "pasta"):
        raise HTTPException(status_code=400, detail="Esta fonte não tem busca: a live é vista a cada volta.")
    if receita["spec"]["fonte"]["tipo"] == "busca" and not receita["spec"]["fonte"]["tema"]:
        raise HTTPException(status_code=400, detail="Escreva o tema da busca primeiro.")
    linha = await automacao.receita_por_id(receita["id"])
    if receita["spec"]["fonte"]["tipo"] == "pasta":
        return {"novos": await _ler_a_pasta(linha), "via": "pasta", "erro": None}
    canal = await canais.obter(canal_id)
    return await _buscar(linha, receita["spec"], canal)


@app.post("/api/canais/{canal_id}/receita/rodar")
async def rodar_agora(canal_id: str, tipo: Optional[str] = None):
    """"Verificar agora": uma volta da receita deste canal, na hora."""
    receita = await _receita_do_canal(canal_id, _tipo_da_receita(tipo))
    if not receita["ativa"]:
        raise HTTPException(status_code=400, detail="Ligue a receita primeiro.")
    if _parado_pelo_backup():
        raise HTTPException(status_code=409, detail=PARADO_PELO_BACKUP)
    async with _TRAVA_DA_AUTOMACAO:
        situacao = await _cuidar_da_receita(receita["id"], db.tenant_atual())
        await automacao.anotar(receita["id"], situacao=situacao,
                               ultima_volta=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    return {"situacao": situacao}


@app.get("/api/canais/{canal_id}/candidatos")
async def ver_candidatos(canal_id: str, status: Optional[str] = None):
    """A caixa de entrada de fontes do canal."""
    if not canais.id_valido(canal_id):
        raise HTTPException(status_code=404, detail="Canal nao encontrado")
    if status and status not in db_models.CANDIDATE_STATUSES:
        raise HTTPException(status_code=400, detail="status desconhecido")
    try:
        lista = await automacao.listar_candidatos(canal_id, status)
    except Exception as e:
        raise _erro_da_automacao(e)
    if lista is None:
        raise HTTPException(status_code=404, detail="Canal nao encontrado")
    return {"candidatos": lista}


class DecisaoDoCandidatoIn(BaseModel):
    acao: str


@app.post("/api/candidatos/{candidato_id}")
async def decidir_candidato(candidato_id: str, req: DecisaoDoCandidatoIn):
    """`escolher` (cortar este antes), `recusar` ou `voltar` para a fila."""
    if not canais.id_valido(candidato_id):
        raise HTTPException(status_code=404, detail="Vídeo não encontrado")
    try:
        feito = await automacao.decidir_candidato(candidato_id, req.acao)
    except Exception as e:
        raise _erro_da_automacao(e)
    if feito is None:
        raise HTTPException(status_code=404, detail="Vídeo não encontrado")
    return feito


def _video_do_corte(job_id: Optional[str], indice: int) -> Optional[str]:
    """O endereco do arquivo ATUAL do corte (com legenda, gancho), para a
    previa na caixa de aprovacao."""
    if not job_id:
        return None
    for item in _itens_do_job(job_id):
        if item.clip.index == indice and os.path.exists(item.clip.path):
            return f"/videos/{job_id}/{os.path.basename(item.clip.path)}"
    return None


@app.get("/api/aprovacoes")
async def ver_aprovacoes(canal: Optional[str] = None, status: Optional[str] = "esperando"):
    """A caixa de aprovacao: os cortes da automacao esperando a pessoa."""
    if canal and not canais.id_valido(canal):
        raise HTTPException(status_code=400, detail="canal invalido")
    if status and status not in db_models.APPROVAL_STATUSES:
        raise HTTPException(status_code=400, detail="status desconhecido")
    try:
        lista = await automacao.listar_aprovacoes(canal, status or None)
    except Exception as e:
        raise _erro_da_automacao(e)
    for a in lista:
        a["clip"]["video_url"] = _video_do_corte(a["clip"]["job_id"], a["clip"]["clip_index"])
    return {"aprovacoes": lista}


class DecisaoDeAprovacaoIn(BaseModel):
    ids: List[str]
    decisao: str


@app.post("/api/aprovacoes/decidir")
async def decidir_aprovacoes(req: DecisaoDeAprovacaoIn):
    """Aprovar (o corte ganha os galhos nas janelas do canal) ou recusar.

    Aprovado que nao conseguiu entrar na agenda de nenhuma conta volta a
    esperar, e a resposta diz por que: "aprovei e sumiu" seria o pior dos
    desfechos.
    """
    if not req.ids or len(req.ids) > 100 or not all(canais.id_valido(i) for i in req.ids):
        raise HTTPException(status_code=400, detail="ids têm de ser de 1 a 100 aprovações")
    try:
        mudadas = await automacao.decidir_aprovacoes(req.ids, req.decisao)
    except Exception as e:
        raise _erro_da_automacao(e)
    resultados = []
    if req.decisao == "aprovar":
        cortes = {}
        async with db.tenant() as t:
            for c in await t.all(db_models.Clip,
                                 db_models.Clip.id.in_([m["clip_id"] for m in mudadas])):
                cortes[c.id] = c
        for m in mudadas:
            corte = cortes.get(m["clip_id"])
            if corte is None:
                resultados.append({"id": m["id"], "ok": False, "detail": "o corte sumiu"})
                continue
            indice = int((corte.rubric_json or {}).get("clip_index") or 0)
            try:
                feito = await _agendar_cortes_no_canal(m["channel_id"], corte.job_id, [indice])
            except Exception as e:
                feito = {"agendados": 0, "falhas": [f"{type(e).__name__}: {e}"], "aviso": None}
            if feito["agendados"]:
                resultados.append({"id": m["id"], "ok": True, "agendados": feito["agendados"],
                                   "falhas": feito["falhas"]})
            else:
                await automacao.voltar_aprovacao(m["id"])
                resultados.append({"id": m["id"], "ok": False,
                                   "detail": feito["aviso"] or "; ".join(feito["falhas"])
                                   or "nenhuma conta aceitou o corte"})
    else:
        resultados = [{"id": m["id"], "ok": True} for m in mudadas]
    return {"resultados": resultados, "decididas": len(mudadas)}


@app.get("/api/automacao")
async def ver_automacao():
    """O que a automacao esta fazendo, canal por canal -- para o Inicio e a
    lista de canais."""
    try:
        esperando = await automacao.esperando_por_canal()
        async with db.tenant() as t:
            linhas = await t.all(db_models.Recipe)
    except Exception as e:
        raise _erro_da_automacao(e)
    return {
        "receitas": [{"channel_id": r.channel_id, "ativa": bool(r.active),
                      "kind": r.kind,
                      "tipo": ("ia" if r.kind == "ia"
                               else ((r.spec_json or {}).get("fonte") or {}).get("tipo")),
                      "situacao": (r.state_json or {}).get("situacao"),
                      "ultima_volta": (r.state_json or {}).get("ultima_volta")}
                     for r in linhas],
        "esperando_aprovacao": esperando,
        "intervalo_min": max(1, INTERVALO_DA_AUTOMACAO // 60),
    }


# --- Auth (Fase 4, bloco 4.1) -----------------------------------------------
# A secao 7 adiou a auth para ca de proposito. O schema ja tinha `tenant_id` em
# toda tabela desde a Fase 0.5, entao o que falta e quem autentique -- o
# "sabado de trabalho" que o plano previu.
#
# **A auth nao tem flag: ela esta ativa quando algum usuario tem senha.** O seed
# ja cria `self-host@localhost`, dono do tenant fixo e de tudo o que existe
# hoje. O bootstrap nao cria conta nova -- ele da senha e e-mail de verdade a
# esse usuario. Nada se move, nada orfana, e quem nunca quis auth continua sem
# ela. Ver `auth.py`.

class BootstrapIn(BaseModel):
    email: str
    senha: str


class LoginIn(BaseModel):
    email: str
    senha: str


class SenhaIn(BaseModel):
    senha_atual: str
    senha_nova: str


class UsuarioIn(BaseModel):
    email: str
    senha: str
    #: `novo` cria um tenant proprio (nao ve nada do seu); `mesmo` poe a pessoa
    #: no seu tenant como editor. Sao coisas diferentes e a palavra diz qual.
    tenant: str = "novo"
    role: str = "editor"


async def _usuarios_com_senha() -> int:
    """Quantos usuarios tem senha, em qualquer tenant.

    Consulta crua (`db.session`) e nao `db.tenant()`: a pergunta e sobre a
    INSTALACAO inteira, e o escopo de tenant e justamente o que ela nao pode
    ter. E um dos poucos lugares onde a sessao crua e a ferramenta certa.
    """
    from sqlalchemy import func as _func
    from sqlalchemy import select as _select
    async with db.session() as s:
        total = await s.execute(
            _select(_func.count()).select_from(db_models.User)
            .where(db_models.User.password_hash.is_not(None)))
        return int(total.scalar() or 0)


#: Marcador em disco de que esta instalacao tem dono. Existe porque a pergunta
#: "a auth esta ativa?" e feita a cada requisicao e precisa de resposta CERTA
#: mesmo com o banco fora do ar.
#:
#: Sem ele havia um buraco real: se a resposta viesse so do banco, um container
#: novo subindo com o Postgres em pe de guerra leria o erro e teria de escolher
#: entre destrancar a API (aberta na hora errada) ou trancar toda instalacao que
#: nunca quis auth (incluindo os testes, que nao montam banco). Nenhuma das duas
#: e aceitavel. O marcador e o fato duravel num lugar barato: fica em `DATA_DIR`
#: (volume, como o banco e o segredo de sessao), nao em `output/`, que a limpeza
#: por idade varre.
#:
#: O banco continua sendo a AUTORIDADE. O arquivo e o piso: uma vez trancado,
#: nao destranca por falha de leitura.
ARQUIVO_AUTH_ATIVA = ".auth_ativa"


def _caminho_marcador_auth() -> str:
    base = (os.environ.get("DATA_DIR") or "data").strip() or "data"
    return os.path.join(base, ARQUIVO_AUTH_ATIVA)


def _marcar_auth_ativa() -> None:
    caminho = _caminho_marcador_auth()
    try:
        os.makedirs(os.path.dirname(caminho) or ".", exist_ok=True)
        with open(caminho, "w", encoding="utf-8") as fh:
            fh.write(datetime.now(timezone.utc).isoformat())
    except OSError as e:
        print(f"⚠️  Nao consegui gravar {caminho} ({e}). A auth continua ativa "
              "pelo banco, mas um restart com o banco fora deixaria a API "
              "aberta. Verifique a permissao de DATA_DIR.")


def _auth_marcada_em_disco() -> bool:
    return os.path.exists(_caminho_marcador_auth())


async def _auth_ativa() -> bool:
    """Se a instalacao exige login.

    O banco manda. Quando ele nao responde, vale o marcador em disco -- que so
    existe se a auth ja foi ligada alguma vez. Entao o erro nunca DESTRANCA uma
    instalacao trancada, e tambem nunca tranca uma que nunca teve dono (onde
    nao ha senha para pedir e exigir login so deixaria a ferramenta inutil).
    """
    try:
        ativa = await _usuarios_com_senha() > 0
    except Exception as e:
        print(f"⚠️  Nao consegui perguntar ao banco se a auth esta ativa ({e}); "
              f"valendo o marcador em disco ({_auth_marcada_em_disco()}).")
        return _auth_marcada_em_disco()
    if ativa and not _auth_marcada_em_disco():
        _marcar_auth_ativa()
    return ativa


async def _sessao(request: Request) -> Optional[dict]:
    """Quem esta chamando, ou None.

    Confere a assinatura do token e **depois** compara `token_version` com a
    linha do usuario. A segunda metade e o que faz a revogacao funcionar: um
    token assinado e valido ate expirar, a menos que a versao nao bata mais.
    """
    payload = auth.ler_token(auth.token_do_header(
        request.headers.get("authorization")))
    if payload is None:
        return None
    try:
        async with db.tenant(payload["t"]) as t:
            usuario = await t.get(db_models.User, payload["u"])
    except Exception as e:
        print(f"⚠️  Sessao: banco indisponivel ({e})")
        return None
    if usuario is None or usuario.password_hash is None:
        return None
    if int(usuario.token_version) != int(payload.get("v", -1)):
        return None
    return {"user_id": usuario.id, "tenant_id": usuario.tenant_id,
            "email": usuario.email, "role": usuario.role}


async def exigir_sessao(request: Request) -> dict:
    sessao = await _sessao(request)
    if sessao is None:
        raise HTTPException(status_code=401, detail="Faca login para continuar.")
    return sessao


async def exigir_dono(request: Request) -> dict:
    sessao = await exigir_sessao(request)
    if sessao["role"] != "owner":
        raise HTTPException(status_code=403,
                            detail="So o dono da instalacao pode fazer isso.")
    return sessao


async def exigir_dono_da_instalacao(request: Request) -> dict:
    """O dono do MOTOR, e nao o de um tenant: a segunda conta nasce `owner` do
    espaco dela (`criar_usuario`), e o motor -- as chaves de IA, a versao, a copia
    de seguranca com tudo de todos -- e um so para todas."""
    sessao = await exigir_dono(request)
    if sessao["tenant_id"] != db.SELF_HOST_TENANT_ID:
        raise HTTPException(status_code=403,
                            detail="Só o dono da instalação pode fazer isso.")
    return sessao


#: Caminhos que respondem sem sessao mesmo com a auth ativa. A lista e curta e
#: explicita de proposito: `/api/config` e como o painel descobre que precisa
#: pedir login, `/api/auth/*` e como se faz login, e os dois `/health` sao o que
#: o Traefik e o vigia externo consultam -- exigir sessao neles tiraria o
#: container de rotacao a cada deploy. `/api/oauth/volta` e a volta do Google
#: pelo painel do Docker (7.3): quem chega e o navegador vindo do consentimento,
#: e a prova e o `state` de uso unico, nao a sessao (ver `conexoes.py`).
ROTAS_PUBLICAS = ("/api/config", "/api/auth/", "/health", "/api/oauth/volta")


def _rota_publica(caminho: str) -> bool:
    return any(caminho == p or caminho.startswith(p) for p in ROTAS_PUBLICAS)


async def _pode_ver_midia(request: Request, caminho: str) -> bool:
    """Se quem pede pode ver os bytes de `/videos/<job_id>/...`.

    **Um `<video src>` nao manda cabecalho `Authorization`**, entao a sessao
    sozinha nao resolve: o player do navegador nunca a carregaria. Dai as duas
    portas, e as duas provam a mesma coisa (de qual tenant e quem pede):

    * o cabecalho, que serve a `fetch()`, ao `curl` e ao MCP;
    * `?mt=<token>`, um portador curto que o painel pendura na URL. O token
      carrega o TENANT e nao o usuario -- o dono do arquivo e o tenant, e usar
      o id do usuario obrigaria a remintar a cada troca de conta dentro da
      mesma instalacao.

    E nao a sessao de 30 dias na query: ela vazaria para o log de acesso, para
    o `Referer` e para o historico do navegador, que e exatamente o que o
    `media_auth` foi escrito para evitar.
    """
    partes = [p for p in caminho.split("/") if p]
    if len(partes) < 2:
        return False
    job_id = partes[1]
    if not _JOB_ID_RE.match(job_id):
        # Nao e pasta de job (thumbnails, sobras). O `guard` do
        # RestoringStaticFiles ja recusa o que nao e entregavel.
        return True
    dono = _tenant_do_disco(os.path.join(OUTPUT_DIR, job_id))

    sessao = await _sessao(request)
    if sessao is not None and sessao["tenant_id"] == dono:
        return True

    token = request.query_params.get("mt")
    if token:
        segredo = auth.segredo_texto()
        if media_auth.verify_user_token(token, segredo) == dono:
            return True
    return False


@app.get("/api/media-token")
async def media_token(request: Request):
    """Um portador curto para as URLs de midia desta aba.

    O painel o pendura em toda URL de `/videos/`, porque um `<video src>` nao
    tem como mandar cabecalho. Curto de proposito: se vazar pelo log de acesso
    ou pelo `Referer`, expira sozinho -- ao contrario da sessao de 30 dias.
    """
    sessao = await _sessao(request)
    tenant = sessao["tenant_id"] if sessao else db.tenant_atual()
    segredo = auth.segredo_texto()
    return {"token": media_auth.mint_user_token(tenant, segredo),
            "ttl": media_auth.MEDIA_TOKEN_TTL_SECONDS}


def _origem_recusada(request: Request) -> bool:
    """Um pedido que altera algo, vindo de uma pagina fora da lista.

    So o NAVEGADOR manda `Origin`, e manda em todo POST de outra origem: sem o
    cabecalho e um programa (o ajudante, o `curl`, um cliente de MCP), que nao
    e o ataque de que isto protege. Leitura (GET) fica com o CORS.
    """
    if not _ORIGEM_ESTRITA or request.method in ("GET", "HEAD", "OPTIONS"):
        return False
    origem = request.headers.get("origin")
    return origem is not None and not _origens.permitida(origem, _REGEX_DAS_ORIGENS)


@app.middleware("http")
async def tranca_da_api(request: Request, call_next):
    """A tranca, num lugar so.

    Exigir sessao endpoint a endpoint significaria lembrar disso em cada uma
    das ~60 rotas -- e a que for esquecida nao da erro, so fica aberta. Aqui a
    regra e a mesma para todas e o esquecimento vira o contrario: uma rota nova
    nasce protegida, e quem quiser o oposto tem de escrever o caminho em
    `ROTAS_PUBLICAS`.

    **Cobre `/api/*` e nao os bytes de `/videos` e `/thumbnails`.** Um
    `<video src>` nao consegue mandar cabecalho `Authorization`, entao aqueles
    dois prefixos precisam do token de capacidade que o `media_auth.py` ja
    sabe assinar -- e isso e o bloco 4.3. Enquanto nao for, os arquivos
    continuam servidos como sempre foram, e o `COMO-EXECUTAR.md` diz isso.
    """
    caminho = request.url.path
    if _origem_recusada(request):
        return JSONResponse(status_code=403,
                            content={"detail": "Esta pagina nao pode usar o Virtu Clips."})
    _marcar_atividade(caminho)
    # Os BYTES dos clipes (bloco 4.3). Ficam fora do ramo de `/api/` porque a
    # prova e outra: o player nao manda cabecalho, entao vale tambem o token
    # curto da query. Com a auth desligada nada muda -- e o comportamento que
    # esta instalacao sempre teve.
    if caminho.startswith("/videos/"):
        if not await _auth_ativa() or await _pode_ver_midia(request, caminho):
            return await call_next(request)
        # 404 e nao 403: confirmar que o job existe ja entrega metade da
        # resposta a quem estiver sondando ids.
        return JSONResponse(status_code=404, content={"detail": "Not found"})
    if not caminho.startswith("/api/") or _rota_publica(caminho):
        return await call_next(request)
    if _voltando_uma_copia() and _mudaria_algo(request):
        return JSONResponse(status_code=409, content={"detail": VOLTANDO_UMA_COPIA})
    if not await _auth_ativa():
        return await call_next(request)
    sessao = await _sessao(request)
    if sessao is None:
        return JSONResponse(status_code=401,
                            content={"detail": "Faca login para continuar."})
    # A partir daqui todo `db.tenant()` desta requisicao le o tenant desta
    # sessao, sem que nenhum dos 22 sitios de chamada precise saber disso
    # (bloco 4.2). Guardado tambem no `request.state` para quem precisa do id
    # sem abrir sessao de banco.
    db.usar_tenant(sessao["tenant_id"])
    request.state.sessao = sessao
    return await call_next(request)


@app.post("/api/auth/bootstrap")
async def auth_bootstrap(req: BootstrapIn):
    """Da senha e e-mail ao dono que JA existe. So funciona uma vez.

    Nao cria conta: o `self-host@localhost` do seed ja e dono do tenant fixo e
    de tudo o que ha em disco. Criar um usuario novo aqui deixaria os jobs,
    templates e publicacoes de ontem pertencendo a uma conta em que ninguem
    consegue entrar.
    """
    try:
        if await _usuarios_com_senha() > 0:
            raise HTTPException(
                status_code=409,
                detail="Esta instalacao ja tem dono. Faca login.")
        async with db.tenant() as t:
            donos = await t.all(db_models.User,
                                db_models.User.role == "owner")
            if not donos:
                raise HTTPException(
                    status_code=503,
                    detail="O banco nao tem o usuario do seed. Rode "
                           "`python db_seed.py`.")
            dono = donos[0]
            dono.email = req.email.strip()
            dono.password_hash = auth.hash_de_senha(req.senha)
            await t.commit()
            _marcar_auth_ativa()
            token = auth.gerar_token(dono.id, dono.tenant_id, dono.token_version)
            print(f"🔐 Auth ativada. Dono: {dono.email}")
            return {"token": token, "email": dono.email, "role": dono.role}
    except auth.AuthError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        raise _erro_da_fila(e)


@app.post("/api/auth/login")
async def auth_login(req: LoginIn, request: Request):
    """Login. A mensagem de erro e a MESMA para e-mail inexistente e senha
    errada -- dizer "este e-mail nao existe" entrega a lista de usuarios a quem
    estiver tentando."""
    from sqlalchemy import select as _select

    chave = (request.client.host if request.client else "?") + "|" + req.email.strip()
    if auth.esta_travado(chave):
        raise HTTPException(
            status_code=429,
            detail=f"Tentativas demais. Espere {auth.TRAVA_SEGUNDOS // 60} minutos.")
    try:
        async with db.session() as s:
            achados = await s.execute(
                _select(db_models.User).where(
                    db_models.User.email == req.email.strip()))
            usuarios = list(achados.scalars().all())
    except Exception as e:
        raise _erro_da_fila(e)

    for usuario in usuarios:
        if auth.senha_confere(req.senha, usuario.password_hash):
            auth.limpar_tentativas(chave)
            return {"token": auth.gerar_token(usuario.id, usuario.tenant_id,
                                              usuario.token_version),
                    "email": usuario.email, "role": usuario.role}
    # Custa o mesmo tempo de um scrypt, entao um e-mail que nao existe nao
    # responde visivelmente mais rapido que uma senha errada.
    auth.senha_confere(req.senha, auth.hash_de_senha("x" * auth.MIN_SENHA))
    auth.registrar_falha(chave)
    raise HTTPException(status_code=401, detail="E-mail ou senha incorretos.")


@app.get("/api/me")
async def auth_me(request: Request):
    """Quem sou eu. Com a auth desligada responde o dono do tenant fixo, que e
    exatamente quem o sistema trata como dono hoje."""
    sessao = await _sessao(request)
    if sessao is not None:
        return {**sessao, "authAtiva": True}
    if await _auth_ativa():
        raise HTTPException(status_code=401, detail="Faca login para continuar.")
    return {"user_id": None, "tenant_id": db.SELF_HOST_TENANT_ID,
            "email": None, "role": "owner", "authAtiva": False}


@app.post("/api/auth/senha")
async def auth_trocar_senha(req: SenhaIn, request: Request):
    """Troca a senha e **invalida todos os tokens** daquele usuario.

    Trocar a senha porque ela pode ter vazado e deixar as sessoes antigas vivas
    resolveria metade do problema -- a metade que nao importa.
    """
    sessao = await exigir_sessao(request)
    try:
        async with db.tenant(sessao["tenant_id"]) as t:
            usuario = await t.get(db_models.User, sessao["user_id"])
            if usuario is None or not auth.senha_confere(req.senha_atual,
                                                         usuario.password_hash):
                raise HTTPException(status_code=401, detail="Senha atual incorreta.")
            usuario.password_hash = auth.hash_de_senha(req.senha_nova)
            usuario.token_version = int(usuario.token_version) + 1
            await t.commit()
            return {"token": auth.gerar_token(usuario.id, usuario.tenant_id,
                                              usuario.token_version)}
    except auth.AuthError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        raise _erro_da_fila(e)


@app.post("/api/auth/sair-de-tudo")
async def auth_sair_de_tudo(request: Request):
    """Invalida todos os tokens deste usuario, inclusive o desta aba.

    Sair no navegador e so apagar o token local -- o que basta no dia a dia e
    nao adianta nada se ele vazou. Este e o botao para quando adiantou.
    """
    sessao = await exigir_sessao(request)
    try:
        async with db.tenant(sessao["tenant_id"]) as t:
            usuario = await t.get(db_models.User, sessao["user_id"])
            if usuario is None:
                raise HTTPException(status_code=404, detail="Usuario nao encontrado")
            usuario.token_version = int(usuario.token_version) + 1
            await t.commit()
            return {"success": True}
    except HTTPException:
        raise
    except Exception as e:
        raise _erro_da_fila(e)


@app.post("/api/usuarios")
async def criar_usuario(req: UsuarioIn, request: Request):
    """Cria uma conta. So o dono pode, e **nao ha cadastro aberto**.

    Isto e ferramenta pessoal, nao SaaS: uma tela de "criar conta" acessivel a
    quem chegar seria uma porta que ninguem pediu. `tenant: "novo"` e o caminho
    do criterio desta fase -- a segunda conta nasce num tenant proprio e nao ve
    nada do primeiro.
    """
    dono = await exigir_dono(request)
    if req.tenant not in ("novo", "mesmo"):
        raise HTTPException(status_code=400,
                            detail="tenant deve ser 'novo' ou 'mesmo'")
    if req.role not in ("owner", "editor", "viewer"):
        raise HTTPException(status_code=400, detail=f"role invalida: {req.role}")
    email = (req.email or "").strip()
    if not email:
        raise HTTPException(status_code=400, detail="informe o e-mail")
    try:
        senha = auth.hash_de_senha(req.senha)
    except auth.AuthError as e:
        raise HTTPException(status_code=400, detail=str(e))

    try:
        if req.tenant == "novo":
            novo_tenant = db_models.new_id()
            async with db.session() as s:
                s.add(db_models.Tenant(id=novo_tenant, plan="self_host"))
                await s.commit()
            # Um tenant novo nasce com dono: `editor` num tenant sem `owner`
            # deixaria a conta incapaz de criar qualquer outra coisa.
            alvo, papel = novo_tenant, "owner"
        else:
            alvo, papel = dono["tenant_id"], req.role
        async with db.tenant(alvo) as t:
            if await t.all(db_models.User, db_models.User.email == email):
                raise HTTPException(status_code=409,
                                    detail=f"ja existe {email} neste tenant")
            usuario = t.add(db_models.User(email=email, role=papel,
                                           password_hash=senha))
            await t.commit()
            return {"id": usuario.id, "email": usuario.email, "role": usuario.role,
                    "tenant_id": usuario.tenant_id}
    except HTTPException:
        raise
    except Exception as e:
        raise _erro_da_fila(e)


@app.get("/api/usuarios")
async def listar_usuarios(request: Request):
    """Os usuarios do SEU tenant. Nunca os de outro -- e por isso a consulta
    passa por `db.tenant()`, que filtra sozinho."""
    sessao = await exigir_sessao(request)
    try:
        async with db.tenant(sessao["tenant_id"]) as t:
            usuarios = await t.all(db_models.User)
        return {"usuarios": [
            {"id": u.id, "email": u.email, "role": u.role,
             "pode_entrar": u.password_hash is not None} for u in usuarios]}
    except Exception as e:
        raise _erro_da_fila(e)


# --- Canais (Fase 7, etapa 7.1) ----------------------------------------------
# O canal e o centro da plataforma: a marca num nicho, com as contas de cada
# plataforma e os projetos feitos para ela. O desenho esta em
# docs/PLANO-DA-PLATAFORMA.md; as regras, em `canais.py`.

def _erro_do_canal(e: Exception) -> HTTPException:
    if isinstance(e, canais.CanalDuplicado):
        return HTTPException(status_code=409, detail=str(e))
    if isinstance(e, canais.CanalError):
        return HTTPException(status_code=400, detail=str(e))
    return _erro_da_fila(e)


async def _corpo_json(request: Request) -> dict:
    _exigir_json(request)
    try:
        corpo = await request.json()
    except ValueError:
        raise HTTPException(status_code=400, detail="Corpo invalido.")
    if not isinstance(corpo, dict):
        raise HTTPException(status_code=400, detail="O pedido tem de ser um objeto.")
    return corpo


async def _projetos_por_canal(request: Request) -> dict:
    """{channel_id: quantos projetos}, da MESMA fonte da lista de projetos (a
    pasta de cada um), e nao do banco: as duas telas tem de concordar."""
    contagem: dict = {}
    for _job_id, job in await _jobs_do_pedido(request):
        canal_id = job.get('channel_id')
        if canal_id:
            contagem[canal_id] = contagem.get(canal_id, 0) + 1
    return contagem


def _soltar_projetos_do_canal(canal_id: str) -> int:
    """Tira o `.canal` dos projetos de um canal apagado; devolve quantos.

    Varre a pasta de saida, e nao so a memoria: um projeto que falhou antes de
    um restart nao volta para a memoria, mas a pasta dele continua dizendo o
    canal -- e diria o de um canal que nao existe mais.
    """
    for job in list(jobs.values()):
        if job.get('channel_id') == canal_id:
            job['channel_id'] = None
    try:
        entradas = os.listdir(OUTPUT_DIR)
    except OSError:
        return 0
    soltos = 0
    for nome in entradas:
        pasta = os.path.join(OUTPUT_DIR, nome)
        if _canal_do_disco(pasta) == canal_id and _gravar_canal_do_job(pasta, None):
            soltos += 1
    return soltos


@app.get("/api/canais")
async def listar_canais(request: Request):
    """Os canais, cada um com as contas ligadas e quantos projetos tem."""
    try:
        lista = await canais.listar()
    except Exception as e:
        raise _erro_do_canal(e)
    contagem = await _projetos_por_canal(request)
    return {"canais": [{**c, "projetos": contagem.get(c["id"], 0)} for c in lista],
            "plataformas": list(publish_queue.PLATAFORMAS)}


@app.post("/api/canais")
async def criar_canal(request: Request):
    """Cria o canal, e as contas novas dele na mesma gravacao (`novas_contas`).

    `requires_approval` e obrigatorio: se o canal espera aprovacao antes de
    postar e escolha de quem cria, e nenhum padrao decide por ela."""
    corpo = await _corpo_json(request)
    try:
        canal = await canais.criar(corpo)
    except Exception as e:
        raise _erro_do_canal(e)
    print(f"📺 Canal criado: {canal['name']}")
    return {**canal, "projetos": 0}


@app.get("/api/canais/{canal_id}")
async def ver_canal(canal_id: str, request: Request):
    try:
        canal = await canais.obter(canal_id)
    except Exception as e:
        raise _erro_do_canal(e)
    if canal is None:
        raise HTTPException(status_code=404, detail="Canal nao encontrado.")
    contagem = await _projetos_por_canal(request)
    return {**canal, "projetos": contagem.get(canal["id"], 0)}


@app.patch("/api/canais/{canal_id}")
async def editar_canal(canal_id: str, request: Request):
    """Edita so os campos que vierem. `contas`, quando vem, e a lista inteira:
    conta que ficou de fora se solta, e conta de outro canal muda para este."""
    corpo = await _corpo_json(request)
    try:
        canal = await canais.atualizar(canal_id, corpo)
    except Exception as e:
        raise _erro_do_canal(e)
    if canal is None:
        raise HTTPException(status_code=404, detail="Canal nao encontrado.")
    contagem = await _projetos_por_canal(request)
    return {**canal, "projetos": contagem.get(canal["id"], 0)}


@app.delete("/api/canais/{canal_id}")
async def apagar_canal(canal_id: str):
    """Apaga o canal. As contas e os projetos FICAM, soltos: apagar um canal e
    reorganizar, e a resposta diz quantos de cada um se soltaram."""
    try:
        resumo = await canais.apagar(canal_id)
    except Exception as e:
        raise _erro_do_canal(e)
    if resumo is None:
        raise HTTPException(status_code=404, detail="Canal nao encontrado.")
    soltos = await asyncio.to_thread(_soltar_projetos_do_canal, canal_id)
    print(f"🗑️  Canal apagado: {resumo['name']} ({soltos} projeto(s) ficaram sem canal)")
    return {"success": True, **resumo, "projetos_desligados": soltos}


# --- O video criado por IA (etapa 7.7, ADR-013) -----------------------------------
# O estilo mora no canal (`criacoes.py`, `estilos.py`); o video e um job como os
# outros (`criar_video.py`), com a mesma fila, barra, cancelar, retomada, tela de
# projeto, publicacao e agenda.

#: Marca, na pasta do job, de que ele e uma criacao (o pedido que o
#: `criar_video.py` le). E por ela que a lista de projetos, a barra e o
#: "continuar" reconhecem o tipo -- o dict em memoria some num reinicio.
ARQUIVO_DA_CRIACAO = "criacao.json"


def _e_criacao(job_id: str) -> bool:
    return bool(_JOB_ID_RE.match(job_id or "")) and os.path.isfile(
        os.path.join(OUTPUT_DIR, job_id, ARQUIVO_DA_CRIACAO))


def _criacao_do_projeto(job_id: str, com_titulo: bool = False) -> Optional[dict]:
    """O que a lista e a tela mostram de um video criado: a ideia (e, na tela
    do projeto, o titulo que o roteiro deu). Le o pedido e o roteiro, pequenos;
    nunca o metadata."""
    if not _e_criacao(job_id):
        return None
    pedido = _ler_json_da_pasta(job_id, ARQUIVO_DA_CRIACAO) or {}
    saida = {"ideia": pedido.get("ideia") or None}
    if pedido.get("formato") == "longo":
        historia = pedido.get("historia") if isinstance(pedido.get("historia"), dict) else {}
        saida.update({"formato": "longo", "duracao_s": pedido.get("duracao_s"),
                      "historia": historia.get("nome") or None,
                      "episodio": historia.get("episodio") or None})
    if com_titulo:
        saida["titulo"] = (_ler_json_da_pasta(job_id, "roteiro.json") or {}).get("titulo") or None
    return saida


def _criacao_parada(job_path: str) -> dict:
    """O registro de um video de IA que parou antes do fim, lido do disco: o
    que o reinicio apagou da memoria, sem inventar o erro -- o log do job
    antigo ficou com o processo que morreu."""
    try:
        criado = os.path.getmtime(os.path.join(job_path, ARQUIVO_DA_CRIACAO))
    except OSError:
        criado = None
    return {
        'status': 'failed', 'kind': 'criacao', 'created_at': criado,
        'logs': LinhasDoLog(["⏸️ Este vídeo parou antes de terminar (a criação falhou, ou o "
                             "programa foi fechado no meio). O que já saiu está guardado: "
                             "use \"continuar de onde parou\"."]),
        'output_dir': job_path, 'user_id': None,
        'tenant_id': _tenant_do_disco(job_path), 'channel_id': _canal_do_disco(job_path),
        'result': None,
    }


def _erro_do_estilo(e: Exception) -> HTTPException:
    if isinstance(e, (criacoes.EstiloError, estilos.EstiloInvalido)):
        return HTTPException(status_code=400, detail=str(e))
    if isinstance(e, midia_ia.CotaEsgotada):
        return HTTPException(status_code=429, detail=str(e))
    if isinstance(e, (midia_ia.SemChave, midia_ia.ChaveRecusada)):
        return HTTPException(status_code=400, detail=str(e))
    if isinstance(e, midia_ia.MidiaIndisponivel):
        return HTTPException(status_code=503, detail=str(e))
    return _erro_do_canal(e)


def _quando_volta_a_cota_de_imagem() -> str:
    """A meia-noite UTC no relogio de quem usa (os neurons zeram ali)."""
    agora = datetime.now(timezone.utc)
    volta = (agora + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    local = volta.astimezone(fuso_de_quem_usa.tz_do_tenant(db.tenant_atual()))
    return f"à meia-noite UTC ({local.strftime('%H:%M')} no seu horário)"


def _cota_de_midia() -> dict:
    uso = midia_ia.uso()
    return {"neurons": round(uso["neurons"], 1), "neurons_por_dia": uso["neurons_por_dia"],
            "imagens_hoje": midia_ia.imagens_que_cabem(), "vozes_hoje": uso["vozes"],
            "vozes_por_dia": midia_ia.vozes_por_dia(),
            "imagem_volta": _quando_volta_a_cota_de_imagem()}


def _catalogo_da_criacao() -> dict:
    """As listas que o editor do estilo mostra -- as mesmas que o motor aceita."""
    return {
        "formatos": list(estilos.FORMATOS),
        "visuais": list(estilos.PRESETS_VISUAIS),
        "legendas": list(estilos.LEGENDAS),
        "vozes": [{"nome": nome, "jeito": jeito} for nome, jeito in midia_ia.VOZES],
        "limites": {"duracao_s": [estilos.DURACAO_MIN, estilos.DURACAO_MAX],
                    "cenas": [estilos.CENAS_MIN, estilos.CENAS_MAX],
                    "personagens": estilos.MAX_PERSONAGENS},
        # O episodio longo (7.8): a duracao e escolhida em cada episodio, e as
        # cenas saem dela.
        "episodio": {"duracao_s": [estilos.DURACAO_LONGA_MIN, estilos.DURACAO_LONGA_MAX],
                     "segundos_por_cena": estilos.SEGUNDOS_POR_CENA_LONGA,
                     "cenas": [estilos.CENAS_LONGAS_MIN, estilos.CENAS_LONGAS_MAX]},
    }


def _chamadas_de_voz_do_episodio(duracao_s: int) -> int:
    """Quantas chamadas de voz um episodio desta duracao deve gastar: a fala
    estimada (~6 caracteres por palavra) dividida pelo bloco."""
    caracteres = estilos.palavras_por_duracao(duracao_s) * 6
    return max(1, -(-caracteres // estilos.CARACTERES_POR_BLOCO))


def _por_que_nao_cria(estilo: Optional[dict], cenas: Optional[int] = None,
                      chamadas_de_voz: int = 1) -> Optional[str]:
    """A frase que impede criar agora, ou None. Conferida ANTES do job: sem
    chave, sem estilo ou sem cota, o job so gastaria o roteiro para falhar.

    `cenas` e o numero de imagens do video (sem ele, as do estilo; com 0, a
    cota de imagem nao e conferida -- a tela do episodio confere pela duracao
    escolhida), e `chamadas_de_voz` as da narracao (o episodio longo gasta
    uma por bloco)."""
    if estilo is None:
        return ("Este canal ainda não tem estilo de criação. Configure o estilo na aba "
                "Criar do canal: é ele que faz um vídeo sair parecido com o outro.")
    if estilo.get("falta"):
        return estilo["falta"]
    if estilo.get("sem_imagem"):
        nomes = ", ".join(estilo["sem_imagem"])
        return (f"Falta a imagem de referência de {nomes}. Gere ou envie na aba Criar do "
                "canal: é ela que mantém o personagem igual de um vídeo para o outro.")
    disponivel = midia_ia.disponivel()
    if not disponivel["imagem"]:
        return ("Falta a chave da Cloudflare (o token e o ID da conta) em Configurações → "
                "Chaves de IA: é ela que faz as imagens grátis.")
    if not disponivel["voz"]:
        return ("Falta a chave do Gemini em Configurações → Chaves de IA: é ela que faz a "
                "narração grátis.")
    if not (llm_backend.active() or llm_cascade.has_text_provider()):
        return "Falta uma IA de texto em Configurações → Chaves de IA: é ela que escreve o roteiro."
    if cenas is None:
        cenas = int((estilo.get("spec") or {}).get("cenas") or 0)
    refs = min(2, len((estilo.get("spec") or {}).get("personagens") or []))
    cabem = midia_ia.imagens_que_cabem(referencias=refs)
    if cabem < cenas:
        return (f"A cota grátis de imagem de hoje só dá para {cabem} imagem(ns), e o vídeo tem "
                f"{cenas} cenas. Ela volta {_quando_volta_a_cota_de_imagem()}.")
    teto = midia_ia.vozes_por_dia()
    usadas = midia_ia.uso()["vozes"]
    if teto is not None and usadas >= teto:
        return (f"O teto de {teto} narrações por dia (GEMINI_TTS_CALLS_DAILY) já foi usado "
                "hoje. Ele volta à meia-noite do Pacífico.")
    if teto is not None and usadas + chamadas_de_voz > teto:
        return (f"A narração do episódio precisa de {chamadas_de_voz} chamadas de voz, e o teto "
                f"de {teto} por dia (GEMINI_TTS_CALLS_DAILY) só tem {teto - usadas} hoje. Ele "
                "volta à meia-noite do Pacífico.")
    return None


def _copiar_referencias(estilo: dict, pasta: str) -> dict:
    """As imagens dos personagens vao para a pasta do job: editar o estilo no
    meio (trocar a imagem de alguem) nao muda um video em andamento."""
    destino = os.path.join(pasta, "referencias")
    os.makedirs(destino, exist_ok=True)
    saida = {}
    for pid, caminho in criacoes.referencias(estilo["id"], estilo["spec"]).items():
        shutil.copyfile(caminho, os.path.join(destino, f"{pid}.png"))
        saida[pid] = f"referencias/{pid}.png"
    return saida


def _comando_da_criacao(pasta: str) -> list:
    return [sys.executable, "-u", "criar_video.py", "--pasta", pasta]


@app.get("/api/canais/{canal_id}/estilo")
async def ver_estilo(canal_id: str):
    """O estilo de criacao do canal (null quando ainda nao tem), o padrao de um
    estilo novo, as listas do editor e o que da para criar hoje."""
    if not canais.id_valido(canal_id):
        raise HTTPException(status_code=404, detail="Canal nao encontrado")
    try:
        if await canais.obter(canal_id) is None:
            raise HTTPException(status_code=404, detail="Canal nao encontrado")
        estilo = await criacoes.estilo_do_canal(canal_id)
    except HTTPException:
        raise
    except Exception as e:
        raise _erro_do_estilo(e)
    return {"estilo": estilo, "padrao": estilos.padrao(), "catalogo": _catalogo_da_criacao(),
            "midia": midia_ia.disponivel(), "cota": _cota_de_midia(),
            "pode_criar": _por_que_nao_cria(estilo),
            # O episodio longo (7.8) tem a cota conferida pela duracao que a
            # pessoa escolher, na tela: aqui vai o resto (estilo, chaves).
            "pode_criar_episodio": _por_que_nao_cria(estilo, cenas=0)}


@app.get("/api/canais/{canal_id}/historias")
async def ver_historias(canal_id: str):
    """As historias de varios episodios do canal (7.8), da mais recente para a
    mais antiga, para a tela escolher em qual continuar."""
    if not canais.id_valido(canal_id):
        raise HTTPException(status_code=404, detail="Canal nao encontrado")
    try:
        if await canais.obter(canal_id) is None:
            raise HTTPException(status_code=404, detail="Canal nao encontrado")
        historias = await criacoes.historias_do_canal(canal_id)
    except HTTPException:
        raise
    except Exception as e:
        raise _erro_do_estilo(e)
    return {"historias": historias}


@app.put("/api/canais/{canal_id}/estilo")
async def salvar_estilo(canal_id: str, request: Request):
    """Grava o estilo: `{spec}`. A imagem de cada personagem nao vem daqui (so
    pelas rotas dela); o nome que vier e conferido contra o disco."""
    corpo = await _corpo_json(request)
    try:
        estilo = await criacoes.salvar_estilo(canal_id, corpo.get("spec"))
    except Exception as e:
        raise _erro_do_estilo(e)
    return {"estilo": estilo, "pode_criar": _por_que_nao_cria(estilo)}


@app.post("/api/canais/{canal_id}/estilo/personagens/{personagem_id}/gerar")
async def gerar_personagem(canal_id: str, personagem_id: str, request: Request):
    """Gera a imagem de referencia do personagem (uma imagem da cota do dia). A
    pessoa olha: se nao gostar, gera de novo; se gostar, fica."""
    _exigir_json(request)
    if not canais.id_valido(canal_id):
        raise HTTPException(status_code=404, detail="Canal nao encontrado")
    try:
        doc, personagem = await criacoes.personagem_e_estilo(canal_id, personagem_id)
        png = await asyncio.to_thread(criacoes.gerar_ficha, doc, personagem)
        estilo = await criacoes.guardar_ficha(canal_id, personagem_id, png)
    except Exception as e:
        raise _erro_do_estilo(e)
    print(f"🧑‍🎨 Personagem {personagem['nome']}: imagem de referencia nova")
    return {"estilo": estilo, "pode_criar": _por_que_nao_cria(estilo), "cota": _cota_de_midia()}


@app.post("/api/canais/{canal_id}/estilo/personagens/{personagem_id}/imagem")
async def enviar_personagem(canal_id: str, personagem_id: str, request: Request):
    """A imagem do personagem enviada pela pessoa: `{imagem: <data URL>}`. JSON,
    e nao multipart, pelo mesmo motivo do avatar do canal: pedido JSON de outra
    origem passa pelo CORS."""
    corpo = await _corpo_json(request)
    if not canais.id_valido(canal_id):
        raise HTTPException(status_code=404, detail="Canal nao encontrado")
    imagem = corpo.get("imagem")
    achou = re.match(r"^data:image/(png|jpeg|webp);base64,(.+)$", imagem or "", re.S)
    if not achou:
        raise HTTPException(status_code=400, detail="Mande a imagem em PNG, JPEG ou WebP.")
    try:
        dados = base64.b64decode(achou.group(2), validate=False)
        estilo = await criacoes.enviar_personagem(canal_id, personagem_id, dados)
    except (ValueError, TypeError) as e:
        if isinstance(e, criacoes.EstiloError):
            raise HTTPException(status_code=400, detail=str(e))
        raise HTTPException(status_code=400, detail="A imagem veio corrompida.")
    except Exception as e:
        raise _erro_do_estilo(e)
    return {"estilo": estilo, "pode_criar": _por_que_nao_cria(estilo)}


#: As amostras de voz ja geradas: ouvir de novo a mesma voz com o mesmo tom nao
#: gasta outra narracao da cota do dia.
def _pasta_das_amostras() -> str:
    return os.path.join(criacoes.pasta_de_dados(), "estilos", "amostras")


_AMOSTRA = {
    "pt": "Olá! Esta é a voz do seu canal. Era uma vez uma história que começava assim...",
    "en": "Hello! This is your channel's voice. Once upon a time, a story began like this...",
    "es": "¡Hola! Esta es la voz de tu canal. Había una vez una historia que empezaba así...",
}


@app.post("/api/canais/{canal_id}/estilo/ouvir")
async def ouvir_voz(canal_id: str, request: Request):
    """Uma amostra curta da voz e do tom, em WAV: `{voz, instrucao}`. Gasta uma
    narracao da cota do Gemini na primeira vez; a mesma amostra fica guardada."""
    corpo = await _corpo_json(request)
    voz = str(corpo.get("voz") or "")
    if voz not in midia_ia.NOMES_DAS_VOZES:
        raise HTTPException(status_code=400, detail="Essa voz não existe.")
    instrucao = re.sub(r"\s+", " ", str(corpo.get("instrucao") or "")).strip()
    if len(instrucao) > estilos.INSTRUCAO_DE_VOZ_MAX:
        raise HTTPException(status_code=400, detail="O jeito de falar ficou longo demais.")
    try:
        canal = await canais.obter(canal_id) if canais.id_valido(canal_id) else None
    except Exception as e:
        raise _erro_do_estilo(e)
    if canal is None:
        raise HTTPException(status_code=404, detail="Canal nao encontrado")
    idioma = (canal.get("language") or "pt").split("-")[0].lower()
    texto = _AMOSTRA.get(idioma, _AMOSTRA["pt"])
    chave = hashlib.sha256(f"{voz}\n{instrucao}\n{texto}".encode("utf-8")).hexdigest()[:24]
    caminho = os.path.join(_pasta_das_amostras(), f"{chave}.wav")
    if not os.path.isfile(caminho):
        try:
            audio = await asyncio.to_thread(midia_ia.narrar, texto, voz=voz, instrucao=instrucao)
        except Exception as e:
            raise _erro_do_estilo(e)
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        with open(caminho + ".tmp", "wb") as f:
            f.write(audio.wav)
        os.replace(caminho + ".tmp", caminho)
    with open(caminho, "rb") as f:
        return Response(content=f.read(), media_type="audio/wav")


def _enfileirar_criacao(job_id: str, pasta: str, tenant_id: str, canal_id: Optional[str],
                        ideia: str, logs: list) -> None:
    env = os.environ.copy()
    env.setdefault("PYTHONIOENCODING", "utf-8")
    cmd = _comando_da_criacao(pasta)
    jobs[job_id] = {
        'status': 'queued', 'kind': 'criacao', 'created_at': time.time(),
        'logs': LinhasDoLog(logs), 'cmd': cmd, 'env': env, 'output_dir': pasta,
        'user_id': None, 'reservation_id': None, 'watermark': False,
        'webhook_url': None, 'webhook_secret': None, 'base_url': None,
        'tenant_id': tenant_id, 'channel_id': canal_id,
    }
    _write_resume_manifest(job_id, cmd, 2, None, None, watermark=False,
                           tenant_id=tenant_id, env_do_job={})
    _enqueue_job(job_id, 2)


#: Dois pedidos do mesmo episodio ao mesmo tempo (dois cliques) leriam o mesmo
#: "ultimo episodio" e sairiam com o mesmo numero: o numero e o registro no
#: banco acontecem sob esta trava.
_TRAVA_DOS_EPISODIOS = asyncio.Lock()


def _episodio_do_corpo(corpo: dict) -> Optional[dict]:
    """O que o pedido diz do episodio longo (7.8): `{duracao_s, cenas,
    historia}`, com a historia so pelo nome -- ou None no video curto.
    Levanta 400 com a frase para a tela."""
    formato = str(corpo.get("formato") or "curto").strip().lower()
    if formato not in ("curto", "longo"):
        raise HTTPException(status_code=400, detail="formato: curto ou longo.")
    if formato != "longo":
        return None
    try:
        minutos = float(corpo.get("duracao_min"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400,
                            detail="Diga quantos minutos o episódio tem (duracao_min).")
    duracao_s = int(round(minutos * 60))
    if not estilos.DURACAO_LONGA_MIN <= duracao_s <= estilos.DURACAO_LONGA_MAX:
        raise HTTPException(status_code=400, detail=(
            f"O episódio tem de {estilos.DURACAO_LONGA_MIN // 60} a "
            f"{estilos.DURACAO_LONGA_MAX // 60} minutos."))
    bruto = re.sub(r"\s+", " ", str(corpo.get("historia") or "")).strip()
    if len(bruto) > estilos.HISTORIA_MAX:
        raise HTTPException(status_code=400, detail=(
            f"O nome da história pode ter no máximo {estilos.HISTORIA_MAX} caracteres."))
    return {"duracao_s": duracao_s, "cenas": estilos.cenas_do_longo(duracao_s),
            "historia": estilos.nome_da_historia(bruto) or None}


async def _historia_do_episodio(canal_id: str, nome: Optional[str]) -> Optional[dict]:
    """A historia que o episodio novo continua: `{nome, episodio,
    anteriores}`. Recusa (400) enquanto o episodio anterior nao terminou: o
    novo continua do RESUMO dele, que so existe no fim do job."""
    if not nome:
        return None
    try:
        feitos = await criacoes.episodios_da_historia(canal_id, nome)
    except Exception as e:
        raise _erro_do_estilo(e)
    parado = next((e for e in feitos if not e["pronto"]), None)
    if parado:
        raise HTTPException(status_code=400, detail=(
            f"O episódio {parado['episodio']} de “{parado['historia'] or nome}” ainda não "
            "terminou. Continue (ou apague) esse episódio antes de criar o próximo: o novo "
            "continua do resumo dele."))
    return {"nome": feitos[-1]["historia"] if feitos else nome,
            "episodio": max([e["episodio"] for e in feitos] or [0]) + 1,
            "anteriores": [{"episodio": e["episodio"], "titulo": e["titulo"],
                            "resumo": e["resumo"]} for e in feitos]}


@app.post("/api/criacoes")
async def criar_video_por_ia(request: Request):
    """Cria um video por IA no estilo do canal: `{channel_id, ideia}`. Sem
    ideia, o roteiro inventa uma nova, sem repetir os temas do canal.

    O episodio longo (7.8) vem com `formato: "longo"`, `duracao_min` (2 a 10)
    e, opcional, `historia`: o nome da historia de varios episodios que ele
    continua (um nome novo comeca uma historia no episodio 1)."""
    corpo = await _corpo_json(request)
    canal_id = str(corpo.get("channel_id") or "").strip()
    ideia = re.sub(r"\s+", " ", str(corpo.get("ideia") or "")).strip()
    if len(ideia) > 500:
        raise HTTPException(status_code=400, detail="A ideia pode ter no máximo 500 caracteres.")
    if not canais.id_valido(canal_id):
        raise HTTPException(status_code=400,
                            detail="Escolha o canal: o estilo do vídeo é o do canal.")
    episodio = _episodio_do_corpo(corpo)
    try:
        canal = await canais.obter(canal_id)
        if canal is None:
            raise HTTPException(status_code=404, detail="Canal nao encontrado")
        estilo = await criacoes.estilo_do_canal(canal_id)
    except HTTPException:
        raise
    except Exception as e:
        raise _erro_do_estilo(e)
    if episodio:
        motivo = _por_que_nao_cria(
            estilo, cenas=episodio["cenas"],
            chamadas_de_voz=_chamadas_de_voz_do_episodio(episodio["duracao_s"]))
    else:
        motivo = _por_que_nao_cria(estilo)
    if motivo:
        raise HTTPException(status_code=400, detail=motivo)
    # A receita de IA do canal (7.7) passa pela mesma porta, e diz quem pediu:
    # e por isso que o fim do job sabe para qual receita voltar.
    receita_id = corpo.get("receita_id") or None
    if receita_id is not None:
        receita = await automacao.receita_por_id(str(receita_id)) \
            if canais.id_valido(str(receita_id)) else None
        if receita is None or receita.kind != "ia" or receita.channel_id != canal_id:
            raise HTTPException(status_code=400, detail="receita_id não é a receita de IA deste canal.")

    async with _TRAVA_DOS_EPISODIOS:
        historia = await _historia_do_episodio(canal_id, (episodio or {}).get("historia"))
        return await _enfileirar_pedido_de_criacao(canal, estilo, ideia, receita_id,
                                                   episodio, historia)


async def _enfileirar_pedido_de_criacao(canal: dict, estilo: dict, ideia: str,
                                        receita_id: Optional[str], episodio: Optional[dict],
                                        historia: Optional[dict]) -> dict:
    canal_id = canal["id"]
    tenant_id = db.tenant_atual()
    job_id = str(uuid.uuid4())
    pasta = os.path.join(OUTPUT_DIR, job_id)
    os.makedirs(pasta, exist_ok=True)
    try:
        referencias = _copiar_referencias(estilo, pasta)
    except OSError as e:
        shutil.rmtree(pasta, ignore_errors=True)
        raise HTTPException(status_code=500,
                            detail=f"Nao deu para copiar as imagens dos personagens: {e}")
    pedido = {
        "estilo": estilo["spec"], "estilo_id": estilo["id"], "canal_id": canal_id,
        "ideia": ideia, "idioma": canal.get("language") or "pt-BR",
        "referencias": referencias, "receita_id": receita_id,
        # Os temas mais recentes primeiro; o roteiro recebe no maximo 30.
        "ja_feitos": await criacoes.temas_do_canal(canal_id),
    }
    preliminar = None
    if episodio:
        pedido.update({"formato": "longo", "duracao_s": episodio["duracao_s"],
                       "cenas": episodio["cenas"], "historia": historia})
        # O episodio ja nasce no banco com a historia e o numero: e o que faz o
        # proximo pedido saber que este existe (e esperar ele terminar).
        preliminar = {"formato": "longo"}
        if historia:
            preliminar.update({"historia": historia["nome"], "episodio": historia["episodio"]})
    source_id = await job_registry.registrar_fonte(
        adapter="ia", entrada=(f"ia: {ideia}" if ideia else "ia: ideia nova")[:500])
    if source_id and await job_registry.registrar_job(job_id, source_id):
        await canais.ligar_job(job_id, canal_id)
    await criacoes.registrar_criacao(job_id, canal_id, ideia, roteiro=preliminar)

    # O pedido na pasta e a fila, SEM `await` entre os dois: uma pasta com o
    # `criacao.json` e sem manifesto e o que o `_recover_jobs_from_disk` le como
    # video parado, e uma listagem de projetos no meio o poria na lista como
    # "falhou" antes de ele comecar.
    with open(os.path.join(pasta, ARQUIVO_DA_CRIACAO), "w", encoding="utf-8") as f:
        json.dump(pedido, f, ensure_ascii=False, indent=2)
    _gravar_tenant_do_job(pasta, tenant_id)
    _gravar_canal_do_job(pasta, canal_id)
    print(f"🎨 [criacao] job={job_id} canal={canal['name']} ideia={ideia[:80]!r}"
          + (f" episodio={episodio['duracao_s']}s" if episodio else ""))
    if episodio:
        quem = (f"Episódio {historia['episodio']} de “{historia['nome']}”" if historia
                else "Episódio")
        primeira = (f"{quem} na fila: {episodio['duracao_s'] // 60} minutos, "
                    f"{episodio['cenas']} cenas, no estilo do canal {canal['name']}.")
    else:
        primeira = f"Vídeo de IA na fila, no estilo do canal {canal['name']}."
    _enfileirar_criacao(job_id, pasta, tenant_id, canal_id, ideia, [primeira])
    return {"job_id": job_id, "status": "queued",
            **({"episodio": historia["episodio"]} if historia else {})}


def _o_que_falta_para_continuar(pasta: str, pedido: dict) -> Optional[str]:
    """O que impede uma criacao parada de continuar agora: a chave, ou a cota
    do dia para as imagens que AINDA faltam (as prontas nao contam)."""
    import criar_video
    disponivel = midia_ia.disponivel()
    if not disponivel["imagem"]:
        return ("Falta a chave da Cloudflare (o token e o ID da conta) em Configurações → "
                "Chaves de IA: é ela que faz as imagens grátis.")
    if not disponivel["voz"]:
        return ("Falta a chave do Gemini em Configurações → Chaves de IA: é ela que faz a "
                "narração grátis.")
    estilo = pedido.get("estilo") if isinstance(pedido.get("estilo"), dict) else {}
    roteiro = _ler_json_da_pasta(os.path.basename(pasta), criar_video.ARQUIVO_DO_ROTEIRO)
    episodio = criar_video.episodio_do_pedido(pedido)
    cenas = (len((roteiro or {}).get("cenas") or [])
             or int((episodio or {}).get("cenas") or estilo.get("cenas") or 0))
    faltam = sum(1 for i in range(cenas) if criar_video.arquivo_da_cena(pasta, i) is None)
    cabem = midia_ia.imagens_que_cabem(referencias=min(2, len(estilo.get("personagens") or [])))
    if faltam > cabem:
        return (f"A cota grátis de imagem de hoje só dá para {cabem} imagem(ns), e faltam "
                f"{faltam}. Ela volta {_quando_volta_a_cota_de_imagem()}.")
    teto = midia_ia.vozes_por_dia()
    if teto is None or os.path.isfile(os.path.join(pasta, criar_video.ARQUIVO_DA_VOZ)):
        return None
    # A voz que falta: uma chamada no video curto; no episodio, os blocos que
    # ainda nao estao na pasta (os prontos nao gastam de novo).
    chamadas = 1
    if episodio:
        blocos = (estilos.blocos_de_narracao(roteiro) if roteiro
                  else [None] * _chamadas_de_voz_do_episodio(episodio["duracao_s"]))
        chamadas = sum(1 for k in range(len(blocos)) if not os.path.isfile(
            os.path.join(pasta, criar_video.ARQUIVO_DO_BLOCO.format(k + 1))))
    usadas = midia_ia.uso()["vozes"]
    if chamadas and usadas >= teto:
        return (f"O teto de {teto} narrações por dia (GEMINI_TTS_CALLS_DAILY) já foi usado "
                "hoje. Ele volta à meia-noite do Pacífico.")
    if usadas + chamadas > teto:
        return (f"Faltam {chamadas} chamadas de voz da narração, e o teto de {teto} por dia "
                f"(GEMINI_TTS_CALLS_DAILY) só tem {teto - usadas} hoje. Ele volta à "
                "meia-noite do Pacífico.")
    return None


@app.post("/api/criacoes/{job_id}/continuar")
async def continuar_criacao(job_id: str, request: Request):
    """Uma criacao que parou (a cota do dia acabou, a rede caiu) volta para a
    fila e continua do primeiro passo que falta: o roteiro, as imagens e a voz
    que ja sairam ficam na pasta e nao gastam cota de novo."""
    _exigir_json(request)
    if not _e_criacao(job_id):
        raise HTTPException(status_code=404, detail="Esse vídeo de IA não existe.")
    pasta = os.path.join(OUTPUT_DIR, job_id)
    job = jobs.get(job_id) or _job_view_from_disk(job_id) or {
        'tenant_id': _tenant_do_disco(pasta), 'user_id': None}
    await _assert_job_owner(request, job)
    if job_id in _job_processes or (jobs.get(job_id) or {}).get('status') in ('queued', 'processing'):
        raise HTTPException(status_code=409, detail="Esse vídeo já está sendo feito.")
    if glob.glob(os.path.join(pasta, "*_metadata.json")):
        raise HTTPException(status_code=409, detail="Esse vídeo já está pronto.")
    try:
        with open(os.path.join(pasta, ARQUIVO_DA_CRIACAO), encoding="utf-8") as f:
            pedido = json.load(f)
    except (OSError, ValueError):
        raise HTTPException(status_code=409, detail="O pedido deste vídeo se perdeu.")
    falta = _o_que_falta_para_continuar(pasta, pedido)
    if falta:
        raise HTTPException(status_code=400, detail=falta)
    _cancelled_jobs.discard(job_id)
    _enfileirar_criacao(job_id, pasta, _tenant_do_disco(pasta), _canal_do_disco(pasta),
                        pedido.get("ideia") or "",
                        ["▶️ Continuando o vídeo de onde parou."])
    await job_registry.marcar_job(job_id, status="queued")
    return {"job_id": job_id, "status": "queued"}


# --- A compilacao dos cortes (etapa 7.8) --------------------------------------------
# Um video horizontal longo feito dos cortes que a pessoa escolheu, de um ou de
# varios projetos. As regras moram em `compilacao.py`; o job e o
# `compilar_video.py`, com a fila, a barra, a retomada e a publicacao de sempre.

ARQUIVO_DA_COMPILACAO = compilacao.ARQUIVO_DO_PEDIDO


def _e_compilacao(job_id: str) -> bool:
    return bool(_JOB_ID_RE.match(job_id or "")) and os.path.isfile(
        os.path.join(OUTPUT_DIR, job_id, ARQUIVO_DA_COMPILACAO))


def _compilacao_do_projeto(job_id: str) -> Optional[dict]:
    """O que a lista e a tela mostram de uma compilacao: o titulo pedido e de
    quantos cortes e projetos ela e feita. Le so o pedido."""
    if not _e_compilacao(job_id):
        return None
    pedido = _ler_json_da_pasta(job_id, ARQUIVO_DA_COMPILACAO) or {}
    trechos = [t for t in pedido.get("trechos") or [] if isinstance(t, dict)]
    # `trechos` conta CORTES: um corte re-editado vem em varios pedacos.
    return {"titulo": pedido.get("titulo") or None,
            "trechos": compilacao.quantos_cortes(trechos),
            "projetos": len({t.get("job_id") for t in trechos if t.get("job_id")}),
            "duracao_s": pedido.get("duracao_s")}


def _compilacao_parada(job_path: str) -> dict:
    """A compilacao que parou antes do fim, lida do disco (o reinicio apagou a
    memoria). Montar de novo refaz o video inteiro: nada ali gasta cota."""
    try:
        criado = os.path.getmtime(os.path.join(job_path, ARQUIVO_DA_COMPILACAO))
    except OSError:
        criado = None
    return {
        'status': 'failed', 'kind': 'compilacao', 'created_at': criado,
        'logs': LinhasDoLog(["⏸️ Esta compilação parou antes de terminar (ela falhou, ou o "
                             "programa foi fechado no meio). Use \"montar de novo\"."]),
        'output_dir': job_path, 'user_id': None,
        'tenant_id': _tenant_do_disco(job_path), 'channel_id': _canal_do_disco(job_path),
        'result': None,
    }


def _palavras_do_trecho(transcricao: Optional[dict], inicio: float, fim: float) -> list:
    """As palavras da transcricao do projeto entre `inicio` e `fim`, no tempo
    do trecho (0 e o comeco dele)."""
    saida = []
    for seg in (transcricao or {}).get("segments") or []:
        for w in seg.get("words") or []:
            try:
                ini, fi = float(w["start"]), float(w["end"])
            except (KeyError, TypeError, ValueError):
                continue
            if inicio <= ini < fim:
                saida.append({"word": w.get("word") or "", "start": round(ini - inicio, 3),
                              "end": round(min(fi, fim) - inicio, 3)})
    return saida


def _recorte_limpo(pasta: str, limpo: str) -> Optional[str]:
    """O arquivo da ultima re-edicao de um corte no editor, SEM legenda nem
    gancho (`recut_<ts>_<id>_<limpo>`; os derivados comecam por `subtitled_`
    e `hooked_`), ou None."""
    try:
        achados = glob.glob(os.path.join(pasta, f"recut_*_{glob.escape(limpo)}"))
    except Exception:
        return None
    return max(achados, key=os.path.getmtime) if achados else None


def _trechos_do_corte(job_id: str, indice: int) -> list:
    """Um corte como trechos da compilacao: da ORIGEM deitada quando ela ainda
    esta no disco, ou do proprio corte vertical (o limpo, sem legenda nem
    gancho). Levanta 400 dizendo qual corte e por que.

    **Um corte re-editado no editor entra pelos trechos da edicao** (a
    `recipe`), e nao pela faixa `start`/`end` -- ela so COBRE os trechos, e
    inclui o que a pessoa tirou. Da origem, um pedaco por trecho; sem ela, o
    arquivo limpo da edicao, ou o corte limpo original nos trechos que cabem
    nele. O primeiro pedaco leva o titulo; os seguintes, `continua`."""
    pasta = os.path.join(OUTPUT_DIR, job_id)
    metas = glob.glob(os.path.join(pasta, "*_metadata.json"))
    try:
        with open(metas[0], encoding="utf-8") as f:
            data = json.load(f)
    except (IndexError, OSError, ValueError):
        raise HTTPException(status_code=400,
                            detail=f"O projeto {job_id[:8]} ainda não tem cortes prontos.")
    shorts = data.get("shorts") or []
    if not 0 <= indice < len(shorts) or not isinstance(shorts[indice], dict):
        raise HTTPException(status_code=400, detail=(
            f"O corte {indice + 1} não existe no projeto {job_id[:8]}."))
    clip = shorts[indice]
    titulo = (clip.get("video_title_for_youtube_short") or clip.get("title") or "").strip()
    if clip.get("formato") == "longo":
        raise HTTPException(status_code=400, detail=(
            f"“{titulo or 'Este vídeo'}” já é um vídeo longo: ele não entra numa compilação."))
    try:
        segmentos, faixa = _clip_recipe_parts(clip)
        segmentos = [{"start": float(x["start"]), "end": float(x["end"])} for x in segmentos
                     if float(x["end"]) > float(x["start"])]
        faixa = {"start": float(faixa["start"]), "end": float(faixa["end"])}
    except (KeyError, TypeError, ValueError):
        segmentos, faixa = [], {"start": 0.0, "end": 0.0}
    if not segmentos:
        raise HTTPException(status_code=400, detail=(
            f"O corte {indice + 1} (“{titulo or 'sem título'}”) não tem duração."))
    transcricao = data.get("transcript")

    def pedaco(k, arquivo, inicio, fim, palavras, vertical):
        return {"job_id": job_id, "clip": indice, "titulo": titulo if k == 0 else "",
                "continua": k > 0, "palavras": palavras, "arquivo": os.path.abspath(arquivo),
                "corte_inicio": round(max(0.0, inicio), 3), "corte_fim": round(fim, 3),
                "vertical": vertical}

    origem = None if _e_criacao(job_id) else _locate_source(job_id)
    if origem:
        return [pedaco(k, origem, x["start"], x["end"],
                       _palavras_do_trecho(transcricao, x["start"], x["end"]), False)
                for k, x in enumerate(segmentos)]
    nome_base = os.path.basename(metas[0]).replace("_metadata.json", "")
    limpo_nome = f"{nome_base}_clip_{indice + 1}.mp4"
    if (clip.get("recipe") or {}).get("segments"):
        editado = _recorte_limpo(pasta, limpo_nome)
        if editado:
            total = recut.total_duration(segmentos)
            virtual = recut.virtual_transcript(transcricao or {}, segmentos)
            return [pedaco(0, editado, 0.0, total, _palavras_do_trecho(virtual, 0.0, total),
                           True)]
    limpo = os.path.join(pasta, limpo_nome)
    if not os.path.isfile(limpo):
        raise HTTPException(status_code=400, detail=(
            f"O corte {indice + 1} (“{titulo or 'sem título'}”) não tem mais o vídeo de "
            "origem nem o arquivo do corte."))
    if not recut.within_range(segmentos, faixa["start"], faixa["end"]):
        raise HTTPException(status_code=400, detail=(
            f"O corte {indice + 1} (“{titulo or 'sem título'}”) foi re-editado com trechos "
            "fora do corte original, e nem o vídeo de origem nem o arquivo da edição estão "
            "mais no disco."))
    no_arquivo = recut.rebase_segments(segmentos, faixa["start"], faixa["end"])
    return [pedaco(k, limpo, r["start"], r["end"],
                   _palavras_do_trecho(transcricao, x["start"], x["end"]), True)
            for k, (x, r) in enumerate(zip(segmentos, no_arquivo))]


def _comando_da_compilacao(pasta: str) -> list:
    return [sys.executable, "-u", "compilar_video.py", "--pasta", pasta]


def _enfileirar_compilacao(job_id: str, pasta: str, tenant_id: str, canal_id: Optional[str],
                           logs: list) -> None:
    env = os.environ.copy()
    env.setdefault("PYTHONIOENCODING", "utf-8")
    cmd = _comando_da_compilacao(pasta)
    jobs[job_id] = {
        'status': 'queued', 'kind': 'compilacao', 'created_at': time.time(),
        'logs': LinhasDoLog(logs), 'cmd': cmd, 'env': env, 'output_dir': pasta,
        'user_id': None, 'reservation_id': None, 'watermark': False,
        'webhook_url': None, 'webhook_secret': None, 'base_url': None,
        'tenant_id': tenant_id, 'channel_id': canal_id,
    }
    _write_resume_manifest(job_id, cmd, 2, None, None, watermark=False,
                           tenant_id=tenant_id, env_do_job={})
    _enqueue_job(job_id, 2)


@app.post("/api/compilacoes")
async def criar_compilacao(request: Request):
    """A compilacao horizontal dos cortes escolhidos (7.8): `{titulo, cortes:
    [{job_id, clip}], descricao?, channel_id?, legenda?}`, na ordem em que os
    cortes vem. Sem IA: nada aqui gasta cota."""
    corpo = await _corpo_json(request)
    titulo = re.sub(r"\s+", " ", str(corpo.get("titulo") or "")).strip()
    if not titulo:
        raise HTTPException(status_code=400,
                            detail="Dê um título à compilação: é o título do vídeo no YouTube.")
    if len(titulo) > compilacao.TITULO_MAX:
        raise HTTPException(status_code=400, detail=(
            f"O título pode ter no máximo {compilacao.TITULO_MAX} caracteres."))
    descricao = str(corpo.get("descricao") or "").strip()
    if len(descricao) > compilacao.DESCRICAO_MAX:
        raise HTTPException(status_code=400, detail=(
            f"A descrição pode ter no máximo {compilacao.DESCRICAO_MAX} caracteres."))
    legenda = str(corpo.get("legenda") or "limpo")
    if legenda not in estilos.LEGENDAS:
        raise HTTPException(status_code=400,
                            detail=f"legenda: uma de {', '.join(estilos.LEGENDAS)}.")
    canal_id = corpo.get("channel_id") or None
    canal = None
    if canal_id is not None:
        if not canais.id_valido(str(canal_id)):
            raise HTTPException(status_code=400, detail="channel_id invalido")
        try:
            canal = await canais.obter(str(canal_id))
        except Exception as e:
            raise _erro_do_canal(e)
        if canal is None:
            raise HTTPException(status_code=404, detail="Canal nao encontrado")
    cortes = corpo.get("cortes")
    if not isinstance(cortes, list) or not cortes:
        raise HTTPException(status_code=400, detail="Escolha os cortes da compilação.")
    if len(cortes) > compilacao.TRECHOS_MAX:
        raise HTTPException(status_code=400, detail=(
            f"No máximo {compilacao.TRECHOS_MAX} cortes numa compilação."))
    trechos = []
    for item in cortes:
        job_id_do_corte = str((item or {}).get("job_id") or "") if isinstance(item, dict) else ""
        try:
            indice = int((item or {}).get("clip"))
        except (TypeError, ValueError, AttributeError):
            raise HTTPException(status_code=400, detail="Cada corte é {job_id, clip}.")
        if not _JOB_ID_RE.match(job_id_do_corte):
            raise HTTPException(status_code=400, detail="Cada corte é {job_id, clip}.")
        registro = jobs.get(job_id_do_corte) or _job_view_from_disk(job_id_do_corte)
        if registro is None:
            raise HTTPException(status_code=404, detail="Projeto nao encontrado")
        # O corte de outro tenant e 404, como em toda rota de projeto.
        await _assert_job_owner(request, registro)
        trechos.extend(_trechos_do_corte(job_id_do_corte, indice))
    try:
        plano = compilacao.planejar(trechos)
    except compilacao.CompilacaoInvalida as e:
        raise HTTPException(status_code=400, detail=str(e))

    idioma = (canal or {}).get("language") or "pt-BR"
    creditos = []
    for projeto in dict.fromkeys(t["job_id"] for t in plano):
        origem = licencas.ler_origem(os.path.join(OUTPUT_DIR, projeto))
        linha = licencas.credito(origem, (origem or {}).get("idioma") or idioma)
        if linha:
            creditos.append(linha)
    tenant_id = db.tenant_atual()
    job_id = str(uuid.uuid4())
    pasta = os.path.join(OUTPUT_DIR, job_id)
    os.makedirs(pasta, exist_ok=True)
    total = compilacao.duracao_total(plano)
    projetos = len({t["job_id"] for t in plano})
    n_cortes = compilacao.quantos_cortes(plano)
    pedido = {"titulo": titulo, "descricao": descricao, "legenda": legenda,
              "canal_id": (canal or {}).get("id"), "idioma": idioma, "hashtags": [],
              "creditos": creditos, "duracao_s": total,
              "trechos": [{k: t[k] for k in ("job_id", "clip", "arquivo", "corte_inicio",
                                             "corte_fim", "titulo", "palavras", "vertical",
                                             "continua")}
                          for t in plano]}
    source_id = await job_registry.registrar_fonte(
        adapter="compilacao", entrada=f"compilação: {n_cortes} cortes de {projetos} projeto(s)")
    if source_id and await job_registry.registrar_job(job_id, source_id) and canal:
        await canais.ligar_job(job_id, canal["id"])
    # O pedido na pasta e a fila, sem `await` entre os dois (o motivo do
    # `/api/criacoes`: a pasta com pedido e sem manifesto e um job parado).
    with open(os.path.join(pasta, ARQUIVO_DA_COMPILACAO), "w", encoding="utf-8") as f:
        json.dump(pedido, f, ensure_ascii=False, indent=2)
    _gravar_tenant_do_job(pasta, tenant_id)
    if canal:
        _gravar_canal_do_job(pasta, canal["id"])
    print(f"🎬 [compilacao] job={job_id} {n_cortes} cortes de {projetos} projeto(s), "
          f"{total:.0f}s")
    _enfileirar_compilacao(job_id, pasta, tenant_id, (canal or {}).get("id"), [
        f"Compilação na fila: {n_cortes} cortes de {projetos} projeto(s), "
        f"{capitulos.tempo(total)} de vídeo."])
    return {"job_id": job_id, "status": "queued", "duracao_s": total}


@app.get("/api/jobs/{job_id}/cortes")
async def cortes_do_projeto(job_id: str, request: Request):
    """Os cortes prontos de um projeto, leves (sem o log do `/api/status`):
    o que a tela da compilacao (7.8) lista para escolher. Cada um diz se tem a
    origem deitada no disco -- sem ela, entra o proprio corte vertical."""
    if not _JOB_ID_RE.match(job_id or ""):
        raise HTTPException(status_code=404, detail="Projeto nao encontrado")
    registro = jobs.get(job_id) or _job_view_from_disk(job_id)
    if registro is None:
        raise HTTPException(status_code=404, detail="Projeto nao encontrado")
    await _assert_job_owner(request, registro)
    pasta = os.path.join(OUTPUT_DIR, job_id)
    metas = glob.glob(os.path.join(pasta, "*_metadata.json"))
    try:
        with open(metas[0], encoding="utf-8") as f:
            data = json.load(f)
    except (IndexError, OSError, ValueError):
        return {"cortes": [], "origem": False}
    origem = (not _e_criacao(job_id)) and _locate_source(job_id) is not None
    base = os.path.basename(metas[0]).replace("_metadata.json", "")
    saida = []
    for i, clip in enumerate(data.get("shorts") or []):
        if not isinstance(clip, dict):
            continue
        # A duracao do corte re-editado e a soma dos trechos da edicao, e nao a
        # faixa que os cobre: e o que ele leva para a compilacao.
        try:
            duracao = max(0.0, recut.total_duration(_clip_recipe_parts(clip)[0]))
        except (KeyError, TypeError, ValueError):
            duracao = 0.0
        arquivo = _canonical_clip_file(pasta, base, i)
        if not os.path.isfile(os.path.join(pasta, arquivo)):
            continue            # nao renderizou: nao entra numa compilacao
        saida.append({"clip": i, "duracao_s": round(duracao, 2),
                      "titulo": (clip.get("video_title_for_youtube_short")
                                 or clip.get("title") or "").strip(),
                      "video_url": f"/videos/{job_id}/{arquivo}",
                      "formato": clip.get("formato") or "curto"})
    return {"cortes": saida, "origem": origem}


@app.post("/api/compilacoes/{job_id}/refazer")
async def refazer_compilacao(job_id: str, request: Request):
    """Uma compilacao que parou (o programa fechou no meio, um arquivo sumiu e
    voltou) volta para a fila e e montada de novo, do comeco."""
    _exigir_json(request)
    if not _e_compilacao(job_id):
        raise HTTPException(status_code=404, detail="Essa compilação não existe.")
    pasta = os.path.join(OUTPUT_DIR, job_id)
    job = jobs.get(job_id) or _job_view_from_disk(job_id) or {
        'tenant_id': _tenant_do_disco(pasta), 'user_id': None}
    await _assert_job_owner(request, job)
    if job_id in _job_processes or (jobs.get(job_id) or {}).get('status') in ('queued', 'processing'):
        raise HTTPException(status_code=409, detail="Essa compilação já está sendo montada.")
    if glob.glob(os.path.join(pasta, "*_metadata.json")):
        raise HTTPException(status_code=409, detail="Essa compilação já está pronta.")
    _cancelled_jobs.discard(job_id)
    _enfileirar_compilacao(job_id, pasta, _tenant_do_disco(pasta), _canal_do_disco(pasta),
                           ["▶️ Montando a compilação de novo."])
    await job_registry.marcar_job(job_id, status="queued")
    return {"job_id": job_id, "status": "queued"}


async def _estilo_pronto_para_a_receita(canal_id: str) -> Optional[str]:
    """O que falta no ESTILO para a receita de IA rodar. Chave e cota ficam para
    cada volta do laco: podem chegar depois de a receita ser ligada."""
    estilo = await criacoes.estilo_do_canal(canal_id)
    if estilo is None:
        return "o canal ainda não tem estilo de criação (aba Criar do canal)"
    if estilo.get("falta"):
        return estilo["falta"]
    if estilo.get("sem_imagem"):
        return f"falta a imagem de referência de {', '.join(estilo['sem_imagem'])}"
    return None


def _entre_aspas(texto: Optional[str]) -> str:
    texto = (texto or "").strip()
    return f"“{texto[:80]}”" if texto else "o vídeo"


async def _cuidar_da_receita_ia(receita, canal: dict, tenant_id: str, agora: datetime) -> str:
    """Uma volta da receita de IA (7.7): um video de cada vez, o estoque do canal
    manda, e o video que parou continua de onde parou antes da proxima ideia."""
    try:
        spec = receitas.normalizar_ia(receita.spec_json)
    except receitas.ReceitaInvalida as e:
        return f"a receita está inválida: {e}"
    falta = await _estilo_pronto_para_a_receita(canal["id"])
    if falta:
        return f"a receita não pode rodar: {falta}"
    estado = dict(receita.state_json or {})
    criando = estado.get("criando") or None
    if criando:
        job_id = str(criando.get("job_id") or "")
        titulo = _entre_aspas(criando.get("ideia"))
        job = (jobs.get(job_id) or _job_view_from_disk(job_id)) if _JOB_ID_RE.match(job_id) else None
        status = (job or {}).get("status")
        if status in ("queued", "processing"):
            return f"criando {titulo}"
        if status == "completed":
            await _ia_depois_do_job(job_id)
            return (await automacao.estado_da_receita(receita.id)).get("situacao") or \
                f"{titulo} ficou pronto"
        pasta = os.path.join(OUTPUT_DIR, job_id)
        existe = bool(job_id) and _e_criacao(job_id)
        tentativas = int(criando.get("tentativas") or 1)
        if existe and status != "cancelled" and tentativas < receitas.TENTATIVAS_POR_VIDEO:
            pedido = _ler_json_da_pasta(job_id, ARQUIVO_DA_CRIACAO) or {}
            espera = _o_que_falta_para_continuar(pasta, pedido)
            if espera:
                return espera
            resposta = await _chamar_o_motor("POST", f"/api/criacoes/{job_id}/continuar",
                                             tenant_id, json={})
            if resposta.status_code == 200:
                await automacao.anotar(receita.id, criando={**criando, "tentativas": tentativas + 1})
                return f"continuando {titulo} de onde parou (tentativa {tentativas + 1})"
            try:
                detalhe = resposta.json().get("detail")
            except ValueError:
                detalhe = None
            return f"não consegui continuar {titulo}: {detalhe or resposta.status_code}"
        motivo = ("foi cancelado" if status == "cancelled" else
                  "foi apagado" if not existe else
                  f"parou {tentativas} vezes: " + (_job_error_text((job or {}).get("logs") or [])
                                                  or "o log do projeto diz o erro"))
        puladas = list(estado.get("puladas") or [])
        if criando.get("da_lista") and criando.get("ideia"):
            puladas.append(criando["ideia"])
        await automacao.anotar(receita.id, criando=None, puladas=puladas[-200:])
        print(f"🤖 Automacao ({canal['name']}): {titulo} {motivo[:200]}")
        if existe and status != "cancelled":
            # Apagado ou cancelado foi a pessoa; parar tres vezes, nao.
            _aviso_da_automacao(canal, canal["id"], "ideia",
                                f"o vídeo {titulo} parou {tentativas} vezes e foi pulado "
                                f"({_motivo_curto(motivo, 120)})", receita_id=receita.id,
                                tenant_id=tenant_id)
        return f"{titulo} {motivo[:200]}; a próxima volta cria o seguinte"

    agenda = canal["ajustes"]["agenda_efetiva"]
    estoque = await automacao.estoque_do_canal(canal["id"], agora)
    limite = max(1, agenda["por_dia"] * automacao.DIAS_DE_ESTOQUE)
    if estoque["total"] >= limite:
        if estoque["esperando_aprovacao"]:
            return (f"{estoque['esperando_aprovacao']} vídeo(s) esperando a sua aprovação; "
                    "a receita espera antes de criar mais")
        return (f"{estoque['agendados']} post(s) na agenda: dá para "
                f"{automacao.DIAS_DE_ESTOQUE} dias, a receita espera")

    dia = agora.astimezone(fuso_de_quem_usa.tz_do_tenant(tenant_id)).date().isoformat()
    hoje = estado.get("hoje") or {}
    feitos_hoje = int(hoje.get("criados") or 0) if hoje.get("dia") == dia else 0
    if feitos_hoje >= spec["ritmo"]["videos_por_dia"]:
        return "já criou os vídeos de hoje; volta amanhã"

    ideia, da_lista = receitas.proxima_ideia(spec, estado.get("feitas") or [],
                                             estado.get("puladas") or [])
    resposta = await _chamar_o_motor("POST", "/api/criacoes", tenant_id, json={
        "channel_id": canal["id"], "ideia": ideia, "receita_id": receita.id})
    try:
        dados = resposta.json()
    except ValueError:
        dados = {}
    if resposta.status_code == 200 and dados.get("job_id"):
        await automacao.anotar(
            receita.id, hoje={"dia": dia, "criados": feitos_hoje + 1},
            criando={"job_id": dados["job_id"], "ideia": ideia, "da_lista": da_lista,
                     "tentativas": 1, "desde": agora.isoformat(timespec="seconds")})
        print(f"🤖 Automacao ({canal['name']}): criando {_entre_aspas(ideia)} "
              f"-> projeto {dados['job_id']}")
        return f"criando {_entre_aspas(ideia) if ideia else 'um vídeo novo'}"
    detalhe = dados.get("detail") if isinstance(dados.get("detail"), str) \
        else f"HTTP {resposta.status_code}"
    return detalhe


async def _ia_depois_do_job(job_id: str) -> None:
    """O fim do video que a receita de IA mandou criar: a caixa de aprovacao
    (canal que pede) ou a agenda do canal, como o corte de uma receita (7.5).

    Idempotente (so age enquanto a receita ainda esta "criando" este job) e
    nunca levanta. Um video que parou fica para o laco, que continua de onde
    parou."""
    try:
        if not _e_criacao(job_id):
            return
        pedido = _ler_json_da_pasta(job_id, ARQUIVO_DA_CRIACAO) or {}
        receita_id = pedido.get("receita_id")
        if not receita_id:
            return
        job = jobs.get(job_id) or _job_view_from_disk(job_id) or {}
        status = job.get("status")
        if status in ("queued", "processing"):
            return
        receita = await automacao.receita_por_id(str(receita_id))
        if receita is None:
            return
        estado = dict(receita.state_json or {})
        criando = estado.get("criando") or {}
        if criando.get("job_id") != job_id:
            return
        ideia = criando.get("ideia")
        if status != "completed":
            motivo = _job_error_text(job.get("logs") or []) or (
                "cancelado" if status == "cancelled" else "o vídeo parou")
            await automacao.anotar(receita.id, situacao=(
                f"{_entre_aspas(ideia)} parou: {motivo[:200]}. A próxima volta continua "
                "de onde parou." if status != "cancelled" else
                f"{_entre_aspas(ideia)} foi cancelado"))
            return
        canal = await canais.obter(receita.channel_id)
        roteiro = _ler_json_da_pasta(job_id, "roteiro.json") or {}
        titulo = _entre_aspas(roteiro.get("titulo") or ideia)
        cortes = await _cortes_do_job(job_id)
        if not cortes:
            situacao = f"{titulo} ficou pronto, mas não entrou no banco; ele está nos projetos"
        elif canal and canal["requires_approval"]:
            novas = await automacao.criar_aprovacoes(canal["id"], [c.id for c in cortes])
            situacao = f"{titulo} esperando a sua aprovação"
            _aviso_de_aprovacao(canal, canal["id"], novas, roteiro.get("titulo") or ideia)
        else:
            indices = [int((c.rubric_json or {}).get("clip_index") or 0) for c in cortes]
            feito = await _agendar_cortes_no_canal(receita.channel_id, job_id, indices)
            situacao = feito["aviso"] or f"{titulo} na agenda do canal ({feito['agendados']} post(s))"
        feitas = list(estado.get("feitas") or [])
        if criando.get("da_lista") and ideia:
            feitas.append(ideia)
        await automacao.anotar(receita.id, criando=None, feitas=feitas[-500:], situacao=situacao,
                               ultimo_video={"titulo": roteiro.get("titulo") or ideia,
                                             "job_id": job_id,
                                             "quando": datetime.now(timezone.utc).isoformat()})
        print(f"🤖 Automacao: video de IA {job_id} pronto -- {situacao}")
    except Exception as e:
        print(f"⚠️  Automacao: o fim do video de IA {job_id} nao foi tratado ({e})")


# --- Fila de publicacao (Fase 3, bloco 3.5) ---------------------------------
# Junta o resolvedor da secao 6, as linhas de `clips` que o pipeline passou a
# gravar no 3.3 e as contas de plataforma. A partir daqui existe, fora da
# cabeca de quem publicou, a linha "este corte foi para este canal por este
# driver".

class ContaIn(BaseModel):
    platform: str
    handle: str
    driver_pref: str = "auto"
    credentials_ref: Optional[str] = None


class PublicarIn(BaseModel):
    job_id: str
    #: A conta, ou o canal -- um dos dois (ver `_contas_do_pedido`).
    account_id: Optional[str] = None
    channel_id: Optional[str] = None
    #: Os cortes a publicar, por indice. Vazio publica todos os do job.
    clips: Optional[List[int]] = None
    visibility: str = "private"
    scheduled_at: Optional[str] = None
    dry_run: bool = False


def _erro_da_fila(e: Exception) -> HTTPException:
    print(f"⚠️ Fila de publicacao: banco indisponivel ({e})")
    return HTTPException(
        status_code=503,
        detail="O banco nao respondeu. Rode `python db_seed.py` na pasta do "
               "projeto e tente de novo.")


@app.get("/api/contas")
async def listar_contas():
    """As contas de plataforma, com o driver que atenderia cada uma agora.

    `driver_agora` e `capabilities` vem juntos de proposito: e o que o painel
    usa para explicar por que um corte foi para a fila manual em vez de subir
    -- sem credencial, sem quota, ou porque a conta pediu.
    """
    try:
        return {"contas": await publish_queue.listar_contas(),
                # As que ESTE motor conhece: o site e publicado antes de o
                # programa de quem usa ser atualizado, e so oferece estas.
                "plataformas": list(plataformas.IDS),
                "preferencias": list(db_models.DRIVER_PREFS),
                "quota_youtube": publishers.quota.estado()}
    except Exception as e:
        raise _erro_da_fila(e)


@app.post("/api/contas")
async def criar_conta(req: ContaIn):
    try:
        return await publish_queue.criar_conta(
            req.platform, req.handle, req.driver_pref, req.credentials_ref)
    except publish_queue.FilaError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise _erro_da_fila(e)


@app.delete("/api/contas/{account_id}")
async def apagar_conta(account_id: str):
    """Apaga a conta -- e, por cascata do schema, o historico de publicacao
    dela. A resposta diz quantas linhas foram junto."""
    try:
        resumo = await publish_queue.apagar_conta(account_id)
        if resumo is None:
            raise HTTPException(status_code=404, detail="Conta nao encontrada")
        return {"success": True, **resumo}
    except HTTPException:
        raise
    except Exception as e:
        raise _erro_da_fila(e)


# --- O cadastro do aplicativo e o "Conectar YouTube" (Fase 7, etapa 7.3) ------
# Cada pessoa usa o proprio cadastro de aplicativo (decisao do autor,
# 26-set-2026): o Client ID do Google dela, colado nas Configuracoes. Com ele, o
# botao de cada conta faz o consentimento que era o `youtube_oauth.py`.

@app.get("/api/aplicativos")
async def ver_aplicativos():
    """Que cadastros o motor tem e de onde vieram. Nunca o segredo."""
    return {"aplicativos": APLICATIVOS.estado()}


@app.post("/api/aplicativos")
async def trocar_aplicativo(request: Request):
    """Guarda o cadastro colado no site, ou tira (`remover: true`).

    O Google e perguntado antes de guardar: Client ID ou segredo errado, e o
    cliente do tipo errado ("Aplicativo da Web"), nao entram -- sao os erros que
    a pessoa so veria depois, no meio do consentimento. Sem resposta do Google,
    guarda e diz que nao deu para conferir. So JSON; com a auth ativa, so o dono.
    """
    _exigir_json(request)
    if await _auth_ativa():
        await exigir_dono_da_instalacao(request)
    try:
        corpo = await request.json()
    except ValueError:
        raise HTTPException(status_code=400, detail="Corpo invalido.")
    try:
        plataforma, campos = aplicativos.limpar_pedido(corpo)
    except aplicativos.AplicativoInvalido as e:
        return JSONResponse(status_code=422, content={"detail": {
            "erro": e.codigo, "campo": e.campo}})
    teste = None
    if campos and plataforma == "google":
        teste = await asyncio.to_thread(aplicativos.testar_google, campos)
        if teste in ("cliente", "tipo"):
            return JSONResponse(status_code=422, content={"detail": {"erro": teste}})
    try:
        APLICATIVOS.trocar(plataforma, campos)
    except OSError as e:
        print(f"⚠️ [aplicativos] nao consegui gravar: {type(e).__name__}", flush=True)
        return JSONResponse(status_code=500, content={"detail": {"erro": "gravar"}})
    print(f"🔑 Cadastro do aplicativo {plataforma} "
          f"{'guardado' if campos else 'removido'} pelo site", flush=True)
    return {"aplicativos": APLICATIVOS.estado(), "teste": teste}


class ConectarIn(BaseModel):
    #: `publicar` ou `medir`: dois consentimentos, duas credenciais pequenas.
    tipo: str
    #: A origem pela qual o NAVEGADOR fala com o motor (o site manda
    #: `http://localhost:8000`; o painel do Docker, a propria origem). E para
    #: la que o Google devolve a pessoa.
    volta: str


def _erro_de_conexao(codigo: str, status: int = 400) -> JSONResponse:
    return JSONResponse(status_code=status, content={"detail": {"erro": codigo}})


@app.post("/api/contas/{account_id}/conectar")
async def conectar_conta(account_id: str, req: ConectarIn, request: Request):
    """Comeca o "Conectar YouTube": devolve a URL de consentimento do Google.

    O pedido fica guardado por 10 minutos com um `state` de uso unico, que e o
    que liga a volta a esta conta e a este tenant. So JSON.
    """
    _exigir_json(request)
    if req.tipo not in conexoes.TIPOS:
        return _erro_de_conexao("tipo")
    try:
        async with db.tenant() as t:
            conta = await t.get(db_models.Account, account_id)
    except Exception as e:
        raise _erro_da_fila(e)
    if conta is None:
        raise HTTPException(status_code=404, detail="Conta nao encontrada")
    if conta.platform not in conexoes.TIPOS_DE:
        return _erro_de_conexao("plataforma")
    if req.tipo not in conexoes.TIPOS_DE[conta.platform]:
        return _erro_de_conexao("tipo")
    app_da_plataforma = APLICATIVOS.credenciais(conexoes.APLICATIVO_DE[conta.platform])
    if not app_da_plataforma:
        return _erro_de_conexao("sem_aplicativo", 409)
    try:
        volta = conexoes.volta_de(req.volta, conta.platform)
    except conexoes.ConexaoError as e:
        return _erro_de_conexao(e.codigo)
    verifier, desafio = conexoes.par_pkce(hexadecimal=conta.platform == "tiktok")
    state = PEDIDOS_DE_CONEXAO.novo(conexoes.Pedido(
        tenant_id=db.tenant_atual(), account_id=conta.id, handle=conta.handle,
        plataforma=conta.platform, tipo=req.tipo, volta=volta, verifier=verifier))
    return {"url": conexoes.url_de_consentimento(
                conexoes.id_do_app(app_da_plataforma), volta, conta.platform, req.tipo,
                state, desafio),
            "expira_em_s": conexoes.VALIDADE_S}


async def _concluir_conexao(state: Optional[str], code: Optional[str],
                            error: Optional[str]) -> dict:
    """A volta do Google, venha ela pela raiz do motor ou pelo painel.

    Nunca levanta: o que der errado vira `{"ok": False, "codigo": ...}`, e quem
    chamou escreve a pagina ou a resposta.
    """
    pedido = PEDIDOS_DE_CONEXAO.consumir(state or "")
    if pedido is None:
        return {"ok": False, "codigo": "expirou"}
    base = {"plataforma": pedido.plataforma, "tipo": pedido.tipo, "handle": pedido.handle}
    if error or not code:
        return {"ok": False, "codigo": "recusada", **base}
    app_da_plataforma = APLICATIVOS.credenciais(conexoes.APLICATIVO_DE[pedido.plataforma])
    if not app_da_plataforma:
        return {"ok": False, "codigo": "sem_aplicativo", **base}
    try:
        extra = await asyncio.to_thread(conexoes.trocar, app_da_plataforma, code, pedido)
    except conexoes.ConexaoError as e:
        return {"ok": False, "codigo": e.codigo, "detalhe": e.detalhe, **base}
    ref = conexoes.ref_do_cofre(pedido.plataforma, pedido.tipo, pedido.handle)
    try:
        # O cadastro do app vai junto do token: o refresh token so vale com o
        # app que o emitiu, e trocar o cadastro depois nao pode quebrar a conta.
        vault.gravar(ref, {**app_da_plataforma, **extra})
    except (OSError, vault.VaultError) as e:
        print(f"⚠️ [conectar] nao consegui gravar no cofre: {type(e).__name__}", flush=True)
        return {"ok": False, "codigo": "gravar", **base}
    if pedido.tipo == "publicar":
        # A conta passa a apontar para a credencial nova. No tenant de quem
        # clicou: a volta chega sem sessao, e quem sabe o tenant e o pedido.
        ficha = db.usar_tenant(pedido.tenant_id)
        try:
            async with db.tenant() as t:
                conta = await t.get(db_models.Account, pedido.account_id)
                if conta is not None and conta.credentials_ref != ref:
                    conta.credentials_ref = ref
                    await t.commit()
        except Exception as e:
            print(f"⚠️ [conectar] a conta nao foi apontada para o cofre ({e})", flush=True)
        finally:
            db.restaurar_tenant(ficha)
    print(f"🔗 {pedido.plataforma}/{pedido.handle} conectado para {pedido.tipo}", flush=True)
    return {"ok": True, **base}


@app.get("/")
async def raiz_do_motor(request: Request):
    """A volta do Google quando o site fala com o motor direto (8000 ou 8001).

    A raiz, e nao um caminho da API, porque e a forma que as bibliotecas do
    proprio Google usam para programa instalado. Sem `state` nao e volta
    nenhuma, e a raiz continua respondendo o 404 de sempre.
    """
    q = request.query_params
    if "state" not in q:
        return JSONResponse(status_code=404, content={"detail": "Not Found"})
    r = await _concluir_conexao(q.get("state"), q.get("code"), q.get("error"))
    return HTMLResponse(
        conexoes.pagina_de_volta(r["ok"], plataforma=r.get("plataforma", "youtube"),
                                 tipo=r.get("tipo", "publicar"), handle=r.get("handle", ""),
                                 codigo=r.get("codigo", ""), detalhe=r.get("detalhe", "")),
        status_code=200 if r["ok"] else 400)


class VoltaIn(BaseModel):
    state: str
    code: Optional[str] = None
    error: Optional[str] = None


@app.post("/api/oauth/volta")
async def volta_pelo_painel(req: VoltaIn, request: Request):
    """A volta do Google quando quem a recebeu foi o painel do Docker (5175): o
    Vite serve a raiz, e o painel manda o codigo para ca. Publica, como a raiz:
    a prova e o `state`."""
    _exigir_json(request)
    r = await _concluir_conexao(req.state, req.code, req.error)
    return JSONResponse(status_code=200 if r["ok"] else 400, content=r)


@app.delete("/api/contas/{account_id}/conexao")
async def desconectar_conta(account_id: str, tipo: str):
    """Tira a credencial da conta (a de publicar ou a de medir) e avisa o
    Google que ela nao vale mais. A conta volta para a fila manual."""
    if tipo not in conexoes.TIPOS:
        return _erro_de_conexao("tipo")
    try:
        async with db.tenant() as t:
            conta = await t.get(db_models.Account, account_id)
            if conta is None:
                raise HTTPException(status_code=404, detail="Conta nao encontrada")
            if conta.platform == "instagram" and tipo == "medir":
                # O token colado (7.4): nao ha o que avisar a Meta, o token so
                # deixa de ser usado. Quem quiser revoga-lo tira o app em
                # "Apps e sites" do proprio Instagram.
                return {"success": True,
                        "havia": vault.apagar(metricas_instagram.ref_de(conta.handle))}
            if tipo not in conexoes.TIPOS_DE.get(conta.platform, ()):
                return _erro_de_conexao("plataforma")
            ref = conexoes.ref_do_cofre(conta.platform, tipo, conta.handle)
            try:
                refresh = vault.resolve(ref).get("refresh_token")
            except vault.VaultError:
                refresh = None
            apagou = vault.apagar(ref)
            if tipo == "publicar" and conta.credentials_ref == ref:
                conta.credentials_ref = db_models.vault_ref("env", conta.platform, conta.handle)
                await t.commit()
    except HTTPException:
        raise
    except Exception as e:
        raise _erro_da_fila(e)
    if refresh and conta.platform == "youtube":
        # O TikTok so revoga com access token; a credencial local ja saiu, e a
        # permissao some da conta em "Aplicativos" do proprio app do TikTok.
        await asyncio.to_thread(conexoes.revogar, refresh)
    return {"success": True, "havia": apagou}


class TokenIn(BaseModel):
    #: O token que o painel da Meta gerou ("Gerar token"). Nunca volta ao site
    #: e nunca vai para o log.
    token: str


@app.post("/api/contas/{account_id}/token")
async def colar_token_de_medir(account_id: str, req: TokenIn, request: Request):
    """O token de MEDIR do Instagram, colado nas contas (7.4).

    A Meta so devolve o login para endereco HTTPS cadastrado, e o programa
    atende em `http://localhost`: por isso, no Instagram, conectar para medir e
    colar o token que o painel do app dela gera. Antes de guardar, o Instagram
    e perguntado de quem e o token -- de outra conta, e recusado: os numeros
    entrariam na calibracao como se fossem destes cortes. So JSON.
    """
    _exigir_json(request)
    try:
        async with db.tenant() as t:
            conta = await t.get(db_models.Account, account_id)
    except Exception as e:
        raise _erro_da_fila(e)
    if conta is None:
        raise HTTPException(status_code=404, detail="Conta nao encontrada")
    if conta.platform != "instagram":
        return _erro_de_conexao("plataforma")
    try:
        segredo = await asyncio.to_thread(metricas_instagram.conferir, req.token, conta.handle)
    except metricas_instagram.TokenRecusado as e:
        corpo = {"erro": e.codigo}
        if e.codigo == "outra_conta" and e.detalhe:
            # O @ que o Instagram devolveu. Nao e segredo, e e o que deixa a
            # pessoa entender o erro ("esse token e da @outra").
            corpo["conta"] = e.detalhe
        return JSONResponse(status_code=422, content={"detail": corpo})
    try:
        vault.gravar(metricas_instagram.ref_de(conta.handle), segredo)
    except (OSError, vault.VaultError) as e:
        print(f"⚠️ [token] nao consegui gravar no cofre: {type(e).__name__}", flush=True)
        return _erro_de_conexao("gravar", 500)
    print(f"🔗 instagram/{conta.handle} conectado para medir (token colado)", flush=True)
    return {"success": True, "conta": segredo.get("username")}


# --- A frota de aparelhos (Fase 7, etapa 7.9, ADR-016) ---------------------------

def _erro_da_frota(e: Exception) -> HTTPException:
    if isinstance(e, frota.FrotaErro):
        detalhe = str(e)
        if getattr(e, "opcoes", None) is not None:
            return HTTPException(status_code=e.status,
                                 detail={"mensagem": detalhe, "opcoes": e.opcoes})
        return HTTPException(status_code=e.status, detail=detalhe)
    if isinstance(e, frota_aparelho.Ocupado):
        return HTTPException(status_code=409, detail=str(e))
    if isinstance(e, adb_cliente.AdbForaDoAr):
        return HTTPException(status_code=503, detail=str(e))
    if isinstance(e, adb_cliente.AdbErro):
        return HTTPException(status_code=502, detail=f"o aparelho respondeu: {e}")
    if isinstance(e, ValueError):
        return HTTPException(status_code=400, detail=str(e))
    return _erro_da_fila(e)


async def _frota_ligada() -> None:
    try:
        ligada = (await frota.configuracao())["ligada"]
    except Exception as e:
        raise _erro_da_fila(e)
    if not ligada:
        raise HTTPException(status_code=409, detail="a frota está desligada: ligue-a primeiro")


async def _serial_do_aparelho(device_id: str) -> str:
    try:
        return (await frota.obter(device_id))["serial"]
    except Exception as e:
        raise _erro_da_frota(e)


@app.get("/api/frota")
async def ver_frota():
    """A frota: se esta ligada, o servidor do adb, os aparelhos cadastrados e
    os que o adb ve e ainda nao estao na frota."""
    try:
        config = await frota.configuracao()
        aparelhos = await frota.listar()
    except Exception as e:
        raise _erro_da_frota(e)
    adb = {"alcancado": False}
    vistos = []
    if config["ligada"]:
        adb = await asyncio.to_thread(frota.situacao_do_adb)
        if adb.get("alcancado"):
            try:
                cadastrados = {a["serial"] for a in aparelhos}
                vistos = [v for v in await asyncio.to_thread(frota.vistos)
                          if v["serial"] not in cadastrados]
            except adb_cliente.AdbErro:
                vistos = []
        await asyncio.to_thread(frota.varrer_ensinos)
    return {**config, "adb": adb, "aparelhos": aparelhos, "vistos": vistos,
            "plataformas": list(plataformas.NO_APARELHO),
            "limite": {"padrao": db_models.LIMITE_DIARIO_PADRAO,
                       "maximo": db_models.LIMITE_DIARIO_MAXIMO}}


@app.put("/api/frota")
async def ligar_frota(request: Request):
    """Liga ou desliga a frota. Ligar pede `entendi: true` -- a pessoa leu que
    a publicacao automatizada pode custar a conta (ADR-016)."""
    corpo = await _corpo_json(request)
    try:
        resultado = await frota.ligar(bool(corpo.get("ligada")), bool(corpo.get("entendi")))
    except Exception as e:
        raise _erro_da_frota(e)
    print(f"📱 Frota {'ligada' if resultado['ligada'] else 'desligada'}")
    return resultado


@app.post("/api/aparelhos")
async def criar_aparelho(request: Request):
    await _frota_ligada()
    corpo = await _corpo_json(request)
    try:
        aparelho = await frota.criar(corpo)
    except Exception as e:
        raise _erro_da_frota(e)
    print(f"📱 Aparelho na frota: {aparelho['nome']}")
    return aparelho


@app.post("/api/aparelhos/conectar")
async def conectar_aparelho(request: Request):
    """`adb connect`: um celular na rede de casa, ou em nuvem."""
    await _frota_ligada()
    corpo = await _corpo_json(request)
    try:
        return await asyncio.to_thread(frota.conectar, str(corpo.get("endereco") or ""))
    except Exception as e:
        raise _erro_da_frota(e)


@app.post("/api/aparelhos/parear")
async def parear_aparelho(request: Request):
    """O pareamento por codigo do Android 11+ ("Depuracao por Wi-Fi")."""
    await _frota_ligada()
    corpo = await _corpo_json(request)
    try:
        return await asyncio.to_thread(frota.parear, str(corpo.get("endereco") or ""),
                                       str(corpo.get("codigo") or ""))
    except Exception as e:
        raise _erro_da_frota(e)


@app.get("/api/aparelhos/{device_id}")
async def ver_aparelho(device_id: str, vivo: int = 1):
    """O aparelho, com o estado ao vivo (bateria, tela, apps) e o que ele fez."""
    try:
        aparelho = await frota.obter(device_id)
    except Exception as e:
        raise _erro_da_frota(e)
    if vivo:
        aparelho["estado"] = await asyncio.to_thread(frota.estado, aparelho["serial"])
    aparelho["execucoes"] = frota_registro.ultimas(device_id, 20)
    return aparelho


@app.patch("/api/aparelhos/{device_id}")
async def editar_aparelho(device_id: str, request: Request):
    corpo = await _corpo_json(request)
    try:
        return await frota.editar(device_id, corpo)
    except Exception as e:
        raise _erro_da_frota(e)


@app.delete("/api/aparelhos/{device_id}")
async def apagar_aparelho(device_id: str):
    try:
        if not await frota.apagar(device_id):
            raise HTTPException(status_code=404, detail="aparelho não encontrado")
    except HTTPException:
        raise
    except Exception as e:
        raise _erro_da_frota(e)
    return {"ok": True}


@app.get("/api/aparelhos/{device_id}/tela")
async def tela_do_aparelho(device_id: str):
    serial = await _serial_do_aparelho(device_id)
    try:
        return await asyncio.to_thread(frota.tela, serial)
    except Exception as e:
        raise _erro_da_frota(e)


@app.post("/api/aparelhos/{device_id}/toque")
async def tocar_no_aparelho(device_id: str, request: Request):
    """O controle remoto: um toque na imagem da tela vira um toque no aparelho."""
    await _frota_ligada()
    corpo = await _corpo_json(request)
    serial = await _serial_do_aparelho(device_id)
    try:
        return await asyncio.to_thread(frota.tocar, serial, float(corpo.get("x", -1)),
                                       float(corpo.get("y", -1)))
    except Exception as e:
        raise _erro_da_frota(e)


@app.post("/api/aparelhos/{device_id}/tecla")
async def tecla_no_aparelho(device_id: str, request: Request):
    await _frota_ligada()
    corpo = await _corpo_json(request)
    serial = await _serial_do_aparelho(device_id)
    try:
        return await asyncio.to_thread(frota.tecla, serial, str(corpo.get("tecla") or ""))
    except Exception as e:
        raise _erro_da_frota(e)


@app.put("/api/aparelhos/{device_id}/contas")
async def ligar_conta_no_aparelho(device_id: str, request: Request):
    """Poe uma conta no aparelho, ou muda o modo e o limite. O automatico pede
    `consentimento: true` e um roteiro ensinado e ensaiado neste aparelho."""
    await _frota_ligada()
    corpo = await _corpo_json(request)
    try:
        aparelho = await frota.ligar_conta(device_id, corpo)
    except Exception as e:
        raise _erro_da_frota(e)
    conta = next((c for c in aparelho["contas"] if c["account_id"] == corpo.get("account_id")), {})
    print(f"📱 {aparelho['nome']}: @{conta.get('handle')} no modo {conta.get('modo')}, "
          f"limite {conta.get('limite')}/dia")
    return aparelho


@app.delete("/api/aparelhos/{device_id}/contas/{account_id}")
async def soltar_conta_do_aparelho(device_id: str, account_id: str):
    try:
        if not await frota.soltar_conta(device_id, account_id):
            raise HTTPException(status_code=404, detail="a conta não estava neste aparelho")
        return await frota.obter(device_id)
    except HTTPException:
        raise
    except Exception as e:
        raise _erro_da_frota(e)


@app.get("/api/aparelhos/{device_id}/execucoes/{execucao}")
async def fotos_da_execucao(device_id: str, execucao: str):
    """As telas de uma entrega, ensaio ou post: a resposta para "por que nao
    saiu?". O aparelho e conferido no banco antes de abrir a pasta dele."""
    await _serial_do_aparelho(device_id)
    try:
        return {"fotos": frota_registro.fotos(device_id, execucao)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/aparelhos/{device_id}/ensino")
async def comecar_ensino(device_id: str, request: Request):
    """Comeca a ensinar o app de uma plataforma: o video de teste vai para o
    app, e a tela aparece no painel com o que da para tocar."""
    await _frota_ligada()
    corpo = await _corpo_json(request)
    serial = await _serial_do_aparelho(device_id)
    try:
        return await asyncio.to_thread(frota.iniciar_ensino, device_id, serial,
                                       str(corpo.get("plataforma") or ""),
                                       corpo.get("componente") or None)
    except Exception as e:
        raise _erro_da_frota(e)


@app.get("/api/aparelhos/{device_id}/ensino")
async def ver_ensino(device_id: str):
    await _serial_do_aparelho(device_id)
    try:
        return await asyncio.to_thread(frota.estado_do_ensino, device_id)
    except Exception as e:
        raise _erro_da_frota(e)


@app.post("/api/aparelhos/{device_id}/ensino/{acao}")
async def acao_no_ensino(device_id: str, acao: str, request: Request):
    """`tocar` e `publicar` levam `{x, y}` (fracao da imagem); `tecla` leva
    `{tecla}`; `desfazer` e `salvar` nao levam nada. Salvar grava o roteiro e
    encerra o ensino; o ensaio vem depois."""
    await _serial_do_aparelho(device_id)
    corpo = await _corpo_json(request)
    try:
        if acao == "tocar":
            return await asyncio.to_thread(frota.ensino_tocar, device_id,
                                           float(corpo.get("x", -1)), float(corpo.get("y", -1)))
        if acao == "publicar":
            return await asyncio.to_thread(frota.ensino_publicar, device_id,
                                           float(corpo.get("x", -1)), float(corpo.get("y", -1)))
        if acao == "desfazer":
            return await asyncio.to_thread(frota.ensino_desfazer, device_id)
        if acao == "tecla":
            return await asyncio.to_thread(frota.ensino_tecla, device_id,
                                           str(corpo.get("tecla") or ""))
        if acao == "salvar":
            roteiro = await asyncio.to_thread(frota.roteiro_do_ensino, device_id)
            aparelho = await frota.salvar_roteiro(device_id, roteiro)
            await asyncio.to_thread(frota.encerrar_ensino, device_id)
            print(f"📱 {aparelho['nome']}: roteiro do {plataformas.nome(roteiro['plataforma'])} "
                  f"ensinado ({len(roteiro['passos'])} passos)")
            return aparelho
    except Exception as e:
        raise _erro_da_frota(e)
    raise HTTPException(status_code=404, detail="ação desconhecida")


@app.delete("/api/aparelhos/{device_id}/ensino")
async def cancelar_ensino(device_id: str):
    await _serial_do_aparelho(device_id)
    return {"ok": await asyncio.to_thread(frota.encerrar_ensino, device_id)}


@app.post("/api/aparelhos/{device_id}/ensaio")
async def ensaiar_no_aparelho(device_id: str, request: Request):
    """Refaz o roteiro ensinado com o video de teste, parando antes de
    publicar. O resultado aparece no aparelho (`ensaio`)."""
    await _frota_ligada()
    corpo = await _corpo_json(request)
    try:
        return await frota.ensaiar(device_id, str(corpo.get("plataforma") or ""))
    except Exception as e:
        raise _erro_da_frota(e)


@app.delete("/api/aparelhos/{device_id}/roteiros/{plataforma}")
async def apagar_roteiro(device_id: str, plataforma: str):
    try:
        if not await frota.apagar_roteiro(device_id, plataforma):
            raise HTTPException(status_code=404, detail="não há roteiro deste app")
        return await frota.obter(device_id)
    except HTTPException:
        raise
    except Exception as e:
        raise _erro_da_frota(e)


@app.get("/api/publicacoes")
async def listar_publicacoes(status: Optional[str] = None):
    try:
        return {"publicacoes": await publish_queue.listar(status),
                "status_possiveis": list(db_models.PUB_STATUSES)}
    except Exception as e:
        raise _erro_da_fila(e)


class PublicadoIn(BaseModel):
    #: O link do post. Opcional para quem chama sem ele (o painel de antes),
    #: mas e o que deixa o post feito a mao ser medido.
    url: Optional[str] = None


@app.post("/api/publicacoes/{pub_id}/publicado")
async def marcar_publicado(pub_id: str, req: Optional[PublicadoIn] = None,
                           remote_id: Optional[str] = None):
    """"Ja publiquei" -- o unico caminho que move a fila manual para
    `published`, e ele e humano de proposito: o driver `manual` entregou o
    pacote e nao tem como saber que a pessoa apertou publicar.

    **Pede o link do post** (etapa 7.3): sem ele, o que se posta a mao nunca e
    medido. O link e lido por `links_de_post` -- o id do video sai dele -- e
    recusado se for de outra plataforma: medir o video errado seria pior que
    nao medir. Repetir o botao numa publicacao ja publicada corrige o link.
    """
    url = ((req.url if req else None) or "").strip()
    aviso = None
    post = None
    try:
        plataforma = await publish_queue.plataforma_da_publicacao(pub_id)
    except Exception as e:
        raise _erro_da_fila(e)
    if plataforma is None:
        raise HTTPException(status_code=404, detail="Publicacao nao encontrada")
    if url:
        try:
            # Numa thread: o link curto (TikTok, e os dos apps chineses) e
            # seguido pela rede.
            post = await asyncio.to_thread(links_de_post.ler_com_rede, plataforma, url)
        except links_de_post.LinkInvalido as e:
            raise HTTPException(status_code=400, detail=str(e))
        # Numa plataforma que nao e medida (as chinesas, 7.10) o numero do video
        # nao serve a nada: o link guardado ja e o que a tela abre.
        if post.id is None and plataforma in plataformas.MEDIDAS:
            aviso = ("guardei o link, mas nao deu para ler o numero do video "
                     "(link curto, sem internet agora?). Para medir, cole o "
                     "link completo, aberto no navegador.")
    try:
        if not await publish_queue.marcar_publicado(
                pub_id, (post.id if post else None) or remote_id,
                post.url if post else None):
            raise HTTPException(status_code=404, detail="Publicacao nao encontrada")
    except HTTPException:
        raise
    except Exception as e:
        raise _erro_da_fila(e)
    return {"success": True, "url": post.url if post else None,
            "remote_id": post.id if post else remote_id, "aviso": aviso}


@app.post("/api/publicacoes/{pub_id}/tentar")
async def tentar_publicacao_de_novo(pub_id: str):
    """"Tentar de novo" uma publicacao que falhou (7.6): volta para a fila com a
    hora de agora, e o agendador a leva na proxima volta, pela trava de sempre
    -- e, numa serie, na ordem das partes. O "pular" e o DELETE ao lado.

    O que a pessoa tirou da fila tambem volta por aqui (7.12), na proxima janela
    livre da conta: quem o tirou pode ter so ficado na duvida, conferindo uma copia."""
    agora = datetime.now(timezone.utc)
    try:
        quando, conta = agora, await publish_queue.conta_da_tirada(pub_id)
        if conta:
            tenant = db.tenant_atual()
            ocupados = await publish_queue.ocupados_das_contas([conta], agora, tenant_id=tenant)
            agendas = await _agendas_das_contas([conta], tenant)
            [quando] = _horarios_livres(1, agendas.get(conta), ocupados.get(conta, []))
        feito = await publish_queue.tentar_de_novo(pub_id, scheduler.para_utc(quando))
    except publish_queue.FilaError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise _erro_da_fila(e)
    if feito is None:
        raise HTTPException(status_code=404, detail="Publicacao nao encontrada")
    return {"success": True, **feito}


@app.delete("/api/publicacoes/{pub_id}")
async def cancelar_publicacao(pub_id: str):
    try:
        if not await publish_queue.cancelar(pub_id):
            raise HTTPException(status_code=404, detail="Publicacao nao encontrada")
        return {"success": True}
    except publish_queue.FilaError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        raise _erro_da_fila(e)


@app.post("/api/publicar")
async def publicar_cortes(req: PublicarIn, request: Request):
    """Publica cortes de um job numa conta.

    **O corpo aceita `account_id`, nunca `driver`.** Deixar o painel mandar o
    driver reabriria por fora a porta que o ADR-010 fechou: bastaria um
    `driver: "browser"` numa requisicao. A conta e um endereco; o driver e
    consequencia, e quem decide e `publishers.resolve`.

    Os cortes vao um a um, e um que falha nao derruba os outros: o resultado
    lista o desfecho de cada indice. Publicar em lote e ter metade dele
    desaparecer por causa do terceiro corte seria pior que lento.
    """
    await _ensure_job_files(req.job_id, request)
    job = jobs.get(req.job_id) or _job_view_from_disk(req.job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job nao encontrado")
    await _assert_job_owner(request, job)

    itens = _itens_do_job(req.job_id)
    if not itens:
        raise HTTPException(status_code=404,
                            detail="Este projeto nao tem cortes para publicar")
    escolhidos = ([i for i in itens if i.clip.index in set(req.clips)]
                  if req.clips else itens)
    if not escolhidos:
        raise HTTPException(status_code=404,
                            detail=f"Nenhum corte com os indices {req.clips}")

    contas = await _contas_do_pedido(req.account_id, req.channel_id)

    opts = publishers.PublishOptions(visibility=req.visibility,
                                     scheduled_at=req.scheduled_at,
                                     dry_run=req.dry_run)
    try:
        # Por conta: o canal da conta de destino tambem marca (7.5).
        para_criancas = {c.id: await _para_criancas(req.job_id, c.id) for c in contas}
    except Exception as e:
        raise _erro_da_fila(e)
    # O texto no idioma de cada plataforma (7.10): uma traducao por plataforma,
    # com os cortes que vao para ela juntos -- o video longo que o galho do
    # Douyin pula nao gasta cota traduzindo.
    texto_de = {}
    for plataforma in dict.fromkeys(c.platform for c in contas):
        vao = [i for i in escolhidos if _vai_no_pacote(i, plataforma)]
        traduzidos, sem = await _na_lingua_da_plataforma(vao, plataforma)
        texto_de[plataforma] = ({i.clip.index: i.meta for i in traduzidos}, sem)
    resultados = []
    for item in escolhidos:
        corte = await job_registry.clipe_do_job(req.job_id, item.clip.index)
        if corte is None:
            # Job anterior ao bloco 3.3, ou banco que falhou na hora de gravar.
            # Dizer qual corte e por que e melhor que 404 no lote inteiro.
            for conta in contas:
                resultados.append({"clip_index": item.clip.index, **_da_conta(conta),
                                   "ok": False,
                                   "detail": "este corte nao esta no banco; "
                                             "reprocesse o projeto para registra-lo"})
            continue
        # O arquivo pode ter mudado desde o fim do job (legenda, recorte), e e
        # o atual que vai ao ar. Atualizar aqui deixa a linha descrevendo o que
        # foi publicado, e nao o que existia quando o job acabou.
        await job_registry.atualizar_render_key(
            corte.id, os.path.basename(item.clip.path))
        for conta in contas:
            base = {"clip_index": item.clip.index, **_da_conta(conta)}
            fora = _fora_do_destino(item, conta)
            if fora:
                resultados.append({**base, "ok": False, "pulado": True, "detail": fora})
                continue
            metas, sem_traducao = texto_de[conta.platform]
            try:
                import dataclasses as _dc
                resultado = await publish_queue.publicar(
                    corte, conta, item.clip.path,
                    _dc.replace(metas.get(item.clip.index, item.meta),
                                made_for_kids=para_criancas[conta.id]), opts)
            except publish_queue.FilaError as e:
                resultados.append({**base, "ok": False, "detail": str(e)})
                continue
            except Exception as e:
                resultados.append({**base, "ok": False,
                                   "detail": f"{type(e).__name__}: {e}"})
                continue
            if (req.job_id, item.clip.index) in sem_traducao:
                resultado = {**resultado,
                             "detail": f"{resultado.get('detail') or ''} — {SEM_TRADUCAO}".strip(" —")}
            if resultado.get("conexao_vencida"):
                # A conexao venceu no meio, e o post foi para a fila manual. A
                # tela mostra o resultado; o aviso fica para quem nao viu (7.11).
                _aviso_de_conexao(conta.platform, conta.handle, conta.id, "publicar")
            resultados.append({**base, **resultado})

    publicados = sum(1 for r in resultados if r.get("ok"))
    destino = ", ".join(f"{c.platform}/{c.handle}" for c in contas)
    print(f"📤 {publicados}/{len(resultados)} publicacao(oes) de {req.job_id} "
          f"para {destino}")
    return {"resultados": resultados, "publicados": publicados,
            "quota_youtube": publishers.quota.estado()}


class RemoveSubtitlesRequest(BaseModel):
    job_id: str
    clip_index: int
    input_filename: Optional[str] = None


@app.post("/api/subtitle/remove")
async def remove_subtitles(req: RemoveSubtitlesRequest, request: Request):
    """Point a clip back at its un-captioned original.

    Clips ship captioned by default now, so there has to be a way out — without
    this, a user who doesn't want captions is stuck with them. No re-encode and
    no quota: the pipeline always keeps the clean file next to the derived
    ``subtitled_<ts>_`` one, so removing is just choosing the other file.
    """
    await require_managed_entitlement(request)
    await _ensure_job_files(req.job_id, request)
    if req.job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    job = jobs[req.job_id]
    await _assert_job_owner(request, job)

    output_dir = os.path.join(OUTPUT_DIR, req.job_id)
    json_files = glob.glob(os.path.join(output_dir, "*_metadata.json"))
    if not json_files:
        raise HTTPException(status_code=404, detail="Metadata not found")
    with open(json_files[0], 'r') as f:
        data = json.load(f)
    clips = data.get('shorts', [])
    if req.clip_index >= len(clips):
        raise HTTPException(status_code=404, detail="Clip not found")

    filename = os.path.basename(
        req.input_filename
        or (clips[req.clip_index].get('video_url') or '').split('/')[-1]
        or f"{os.path.basename(json_files[0]).replace('_metadata.json', '')}"
           f"_clip_{req.clip_index + 1}.mp4")

    # Same walk-back the burn path uses, so this undoes any number of restyles.
    while True:
        m = re.match(r'^subtitled_\d+_(.+)$', filename)
        if not m or not os.path.exists(os.path.join(output_dir, m.group(1))):
            break
        filename = m.group(1)

    if not os.path.exists(os.path.join(output_dir, filename)):
        raise HTTPException(status_code=404,
                            detail="The original clip is no longer available.")

    new_url = f"/videos/{req.job_id}/{filename}"
    mem_clip = _clip_em_memoria(job, req.clip_index)
    if mem_clip is not None:
        mem_clip['video_url'] = new_url
    try:
        clips[req.clip_index]['video_url'] = new_url
        data['shorts'] = clips
        with open(json_files[0], 'w') as f:
            json.dump(data, f, indent=4)
    except Exception as e:
        print(f"⚠️ Failed to update metadata.json: {e}")

    _archive_clip_edit_bg(req.job_id, req.clip_index, filename)
    return {"success": True, "new_video_url": new_url}


class HookRequest(BaseModel):
    job_id: str
    clip_index: int
    text: Optional[str] = ""
    input_filename: Optional[str] = None
    position: Optional[str] = "top" # top, center, bottom
    size: Optional[str] = "M" # S, M, L
    duration_seconds: Optional[float] = None  # None = hook visible for the whole clip
    style: Optional[str] = "classic"  # classic/dark/yellow/red/outline/outline_yellow
    remove: Optional[bool] = False  # strip the burned hook instead of adding one

@app.post("/api/hook")
async def add_hook(req: HookRequest, request: Request):
    await require_managed_entitlement(request)
    await _ensure_job_files(req.job_id, request)
    if req.job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")

    job = jobs[req.job_id]
    await _assert_job_owner(request, job)
    output_dir = os.path.join(OUTPUT_DIR, req.job_id)
    json_files = glob.glob(os.path.join(output_dir, "*_metadata.json"))
    
    if not json_files:
        raise HTTPException(status_code=404, detail="Metadata not found")
        
    with open(json_files[0], 'r') as f:
        data = json.load(f)
        
    clips = data.get('shorts', [])
    if req.clip_index >= len(clips):
        raise HTTPException(status_code=404, detail="Clip not found")
        
    clip_data = clips[req.clip_index]
    
    # Video Path
    if req.input_filename:
        filename = os.path.basename(req.input_filename)
    else:
        filename = clip_data.get('video_url', '').split('/')[-1]
        if not filename:
             base_name = os.path.basename(json_files[0]).replace('_metadata.json', '')
             filename = f"{base_name}_clip_{req.clip_index+1}.mp4"
         
    input_path = os.path.join(output_dir, filename)
    if not os.path.exists(input_path):
        raise HTTPException(status_code=404, detail=f"Video file not found: {input_path}")

    if not req.remove and not (req.text or "").strip():
        raise HTTPException(status_code=400, detail="Hook text is required")

    # Same invariant as /api/edit: derive from the clip WITHOUT its burned
    # captions, then put them back on top, so a later restyle never stacks a
    # second caption layer (see _reapply_captions). The hook layer is stripped
    # too: a new hook REPLACES the burned one (auto-hook or a previous manual
    # one) instead of stacking on top of it.
    clean_name = _strip_burned_captions(output_dir, filename)
    had_captions = clean_name != filename
    clean_name = _strip_burned_hook(output_dir, clean_name)
    filename = clean_name
    input_path = os.path.join(output_dir, clean_name)

    if req.remove:
        # Nothing to burn: the hook-less file is the target; captions (if the
        # clip had them) go back on below.
        output_filename = filename
        output_path = input_path
        reservation_id = None
    else:
        output_filename = f"hooked_{int(time.time())}_{filename}"
        output_path = os.path.join(output_dir, output_filename)

        # Map Size to Scale
        size_map = {"S": 0.8, "M": 1.0, "L": 1.3}
        font_scale = size_map.get(req.size, 1.0)

        # Meter the FFmpeg overlay re-encode (no-op for BYOK / self-host).
        hook_minutes = _cloud_config.HOOK_MINUTES if BILLING_ENABLED else 0
        reservation_id = await reserve_managed_action(
            request, hook_minutes, req.job_id, "hook")

        try:
            # Run in thread pool
            def run_hook():
                add_hook_to_video(input_path, req.text, output_path, position=req.position, font_scale=font_scale, duration=req.duration_seconds, style=req.style)

            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, run_hook)

        except Exception as e:
            print(f"❌ Hook Error: {e}")
            if reservation_id:
                await _metering.release_reservation(reservation_id)
            raise HTTPException(status_code=500, detail=str(e))

        if reservation_id:
            await _metering.commit_reservation(reservation_id)

    # Captions back on top (see /api/edit for the same invariant).
    if had_captions:
        recap = await asyncio.get_event_loop().run_in_executor(
            None, _reapply_captions, req.job_id, req.clip_index, output_path)
        if recap:
            output_filename = os.path.basename(recap)

    # Record the burned hook so the editor knows what the clip carries (the
    # auto-hook pipeline writes the same key).
    if req.remove:
        clip_data.pop('auto_hook', None)
    else:
        clip_data['auto_hook'] = {
            "text": req.text, "style": req.style, "position": req.position,
            "duration_seconds": req.duration_seconds,
        }

    # Update Persistence (Same logic as subtitles)
    # Update InMemory Jobs
    mem_clip = _clip_em_memoria(job, req.clip_index)
    if mem_clip is not None:
        mem_clip['video_url'] = f"/videos/{req.job_id}/{output_filename}"
        if req.remove:
            mem_clip.pop('auto_hook', None)
        else:
            mem_clip['auto_hook'] = clip_data['auto_hook']

    # Update Metadata on Disk
    try:
        if req.clip_index < len(clips):
            clips[req.clip_index]['video_url'] = f"/videos/{req.job_id}/{output_filename}"
            data['shorts'] = clips
            with open(json_files[0], 'w') as f:
                json.dump(data, f, indent=4)
                print(f"✅ Metadata updated with hook video for clip {req.clip_index}")
    except Exception as e:
        print(f"⚠️ Failed to update metadata.json: {e}")

    _archive_clip_edit_bg(req.job_id, req.clip_index, output_filename)

    return {
        "success": True,
        "new_video_url": f"/videos/{req.job_id}/{output_filename}",
        "burned_hook": None if req.remove else clip_data['auto_hook'],
    }





import httpx




























# --- Thumbnail Studio Endpoints ---

@app.post("/api/thumbnail/upload")
async def thumbnail_upload(
    request: Request,
    file: Optional[UploadFile] = File(None),
    url: Optional[str] = Form(None),
):
    """Upload video and start background Whisper transcription immediately."""
    await require_managed_entitlement(request)
    if not url and not file:
        raise HTTPException(status_code=400, detail="Must provide URL or File")

    session_id = str(uuid.uuid4())
    transcript_event = asyncio.Event()

    # Save file if uploaded directly. basename() stops a "../../x" filename from
    # escaping UPLOAD_DIR; the chunked read caps memory so a huge body can't OOM.
    video_path = None
    if file:
        safe_name = os.path.basename(file.filename or "upload") or "upload"
        video_path = os.path.join(UPLOAD_DIR, f"thumb_{session_id}_{safe_name}")
        size = 0
        limit_bytes = MAX_FILE_SIZE_MB * 1024 * 1024
        with open(video_path, "wb") as buffer:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > limit_bytes:
                    os.remove(video_path)
                    raise HTTPException(status_code=413, detail=f"File too large. Max size {MAX_FILE_SIZE_MB}MB")
                buffer.write(chunk)

    # Meter a fixed guard cost for the background download + Whisper transcription
    # so an entitled user can't loop it for free. Settled when the job finishes.
    transcribe_minutes = _cloud_config.TRANSCRIBE_MINUTES if BILLING_ENABLED else 0
    reservation_id = await reserve_managed_action(
        request, transcribe_minutes, session_id, "thumbnail_transcribe")

    # Initialize session
    thumbnail_sessions[session_id] = {
        "user_id": await _owner_id(request),
        "video_path": video_path,
        "transcript_event": transcript_event,
        "transcript_ready": False,
        "transcript": None,
        "transcript_segments": [],
        "video_duration": 0,
        "language": "en",
        "context": "",
        "titles": [],
        "conversation": [],
        "_url": url,  # Store URL for deferred download
    }

    async def run_background_whisper():
        try:
            vpath = video_path
            # Download YouTube video if URL was provided
            if not vpath and url:
                from main import download_youtube_video
                loop = asyncio.get_event_loop()
                vpath, _ = await loop.run_in_executor(None, download_youtube_video, url, UPLOAD_DIR)
                thumbnail_sessions[session_id]["video_path"] = vpath

            from main import transcribe_video
            loop = asyncio.get_event_loop()
            transcript = await loop.run_in_executor(None, transcribe_video, vpath)
            segments = transcript.get("segments", [])
            duration = segments[-1]["end"] if segments else 0

            thumbnail_sessions[session_id].update({
                "transcript_ready": True,
                "transcript": transcript,
                "transcript_segments": segments,
                "video_duration": duration,
                "language": transcript.get("language", "en"),
            })
            print(f"✅ [Thumbnail] Background Whisper complete for session {session_id}")
            if reservation_id:
                await _metering.commit_reservation(reservation_id)
        except Exception as e:
            print(f"❌ [Thumbnail] Background Whisper failed: {e}")
            thumbnail_sessions[session_id]["transcript_error"] = str(e)
            if reservation_id:
                await _metering.release_reservation(reservation_id)
        finally:
            transcript_event.set()

    asyncio.create_task(run_background_whisper())

    return {"session_id": session_id}


@app.post("/api/thumbnail/analyze")
async def thumbnail_analyze(
    request: Request,
    file: Optional[UploadFile] = File(None),
    url: Optional[str] = Form(None),
    session_id: Optional[str] = Form(None),
    x_gemini_key: Optional[str] = Header(None, alias="X-Gemini-Key")
):
    """Analyze a video and suggest viral YouTube titles."""
    api_key = await resolve_gemini(request)
    if not api_key:
        raise gemini_missing_error()

    pre_transcript = None

    # Check for pre-existing session with background Whisper
    if session_id and session_id in thumbnail_sessions:
        session = thumbnail_sessions[session_id]
        await _assert_job_owner(request, session)

        # Wait for background Whisper to complete
        transcript_event = session.get("transcript_event")
        if transcript_event:
            print(f"⏳ [Thumbnail] Waiting for background Whisper to finish...")
            await transcript_event.wait()

        if session.get("transcript_error"):
            raise HTTPException(status_code=500, detail=f"Transcription failed: {session['transcript_error']}")

        video_path = session["video_path"]
        if not video_path or not os.path.exists(video_path):
            raise HTTPException(status_code=404, detail="Video file not found in session")

        if session.get("transcript_ready"):
            pre_transcript = session["transcript"]
    else:
        # No pre-existing session — need file or URL
        if not url and not file:
            raise HTTPException(status_code=400, detail="Must provide URL, File, or session_id")

        session_id = str(uuid.uuid4())

        if url:
            from main import download_youtube_video
            video_path, _ = download_youtube_video(url, UPLOAD_DIR)
        else:
            safe_name = os.path.basename(file.filename or "upload") or "upload"
            video_path = os.path.join(UPLOAD_DIR, f"thumb_{session_id}_{safe_name}")
            size = 0
            limit_bytes = MAX_FILE_SIZE_MB * 1024 * 1024
            with open(video_path, "wb") as buffer:
                while chunk := await file.read(1024 * 1024):
                    size += len(chunk)
                    if size > limit_bytes:
                        os.remove(video_path)
                        raise HTTPException(status_code=413, detail=f"File too large. Max size {MAX_FILE_SIZE_MB}MB")
                    buffer.write(chunk)

    # Meter the managed Gemini analysis (no-op for self-host).
    analyze_minutes = _cloud_config.MANAGED_ANALYSIS_MINUTES if BILLING_ENABLED else 0
    reservation_id = await reserve_managed_action(request, analyze_minutes, session_id, "thumbnail_analyze")

    try:
        # Run analysis in thread pool (skips Whisper if pre_transcript is available)
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(None, analyze_video_for_titles, api_key, video_path, pre_transcript)

        # Store/update session context
        if session_id not in thumbnail_sessions:
            thumbnail_sessions[session_id] = {"user_id": await _owner_id(request)}

        thumbnail_sessions[session_id].update({
            "context": result.get("transcript_summary", ""),
            "titles": result.get("titles", []),
            "thumbnail_texts": result.get("thumbnail_texts", []),
            "language": result.get("language", "en"),
            "conversation": thumbnail_sessions[session_id].get("conversation", []),
            "video_path": video_path,
            "transcript_segments": result.get("segments", []),
            "video_duration": result.get("video_duration", 0)
        })

        if reservation_id:
            await _metering.commit_reservation(reservation_id)
        return {
            "session_id": session_id,
            "titles": result.get("titles", []),
            "thumbnail_texts": result.get("thumbnail_texts", []),
            "context": result.get("transcript_summary", ""),
            "language": result.get("language", "en"),
            "recommended": result.get("recommended", [])
        }

    except Exception as e:
        if reservation_id:
            await _metering.release_reservation(reservation_id)
        print(f"❌ Thumbnail Analyze Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


class ThumbnailTitlesRequest(BaseModel):
    session_id: Optional[str] = None
    message: Optional[str] = None
    title: Optional[str] = None

@app.post("/api/thumbnail/titles")
async def thumbnail_titles(
    req: ThumbnailTitlesRequest,
    request: Request,
):
    """Refine title suggestions or accept a manual title."""
    api_key = await resolve_gemini(request)
    if not api_key:
        raise gemini_missing_error()

    # Manual title mode - just create a session with the user's title
    if req.title:
        session_id = req.session_id or str(uuid.uuid4())
        if session_id not in thumbnail_sessions:
            thumbnail_sessions[session_id] = {
                "user_id": await _owner_id(request),
                "context": "",
                "titles": [req.title],
                "language": "en",
                "conversation": []
            }
        else:
            await _assert_job_owner(request, thumbnail_sessions[session_id])
        return {"session_id": session_id, "titles": [req.title]}

    # Refinement mode
    if not req.session_id or req.session_id not in thumbnail_sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    if not req.message:
        raise HTTPException(status_code=400, detail="Must provide message or title")

    session = thumbnail_sessions[req.session_id]
    await _assert_job_owner(request, session)

    # Add user message to conversation history
    session["conversation"].append({"role": "user", "content": req.message})

    try:
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            None,
            refine_titles,
            api_key,
            session["context"],
            req.message,
            session["conversation"]
        )

        new_titles = result.get("titles", [])
        session["titles"] = new_titles
        session["thumbnail_texts"] = result.get("thumbnail_texts", [])
        # The user may have asked for another language ("in English"): the
        # thumbnail text must follow the titles, not the transcript.
        if result.get("language"):
            session["language"] = result["language"]
        session["conversation"].append({"role": "assistant", "content": json.dumps(new_titles)})

        return {"titles": new_titles, "thumbnail_texts": session["thumbnail_texts"],
                "language": session["language"]}

    except Exception as e:
        print(f"❌ Thumbnail Titles Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/thumbnail/generate")
async def thumbnail_generate(
    request: Request,
    session_id: str = Form(...),
    title: str = Form(...),
    extra_prompt: str = Form(""),
    count: int = Form(3),
    burn_text: bool = Form(True),
    frame: str = Form(""),
    face: Optional[UploadFile] = File(None),
    background: Optional[UploadFile] = File(None),
):
    """Generate YouTube thumbnails with Gemini image generation.

    burn_text: the image model paints the scene with clean negative space and
    PIL sets the hook text (Anton, black stroke). Off = the model renders the
    text itself, which is prettier when it works and misspelled when it does
    not. frame: url of a frame from /api/thumbnail/frames to use as the
    person reference when no face photo is uploaded."""
    api_key = await resolve_gemini(request)
    if not api_key:
        raise gemini_missing_error()

    # Image generation is the one expensive managed Gemini call — paid plans only.
    if BILLING_ENABLED:
        user = await _user_from_request(request)
        if user is not None and user.plan == "free":
            raise HTTPException(status_code=403, detail={
                "error": "plan_required",
                "message": "AI thumbnail generation is available on paid plans.",
            })

    # Clamp count
    count = min(max(1, count), 6)

    # Gemini image generation is the expensive managed call — meter it against the
    # plan quota (a batch ≈ THUMBNAIL_MINUTES). No-op for BYOK / self-host.
    thumb_minutes = _cloud_config.THUMBNAIL_MINUTES if BILLING_ENABLED else 0
    reservation_id = await reserve_managed_action(request, thumb_minutes, session_id, "thumbnail")

    # Save optional uploaded images. basename() on the session id and filenames
    # keeps everything inside UPLOAD_DIR (no "../" escape from client input).
    face_path = None
    bg_path = None
    safe_session = os.path.basename(session_id) or "session"
    thumb_upload_dir = os.path.join(UPLOAD_DIR, f"thumb_{safe_session}")
    os.makedirs(thumb_upload_dir, exist_ok=True)

    try:
        if face and face.filename:
            face_name = os.path.basename(face.filename)
            face_path = os.path.join(thumb_upload_dir, f"face_{face_name}")
            with open(face_path, "wb") as f:
                f.write(await face.read())

        if background and background.filename:
            bg_name = os.path.basename(background.filename)
            bg_path = os.path.join(thumb_upload_dir, f"bg_{bg_name}")
            with open(bg_path, "wb") as f:
                f.write(await background.read())

        # Session context: transcript summary, the thumbnail text the critic
        # paired with this title, the language, and the chosen video frame.
        video_context, text_hint, language, frame_reference = "", "", "en", None
        session = thumbnail_sessions.get(session_id)
        if session:
            video_context = session.get("context", "")
            language = session.get("language", "en")
            titles = session.get("titles", [])
            texts = session.get("thumbnail_texts", [])
            if title in titles and titles.index(title) < len(texts):
                text_hint = texts[titles.index(title)]
            if frame:
                frame_reference = next((f for f in session.get("frames", []) if f["url"] == frame), None)

        loop = asyncio.get_event_loop()
        thumbnails = await loop.run_in_executor(
            None,
            functools.partial(
                generate_thumbnail, api_key, title, session_id, face_path, bg_path,
                extra_prompt, count, video_context, burn_text=burn_text,
                thumbnail_text_hint=text_hint, language=language,
                frame_reference=frame_reference),
        )

        if not thumbnails:
            raise HTTPException(status_code=500, detail="Thumbnail generation failed. Please check your Gemini API key has access to image generation (gemini-3.1-flash-image-preview model).")

        # Success — charge the reserved minutes.
        if reservation_id:
            await _metering.commit_reservation(reservation_id)
        return {"thumbnails": thumbnails}

    except HTTPException:
        if reservation_id:
            await _metering.release_reservation(reservation_id)
        raise
    except Exception as e:
        if reservation_id:
            await _metering.release_reservation(reservation_id)
        print(f"❌ Thumbnail Generate Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/thumbnail/frames/{session_id}")
async def thumbnail_frames(session_id: str, request: Request):
    """Frames of the session's video with a large, sharp face, as candidates
    for the thumbnail's person reference. Computed once and cached."""
    session = thumbnail_sessions.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    await _assert_job_owner(request, session)
    if "frames" in session:
        return {"frames": session["frames"]}

    # A URL session downloads in the background before transcribing; the
    # event fires after both, so waiting on it means the file is on disk.
    transcript_event = session.get("transcript_event")
    if transcript_event:
        await transcript_event.wait()
    video_path = session.get("video_path")
    if not video_path or not os.path.exists(video_path):
        return {"frames": []}

    lock = session.setdefault("_frames_lock", asyncio.Lock())
    async with lock:
        if "frames" not in session:
            loop = asyncio.get_event_loop()
            try:
                frames = await loop.run_in_executor(None, extract_face_frames, video_path, session_id)
            except Exception as e:
                print(f"❌ [Thumbnail] Frame extraction failed: {e}")
                frames = []
            session["frames"] = frames
    return {"frames": session["frames"]}


class ThumbnailDescribeRequest(BaseModel):
    session_id: str
    title: str

@app.post("/api/thumbnail/describe")
async def thumbnail_describe(
    req: ThumbnailDescribeRequest,
    request: Request,
):
    """Generate a YouTube description with chapters from the transcript."""
    api_key = await resolve_gemini(request)
    if not api_key:
        raise gemini_missing_error()

    if req.session_id not in thumbnail_sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    session = thumbnail_sessions[req.session_id]
    await _assert_job_owner(request, session)
    segments = session.get("transcript_segments", [])
    if not segments:
        raise HTTPException(status_code=400, detail="No transcript segments available. Please analyze a video first.")

    try:
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            None,
            generate_youtube_description,
            api_key,
            req.title,
            segments,
            session.get("language", "en"),
            session.get("video_duration", 0)
        )
        return {"description": result.get("description", "")}

    except Exception as e:
        print(f"❌ Thumbnail Describe Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))








class SaaSAnalyzeRequest(BaseModel):
    url: Optional[str] = None
    description: Optional[str] = None  # Manual product/business description
    num_scripts: int = 3
    style: str = "ugc"
    language: str = "en"
    actor_gender: str = "female"




























