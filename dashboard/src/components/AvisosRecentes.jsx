import React, { useEffect, useState } from 'react';
import {
  AlertTriangle, ArrowRight, Bell, Bot, CheckCircle2, Clock, DatabaseBackup, ExternalLink, Gauge,
  HardDrive, KeyRound, Power, PowerOff, Scissors, ShieldAlert, ShieldCheck, XCircle,
} from 'lucide-react';
import { apiFetch } from '../lib/api';
import { TOM_DO_TIPO, avisosDoInicio, destinoDoAviso, quandoFoi, situacaoDosAvisos } from '../lib/avisos';
import { usePainel } from '../lib/painel';
import { hrefDe } from '../lib/rota';

// Os avisos recentes no Início (etapa 7.11): o que aconteceu nos últimos dias
// -- o post que saiu, o que falhou, o vídeo que ficou pronto. São os mesmos
// que vão para o celular; o histórico fica no programa mesmo para quem não
// configurou o celular. Um programa de antes da 7.11 responde 404, e o bloco
// não aparece.

const ICONE_DO_TIPO = {
  postou: CheckCircle2,
  video_pronto: Scissors,
  voltou: Power,
  hora_de_postar: Clock,
  aprovacao: ShieldCheck,
  automacao: Bot,
  cota: Gauge,
  disco: HardDrive,
  backup: DatabaseBackup,
  falhou: XCircle,
  video_parou: AlertTriangle,
  conexao: KeyRound,
  recusado: ShieldAlert,
  desligado: PowerOff,
};

const COR_DO_TOM = { ok: 'text-ok', espera: 'text-ink2', atencao: 'text-warn', erro: 'text-danger' };

const QUANTOS = 5;

function Aviso({ aviso }) {
  const Icone = ICONE_DO_TIPO[aviso.tipo] || Bell;
  const destino = destinoDoAviso(aviso);
  const conteudo = (
    <>
      <Icone size={15} className={`shrink-0 mt-0.5 ${COR_DO_TOM[TOM_DO_TIPO[aviso.tipo]] || 'text-muted'}`} />
      <span className="min-w-0 flex-1">
        <span className="block text-sm text-ink truncate">{aviso.titulo}</span>
        {aviso.texto && <span className="block text-xs text-muted line-clamp-2 break-words">{aviso.texto}</span>}
      </span>
      <span className="text-[11px] text-muted shrink-0 whitespace-nowrap">{quandoFoi(aviso.quando)}</span>
      {destino && (destino.externo
        ? <ExternalLink size={13} className="text-muted group-hover:text-ink shrink-0 mt-0.5" />
        : <ArrowRight size={13} className="text-muted group-hover:text-ink shrink-0 mt-0.5" />)}
    </>
  );
  const classe = 'flex items-start gap-2.5 px-4 py-2.5 min-w-0';
  if (!destino) return <li className={classe} data-aviso={aviso.tipo}>{conteudo}</li>;
  return (
    <li data-aviso={aviso.tipo}>
      <a href={destino.externo ? destino.href : hrefDe(destino.href)}
         {...(destino.externo ? { target: '_blank', rel: 'noopener noreferrer' } : {})}
         className={`${classe} group hover:bg-paper3 transition-colors`}>
        {conteudo}
      </a>
    </li>
  );
}

export default function AvisosRecentes() {
  const { canais } = usePainel();
  const [tela, setTela] = useState(undefined);
  const [todos, setTodos] = useState(false);

  useEffect(() => {
    let vivo = true;
    (async () => {
      try {
        const r = await apiFetch('/api/avisos');
        const data = r.ok ? await r.json() : null;
        if (vivo) setTela(data);
      } catch {
        if (vivo) setTela(null);
      }
    })();
    return () => { vivo = false; };
  }, []);

  if (!tela) return null;
  const recentes = todos ? (tela.recentes || []) : avisosDoInicio(tela, QUANTOS);
  const situacao = situacaoDosAvisos(tela);
  const temContas = canais.canais.some((c) => (c.contas || []).length > 0);
  // Sem nada para mostrar e sem motivo para chamar: o bloco não ocupa lugar.
  const convidar = situacao !== 'ligado' && (recentes.length > 0 || temContas);
  if (recentes.length === 0 && !convidar) return null;

  return (
    <section className="space-y-3" data-avisos-recentes={situacao}>
      <div className="flex items-center justify-between gap-3">
        <p className="eyebrow">avisos</p>
        <a href={hrefDe('/configuracoes/avisos')} className="text-xs text-muted hover:text-ink2">
          {situacao === 'ligado' ? 'no celular' : 'receber no celular'}
        </a>
      </div>
      {recentes.length > 0 && (
        <ul className="card divide-y divide-[color:var(--color-rule)] overflow-hidden">
          {recentes.map((a) => <Aviso key={a.id || `${a.tipo}-${a.quando}`} aviso={a} />)}
        </ul>
      )}
      {!todos && (tela.recentes || []).length > QUANTOS && (
        <button type="button" className="text-xs text-muted hover:text-ink2" onClick={() => setTodos(true)}>
          ver os {(tela.recentes || []).length} dos últimos 7 dias
        </button>
      )}
      {convidar && (
        <a href={hrefDe('/configuracoes/avisos')}
           className="card p-3 flex items-center gap-2.5 text-[13px] text-ink2 hover:border-rule2 transition-colors">
          <Bell size={15} className="text-muted shrink-0" />
          <span className="min-w-0 flex-1">
            {situacao === 'desligado'
              ? 'Os avisos no celular estão desligados.'
              : 'Receba no celular quando um post sai, falha ou espera você — de graça, sem cadastro.'}
          </span>
          <ArrowRight size={14} className="text-muted shrink-0" />
        </a>
      )}
    </section>
  );
}
