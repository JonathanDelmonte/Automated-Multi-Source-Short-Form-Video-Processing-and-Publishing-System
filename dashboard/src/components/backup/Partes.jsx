import React, { useState } from 'react';
import { AlertTriangle, CheckCircle2, Clock, Download, Loader2 } from 'lucide-react';
import { MOTIVOS, quandoDaCopia } from '../../lib/backup.js';
import { bytes } from '../../lib/uso.js';

// As peças que os blocos do backup dividem.

const TOM = {
  ok: { icone: CheckCircle2, cor: 'text-ok' },
  espera: { icone: Clock, cor: 'text-muted' },
  atencao: { icone: AlertTriangle, cor: 'text-warn' },
  problema: { icone: AlertTriangle, cor: 'text-danger' },
};

// Uma linha de estado: `{ nivel, texto }` das regras de `lib/backup.js`.
export function Estado({ estado, id }) {
  if (!estado) return null;
  const { icone: Icone, cor } = TOM[estado.nivel] || TOM.espera;
  return (
    <p className="flex items-start gap-2 text-sm text-ink2 leading-snug" data-estado={id} data-nivel={estado.nivel}>
      <Icone size={15} className={`shrink-0 mt-0.5 ${cor}`} />
      <span className="min-w-0">{estado.texto}</span>
    </p>
  );
}

export function Bloco({ titulo, id, children }) {
  return (
    <div className="space-y-3 border-t border-rule pt-4" data-bloco={id}>
      <h3 className="eyebrow">{titulo}</h3>
      {children}
    </div>
  );
}

const DE_INICIO = 6;

// Uma lista de cópias, com o "voltar para esta" em cada uma. `aoBaixar` só na
// lista daqui: as do segundo lugar já estão numa pasta que a pessoa abre.
export function ListaDeCopias({ copias, aoVoltar, aoBaixar = null, baixando = null }) {
  const [todas, setTodas] = useState(false);
  return (
    <>
      <ul className="divide-y divide-[color:var(--color-rule)] border border-rule rounded-input" data-lista-de-copias>
        {(todas ? copias : copias.slice(0, DE_INICIO)).map((c) => (
          <li key={c.nome} className="px-3 py-2 flex flex-wrap items-center justify-between gap-x-3 gap-y-1.5">
            <span className="min-w-0 text-[13px] leading-snug">
              <span className="text-ink2">{quandoDaCopia(c)}</span>
              <span className="text-muted"> · {MOTIVOS[c.motivo] || c.motivo} · {bytes(c.bytes)}</span>
            </span>
            <span className="flex items-center gap-1.5 ml-auto">
              {aoBaixar && (
                <button type="button" className="btn-quiet px-2.5 py-1 text-xs" disabled={Boolean(baixando)}
                        title="Baixar esta cópia, sem as chaves" onClick={() => aoBaixar(c.nome)}>
                  {baixando === c.nome ? <Loader2 size={12} className="animate-spin" /> : <Download size={12} />} baixar
                </button>
              )}
              <button type="button" className="btn-ghost px-2.5 py-1 text-xs" onClick={() => aoVoltar(c)}>
                voltar para esta
              </button>
            </span>
          </li>
        ))}
      </ul>
      {!todas && copias.length > DE_INICIO && (
        <button type="button" className="text-xs text-muted hover:text-ink2" onClick={() => setTodas(true)}>
          ver as {copias.length}
        </button>
      )}
    </>
  );
}
