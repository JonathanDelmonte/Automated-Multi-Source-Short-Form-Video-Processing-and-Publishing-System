// O "conectar" de uma conta do lado da tela (etapa 7.3: YouTube na 7.3b,
// TikTok na 7.3c). O consentimento é feito pelo motor (`conexoes.py`); aqui
// ficam as regras que a tela precisa, sem React, para o teste do painel rodar
// este arquivo no `node` de verdade.

// A origem pela qual ESTE navegador fala com o motor. É para lá que o Google
// (ou o TikTok) devolve a pessoa depois do consentimento:
// - no site do Cloudflare, o motor é chamado direto (`http://localhost:8000`
//   ou `:8001`), e é o próprio motor que recebe a volta;
// - no painel do Docker, a API é relativa (o Vite repassa), e a volta chega ao
//   painel, que a manda ao motor (`concluirVolta`).
export function origemDoMotor(apiBase, origemDaPagina) {
  if (apiBase && /^https?:\/\//.test(apiBase)) {
    try {
      return new URL(apiBase).origin;
    } catch {
      return origemDaPagina;
    }
  }
  return origemDaPagina;
}

// A volta só vem para esta máquina: `localhost`, `127.0.0.1` ou `[::1]` no
// Google. O TikTok é mais estreito (Login Kit for Desktop): só `localhost` e
// `127.0.0.1`, e sempre com porta. O painel aberto de outro aparelho da rede
// não conecta, e a tela diz isso ANTES do clique, em vez de mandar a pessoa à
// tela de autorização para voltar com erro.
export function voltaPossivel(origem, plataforma = 'youtube') {
  try {
    const { protocol, hostname, port } = new URL(origem);
    if (protocol !== 'http:') return false;
    if (plataforma === 'tiktok') return ['localhost', '127.0.0.1'].includes(hostname) && port !== '';
    return ['localhost', '127.0.0.1', '[::1]', '::1'].includes(hostname);
  } catch {
    return false;
  }
}

// Quem mostra a tela de autorização de cada plataforma.
const EMPRESA = { youtube: 'Google', google: 'Google', tiktok: 'TikTok' };

// O que cada plataforma conecta por aqui, e qual cadastro de aplicativo ela
// usa. Espelho de `conexoes.TIPOS_DE` / `APLICATIVO_DE` do motor (há teste
// comparando). O Instagram mede por token COLADO (`TokenDoInstagram`), e não
// por botão: a Meta só devolve o login para endereço HTTPS.
export const TIPOS_DE = { youtube: ['publicar', 'medir', 'organizar'], tiktok: ['publicar', 'medir'] };
export const APLICATIVO_DE = { youtube: 'google', tiktok: 'tiktok' };

// O que cada botão de conectar diz, por plataforma e tipo.
export const DESCRICAO_DOS_TIPOS = {
  youtube: {
    publicar: { ligado: 'publica sozinho', botao: 'conectar para publicar',
                dica: 'O programa sobe os cortes sozinho, na hora marcada. Não lê nem apaga nada.' },
    medir: { ligado: 'mede as visualizações', botao: 'conectar para medir',
             dica: 'O programa lê as visualizações, a retenção, as curtidas e os comentários dos cortes. Não publica nada.' },
    // A playlist de cada série (7.6). O Google não tem uma permissão só para
    // playlists: é a de gerenciar a conta, a mais ampla do programa -- por
    // isso separada das outras, e opcional.
    organizar: { ligado: 'organiza as séries em playlists', botao: 'conectar para playlists',
                 dica: 'O programa cria uma playlist por série e põe cada parte nela, na ordem. O Google não tem uma permissão só para playlists: esta é a de gerenciar a conta do YouTube, e o programa só a usa para as playlists.' },
  },
  tiktok: {
    publicar: { ligado: 'publica sozinho', botao: 'conectar para publicar',
                dica: 'O programa sobe os cortes sozinho, na hora marcada, pelo Direct Post. Não lê nem apaga nada.' },
    medir: { ligado: 'mede as visualizações', botao: 'conectar para medir',
             dica: 'O programa lê as visualizações, curtidas, comentários e compartilhamentos dos vídeos públicos. Não publica nada.' },
  },
};

// O que o programa de ANTES da 7.4 conectava. O site é publicado antes de o
// programa de quem usa ser atualizado: sem o `tipos` na conta (que o motor
// passou a mandar na 7.4), vale esta lista, e o que falta nela a tela manda
// atualizar -- um botão que o motor não conhece só daria erro no clique.
const TIPOS_DO_PROGRAMA_ANTIGO = { youtube: ['publicar', 'medir'], tiktok: ['publicar'] };

export function tiposDaConta(conta) {
  const plataforma = conta?.platform;
  const doMotor = conta?.conexao?.tipos;
  const tipos = Array.isArray(doMotor) ? doMotor : (TIPOS_DO_PROGRAMA_ANTIGO[plataforma] || []);
  // Um tipo que esta tela não sabe descrever (motor mais novo que o site)
  // fica de fora, em vez de virar um botão sem nome.
  return tipos.filter((t) => DESCRICAO_DOS_TIPOS[plataforma]?.[t]);
}

// O que esta conta conectaria se o programa fosse atualizado.
export function tiposQueFaltamNoPrograma(conta) {
  const plataforma = conta?.platform;
  if (Array.isArray(conta?.conexao?.tipos)) return [];
  const tem = tiposDaConta(conta);
  return (TIPOS_DE[plataforma] || []).filter((t) => !tem.includes(t));
}

// A credencial que a plataforma recusou (7.11): o motor manda
// `publicar_vencido` / `medir_vencido` quando o YouTube ou o TikTok disseram
// que ela venceu ou foi revogada. O botão vira "conectar de novo", e a tela diz
// o que acontece até lá -- também onde o botão não aparece (cadastro faltando,
// painel aberto de outro aparelho). O Instagram tem o dele, no token colado.
export function tiposVencidos(conta) {
  const conexao = conta?.conexao || {};
  return tiposDaConta(conta).filter((t) => !conexao[t] && conexao[`${t}_vencido`] === true);
}

const VENCIDO = {
  publicar: 'O {nome} recusou a autorização de publicar: ela venceu ou foi revogada. Até conectar de novo, '
    + 'os posts desta conta vão para a fila manual, e nada se perde.',
  medir: 'O {nome} recusou a autorização de medir. Até conectar de novo, os números desta conta não '
    + 'entram nas análises.',
};

export function fraseDoVencido(tipo, nome) {
  const texto = VENCIDO[tipo];
  return texto ? texto.replace('{nome}', nome || 'a plataforma') : null;
}

// O Instagram mede por token colado; o motor diz se sabe recebê-lo.
export function aceitaToken(conta) {
  return conta?.platform === 'instagram' && conta?.conexao?.token === true;
}

// O cadastro que serve a esta conta, no programa deste computador:
// - 'pronto': colado (ou no .env), e o botão de conectar aparece;
// - 'falta': a pessoa ainda não colou, e a tela manda cadastrar;
// - 'motor-antigo': o programa não conhece esta plataforma -- o site é
//   publicado antes de o programa de quem usa ser atualizado, e mandar
//   cadastrar levaria a uma página sem o cartão dela;
// - null: ainda não se sabe (ou o programa é de antes da 7.3).
export function situacaoDoAplicativo(prontos, plataforma) {
  if (!prontos) return null;
  const chave = APLICATIVO_DE[plataforma];
  if (!chave || !(chave in prontos)) return 'motor-antigo';
  return prontos[chave] ? 'pronto' : 'falta';
}

export function empresaDe(plataforma) {
  return EMPRESA[plataforma] || 'Google';
}

// A volta do consentimento chegou a ESTA página? (Só acontece no painel do
// Docker: no site, quem recebe é o motor.) O nome é da 7.3b; o TikTok volta
// do mesmo jeito, com `state` e `code` (ou `error`).
export function ehVoltaDoGoogle(busca) {
  const q = new URLSearchParams(busca || '');
  return q.has('state') && (q.has('code') || q.has('error'));
}

export function dadosDaVolta(busca) {
  const q = new URLSearchParams(busca || '');
  return { state: q.get('state'), code: q.get('code'), error: q.get('error') };
}

// As frases de cada código que o motor devolve. É a tela que fala português
// com acento; o motor manda o código. `{empresa}` é quem mostrou a tela de
// autorização: o Google (YouTube) ou o TikTok.
export const MENSAGENS = {
  sem_aplicativo: 'Falta o cadastro do aplicativo. Cole os dados dele em Configurações → aplicativos.',
  volta: 'O {empresa} só devolve a conexão para este computador. Abra o painel aqui, em http://localhost, e conecte de novo.',
  plataforma: 'Por enquanto só dá para conectar contas do YouTube e do TikTok por aqui.',
  tipo: 'Pedido de conexão inválido.',
  expirou: 'Esse pedido de conexão venceu ou já foi usado. Clique em conectar de novo.',
  recusada: 'A conexão foi cancelada na tela do {empresa}. Nada mudou.',
  troca: 'O {empresa} não aceitou o código de volta. Clique em conectar de novo.',
  sem_refresh: 'O Google respondeu sem a autorização permanente. Tire o acesso do Virtu Clips em myaccount.google.com/permissions e conecte de novo.',
  escopo: 'A permissão de postar vídeos não veio. Conecte de novo e deixe marcada a opção de publicar.',
  escopo_medir: 'A permissão de ver os vídeos não veio. Conecte de novo e deixe marcada a opção de ler os seus vídeos.',
  escopo_organizar: 'A permissão de gerenciar a conta do YouTube não veio, e é ela que cria as playlists. Conecte de novo e deixe-a marcada.',
  gravar: 'O programa não conseguiu guardar a conexão neste computador.',
  cliente: 'O Google não reconheceu esse ID do cliente ou essa chave secreta. Confira se copiou os dois do mesmo cliente.',
  formato: 'Isso não parece um ID do cliente do Google (termina em .apps.googleusercontent.com).',
  vazio: 'Preencha os dois campos.',
};

// O que muda no TikTok: a página de permissões do Google não serve para ele.
const DO_TIKTOK = {
  sem_refresh: 'O TikTok respondeu sem a autorização permanente. Clique em conectar de novo.',
};

export function mensagemDe(codigo, { plataforma = 'youtube', padrao = 'Não deu para conectar. Tente de novo.' } = {}) {
  const texto = (plataforma === 'tiktok' && DO_TIKTOK[codigo]) || MENSAGENS[codigo];
  return texto ? texto.replace('{empresa}', EMPRESA[plataforma] || 'Google') : padrao;
}

// O cadastro do aplicativo: os tipos de erro que o motor devolve no
// `POST /api/aplicativos`, em frases.
export const MENSAGENS_DO_CADASTRO = {
  ...MENSAGENS,
  tipo: 'Esse cliente é do tipo "Aplicativo da Web". Crie um do tipo "App para computador" — é o que aceita a volta para este computador.',
};

// O formato errado diz QUAL campo e de qual console, que é o que a pessoa
// precisa para achar o valor certo.
const FORMATO = {
  'google.client_id': MENSAGENS.formato,
  'google.client_secret': 'Isso não parece a chave secreta do cliente do Google (hoje elas começam com GOCSPX-).',
  'tiktok.client_key': 'Isso não parece a client key do TikTok (letras e números, como aw… ou sbaw… no sandbox).',
  'tiktok.client_secret': 'Isso não parece o client secret do TikTok (fica logo abaixo da client key, no app).',
};

export function mensagemDoCadastro(codigo, { plataforma = 'google', campo } = {}) {
  if (codigo === 'formato' && FORMATO[`${plataforma}.${campo}`]) return FORMATO[`${plataforma}.${campo}`];
  return MENSAGENS_DO_CADASTRO[codigo] || 'Não deu para salvar.';
}

// O token de MEDIR do Instagram (etapa 7.4): as recusas que o motor devolve
// no `POST /api/contas/{id}/token`, em frases. `{conta}` é o @ que o Instagram
// disse ser o dono do token; `{handle}`, o da conta no programa.
export const MENSAGENS_DO_TOKEN = {
  formato: 'Isso não parece um token do Instagram. Copie o token inteiro que o painel da Meta mostrou em "Gerar token".',
  recusado: 'O Instagram não aceitou esse token. Gere outro no painel do app da Meta e cole de novo.',
  outra_conta: 'Esse token é da conta @{conta}, e esta conta é {handle}. Gere o token entrando na conta certa.',
  permissao: 'Esse token não tem a permissão de ler os números (instagram_business_manage_insights). Marque-a no app da Meta e gere outro.',
  sem_resposta: 'Não consegui falar com o Instagram agora. Tente de novo em instantes.',
  gravar: 'O programa não conseguiu guardar o token neste computador.',
  plataforma: 'Só as contas do Instagram medem por token.',
};

export function mensagemDoToken(codigo, { conta = '', handle = '' } = {}) {
  const texto = MENSAGENS_DO_TOKEN[codigo];
  if (!texto) return 'Não deu para guardar o token. Tente de novo.';
  return texto.replace('{conta}', String(conta).replace(/^@/, '')).replace('{handle}', handle);
}
