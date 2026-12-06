import React from 'react';
import { Check, Clock } from 'lucide-react';
import { linhasDosCortes, textoDaPrevisao } from '../lib/qualidade';

// O carregamento com número (etapa 7.2), embaixo da barra dos estágios: o
// tempo estimado do vídeo inteiro e uma linha por corte que já começou.
//
// Só há número onde há medida (a regra de 13-set-2026: barra que mente é pior
// que barra nenhuma). A porcentagem é a do enquadramento, a parte longa de cada
// corte, medida em quadros pelo próprio ffmpeg; cortar, tirar os silêncios, o
// gancho e a legenda aparecem pelo nome, com a barra pulsando. O tempo estimado
// é a média desta máquina (`/api/tempo`): sem vídeos medidos que bastem, a tela
// diz quantos faltam em vez de inventar.
//
// Um motor de antes da 7.2 não manda `cortes` nem `previsao`, e aqui nada
// aparece.

export default function CarregamentoDosCortes({ cortes, previsao, semPrevisao, serie = false }) {
  const linhas = linhasDosCortes(cortes, { serie });
  const tempo = textoDaPrevisao(previsao, semPrevisao);
  if (!linhas.length && !tempo) return null;

  return (
    <div className="space-y-2.5 pt-1" data-carregamento>
      {tempo && (
        <p className="flex items-start gap-1.5 text-[11px] leading-snug text-muted" data-previsao>
          <Clock size={12} className="shrink-0 mt-px" />
          <span className="min-w-0">
            {tempo.principal && (
              <span className={`font-medium ${tempo.passou ? 'text-warn' : 'text-ink2'}`}>{tempo.principal}. </span>
            )}
            {tempo.detalhe}
          </span>
        </p>
      )}
      {linhas.length > 0 && (
        <ul className="space-y-1.5" data-cortes>
          {linhas.map((l) => (
            <li key={l.numero} className="grid grid-cols-[3.75rem_minmax(0,1fr)_auto] items-center gap-2.5 text-[11px]">
              <span className="text-ink2 tabular-nums">{l.rotulo}</span>
              {/* Sem número, a barra pulsa num pedaço só, como a dos estágios:
                  uma barra cheia pulsando pareceria pronta. */}
              <div className="h-1 bg-paper2 rounded-full overflow-hidden" aria-hidden="true">
                <div
                  className={`h-full transition-all duration-700 ease-out ${l.pronto ? 'bg-ok' : 'bg-brass'} ${
                    !l.pronto && l.porcentagem == null ? 'animate-pulse w-1/6' : ''}`}
                  style={l.pronto ? { width: '100%' } : l.porcentagem != null ? { width: `${l.porcentagem}%` } : undefined}
                />
              </div>
              <span className={`text-right tabular-nums whitespace-nowrap ${l.pronto ? 'text-ok' : 'text-muted'}`}>
                {l.pronto ? <span className="inline-flex items-center gap-1"><Check size={11} /> pronto</span> : l.estado}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
