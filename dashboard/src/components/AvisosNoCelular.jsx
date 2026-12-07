import React, { useCallback, useEffect, useState } from 'react';
import { Bell, Check, Copy, ExternalLink, Loader2, Lock, Send, Smartphone } from 'lucide-react';
import { apiFetch } from '../lib/api';
import {
  LOJAS, SERVIDOR_PADRAO, comEscolha, fraseDoResultado, fraseDoUltimoErro, fraseDoVigia, linkDoTopico,
  mensagemDoErro, resumoDoEnvio, situacaoDosAvisos, tiposParaMarcar,
} from '../lib/avisos';

// Os avisos no celular (etapa 7.11). O canal é o ntfy: um serviço gratuito de
// notificações, de código aberto, que não pede conta, e-mail nem telefone. O
// programa manda para um TÓPICO (um nome sorteado e longo, que é a única
// senha), e o app do ntfy no celular, assinando o mesmo tópico, mostra.
//
// Quem guarda tudo é o programa deste computador (`/api/avisos`): o token de
// um servidor próprio nunca volta para cá, só se há um.

function Passo({ n, titulo, children }) {
  return (
    <li className="flex gap-3">
      <span className="w-6 h-6 rounded-full bg-paper3 text-ink2 text-xs flex items-center justify-center shrink-0 mt-0.5">
        {n}
      </span>
      <div className="min-w-0 flex-1 space-y-1.5">
        <p className="text-sm text-ink">{titulo}</p>
        {children}
      </div>
    </li>
  );
}

export default function AvisosNoCelular() {
  // undefined: carregando; null: o programa é de antes dos avisos.
  const [tela, setTela] = useState(undefined);
  const [erro, setErro] = useState(null);
  const [ocupado, setOcupado] = useState(false);
  const [teste, setTeste] = useState(null);
  const [copiado, setCopiado] = useState(false);
  const [trocando, setTrocando] = useState(false);
  const [servidor, setServidor] = useState('');
  const [token, setToken] = useState('');

  const carregar = useCallback(async () => {
    try {
      const r = await apiFetch('/api/avisos');
      if (r.status === 404) { setTela(null); return; }
      if (!r.ok) { setErro('Não consegui ler os avisos deste computador.'); return; }
      const data = await r.json();
      setTela(data);
      setServidor(data.config?.padrao ? '' : (data.config?.servidor || ''));
    } catch {
      setErro('Não consegui falar com o programa.');
    }
  }, []);

  useEffect(() => { carregar(); }, [carregar]);

  const pedir = async (caminho, metodo, corpo) => {
    setOcupado(true);
    setErro(null);
    try {
      const r = await apiFetch(caminho, {
        method: metodo,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(corpo || {}),
      });
      const data = await r.json().catch(() => ({}));
      if (!r.ok) {
        setErro(mensagemDoErro(data?.detail?.erro));
        return null;
      }
      setTela(data);
      return data;
    } catch {
      setErro('Não consegui falar com o programa.');
      return null;
    } finally {
      setOcupado(false);
    }
  };

  const criarTopico = async () => {
    setTeste(null);
    await pedir('/api/avisos/sortear', 'POST');
    setTrocando(false);
  };
  const testar = async () => {
    setTeste(null);
    const data = await pedir('/api/avisos/testar', 'POST');
    if (data) setTeste(data.teste);
  };
  const guardar = async (mudancas) => {
    const antes = tela;
    setTela((t) => comEscolha(t, mudancas));
    const data = await pedir('/api/avisos', 'PUT', mudancas);
    // Recusado: a caixa volta ao que o programa tem.
    if (!data) setTela(antes);
    return data;
  };
  const copiar = async (texto) => {
    try {
      await navigator.clipboard.writeText(texto);
      setCopiado(true);
      setTimeout(() => setCopiado(false), 2000);
    } catch { /* o nome está na tela para copiar à mão */ }
  };

  if (tela === undefined) {
    return erro
      ? <p className="text-danger text-sm">{erro}</p>
      : <Loader2 size={16} className="animate-spin text-muted" />;
  }

  const situacao = situacaoDosAvisos(tela);
  if (situacao === 'motor-antigo') {
    return (
      <p className="text-muted text-sm leading-snug">
        Para receber avisos no celular, atualize o programa deste computador. O aviso no topo do site tem o botão.
      </p>
    );
  }

  const explicacao = (
    <p className="text-muted text-[13px] leading-snug">
      O programa avisa no seu celular quando um post sai, falha ou espera você postar, quando um vídeo fica pronto
      ou para, quando uma conta precisa ser conectada de novo, quando o YouTube recusa um vídeo — e quando um post
      não saiu porque este computador estava desligado. Os avisos passam pelo ntfy, um serviço gratuito de
      notificações: não pede conta, nem e-mail, nem número de telefone.
    </p>
  );

  if (situacao === 'sem-topico') {
    return (
      <div className="space-y-3">
        {explicacao}
        <button type="button" className="btn-primary px-4 py-2 text-sm" disabled={ocupado} onClick={criarTopico}>
          {ocupado ? <Loader2 size={15} className="animate-spin" /> : <Bell size={15} />} criar meu tópico
        </button>
        {erro && <p className="text-danger text-xs">{erro}</p>}
      </div>
    );
  }

  const { config } = tela;
  const link = linkDoTopico(config.servidor, config.topico);
  const tipos = tiposParaMarcar(tela);
  const ultimoErro = fraseDoUltimoErro(tela.envio);

  return (
    <div className="space-y-4" data-avisos={situacao}>
      {explicacao}

      <ol className="space-y-3">
        <Passo n={1} titulo="Instale o app ntfy no celular">
          <div className="flex flex-wrap gap-1.5">
            {LOJAS.map((loja) => (
              <a key={loja.url} href={loja.url} target="_blank" rel="noopener noreferrer"
                 className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full border border-rule2 text-xs text-ink2 hover:text-ink">
                <Smartphone size={12} /> {loja.nome}
              </a>
            ))}
          </div>
        </Passo>
        <Passo n={2} titulo="No app, toque em + e assine este tópico">
          <div className="flex flex-wrap items-center gap-2">
            <code className="px-2.5 py-1 rounded-input bg-paper3 text-ink text-sm break-all" data-topico>{config.topico}</code>
            <button type="button" className="btn-quiet px-2.5 py-1 text-xs" onClick={() => copiar(config.topico)}>
              {copiado ? <Check size={13} /> : <Copy size={13} />} {copiado ? 'copiado' : 'copiar'}
            </button>
            {link && (
              <a href={link} target="_blank" rel="noopener noreferrer"
                 className="text-xs text-muted hover:text-ink2 inline-flex items-center gap-1">
                <ExternalLink size={12} /> abrir no navegador
              </a>
            )}
          </div>
          {!config.padrao && (
            <p className="text-muted text-xs leading-snug">
              No app, marque &ldquo;usar outro servidor&rdquo; e ponha <span className="text-ink2">{config.servidor}</span>.
            </p>
          )}
        </Passo>
        <Passo n={3} titulo="Mande um teste para conferir">
          <button type="button" className="btn-ghost px-3 py-1.5 text-xs" disabled={ocupado} onClick={testar}>
            {ocupado ? <Loader2 size={13} className="animate-spin" /> : <Send size={13} />} mandar um teste
          </button>
          {teste && (
            <p className={`text-xs leading-snug ${teste.ok ? 'text-ok' : 'text-danger'}`} data-teste={teste.codigo}>
              {fraseDoResultado(teste.codigo)}
            </p>
          )}
        </Passo>
      </ol>

      <label className="flex items-center gap-2 text-sm text-ink cursor-pointer">
        <input type="checkbox" className="accent-[color:var(--color-accent)] w-4 h-4 shrink-0"
               checked={config.ligado} disabled={ocupado}
               onChange={(e) => guardar({ ligado: e.target.checked })} />
        mandar avisos para o celular
      </label>

      {config.ligado && (
        <fieldset className="space-y-2">
          <legend className="eyebrow mb-1">o que avisar</legend>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-2">
            {tipos.map((t) => (
              <label key={t.id} className="flex gap-2 text-[13px] cursor-pointer min-w-0" data-tipo={t.id}>
                <input type="checkbox" className="mt-0.5 accent-[color:var(--color-accent)] w-4 h-4 shrink-0"
                       checked={t.marcado} disabled={ocupado}
                       onChange={(e) => guardar({ eventos: { [t.id]: e.target.checked } })} />
                <span className="min-w-0">
                  <span className="text-ink2">{t.rotulo}</span>
                  <span className="block text-muted text-[12px] leading-snug">{t.descricao}</span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>
      )}

      {config.ligado && config.eventos?.desligado && (
        <p className="text-muted text-[13px] leading-snug" data-vigia>{fraseDoVigia(tela.vigia)}</p>
      )}

      <p className="text-muted text-xs">
        {resumoDoEnvio(tela.envio)}.
        {ultimoErro && <span className="text-danger"> {ultimoErro}</span>}
      </p>

      <p className="text-muted text-xs leading-snug flex gap-1.5">
        <Lock size={12} className="shrink-0 mt-0.5" />
        <span>
          Quem souber o nome do tópico pode ler os avisos: por isso ele é sorteado e longo, e não deve ir para
          outras pessoas. Os avisos dizem o título do corte e o @ da conta — nunca o vídeo, uma senha ou uma
          pasta deste computador.
        </span>
      </p>

      <details className="text-[13px]">
        <summary className="cursor-pointer text-muted hover:text-ink2">avançado: outro tópico, servidor próprio</summary>
        <div className="space-y-3 pt-3">
          {trocando ? (
            <p className="text-xs text-ink2 flex flex-wrap items-center gap-2">
              O celular para de receber até assinar o tópico novo.
              <button type="button" className="text-danger" disabled={ocupado} onClick={criarTopico}>trocar mesmo</button>
              <button type="button" className="text-muted" onClick={() => setTrocando(false)}>não</button>
            </p>
          ) : (
            <button type="button" className="btn-quiet px-2.5 py-1 text-xs" onClick={() => setTrocando(true)}>
              sortear outro tópico
            </button>
          )}
          <div className="space-y-1.5">
            <label className="block text-xs text-muted" htmlFor="avisos-servidor">
              servidor (em branco: {SERVIDOR_PADRAO})
            </label>
            <div className="flex flex-wrap gap-2">
              <input id="avisos-servidor" className="input-field text-sm py-1.5 flex-1 min-w-[12rem]"
                     placeholder={SERVIDOR_PADRAO} value={servidor} onChange={(e) => setServidor(e.target.value)} />
              <button type="button" className="btn-ghost px-3 py-1.5 text-xs" disabled={ocupado}
                      onClick={() => guardar({ servidor: servidor.trim() })}>
                salvar
              </button>
            </div>
          </div>
          <div className="space-y-1.5">
            <label className="block text-xs text-muted" htmlFor="avisos-token">
              token de acesso (só servidor próprio com senha)
              {config.token?.tem && <> — salvo{config.token.final ? `, termina em ${config.token.final}` : ''}</>}
            </label>
            <div className="flex flex-wrap gap-2">
              <input id="avisos-token" type="password" autoComplete="off"
                     className="input-field text-sm py-1.5 flex-1 min-w-[12rem]"
                     value={token} onChange={(e) => setToken(e.target.value)} />
              <button type="button" className="btn-ghost px-3 py-1.5 text-xs" disabled={ocupado || !token.trim()}
                      onClick={async () => { if (await guardar({ token: token.trim() })) setToken(''); }}>
                salvar
              </button>
              {config.token?.tem && (
                <button type="button" className="btn-quiet px-3 py-1.5 text-xs" disabled={ocupado}
                        onClick={() => guardar({ token: '' })}>
                  tirar o token
                </button>
              )}
            </div>
          </div>
        </div>
      </details>

      {erro && <p className="text-danger text-xs">{erro}</p>}
    </div>
  );
}
