import React, { useEffect, useState } from 'react';
import { ArrowRight, ExternalLink } from 'lucide-react';
import IconePlataforma from './ui/IconePlataforma';
import { apiFetch } from '../lib/api';
import { PLATAFORMAS } from '../lib/plataformas';
import { hrefDe } from '../lib/rota';
import {
  ROTULO_DO_ESTADO, SELO_DO_ESTADO, contasComAlgo, fraseDoItem, itensPara, ondeResolver, resumoDaSaude,
} from '../lib/saude';

// A saúde das contas no Início (etapa 7.11): só as contas que pedem alguém --
// a autorização que venceu, o vídeo que o YouTube recusou, os posts que
// falharam, o alcance que caiu. Com tudo em dia, o bloco não ocupa lugar: o
// Início é para o que pede ação. Um programa de antes da 7.11 responde 404, e
// o bloco também não aparece.

const POR_CONTA = 2;

function Item({ item, conta }) {
  const onde = ondeResolver(item, conta);
  return (
    <li className={`text-[13px] leading-snug ${item.nivel === 'problema' ? 'text-ink2' : 'text-muted'}`}
        data-item-saude={item.codigo}>
      {fraseDoItem(item, conta)}
      {onde && (
        <>
          {' '}
          <a href={onde.externo ? onde.href : hrefDe(onde.href)}
             {...(onde.externo ? { target: '_blank', rel: 'noopener noreferrer' } : {})}
             className="inline-flex items-center gap-0.5 text-ink underline underline-offset-2 whitespace-nowrap">
            {onde.rotulo}
            {onde.externo ? <ExternalLink size={11} /> : <ArrowRight size={11} />}
          </a>
        </>
      )}
    </li>
  );
}

export default function SaudeNoInicio() {
  const [saude, setSaude] = useState(null);

  useEffect(() => {
    let vivo = true;
    (async () => {
      try {
        const r = await apiFetch('/api/saude');
        const data = r.ok ? await r.json() : null;
        if (vivo) setSaude(data);
      } catch {
        if (vivo) setSaude(null);
      }
    })();
    return () => { vivo = false; };
  }, []);

  const lista = contasComAlgo(saude);
  if (lista.length === 0) return null;
  const resumo = resumoDaSaude(saude);

  return (
    <section className="space-y-3" data-saude-no-inicio={resumo.nivel}>
      <div className="flex items-center justify-between gap-3">
        <p className="eyebrow">contas</p>
        <a href={hrefDe('/configuracoes/contas')} className="text-xs text-muted hover:text-ink2">ver todas</a>
      </div>
      <p className={`text-sm ${resumo.nivel === 'problema' ? 'text-danger' : 'text-warn'}`}>{resumo.texto}</p>
      <ul className="grid grid-cols-1 lg:grid-cols-2 gap-3">
        {lista.map((conta) => {
          const itens = itensPara(conta);
          const nome = PLATAFORMAS[conta.platform]?.nome || conta.platform;
          return (
            <li key={conta.account_id} className="card p-4 space-y-2 min-w-0" data-conta-saude={conta.handle}>
              <div className="flex items-center gap-2 min-w-0">
                <IconePlataforma platform={conta.platform} size={16} title={nome} />
                <span className="text-sm text-ink truncate">{conta.handle}</span>
                <span className={`${SELO_DO_ESTADO[conta.estado]} ml-auto shrink-0`}>{ROTULO_DO_ESTADO[conta.estado]}</span>
              </div>
              <ul className="space-y-1.5">
                {itens.slice(0, POR_CONTA).map((item, i) => (
                  <Item key={`${item.codigo}-${i}`} item={item} conta={conta} />
                ))}
              </ul>
              {itens.length > POR_CONTA && (
                <a href={hrefDe('/configuracoes/contas')} className="text-xs text-muted hover:text-ink2">
                  e mais {itens.length - POR_CONTA}
                </a>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
