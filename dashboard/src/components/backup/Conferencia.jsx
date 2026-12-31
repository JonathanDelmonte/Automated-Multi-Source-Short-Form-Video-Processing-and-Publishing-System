import React, { useState } from 'react';
import { ExternalLink, Loader2, PauseCircle, Play } from 'lucide-react';
import IconePlataforma from '../ui/IconePlataforma';
import {
  avisosDaConferencia, fraseDaAgenda, fraseDaConferencia, fraseDasLevadas, fraseDoQueFalta, fraseSemVideo, horaDoPost,
  postsSemVideo,
} from '../../lib/backup.js';
import { responderConferencia } from '../../lib/backupNoMotor';
import { PLATAFORMAS } from '../../lib/plataformas';
import { hrefDe } from '../../lib/rota';

// Depois que uma cópia volta (etapa 7.12). O programa anota sozinho o que já
// tinha saído; o que ele não tem como saber são os posts daquela agenda cuja
// hora passou: talvez tenham ido ao ar, talvez não. Postar de novo o mesmo corte
// é o pior desfecho, então quem responde é a pessoa, e até lá nada sai.
//
// As respostas ficam na tela até o "terminar": um clique errado se conserta.

const RESPOSTAS = [
  { id: 'sairam', rotulo: 'já saiu' },
  { id: 'nao_sairam', rotulo: 'não saiu' },
  { id: 'tirar', rotulo: 'tirar da agenda' },
];
const TIRAR = RESPOSTAS.slice(2);

function Post({ post, aviso = null, children }) {
  const plataforma = PLATAFORMAS[post.plataforma]?.nome || post.plataforma;
  return (
    <li className="px-3 py-2.5 flex flex-wrap items-center gap-x-3 gap-y-2" data-post={post.id}>
      <span className="flex items-start gap-2 min-w-0 flex-1 basis-56">
        <span className="shrink-0 mt-0.5"><IconePlataforma platform={post.plataforma} size={15} title={plataforma} /></span>
        <span className="min-w-0 leading-snug">
          <span className="block text-[13px] text-ink break-words">
            {post.titulo || 'corte sem título'} <span className="text-muted">· corte {post.corte + 1}</span>
          </span>
          <span className="block text-xs text-muted">
            {post.handle} · marcado para {horaDoPost(post.quando)}
            {post.job_id && post.tem_video && (
              <>
                {' · '}
                <a href={hrefDe(`/projetos/${post.job_id}`)} target="_blank" rel="noopener noreferrer"
                   className="inline-flex items-center gap-0.5 underline underline-offset-2 hover:text-ink2">
                  ver <ExternalLink size={10} />
                </a>
              </>
            )}
          </span>
          {aviso && <span className="block text-xs text-warn">{aviso}</span>}
        </span>
      </span>
      {children}
    </li>
  );
}

function Escolha({ valor, aoMudar, opcoes, rotulo }) {
  return (
    <span className="inline-flex rounded-full border border-rule2 overflow-hidden shrink-0" role="radiogroup" aria-label={rotulo}>
      {opcoes.map((o) => (
        <button key={o.id} type="button" role="radio" aria-checked={valor === o.id} data-resposta={o.id}
                onClick={() => aoMudar(valor === o.id ? null : o.id)}
                className={`px-2.5 py-1 text-xs whitespace-nowrap transition-colors ${
                  valor === o.id ? 'bg-brass text-brassink' : 'text-muted hover:text-ink2'}`}>
          {o.rotulo}
        </button>
      ))}
    </span>
  );
}

// Os posts que ainda vão sair e estão sem o vídeo. No computador novo são todos os
// da agenda, então a lista vem fechada: o que resolve é trazer os projetos.
function SemVideo({ posts, saindo, respostas, responder, todos }) {
  const [aberta, setAberta] = useState(false);
  return (
    <>
      <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted">
        <button type="button" className="underline underline-offset-2 hover:text-ink2" aria-expanded={aberta}
                onClick={() => setAberta((a) => !a)} data-ver-sem-video>
          {aberta ? 'esconder a lista' : `ver ${posts.length === 1 ? 'qual é' : `os ${posts.length}`}`}
        </button>
        <button type="button" className="underline underline-offset-2 hover:text-ink2" data-tirar-todos
                onClick={() => todos(posts, saindo === posts.length ? null : 'tirar')}>
          {saindo === posts.length ? 'deixar na agenda' : `tirar ${posts.length === 1 ? 'da agenda' : 'todos da agenda'}`}
        </button>
        {saindo > 0 && (
          <span className="text-warn" data-saindo>
            {saindo === 1 ? 'Um sai' : `${saindo} saem`} da agenda quando você terminar.
          </span>
        )}
      </p>
      {aberta && (
        <ul className="divide-y divide-[color:var(--color-rule)] border border-rule rounded-input">
          {posts.map((p) => (
            <Post key={p.id} post={p}>
              <Escolha valor={respostas[p.id] || null} opcoes={TIRAR} rotulo={`o post de ${p.handle}`}
                       aoMudar={(v) => responder(p.id, v)} />
            </Post>
          ))}
        </ul>
      )}
    </>
  );
}

// `conferencia` é o `useConferencia`. `trazer`: o bloco que traz os projetos do
// segundo lugar, quando ele os guarda. `antes(nome)`: a cópia do que havia antes
// ainda está na lista?
export default function Conferencia({ conferencia, trazer = null, aoTerminar, antes, aoDesfazer }) {
  const { c, carregar } = conferencia;
  const [respostas, setRespostas] = useState({});
  const [ocupado, setOcupado] = useState(false);
  const [recusa, setRecusa] = useState(null);

  if (!c) {
    if (c === null) return null;
    return conferencia.erro ? (
      <p className="text-danger text-sm">
        {conferencia.erro}{' '}
        <button type="button" className="underline underline-offset-2" onClick={carregar}>tentar de novo</button>
      </p>
    ) : <Loader2 size={16} className="animate-spin text-muted" aria-label="carregando" />;
  }

  const responder = (id, valor) => setRespostas((r) => ({ ...r, [id]: valor }));
  const todos = (posts, valor) => setRespostas((r) => ({ ...r, ...Object.fromEntries(posts.map((p) => [p.id, valor])) }));
  const semVideo = postsSemVideo(c);
  const frase = fraseSemVideo(semVideo, { temLa: Boolean(trazer) });
  const faltam = c.pendentes.filter((p) => !respostas[p.id]).length;
  const saindo = semVideo.daAgenda.filter((p) => respostas[p.id] === 'tirar').length;

  const terminar = async () => {
    // Só vale a resposta de quem está na tela: os projetos que vieram tiram os posts
    // deles da lista, e um "tirar" de antes disso valeria escondido.
    const naTela = [...c.pendentes, ...semVideo.daAgenda];
    const com = (valor) => naTela.filter((p) => respostas[p.id] === valor).map((p) => p.id);
    setOcupado(true);
    setRecusa(null);
    const r = await responderConferencia({
      sairam: com('sairam'), nao_sairam: com('nao_sairam'), tirar: com('tirar'), terminar: true,
    });
    setOcupado(false);
    if (r.ok) { aoTerminar(); return; }
    setRecusa(r.erro);
    // Outra tela pode ter mexido na agenda: a lista de agora é a que vale.
    if (r.status === 409) carregar();
  };

  return (
    <div className="rounded-card border border-[color:var(--color-warn)] p-4 space-y-4" data-conferencia>
      <div className="flex items-start gap-2.5">
        <PauseCircle size={18} className="text-warn shrink-0 mt-0.5" />
        <div className="min-w-0 space-y-1.5">
          <p className="text-sm text-ink leading-snug">{fraseDaConferencia(c)}</p>
          {fraseDasLevadas(c.levadas) && <p className="text-[13px] text-muted leading-snug">{fraseDasLevadas(c.levadas)}</p>}
          {avisosDaConferencia(c).map((texto) => (
            <p key={texto} className="text-[13px] text-warn leading-snug" data-aviso-da-lista>{texto}</p>
          ))}
        </div>
      </div>

      {c.pendentes.length > 0 && (
        <div className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm text-ink2">A hora destes posts já passou. Eles foram ao ar?</p>
            {c.pendentes.length > 1 && (
              <span className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
                todos:
                {RESPOSTAS.map((o) => (
                  <button key={o.id} type="button" className="underline underline-offset-2 hover:text-ink2"
                          onClick={() => todos(c.pendentes, o.id)}>{o.rotulo}</button>
                ))}
              </span>
            )}
          </div>
          <ul className="divide-y divide-[color:var(--color-rule)] border border-rule rounded-input">
            {c.pendentes.map((p) => (
              <Post key={p.id} post={p}
                    aviso={!p.tem_video && respostas[p.id] === 'nao_sairam' ? 'O vídeo não está neste computador.' : null}>
                <Escolha valor={respostas[p.id] || null} opcoes={RESPOSTAS} rotulo={`o post de ${p.handle}`}
                         aoMudar={(v) => responder(p.id, v)} />
              </Post>
            ))}
          </ul>
          <p className="text-xs text-muted leading-snug">
            “Não saiu” devolve o post para a agenda: ele sai nos próximos horários da conta, um de cada vez.
          </p>
        </div>
      )}

      {frase && (
        <div className="space-y-2.5" data-sem-video>
          <p className="text-sm text-ink2 leading-snug">{frase}</p>
          {trazer}
          {semVideo.daAgenda.length > 0 && (
            <SemVideo posts={semVideo.daAgenda} saindo={saindo} respostas={respostas} responder={responder}
                      todos={todos} />
          )}
        </div>
      )}

      {c.projetos_de_depois.length > 0 && (
        <p className="text-[13px] text-muted leading-snug">
          {c.projetos_de_depois.length === 1 ? 'Este projeto é' : 'Estes projetos são'} de depois da cópia, e a agenda
          {c.projetos_de_depois.length === 1 ? ' dele' : ' deles'} não voltou:{' '}
          {c.projetos_de_depois.map((p, i) => (
            <React.Fragment key={p.id}>
              {i > 0 && ', '}
              <a href={hrefDe(`/projetos/${p.id}`)} target="_blank" rel="noopener noreferrer"
                 className="text-ink2 underline underline-offset-2">{p.titulo || p.id.slice(0, 8)}</a>
            </React.Fragment>
          ))}. Agende de novo o que ainda não foi postado.
        </p>
      )}

      <p className="text-[13px] text-muted leading-snug">{fraseDaAgenda(c.agenda, { saindo })}</p>

      {recusa && <p className="text-danger text-sm">{recusa}</p>}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <button type="button" className="btn-primary px-4 py-2 text-sm" onClick={terminar}
                disabled={ocupado || faltam > 0} data-terminar>
          {ocupado ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />} terminar e voltar a postar
        </button>
        {faltam > 0 && <span className="text-xs text-warn">{fraseDoQueFalta(faltam)}</span>}
        {c.antes && antes(c.antes) && (
          <button type="button" className="text-xs text-muted underline underline-offset-2 hover:text-ink2"
                  onClick={() => aoDesfazer(c.antes)}>
            desfazer: voltar ao que havia antes
          </button>
        )}
      </div>
    </div>
  );
}
