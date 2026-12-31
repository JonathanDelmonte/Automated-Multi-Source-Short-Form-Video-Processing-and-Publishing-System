import React, { useState } from 'react';
import { ArrowRight, DatabaseBackup, X } from 'lucide-react';
import { assuntoDoInicio } from '../../lib/backup.js';
import { usePainel } from '../../lib/painel';
import { hrefDe } from '../../lib/rota';

// O backup no Início (etapa 7.12): só quando ele pede alguém -- as cópias pararam
// de sair, o segundo lugar encheu ou sumiu há dias -- e, uma vez, a lembrança de
// que elas só existem neste computador. Com tudo em dia, nada aparece.

const SO_AQUI = 'cortes_backup_so_aqui';

function lerEscondido() {
  try {
    return localStorage.getItem(SO_AQUI) === 'escondido';
  } catch {
    return false;
  }
}

const COR = { problema: 'text-danger', atencao: 'text-warn' };

export default function BackupNoInicio({ temAlgo }) {
  const { backup } = usePainel();
  const [escondido, setEscondido] = useState(lerEscondido);
  const assunto = assuntoDoInicio(backup.tela, { temAlgo });
  if (!assunto || (assunto.id === 'so_aqui' && escondido)) return null;

  const esconder = () => {
    try { localStorage.setItem(SO_AQUI, 'escondido'); } catch { /* vale só nesta aba */ }
    setEscondido(true);
  };
  return (
    <section className="card p-4 flex flex-wrap sm:flex-nowrap items-center gap-x-3 gap-y-2.5" data-backup-no-inicio={assunto.id}>
      <DatabaseBackup size={17} className={`shrink-0 ${COR[assunto.nivel] || 'text-muted'}`} />
      <p className="text-sm text-ink2 leading-snug min-w-0 flex-1 basis-48">{assunto.texto}</p>
      <span className="flex items-center gap-1.5 ml-auto shrink-0">
        <a href={hrefDe('/configuracoes/backup')} className="btn-quiet px-3 py-1.5 text-xs">
          {assunto.id === 'so_aqui' ? 'escolher' : 'ver o backup'} <ArrowRight size={13} />
        </a>
        {assunto.id === 'so_aqui' && (
          <button type="button" onClick={esconder} aria-label="esconder este aviso" title="esconder"
                  className="p-1.5 text-muted hover:text-ink2">
            <X size={14} />
          </button>
        )}
      </span>
    </section>
  );
}
