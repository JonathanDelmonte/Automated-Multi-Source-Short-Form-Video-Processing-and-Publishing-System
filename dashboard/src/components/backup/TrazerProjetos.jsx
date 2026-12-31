import React, { useCallback, useEffect, useState } from 'react';
import { FolderDown, Loader2 } from 'lucide-react';
import { Estado } from './Partes';
import { faltamAqui, fraseDeTrazer } from '../../lib/backup.js';
import { lerProjetosDeLa, trazerProjetos } from '../../lib/backupNoMotor';
import { bytes } from '../../lib/uso.js';

// Os projetos guardados no segundo lugar que não estão neste computador: o disco
// trocado, a pasta apagada, o computador novo.

const DE_INICIO = 8;

export default function TrazerProjetos({ instalacao, trazendo, aoComecar, semNada = null }) {
  const [projetos, setProjetos] = useState(null);
  const [aberta, setAberta] = useState(false);
  const [todos, setTodos] = useState(false);
  const [fora, setFora] = useState(() => new Set());     // os desmarcados
  const [ocupado, setOcupado] = useState(false);
  const [erro, setErro] = useState(null);
  const rodando = Boolean(trazendo?.rodando);

  const carregar = useCallback(async () => {
    const r = await lerProjetosDeLa(instalacao);
    setProjetos(r.ok ? r.data.projetos || [] : []);
  }, [instalacao]);
  // De novo quando a volta termina: o que veio sai da lista.
  useEffect(() => { if (!rodando) carregar(); }, [carregar, rodando]);

  const faltam = faltamAqui(projetos);
  const escolhidos = faltam.projetos.filter((p) => !fora.has(p.id));
  const estado = trazendo?.instalacao === instalacao ? fraseDeTrazer(trazendo) : null;

  const trazer = async () => {
    setOcupado(true);
    setErro(null);
    const r = await trazerProjetos(instalacao, escolhidos.map((p) => p.id));
    setOcupado(false);
    if (r.ok) aoComecar(r.data.trazendo);
    else setErro(r.erro);
  };
  const alternar = (id) => setFora((antes) => {
    const depois = new Set(antes);
    if (!depois.delete(id)) depois.add(id);
    return depois;
  });

  if (projetos === null) return <Loader2 size={14} className="animate-spin text-muted" aria-label="carregando" />;
  if (faltam.projetos.length === 0 && !estado) return semNada && <p className="text-xs text-muted">{semNada}</p>;

  const lista = todos ? faltam.projetos : faltam.projetos.slice(0, DE_INICIO);
  return (
    <div className="space-y-2.5" data-trazer-projetos={instalacao}>
      <Estado estado={estado} id="trazendo" />
      {faltam.projetos.length > 0 && !rodando && (
        <>
          <p className="text-sm text-ink2">{faltam.texto}</p>
          {faltam.aviso && <p className="text-xs text-muted" data-pela-metade>{faltam.aviso}</p>}
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn-ghost px-3 py-1.5 text-xs" onClick={trazer}
                    disabled={ocupado || escolhidos.length === 0} data-trazer>
              {ocupado ? <Loader2 size={13} className="animate-spin" /> : <FolderDown size={13} />}
              {escolhidos.length === faltam.projetos.length
                ? 'trazer de volta' : `trazer ${escolhidos.length} de ${faltam.projetos.length}`}
            </button>
            {faltam.projetos.length > 1 && (
              <button type="button" className="btn-quiet px-3 py-1.5 text-xs" aria-expanded={aberta}
                      onClick={() => setAberta((a) => !a)}>
                {aberta ? 'esconder a lista' : 'escolher quais'}
              </button>
            )}
          </div>
        </>
      )}
      {aberta && !rodando && faltam.projetos.length > 0 && (
        <ul className="divide-y divide-[color:var(--color-rule)] border border-rule rounded-input">
          {lista.map((p) => (
            <li key={p.id}>
              <label className="px-3 py-2 flex items-center gap-2.5 text-[13px] cursor-pointer min-w-0">
                <input type="checkbox" className="accent-[color:var(--color-accent)] w-4 h-4 shrink-0"
                       checked={!fora.has(p.id)} onChange={() => alternar(p.id)} />
                <span className="text-ink2 truncate min-w-0 flex-1">{p.titulo || p.id.slice(0, 8)}</span>
                {p.bytes > 0 && <span className="text-muted text-xs shrink-0">{bytes(p.bytes)}</span>}
                {p.incompleto && <span className="text-muted text-xs shrink-0">incompleto</span>}
              </label>
            </li>
          ))}
          {!todos && faltam.projetos.length > DE_INICIO && (
            <li className="px-3 py-2">
              <button type="button" className="text-xs text-muted hover:text-ink2" onClick={() => setTodos(true)}>
                ver os {faltam.projetos.length}
              </button>
            </li>
          )}
        </ul>
      )}
      {erro && <p className="text-danger text-xs">{erro}</p>}
    </div>
  );
}
