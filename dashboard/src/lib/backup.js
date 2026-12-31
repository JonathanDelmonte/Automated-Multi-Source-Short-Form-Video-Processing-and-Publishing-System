// As regras puras do backup (etapa 7.12), sem React e sem `window`: o teste as
// roda no `node` (tests/test_painel_do_backup.py). O motor manda códigos e
// números (`GET /api/backup`), e as frases são daqui. Quem fala com ele é o
// `backupNoMotor.js`.
import { quandoFoi } from './avisos.js';
import { bytes } from './uso.js';

const dois = (n) => String(n).padStart(2, '0');
const plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;
const minuscula = (t) => t.charAt(0).toLowerCase() + t.slice(1);

// --------------------------------------------------------------------------
// As cópias deste computador
// --------------------------------------------------------------------------

export const MOTIVOS = {
  dia: 'automática',
  mao: 'feita por você',
  versao: 'antes de uma versão nova do programa',
  restaurar: 'antes de voltar outra cópia',
};

export function hojeAqui(agora = new Date()) {
  return `${agora.getFullYear()}-${dois(agora.getMonth() + 1)}-${dois(agora.getDate())}`;
}

// "hoje às 14:03", "ontem às 09:00", "12/12 às 09:00", "31/12/2025 às 09:00".
//
// O nome da cópia já está no relógio de quem usa (`copias.nome_da_copia`): aqui
// ninguém converte fuso. A que veio num arquivo traz `hora_local`, a mesma hora
// escrita como "31/12/2026 14:03".
export function quandoDaCopia(copia, hoje = hojeAqui()) {
  let dia = copia?.dia;
  let hora = copia?.hora;
  const local = /^(\d{2})\/(\d{2})\/(\d{4}) (\d{2}:\d{2})/.exec(copia?.hora_local || '');
  if (!dia && local) {
    dia = `${local[3]}-${local[2]}-${local[1]}`;
    hora = local[4];
  }
  if (!/^\d{4}-\d{2}-\d{2}$/.test(dia || '')) return '';
  const [ano, mes, d] = dia.split('-');
  const as = hora ? ` às ${hora.slice(0, 5)}` : '';
  const passou = Math.round((Date.parse(hoje) - Date.parse(dia)) / 86400000);
  if (passou === 0) return `hoje${as}`;
  if (passou === 1) return `ontem${as}`;
  return `${d}/${mes}${ano === hoje.slice(0, 4) ? '' : `/${ano}`}${as}`;
}

const DA_COPIA_QUE_NAO_SAIU = {
  banco_quebrado: 'O banco do programa está com defeito, e as cópias pararam de sair. As de antes continuam boas: '
    + 'volte para uma delas, na lista.',
  sem_espaco: 'A última cópia não saiu: não há espaço no disco deste computador. Libere espaço, e o programa tenta '
    + 'de novo sozinho.',
  gravar: 'A última cópia não saiu: não deu para gravar no disco. O programa tenta de novo sozinho.',
};

// Em que pé estão as cópias daqui: `{ nivel: ok | espera | atencao | problema, texto }`.
export function resumoDasCopias(tela, hoje = hojeAqui()) {
  const copias = tela?.copias || [];
  const ultima = copias[0];
  if (tela?.erro) {
    return {
      nivel: 'problema',
      texto: DA_COPIA_QUE_NAO_SAIU[tela.erro.codigo] || DA_COPIA_QUE_NAO_SAIU.gravar,
    };
  }
  if (!ultima) {
    return Number(tela?.horas) > 0
      ? { nivel: 'espera', texto: 'A primeira cópia sai segundos depois de o programa abrir.' }
      : { nivel: 'atencao', texto: 'As cópias automáticas estão desligadas (BACKUP_HORAS=0 no arquivo .env).' };
  }
  const desligada = Number(tela?.horas) > 0 ? '' : ' As automáticas estão desligadas (BACKUP_HORAS=0).';
  return {
    nivel: desligada ? 'atencao' : 'ok',
    texto: `Última cópia: ${quandoDaCopia(ultima, hoje)} (${bytes(ultima.bytes)}).${desligada}`,
  };
}

// A instalação com um Postgres (`banco: "externo"`): a cópia leva só os arquivos.
export const DO_BANCO_EXTERNO = 'O banco desta instalação é um Postgres, e as cópias daqui não o levam: guarde-o com o '
  + 'pg_dump. Elas têm só os arquivos do programa.';

// Onde os arquivos ficam. No Docker o caminho que o motor conhece é o de dentro
// do container, que não existe em lugar nenhum do Windows.
export function ondeFicam(tela, origem) {
  if (!tela?.pasta) return null;
  return origem === 'docker' ? 'data\\backup, dentro da pasta do projeto' : tela.pasta;
}

// De quanto em quanto tempo a tela pergunta de novo. Rápido só enquanto algo anda
// diante de quem olha; os cortes esperando um vídeo terminar podem esperar horas.
export function intervaloDaTela(tela) {
  if (!tela) return null;
  const lugar = tela.lugar || {};
  const anda = tela.voltando || tela.fazendo || tela.trazendo?.rodando || lugar.levando
    || (lugar.situacao === 'ok' && (!lugar.ultima_volta
      || (lugar.opcoes?.projetos && !lugar.ultima_volta.espelho)));
  return anda ? 3000 : 60000;
}

// --------------------------------------------------------------------------
// O segundo lugar: outro disco, ou a pasta da nuvem
// --------------------------------------------------------------------------

const DE_NUVEM = /onedrive|google ?drive|meu drive|my drive|mi unidad|dropbox|icloud/i;
export const pareceNuvem = (pasta) => DE_NUVEM.test(pasta || '');

const NAO_LI_A_PASTA = 'Não consegui ler a pasta agora. Se ela é de uma nuvem, veja se o programa dela está aberto.';

// Como o segundo lugar está: `{ nivel, texto }`. `lugar.situacao` é o de agora
// (o motor acabou de olhar); `ultima_volta`, o que deu a última visita.
export function estadoDoLugar(lugar, opcoes = {}) {
  const situacao = lugar?.situacao || 'sem_lugar';
  const pelo = lugar?.por === 'atalho';
  const fora = lugar?.ultima_volta;
  if (situacao === 'sem_lugar') {
    return {
      nivel: 'atencao',
      texto: 'As cópias estão só neste computador. Se o disco dele morrer, elas vão junto.',
    };
  }
  if (situacao === 'sumiu') {
    return {
      nivel: 'atencao',
      texto: pelo
        ? 'A pasta não estava lá quando o programa abriu. As cópias continuam saindo neste computador. Quando ela '
          + 'voltar, rode o subir.bat de novo; para escolher outra, o backup.bat.'
        : 'A pasta não está acessível agora: o HD está desligado, ou a nuvem não abriu. As cópias continuam saindo '
          + 'neste computador, e as que faltam vão para lá quando ela voltar.',
    };
  }
  if (situacao === 'sem_marca') {
    return {
      nivel: 'problema',
      texto: 'A pasta existe, mas não é a que você escolheu: falta o arquivo que o programa deixou nela. Nada foi '
        + `gravado. Escolha a pasta de novo${pelo ? ' pelo backup.bat' : ''}.`,
    };
  }
  if (situacao === 'demorou') {
    return {
      nivel: 'atencao',
      texto: 'A pasta demorou a responder. Se é um HD externo ou uma pasta de rede, veja se está ligado.',
    };
  }
  if (situacao !== 'ok') {
    return { nivel: 'atencao', texto: `${NAO_LI_A_PASTA} As cópias continuam saindo neste computador.` };
  }
  if (!fora) return { nivel: 'espera', texto: 'Pasta escolhida. As cópias vão para lá em instantes.' };
  // `do_espelho`: as cópias chegaram, e quem não coube são os vídeos. Quem diz
  // isso é o `estadoDoEspelho`.
  const dasCopias = fora.do_espelho ? 'ok' : fora.situacao;
  if (dasCopias === 'sem_espaco') {
    return { nivel: 'problema', texto: 'A pasta está cheia: as cópias novas não cabem mais lá.' };
  }
  if (dasCopias === 'so_leitura') {
    return { nivel: 'problema', texto: 'O programa não tem permissão para gravar nesta pasta.' };
  }
  if (dasCopias === 'erro') {
    return {
      nivel: 'atencao', texto: 'Alguns arquivos não puderam ser copiados. O programa tenta de novo sozinho.',
    };
  }
  if (dasCopias !== 'ok') {
    return { nivel: 'espera', texto: 'A pasta voltou. As cópias vão para lá em instantes.' };
  }
  const n = Number(fora.copias) || 0;
  return {
    nivel: 'ok',
    texto: `${n > 0 ? `${plural(n, 'cópia guardada', 'cópias guardadas')} lá` : 'Em dia'}. `
      + `Conferida ${quandoFoi(fora.quando, opcoes)}.`,
  };
}

// Os cortes prontos indo para lá, ou null se a pessoa não marcou. A primeira ida
// leva horas; depois só vai o que mudou.
export function estadoDoEspelho(lugar) {
  if (!lugar?.opcoes?.projetos || lugar.situacao !== 'ok') return null;
  const total = Number(lugar.total) || 0;
  if (lugar.levando && total > 0) {
    return { nivel: 'espera', texto: `Levando os cortes: projeto ${Math.min((lugar.feitos || 0) + 1, total)} de ${total}.` };
  }
  const e = lugar.ultima_volta?.espelho;
  if (lugar.levando || !e) return { nivel: 'espera', texto: 'Os cortes vão em instantes.' };
  const quantos = Number(e.projetos) || 0;
  const la = Number(e.em_dia) || 0;
  switch (e.situacao) {
    case 'pausado':
      return {
        nivel: 'espera',
        texto: `Os cortes esperam o vídeo que está sendo feito (${la} de ${quantos} já estão lá). Continuam sozinhos.`,
      };
    case 'sem_espaco':
      return { nivel: 'problema', texto: `Os cortes não cabem mais lá: ${la} de ${quantos} projetos foram.` };
    case 'so_leitura':
      return { nivel: 'problema', texto: 'O programa não conseguiu gravar os cortes nesta pasta.' };
    case 'ok':
      if (quantos === 0) return { nivel: 'ok', texto: 'Nenhum projeto para levar ainda.' };
      // Um projeto recém-cortado espera assentar: ele ainda pode mudar.
      if (la === 0) return { nivel: 'espera', texto: 'Os cortes vão na próxima volta.' };
      return la >= quantos
        ? { nivel: 'ok', texto: `Os cortes de ${plural(quantos, 'projeto', 'projetos')} estão lá.` }
        : { nivel: 'espera', texto: `Os cortes de ${la} de ${quantos} projetos estão lá. Os outros vão na próxima volta.` };
    default:
      return {
        nivel: 'atencao',
        texto: `Os cortes de ${la} de ${quantos} projetos estão lá. Os outros não puderam ser copiados; o programa `
          + 'tenta de novo sozinho.',
      };
  }
}

// O que pode ir para lá além das cópias (`copias_fora.OPCOES`, na ordem da
// tela). Nada vem marcado: os segredos porque a pasta pode ser a de uma nuvem,
// os vídeos porque são GBs.
export const OPCOES = [
  {
    id: 'projetos',
    rotulo: 'os cortes prontos',
    descricao: 'Os vídeos de cada projeto, com a legenda. Um projeto apagado aqui ainda fica guardado lá por 30 dias.',
  },
  {
    id: 'originais',
    rotulo: 'os vídeos originais',
    descricao: 'O vídeo inteiro de onde os cortes saíram. Só faz falta para refazer um corte no editor.',
    precisa: 'projetos',
  },
  {
    id: 'segredos',
    rotulo: 'as chaves de IA e as conexões das contas',
    descricao: 'Quem abrir a pasta consegue publicar nas suas contas. Sem elas, num computador novo você cola as '
      + 'chaves e conecta as contas de novo.',
  },
];

// Quanto cada opção ocuparia: "3,4 GB". `medido` é o `espelho` do
// `/api/backup/lugares`; null enquanto ele não respondeu.
export function tamanhoDaOpcao(id, medido) {
  if (!medido) return null;
  if (id === 'projetos') return medido.bytes > 0 ? bytes(medido.bytes) : null;
  if (id === 'originais') return medido.bytes_originais > 0 ? bytes(medido.bytes_originais) : null;
  return null;
}

// O que a pessoa precisa saber sobre o espaço antes de marcar os vídeos.
export function avisoDoEspaco(lugar, medido) {
  if (!lugar?.opcoes?.projetos || lugar.situacao !== 'ok') return null;
  const precisa = (Number(medido?.bytes) || 0)
    + (lugar.opcoes.originais ? Number(medido?.bytes_originais) || 0 : 0);
  const livre = lugar.ultima_volta?.livre;
  const falta = lugar.ultima_volta?.espelho?.situacao === 'sem_espaco'
    || (!lugar.ultima_volta?.espelho && livre != null && precisa > livre);
  if (falta && livre != null) return `Há ${bytes(livre)} livres lá.`;
  if (pareceNuvem(lugar.mostrar)) {
    return lugar.mesmo_disco
      ? 'Na pasta de uma nuvem, os vídeos ocupam espaço na sua conta e também neste disco. Veja se cabem.'
      : 'Os vídeos ocupam espaço na sua conta da nuvem. Veja se cabem.';
  }
  return null;
}

export function avisoDoMesmoDisco(lugar) {
  return lugar?.mesmo_disco && !pareceNuvem(lugar.mostrar)
    ? 'Esta pasta fica no mesmo disco do programa: um defeito nele leva as duas coisas juntas.'
    : null;
}

const TIPO_DO_LUGAR = { nuvem: 'nuvem', externo: 'disco externo', rede: 'pasta de rede', disco: 'outro disco' };

// As pastas que o motor achou neste computador, prontas para virar botão.
export function sugestoes(lugares) {
  return (lugares || []).map((l) => ({
    pasta: l.pasta,
    nome: l.nome,
    tipo: l.tipo,
    detalhe: [TIPO_DO_LUGAR[l.tipo] || 'outro disco', l.livre != null ? `${bytes(l.livre)} livres` : null]
      .filter(Boolean).join(' · '),
  }));
}

// --------------------------------------------------------------------------
// As cópias de outra instalação, e os projetos guardados lá
// --------------------------------------------------------------------------

// `desde-2026-12-12-ab12` -> "instalação de 12/12/2026".
export function nomeDaInstalacao(instalacao) {
  if (instalacao?.daqui) return 'deste computador';
  const m = /^desde-(\d{4})-(\d{2})-(\d{2})-/.exec(instalacao?.id || '');
  return m ? `instalação de ${m[3]}/${m[2]}/${m[1]}` : 'outra instalação';
}

// De onde dá para voltar fora daqui: `[{ id, daqui, nome, copias, projetos }]`. As
// de outra instalação (a de antes de formatar o computador, a do notebook) saem
// inteiras; as deste computador, só as que não estão mais aqui.
export function paraVoltar(instalacoes, copiasDaqui) {
  const aqui = new Set((copiasDaqui || []).map((c) => c.nome));
  return (instalacoes || [])
    .map((i) => ({
      id: i.id,
      daqui: Boolean(i.daqui),
      nome: nomeDaInstalacao(i),
      copias: i.daqui ? (i.copias || []).filter((c) => !aqui.has(c.nome)) : i.copias || [],
      projetos: Number(i.projetos) || 0,
    }))
    .filter((i) => i.copias.length > 0 || (!i.daqui && i.projetos > 0));
}

// Os projetos que estão lá e não aqui: `{ projetos, bytes, texto, aviso }`. O
// `aviso` fala dos que ainda estavam indo quando o programa parou.
export function faltamAqui(projetos) {
  const lista = (projetos || []).filter((p) => !p.aqui);
  const total = lista.reduce((soma, p) => soma + (Number(p.bytes) || 0), 0);
  const metade = lista.filter((p) => p.incompleto).length;
  const quem = lista.length === 1 ? 'Ele não terminou de ser guardado'
    : plural(metade, 'deles não terminou de ser guardado', 'deles não terminaram de ser guardados');
  return {
    projetos: lista,
    bytes: total,
    texto: lista.length === 0 ? null
      : `${plural(lista.length, 'projeto guardado lá não está', 'projetos guardados lá não estão')} neste computador`
        + `${total > 0 ? ` (${bytes(total)})` : ''}.`,
    aviso: metade === 0 ? null
      : `${quem}: ${metade === 1 ? 'volta' : 'voltam'} com o que chegou lá.`,
  };
}

// Num computador novo, a nuvem mostra os arquivos antes de baixá-los. Ler costuma
// trazê-los; com ela fechada ou sem internet, não.
const BAIXE_DA_NUVEM = 'Se a pasta é de uma nuvem, espere ela baixar e tente de novo. No OneDrive: botão direito '
  + 'em Virtu Clips, “Sempre manter neste dispositivo”.';

export function fraseDeTrazer(trazendo) {
  if (!trazendo) return null;
  if (trazendo.rodando) {
    const total = Number(trazendo.total) || 0;
    return {
      nivel: 'espera',
      texto: total > 0 ? `Trazendo: ${Math.min((trazendo.feitos || 0) + 1, total)} de ${total}.` : 'Trazendo…',
    };
  }
  const r = trazendo.resultado;
  if (!r) return null;
  const vieram = Number(r.trazidos) || 0;
  const faltaram = Number(r.faltaram) || 0;
  const texto = vieram > 0 ? `${plural(vieram, 'projeto voltou', 'projetos voltaram')}.` : '';
  if (faltaram === 0) return { nivel: 'ok', texto: texto || 'Todos já estavam aqui.' };
  const porque = {
    sem_espaco: 'não há espaço neste disco',
    pausado: 'o programa parou no meio',
  }[r.situacao] || 'os arquivos não puderam ser lidos';
  return {
    nivel: 'problema',
    texto: `${texto ? `${texto} ` : ''}${plural(faltaram, 'não veio', 'não vieram')}: ${porque}.`
      + `${r.situacao === 'erro' ? ` ${BAIXE_DA_NUVEM}` : ''}`,
  };
}

// --------------------------------------------------------------------------
// Voltar para uma cópia
// --------------------------------------------------------------------------

// O que volta no tempo, e o que fica como está hoje. É a pergunta que alguém
// faz antes de apertar o botão, e a resposta é a do `copias_fatos.py`.
export const VOLTAM = 'os canais, as contas ligadas a eles, a agenda, as receitas e os estilos';
export const FICAM = 'os projetos e os vídeos, tudo o que já foi postado, as chaves de IA, as conexões das contas e a senha';

const COMPARADAS = [
  ['canais', 'canais'],
  ['contas', 'contas'],
  ['agendados', 'posts agendados'],
  ['receitas', 'receitas de automação'],
  ['estilos', 'estilos de criação'],
];

// A tabela "na cópia" e "agora". `agora` nulo: o banco daqui não abriu.
export function comparar(naCopia, agora) {
  return COMPARADAS.map(([id, nome]) => {
    const copia = Number(naCopia?.[id]) || 0;
    const hoje = agora ? Number(agora[id]) || 0 : null;
    return { id, nome, copia, agora: hoje, muda: hoje !== null && hoje !== copia };
  });
}

// O que avisar antes de voltar, em frases. `de_outra`: a cópia é de outro
// computador, ou deste antes de formatar.
export function avisosDaVolta({ copia, agora, de_outra: deOutra }) {
  const saida = [];
  if (deOutra) {
    saida.push('Esta cópia é de outra instalação do programa. Se ela é de um computador que ainda está em uso, '
      + 'feche o programa lá: os dois postariam a mesma agenda.');
  }
  if (copia?.contagens?.com_senha && !agora?.com_senha) {
    saida.push('Esta cópia tem senha: depois de voltar, o programa pede o e-mail e a senha daquela época.');
  }
  if (copia && !copia.segredos) {
    saida.push('Ela não leva as chaves de IA nem as conexões das contas. As que já estão neste computador '
      + 'continuam; as que não estão, você cola e conecta depois.');
  }
  if (!agora) {
    saida.push('O banco deste computador não abriu, e o programa não vai saber o que foi postado depois da cópia: '
      + 'você confere na lista que aparece em seguida.');
  }
  return saida;
}

export const IMPEDIMENTOS = {
  voltando: 'Uma cópia já está voltando.',
  banco_externo: 'O banco desta instalação é um Postgres, e quem volta um Postgres é o pg_restore. A cópia daqui leva só os arquivos.',
  jobs: 'Há vídeo sendo feito agora. Espere terminar, ou cancele, e tente de novo.',
  postando: 'Um post está subindo agora. Espere terminar e tente de novo.',
  automacao: 'A automação está trabalhando agora. Tente de novo em um minuto.',
  atualizando: 'O programa está se atualizando. Tente de novo quando ele voltar.',
};

export function fraseDoImpedimento(codigo) {
  if (!codigo) return null;
  return IMPEDIMENTOS[codigo] || 'Não dá para voltar agora. Tente de novo em um minuto.';
}

// O que a tela diz enquanto o programa troca o banco. `demorou`: passou do prazo
// e ele não voltou.
export function fraseDaVolta(etapa, { origem = null, demorou = false } = {}) {
  if (etapa === 'guardando') return 'Guardando o que há agora, para dar para desfazer…';
  if (etapa === 'esperando') {
    return 'A cópia está pronta para voltar. Feche o programa e abra de novo: ela entra ao abrir.';
  }
  if (!demorou) return 'O programa está reiniciando com a cópia. Leva menos de um minuto, e esta página recarrega sozinha.';
  return origem === 'ajudante'
    ? 'O programa ainda não voltou. Abra o Virtu Clips pelo menu Iniciar: a cópia entra ao abrir.'
    : 'O programa ainda não voltou. Rode atalhos\\subir.bat na pasta do projeto: a cópia entra ao abrir.';
}

export const PRAZO_DA_VOLTA_MS = 3 * 60 * 1000;

// O que a página faz com a resposta do `GET /api/backup`, pelo que ela já viu: a
// `etapa` da volta em curso (null sem nenhuma) e a `ultimaVolta` da primeira
// resposta (undefined antes dela).
//
// `recarregar`: o banco é outro. Canais, projetos e sessão desta página são do de
// antes, e misturar os dois é o que não pode acontecer.
export function oQueFazer({ etapa = null, ultimaVolta }, resposta) {
  if (resposta.ok) {
    const quando = resposta.data?.restauracao?.quando || null;
    const outroBanco = ultimaVolta !== undefined && quando !== ultimaVolta;
    const terminou = ['reiniciando', 'esperando'].includes(etapa) && !resposta.data?.voltando;
    return outroBanco || terminou ? 'recarregar' : 'aplicar';
  }
  if (etapa) {
    // O silêncio é o reinício, mesmo que ele comece antes de a página saber da
    // etapa. E o 401 é a senha que veio na cópia.
    if (resposta.status === 401) return 'recarregar';
    return resposta.status === 0 || resposta.status >= 500 ? 'reiniciando' : 'esperar';
  }
  if (resposta.status === 404 || resposta.status === 405) return 'motor-antigo';
  return resposta.status === 403 ? 'sem-acesso' : 'erro';
}

// A última volta que NÃO entrou, enquanto ainda é notícia (3 dias).
export function voltaQueNaoEntrou(tela, agora = new Date()) {
  const r = tela?.restauracao;
  if (!r || r.ok !== false) return null;
  const passou = agora.getTime() - new Date(r.quando).getTime();
  if (!(passou >= 0 && passou < 3 * 86400000)) return null;
  const nome = /^virtu-clips_(\d{4}-\d{2}-\d{2})_(\d{2})-(\d{2})/.exec(r.copia || '');
  const qual = nome ? ` de ${quandoDaCopia({ dia: nome[1], hora: `${nome[2]}:${nome[3]}` }, hojeAqui(agora))}` : '';
  return {
    chave: r.quando,
    texto: `Não deu para voltar para a cópia${qual}. Nada mudou: continua valendo o que havia.`,
    detalhe: r.detalhe || null,
  };
}

// --------------------------------------------------------------------------
// A conferência: nada é postado até a pessoa olhar
// --------------------------------------------------------------------------

export function fraseDaConferencia(c, hoje = hojeAqui()) {
  const quando = quandoDaCopia(c?.copia, hoje);
  return `O programa voltou para a cópia${quando ? ` de ${quando}` : ''}. Os posts e a automação estão parados até `
    + 'você terminar aqui.';
}

// O que o programa não tem como saber. O banco daqui conhece os posts que ESTE
// computador fez depois da cópia, e não os que o outro fez.
export function avisosDaConferencia(c) {
  const saida = [];
  if ((c?.pendentes || []).length > 0 && (c.de_outra || !c.leu_o_de_agora)) {
    saida.push('O programa não tem como saber o que foi postado depois desta cópia: olhe cada conta antes de responder.');
  }
  if (c?.de_outra) {
    saida.push('Se o outro computador ainda usa o programa, feche-o lá: os dois postariam a mesma agenda.');
  }
  return saida;
}

export function fraseDasLevadas(n) {
  const quantos = Number(n) || 0;
  if (quantos <= 0) return null;
  return quantos === 1
    ? 'Um post que saiu depois dela já foi anotado, sozinho.'
    : `${quantos} posts que saíram depois dela já foram anotados, sozinhos.`;
}

// `saindo`: quantos a pessoa mandou tirar nesta mesma tela. Com eles a frase não diz
// qual é o próximo: ele pode ser um dos que saem.
export function fraseDaAgenda(agenda, { saindo = 0, ...opcoes } = {}) {
  const total = (Number(agenda?.total) || 0) - saindo;
  if (total <= 0) return saindo > 0 ? 'A agenda fica vazia.' : 'Não há outros posts na agenda.';
  const quando = saindo > 0 ? null : horaDoPost(agenda.primeira, opcoes);
  if (total === 1) return `Um post continua na agenda${quando ? `, ${quando}` : ''}.`;
  return `${total} posts continuam na agenda${quando ? `; o próximo, ${quando}` : ''}.`;
}

// Os posts que dependem de um vídeo que não está neste computador. É o caso do
// computador novo: a agenda voltou com a cópia, e os projetos ainda não vieram.
// `daLista` são os da conferência, que só precisam dele se a resposta for "não saiu".
export function postsSemVideo(c) {
  return {
    daAgenda: c?.agenda?.sem_video || [],
    daLista: (c?.pendentes || []).filter((p) => !p.tem_video),
  };
}

// `temLa`: o segundo lugar guarda projetos desta instalação, e o botão de trazer
// vem logo embaixo desta frase.
export function fraseSemVideo({ daAgenda, daLista }, { temLa = false } = {}) {
  const n = daAgenda.length;
  if (n + daLista.length === 0) return null;
  const quais = n > 0
    ? `${plural(n, 'post da agenda está', 'posts da agenda estão')} sem o vídeo neste computador, e sem ele o post `
      + 'falha na hora.'
    : `${plural(daLista.length, 'post desta lista está', 'posts desta lista estão')} sem o vídeo neste computador, e `
      + 'sem ele não dá para postar de novo.';
  return `${quais} ${temLa ? 'Traga os projetos antes de terminar.'
    : 'Se os cortes estão guardados em outro disco ou numa nuvem, escolha a pasta aqui embaixo.'}`;
}

// O que falta para soltar os posts, no aviso de toda tela e no botão.
export function fraseDoQueFalta(pendentes) {
  const n = Number(pendentes) || 0;
  if (n === 0) return 'Falta só confirmar.';
  return n === 1 ? 'Falta conferir um post.' : `Falta conferir ${n} posts.`;
}

// "hoje às 19:12", "amanhã às 11:03", "02/01 às 15:20": a hora marcada de um
// post, no relógio de quem olha. `fusoMin` existe para o teste.
export function horaDoPost(iso, { agora = new Date(), fusoMin = null } = {}) {
  const data = new Date(iso);
  if (!iso || Number.isNaN(data.getTime())) return '';
  const noRelogio = (d) => new Date(d.getTime() + (fusoMin ?? -d.getTimezoneOffset()) * 60000);
  const dia = (d) => Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate());
  const local = noRelogio(data);
  const dias = Math.round((dia(local) - dia(noRelogio(agora))) / 86400000);
  const hora = `às ${dois(local.getUTCHours())}:${dois(local.getUTCMinutes())}`;
  if (dias === 0) return `hoje ${hora}`;
  if (dias === 1) return `amanhã ${hora}`;
  if (dias === -1) return `ontem ${hora}`;
  return `${dois(local.getUTCDate())}/${dois(local.getUTCMonth() + 1)} ${hora}`;
}

// --------------------------------------------------------------------------
// O Início, e as recusas
// --------------------------------------------------------------------------

const DIAS_PARA_INCOMODAR = 3;

// O que o Início mostra: null quando está tudo em dia. Um HD externo passa dias
// desligado, e só depois de três ele vira assunto (o mesmo prazo do aviso).
export function assuntoDoInicio(tela, { agora = new Date(), temAlgo = true } = {}) {
  if (!tela || tela.voltando || tela.conferencia) return null;
  const naoEntrou = voltaQueNaoEntrou(tela, agora);
  if (naoEntrou) return { id: 'volta', nivel: 'problema', texto: naoEntrou.texto };
  if (tela.erro) return { id: 'copia', ...resumoDasCopias(tela) };
  const lugar = tela.lugar || {};
  const estado = estadoDoLugar(lugar);
  if (lugar.situacao === 'sem_lugar') {
    return temAlgo ? {
      id: 'so_aqui',
      nivel: 'dica',
      texto: 'O programa já guarda cópias dos seus canais e da agenda, mas só neste computador. Escolha uma pasta da '
        + 'nuvem ou outro disco para elas também.',
    } : null;
  }
  const desde = Date.parse(lugar.ultima_volta?.ruim_desde || '');
  const espelho = estadoDoEspelho(lugar);
  if (estado.nivel === 'problema') return { id: 'lugar', nivel: 'problema', texto: `Backup: ${minuscula(estado.texto)}` };
  if (espelho?.nivel === 'problema') return { id: 'lugar', nivel: 'problema', texto: `Backup: ${minuscula(espelho.texto)}` };
  if (Number.isFinite(desde) && agora.getTime() - desde >= DIAS_PARA_INCOMODAR * 86400000) {
    const dias = Math.floor((agora.getTime() - desde) / 86400000);
    const quem = lugar.ultima_volta.do_espelho ? 'os cortes não chegam' : 'o backup não chega';
    return { id: 'lugar', nivel: 'atencao', texto: `Há ${dias} dias ${quem} ao segundo lugar.` };
  }
  return null;
}

// As recusas do motor (`{"detail": {"erro": codigo}}`), em frases.
export const ERROS = {
  // o arquivo de uma cópia (`copias.CopiaInvalida`)
  nao_achei: 'Não achei essa cópia. A lista pode ter mudado: atualize a página.',
  nao_e_copia: 'Este arquivo não é uma cópia do Virtu Clips: ela é um .zip que começa com virtu-clips.',
  outro_programa: 'Este arquivo é de outro programa.',
  formato_novo: 'Esta cópia foi feita por uma versão mais nova do programa. Atualize o programa e tente de novo.',
  versao_nova: 'Esta cópia foi feita por uma versão mais nova do programa. Atualize o programa e tente de novo.',
  corrompida: 'O arquivo desta cópia está estragado. Use outra.',
  ilegivel: `Não consegui ler o arquivo. ${BAIXE_DA_NUVEM}`,
  nome_invalido: 'Este arquivo tem nomes que o programa não grava. Não é uma cópia confiável.',
  grande_demais: 'Este arquivo é grande demais para ser uma cópia do programa.',
  banco_quebrado: 'O banco que está dentro desta cópia tem defeito. Use outra.',
  sem_banco: 'Esta cópia não tem o banco: foi feita numa instalação que usa Postgres.',
  // o segundo lugar (`copias_fora.LugarInvalido`)
  vazio: 'Escreva o caminho da pasta.',
  relativo: 'Escreva o caminho inteiro, com a letra do disco, como D:\\Backup.',
  nao_existe: 'Esta pasta não existe neste computador.',
  nao_e_pasta: 'Isto é um arquivo, e não uma pasta.',
  do_programa: 'Esta pasta é do próprio programa. Escolha uma fora dela.',
  sem_permissao: 'O programa não consegue gravar nesta pasta. Escolha outra.',
  demorou: 'A pasta demorou demais a responder. Veja se o disco ou a rede estão ligados.',
  pelo_atalho: 'No Docker, a pasta se escolhe pelo atalhos\\backup.bat, na pasta do projeto.',
  sem_lugar: 'Nenhuma pasta escolhida ainda.',
  sumiu: 'A pasta não está acessível agora.',
  sem_marca: 'A pasta não é a que você escolheu.',
  erro: NAO_LI_A_PASTA,
  // o resto
  sem_espaco: 'Não há espaço no disco deste computador.',
  gravar: 'Não deu para gravar no disco deste computador.',
  sem_acesso: 'Só quem instalou o programa vê o backup.',
  trazendo: 'Já há projetos voltando. Espere terminar.',
  sem_conferencia: 'Não há nada para conferir.',
  faltam: 'Ainda há posts para conferir.',
  ...IMPEDIMENTOS,
};

// `aoFazer`: a recusa veio do "fazer uma cópia agora", e o banco com defeito é o
// do programa, e não o de dentro de uma cópia.
export function mensagemDoErro(detalhe, { aoFazer = false } = {}) {
  const codigo = typeof detalhe === 'object' ? detalhe?.erro : null;
  if (!codigo) return typeof detalhe === 'string' && detalhe ? detalhe : 'Não deu certo. Tente de novo.';
  if (aoFazer && DA_COPIA_QUE_NAO_SAIU[codigo]) return DA_COPIA_QUE_NAO_SAIU[codigo];
  return ERROS[codigo] || 'Não deu certo. Tente de novo.';
}
