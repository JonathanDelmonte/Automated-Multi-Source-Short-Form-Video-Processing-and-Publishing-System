import React, { useEffect, useState } from 'react';
import { CheckCircle2, ExternalLink, Link2, Loader2, Lock, Unplug } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { API_BASE_URL } from '../config';
import { hrefDe } from '../lib/rota';
import { PLATAFORMAS } from '../lib/plataformas';
import TokenDoInstagram from './TokenDoInstagram';
import {
  DESCRICAO_DOS_TIPOS, aceitaToken, empresaDe, fraseDoVencido, mensagemDe, origemDoMotor, tiposDaConta,
  tiposQueFaltamNoPrograma, tiposVencidos, voltaPossivel,
} from '../lib/conexoes';

// O "conectar" de uma conta (etapa 7.3). No YouTube e no TikTok, dois
// consentimentos, como o `youtube_oauth.py` sempre fez: um para PUBLICAR (sobe
// o vídeo, não lê) e outro para MEDIR (lê os números, não publica). Duas
// credenciais pequenas em vez de uma grande. O TikTok ganhou o de medir na 7.4;
// o Instagram mede por token colado (`TokenDoInstagram`).
//
// O clique abre a aba da autorização ANTES de perguntar ao motor: aberta
// depois de um `await`, o bloqueador de pop-up a trataria como propaganda. Sem
// aba (bloqueada mesmo assim), o link aparece para clicar.
//
// Depois do consentimento, quem recebe a volta é o motor (ou o painel do
// Docker), não esta aba: por isso ela pergunta ao motor de 3 em 3 segundos se
// a conta já está conectada, por até 10 minutos.

const CADASTRO = { youtube: 'o aplicativo do Google', tiktok: 'o app do TikTok' };

const ESPERA_MAXIMA_MS = 10 * 60 * 1000;

export default function ConexaoDaConta({ conta, aplicativo, aoMudar }) {
  const [esperando, setEsperando] = useState(null);
  const [erro, setErro] = useState(null);
  const [linkManual, setLinkManual] = useState(null);
  const [confirmando, setConfirmando] = useState(null);
  const [ocupado, setOcupado] = useState(false);

  const conexao = conta?.conexao;
  const conectadoAgora = esperando && conexao?.[esperando];

  // Enquanto espera a volta da autorização, pergunta ao motor.
  useEffect(() => {
    if (!esperando || conectadoAgora) return undefined;
    const inicio = Date.now();
    const t = setInterval(() => {
      if (Date.now() - inicio > ESPERA_MAXIMA_MS) {
        setEsperando(null);
        return;
      }
      aoMudar();
    }, 3000);
    return () => clearInterval(t);
  }, [esperando, conectadoAgora, aoMudar]);

  useEffect(() => {
    if (conectadoAgora) { setEsperando(null); setLinkManual(null); }
  }, [conectadoAgora]);

  // Motor de antes da 7.3 não diz o estado da conexão.
  const plataforma = conta?.platform;
  if (!conexao) return null;
  // As chinesas (7.10) não têm API de publicação para uma pessoa: publicam pelo
  // pacote do dia, com o texto em chinês, e o programa não mede os números lá.
  // O cartão diz o caminho e o que o cadastro da conta pede.
  if (PLATAFORMAS[plataforma]?.chinesa) {
    const { nome, exigencia } = PLATAFORMAS[plataforma];
    return (
      <div className="space-y-1.5" data-conta-chinesa={plataforma}>
        <p className="text-muted text-[12px] leading-snug">
          No {nome}, o programa publica pelo{' '}
          <a href={hrefDe('/agenda')} className="text-ink2 underline underline-offset-2">pacote do dia</a>:
          o corte e o texto prontos para colar, em chinês, com o título no tamanho do app. Depois de postar,
          cole o link em &ldquo;já publiquei&rdquo;. Os números do post ficam só no app: o programa não os lê.
        </p>
        <p className="text-muted text-[12px] leading-snug">{exigencia}</p>
      </div>
    );
  }
  // O Instagram, na versão simples (7.3d), publica pelo pacote do dia: a API
  // dele que não pede o vídeo num endereço público não é confiável, e ele não
  // tem post privado para testar (ver o plano). O cartão diz o caminho.
  if (plataforma === 'instagram') {
    return (
      <div className="space-y-1.5">
        <p className="text-muted text-[12px] leading-snug">
          No Instagram, esta versão publica pelo{' '}
          <a href={hrefDe('/agenda')} className="text-ink2 underline underline-offset-2">pacote do dia</a>:
          o corte e a legenda prontos para colar, com no máximo 5 hashtags. Depois de postar, cole o link
          em &ldquo;já publiquei&rdquo; — é com ele que o programa acompanha o post.
        </p>
        {aceitaToken(conta) ? (
          <TokenDoInstagram conta={conta} aoMudar={aoMudar} />
        ) : (
          <p className="text-muted text-[12px] leading-snug">
            Para medir o Instagram, atualize o programa deste computador. O aviso no topo do site tem o botão.
          </p>
        )}
      </div>
    );
  }
  const tipos = tiposDaConta(conta).map((id) => ({ id, ...DESCRICAO_DOS_TIPOS[plataforma][id] }));
  if (tipos.length === 0) return null;
  const faltamNoPrograma = tiposQueFaltamNoPrograma(conta);
  // A plataforma recusou a credencial guardada (7.11): "conectar de novo".
  const vencidos = tiposVencidos(conta);
  const empresa = empresaDe(plataforma);
  const origem = origemDoMotor(API_BASE_URL, window.location.origin);
  const podeVoltar = voltaPossivel(origem, plataforma);
  const tudoLigado = tipos.every((t) => conexao[t.id]);
  // `aplicativo` é a situação do cadastro (`situacaoDoAplicativo`).
  const aplicativoPronto = aplicativo === 'pronto';
  // Antes da auditoria do TikTok, o post sai só para a própria conta, e a
  // conta precisa estar privada no app. O motor diz qual é o caso.
  const soPrivado = plataforma === 'tiktok' && conexao.publicar
    && conta.capabilities?.['tiktok-api'] === 'private_only';

  const conectar = async (tipo) => {
    setErro(null);
    setLinkManual(null);
    const aba = window.open('', '_blank');
    try {
      const res = await apiFetch(`/api/contas/${conta.id}/conectar`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ tipo, volta: origem }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        if (aba) aba.close();
        setErro(mensagemDe(data?.detail?.erro, { plataforma }));
        return;
      }
      if (aba) {
        aba.opener = null;
        aba.location.href = data.url;
      } else {
        setLinkManual(data.url);
      }
      setEsperando(tipo);
    } catch {
      if (aba) aba.close();
      setErro('Não consegui falar com o programa.');
    }
  };

  const desconectar = async (tipo) => {
    setOcupado(true);
    setErro(null);
    try {
      const res = await apiFetch(`/api/contas/${conta.id}/conexao?tipo=${tipo}`, { method: 'DELETE' });
      if (!res.ok) setErro('Não deu para desconectar.');
      setConfirmando(null);
      await aoMudar();
    } finally {
      setOcupado(false);
    }
  };

  return (
    <div className="space-y-1.5 text-[12px]">
      <div className="flex flex-wrap gap-1.5">
        {tipos.map((t) => {
          if (conexao[t.id]) {
            return confirmando === t.id ? (
              <span key={t.id} className="inline-flex items-center gap-2 px-2.5 py-1 rounded-full border border-rule2">
                <button type="button" className="text-danger" disabled={ocupado} onClick={() => desconectar(t.id)}>
                  desconectar
                </button>
                <button type="button" className="text-muted" onClick={() => setConfirmando(null)}>não</button>
              </span>
            ) : (
              <button
                key={t.id}
                type="button"
                title={`${t.dica} Clique para desconectar.`}
                onClick={() => setConfirmando(t.id)}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border border-rule2 text-ok hover:border-[color:var(--color-danger)]"
              >
                <CheckCircle2 size={13} /> {t.ligado}
              </button>
            );
          }
          if (!aplicativoPronto || !podeVoltar) return null;
          const vencido = vencidos.includes(t.id);
          return (
            <button
              key={t.id}
              type="button"
              title={t.dica}
              onClick={() => conectar(t.id)}
              disabled={esperando === t.id}
              data-vencido={vencido ? t.id : undefined}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border ${vencido
                ? 'border-[color:var(--color-danger)] text-danger hover:text-ink'
                : 'border-rule2 text-ink2 hover:text-ink hover:border-[color:var(--color-accent)]'}`}
            >
              {esperando === t.id ? <Loader2 size={13} className="animate-spin" /> : <Link2 size={13} />}
              {esperando === t.id
                ? `esperando o ${empresa}…`
                : (vencido ? t.botao.replace('conectar', 'conectar de novo') : t.botao)}
            </button>
          );
        })}
      </div>
      {vencidos.map((tipo) => (
        <p key={tipo} className="text-danger leading-snug flex gap-1" data-aviso-vencido={tipo}>
          <Unplug size={12} className="shrink-0 mt-0.5" />
          <span>{fraseDoVencido(tipo, PLATAFORMAS[plataforma]?.nome)}</span>
        </p>
      ))}
      {soPrivado && (
        <p className="text-muted flex gap-1">
          <Lock size={12} className="shrink-0 mt-0.5" />
          Até a auditoria do TikTok, o post sai só para você, e a conta precisa estar privada no app na hora
          de postar. Para postar público, use o pacote do dia.
        </p>
      )}
      {aplicativo === 'falta' && !tudoLigado && (
        <p className="text-muted">
          Para conectar, primeiro{' '}
          <a href={hrefDe('/configuracoes/aplicativos')} className="text-ink2 underline underline-offset-2">
            cadastre {CADASTRO[plataforma]}
          </a>.
        </p>
      )}
      {tipos.some((t) => t.id === 'organizar' && !conexao.organizar) && aplicativoPronto && podeVoltar && (
        // A permissão mais ampla do programa (7.6): dita ANTES do clique, e
        // não só no `title` do botão, que no celular ninguém vê.
        <p className="text-muted leading-snug" data-aviso-organizar>
          “Conectar para playlists” põe cada série numa playlist, na ordem. É opcional: o Google só tem a
          permissão de gerenciar a conta inteira para isso, então ela fica separada da de publicar. Sem ela,
          as séries saem igual, sem playlist.
        </p>
      )}
      {faltamNoPrograma.includes('organizar') && aplicativo !== 'motor-antigo' && (
        <p className="text-muted">
          Para organizar as séries em playlists, atualize o programa deste computador. O aviso no topo
          do site tem o botão.
        </p>
      )}
      {faltamNoPrograma.includes('medir') && aplicativo !== 'motor-antigo' && (
        <p className="text-muted">
          Para medir o {PLATAFORMAS[plataforma]?.nome}, atualize o programa deste computador. O aviso no topo
          do site tem o botão.
        </p>
      )}
      {aplicativo === 'motor-antigo' && !tudoLigado && (
        <p className="text-muted">
          Para conectar, atualize o programa deste computador: esta versão ainda não conecta
          o {PLATAFORMAS[plataforma]?.nome}. O aviso no topo do site tem o botão.
        </p>
      )}
      {aplicativoPronto && !podeVoltar && !tudoLigado && (
        <p className="text-muted">
          Para conectar, abra o painel neste computador (em localhost): o {empresa} só devolve a conexão para ele.
        </p>
      )}
      {esperando && (
        <p className="text-muted">
          Autorize na aba do {empresa}. Esta tela percebe sozinha quando terminar.
        </p>
      )}
      {linkManual && (
        <a href={linkManual} target="_blank" rel="noopener noreferrer"
           className="inline-flex items-center gap-1 text-ink2 underline underline-offset-2">
          <ExternalLink size={12} /> abrir a tela do {empresa}
        </a>
      )}
      {erro && <p className="text-danger flex items-center gap-1"><Unplug size={12} /> {erro}</p>}
    </div>
  );
}
