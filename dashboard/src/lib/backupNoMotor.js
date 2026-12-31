import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { apiFetch } from './api';
import { mensagemDoErro, oQueFazer } from './backup.js';

// O backup falando com o motor (etapa 7.12). As recusas vêm em código
// (`{"detail": {"erro": ...}}`), e a frase é do `backup.js`; `erro` já é ela.

async function pedir(caminho, metodo = 'GET', corpo, opcoes = {}) {
  let res;
  try {
    res = await apiFetch(caminho, {
      method: metodo,
      headers: corpo === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: corpo === undefined ? undefined : JSON.stringify(corpo),
      cache: 'no-store',
    });
  } catch {
    return { ok: false, status: 0, erro: 'Não consegui falar com o programa neste computador.' };
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    return { ok: false, status: res.status, detalhe: data?.detail, erro: mensagemDoErro(data?.detail, opcoes) };
  }
  return { ok: true, status: res.status, data };
}

export const lerBackup = () => pedir('/api/backup');
export const copiarAgora = () => pedir('/api/backup/agora', 'POST', {}, { aoFazer: true });

// A pasta (`pasta`, ou null para esquecer) e o que vai para lá.
export const mudarSegundoLugar = (mudancas) => pedir('/api/backup/fora', 'PUT', mudancas);
export const lerLugares = () => pedir('/api/backup/lugares');
export const lerSegundoLugar = () => pedir('/api/backup/fora');

// `copia` é `{ origem: 'daqui' | 'fora' | 'recebida', nome, instalacao }`.
export const conferirCopia = (copia) => pedir('/api/backup/conferir', 'POST', copia);
export const voltarParaCopia = (copia) => pedir('/api/backup/restaurar', 'POST', copia);
export const desistirDaVolta = () => pedir('/api/backup/desistir', 'POST', {});

export const lerConferencia = () => pedir('/api/backup/conferencia');
export const responderConferencia = (resposta) => pedir('/api/backup/conferencia', 'POST', resposta);

export const lerProjetosDeLa = (instalacao) =>
  pedir(`/api/backup/projetos${instalacao ? `?instalacao=${encodeURIComponent(instalacao)}` : ''}`);
export const trazerProjetos = (instalacao, ids) =>
  pedir('/api/backup/projetos', 'POST', { instalacao: instalacao || undefined, ids });

// O arquivo de uma cópia, escolhido no navegador: o corpo do pedido É o .zip.
// (Um formulário passaria sem a pergunta que o navegador faz antes de um site
// falar com outro; ver `enviar_copia` no motor.)
export async function enviarCopia(arquivo) {
  let res;
  try {
    res = await apiFetch('/api/backup/enviar', {
      method: 'POST', headers: { 'Content-Type': 'application/zip' }, body: arquivo,
    });
  } catch {
    return { ok: false, status: 0, erro: 'Não consegui mandar o arquivo para o programa.' };
  }
  const data = await res.json().catch(() => ({}));
  return res.ok ? { ok: true, data } : { ok: false, status: res.status, erro: mensagemDoErro(data?.detail) };
}

// Baixar pelo navegador: um link solto não levaria a sessão de quem entrou com
// senha, então o arquivo vem pelo `apiFetch` e só depois vira download.
export async function baixarCopia(nome) {
  try {
    const res = await apiFetch(`/api/backup/baixar?nome=${encodeURIComponent(nome)}`);
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      return { ok: false, erro: mensagemDoErro(data?.detail) };
    }
    const url = URL.createObjectURL(await res.blob());
    const link = document.createElement('a');
    link.href = url;
    link.download = nome;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
    return { ok: true };
  } catch {
    return { ok: false, erro: 'Não consegui baixar a cópia.' };
  }
}

// --------------------------------------------------------------------------

const ENQUANTO_VOLTA_MS = 3000;

// Tudo o que a página sabe -- canais, projetos, sessão -- é do banco de antes:
// recarregar é o jeito de não misturar os dois.
function recarregarNoBackup() {
  window.location.hash = '#/configuracoes/backup';
  window.location.reload();
}

// O backup do painel inteiro, carregado pelo App: a parte das Configurações, o
// aviso da conferência em toda tela, o bloco do Início e a espera da volta.
//
// `situacao`: carregando | ok | motor-antigo | sem-acesso (a segunda conta da
// instalação: a cópia tem tudo de todas; `parado` diz se os posts dela esperam o
// dono conferir) | erro. `aoVirem`: chamada quando os projetos do segundo lugar
// terminam de vir.
export function useBackup(ativo, aoVirem) {
  const [estado, setEstado] = useState({ tela: null, situacao: 'carregando' });
  // O que esta página já viu: a etapa da volta em curso, e quando foi a última.
  // `vez` conta as respostas aplicadas.
  const visto = useRef({ etapa: null, ultimaVolta: undefined, vez: 0 });

  const aplicar = useCallback((tela) => {
    const { ultimaVolta, vez } = visto.current;
    visto.current = {
      etapa: tela?.voltando?.etapa || null,
      ultimaVolta: ultimaVolta === undefined ? tela?.restauracao?.quando || null : ultimaVolta,
      vez: vez + 1,
    };
    setEstado({ tela, situacao: 'ok' });
  }, []);

  const carregar = useCallback(async () => {
    const { vez } = visto.current;
    const r = await lerBackup();
    const passo = oQueFazer(visto.current, r);
    if (passo === 'recarregar') recarregarNoBackup();
    else if (passo === 'aplicar') {
      // A pergunta que saiu antes de um clique e voltou depois dele traria de
      // volta a caixa que a pessoa acabou de marcar.
      if (vez === visto.current.vez) aplicar(r.data);
    } else if (passo === 'reiniciando') {
      visto.current.etapa = passo;
      setEstado((e) => (e.tela?.voltando?.etapa === passo ? e
        : { ...e, tela: { ...e.tela, voltando: { ...e.tela?.voltando, etapa: passo } } }));
    } else if (passo === 'erro') setEstado((e) => ({ ...e, situacao: e.tela ? 'ok' : 'erro' }));
    else if (passo !== 'esperar') setEstado({ tela: null, situacao: passo, parado: Boolean(r.detalhe?.parado) });
  }, [aplicar]);

  useEffect(() => { if (ativo) carregar(); }, [ativo, carregar]);

  // Enquanto uma cópia volta, pergunta sem parar: é assim que a página sabe que
  // o programa abriu de novo. Enquanto os projetos vêm também, em qualquer tela:
  // cada um traz o canal dele, e quem conta os projetos do canal precisa saber.
  const voltando = Boolean(estado.tela?.voltando);
  const trazendo = Boolean(estado.tela?.trazendo?.rodando);
  useEffect(() => {
    if (!ativo || !(voltando || trazendo)) return undefined;
    const t = setInterval(carregar, ENQUANTO_VOLTA_MS);
    return () => clearInterval(t);
  }, [ativo, voltando, trazendo, carregar]);
  const vinham = useRef(false);
  useEffect(() => {
    if (vinham.current && !trazendo) aoVirem();
    vinham.current = trazendo;
  }, [trazendo, aoVirem]);

  // Outra aba pode ter voltado uma cópia ou terminado a conferência.
  useEffect(() => {
    if (!ativo) return undefined;
    const aoVoltarParaAba = () => { if (document.visibilityState === 'visible') carregar(); };
    document.addEventListener('visibilitychange', aoVoltarParaAba);
    return () => document.removeEventListener('visibilitychange', aoVoltarParaAba);
  }, [ativo, carregar]);

  return useMemo(() => ({ ...estado, carregar, aplicar }), [estado, carregar, aplicar]);
}

// A lista da conferência. `c`: undefined enquanto lê, null se não há o que conferir.
// Lida de novo quando os projetos terminam de vir: os posts deles ganharam o vídeo.
export function useConferencia(ativa, trazendo) {
  const [c, setC] = useState(undefined);
  const [erro, setErro] = useState(null);
  const carregar = useCallback(async () => {
    const r = await lerConferencia();
    setErro(r.ok ? null : r.erro);
    if (r.ok) setC(r.data.conferencia);
  }, []);
  useEffect(() => { if (ativa && !trazendo) carregar(); }, [ativa, trazendo, carregar]);
  return { c: ativa ? c : null, erro, carregar };
}

// As instalações que o segundo lugar guarda (a deste computador e as outras), com as
// cópias e a conta dos projetos de cada uma. Vazia enquanto a pasta não responde.
export function useSegundoLugar(tela) {
  const [instalacoes, setInstalacoes] = useState([]);
  const acessivel = tela?.lugar?.situacao === 'ok';
  const pasta = tela?.lugar?.mostrar || null;
  const trazendo = Boolean(tela?.trazendo?.rodando);
  const carregar = useCallback(async () => {
    const r = await lerSegundoLugar();
    setInstalacoes(r.ok ? r.data.instalacoes || [] : []);
  }, []);
  useEffect(() => {
    if (!acessivel) setInstalacoes([]);
    else if (!trazendo) carregar();
  }, [acessivel, pasta, trazendo, carregar]);
  return instalacoes;
}
