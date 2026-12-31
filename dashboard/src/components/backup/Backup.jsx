import React, { useEffect, useState } from 'react';
import { AlertTriangle, Loader2 } from 'lucide-react';
import Conferencia from './Conferencia';
import CopiasDaqui from './CopiasDaqui';
import SegundoLugar from './SegundoLugar';
import TrazerDeVolta from './TrazerDeVolta';
import TrazerProjetos from './TrazerProjetos';
import VoltarPara from './VoltarPara';
import { useAuth } from '../../contexts/AuthContext';
import { fraseSemVideo, intervaloDaTela, postsSemVideo, voltaQueNaoEntrou } from '../../lib/backup.js';
import { useConferencia, useSegundoLugar } from '../../lib/backupNoMotor';
import { usePainel } from '../../lib/painel';

// Configurações → backup (etapa 7.12). Os canais, a agenda e o que já foi
// postado moram num arquivo só, neste computador: o programa guarda cópias dele
// sozinho, aqui e, se a pessoa escolher, também em outro disco ou na pasta de uma
// nuvem. E é daqui que se volta para uma.
//
// A ordem é a da urgência: a conferência primeiro, porque nada é postado enquanto
// ela espera.

export default function Backup() {
  const { backup, canais } = usePainel();
  const { motor } = useAuth();
  const { tela, situacao, carregar, aplicar } = backup;
  const [revisar, setRevisar] = useState(null);     // { alvo, resumo }
  const [terminou, setTerminou] = useState(false);
  const conferencia = useConferencia(Boolean(tela?.conferencia), Boolean(tela?.trazendo?.rodando));
  const instalacoes = useSegundoLugar(tela);

  useEffect(() => { carregar(); }, [carregar]);
  const intervalo = intervaloDaTela(tela);
  useEffect(() => {
    if (!intervalo) return undefined;
    // Uma aba esquecida não é alguém usando o programa: perguntar daqui seguraria a
    // atualização sozinha do ajudante, e acordaria o HD do backup a cada minuto. Ao
    // voltar para a aba, quem pergunta é o `useBackup`.
    const t = setInterval(() => {
      if (document.visibilityState === 'visible') carregar();
    }, intervalo);
    return () => clearInterval(t);
  }, [intervalo, carregar]);

  if (situacao === 'motor-antigo') {
    return (
      <p className="text-muted text-sm" data-backup="motor-antigo">
        O programa deste computador é de antes do backup. Atualize-o pelo aviso do topo, e ele começa a guardar as
        cópias sozinho.
      </p>
    );
  }
  if (!tela) {
    return situacao === 'erro' ? (
      <p className="text-danger text-sm">
        Não consegui ler o backup.{' '}
        <button type="button" className="underline underline-offset-2" onClick={carregar}>tentar de novo</button>
      </p>
    ) : <Loader2 size={16} className="animate-spin text-muted" aria-label="carregando" />;
  }

  const naoEntrou = voltaQueNaoEntrou(tela);
  const vazio = canais.situacao === 'ok' && canais.canais.length === 0;
  const comecar = (trazendo) => aplicar({ ...tela, trazendo });
  // Os projetos deste computador que só estão no segundo lugar. Enquanto a agenda
  // que voltou precisa deles, o botão de trazer fica na conferência.
  const daqui = instalacoes.find((i) => i.esta && i.projetos > 0);
  const naConferencia = Boolean(daqui && fraseSemVideo(postsSemVideo(conferencia.c)));
  return (
    <div className="space-y-5" data-backup="ok">
      <p className="text-muted text-[13px] leading-snug">
        O programa guarda sozinho, várias vezes por dia, uma cópia dos seus canais, das contas, da agenda, das receitas
        e do que já foi postado. Os vídeos não entram nela.
      </p>

      {tela.conferencia && (
        <Conferencia
          conferencia={conferencia}
          trazer={naConferencia ? (
            <TrazerProjetos instalacao={daqui.id} trazendo={tela.trazendo} aoComecar={comecar}
                            semNada="Os projetos que faltam não estão guardados na pasta do backup." />
          ) : null}
          antes={(nome) => (tela.copias || []).some((c) => c.nome === nome)}
          aoDesfazer={(nome) => setRevisar({ alvo: { origem: 'daqui', nome } })}
          aoTerminar={() => { setTerminou(true); aplicar({ ...tela, conferencia: null }); carregar(); }}
        />
      )}
      {terminou && !tela.conferencia && (
        <p className="text-ok text-sm" data-terminou>Pronto: os posts e a automação voltaram.</p>
      )}
      {naoEntrou && (
        <p className="flex items-start gap-2 text-sm text-ink2 leading-snug" data-nao-entrou>
          <AlertTriangle size={15} className="text-danger shrink-0 mt-0.5" />
          <span>
            {naoEntrou.texto}
            {naoEntrou.detalhe && <span className="block text-xs text-muted">{naoEntrou.detalhe}</span>}
          </span>
        </p>
      )}

      <CopiasDaqui tela={tela} origem={motor?.origem} aplicar={aplicar} aoVoltar={setRevisar} />
      <SegundoLugar tela={tela} aplicar={aplicar} />
      <TrazerDeVolta tela={tela} instalacoes={instalacoes} daqui={naConferencia ? null : daqui} vazio={vazio}
                     aoVoltar={setRevisar} aoComecar={comecar} />

      {revisar && (
        <VoltarPara
          alvo={revisar.alvo}
          resumo={revisar.resumo || null}
          aoFechar={() => setRevisar(null)}
          aoVoltar={(voltando) => { setRevisar(null); aplicar({ ...tela, voltando }); }}
        />
      )}
    </div>
  );
}
