import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { Activity, AlertTriangle, ArrowLeft, Check, ChevronDown, Copy, Download, Film, FolderOpen, ListVideo, Loader2, Play, Plus, RotateCcw, Send, Terminal, Wand2 } from 'lucide-react';
import ResultCard from '../components/ResultCard';
import VideoLongo from '../components/longo/VideoLongo';
import ProcessingAnimation from '../components/ProcessingAnimation';
import CarregamentoDosCortes from '../components/CarregamentoDosCortes';
import ClipEditor from '../components/ClipEditor';
import ReframeEditor from '../components/ReframeEditor';
import MoverParaCanal from '../components/MoverParaCanal';
import PublicacoesTab from '../components/PublicacoesTab';
import AvatarDoCanal from '../components/ui/AvatarDoCanal';
import { useAuth } from '../contexts/AuthContext';
import { apiFetch } from '../lib/api';
import { seloDaIA } from '../lib/seloDaIA';
import { midiaDoProjeto } from '../lib/processar';
import { comCorteTrocado, corteDoIndice, indiceDoCorte, naOrdemDaTela } from '../lib/cortes';
import { textoDaSerie } from '../lib/serie';
import { continuarCriacao, refazerCompilacao } from '../lib/criacaoNoMotor';
import { usePainel } from '../lib/painel';
import { hrefDe } from '../lib/rota';

// Um projeto aberto: o vídeo processando, o log e os cortes (`#/projetos/<id>`).
//
// Era a metade do App.jsx que se chamava "Clip Generator", com o projeto aberto
// guardado no localStorage para voltar depois de um F5. Na 7.1 ganhou endereço
// próprio, e o endereço É a memória: recarregar, voltar ou mandar o link
// reabre o mesmo projeto, perguntando ao motor -- sem cópia no navegador que
// possa ficar velha.

// Erro proprio para "esse job nao existe mais", que e diferente de "a rede
// falhou". A distincao importa: erro de rede se tenta de novo, job inexistente
// nao -- insistir nele e o que prendia a tela para sempre.
class JobSumiu extends Error {}

const pollJob = async (jobId) => {
  const res = await apiFetch(`/api/status/${jobId}`);
  if (res.status === 404) throw new JobSumiu('job não existe mais');
  if (!res.ok) throw new Error('Status check failed');
  return res.json();
};

// Uma linha do log e texto puro ou { texto, t }. O backend carimba a hora em
// que cada linha NASCEU (`log_times`, epoch); antes a tela escrevia a hora ao
// DESENHAR, e todas as linhas saiam com a hora de quem olhava. Linha escrita
// pelo proprio painel fica sem hora: melhor sem hora do que com a hora errada.
const linhasDoStatus = (data) => {
  const linhas = data?.logs || [];
  const horas = data?.log_times;
  if (!Array.isArray(horas) || horas.length !== linhas.length) return linhas;
  return linhas.map((texto, i) => (horas[i] ? { texto, t: horas[i] } : texto));
};
const textoDaLinha = (linha) => (typeof linha === 'string' ? linha : linha.texto);
const horaDaLinha = (linha) =>
  (typeof linha === 'string' || !linha.t ? '' : new Date(linha.t * 1000).toLocaleTimeString());

// O carregamento com número (7.2): cada corte e o tempo estimado. Motor de
// antes da 7.2 não manda nada disto, e a tela fica só com a barra dos estágios.
const carregamentoDoStatus = (data) => ({
  cortes: Array.isArray(data?.cortes) ? data.cortes : [],
  previsao: data?.previsao || null,
  semPrevisao: data?.sem_previsao || null,
});
const SEM_CARREGAMENTO = { cortes: [], previsao: null, semPrevisao: null };

const formatRetention = (seconds) => {
  if (seconds >= 86400) return `${Math.round(seconds / 86400)} dia${seconds >= 172800 ? 's' : ''}`;
  if (seconds >= 3600) return `${Math.round(seconds / 3600)} hora${seconds >= 7200 ? 's' : ''}`;
  return `${Math.max(1, Math.round(seconds / 60))} min`;
};

// O estado do motor, no vocabulário desta tela. Tudo o que não terminou é
// "processando": na fila também é andamento, e a barra diz o estágio.
const DO_MOTOR = { completed: 'complete', failed: 'error', cancelled: 'cancelado' };

const SELO = {
  processing: { texto: 'processando', classe: 'badge-brass' },
  complete: { texto: 'pronto', classe: 'badge-ok' },
  error: { texto: 'falhou', classe: 'badge-danger' },
};

export default function Projeto({ jobId }) {
  const { apiKey, geminiNoMotor, canais } = usePainel();
  const { jobRetentionSeconds } = useAuth();
  // carregando, processing, complete, error, cancelado, sumiu
  const [status, setStatus] = useState('carregando');
  // Progresso vem do backend por estagio, nao por porcentagem: o pipeline sabe
  // onde esta, nao quanto falta dentro do estagio. Ver `_stage_view` no app.py.
  const [stage, setStage] = useState(null);
  const [carregamento, setCarregamento] = useState(SEM_CARREGAMENTO);
  const [canalId, setCanalId] = useState(null);
  // A série em partes (7.6), quando o projeto é uma: nome, partes, as que
  // faltaram. Vem do `/api/status`; motor anterior não manda.
  const [serie, setSerie] = useState(null);
  // O vídeo criado por IA (7.7), quando o projeto é um: a ideia e o título.
  // Não há vídeo de origem para mostrar, e quem falhou pode continuar de onde
  // parou (o roteiro, as imagens e a voz prontos ficam na pasta).
  const [criacao, setCriacao] = useState(null);
  // A compilação dos cortes (7.8), quando o projeto é uma: o título e de
  // quantos cortes e projetos ela é feita. Também não tem vídeo de origem.
  const [compilacao, setCompilacao] = useState(null);
  const [continuando, setContinuando] = useState(false);
  const [erroAoContinuar, setErroAoContinuar] = useState(null);
  const [publicando, setPublicando] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [logs, setLogs] = useState([]);
  const [logsCopied, setLogsCopied] = useState(false);
  const [results, setResults] = useState(null);
  // Collapsed on phones: the log tail is the least useful thing on a 360px
  // screen and it was pushing the actual clips a full scroll down.
  const [logsVisible, setLogsVisible] = useState(() => {
    try { return window.innerWidth >= 768; } catch { return true; }
  });
  // Bulk subtitles: apply one style to every clip of the job (triggered from
  // within a clip's subtitle modal via "apply to all").
  const [bulkSub, setBulkSub] = useState({ running: false, current: 0, total: 0, errors: 0 });
  const [downloadingAll, setDownloadingAll] = useState(false);
  const [editingClip, setEditingClip] = useState(null);
  const [reframingClip, setReframingClip] = useState(null);
  // A prévia: o arquivo ou o link que acabou de ser enviado, ou a cópia que o
  // motor guarda (`/api/source`) quando o projeto é reaberto.
  const midia = useMemo(() => midiaDoProjeto(jobId), [jobId]);

  // Sync state for original video playback
  const [syncedTime, setSyncedTime] = useState(0);
  const [isSyncedPlaying, setIsSyncedPlaying] = useState(false);
  const [syncTrigger, setSyncTrigger] = useState(0);

  // Best clips first; numa série, na ordem das partes (7.6).
  //
  // The clip's INDEX travels with it and is what gets passed down as `index`:
  // it is the clip's identity everywhere else (clip_index on /api/subtitle,
  // /api/edit and publishing, the clip-N.mp4 download name). It is the
  // `clip_index` the motor hangs on each clip, and NOT the array position: the
  // result only carries the clips that rendered, so with the third of five
  // missing, position 2 is the fourth clip (`lib/cortes.js`).
  const rankedClips = useMemo(() => naOrdemDaTela(results?.clips), [results]);

  const aplicar = useCallback((data) => {
    setLogs(linhasDoStatus(data));
    if (data.result) setResults(data.result);
    if ('channel_id' in data) setCanalId(data.channel_id || null);
    if ('serie' in data) setSerie(data.serie || null);
    if ('criacao' in data) setCriacao(data.criacao || null);
    if ('compilacao' in data) setCompilacao(data.compilacao || null);
    setStage(data.stage_index
      ? { label: data.stage_label, index: data.stage_index, total: data.stage_total }
      : null);
    setCarregamento(carregamentoDoStatus(data));
  }, []);

  // Abrir: um pedido ao motor. Um job ainda rodando volta para 'processing', e
  // o efeito de polling faz o resto -- e por isso que reabrir um job em
  // andamento retoma a barra em vez de mostrar uma tela morta.
  useEffect(() => {
    let vivo = true;
    (async () => {
      try {
        const data = await pollJob(jobId);
        if (!vivo) return;
        aplicar(data);
        setStatus(DO_MOTOR[data.status] || 'processing');
      } catch (e) {
        if (!vivo) return;
        // Falha de rede não é projeto perdido: o polling segue perguntando, e
        // o estado certo chega quando o programa responder.
        setStatus(e instanceof JobSumiu ? 'sumiu' : 'processing');
      }
    })();
    return () => { vivo = false; };
  }, [jobId, aplicar]);

  useEffect(() => {
    if (status !== 'processing') return undefined;
    const interval = setInterval(async () => {
      try {
        const data = await pollJob(jobId);
        if (data.result) setResults(data.result);
        if ('serie' in data) setSerie(data.serie || null);
        if ('criacao' in data) setCriacao(data.criacao || null);
        if ('compilacao' in data) setCompilacao(data.compilacao || null);
        if (data.stage_index) {
          setStage({ label: data.stage_label, index: data.stage_index, total: data.stage_total });
        }
        setCarregamento(carregamentoDoStatus(data));
        if (data.status === 'cancelled') {
          // Desfecho proprio, nao erro: quem clicou em cancelar nao deve ver
          // a tela vermelha de falha.
          setStatus('cancelado');
          setStage(null);
          setCancelling(false);
        } else if (data.status === 'completed') {
          // O fim do log (o resumo de tempo do job) sai entre o ultimo poll
          // e este: sem isto, so aparecia reabrindo o projeto.
          if (data.logs) setLogs(linhasDoStatus(data));
          setStatus('complete');
        } else if (data.status === 'failed') {
          const errorMsg = data.error || (data.logs && data.logs.length > 0 ? data.logs[data.logs.length - 1] : 'Process failed');
          setLogs((prev) => [...(data.logs ? linhasDoStatus(data) : prev), `Error: ${errorMsg}`]);
          setStatus('error');
        } else if (data.logs) {
          setLogs(linhasDoStatus(data));
        }
      } catch (e) {
        if (e instanceof JobSumiu) {
          // Apagado noutra aba, ou a pasta saiu do disco: antes o poll batia
          // num 404 a cada 2s para sempre, e a tela ficava presa num projeto
          // fantasma. Agora diz que ele não existe mais.
          setStatus('sumiu');
          return;
        }
        console.error('Polling error', e);
      }
    }, 2000);
    return () => clearInterval(interval);
  }, [status, jobId]);

  // Cancela de verdade: o backend mata o subprocesso E apaga o manifesto de
  // resume. Sem o segundo passo o job voltava sozinho 30s depois.
  const handleCancel = useCallback(async () => {
    if (cancelling) return;
    setCancelling(true);
    try {
      await apiFetch(`/api/jobs/${jobId}/cancel`, { method: 'POST' });
      setStatus('cancelado');
      setStage(null);
    } catch (e) {
      console.error('Cancel failed', e);
    } finally {
      setCancelling(false);
    }
  }, [jobId, cancelling]);

  const continuar = useCallback(async () => {
    setContinuando(true);
    setErroAoContinuar(null);
    // A compilação (7.8) é montada de novo inteira: não há cota a poupar.
    const r = await (compilacao ? refazerCompilacao(jobId) : continuarCriacao(jobId));
    setContinuando(false);
    if (!r.ok) {
      setErroAoContinuar(r.erro);
      return;
    }
    setStage(null);
    setCarregamento(SEM_CARREGAMENTO);
    setStatus('processing');
  }, [jobId, compilacao]);

  const handleCopyLogs = useCallback(async () => {
    try {
      // Com a hora na frente: quem cola o log para investigar lentidao ve
      // quanto cada passo levou, e nao so o que aconteceu.
      const texto = logs.map((linha) => {
        const hora = horaDaLinha(linha);
        return hora ? `[${hora}] ${textoDaLinha(linha)}` : textoDaLinha(linha);
      }).join('\n');
      await navigator.clipboard.writeText(texto);
      setLogsCopied(true);
      setTimeout(() => setLogsCopied(false), 2000);
    } catch (e) {
      console.error('Copy failed', e);
    }
  }, [logs]);

  const handleClipPlay = (startTime) => {
    setSyncedTime(startTime);
    setIsSyncedPlaying(true);
    setSyncTrigger((prev) => prev + 1);
  };

  // A recut replaced the clip's server file with a fresh render (burned layers
  // reset), so update the results and let the ResultCard remount from the new
  // file.
  const handleClipRerendered = (index, data) => {
    setResults((prev) => {
      if (!corteDoIndice(prev?.clips, index)) return prev;
      return {
        ...prev,
        clips: comCorteTrocado(prev.clips, index, (clip) => ({
          ...clip,
          video_url: data.new_video_url,
          start: data.start,
          end: data.end,
          recipe: data.recipe,
        })),
      };
    });
  };

  // Apply one subtitle style to every clip of the job, sequentially.
  const handleBulkSubtitles = async (options) => {
    const clips = results?.clips || [];
    const total = clips.length;
    if (!total) return;
    setBulkSub({ running: true, current: 0, total, errors: 0 });
    let errors = 0;
    for (let i = 0; i < total; i++) {
      setBulkSub({ running: true, current: i + 1, total, errors });
      try {
        const res = await apiFetch('/api/subtitle', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            job_id: jobId,
            clip_index: indiceDoCorte(clips[i], i),
            position: options.position,
            font_size: options.fontSize,
            font_name: options.fontName,
            font_color: options.fontColor,
            border_color: options.borderColor,
            border_width: options.borderWidth,
            bg_color: options.bgColor,
            bg_opacity: options.bgOpacity,
            style: options.style || 'classic',
            highlight_color: options.highlightColor || '#FFD700',
            effect: options.effect || 'none',
            base_opacity: options.baseOpacity ?? 1.0,
            uppercase: options.uppercase || false,
            // Chain from the clip's current server file (its video_url basename).
            input_filename: (clips[i].video_url || '').split('/').pop(),
            // O template escolhido manda no estilo inteiro também no "aplicar a
            // todos" (faltava aqui desde o bloco 2.2), e os emojis (7.2) idem.
            template: options.template || null,
            emojis: typeof options.emojis === 'boolean' ? options.emojis : undefined,
          }),
        });
        if (!res.ok) errors++;
      } catch {
        errors++;
      }
    }
    setBulkSub({ running: false, current: total, total, errors });
    // Refresh results so each ResultCard picks up its new subtitled video_url.
    try {
      const data = await pollJob(jobId);
      if (data.result) setResults(data.result);
    } catch { /* keep current results */ }
  };

  const handleDownloadAll = async () => {
    setDownloadingAll(true);
    try {
      const res = await apiFetch(`/api/jobs/${jobId}/download-all`);
      if (!res.ok) throw new Error(await res.text());
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `virtu-clips_${(jobId || '').slice(0, 8)}.zip`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (e) {
      alert(`Não consegui baixar: ${e.message}`);
    } finally {
      setDownloadingAll(false);
    }
  };

  const doCanal = canalId ? canais.porId[canalId] : null;
  // O vídeo longo (7.8): o episódio de IA, a compilação, ou um corte marcado
  // `formato: longo` no metadata. Ele é horizontal e tem o cartão próprio.
  const longo = Boolean(compilacao) || criacao?.formato === 'longo'
    || Boolean(results?.clips?.some((c) => c?.formato === 'longo'));
  const tipoDoNovo = longo ? 'longo' : criacao ? 'ia' : serie ? 'serie' : 'cortes';
  const buscaDoNovo = [compilacao ? 'modo=cortes' : null, canalId ? `canal=${canalId}` : null]
    .filter(Boolean).join('&');
  const novoHref = hrefDe(`/criar/${tipoDoNovo}${buscaDoNovo ? `?${buscaDoNovo}` : ''}`);
  // "Vídeo longo com estes cortes": a compilação com os cortes deste projeto já
  // escolhidos, na ordem dele.
  const compilarHref = hrefDe(`/criar/longo?modo=cortes&projeto=${jobId}${canalId ? `&canal=${canalId}` : ''}`);
  const editando = editingClip !== null ? corteDoIndice(results?.clips, editingClip) : null;
  const reenquadrando = reframingClip !== null ? corteDoIndice(results?.clips, reframingClip) : null;
  const faltando = serie?.faltando || [];

  // A barra de cima: voltar, o canal do projeto (e trocar), e criar outro.
  // Dentro de um projeto, o que falta e VOLTAR -- o painel herdado so tinha
  // "New Project", que cria em vez de voltar.
  const barra = (
    <div className="shrink-0 px-3 sm:px-4 pt-3 flex flex-wrap items-center gap-2">
      <a href={hrefDe(doCanal ? `/canais/${doCanal.id}` : '/projetos')} className="btn-quiet px-3 py-1.5 text-xs">
        <ArrowLeft size={14} /> {doCanal ? doCanal.name : 'projetos'}
      </a>
      {status !== 'sumiu' && (
        <span className="inline-flex items-center gap-1.5 min-w-0">
          {doCanal && <AvatarDoCanal canal={doCanal} size={20} />}
          <MoverParaCanal jobId={jobId} canalId={canalId} aoMover={setCanalId} />
        </span>
      )}
      <a href={novoHref} className="btn-quiet px-3 py-1.5 text-xs ml-auto">
        <Plus size={14} /> novo
      </a>
    </div>
  );

  if (status === 'carregando') {
    return (
      <div className="h-full flex items-center justify-center gap-2 text-muted text-sm">
        <Loader2 size={15} className="animate-spin" /> abrindo o projeto…
      </div>
    );
  }

  if (status === 'sumiu' || status === 'cancelado') {
    return (
      <div className="h-full flex flex-col">
        {barra}
        <div className="flex-1 flex items-center justify-center p-6">
          <div className="card p-8 max-w-md text-center space-y-3">
            <FolderOpen size={26} className="mx-auto text-muted" />
            <p className="text-ink">
              {status === 'sumiu' ? 'Este projeto não existe mais.' : 'O processamento foi cancelado.'}
            </p>
            <p className="text-muted text-sm">
              {status === 'sumiu'
                ? 'Ele foi apagado, ou a pasta dele saiu do disco.'
                : 'O projeto continua na lista, marcado como cancelado. Dá para começar outro com o mesmo vídeo.'}
            </p>
            <div className="flex flex-wrap justify-center gap-2 pt-1">
              <a href={hrefDe('/projetos')} className="btn-ghost px-4 py-2 text-sm">ver os projetos</a>
              <a href={novoHref} className="btn-primary px-4 py-2 text-sm">
                <Plus size={15} /> {criacao ? 'criar outro vídeo' : 'criar cortes'}
              </a>
            </div>
          </div>
        </div>
      </div>
    );
  }

  const selo = SELO[status] || SELO.processing;

  return (
    <div className="h-full flex flex-col">
      {barra}
      <div className="flex-1 min-h-0 flex flex-col md:flex-row gap-3 md:gap-4 p-3 md:p-4 overflow-y-auto md:overflow-y-hidden custom-scrollbar animate-fade">

        {/* Left Panel: Preview & Status */}
        <div className={`${status === 'complete' ? 'w-full md:w-[30%] lg:w-[25%]' : 'w-full md:w-[55%] lg:w-[60%]'} md:h-full flex flex-col shrink-0 md:shrink card p-3.5 sm:p-6 md:overflow-y-auto custom-scrollbar transition-all duration-700 ease-in-out`}>
          <div className="mb-4 sm:mb-6 flex items-center justify-between gap-2">
            <h2 className="text-sm font-medium text-ink lowercase flex items-center gap-2">
              <Activity className={`text-brass ${status === 'processing' ? 'animate-pulse' : ''}`} size={18} />
              {criacao ? 'criação' : compilacao ? 'compilação' : 'análise ao vivo'}
            </h2>
            <span className={selo.classe}>{selo.texto}</span>
          </div>

          {criacao && (
            // Um vídeo de IA não tem vídeo de origem: no lugar da prévia, a
            // ideia (e o título, quando o roteiro já saiu).
            <div className="mb-4 rounded-input border border-rule2 p-3 space-y-1" data-criacao>
              <p className="flex items-center gap-2 text-sm text-ink min-w-0">
                <Wand2 size={15} className="text-brass shrink-0" />
                <span className="truncate">{criacao.titulo || 'vídeo criado por IA'}</span>
              </p>
              {criacao.formato === 'longo' && (
                <p className="text-[12px] text-ink2 leading-snug" data-episodio>
                  {criacao.historia
                    ? `Episódio ${criacao.episodio} de “${criacao.historia}”`
                    : 'Episódio avulso'}
                  {criacao.duracao_s ? ` · ${Math.round(criacao.duracao_s / 60)} minutos, horizontal` : ''}
                </p>
              )}
              <p className="text-[12px] text-muted leading-snug">
                {criacao.ideia ? `Ideia: ${criacao.ideia}`
                  : criacao.historia ? 'Sem ideia: a história continua de onde parou.'
                    : 'Ideia nova, inventada no estilo do canal.'}
              </p>
            </div>
          )}

          {compilacao && (
            // A compilação também não tem vídeo de origem: diz do que ela é feita.
            <div className="mb-4 rounded-input border border-rule2 p-3 space-y-1" data-compilacao>
              <p className="flex items-center gap-2 text-sm text-ink min-w-0">
                <Film size={15} className="text-brass shrink-0" />
                <span className="truncate">{compilacao.titulo || 'compilação dos cortes'}</span>
              </p>
              <p className="text-[12px] text-muted leading-snug">
                {compilacao.trechos} cortes de {compilacao.projetos} projeto{compilacao.projetos === 1 ? '' : 's'}, horizontal, para o YouTube.
              </p>
            </div>
          )}

          {midia && !criacao && !compilacao && (
            <ProcessingAnimation
              media={midia}
              isComplete={status === 'complete'}
              syncedTime={syncedTime}
              isSyncedPlaying={isSyncedPlaying}
              syncTrigger={syncTrigger}
            />
          )}

          {/* Phones only. The log terminal below starts collapsed, so without
              this the screen would say nothing about what the job is doing. */}
          {status === 'processing' && (
            <div className="sm:hidden mb-3 flex items-start gap-2 text-xs text-ink2 min-w-0">
              <Loader2 size={14} className="animate-spin text-brass shrink-0 mt-px" />
              <span className="min-w-0 leading-snug break-words">
                {logs.length ? textoDaLinha(logs[logs.length - 1]) : 'começando…'}
              </span>
            </div>
          )}

          {/* Progresso e cancelamento. Em CPU a transcricao fica minutos em
              silencio, e silencio sem sinal e o que faz alguem recarregar a
              pagina no meio de um render. */}
          {status === 'processing' && (
            <div className="my-3 space-y-2">
              <div className="flex items-center justify-between gap-3 text-xs">
                <span className="text-ink2 min-w-0 truncate">
                  {stage ? `${stage.index}/${stage.total} · ${stage.label}` : 'preparando…'}
                </span>
                <button
                  type="button"
                  onClick={handleCancel}
                  disabled={cancelling}
                  className="shrink-0 lowercase text-muted hover:text-danger transition-colors disabled:opacity-50"
                >
                  {cancelling ? 'cancelando…' : 'cancelar'}
                </button>
              </div>
              {/* Sem estagio ainda, a barra pulsa em vez de fingir 0%: a fila
                  nao sabe quanto falta e mentir seria pior. */}
              <div className="h-1 w-full bg-paper2 rounded-full overflow-hidden">
                <div
                  className={`h-full bg-brass transition-all duration-700 ease-out ${stage ? '' : 'animate-pulse w-1/6'}`}
                  style={stage ? { width: `${(stage.index / stage.total) * 100}%` } : undefined}
                />
              </div>
              {!criacao && !compilacao && (
                <CarregamentoDosCortes
                  cortes={carregamento.cortes}
                  previsao={carregamento.previsao}
                  semPrevisao={carregamento.semPrevisao}
                  serie={Boolean(serie)}
                />
              )}
            </div>
          )}

          {/* Logs Terminal */}
          <div className={`bg-paper rounded-card border border-rule overflow-hidden flex flex-col transition-all duration-500 ${status === 'complete' ? `min-h-0 opacity-50 hover:opacity-100 ${logsVisible ? 'h-32' : 'h-auto'}` : `flex-1 ${logsVisible ? 'min-h-[160px] sm:min-h-[200px]' : 'min-h-0 flex-none'}`}`}>
            {/* Dois botoes lado a lado, nao um dentro do outro: aninhar o de
                copiar dentro do cabecalho-botao seria HTML invalido. */}
            <div className="w-full px-3.5 sm:px-4 py-2.5 border-b border-rule flex items-center justify-between gap-2 bg-paper2 shrink-0">
              <button
                type="button"
                onClick={() => setLogsVisible(!logsVisible)}
                aria-expanded={logsVisible}
                className="flex items-center gap-2 min-w-0 text-left"
              >
                <span className="readout flex items-center gap-2">
                  <Terminal size={12} /> log
                </span>
              </button>
              <span className="flex items-center gap-2 text-muted shrink-0">
                {!logsVisible && logs.length > 0 && (
                  <span className="readout normal-case">{logs.length}</span>
                )}
                {logs.length > 0 && (
                  <button
                    type="button"
                    onClick={handleCopyLogs}
                    title="Copiar o log inteiro"
                    className="hover:text-ink transition-colors"
                  >
                    {logsCopied ? <Check size={14} className="text-ok" /> : <Copy size={14} />}
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => setLogsVisible(!logsVisible)}
                  aria-expanded={logsVisible}
                  aria-label={logsVisible ? 'Esconder o log' : 'Mostrar o log'}
                  className="hover:text-ink transition-colors"
                >
                  <ChevronDown size={16} className={logsVisible ? '' : 'rotate-180'} />
                </button>
              </span>
            </div>
            {logsVisible && (
              <div className="flex-1 p-3.5 sm:p-4 overflow-y-auto font-mono text-[11px] sm:text-xs space-y-1.5 custom-scrollbar text-muted break-words">
                {logs.map((linha, i) => {
                  const texto = textoDaLinha(linha);
                  return (
                    <div key={i} className={`flex gap-2 ${texto.toLowerCase().includes('error') ? 'text-danger' : 'text-muted'}`}>
                      <span className="text-muted opacity-50 shrink-0 hidden sm:inline min-w-[8ch] tabular-nums">{horaDaLinha(linha)}</span>
                      <span className="min-w-0 break-words">{texto}</span>
                    </div>
                  );
                })}
                {status === 'processing' && (
                  <div className="animate-pulse text-brass">_</div>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Right Panel: Results Grid */}
        <div className={`${status === 'complete' ? 'w-full md:w-[70%] lg:w-[75%]' : 'w-full md:w-[45%] lg:w-[40%]'} md:h-full flex flex-col shrink-0 md:shrink card p-3.5 sm:p-6 transition-all duration-700 ease-in-out`}>
          <div className="mb-4 sm:mb-6 shrink-0 space-y-3">
            <h2 className="font-display uppercase tracking-wide text-lg sm:text-xl text-ink flex flex-wrap items-center gap-2">
              <span className="mr-auto">{criacao || longo ? 'vídeo' : serie ? 'partes' : 'cortes'}</span>
              {results?.clips?.length > 0 && !longo && (
                <span className="readout bg-paper3 px-2.5 py-1 rounded-full">
                  {serie && serie.partes && serie.partes !== results.clips.length
                    ? `${results.clips.length} de ${serie.partes}`
                    : results.clips.length}{' '}
                  {serie ? 'parte' : 'corte'}{results.clips.length === 1 ? '' : 's'}
                </span>
              )}
              {/* Tokens, e nao dolares (25-set-2026): o selo dizia "GEMINI · $0.012"
                  com chave gratuita, que nao cobra nada. Quem respondeu e quanto
                  custaria ficam no title. */}
              {results?.cost_analysis && (
                <span className="readout bg-paper3 px-2.5 py-1 rounded-full" title={seloDaIA(results.cost_analysis).detalhe}>
                  {seloDaIA(results.cost_analysis).texto}
                </span>
              )}
            </h2>
            {serie && (
              // A série em partes (7.6): o nome, e as partes na ordem. A que
              // não renderizou não entra na agenda, e a tela diz qual.
              <div className="text-[13px] space-y-1" data-serie={serie.id || ''}>
                <p className="flex items-center gap-2 text-ink2 min-w-0">
                  <ListVideo size={15} className="text-brass shrink-0" />
                  <span className="truncate">{serie.nome || 'série em partes'}</span>
                  <span className="readout normal-case shrink-0">{textoDaSerie(serie)}</span>
                </p>
                {faltando.length > 0 && (
                  <p className="flex items-start gap-1.5 text-danger">
                    <AlertTriangle size={14} className="shrink-0 mt-0.5" />
                    <span>
                      {faltando.length === 1 ? 'A parte' : 'As partes'} {faltando.join(', ')}{' '}
                      {faltando.length === 1 ? 'não saiu' : 'não saíram'}, nem na tentativa sem o enquadramento
                      (o log do projeto diz o erro). A série vai para a agenda sem {faltando.length === 1 ? 'ela' : 'elas'}.
                    </span>
                  </p>
                )}
              </div>
            )}
            {results?.clips?.length > 0 && status === 'complete' && (
              <div className="flex flex-col sm:flex-row sm:justify-end items-stretch sm:items-center gap-2">
                {!longo && !criacao && results.clips.length > 1 && (
                  // Os cortes deste projeto viram um vídeo horizontal longo (7.8).
                  <a href={compilarHref} className="btn-ghost px-3 py-2 text-xs"
                     title="Juntar estes cortes num vídeo horizontal longo para o YouTube">
                    <Film size={14} />vídeo longo com estes cortes
                  </a>
                )}
                <button
                  onClick={() => setPublicando((v) => !v)}
                  aria-expanded={publicando}
                  className="btn-ghost px-3 py-2 text-xs"
                  title="Publicar ou agendar os cortes num canal ou numa conta"
                >
                  <Send size={14} />publicar
                </button>
                <button
                  onClick={handleDownloadAll}
                  disabled={downloadingAll}
                  className="btn-ghost px-3 py-2 text-xs"
                  title="Baixar todos os cortes num ZIP"
                >
                  {downloadingAll
                    ? <><Loader2 size={14} className="animate-spin" />juntando…</>
                    : <><Download size={14} />baixar todos</>}
                </button>
              </div>
            )}
          </div>

          {publicando && status === 'complete' && results?.clips?.length > 0 && (
            // O "publicar" da Agenda, com este projeto já escolhido e o canal
            // dele como destino (etapa 7.3: o corte vira um galho por conta).
            <div className="mb-3 shrink-0">
              <PublicacoesTab
                key={canalId || 'sem-canal'}
                secoes={['publicar']}
                projeto={jobId}
                canalDoProjeto={canalId}
                serie={!!serie}
                longo={longo}
              />
            </div>
          )}

          {status === 'complete' && results?.clips?.length > 0 && jobRetentionSeconds > 0 && (
            // Só aparece se alguém ligou a limpeza por idade
            // (JOB_RETENTION_SECONDS): o padrão deste fork é nunca apagar.
            <div className="mb-2 px-3 py-2.5 rounded-input bg-paper3 border border-paper3 text-sm">
              <span className="text-ink">Os cortes ficam guardados por {formatRetention(jobRetentionSeconds)} e depois são apagados.</span>{' '}
              <span className="text-muted">Baixe o que quiser manter, ou aumente o JOB_RETENTION_SECONDS no .env.</span>
            </div>
          )}

          <div className="flex-1 overflow-y-auto custom-scrollbar p-1">
            {/* Colunas pelo espaço que SOBRA, não pela largura da janela: com o
                menu lateral (7.1), o `xl:grid-cols-2` de antes dava cartões de
                ~330 px numa tela de 1280, e os rótulos dos botões se sobrepunham.
                Duas colunas só quando cada cartão ganha pelo menos 24rem. */}
            {results && results.clips && results.clips.length > 0 && longo ? (
              <div className="space-y-4 pb-10">
                {rankedClips.map(({ clip, index: i }) => (
                  <VideoLongo key={`${jobId}-${i}-${clip.video_url || ''}`} clip={clip} index={i} />
                ))}
              </div>
            ) : results && results.clips && results.clips.length > 0 ? (
              <div className={`grid gap-4 pb-10 ${status === 'complete' ? 'grid-cols-[repeat(auto-fill,minmax(min(100%,24rem),1fr))]' : 'grid-cols-1'}`}>
                {rankedClips.map(({ clip, index: i }) => (
                  <ResultCard
                    key={`${jobId}-${i}-${clip.video_url || ''}`}
                    clip={clip}
                    index={i}
                    jobId={jobId}
                    onEditClip={(index) => setEditingClip(index)}
                    onReframeClip={(index) => setReframingClip(index)}
                    geminiApiKey={apiKey}
                    geminiNoMotor={geminiNoMotor}
                    onPlay={(time) => handleClipPlay(time)}
                    onPause={() => setIsSyncedPlaying(false)}
                    onBulkSubtitle={handleBulkSubtitles}
                    clipCount={results.clips.length}
                    bulkProgress={bulkSub}
                  />
                ))}
              </div>
            ) : status === 'processing' ? (
              <div className="h-full min-h-[140px] flex flex-col items-center justify-center text-muted space-y-3 text-center px-4">
                <Loader2 size={28} className="animate-spin text-brass" />
                <p className="text-sm lowercase">{criacao || compilacao ? 'fazendo o vídeo…' : 'esperando os cortes…'}</p>
                <p className="text-xs text-muted/80 max-w-[26ch] leading-snug">
                  {compilacao
                    ? 'Os trechos, a legenda e a montagem: ele aparece aqui quando ficar pronto.'
                    : criacao
                      ? 'Roteiro, imagens, narração e montagem: ele aparece aqui quando ficar pronto.'
                      : 'Eles aparecem aqui um a um, conforme cada um termina.'}
                </p>
              </div>
            ) : status === 'error' && compilacao ? (
              <div className="h-full min-h-[120px] flex flex-col items-center justify-center text-center gap-2.5 px-4" data-refazer-compilacao>
                <p className="text-danger">A compilação parou no meio.</p>
                <p className="text-muted text-xs max-w-[40ch]">
                  O log ao lado diz onde. Se um corte sumiu do disco, faça outra compilação sem ele; se o programa
                  foi fechado no meio, montar de novo refaz o vídeo (nada ali gasta cota).
                </p>
                <button type="button" className="btn-primary px-4 py-2 text-sm" onClick={continuar} disabled={continuando}>
                  {continuando ? <Loader2 size={14} className="animate-spin" /> : <RotateCcw size={14} />} montar de novo
                </button>
                {erroAoContinuar && <p className="text-sm text-danger max-w-[44ch]">{erroAoContinuar}</p>}
              </div>
            ) : status === 'error' && criacao ? (
              <div className="h-full min-h-[120px] flex flex-col items-center justify-center text-center gap-2.5 px-4" data-continuar-criacao>
                <p className="text-danger">O vídeo parou no meio.</p>
                <p className="text-muted text-xs max-w-[40ch]">
                  O log ao lado diz onde. O roteiro, as imagens e a narração que já saíram ficam guardados: continuar
                  não gasta a cota de novo com eles.
                </p>
                <button type="button" className="btn-primary px-4 py-2 text-sm" onClick={continuar} disabled={continuando}>
                  {continuando ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />} continuar de onde parou
                </button>
                {erroAoContinuar && <p className="text-sm text-danger max-w-[44ch]">{erroAoContinuar}</p>}
              </div>
            ) : status === 'error' ? (
              <div className="h-full min-h-[120px] flex flex-col items-center justify-center text-center gap-2 px-4">
                <p className="text-danger">O processamento falhou.</p>
                <p className="text-muted text-xs max-w-[32ch]">O log ao lado diz onde. Copie e cole na conversa para pedir ajuda.</p>
              </div>
            ) : null}
          </div>
        </div>
      </div>

      {editando && (
        <ClipEditor
          jobId={jobId}
          clipIndex={editingClip}
          clipTitle={editando.video_title_for_youtube_short || ''}
          onClose={() => setEditingClip(null)}
          onRerendered={handleClipRerendered}
        />
      )}
      {reenquadrando && (
        <ReframeEditor
          jobId={jobId}
          clipIndex={reframingClip}
          clipTitle={reenquadrando.video_title_for_youtube_short || ''}
          onClose={() => setReframingClip(null)}
          onReframed={handleClipRerendered}
        />
      )}
    </div>
  );
}
