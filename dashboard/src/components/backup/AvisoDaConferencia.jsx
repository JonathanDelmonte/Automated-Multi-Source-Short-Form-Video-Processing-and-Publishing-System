import React from 'react';
import { PauseCircle } from 'lucide-react';
import { fraseDoQueFalta } from '../../lib/backup.js';
import { hrefDe } from '../../lib/rota';

// Em toda tela, enquanto a conferência espera: os posts e a automação estão
// parados, e quem abre a Agenda ou o canal precisa saber por quê. A segunda conta
// da instalação também para, e quem confere é o dono.
export default function AvisoDaConferencia({ backup }) {
  const conferencia = backup.tela?.conferencia;
  if (!conferencia && !backup.parado) return null;
  return (
    <div className="mx-3 sm:mx-6 mt-3 px-3.5 sm:px-4 py-3 bg-paper2 border border-[color:var(--color-warn)] rounded-card flex flex-wrap items-center justify-between gap-2.5 sm:gap-4 shrink-0 animate-fade"
         role="status" data-aviso-da-conferencia>
      <div className="flex items-start sm:items-center gap-2.5 sm:gap-3 text-sm min-w-0 flex-1">
        <PauseCircle size={16} className="shrink-0 text-warn mt-0.5 sm:mt-0" />
        <div className="min-w-0">
          <span className="font-medium text-ink">Os posts e a automação estão parados.</span>{' '}
          <span className="text-muted">
            Uma cópia de segurança voltou. {conferencia ? fraseDoQueFalta(conferencia.pendentes)
              : 'Falta o dono desta instalação conferir a lista dele.'}
          </span>
        </div>
      </div>
      {conferencia && (
        <a href={hrefDe('/configuracoes/backup')} className="btn-quiet px-3 py-1.5 text-xs shrink-0 w-full sm:w-auto">
          conferir
        </a>
      )}
    </div>
  );
}
