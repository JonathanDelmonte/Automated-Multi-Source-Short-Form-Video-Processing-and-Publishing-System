// A saúde das contas (etapa 7.11), do lado da tela. O motor (`saude.py`)
// devolve códigos e números; as frases moram aqui, como em todo o resto da
// Fase 7. Sem React, de propósito: o teste do painel roda este arquivo no
// `node` de verdade (e por isso o import leva a extensão).
import { PLATAFORMAS } from './plataformas.js';
import { quandoFoi } from './avisos.js';

export const NIVEIS = ['ok', 'atencao', 'problema'];

export const ROTULO_DO_ESTADO = { ok: 'em dia', atencao: 'pede atenção', problema: 'com problema' };

// A classe do selo de cada nível (as do `index.css`).
export const SELO_DO_ESTADO = { ok: 'badge-ok', atencao: 'badge-warn', problema: 'badge-danger' };

// Os códigos que o motor manda (`saude.py`; há teste comparando). Os da
// conexão o cartão da conta já mostra, com o botão de conectar ao lado: ali
// eles não se repetem.
export const CODIGOS = ['publicar_vencido', 'medir_vencido', 'sem_medir', 'marcado', 'falhas', 'cota', 'queda'];
export const DA_CONEXAO = ['publicar_vencido', 'medir_vencido', 'sem_medir'];

// Espelho de `metrics_collector.MOTIVOS` (há teste comparando): o motivo que o
// YouTube dá ao recusar ou ao não processar um vídeo.
export const MOTIVOS_DO_YOUTUBE = {
  claim: 'reivindicado por outro dono de direitos',
  copyright: 'direitos autorais',
  duplicate: 'vídeo duplicado',
  inappropriate: 'conteúdo impróprio',
  legal: 'motivo legal',
  length: 'longo demais',
  termsOfUse: 'termos de uso',
  trademark: 'marca registrada',
  uploaderAccountClosed: 'a conta foi encerrada',
  uploaderAccountSuspended: 'a conta foi suspensa',
  codec: 'formato de vídeo não aceito',
  conversion: 'a conversão do vídeo falhou',
  emptyFile: 'arquivo vazio',
  invalidFile: 'arquivo inválido',
  tooSmall: 'arquivo pequeno demais',
  uploadAborted: 'o envio foi interrompido',
};

const SITUACOES = {
  recusado: 'recusado pelo YouTube',
  apagado: 'apagado no YouTube',
  falhou: 'o YouTube não conseguiu processar o vídeo',
  sumiu: 'o YouTube não acha mais o vídeo (apagado ou tirado do ar)',
};

// "recusado pelo YouTube: direitos autorais". O mesmo texto do aviso no
// celular (`metrics_collector.frase_da_situacao`).
export function fraseDaSituacao(kind, reason) {
  const base = SITUACOES[kind] || kind || 'marcado pela plataforma';
  const motivo = MOTIVOS_DO_YOUTUBE[reason] || reason || '';
  return motivo ? `${base}: ${motivo}` : base;
}

function nomeDe(plataforma) {
  return PLATAFORMAS[plataforma]?.nome || plataforma || 'a plataforma';
}

// A diferença do fuso de quem olha, em minutos a leste de UTC (Brasília: -180).
function fusoAtual(data = new Date()) {
  return -data.getTimezoneOffset();
}

function noFuso(data, fusoMin) {
  // A data "deslocada": lida com getUTC*, dá a hora no fuso pedido.
  return new Date(data.getTime() + fusoMin * 60000);
}

const dois = (n) => String(n).padStart(2, '0');

// "às 05:00" ou "às 05:00 de amanhã", no relógio de quem olha. A cota do
// YouTube zera à meia-noite no Pacífico, e ninguém no Brasil pensa nesse
// relógio. `fusoMin` existe para o teste; a tela usa o do navegador.
export function horaLocal(iso, { agora = new Date(), fusoMin = null } = {}) {
  const data = new Date(iso);
  if (!iso || Number.isNaN(data.getTime())) return '';
  const fuso = fusoMin ?? fusoAtual(data);
  const local = noFuso(data, fuso);
  const hoje = noFuso(agora, fusoMin ?? fusoAtual(agora));
  const hora = `às ${dois(local.getUTCHours())}:${dois(local.getUTCMinutes())}`;
  const diaDe = (d) => Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate());
  const dias = Math.round((diaDe(local) - diaDe(hoje)) / 86400000);
  if (dias === 0) return hora;
  if (dias === 1) return `${hora} de amanhã`;
  return `${hora} de ${dois(local.getUTCDate())}/${dois(local.getUTCMonth() + 1)}`;
}

function milhar(n) {
  return String(Math.round(Number(n) || 0)).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
}

// A frase de um item da saúde. `null` para um código que esta tela não conhece
// (o motor mais novo que o site): melhor não dizer nada que inventar.
export function fraseDoItem(item, conta = {}, opcoes = {}) {
  const nome = nomeDe(conta.platform);
  switch (item?.codigo) {
    case 'publicar_vencido':
      return `O ${nome} recusou a autorização de publicar: ela venceu ou foi revogada. Conecte de novo; até lá, `
        + 'os posts desta conta vão para a fila manual, e nada se perde.';
    case 'medir_vencido':
      return conta.platform === 'instagram'
        ? 'O Instagram recusou o token de medir. Cole um token novo para os números voltarem às análises.'
        : `O ${nome} recusou a autorização de medir. Conecte de novo para os números voltarem às análises.`;
    case 'sem_medir':
      return conta.platform === 'instagram'
        ? 'Os números desta conta não entram nas análises: falta colar o token de medir.'
        : 'Os números desta conta não entram nas análises: falta conectar para medir.';
    case 'marcado': {
      const titulo = item.titulo ? `“${item.titulo}”: ` : 'Um vídeo: ';
      return `${titulo}${fraseDaSituacao(item.kind, item.reason)}. Confira no YouTube Studio.`;
    }
    case 'falhas': {
      const n = Number(item.n) || 0;
      const quantos = n === 1 ? '1 post falhou' : `${n} posts falharam`;
      return `${quantos} nos últimos 7 dias. Na Agenda dá para tentar de novo ou pular.`;
    }
    case 'cota': {
      const quando = horaLocal(item.zera_em, opcoes);
      return 'A cota de envios do YouTube acabou por hoje'
        + (quando ? ` e zera ${quando}` : '')
        + '. Até lá, os posts desta conta vão para a fila manual.';
    }
    case 'queda': {
      const caiu = Math.abs(Number(item.variacao_pct) || 0);
      let frase = `O alcance caiu ${caiu}% na última semana: ${milhar(item.views)} visualizações novas, `
        + `contra ${milhar(item.views_antes)} na semana anterior.`;
      const posts = Number(item.posts) || 0;
      const antes = Number(item.posts_antes) || 0;
      if (posts < antes) {
        frase += ` Saíram menos posts (${posts} contra ${antes}), e isso explica parte da queda.`;
      } else {
        frase += ` Saíram ${posts === antes ? 'os mesmos' : 'mais'} posts (${posts} contra ${antes}): `
          + 'não foi por postar menos.';
      }
      return frase;
    }
    default:
      return null;
  }
}

// Onde se resolve cada item: um endereço do painel, ou o do vídeo na
// plataforma. `null` quando não há o que clicar (a cota só espera).
export function ondeResolver(item, conta = {}) {
  switch (item?.codigo) {
    case 'publicar_vencido':
    case 'medir_vencido':
    case 'sem_medir':
      return { href: '/configuracoes/contas', rotulo: conta.platform === 'instagram' && item.codigo !== 'publicar_vencido' ? 'colar o token' : 'conectar' };
    case 'marcado':
      return item.url ? { href: item.url, externo: true, rotulo: 'ver o vídeo' } : null;
    case 'falhas':
      return { href: conta.channel_id ? `/canais/${conta.channel_id}/agenda` : '/agenda', rotulo: 'ver na Agenda' };
    case 'queda':
      return { href: conta.channel_id ? `/canais/${conta.channel_id}/analises` : '/analises', rotulo: 'ver as análises' };
    default:
      return null;
  }
}

const VENCIDOS = ['publicar_vencido', 'medir_vencido'];

// Os itens que um lugar mostra. Na lista de contas, o cartão de cada uma já
// diz a conexão vencida, com o botão de conectar de novo ao lado
// (`semVencido`); `semConexao` tira também o "falta conectar para medir".
export function itensPara(conta, { semConexao = false, semVencido = false } = {}) {
  const itens = Array.isArray(conta?.itens) ? conta.itens : [];
  return itens.filter((i) => fraseDoItem(i, conta)
    && !(semConexao && DA_CONEXAO.includes(i.codigo))
    && !(semVencido && VENCIDOS.includes(i.codigo)));
}


// O ritmo da conta, numa linha: "último post ontem às 14:03 · 3 agendados ·
// 1 esperando você postar". `null` quando não há nada a dizer.
export function ritmoDaConta(conta, opcoes = {}) {
  const partes = [];
  if (conta?.ultimo_post) partes.push(`último post ${quandoFoi(conta.ultimo_post, opcoes)}`);
  const agendadas = Number(conta?.agendadas) || 0;
  if (agendadas) partes.push(`${agendadas} ${agendadas === 1 ? 'agendado' : 'agendados'}`);
  const naFila = Number(conta?.na_fila) || 0;
  if (naFila) partes.push(`${naFila} esperando você postar`);
  return partes.length ? partes.join(' · ') : null;
}

// "Todas as contas em dia" / "1 conta com problema e 2 pedindo atenção".
export function resumoDaSaude(saude) {
  const contagem = saude?.contagem || {};
  const problema = Number(contagem.problema) || 0;
  const atencao = Number(contagem.atencao) || 0;
  const total = (saude?.contas || []).length;
  if (total === 0) return { nivel: 'ok', texto: 'Nenhuma conta ainda.' };
  if (!problema && !atencao) {
    return { nivel: 'ok', texto: total === 1 ? 'A conta está em dia.' : `As ${total} contas estão em dia.` };
  }
  const partes = [];
  if (problema) partes.push(`${problema} ${problema === 1 ? 'conta' : 'contas'} com problema`);
  if (atencao) {
    partes.push(`${atencao} ${atencao === 1 ? 'conta pedindo' : 'contas pedindo'} atenção`);
  }
  return { nivel: problema ? 'problema' : 'atencao', texto: `${partes.join(' e ')}.` };
}

// As contas que pedem alguém, na ordem do motor (problema primeiro).
export function contasComAlgo(saude) {
  return (saude?.contas || []).filter((c) => c.estado !== 'ok' && itensPara(c).length > 0);
}
