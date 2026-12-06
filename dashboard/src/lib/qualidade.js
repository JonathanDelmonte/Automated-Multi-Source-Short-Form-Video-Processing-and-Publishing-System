// A qualidade dos cortes (etapa 7.2), no painel: o que se escolhe ao criar --
// tirar os silêncios, o estilo da legenda, a IA que escolhe os momentos e os
// emojis -- e o carregamento com número (a porcentagem de cada corte e o tempo
// estimado).
//
// Regras puras, sem React: o teste as roda no `node` e as confere contra o
// motor (tests/test_painel_da_qualidade.py).

// Os estilos prontos de legenda (`template.PRESETS_DE_LEGENDA`), com o nome
// que a tela mostra. O `karaoke_fill` é o padrão do motor
// (`subtitles.AUTO_CAPTION_STYLE`), e por isso é a primeira opção, a que não
// manda nada.
export const ESTILOS_DE_LEGENDA = {
  karaoke_fill: 'karaokê amarelo',
  karaoke_glow: 'karaokê neon',
  karaoke_box: 'karaokê com caixa',
  base_apagada: 'base apagada',
  limpo: 'frase inteira, sem karaokê',
  centro: 'no meio da tela',
};
export const ESTILO_PADRAO = 'karaoke_fill';

// Os números que a tela diz, os mesmos do motor (o teste compara): a pausa
// mais longa que fica (`silencios.PAUSA_MAX_S_PADRAO`) e de quanto em quanto
// tempo cabe um emoji (`emojis.SEGUNDOS_POR_EMOJI`).
export const PAUSA_MAX_S = 0.4;
export const SEGUNDOS_POR_EMOJI = 6;

// O que o motor sabe fazer na qualidade do corte (`/api/config.qualidade`).
// Um motor de antes da 7.2 não manda a marca e IGNORA os campos novos -- o
// vídeo sairia com os silêncios, sem erro nenhum --, então sem ela nada é
// oferecido.
export function opcoesDoMotor(qualidade) {
  const q = qualidade && typeof qualidade === 'object' ? qualidade : {};
  return {
    silencios: q.silencios === true,
    modelo: q.modelo === true,
    estilos: Array.isArray(q.estilos) ? q.estilos.filter((e) => typeof e === 'string') : [],
    progresso: q.progresso === true,
    emojis: q.emojis === true,
  };
}

// As IAs que podem ir na frente da cascata: as que o motor tem prontas agora
// (`/api/config.localLlm.cascade`). Um modelo local (`LLM_BASE_URL`) não passa
// pela cascata, e aí não há o que escolher.
export function modelosParaEscolher(localLlm) {
  const provedores = localLlm?.cascade?.providers;
  if (!Array.isArray(provedores)) return [];
  return provedores
    .filter((p) => p && typeof p.id === 'string' && p.ready)
    .map((p) => ({ id: p.id, nome: p.label || p.id, treina: p.trains_on_data === true }));
}

// O que se escolhe, como fica guardado no navegador (`os_qualidade`). O
// estilo é um valor só para os dois tipos: `estilo:<preset>` ou
// `template:<id>`; vazio é o padrão do motor.
export const CHAVE_DAS_ESCOLHAS = 'os_qualidade';
export const ESCOLHAS_PADRAO = { removerSilencios: false, estilo: '', modelo: 'auto', emojis: false };

export function lerEscolhas(texto) {
  let dados = null;
  try { dados = JSON.parse(texto || 'null'); } catch { dados = null; }
  if (!dados || typeof dados !== 'object') return { ...ESCOLHAS_PADRAO };
  return {
    removerSilencios: dados.removerSilencios === true,
    estilo: typeof dados.estilo === 'string' ? dados.estilo : '',
    modelo: typeof dados.modelo === 'string' && dados.modelo ? dados.modelo : 'auto',
    emojis: dados.emojis === true,
  };
}

export const valorDoEstilo = (preset) => `estilo:${preset}`;
export const valorDoTemplate = (id) => `template:${id}`;

// O que vai no `/api/process`. Só viaja o que este motor oferece e o que
// ainda existe: um template apagado, um estilo que o motor não conhece mais ou
// uma IA que ficou sem chave voltam ao padrão em vez de virar um 400 no envio.
// Nada escolhido, nada enviado -- o pedido fica idêntico ao de antes da 7.2.
export function camposDoPedido(escolhas, opcoes, { modelos = [], templates = [] } = {}) {
  const e = escolhas || ESCOLHAS_PADRAO;
  const o = opcoes || opcoesDoMotor(null);
  const campos = {};
  if (o.silencios && e.removerSilencios) campos.remover_silencios = '1';
  if (o.emojis && e.emojis) campos.emojis = '1';
  const estilo = typeof e.estilo === 'string' ? e.estilo : '';
  if (estilo.startsWith('estilo:')) {
    const preset = estilo.slice('estilo:'.length);
    if (o.estilos.includes(preset) && preset !== ESTILO_PADRAO) campos.estilo_legenda = preset;
  } else if (estilo.startsWith('template:')) {
    const id = estilo.slice('template:'.length);
    if (templates.some((t) => t && t.id === id)) campos.template_id = id;
  }
  if (o.modelo && e.modelo && e.modelo !== 'auto' && modelos.some((m) => m.id === e.modelo)) {
    campos.modelo_ia = e.modelo;
  }
  return campos;
}

// --------------------------------------------------------------------------- //
// O carregamento
// --------------------------------------------------------------------------- //

// As etapas de um corte (`progresso.FASES`), mais o "pronto" do CLIP_READY.
export const FASES_DO_CORTE = {
  corte: 'cortando',
  enquadramento: 'enquadrando',
  silencios: 'tirando os silêncios',
  gancho: 'pondo o gancho',
  legenda: 'pondo a legenda',
  pronto: 'pronto',
};

// "4 min", "1 h 5 min", "menos de 1 min". Arredondado de propósito: é uma
// estimativa, e "3 min 47 s" fingiria uma precisão que ela não tem.
export function duracaoAproximada(segundos) {
  const s = Number(segundos);
  if (!Number.isFinite(s) || s < 60) return 'menos de 1 min';
  const minutos = Math.round(s / 60);
  if (minutos < 60) return `${minutos} min`;
  const h = Math.floor(minutos / 60);
  const m = minutos % 60;
  return m ? `${h} h ${m} min` : `${h} h`;
}

// Uma linha por corte que já começou, na ordem. A porcentagem é só do
// enquadramento -- a parte longa de cada corte, a única medida em quadros --, e
// a tela diz isso no texto ("enquadrando 45%"). As outras etapas aparecem pelo
// nome, sem número inventado.
export function linhasDosCortes(cortes, { serie = false } = {}) {
  if (!Array.isArray(cortes)) return [];
  const nome = serie ? 'parte' : 'corte';
  return cortes
    .filter((c) => c && Number.isFinite(Number(c.corte)))
    .map((c) => {
      const numero = Number(c.corte);
      const fase = c.fase in FASES_DO_CORTE ? c.fase : null;
      const pronto = fase === 'pronto';
      const medindo = fase === 'enquadramento' && Number.isFinite(c.porcentagem);
      const porcentagem = medindo ? Math.max(0, Math.min(100, Math.floor(c.porcentagem))) : null;
      let estado;
      if (pronto) estado = 'pronto';
      else if (medindo) estado = `enquadrando ${porcentagem}%`;
      else estado = fase ? FASES_DO_CORTE[fase] : 'começando';
      return { numero, rotulo: `${nome} ${numero}`, estado, porcentagem, pronto };
    })
    .sort((a, b) => a.numero - b.numero);
}

// O tempo estimado, em frases. `previsao` é o do `/api/status`; sem ela, o
// motivo (`sem_previsao`) diz se falta medir o vídeo ou se este computador
// ainda não tem vídeos medidos que bastem. Passou da conta: a tela diz que
// passou, em vez de um número negativo ou de um "0 min" parado.
export function textoDaPrevisao(previsao, semPrevisao = null) {
  if (previsao && Number.isFinite(Number(previsao.total_s))) {
    const base = Number(previsao.base_jobs) || 0;
    const media = `pela média dos últimos ${base} vídeos deste computador`;
    if (previsao.passou) {
      return {
        principal: 'passou da estimativa',
        detalhe: `A média deste computador dava ${duracaoAproximada(previsao.total_s)} para um vídeo deste tamanho.`,
        passou: true,
      };
    }
    return {
      principal: `faltam cerca de ${duracaoAproximada(previsao.restante_s)}`,
      detalhe: `De ${duracaoAproximada(previsao.total_s)} no total, ${media}.`,
      passou: false,
    };
  }
  if (semPrevisao?.motivo === 'historico') {
    const minimo = Number(semPrevisao.minimo) || 3;
    return {
      principal: null,
      detalhe: `O tempo estimado aparece quando este computador tiver ${minimo} vídeos processados (${Number(semPrevisao.medidos) || 0} até agora).`,
      passou: false,
    };
  }
  return null;
}
