// Os avisos no celular (etapa 7.11), do lado da tela. O canal é o ntfy: o
// motor faz um POST e o app do ntfy no celular mostra. Quem guarda a
// configuração e manda é o motor (`avisos.py`); aqui ficam as frases e as
// contas que a tela faz. Sem React, para o teste do painel rodar este arquivo
// no `node` de verdade (e por isso o import leva a extensão).
import { PLATAFORMAS } from './plataformas.js';

export const SERVIDOR_PADRAO = 'https://ntfy.sh';

// As lojas do app do ntfy. Ele é de código aberto e gratuito, e não pede conta.
export const LOJAS = [
  { nome: 'Android (Google Play)', url: 'https://play.google.com/store/apps/details?id=io.heckel.ntfy' },
  { nome: 'Android (F-Droid)', url: 'https://f-droid.org/packages/io.heckel.ntfy/' },
  { nome: 'iPhone (App Store)', url: 'https://apps.apple.com/app/ntfy/id1625396347' },
];

// As recusas do `PUT /api/avisos` (`avisos.AvisosInvalidos`), em frases.
export const MENSAGENS = {
  servidor: 'Esse endereço de servidor não serve. Use https://… sem usuário, senha, ? ou #.',
  topico: 'O tópico só pode ter letras sem acento, números, - e _ (até 64 caracteres).',
  topico_curto: 'Tópico curto demais: com menos de 12 caracteres, alguém poderia adivinhar o nome e ler os seus avisos.',
  token: 'Isso não parece um token de servidor ntfy (de 8 a 200 letras, números e . _ ~ + / = -).',
  evento: 'Tipo de aviso desconhecido.',
  ligado: 'Pedido inválido.',
};

export function mensagemDoErro(codigo) {
  return MENSAGENS[codigo] || 'Não deu para salvar. Tente de novo.';
}

// O que cada resposta do servidor quer dizer (`avisos.classificar` e
// `avisos.testar`). Serve ao "mandar um teste" e ao último erro do envio.
export const RESULTADOS = {
  ok: 'Enviado. Se não aparecer no celular em alguns segundos, confira se o app assinou exatamente este tópico.',
  sem_topico: 'Crie o tópico primeiro.',
  limite_nosso: 'Os avisos de hoje já chegaram ao teto do programa. Amanhã o celular volta a receber.',
  rede: 'O programa não conseguiu falar com o servidor do ntfy. A internet deste computador está funcionando?',
  limite_do_dia: 'O servidor do ntfy recusou: a internet desta casa passou do limite de avisos do dia. Amanhã volta.',
  limite: 'O servidor do ntfy pediu para esperar um pouco. O programa tenta de novo sozinho.',
  recusado: 'O servidor recusou o acesso. Servidores próprios pedem um token: confira o que está salvo.',
  invalido: 'O servidor não aceitou o aviso. Confira o endereço do servidor e o tópico.',
  servidor: 'O servidor do ntfy respondeu com erro. O programa tenta de novo sozinho.',
};

export function fraseDoResultado(codigo) {
  return RESULTADOS[codigo] || 'Não deu para mandar o aviso.';
}

// O endereço do tópico no servidor: aberto no navegador, mostra os avisos e
// deixa assinar ali mesmo (o app do ntfy também aceita esse link).
export function linkDoTopico(servidor, topico) {
  if (!topico) return null;
  const base = String(servidor || SERVIDOR_PADRAO).replace(/\/+$/, '');
  return `${base}/${encodeURIComponent(topico)}`;
}

// Em que pé estão os avisos: o que a tela desenha primeiro.
// - 'motor-antigo': o programa deste computador é de antes da 7.11;
// - 'sem-topico': ainda não foi criado;
// - 'desligado' / 'ligado'.
export function situacaoDosAvisos(tela) {
  if (!tela) return 'motor-antigo';
  if (!tela.config?.topico) return 'sem-topico';
  return tela.config.ligado ? 'ligado' : 'desligado';
}

const dois = (n) => String(n).padStart(2, '0');

function noFuso(data, fusoMin) {
  return new Date(data.getTime() + fusoMin * 60000);
}

// "agora há pouco", "há 12 min", "há 3 h", "ontem às 14:03", "12/12 às 09:00",
// no relógio de quem olha. `fusoMin` existe para o teste.
export function quandoFoi(iso, { agora = new Date(), fusoMin = null } = {}) {
  const data = new Date(iso);
  if (!iso || Number.isNaN(data.getTime())) return '';
  const passou = (agora.getTime() - data.getTime()) / 60000;
  if (passou < 2) return 'agora há pouco';
  if (passou < 60) return `há ${Math.floor(passou)} min`;
  const fuso = fusoMin ?? -data.getTimezoneOffset();
  const local = noFuso(data, fuso);
  const hoje = noFuso(agora, fusoMin ?? -agora.getTimezoneOffset());
  const diaDe = (d) => Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate());
  const dias = Math.round((diaDe(hoje) - diaDe(local)) / 86400000);
  const hora = `${dois(local.getUTCHours())}:${dois(local.getUTCMinutes())}`;
  if (dias === 0) return passou < 6 * 60 ? `há ${Math.floor(passou / 60)} h` : `hoje às ${hora}`;
  if (dias === 1) return `ontem às ${hora}`;
  return `${dois(local.getUTCDate())}/${dois(local.getUTCMonth() + 1)} às ${hora}`;
}

// "3 de 80 avisos hoje", com o que segura o envio quando algo segura.
export function resumoDoEnvio(envio, opcoes = {}) {
  if (!envio) return null;
  const hoje = Number(envio.hoje) || 0;
  const teto = Number(envio.por_dia) || 0;
  const resumo = `${hoje} de ${teto} avisos hoje`;
  return envio.bloqueado_ate ? `${resumo}; o envio volta ${horaDe(envio.bloqueado_ate, opcoes)}` : resumo;
}

// O último erro do envio, se ainda está de pé (um envio que passou o apaga).
export function fraseDoUltimoErro(envio) {
  const erro = envio?.ultimo_erro;
  if (!erro?.codigo) return null;
  return fraseDoResultado(erro.codigo);
}

// O vigia do post perdido: o aviso que o servidor do ntfy entrega sozinho se o
// programa não estiver rodando na hora de um post.
export function fraseDoVigia(vigia, opcoes = {}) {
  if (!vigia?.alvo_em) {
    return 'Sem post agendado: o aviso do post perdido fica esperando o próximo.';
  }
  const alvo = horaDe(vigia.alvo_em, opcoes);
  const dispara = horaDe(vigia.dispara_em, opcoes);
  const onde = [vigia.plataforma ? (PLATAFORMAS[vigia.plataforma]?.nome || vigia.plataforma) : '',
    vigia.handle ? `@${vigia.handle}` : ''].filter(Boolean).join(' ');
  const qual = [vigia.titulo ? `“${vigia.titulo}”` : 'o próximo post', onde ? `no ${onde}` : '']
    .filter(Boolean).join(' ');
  return `Se o programa não estiver rodando ${alvo}, na hora de ${qual}, o celular recebe o aviso ${dispara}, `
    + 'mesmo com este computador desligado.';
}

function horaDe(iso, { agora = new Date(), fusoMin = null } = {}) {
  const data = new Date(iso);
  if (!iso || Number.isNaN(data.getTime())) return '';
  const fuso = fusoMin ?? -data.getTimezoneOffset();
  const local = noFuso(data, fuso);
  const hoje = noFuso(agora, fusoMin ?? -agora.getTimezoneOffset());
  const diaDe = (d) => Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate());
  const dias = Math.round((diaDe(local) - diaDe(hoje)) / 86400000);
  const hora = `às ${dois(local.getUTCHours())}:${dois(local.getUTCMinutes())}`;
  if (dias === 0) return hora;
  if (dias === 1) return `amanhã ${hora}`;
  return `em ${dois(local.getUTCDate())}/${dois(local.getUTCMonth() + 1)} ${hora}`;
}

// Os tipos que a tela oferece para marcar, na ordem do motor, com o estado de
// cada um. Um tipo que o motor mandou e esta tela não conhece entra igual: o
// rótulo e a descrição vêm do próprio motor.
export function tiposParaMarcar(tela) {
  const eventos = tela?.config?.eventos || {};
  return (tela?.tipos || []).map((t) => ({
    id: t.id, rotulo: t.rotulo, descricao: t.descricao, marcado: Boolean(eventos[t.id]),
  }));
}

// A tela com a escolha já aplicada, antes de o programa responder: a caixa que
// só muda quando ele responde parece não ter sido clicada. Só `ligado` e
// `eventos`; servidor e token esperam a resposta, que é quem diz se valeram.
export function comEscolha(tela, mudancas) {
  if (!tela?.config) return tela;
  const config = { ...tela.config };
  if (typeof mudancas?.ligado === 'boolean') config.ligado = mudancas.ligado;
  if (mudancas?.eventos && typeof mudancas.eventos === 'object') {
    config.eventos = { ...(config.eventos || {}), ...mudancas.eventos };
  }
  return { ...tela, config };
}

// Os avisos do Início: os mais novos, até `limite`.
export function avisosDoInicio(tela, limite = 5) {
  return (tela?.recentes || []).slice(0, limite);
}

// O tom de cada tipo de aviso na lista do Início (há teste comparando com
// `avisos.TIPOS` do motor): o que deu certo, o que espera alguém, o que pede
// um olhar e o que deu errado. Tipo que esta tela não conhece fica neutro.
export const TOM_DO_TIPO = {
  postou: 'ok',
  video_pronto: 'ok',
  voltou: 'ok',
  hora_de_postar: 'espera',
  aprovacao: 'espera',
  automacao: 'atencao',
  cota: 'atencao',
  disco: 'atencao',
  backup: 'atencao',
  falhou: 'erro',
  video_parou: 'erro',
  conexao: 'erro',
  recusado: 'erro',
  desligado: 'erro',
};

// Para onde o aviso leva: o post na plataforma, quando há um (o "postou" traz
// o link E a Agenda, e quem toca quer ver o post no ar); senão, a tela do
// painel que resolve. Só https para fora, e só caminho de uma barra para dentro.
export function destinoDoAviso(aviso) {
  if (typeof aviso?.link === 'string' && /^https:\/\//.test(aviso.link)) {
    return { href: aviso.link, externo: true };
  }
  if (typeof aviso?.painel === 'string' && /^\/(?!\/)/.test(aviso.painel)) {
    return { href: aviso.painel, externo: false };
  }
  return null;
}
