import React, { useRef, useState } from 'react';
import { FileArchive, Loader2 } from 'lucide-react';
import { Bloco, ListaDeCopias } from './Partes';
import TrazerProjetos from './TrazerProjetos';
import { paraVoltar, quandoDaCopia } from '../../lib/backup.js';
import { enviarCopia } from '../../lib/backupNoMotor';

// O que dá para trazer de fora deste computador: os projetos que sumiram daqui,
// as cópias de outra instalação que estão na pasta escolhida (a de antes de
// formatar, a do computador antigo) e o arquivo .zip de uma cópia.

// Os rótulos dos botões, em português: "12 cópias".
const contar = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;

function Instalacao({ grupo, tela, destaque, aoVoltar, aoComecar }) {
  const [aberta, setAberta] = useState(null);     // 'copias' | 'projetos'
  const { copias } = grupo;
  const projetos = grupo.daqui ? 0 : grupo.projetos;     // os daqui têm o lugar deles
  const abrir = (qual) => setAberta((a) => (a === qual ? null : qual));
  const voltarPara = (c) => aoVoltar({ alvo: { origem: 'fora', instalacao: grupo.id, nome: c.nome } });
  const partes = [
    copias.length > 0 && `${contar(copias.length, 'cópia', 'cópias')}, a última de ${quandoDaCopia(copias[0])}`,
    projetos > 0 && contar(projetos, 'projeto', 'projetos'),
  ].filter(Boolean);
  return (
    <div className={`rounded-input border px-3 py-2.5 space-y-2.5 ${
      destaque ? 'border-[color:var(--color-accent)]' : 'border-rule'}`} data-instalacao={grupo.id}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-ink2 leading-snug min-w-0">
          {grupo.daqui ? 'Cópias deste computador que só estão lá'
            : <span className="first-letter:uppercase inline-block">{grupo.nome}</span>}
          <span className="block text-xs text-muted">{partes.join(' · ')}</span>
        </p>
        <span className="flex flex-wrap items-center gap-1.5">
          {copias.length > 0 && (
            <button type="button" className={`${destaque ? 'btn-primary' : 'btn-ghost'} px-2.5 py-1 text-xs`}
                    onClick={() => voltarPara(copias[0])}>
              voltar para a última
            </button>
          )}
          {copias.length > 1 && (
            <button type="button" className="btn-quiet px-2.5 py-1 text-xs" aria-expanded={aberta === 'copias'}
                    onClick={() => abrir('copias')}>
              todas
            </button>
          )}
          {projetos > 0 && (
            <button type="button" className="btn-quiet px-2.5 py-1 text-xs" aria-expanded={aberta === 'projetos'}
                    onClick={() => abrir('projetos')}>
              projetos
            </button>
          )}
        </span>
      </div>
      {aberta === 'copias' && <ListaDeCopias copias={copias} aoVoltar={voltarPara} />}
      {aberta === 'projetos' && (
        <TrazerProjetos instalacao={grupo.id} trazendo={tela.trazendo} aoComecar={aoComecar}
                        semNada="Os projetos dela já estão todos neste computador." />
      )}
    </div>
  );
}

// `daqui`: a instalação deste computador, quando há projetos dela para trazer.
export default function TrazerDeVolta({ tela, instalacoes, daqui, vazio = false, aoVoltar, aoComecar }) {
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState(null);
  const arquivo = useRef(null);

  const enviar = async (e) => {
    const escolhido = e.target.files?.[0];
    e.target.value = '';                      // o mesmo arquivo pode ser escolhido de novo
    if (!escolhido) return;
    setEnviando(true);
    setErro(null);
    const r = await enviarCopia(escolhido);
    setEnviando(false);
    if (!r.ok) { setErro(r.erro); return; }
    const { nome, ...resumo } = r.data;
    aoVoltar({ alvo: { origem: 'recebida', nome }, resumo });
  };

  const grupos = paraVoltar(instalacoes, tela.copias);
  const deFora = grupos.some((g) => !g.daqui);
  return (
    <Bloco titulo="trazer de volta" id="trazer">
      {daqui && <TrazerProjetos instalacao={daqui.id} trazendo={tela.trazendo} aoComecar={aoComecar} />}
      {deFora && (
        <p className="text-[13px] text-muted leading-snug" data-de-outra-instalacao>
          {vazio
            ? 'A pasta escolhida tem cópias de outra instalação do Virtu Clips. Se é a sua, de antes, volte para a última.'
            : 'A pasta escolhida tem cópias de outra instalação do Virtu Clips: a de antes de formatar, ou a de outro computador.'}
        </p>
      )}
      {grupos.map((g) => (
        <Instalacao key={g.id} grupo={g} tela={tela} destaque={vazio && !g.daqui} aoVoltar={aoVoltar} aoComecar={aoComecar} />
      ))}
      <div className="space-y-1.5">
        <input ref={arquivo} type="file" accept=".zip,application/zip" className="hidden" onChange={enviar}
               aria-label="arquivo de uma cópia" data-arquivo-da-copia />
        <button type="button" className="btn-quiet px-3 py-1.5 text-xs" disabled={enviando}
                onClick={() => arquivo.current?.click()} data-tenho-o-arquivo>
          {enviando ? <Loader2 size={13} className="animate-spin" /> : <FileArchive size={13} />}
          {enviando ? 'conferindo o arquivo…' : 'tenho o arquivo de uma cópia'}
        </button>
        <p className="text-muted text-xs leading-snug">
          O .zip que você baixou ou guardou, deste computador ou de outro. Antes de mudar qualquer coisa, a tela mostra o
          que há nele.
        </p>
      </div>
      {erro && <p className="text-danger text-xs" data-erro-do-arquivo>{erro}</p>}
    </Bloco>
  );
}
