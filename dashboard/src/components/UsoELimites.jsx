import React, { useCallback, useEffect, useState } from 'react';
import { Bell, Bot, HardDrive, ImageIcon, Loader2, RefreshCw } from 'lucide-react';
import IconePlataforma from './ui/IconePlataforma';
import { apiFetch } from '../lib/api';
import { resumoDoEnvio } from '../lib/avisos';
import { hrefDe } from '../lib/rota';
import { horaLocal } from '../lib/saude';
import { fraseDosQueTreinam, linhasDaIA, linhasDaMidia, linhasDoYouTube, resumoDoDisco } from '../lib/uso';

// Uso e limites (etapa 7.11): o que o dia já gastou de cada cota gratuita e
// quanto sobra no disco. A tela prometia isso desde a 7.1, e o motor passou a
// medir (`GET /api/uso`). As contas e as frases moram em `lib/uso.js`.
//
// Um programa de antes da 7.11 responde 404: aí fica o que ele já sabia dizer
// (os envios do YouTube, pelo `/api/contas`) e o pedido de atualizar.

const COR_DA_BARRA = { ok: 'bg-ink2', quase: 'bg-warn', cheio: 'bg-danger' };

function Barra({ fracao, nivel, rotulo }) {
  if (fracao === null || fracao === undefined) return null;
  const pct = Math.round(fracao * 100);
  return (
    <div className="h-1.5 rounded-full bg-paper3 overflow-hidden" role="progressbar"
         aria-label={rotulo} aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct}>
      <div className={`h-full ${COR_DA_BARRA[nivel] || COR_DA_BARRA.ok}`}
           style={{ width: `${Math.max(pct, fracao > 0 ? 2 : 0)}%` }} />
    </div>
  );
}

function Linha({ linha, detalhe }) {
  return (
    <li className="space-y-1" data-linha={linha.id}>
      {/* Quebra em vez de cortar: no celular o nome da IA e o que mais importa
          na linha, e o numero desce para baixo dele. */}
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5 text-[13px]">
        <span className="text-ink2 min-w-0 break-words">
          {linha.nome}
          {detalhe && <span className="text-muted text-xs"> · {detalhe}</span>}
        </span>
        <span className={`text-xs ml-auto text-right ${linha.nivel === 'cheio' ? 'text-danger' : linha.nivel === 'quase' ? 'text-warn' : 'text-muted'}`}>
          {linha.texto}
        </span>
      </div>
      <Barra fracao={linha.fracao} nivel={linha.nivel} rotulo={`${linha.nome}: ${linha.texto}`} />
    </li>
  );
}

function Grupo({ titulo, icone, rodape, children }) {
  return (
    <div className="space-y-2">
      <p className="eyebrow flex items-center gap-1.5">{icone} {titulo}</p>
      {children}
      {rodape && <p className="text-muted text-xs leading-snug">{rodape}</p>}
    </div>
  );
}

// O que um programa de antes da 7.11 sabe dizer.
function UsoAntigo() {
  const [quota, setQuota] = useState(undefined);
  useEffect(() => {
    let vivo = true;
    (async () => {
      try {
        const res = await apiFetch('/api/contas');
        const data = res.ok ? await res.json() : {};
        if (vivo) setQuota(data.quota_youtube || null);
      } catch {
        if (vivo) setQuota(null);
      }
    })();
    return () => { vivo = false; };
  }, []);
  return (
    <div className="space-y-2" data-uso="motor-antigo">
      {quota && (
        <p className="text-sm text-ink2">
          YouTube: <span className="text-ink">{quota.uploads_hoje}</span> de {quota.uploads_por_dia} envios hoje pela API.
        </p>
      )}
      <p className="text-muted text-[13px] leading-snug">
        Atualize o programa deste computador para ver aqui quanto cada IA gratuita já usou hoje, a cota do
        YouTube, as imagens e a voz da criação por IA e o disco. O aviso no topo do site tem o botão.
      </p>
    </div>
  );
}

export default function UsoELimites() {
  // undefined: carregando; null: o programa é de antes da 7.11; 'erro'.
  const [uso, setUso] = useState(undefined);
  const [recarregando, setRecarregando] = useState(false);

  const carregar = useCallback(async () => {
    try {
      const res = await apiFetch('/api/uso');
      if (res.status === 404) { setUso(null); return; }
      setUso(res.ok ? await res.json() : 'erro');
    } catch {
      setUso('erro');
    }
  }, []);

  useEffect(() => { carregar(); }, [carregar]);

  if (uso === undefined) return <Loader2 size={16} className="animate-spin text-muted" />;
  if (uso === null) return <UsoAntigo />;
  if (uso === 'erro') return <p className="text-danger text-sm">Não consegui ler o uso deste computador.</p>;

  const ias = linhasDaIA(uso.ia?.provedores);
  const youtube = linhasDoYouTube(uso.youtube);
  const midia = linhasDaMidia(uso.midia);
  const disco = resumoDoDisco(uso.disco);
  const treinam = fraseDosQueTreinam(ias);
  const zeraIA = horaLocal(uso.ia?.zera_em);
  const zeraYouTube = horaLocal(uso.youtube?.zera_em);

  return (
    <div className="space-y-5" data-uso="ok">
      <Grupo
        titulo="IAs de texto"
        icone={<Bot size={12} />}
        rodape={ias.length > 0 && (
          <>
            Os limites são os do plano gratuito de cada uma{zeraIA ? ` e zeram ${zeraIA}` : ''}. Quando uma
            acaba, o programa passa à seguinte sozinho.
            {treinam && ` ${treinam}`}
          </>
        )}
      >
        {ias.length > 0 ? (
          <ul className="space-y-2.5">
            {ias.map((l) => <Linha key={l.id} linha={l} detalhe={l.modelo} />)}
          </ul>
        ) : (
          <p className="text-muted text-[13px] leading-snug">
            Nenhuma IA com chave neste computador.{' '}
            <a href={hrefDe('/configuracoes/chaves')} className="text-ink2 underline underline-offset-2">Colar uma chave</a>.
          </p>
        )}
      </Grupo>

      {youtube.length > 0 && (
        <Grupo
          titulo="YouTube"
          icone={<IconePlataforma platform="youtube" size={12} mono />}
          rodape={`Os envios contam todas as contas ligadas pelo mesmo cadastro do aplicativo.${zeraYouTube ? ` A cota zera ${zeraYouTube}.` : ''}`}
        >
          <ul className="space-y-2.5">
            {youtube.map((l) => <Linha key={l.id} linha={l} />)}
          </ul>
        </Grupo>
      )}

      {midia.length > 0 && (
        <Grupo titulo="criação por IA" icone={<ImageIcon size={12} />}>
          <ul className="space-y-2.5">
            {midia.map((l) => <Linha key={l.id} linha={l} />)}
          </ul>
        </Grupo>
      )}

      {uso.avisos && (
        <Grupo titulo="avisos no celular" icone={<Bell size={12} />}>
          <p className="text-[13px] text-ink2">
            {uso.avisos.ligado
              ? `${resumoDoEnvio(uso.avisos)}.`
              : (
                <>
                  Desligados.{' '}
                  <a href={hrefDe('/configuracoes/avisos')} className="text-muted underline underline-offset-2 hover:text-ink2">
                    Ligar
                  </a>
                </>
              )}
          </p>
        </Grupo>
      )}

      {disco && (
        <Grupo
          titulo="disco"
          icone={<HardDrive size={12} />}
          rodape={disco.pouco && disco.minimo && (
            <>
              Abaixo de {disco.minimo} livres, um vídeo longo pode parar no meio.{' '}
              <a href={hrefDe('/projetos')} className="text-ink2 underline underline-offset-2">Apagar projetos antigos</a>.
            </>
          )}
        >
          <ul className="space-y-2.5">
            <Linha linha={{ id: 'disco', nome: 'este computador', texto: disco.texto, fracao: disco.fracao, nivel: disco.nivel }}
                   detalhe={disco.projetos} />
          </ul>
        </Grupo>
      )}

      <button type="button" className="btn-quiet px-2.5 py-1 text-xs" disabled={recarregando}
              onClick={async () => { setRecarregando(true); await carregar(); setRecarregando(false); }}>
        <RefreshCw size={12} className={recarregando ? 'animate-spin' : ''} /> ver de novo
      </button>
    </div>
  );
}
