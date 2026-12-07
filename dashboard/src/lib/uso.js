// Uso e limites (etapa 7.11): o que o dia já gastou de cada cota gratuita, e o
// disco. O motor manda os números (`GET /api/uso`); aqui ficam as contas e as
// frases. Sem React, para o teste do painel rodar este arquivo no `node`.

// A partir de quanto do limite a barra muda de cor.
export const QUASE_CHEIO = 0.8;

export function fracao(usado, teto) {
  const u = Number(usado);
  const t = Number(teto);
  if (!Number.isFinite(u) || !Number.isFinite(t) || t <= 0) return null;
  return Math.max(0, Math.min(1, u / t));
}

// 'ok' | 'quase' | 'cheio': a cor da barra.
export function nivelDaBarra(f) {
  if (f === null || f === undefined) return 'ok';
  if (f >= 1) return 'cheio';
  return f >= QUASE_CHEIO ? 'quase' : 'ok';
}

// Sem `toLocaleString`: a saída dele depende do ICU de quem roda (o `node`
// do teste e o navegador podem discordar).
function milhar(n) {
  return String(Math.round(Number(n) || 0)).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
}

function umaCasa(n) {
  const arredondado = Math.round(Number(n) * 10) / 10;
  const [inteiro, casa] = String(Math.abs(arredondado)).split('.');
  return `${arredondado < 0 ? '-' : ''}${milhar(inteiro)}${casa ? `,${casa}` : ''}`;
}

// 1.284 · 12,9 mil · 4,2 mi.
export function numero(valor) {
  if (valor === null || valor === undefined || !Number.isFinite(Number(valor))) return '—';
  const n = Number(valor);
  if (Math.abs(n) >= 1e6) return `${umaCasa(n / 1e6)} mi`;
  if (Math.abs(n) >= 1e4) return `${umaCasa(n / 1e3)} mil`;
  return milhar(n);
}

// 830 MB · 1,2 GB · 476,9 GB. Em potências de 1024, como o Windows mostra.
export function bytes(valor) {
  const n = Number(valor);
  if (!Number.isFinite(n) || n < 0) return '—';
  const GB = 1024 ** 3;
  const MB = 1024 ** 2;
  if (n >= GB) return `${umaCasa(n / GB)} GB`;
  if (n >= MB) return `${milhar(n / MB)} MB`;
  return `${milhar(Math.max(1, n / 1024))} KB`;
}

// Uma linha por IA de texto da cascata (as que têm chave): o que o dia gastou
// contra o teto gratuito dela. Quem publica os dois tetos (o Groq conta
// tokens E chamadas por dia) tem a linha pelo que está mais perto de acabar:
// é ele que tira a IA do dia. Sem teto nenhum (o Gemini não publica), a linha
// diz só quanto foi usado.
//
// O `ready` do motor NÃO pinta a barra: ele também é falso quando a IA só
// está ocupada naquele minuto (o teto por minuto), e o dia não acabou por
// isso. O teto do dia já aparece na fração.
export function linhasDaIA(provedores) {
  return (provedores || []).map((p) => {
    const porTokens = p.tokens_per_day != null
      ? { usado: Number(p.tokens_today) || 0, teto: p.tokens_per_day, unidade: 'tokens' } : null;
    const porChamadas = p.calls_per_day != null
      ? { usado: Number(p.calls_today) || 0, teto: p.calls_per_day, unidade: 'chamadas' } : null;
    if (porTokens) porTokens.fracao = fracao(porTokens.usado, porTokens.teto);
    if (porChamadas) porChamadas.fracao = fracao(porChamadas.usado, porChamadas.teto);
    const vale = [porTokens, porChamadas].filter(Boolean)
      .reduce((a, b) => ((b.fracao ?? 0) > (a.fracao ?? 0) ? b : a), porTokens || porChamadas);
    const chamadasHoje = Number(p.calls_today) || 0;
    return {
      id: p.id,
      nome: p.label || p.id,
      modelo: p.model || null,
      usado: vale ? vale.usado : chamadasHoje,
      teto: vale ? vale.teto : null,
      unidade: vale ? vale.unidade : 'chamadas',
      fracao: vale ? vale.fracao : null,
      nivel: nivelDaBarra(vale ? vale.fracao : null),
      treina: Boolean(p.trains_on_data),
      texto: vale
        ? `${numero(vale.usado)} de ${numero(vale.teto)} ${vale.unidade}`
        : `${numero(chamadasHoje)} chamada${chamadasHoje === 1 ? '' : 's'} hoje, sem teto publicado`,
    };
  });
}

// As linhas do YouTube: os envios (a cota que importa), as buscas da
// automação e as outras chamadas (as medições).
// "A", "A e B", "A, B e C".
export function emLista(nomes) {
  const lista = (nomes || []).filter(Boolean);
  if (lista.length <= 1) return lista[0] || '';
  return `${lista.slice(0, -1).join(', ')} e ${lista[lista.length - 1]}`;
}

// A frase das IAs que podem treinar com o que se manda (as do plano gratuito
// do Google e da Mistral, pelo `trains_on_data` da cascata), ou null.
export function fraseDosQueTreinam(linhas) {
  const nomes = (linhas || []).filter((l) => l.treina).map((l) => l.nome);
  if (!nomes.length) return null;
  return `${emLista(nomes)} ${nomes.length > 1 ? 'podem' : 'pode'} usar o que você manda para treinar.`;
}

export function linhasDoYouTube(yt) {
  if (!yt) return [];
  const linha = (id, nome, usado, teto, unidade) => {
    const f = fracao(usado, teto);
    return { id, nome, usado, teto, fracao: f, nivel: nivelDaBarra(f),
      texto: `${numero(usado)} de ${numero(teto)} ${unidade}` };
  };
  return [
    linha('envios', 'envios', yt.uploads_hoje, yt.uploads_por_dia, 'vídeos'),
    linha('buscas', 'buscas da automação', yt.buscas_hoje, yt.buscas_por_dia, 'buscas'),
    linha('unidades', 'medições e playlists', yt.usadas, yt.teto, 'unidades'),
  ];
}

// As imagens e a voz da criação por IA (7.7). `imagens_hoje` é quantas AINDA
// cabem (os neurons que sobram divididos pelo custo de uma imagem).
export function linhasDaMidia(midia) {
  if (!midia) return [];
  const saida = [];
  if (midia.imagens_configuradas) {
    const f = fracao(midia.neurons, midia.neurons_por_dia);
    saida.push({ id: 'imagens', nome: 'imagens (Cloudflare)', fracao: f, nivel: nivelDaBarra(f),
      texto: `cabem mais ${numero(midia.imagens_hoje)} ${Number(midia.imagens_hoje) === 1 ? 'imagem' : 'imagens'} hoje` });
  }
  if (midia.voz_configurada) {
    const f = fracao(midia.vozes_hoje, midia.vozes_por_dia);
    saida.push({ id: 'voz', nome: 'voz (Gemini)', fracao: f, nivel: nivelDaBarra(f),
      texto: midia.vozes_por_dia
        ? `${numero(midia.vozes_hoje)} de ${numero(midia.vozes_por_dia)} narrações`
        : `${numero(midia.vozes_hoje)} ${Number(midia.vozes_hoje) === 1 ? 'narração' : 'narrações'} hoje, sem teto publicado` });
  }
  return saida;
}

// O disco: quanto sobra, quanto os projetos ocupam, e se está abaixo do
// mínimo em que o motor avisa no celular.
export function resumoDoDisco(disco) {
  if (!disco || disco.livre == null) return null;
  const GB = 1024 ** 3;
  const livre = Number(disco.livre);
  const total = Number(disco.total) || null;
  const usado = total ? total - livre : null;
  const pouco = disco.minimo_gb != null && livre / GB < Number(disco.minimo_gb);
  return {
    fracao: total ? fracao(usado, total) : null,
    nivel: pouco ? 'cheio' : nivelDaBarra(total ? fracao(usado, total) : null),
    texto: `${bytes(livre)} livres${total ? ` de ${bytes(total)}` : ''}`,
    projetos: disco.projetos == null ? null : `os projetos ocupam ${bytes(disco.projetos)}`,
    pouco,
    minimo: disco.minimo_gb == null ? null : `${umaCasa(disco.minimo_gb)} GB`,
  };
}
