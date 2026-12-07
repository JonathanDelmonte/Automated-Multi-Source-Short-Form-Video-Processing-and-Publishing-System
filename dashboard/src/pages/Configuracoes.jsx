import React, { useEffect } from 'react';
import { AppWindow, Bell, Bot, Gauge, Info, KeyRound, Shield, Timer, Users } from 'lucide-react';
import AvisosNoCelular from '../components/AvisosNoCelular';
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
  { id: 'uso', rotulo: 'uso e limites', icone: Gauge },
  { id: 'desempenho', rotulo: 'desempenho', icone: Timer },
  { id: 'agente', rotulo: 'agente de IA', icone: Bot },
  { id: 'versoes', rotulo: 'versões', icone: Info },
];

export default function Configuracoes({ parte = null }) {
  const { apiKey, setApiKey } = usePainel();

  // Chegar por `#/configuracoes/contas` leva até a parte; sem ela, o topo.
  useEffect(() => {
    if (!parte) return;
    const alvo = document.getElementById(parte);
    if (alvo) alvo.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, [parte]);

  return (
    <Pagina largura="estreita">
      <CabecalhoDaPagina rotulo="configurações" titulo="Configurações">
        <p className="flex items-center gap-2 text-xs text-muted mt-2">
          <Shield size={12} className="text-ok shrink-0" /> As chaves ficam no programa deste computador, não no site.
        </p>
      </CabecalhoDaPagina>

      <nav aria-label="partes das configurações" className="flex flex-wrap gap-1.5">
        {PARTES.map(({ id, rotulo, icone: Icone }) => (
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
