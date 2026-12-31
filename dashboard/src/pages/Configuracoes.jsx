import React, { useEffect } from 'react';
import { AppWindow, Bell, Bot, DatabaseBackup, Gauge, Info, KeyRound, Shield, Timer, Users } from 'lucide-react';
import AvisosNoCelular from '../components/AvisosNoCelular';
import Backup from '../components/backup/Backup';
import CadastroDoAplicativo from '../components/CadastroDoAplicativo';
import ChavesDeIA from '../components/ChavesDeIA';
import McpConnectCard from '../components/McpConnectCard';
import OndeVaiOTempo from '../components/OndeVaiOTempo';
import PublicacoesTab from '../components/PublicacoesTab';
import UsoELimites from '../components/UsoELimites';
import Versoes from '../components/Versoes';
import Pagina, { CabecalhoDaPagina, Secao } from '../components/ui/Pagina';
import { usePainel } from '../lib/painel';
import { hrefDe } from '../lib/rota';

// Configurações (etapa 7.1). Cada parte tem endereço (`#/configuracoes/contas`)
// e os atalhos no topo levam até ela: é o que deixa o resto do painel mandar a
// pessoa direto ao lugar certo ("colocar a chave", "conectar um agente").
//
// As contas vieram da antiga aba Publicação, e "onde vai o tempo" também -- ele
// morava lá "porque é onde o autor já olha", e o autor não entendeu o que os
// números queriam dizer (26-set-2026): aqui eles ganharam uma legenda.

const PARTES = [
  { id: 'chaves', rotulo: 'chaves de IA', icone: KeyRound },
  { id: 'aplicativos', rotulo: 'aplicativos', icone: AppWindow },
  { id: 'contas', rotulo: 'contas', icone: Users },
  { id: 'avisos', rotulo: 'avisos no celular', icone: Bell },
  { id: 'backup', rotulo: 'backup', icone: DatabaseBackup },
  { id: 'uso', rotulo: 'uso e limites', icone: Gauge },
  { id: 'desempenho', rotulo: 'desempenho', icone: Timer },
  { id: 'agente', rotulo: 'agente de IA', icone: Bot },
  { id: 'versoes', rotulo: 'versões', icone: Info },
];

// Quem chega por um link vê a parte certa mesmo com as de cima ainda carregando:
// elas crescem depois, e a página acompanha por uns segundos -- ou até a pessoa
// mexer na rolagem, que aí é dela.
const ACOMPANHAR_MS = 8000;
const GESTOS = ['wheel', 'touchstart', 'pointerdown', 'keydown'];

function acompanhar(alvo) {
  const ir = (behavior) => alvo.scrollIntoView({ behavior, block: 'start' });
  ir('smooth');
  let primeira = true;                 // a de quando o observador começa a olhar
  const observador = new ResizeObserver(() => {
    if (!primeira) ir('auto');
    primeira = false;
  });
  observador.observe(alvo.parentElement);
  let prazo = null;
  const parar = () => {
    clearTimeout(prazo);
    observador.disconnect();
    GESTOS.forEach((g) => window.removeEventListener(g, parar));
  };
  prazo = setTimeout(parar, ACOMPANHAR_MS);
  GESTOS.forEach((g) => window.addEventListener(g, parar, { passive: true }));
  return parar;
}

export default function Configuracoes({ parte = null }) {
  const { apiKey, setApiKey, backup } = usePainel();
  // A cópia tem tudo de todas as contas da instalação: só o dono a vê.
  const partes = backup.situacao === 'sem-acesso' ? PARTES.filter((p) => p.id !== 'backup') : PARTES;

  // Chegar por `#/configuracoes/contas` leva até a parte; sem ela, o topo.
  useEffect(() => {
    const alvo = parte && document.getElementById(parte);
    return alvo ? acompanhar(alvo) : undefined;
  }, [parte]);

  return (
    <Pagina largura="estreita">
      <CabecalhoDaPagina rotulo="configurações" titulo="Configurações">
        <p className="flex items-center gap-2 text-xs text-muted mt-2">
          <Shield size={12} className="text-ok shrink-0" /> As chaves ficam no programa deste computador, não no site.
        </p>
      </CabecalhoDaPagina>

      <nav aria-label="partes das configurações" className="flex flex-wrap gap-1.5">
        {partes.map(({ id, rotulo, icone: Icone }) => (
          <a
            key={id}
            href={hrefDe(`/configuracoes/${id}`)}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full border text-xs transition-colors ${
              parte === id ? 'border-[color:var(--color-accent)] text-ink bg-paper3' : 'border-rule2 text-muted hover:text-ink2'}`}
          >
            {Icone && <Icone size={13} />} {rotulo}
          </a>
        ))}
      </nav>

      {/* As chaves primeiro: sem elas nada processa. */}
      <div id="chaves" className="scroll-mt-4">
        <ChavesDeIA chaveDoNavegador={apiKey} esquecerChaveDoNavegador={() => setApiKey('')} />
      </div>

      {/* O cadastro do aplicativo (7.3): cada pessoa usa o dela, e é ele que
          deixa o "conectar" de cada conta funcionar sem terminal. */}
      <Secao id="aplicativos" titulo="aplicativos: para as contas publicarem sozinhas" icone={AppWindow}>
        <CadastroDoAplicativo />
      </Secao>

      <div id="contas" className="scroll-mt-4 space-y-2">
        <p className="text-muted text-[13px] leading-snug">
          Todas as contas de plataforma, de todos os canais. Para ligar uma conta a um canal, use os
          ajustes do canal.
        </p>
        <PublicacoesTab secoes={['contas']} />
      </div>

      {/* Os avisos no celular (7.11): o post que saiu, o que falhou, a conta que
          precisa ser conectada de novo -- e o post perdido com o computador
          desligado. */}
      <Secao id="avisos" titulo="avisos no celular" icone={Bell}>
        <AvisosNoCelular />
      </Secao>

      {/* As cópias dos canais e da agenda (7.12), e a volta para uma delas. */}
      {backup.situacao !== 'sem-acesso' && (
        <Secao id="backup" titulo="backup" icone={DatabaseBackup}>
          <Backup />
        </Secao>
      )}

      <Secao id="uso" titulo="uso e limites" icone={Gauge}>
        <UsoELimites />
      </Secao>

      <Secao id="desempenho" titulo="desempenho: onde vai o tempo" icone={Timer}>
        <p className="text-muted text-[13px] leading-snug">
          O número grande é quantos minutos o programa leva para cada minuto de vídeo (2× quer dizer que
          um vídeo de 10 minutos leva 20). À direita, quantos vídeos entraram na conta e o tempo de todos
          somados. As barras mostram quanto cada etapa pesa, na ordem em que acontecem.
        </p>
        <OndeVaiOTempo />
      </Secao>

      <div id="agente" className="scroll-mt-4">
        <McpConnectCard />
      </div>

      {/* Por ultimo: e o que se copia para pedir ajuda, nao o que se usa. */}
      <div id="versoes" className="scroll-mt-4">
        <Versoes />
      </div>
    </Pagina>
  );
}
