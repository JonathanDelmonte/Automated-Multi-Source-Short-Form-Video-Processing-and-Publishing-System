import React, { useCallback, useEffect, useState } from 'react';
import { Cloud, FolderOpen, HardDrive, Loader2, Network, Usb } from 'lucide-react';
import { Bloco, Estado } from './Partes';
import {
  OPCOES, avisoDoEspaco, avisoDoMesmoDisco, estadoDoEspelho, estadoDoLugar, sugestoes, tamanhoDaOpcao,
} from '../../lib/backup.js';
import { lerLugares, mudarSegundoLugar } from '../../lib/backupNoMotor';

// Para onde mais as cópias vão: a pasta de uma nuvem ou outro disco. É o que
// salva do computador que morre, e não só do canal apagado sem querer.
//
// Sem o Docker, a pasta se escolhe aqui mesmo: o programa vê os discos do
// Windows e sugere. No Docker ele só enxerga o que o Windows montou, e quem
// monta é o `atalhos\backup.bat`.

const ICONE = { nuvem: Cloud, externo: Usb, rede: Network, disco: HardDrive };

function PeloAtalho({ trocar }) {
  return (
    <p className="text-[13px] text-ink2 leading-snug" data-pelo-atalho>
      {trocar ? 'Para trocar de pasta ou parar de usar esta, ' : 'Para escolher a pasta, '}
      abra a pasta do projeto, entre em <code className="text-ink">atalhos</code> e dê dois cliques em{' '}
      <code className="text-ink">backup.bat</code>. {!trocar && 'Ele abre a janela de escolher pasta e reinicia o programa '
        + 'com ela. Se você usa OneDrive, Google Drive ou Dropbox, escolha a pasta dele.'}
    </p>
  );
}

function EscolherPasta({ lugares, ocupado, aoEscolher, aoFechar }) {
  const [pasta, setPasta] = useState('');
  return (
    <div className="space-y-3" data-escolher-pasta>
      {lugares === null ? (
        <p className="flex items-center gap-2 text-xs text-muted">
          <Loader2 size={13} className="animate-spin" /> procurando as nuvens e os discos deste computador…
        </p>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
          {sugestoes(lugares).map((l) => {
            const Icone = ICONE[l.tipo] || HardDrive;
            return (
              <button key={l.pasta} type="button" disabled={ocupado} onClick={() => aoEscolher(l.pasta)}
                      className="text-left rounded-input border border-rule2 hover:border-[color:var(--color-accent)] px-3 py-2.5 flex items-start gap-2.5 min-w-0 transition-colors disabled:opacity-50">
                <Icone size={16} className="text-muted shrink-0 mt-0.5" />
                <span className="min-w-0">
                  <span className="block text-sm text-ink">{l.nome}</span>
                  <span className="block text-xs text-muted">{l.detalhe}</span>
                  <span className="block text-[11px] text-muted break-all">{l.pasta}</span>
                </span>
              </button>
            );
          })}
        </div>
      )}
      <form className="flex flex-wrap gap-2"
            onSubmit={(e) => { e.preventDefault(); aoEscolher(pasta); }}>
        <input className="input-field text-sm py-1.5 flex-1 min-w-[12rem]" value={pasta}
               onChange={(e) => setPasta(e.target.value)} placeholder="ou escreva a pasta: D:\Backup"
               aria-label="caminho da pasta" spellCheck={false} />
        <button type="submit" className="btn-ghost px-3 py-1.5 text-xs" disabled={ocupado || !pasta.trim()}>
          {ocupado && <Loader2 size={13} className="animate-spin" />} usar esta pasta
        </button>
        {aoFechar && (
          <button type="button" className="btn-quiet px-3 py-1.5 text-xs" onClick={aoFechar}>cancelar</button>
        )}
      </form>
    </div>
  );
}

export default function SegundoLugar({ tela, aplicar }) {
  const lugar = tela.lugar || {};
  const tem = lugar.situacao !== 'sem_lugar';
  const [escolhendo, setEscolhendo] = useState(false);
  const [parando, setParando] = useState(false);
  const [ocupado, setOcupado] = useState(false);
  const [erro, setErro] = useState(null);
  // null: ainda perguntando ao programa. Medir os projetos leva alguns segundos.
  const [lugares, setLugares] = useState(null);
  const [medido, setMedido] = useState(null);

  const procurar = useCallback(async () => {
    const r = await lerLugares();
    setLugares(r.ok ? r.data.lugares || [] : []);
    if (r.ok) setMedido(r.data.espelho || null);
  }, []);
  // Só quando faz falta: com a pasta escolhida (o tamanho ao lado de cada
  // opção) ou na hora de escolher uma.
  useEffect(() => { if (tem || escolhendo) procurar(); }, [tem, escolhendo, procurar]);

  const mudar = async (mudancas) => {
    setOcupado(true);
    setErro(null);
    const r = await mudarSegundoLugar(mudancas);
    setOcupado(false);
    if (!r.ok) { setErro(r.erro); return false; }
    aplicar(r.data);
    return true;
  };
  const escolher = async (pasta) => {
    if (await mudar({ pasta })) setEscolhendo(false);
  };
  const marcar = async (id, valor) => {
    // A caixa muda na hora, e volta se o programa recusar.
    const antes = tela;
    aplicar({ ...tela, lugar: { ...lugar, opcoes: { ...lugar.opcoes, [id]: valor } } });
    if (!await mudar({ [id]: valor })) aplicar(antes);
  };

  return (
    <Bloco titulo="em outro lugar" id="fora">
      {tem && (
        <p className="flex items-start gap-2 text-sm min-w-0">
          <FolderOpen size={15} className="text-muted shrink-0 mt-0.5" />
          <span className="text-ink break-all" data-pasta>{lugar.mostrar}</span>
        </p>
      )}
      <Estado estado={estadoDoLugar(lugar)} id="lugar" />
      <Estado estado={estadoDoEspelho(lugar)} id="espelho" />
      {avisoDoMesmoDisco(lugar) && <p className="text-warn text-xs leading-snug">{avisoDoMesmoDisco(lugar)}</p>}

      {tem && (
        <fieldset className="space-y-2">
          <legend className="text-xs text-muted mb-1.5">Além das cópias, mandar também:</legend>
          {OPCOES.map((o) => {
            const travada = ocupado || (o.precisa && !lugar.opcoes?.[o.precisa]);
            const tamanho = tamanhoDaOpcao(o.id, medido);
            return (
              <label key={o.id} data-opcao={o.id}
                     className={`flex gap-2 text-[13px] min-w-0 ${travada ? 'opacity-60' : 'cursor-pointer'}`}>
                <input type="checkbox" className="mt-0.5 accent-[color:var(--color-accent)] w-4 h-4 shrink-0"
                       checked={Boolean(lugar.opcoes?.[o.id])} disabled={travada}
                       onChange={(e) => marcar(o.id, e.target.checked)} />
                <span className="min-w-0">
                  <span className="text-ink2">{o.rotulo}</span>
                  {tamanho && <span className="text-muted"> · {tamanho}</span>}
                  <span className="block text-muted text-[12px] leading-snug">{o.descricao}</span>
                </span>
              </label>
            );
          })}
          {avisoDoEspaco(lugar, medido) && (
            <p className="text-muted text-xs leading-snug">{avisoDoEspaco(lugar, medido)}</p>
          )}
          <p className="text-muted text-xs leading-snug">Desmarcar os vídeos para de mandar os novos; os que já foram continuam lá.</p>
        </fieldset>
      )}

      {lugar.atalho ? <PeloAtalho trocar={tem} /> : (
        <>
          {escolhendo ? (
            <EscolherPasta lugares={lugares} ocupado={ocupado} aoEscolher={escolher}
                           aoFechar={() => { setEscolhendo(false); setErro(null); }} />
          ) : (
            <div className="flex flex-wrap items-center gap-2">
              <button type="button" className={`${tem ? 'btn-quiet' : 'btn-ghost'} px-3 py-1.5 text-xs`}
                      onClick={() => setEscolhendo(true)}>
                {tem ? 'trocar de pasta' : <><FolderOpen size={13} /> escolher uma pasta</>}
              </button>
              {tem && !parando && (
                <button type="button" className="btn-quiet px-3 py-1.5 text-xs" onClick={() => setParando(true)}>
                  parar de usar
                </button>
              )}
              {parando && (
                <span className="text-xs text-ink2 flex flex-wrap items-center gap-2">
                  O que já está lá continua lá.
                  <button type="button" className="text-danger" disabled={ocupado}
                          onClick={async () => { if (await mudar({ pasta: null })) setParando(false); }}>
                    parar mesmo
                  </button>
                  <button type="button" className="text-muted" onClick={() => setParando(false)}>não</button>
                </span>
              )}
            </div>
          )}
        </>
      )}
      {erro && <p className="text-danger text-xs" data-erro-da-pasta>{erro}</p>}
    </Bloco>
  );
}
