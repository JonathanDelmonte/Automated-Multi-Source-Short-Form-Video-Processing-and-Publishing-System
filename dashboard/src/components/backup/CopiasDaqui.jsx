import React, { useState } from 'react';
import { History, Loader2, Save } from 'lucide-react';
import { Bloco, Estado, ListaDeCopias } from './Partes';
import { DO_BANCO_EXTERNO, ondeFicam, resumoDasCopias } from '../../lib/backup.js';
import { baixarCopia, copiarAgora } from '../../lib/backupNoMotor';

// As cópias que o programa faz sozinho neste computador: a última, o "fazer
// agora" e a lista, de onde se baixa ou se volta para uma.

export default function CopiasDaqui({ tela, origem, aplicar, aoVoltar }) {
  const [aberta, setAberta] = useState(false);
  const [ocupado, setOcupado] = useState(null);   // 'agora', ou o nome que está baixando
  const [erro, setErro] = useState(null);
  const copias = tela.copias || [];
  const onde = ondeFicam(tela, origem);

  const fazer = async () => {
    setOcupado('agora');
    setErro(null);
    const r = await copiarAgora();
    setOcupado(null);
    if (r.ok) aplicar(r.data);
    else setErro(r.erro);
  };
  const baixar = async (nome) => {
    setOcupado(nome);
    setErro(null);
    const r = await baixarCopia(nome);
    setOcupado(null);
    if (!r.ok) setErro(r.erro);
  };

  return (
    <Bloco titulo="neste computador" id="daqui">
      <Estado estado={resumoDasCopias(tela)} id="copias" />
      {tela.banco === 'externo' && <p className="text-warn text-[13px] leading-snug">{DO_BANCO_EXTERNO}</p>}
      <div className="flex flex-wrap gap-2">
        <button type="button" className="btn-ghost px-3 py-1.5 text-xs" onClick={fazer} disabled={Boolean(ocupado)}
                data-copiar-agora>
          {ocupado === 'agora' ? <Loader2 size={13} className="animate-spin" /> : <Save size={13} />}
          {ocupado === 'agora' ? 'fazendo a cópia…' : 'fazer uma cópia agora'}
        </button>
        {copias.length > 0 && (
          <button type="button" className="btn-quiet px-3 py-1.5 text-xs" aria-expanded={aberta}
                  onClick={() => setAberta((a) => !a)} data-ver-copias>
            <History size={13} /> {aberta ? 'esconder a lista' : 'voltar para uma cópia'}
          </button>
        )}
      </div>
      {erro && <p className="text-danger text-xs">{erro}</p>}

      {aberta && (
        <>
          <ListaDeCopias copias={copias} aoBaixar={baixar} baixando={ocupado}
                         aoVoltar={(c) => aoVoltar({ alvo: { origem: 'daqui', nome: c.nome } })} />
          <p className="text-muted text-xs leading-snug">
            {onde && <>Os arquivos ficam em <span className="text-ink2 break-all">{onde}</span>. </>}
            A cópia baixada por aqui vai sem as chaves de IA e sem as conexões das contas, porque a pasta de
            downloads qualquer um abre; a da pasta tem tudo.
          </p>
        </>
      )}
    </Bloco>
  );
}
