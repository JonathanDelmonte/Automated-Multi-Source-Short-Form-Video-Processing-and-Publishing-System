import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, ArrowRight, Loader2 } from 'lucide-react';
import Modal from '../ui/Modal';
import {
  FICAM, VOLTAM, avisosDaVolta, comparar, fraseDoImpedimento, quandoDaCopia,
} from '../../lib/backup.js';
import { conferirCopia, voltarParaCopia } from '../../lib/backupNoMotor';

// Antes de voltar para uma cópia: o motor a abre inteira, confere cada byte, e a
// tela mostra o que há nela ao lado do que há hoje. Nada muda até o botão.
//
// `alvo` é `{ origem, nome, instalacao }`; a que veio num arquivo já chega
// conferida, em `resumo`.

function Comparacao({ naCopia, agora }) {
  return (
    <table className="w-full text-sm" data-comparacao>
      <thead>
        <tr className="text-muted text-xs">
          <th className="text-left font-normal pb-1.5"><span className="sr-only">o quê</span></th>
          <th className="text-right font-normal pb-1.5 px-3">na cópia</th>
          <th className="text-right font-normal pb-1.5">agora</th>
        </tr>
      </thead>
      <tbody>
        {comparar(naCopia, agora).map((l) => (
          <tr key={l.id} className="border-t border-rule" data-linha={l.id}>
            <td className="py-1.5 text-ink2">{l.nome}</td>
            <td className={`py-1.5 px-3 text-right tabular-nums ${l.muda ? 'text-ink font-medium' : 'text-ink2'}`}>{l.copia}</td>
            <td className="py-1.5 text-right tabular-nums text-muted">{l.agora === null ? '?' : l.agora}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export default function VoltarPara({ alvo, resumo: jaConferida = null, aoFechar, aoVoltar }) {
  const [resumo, setResumo] = useState(jaConferida);
  const [erro, setErro] = useState(null);
  const [voltando, setVoltando] = useState(false);

  const conferir = useCallback(async () => {
    setErro(null);
    const r = await conferirCopia(alvo);
    if (r.ok) setResumo(r.data);
    else setErro(r.erro);
  }, [alvo]);
  useEffect(() => { if (!jaConferida) conferir(); }, [jaConferida, conferir]);

  const voltar = async () => {
    setVoltando(true);
    setErro(null);
    const r = await voltarParaCopia(alvo);
    if (r.ok) { aoVoltar(r.data.voltando); return; }
    setVoltando(false);
    setErro(r.erro);
  };

  const impedimento = fraseDoImpedimento(resumo?.impedimento);
  const quando = quandoDaCopia(resumo?.copia);
  return (
    <Modal
      isOpen
      onClose={voltando ? undefined : aoFechar}
      hideClose={voltando}
      eyebrow="BACKUP"
      title={quando ? `Voltar para a cópia de ${quando}?` : 'Voltar para esta cópia?'}
      footer={(
        <div className="flex flex-wrap gap-3">
          <button type="button" className="btn-ghost flex-1 px-4 py-2 text-sm" onClick={aoFechar} disabled={voltando}>
            cancelar
          </button>
          {impedimento ? (
            <button type="button" className="btn-primary flex-1 px-4 py-2 text-sm" onClick={conferir}>
              olhar de novo
            </button>
          ) : (
            <button type="button" className="btn-primary flex-1 px-4 py-2 text-sm whitespace-nowrap"
                    onClick={voltar} disabled={!resumo || voltando} data-voltar-mesmo>
              {voltando ? <><Loader2 size={14} className="animate-spin" /> guardando…</> : 'voltar para esta cópia'}
            </button>
          )}
        </div>
      )}
    >
      {!resumo && !erro && (
        <p className="flex items-center gap-2 text-sm text-ink2">
          <Loader2 size={15} className="animate-spin" /> conferindo a cópia inteira…
        </p>
      )}
      {erro && <p className="text-danger text-sm" data-erro-da-volta>{erro}</p>}
      {resumo && (
        <div className="space-y-4">
          <Comparacao naCopia={resumo.copia.contagens} agora={resumo.agora} />
          <dl className="space-y-2 text-[13px] leading-snug">
            <div>
              <dt className="text-ink inline">Voltam para como eram: </dt>
              <dd className="text-muted inline">{VOLTAM}.</dd>
            </div>
            <div>
              <dt className="text-ink inline">Ficam como estão: </dt>
              <dd className="text-muted inline">{FICAM}.</dd>
            </div>
            <div>
              <dt className="text-ink inline">Nada é postado </dt>
              <dd className="text-muted inline">
                até você conferir uma lista curta: os posts daquela agenda cuja hora já passou.
              </dd>
            </div>
          </dl>
          {avisosDaVolta(resumo).map((texto) => (
            <p key={texto} className="flex items-start gap-2 text-[13px] text-ink2 leading-snug" data-aviso-da-volta>
              <AlertTriangle size={14} className="text-warn shrink-0 mt-0.5" /> <span>{texto}</span>
            </p>
          ))}
          {impedimento ? (
            <p className="text-warn text-sm" data-impedimento={resumo.impedimento}>{impedimento}</p>
          ) : (
            <p className="flex items-start gap-2 text-[13px] text-muted leading-snug">
              <ArrowRight size={14} className="shrink-0 mt-0.5" />
              <span>O que há agora é guardado antes, e o programa reinicia. Dá para desfazer pela mesma lista.</span>
            </p>
          )}
        </div>
      )}
    </Modal>
  );
}
