# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

---

## Convencoes deste fork (precedem a orientacao do upstream, abaixo)

Este repositorio e um fork de OpenShorts. A secao "Project Overview" e as
seguintes descrevem o upstream e seguem validas para navegar o codigo, mas as
regras abaixo sao deste projeto e tem precedencia.

### Atribuicao de commits -- obrigatorio

Autor de todo commit: **Jonathan Delmonte <jonathanpdelmon@gmail.com>**.

Esse e o e-mail, sem excecao. E o que o GitHub usa para ligar o commit ao
perfil do autor: com qualquer outro, o commit aparece como texto simples, sem
foto e sem link para a conta.

Nao adicionar trailers de co-autoria de assistente (`Co-Authored-By:` de
Claude, `Claude-Session:` ou equivalentes) em mensagens de commit, descricoes
de pull request ou qualquer artefato versionado. O trabalho e creditado ao
autor do projeto.

### Para onde se empurra -- e para onde NAO

`origin` e **o repositorio do autor**:
`JonathanDelmonte/Automated-Multi-Source-Short-Form-Video-Processing-and-Publishing-System`.
Todo push vai para la, na branch **`main`**.

> Ate 13-set-2026 a branch se chamava `claude/loving-fermat-c84xtd`. Aquele
> nome nunca foi escolha de projeto: e o padrao que o Claude Code na web gera
> para a branch de uma sessao (`claude/<duas-palavras>-<hash>`), e como o
> repositorio nasceu daquela sessao, o GitHub o adotou como branch padrao.
> Renomeado a pedido do autor. Efeito colateral bem-vindo: o `ci.yml` dispara
> em `push: branches: [main]`, entao o CI, que nunca tinha rodado neste
> repositorio, passou a rodar.


`upstream` e `mutonby/openshorts`, o projeto de terceiros que serviu de base.
**E somente leitura.** A URL de push dele foi desabilitada de proposito
(`git remote set-url --push upstream DISABLED_no_push_to_upstream`), para que
nem um comando errado consiga enviar nada para o repositorio deles. Nunca
reabilitar, nunca abrir pull request contra eles, nunca empurrar branch para
la. A relacao com o upstream e de uma via: `git fetch upstream` para receber
correcoes, e nada no sentido inverso.

Os 427 commits e os 9 contribuidores deste repositorio sao esperados: 420 vem
do historico do upstream, incorporado na Fase 0.1 para que as correcoes deles
cheguem por `git fetch` (ADR-001). O credito a eles esta no `NOTICE`.

### A maquina do autor (para dar comando pronto, nao com `<caminho>`)

Windows 10. O repositorio esta em:

```
C:\Users\User\Documents\GitHub\Automated-Multi-Source-Short-Form-Video-Processing-and-Publishing-System
```

E o padrao do GitHub Desktop. Placa **NVIDIA RTX 3060**, entao os caminhos de
GPU valem. O `docs/COMO-EXECUTAR.md` usa `C:\cortes` como exemplo generico --
ao passar comando PARA O AUTOR, usar o caminho acima.

**E preferir os atalhos a comandos crus.** `atalhos/` existe justamente porque
`docker compose` a mao tem pegadinhas que ja morderam: todos os `.bat` chamam o
`_garantir-docker.bat`, que ABRE o Docker Desktop e espera o motor subir. Sem
ele, o erro e `failed to connect to the docker API at npipe:////...`, que nao
diz "abra o Docker Desktop" -- diz que nao achou um cano, entao parece problema
do projeto e e do Windows. Ja aconteceu por eu ter mandado o comando cru.

**Para atualizar, mandar `atalhos\atualizar.bat` -- nunca `git pull` + `subir`.**
Os dois nao sao equivalentes: o `subir` e `docker compose up -d`, que **nao
recria container cujo config nao mudou**, entao o codigo novo fica no disco sem
ninguem reler. O bind mount do Windows nao repassa evento de arquivo (ver
`docs/COMO-EXECUTAR.md`), entao nem o `--reload` do uvicorn nem o grafo de
modulos do Vite percebem sozinhos. Ja aconteceu por eu ter mandado `git pull` +
`subir-gpu.bat`: o painel abriu **em preto**, sem erro e sem log.

**Desde 25-set-2026 ha o botao "atualizar agora" no site**, no aviso de motor
atras do site: para mudanca de CODIGO ele faz o mesmo que o atalho, pelo
navegador (ver "O motor se atualiza pelo botao do site"). Quando a versao nova
mexe no que mora na imagem (dependencias, Dockerfile, compose), ele recusa e
manda o atalho -- entao o atalho continua sendo a resposta completa, e o botao
a curta. A primeira vez ainda e pelo atalho: o motor que roda precisa ja ter o
endpoint.

### Idioma

Documentacao, mensagens de commit e comentarios novos em portugues. Codigo
herdado do upstream permanece como esta -- nao traduzir em massa.

### Onde esta o planejamento

| Arquivo | Papel |
|---|---|
| `docs/PLANO-DE-ACAO.md` | ponto de entrada: fases, ordem de execucao, critérios de pronto |
| `docs/PLANO-DA-PLATAFORMA.md` | Fase 7 em diante (aprovado em 26-set-2026): a plataforma organizada por canal -- mapa das telas, modelo de dados, etapas 7.1 a 7.10, as decisoes do autor e o registro das conversas com as palavras dele |
| `docs/PLANO-TECNICO.md` | documento de origem v2: arquitetura, o *que* e o *porque* |
| `docs/AUDITORIA-VERIFICACAO.md` | verificacao das premissas do plano, com fontes |
| `docs/DECISOES.md` | ADR-001 a 018 |
| `docs/OPORTUNIDADES.md` | o que a ferramenta faz alem do plano, o que o plano preve e ela nao faz, e o que preservar ao trocar o frontend |
| `docs/MAPA-DOS-ESTAGIOS.md` | onde mora cada estagio 01-07, e o desenho CLI+fila do upstream |
| `docs/COMO-EXECUTAR.md` | passo a passo para rodar na maquina do autor, com as armadilhas |
| `docs/upstream/README-openshorts.md` | README do upstream, preservado para consulta |

Antes de alterar arquitetura, ler `docs/DECISOES.md`. Varias escolhas que
parecem arbitrarias no codigo estao justificadas la.

### Divergencias deliberadas do upstream

- **`cloud/` foi removido** (ADR-001). Estava sob OpenShorts Commercial
  License, nao sob MIT. `BILLING_ENABLED=1` agora falha com erro explicito em
  `app.py` em vez de `ImportError` -- e intencional, nao um bug a consertar.
  Removidos junto: `requirements-billing.txt`, `docker-compose.cloud.yml`,
  `alembic/`, `alembic.ini`.
- **Schema proprio** (`db_models.py`, `db.py`, `db_seed.py`, `alembic/`, Fase
  0.5 concluida, ADR-008). Todo o ORM do upstream pertencia ao modulo comercial
  e saiu com ele, entao as nove tabelas da secao 7 nasceram escritas, com
  `tenant_id` em todas menos `tenants`. SQLAlchemy 2.x async; SQLite em
  `data/cortes.db` por padrao (FORA de `output/`, que e barrido pela limpeza) e
  Postgres por `DATABASE_URL`. Migracao: `alembic upgrade head`. Seed:
  `python db_seed.py`.
  - **Leia e escreva por `db.tenant()`**, nao por `db.session()`: ele filtra e
    preenche `tenant_id` sozinho e recusa objeto de outro tenant. Sessao crua e
    para quem precisa de SQL que o escopo nao cobre, e ai a responsabilidade e
    explicita.
  - **FK composta com `tenant_id`** em toda referencia entre tabelas, entao
    vazamento entre tenants e `IntegrityError`, nao bug improvavel. No SQLite
    isso depende de `PRAGMA foreign_keys=ON`, ligado por engine em `db.py` --
    nao desfazer: sem ele as FKs compostas sao decoracao (ja aconteceu).
  - `tests/test_db_schema.py` quebra se uma tabela nova nascer sem `tenant_id`.
  - **A auth chegou na Fase 4** (`auth.py`, bloco 4.1). Antes dela, e enquanto
    nenhum usuario tiver senha, tudo pertence ao tenant fixo
    `00000000-0000-0000-0000-000000000001`.
  - **O pipeline ESCREVE no banco desde o bloco 3.3**: `sources` e `jobs` no
    submit, `clips` no fim do job, `accounts` e `publications` pela fila de
    publicacao. Antes disso so `templates` era escrita. Tudo falha aberto -- o
    pipeline nunca dependeu do banco --, mas a Fase 3 depende: `publications`
    tem FK composta para `clips`.
- **MediaPipe e o tracking padrao** (ADR-003); YOLOv8 (AGPL-3.0) fica atras de
  flag desligada -- **feito no bloco 1.7** (`face_tracker.py`). Eram dois
  problemas no mesmo lugar: o de licenca (o detector era o fallback *automatico*
  de toda cena sem rosto, ou seja, ligado por padrao) e o de custo
  (`model = YOLO(...)` em nivel de modulo carregava e, na primeira vez, baixava
  os pesos **em todo job**, porque o `main.py` e subprocesso novo a cada video).
  - `FACE_TRACKER=yolo` liga; qualquer outro valor cai no padrao Apache 2.0.
  - O **import** do `ultralytics` mora dentro de `face_tracker.modelo_yolo()`.
    E ele que traz a AGPL para o processo; nao o por de volta no topo do
    `main.py`. Um teste le a arvore sintatica do `main.py` e falha se voltar.
  - `main.detect_person_yolo` e o **unico** portao: os quatro sitios de chamada
    (`main`, `reframe_v2`, `camera_inset`, `screencast_layout`) passam por la.
  - **O ADR-003 subestimou o custo, e a nota nele registra isso.** O detector
    nao serve so para enquadrar: `camera_inset` e `screencast_layout` o usam
    para DETECTAR. Sem ele, INSET pode nao disparar (o rosto num recuadro de
    webcam 1080p e pequeno demais para o BlazeFace) e SCREENCAST pode nao achar
    o apresentador (medido: zero deteccoes numa demonstracao de planilha). A
    decisao ficou de pe, mas a degradacao e **barulhenta**:
    `face_tracker.avisar_desligado()` imprime uma linha por job. Nao silenciar.
  - Os pesos so sao pre-baixados com `--build-arg YOLO=1`, mesmo padrao do
    `GPU=1`.
  - **O pino e o `mediapipe==0.10.21`, e o numpy ficou no 1.26** (6-dez-2026).
    O Google apagou do PyPI todo mediapipe ate o 0.10.14 (o pino herdado), e o
    build da imagem e o instalador do ajudante quebraram sem ninguem mexer em
    nada. A API antiga (`mp.solutions`, com o modelo dentro do pacote) acaba no
    0.10.21; do 0.10.30 em diante so ha a de Tasks, que pede o modelo num
    arquivo a parte -- e trocar de API seria trocar o detector que enquadra
    todo corte. Os que sobraram com a API antiga pedem `numpy<2`, entao o
    py3langid desceu para o 0.2.2 (o 0.3.0 pede numpy 2; o `classify` e o
    mesmo) e o OpenCV veio junto para o 4.11. Conferido antes de trocar: o
    detector acha os rostos e o idioma sai certo; o video de ponta a ponta do
    `windows.yml` e a prova completa. **Nao voltar ao 0.10.14: ele nao existe
    mais**, e um `reconstruir.bat` com ele morre no `pip install`.
- **Cascata de LLM gratuita** (`llm_cascade.py`, Fase 0.4 concluida, ADR-004,
  ADR-005 e ADR-011). O detector de momentos atravessa Groq / Gemini e, quando
  os dois falham numa chamada, todo provedor gratuito que tiver chave (Qwen e
  gpt-oss-20b na mesma chave do Groq, outro Gemini na mesma chave do Google,
  NVIDIA/Nemotron, Mistral, Ollama Cloud, OpenRouter, Cloudflare, Z.ai), em
  ordem que depende da duracao falada da fonte, com orcamento diario em
  `output/.llm_budget.json` (em disco porque o `main.py` e subprocesso novo a
  cada job). Provedor entra so com sua chave presente; o Ollama e opt-in via
  `OLLAMA_BASE_URL`. Sem nenhuma chave, o comportamento e o antigo. Variaveis
  documentadas no `.env.example`. Ver a secao "A cascata ampliada" abaixo.
- **Custo por job instrumentado** (`job_metrics.py`, bloco 0.5 concluido). Um
  coletor por job mede tempo de parede e tokens por estagio, credita a chamada
  de LLM ao estagio aberto pela pilha (por isso o LLM e instrumentado num lugar
  so, `main._run_llm_stage`), e mede **duracao falada**, nao a do arquivo. O
  resumo vai para o stdout, que e o log que o `/api/status` devolve, e o dict
  para o sidecar `<base>.timings.json`, com a forma que a coluna
  `jobs.timings_json` da secao 7 vai ter.
- **Dependencias pagas removidas** (Fase 0.3 concluida). Sairam os modulos
  `saasshorts.py` (fal.ai), `translate.py` (ElevenLabs) e `s3_uploader.py`
  (AWS S3), 22 endpoints (`/api/translate`, `/api/social/*`,
  `/api/saasshorts/*`, `/api/thumbnail/publish*`, `/gallery`,
  `/video/{id}`), a ferramenta MCP `publish_clip` e, no painel, as abas
  AI Shorts e UGC Gallery, o modal de dublagem, o de publicacao e o de
  agendamento semanal. **As secoes do upstream abaixo descrevem features que
  nao existem mais neste fork** -- a lista de "Key Files", o pipeline de 11
  passos e a tabela de endpoints estao corrigidas, mas trate qualquer outra
  mencao a fal.ai, ElevenLabs, Upload-Post ou S3 como historica.
- **A superficie de marketing e SEO foi removida** (ADR-009, 13-set-2026).
  Sairam `Landing.jsx`, `PricingPage.jsx`, `PricingSection.jsx`, `Legal.jsx`,
  `dashboard/seo/`, o `vite-plugin-seo.js`, o `StarBanner` e a metade de
  marketing do `index.html`. **A porta 5175 agora abre a ferramenta**, sem
  landing e sem a marca `openshorts_skip_landing` no localStorage: o
  `main.jsx` responde `app` para todo hash que nao seja `#/account`,
  `#/oauth/authorize`, `#/deleted` ou `#/auth/`.
  - Saiu junto o que so servia a isso: o inicializador do OpenPanel no
    `index.html`, o `public/op1.js`, o `lib/consent.js` e o `CookieBanner`.
    **`lib/analytics.js` saiu na limpeza da 7.1a** (26-set-2026): as
    chamadas a `track()` moravam todas na UI de cobranca e no tutorial de
    cadastro em nuvem, e nao sobrou nenhuma. Nao reintroduzir telemetria sem
    decisao consciente.
  - **O resto saiu na limpeza da 7.1a (26-set-2026)**: a UI de cobranca
    (`TrialGate`, `TopUpModal`, `PlanChoiceModal`, `UsageMeter`,
    `InvoicesCard`, `WatermarkModal`, `TrialUpgradeModal`), as telas de conta
    em nuvem (`AccountPage` e os cartoes dela, `OAuthConsent`, as rotas
    `#/account`, `#/oauth/authorize`, `#/deleted` e `#/auth/`), o login por
    link magico e Google do `AuthContext`, `LoginModal`, `ProfileMenu`,
    `HistoryTab`, `Gallery`, `ClipTutorial`, `TikTokDraftNotice`, a aba AI
    Agent, e `examples/n8n/`, `ops/`, `design.md`. O `billingEnabled` e o
    `isManaged` sairam do contexto: nao sobrou quem os lesse.
  - O que preservar ao trocar o frontend esta na Parte D de
    `docs/OPORTUNIDADES.md`: sao ~580 linhas (`src/tokens.css` com 53, o
    mapeamento em `tailwind.config.js`, as classes de `index.css` e os tres
    primitivos de `components/ui/`), nao as 4.800 de landing e pricing.

### Documento de template (`template.py`, Fase 2 bloco 2.1)

O JSON da secao 5 -- "nao e um editor de timeline, e um documento de
configuracao versionado" -- com defaults, validacao, seis presets de legenda e
a traducao `safeArea` -> `margin_v`. Stdlib pura, entao roda no CI.

- **O ADR-002 ganhou nota: as duas aquisicoes do `clippyme` ja estavam aqui.**
  A segunda passada existe (`/api/subtitle` requeima legenda sobre o clipe ja
  renderizado; `/api/hook` idem; `recut` recorta sem reenquadrar) e os presets
  sao combinacao de botoes que o `generate_ass` ja expoe. Faltava o documento,
  nao o motor. **Nao adicionar o remote do clippyme para importar o que ja esta
  escrito.**
- **`karaoke_fill` nao foi inventado**: e o `subtitles.AUTO_CAPTION_STYLE`,
  escolhido por medicao em 25-jul-2026. Um teste compara os dois.
- **Merge e por secao**: `{"safeArea": {"bottomPct": 25}}` mantem o `topPct`.
  Campo desconhecido passa intacto -- documento versionado, recusar o que ainda
  nao se le transformaria todo campo novo em migracao.
- **`safeArea` nao e enfeite** (12% topo, 18% base): e onde o app cobre o
  quadro com nome de perfil e botoes. O `SAFE_MARGIN_V` de hoje (43, ~15%) ja
  veio de uma falha observada; os 18% da secao 5 sao mais folga na mesma
  direcao, e um teste garante que o padrao nunca fique ABAIXO do atual.
- **Um preset so vale se o `generate_ass` souber receber**: um teste compara
  as chaves com a assinatura dele, porque argumento errado so quebraria na hora
  de queimar, depois do render inteiro.

**Aplicar (bloco 2.2)** e por `/api/subtitle`, que ja era a segunda passada.
`SubtitleRequest.template` e `preview_seconds` sao os dois campos novos.

- **O documento MANDA no estilo quando vem**, e nao o contrario. Os campos
  soltos do request sao a sobreposicao por clipe do modal, e o modal manda
  todos eles sempre, preenchidos com os defaults dele -- deixar o modal vencer
  campo a campo tornaria o template decorativo.
- **Template forca o caminho ASS.** E o unico que aceita realce por palavra,
  efeito, base apagada e a legenda na costura de um SPLIT; e o `burn_subtitles`
  reconhece `.ass` e **nao** aplica `force_style` em cima, que e o que faz os
  estilos do documento chegarem intactos.
- **O preview corta a ENTRADA, nao a legenda.** O ASS cobre o clipe inteiro e
  os eventos alem do corte nunca aparecem, entao nao ha timestamp a remapear.
  Entre 0,5 e 30 s.
- **Preview nao mexe no metadata nem arquiva.** Apontar o `video_url` do clipe
  para um trecho de 3s seria perder o clipe de vista. Sai com nome proprio
  (`preview_...`) e o corte intermediario e apagado.

**CRUD (bloco 2.3)**: `/api/templates` (GET lista + presets + padrao, POST
salva, DELETE apaga). Primeiro uso do banco por um caminho do pipeline.

- **Salvar cria VERSAO, nunca sobrescreve**; apagar leva **todas** as versoes
  daquele nome. Sobrescrever perderia o unico ganho da versao (voltar ao
  estilo de antes); apagar so uma deixaria o template vivo com o estilo velho.
- **O banco nasce no boot** (`db_seed.seed()` no lifespan, idempotente), e
  **falha aberto**: banco quebrado nao impede a API de subir, porque o
  pipeline funciona sem ele. Quem usar templates recebe 503 dizendo o que
  rodar.
- **O seed grava o `template.PADRAO`, nao o exemplo da secao 5.** O exemplo
  referencia `logo.png`, `endcard.mp4` e `lofi_01.mp3`, que nao existem -- como
  documentacao esta certo, como linha que o painel lista e um template que
  promete o que nao faz. E liga `cuts.removeSilence`, que so passou a existir
  na 7.2 (`silencios.py`) e mesmo assim nao e escolha para todo corte de toda
  instalacao: ligado no padrao, as pausas sairiam sem ninguem pedir.
- **`maxWords` nao e `max_chars`.** A secao 5 conta PALAVRAS, o `generate_ass`
  conta CARACTERES; a traducao ingenua (que o bloco 2.1 fez) virava bloco de
  tres LETRAS a partir do proprio exemplo da secao 5. Hoje converte por
  `CHARS_POR_PALAVRA`, documentado como aproximacao, e `maxChars` da o numero
  exato.
- **Dois sistemas de preset convivem**: os 11 `CAPTION_PRESETS` do
  `SubtitleModal` sao escolhas rapidas por clipe, no navegador; o template e o
  documento salvo, e manda no estilo inteiro. O seletor fica acima deles na
  tela porque a ordem visual e a ordem de precedencia.

### Camada de ingestao (`sources/`, Fase 1 bloco 1.1)

Uma fonte, uma classe, com `matches` / `probe` / `fetch`; o pipeline recebe
sempre um arquivo em disco e um titulo. Antes disto a decisao de origem estava
em `main.is_youtube_url` + `main.plan_download_attempts` + o `__main__` do
`main.py`, e nenhum era o dono da pergunta.

- **Os adapters chamam o `main`; nao movem o codigo dele.** `download_youtube_video`
  sao ~240 linhas do upstream (cascata de proxy, clients do yt-dlp,
  contabilidade de bytes pagos). Traze-las para o adapter daria conflito em todo
  `git fetch upstream`.
- **O `main` e resolvido tarde e por `base.modulo_main()`, nunca por
  `import main`.** Tardio porque evita o ciclo e mantem o pacote importavel so
  com a stdlib (os testes de roteamento rodam no CI, que de proposito nao
  instala torch nem scenedetect). E pelo helper porque `python main.py` carrega
  o arquivo como `__main__`: um `import main` ali dentro **le o arquivo outra
  vez**, criando um segundo modulo com o topo reexecutado -- outro grafo do
  MediaPipe, outro `DETECT_LOCK`, outros globais, em todo job.
  `tests/test_sources_modulo_main.py` roda um subprocesso de verdade para
  pegar isso; sob o pytest o defeito nao aparece, porque ali `__main__` e o
  proprio pytest.
- **`probe()` aqui e o barato**, sem rede. O probe caro (duracao, tamanho) tem
  dono: `quality_probe.py` e `cloud/metering.probe_url_minutes`, com as regras
  de quando vale pagar por ele. `tests/test_sources.py` falha se um `probe`
  passar a importar o `main`.
- **A ordem do `REGISTRY` e o desempate**: `DirectUrlAdapter` aceita qualquer
  http(s), entao plataforma nova entra **antes** dele ou nunca e alcancada.
- **`id` novo exige migracao.** `sources.adapter` tem `CHECK`; um id fora da
  lista so falharia ao gravar a primeira linha, depois do download inteiro.
  `tests/test_db_schema.py::test_sources_aceita_todo_adapter_registrado` quebra
  antes. O `direct` (URL de arquivo solta, que a lista da secao 4 nao previa)
  entrou pela migracao `2f1b7c4ae903`.
- **O que e propriedade da fonte mora no adapter**, nao numa tabela no
  `main.py`: `cookie_env` / `cookie_file` (o VOD sub-only da Twitch precisa de
  `TWITCH_COOKIES`, em arquivo proprio para que dois jobs simultaneos nao se
  sobrescrevam; o do YouTube fica em `/app/cookies.txt` porque o
  `quality_probe.py` procura esse caminho pelo nome) e o rotulo para log. O
  `main.py` so reexporta: `source_label`, `cookie_jar_for`.
- **A live da Twitch e gravada em BLOCOS** (`sources/twitch_live.py`, bloco
  1.5). Ver a secao propria abaixo. A URL de um canal nunca pode cair no
  adapter generico: o yt-dlp *aceita* gravar live e baixaria ate a transmissao
  acabar. Nao mover `TwitchLiveAdapter` para depois do `DirectUrlAdapter` no
  `REGISTRY`.
- **`/<canal>/videos` continua recusada** por `assert_fetchable`, que roda
  **duas vezes**: no `app.py` ao submeter (antes do probe de qualidade, que
  numa listagem nao responde nada) e no `main.py` antes do yt-dlp. Nao e um
  video: o yt-dlp a trataria como playlist e baixaria o canal inteiro.

### O jar de cookies pode ser ARQUIVO, nao so variavel (22-set-2026)

O download de YouTube morria com "sign in to confirm you're not a bot" numa
maquina onde o `quality_probe.py` achava os cookies. As duas metades
procuravam em lugares diferentes, e o comentario do probe afirmava o
contrario: *"Mirrors main.py's cookie discovery"*. O `main.py` nao tinha
descoberta nenhuma -- lia `YOUTUBE_COOKIES` e, sem ela, desistia.

- **`sources.jar_em_disco()` e a unica definicao**, e os dois chamam. Um teste
  le o AST dos dois arquivos e falha se qualquer um voltar a ter lista propria
  de caminhos -- foi exatamente assim que divergiram.
- **A variavel continua vencendo quando esta posta.** Ela guarda o CONTEUDO do
  `cookies.txt` e e o mecanismo certo em nuvem, onde segredo se entrega por
  ambiente. Num `docker compose` com o repositorio montado em `/app`, o arquivo
  na pasta e o natural -- e um jar velho esquecido ali nao pode calar quem
  definiu a variavel de proposito.
- **O nome alternativo mora no ADAPTER** (`cookie_file_alt`), como o
  `cookie_env` e o `cookie_file`: `www.youtube.com_cookies.txt` e o nome com
  que as extensoes salvam, e obrigar a renomear e um passo a mais para errar.
  So o YouTube o declara, entao ele nao vira jar da Twitch por acidente.
- **Arquivo vazio conta como ausente**: um `cookies.txt` de zero byte e o que
  sobra de uma exportacao que falhou, e passa-lo ao yt-dlp devolve o MESMO erro
  de bot sem dizer que o jar e que estava vazio.
- **`.gitignore` passou a cobrir os jars**, e nao cobria. Cookie de sessao e
  credencial viva: quem tem o arquivo entra na conta sem senha e sem 2FA. O
  conserto acima fez o arquivo passar a existir no diretorio de trabalho, entao
  a falta virou risco de verdade. Ha teste chamando `git check-ignore`.

### Sem cookies e o caminho NORMAL: a lista de clientes e outra (22-set-2026)

Colar um link e ver o job morrer em "sign in to confirm you're not a bot" nao
era falta de cookies -- era a lista de `player_client` medida PARA A CONTA
sendo imposta a quem nao tem conta. `yt_clients.HD_CLIENTS = default,mweb` veio
de uma medicao de 6-set-2026 com cookies, em IP de datacenter, e valia; a linha
da mesma medicao que dizia "sem cookies o padrao devolve 1080p" venceu, e no
dia em que venceu nao sobrou naquele trio um cliente que o YouTube sirva
anonimamente: `visionos`, `web` e `mweb` respondem todos LOGIN_REQUIRED.

- **Duas listas, escolhidas POR TENTATIVA** (`yt_clients.args_da_tentativa`):
  `default,mweb` quando aquela tentativa leva cookies, `tv,default` quando nao
  leva. Quem decide e o que de FATO acontece (`envia_cookies and tem_jar`), nao
  a intencao do plano -- a tentativa `fallback` sai anonima de proposito depois
  de uma HD, e mandava a lista da conta junto.
- **`tv` porque e o unico sem exigencia nenhuma.** Na tabela do proprio yt-dlp
  (`INNERTUBE_CLIENTS`) ele e o unico cliente sem `REQUIRE_AUTH` e sem PO token
  -- nem GVS nem player. Pede o player JS, que o Deno da imagem resolve. Um
  teste le aquela tabela e falha se um nome com `REQUIRE_AUTH` entrar na lista
  anonima.
- **A decisao mora no `yt_clients` e nao no `main.py`** porque e regra, e
  `main.py` so e importavel com torch: no `yt_clients` (stdlib puro) o CI
  exercita as quatro combinacoes. No `main.py` sobrou um AST guard contra o
  formato antigo, que montava os args UMA vez para todas as tentativas.
- **`YT_CLIENTS_ANON` / `YT_CLIENTS_AUTH` sobrescrevem, e isso e a parte
  importante.** Esta e a unica peca do pipeline cuja resposta certa muda sem
  ninguem tocar no codigo -- quem decide e o YouTube. Com o repositorio montado
  em `/app`, trocar a lista e editar o `.env` e reiniciar o backend (segundos);
  sem a variavel seria reconstruir a imagem (40 min) a cada palpite. Variavel
  em branco ou so com virgulas cai no padrao: `player_client: []` nao extrai
  nada.
- **`python diagnostico_youtube.py <url>`** (atalho: `testar-youtube.bat`) mede
  qual lista passa HOJE, desta maquina, e imprime a linha de `.env` a por --
  ou diz que nao ha nada a mudar. Ele **nao aplica** a troca: mexer na lista
  que todo download usa e decisao de quem esta olhando, nao efeito colateral de
  um diagnostico. `conclusoes()` e pura, entao o CI le a regra sem rede.
- **Quando TODOS os candidatos caem no anti-bot, o relatorio nao manda trocar
  de lista**: ai a causa e o IP, e a saida e esperar, sair por outra rede ou
  dar cookies. Afirmar "e o cliente" quando todos falharam igual seria o
  chute que este repositorio recusa em toda decisao.
- **O PO token NAO era a causa, e isso custou quase um rebuild.** No mesmo log
  o `bgutil:script-node` aparece indisponivel (o `nodejs` do Debian trixie e
  20.19.2 e o bgutil 2.0.0 pede `>= 22` -- e o `git clone --depth 1` sem tag no
  Dockerfile foi buscar o 2.0.0 no rebuild da GPU). Mas o `bgutil:script-deno`
  aparece DISPONIVEL e tem preferencia MAIOR, e mesmo assim nenhum token foi
  pedido: o LOGIN_REQUIRED acontece antes de existir formato para assinar.
  Subir o Node arrumaria uma linha de aviso, nao o download. Fica registrado
  como candidato ao proximo `reconstruir.bat`, nao como conserto.
- **O probe usa a MESMA lista** (`quality_probe.py`), e o comentario que mandava
  nunca sobrescrever o padrao do yt-dlp saiu: um probe que mede por uma lista e
  um download que baixa por outra medem coisas diferentes, e e exatamente o que
  o `yt_clients` existe para impedir.

### Google Drive por cookies, nao OAuth (`sources/gdrive.py`, bloco 1.6)

Divergencia deliberada do §4, que previa "Drive API v3 + OAuth com refresh
token". OAuth e o desenho certo para SaaS multiusuario e desproporcional para
ferramenta pessoal: projeto no Google Cloud, tela de consentimento,
credenciais de cliente e fluxo de refresh, tudo para o autor ler arquivos da
propria conta. O yt-dlp ja tem extrator de Drive e cobre os dois casos --
compartilhado por link baixa sem nada, privado baixa com `GDRIVE_COOKIES`
(jar proprio, `/app/cookies-gdrive.txt`).

Quando a Fase 4 trouxer multiusuario, o OAuth entra como **outra
implementacao atras desta mesma interface** -- e o motivo de a camada existir.

**Pasta do Drive e recusada** por `assert_fetchable`: o yt-dlp nao suporta
pasta, e sem a recusa a URL cai no adapter generico e falha com uma mensagem
sobre extrator.

### Live da Twitch em blocos (`sources/twitch_live.py`, Fase 1 bloco 1.5)

**Um job = um bloco, e essa e a decisao inteira.** O §4 chama a live de "worker
de longa duracao"; o fatiamento em blocos que ele manda fazer e o que evita
precisar de um. Um job de 4h quebraria quatro coisas de uma vez: a vaga no
semaforo da fila, o batimento do manifesto de resume (60s), o drain de um
deploy (`DRAIN_TIMEOUT_SECONDS`, 840s) e a barra do painel.

- `TWITCH_LIVE_BLOCK_MINUTES` (15 por padrao), com **teto de 2h** -- acima
  disso o job deixa de caber no drain, que e justamente o que o fatiamento
  resolve.
- **ffmpeg grava, yt-dlp so resolve.** O yt-dlp grava live ate ela acabar; nao
  ha "grave 15 minutos". Ele entra so para dizer se o canal esta no ar e achar
  a URL do stream; quem grava e `ffmpeg -i <url> -t <segundos> -c copy`, que
  fecha o arquivo no tempo pedido. `-t` **depois** do `-i`: antes dele seria um
  seek, e numa live isso nunca fecha o arquivo.
- **Aqui NAO se falha aberto**, ao contrario do estagio 02: sem o arquivo nao
  ha o que processar. Canal fora do ar levanta `LiveOffline` com a saida
  (use a URL do VOD).
- Efeito colateral bom: o pre-filtro do bloco 1.4 le o orcamento **restante**
  do dia, entao os blocos seguintes de uma live longa vao sendo apertados
  sozinhos conforme a cota e consumida.

### Estagio 02: o audio dirige (`audio_probe.py`, Fase 1 bloco 1.3)

A decisao mais importante do §4, e agora implementada: um `ffprobe` e um WAV
16k mono (`.audio16k.wav` no diretorio do job) antes de tudo. Transcricao e
deteccao leem **so o audio**; o video so e tocado no 05/06, e ali so nos
trechos escolhidos. O custo passa a crescer com a duracao FALADA, nao com o
tamanho do arquivo -- e o que sustenta o alvo de 10GB do §4.

- **Tudo falha aberto.** `probe()` devolve o dict vazio e `extract_wav()`
  devolve None; o `main.py` entao entrega o video ao modelo como antes.
  Otimizacao de custo que derruba job nao e otimizacao. Nao trocar por
  `raise`.
- **A duracao vem do `ffprobe`**, com o OpenCV de reserva. `frame_count/fps`
  erra em video de taxa variavel e **divide por zero** quando o container nao
  declara fps.
- **Nao extrai** com `--skip-analysis` (ninguem vai ler transcricao) nem sem
  trilha de audio (o caminho de analise visual ja existe).
- **O WAV e apagado no fim** (a menos de `--keep-original`): numa live de 4h
  sao ~460 MB. Quem resume um job nao perde nada -- o que evita retranscrever
  e o `.transcript_checkpoint.json`.
- **O Parakeet reconhece o WAV do pipeline** e nao o reextrai.
  `transcribe_backends._extract_wav` devolve `(caminho, e_nosso_para_apagar)`:
  o `finally` dele apagava o arquivo que o resto do job ainda usa. **Nao voltar
  a devolver so o caminho.**
- **`PIPELINE_STAGES` no `app.py` ganhou `02_probe`.** Os testes de progresso
  derivam indice e total da lista; nao voltar a fixar numeros neles.

### Pre-filtro heuristico (`prefilter.py`, Fase 1 bloco 1.4, ADR-004)

Corta janelas de pontuacao antes do LLM. **Corta por ORCAMENTO, nunca por
qualidade**: nunca decide que uma janela e ruim, decide que so cabem N hoje e
manda as N melhores. Num video curto ele **nao faz nada** -- e o que o torna
seguro de deixar ligado antes de existir calibracao. Nao trocar por limiar de
nota: o erro de um limiar mal calibrado e silencioso.

- **O orcamento e o menor teto publicado da CADEIA**, nao o do primeiro
  provedor. Pelo ADR-005 fonte longa comeca no Gemini, que nao publica teto --
  olhar so o primeiro deixaria passar exatamente a live de 4h que o ADR-004
  quer viabilizar. E a cascata escorrega: um 429 do Gemini poe o job no Groq no
  meio do caminho.
- **Nenhum provedor com teto publicado = nao atua.** Sem numero divulgado,
  cortar seria o achismo que o ADR-004 manda evitar.
- Piso de `MINIMO_DE_JANELAS`; `PREFILTER_MAX_WINDOWS` manda em tudo.
- Os quatro sinais do ADR-004, normalizados **relativos ao video** (fala densa
  num podcast calmo e outra coisa que numa live de gameplay). A energia vem do
  WAV do estagio 02 e e opcional: sem numpy ou sem WAV, decide com os outros
  tres.
- **Os numeros das janelas descartadas vao para o log de proposito**: calibrar
  isto e trabalho da Fase 5 e precisa de casos reais.

### Camada de publicacao (`publishers/`, Fase 3 bloco 3.1, ADR-010)

Um driver, uma classe, com `disponivel` / `capability` / `cost` / `publish`. O
pipeline entrega um `RenderedClip` e nao sabe para onde vai -- mesmo padrao do
`sources/`, e pelo mesmo motivo: stdlib puro, entao a regra de negocio (qual
driver atende) roda no CI sem banco e sem cliente de plataforma nenhuma.

- **O `browser` fica fora da cascata automatica por RISCO, nao por nome**
  (ADR-010). `resolve()` so aceita driver com `cost().risk_score <=
  RISCO_MAXIMO_AUTOMATICO`, que e **zero**. Nao trocar por
  `if driver.id == "browser"`: uma lista de excecoes por nome nao protege do
  proximo driver arriscado, e o preco do esquecimento e a conta, nao um bug.
- **O `manual` e o piso e ENCERRA a cascata.** `resolve()` sempre devolve
  alguma coisa -- "nenhum driver atende" nao e um estado possivel, e e isso que
  torna a cascata segura de deixar automatica. Nada registrado depois do
  `manual` e alcancavel; o `browser` esta depois dele de proposito.
- **O `manual` nao e a versao capada.** Ele escreve, ao lado do corte, a
  legenda pronta para colar: titulo, descricao da plataforma daquela conta e as
  hashtags que ainda faltam. **Um arquivo por corte e por plataforma** -- "pronto
  pra colar" so e verdade se der para selecionar tudo e colar. E termina em
  `scheduled`, nunca em `published`: quem aperta publicar e a pessoa.
- **`driver_pref` e preferencia dentro do que a cascata ja aceita**, nunca
  ampliacao. O padrao e `auto` (migracao `8c5d2e91b740`): com o antigo `manual`,
  toda conta nascia presa na fila manual e o `youtube-api` nunca seria escolhido.
- **`publish()` recebe a `account`**, que a §6 esquece de passar. Sem ela o
  `manual` nao sabe que texto escrever e o `youtube-api` nao acha o token.
- `aggregator` e `browser` sao stubs que levantam `DriverDesligado`.

**O driver `youtube-api`** (`publishers/youtube_api.py`, `quota.py`, `vault.py`,
`youtube_oauth.py`, bloco 3.4) publica no canal proprio pela API oficial.

- **100 envios por dia, numa cota propria** (7.3a; ate ali era a regra antiga,
  1600 unidades por `videos.insert` contra 10.000/dia = 6 por dia). O contador
  existe para que o envio que nao cabe **caia na fila manual**, nao para virar
  `quotaExceeded` e um job vermelho. Ver "A 7.3a no motor", na Fase 7.
- **O dia do contador e o do Pacifico**, que e quando a quota do YouTube zera.
  Contar em UTC daria 7-8 horas por dia de discordancia com a API. Sem `tzdata`
  no sistema, cai para UTC-8 fixo -- o horario mais tarde, entao erra para o
  lado de segurar o upload.
- **Debita ANTES da chamada.** O YouTube cobra quando aceita a requisicao: um
  upload que morre no meio ja gastou o envio, e contar so no sucesso deixaria o
  contador abaixo da verdade justamente no dia ruim.
- **HTTP direto com `httpx`**, sem `google-api-python-client`: sao tres
  requisicoes, e o cliente oficial traria `google-auth` e amigos para uma imagem
  que ja carrega torch e mediapipe. A rede esta isolada em tres funcoes
  (`_token_de_acesso`, `_abrir_sessao`, `_enviar_arquivo`) e o que decide esta
  em funcoes puras -- o CI nao alcanca as primeiras e cobre todas as segundas.
- **`privacidade()` cai para `private`** com qualquer valor fora da lista: um
  erro de digitacao num campo de visibilidade nao pode ser o que publica um
  corte para o mundo. E o driver **avisa quando o YouTube rebaixa**, que e a
  diferenca entre "publiquei" e "subiu, mas ninguem ve".
- **O cofre** (`vault.py`) resolve `accounts.credentials_ref`, que a §7 exigia e
  ninguem lia. Backends `env` e `local` (arquivo 0600); mensagem de erro diz o
  NOME do campo que falta, nunca o valor -- o log do job aparece no painel.
  **Cada pedaco do endereco e sanitizado** antes de virar caminho: o ref vem do
  corpo de `POST /api/contas`, e `vault://local/../canal` daria um arquivo fora
  do cofre escolhido por quem mandou a requisicao. O ref tambem e validado na
  criacao da conta, e nao na hora de publicar.
- **`python youtube_oauth.py`** e a unica forma de emitir o refresh token
  (consentimento no navegador, loopback -- o Google desativou o `oob`). Escopo
  `youtube.upload` e so ele: se o token vazar, a diferenca para o escopo
  `youtube` completo e a diferenca entre um video indesejado e um canal vazio.

**O pacote do dia** (`publishers/pacote.py`, bloco 3.2) e a entrega que a §6
pede por escrito: `GET /api/publicacoes/pacote` devolve um ZIP com os cortes do
dia, a legenda de cada um e um `LEIA-ME.txt` com a ordem sugerida;
`GET /api/publicacoes/dias` lista os dias que tem corte.

- **O montador nao sabe onde o pipeline guarda nada.** Recebe
  `(RenderedClip, PostMeta)` que o `app.py` montou -- achar o arquivo ATUAL de
  um corte e conhecimento do `app.py`, que ja resolve `subtitled_` / `recut_` /
  `hooked_` em `_canonical_clip_file`. Copiar aquilo para ca criaria uma segunda
  verdade que empacotaria a versao sem legenda.
- **Um corte sem arquivo em disco nao derruba o pacote**: sai da lista e e
  nomeado no LEIA-ME.
- **O dia e a data do ARQUIVO do corte**, nao a do job -- um job de ontem que
  ganhou legenda hoje entra no pacote de hoje. E, sem `dia`, vale o dia mais
  recente que TEM corte, nao "hoje".
- **Nao ha `video_description_for_youtube` no prompt de deteccao** (so TikTok e
  Instagram), entao a descricao de um Short sai da queda de
  `PostMeta.description_for`.
- `_cortes_por_dia` e **o unico caminho da API que atravessa todos os jobs**.
  O filtro de dono ja esta la, no-op hoje, para que a Fase 4 nao tenha de
  lembrar dele depois.

### Fila de publicacao (`publish_queue.py`, `/api/contas`, `/api/publicar`, bloco 3.5)

Junta o resolvedor da §6, as linhas de `clips` do bloco 3.3 e as contas de
plataforma. A partir daqui existe, fora da cabeca de quem publicou, a linha
"este corte foi para este canal por este driver".

- **O corpo de `/api/publicar` aceita `account_id`, nunca `driver`.** Deixar o
  painel mandar o driver reabriria por fora a porta que o ADR-010 fechou --
  bastaria um `driver: "browser"` numa requisicao. A conta e um endereco; o
  driver e consequencia, e quem decide e `publishers.resolve`.
- **A linha de `publications` nasce antes do upload** (`publishing`) e e fechada
  depois. Gravar so no sucesso deixaria um upload morto no meio sem rastro, e a
  unicidade `(clip, conta)` e o que impede o retry de postar duas vezes.
- **Aqui, ao contrario do `job_registry`, o erro SOBE.** Sem banco nao ha como
  impedir post duplicado, e um corte publicado duas vezes no mesmo canal e pior
  que um corte nao publicado.
- **So `driver.publish()` vai para o executor.** O resto fala com o banco, e o
  engine async esta preso ao loop que o criou -- um `asyncio.run` dentro da
  thread criaria um segundo loop e a conexao pertenceria ao errado. Um teste le
  o AST para garantir.
- **`marcar_publicado` e o unico caminho para `published`** na fila manual, e e
  humano de proposito: o driver entregou o pacote e nao tem como saber que a
  pessoa apertou publicar.
- No painel, o `PublicacoesTab.jsx` (era a aba **Publicação**): pacote do dia,
  contas (com o driver que atenderia cada uma agora), publicar um projeto e a
  fila. Desde a 7.1 ele e desenhado em partes (`secoes`): pacote, publicar e
  fila na **Agenda**; contas nas **Configuracoes**; a fila filtrada pelas contas
  de um canal (`contasDoCanal`, `status`) nas abas Agenda e Publicados dele.

> `publishers/__init__.py` **exporta os submodulos** (`from . import pacote,
> quota`) porque o `app.py` so faz `import publishers`. Sem isso e
> `AttributeError` em producao e verde no teste, porque o arquivo de teste do
> pacote importa o submodulo e deixa o atributo posto para a sessao inteira.
> Ja aconteceu; ha um teste em subprocesso guardando.

### O pipeline escreve no banco (`job_registry.py`, Fase 3 bloco 3.3)

Fecha a pendencia da Fase 1 -- `sources` e `jobs` nunca eram escritas -- e e
**pre-requisito da Fase 3**, porque `publications` tem FK composta para `clips`.
Grava em tres momentos: fonte + job no submit, `running` ao comecar, e desfecho
+ cortes no `finally` do `run_job_wrapper` (`app._fechar_job_no_banco`).

- **Tudo falha aberto**, como o `db_seed.seed()` no lifespan. O banco e o
  registro do pipeline, nao um participante: perder o registro de um job e
  ruim, perder o job e pior. Nenhuma funcao do modulo levanta.
- **`jobs.id` E o `job_id` do pipeline.** O `db_models.new_id` ja previa isso;
  um id proprio obrigaria a manter um mapa entre painel, pasta e banco.
- **O indice de palavra e DERIVADO da transcricao**, com fim exclusivo (fatia
  de lista) -- o CHECK exige `end > start` e com fim inclusivo um corte de uma
  palavra so seria recusado. A §2 desenhou o contrario (o LLM devolvendo o
  indice), mas o pipeline herdado pede segundos; os segundos exatos ficam no
  `rubric_json`, que e onde a saida do modelo pertence.
- **A transcricao vem do metadata em DISCO**, nunca do `result` em memoria --
  aquele dict e `{'clips', 'cost_analysis'}` e nunca teve transcricao. Ler dali
  devolveria faixa nula para todo corte, e como a coluna aceita nulo (video
  mudo) a tabela encheria de nulo sem um erro sequer.
- **`registrar_clipes` e idempotente por job**: um job retomado depois de um
  redeploy roda o fim do pipeline de novo, e `publications` tem unicidade por
  corte.
- **O estagio so vai ao banco no fim.** O marcador e consumido na *thread* que
  le o stdout do subprocesso; escrever num engine async dali complicaria um
  caminho quente para registrar o que a barra ja mostra ao vivo.

**Tres migracoes**, e todas porque o schema encontrou a realidade pela primeira
vez ao ganhar um escritor:
`8c5d2e91b740` (`accounts.driver_pref` aceita `auto` e nasce assim),
`4a7e1c30d8b2` (a faixa de palavras de `clips` vira anulavel -- video mudo nao
tem palavra a indexar, e sem isso o corte nao podia ser publicado) e
`6d9f4b12e0c7` (`jobs.status` aceita `cancelled`, que a §7 esqueceu e
`publications` ja tinha).

> Ao escrever CHECK com coluna anulavel, lembrar que **CHECK so recusa quando o
> resultado e FALSE**: `end > start` com `end` nulo vale NULL e passa. Os
> `is not null` no `ck_clips_faixa_de_palavras` nao sao redundantes.

### Auth propria (`auth.py`, Fase 4 bloco 4.1)

O "sabado de trabalho" que a §7 previu: o schema ja tinha `tenant_id` em toda
tabela desde a Fase 0.5, faltava quem autenticasse.

- **A auth nao tem flag: ela liga quando algum usuario ganha senha.** O seed ja
  cria `self-host@localhost`, dono do tenant fixo e de tudo o que existe em
  disco. O bootstrap (`POST /api/auth/bootstrap`) **nao cria conta** -- ele da
  senha e e-mail de verdade a esse usuario. Criar um usuario novo ali deixaria
  os jobs e templates de ontem numa conta em que ninguem entra.
- **Zero dependencia nova**, e e decisao: o magic-link (servico de e-mail) e o
  Google OAuth do upstream sairam com o `cloud/`. Trazer qualquer um de volta
  seria um servico pago ou um projeto no Google Cloud para o autor entrar na
  propria ferramenta -- a mesma desproporcao que o `sources/gdrive.py` recusou.
  E-mail e senha, `hashlib.scrypt` da stdlib.
- **O token e assinado, nao e JWT.** Um JWT traria biblioteca para negociar
  algoritmo, e e ai que moram os furos conhecidos (`alg: none`, HS256 x RS256).
  Aqui ha um algoritmo, no verificador, sem campo que o chamador mude.
- **`users.token_version` e a revogacao sem tabela de sessao.** Token assinado e
  stateless: quem o tem entra ate expirar. Bumpar a versao invalida todos os
  daquele usuario -- e o que a troca de senha e o "sair de todos os aparelhos"
  fazem. Trocar a senha e deixar as sessoes antigas vivas resolveria a metade
  que nao importa.
- **A tranca e um middleware, nao decoracao por endpoint.** Uma rota nova nasce
  protegida; quem quiser o contrario escreve o caminho em `ROTAS_PUBLICAS` (hoje
  `/api/config`, `/api/auth/` e `/health`, e ha um teste que congela a lista).
  Um teste varre TODAS as rotas `/api/*` e falha se alguma responder sem sessao.
- **`_auth_ativa()` tem um marcador em disco** (`DATA_DIR/.auth_ativa`) alem do
  banco. Sem ele havia um buraco: com o banco fora do ar, um container novo teria
  de escolher entre destrancar a API ou trancar toda instalacao que nunca quis
  auth (inclusive os testes, que nao montam banco). O banco e a autoridade; o
  arquivo e o piso -- uma vez trancado, nao destranca por falha de leitura.
- **Login nao diz se o e-mail existe**, e gasta um scrypt mesmo quando nao
  existe, para que a resposta nao seja visivelmente mais rapida.
- **`/mcp` fica FORA de `/api/` e e protegido de forma TRANSITIVA**: cada
  ferramenta chama de volta a mesma app por `ASGITransport`, e essa chamada
  passa pelo middleware. Medido, nao assumido -- ha teste.

### O tenant vem da sessao (`db._tenant_atual`, Fase 4 bloco 4.2)

`db.tenant()` sem argumento deixou de significar "o tenant fixo" e passou a
significar **o tenant da requisicao em curso**. Os 22 sitios de chamada em
`app.py`, `publish_queue.py` e `job_registry.py` nao mudaram uma linha -- que e
o que o docstring de `db.tenant()` previa desde a Fase 0.5.

- **E `ContextVar` e nao parametro, e a escolha foi contada.** Enfiar um
  `tenant_id` em 22 chamadas seria 22 lugares para acertar e, pior, 22 onde
  esquecer **nao da erro**: a chamada esquecida continua respondendo e passa a
  ler o tenant errado em silencio. Com o contexto, o sitio esquecido fica certo
  por omissao.
- **A isolacao inteira depende de um detalhe do Starlette**: um `ContextVar`
  posto no middleware tem de valer dentro do endpoint. Se uma versao futura
  rodar `call_next` numa tarefa que nao herda o contexto, o default vira o
  tenant errado -- sem erro e sem log.
  `test_o_contexto_atravessa_o_middleware` e o alarme. Nao apagar.
- **O worker da fila NAO herda o contexto**: ele roda depois da resposta. O
  tenant viaja dentro do proprio job (`jobs[id]['tenant_id']`), e o
  `run_job_wrapper` o repoe antes de qualquer coisa. Sem isso, todo job
  gravaria `sources`/`jobs`/`clips` no self-host.
- **Tres lugares guardam o tenant de um job**, e cada um cobre um buraco do
  outro: o dict em memoria (some no restart), o manifesto de resume (some
  quando o job termina) e o arquivo `.tenant` na pasta (fica). E o mesmo papel
  do `.owner` que o upstream ja escrevia.
- Um job ou manifesto anterior a este bloco cai no self-host: era o unico
  tenant que existia quando foi escrito, e chutar outro seria inventar dono.

### Fila e arquivos isolados por tenant (Fase 4 bloco 4.3)

O criterio de pronto da fase: "uma segunda conta usa o sistema sem ver nada da
primeira". O 4.2 cuidou dos dados; aqui e o que mais aparece na tela.

- **A guarda mora em `_assert_job_owner`**, que `/api/status`, cancelar, apagar,
  baixar tudo e os endpoints de edicao **ja chamavam**. Somar a checagem de
  tenant la protege os nove de uma vez, e o endpoint novo nasce protegido.
  `test_todo_endpoint_de_job_recusa_o_vizinho` cobra isso de todos.
- **404, nunca 403.** 403 confirma que o id existe, e quem sonda ids alheios ja
  ganhou metade da resposta com isso.
- **Os bytes de `/videos/` tem porta propria**, porque um `<video src>` nao
  manda cabecalho `Authorization`: vale a sessao **ou** `?mt=<token>`, um
  portador curto que o painel pendura na URL (o `RestoringStaticFiles` ja
  descrevia essa pendencia no docstring dele). O token carrega o **tenant** e
  nao o usuario -- o dono do arquivo e o tenant. E nao e a sessao de 30 dias na
  query, que vazaria para log de acesso, `Referer` e historico.
- **O frontend monta a URL num lugar so** (`config.js:getApiUrl`). Se cada
  componente montasse a sua, o que esquecesse o token nao tocaria o video -- e o
  bug pareceria "o clipe sumiu", nao "faltou autorizacao".
- **`auth.segredo_texto()`, nunca `segredo_de_sessao().decode("utf-8",
  "ignore")`.** Os 32 bytes sao aleatorios e o `ignore` DESCARTA os que nao
  formam UTF-8: medido, sobram 13 a 21 caracteres. A chave encolhe e envieza
  sem quebrar nada -- so protege menos do que parece.
- **O arquivo do segredo e base64, e o `.strip()` da leitura depende disso.**
  A primeira versao gravava `secrets.token_bytes(32)` cru e lia com
  `.read().strip()` -- mas `bytes.strip()` come espaco em branco ASCII, e 6 dos
  256 valores sao exatamente esses: **4,7% dos segredos** (medido em 200 mil
  sorteios) comecam ou terminam com um deles, e ai quem sorteou assina com 32
  bytes e quem reinicia le 31. E o "segredo novo a cada restart" que a funcao
  existe para impedir, so que uma instalacao em 21 e sem uma linha de log; num
  deploy rolante, as duas instancias dividem o volume e discordam da chave.
  O CI pegou uma vez (run 43). Arquivo antigo de bytes crus continua valendo
  **inteiro**, sem `strip`; texto escrito a mao continua perdendo o `\n` final.
- **`/thumbnails/` continua aberto**, e e limitacao conhecida: as sessoes de
  thumbnail nao tem carimbo de tenant, e o upstream as serve publicamente de
  proposito. Fecha-las exige carimba-las primeiro.

### Agendador com jitter (`scheduler.py`, Fase 4 bloco 4.4, ADR-007)

Fecha a decisao em aberto §10.2. `POST /api/agendar` espalha os cortes de um
projeto pelas proximas janelas; um laco no lifespan publica o que venceu.

- **Os numeros:** 3/dia, janelas 11h/15h/19h, espacamento minimo de 3 h, jitter
  de ±25 min. O 3/dia e o unico que o plano corrobora duas vezes (a conta do §1
  e a proposta do ADR-007). O teto duro e a cota de envio do YouTube (100/dia
  desde a 7.3a; eram 6 pela regra antiga), e o agendador nunca o ultrapassa.
  Os tres primeiros sao **defaults configuraveis** -- calibrar horario exige
  retencao medida, que e a Fase 5. **Desde a 7.3a a agenda e por conta e o
  post atrasado tem trava**: ver "A 7.3a no motor", na Fase 7. **Desde a 7.5
  as janelas e o por-dia sao do CANAL** (os daqui viram o padrao de quem nao
  escolheu) e valem no fuso de quem usa: ver "A automacao por canal".
- **`JITTER_MINIMO_MIN` (5) e piso NAO configuravel.** Pedir zero nao desliga o
  jitter, so o reduz ao piso, com uma linha no log. A alternativa e um
  agendador que um dia roda com zero -- e a assinatura que o §1 manda evitar
  volta sem ninguem decidir que volta.
- **Jitter primeiro, espacamento depois.** Ao contrario, duas janelas a uma
  hora com jitter de -25 e +25 terminariam a 10 min uma da outra: o jitter
  destruindo a regra que o espacamento existe para manter.
- **Nada no passado**: uma janela que ja passou vai para amanha. Agendar para
  tras publicaria tudo de uma vez no primeiro tique, que e o oposto de espacar.
- **`scheduled_at` nulo x preenchido distingue as duas esperas** sem status
  novo: nulo e a fila manual (esperando uma pessoa), com data e a agendada
  (esperando a hora).
- **`publish_queue.reservar()` e um UPDATE condicional**, nao um leia-e-escreva:
  durante um deploy ha duas instancias com o mesmo banco e o mesmo laco, e a
  unicidade `(corte, conta)` nao pega esse caso porque a linha e a mesma.
- **O laco repoe o tenant antes de ler qualquer coisa.** Ele e do servidor e
  atravessa tenants; sem repor, `db.tenant()` nao reclama -- devolve None, e a
  publicacao morre dizendo "corte nao encontrado".
- O painel mostra a agenda **antes** de agendar: descobrir a que horas o sistema
  publicou depois do post e tarde para discordar.

### Calibracao: rubrica x resultado (`calibracao.py`, Fase 5 bloco 5.2)

`GET /api/calibracao` cruza `clips.score` (o que o modelo previu, desde o bloco
3.3) com `metrics` (o que deu, desde o 5.1). E o proposito declarado da fase.

- **Abaixo de `MINIMO_PARA_CORRELACAO` (10) o relatorio NAO publica
  coeficiente.** Com poucos cortes, um rho alto acontece por acaso com
  frequencia -- e uma vez escrito, vira a razao de alguem mexer nos pesos. E o
  mesmo movimento que o ADR-006, o pre-filtro e o `layout_picker` recusaram. Os
  dados crus saem de qualquer jeito: olhar e honesto, afirmar nao.
- **Spearman, e nao Pearson.** A pergunta e sobre ORDEM ("o corte que o modelo
  achou melhor rendeu mais?"). Um modelo que acerta o ranking inteiro mas
  comprime os scores entre 70 e 85 teria Pearson baixo e e exatamente o que
  queremos.
- **Empate recebe posto medio.** Sem isso, tres cortes com score 80 receberiam
  postos 1, 2 e 3 numa ordem arbitraria, e o coeficiente passaria a medir a
  ordem de insercao no banco.
- **Sem variacao devolve None, nunca zero.** Zero seria a afirmacao "medimos e
  nao ha relacao"; None e "nao da para afirmar".
- **Vale a leitura MAIS RECENTE de cada publicacao**, porque `metrics` e serie
  temporal: somar todas contaria o mesmo video uma vez por coleta e daria peso
  maior ao que foi publicado ha mais tempo.
- O contraste entre faixas de score e o que o **ADR-006** espera para fechar o
  piso -- e o relatorio diz que ele so vale quando a amostra por faixa deixar
  de ser um punhado.

### Onde vai o tempo (`timings_report.py`, Fase 5 bloco 5.3)

`GET /api/tempo` agrega os `timings_json` dos jobs. O `job_metrics` media por
estagio desde a Fase 0.5, mas ninguem lia isso ENTRE jobs -- cada execucao
imprimia o proprio resumo no log e o numero morria ali.

- **Mede, nao conserta.** Diante de "esta lento" a tentacao e abrir o `main.py`
  e procurar o culpado. As observacoes apontam para coisas VERIFICAVEIS ja
  escritas neste repositorio (o `WHISPER_DEVICE` que cai para CPU em silencio,
  o teto de cortes do ADR-006, a rota de proxy), nunca para uma conclusao que
  ninguem mediu. Sem estagio dominante, ele **nao inventa culpado**.
- **`fator_tempo_real` = parede ÷ duracao da fonte.** E a unica grandeza que
  responde "esta lento" sem depender de quao longo era o video. Sem a duracao
  da fonte e `None`, nunca 1,0.
- **Os estagios saem na ordem do PIPELINE, nao do tamanho** -- ler na ordem em
  que acontece e o que deixa ver onde ele engasga.
- **`fora_de_estagio_seconds`**: o tempo de parede que nao esta em estagio
  nenhum (espera na fila, subida do subprocesso, pedaco sem instrumentacao).
  Sem essa linha ele e invisivel: cada estagio parece pequeno e nada explica
  por que.
- **Le banco E sidecar, casando por `job_id`.** O sidecar
  `<base>.timings.json` existe desde a Fase 0.5; a coluna so desde o bloco 3.3 --
  so os dois juntos cobrem as primeiras execucoes, que sao justamente as que
  ninguem mediu. Casar por id e nao por contagem: o mesmo job somado duas vezes
  dobra a parede e corta o fator pela metade.

### O instrumento media errado, e errava para o lado pior (16-set-2026)

Primeiro passo de "atacar a lentidao", antes de tocar no pipeline. Dois
defeitos no `job_metrics`, e o pior deles e que **se cancelavam**, entao o
`/api/tempo` respondia plausivel e errado.

- **O laco de cortes e paralelo e o coletor somava.** `CLIP_WORKERS` (3 por
  padrao) workers mediam o MESMO estagio, e cada um somava a propria duracao:
  um render de 200 s de parede gravava 600 s. A soma dos estagios passava da
  parede do job, as fatias somavam mais de 100% e o `fora_de_estagio` ficava
  negativo -- **silenciado por um `max(0, ...)`**. E como o relatorio acusa o
  primeiro estagio acima de 50% **na ordem do pipeline**, quem levava a culpa
  era a transcricao, com um paragrafo sobre conferir a GPU, enquanto o render
  era o bloco maior. Um instrumento que aponta o culpado errado e pior que
  nenhum.
- **Metade do render nao era medida.** O `with stage("05_06_render")` fechava
  logo depois do `render_clip`; marca d'agua, hook grounding (uma chamada de
  LLM por corte), gancho e legenda -- cada um um encode inteiro do clipe --
  rodavam fora de estagio nenhum e caiam no `fora_de_estagio` que o item
  acima ja zerava.

O conserto:

- **`seconds` e OCUPADO, `wall_seconds` e PAREDE.** Os dois sao uteis: o
  primeiro e trabalho gasto (CPU-segundos), o segundo e o que a pessoa
  esperou. A parede e a **uniao dos intervalos**, contada na entrada -- `n`
  conta quantos estao abertos com aquele nome e o trecho so entra quando o
  ultimo fecha. Nos quatro estagios sequenciais as duas coincidem.
- **A pilha de atribuicao de tokens e thread-local.** Era global, e num pool
  isso creditava a chamada de LLM de um worker ao estagio que outro tivesse
  deixado no topo -- qual deles dependia do escalonador.
- **`substage()` mede sem anunciar.** O marcador do stdout e a BARRA do
  painel, e `_stage_view` devolve `stage_index` 0 para qualquer nome fora de
  `PIPELINE_STAGES`, ou seja, a barra volta ao comeco. Medicao fina nao pode
  custar isso. O laco de cortes ganhou seis: corte, reenquadra, marca d'agua,
  hook grounding, gancho, legenda.
- **O relatorio DENUNCIA o dado antigo** em vez de esconder: quando a soma
  nao cabe na parede, ele diz que aquele job foi medido antes do conserto e
  que a ordem de culpa nao vale. Cai para `seconds` quando falta
  `wall_seconds` -- o sidecar que ja esta em disco nao tem o campo.
- `tests/test_render_instrumentado.py` le a arvore sintatica e falha se um
  passe do corte voltar a rodar fora da medicao; com o `main.py` de antes ele
  nomeia os quatro. O teste da uniao de intervalos usa **relogio falso**, nao
  `sleep`: trocando `job_metrics.time`, nunca `job_metrics.time.time`, que e o
  modulo global.

### `python diagnostico.py`: medicao e ambiente na mesma frase

O relatorio do 5.3 sabe dizer QUAL estagio dominou e termina mandando conferir
a GPU **a mao**. Aqui a conferencia e feita, e a conclusao so existe com as
**duas metades**: "a transcricao e 70% do tempo" nao e defeito num video muito
falado, e "o whisper esta em CPU" e apenas verdade numa maquina sem placa --
juntas, viram um proximo passo.

- **Dois padroes que ninguem escolheu, e nenhum grita.** `WHISPER_DEVICE` nasce
  `cpu` e `FFMPEG_ENCODER` nasce `x264`. O segundo pesa mais do que parece: a
  cadeia de um corte e corte -> reenquadra -> [marca] -> [gancho] -> legenda,
  ou seja **3 a 5 encodes do mesmo clipe**, os dois primeiros a `-crf 18`.
- **"Nao deu para saber" nunca sai como "sim".** As sondagens devolvem `None`
  fora do container (o `ctranslate2` nao importa, o ffmpeg pode nao existir), e
  um `else` que juntasse `None` com `True` afirmaria que a placa esta em uso
  justamente quando ninguem olhou. Ha teste parametrizado para isso.
- **A placa e perguntada ao `ctranslate2`**, que e quem o faster-whisper usa;
  `torch.cuda.is_available()` responde por outra biblioteca. E o nvenc e
  perguntado a sonda do proprio `ffmpeg_utils`, nao a `ffmpeg -encoders`, que
  lista o encoder compilado mesmo sem driver para ele.
- **Le sidecar, nao banco**: o sidecar existe em todo job desde a Fase 0.5 e
  nao exige levantar o engine async num CLI. O `/api/tempo` junta os dois e
  continua sendo o caminho do painel, para o historico inteiro.
- `conclusoes()` e funcao pura sobre dois dicts, entao o CI exercita a conta
  sem GPU, sem ffmpeg e sem job.
- **`caminho_da_gpu()` diz ONDE a corrente arrebentou, nao apenas que
  arrebentou** (17-set-2026). Era o unico buraco que restava: o diagnostico
  respondia `placa p/ o whisper: nao` e as duas causas possiveis tem o mesmo
  sintoma e correcoes de custo muito diferente -- imagem sem as libs de CUDA
  pede `reconstruir.bat` (15 a 40 min), placa nao reservada pede
  `subir.bat` (segundos) -- os dois descobrem a placa sozinhos desde
  22-set-2026. Escolher entre as duas era cara ou coroa, e a coroa custava 40
  minutos.
  - **A imagem e sondada pelo `LD_LIBRARY_PATH`**, cujo comentario no
    Dockerfile diz, com estas palavras, que os caminhos "simplesmente nao
    existem em imagens CPU". A lista vem dele, entao a sonda continua certa se
    o Dockerfile mudar os caminhos. Pasta vazia conta como ausente: o `pip
    install` cria a pasta COM arquivos.
  - **O driver e sondado pelo `nvidia-smi` e pelos nos de dispositivo**,
    incluindo `/dev/dxg` -- no Docker Desktop com WSL 2 o no e esse, e olhar so
    `/dev/nvidia0` daria `nao` numa maquina Windows funcionando.
  - **E a unica conclusao que sai sem medicao**, e por isso e CONDICIONAL: o
    container nao sabe se a maquina tem placa. A regra das duas metades existe
    para nao prescrever mudanca no que talvez esteja certo -- "a corrente
    arrebentou aqui" e fato observado, nao palpite. Antes disto, um container
    sem placa nenhuma respondia so "rode um video e volte", mandando esperar
    uma medicao para descobrir o que ja estava na tela.
- **O `motivo_do_nvenc` le o erro que a sonda do pipeline joga fora**
  (17-set-2026). `ffmpeg_utils._probe_nvenc` manda o stderr para `DEVNULL` de
  proposito -- ela responde um booleano e roda antes de cada encode, nao pode
  poluir o log de todo job. Mas `nvenc: nao` sozinho manda adivinhar, e
  "libnvidia-encode ausente" (comum no Docker Desktop com WSL 2: o CUDA passa e
  o NVENC nao) e "sem sessao livre na placa" nao tem o mesmo conserto. O
  diagnostico reexecuta a MESMA sonda capturando o stderr.
  - **`ffmpeg_utils.comando_da_sonda_nvenc()` e a definicao unica.** Duas
    copias do comando divergem no dia em que uma delas mudar, e ai o motivo
    passa a explicar outra coisa. Ha teste lendo a fonte.
  - **Erro fora da lista conhecida sai CRU**, na ultima linha do ffmpeg.
    Inventar explicacao para erro que ninguem viu e o oposto do que este modulo
    faz.
  - **Cobra so quem PEDIU**: com `FFMPEG_ENCODER=x264` o libx264 e escolha, nao
    queda. Com `auto`/`nvenc` e expectativa nao cumprida em silencio, e o preco
    e todo encode da cadeia de um corte na CPU.

### Coletor de metricas (`metrics_collector.py`, Fase 5 bloco 5.1)

A tabela que a §7 chama de "mais valiosa do projeto" deixou de ser vazia.

- **Coletar exige escopo que o upload deliberadamente nao pediu**, e a saida
  NAO foi ampliar o token de publicacao: e um segundo consentimento, so de
  leitura, noutro endereco de cofre (`youtube-metrics/<handle>`, emitido por
  `python youtube_oauth.py --leitura`). Duas credenciais pequenas em vez de uma
  grande. Ha teste garantindo que `youtube_oauth.ESCOPO` continua sendo so
  `youtube.upload` -- "a Fase 5 precisou" e o tipo de motivo que desfaz uma
  decisao boa sem ninguem notar.
- **`metrics` e serie temporal, nao cache**: cada coleta ACRESCENTA linha. A §7
  poe `collected_at` e nao poe unicidade por publicacao exatamente por isso.
- **None nao e zero**, nos tres lugares: parse de views, parse de retencao e a
  regra de nao gravar linha sem numero nenhum.
- **A retencao e lida pelo NOME da coluna**, nunca pela posicao: a ordem muda
  com a lista de metricas pedida, e ler pela posicao gravaria views no campo de
  retencao sem dar erro.
- O `videos.list` custa 1 unidade e e debitado do mesmo teto de 10.000/dia, com
  `upload=False` para nao mentir no contador de uploads.

### Fluxo de git

Desenvolvimento em `main`. O upstream fica como remote
`upstream`; correcoes de terceiros chegam por `git fetch upstream` e merge --
por isso as alteracoes proprias ficam atras das interfaces (`SourceAdapter`,
`Publisher`, `FaceTracker`) em vez de espalhadas no codigo herdado.

---

## Project Overview

OpenShorts is an AI-powered vertical video generator that transforms long YouTube videos or local uploads into viral-ready short clips (9:16 format) for TikTok, Instagram Reels, and YouTube Shorts. Uses Google Gemini 3.1 Flash-Lite (`gemini-3.1-flash-lite`, overridable with `GEMINI_MODEL`) for viral moment detection and title generation.

## Development Commands

### Local Development (Docker)
```bash
docker compose up --build   # Build and run full stack
```
- Backend: http://localhost:8000 (FastAPI/Uvicorn)
- Frontend: http://localhost:5175 (Vite proxies API calls to backend)

### Frontend Only (Dashboard)
```bash
cd dashboard
npm install
npm run dev       # Dev server with HMR (port 5173)
npm run build     # Production build
npm run lint      # ESLint (strict, --max-warnings 0)
```

### Backend Only
```bash
pip install -r requirements.txt
uvicorn app:app --host 0.0.0.0 --port 8000
```

## Architecture

### Core Processing Pipeline
1. **Ingest** - YouTube download (yt-dlp) or local upload
2. **Transcription** - faster-whisper with word-level timestamps
3. **Scene Detection** - PySceneDetect for segment boundaries
4. **AI Analysis** - Gemini identifies 3-15 viral moments (15-60 sec each)
5. **FFmpeg Extraction** - Precise clip cutting
6. **AI Cropping** - Vertical reframing with subject tracking
7. **Effects/Subtitles** - Optional AI-generated FFmpeg filters
8. **Hook Overlay** - Text overlays with styled fonts

(Os passos 9 a 11 do upstream -- dublagem ElevenLabs, backup em S3 e
distribuicao via Upload-Post -- foram removidos na Fase 0.3. A publicacao
propria entra na Fase 3.)

### Key Files
| File | Purpose |
|------|---------|
| `main.py` | Core video processing: transcription, scene detection, clip extraction, vertical reframing |
| `app.py` | FastAPI server with async job queue and REST endpoints |
| `editor.py` | Gemini AI integration for dynamic video effects (FFmpeg filter generation) |
| `hooks.py` | Hook text overlay generation with font rendering |
| `subtitles.py` | SRT generation, FFmpeg subtitle burning, and dubbed video transcription |
| `dashboard/src/App.jsx` | O esqueleto do painel: sessao, navegacao, avisos e qual pagina (`dashboard/src/pages/`) abre, pelo endereco |

### Sem superficie de SEO (ADR-009)

O upstream mantinha um gerador de SEO em tempo de build (`vite-plugin-seo.js`)
que injetava a home visivel a crawler dentro do `#root` e emitia as paginas
estaticas, o `sitemap.xml` e o `llms.txt`. **Removido inteiro.** Isto e uma
ferramenta self-hosted que atende em localhost: nao ha crawler para indexar, e
o que havia descrevia e apontava para o produto comercial do upstream.

Nao reintroduzir: nem `public/sitemap.xml`, nem meta de Open Graph com
`openshorts.app`, nem o fallback de landing no `#root`. Se um dia este projeto
tiver um site, ele nasce escrito para ele.

### Cómo se elige el layout

`POST /api/process` acepta `layouts`: una lista (JSON) o cadena separada por
comas con `auto`, `split`, `screencast`, `speaker_cut`, `punch_in` y `none`.
Cada nombre enciende su variable de entorno para **ese** trabajo
(`app.py:layout_env`); `none` apaga el picker aunque prod corra con
`AUTO_LAYOUT=1` (recorte simple y nada más). Sin `layouts` manda el env del
despliegue, que desde el 25-ago-2026 es `AUTO_LAYOUT=1`. El dashboard lo expone
en opciones avanzadas ("vertical layout": auto / split / screencast / none,
`MediaInput.jsx`, recordado en `localStorage.os_layout`).

`auto` activa `layout_picker.py`: **una** llamada a Gemini por vídeo de origen
(no por clip) que elige entre `none` / `screencast` / `split`. Medido sobre el
corpus de 48 contra etiquetas revisadas a mano: 94% / 92% / 96% en tres pasadas,
con 0-1 falsos positivos sobre los 28 clips que no deben tocarse, y solo 2 clips
que cambian de respuesta entre pasadas.

**Manda 12 fotogramas a 1024px, no el vídeo.** Gemini factura vídeo a ~300
tokens por segundo: una hora de fuente son ~1,08M de tokens (no cabe en una
ventana de 1M) y una subida de 1-2 GB para recibir una palabra. Doce fotogramas
cuestan ~3k tokens **dure lo que dure la fuente**, que es lo que hace viable
esto con los podcasts de una hora que entran de verdad. La resolución importa y
el número de fotogramas no: a 640px detecta 15 de 20 (una hoja de cálculo es
ilegible), a 1024px sube a 17, y pasar a 24 fotogramas lo empeora. A 1024px la
diferencia con mandar el vídeo entero cae dentro de la varianza que ya tiene el
propio modo vídeo, a 2,2 s por clip en vez de ~15 s.

Lo que hace que funcione, y que conviene no deshacer: se le pide una **decisión
entre opciones cerradas**, no una medida. Los cuatro intentos anteriores (Canny,
MSER, cobertura temporal, anchura) le pedían un número y ninguno separó una hoja
de cálculo de un marcador de esquina. La varianza que este repo atribuía a
Gemini era de las medidas continuas, no del modelo.

`layout_picker.apply()` sólo **añade**: una elección explícita del usuario nunca
se desactiva porque el modelo diga `none`.

### Hook grounding for on-screen clips (`hook_grounding.py`)

The hook and title come from the detail pass, which only reads the
transcript, so on a clip whose meaning is on the screen (a settings dialog,
a spreadsheet) they summarise the video's topic instead of naming what is
shown. After the render, if the `<clip>.layout.json` sidecar says at least
25% of the clip is `screencast` / `wide` / `inset` (plus `general` when the
layout picker called the video a screencast: a face-less scene there is a
slide or a dialog, not a group shot), three frames from those
stretches at 1024px plus the clip's own words go to Gemini
(`GroundedHook`) and `viral_hook_text` / `video_title_for_youtube_short`
are rewritten in place before `auto_hook_clip` burns them; the originals
stay under `hook_grounding.before`. Gemini-only (frames): with just a local
LLM it logs one line and keeps the transcript hook. `HOOK_GROUNDING=0`
disables it. The detail prompt itself now carries the rule "about this
moment, not the video", which is the cheap half of the same fix.

### Local LLM for the moment picker (`llm_backend.py`)

`LLM_BASE_URL` (+ `LLM_MODEL`, `LLM_API_KEY`) routes the two transcript
passes of `get_viral_clips` to any OpenAI-compatible `/chat/completions`
instead of Gemini; the response is validated with the same pydantic schemas
Gemini enforces server-side, so `main.py` sees one shape. `main.score_batch_size`
drops to 3 windows per call there (local contexts are 4-8k; a truncated
prompt scores garbage silently). Self-host `/api/process` then accepts a
request without `X-Gemini-Key` and `/api/config.localLlm` tells the dashboard
not to demand one. Frame-based stages (`layout_picker`, `screencast_layout`,
`get_visual_clips`) stay on Gemini and degrade as they always did without a
key. Never wired in cloud mode: `BILLING_ENABLED` ignores it.

### Thumbnail Studio (`thumbnail.py`, `/api/thumbnail/*`)

Titles come from the transcript plus 10 frames at 1024px, never the whole
video (same reasoning as the layout picker: an hour of video is ~1M tokens for
a text task). Two calls: a 25-title brainstorm across fixed styles, then a
critic that scores, dedupes by angle and returns 10, each paired with a 1-4
word `thumbnail_text` that complements the title rather than repeating it.
Rules baked in: payoff inside 50 characters (phones cut there), keyword in the
first 3 words, same language as the transcript. Text model is
`GEMINI_MODEL_THUMBNAIL` (default `gemini-3.7-flash`), deliberately not
`GEMINI_MODEL`: flash-lite is fine for a closed-choice layout pick and visibly
worse at creative titles. Image model is `GEMINI_IMAGE_MODEL` (default
`gemini-3.1-flash-image`).

Thumbnails are `count` **different concepts**, not one prompt repeated: a text
call designs each (hook text, side for the text, palette, scene prompt), then
one image call per concept in parallel. By default (`burn_text=true`) the
image model is told to leave that side as negative space and PIL sets the text
in Anton with a black stroke, so accents and spelling are never wrong; the
`AI painted` toggle lets the model render the text itself. Every output is
cover-cropped to 1280x720 and saved under YouTube's 2 MB limit.
`GET /api/thumbnail/frames/{session}` scores sampled frames by face area and
sharpness (MediaPipe + Laplacian), keeps them spread across the runtime, and
the dashboard offers them as the person reference so the thumbnail shows the
creator instead of a stranger; an uploaded face photo still wins.

### Video Reframing Modes

**A source already shot vertical is passed through untouched.**
`reframe_v2.source_already_fits()` gates it: every layout below reorganises the
frame to buy back width the crop threw away, and on a 9:16 upload there is none
to buy. GENERAL was the visible failure — its 0.42 height ratio, which buys
presence on a landscape source by overflowing the sides, scaled a 1080x1920
source down to a 453px sliver floating over a blurred copy of itself, and the
scene classifier routes every face-less shot (a slide, a screen recording) there.
So the picker is skipped (one Gemini call saved per upload), the classifier is
skipped, and every scene renders TRACK, whose crop is the whole frame.
`general_filtergraph` additionally floors the foreground at the height where the
source fills the output width, so the editor's explicit GENERAL override on a
portrait clip cannot reproduce the shrink either.

- **TRACK Mode** (single subject): MediaPipe face detection + YOLOv8 fallback with "Heavy Tripod" stabilization
- **GENERAL Mode** (groups/landscapes): Blurred background layout preserving full width
- **SPLIT Mode** (two-shot conversation, `split_layout.py`): both speakers stacked
  in half-frames. Off by default (`SPLIT_LAYOUT=1`); v2 engine only, so a
  fallback to the v1 loop silently renders GENERAL instead. It upgrades scenes
  the classifier already sent to GENERAL, never TRACK ones, and needs both faces
  visible **in the same frame** for at least half the sampled frames — that is
  what separates a real two-shot from a plano/contraplano, where stacking would
  show the same person twice. `SPLIT_TIGHTNESS` (default 0.8) trades a little
  upscale for keeping the other speaker out of each half. Captions on a SPLIT
  stretch sit on the seam between the halves (`{\an5}` per word event in
  `subtitles.generate_ass`), the one place they cover nobody; the render
  records which stretches are stacked in a `<clip>.layout.json` sidecar
  (`layout_ranges.py`) and every metadata writer copies it into the clip's
  `layout_ranges`, so `/api/subtitle` finds it after a restyle too. The fast
  rerender (cut without reframe) carries the canonical clip's ranges through
  the new cut (`layout_ranges.remap`, in `recut.perform_recut`). Only the
  ASS path can do this; SRT burns keep one alignment for the whole file.
- **SCREENCAST / WIDE Modes** (`screencast_layout.py`, `SCREENCAST_LAYOUT=1`):
  for scenes whose meaning lives outside the centre. Gemini reports each range's
  **width_fraction**, and that is the gate — coverage was tried before and did
  not separate a spreadsheet from a corner ticker, while width does (a bug spans
  ~15% and survives any crop, a spreadsheet spans ~100% and cannot). Content
  narrower than 0.5 moves nothing. Between 0.5 and 0.85 there is room beside the
  content, so SCREENCAST stacks it over the presenter. Above 0.85 the presenter
  is composited **on top of** the content and stacking would show it twice, so
  those scenes get WIDE: the GENERAL layout with side-cropping disabled.
- **INSET Mode** (`camera_inset.py`): pantalla a ancho completo arriba, el
  recuadro de la webcam ampliado abajo. Para el caso de una sola fuente con la
  cámara compuesta en una esquina (OBS, VOD de stream). Se encadena detrás de
  la decisión `screencast`, **no** se le pregunta a Gemini: ofrecido como cuarta
  opción respondió `screencast` en los 5 clips que tienen recuadro, en dos
  pasadas, y la exactitud global cayó de 92% a 83-85%. El detector geométrico
  encuentra esos 5 sin falsos positivos. Los tres filtros que hacen falta, cada
  uno pagado con una iteración: sujeto **pequeño**, **descentrado en
  horizontal** (una cara de talking head está centrada aunque esté alta), y
  **quieto entre muestras** (3-11px frente a 316px de una persona real).
- **ALTERNATE Mode** (`active_speaker.py`, `SPEAKER_SIGNAL=1` + `SPEAKER_CUT=1`):
  hard cuts to whoever is talking, rendered through the TRACK path as a
  trajectory with jumps. `SPEAKER_SIGNAL=1` alone just gates SPLIT on both people
  actually speaking. Mouth activity **must** be normalised per speaker before
  comparing (`normalise_activity`): raw frame-difference magnitude scales with
  local contrast and lighting, and on a real two-shot it handed one speaker
  90-100% of the scene.
- **Punch-in** (`punch_in.py`, `PUNCH_IN=1`): not a layout. A ~12% push on the
  clip's beats, riding the TRACK path by widening its per-frame crop command
  from x-only to w/h/x/y. Beats currently come from the audio envelope;
  `emphasis_times` is a plain list of seconds so the transcript's hook words can
  replace it without touching the module.

### Key Classes
- `SmoothedCameraman` - Stabilized camera movement with safe zone logic (prevents jitter)
- `SpeakerTracker` - Prevents rapid speaker switching, handles temporary occlusions

### API Endpoints
| Method | Route | Purpose |
|--------|-------|---------|
| POST | `/api/process` | Submit video for processing (7.2: `remover_silencios`, `estilo_legenda`, `modelo_ia`, `emojis`) |
| GET | `/api/status/{job_id}` | Poll job status and logs (7.2: `cortes`, `previsao`, `sem_previsao` -- o carregamento) |
| POST | `/api/edit` | Apply AI video effects |
| POST | `/api/subtitle` | Generate and apply subtitles (auto-transcribes dubbed videos; 7.2: `emojis`) |
| POST | `/api/hook` | Add text hook overlays |
| POST | `/api/auth/bootstrap` | Da senha ao dono que ja existe (uma vez so) |
| POST | `/api/auth/login` | Entra e devolve o token |
| GET | `/api/me` | Quem sou eu |
| GET/POST | `/api/usuarios` | Contas da instalacao (criar: so o dono) |
| GET/POST/DELETE | `/api/contas` | Contas de plataforma (Fase 3) |
| POST | `/api/publicar` | Publica cortes de um projeto numa conta, ou no canal inteiro (um galho por conta) |
| GET | `/api/publicacoes` | A fila: o que subiu e o que espera a mão |
| POST | `/api/publicacoes/{id}/publicado` | "Já publiquei", com o link do post |
| POST | `/api/publicacoes/{id}/tentar` | A que falhou, ou a que foi tirada, volta para a fila; tirar (e pular) e o DELETE |
| GET | `/api/publicacoes/pacote` | O ZIP do dia: cortes + legendas prontas (o video longo so no do YouTube) |
| GET/POST | `/api/agenda`, `/api/agendar` | A agenda em vigor (`?canal=` a de um canal), e agendar um projeto numa conta ou no canal |
| GET/POST | `/api/metricas`, `/api/metricas/coletar` | As leituras coletadas (as três plataformas), e "medir agora" |
| GET | `/api/tempo` | Onde vai o tempo de processamento |
| GET/PUT | `/api/avisos` | Os avisos no celular (7.11): a configuracao (sem o token), os tipos, os da semana e o vigia; salvar |
| POST | `/api/avisos/sortear`, `/api/avisos/testar` | Sorteia o topico (o primeiro liga os avisos); manda um aviso de teste agora |
| GET | `/api/saude` | A saude de cada conta, em codigos (`saude.py`) |
| GET/POST | `/api/backup`, `/api/backup/agora`, `/api/backup/baixar` | As copias (7.12): a lista e o estado; fazer uma agora; baixar uma (sempre sem as chaves). So o dono da instalacao |
| PUT/GET | `/api/backup/fora`, `/api/backup/lugares` | O segundo lugar: a pasta e o que vai para la; as nuvens e os discos sugeridos |
| POST | `/api/backup/conferir`, `/enviar`, `/restaurar`, `/desistir` | Voltar para uma copia: olhar antes, mandar um .zip, voltar (202, e o motor reinicia), desistir |
| GET/POST | `/api/backup/conferencia` | A lista que solta os posts depois de uma volta |
| GET/POST | `/api/backup/projetos` | Trazer de volta os projetos guardados no segundo lugar |
| GET | `/api/uso` | Uso e limites do dia: IAs, cota do YouTube, criacao por IA, avisos e disco |
| GET | `/api/calibracao` | O que a rubrica do modelo acertou (por canal e plataforma, `?canal=&plataforma=`) |
| GET | `/api/analises`, `/api/analises/canais`, `/api/analises/hoje` | As análises de um canal (ou de todos, por plataforma), os canais lado a lado e os números do dia |
| POST | `/api/asr/aquecer` | Sobe o modelo de transcricao na placa (o painel chama enquanto aberto) |
| GET/POST | `/api/aplicativos` | O cadastro do aplicativo de quem usa, do Google e do TikTok (nunca devolve o segredo) |
| POST/DELETE | `/api/contas/{id}/conectar`, `/api/contas/{id}/conexao` | "Conectar" uma conta do YouTube ou do TikTok (publicar ou medir), e desconectar |
| POST | `/api/contas/{id}/token` | O token de medir do Instagram, colado (conferido com o Instagram antes de guardar) |
| GET `/`, POST `/api/oauth/volta` | a volta da autorizacao | Pela raiz do motor (site) ou pelo painel do Docker |
| POST | `/api/motor/atualizar` | O botao "atualizar agora": Docker avanca a `main` e reinicia; ajudante troca de versao |
| GET/POST | `/api/chaves` | As chaves de IA coladas nas Configuracoes (nunca devolve a chave inteira) |
| GET/POST/PATCH/DELETE | `/api/canais`, `/api/canais/{id}` | Os canais (Fase 7): nome, nicho, avatar, contas ligadas, aprovacao |
| PUT | `/api/jobs/{id}/canal` | Poe (ou tira) um projeto num canal |
| GET/PUT | `/api/canais/{id}/receita` | A receita do canal (7.5): de onde vem o video e como editar, com o estoque e a agenda; `?tipo=ia` e a receita de IA (7.7) |
| POST | `/api/canais/{id}/receita/buscar`, `/api/canais/{id}/receita/rodar` | "Buscar agora" e "verificar agora" |
| GET/POST | `/api/canais/{id}/candidatos`, `/api/candidatos/{id}` | A caixa de entrada de fontes: listar, escolher o proximo, tirar da fila |
| GET/POST | `/api/aprovacoes`, `/api/aprovacoes/decidir` | A caixa de aprovacao: aprovar (vai para a agenda do canal) ou recusar |
| GET | `/api/automacao` | O que cada receita esta fazendo, para o Inicio |
| PUT | `/api/fuso` | O fuso de quem usa, mandado pelo painel (as janelas valem nele) |
| GET/PUT | `/api/canais/{id}/estilo` | O estilo de criacao do canal (7.7), com as listas do editor e a cota do dia |
| POST | `/api/canais/{id}/estilo/personagens/{pid}/gerar`, `.../imagem` | A imagem de referencia do personagem: gerada ou enviada (data URL) |
| POST | `/api/canais/{id}/estilo/ouvir` | Uma amostra da voz (WAV), guardada para nao gastar a cota de novo |
| POST | `/api/criacoes`, `/api/criacoes/{id}/continuar` | Cria um video por IA no estilo do canal (curto, ou o episodio longo com `formato: longo`); continua o que parou |
| GET | `/api/canais/{id}/historias` | As historias de varios episodios do canal (7.8), para o episodio novo continuar |
| POST | `/api/compilacoes`, `/api/compilacoes/{id}/refazer` | A compilacao horizontal dos cortes (7.8); monta de novo a que parou |
| GET | `/api/jobs/{id}/cortes` | Os cortes prontos de um projeto, leves, para escolher na compilacao |
| GET/PUT | `/api/frota` | A frota (7.9): ligada ou nao, o adb, os aparelhos e os vistos; ligar pede `entendi` |
| POST | `/api/aparelhos`, `/api/aparelhos/conectar`, `/api/aparelhos/parear` | Pôr um celular na frota; `adb connect` e o pareamento por codigo (rede ou nuvem) |
| GET/PATCH/DELETE | `/api/aparelhos/{id}` | O aparelho com o estado ao vivo e o que ele fez; renomear; tirar da frota |
| GET/POST | `/api/aparelhos/{id}/tela`, `.../toque`, `.../tecla` | A tela ao vivo e o controle remoto |
| PUT/DELETE | `/api/aparelhos/{id}/contas`, `.../contas/{account_id}` | A conta que mora no aparelho (modo, limite, consentimento) |
| POST/GET/DELETE | `/api/aparelhos/{id}/ensino`, `.../ensino/{acao}` | Ensinar o caminho do post num app, pela tela |
| POST/DELETE | `/api/aparelhos/{id}/ensaio`, `.../roteiros/{plataforma}` | Ensaiar o roteiro (para antes de publicar); apagar o roteiro |
| GET | `/api/aparelhos/{id}/execucoes/{execucao}` | As telas de uma entrega, ensaio ou post |
| POST | `/mcp` | MCP server (JSON-RPC): the pipeline as agent tools (7 ferramentas) |
| POST/GET/DELETE | `/api/keys` | User API keys (cloud mode, session JWT only) |
| DELETE | `/api/account` | Erase the account and everything in it (GDPR art. 17) |

### Agent access (MCP, API keys, webhooks)

> **Neste fork, so o MCP do motor local vale** (as `osk_`, o OAuth e o
> `mcp.openshorts.app` sairam com o `cloud/`). O cartao "Conectar um agente de
> IA" das Configuracoes (`McpConnectCard.jsx`, 25-set-2026) era o do produto
> em nuvem do upstream: em ingles, prometendo "8 tools" com uma de publicar
> que saiu na Fase 0.3, e com a URL do servico pago deles. Agora ele so
> conhece o motor deste computador e diz que nada ali le a conta de ninguem --
> foi a primeira pergunta do autor ao ve-lo. A lista de ferramentas que ele
> mostra e comparada com o `mcp_server.TOOLS` (`tests/test_cartao_do_agente.py`).
>
> E o motor, na mudanca seguinte (mesmo dia; o autor: "senao a gente esquece"):
> - **se apresenta como `virtu-clips`** e diz ao agente que o video e analisado
>   no computador de quem usa. Era `openshorts`, "on its own servers" -- e o
>   agente repete o que le;
> - **os links dos cortes saem absolutos pelo endereco por onde o agente
>   chegou** (`_BASE_DE_QUEM_CHAMOU`, posto em `call_tool`). Sairiam relativos
>   (`/videos/...`): so o `PUBLIC_API_URL` da nuvem os completava, e ele ainda
>   vence quando existe. No stdio ficam relativos: la nao ha servidor web, e o
>   `mcp_stdio` marca o proprio escopo (`"mcp_stdio": True`) em vez de o
>   `_base_de` adivinhar pelo nome do host;
> - **o quadro de cortes (`mcp_ui.py`) so mostra**: a barra de publicar chamava
>   a `publish_clip`, que saiu na Fase 0.3, e o agente recebia "Unknown tool".
>   Um teste falha se o quadro voltar a chamar ferramenta que o motor nao tem.
>
> `tests/test_mcp_sem_o_upstream.py` cobre os tres, e cada teste foi conferido
> contra o defeito de volta.

- **API keys** (`cloud/api_keys.py`): `osk_...` tokens, sha256-stored, created in
  the dashboard account page. `cloud/auth.get_current_user_optional` accepts
  them (`Bearer osk_...` or `X-API-Key`) and resolves the owner, so metering,
  entitlement, plan priority and job ownership apply to agents with zero
  endpoint changes. Key management itself refuses API-key auth: a leaked key
  cannot mint replacements.
- **MCP server** (`mcp_server.py`, mounted always): stateless Streamable-HTTP
  JSON-RPC at `/mcp` — no SDK dependency, ~3 methods + 8 tools. Each tool calls
  back into this same app in-process (`httpx.ASGITransport`) forwarding the
  caller's auth headers, so it can never drift from the REST behavior. Cloud
  mode 401s without a resolvable user; self-host stays BYOK-open.
- **stdio transport** (`mcp_stdio.py`): the same `handle_message` / `call_tool`
  as a subprocess, for hosts that only launch MCP servers as a command (Glama's
  Dockerfile deployments wrap one; a local client can skip the web server).
  Two invariants: `sys.stdout` is swapped for stderr **before `app` is
  imported**, because the pipeline prints everywhere and one stray line
  corrupts the JSON-RPC stream; and the app's lifespan is entered
  (`router.lifespan_context`), which `ASGITransport` does not do on its own.
- **OAuth for MCP clients** (`cloud/mcp_oauth.py`, cloud mode only): claude.ai
  and ChatGPT connect by URL, so the server publishes RFC 9728/8414 metadata
  under `/.well-known/`, accepts dynamic client registration (`POST
  /oauth/register`, public clients, PKCE S256 mandatory) and bounces
  `GET /oauth/authorize` to the dashboard consent screen (`#/oauth/authorize`),
  because the session JWT lives in localStorage on the frontend host and a
  bare API GET cannot see it. `POST /api/oauth/authorize` (session auth) mints
  the code; `POST /oauth/token` redeems it by **minting an ordinary `osk_`
  key** named after the client and returning it as the access token. No new
  auth path, no refresh tokens: the key shows up in Account → API keys and
  revoking it disconnects the app. The `/mcp` 401 carries
  `WWW-Authenticate: Bearer resource_metadata=...` so clients find the flow.
  `oauth_codes` is in `USER_OWNED_TABLES`; `oauth_clients` deliberately not.
- **Webhooks**: `POST /api/process` takes `webhook_url` + optional
  `webhook_secret` (HMAC-SHA256, `X-OpenShorts-Signature`). Validated with
  `security_utils.assert_public_url` at submit AND at delivery (DNS rebinding).
  Fired once per job from `run_job_wrapper` after the R2 archive so the payload
  can carry durable download links; survives redeploys via the resume manifest.
  `PUBLIC_API_URL` env sets the absolute-URL base when behind a proxy.

### Account erasure (GDPR art. 17)

`DELETE /api/account` (`cloud/account.py`, dashboard: Account → Delete account)
is immediate and irreversible: there is no recovery window because after the
delete there is nothing left to authenticate a recovery request against. It
refuses API-key auth (a leaked `osk_` must not destroy its own account) and
requires the caller to retype the account email.

The order of the steps is the design, and each one is a failure mode:
**Stripe cancel first**, aborting the whole thing if it fails, so we never erase
a user we are still billing; **R2 before the database**, because those rows are
the only index of which objects are theirs and dropping them first turns a
failed purge into permanent orphans; the DB delete is **one transaction** over
an explicit table list (`USER_OWNED_TABLES`) rather than the declared ON DELETE
CASCADEs, since `create_all` never ALTERs an existing table and a constraint
added after a table shipped exists in the models but not in production.
`tests/test_account_erasure.py` fails if a new table references `users.id`
without joining that list.

`app.py` registers a callback for the local working files, which record
ownership three different ways: the `.owner` file clip jobs write (so jobs
recovered from disk after a restart count too), `saas_jobs`, and
`thumbnail_sessions`. That last one is the only thing that ever deletes
generated thumbnails: the hourly sweep skips their directory and they are
served publicly at `/thumbnails/`.

What deliberately survives: the Stripe customer and its invoices (6-year
retention, Spanish commercial law) and one `account_deletions` row holding a
sha256 of the email as proof the erasure happened, itself purged after 5 years.
The "why are you leaving" answer is a closed list (`DELETION_REASONS`), never
free text — anything the user could type would land in a row designed to
outlive them. Deleting users also made one webhook path reachable that never
was before: `_apply_topup` reads the user id from Stripe metadata, so it now
confirms the row still exists before inserting, or the FK violation makes
Stripe retry the same doomed event for three days.

### Controle de job: cancelar, listar, apagar, progresso (13-set-2026)

Nada disto existia, e a ausencia do cancelamento era um bug de verdade: o
handle do `Popen` so vivia como variavel local de `run_job`, entao **nenhum
endpoint alcancava o processo**. Recarregar a pagina nao parava nada; matar o
container tambem nao, porque o manifesto de resume ressuscitava o job no boot
seguinte.

- `_job_processes[job_id]` publica o handle; `_cancelled_jobs` marca a
  intencao. O segundo e consultado em **tres** lugares e os tres importam: o
  `run_job` (cancelado nao e `failed` -- um processo morto por sinal volta com
  codigo != 0), a fila (nao comecar um job cancelado que esperava vaga) e o
  scan de resume (nao ressuscitar).
- `POST /api/jobs/{id}/cancel` faz os tres passos **nesta ordem**: marca,
  **apaga o manifesto**, mata o processo. O passo do meio e o unico cuja falta
  nao aparece na hora -- sem ele o job volta 30s depois.
- `GET /api/jobs` lista projetos (memoria + disco, sem o log). `DELETE
  /api/jobs/{id}` cancela **antes** de apagar a pasta: remover o diretorio
  debaixo de um `main.py` vivo deixa um processo orfao escrevendo no vazio.
- **Progresso e por estagio, nunca porcentagem.** `job_metrics.stage()` imprime
  `__STAGE__BEGIN <nome>` no stdout -- o canal que ja existe entre o subprocesso
  e o `app.py` -- e o `enqueue_output` consome e **descarta** a linha, como ja
  fazia com `CLIP_READY`. O `_stage_view` devolve `stage_index`/`stage_total`
  sobre `PIPELINE_STAGES`. Nao ha porcentagem porque nao ha medicao: a
  transcricao nao reporta progresso e o render varia com o numero de cortes.
  Uma barra que mente e pior que barra nenhuma. (A barra dos estagios continua
  assim. Desde a 7.2 ha numero onde ha medida -- os quadros do enquadramento de
  cada corte e o tempo estimado pela media da maquina --, embaixo dela: ver "A
  qualidade dos cortes", na Fase 7.)
- No painel: a pagina **Projetos** (`ProjectsGrid.jsx`) com uma grade de
  cartoes, um por video -- abrir, apagar (com confirmacao, porque leva os
  cortes junto), trocar o canal e criar novo. A **capa e o proprio clipe**
  (`<video preload="metadata">`): o navegador baixa so o cabecalho e desenha o
  primeiro quadro, entao nao ha campo de thumbnail a criar no pipeline. O
  `_resumo_do_job` manda `first_clip_url` para isso.
- Dentro de um projeto (`pages/Projeto.jsx`, `#/projetos/<id>`) a barra de
  cima tem **voltar** (ao canal do projeto, ou a Projetos) e `+ novo`. Antes
  havia so "New Project", que **cria** em vez de voltar -- de um projeto aberto
  nao existia caminho nenhum para escolher outro.
- `ProjectsList.jsx` e a lista curta do Inicio (os mais recentes); as duas
  fazem polling de 5s **so** enquanto ha job vivo.
- `tests/test_job_control.py` cobre os tres endpoints e o marcador.

### A marca e Virtu Clips (24-set-2026)

OpenShorts (do upstream) virou **Cortes** em 13-set-2026 e **Virtu Clips** em
24-set-2026, com a logo do autor: `marca/virtu-clips.png` -- VIRTU em letra
liquida, a barra com o alfinete, CLIPS em caixa alta pesada e condensada --,
branca sobre transparente. Feita para fundo escuro: todo lugar que a usa poe
preto por baixo.

- **Um lugar desenha, todos chamam: `ajudante/marca.py`.** O icone do
  instalador e do atalho, as imagens do assistente do instalador, o icone da
  bandeja e os arquivos do site. O site nao roda Python no build, entao
  `dashboard/public/virtu-clips.png`, `favicon.png` e `apple-touch-icon.png`
  sao versionados: trocou a logo, rode `python ajudante/marca.py` e versione o
  resultado. `tests/test_marca.py` falha se eles ficarem para tras.
- **Abaixo de 48 px a logo e borrao** (VIRTU e CLIPS empilhados num icone de
  16 px teriam ~4 px de altura cada). Ali entra o monograma: um V na Anton, a
  letra do CLIPS. O `.ico` leva os dois desenhos e o Windows escolhe pelo
  tamanho -- ate 40 px o V, de 48 para cima a logo. O favicon do site e o V.
- **O site e preto e branco.** O acento deixou de ser o latao laranja do
  sistema herdado ("Lumen") e virou o branco: botao principal branco com letra
  preta, como a logo. Os NOMES ficaram (`brass`, `brassink`...: ~170 usos);
  mudou o valor, no `tokens.css` e no `tailwind.config.js`. Os titulos sao
  Anton em caixa alta (`font-display uppercase tracking-wide`; era Instrument
  Serif em minusculas), servida de `public/fonts/` como as outras, cortada do
  `fonts/Anton-Regular.ttf` que o motor ja usa nos ganchos.
- **Containers `virtu-clips-*`.** O nome do projeto do compose nao mudou,
  entao o `up -d` do `atualizar.bat` recria os tres no lugar, sem sobrar os
  antigos segurando as portas.
- **Ficou o nome antigo no que ninguem ve, de proposito**, pelo mesmo motivo
  do token de sessao (`openshorts_auth` no localStorage): renomear so teria
  custo. (O `openshorts_session`, que guardava o projeto aberto, saiu na 7.1:
  o endereco da tela passou a ser a memoria, e o painel apaga a copia velha.)
  - as chaves de localStorage `cortes_*` e as variaveis `CORTES_*`;
  - no ajudante, o mutex `Local\CortesAjudante` e o valor `Cortes` do
    "iniciar com o Windows" (`ajudante.VALOR_NO_INICIO`): o instalador novo
    SOBRESCREVE o valor de uma instalacao antiga, e dois valores seriam dois
    ajudantes no login -- o segundo so abriria o site;
  - `cortes-app` no `dashboard/package.json`: o `atalhos\atualizar.bat` manda
    reconstruir a imagem (40 min) quando um `package.json` muda;
  - o template semeado "Padrao Cortes": o seed procura pelo NOME, e renomear
    criaria uma segunda linha em todo banco que ja existe. E "cortes" ali e o
    substantivo comum.
- **O "OpenShorts" saiu de tudo o que alguem ve** (25-set-2026): o agente
  (secao "Agent access"), as propriedades de toda miniatura do YouTube Studio
  (`thumbnail.AI_SOFTWARE_TAG` e o XMP: o aviso de imagem gerada por IA fica, o
  nome da ferramenta e o nosso), o ZIP do "baixar tudo" (`cortes_<id>.zip`,
  como o pacote do dia), o erro de video sem audio e a dica da nota "viral" de
  cada corte. **Ficou, de proposito**, e pelos mesmos motivos da lista acima:
  - o `X-OpenShorts-Signature` (e o User-Agent) do webhook e o
    `OPENSHORTS_API_KEY` do stdio: sao contrato de quem esta do outro lado, e
    renomea-los quebra a conferencia dele sem erro nenhum aqui;
  - os nomes internos (`openshorts.internal`, `__OPENSHORTS_DATA__`) e as
    chaves de localStorage `openshorts_*`;
  - `fonts/openshorts-fontmap.conf`: o Dockerfile o copia, e mexer ali e
    reconstruir a imagem (40 min) por um nome de arquivo;
  - `server.json` e `glama.json`, os registros do MCP do upstream: ja ficam
    fora do instalador, e apaga-los daria conflito em todo `git fetch
    upstream` que mudasse a versao deles;
  - a marca d'agua (`assets/make_watermark.py`) e a UI de cobranca: so ligam no
    plano gratuito da nuvem do upstream, inalcancavel aqui;
  - `LICENSE` e `NOTICE`: a licenca MIT manda manter o credito.

### GPU: sao dois passos, e os atalhos dao os dois

`--build-arg GPU=1` instala as libs de CUDA na imagem e **nao** faz o container
enxergar a placa. A reserva do dispositivo esta em `docker-compose.gpu.yml`,
uma sobreposicao (`-f docker-compose.yml -f docker-compose.gpu.yml`), separada
de proposito: `reservations.devices` e exigencia, e numa maquina sem GPU o `up`
falharia em vez de cair para CPU. Sem a placa no container,
`WHISPER_DEVICE=cuda` cai para CPU **em silencio** -- funciona, so que lento.

Desde 22-set-2026 o overlay tambem passa `GPU=1` ao build, e os atalhos poem o
overlay sozinhos quando o `nvidia-smi` do Windows responde. Ver a secao abaixo.

### Os atalhos tiravam a placa (22-set-2026)

"Esta mais rapido, mas ainda demora": o log mostrava 5 min de transcricao para
10 min de audio numa RTX 3060. Nao era o pipeline -- era o `atualizar.bat`, que
eu mandei rodar. Ele fazia `docker compose up -d` so com o arquivo base, e isso
**recria** o backend sem a placa: sem o overlay a configuracao do servico muda
(medido com `docker compose config --hash=backend`, os dois hashes diferem), e
o compose recria o container quando ela muda. Sem o overlay o `WHISPER_DEVICE`
nem chega a ser `cuda`: roda o padrao, `small` em CPU int8, sem erro -- e sem a
linha `⚠️ [ASR] whisper GPU failed`, que so existe para a queda de cuda.

- **A decisao "tem placa?" mora num lugar so: `atalhos/_modo-gpu.bat`**, que
  pergunta ao `nvidia-smi` do Windows e poe `COMPOSE_FILE` no ambiente. O
  proprio `docker compose` le essa variavel, entao todo comando seguinte na
  mesma janela (up, build, restart, ps) usa os mesmos arquivos sem repetir
  `-f`. Separador `;` explicito (`COMPOSE_PATH_SEPARATOR`). Conferido com o
  binario do compose: `COMPOSE_FILE` com `;` da o mesmo hash que os dois `-f`.
- **Todo `up` passa pelo `_subir.bat`**, que cai para CPU e AVISA se o Docker
  recusar a placa (Docker Desktop fora do motor WSL 2). Devagar e melhor que
  parado; devagar em silencio era o defeito.
- **`subir-gpu.bat` e `reconstruir-gpu.bat` viraram apelidos.** Ter dois de
  cada era o proprio defeito: quem clicava no errado perdia a placa.
- **O overlay passa `GPU=1` ao build**, entao o `reconstruir.bat` -- que o
  `atualizar.bat` manda rodar quando uma dependencia muda -- nao constroi mais
  uma imagem sem CUDA. O `build` fica fora do hash de recriacao do compose:
  acrescenta-lo nao recria nada sozinho.
- **O `atualizar.bat` se reescreve enquanto roda**, e o cmd.exe continua da
  mesma posicao EM BYTES no arquivo novo. Tudo ate a linha do `git pull` tem de
  ficar identico; `tests/test_atalhos_gpu.py` congela esse trecho. Mudar ali
  exige duas etapas (o docstring do teste diz como).
- **O log do job diz qual whisper rodou** (`transcribe_backends.
  linha_do_whisper`). Em CPU a frase e condicional -- o container nao sabe se a
  maquina tem placa.
- **De brinde, um bug que estava la desde a criacao dos atalhos**: no
  `_garantir-docker.bat`, um `)` dentro de um `echo` no bloco `if` fechava o
  bloco no meio, e o `exit /b 1` passava a rodar sempre -- a espera de 3 min
  pelo motor desistia na primeira volta. O teste novo que pegou isso confere
  todos os atalhos: nada de parentese em `echo` dentro de bloco, nem `%` em
  `REM` (o cmd expande `%` antes de reconhecer o comentario).
- **Nao mandar comando `docker compose` cru ao autor sem o overlay.** A mao,
  sem os dois `-f`, e exatamente o `up` que recria o backend sem a placa.
- **Um caso de transicao, conhecido e barulhento:** numa maquina com placa e
  uma imagem construida SEM CUDA (so pelos atalhos antigos), o `subir.bat` passa
  a pedir a placa e o whisper grande cai para CPU. O log mostra o `⚠️ [ASR]
  whisper GPU failed` e a linha nova, e o diagnostico manda o `reconstruir.bat`.
  A maquina do autor nao esta nesse caso: a imagem dele ja tem as libs.
  Distinguir isso no proprio `_modo-gpu.bat` exigiria um LABEL no Dockerfile --
  e mudar o Dockerfile faz o `atualizar.bat` mandar reconstruir, 40 minutos.

### Velocidade, rodada 2: o que o resumo do job mostrou (22-set-2026)

Com a placa de volta, o mesmo video de 10,5 min caiu de ~20 min para 608 s. O
resumo do proprio job (`job_metrics`) dividiu assim:

| estagio | parede | o que era |
|---|---|---|
| 01_ingest | 41 s | download (com um 403 no meio, resolvido pelo retry) |
| 03_transcribe | 113 s | 43 s de transcricao; o resto, muito provavelmente, a PRIMEIRA descida do `large-v3-turbo` (~1,6 GB) -- conferir no proximo job |
| 04_detect | 86 s | tres chamadas ao Gemini, cada uma depois de um 404 do Groq |
| 05_06_render | 366 s | 338 s de reenquadramento (790 s ocupados nos 3 workers) |

- **Classificar as cenas lia o clipe por seek** (`amostragem_cenas.py`). Cada
  `cap.set(CAP_PROP_POS_FRAMES)` num H.264 decodifica desde o keyframe
  anterior (GOP de 250), e isso -- nao o BlazeFace -- custava 1-4 s POR CENA,
  27-77 s por corte. Uma passada com `grab`/`retrieve`, medida num clipe 1080p
  de 50 s com 23 cenas: 25,8 s -> 5,8 s, **quadros identicos 115/115**. Um
  teste compara com o algoritmo antigo em 300 clipes sorteados: as decisoes
  TRACK/GENERAL sao as mesmas. Mora fora do `main.py` para o CI alcancar.
- **O reenquadramento ganhou filhos no resumo**: `06_reenquadra/1_cenas`
  (TransNetV2), `/2_estrategia`, `/3_trajetoria` e `/4_ffmpeg` (todo `_run`
  do `reframe_v2`). A barra no nome faz o resumo imprimir o filho recuado sob o
  pai, e o tempo dele esta CONTIDO no do pai -- nao somar. O proximo alvo sai
  daqui, e nao de palpite.
- **O Groq estava fora do ar para este projeto desde 16-ago-2026**: o
  `llama-3.3-70b-versatile` foi aposentado (registro de modelos do LiteLLM,
  `deprecation_date`), e todo job tentava, levava 404 e caia no Gemini gratis,
  que e mais lento e treina com o conteudo. Padrao trocado para
  `openai/gpt-oss-120b`, e a cascata passou a lembrar, POR JOB, do provedor
  cujo modelo nao existe (`llm_cascade._MODELO_INEXISTENTE`): avisa uma vez,
  com o `GROQ_MODEL=` a pôr no `.env`, e nao gasta cota fantasma. Erro
  passageiro (429, 503) continua sendo tentado de novo -- so o 404 de modelo
  desliga.
- **A linha `💰 Total cost (...)` passou a dizer quem RESPONDEU**; dizia o
  primeiro da cascata, entao anunciava llama enquanto o Gemini trabalhava.
- **Processar no navegador de quem usa foi considerado e recusado.** O
  programa JA roda na maquina e na placa de quem o instala (Docker + atalhos).
  No navegador ele ficaria mais lento, nao mais rapido: o ffmpeg em WebAssembly
  e uma ordem de grandeza mais lento que o nativo, o whisper grande seriam
  ~1,5 GB baixados por pessoa, notebook sem placa fica pior que o servidor, e o
  download do YouTube nem pode acontecer ali (e Python, e o navegador bloqueia
  por CORS). Seria reescrever o pipeline inteiro para perder velocidade. Para
  poucas pessoas, os caminhos sao: cada uma instala como o autor, ou o autor
  serve pela maquina dele -- a auth multiusuario da Fase 4 ja existe para isso.

### Os projetos ficam no disco de quem usa (22-set-2026)

O autor viu `416MB` no Docker Desktop e perguntou se o projeto estava "dentro
do Docker". Nao estava: o numero e a MEMORIA do container, e `output/` e a pasta
do repositorio montada no container (`./output:/app/output`). Mas havia duas
limpezas que apagavam o trabalho sozinhas, e as duas foram desligadas:

- **`JOB_RETENTION_SECONDS` nasce 0 (nunca) no self-host**, e nao 86400. As 24h
  do upstream eram o mesmo defeito da issue #46 deles, so que um dia depois.
- **`OUTPUT_MAX_GB` nasce 0.** O upstream justificava apagar os mais antigos com
  "ja estao no R2, so custa um re-download" -- e o R2 saiu com o `cloud/`.
- **O 0 precisa de guarda, e ela esta em `app._limpar_uma_vez`.** Sem ela,
  `now - mtime > 0` vale para todo arquivo: o valor que quer dizer "nunca"
  apagaria tudo na primeira volta, inclusive o upload do job que esta rodando.
  O `_sweep_retained_sources` ganhou a mesma leitura (0 = nunca nos dois
  relogios). `tests/test_retencao.py` pega a guarda removida.
- **Apagar o projeto leva `uploads/<job_id>_*` junto.** Antes a varredura de
  24h tirava o video enviado; sem ela, o botao de apagar e o unico caminho.
- `UPLOADS_MAX_GB` (15) continua: ali ficam copias de arquivos que a pessoa ja
  tem, e o teto so custa o re-editar de um projeto antigo enviado por upload.

**Apagar apaga tudo, e diz quando nao conseguiu** (22-set-2026, segunda volta:
"excluo o projeto, volto no Clip Generator e ele ainda esta la"):

- **`_apagar_pasta_do_job` devolve o que SOBROU**, com tres tentativas (0 /
  0,5 / 1,5 s), e o endpoint responde 409 com o nome do arquivo. Era
  `rmtree(ignore_errors=True)`: no Docker Desktop a pasta e do Windows, que nao
  apaga arquivo aberto, e o painel dizia "apagado" com o video no disco. Se
  sobrava o metadata, o projeto voltava na listagem; se sobrava so o video,
  ninguem mais o via. Roda numa thread: e rmtree de centenas de MB com espera.
- **O job nasce em grupo de processos proprio** (`start_new_session=True`), e
  cancelar mata o GRUPO (`_sinalizar_grupo`). Matar so o `main.py` deixava os
  ffmpeg filhos vivos, gravando na pasta recem-apagada. **A guarda nao e
  enfeite**: so ha `killpg` quando o grupo e do proprio job (pgid == pid e
  diferente do grupo do servidor) -- um processo sem grupo proprio esta no
  grupo do uvicorn, e o `killpg` ali derrubaria o servidor.
- **O registro no banco sai junto** (`job_registry.apagar_job`: job, cortes
  pelo cascade, fonte se ficou orfa), **menos o que ja foi publicado**: o
  cascade levaria `publications` e `metrics`, o historico que a calibracao le.
- **O painel solta o projeto apagado.** Era o `onApagado` das listas chamando
  o `handleReset` quando o apagado era o aberto -- sem isso o Clip Generator
  seguia mostrando os cortes de um projeto que nao existia mais. Desde a 7.1
  lista e projeto sao telas diferentes (cada uma com endereco), e a tela do
  projeto trata o 404 como "este projeto nao existe mais" em vez de perguntar
  para sempre; o `onApagado` ficou para as contagens dos canais.
- **Nada do processamento fica dentro do Docker.** Os dois temporarios que
  caiam no /tmp do container (os comandos do render e o WAV do Parakeet) vao
  para a pasta do projeto; `tests/test_nada_dentro_do_docker.py` falha num
  `tempfile` sem `dir=`. E o log do container ganhou teto (3 x 10 MB,
  `x-log-com-teto` no compose): o backend repete ali cada linha de todo job, e
  esse log mora no .vhdx do Docker, que no Windows cresce e nao encolhe.
- **O que o Docker Desktop mostra nao e video**: "Container memory" e RAM (sobe
  enquanto processa, com o whisper e os quadros na memoria), e o "Disk" do
  rodape sao as imagens (Python, torch com CUDA, ffmpeg) e o cache de build.
  `atalhos\abrir-pasta-dos-cortes.bat` abre o `output\`, que e a resposta
  visivel para "onde estao os videos".

### O painel perguntava a config uma vez so (22-set-2026)

"Esta pedindo chave de API, antes funcionava; apertei F5 e sumiu." O
`AuthContext` pedia `/api/config` UMA vez, e a falha virava a config padrao --
sem `localLlm`, entao o painel concluia que nao havia chave de LLM. E o que
acontece logo depois do `atualizar.bat`: o frontend volta antes do backend.

- **A config e pedida ate responder** (1, 2, 4, 5, 5... s). Enquanto isso o
  painel mostra "conectando ao servidor" (`EsperandoServidor`), e depois de
  15 s diz o que conferir. Tela vazia ali seria o painel em preto de novo.
- **`keysMissing` exige `configCarregada`**: antes da config, `localLlm` nulo
  quer dizer "ainda nao sei", e nao "nao tem". O servidor continua sendo a
  autoridade -- o `/api/process` recusa sem LLM de qualquer jeito.

### O log diz a hora em que cada linha nasceu (22-set-2026)

"A contagem de minutos nao passa": o painel escrevia `new Date()` ao DESENHAR
cada linha, entao todas saiam com a hora de quem olhava. A hora certa so existe
no servidor, quando a linha chega do subprocesso.

- **`app.LinhasDoLog` e uma `list` que guarda a hora no `append`.** Continua
  sendo lista de texto porque `_job_error_text`, o MCP e os testes a leem assim;
  a hora fica em `.tempos`. Todo job nasce com ela -- um teste le a arvore do
  `app.py` e falha se um `'logs': [...]` cru voltar. O `__reduce__` existe
  porque sem ele um `copy` dobraria a lista de horas da ORIGINAL.
- **`/api/status` manda `log_times` (epoch)**, e o painel formata no fuso do
  navegador -- o container roda em UTC. Lista comum no lugar manda `null`, e a
  tela mostra a linha sem hora: melhor que a hora errada.
- **O "copiar log" leva a hora na frente** (`[15:29:03] ...`): quem cola o log
  para investigar lentidao ve quanto cada passo levou.

### Velocidade, rodada 3: o reenquadramento numa passada so (22-set-2026)

O log do job de 608 s mostrou o `06_reenquadra` custando 2,5 s por segundo de
clipe fora da classificacao de cenas. Parte disso era o render: **um ffmpeg por
cena**, mais um concat -- 24 processos para um corte de 50 s com 23 cenas, cada
um subindo o encoder de novo (no NVENC, um contexto CUDA) e voltando ao keyframe
anterior a cena (GOP 250 = ate 8 s decodificados para jogar fora).

- **Agora e um ffmpeg por clipe** (`reframe_v2._render_numa_passada`): cada
  cena vira um ramo `split -> trim -> grafo -> concat`. Os grafos de trecho sao
  os MESMOS de antes; `grafo_numa_passada` so troca o encanamento. Medido em
  x264 (sem NVENC, que nao ha aqui): 15,7 s -> 11,1 s num clipe de 50 s.
- **E consertou um defeito que ninguem tinha visto: o render por trecho
  atrasava a imagem.** O corte por TEMPO (`-ss`/`-t`) saia com 0 a 2 quadros a
  mais por trecho -- 1515 para 1500 --, e o audio vem inteiro do clipe, entao a
  cada troca de cena a imagem ficava mais para tras do som: meio segundo no fim
  daquele clipe. `trim` corta por QUADRO, e a saida bate quadro a quadro com a
  referencia (framemd5, a 30 e a 29,97 fps). O teste com ffmpeg de verdade da
  94 quadros para 90 se o render voltar a ser por trecho.
- **O `setpts=PTS-STARTPTS` apaga a taxa de quadros do fio**, e sem ela o
  encoder cai em 25 fps e JOGA QUADRO FORA (1251 de 1500). Por isso o `-r
  <taxa>` na saida. **Nao trocar por `fps=` depois do concat**: parece
  equivalente e come o ultimo quadro. `taxa_racional` devolve `30000/1001`, e
  nao `29.97`, que desalinharia do relogio do video.
- **`crop@c{idx}` e nao `crop@c`**: o `sendcmd` manda o comando a TODO filtro
  com aquele nome, e num grafo so os trechos se moveriam uns aos outros.
- **O render por trecho ficou como reserva** (`_render_por_trecho`), e cair nele
  imprime uma linha `⚠️ Render numa passada falhou`. Em silencio, a regressao de
  velocidade (e de sincronia) passaria despercebida.
- **O CI instala `imageio-ffmpeg`** (um ffmpeg estatico pelo pip) para rodar a
  comparacao quadro a quadro; sem ele esses testes pulam.

O que falta medir, e o proximo log com os subestagios (`06_reenquadra/1_cenas`
... `/4_ffmpeg`) vai dizer: cada clipe ainda e decodificado inteiro seis
vezes (TransNetV2, estrategia, trajetoria, render, gancho, legenda), e gancho e
legenda sao dois encodes a mais. Juntar essas passadas e o proximo alvo --
depois de ver o numero, nao antes.

### Velocidade, rodada 4: o log de 343 s (23-set-2026)

O mesmo video de 10,5 min caiu de 608 s para 343 s com a rodada 3. O resumo do
job dividiu assim: `01_ingest` 40 s, `03_transcribe` 61 s (17 s so para
carregar o modelo), `04_detect` 27 s (15 s esperando o Groq a toa) e
`05_06_render` 212 s, com ~42 s de ffmpeg de reenquadramento por corte de ~30 s.

- **O fundo desfocado e borrado em 1/4 da resolucao**
  (`ffmpeg_utils.fundo_desfocado`, usado pelo GENERAL, pelo WIDE e pelo
  INSET). A cadeia antiga ampliava o quadro inteiro para 3413x1920, jogava dois
  tercos fora e borrava 1080x1920 -- para produzir um borrao. Medido numa CPU
  de 4 nucleos: o grafo GENERAL foi de 105 para 206 quadros/s; SSIM do fundo
  0,9993 num video comum e 0,989 num zone plate. O renderizador v1 do upstream
  ja borrava assim, em OpenCV; o v2 e que tinha voltado a resolucao cheia.
  - **Nao reduzir com `fast_bilinear`.** Foi a primeira tentativa e serrilha:
    SSIM 0,955 no zone plate, e o fundo tremendo 44% mais numa textura em
    movimento. `tests/test_fundo_desfocado.py` mede com ffmpeg de verdade contra
    a cadeia antiga, que fica no teste como referencia.
- **O 429 com dica** (`llm_cascade.espera_antes_de_repetir`). O Groq diz
  quanto esperar ("try again in 20.4s"), e a regra antiga esperava 5 s e 10 s
  para levar o mesmo 429 tres vezes. A paciencia com um provedor continua a
  mesma (15 s); a dica so decide como gasta-la: se cabe, espera exatamente
  aquilo e volta ao mesmo provedor; se nao cabe, passa ao proximo na hora.
  Nunca espera mais que antes, e nunca desiste de quem a regra antiga ainda
  alcancaria. Deve acontecer em todo video desse tamanho: as duas chamadas de
  score gastam ~6,6 mil dos 8 mil tokens por minuto do Groq gratis.
  - O corpo do erro chega cortado em 300 caracteres (`llm_backend`), e a dica
    do Groq fica perto do caractere 215. O teste usa o corpo JA cortado.
- **O whisper carregando durante o download foi TENTADO E REVERTIDO no mesmo
  dia.** Uma thread de fundo subia o modelo enquanto o yt-dlp baixava, para
  esconder os ~17 s de carga (import, CUDA e ~1,6 GB de pesos lidos do
  `.cache/` da pasta do projeto, que no Docker Desktop e disco do Windows). O
  modelo subiu inteiro, e a primeira transcricao travou para sempre na
  placa, sem erro e sem log, na maquina do autor. A causa nao foi isolada --
  aqui nao ha placa --, e duas diferencas em relacao ao caminho que sempre
  funcionou sao suspeitas: a thread que criou o modelo (e os recursos de CUDA
  por thread do ctranslate2) ja tinha acabado quando ele foi usado, e o CUDA
  subiu enquanto o processo fazia fork para o yt-dlp, o deno e o ffmpeg.
  `test_o_whisper_nao_carrega_em_thread_de_fundo` trava a volta. **Nao
  reintroduzir sem reproduzir na maquina do autor antes.**
  - O caminho seguro para os 17 s continua sendo o outro: levar o `.cache/`
    para um volume do Docker, que carrega do disco Linux. Poe ~1,6 GB no disco
    do Docker, que o autor pediu para nao crescer -- decisao dele.
- **Duas linhas novas por corte no log**: `🎞️ corte N: 13 cena(s), 900
  quadros: GENERAL 62% (5), TRACK 38% (8)` e `⏱️ corte N: ffmpeg do
  reenquadramento, 900 quadros em 42.0s (21 q/s)`. O log dizia "13 cenas" e
  nada sobre quantos QUADROS eram plano aberto, o layout caro -- sem isso,
  "o render esta lento" nao se separa em "o conteudo e caro" e "a maquina esta
  sem folga". Quadros e nao cenas porque e o quadro que custa.

Ficou de fora, de proposito:

- **Gancho e legenda num encode so.** Economizaria um encode por corte, mas o
  `hooked_` intermediario e o que o `/api/subtitle` usa para trocar a legenda
  sem empilhar uma sobre a outra: `_strip_burned_captions` so volta um nivel
  se o arquivo de baixo existe. Sem ele, a legenda nova sairia por cima da
  velha -- o defeito que o `_reapply_captions` documenta.
- **A extracao dupla do yt-dlp** (~5 s: o titulo numa instancia, o download
  noutra, e cada uma inicializa o provedor de PO token por ~3 s). Mexer no
  download sem poder testar contra o YouTube de verdade e o risco errado para
  5 s.
- **Mais `CLIP_WORKERS`.** Sem saber se a maquina tem folga, mais workers pode
  ser so mais disputa. As duas linhas novas por corte respondem isso -- e
  responderam: a rodada 5 tentou 6 e a soma caiu (ver abaixo).

### Velocidade, rodada 5: o log de 213 s (23-set-2026)

Com a rodada 4 o mesmo video de 10,5 min caiu de 343 s para 213 s: o ffmpeg do
reenquadramento foi de ~20 para ~50 quadros/s por corte, e as linhas novas
mostraram que 61% a 100% dos quadros deste video sao GENERAL. O resumo apontou
o resto: `03_transcribe` 57 s (16 s de carga, 37 s decodificando),
`04_detect` 26 s (15 s esperando o Groq) e `05_06_render` 87 s, em duas
rodadas de tres cortes.

- **O whisper em lotes na placa foi TENTADO E DESLIGADO** (`WHISPER_BATCH_SIZE`,
  hoje 0 por padrao; > 1 liga). O `BatchedInferencePipeline` do faster-whisper
  (1.1+, aqui 1.2.1) corta o audio pelo VAD em trechos de ate 30 s e
  decodifica varios de uma vez. O log seguinte mediu o preco, e ele nao pagava:
  a decodificacao caiu so de ~38 s para 33 s, e a transcricao **perdeu fala**
  -- terminou em 536 s, quando a sequencial ia ate 602 s, com 7% menos
  palavras e uma frase repetida. O modo em lotes nao refaz com temperatura
  maior o trecho que saiu ruim, e o que sumiu era o trecho mais dificil do
  video (falas curtas, varios "Nao!" seguidos); o sequencial refaz.
  `test_o_padrao_e_o_sequencial` trava a volta.
  - O codigo ficou, atras da variavel, porque a rede dele esta testada:
    qualquer falha -- inclusive no meio da iteracao, porque o gerador e lazy
    -- refaz no sequencial, com uma linha no log. `without_timestamps=False`
    de proposito: o padrao do modo em lotes junta cada trecho num segmento so,
    e as janelas da deteccao (`clip_selection.build_transcript_windows`) se
    alinham a segmentos.
  - **Nao religar sem comparar as duas transcricoes do mesmo video**: o
    tempo sai no resumo do job, a fala perdida nao sai em lugar nenhum.
- **O modelo sai do disco sem perguntar ao Hugging Face**
  (`local_files_only=True` primeiro). O `snapshot_download` ia a rede em todo
  job so para confirmar a revisao do modelo ja baixado. So o "nao esta no
  disco" tenta de novo pela rede; erro de placa sobe como antes, para a queda
  para CPU. E o log ganhou `⏱️ [ASR] modelo carregado em X s` -- o numero
  que decide se vale levar o `.cache/` para um volume do Docker.
- **Com outro provedor pronto, o 429 nao espera mais que 3 s**
  (`llm_cascade.ESPERA_MAXIMA_COM_ALTERNATIVA_S`). A rodada 4 esperava a dica
  do Groq quando ela cabia na paciencia de 15 s -- e coube: 14,4 s parado com
  o Gemini pronto para responder em ~6 s. `run()` avisa cada chamada, por um
  `ContextVar`, se ha quem atenda depois dela; o ULTIMO da fila continua com a
  paciencia de sempre, porque desistir dele derruba a deteccao do job.
- **Seis cortes em paralelo com placa foi TENTADO E DESFEITO.** A conta era
  "sobra CPU e o NVENC abre 8 sessoes"; a medicao disse o contrario. Com 6, o
  ffmpeg do reenquadramento andou a 14-18 quadros/s por corte, **98 somados**,
  contra 46-61 por corte e **~155 somados** com 3: mais cortes juntos
  disputaram a mesma maquina e fizeram menos no total. O overlay de GPU nao
  poe mais `CLIP_WORKERS` (vale o 3 do `main.py`), e
  `test_a_placa_nao_sobe_os_cortes_em_paralelo_sem_medicao` so deixa subir
  junto com uma medicao nova. **A soma e o que conta**, nao o ritmo de um
  corte: as linhas `⏱️ corte N` do log dao as duas.

**O log de 290 s (o mesmo video, com a rodada 5 inteira) explica os 77 s a
mais**, e nem tudo e defeito:

| estagio | 213 s | 290 s | por que |
|---|---|---|---|
| 01_ingest + 02_probe | 43 s | 47 s | rede e disco; ruido de uma medida so |
| 03_transcribe | 57 s | 64 s | carga do modelo 23,5 s (~7 s acima da anterior), lotes -5 s |
| 04_detect | 26 s | 11 s | o Groq pediu 23 s de espera e a vez passou ao Gemini |
| 05_06_render | 87 s | 168 s | ~45 s dos seis cortes juntos; ~35 s de corte mais LONGO |

- **Os cortes sairam 41% mais longos** (5034 quadros contra 3562, ~28 s cada
  contra ~20 s), e isso nao e o render: quem marca inicio e fim e a segunda
  passada do LLM, e desta vez ela foi do Gemini (pelo pulo do Groq), lendo a
  transcricao em lotes, de segmentos maiores. Qual das duas pesou, um job so
  nao separa. Duracao de corte e decisao de conteudo (o prompt pede 15-60 s),
  entao nao se "conserta" por velocidade -- mas comparar dois jobs sem olhar
  o total de quadros atribui ao codigo o que foi do modelo.
- Ficam da rodada 5 o pulo do Groq (-15 s), a carga sem rede e a linha do
  tempo de carga. Esta ultima ja respondeu uma pergunta: 23,5 s no primeiro
  job depois do `atualizar.bat`, o que torna o `.cache/` num volume do Docker
  o maior ganho barato que sobra -- e continua sendo decisao do autor, porque
  sao ~1,6 GB no disco do Docker.

### Velocidade, rodada 6: o modelo fica na placa e o audio chega primeiro (24-set-2026)

Com as duas coisas da rodada 5 desfeitas, o mesmo video levou **192 s**:
`01_ingest` 26 s, `03_transcribe` 55 s (13,8 s so carregando o modelo),
`04_detect` 12 s, `05_06_render` 98 s. O autor recusou os 1,6 GB do modelo num
volume do Docker e nao quis mexer nas quatro codificacoes de cada corte ("mexer
nisso vai mexer na qualidade") -- as duas mudancas daqui so mexem em TEMPO. A
estimativa para esse video e ~24 s a menos (a carga e ~15 s de video e juncao),
a confirmar no proximo log.

**O modelo residente** (`asr_residente.py`):

- Um processo proprio segura o whisper na placa; o job pergunta a ele por um
  socket de arquivo e so carrega o seu se ele nao servir.
- **Quem sobe e o servidor, quando alguem abre o painel ou um video comeca**
  (`POST /api/asr/aquecer`, `app.run_job`), e ele sai sozinho depois de
  `ASR_RESIDENTE_OCIOSO_MIN` (10) minutos sem uso. O painel avisa ao abrir, ao
  voltar para a aba e a cada 2 min (`dashboard/src/lib/aquecerTranscricao.js`).
  **Nem para sempre, nem por aba**: o modelo e do SERVIDOR, e serve todas as
  abas e todas as pessoas da instalacao -- a pergunta do autor era como isso
  vale para quem receber o programa, e a resposta e que vale sozinho.
- **O modelo nasce e trabalha na mesma thread, e o processo nunca faz fork.**
  E o oposto exato das duas suspeitas da pre-carga que travou em 23-set. Nao
  "otimizar" transcrevendo na thread da conexao.
- **Qualquer duvida volta ao caminho de hoje**: residente ausente, de outra
  configuracao (a chave modelo/dispositivo/precisao e comparada), lento demais
  para carregar (150 s), com erro, ou morto no meio -> `None`, e o job carrega
  o dele. O job fica mais lento, nunca para.
- **Travou, morre.** O laco principal mede o sinal de vida da thread de
  trabalho (o progresso de cada segmento) e sai por `os._exit` depois de 300 s
  sem ele; o job ve a conexao cair e segue sozinho.
- **Socket em /tmp, nao em /app**: `/app` e a pasta do Windows montada, onde
  socket nao abre. O arquivo tem zero byte, entao nao fere o "nada do
  processamento dentro do Docker". JSON e nao pickle: pickle recebido e codigo.
- `auto` so liga com o whisper na placa; `ASR_RESIDENTE=0` desliga.
- `tests/test_asr_residente.py` sobe o PROCESSO de verdade, com um
  `faster_whisper` falso no caminho: erro de import no ponto de entrada so
  aparece ali.

**O audio primeiro** (`audio_primeiro.py`):

- O seletor do YouTube pede o MESMO par de formatos na ordem inversa
  (`bestaudio...+bestvideo...`). O yt-dlp baixa na ordem escrita: o audio
  (~10 MB) chega em ~1 s e a transcricao comeca enquanto o video (~180 MB) e a
  juncao terminam numa thread. O mp4 final e o mesmo -- um teste roda o yt-dlp
  DE VERDADE contra um servidor local e confere a ordem e as duas trilhas.
- O `01_ingest` termina quando o audio chega. Quem precisa do video chama
  `_esperar_video()`: metadata, analise visual e escolha de layout (que passou
  para depois da deteccao, ainda antes do render). A espera volta ao
  `01_ingest` por `job_metrics.retomar`, que mede sem mexer na barra.
- **O audio e copiado dentro do gancho do yt-dlp**, antes de ele seguir: ele
  apaga os pedacos depois de juntar, e uma tentativa que cai no video recomeca
  do zero. O primeiro audio vale.
- **Download que cai depois do audio derruba o job antes da deteccao**
  (`levantar_se_falhou` logo depois da transcricao): nao gastar cota de LLM
  num job que ja esta perdido.
- **Com whisper LOCAL na placa, o CUDA so sobe depois do download**
  (`transcribe_backends.antes_de_carregar_na_placa`). No caminho normal quem
  transcreve e o residente e o job nem toca a placa; na queda, a carga local
  volta a ser exatamente o caminho que sempre funcionou.
- So o YouTube (`SourceAdapter.audio_primeiro`): nas outras fontes o arquivo
  vem inteiro. `AUDIO_PRIMEIRO=0` volta ao de antes.
- `tests/test_main_audio_primeiro.py` executa o bloco `__main__` do `main.py`
  como ele esta, com torch/mediapipe/scenedetect trocados por imitacoes: e o
  caminho de todo video do YouTube, e um nome errado ali so apareceria na
  maquina do autor.

**Medido no log seguinte: 165 s** (era 192). `01_ingest` 12,5 s (o audio
chegou; o video baixou 28 s depois, durante a transcricao), `02_probe` 2 s,
`03_transcribe` 43,8 s **sem carga nenhuma** ("modelo ja na placa"),
`04_detect` 21,6 s -- 10 s perdidos num `503 ... high demand` do Gemini, que
virou o ADR-011 --, `05_06_render` 84,8 s. O primeiro corte apareceu 2 min 16 s
depois de colar o link.

**As linhas do log nao grudam mais** (`linhas_inteiras.py`):

- Um `print` sao duas escritas; com varias threads, o marcador caia no meio da
  linha dos outros e passava pelo `startswith` do `app.py`. No log de 192 s:
  `...ninguem acreditou__STAGE__BEGIN 05_06_render`. O download em paralelo
  faria disso a regra: o yt-dlp escreve o progresso com `\r` e sem `\n`
  durante o download inteiro.
- O `main.py` troca stdout e stderr, antes de tudo, por um escritor que so
  emite linha inteira, por thread, sob uma trava comum (o `app.py` junta os
  dois no mesmo cano). **Sem atributo `buffer`**: o `write_string` do yt-dlp
  escreveria direto nele, por fora da trava.

### Velocidade, rodada 7: o que o log de 165 s ainda mostrava (24-set-2026)

Tres coisas, todas de TEMPO: nenhuma toca modelo, parametro de encode ou arquivo
entregue. Estimativa, a confirmar no proximo log: ~10 s a menos no total e no
primeiro corte.

**O render se aquece durante a deteccao** (`aquecimento.py`):

- A primeira rodada de cortes levou 49 s e a segunda 36 s. A diferenca era custo
  de uma vez por processo pago no primeiro corte: a sonda do NVENC (~2 s) e a
  subida da placa para o TransNetV2 (~5 s: contexto de CUDA, pesos, kernels da
  primeira inferencia). Durante o `04_detect` o processo so espera o LLM; a
  thread de aquecimento faz tudo isso ali, com uma janela de quadros pretos do
  mesmo tamanho da real.
- **A placa so sobe depois do download terminar**: a pre-carga do whisper que
  travou em 23-set subia o CUDA com o yt-dlp fazendo fork. Dali em diante a
  thread faz o que o primeiro corte ja fazia, numa thread nao-principal, com
  outras abrindo ffmpeg -- so que mais cedo.
- **E havia um defeito**: `scene_detection._get_tn2_model` nao tinha trava, e os
  tres cortes da rodada carregavam cada um o seu modelo, ao mesmo tempo.
  `_TN2_CARGA` resolve; quem chega no meio do aquecimento espera por ele.
- Nunca levanta e nunca prende o job; `AQUECER_RENDER=0` desliga.
  `ffmpeg_utils.modo_do_encoder()` e a definicao unica de "vai sondar o NVENC?".

**O download baixa pela extracao que ja fez** (`main._baixar_pela_extracao`):

- Cada tentativa abria duas instancias do yt-dlp, e a segunda
  (`ydl.download([url])`) extraia tudo de novo -- pagina, player, provedores de
  PO token: ~3,5 s entre o titulo e o primeiro byte do audio, que com o audio
  primeiro e o que a transcricao espera.
- Agora e `process_ie_result(sanitize_info(info, remove_private_keys=True))`, o
  caminho do `--load-info-json` do proprio yt-dlp
  (`YoutubeDL.download_with_info_file`). O `sanitize_info` tira o
  `requested_formats` da primeira escolha, que faria baixar a escolha ERRADA se
  a nova caisse num formato unico -- e a extracao ja escolhe com o mesmo seletor.
- **Qualquer falha extrai de novo** (o caminho de antes, que e tambem o que o
  `download_with_info_file` faz), somando na conta de bytes o que a tentativa
  que caiu ja tinha puxado pelo proxy.
- Na rodada 4 isso ficou de fora "pelo risco de mexer no download sem testar
  contra o YouTube". Mudou o peso (esses segundos agora atrasam o inicio da
  transcricao) e mudou o teste: `tests/test_download_extracao_unica.py` roda o
  `download_youtube_video` de verdade, com o yt-dlp de verdade, contra um
  servidor local que conta os pedidos -- 3 com o codigo antigo, 2 com o novo.
  Contra o YouTube em si continua sem teste daqui.

**"Audio pronto" em linha propria**: o aviso saia da thread do download, onde a
barra de progresso do yt-dlp ainda estava pela metade (`\r` sem `\n`), e grudava
nela. Agora sai do `aguardar_audio`, na thread de quem espera. O teste reproduz a
linha grudada do log com o codigo antigo.

### A cascata ampliada: todo provedor gratuito com chave (ADR-011, 24-set-2026)

O autor pediu, depois do 503 do Gemini: "o maximo de IA gratuita possivel",
porque o projeto tem de ser 100% gratuito. O levantamento e as escolhas estao no
ADR-011; o que importa ao mexer no codigo:

- **Os dois primeiros de cada ordem sao os de sempre** (`ORDEM_CURTA`,
  `ORDEM_LONGA`). Tudo o que veio depois so atende quando eles falham naquela
  chamada: a qualidade do caminho normal nao mudou.
- **Um id por MODELO**: `groq`, `groq-qwen` e `groq-20b` usam a mesma
  `GROQ_API_KEY` e tem cotas separadas (o Groq conta por modelo); `gemini` e
  `gemini-lite` idem com a `GEMINI_API_KEY`. Nos nomes de variavel o hifen vira
  `_` (`LLM_GROQ_QWEN_TPD`, `GROQ_QWEN_MODEL`).
- **Com outro pronto, "ocupado" passa ao proximo na hora**
  (`erro_de_capacidade`): 503, 429 sem dica, 5xx, timeout. Resposta errada
  (corpo vazio, JSON quebrado) continua repetindo o mesmo -- ali e o que
  recupera. Os codigos so contam como palavra inteira: um "1500" num erro de
  validacao nao e um 500.
- **Chave recusada (401) desliga todo mundo que usa aquela variavel**, no resto
  do job, sem gastar cota (`_CHAVE_RECUSADA`, como o `_MODELO_INEXISTENTE`).
- **Provedor na nuvem tem 3 min** (`timeout_para`, `LLM_TIMEOUT_NUVEM`); os 600 s
  do `LLM_TIMEOUT` sao do modelo local em CPU.
- **O `llm_backend` passou a tentar o formato mais simples em QUALQUER 400/422**
  de um pedido com `response_format` (cada provedor recusa com palavras
  proprias), e tira o `<think>...</think>` que Qwen, GLM e Nemotron podem
  escrever antes do JSON.
- **O pre-filtro nao aperta**: os novos publicam teto de chamadas, nao de tokens;
  ha teste.
- **Cerebras nao e mais gratis** (credito unico de US$ 5 com cartao desde
  21-jul-2026) e o `llama-3.3-70b` dele foi aposentado: o padrao virou
  `gpt-oss-120b`, o rotulo diz "pago" e ele foi para o fim da fila.
- **Os padroes de modelo apodrecem** -- o `qwen3-32b` do Groq saiu em julho. O
  aviso de modelo inexistente nomeia a variavel certa de cada provedor
  (`model_env`); `tests/test_llm_cascade_gratis.py` falha se um provedor novo
  nascer sem ela.

### O site no Cloudflare e so a tela (Fase 6, 24-set-2026)

O autor quer abrir o programa de qualquer computador e ver a versao nova sem
`atualizar.bat`. O painel agora e publicado no Cloudflare (Workers com arquivos
estaticos, projeto `virtu-clips`) a cada envio para a `main`. **So o painel**:
download, transcricao e render continuam no computador de quem abre o site.

- **O site fala com `http://localhost`, fixo** (`dashboard/.env.site`,
  `npm run build:site`): procura a 8000 (o Docker) e depois a 8001 (o
  ajudante), e fica com a primeira que responder (`config.usarServidor`, pelo
  AuthContext). Cada navegador fala com a propria maquina, entao o mesmo site
  serve a todo computador que tiver o programa rodando. O `build` comum nao
  muda: caminho relativo e o proxy do Vite.
- **Processar na nuvem nao e o padrao, e o motivo e o YouTube**: ele recusa IP
  de datacenter, e a saida seria cookie de conta -- risco de banimento que o
  autor recusou ("so estou copiando um link"). Baixando pela internet de quem
  usa, nao ha cookie nenhum. A nuvem fica como opcao para PC fraco, com limite
  mensal (plano: Fase 6.3).
- **O Chrome pede permissao uma vez** para o site acessar o que roda neste
  computador (Local Network Access). `http://localhost` nao conta como conteudo
  misto numa pagina https -- e origem "potencialmente confiavel" --, entao a
  permissao e a unica barreira. Um "Bloquear" por engano deixa o painel girando
  sem erro nenhum, e o servidor nunca fica sabendo: por isso a
  `EsperandoServidor` explica a permissao quando a URL da API e absoluta.
- **Toda URL do servidor passa pelo `getApiUrl`, sem excecao.** No site, um
  caminho solto (`/videos/...`) vai ao Cloudflare e nao acha nada -- a capa do
  projeto, a previa do template e o pacote do dia faziam isso. E o `?t=` que
  fura o cache vai DENTRO do `getApiUrl`: depois dele, com a auth ligada,
  colaria no valor do `mt`.
- **O `name` do `wrangler.jsonc` e o nome do projeto no Cloudflare**; o build de
  la recusa o deploy se os dois divergirem. No painel deles: caminho
  `/dashboard`, build `npm ci && npm run build:site`, deploy
  `npx wrangler deploy`.
- **O `robots.txt` recusa todo rastreador.** O herdado convidava todos e
  apontava para o sitemap do produto do upstream -- inofensivo em localhost,
  errado com endereco publico (ADR-009).
- **O endereco e `https://virtu-clips.zirtuno.workers.dev`** (no ar desde
  24-set-2026; `zirtuno` e o subdominio da conta do autor). O `workers_dev:
  true` explicito existe porque o painel do Cloudflare mostrou o workers.dev
  "Disabled" logo depois do primeiro deploy.
- **O servidor so entrega resposta ao site e a propria maquina**
  (`origens.py`): o site oficial, as URLs de versao dele e qualquer pagina de
  `localhost`. Ate aqui o CORS refletia QUALQUER origem com credenciais --
  qualquer site aberto no mesmo navegador lia os projetos, os logs e os videos.
  O painel do Docker nao depende disto: o proxy do Vite o faz mesma origem,
  inclusive aberto de outro aparelho da rede. `ORIGENS_DO_PAINEL` troca a
  lista; em branco vale o site oficial, porque lista vazia trancaria o painel
  sem erro nenhum.
  - **`allow_private_network` so e passado se o Starlette o conhece**: a imagem
    de quem ja instalou pode ter um anterior, e ali o argumento derrubaria a
    API no boot.
  - **Renomear o projeto no Cloudflare exige trocar `SITE_OFICIAL`**; ha teste
    comparando com o `name` do `wrangler.jsonc`.
- **CORS decide quem LE a resposta, nao quem MANDA o pedido.** Um formulario
  de outro site dispara um POST simples, sem preflight -- o `/api/process`
  recebe `Form` --, e o job rodava sem que ninguem lesse a resposta. Sob o
  ajudante isso fechou (`CORTES_ORIGEM_ESTRITA`, ver a secao seguinte). **No
  Docker continua aberto**, e a permissao do Chrome e a unica barreira: o
  painel aberto de outro aparelho da rede chega pelo proxy do Vite com a
  origem daquele aparelho, que nenhuma lista preve (e o compose publica a
  porta em todas as interfaces).

### O ajudante: o motor no Windows sem Docker (Fase 6.2, ADR-012)

`ajudante/`: o instalador (`instalador.iss`, Inno Setup), o que ele roda no fim
(`instalar.ps1`), o icone perto do relogio (`ajudante.py`), a atualizacao
sozinha (`atualizacao.py`), o ponto de entrada fixo (`iniciar.py`) e o
empacotador do CI (`empacotar.py`). O `windows.yml` instala o `.exe` de verdade
num Windows do GitHub e publica no GitHub Releases, de onde o site o oferece.

- **Porta 8001; a 8000 e do Docker, e o ajudante nunca a ocupa.** No login os
  dois sobem juntos e o ajudante chega antes: na mesma porta, o container
  morreria com "port is already allocated", em silencio. Com o Docker
  atendendo, o ajudante para o motor dele (terminando antes o job em curso).
- **Cada versao numa pasta (`versoes\<versao>\`), e o `atual.txt` diz qual
  vale.** Trocar e `os.replace` num arquivo, nunca rename de pasta: no Windows
  o rename falha com qualquer arquivo aberto la dentro. O atalho, o menu
  Iniciar, o inicio com o Windows e o desinstalador chamam o `iniciar.py`, que
  a atualizacao nunca troca -- por isso ele e pequeno, stdlib pura, e repete
  duas definicoes do `atualizacao.py` (ha teste comparando).
- **`Caminhos.motor` e a versao que roda o arquivo**, nao uma pasta fixa: e
  assim que a verificacao sobe o motor da versao NOVA.
- **A troca verifica antes, e e de outro processo.** A versao nova sobe na
  porta 8128 com pastas temporarias (`--verificar --temporario`) e o `main.py`
  tem de importar; nao passou, as dependencias da anterior voltam (pinos
  exatos) e ela entra em `dados\atualizacao.json` para nao ser tentada de
  novo. O processo e outro porque a bandeja tem o Pillow e o pystray
  carregados, e o Windows nao deixa o `uv` trocar uma DLL em uso.
- **So troca com o motor livre**: nenhum job e ninguem no painel ha 5 min. O
  `/health` diz as duas coisas (`jobs_ativos`, `ocioso_s`); `/health`,
  `/api/config` e `/api/asr/aquecer` nao contam como atividade (o aquecer e o
  painel ABERTO, nao alguem trabalhando).
- **A versao e a contagem de commits da `main`.** O `empacotar.py` grava
  `VERSAO`; o Docker calcula pelo git ao subir (`versao_do_motor.py`, com
  `safe.directory` e recusando clone raso). O `/api/config` manda `motor`, e o
  `AvisoDoMotor` do painel avisa quando a publicada e mais nova -- no Docker e
  no ajudante, com o botao que atualiza (secao seguinte).
- **O CI so publica quando o motor muda** (`conteudo` do `versao.json`, a
  impressao digital sem a versao). Commit de documentacao nao reinicia o motor
  de ninguem -- e por isso o pacote nao leva `.md`, Dockerfile, compose,
  `.env.example`, `cli/` nem `skills/` (`empacotar.FORA*`). A primeira
  versao, `ajudante-523`, levava o `CLAUDE.md`: cada commit de texto seria uma
  versao nova. `LICENSE` e `NOTICE` ficam, porque a licenca manda. **O
  `.iss` entra na conta** (`empacotar.SO_DO_INSTALADOR`), embora nao va no
  motor: sem ele, uma mudanca so no instalador nunca viraria versao, e o site
  continuaria oferecendo o instalador de antes.
- **`CORTES_ORIGEM_ESTRITA=1` sob o ajudante**: POST/PUT/PATCH/DELETE com
  `Origin` fora de `origens.py` e 403 antes do endpoint. Sem `Origin` passa --
  e programa, nao navegador.
- **O `.env` da pessoa mora em `dados\.env`** e vence tudo menos `PROTEGIDAS`
  (as pastas e o que o ajudante precisa): quem usa Docker copia o `.env` do
  repositorio, e la o `OUTPUT_DIR` pode ser `/app/...`.
- **O Python vem DENTRO do instalador** (24-set-2026). Antes, o
  `instalar.ps1` o baixava com `uv python install`, e no PC do autor a
  instalacao morreu com o erro 448, "ponto de montagem nao confiavel". Tres
  pecas, e as tres sao necessarias para entender:
  - o uv cria um atalho de pasta (junction) por versao menor do Python
    (`cpython-3.11-windows-...` apontando para a pasta da versao exata);
  - o Inno Setup 6.7 liga por padrao a **RedirectionGuard** do Windows, que
    recusa atravessar atalho criado por usuario comum -- e **os filhos do
    instalador a herdam**, ao contrario do que diz a ajuda do Inno. Medido no
    CI em 25-set-2026: com `/REDIRECTIONGUARD`, o `instalar.ps1` registra
    "protecao de redirecionamento do Windows: LIGADA"; com o
    `RedirectionGuard=no` do `.iss`, "desligada". Foi por ai que ela chegou ao
    uv, neto do instalador. Nao voltar a diretiva para `yes` confiando na
    ajuda;
  - o runner do GitHub e administrador, e atalho criado por administrador e
    "confiavel": por isso o CI instalava verde.

  O conserto tira o atalho do caminho (o `empacotar.py --python` poe um
  CPython standalone em `pacote/python/`, o `.iss` o copia, e o uv roda com
  `UV_PYTHON_DOWNLOADS=never` na instalacao e na atualizacao) e desliga a
  protecao que nao serve aqui (`RedirectionGuard=no`: ela protege instalador
  ADMINISTRADOR mexendo em pasta que qualquer um escreve, e este roda como a
  propria pessoa, na pasta dela). O `instalar.ps1` escreve no registro se a
  protecao estava ligada no processo dele -- a primeira pergunta se o 448
  voltar. E o `windows.yml` ganhou o passo **"Um usuario comum instala"**: cria
  um usuario sem administrador e instala como ele, com a protecao FORCADA
  (`/REDIRECTIONGUARD`), e o motor dele tem de passar no `--verificar`.
  Medido na primeira volta verde (24-set-2026): o log do Inno diz "Not
  enabling" no instalador de sempre e "Enabled in enforcing mode" no forcado
  -- e o forcado instala igual, porque sem o atalho nao ha o que barrar.
- **Abrir o instalador de novo pergunta: Reinstalar ou Desinstalar**
  (25-set-2026, pedido do autor depois da instalacao que falhou: "o ajudante
  precisa ter a opcao de instalar e desinstalar"). A pagina so aparece quando
  a chave do AppId em `HKCU\...\Uninstall` aponta para um `unins000.exe` que
  existe -- a mesma de antes da marca nova. **Reinstalar e o padrao** e e o que
  uma instalacao sem janela faz, porque ali ninguem escolhe; Desinstalar roda o
  desinstalador de "Aplicativos" e fecha o instalador sem o "quer mesmo
  cancelar?". O menu da bandeja tem o mesmo item. O CI tira o `fastapi` do
  venv, reinstala por cima sem janela e confere que ele voltou e os projetos
  ficaram. E o `--parar` do `[UninstallRun]` tem `skipifdoesntexist`: uma
  instalacao que morreu antes do venv (a do 448) nao tem python.exe, e o
  desinstalador mostraria um erro por isso.
- **O instalador roda o PowerShell de 64 bits, escondido, e mostra a saida na
  propria janela** (25-set-2026). O notebook de um amigo do autor, com placa
  NVIDIA, instalou "sem placa": o `Exec('powershell.exe')` de um instalador
  de 32 bits (o Inno e) procura no SysWOW64 -- a propria fonte do Inno diz
  isso --, e no PowerShell de 32 bits o `System32\nvidia-smi.exe` nao
  existe. O CI nunca veria: o runner nao tem placa.
  - **`ExecAndLogOutput` com `{sysnative}\WindowsPowerShell\...`**: o de
    64 bits, e a saida linha a linha num callback. O script escreve
    `PowerShell de 64 bits: sim|NAO` no registro, e o CI falha no `NAO`.
  - **A janela azul saiu.** Na pagina de instalacao: o titulo e a linha
    `== Passo k de n: ...` do script (e ELE que numera -- so ele sabe quantos
    passos ha), a barra em `npbstMarquee` (o uv nao diz quanto falta, entao
    nada de porcentagem inventada), e um `TNewMemo` escuro de letra fixa com
    as linhas. A `== Pronto: ...` vira a frase da pagina final ("o motor vai
    usar a placa NVIDIA (...)"). O CI confere que `motor: == Pronto:` chegou
    ao log do Inno -- a prova de que o callback funciona.
  - **O script acha o `nvidia-smi` de qualquer lado**: Sysnative (de 32
    bits), System32, a pasta NVSMI dos drivers antigos e o PATH. Sem placa,
    diz o motivo ("sem driver" e "driver quebrado" nao tem o mesmo conserto).
  - **Faltar a placa nao derruba a instalacao**: o `pip install` das
    bibliotecas de CUDA fica num `try`. Sem elas o motor funciona, no
    processador.
- **As instalacoes de ate 538 se consertam sozinhas**, por dois caminhos:
  - a troca de versao e feita pelo codigo ANTIGO (`--aplicar` roda o
    `atualizacao.py` de quem ja esta instalado), que so roda o `instalar.ps1`
    quando a assinatura das dependencias muda. O `requirements-windows-gpu.txt`
    ganhou um paragrafo explicando isso -- e mudar o arquivo e o que faz a
    troca rodar o `instalar.ps1` NOVO, de um Python de 64 bits, que acha a
    placa. Nao tirar o paragrafo achando que e so comentario;
  - dali em diante, `atualizacao.falta_a_placa` (placa sem as DLLs de CUDA)
    faz a troca rodar o `instalar.ps1` mesmo sem a lista mudar -- e o
    resultado nao decide a troca.
  - O icone dizia "placa de video" com o whisper no processador (placa sem
    as DLLs). `onde_roda_o_whisper` diz "processador; faltam as bibliotecas
    da placa".
- **A pasta mudou com o nome** (`%LOCALAPPDATA%\Cortes` ->
  `%LOCALAPPDATA%\VirtuClips`), com o MESMO AppId, para ficar uma entrada so
  em "Aplicativos". Sem `UsePreviousAppDir=no` o Inno instalaria de novo na
  pasta antiga. O `MigrarDoCortes` do `[Code]` desliga o ajudante antigo, traz
  `dados\` (os projetos) para a pasta nova e apaga o resto dela e os atalhos
  `Cortes.lnk`. O CI parte de uma COPIA do que a instalacao do 448 deixou no
  PC do autor: o Python do uv com o atalho de pasta da versao menor, e a
  entrada em "Aplicativos" com a pasta antiga no `Inno Setup: App Path` --
  sem ela, o `UsePreviousAppDir=no` nunca seria posto a prova contra uma
  chave que existe. O `DelTree` do Inno nao entra em atalho de pasta: remove
  o atalho e segue (`IsDirectoryAndNotReparsePoint`, conferido na fonte do
  Inno em 25-set-2026), entao a limpeza nao atravessa o que o Windows
  recusou.
- **O uv daquela instalacao passou da pasta dela antes de morrer**
  (`LimparRestosDoUv`, 25-set-2026). No `uv python install`, o registro do
  Python no Windows (PEP 514, `HKCU\Software\Python\Astral`) e o lancador
  `python3.11.exe` em `%USERPROFILE%\.local\bin` vem ANTES do atalho de pasta
  da versao menor -- lido na fonte do uv --, entao os dois ficaram, apontando
  para `Cortes\python`. Sai so o que aponta para la: o registro pelo
  `InstallPath` (prefixo, nunca "contem"), o lancador pelo caminho escrito
  dentro dele. Um Python que a pessoa instalou pelo uv fica, e o CI poe um ao
  lado para provar. Roda mesmo sem a pasta antiga: quem desinstalou o Cortes
  pelo desinstalador dele ainda tem os dois.
- **O ajudante acha a propria pasta pelo lugar do arquivo**: o
  `caminhos_padrao` a tira de ONDE O ARQUIVO ESTA
  (`<base>/versoes/<v>/ajudante/`), e nao do nome: uma
  instalacao antiga que se atualiza sozinha recebe o codigo novo na pasta
  `Cortes`, e procurar o venv em `VirtuClips` a deixaria sem subir.
- **Armadilhas que ja morderam:**
  - no `.iss`, **nenhuma linha pode comecar com `#`** fora das diretivas: o
    pre-processador leu `#13#10` (a quebra de linha do Pascal) como diretiva e
    a compilacao abortou. Ha teste;
  - no `instalar.ps1` (Windows PowerShell 5.1), a saida de `.exe` passa por
    `Write-Host` com `$ErrorActionPreference = "Continue"` so dentro do
    `Rodar`: com `Stop`, a primeira linha de progresso que o `uv` escreve no
    stderr derruba o script;
  - numa funcao do PowerShell, **a saida de um `.exe` vira parte do valor de
    retorno** -- dai o `| Out-Host` no `Atualizar` do `windows.yml`;
  - a libass abre a legenda com o `fopen` de 260 caracteres: o checkout do
    GitHub passa disso, e o video de ponta a ponta trabalha numa pasta curta;
  - o motor sob o ajudante nao espera o dreno de 20 s (`PROXY_DRAIN_SECONDS=0`):
    aquilo e para o proxy de deploy em nuvem;
  - o ISCC do Inno 6.7 **nao abre caminho de mais de 260 caracteres**, e o
    Python embutido, dentro da pasta do checkout do GitHub (~150 caracteres
    so ela), passa disso ("The system cannot find the path specified" no
    meio da compressao). O CI monta o pacote em `C:\vc\pacote` e o `.iss` o
    recebe por `/DPacote`; ha teste contra caminho do pacote escrito a mao;
  - **`Start-Process -Credential` passa ao processo novo o AMBIENTE de quem
    chama** -- inclusive o TEMP do administrador, que o usuario comum nao
    pode gravar: o instalador dele saia com codigo 1 antes de escrever o log.
    O CI usa o `ProcessStartInfo` do .NET sem tocar no `Environment`, e ai o
    Windows monta o ambiente do proprio usuario, como num login;
  - **a fonte do Inno que vale e a da TAG que o CI instala** (`is-6_7_1`),
    nao a do `main`: o `main` ja tem funcoes que o 6.7 nao tem, e o
    `ExecAndLogOutputWithNativeSysDir`, lido la, virou "Unknown identifier"
    no ISCC (25-set-2026). O mesmo vale para a ajuda do site deles;
  - `net user` com senha de **mais de 14 caracteres** pergunta se pode
    continuar e espera um "S" -- no CI, para sempre;
  - **o `choco install` sai com 0 quando o feed do Chocolatey cai**
    ("installed 0/0 packages", depois de um 504 em 25-set-2026): o passo
    ficava verde e o erro aparecia no seguinte, com outra cara. Os dois
    passos que usam o choco tentam tres vezes e conferem o que chegou;
  - o PowerShell converte inteiro para `IntPtr` sem ambiguidade, e para
    `UIntPtr` nao: o `SIZE_T` do `GetProcessMitigationPolicy` vai como
    `IntPtr`;
  - **so a ponta da `main` publica.** A release cria a tag no commit da volta,
    e o GitHub trata uma tag num commit cujo `.github/workflows` difere do da
    `main` como "criar workflow": exige `workflows: write`, que o
    `GITHUB_TOKEN` nunca tem, e responde 403 "Resource not accessible by
    integration" -- com `Contents: write` no token. Medido em 24-set-2026 pelo
    cabecalho `X-Accepted-GitHub-Permissions` (`contents=write` OU
    `contents=write,workflows=write`). Com um commit mais novo na `main`, a
    volta dele publica, e as versoes saem em ordem.
- **O que o CI nao prova**: placa, YouTube, IA de verdade, o icone e o
  SmartScreen. O roteiro para o PC do autor esta no `COMO-EXECUTAR.md`.

### O motor se atualiza pelo botao do site (`atualizar_motor.py`, 25-set-2026)

O aviso "o motor deste computador esta atras do site" mandava rodar o
`atalhos\atualizar.bat`, e so aparecia no Docker. O autor pediu, para ele e para
o amigo do ajudante, "clicar em atualizar e atualizava, pelo proprio navegador".
`POST /api/motor/atualizar`, e o botao no `AvisoDoMotor.jsx`.

- **No ajudante o motor so deixa o pedido** (`dados\.atualizar-agora`, caminho
  em `CORTES_PEDIDO_DE_ATUALIZACAO`, que esta em `PROTEGIDAS`), e quem troca e
  a bandeja, pelo caminho de sempre -- verificacao na porta de teste e volta
  atras. Duas maneiras de trocar de versao seriam duas maneiras de errar. O
  `vigiar` olha o pedido a cada 10 s (`PASSO_DO_PEDIDO_S`) em vez de esperar as
  6 h, e com ele o `pode_trocar_agora(urgente=True)` dispensa os 5 min de
  ocioso -- quem apertou o botao esta no painel, e o proprio pedido conta como
  atividade. Video na fila continua segurando a troca.
  - O prazo e contado em PASSOS do `parar.wait`, nao pelo relogio
    (`_esperar`): e o que deixa os testes rodarem com um Event falso.
- **No Docker o motor avanca o checkout e reinicia o container.** `git fetch`
  + `merge --ff-only` sobre o repositorio montado em `/app`; depois, SIGTERM ao
  processo 1 (o reloader do uvicorn), e o `restart: unless-stopped` o sobe com
  o codigo novo. O `--reload` nao serviria: o bind mount nao repassa evento.
  - **So com o uvicorn do NOSSO compose** (`subiu_pelo_compose`: `uvicorn` e
    `--reload` no `/proc/1/cmdline`). Sem a politica de restart, parar o
    processo 1 DESLIGARIA o motor, e de dentro do container nao da para
    pergunta-la ao Docker. Um teste congela a politica nos dois servicos.
  - **O reinicio nao espera os 20 s do proxy** (`_reinicio_pedido` ->
    `proxy_grace=0` no `on_sigterm`): aquilo e do deploy em nuvem. Medido com
    o reloader de verdade: o processo 1 sai 2,6 s depois do clique.
  - **O painel reinicia pela marca `dashboard/.reiniciar-painel`**, gravada so
    quando algum arquivo de `dashboard/` mudou, e vigiada por `fs.watchFile` no
    `vite.config.js` (enxerga a escrita de outro container no mesmo mount).
    **No Docker o Vite SAI** e o restart policy o sobe: o `server.restart()` do
    Vite 4 fecha o servidor antes de criar o novo, e foi medido -- se a troca
    cai na pre-otimizacao das dependencias, o novo nunca sobe e o processo fica
    vivo sem ouvir a porta. Nao trocar de volta.
- **O que mora na imagem o botao recusa** (`fica_na_imagem`, `e_do_compose`):
  `requirements.txt` da raiz, todo `package.json`/lock, todo `Dockerfile*`,
  `.dockerignore`, `render-service/`, `remotion/`, o mapa de fontes (o
  Dockerfile o poe no fontconfig) e os `docker-compose*`. Avancar o codigo sem
  a imagem subiria um motor importando o que ela nao tem. Responde
  `precisa_do_atalho` com os arquivos e **nao toca no checkout** -- metade de
  uma versao e o pior dos dois mundos. As fontes `.ttf` NAO entram: a legenda
  as le da pasta montada (`fontsdir`), e ha teste amarrando isso.
  `test_tudo_o_que_as_imagens_copiam_fica_para_o_atalho` le os `COPY` dos
  Dockerfiles e falha se um novo nao estiver coberto.
- **A distancia e do commit com que o motor SUBIU** (`_MOTOR_COMMIT`), nao do
  disco: um pull pelo GitHub Desktop sem reinicio deixa o disco em dia e o
  motor para tras -- e, se trouxe uma dependencia, reiniciar sem reconstruir e
  o mesmo erro por outro caminho.
- **O git do container repete a configuracao do git do Windows**, que ele nao
  le (fica na configuracao do SISTEMA do git para Windows): `core.autocrlf`
  detectado pelo CRLF em `app.py`/`main.py`/`README.md`, `core.filemode=false`
  (o NTFS montado parece todo executavel). Sem o primeiro, medido no teste, o
  merge e RECUSADO ("mudancas locais" em tudo) -- ou, com o stat em dia, grava
  LF no meio de uma pasta CRLF, e `.bat` com LF faz o cmd.exe errar o `goto`.
  Tambem `credential.helper=` e `GIT_TERMINAL_PROMPT=0`: pedir senha e erro,
  nunca espera.
- **So fast-forward, nunca mistura**: commit local, outra branch, mudanca a mao
  no caminho da versao nova ou arquivo solto com o nome de um que chega viram
  recusa com a causa, e o arquivo fica intacto.
- **So aceita `Content-Type: application/json`, conferido a mao.** Pedido JSON
  de outra origem exige preflight, que o CORS so deixa as paginas do painel
  passarem. Mas o FastAPI le como JSON um corpo SEM tipo -- e um `fetch`
  `no-cors` de qualquer site manda exatamente isso, sem preflight. Com a auth
  ativa, so o dono (o motor e um so para todas as contas).
- **O site espera o motor voltar** perguntando `/api/config` a cada 3 s, e
  recarrega quando a versao muda. Dois prazos: sair do ar (Docker 1 min,
  ajudante 5 min -- se o ajudante nao comecou, ou ha video na fila ou nao
  havia o que trocar) e voltar (3 e 20 min). Motor de antes do botao responde
  404, e o aviso explica o caminho de cada um.
- **A resposta do clique tem de ser impossivel de perder.** Na primeira vez, o
  motor do autor era de antes do botao e respondeu 404 em milesimos: a
  explicacao saiu numa linha cinza, o botao ficou igual, e "nao aconteceu
  nada". Agora o clique mostra "verificando..." por pelo menos 600 ms, a
  resposta vem numa caixa destacada (refeita a cada clique) e o botao so fica
  na tela quando clicar de novo pode dar outro resultado (`valeTentarDeNovo`).

### As chaves de IA pelas Configuracoes do site (`chaves_ia.py`, 25-set-2026)

O pedido do autor: "o mais facil possivel" para o amigo, sem editar arquivo.
**Configuracoes -> Chaves de IA** tem um bloco por IA gratuita da cascata, com o
botao que abre a pagina de criar a chave (`dashboard/src/lib/provedoresDeIA.js`,
componente `ChavesDeIA.jsx`). `GET/POST /api/chaves`.

- **A chave mora no MOTOR, nao no navegador.** Era o `X-Gemini-Key`: so cobria
  o Gemini, sumia ao trocar de navegador e nao chegava a um job retomado depois
  de um reinicio. Agora fica em `DATA_DIR/chaves.json` (fora do git e da imagem:
  os dois ignoram `data/`; 0600, criado assim desde o `os.open`), e vale para
  todo navegador da maquina, para os jobs e para depois de reinstalar o
  ajudante (`dados\` fica).
- **Entra no `os.environ` do processo** (`Chaves._aplicar`, chamado logo depois
  do `load_dotenv()` do `app.py`): a cascata, o `resolve_gemini` e o
  `/api/config` ja liam o ambiente, e o `main.py` o herda pelo
  `os.environ.copy()`. Nenhum sitio de chamada mudou.
- **A colada vence o `.env`, e remove-la devolve a do `.env`** (`originais`,
  fotografado no boot, antes de aplicar as do arquivo).
- **Lista fechada** (`VARIAVEIS`): o site escreve no ambiente do PROCESSO, e um
  nome livre trocaria `PATH` ou `OUTPUT_DIR`. `limpar` recusa espaco, quebra de
  linha e nao-ASCII -- a chave vai parar num cabecalho `Authorization`, e uma
  quebra de linha ali e cabecalho injetado -- e conserta os jeitos comuns de
  colar errado (aspas, `VAR=` na frente, `Bearer `).
- **Nunca sai inteira**: o estado leva os 4 ultimos caracteres (so de chave com
  16 ou mais) e a origem; o log leva o NOME da variavel. Ha teste com `capsys`.
- **O motor confere cada chave nova com a IA antes de guardar** (`testar`), e a
  recusada (401, ou o "API key not valid" do Google -- a regra do
  `llm_cascade.chave_recusada`) NAO entra. Qualquer outra resposta guarda e diz
  que nao deu para confirmar: provedor fora do ar nao pode impedir alguem de
  colar a chave. O Gemini e conferido no endpoint NATIVO listando modelos (as
  chaves `AQ.` dao 401 no compativel com OpenAI, e listar nao gasta cota); os
  outros, com uma pergunta de uma palavra ao mesmo endereco e modelo da cascata.
- **O painel escreve as frases**; o motor devolve codigos (`curta`,
  `caracteres`, `recusada`...). E ele que fala portugues com acento, e o
  `artigo` de cada provedor deixa "aceita pela NVIDIA" certo.
- **A chave do navegador vai para o motor sozinha** na primeira vez que a tela
  abre, se o motor ainda nao tiver uma -- e ai o navegador a esquece (o
  `localStorage` passou a ser APAGADO quando a chave e esquecida; antes so era
  escrito). Se os dois tiverem, a tela avisa que a do navegador vale por cima e
  oferece esquece-la.
- **`/api/config.geminiNoMotor`** destrava o YouTube Studio e a edicao por IA,
  que bloqueavam no NAVEGADOR sem chave. Sem ele, quem colou o Gemini nas
  Configuracoes veria "falta a chave" no Studio.
- **Tela, motor e cascata falam das mesmas chaves**, e tres testes cobram:
  toda `key_env` da cascata gratuita tem campo (menos Cerebras, pago, e Ollama
  local, que tem endereco), o `provedoresDeIA.js` lista exatamente as
  `VARIAVEIS`, o aviso "pode usar o que voce manda para treinar" e o
  `trains_on_data` da cascata, e os links sao os do `.env.example`.
- **Os testes que guardam chave escrevem no `os.environ` DE VERDADE** -- e o
  que o endpoint tem de provar (`localLlm` le dali) --, e o `monkeypatch.delenv`
  nao devolve variavel que nao existia. A GROQ_API_KEY falsa ficou para os
  testes seguintes e so o CI do Windows viu, porque e o unico onde o `main`
  importa: la a deteccao dos testes do `main` passou a ir pela cascata. O
  `ambiente` desfaz o monkeypatch e devolve uma foto; um fixture do modulo
  falha em qualquer CI se algo ficar.

### Configuracoes -> Versoes, e o selo de tokens (25-set-2026)

Pedido do autor: "um pequeno espaco para colocar essas versoes". O cartao
(`Versoes.jsx`) mostra o programa deste computador (`/api/config.motor`), a
mais nova publicada (`lib/ajudante.versaoPublicada`), o site e o navegador, e o
botao **copiar** junta tudo -- e o que o `COMO-EXECUTAR.md` pede de volta.

- **A versao do site e gravada no build** (`dashboard/versao-do-site.js`, pelo
  `define` do `vite.config.js` como `__VERSAO_DO_SITE__`). E a contagem de
  commits, a mesma regra do motor, e so vale com historico inteiro: num clone
  raso o `git rev-list --count` devolve a PROFUNDIDADE ("1" no lugar de "546"),
  sem erro. No build do Cloudflare (`WORKERS_CI`) o script traz o historico
  com `git fetch --unshallow --filter=blob:none` (so commits, ~2 s); nao deu,
  fica sem numero. O commit sai sempre (do git ou de `WORKERS_CI_COMMIT_SHA`).
- **O numero do site passa o do programa, e e o normal**: commit so de tela nao
  gera versao nova do programa. O cartao diz isso, e quem avisa atraso continua
  sendo o `AvisoDoMotor`, no topo.
- **No painel do Docker (Vite em modo dev, sem git no container) nao ha
  numero**: o cartao diz que a tela acompanha a pasta do projeto.
- **O navegador** (`lib/navegador.js`): a marca que interessa nos derivados do
  Chromium e a que nao e "Chromium" nem a marca de mentira; e o Windows 11 so
  se separa do 10 pela pergunta de alta entropia (`platformVersion` >= 13) --
  no userAgent os dois dizem "NT 10.0". Sem `userAgentData` (Firefox, Safari),
  o userAgent, com Edge e Opera testados antes do Chrome.
- **O selo dos cortes gerados diz tokens, nao dolares** (`lib/seloDaIA.js`).
  Era "GEMINI · $0.01200": o nome fixo do primeiro provedor e o preco do plano
  PAGO, e o autor perguntou se estava pagando. O `title` diz quem respondeu e
  quanto custaria num plano pago.
- `tests/test_versao_do_site.py` roda os dois modulos no `node` de verdade
  (clone raso e inteiro, sem git, as marcas e os userAgents); sem node, pula.

### Fase 7: a plataforma organizada por canal (26-set-2026)

**Antes de mexer em qualquer coisa da Fase 7, ler `docs/PLANO-DA-PLATAFORMA.md`.**
Ele e a memoria do que o autor pediu e decidiu -- com as palavras dele, no
"Registro das conversas" --, e existe para que nada precise ser conversado de
novo ("para que, mesmo que a gente perca esse chat, esteja salvo"). Decisao nova
do autor entra la, na tabela "Decisoes do autor" e no registro, no mesmo commit
do codigo que ela mudou.

- **O boot cria o banco com `create_all`, e ele nunca faz ALTER.** Ninguem roda
  `alembic upgrade` na maquina de quem usa (`db_seed.seed()` no lifespan, e so).
  Tabela nova chega sozinha; coluna nova em tabela existente NAO chega, e a
  primeira consulta que a ler quebra no banco do autor. Por isso o canal entrou
  por tabelas de LIGACAO (`channel_accounts`, `channel_jobs`), e nao por
  `accounts.channel_id` / `jobs.channel_id`. Campo novo em tabela existente:
  tabela nova. A migracao do Alembic vai junto, para o caminho de producao.
  Regra que MUDA numa tabela que existe (CHECK, nulo) chega pelo `db_acerto`,
  que refaz a tabela no boot -- ver a secao dele, logo abaixo.
- **A trava do post atrasado existe desde a 7.3a** (era o defeito conhecido do
  agendador): o laco publicava TUDO o que venceu, um atras do outro. Ver
  "A 7.3a no motor", abaixo.
- **O estilo do video de IA e configurado por quem usa**, nunca deduzido do
  nicho ("nao coloca estilo 3D no infantil automaticamente").

**Os canais no motor** (`canais.py`, `/api/canais`, etapa 7.1):

- **O canal de um projeto mora na PASTA dele** (`.canal`, ao lado do
  `.tenant`), e a linha de `channel_jobs` acompanha falhando aberto
  (`canais.ligar_job`). A lista de projetos vem do disco; o banco serve as
  consultas do lado dele (as analises por canal da 7.4). Marcador com texto que
  nao e id vale "sem canal" -- ele chega do disco, e nao vira caminho.
- **O CRUD levanta, ao contrario do registro do pipeline**: criar ou editar
  canal e acao de quem esta na tela, e banco fora do ar e 503 com o que rodar.
  Ja o `channel_id` do `/api/process` (Form e JSON) so recusa id malformado ou
  canal que o banco diz nao existir -- banco fora do ar nao impede o video.
- **`requires_approval` e obrigatorio ao criar**: decisao do autor, e nenhum
  padrao decide por ele. Quem o usa e a automacao (7.5): com ele, o corte da
  receita espera na caixa de aprovacao antes de ir para a agenda.
- **Nome unico sem diferenca de maiuscula**, conferido no codigo; a unicidade
  do schema e exata e fica de rede para dois pedidos ao mesmo tempo.
- **Uma conta pertence a um canal so**: `contas` no PATCH e a lista inteira, e
  pedir a conta de outro canal a MOVE. Conta que sai fica solta, com o
  historico dela. `novas_contas` cria na mesma gravacao do canal, pelas mesmas
  regras do `POST /api/contas` (`publish_queue.validar_conta`): uma recusada
  desfaz tudo.
- **Apagar canal solta contas e projetos**, e varre as pastas: um `.canal` de
  canal apagado sairia apontando para o nada.
- **O avatar e data URL png/jpeg/webp**, reduzido a 256 px no navegador, com
  teto de 200 mil caracteres -- ele viaja dentro da lista de canais. Nunca
  `svg`: e documento com script, desenhado num `<img>` de todo painel.
- `PUT /api/jobs/{id}/canal` poe ou tira um projeto de um canal: todo projeto
  anterior a Fase 7 nasceu sem. Esta no `test_todo_endpoint_de_job_recusa_o_vizinho`.
- `tests/test_canais.py` inclui o banco ANTIGO: derruba as tres tabelas, roda o
  boot e confere que elas voltam sem levar as contas que ja existiam.

**O banco que ja existe recebe as regras novas** (`db_acerto.py`, 7.3a):

- **O `create_all` nunca muda tabela que existe**, e quatro migracoes ja
  tinham ficado so no modelo antes disto: `users` com senha (o seed consulta
  `users.password_hash` no boot -- num banco anterior a Fase 4 o seed inteiro
  morria, e com ele templates, auth e fila), `clips` sem faixa de palavras,
  `jobs.status` `cancelled`, `accounts.driver_pref` `auto` e `sources.adapter`
  `direct`. A seguinte ja passou por ele: o driver do TikTok no CHECK de
  `publications` e de `accounts.driver_pref` (7.3c, migracao `d4a8f2c6b913`).
- **O conserto e o procedimento do proprio SQLite** ("Making Other Kinds Of
  Table Schema Changes", os doze passos): com as FKs desligadas, cria a tabela
  com a regra nova, copia as linhas, apaga a velha, renomeia, recria os indices
  e confere as chaves. **Uma transacao so**, e qualquer erro desfaz tudo.
- **Detecta pelo que importa**: coluna que falta, coluna que passou a aceitar
  nulo e CHECK com outro conteudo, comparado SEM espaco (a migracao e o
  `create_all` escrevem a mesma regra com espacos diferentes). **Nunca aperta**:
  coluna que deixou de aceitar nulo nao dispara nada. Indice que falta e criado
  sem refazer a tabela.
- **Copia de seguranca antes** (`cortes.db.antes-do-acerto-<quando>`, ao lado
  do banco), so quando ha o que refazer. **Falha fechado na tabela, aberto no
  boot**: o motor sobe mesmo se o acerto for desfeito, e o log diz a tabela.
- **`sqlite3` da stdlib, nao o engine async**: o `PRAGMA foreign_keys` so muda
  FORA de transacao, e o driver por baixo do SQLAlchemy abre uma sozinho. E o
  `DROP TABLE` de uma tabela-mae com as FKs ligadas apagaria as filhas pelo
  CASCADE.
- **Roda ANTES de semear** (`db_seed.acertar_tabelas_antigas`), e so no
  SQLite; Postgres e o caminho do `alembic upgrade`.
- `tests/test_db_acerto.py` constroi o banco do autor pela migracao mais antiga
  do Alembic, com uma linha em cada tabela, e confere que o schema acertado e
  IDENTICO ao de um `create_all` novo, sem perder linha e com as FKs valendo.

**A 7.3a no motor** (cota, trava, link e galhos):

- **Cota do YouTube: 100 envios por dia, numa cota so do envio**
  (`publishers/quota.py`); as 10.000 unidades ficaram para as outras chamadas
  (o `videos.list` do coletor). Conferido na documentacao do Google em 25 e
  26-set-2026: o envio caiu de 1.600 para ~100 unidades em dez-2025 e ganhou
  cota propria em 1-jun-2026. `YOUTUBE_UPLOADS_DAILY` e `YOUTUBE_QUOTA_DAILY`
  sobrescrevem; um teste congela o 100. A cota e do PROJETO no Google Cloud:
  os canais ligados pelo mesmo cadastro dividem as 100.
- **A agenda e por conta** (`scheduler.proximos_horarios(..., ocupados=)`): um
  horario novo respeita os posts recentes e os agendados da conta, e o teto do
  dia conta o que ela ja tem. Janela tomada fica para a proxima -- **nunca
  empurrada para colar no ocupado**, que daria posts a exatamente 3 h um do
  outro, dia apos dia: o relogio regular que o jitter existe para apagar.
- **A trava do post atrasado** (`scheduler.triar_vencidas`, pedido do autor:
  "posta quando o PC voltar, com trava: nunca varios de uma vez"): por conta,
  sai no maximo a vencida mais antiga -- se o espacamento desde o ultimo post
  de verdade e o teto do dia deixarem -- e as outras ganham horarios novos pelas
  mesmas regras, com jitter. No dia normal nada muda: cada janela vence
  sozinha. `app._uma_volta_do_agendador` e a volta do laco, separada para o
  teste; `reservar(pub_id, agora)` so pega o que venceu, porque a triagem da
  outra instancia pode ter acabado de adiar a linha.
- **Havia um laco escondido**: a linha agendada que o driver `manual` entregava
  voltava a `scheduled` COM a hora antiga, e o laco a entregava de novo a cada
  minuto, para sempre. `_fechar` agora zera `scheduled_at` nessa entrega --
  nulo e o que diz "esperando uma pessoa".
- **`publication_posts`: quando e onde a publicacao foi ao ar.** Tabela nova
  (a regra de sempre), gravada pelo driver de API no fim do envio ou pelo "ja
  publiquei". E dela que a trava le o ultimo post; a hora marcada nao serve.
- **O "ja publiquei" pede o link** (`links_de_post.py`): le o id do video dos
  links como os apps os copiam (`?si=`, `?igsh=`, `m.`, sem `https://`),
  recusa link de outra plataforma (medir o video errado seria pior que nao
  medir) e segue o link curto do app do TikTok (`vm.tiktok.com`), que nao
  carrega o id -- um redirecionamento so, e sem rede o link fica guardado.
  Repetir corrige o link sem mudar a hora do post. O corpo e opcional: o
  painel de antes chama sem ele.
- **O coletor de metricas mede pela PLATAFORMA, nao pelo driver**: o video do
  YouTube postado a mao, com o link registrado, e um video do canal como
  qualquer outro. TikTok e Instagram medem desde a 7.4.
- **Os galhos do canal**: `/api/publicar` e `/api/agendar` aceitam
  `channel_id` no lugar de `account_id` (um dos dois, nunca os dois). Cada
  conta do canal ganha a sua publicacao, com o texto da plataforma dela e, ao
  agendar, horario proprio (o jitter e sorteado de novo por conta). Um galho
  que ja existe nao derruba os outros.
- **As horas saem com fuso** (`publish_queue._utc`): o SQLite devolve datetime
  sem fuso, e o navegador le "2026-09-26T14:00:00" como hora LOCAL. A agenda
  aparecia com a diferenca do fuso (3 h no Brasil) ate aqui.
- No painel: a fila agrupa os galhos por corte (`FilaDePublicacoes.jsx`, regras
  puras em `lib/publicacoes.js`, testadas no `node`), o "ja publiquei" abre o
  campo do link, o destino do "publicar" pode ser o canal inteiro, e a tela do
  projeto tem o botao "publicar" com o canal dele ja escolhido.

**O cadastro do aplicativo e o "Conectar YouTube"** (`aplicativos.py`,
`conexoes.py`, 7.3b):

- **Cada pessoa usa o proprio cadastro** (decisao do autor, 26-set-2026): o
  Client ID e a chave secreta do projeto DELA no Google Cloud, colados em
  Configuracoes -> aplicativos e guardados em `DATA_DIR/aplicativos.json`
  (0600, como o `chaves.json`). O `.env` (`YOUTUBE_CLIENT_ID/SECRET`) continua
  valendo; o colado vence. **O segredo nunca volta ao site**; o Client ID sim
  (ele viaja na URL de consentimento, e e o que a pessoa reconhece).
- **O Google e perguntado antes de guardar**, sem clique: um pedido de token com
  codigo de mentira. `invalid_client` e cadastro errado, `invalid_grant` e
  cadastro certo (o codigo e que e falso). O JSON baixado do Google serve colado
  inteiro, e um cliente "Aplicativo da Web" e recusado ali mesmo -- ele nao
  aceita a volta por localhost, e o erro so apareceria no meio do consentimento.
- **O consentimento e o do `youtube_oauth.py`, pedido pelo botao**: dois tipos,
  `publicar` (so `youtube.upload`) e `medir` (os dois de leitura), e um teste
  compara os escopos com os do script. A credencial vai para o cofre local --
  a de publicar no endereco que o driver le (e a conta passa a apontar para
  ele), a de medir no que o coletor procura.
- **A volta e a RAIZ do motor, com barra** (`http://localhost:8000/`): a forma
  que as bibliotecas do proprio Google usam para programa instalado, e o
  cliente "App para computador" aceita qualquer porta de localhost sem
  cadastro. No site, a volta chega ao motor (`GET /`, que sem `state` segue
  404); no painel do Docker a API e relativa e a volta chega ao Vite, entao o
  painel a repassa (`VoltaDoGoogle.jsx` -> `POST /api/oauth/volta`, rota
  publica em `ROTAS_PUBLICAS`). A origem de volta e a que o NAVEGADOR usa para
  falar com o motor, e so vale localhost: o painel aberto de outro aparelho da
  rede nao conecta, e a tela diz isso antes do clique.
- **O `state` e a senha do pedido**: aleatorio, uso unico, 10 minutos, em
  memoria (um reinicio no meio manda clicar de novo). E ele que diz a conta e o
  TENANT na volta, que chega sem sessao. Mais PKCE (S256).
- **A aba do Google abre ANTES do `await`** (`ConexaoDaConta.jsx`): aberta
  depois, o bloqueador de pop-up a trataria como propaganda. A tela pergunta ao
  motor de 3 em 3 s ate a conta aparecer conectada.
- **Desconectar** apaga a credencial local, avisa o Google (revogar, melhor
  esforco) e devolve a conta ao endereco `env` padrao -- a fila manual.
- `/api/contas` diz `conexao: {publicar, medir}` por conta, sem rede.
- `tests/test_conexoes.py` roda o fluxo inteiro com o Google imitado, inclusive
  com senha ligada (conectar exige sessao; a volta, nao).

**O TikTok pela API** (`publishers/tiktok_api.py`, 7.3c):

- **O mesmo desenho do YouTube, com o app de quem usa**: client key e client
  secret do app DELA no TikTok for Developers, colados em Configuracoes ->
  aplicativos (`aplicativos.PLATAFORMAS["tiktok"]`), e o "conectar" da conta
  pelo Login Kit. Guardado no cofre, em `vault://local/tiktok/<handle>`, com o
  cadastro do app junto -- o refresh token so vale com o app que o emitiu.
- **Antes da auditoria do TikTok, o Direct Post e so para testar**, e o motivo
  e do TikTok: todo post sai `SELF_ONLY`, a conta precisa estar PRIVADA no app
  na hora do post, e no maximo 5 contas por dia postam pelo mesmo app. **O
  driver pede `SELF_ONLY` pedido o que for** (`escolher_privacidade`): o
  `creator_info` fala da CONTA, nao do app, e oferece publico a uma conta
  publica -- pedir publico so trocaria o post por um erro. `TIKTOK_APP_AUDITADO=1`
  libera o publico quando pedido E oferecido. Ate la, publico e pelo pacote do
  dia, e a tela diz isso no cartao do app e no da conta conectada.
- **Programa de computador no Login Kit tem duas regras que custam caro se
  copiadas do Google**: o desafio do PKCE e o SHA-256 em HEXADECIMAL, nao
  base64url (`par_pkce(hexadecimal=True)`); e a volta so aceita `localhost` e
  `127.0.0.1`, sempre com porta -- o `[::1]` que o Google aceita, o TikTok nao
  (`volta_de(origem, "tiktok")`, e `voltaPossivel` na tela). A pessoa cadastra
  `http://localhost:*/` e `http://127.0.0.1:*/` no app (o `*` e qualquer
  porta), o que cobre o site, o painel do Docker e o ajudante.
- **A resposta do TikTok lista os escopos que a pessoa AUTORIZOU**, que podem
  ser menos que os pedidos: sem `video.publish` a conexao "funcionaria" e
  nenhum post sairia, entao a troca confere o que voltou e recusa (`escopo`).
  Os escopos vao separados por VIRGULA.
- **O refresh token pode mudar a cada renovacao**: o driver grava o novo antes
  de seguir. Guardar o velho seria perder a conexao em silencio na publicacao
  seguinte. **Por isso a credencial da conta mora SO no cofre local**
  (`tiktok_api.ref_de` ignora o `vault://env/...` com que toda conta nasce): o
  `env` e somente leitura, e ali a conexao morreria na primeira troca, com o
  post pela metade. O `.env` so da o cadastro do app (`TIKTOK_CLIENT_KEY` /
  `TIKTOK_CLIENT_SECRET`), como o do Google.
- **O envio e em pedacos pelas regras do Media Transfer Guide**: ate 64 MB num
  pedaco so; acima, pedacos de 10 MB com a contagem ARREDONDADA PARA BAIXO (o
  ultimo leva o resto, ate 128 MB). Para cima daria um ultimo pedaco abaixo de
  5 MB, que o TikTok recusa. O que o criador desligou (comentario, dueto,
  costura) vai desligado no post: o TikTok recusa o post que liga o que ele
  proibiu.
- **O link so existe para post publico** (`publicaly_available_post_id`, com o
  erro de grafia do proprio TikTok): o privado termina `published` sem URL.
- **Medir o TikTok chegou na 7.4**, como outra conexao (`video.list`, ver "As
  analises da 7.4"). A tela so desenha o que o motor conecta -- ha teste
  comparando as duas listas.
- **As frases dizem quem mostrou a tela**: "cancelada na tela do TikTok", e
  nunca a pagina de permissoes do Google para quem estava no TikTok
  (`conexoes.mensagem`, `mensagemDe(codigo, { plataforma })`).
- **O site novo com o programa velho manda ATUALIZAR, nao cadastrar**
  (`situacaoDoAplicativo`: `pronto` / `falta` / `motor-antigo`). O programa da
  7.3b ja diz `conexao` da conta do TikTok, mas nao guarda o cadastro dele:
  "cadastre o app do TikTok" levaria a uma pagina sem o cartao. O site e
  publicado antes do programa de quem usa, entao esse caso e o normal por
  algumas horas.
- `tests/test_tiktok_api.py` roda o driver com a rede do TikTok imitada (a
  resposta como a documentacao descreve); a rede de verdade nao e alcancavel
  daqui, e o primeiro post real e o roteiro do `COMO-EXECUTAR.md`.

**O Instagram na versao simples** (7.3d): o galho completo, SEM a API.

- **Sai pelo pacote do dia e volta pelo "ja publiquei" com o link.** O pacote
  agora se escolhe por plataforma no painel (`caminhoDoPacote`,
  `plataformasDoPacote` em `lib/publicacoes.js`): o motor sempre soube montar o
  do Instagram (`?plataforma=instagram`), mas o painel so pedia o do YouTube, e
  a legenda do Instagram nao chegava a ninguem. A conta do Instagram diz o
  caminho dela no cartao (`ConexaoDaConta`), em vez de nada.
- **A legenda respeita o app** (`manual.MAX_HASHTAGS`, `MAX_CARACTERES`): no
  Instagram, no maximo 5 hashtags -- o limite desde dez-2025 (eram 30), e o app
  ignora as que passam -- e 2.200 caracteres. Ficam as PRIMEIRAS, as da
  descricao que o detector escreveu para a plataforma, antes das acrescentadas.
  `#1`, `site.com/x#secao` e `&#123;` nao contam. Vale para o arquivo ao lado
  do corte e para o pacote, que usam o mesmo `render_caption`.
- **A API do Instagram ficou de fora, e o porque esta no plano**: ela busca o
  video num endereco HTTPS publico (`video_url`), que um programa no PC de quem
  usa nao tem; o envio direto do arquivo so tem exemplo oficial com token do
  Facebook, e ha relato de falha na pratica; e conta profissional nao pode ser
  privada, entao nao ha post de teste. O autor ja tinha posto o Instagram na
  frota de aparelhos (7.9). Nao reabrir sem um desses fatos mudar.

**As analises da 7.4** (`metricas_tiktok.py`, `metricas_instagram.py`,
`analises.py`, `/api/analises*`, `dashboard/src/components/analises/`):

- **Medir e outra autorizacao, nas tres plataformas.** YouTube e TikTok: o
  botao "conectar para medir" (no TikTok, `user.info.basic` + `video.list`, a
  Display API; `conexoes.ESCOPO_ESSENCIAL` recusa a volta sem `video.list`).
  Credencial em `vault://local/<plataforma>-metrics/<conta>`, nunca a de
  publicar. O refresh token do TikTok muda a cada renovacao, e o novo e gravado
  antes de seguir, como no driver.
- **O Instagram mede por token COLADO** (`POST /api/contas/{id}/token`): a Meta
  so devolve login para endereco HTTPS, e o programa atende em localhost. O
  token e conferido com o Instagram antes de guardar (`GET /me`): de OUTRA
  conta e recusado, dizendo de qual -- medir a conta errada poria numeros
  alheios na calibracao. Renovado quando a ultima renovacao passou de uma
  semana (`RENOVAR_APOS`; ele dura 60 dias). Codigo 190 marca a credencial
  `vencido` e a tela pede outro (`conexao.medir_vencido`). A pagina seguinte da
  lista de posts carrega o token no endereco: so se segue a da propria API
  (`_mesmo_host`).
- **O Instagram casa pelo CODIGO do link** (`/reel/<codigo>/`, o que o "ja
  publiquei" guarda), lendo a lista de posts da conta -- o codigo nao e o id da
  API. Os insights sao pedidos por uma cadeia de conjuntos
  (`CONJUNTOS_DE_METRICAS`): a Meta renomeou metricas em 2025, e um nome recusado
  nunca custa curtidas e comentarios, que vem da lista. O tempo medio chega em
  MILISSEGUNDOS; a retencao do Instagram e DERIVADA (tempo medio / duracao do
  corte, teto de 100%, porque reel repete).
- **`metric_details`** (tabela nova, 1:1 com `metrics`): curtidas, comentarios,
  compartilhamentos, salvamentos e tempo medio. Pela regra da Fase 7, e nao
  colunas em `metrics` -- refazer no boot "a tabela mais valiosa" pelo
  `db_acerto` seria trocar o simples pelo arriscado. `gravar_metrica(**detalhes)`
  recusa nome fora de `DETALHES`, e numero negativo vira None.
- **A coleta e por CONTA, e uma conta sem conexao nao para as outras**
  (`app._medir_uma_conta`). Ate a 7.4 a primeira conta sem credencial
  encerrava a rodada. YouTube mede video a video (o erro e do video); TikTok e
  Instagram medem a conta de uma vez (o erro e da conta).
- **`conexao.tipos` diz o que o motor sabe conectar**, e o site cai no que a 7.3
  conectava quando o campo falta (`lib/conexoes.js:tiposDaConta`): o site e
  publicado antes de o programa de quem usa ser atualizado, e um botao "medir"
  do TikTok falando com o motor da 7.3 so daria erro no clique.
- **`analises.py` e puro, e tres regras moram nele**: vale o ultimo numero
  CONHECIDO de cada campo (uma leitura sem retencao nao apaga a de ontem -- o
  `cruzamento()` da calibracao passou a fazer o mesmo, e a so contar
  `published`); ganho so conta com base (um corte antigo medido pela primeira
  vez nao "ganha" a vida inteira num dia -- sem leitura antes do periodo, a
  base so e zero se o post nasceu nele); e o horario so aponta faixa com
  `MINIMO_POR_HORARIO` posts medidos em duas faixas E a melhor passando a
  segunda por `MARGEM_DO_MELHOR` (25%). O demo mostrou por que a margem: 2.036
  contra 2.020 virava "a tarde rende mais".
- **O dia e o horario sao os de quem olha**: o painel manda `fuso_min` (o fuso
  do navegador); o motor roda em UTC no Docker.
- **A calibracao e por plataforma** (`calibracao.por_plataforma`): views do
  TikTok, do Instagram e do YouTube nao se comparam, e um rho com as tres
  misturadas mediria "qual plataforma", nao "qual corte". Filtra por
  `?canal=&plataforma=`.
- **O painel escreve as frases** (`lib/analises.js`: `fraseDoHorario`,
  `frasesDaCalibracao`), e nunca um coeficiente que o motor mandou nulo.
- **Graficos feitos a mao, em SVG** (sem biblioteca: o `package.json` nao pode
  mudar). A cor e da PLATAFORMA, nunca da posicao: `COR_DA_PLATAFORMA` sao as
  tres primeiras vagas de uma paleta categorica validada para fundo escuro,
  conferida contra o fundo dos cartoes (#0e0e0e) -- contraste, faixa de
  luminosidade e separacao para daltonismo, em todos os pares. As cores das
  marcas (tres vermelhos) se confundem entre si e com o vermelho de erro. Todo
  grafico tem dica com teclado e "ver como tabela"; dia sem base fica sem
  coluna (um buraco honesto, e nao um zero).
- **Achado da 7.4, consertado na 7.5**: o agendador calculava as janelas no
  fuso do PROCESSO, e no Docker o container roda em UTC -- 11h/15h/19h viravam
  8h/12h/16h em Brasilia. Agora as janelas valem no fuso de quem usa, que o
  painel manda ao motor (`fuso.py`, na secao seguinte), e o contorno
  `SCHEDULE_WINDOWS=14,18,22` deixou de ser necessario.

**A automacao por canal** (`receitas.py`, `busca_cc.py`, `licencas.py`,
`automacao.py`, `fuso.py`, e o laco em `app.py`; etapa 7.5):

- **O "pronto quando" e o desenho inteiro**: o canal, com o PC ligado e
  ninguem mexendo, acha um video com licenca, corta, espera a aprovacao (ou
  nao) e posta nos horarios dele, com o credito na descricao. Cinco tabelas
  novas (`channel_settings`, `recipes`, `candidates`, `source_licenses`,
  `clip_approvals`; migracao `f3a9c5e7b214`), pela regra da Fase 7: nenhuma
  coluna em tabela que ja existe.
- **Receita e ajustes do canal sao DOCUMENTOS** (`recipes.spec_json`,
  `channel_settings.settings_json`), validados por `receitas.py` (stdlib pura),
  como o template da secao 5: campo novo nao vira migracao, campo desconhecido
  passa. **A agenda e o "feito para criancas" sao do CANAL, nao da receita**:
  valem para tudo o que o canal posta, pela receita ou a mao, e a 7.7 tera uma
  segunda receita no mesmo canal (`kind` = `ia`, ja no CHECK). Se o canal espera
  aprovacao continua sendo `channels.requires_approval` (7.1).
- **O laco chama o motor pela porta do painel**: o job da receita nasce no
  `/api/process`, dentro do processo, por `ASGITransport` (o desenho do MCP),
  com um token de 5 min do dono quando a auth esta ligada. Probe de qualidade,
  tenant, canal e resume valem igual; abaixo do piso de qualidade
  (`QUALITY_GATE_MIN_HEIGHT`, 720p) o video e recusado -- o
  `needs_confirmation` vira motivo, nao pergunta. Nao trocar por chamada
  direta ao `run_job`: seria uma segunda porta, e ela divergiria da tela.
- **Um video de cada vez por receita, e o ESTOQUE manda, nao o relogio**: com
  posts agendados + cortes esperando aprovacao para `DIAS_DE_ESTOQUE` (2) dias
  do canal, a receita nao corta -- sem isso o canal com aprovacao empilharia
  coisa esperando a pessoa. `ritmo.videos_por_dia` conta no fuso de quem usa.
  Uma volta por vez (`_TRAVA_DA_AUTOMACAO`, que o "verificar agora" tambem
  pega), a cada 5 min (`AUTOMACAO_TICK_SECONDS`); a busca, no maximo de 6 em 6
  horas quando a caixa esvaziou (`AUTOMACAO_BUSCA_HORAS`).
- **A licenca e conferida NO VIDEO, nunca so no filtro da busca**
  (`busca_cc.py`). Pela API (`search.list` com `videoLicense=creativeCommon` e
  `videos.list` com `status.license`) quando ha conta do YouTube conectada para
  MEDIR e busca na cota do dia (100, cota propria: `quota.cabe_busca`,
  debitada ANTES da chamada); senao pelo yt-dlp, num SUBPROCESSO como o
  `quality_probe.py`, com o filtro Creative Commons da pagina de resultados e
  a linha "Creative Commons Attribution license (reuse allowed)" da pagina de
  cada video. `desconhecida` nunca vira `cc-by`. Live, restricao de idade e
  duracao fora da pedida ficam de fora com o motivo em frase; pela API, o
  canal infantil busca com `safeSearch=strict`.
- **Links, live da Twitch e pasta pedem a confirmacao de direitos de quem
  usa** (`receitas.pronta`); a busca nao, porque so traz licenca conferida.
  **Trocar a fonte apaga a confirmacao** (`receitas.mesma_fonte`): quem
  confirmou uma lista de links nao confirmou a proxima. Link de playlist ou de
  canal vira os videos mais recentes dele; a live vira um BLOCO quando o canal
  esta no ar (a URL do canal cai no `TwitchLiveAdapter` do bloco 1.5).
- **A pasta do canal e `DATA_DIR/entrada/<nome>`**, com o nome no ESTADO da
  receita (renomear o canal nao a move) e validado antes de virar caminho. A
  chave do arquivo e pelo CONTEUDO (tamanho e 1 MB de cada ponta), nao pelo
  nome; arquivo que mudou nos ultimos 120 s pode estar sendo copiado e espera.
  O original fica: o job recebe um hard link em `uploads/`.
- **Nao repetir, em duas camadas.** A fonte: `automacao.chaves_usadas` junta o
  que qualquer receita cortou, o `source_licenses.key` e as URLs de `sources`
  (o que alguem cortou a mao tambem conta), e a candidata ja usada vira
  `repetido`. O corte: `publish_queue._repetido_na_plataforma` recusa o mesmo
  corte em duas contas da MESMA plataforma, inclusive de canais diferentes; o
  galho em plataformas diferentes e o desenho. Falhou/cancelado nao conta.
- **O credito nunca e o que se corta** (`publishers.base.com_credito`): vai no
  fim da descricao do YouTube, da legenda do TikTok e da legenda pronta para
  colar, e quem encolhe para caber e o resto do texto. No idioma do canal (pt,
  en, es). A versao da CC BY (3.0 ate jul-2025, 4.0 depois) sai da data de
  envio: nem a pagina nem a API a dizem.
- **A origem mora na PASTA do projeto** (`.origem.json`, ao lado do `.canal`) e
  em `source_licenses`: e da pasta que o credito sai na hora de publicar,
  porque a lista de projetos e o pacote vem do disco e o banco falha aberto.
  **Os fatos da pagina vencem o pedido** (`licencas.juntar`): um pedido que
  diga "Creative Commons" nao passa por cima de uma pagina que diz licenca
  padrao. Video colado a mao tambem ganha origem (o probe de qualidade le a
  pagina); upload sem nada declarado nao ganha origem inventada.
- **O fim do job** (`app._automacao_depois_do_job`, chamado no
  `run_job_wrapper` e reconciliado pelo laco se o motor caiu no meio): os
  cortes de maior nota, ate `cortes_por_video`, vao para a caixa de aprovacao
  ou direto para a agenda do canal, um galho por conta. Idempotente.
  **Aprovado que nao entrou em conta nenhuma volta a esperar**
  (`voltar_aprovacao`), com o motivo: "aprovei e sumiu" seria o pior desfecho.
- **"Feito para criancas"** (`receitas.feito_para_criancas`): a escolha
  explicita do canal vence; sem ela, decide o nome do nicho (infantil, kids,
  desenho...). Pela API o YouTube recebe `selfDeclaredMadeForKids`; no pacote
  do dia, o LEIA-ME manda marcar. **Marca se o canal do PROJETO ou o da CONTA
  de destino for infantil** (`app._para_criancas(job, conta)`): um projeto sem
  canal publicado na conta do canal infantil e envio do canal infantil, e
  marcar a mais so desliga os comentarios daquele video -- marcar a menos e o
  erro que a lei pune. **Banco fora do ar na hora de publicar faz o envio
  falhar, e nao sair desmarcado** (`_para_criancas` e `canais.canal_da_conta`
  levantam).
- **O fuso de quem usa** (`fuso.py`): o painel manda o do navegador
  (`PUT /api/fuso`, o nome e a diferenca em minutos) a cada vez que abre, e o
  motor guarda por tenant em `DATA_DIR/fuso.json`. As janelas de cada conta
  (`scheduler.AgendaDaConta`), a trava do post atrasado, o "videos por dia" e
  o pacote do dia usam esse fuso. A diferenca em minutos vai junto porque o
  `zoneinfo` precisa da base de fusos, que o Python do Windows nao traz; sem
  nada guardado, vale o do processo, que era o comportamento de antes.
- **O template da receita chega ao pipeline por arquivo**
  (`caption_template.json` na pasta do job, `CAPTION_TEMPLATE_FILE`): a legenda
  automatica do `main.py` ja sai no estilo escolhido, sem segunda passada.
- **O CRUD levanta, o laco nao**: salvar receita da 400/503 com o motivo; o
  que o laco faz sozinho vai para `recipes.state_json` (a situacao, a ultima
  busca, o erro), que a tela mostra.
- No painel: a aba **Automacao** do canal (`components/automacao/`: a
  situacao, o editor da receita, a caixa de entrada de fontes e a de
  aprovacao com a previa do corte), a **agenda do canal** nos Ajustes
  (`AgendaDoCanal.jsx`), o **calendario** da semana na Agenda
  (`CalendarioDosCanais.jsx`, no relogio de quem olha) e o resumo no
  **Inicio**. **O editor nasce da receita gravada e so remonta quando ela e
  gravada** (`key={receita.updated_at}`): o recarregar de 30 s nao pode apagar
  o que a pessoa digita. O texto do "agendar" descreve a agenda do CANAL do
  destino (`lib/publicacoes.canalDoDestino`). Motor anterior a 7.5 responde
  404 nas rotas novas, e a aba diz para atualizar.

**As series em partes** (`series.py`, `playlists_youtube.py` e o modo serie do
`main.py`; etapa 7.6):

- **`series.py` e stdlib pura e decide toda a regra**: quantas partes (o trecho
  dividido pelo alvo, meio para cima), onde cortar (a maior pausa da fala a ate
  `FOLGA` = 20% do ponto exato, com bonus para fim de frase), titulo
  ("Nome - Parte N", ate 100), descricao ("Parte 3 de 60 — Nome") e a ordem na
  hora de postar (`planos`, `seguradas`, `paradas`, `entram_na_playlist`). O CI
  exercita tudo sem torch.
- **As partes sao CONTIGUAS**: o fim de uma e o comeco da seguinte, e a parte
  comeca `ANTECEDENCIA_S` antes da primeira palavra. Nao "melhorar" deixando
  respiro entre elas: o pronto-quando e "sem buraco e sem repeticao", e o teste
  soma as partes contra o trecho.
- **O pedido mora na pasta do job** (`serie.json`, `series.gravar_spec`), e e
  por ele que o `main.py` entra no modo serie -- nao por argumento: o manifesto
  de resume roda o mesmo comando, e o arquivo sobrevive ao reinicio. O `id` da
  serie nasce no pedido, e `main.cortes_da_serie` reaproveita as partes do
  metadata quando o id bate: a retomada corta as MESMAS partes.
- **Sem LLM**: a deteccao vira `cortes_da_serie`, o hook grounding nao roda, e o
  `/api/process` com `serie` nao pede chave. O layout picker continua (com
  chave), degradando como sempre sem ela.
- **O "Parte N" no video e o gancho**: `auto_hook_clip(..., seconds=, style=)`,
  com `seconds=0` para o clipe inteiro (`series.segundos_do_rotulo`).
- **Parte que falhou tenta de novo, sozinha, e depois sem reenquadrar**
  (`main.parte_sem_reenquadrar`: o quadro inteiro sobre o `fundo_desfocado`).
  Um buraco na serie e pior que uma parte com enquadramento simples. Sem nenhuma
  das tres, ela vai para `serie.faltando` no metadata, e a tela diz qual -- sem
  inventar causa: o log tem o erro de cada tentativa.
- **Retomada**: `serie_progresso.json` anota cada parte que terminou a cadeia
  inteira (`series.marcar_pronta`, depois do `CLIP_READY`). O metadata e escrito
  ANTES do render, entao `_recover_jobs_from_disk` NAO da por pronto um job com
  manifesto e `series.incompleta`, e o scan de resume o retoma. O job que
  terminou sem uma parte (a que falhou tres vezes) nao tem manifesto, e e
  recuperado normalmente.
- **As escolhas do job viajam no manifesto** (`app.ENV_DO_JOB`, lista fechada):
  ate aqui um job retomado perdia layout, legenda e template e rodava com os
  padroes. Lista fechada porque o `env` do manifesto vira ambiente do
  subprocesso.
- **O indice do corte e o `clip_index`, nunca a posicao na lista.** O resultado
  so traz o que renderizou, entao com o 3 de 5 falhando `result['clips'][2]` era
  o 4: publicar o corte 3 subia o arquivo do 4 (numa serie, a Parte 4 com o
  titulo da 3). Todo acesso passa por `app._clip_em_memoria` /
  `job_registry.indice_do_corte`, e no painel por `lib/cortes.js`. A recuperacao
  do disco anota o indice E filtra o que nao esta la, como o fim do job.
- **Quatro tabelas** (`series`, `series_parts`, `series_playlists`,
  `series_playlist_items`; migracao `a7c3e9f1d502`), pela regra da Fase 7.
  `job_registry.registrar_serie` grava no fim do job, idempotente, so as partes
  com linha em `clips`.
- **A ordem na hora de postar** (`app._uma_volta_do_agendador`, `series.planos`):
  por (serie, conta), uma parte so sai depois da anterior -- publicada, pulada, ou
  entregue a fila manual, que nao segura nada. A que falhou ou esta subindo
  SEGURA as seguintes (`segurar`); destravada com partes vencidas, `replanejar`:
  a primeira sai agora se a trava deixar (`scheduler.pode_sair_agora`) e as
  outras ganham horarios nas janelas da conta (`scheduler.replanejar_fila`), na
  ordem. O resto passa pela `triar_vencidas` de sempre. Outras contas nao
  esperam.
- **Presa subindo vira falhou** (`publish_queue.destravar_presas`, 30 min): so a
  `publishing` que nenhum envio deste processo carrega (`EM_VOO`). Sem isso, um
  PC desligado no meio do envio deixaria a serie daquela conta parada para
  sempre. **Tentar de novo** (`POST /api/publicacoes/{id}/tentar`) aceita
  `failed`, com a hora de agora, e desde a 7.12 o `cancelled` ("pôr de volta na fila"):
  na proxima janela livre da conta, ou agora se for parte de serie. **Pular** (e tirar
  da fila) e o DELETE de sempre, e so esse botao desfaz: agendar o projeto de novo, ou a
  automacao, nunca traz de volta o que a pessoa tirou.
- **"Agendar quando ficar pronta"** (`app._serie_depois_do_job`, no
  `run_job_wrapper`): so com canal, sem caixa de aprovacao (pedir a serie ja e a
  aprovacao), uma vez so (`agendada_em` no `serie.json`). O painel nao oferece
  "publicar agora" numa serie.
- **A playlist e a terceira conexao do YouTube, `organizar`**, com o escopo
  `youtube` inteiro -- o Google nao tem escopo so de playlist. Por isso separada e
  opcional, e o `youtube_oauth.ESCOPO` de publicar continua so `youtube.upload`.
  Credencial em `vault://local/youtube-playlists/<handle>`. `_arrumar_playlists`
  roda depois de cada volta do agendador, no maximo a cada
  `PLAYLIST_TICK_MINUTES` (5): cria a playlist quando a primeira parte sai e poe
  as publicadas na ordem (`entram_na_playlist` para na primeira que ainda vai
  sair). 50 unidades por chamada, debitadas ANTES; o que nao cabe hoje entra
  amanha. Playlist apagada no YouTube e esquecida e refeita.
  `YOUTUBE_PLAYLIST_PRIVACY` (padrao `public`; valor fora da lista vira
  `private`).
- **No painel**: `SerieInput.jsx` (`#/criar/serie`), `lib/serie.js` (a previsao
  de partes e a conta do motor, e ha teste comparando), e na fila a serie e UM
  item (`agruparNaFila`, `resumoDaSerie` em `lib/publicacoes.js`): uma linha por
  conta com a contagem e a parte que pede atencao, com as acoes dela, e as
  partes num clique. Aberta, uma live de 1 hora eram 60 grupos com a parte que
  falhou no fim da pagina. A aba Agenda do canal lista tambem `failed` e
  `publishing` (`Canal.NA_FILA`): e o que destrava as partes paradas.
- **O site novo com o programa velho nao envia serie** (`/api/config.series`,
  `SerieInput.motorAntigo`). Um motor de antes da 7.6 IGNORA o campo `serie` do
  `/api/process` e faria cortes comuns escolhidos pela IA, sem erro nenhum -- e o
  site e publicado antes de o programa de quem usa ser atualizado.

**O video criado por IA** (`midia_ia.py`, `estilos.py`, `criacoes.py`,
`criar_video.py`, `montagem.py`; etapa 7.7, ADR-013):

- **O estilo e do CANAL e e escolhido, nunca deduzido** (decisao do autor,
  26-set-2026): `estilos.py` e o documento (stdlib pura, campo desconhecido
  passa, como o template), `creation_styles` guarda um por canal, e nada ali le o
  nicho -- ha teste. As imagens dos personagens moram em
  `DATA_DIR/estilos/<id do estilo>/`, com o nome gravado pelo motor
  (`<pid>-<6hex>.png`); o documento so guarda o NOME, e um nome que nao casa com
  o padrao vira None (o documento vem do corpo de uma requisicao).
- **O personagem consistente e a imagem de referencia**, gerada (uma imagem da
  cota) ou enviada pela pessoa, e aprovada por ela. Toda cena em que ele aparece
  leva a imagem ao FLUX.2 klein (Workers AI, ate 4 referencias, multipart mesmo
  sem imagem); a reserva, FLUX.1 schnell, nao aceita referencia, e o log diz.
  **Personagem sem imagem impede criar** (`_por_que_nao_cria`): um video com ele
  sairia diferente a cada cena.
- **A imagem enviada chega em JSON (data URL), nunca multipart**: pedido JSON de
  outra origem passa pelo preflight do CORS, multipart nao. Mesmo motivo do
  avatar do canal.
- **Um video e um job como os outros** (`POST /api/criacoes` -> `criar_video.py
  --pasta <job>`): os marcadores do `job_metrics` (estagios `c1_roteiro` a
  `c5_montagem`, `CRIACAO_STAGES` no `app.py`, e a barra escolhe a lista pelo
  nome do estagio), o `CLIP_READY` e o `<base>_metadata.json` com um item em
  `shorts`. Por isso fila, cancelar, retomada, tela do projeto, publicacao e
  agenda valem sem codigo novo. **O metadata e escrito por ultimo**: presente =
  pronto.
- **O pedido leva uma COPIA do estilo e das imagens** (`criacao.json`,
  `referencias/`): editar o estilo no meio nao muda um video em andamento.
- **Nada e refeito**: roteiro, cada `cena_XX`, a narracao e a transcricao ficam
  na pasta, e o job retomado (ou o "continuar", `POST
  /api/criacoes/{id}/continuar`) pula o que ja existe. Cota gratis e o motivo.
- **A cota e conferida ANTES**: `_por_que_nao_cria` e o `gerar_imagens` recusam
  quando as imagens que faltam nao cabem hoje (`midia_ia.imagens_que_cabem`, os
  neurons em `OUTPUT_DIR/.midia_budget.json`, dia UTC para o Cloudflare e do
  Pacifico para o Gemini). Metade das imagens hoje e o resto amanha deixaria um
  video parado no meio. O debito e ANTES da chamada e volta quando o erro prova
  que nada foi gerado.
- **Roteiro com cenas demais junta as vizinhas mais curtas**
  (`estilos.juntar_cenas`): cada cena e uma imagem da cota, e cortar as ultimas
  perderia o fim da historia.
- **A legenda e o texto do ROTEIRO no tempo da voz** (`montagem.palavras_do_roteiro`,
  `difflib` sobre as palavras sem acento): o whisper so da o tempo. Ele erra o
  nome do personagem, e e essa transcricao alinhada que vai ao metadata -- o
  `/api/subtitle` le dali ao trocar o estilo. Cada palavra sabe a `cena`, e a
  cena troca de imagem quando a fala dela comeca.
- **Saem dois arquivos, do mesmo grafo** (`montagem.comando(...,
  saida_legendada=)`): `criacao_clip_1.mp4` e `subtitled_<ts>_criacao_clip_1.mp4`,
  como num corte do pipeline. O limpo e o que deixa trocar a legenda sem queimar
  uma por cima da outra. O movimento das cenas (o `zoompan`, a parte cara) e
  calculado uma vez so.
- **O video de IA parado volta do disco como `failed`** (`_criacao_parada`, no
  `_recover_jobs_from_disk`): sem metadata e sem manifesto ele sumia da lista
  depois de um reinicio, e a tela dizia "nao existe mais" -- justo no video que
  so precisa de "continuar".
- **A receita de IA** (`recipes.kind = 'ia'`, `receitas.normalizar_ia`,
  `app._cuidar_da_receita_ia`): uma ideia por video, na ordem; acabada a lista,
  uma nova sobre o tema. Passa pela MESMA porta do painel (`/api/criacoes` por
  `_chamar_o_motor`, com `receita_id`), e o fim do job (`_ia_depois_do_job`, no
  `run_job_wrapper`) manda para a caixa de aprovacao ou a agenda do canal, como
  a de cortes. O estado mora em `recipes.state_json` (`criando`, `feitas`,
  `puladas`, `hoje`); o que parou continua ate `TENTATIVAS_POR_VIDEO` (3) e
  depois a ideia e pulada. Salvar a receita devolve as puladas.
- **Nao repetir o tema**: `creations` guarda ideia, titulo e roteiro, e
  `criacoes.temas_do_canal` vai no pedido (`ja_feitos`) para o roteiro.
- `/api/config.criacao` e a marca do motor que sabe criar: o site e publicado
  antes do programa de quem usa ser atualizado.
- `tests/test_criar_video.py` roda o job de ponta a ponta com o ffmpeg de
  verdade (rede, IA de texto e whisper imitados).

**O video longo** (`capitulos.py`, `compilacao.py`, `compilar_video.py` e o
formato `longo` do `criar_video.py`; etapa 7.8):

- **Dois caminhos, uma tela** (`#/criar/longo`, `components/longo/`): o episodio
  criado por IA (a maquina da 7.7, deitada, de 2 a 10 minutos) e a compilacao
  dos cortes que ja existem. Os dois sao 1920x1080 e **vao so para o YouTube**
  (`app.PLATAFORMAS_DO_VIDEO_LONGO`; o `lib/publicacoes.js` repete a lista, e ha
  teste comparando). O corte leva `formato: "longo"` no metadata, o
  `RenderedClip.longo` carrega isso, e `_fora_do_destino` pula o galho do TikTok
  e do Instagram: no canal com as tres contas, ele sai so no do YouTube.
- **O pacote do dia do TikTok e do Instagram nao leva o video longo**
  (`_vai_no_pacote`), e o `/api/publicacoes/dias` conta por plataforma
  (`por_plataforma`; `cortes` continua sendo o total, que o painel antigo le).
  Achado no passeio pelas telas: o botao do pacote do TikTok contava a
  compilacao, e o ZIP a levaria.
- **O episodio e o mesmo job da 7.7**, com `formato: "longo"` no pedido
  (`/api/criacoes` com `duracao_min` e, opcional, `historia`). Uma imagem a
  cada 15 s de fala (`estilos.cenas_do_longo`, 8 a 40), 1344x768 (as medidas
  trocadas: os mesmos neurons), e a cota e conferida pela DURACAO antes do job
  -- as imagens E as chamadas de voz.
- **A narracao sai em blocos de ~2,5 minutos** (`estilos.blocos_de_narracao`,
  `CARACTERES_POR_BLOCO`): numa chamada so, a voz do Gemini degrada em falas de
  varios minutos. O bloco quebra entre cenas, cada um vira
  `narracao_bloco_NN.wav`, e o `montagem.juntar_wavs` os junta com uma pausa. O
  bloco pronto nao e pedido de novo numa retomada: cada um e uma chamada da cota.
- **A historia mora no roteiro guardado** (`creations.script_json`: `historia`,
  `episodio`, `resumo`), e nao em tabela nova -- `creations` ja existia, e o
  `create_all` nao acrescenta coluna. O episodio novo le o titulo e o resumo dos
  anteriores (`ANTERIORES_NO_ROTEIRO`) e continua de onde o ultimo parou.
  **Enquanto o anterior nao terminou, o proximo e recusado** (o resumo so
  existe no fim do job), e o numero e dado sob `_TRAVA_DOS_EPISODIOS`: dois
  cliques nao saem com o mesmo numero. O pedido ja nasce no banco com a
  historia e o numero (o roteiro preliminar), e e isso que faz o proximo esperar.
- **Os capitulos seguem as regras do YouTube, ou nao saem**
  (`capitulos.validos`): o primeiro em 0:00, pelo menos tres, cada um com 10 s.
  Uma lista fora delas e ignorada inteira pelo YouTube, sem aviso. O capitulo
  curto sai e o trecho fica com o anterior. No episodio, o roteiro diz em que
  cena cada um comeca; na compilacao, cada corte com titulo abre um. A lista vai
  na descricao (`capitulos.na_descricao`), e o painel preve a mesma pela mesma
  regra (`lib/compilacao.js:capitulosPrevistos`, conferida no `node`).
- **A compilacao sai da ORIGEM deitada** quando ela ainda esta no disco
  (`_locate_source`); sem ela (upload que a limpeza levou, video de IA), entra o
  proprio corte limpo em pe, no meio do quadro, sobre uma copia desfocada dele,
  e a tela diz isso antes. Um ffmpeg so (`compilacao.comando`): `-ss`/`-t` por
  entrada, o mesmo grafo por trecho, 0,25 s de escuro de cada lado da emenda, e
  o `loudnorm` DENTRO do grafo (`_filtro_de_audio`) -- o ffmpeg recusa `-af`
  num audio que sai de `-filter_complex`. Com legenda, `split` no video e
  `asplit` no audio: um rotulo so vai a uma saida.
- **Um corte re-editado no editor entra pelos trechos da edicao**
  (`_trechos_do_corte`, pela `recipe`), e nao pela faixa `start`/`end`: o
  recut grava ali a faixa que COBRE os trechos, com o que a pessoa tirou do
  meio. Da origem, um pedaco por trecho; sem ela, o arquivo limpo da edicao
  (`_recorte_limpo`: `recut_*`, nunca o `subtitled_`), ou o corte limpo
  original nos trechos que cabem nele. O pedaco seguinte vem com `continua`:
  sem escurecer entre eles e sem abrir capitulo. Os limites (2 a 60) contam
  CORTES (`compilacao.quantos_cortes`), o minimo de 1 s vale para o corte
  inteiro, e `ENTRADAS_MAX` (120) segura quantos arquivos o ffmpeg abre. O
  `/api/jobs/{id}/cortes` da a duracao da edicao, que e a que a tela soma.
- **A legenda da compilacao e a transcricao dos projetos**: as palavras de cada
  corte, no tempo da compilacao (`transcricao_do_plano`), no preset deitado
  (`montagem.legenda_horizontal`: o ASS mede a letra pela altura, e o preset do
  Short num quadro deitado sairia com a letra de um Short). Saem o limpo e o
  legendado do mesmo grafo, como num corte.
- **O credito das fontes CC BY e resolvido no pedido** (`creditos` no
  `compilacao.json`) e entra na descricao ao publicar, uma linha por fonte.
- **`sources.adapter` aceita `compilacao`** (migracao `c5f0a8e2d417`; o
  `db_acerto` leva o CHECK novo aos bancos que existem).
- **A compilacao e um job como os outros** (`compilar_video.py --pasta`,
  estagios `k1_trechos` a `k3_montagem`, `COMPILACAO_STAGES`). A que parou volta
  do disco como `failed` (`_compilacao_parada`) e **monta de novo inteira**
  (`POST /api/compilacoes/{id}/refazer`): nada ali gasta cota. Um trecho cujo
  arquivo sumiu para o job dizendo qual.
- **Arquivo acima de 64 MB sobe ao YouTube em pedacos, com retomada**
  (`youtube_api._enviar_em_pedacos`): pedacos de 8 MB, o 308 diz ate onde chegou
  (`proximo_byte`), e uma queda pergunta onde parou (`bytes */total`) e retoma
  dali, com espera crescente; cada pedaco que chega zera a conta de quedas. O
  404/410 e a sessao que expirou: ai a publicacao inteira tenta de novo. O
  Short continua no PUT unico, o caminho que ja funcionava.
- **O site novo com o programa velho nao cria video longo**
  (`/api/config.video_longo`): um motor de antes da 7.8 IGNORA o `formato` do
  `/api/criacoes` e faria um video curto no lugar do episodio, sem erro nenhum.
- **No painel**, o destino de publicar um video longo so lista contas do
  YouTube, e o canal inteiro so vale (e so se rotula) pelas contas dele que
  aceitam (`serveDeDestino`) -- o rotulo dizia "TikTok, Instagram, YouTube".
  "Sem destino" continua sendo so "nenhuma conta aqui" (`contasDoLugar`): a
  lista filtrada nao pode esconder o seletor de projeto da Agenda. Na tela do
  episodio, a linha do estilo nao diz a duracao do video curto
  (`resumoDoEstilo(spec, { duracao: false })`).
- `tests/test_compilacao.py` monta a compilacao com o ffmpeg de verdade, da
  origem e do corte em pe; `tests/test_criar_video.py` faz um episodio em
  blocos; `tests/test_painel_do_video_longo.py` roda as regras da tela no
  `node` contra as do motor.

**As plataformas chinesas** (`plataformas.py`, `traducao.py`, `chamar_llm.py`;
etapa 7.10, ADR-015): Douyin, Kuaishou, Bilibili e Xiaohongshu.

- **`plataformas.py` e o lugar do que e da plataforma**: ids, nomes, idioma do
  post, limites de titulo, texto e hashtags, tags em campo proprio, video longo,
  medida. Quem repete a lista e comparado com ele por teste: `db_models.PLATFORMS`
  (o CHECK), `publish_queue.PLATAFORMAS`, `analises`/`calibracao.PLATAFORMAS` (as
  `MEDIDAS`), `links_de_post._LEITORES` e, no painel, `lib/plataformas.js`.
  Plataforma nova e: o registro, o CHECK (migracao; o `db_acerto` leva ao banco
  que existe), o leitor de link e o icone.
- **Sem API de publicacao para uma pessoa de fora da China**, o driver e o
  `manual`: pacote do dia e "ja publiquei", o caminho do Instagram na 7.3d. Nada
  de navegador (ADR-010).
- **O texto do post vai em chines** (`traducao.py`), e roda num SUBPROCESSO
  (`python traducao.py`, o pedido pela entrada padrao): o `llm_cascade` guarda por
  processo o que recusou (chave recusada, modelo inexistente), e no servidor isso
  duraria ate o reinicio -- uma chave corrigida nas Configuracoes continuaria
  recusada. E o prazo (`TRADUCAO_TIMEOUT_SECONDS`, 120) mata o provedor travado.
  - Uma chamada por pacote (lotes de `LOTE`), guardada pelo TEXTO de origem em
    `traducoes.json` na pasta do projeto: um titulo que mudou e traduzido de
    novo, o mesmo texto nunca.
  - Falha aberto: vai o original, o LEIA-ME marca o corte e a publicacao diz no
    `detail` (`SEM_TRADUCAO`). Quem chama e `app._na_lingua_da_plataforma`, no
    pacote, no `/api/publicar` e no agendador, uma traducao por vez
    (`_TRAVA_DA_TRADUCAO`).
  - O credito da fonte (7.5) fica como veio: e o que a licenca exige.
- **`chamar_llm.chamar_provedor` e a tentativa num provedor fora do `main.py`**:
  era do `criar_video`, e saiu de la quando a traducao virou o segundo chamador.
- **A legenda nas regras de cada app** (`publishers/manual.py`): onde o app tem
  campo de titulo (Douyin 30, Bilibili 80, Xiaohongshu 20), a primeira linha e o
  titulo no limite e o `texto_max` vale para o resto; as tags do Bilibili saem na
  ultima linha, sem `#` (`tags_do_campo`). **Sem numero publicado (Kuaishou), sem
  limite**: cortar por palpite e pior que o app avisar.
  - O nome do arquivo no ZIP sai do titulo ORIGINAL quando o texto foi traduzido:
    do chines o `slug` so guardaria os numeros ("小猫1" viraria "1").
- **Os links como o app os copia** (`links_de_post.py`): `extrair_link` tira o
  link do texto do "compartilhar" -- so quando ha espaco ou letra fora do ASCII,
  entao o link puro (ate sem `https://`) segue como era. O link curto e guardado
  como o app o escreveu, sem barra a mais, e seguido por ate dois
  redirecionamentos (`SALTOS_DO_LINK_CURTO`). O Kwai e o bilibili.tv sao outras
  plataformas, e recusados. O `xsec_token` do Xiaohongshu FICA no link: sem ele a
  nota nao abre fora do app.
- **O video longo vai tambem ao Bilibili** (`plataformas.VIDEO_LONGO`; o
  `lib/publicacoes.js` repete, e o teste compara).
- **Nenhuma e medida.** A coleta ja pulava plataforma sem coleta; o aviso
  "conecte para medir" (`_contas_para_medir`, `contasSemMedir`) e a calibracao
  contam so as `MEDIDAS` -- o post do Bilibili contaria para sempre como "sem
  numeros". O "ja publiquei" com link curto sem rede nao fala em medir.
- **O site novo com o programa antigo**: `/api/contas` e `/api/canais` mandam
  `plataformas`, e o painel so oferece essas (`plataformasDoMotor`); sem a lista,
  as tres de sempre. Um programa de antes da 7.10 recusaria a conta ao salvar.
- **As contas saem na ordem das plataformas** (`listar_contas`), nao na do banco:
  com sete, a lista vinha embaralhada.
- **O video em si fica no idioma original.** Legenda queimada em chines e a
  funcao "Idiomas" do plano, e o autor a deixou para depois (1-out-2026). Ela
  **nao pede rebuild**: a legenda le as fontes de `fonts/` pelo `fontsdir`, e uma
  fonte com os caracteres entra ali -- mas o estilo tem de chama-la pelo NOME,
  porque a fonte reserva da libass vem do fontconfig, que so conhece as da
  imagem. (A primeira versao desta linha dizia "rebuild de 40 minutos"; estava
  errado.)

**A frota de aparelhos** (`adb_cliente.py`, `frota.py`, `frota_aparelho.py`,
`frota_roteiro.py`, `frota_limite.py`, `frota_registro.py`,
`publishers/aparelho.py`; etapa 7.9, ADR-016):

- **O adb e falado pelo protocolo, nao pelo binario** (`adb_cliente.py`, stdlib
  pura): o servidor do adb na 5037 (`host:devices-l`, `host:connect`,
  `host:pair`, `host:transport` + `exec:` e `sync:`). Nenhuma dependencia nova e
  nenhum rebuild. O binario e do Google e de quem usa (`winget install --id
  Google.PlatformTools`), nunca redistribuido. No Docker o servidor e o do
  Windows, por `host.docker.internal:5037`, ligado pelo `atalhos/celulares.bat`;
  no ajudante, `127.0.0.1:5037`, e o motor o liga sozinho (`ligar_servidor`).
  `ADB_SERVER` sobrescreve.
  - **O `host.docker.internal` chegar ao loopback do Windows veio de relato de
    terceiros**, e e a primeira coisa a confirmar no PC do autor. A reserva e o
    ajudante -- **nunca abrir o adb na rede** (`adb -a`): o servidor do adb nao
    autentica quem conecta, e qualquer um da rede rodaria comando no celular.
- **O codigo de saida vem de um marcador** (`; echo "@@vc-rc=$?"`): o `exec:`
  nao devolve status. `sh_ok` levanta quando nao e zero.
- **O que vem do painel e validado antes de virar pedido** (`serial_valido`,
  `endereco_valido`, `codigo_valido`, `aspas`): o serial entra num pedido ao
  servidor, e o resto vira linha de shell no aparelho.
- **Dois drivers, separados pelo RISCO** (ADR-010): `aparelho` (risco 0, entrega:
  termina `scheduled`, como o `manual`) e `aparelho-auto` (risco 0,5: toca em
  publicar e termina `published`). **A porta do consentimento e
  `publishers.consentiu`**: driver de risco acima de zero so entra se declara
  `aceita_consentimento` E o id dele esta em `Account.consentimentos` -- que so o
  banco preenche (`device_accounts.mode = 'automatico'` exige `consent_at`, num
  CHECK). O `browser` nao aceita consentimento. Nao trocar por lista de nomes.
  Os dois vem PRIMEIRO na `REGISTRY`: ligar a conta a um aparelho e dizer "esta
  conta posta por aqui". Nao entram no `driver_pref`: quem os escolhe e a
  ligacao com o aparelho.
- **O automatico tem tres travas, e o painel nao pula nenhuma**: o consentimento
  (o PUT da conta recusa `automatico` sem `consentimento: true`, e voltar a
  `entregar` apaga a hora), o roteiro ensinado com a tela de compartilhar do app,
  e o ensaio passando na MESMA versao do app. Faltou alguma na hora do post --
  inclusive o ADBKeyBoard, ou o app que atualizou --, vira entrega, com o motivo
  no detalhe; nunca erro.
- **O motor nunca toca as cegas** (`frota_roteiro.Executor`): acha cada alvo
  pela identidade (id, texto, descricao), nunca so pela posicao, e o botao de
  publicar tem de ter nome ou id (`validar`). Janela que ninguem ensinou, botao
  que nao aparece em `PRAZO_DO_PASSO_S`, aparelho bloqueado: para, guarda a tela,
  devolve o teclado e deixa o corte esperando a pessoa. Depois do toque de
  publicar, "saiu" e o botao sumir com a janela raiz em tela cheia; um dialogo no
  lugar e `duvida`, que espera a pessoa. **Nada de toque sorteado, digitar
  devagar ou pausa aleatoria** (ADR-016): imitar gente e disfarce, e o
  "Limites" do plano recusa.
- **A legenda e pelo ADBKeyBoard** (`ADB_INPUT_B64` em pedacos de 600 bytes,
  `ADB_CLEAR_TEXT`): o `input text` do Android nao escreve acento nem emoji.
  `com_adbkeyboard` devolve o teclado de antes aconteca o que acontecer -- a
  pessoa nao pode achar o celular com um teclado sem teclas.
- **O video entra como pelo "compartilhar" da galeria**: o arquivo em
  `Movies/Virtu Clips`, o scanner da galeria, o `content://` dela e `am start -a
  SEND`. Qual tela do app recebe e perguntado ao aparelho (`query-activities`) e
  escolhido por `plataformas.tela_preferida` / `telas_evitadas`; **com mais de
  uma possivel o motor nao chuta**, e o ensino pede a escolha
  (`FrotaErro.opcoes`). **Nunca `force-stop` no app.**
- **Limite por conta, debitado ANTES e devolvido quando nada chegou ao
  aparelho** (`frota_limite`, no dia de quem usa, `DATA_DIR/frota/limite.json`):
  3 de padrao e **15 de teto** (`db_models.LIMITE_DIARIO_MAXIMO`, o da via
  oficial do TikTok; CHECK no banco). Vale para a entrega tambem: um laco que
  abrisse o app cinquenta vezes seria o defeito que a 7.3a achou no agendador.
- **Uma trava por aparelho** (`frota_aparelho.ocupar`): ensino, ensaio e post nao
  se misturam no mesmo celular. **Uma conta mora num aparelho, e um aparelho tem
  uma conta por plataforma** (uniques em `device_accounts`): trocar de conta
  dentro do app seria mais um toque as cegas. Pedir a conta noutro aparelho a
  MOVE.
- **O que cada aparelho fez mora em disco** (`frota_registro`,
  `DATA_DIR/frota/<aparelho>/execucoes/`, as ultimas 50), com as telas em JPEG de
  360 px. **O nome da foto vira caminho**, entao `guardar` o reduz a
  `[a-z0-9-]`, e so o que casa com `_NOME` e servido ao painel.
- **As mensagens do motor vao para a tela COM acento** (os erros da API, o
  detalhe do historico e da fila); comentario e log, sem. A primeira versao saiu
  inteira sem acento ("botao", "nao"), e a conferencia das telas pegou.
- **O ensaio roda numa tarefa** e o painel acompanha pelo estado do aparelho
  (`_ENSAIOS`; `_TAREFAS` guarda a referencia, porque o asyncio so guarda
  referencia fraca). Nos testes, a tarefa e esperada no MESMO loop do pedido.
- **Quatro tabelas** (`fleet_settings`, `devices`, `device_accounts`,
  `device_scripts`; migracao `d9e3a7c1f5b8`), e o CHECK de `publications.driver`
  ganhou os dois drivers (o `db_acerto` leva a regra aos bancos que existem).
- **`tests/adb_falso.py` e um servidor de adb de mentira que fala o protocolo de
  verdade**, com um celular que simula as telas do Instagram: e por ele que o CI
  ensina, ensaia e publica. O resto -- o `uiautomator` lendo a tela de verdade, o
  ADBKeyBoard, o `host.docker.internal` -- e o Passo 18 do `COMO-EXECUTAR.md`.

**A qualidade dos cortes** (`silencios.py`, `emojis.py`, `progresso.py`,
`lib/qualidade.js`, `CarregamentoDosCortes.jsx`; etapa 7.2, sem a lista do
autor, que ainda nao chegou):

- **Tirar silencios corta so onde as DUAS medidas concordam**: a lacuna entre
  palavras da transcricao E o `silencedetect` abaixo do limiar (-35 dB). A
  transcricao sozinha cortaria um riso ou uma musica; o audio sozinho, a pausa
  de quem fala baixo. A pausa ENCOLHE para o `maxGapMs` (400 ms, metade de cada
  lado), nunca some -- inteira, a fala gruda e soa editada. Inicio e fim do
  corte nunca saem: o respiro e do `clip_selection`.
- **O resultado e um recorte do editor**: o `recipe` com os trechos no tempo da
  FONTE (mais `canonical_range` e o resumo em `silencios`) e o arquivo
  `recut_*`, feito a partir do corte enquadrado, que fica intacto. E por isso
  que legenda, troca de estilo, gancho, editor e compilacao (7.8) funcionam sem
  codigo novo, e que os limites sao os do editor (12 trechos, 0,5 s cada).
  Gancho e legenda queimam no tempo do recorte (`recut.virtual_transcript`).
- **Um ffmpeg so, cortado por QUADRO** (`trim`/`atrim` -> `concat`): sem
  alinhar ao quadro, cada emenda arredondaria a imagem e nao o som -- o defeito
  do render por trecho do `reframe_v2` (22-set-2026).
- Liga por `REMOVE_SILENCE=1` (a caixa do Criar e a receita) ou pelo template
  (`cuts.removeSilence`, com `thresholdDb` e `maxGapMs` -- este validado entre
  100 e 3000). Falha aberto: o corte segue como saiu do enquadramento.
- **Os emojis sao escolhidos por um DICIONARIO** (`emojis.CONCEITOS`, pt/en/es),
  nao pela IA: gratis, sem cota, a mesma resposta toda vez (trocar o estilo nao
  troca os emojis), e vale para a serie, que nao chama IA. Ficam de fora a
  palavra de figura ("todo mundo", "meu Deus"), bandeira (o Windows nao tem
  emoji de bandeira: sairiam duas letras) e emoji novo demais para a fonte do
  Windows 10. Teto: um a cada 6 s, 8 por corte, 2,5 s entre dois, o mesmo no
  maximo 2 vezes e nunca seguido.
- **O emoji e PNG por cima, nao texto do ASS**: medido em 6-dez-2026, a libass
  desenha emoji em branco e preto. O Pillow o desenha com a fonte de emoji do
  `hooks.py`, e o ffmpeg o sobrepoe na MESMA passada da legenda
  (`burn_subtitles(..., sobreposicoes=)`): nenhum encode a mais. Se a queima
  com sobreposicoes falhar, a legenda e queimada de novo sem elas -- nunca um
  corte sem legenda por causa de emoji.
- **A posicao e a da libass, medida**: PlayResY 288 e PlayResX 384 (a libass
  completa 4:3), margem lateral 10, a letra do tamanho das metricas "win"
  (OS/2) da fonte. Errar para MAIS linhas so deixa um respiro; para menos, o
  emoji cobriria as palavras -- por isso, sem a fonte em disco, a largura de
  cada letra e estimada pelo lado largo (0,62).
- **O metadata guarda so `emojis: true`**: os emojis sao recalculados da
  transcricao a cada queima, entao acompanham o recorte, as pausas tiradas e
  as palavras corrigidas no modal. No `/api/subtitle`, `true`/`false` muda e
  fica gravado; nulo deixa o template decidir, se ele traz `captions.emojis`,
  e senao mantem o que o corte tinha (trocar a cor nao os tira). Dublagem sai sem emoji: a transcricao guardada nao e a dela. Ligam
  por `CAPTION_EMOJIS=1` ou `captions.emojis` do template, que o
  `kwargs_de_legenda` pula -- o `generate_ass` nao o recebe.
- **A IA escolhida vai NA FRENTE, e as outras ficam de reserva**
  (`LLM_PRIMEIRO`, variavel do job): escolher um modelo nao pode deixar o job
  sem deteccao no dia em que ele cair. So reordena o que ja esta na ordem --
  nunca acrescenta quem o `LLM_CASCADE` deixou de fora. Id desconhecido e 400
  (`llm_cascade.id_conhecido`); id conhecido sem chave cai pelo filtro de
  sempre.
- **O estilo da criacao e um preset sem template salvo** (`estilo_legenda`):
  vira `{"captions": {"preset": ...}}` no `caption_template.json` do job; com
  `template_id` junto, troca so a legenda do template (area segura e cortes
  continuam). Preset desconhecido e 400.
- `ENV_DO_JOB` guarda as tres variaveis (`REMOVE_SILENCE`, `CAPTION_EMOJIS`,
  `LLM_PRIMEIRO`): o job retomado continua com as escolhas.
- **O carregamento tem numero SO onde ha medida** (a regra de 13-set-2026): a
  porcentagem e so do ENQUADRAMENTO -- os quadros do `-progress` do ffmpeg do
  `reframe_v2` sobre os do corte, a mesma soma da linha `⏱️ corte N` do log --,
  e as outras fases vao pelo nome. Marcadores no stdout (`__FONTE__`,
  `__CORTE__`, `__QUADROS__`), consumidos e descartados pelo `app.py` como o
  `CLIP_READY`, e so com `CORTES_PROGRESSO=1`, que o job liga: o recorte do
  editor roda o mesmo reenquadramento DENTRO do servidor e nao pode encher o
  log dele.
- **O `-progress` sai por `reframe_v2._run_com_progresso`**: o stderr e lido
  numa thread (o cano cheio travaria o ffmpeg) e o prazo e um `Timer` que mata o
  processo e vira `TimeoutExpired`, como o `_run` de sempre. Um aviso que
  quebra nao derruba o render. O numero do corte vem do NOME do arquivo
  (`numero_do_corte`); sem ele, nao avisa.
- **No prazo, morre a ARVORE no Windows e a leitura para** (6-dez-2026): o
  `ffmpeg` do PATH pode ser um atalho que abre o de verdade como filho (o shim
  do Chocolatey, no CI), e o `kill()` so derrubava o atalho -- o filho seguia
  mandando linhas, e um prazo de 0,5 s virou 60 s, o video inteiro. Agora e
  `taskkill /T` antes do `kill()` (`_matar_com_os_filhos`, o mesmo do
  `app._derrubar_arvore_no_windows`) e o laco para de ler no prazo. No Linux,
  nada de matar o grupo: ele e o do JOB, e levaria o `main.py` junto.
- **O tempo estimado e a MEDIANA do fator de tempo real** (parede / duracao da
  fonte) dos ultimos 10 jobs DO MESMO TIPO -- a serie renderiza o video inteiro,
  e misturar erraria os dois --, vezes a duracao desta fonte. Mediana para que
  um job que esperou a fila nao arraste os outros. Le banco e sidecar como o
  `/api/tempo`, casando por `job_id`, sem o proprio job, e UMA vez por job
  (`app._carregamento`); a cada pergunta muda so o restante.
- **Abaixo de 3 medidos nao ha numero, e a tela diz por que**: `sem_previsao`
  e `{"motivo": "fonte"}` (a duracao nao chegou: o painel espera calado) ou
  `{"motivo": "historico", "minimo", "medidos"}` (o painel diz quantos
  faltam). Historico ilegivel fica SEM motivo: "0 medidos" ali afirmaria o que
  ninguem leu. Passou da conta: `passou: true` e `restante_s` 0, nunca negativo.
- **`/api/config.qualidade` e a marca**: um motor de antes da 7.2 IGNORA os
  campos novos do `/api/process`, e o video sairia com as pausas sem erro. O
  painel so oferece o que esta la (`opcoesDoMotor`), e o `camposDoPedido` so
  manda o que ainda existe: template apagado, estilo desconhecido ou IA sem
  chave voltam ao padrao em vez de virar 400. Nada escolhido, o pedido e
  identico ao de antes.
- **No painel**: o "acabamento" no Criar (`MediaInput.jsx`, lembrado em
  `localStorage.os_qualidade`), as duas caixas na receita do canal (a dos
  emojis some com a legenda desligada), a caixa no modal de legenda de cada
  corte (com emojis o Remotion e pulado: ele nao os desenha) e o
  `CarregamentoDosCortes` embaixo da barra dos estagios, no projeto. As regras
  puras moram em `lib/qualidade.js`, conferidas no `node` contra o motor
  (`tests/test_painel_da_qualidade.py`).

**Os avisos, a saude das contas e o uso** (`avisos.py`, `saude.py`,
`/api/avisos*`, `/api/saude`, `/api/uso`; etapa 7.11, ADR-017):

- **O canal e o ntfy** (ADR-017): o app do celular assina um TOPICO, e o motor
  faz um POST com JSON. Stdlib pura, com a rede so em `_publicar` e
  `_cancelar`. A configuracao mora em `DATA_DIR/avisos.json` (0600; o token
  nunca volta ao site, `publico()`), e o historico e o estado de cada tenant em
  `DATA_DIR/avisos/`. Ligado ou nao o celular, o aviso existe: o Inicio le o
  historico.
- **O topico e a senha**: quem sabe o nome le os avisos. O sorteado tem quatro
  palavras sem acento e dois digitos; nome com menos de `TOPICO_MINIMO` (12)
  e recusado. **Nada de segredo no aviso**, porque ele passa pelo servidor de
  outra pessoa: `_link_publico` so deixa link https sem `mt=`, e o motivo de uma
  falha passa por `app._motivo_curto` (`_SEGREDOS_NO_ERRO`: a query de uma URL
  -- e la que o Instagram poe o `access_token` --, portador, `token=`/`key=`
  soltos ou num JSON citado, e caminho de arquivo, que no Windows diz o nome do
  usuario). Ha teste para cada um.
- **`app._avisar` nunca levanta**: o aviso e efeito colateral de quem esta no
  meio de outra coisa (publicar, coletar, o fim do job). O que e ESTADO -- a
  conexao vencida, a cota, o disco -- passa `chave` + `intervalo` e avisa uma
  vez, nao a cada volta do laco.
- **Toda leitura e escrita dos arquivos dos avisos passa pela `_trava`, e a
  rede nunca**: no Windows (o ajudante), o `os.replace` de quem grava falha com
  PermissionError enquanto outra thread tem o arquivo aberto para ler. Leitura
  nova fora da trava volta a abrir esse buraco, que no Linux nao aparece --
  `test_a_leitura_espera_quem_esta_gravando` falha antes.
- **O teto e nosso, abaixo do deles**: `AVISOS_POR_DIA` (80) contra os 250 por
  IP do ntfy.sh. Os do mesmo tipo que chegam juntos saem numa mensagem so
  (`mensagens`), a fila desiste depois de 30 min (`VALIDADE_NA_FILA`) e de 3
  tentativas, e o 429 com `42908` (o dia acabou no ntfy) para tudo ate a
  meia-noite UTC -- com a frase na tela. O laco (`_laco_dos_avisos`,
  `AVISOS_TICK_SECONDS`, 15) manda a fila e olha o disco a cada 30 min; abaixo
  de `AVISO_DISCO_MIN_GB` (5) livres, avisa o dono uma vez por dia.
- **O vigia do post perdido** (`avisos.vigiar`, chamado no fim de cada volta do
  agendador): deixa AGENDADO no ntfy o aviso do proximo post, para
  `FOLGA_DO_VIGIA` (30 min) depois da hora dele, sempre com o mesmo
  `sequence_id`. Cada post que sai muda o alvo e o aviso e SUBSTITUIDO, sem
  nunca chegar; com o PC desligado, ninguem substitui, e o ntfy entrega. Na
  volta, o motor ve que o agendado ja disparou e avisa "voltou". **So publica
  quando o alvo muda** -- o laco roda a cada minuto e cada pedido conta nas 250
  do dia --, e depois de resposta ruim espera `ESPERA_DO_VIGIA` (15 min). O post
  atrasado nao e alvo: ele ja esta com a trava da 7.3a.
- **`saude.py` e puro e devolve CODIGOS**; quem escreve e o painel
  (`lib/saude.js`). Tres niveis, e a conta fica com o pior item. **A queda de
  alcance e a unica conclusao tirada de numero**, e tem trava como as analises:
  `BASE_MINIMA` (500 views na semana anterior) e `QUEDA_MINIMA` (metade), e o
  item leva quantos posts sairam em cada semana. `FALHAS_PARA_PROBLEMA` (3 em 7
  dias): uma falha e acaso, tres sao padrao.
- **A autorizacao recusada fica MARCADA na credencial**
  (`publishers.base.marcar_vencida`, um `"vencido": "1"` no arquivo do cofre; no
  `env`, na memoria). O `invalid_grant` do Google e do TikTok vira
  `ConexaoVencida`; com a marca, `_conexao` diz `publicar_vencido` /
  `medir_vencido`, a cascata trata a conta como nao conectada (fila manual, nada
  se perde) e o botao do painel vira "conectar de novo". Reconectar regrava a
  credencial sem a marca. Sem ela, a conta seguiria "conectada" falhando todo
  post.
- **Marca so a credencial que foi recusada**: a recusa chega depois de uma ida
  a plataforma, e nesse meio a pessoa pode ter conectado de novo ou
  desconectado. `marcar_vencida` rele o cofre e nao mexe se o refresh token ja
  e outro (gravaria a conexao velha por cima da nova) nem se o arquivo sumiu
  (ressuscitaria a desconectada). Por isso **quem chama passa o segredo QUE
  USOU, nunca um relido do cofre** -- relido, ele casa sempre e a conferencia
  vira enfeite. O driver do TikTok acompanha a troca do token em `em_uso`.
- **A "reclamacao" e o "strike" sao o estado de cada video**
  (`publication_flags`, migracao `b1f6d3a8e472`): o coletor le `status` junto
  com os numeros (`metrics_collector.parse_situacao`: `rejected`, `deleted`,
  `failed`, ou a lista vazia, que e `sumiu`). **Resposta torta e None, nunca
  "recusado"**. Marca nova avisa uma vez (`recusado`); o video que volta de pe
  ganha `cleared_at`. Tabela nova, e nao coluna, pela regra da Fase 7.
- **`/api/uso` so le**: `llm_cascade.describe()` (a linha da IA e o teto de
  tokens OU de chamadas que esta mais perto de acabar; o `ready` falso do teto
  POR MINUTO nao pinta a barra), a cota do YouTube, a da midia de IA, os avisos
  do dia e o disco. O tamanho da pasta dos projetos e uma varredura: medido numa
  thread e guardado 10 min (`VALIDADE_DO_TAMANHO_DOS_PROJETOS`).
- **O `PUT /api/avisos` saiu com 500 na primeira versao**, e a causa vale para
  todo endpoint novo: um `_corpo_json` sincrono novo tinha o nome do
  `async def _corpo_json(request)` que ja existia mais abaixo no `app.py`, e o de
  baixo vencia -- em Python, a segunda definicao de nivel de modulo apaga a
  primeira sem aviso. Nenhum teste passava pelo HTTP. **Antes de criar helper no
  `app.py`, procurar o nome**; e endpoint novo ganha teste pelo `ASGITransport`
  (`tests/test_avisos_no_motor.py::TestTelas`).
- **No painel**: `AvisosNoCelular.jsx` (Configuracoes -> avisos no celular: os
  tres passos, o que avisar, o avancado), `AvisosRecentes.jsx` e
  `SaudeNoInicio.jsx` no Inicio, a saude no `PublicacoesTab` (secao contas) e
  `UsoELimites.jsx`; as regras em `lib/avisos.js`, `lib/saude.js` e
  `lib/uso.js`, conferidas no `node` contra o motor
  (`tests/test_painel_dos_avisos.py`). **A caixa de marcar muda na hora**
  (`comEscolha`) e volta se o motor recusar: so mudando na resposta, ela parecia
  nao ter sido clicada. `destinoDoAviso` so abre link https e caminho interno
  (`/x`, nunca `//x`). Motor de antes da 7.11 responde 404, e o painel esconde
  os blocos do Inicio e manda atualizar nas Configuracoes.

**O backup** (`copias.py`, `copias_fatos.py`, `copias_fora.py`, `/api/backup*`,
`atalhos/backup.bat`; etapa 7.12, ADR-018):

- **A copia e o `DATA_DIR` inteiro MENOS uma lista curta** (`copias._FORA`), e nao
  uma lista do que entra: arquivo novo que alguem criar ali entra sozinho. Se ele
  for segredo, poe-lo em `_SEGREDOS` (vai em `segredos/`, que a copia baixada e a do
  segundo lugar nao levam). O banco sai pelo backup do SQLite e passa pelo
  `integrity_check`: **banco com defeito nunca vira copia**, senao a retencao
  trocaria as boas pelas quebradas. `BACKUP_HORAS=0` desliga so a automatica.
- **A retencao conta os dias QUE TEM copia**, nao o calendario (8 horas, 7 dias, 5
  semanas, 6 meses): um PC desligado por um mes nao volta apagando as ultimas boas.
- **Restaurar e no BOOT** (`copias.aplicar_pendente`, no topo do `app.py`, antes de
  chaves, segredo de sessao e banco serem lidos). O endpoint so confere, guarda o
  que ha agora (motivo `restaurar`) e reinicia. Nao mover para depois de nada que
  leia o `DATA_DIR`. Interrompido, repete ate 3 boots; o que falha desiste na hora e
  diz (`restauracao.ok = false`).
- **Os fatos nao voltam no tempo, as escolhas voltam** (`copias_fatos.conciliar`): do
  banco de agora vao para o que volta os posts que foram ao ar (com link, medidas e
  playlist), os projetos, o que a automacao usou, as recusas e a senha. **Um post e
  "o corte N do projeto X na conta @y", nunca o id**: refazer a conta ou agendar outra
  vez depois de uma volta da outro id, e casado por id o corte sairia duas vezes. Tabela nova que guarde um FATO
  (algo que ja aconteceu no mundo) precisa entrar ali; a que guarda escolha, nao -- e
  um teste falha enquanto a tabela nova nao disser qual das duas ela e. **A agenda que
  volta ja tem de sair dali sem repeticao** (`_nao_repetir`: o corte que mudou de conta
  na mesma plataforma): quem recusa o repetido e o `agendar`, e o laco nao pergunta.
- **Enquanto `data/backup/conferencia.json` existe, nada e postado nem cortado**
  (`_parado_pelo_backup`, no agendador, na automacao e no `receita/rodar`), depois de
  TODA volta e mesmo com a lista vazia: o outro computador pode estar ligado. Laco
  novo que publique ou gaste cota sozinho tem de perguntar tambem. O programa NAO sabe
  o que outro computador postou depois da copia (`de_outra`), e a tela diz isso.
- **A duvida so acaba quando a pessoa termina a conferencia.** Trocar por outra copia no
  meio nao responde nada: `em_duvida` (no `backup/config.json`) segura os avisos
  (`e_de_outra`, `leu_o_de_agora`), e os posts sem resposta entram no banco seguinte e na
  lista dele (`duvidas`). Sem isso a copia de ontem, que nem conhece o video, devolvia-o
  a automacao, e ela agendava de novo cortes que podiam ter saido. Desfazer (voltar para
  a `antes` da conferencia aberta) nao leva as perguntas; o video em duvida fica com o
  motivo `CONFIRA`, fora da automacao e da caixa de aprovacao.
- **A conferencia de um banco que esta valendo nunca some.** A volta escreve a dela ANTES
  da troca, com a que estava aberta dentro (`de_antes`), e quem nao entra a devolve
  (`_devolver_a_conferencia`). Se entrou ou nao, quem diz e o `RASCUNHO`: a troca e ele
  mudando de lugar. Apaga-la por engano solta a agenda inteira da copia.
- **Com uma volta a caminho, o motor so le** (`_mudaria_algo`: todo `/api/*` que nao e
  GET da 409, menos desistir, aquecer e as rotas publicas): o que mudasse iria para um
  banco que esta saindo de cena.
- **O segundo lugar so recebe onde esta a nossa marca** (`Virtu Clips/
  .pasta-do-backup`). Dois enganos silenciosos: a letra do HD que saiu vira a de outro
  disco, e o Docker, sem conseguir montar uma pasta, poe uma VAZIA no lugar. So quem
  escolhe a pasta cria a marca; nunca recria-la "para consertar".
- **Nenhuma pergunta ao segundo lugar roda no laco de eventos**: um `stat` numa pasta
  de rede desligada leva meio minuto, e o motor inteiro pararia junto. E
  `_situacao_do_lugar` (numa thread, com prazo) ou `asyncio.to_thread`, e so se
  pergunta mais a uma pasta que respondeu.
- **Arquivo de nuvem pode existir sem estar baixado** (num computador novo, o OneDrive
  inteiro): ler e o que o traz, ou o que falha. Por isso `copias.conferir` le o arquivo
  todo antes de abri-lo -- o `zipfile` engole o erro, e a unica copia da pessoa sairia
  como "nao e uma copia" em vez de `ilegivel` --, a marca que esta la e nao se le e
  `erro`, nunca `sem_marca`, e o `.ps1` le do Windows o que o container vai ler.
- **Nada alem das copias vai para la sem a pessoa marcar** (`copias_fora.OPCOES`): nem
  segredo (a pasta pode ser a de uma nuvem), nem video. O que ela apaga continua la 30
  dias, e "trazer" nunca escreve por cima de um projeto que existe.
- **O metadata de um projeto vai PRIMEIRO na primeira vez e por ULTIMO nas seguintes**
  (`_espelhar`, `_diz_que_e_projeto`), porque o espelho para no meio (video na fila,
  nuvem desligada): sem ele la, o projeto some da lista de trazer; trocado antes dos
  arquivos, ele aponta para o que nao chegou. O que nao terminou de ir sai `incompleto`.
- **So o motor faz e aplica copia**: o `mcp_stdio` sobe ao lado dele com o mesmo
  `DATA_DIR` e poe `CORTES_SEM_BACKUP`. Processo novo que importe o `app` faz o mesmo.
- **`exigir_dono_da_instalacao`, e nao `exigir_dono`, no que vale para a maquina
  inteira**: o backup, `POST /api/chaves`, `/api/aplicativos` e
  `/api/motor/atualizar`. A segunda conta e DONA do tenant dela, entao `exigir_dono`
  deixava ela trocar as chaves de todos (ate 31-dez-2026).
- **No Docker a pasta entra por um overlay do compose** que o `_pasta-do-backup.ps1`
  escreve em `data/backup/docker.yml` (UTF-8 sem BOM; `''` no apostrofo, `$$` no
  cifrao), e o `_modo-gpu.bat` o poe em TODO `up`, como o da placa -- um atalho sem ele
  recriaria o backend sem a pasta. **O caminho nunca passa pelo cmd** (pagina de
  codigo: a pasta com acento viraria outra). So a `Virtu Clips` e montada, nao a nuvem
  inteira, e o `backup.bat` confere de dentro (`python copias_fora.py`) e desfaz se nao
  chegou. HD externo, pendrive e rede sao recusados ali: com o disco desligado, o
  Docker nao sobe o container. O `_subir.bat` cai para sem a pasta se o Docker recusar.
- **O painel**: `Configuracoes -> backup` (`components/backup/`), as frases em
  `lib/backup.js` (puro, conferido no `node`: `tests/test_painel_do_backup.py`) e quem
  fala com o motor em `lib/backupNoMotor.js`. O `useBackup` mora no `App.jsx` porque a
  volta troca o banco debaixo do painel inteiro: quando ela entra, a pagina RECARREGA
  (`oQueFazer`), nunca mistura canais de um banco com os do outro. Na conferencia, so
  valem as respostas de quem esta na tela.
- **O `Modal` tem `!m-0`**: dentro de um pai com `space-y-*` a margem do Tailwind
  empurrava o fundo escuro 20 px para baixo. Vale para todo modal.
- `tests/test_atalho_do_backup.py` roda o `.ps1` com o `pwsh` (Linux) e, so no Windows
  do CI, os `.bat` de verdade com um `docker` de mentira. `tests/test_copias*.py` cobrem
  a queda de luz em cada passo da volta, e `tests/test_backup_no_motor.py` o motor
  inteiro: o post que saiu depois da copia nao sai de novo.

**O painel da 7.1** (`dashboard/src/pages/`, `lib/rota.js`, `lib/painel.js`):

- **Cada tela tem endereco** depois do `#` (`#/canais/<id>/agenda`,
  `#/projetos/<id>`, `#/criar/cortes?canal=<id>`), com roteador feito a mao --
  **sem biblioteca**, porque dependencia nova muda o `package.json` e o botao
  "atualizar agora" do Docker recusa essa mudanca (40 min de imagem).
  `tests/test_painel_da_plataforma.py` congela as dependencias. A parte pura
  (`lib/endereco.js`) nao importa o React, para o teste rodar no `node` do job
  do backend, que nao instala o painel.
- **O endereco e a memoria.** O projeto aberto morava no localStorage
  (`openshorts_session`, com os cortes inteiros); agora recarregar, voltar ou
  mandar o link reabre a mesma tela perguntando ao motor. Endereco que nao e
  tela (o `#app` das versoes antigas) cai no Inicio.
- **A grade de cortes do projeto se divide pelo espaco que SOBRA** (7.3e):
  `repeat(auto-fill, minmax(min(100%, 24rem), 1fr))`, e nao `xl:grid-cols-2`.
  O menu lateral come 256 px, e a 1280 px o breakpoint dava cartoes de ~330 px
  com os rotulos dos botoes um sobre o outro.
- **O `App.jsx` e so o esqueleto**: sessao, navegacao (uma definicao, `NAV`,
  para o trilho, a gaveta e a barra do celular), avisos e qual pagina abre.
  O que as paginas dividem -- a chave do navegador, `keysMissing`, o
  `pedirChave` e a lista de canais -- vai pelo `PainelContext`.
- **O envio ao motor mora em `lib/processar.js`**, porque duas telas enviam (o
  Criar e o "criar cortes" do YouTube Studio). O arquivo escolhido so existe na
  aba que o enviou: `guardarMidia` o deixa para a tela do projeto mostrar a
  previa.
- **Motor antigo**: `/api/canais` responde 404 num motor de antes dos canais, e
  a lista vira `situacao: 'motor-antigo'` -- as telas de canal dizem para
  atualizar, e o Criar segue sem o seletor, mandando o video como antes. O site
  e publicado antes de o motor de quem usa ser atualizado, entao esse caso e o
  normal por algumas horas.

### Concurrency Model
Async job queue with semaphore-based concurrency control. Configure via `MAX_CONCURRENT_JOBS` env var (default: 5). Jobs auto-cleanup after 1 hour.

### Paid proxy accounting (`cloud/proxy_ledger.py`)

Downloads go direct → static ISP proxies (flat rate) → DataImpulse (per GB),
and the duration probe (`cloud/metering.probe_url_minutes`) follows the same
order, with one extra free step before any per-GB attempt: the fallback
clients through a static (`fallback-static`). **The client list is explicit
and shared** (`yt_clients.py`: `default,mweb` + the bgutil PO token
provider): with account cookies yt-dlp's own defaults are `tv_downgraded` +
`web`, and on a share of videos both come back UNPLAYABLE / SABR-only, which
yt-dlp reports as "Video unavailable". That was mistaken for an IP ban for a
week (it happened on every static IP too) and fed ~26 downloads a week to
the per-GB proxy, which then fetched 360p through the same dead list.
Measured in the prod container on 6-sep-2026, same static, same video:
cookies + defaults → unavailable; cookies + `default,mweb` → 1080p; no
cookies → 1080p. `mweb` needs the PO token, and the token needs the
webpage: never put `player_skip: webpage` back. A fallback attempt runs
anonymously when an HD attempt already failed with the cookies on that
route, and every attempt asks for the 1080p format spec (the old
`best[ext=mp4]` fallback spec was itself the 360p progressive file).
Two rules keep the per-GB proxy at zero on a normal day: the probe
reaches it **only** when a static route failed for a reason another IP can
fix (`static_failure_warrants_paid`: bot-check, 403/429, proxy/network
errors), never for a private/removed/members-only video, an uploader's
country block (the residential pool failed identically in 5 of 6 paid
probes, 3-5 sep) or a live stream
with no duration (those failed the same on every IP and used to cost ~1.7 MB
× 2 extractors each), and **never for a non-YouTube URL** (the download
plan already excluded those; Twitch, Kick, Rumble and product pages were
reaching it through the probe). The probe also carries `YOUTUBE_COOKIES`,
like the download does: an anonymous probe from the static IPs gets "Sign in
to confirm you're not a bot" in bursts (4-sep-2026: ~10 probes in one hour,
1.8 MB each on the per-GB proxy) because a datacenter IP's anonymous rate
limit is low and we make ~400 YouTube hits a day from three of them, while
the authenticated download sails through the same IPs. But the **first**
attempt on a route carries them and the second drops them, on the probe as
on the download: with the cookies attached YouTube answers UNPLAYABLE for
every client (`web_embedded`, `tv_downgraded`, `web` **and** `mweb`) on a
share of videos, which yt-dlp reports as "Video unavailable" (9-sep-2026,
same video on all three statics; anonymous on the same IP → 1080p 137+140).
Without that anonymous second attempt the probe read a cookie problem as an
IP problem and escalated to the per-GB proxy, which carries the same cookies
and fails identically, while the download recovered for free on the same
static. `main.py` prints `PROXY_ROUTE=<json>` after
every download (winner, paid bytes across all attempts including failed
paid ones, each free attempt's error); `app.py` persists it as a
`proxy_usage` row at job end and pages Telegram when the paid proxy carried
bytes, folding a burst into one message per 5 min. The in-memory monthly
counter and the container log (rotates within the hour) cannot answer "what
cost $14 on the 28th"; the table can. `PAID_PROXY_DAILY_MB` (default
500) is the hard ceiling: past it the paid proxy is dropped from the probe
and from every new job's env until UTC midnight. The watcher probes the
static pool against a real YouTube watch page (playable markers), not
google.com — the 28th happened because YouTube refused the static IPs while
google kept answering 204. On the dev Mac, do not keep
`PROXY_URL` in `.env`: every local `main.py` run then bills DataImpulse.

### Deploys and running jobs (handover + drain)

Every push to `main` redeploys the API container. Coolify starts the NEW
container before stopping the old one (rolling update) and both share
`output/`, so `app.py` coordinates them instead of relying on a fast swap:

- Each instance writes its id to `output/.instance` at startup. An instance
  that sees another id there is the old one and **drains**: it finishes the
  jobs it is running, starts none, and leaves queued manifests on disk.
- A running job heartbeats its `.resume.json` every 10 s. The resume scan
  (startup + every 30 s) re-enqueues only manifests nobody heartbeated for
  60 s, so no job runs twice and none is lost. Max 2 resume attempts.
- SIGTERM (`docker stop`) drains too, up to `DRAIN_TIMEOUT_SECONDS` (840),
  then hands the signal to uvicorn. The app's Coolify stop grace period is
  900 s (`application_settings.stop_grace_period`); keep the timeout below it.
  After the drain hands the signal to uvicorn, `--timeout-graceful-shutdown 15`
  (Dockerfile) caps the wait for in-flight connections: uvicorn's default is
  unbounded, and one open range download kept a drained container alive for
  the full grace period while Traefik still routed half the traffic to its
  closed port.
- `/health/ready` + the Dockerfile `HEALTHCHECK` are what keep Traefik off a
  dying container: its docker provider only routes to `healthy` containers,
  so an instance answers 503 from the moment it gets SIGTERM (out of rotation
  within ~10 s, socket still open) and a booting one gets no traffic until it
  answers. Only SIGTERM flips it, not the marker drain: at that point the new
  container is still booting and nobody else would be routable. The Coolify
  app has its health check enabled on that path so it waits for the new
  container to be `healthy` before stopping the old one. With that option on,
  Coolify replaces the Dockerfile HEALTHCHECK with its own curl/wget command
  AND its own interval/retries (5 s × 3), so the image must ship `curl` or
  every deploy rolls back as unhealthy, and a stopping container takes 15 s
  to turn `unhealthy`. That is why the drain keeps serving for
  `PROXY_DRAIN_SECONDS` (20) after the jobs are done before it hands the
  signal to uvicorn: closing the socket earlier is 502s until Traefik
  notices (measured ~60 s per deploy with retries=12 and no grace). And
  `HARD_EXIT_SECONDS` (30) after that the process is ended outright: uvicorn
  finishing does not end the interpreter while an executor thread hangs in
  a network probe, and that kept a drained container alive for the full 900 s.
  `/health` stays a plain liveness probe for the external watcher.
- `/api/status` answers from disk for a job this instance never held, so a
  poll landing on either container during the handover is fine.
- `main.py` leaves `.transcript_checkpoint.json` in the job dir so a job that
  does get re-run skips the paid transcription (download and Gemini repeat).

Before pushing, still batch small commits (tests, docs) with the next real
change: every deploy is a ~5 min build plus a handover.

## CI: a green pipeline closes the task, not the push
- After every `git push`, wait for the commit's workflow and confirm it is green: `ci-wait` (Victor's Mac) or `gh run watch $(gh run list -c $(git rev-parse HEAD) -L1 --json databaseId -q ".[0].databaseId") --exit-status`.
- If it is red: fix, push, check again. Never report the task as done with a red CI.
- Before pushing, run locally what the CI runs (lint + tests of this repo).
