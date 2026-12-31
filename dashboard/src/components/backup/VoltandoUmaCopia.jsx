import React, { useEffect, useState } from 'react';
import { Loader2 } from 'lucide-react';
import { PRAZO_DA_VOLTA_MS, fraseDaVolta } from '../../lib/backup.js';
import { desistirDaVolta } from '../../lib/backupNoMotor';

// Enquanto uma cópia volta, o painel inteiro espera: o que a pessoa mudasse agora
// iria para um banco que está saindo de cena (o motor recusa, e a tela diz por
// quê). Quando o programa abre de novo, o `useBackup` recarrega a página.
export default function VoltandoUmaCopia({ voltando, origem, aoDesistir }) {
  const { etapa } = voltando;
  const [demorou, setDemorou] = useState(false);
  const [erro, setErro] = useState(null);

  useEffect(() => {
    setDemorou(false);
    if (etapa !== 'reiniciando') return undefined;
    const t = setTimeout(() => setDemorou(true), PRAZO_DA_VOLTA_MS);
    return () => clearTimeout(t);
  }, [etapa]);

  const desistir = async () => {
    setErro(null);
    const r = await desistirDaVolta();
    if (r.ok) aoDesistir(r.data);
    else setErro(r.erro);
  };

  return (
    <div className="fixed inset-0 z-[110] bg-black/80 flex items-center justify-center p-4" role="alertdialog"
         aria-modal="true" aria-label="voltando uma cópia" data-voltando={etapa}>
      <div className="card max-w-md w-full p-6 space-y-4 text-center">
        <img src="/virtu-clips.png" alt="" className="mx-auto h-12 w-auto" />
        <p className="flex items-start justify-center gap-2.5 text-sm text-ink2 leading-relaxed" role="status">
          <Loader2 size={16} className="animate-spin text-brass shrink-0 mt-1" />
          <span>{fraseDaVolta(etapa, { origem, demorou })}</span>
        </p>
        {etapa === 'esperando' && (
          <button type="button" className="btn-quiet px-3 py-1.5 text-xs" onClick={desistir} data-desistir>
            desistir: ficar com o que há agora
          </button>
        )}
        {erro && <p className="text-danger text-xs">{erro}</p>}
      </div>
    </div>
  );
}
