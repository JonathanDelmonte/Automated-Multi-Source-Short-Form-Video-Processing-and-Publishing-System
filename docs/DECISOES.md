# Decisões de arquitetura

Registro curto e datado. Cada entrada diz o que foi decidido, contra o que, e o que
faria a decisão ser revista. As ADRs 001 a 005 e a 008 fecham pontos que o
`PLANO-TECNICO.md` deixou abertos ou que a `AUDITORIA-VERIFICACAO.md` reabriu com
dado novo.

---

## ADR-001 — Forkar `mutonby/openshorts` e apagar `cloud/` no primeiro commit

**Data:** 2026-09-12 · **Status:** **implementada** (Fase 0.1)

O veredito do §2 do Plano Técnico se mantém: forkar o `openshorts` não pelo conjunto
de features, mas pela tração (~4.0k ★ · ~1.0k forks), que é o acervo de bugs de
`ffmpeg`, `yt-dlp` e tracking já encontrados e corrigidos por terceiros.

O que muda é a higiene de licença. O `openshorts` é MIT **com exceção** do diretório
`cloud/`, sob *OpenShorts Commercial License*, que proíbe oferecer o software a
terceiros como serviço pago ou hospedado. O plano projeta virada para SaaS em três
seções (§3, §7, §8), então o carve-out é incompatível com o destino declarado.

**Decisão:** `git rm -r cloud/` como primeira alteração do fork, antes de qualquer
outra, e registro no `NOTICE`. O restante do fork fica MIT puro.

**Revisão se:** o projeto abandonar definitivamente a hipótese SaaS — e mesmo aí a
remoção não custa nada, porque o `cloud/` não serve ao self-hosted.

### O que a execução encontrou

A licença confere com o auditado, textualmente. A cláusula que morde é a primeira
das proibições: *"Offer the Commercial Software, or any modified version or derivative
of it, to third parties as a hosted, managed, or paid service"*.

A remoção não foi um `git rm` isolado. O `cloud/` tinha 25 arquivos e outros quatro
artefatos existiam só para servi-lo:

| Removido | Por quê |
|---|---|
| `cloud/` | o carve-out comercial em si |
| `requirements-billing.txt` | instalava a stack exclusiva do modo pago |
| `docker-compose.cloud.yml` | composição do modo pago |
| `alembic/` e `alembic.ini` | migrações cujo alvo era `cloud.models`; `versions/` estava vazio |

O `Dockerfile` foi corrigido, porque copiava e instalava o `requirements-billing.txt`
em toda build — a remoção sem isso quebraria a imagem.

**O núcleo não quebrou, e isso não foi sorte.** O upstream já isolava o modo pago
atrás da flag `BILLING_ENABLED`, que é **falsa por padrão**: os 28 imports de `cloud`
em `app.py` e `mcp_server.py` são todos locais, dentro de blocos guardados — nenhum em
nível de módulo — e havia um `else: cloud = None` com dependência no-op para o modo
self-host. Self-host já era o caminho padrão do upstream.

Uma alteração própria foi feita: a guarda `if BILLING_ENABLED:` agora levanta
`RuntimeError` com mensagem explicando a remoção, em vez de deixar o `ImportError`
estourar três frames abaixo. É o que impede a decisão de ser desfeita por engano com
uma variável de ambiente.

### O que a remoção custou

Duas coisas, registradas para não serem descobertas por surpresa depois.

**130 testes saíram junto.** Doze arquivos em `tests/` tinham import de `cloud` no
topo e deixariam de coletar; todos testavam o módulo comercial (billing, metering,
proxy ledger, OAuth, política de e-mail, apagamento de conta). Um treze avo arquivo,
`test_mcp_endpoint.py`, era misto: a classe `TestCloudModeAuth` saiu e os 11 testes de
núcleo continuam. Restam 54 arquivos de teste, nenhum importando `cloud`.

**Perdeu-se a classificação de falha.** A função `cloud.alerts._classify_failure`
traduzia erro de pipeline em causa legível — distinguia falha de download de falha de
`ffmpeg`, reconhecia upload sem áudio, não culpava o `ffmpeg` por um erro do Gemini.
É comportamento de núcleo útil, mas morava no módulo comercial e portá-lo traria a
licença comercial de volta para a árvore MIT, o que anularia o propósito desta ADR.

Fica para reimplementar do zero, e o lugar natural já existe no plano: a tabela `jobs`
do §7 tem coluna `error`. Entra junto com ela, na Fase 0.5.

> Não mover código de `cloud/` para a árvore MIT, em nenhuma hipótese — nem "só uma
> função". É a regra que faz esta ADR valer algo. O código segue alcançável no
> histórico do git, sob a licença original, para consulta e referência.


---

## ADR-002 — `clippyme` entra como remote de git, não como porte manual

**Data:** 2026-09-12 · **Status:** aceita

O §2 trata o `clippyme` como repositório doador cujos módulos serão lidos e
reescritos. A auditoria mostrou que o `clippyme` é fork do próprio `openshorts`:
existe ancestral comum, logo existe `git diff` com três pontos.

Isso atinge exatamente a aquisição que o plano considera mais valiosa — a composição
na hora do download, sem reprocessar o vídeo, chamada de "a melhor ideia de
arquitetura dos quatro".

**Decisão:** adicionar `clippyme` como segundo remote e trazer o compositor e os seis
presets de legenda por cherry-pick assistido, filtrando os caminhos de transcrição
paga (Deepgram, ElevenLabs Scribe). O `opensource-clipping` e o `autoclip` **não** são
forks e seguem como doadores de leitura, conforme o plano original.

**Consequência:** a Fase 2 cai de ~2 semanas para ~1 semana.

### Nota de implementação (bloco 2.1, 14-set-2026) — as duas aquisições já estavam no fork

Ao começar a Fase 2, antes de adicionar o remote, li o código para saber o que
exatamente importar. As duas coisas que esta ADR queria já existiam:

- **O compositor de segunda passada.** `/api/subtitle` lê o clipe **já
  renderizado**, pega a transcrição do `_metadata.json` e requeima a legenda em
  cima dele; `/api/hook` faz o mesmo com a sobreposição; o `recut` recorta sem
  reenquadrar. Trocar de legenda nunca reprocessou o vídeo neste fork.
- **Os seis presets de legenda.** `subtitles.generate_ass` já expõe cor,
  contorno, realce, opacidade da base, caixa, efeito, caixa alta, alinhamento e
  janela de palavras. Um preset é uma combinação desses botões, e o primeiro
  deles é o `AUTO_CAPTION_STYLE` que o repositório já escolheu por medição.

O que faltava era o **documento**: os botões existiam espalhados por parâmetros
de endpoint, sem nome, sem versão, sem lugar onde escrever "o meu estilo" uma
vez. É o que o `template.py` passou a ser.

**A decisão não foi desfeita** — o `clippyme` continua sendo doador legítimo, e
adicioná-lo como remote continua sendo o jeito certo de trazer algo de lá. Mas a
Fase 2 não começa importando: começa com um módulo próprio, e o remote entra se
e quando um bloco precisar de algo concreto que aqui não exista.

---

## ADR-003 — MediaPipe é o padrão; YOLOv8 fica atrás de flag desligada

**Data:** 2026-09-12 · **Status:** aceita
**Fecha a decisão em aberto §10.4**

O §10 pergunta se o tracking de rosto deve usar MediaPipe puro desde o início para
evitar a AGPL-3.0 do YOLOv8. A auditoria mostrou que a pergunta chegou tarde: o
`openshorts` já embarca YOLOv8 (Ultralytics), então o passivo entra no repositório no
minuto do fork, sem decisão.

Remover em bloco não é obviamente certo — o MediaPipe resolve rosto bem, e o YOLOv8
resolve melhor detecção de pessoa quando o rosto está virado. O trade-off é real.

**Decisão:** aplicar ao tracker o mesmo padrão que o §1 do plano já aplica ao driver
de navegador — *existe na arquitetura, nasce desligado por padrão e fora do caminho
automático*. Concretamente: isolar atrás de uma interface `FaceTracker` (mesmo
desenho de `SourceAdapter` e `Publisher`), MediaPipe como implementação padrão, YOLOv8
como implementação opcional desligada e documentada como AGPL.

Assim o caminho padrão fica Apache 2.0, a qualidade extra continua disponível para uso
pessoal, e a virada para SaaS passa a ser mudança de configuração em vez de reescrita.

**Revisão se:** o MediaPipe puro se mostrar insuficiente em material real — nesse caso
o substituto é YOLOX ou RTMDet (Apache 2.0), não o YOLOv8.

### Nota de implementação (bloco 1.7, 14-set-2026) — o custo é maior do que esta ADR supôs

Ao implementar, apareceu um fato que esta decisão não levou em conta. A ADR discute o
detector como **qualidade de enquadramento** ("o MediaPipe resolve rosto bem, e o
YOLOv8 resolve melhor detecção de pessoa quando o rosto está virado"). Mas ele não é
usado só para enquadrar: **dois layouts dependem dele para detectar**, e os dois
registram medição no próprio código.

| Quem | O que perde sem o YOLO |
|---|---|
| TRACK | cena sem rosto segura o último alvo em vez de procurar um corpo — o custo que a ADR previu |
| **INSET** (`camera_inset.py`) | pode **não disparar**: o rosto dentro de um recuadro de webcam numa fonte 1080p costuma ser pequeno demais para o BlazeFace, e o detector exige 3 amostras para concluir |
| **SCREENCAST** (`screencast_layout.py`) | pode **não achar o apresentador**: o comentário registra *"measured: zero detections across an Excel walkthrough where the person is plainly visible"* |

A decisão **não foi desfeita** — o passivo AGPL-3.0 é real e a escolha é do autor. Mas
a degradação deixou de ser silenciosa: `face_tracker.avisar_desligado()` imprime uma
linha por job na primeira vez que alguém pede o detector e ele está desligado, dizendo
o que se perde e como ligar. Perder um layout sem aviso seria pior que perdê-lo.

**Consequência para a revisão acima:** se o YOLOX/RTMDet entrar como substituto Apache
2.0, ele precisa cobrir estes dois casos de detecção, não só o enquadramento.

---

## ADR-004 — O pré-filtro heurístico é obrigatório, não oportunista

**Data:** 2026-09-12 · **Status:** aceita
**Fecha a decisão em aberto §10.3**

O §10 pergunta se o pré-filtro heurístico entra já na Fase 0 "ou só quando o rate
limit apertar". A auditoria respondeu com número: o free tier do Groq tem teto de
**100.000 tokens/dia**, ausente da tabela do §3. Uma live de 4h da Twitch — o caso
que a própria Fase 1 elege como pior caso a testar primeiro — estimada em ~75.000
tokens com as janelas de 20% de sobreposição do §3, consome de 60% a 75% do orçamento
diário inteiro. O limite de 1.000 requisições/dia nunca é alcançado; é irrelevante.

O rate limit não vai apertar no futuro. Ele já está apertado no caso de uso alvo.

**Decisão:** o pré-filtro é requisito de arquitetura, não otimização. Entra na Fase 1,
junto com o adapter de Twitch live que cria a necessidade — não antes (a Fase 0 não
tem fonte longa para exercitá-lo) e não depois (a Fase 1 não funciona sem ele).

A Fase 0 ganha em troca uma tarefa de meia hora que torna a calibração possível:
instrumentar tokens por chamada, chamadas por job e tempo por estágio em
`timings_json`, campo que o §7 já prevê no schema. Sem essa medição, ajustar o
pré-filtro é achismo.

---

## ADR-005 — A ordem da cascata de LLM depende da duração da fonte

**Data:** 2026-09-12 · **Status:** aceita

O §3 propõe cascata fixa: `[Groq(), GeminiFlash(), Cerebras(), Ollama()]`, com Groq
primário por velocidade e Gemini Flash acionado "quando precisar de contexto gigante".
Com o teto de 100k tokens/dia do Groq (ADR-004), uma ordem fixa gasta o recurso mais
escasso no trabalho mais pesado.

**Decisão:** o resolvedor escolhe pela duração falada da fonte, mantendo a interface
`LLMProvider` do §3 intacta:

- **Fonte curta** (até ~40 min de fala): Groq primeiro. É onde a velocidade de ~320
  tok/s encurta o job e onde o custo em tokens é baixo.
- **Fonte longa** (live, podcast, VOD de horas): Gemini Flash primeiro, pelo contexto
  de 1M e pelo orçamento diário maior. O Groq viraria gargalo.
- **Cerebras** terceiro em ambos os casos — o teto dele é de tokens (~1M/dia), o que o
  torna bom complemento justamente do Groq.
- **Ollama local** como piso. Nunca falha, nunca tem limite, custa GPU.

**Atenção de privacidade (do §3, mantida):** o free tier do Google AI Studio usa os
dados enviados para treinar modelos fora da UE/UK/EEA, Brasil incluído. Aceitável para
conteúdo próprio; inaceitável com conteúdo de cliente. Se o projeto virar SaaS, o
Gemini free tier sai da cascata — e, por esta ADR, é justamente o primário das fontes
longas. O substituto precisa estar mapeado antes da virada, não durante.

**Revisão se:** os limites mudarem. Reconfirmar antes da Fase 0.

> **Nota de 24-set-2026 — os limites mudaram, e a revisão está no ADR-011.** O
> Cerebras deixou de ser gratuito (crédito único de US$ 5, com cartão, desde
> 21-jul-2026) e o modelo dele aqui (`llama-3.3-70b`) foi aposentado; o Groq
> publicou 200k tokens/dia para o `gpt-oss-120b`. A regra desta ADR — a ordem
> depende da duração — continua de pé: os dois primeiros de cada ordem são os
> mesmos, e tudo o que o ADR-011 acrescenta vem depois deles.

### Implementada na Fase 0.4 — `llm_cascade.py`

**Status: implementada.** O módulo decide **ordem e orçamento**, e nada mais: não
importa o SDK do Google nem cliente HTTP. Quem sabe falar com cada provedor é o
`main.py`, que já tinha os dois caminhos, e recebe um `Provider` por tentativa.

Três decisões de implementação que valem registro:

**O orçamento vive em disco, não em memória.** É consequência direta do achado da
Fase 0.2: o `main.py` roda como subprocesso novo a cada job, então um contador em
memória zeraria entre vídeos e o teto diário nunca valeria nada. Fica em
`output/.llm_budget.json`, junto dos outros arquivos de estado que o caminho
self-host já mantém ali, com escrita atômica (`os.replace`) para dois jobs em
paralelo.

**O Gemini não é chamado por HTTP.** Ele entra na cascata como provedor, mas a
chamada continua pelo SDK que já existia, porque o caminho do SDK carrega duas
coisas que HTTP genérico não reproduz: `response_schema` server-side e o
`GeminiBlockedError` que o `_run_stage_split` usa para bissectar batch bloqueado
por PROHIBITED_CONTENT. Não verifiquei o endpoint OpenAI-compatível do Google, e
não preciso.

**O Ollama é opt-in, sem default para localhost.** A primeira versão adivinhava
`http://localhost:11434/v1`, e os testes pegaram o efeito: o Ollama entrava em
*toda* cascata mesmo sem nada escutando, e cada job gastaria uma tentativa de
conexão para descobrir. Pior, o plano o chama de "rede de segurança que nunca
falha", e isso só é verdade se ele estiver rodando — quem sabe é quem instalou.
Agora entra só com `OLLAMA_BASE_URL`.

### Achado da Fase 0.2 — a cascata não parte do zero

`llm_backend.py` (165 linhas) já existe no upstream e já desacopla o detector do
Gemini: `LLM_BASE_URL` + `LLM_MODEL` + `LLM_API_KEY` roteiam as duas passadas de
`get_viral_clips` para qualquer endpoint compatível com OpenAI
`/chat/completions`, validando a resposta com os mesmos schemas pydantic que o Gemini
usa server-side, de modo que `main.py` vê uma forma só. Groq, Cerebras e Ollama falam
esse dialeto.

Ou seja, o bloco 0.4 não precisa escrever a abstração — ela está feita para **um**
provedor configurável. O que falta é a lista ordenada, a checagem de rate limit antes
de chamar (`available()` do §3) e a escolha por duração da fonte desta ADR.

Uma restrição a registrar: os estágios que trabalham por frames — `layout_picker`,
`screencast_layout` e `get_visual_clips` — continuam presos ao Gemini e degradam sem
chave. A cascata cobre o detector sobre transcrição, não esses.

---

## ADR-006 — Quantidade de cortes por vídeo é configuração, não constante

**Data:** 2026-09-12 · **Status:** aceita, com padrão provisório
**Fecha a decisão em aberto §10.1**

O §10 pergunta quantos cortes o sistema deve propor por vídeo. A resposta honesta é
que ninguém sabe antes da Fase 5, que existe precisamente para calibrar isso com
retenção real em vez de achismo do LLM.

O erro a evitar é transformar um número não sabido em constante no código.

**Decisão:** o detector devolve candidatos **ranqueados com score**, e quantos sobem é
configuração com dois controles independentes: teto de candidatos por fonte (padrão
provisório: 10) e piso de score abaixo do qual o candidato não é proposto mesmo que
haja vaga no teto. O piso é o que importa — sem ele, um vídeo ruim gera dez cortes
ruins para preencher cota.

**Revisão:** na Fase 5, com dados de retenção. É o objetivo declarado daquela fase.

---

## ADR-007 — Cadência de publicação fica para a Fase 4, com jitter como requisito

**Data:** 2026-09-12 · **Status:** fechada em 16-set-2026 (Fase 4, bloco 4.4)
**Aborda a decisão em aberto §10.2**

O §10 pergunta quantos posts por dia e em quais horários. O próprio plano localiza
isso na Fase 4, a cerca de sete semanas de distância; travar agora seria decidir sem
informação e sem necessidade. Fica em aberto por escolha.

Uma parte, porém, é decidível agora, porque é estrutural e não de gosto: o §1 do plano
identifica "postagens em horários regulares demais" como um dos sinais que a detecção
de automação cruza. Um agendador que publica às 12:00:00 todo dia produz exatamente
essa assinatura.

**Decisão:** o agendador nasce com jitter na janela de publicação — requisito de
desenho, não configuração opcional. Vale para todos os drivers, inclusive `manual` e
`youtube-api`, onde não há risco de conta: custa nada e evita retrofit quando o driver
`browser` eventualmente for ligado à mão.

Os números — quantos por dia, quais janelas, espaçamento mínimo — permanecem abertos
para a Fase 4. Padrões de partida para discussão: 3/dia, espaçamento mínimo de 3h,
jitter de ±25 min.

**Fechado em 16-set-2026, na Fase 4 (bloco 4.4), e os números de partida ficaram.**
Não por inércia: o **3/dia** é o único que o plano corrobora duas vezes — a conta do
§1 ("3 vídeos/dia gastam 4.800 e sobra metade para listagem e reprocessamento") e a
proposta deste ADR chegaram nele por caminhos diferentes. O teto duro é outro e não é
escolha nossa: **6/dia**, do contador de quota do `youtube-api`, e o agendador nunca o
ultrapassa (`min(scheduler.por_dia(), quota.uploads_por_dia())`).

O que **não** está fechado, e está dito como tal: se 11h/15h/19h são os horários certos.
Isso não se decide com argumento — decide-se com retenção medida, que é a tabela
`metrics` e a Fase 5. Por isso os três números vivem em variável de ambiente
(`SCHEDULE_PER_DAY`, `SCHEDULE_WINDOWS`, `SCHEDULE_MIN_GAP_MINUTES`): calibrar não pode
exigir deploy.

O jitter virou código com uma trava que o ADR pedia implicitamente. `JITTER_MINIMO_MIN`
(5 min) é um **piso não configurável**: pedir zero não desliga o jitter, só o reduz ao
piso, com uma linha no log dizendo por quê. A alternativa — aceitar zero — é um
agendador que um dia roda com zero, e aí a assinatura que este ADR existe para evitar
volta sem ninguém decidir que volta.

---

## ADR-008 — `tenant_id` no schema antes das Fases 1 a 3, não na Fase 4

**Data:** 2026-09-12 · **Status:** aceita

O §7 do plano é categórico: `tenant_id` em toda tabela "desde o primeiro commit", e
justifica com a assimetria correta — "adicionar auth sobre um schema que já tem tenant
é um sábado de trabalho; adicionar tenant sobre um schema que não tem é uma migração
que quebra tudo".

Só que o roadmap do §9 põe multi-tenancy na Fase 4, e a Fase 0 manda explicitamente
"não escrever nenhuma linha própria". Entre um ponto e outro, as Fases 1, 2 e 3 criam
tabelas novas: `sources`, `templates`, `clips`, `publications`. Seguido à risca, o
roadmap produz exatamente a migração que o §7 quer evitar, três fases depois e com
mais tabelas dentro.

O schema herdado do fork não tem `tenant_id`, e o plano não aloca tempo para colocá-lo.

**Decisão:** inserir uma etapa curta entre a Fase 0 e a Fase 1 — chamada aqui de
**Fase 0.5** — que leva o schema ao desenho do §7, com `tenant_id` em toda tabela e um
tenant fixo no seed. Sem auth, que segue na Fase 4 conforme o plano.

É a correção de sequenciamento que mais economiza trabalho no plano inteiro, e ela não
aparece como tarefa em nenhuma fase do §9.

### Revisão após a Fase 0.1 — não há schema herdado

A premissa desta ADR era "levar o schema herdado ao desenho do §7". A Fase 0.1 mostrou
que **não existe schema herdado no caminho MIT**: `sqlalchemy`, `asyncpg` e `alembic`
estavam só no `requirements-billing.txt`; o Postgres, só no `docker-compose.cloud.yml`;
e todo o ORM morava em `cloud.models`. O `docker-compose.yml` do self-host não tem
serviço de banco, e o `alembic/env.py` se descrevia como ambiente "for cloud-mode
migrations".

Ou seja: a camada de persistência inteira era do módulo comercial e saiu com ele.

Isso **não invalida a ADR — reforça**. A assimetria que a justificava era "adicionar
tenant sobre um schema que não tem é uma migração que quebra tudo". Agora não há
migração a fazer: as nove tabelas do §7 nascem escritas, com `tenant_id` na primeira
delas. O risco que a ADR queria evitar desaparece por completo.

O que muda é a **natureza e o tamanho** da fase. Deixa de ser migração de duas ou três
tabelas e passa a ser autoria da camada de persistência: escolher a stack (o §3 admite
PostgreSQL ou SQLite local), inicializar alembic do zero, escrever as nove tabelas e
ligar ao estado de job que o pipeline mantém hoje por outro meio.

**Estimativa revisada:** 3–5 dias, contra os 2–3 originais.

### Implementada na Fase 0.5

**Status: implementada.** Nove tabelas, `tenant_id` em oito delas (`tenants` *é* o
tenant), seed com tenant fixo, alembic do zero. Quatro decisões que valem registro:

**Stack: SQLAlchemy 2.x async, SQLite por padrão, Postgres por `DATABASE_URL`.**
SQLite porque o escopo declarado é uso pessoal self-hosted — zero operação, um
arquivo. Async porque o `app.py` é async de ponta a ponta e uma consulta bloqueante
num handler `async def` trava o event loop, o que com o semáforo de jobs do upstream
para a fila inteira. O `sqlalchemy` e o `alembic` voltaram ao `requirements.txt` aqui
depois de saírem na Fase 0.3 — lá pertenciam ao `cloud/`, aqui são deste schema.

**Isolamento garantido pelo banco, com chave estrangeira composta.** `clips.job_id →
jobs.id` permitiria, por bug de consulta, um corte de um tenant referenciar o job de
outro. A FK composta `(tenant_id, job_id) → jobs(tenant_id, id)` torna isso
**impossível**, não desencorajado. Custa um índice único por tabela-pai.

**O critério "nenhuma consulta ignora a coluna" virou estrutura, não disciplina.**
Duas peças: `TenantScope` (`db.tenant()`), que filtra e preenche `tenant_id`
automaticamente e *recusa* objeto de outro tenant; e um teste que quebra se um modelo
novo nascer sem a coluna — o mesmo padrão que o upstream usava em
`test_account_erasure.py`, onde o teste falha se uma tabela nova referencia
`users.id` sem entrar na lista.

**Um vazamento real que só apareceu porque testei.** O SQLite ignora chave
estrangeira por padrão, e meu listener de `PRAGMA foreign_keys=ON` farejava
`type(conn).__module__.startswith(("sqlite3","aiosqlite"))`. Com aiosqlite o que chega
ao evento é `sqlalchemy.dialects.sqlite.aiosqlite.AsyncAdapt_aiosqlite_connection`: a
checagem dava `False`, o pragma nunca rodava, e **o banco aceitou um job do tenant B
apontando para a fonte do tenant A** — as FKs compostas eram decoração. Corrigido
ligando o listener ao engine e decidindo pelo nome do dialeto, que é determinístico.
`TestIsolamentoEntreTenants::test_o_pragma_de_fk_do_sqlite_esta_ligado` impede a volta.

**O banco mora em `data/`, não em `output/`.** O `output/` é barrido pela limpeza por
idade e pelo teto de tamanho. Hoje as duas só apagam diretórios, então um arquivo ali
sobreviveria — mas por um detalhe de código herdado que um `git fetch upstream` pode
mudar sem aviso. Tirar o banco do caminho da vassoura troca "sobrevive porque testei"
por "não está lá".

### A incerteza, resolvida na Fase 0.2

A pergunta em aberto era onde o caminho self-host guarda estado de job hoje. Resposta:
**em disco, em cinco arquivos com semântica clara**, e nenhum é banco —
`<job>.resume.json` (manifesto de retomada, com heartbeat a cada 10 s), o arquivo
`.owner`, `output/.instance` (id da instância, para handover entre containers),
`<clip>.layout.json` e `.transcript_checkpoint.json`. A leitura é centralizada em
`_recover_jobs_from_disk` (`app.py:621`).

Isso **reduz** o risco da fase. Não há estado em memória a resgatar nem schema a
migrar: as tabelas `jobs` e `sources` do §7 nascem espelhando o que esses arquivos já
dizem, e os arquivos podem seguir existindo durante a transição. A estimativa de 3–5
dias fica, mas agora a faixa é por volume de tabelas, não por incerteza. Detalhe em
`docs/MAPA-DOS-ESTAGIOS.md`.


---

## ADR-009 — A superfície de marketing e SEO sai inteira, não reescrita

**Data:** 2026-09-12 · **Status:** aceita e executada em 2026-09-13
**Aberta pela Fase 0.3**

A Fase 0.3 removeu as dependências pagas do código. Sobrou um resíduo que ela
deliberadamente não tocou: `Landing.jsx`, `PricingPage.jsx`, `PricingSection.jsx`,
`dashboard/seo/*` (incluindo `legal.js`, com 1619 linhas), `index.html`, mais
`examples/n8n/`, `ops/` e `design.md`. Tudo isso anuncia dublagem em 30+ idiomas,
UGC com atores sintéticos e publicação automática — features que não existem mais.

A tentação é corrigir o texto. É a saída errada, por três motivos.

**Não há produto a divulgar.** O plano define o escopo como uso pessoal, self-hosted.
Uma landing page com tabela de preços, página de planos, cluster de `/alternatives` e
comparativo de concorrentes serve a um SaaS — e o `CLAUDE.md` do upstream chega a
instruir que nada no site diga "OpenShorts é grátis" sem citar o preço do Cloud na
mesma frase. Manter essa superfície é manter a obrigação de mantê-la coerente.

**Ela é grande e cara de manter correta.** O `vite-plugin-seo.js` gera páginas
estáticas, `sitemap.xml` e `llms.txt` a partir de `seo/pages.js`, e o `seo/data.js` é
descrito como fonte única de verdade de preço e pipeline. Reescrever a copy significa
manter esse gerador alinhado com um produto que não existe, a cada mudança.

**Ela carrega marca de terceiro.** É o marketing do OpenShorts, não deste projeto.
Um fork pessoal que publica a landing page do upstream com preços do upstream não é
só inútil: é enganoso.

**Proposta:** remover a superfície inteira — landing, pricing, páginas de SEO,
`legal.js`, o plugin gerador e os textos de marketing do `index.html` — deixando o
painel entrar direto na ferramenta. O `NOTICE` continua creditando o upstream, que é
a obrigação real da licença MIT.

**Decidido em 13-set-2026, e antes da Fase 4.** A previsão de adiar para a Fase 4
caiu quando o autor subiu o projeto pela primeira vez: a porta 5175 abria na home
comercial do upstream, anunciando "ai shorts from $0.65 per video" e "direct publish
to YouTube", e o botão `github` levava ao repositório deles. Não era teoria sobre
manutenção futura, era a primeira tela do próprio produto mostrando o produto de
outra pessoa.

Removido: `Landing.jsx` (808), `PricingPage.jsx` (323), `PricingSection.jsx` (189),
`Legal.jsx` (114), `dashboard/seo/` (3.541, incluindo `legal.js`), o
`vite-plugin-seo.js` (155), o `StarBanner`, o cartão que divulgava
`mutonby/skill-autoshorts` dentro da aba de agente, e a metade de marketing do
`index.html` (SEO, Open Graph, Twitter, canonical, JSON-LD).

Saiu junto o que só existia para servir a isso: o inicializador do OpenPanel no
`index.html`, o `public/op1.js` que ele carregava, o `lib/consent.js` e o
`CookieBanner`. Não era correção de privacidade — o rastreador já era inerte aqui,
travado por variáveis não definidas **e** por um teste de host
(`/^(www\.)?openshorts\.app$/`) que localhost nunca passa. Era coerência: sem o
inicializador, o script virou arquivo inalcançável e o banner passou a pedir
consentimento para nada. `lib/analytics.js` ficou como no-op explícito, porque as 13
chamadas a `track()` vivem em quatro arquivos que o autor vai reescrever.

**O que ficou de fora, de propósito:** a UI de cobrança (`TrialGate`, `TopUpModal`,
`PlanChoiceModal`, `UsageMeter`, `InvoicesCard`, `WatermarkModal`), que o ADR-001 já
deixou inalcançável via `billingEnabled`, e `examples/n8n/`, `ops/` e `design.md`.
Nada disso está no caminho de quem abre a ferramenta, e misturar tudo num commit só
apagaria a fronteira entre "o que me recebia na porta" e "o que existe mas ninguém
alcança".

**Revisão se:** o projeto virar SaaS. Aí a superfície volta a ter função — mas escrita
para este produto, não herdada.

---

## ADR-010 — O que mantém o `browser` fora da cascata é o risco, não o nome

**Data:** 2026-09-15 · **Status:** aceita e executada no bloco 3.1
**Aberta pela Fase 3**

A §6 define a cascata de publicação com um comentário que é, na prática, um
requisito de segurança:

```
resolve(platform, account) =>
  youtubeApi.ifQuotaLeft() ?? aggregator.ifSubscribed() ?? manualQueue
// browser NUNCA entra aqui automaticamente
```

A leitura óbvia é escrever `if driver.id == "browser": continue` no resolvedor.
Funciona hoje, e é a forma errada de escrever isto.

**Uma lista de exceções por nome só protege contra o que já aconteceu.** O dia
em que existir um segundo driver arriscado — um agregador que faz login por
sessão do navegador, um cliente não oficial de alguma plataforma —, ele entra na
cascata por omissão. Ninguém revisa a lista de exceções ao adicionar coisa nova;
é justamente o tipo de regra que se esquece porque parece resolvida.

E o custo do esquecimento não é um bug comum. A §1 é explícita: **a punição por
detecção não é erro HTTP tratável — é shadowban ou perda da conta**, e num
projeto de cortes a conta é o ativo. Não há retry, não há fallback, não há
mensagem de erro para tratar. A falha é silenciosa e permanente.

**Decisão:** a regra é sobre a propriedade, não sobre o nome. A §6 já pedia
`riskScore` na assinatura de `cost()`, e ele passa a ter uma função: **a cascata
automática só aceita driver com risco zero** (`RISCO_MAXIMO_AUTOMATICO = 0.0`).
O `browser` declara `1.0` e sai; um driver arriscado futuro sai pelo mesmo
motivo, sem que ninguém precise ter lembrado dele.

O teto é zero, e não "baixo". Um teto tolerante é o começo da conversa que
termina com a conta banida por conveniência — e o que se ganharia é automação
que a fila manual já entrega.

São três camadas, e nenhuma depende das outras:

1. o `risk_score` acima do teto tira o driver da cascata;
2. o `manual` responde `disponivel()` sempre e **encerra** a busca — nada
   registrado depois dele é alcançável por `resolve()`, e o `browser` está
   depois dele;
3. o próprio `browser.disponivel()` exige `PUBLISHER_BROWSER=1`, então nem o
   caminho explícito (`driver_por_id`) responde numa instalação que não ligou.

`accounts.driver_pref` é **preferência dentro do que a cascata já aceita**,
nunca ampliação: preferir um driver arriscado não o torna elegível. É o que
impede um clique errado no painel de virar uma conta perdida.

**Duas consequências que não estavam previstas:**

**`driver_pref` nascia valendo `manual`, e isso era um pino disfarçado de
padrão.** A cascata respeita a preferência da conta; uma preferência gravada em
toda linha não é preferência. Com `manual` ali, o `youtube-api` nunca seria
escolhido por conta nenhuma, por mais quota que sobrasse — a camada inteira
entregaria sempre o mesmo resultado, e o sintoma seria "nunca publica sozinho",
que ninguém liga a um valor default numa coluna. Quem mostrou foi um teste do
bloco 3.1. O valor `auto` entrou pela migração `8c5d2e91b740` e passou a ser o
padrão; `manual` na coluna volta a significar uma escolha de verdade: *esta
conta eu publico à mão*.

**`publish()` recebe a `account`, que a §6 não passa.** O pseudocódigo da seção
entrega a conta para `resolve(platform, account)` e para `capability(account)` e
a esquece em `publish(clip, meta, opts)` — mas nenhum driver funciona sem ela: o
`manual` precisa da plataforma para escolher qual texto escrever, o
`youtube-api` precisa do `credentials_ref` para achar o token. Ela vem como
parâmetro próprio, e não dentro de `PublishOptions`, porque não é uma opção: é
para onde vai.

**`publish` e `capability` são síncronos**, apesar do `Promise<...>` da §6 — ali
o TypeScript descreve o formato do contrato, não o modelo de concorrência. O
upload do YouTube é subida em blocos com biblioteca síncrona e o pacote do
`manual` é trabalho de disco; os dois rodam num executor a partir do `app.py`,
que é o que o `download_all_clips` já faz com o ZIP dele. Prometer `async` só
adicionaria uma camada em volta de trabalho bloqueante.

**Revisão se:** aparecer plataforma sem API pública que o projeto precise de
verdade **e** o autor decidir aceitar o risco de conta. Aí o `browser` deixa de
ser stub — e continua fora da cascata automática, porque a decisão acima é sobre
automação, não sobre existir.

**Nota (1-out-2026, ADR-016).** A frota trouxe o primeiro driver arriscado de
verdade (`aparelho-auto`, risco 0,5), e com ele a porta que o plano previa: risco
acima de zero entra na cascata **só com o consentimento registrado da conta para
aquele driver**, e só se o driver declara que aceita consentimento. O teto
continua zero para todo o resto, o `browser` não aceita consentimento, e a
preferência da conta continua sem ampliar nada. O `TestBrowserForaDaCascata`
passa sem mudar uma linha.

---

## ADR-011 — Todo provedor gratuito com chave entra na cascata, depois dos dois de sempre

**Data:** 2026-09-24 · **Status:** aceita

**Contexto.** No log de 165 s, a detecção levou 21,6 s em vez de ~12: o Groq
estourou os 8.000 tokens/minuto (as duas chamadas de pontuação gastam ~6 mil, e a
de detalhe pede ~4,5 mil), a vez passou ao Gemini, e o Gemini respondeu `503 ...
high demand`. O programa esperou 5 s e tentou de novo. Com só dois provedores, não
havia terceiro. O autor pediu "o máximo de IA gratuita possível", porque quer o
projeto 100% gratuito — e porque quanto mais provedores, mais tokens por dia.

**Levantamento (24-set-2026).** Fonte principal: a lista mantida em
`mnfst/awesome-free-llm-apis` (atualizada em setembro, com links para a
documentação de cada provedor), conferida por busca nos pontos que mudaram:

| Provedor | Custo | Limite | Treina com o conteúdo? |
|---|---|---|---|
| Groq (`gpt-oss-120b`, `gpt-oss-20b`, `qwen3.8-27b`) | grátis, sem cartão | **por modelo**: 30/min, 1.000/dia, 8k tokens/min, 200k/dia | não |
| Google Gemini (3.1 e 3.5 Flash-Lite) | grátis | ~1.500/dia por modelo, sem número estável | sim (fora da UE) |
| NVIDIA NIM (Nemotron, Qwen, gpt-oss...) | grátis (Developer Program) | 40/min, 10.000/dia por modelo | registra "para melhorar produtos NVIDIA" |
| Mistral | modo gratuito, sem cartão, pede telefone | ~1/s | sim, com opt-out |
| Ollama Cloud | grátis | por sessão (5 h) e semana, sem número | — |
| OpenRouter (`openrouter/free`) | grátis | 20/min, 50/dia (1.000/dia após US$ 10 uma vez) | provedores gratuitos podem registrar |
| Cloudflare Workers AI | grátis | 10.000 neurons/dia, divididos entre modelos | não |
| Z.ai (GLM-4.7-Flash) | grátis | 1 chamada por vez; servidor na China | sem política clara |

Ficaram de fora: **Cerebras** como gratuito (virou crédito único de US$ 5 com
cartão; continua aceito para quem pagar), **GitHub Models** (aposentado em
30-jul-2026), **Hugging Face** (US$ 0,10/mês), **ModelScope** e **SiliconFlow**
(exigem verificação de identidade chinesa), e os **gateways sem chave** (Kilo,
LLM7, OVHcloud anônimo): catálogo que muda sem aviso, e mandar a transcrição a um
terceiro que registra, sem a pessoa ter pedido, não é o tipo de coisa que entra
por padrão.

**Decisão.**

1. **Os dois primeiros de cada ordem não mudam** (ADR-005): Groq e Gemini numa
   fonte curta, Gemini e o segundo Gemini numa longa. Todo o resto vem DEPOIS e só
   atende quando os anteriores falharam naquela chamada — o caminho normal, e a
   qualidade que ele entrega, ficam como estavam.
2. **Um id por modelo, não por provedor.** O Groq conta a cota por modelo: a mesma
   `GROQ_API_KEY` vira três filas de 8k tokens/min (`groq`, `groq-qwen`,
   `groq-20b`), e a `GEMINI_API_KEY`, duas (`gemini`, `gemini-lite`). É o ganho
   sem cadastro nenhum: quem já tinha as duas chaves ganhou três provedores.
3. **Só entra quem tem chave.** Cadastrar um provedor no catálogo não custa nada a
   quem não o usa.
4. **Com outro provedor pronto, "ocupado" passa ao próximo na hora**
   (`llm_cascade.erro_de_capacidade`). É a extensão natural da regra do 429 da
   rodada 5: esperar 5 s por quem disse que está cheio, com outro respondendo em
   2 s, é tempo perdido. Resposta ERRADA (corpo vazio, JSON quebrado) continua com
   a regra de sempre, porque ali repetir o mesmo é o que recupera. O último da
   fila espera como sempre esperou.
5. **Chave recusada (401) desliga, no resto do job, todo mundo que a usa**, e o
   log diz qual variável conferir — o mesmo tratamento do modelo inexistente.
6. **Provedor na nuvem tem 3 min para responder** (`LLM_TIMEOUT_NUVEM`), e não os
   10 min do modelo local.
7. **O pré-filtro não aperta.** Ele usa o menor teto de tokens/dia publicado da
   cadeia; os provedores novos publicam teto de chamadas (ou nenhum), e os modelos
   extras do Groq têm o mesmo teto do principal. Há teste.

**Consequências.** A lista de quem treina com o conteúdo cresce (o log do job
lista cada um). Cada padrão de modelo é uma aposta que apodrece — o
`qwen3-32b` saiu do Groq em julho, o `llama-3.3-70b` do Cerebras também —, e o
tratamento do 404 de modelo existe para que isso vire uma linha no log dizendo
qual variável trocar, e não um job parado.

**Revisão se:** um provedor mudar os termos (o Cerebras mudou em julho); ou se a
medição da Fase 5 mostrar que um dos fallbacks escolhe cortes piores que o Gemini —
aí ele desce na ordem, não sai.


---

## ADR-012 — O ajudante: o motor no Windows sem Docker, por usuário, e que se atualiza sozinho

**Data:** 2026-09-24 · **Status:** aceita; provada no Windows do GitHub, falta o teste no PC do autor

**Contexto.** Desde a Fase 6.1 o site é só a tela, e quem processa é o motor no
computador de quem o abre — pelo motivo do YouTube, que recusa IP de datacenter
(ver a Fase 6 no `PLANO-DE-ACAO.md`). Até aqui "o motor" era o Docker do autor:
Docker Desktop, WSL 2, um `.env` à mão e 15 a 40 minutos de `docker compose
build`. Para outra pessoa, isso não é instalar um programa, é montar um ambiente.
O autor pediu um instalador de um clique, que use a placa de vídeo se houver e se
atualize sozinho, e que o Docker dele continue funcionando.

**Decisão.**

1. **Python de verdade, instalado pelo `uv`, e não um executável congelado.**
   PyInstaller com torch, mediapipe e ctranslate2 dá mais de 2 GB, *hooks* frágeis
   e, a cada atualização, tudo de novo. O instalador (Inno Setup, grátis) traz só
   o que não depende da máquina — o código (~1 MB zipado), o `uv`, o ffmpeg e o
   deno — e o `instalar.ps1` baixa o resto: um CPython 3.11 só do Cortes (`uv
   python install`, `--python-preference only-managed`, para nunca depender do
   Python que a pessoa tiver), as bibliotecas (~350 MB) e, **só onde há placa
   NVIDIA**, as de CUDA do whisper (~1 GB). A atualização passa a ser do código;
   as bibliotecas só mudam quando a lista delas muda.
   - **torch de CPU** (o do PyPI no Windows, ~200 MB contra ~2,5 GB). A placa fica
     com o que mais pesa: o whisper (ctranslate2) e o NVENC do ffmpeg. O
     TransNetV2 lê quadros de 48×27, que a CPU aguenta.
   - **O YOLO (AGPL) não vai** (ADR-003): nem `ultralytics`, nem `torchvision`.
2. **Por usuário, sem administrador** (`PrivilegesRequired=lowest`,
   `%LOCALAPPDATA%\Cortes`): fora das pastas que o OneDrive sincroniza.
   Desinstalar leva o programa e **deixa `dados\`** — são os cortes da pessoa.
3. **Sem assinatura digital** (é paga). O Windows avisa na primeira vez, e o site
   explica o "Mais informações → Executar assim mesmo". O SignPath Foundation
   assina projetos abertos de graça; fica para quando houver usuários além do
   círculo do autor.
4. **O ajudante usa a porta 8001; a 8000 é do Docker.** No login os dois sobem
   juntos e o ajudante quase sempre chega antes: na mesma porta, o container do
   Docker morreria com "port is already allocated", em silêncio. O site procura a
   8000 e depois a 8001, e quando o Docker atende o ajudante para o motor dele —
   depois de terminar o job que estiver rodando. Só escuta em 127.0.0.1.
5. **Cada versão numa pasta, e um arquivo diz qual vale** (`versoes\<versão>\` e
   `atual.txt`). Trocar de versão é reescrever o arquivo (atômico), não renomear a
   pasta do motor: no Windows um rename falha com qualquer arquivo aberto lá
   dentro — o antivírus examinando o que acabou de ser extraído, por exemplo. O
   atalho, o menu Iniciar e o início com o Windows chamam o `iniciar.py`, que a
   atualização nunca troca e que cai na versão completa mais nova se o
   `atual.txt` apontar para o nada.
6. **A atualização verifica antes de trocar, e volta atrás sozinha.** De 6 em 6
   horas o ajudante confere o GitHub Releases e prepara a versão nova sem parar
   nada; troca só com a fila vazia e ninguém no painel há 5 minutos (o `/health`
   diz as duas coisas). A troca é de outro processo, depois que o ajudante sai — o
   Windows não deixaria o `uv` substituir o Pillow e o pystray que ele tem
   carregados. A versão nova sobe numa porta de teste, com pastas temporárias, e
   o `main.py` tem de importar. Não passou: não vira a atual, as dependências da
   anterior voltam (os pinos são exatos) e ela não é tentada de novo.
7. **Versão = contagem de commits da `main`.** Só cresce, e o Docker calcula a
   mesma coisa pelo git (`versao_do_motor.py`): o site compara com a publicada e,
   **só no Docker** — que se atualiza pelo `atualizar.bat` —, avisa quando o motor
   ficou para trás.
8. **Publicação pelo CI do Windows, e só quando o motor muda.** Com o motor e o
   instalador verdes — instalar sem janela, processar um vídeo pelo motor
   instalado, trocar para uma versão boa e voltar de uma quebrada, desinstalar —,
   o instalador vai para o GitHub Releases. A impressão digital do conteúdo decide:
   um commit de documentação ou do painel não publica nada e não reinicia o motor
   de ninguém. Ficam as 5 versões mais novas.
9. **Sob o ajudante, pedido que altera algo só vem de página autorizada**
   (`CORTES_ORIGEM_ESTRITA`). O CORS decide quem lê a resposta, não quem manda o
   pedido: um formulário de qualquer site disparava um `POST` simples no motor, e
   o job rodava. Com a origem fora da lista, 403 antes do endpoint. Sem `Origin` é
   programa, não navegador, e passa. O Docker não liga ainda: o painel aberto de
   outro aparelho da rede passa pelo proxy do Vite com a origem daquele aparelho.

**O que o CI não prova**, e fica para o teste no PC do autor (`COMO-EXECUTAR.md`):
a placa de vídeo, o download do YouTube, a IA de verdade, o ícone na bandeja e o
aviso do SmartScreen.

**Consequências.** O repositório passa a ter um segundo caminho de execução que o
Linux do CI não roda — daí o `windows.yml`, que custa ~10 minutos por envio.
Instalar exige internet (o Python e as bibliotecas vêm na hora). E a pessoa ainda
precisa de uma chave de IA: hoje, a do Gemini colada em Configurações, ou um
`dados\.env` com as da cascata — pendente de uma forma mais simples.

> **Nota de 25-set-2026:** as duas pendências fecharam. O Python passou a vir
> DENTRO do instalador (24-set, depois do erro 448; só as bibliotecas vêm na
> hora), e as chaves de todas as IAs da cascata se colam em Configurações →
> Chaves de IA: o motor confere cada uma com a IA e a guarda (`chaves_ia.py`),
> sem arquivo para editar.

**Revisão se:** o `uv` deixar de publicar o CPython standalone para Windows; o
tamanho das bibliotecas tornar a instalação inviável em conexão lenta (aí um
instalador "completo", com tudo dentro, como segunda opção); ou o Mac e o Linux
entrarem (Fase 6.4), quando a pasta, o atalho e o início com o sistema mudam de
forma, e a estrutura de versões fica.

### Nota (24-set-2026, mesmo dia): o Python passou a vir no instalador

O primeiro teste no PC do autor morreu no item 1: `uv python install 3.11`
respondeu *"Failed to create Python minor version link directory"*, erro 448
(*"o caminho não pode ser atravessado porque contém um ponto de montagem não
confiável"*). O uv cria um atalho de pasta (junction) para cada versão menor do
Python; o Inno Setup 6.7 liga por padrão a **RedirectionGuard** do Windows, que
recusa atravessar atalho criado por usuário comum; e ela passa aos programas que o
instalador abre — ao contrário do que diz a ajuda do Inno, e medido no CI: com a
proteção forçada, o PowerShell do `instalar.ps1` a registra ligada. Foi assim que
chegou ao uv. O CI nunca viu porque o runner do GitHub é administrador — atalho de
administrador é "confiável".

O item 1 muda em uma coisa: **o CPython standalone vem dentro do `.exe`**
(`empacotar.py --python`), e o `uv` roda com `UV_PYTHON_DOWNLOADS=never` — usa esse
Python e nunca baixa outro, que é o que criaria o atalho de novo. O instalador
cresce umas dezenas de MB, e a instalação deixa de depender do servidor de onde o
uv baixava o Python. Junto: `RedirectionGuard=no` (a proteção é para instalador
administrador mexendo em pasta que qualquer um escreve; este roda como a própria
pessoa, na pasta dela) e, no `windows.yml`, uma instalação como **usuário comum**,
com a proteção forçada, para que o caso que falhou tenha teste.

**A marca virou Virtu Clips no mesmo dia** (a logo do autor): o instalador é o
`Instalar-Virtu-Clips.exe` e o item 2 passa a morar em `%LOCALAPPDATA%\VirtuClips`.
O AppId continua o mesmo — uma entrada só em "Aplicativos" — e o instalador traz os
projetos da pasta `Cortes` antiga e apaga o resto dela.


---

## ADR-013 — O vídeo de IA sai de imagem com referência, voz do Gemini e montagem local

**Data:** 2026-09-27 · **Status:** aceita (etapa 7.7)

**Contexto.** A 7.7 é o vídeo curto criado por IA: roteiro, cenas, imagens, voz,
legenda e montagem, "sem nenhum serviço pago", e com o mesmo estilo de um vídeo
para o outro. O plano mandou começar por uma pesquisa, como a do ADR-011, do que
há de grátis no mês para imagem, voz e vídeo — e disse que o **personagem
consistente** entre cenas e episódios é o problema que escolhe a ferramenta.

**Levantamento (27-set-2026).** As páginas oficiais do Google e do Cloudflare
estão fora do alcance da rede desta sessão; os números abaixo vêm de buscas
cruzadas (changelogs do Cloudflare, cartões de modelo, fóruns do Google e
integrações de terceiros que os usam), e o código trata cada um como aposta:
modelo que sumiu e cota que acabou viram uma linha no log, não um job parado.

*Imagem:*

| Onde | Custo | Limite | Referência (personagem)? |
|---|---|---|---|
| Cloudflare Workers AI, **FLUX.2 [klein] 4B** | grátis | 10.000 neurons/dia, divididos com o texto; ~5 por bloco de 512² de entrada e ~26 de saída → ~110 por imagem 9:16, **~80 imagens/dia** | **sim, até 4 imagens** (512²) |
| Cloudflare Workers AI, FLUX.1 [schnell] | grátis | mesmos neurons; ~4,8 por bloco + 9,6 por passo | não |
| Cloudflare Workers AI, FLUX.2 [dev] | grátis | ~30 vezes o klein por imagem: poucas por dia | sim |
| NVIDIA NIM (FLUX.1 schnell, FLUX.2 klein 4B) | grátis (Developer Program) | ~40/min por modelo | a conferir (formato do pedido com referência não confirmado) |
| Gemini (Flash Image) | **sem cota grátis na API** desde o começo de 2026 | — | sim |
| FLUX.2 [klein] 4B na placa do autor | grátis | cabe na RTX 3060 quantizado | sim, mas pede `diffusers`, ~8 GB de pesos e reconstruir a imagem |

Os pesos do FLUX.2 [klein] 4B são Apache 2.0 (o 9B não), o que deixa aberta a
volta para a placa sem trocar de modelo.

*Voz em português do Brasil:*

| Onde | Custo | Observação |
|---|---|---|
| **Gemini TTS** (`gemini-3.1-flash-tts-preview`) | grátis, com a `GEMINI_API_KEY` que já existe | cota diária baixa, mas **uma chamada faz a narração inteira**; 30 vozes; o tom se pede em texto ("conte como uma avó carinhosa"); treina com o conteúdo no plano grátis |
| NVIDIA Magpie TTS Multilingual (Diego, Louise, Isabela) | grátis | por gRPC — dependência nova; fica para depois |
| Cloudflare (MeloTTS, Aura-2) | grátis | **sem português** |
| Edge TTS | sem chave | serviço não oficial: fora, pela mesma regra dos gateways sem chave do ADR-011 |
| Kokoro (local) | grátis, Apache 2.0 | as vozes pt-BR têm a nota mais baixa do próprio catálogo |
| Piper (local) | grátis | só vozes masculinas em pt-BR, e o repositório novo é GPL |

*Movimento:* vídeo gerado por API (Veo, Kling, Runway) é pago; modelo aberto na
placa (Wan, LTX) é lento e pesado para a RTX 3060. O Remotion anima de graça, mas
só existe no Docker (o ajudante não o leva).

**Decisão.**

1. **A criação é um job como os outros.** Um subprocesso (`criar_video.py`)
   escreve o metadata e o corte, e anuncia estágio e corte pronto pelos mesmos
   marcadores do `main.py`. Com isso a fila, a barra, o cancelar, a retomada
   depois de um reinício, a tela do projeto, a publicação e a agenda valem sem
   uma linha nova.
2. **Imagem pelo Workers AI, FLUX.2 [klein] 4B com referências**, e FLUX.1
   [schnell] de reserva (sem referência: a consistência cai para o texto, e o log
   diz). Só com `CLOUDFLARE_API_TOKEN` e `CLOUDFLARE_ACCOUNT_ID` — as mesmas da
   cascata de texto. Os neurons do dia são contados em disco, e a criação para
   ANTES de estourar, dizendo que a cota grátis de imagem de hoje acabou.
3. **O personagem consistente é uma ficha, feita uma vez.** Cada personagem do
   estilo ganha uma imagem de referência, que a pessoa gera, olha e aprova (ou
   gera de novo). Toda cena em que ele aparece leva essa imagem ao modelo, com a
   mesma descrição em texto. É isso que faz o segundo vídeo sair reconhecível — e
   é por isso que o estilo mora no canal, e não em cada vídeo.
4. **Voz pelo Gemini TTS, uma chamada por vídeo**, com a voz e o tom do estilo.
   Sem outra voz grátis de qualidade em pt-BR sem dependência nova, a cota do dia
   que acabou faz o vídeo esperar o dia seguinte — a automação tenta de novo, e a
   tela diz o motivo.
5. **Legenda pelo tempo de cada palavra da própria narração**: o áudio passa pelo
   whisper local, e a legenda sai no preset do estilo (os do `template.py`).
6. **Montagem local no ffmpeg**, 1080x1920: cada cena com movimento lento (o
   efeito Ken Burns) no tempo da fala dela. Funciona igual no Docker e no
   ajudante, sem nada novo na imagem.
7. **Nada pago, nada sem chave.** Quem treina com o conteúdo é dito na tela, como
   na cascata de texto.

**Consequências.** Um canal que cria todo dia gasta, por vídeo de um minuto, umas
8 a 12 imagens (~1.000 a 1.300 neurons) e uma chamada de voz — cabem uns 7 vídeos
por dia de imagem, e a voz decide o resto. Os neurons de imagem e os de texto são
a mesma cota do Cloudflare. A qualidade da voz é a do Gemini; se a cota dele for
menor do que parece, o gargalo é ela.

**Revisão se:** o Gemini voltar a dar imagem grátis na API (entra como segundo
provedor com referência); a NVIDIA oferecer a voz por HTTP (entra como segunda
voz); aparecer voz local em pt-BR, Apache ou MIT, de qualidade; ou o autor quiser
a placa trabalhando (o klein 4B local, com a reconstrução da imagem que isso pede).

**Nota da implementação (29-set-2026).** Três coisas que a decisão não previa e
o código fez:
- **A legenda é o texto do roteiro, e não o do whisper.** O item 5 dizia "pelo
  tempo de cada palavra da própria narração", e continua: do whisper vem só o
  TEMPO. As palavras são as do roteiro, casadas com as ouvidas (`difflib`), porque
  o whisper erra justamente o nome do personagem, que aparece em toda cena.
- **Saem o vídeo limpo e o legendado**, do mesmo grafo do ffmpeg, como num corte:
  sem o limpo, trocar o estilo da legenda queimaria uma por cima da outra.
- **Personagem sem imagem de referência impede criar.** O item 3 fazia da ficha o
  caminho; o código a tornou obrigatória, porque um personagem só descrito em
  texto sai diferente a cada cena — o contrário do "reconhecível" do pronto-quando.

As contas da consequência, refeitas com o código: uma imagem vertical custa de
105 a 115 neurons (conforme quantos personagens a cena leva), então os 8.000
neurons do dia reservados às imagens dão umas 70 — uns 8 vídeos de 8 cenas.

**Nota da 7.8 (30-set-2026): o episódio longo, na mesma decisão.** O vídeo longo
reusa tudo o que está acima, deitado, e três coisas mudam porque o tamanho obriga:
- **A voz sai em blocos**, e não "uma chamada por vídeo" (item 4). Uma narração
  de vários minutos numa chamada só é o que o Gemini TTS faz pior: a voz acelera,
  muda e corta. O episódio é narrado em blocos de ~2.200 caracteres (uns 2 minutos
  e meio), que quebram entre duas cenas e são juntados no fim com uma pausa curta;
  cada bloco é uma chamada da cota de voz do dia, e o bloco pronto fica na pasta.
  Um episódio de 10 minutos gasta umas 4 chamadas.
- **A imagem é 1344x768**, as mesmas medidas trocadas: custa os mesmos neurons
  que a vertical. Com uma imagem a cada 15 segundos de fala, um episódio de 10
  minutos tem 40 cenas — cabe na cota de imagem de um dia, e é o teto (`DURACAO_LONGA_MAX`).
- **A montagem é a mesma (item 6), em 1920x1080**, e a legenda encolhe para o
  quadro deitado: o ASS mede a letra pela altura, e o preset do Short num quadro
  deitado sairia com a letra de um Short.

A compilação dos cortes, o outro caminho da 7.8, não usa IA nenhuma: é o ffmpeg
juntando trechos que já existem, e fica fora desta decisão.

## ADR-014 — O canal é o centro, e entra pelo banco sem mexer no que já existe

**Data:** 2026-09-30 · **Status:** **implementada** (etapas 7.1 a 7.8)

**Contexto.** Até a Fase 6 a unidade do programa era o projeto: um vídeo entrava,
cortes saíam, e as contas de plataforma eram uma lista solta. O pedido do autor
para a Fase 7 foi outro: "o canal é o centro, não o vídeo" — a marca num nicho,
com identidade e com as contas dela em cada plataforma. O plano
(`PLANO-DA-PLATAFORMA.md`) deixou este registro para quando a estrutura estivesse
de pé; com a 7.1 a 7.8 prontas, ela está.

**Decisão.**

1. **O canal junta o que antes era solto**: identidade (nome, nicho, avatar, cor,
   idioma), as contas (uma conta pertence a um canal só), os projetos, a agenda
   (janelas e posts por dia, no fuso de quem usa), a aprovação antes de postar, a
   receita da automação, o estilo do vídeo de IA e as análises.
2. **Entra pelo banco sem tocar nas tabelas que existem.** O boot cria o banco
   com `create_all`, que nunca faz `ALTER`: coluna nova numa tabela antiga não
   chegaria à máquina de quem usa. O canal entrou por tabelas de ligação
   (`channel_accounts`, `channel_jobs`) e por documentos (`channel_settings`,
   `recipes`, `creation_styles`); regra que muda numa tabela que existe chega pelo
   `db_acerto`.
3. **O canal de um projeto mora na pasta dele** (`.canal`), e o banco acompanha
   falhando aberto: a lista de projetos vem do disco, e o projeto não pode sumir
   do canal porque o banco ficou fora do ar.
4. **Publicar no canal é um galho por conta.** Cada conta ganha a sua publicação,
   com o texto da plataforma dela e horário próprio; o mesmo corte não vai duas
   vezes na mesma plataforma, nem em canais diferentes.
5. **O que o canal decide, quem usa escolhe.** A aprovação é obrigatória ao criar
   e o estilo de IA nunca sai do nicho. A exceção declarada é o "feito para
   crianças": sem escolha, o nome do nicho decide, porque marcar a menos é o erro
   que a lei pune.

**Consequências.** Projeto sem canal continua valendo: é o programa de antes da
Fase 7, e tudo o que existia antes dela seguiu funcionando sem migração de dados.
Apagar um canal solta as contas e os projetos, não os apaga. O site é publicado
antes de o programa de quem usa ser atualizado, então cada tela nova pergunta ao
motor se ele já a conhece.

**Revisão se:** uma conta precisar servir a dois canais (hoje ela muda de canal),
ou o programa ganhar equipes, com canais de pessoas diferentes na mesma
instalação.

## ADR-015 — As plataformas chinesas publicam pelo pacote do dia, com o texto em chinês

**Data:** 2026-09-30 · **Status:** aceita (etapa 7.10)

**Contexto.** O plano pôs Douyin, Kuaishou, Bilibili e Xiaohongshu na 7.10: "área
inexplorada, com possibilidade de ganho", pela mesma interface das outras, e
"toda plataforma nova é uma migração e um driver". Antes de escolher o driver,
o que cada uma exige de quem cadastra e o que oferece para publicar e medir.

**Levantamento (30-set-2026).** Os sites chineses não abrem da rede desta
sessão; o que está abaixo vem das páginas de ajuda e dos guias achados por busca,
e os formatos de link, do código do yt-dlp (que lê as quatro). O código trata os
limites como regra do app, mas o que não tem número publicado fica sem limite.

| | Cadastro de quem é de fora | API de publicação para uma pessoa | Números | Texto do post |
|---|---|---|---|---|
| **Douyin** | telefone chinês e verificação de nome real; passaporte estrangeiro em geral não passa (a de residência permanente passa) | não: publicar em nome de alguém é para site de governo e de imprensa | sem API para uma pessoa | título 30, descrição 1.000 |
| **Kuaishou** | telefone e nome real; passaporte pela leitura do chip (NFC) | não: empresa e MCN | sem API para uma pessoa | sem número publicado |
| **Bilibili** | nome real obrigatório para publicar desde 2017; aceita passaporte | só com identidade de desenvolvedor e revisão na China | contagens públicas na página | título 80, 简介 250 (2.000 em algumas categorias), até 10 tags num campo próprio |
| **Xiaohongshu** | telefone de fora da China; conta pessoal não pede documento | não há | sem API | título 20, texto 1.000; vídeo de até 5 min |

**Decisão.**

1. **As quatro entram como plataformas de conta** (o CHECK de `accounts.platform`,
   migração `e2c7a5d9f184`, e o `db_acerto` para o banco que já existe), com um
   lugar só para o que é de cada plataforma (`plataformas.py`).
2. **O driver é o `manual`**: o pacote do dia com a legenda pronta e o "já
   publiquei" com o link — o caminho do Instagram na 7.3d. Nenhuma oferece
   publicação a uma pessoa de fora, e automatizar o navegador é o que o ADR-010
   mantém fora (a conta é o ativo).
3. **O texto do post vai em chinês simplificado**, traduzido pela cascata grátis
   de texto (ADR-011): uma chamada por pacote, guardada por texto na pasta do
   projeto (`traducoes.json`), num subprocesso. Sem tradução, vai o original, e o
   LEIA-ME diz qual corte ficou assim. O crédito da fonte (7.5) fica como é.
4. **A legenda segue as regras de cada app**: a primeira linha é o título, no
   limite do campo; as tags do Bilibili vão num campo próprio, sem `#`; o
   Kuaishou tem um campo só.
5. **O "já publiquei" lê o que o app copia**: o endereço do navegador, o link
   curto (`v.douyin.com`, `v.kuaishou.com`, `b23.tv`, `xhslink.com`, seguido por
   até dois redirecionamentos) e o texto inteiro do "compartilhar", com o link no
   meio. O Kwai e o bilibili.tv são outras plataformas e são recusados.
6. **O vídeo longo e deitado (7.8) também vai ao Bilibili**, que é o do vídeo
   longo na China.
7. **Nenhuma é medida**: as análises e a calibração contam só as plataformas
   medidas, e o aviso "conecte para medir" não aparece para elas.

**O que fica de fora.** O vídeo continua como foi feito: a fala e a legenda
queimada no idioma original. Legenda em chinês é a função "Idiomas" do plano, e o
autor a deixou para depois (1-out-2026). Quando entrar, **não pede reconstruir a
imagem**: a legenda lê as fontes da pasta `fonts/` do projeto (o `fontsdir` do
`subtitles.py`), então basta pôr ali uma fonte com os caracteres chineses — com
uma condição: o estilo da legenda chinesa tem de chamá-la **pelo nome**, porque a
fonte reserva da libass (quando a do estilo não tem o caractere) vem do
fontconfig, que só conhece as fontes registradas na imagem. O trabalho de verdade
é outro: traduzir a fala com o tempo de cada trecho, e o realce palavra a palavra
não sobrevive à tradução. A primeira versão deste ADR dizia "reconstruir a
imagem, 40 minutos"; estava errado, e o próprio `atualizar_motor.py` já dizia o
contrário (as `.ttf` não ficam na imagem).

**Revisão se:** uma dessas plataformas abrir publicação a uma pessoa de fora da
China; o autor tiver contas lá e quiser números (as contagens públicas do
Bilibili dá para ler pelo yt-dlp); ou os limites de texto mudarem.

---

## ADR-016 — A frota entrega o vídeo no app; o toque de publicar é ensinado, ensaiado e consentido

**Data:** 2026-10-01 · **Status:** aceita (etapa 7.9)

**Contexto.** A 7.9 do plano: os aparelhos, físicos ou em nuvem, e o estado de
cada um; as contas de cada aparelho, com limite por conta; e um driver por
aparelho atrás de `publishers/`, "com a mesma trava do ADR-010: risco acima de
zero, então nunca entra na cascata automática sem a conta ter pedido". E o
"Limites": opt-in, isolada, limite por conta, e nada que engane a detecção —
criar contas em massa, disfarçar aparelho ou rede. A ferramenta de referência
("POV: you post 10.000 reels a day") é exatamente o que os limites recusam; o
que sobra dela é o painel de aparelhos e a publicação pelo app.

**Levantamento (1-out-2026).**

- **Falar com o celular é o adb** (Android Debug Bridge), por cabo ou pela rede.
  Um aparelho "em nuvem" é um endereço de adb (`host:porta`), e o mesmo código
  serve aos dois. O programa não precisa do binário: o cliente fala com o
  **servidor do adb** pela porta 5037, num protocolo de texto documentado no
  próprio adb (`docs/dev/services.md` e `sync.md`: `host:devices-l`,
  `host:connect`, `host:pair` para o Android 11+, `host:transport`, `exec:` e
  `sync:`). Cabe na biblioteca padrão, então **nenhuma dependência nova** e
  nenhuma imagem a reconstruir.
- **O servidor do adb é do Google, e não é nosso para redistribuir.** Quem usa
  instala uma vez: `winget install --id Google.PlatformTools` (o pacote do
  winget, 37.0.1 em out-2026). O ajudante o liga sozinho se o achar; no Docker,
  o container alcança o adb do Windows por `host.docker.internal`, que o Docker
  Desktop encaminha ao loopback do Windows — o adb não precisa ficar aberto na
  rede. Isto vem de relato de terceiros e é a primeira coisa a confirmar no PC
  do autor.
- **O vídeo entra no app como entra pelo "compartilhar" da galeria**: o arquivo
  vai para `Movies/Virtu Clips`, a galeria o indexa, e o app abre com ele pela
  intenção de compartilhar (`ACTION_SEND`, `video/mp4`). Qual tela do app recebe
  (o Instagram tem uma para Reels, outra para Stories, outra para o Direct) é
  perguntado ao aparelho (`cmd package query-activities`), nunca escrito à mão.
- **Ler a tela é o `uiautomator dump --compressed`.** Sem o `--compressed` ele
  falha em tela com animação contínua — um vídeo tocando no editor —, que é a
  tela inteira deste fluxo (relato com a correção confirmada:
  mobile-next/mobilewright#117).
- **A legenda não se digita pelo `input text`**: ele não escreve acento nem
  emoji. O caminho é o teclado ADBKeyBoard (código aberto, GPL-2.0), que quem
  usa instala no aparelho da frota; o motor o liga só durante o post e devolve o
  teclado de antes.
- **O teto de posts.** A via oficial de cada plataforma diz o que ela mesma
  aceita de publicação automatizada: Instagram, 100 posts em 24 h pela API de
  publicação; TikTok, por volta de 15 por dia por criador, somando todo app;
  YouTube, 100 envios por dia (a cota da 7.3). O menor é o do TikTok.

**Decisão.**

1. **Opt-in em dois níveis.** A frota inteira nasce desligada, e ligar pede que
   a pessoa leia os limites. Depois, cada conta escolhe como posta pelo
   aparelho.
2. **Dois drivers, separados pelo risco** (a regra do ADR-010 é sobre a
   propriedade, não o nome):
   - `aparelho`, **risco zero**: entrega. O vídeo vai para a galeria do celular,
     o app abre com ele, e a legenda fica num `.txt` no aparelho e na fila do
     painel. **Quem toca em publicar é a pessoa**, e a linha termina em
     `scheduled`, como a do `manual`. É o que o "compartilhar" da galeria faz.
   - `aparelho-auto`, **risco 0,5**: o motor toca no botão de publicar.
3. **A trava do ADR-010 ganha a porta que o plano previa** ("sem a conta ter
   pedido"): driver de risco acima de zero entra na cascata **só com o
   consentimento registrado da conta para aquele driver**, e só se o driver
   aceita consentimento — o `browser` não aceita. O banco garante a metade dele
   (`device_accounts`: modo automático exige a hora do consentimento, num
   CHECK). A preferência da conta continua não ampliando nada.
4. **O motor não adivinha a tela do app: a pessoa ensina.** Pelo painel, a tela
   do celular aparece com o que dá para tocar contornado; ela clica no que
   tocaria, o motor toca no aparelho e anota o botão (o id, o texto, a
   descrição). No campo da legenda o motor digita; no botão de publicar ela
   **marca sem tocar**. Depois um **ensaio** refaz tudo com um vídeo de teste e
   para antes de publicar. O automático só liga com o ensaio passando, e só na
   versão do app em que ele passou: o app atualizou, o aparelho volta a entregar
   até ser ensinado e ensaiado de novo.
5. **O que não é o esperado para.** Um botão que não aparece, uma janela que
   ninguém ensinou, o aparelho bloqueado, o app noutra versão: o motor guarda a
   tela, devolve o teclado e deixa o corte esperando a pessoa. Nunca toca no que
   não foi ensinado. Depois do toque de publicar, "saiu" é o botão sumir com a
   tela inteira do app à frente; uma janela no lugar é dúvida, e dúvida espera a
   pessoa.
6. **Limite por conta**: 3 por dia de padrão e **15 de teto duro** — o menor das
   vias oficiais, o do TikTok. Debitado antes, devolvido quando nada aconteceu
   no aparelho, contado no dia de quem usa. Vale para os dois drivers: o
   `aparelho` também abre o app, e um laço que abrisse cinquenta vezes seria o
   mesmo defeito que a 7.3a achou no agendador.
7. **Cada aparelho separado dos outros**: uma conta mora em um aparelho, e um
   aparelho tem no máximo uma conta por plataforma — trocar de conta dentro do
   app seria mais um toque às cegas, e **postar na conta errada é pior que não
   postar**. Um aparelho faz uma coisa de cada vez (uma trava por aparelho).
8. **Os aparelhos ligados à conta vêm antes das APIs na cascata.** Ligar uma
   conta a um aparelho é dizer "esta conta posta por aqui"; e, antes das
   auditorias, a API do YouTube só sobe privado e a do TikTok só `SELF_ONLY`.
   Conta sem aparelho não muda nada.

**O que fica de fora, e por quê.** Criar ou logar contas; curtir, seguir,
comentar ou assistir para "aquecer" conta (é comportamento inautêntico, não
publicação); mudar a identidade do aparelho, proxy ou VPN por aparelho, GPS
falso, emulador disfarçado de celular (o "Router" da ferramenta de referência);
imitar gente — toque em lugar sorteado, digitar devagar, pausa aleatória; resolver
captcha; instalar app modificado. Tudo isso é disfarce, e é o que o "Limites"
recusa. O motor toca o que foi ensinado, no ritmo da tela, e não se esconde.

**Consequências.** O automático custa ensinar e ensaiar em cada aparelho e a cada
atualização do app — é o preço de nunca tocar às cegas. A confirmação de que o
post saiu é a tela mudar, não um link: o link continua chegando pelo "já
publiquei", que é o que deixa medir. E o ensino é o primeiro contato com a tela
real de cada app; o que o ensaio no PC do autor mostrar pode mudar os detalhes
da leitura da tela.

**Revisão se:** uma plataforma abrir publicação por API que sirva a quem usa (o
Instagram sem exigir o vídeo num endereço público); o ensaio no PC do autor
mostrar que o `uiautomator` não lê a tela de algum app; ou o TikTok publicar
outro teto.

---

## ADR-017 — Os avisos no celular passam pelo ntfy, e o tópico é a senha

**Data:** 2026-12-07 · **Status:** aceita (etapa 7.11)

**Contexto.** A lista "Funções essenciais" do plano da plataforma pôs os avisos
no celular — "postou", "falhou", "strike", "motor desligado" — para a 7.3, e a
etapa fechou sem eles. Com a automação (7.5) o canal posta sozinho, com o PC
ligado e ninguém olhando: sem aviso, quem usa só descobre que um post falhou ou
que o PC desligou na hora do post quando abre o painel. O projeto é 100%
gratuito, cada pessoa roda o motor no próprio computador, e o último dos quatro
avisos tem uma pegadinha: quem avisa que o motor parou não pode ser o motor.

**Levantamento (7-dez-2026).**

- **ntfy** (ntfy.sh, código aberto): o app do Android e do iPhone assina um
  *tópico*, e quem quer avisar faz um POST com JSON. Grátis, sem conta, sem
  e-mail e sem telefone; cabe na biblioteca padrão. E **agenda**: o aviso pode
  ser marcado para daqui a até 3 dias e substituído enquanto não chega (o mesmo
  `sequence_id`) — o "dead man's switch" da documentação dele. Limites do
  ntfy.sh: 250 mensagens por dia por endereço (o 429 chega com o código 42908),
  4.096 bytes por mensagem, e a mensagem fica 12 horas no cache do servidor.
- **Bot do Telegram e webhook do Discord**: grátis, mas pedem conta no serviço,
  e nenhum dos dois agenda mensagem — o aviso de que o motor parou teria de
  sair do motor parado.
- **E-mail**: pede conta e senha de um servidor de envio, e chega devagar.
- **Notificação do navegador (Web Push)**: só a aba do site recebe, e também não
  agenda.
- **Pushover**: licença paga. **Gotify**: servidor próprio — que, rodando no PC,
  cai junto com ele.

**Decisão.**

1. **O ntfy, com o ntfy.sh de padrão** e servidor próprio como opção, com token
   de acesso.
2. **O tópico é a senha**, como a documentação do ntfy diz. O motor sorteia um
   nome longo de palavras sem acento (fácil de digitar no celular) e recusa nome
   curto escolhido à mão.
3. **O aviso não leva segredo**: título do corte, plataforma, @ da conta, canal e
   hora — nunca token, link com `mt=` ou caminho de arquivo. A mensagem passa
   pelo servidor de outra pessoa e fica no cache dele.
4. **O vigia do post perdido**: enquanto o motor roda, fica agendado no ntfy o
   aviso do próximo post, para meia hora depois da hora dele. Cada post que sai
   troca o aviso pelo seguinte, e ele nunca chega; com o PC desligado, ninguém
   troca, e o ntfy entrega sozinho.
5. **Um teto próprio de 80 avisos por dia**, abaixo dos 250 do ntfy.sh (o
   endereço da casa pode servir a outro programa), com os avisos do mesmo tipo
   juntos numa mensagem só.
6. **O histórico mora no motor**: o aviso existe com ou sem o celular
   configurado, e o Início do painel mostra os da última semana.

**Consequências.** Quem quer os avisos instala um app a mais e assina um tópico
— três passos, com teste, nas Configurações. Quem souber o nome do tópico lê os
avisos; o sorteio e o "não mande para ninguém" da tela são a proteção, e quem
quiser mais usa servidor próprio com token. E o aviso do PC desligado depende
de o servidor do ntfy estar de pé — o que é o caso de quase todo dia, e o motivo
de a escolha ser essa.

**Revisão se:** o ntfy.sh mudar os limites ou deixar de ser gratuito para
quem só manda; ou outro canal grátis e sem conta passar a agendar mensagem.

---

## ADR-018 — O backup é um arquivo numa pasta sua, e voltar para ele não reposta nada

**Data:** 2026-12-31 · **Status:** aceita (etapa 7.12)

**Contexto.** Tudo o que o programa sabe mora num computador só: o banco (canais,
contas, a agenda, o que já foi postado, as medidas), as imagens dos personagens,
as chaves e as conexões. Um disco que morre, um Windows formatado ou um canal
apagado sem querer levava tudo embora. A lista "Funções essenciais" do plano da
plataforma pedia "uma cópia automática" desde setembro. O projeto é 100% gratuito
e cada pessoa roda o motor na própria máquina.

E copiar é a metade fácil. O banco de ontem **acha que os posts de hoje ainda
estão na agenda**: voltar para ele e deixar o agendador rodar postaria tudo de
novo, em todas as contas. Um backup que não resolve isso é pior que nenhum,
porque o dia de usá-lo é o dia ruim.

**Alternativas.**

- **Falar com a nuvem pela API dela** (Drive, OneDrive, Dropbox): projeto no
  Google Cloud, tela de consentimento e renovação de token para guardar um
  arquivo da própria pessoa. É a desproporção que o `sources/gdrive.py` já
  recusou.
- **Armazenamento de objetos** (S3, R2): conta com cartão e chave, e o fork
  removeu essa dependência na Fase 0.3.
- **Uma ferramenta de fora** (rclone, restic): mais um programa a instalar e
  configurar, e nenhuma sabe o que é um post que já saiu.
- **Uma pasta.** Quem usa OneDrive, Google Drive ou Dropbox no computador já tem
  um programa que sobe o que cair numa pasta. Sem conta, sem chave e sem custo —
  e serve igual para outro disco.

**Decisão.**

1. **A cópia é um ZIP comum, feito sozinho**: a primeira do dia assim que o
   programa abre, uma a cada 6 horas, uma meia hora depois de cada leva de posts,
   uma antes de uma versão nova mexer no banco e uma antes de voltar outra. O
   banco sai pelo backup do próprio SQLite, e **banco com defeito não vira
   cópia** — a retenção trocaria as boas pelas quebradas. Guardam-se as 8 últimas
   horas, 7 dias, 5 semanas e 6 meses *que têm cópia*.
2. **O segundo lugar é uma pasta que a pessoa escolhe**, e só se escreve onde a
   nossa marca está (`.pasta-do-backup`). Um HD desligado muda de letra, e o
   Docker, quando não consegue montar uma pasta, põe uma vazia no lugar: sem a
   marca, o backup iria para lugar nenhum dizendo que está tudo bem.
3. **Nada além das cópias vai para lá sem a pessoa marcar**: nem as chaves e as
   conexões (a pasta pode estar numa nuvem), nem os vídeos (são GBs). A cópia
   baixada pelo navegador vai sempre sem as chaves.
4. **O que a pessoa apaga continua lá por 30 dias.** Um projeto que sumiu daqui é
   exatamente o que se quer ter do outro lado.
5. **Os fatos não voltam no tempo; as escolhas voltam.** Com o banco de agora na
   mão, o que volta recebe dele o que já aconteceu: os posts que foram ao ar, os
   projetos no disco, os vídeos que a automação já cortou e a senha de hoje. Um
   post é "o corte N do projeto X na conta @y", e não um número interno, que muda
   quando se agenda de novo.
6. **Depois de toda volta, nada é postado até a pessoa conferir** uma lista curta:
   os posts daquela agenda cuja hora já passou. Mesmo sem nenhum: se o computador
   antigo ainda estiver ligado, os dois postariam a mesma agenda. O programa não
   sabe o que outro computador postou depois da cópia, e diz isso. **A pergunta só
   acaba com a resposta**: trocar por outra cópia no meio da lista leva junto o que
   ficou sem responder (desfazer, não: a agenda das perguntas era a que não se quis,
   e o que ela deixou em dúvida a automação não agenda sozinha).
7. **A troca do banco é no boot**, antes de qualquer coisa ler os dados, e repete
   do ponto certo se a luz cair no meio. O que havia vira uma cópia antes: dá para
   desfazer pela mesma lista.

**Consequências.** Quem volta para uma cópia responde uma lista antes de o canal
voltar a postar — é o preço de nunca postar duas vezes. A agenda de *agora* não
vai para o banco que volta: os cortes feitos depois da cópia precisam ser
agendados de novo, e a tela diz quais. No Docker, a pasta precisa estar sempre lá
(o container não sobe com um disco desligado), então HD externo, pendrive e pasta
de rede só na versão sem Docker. Com Postgres, a cópia leva só os arquivos: o
banco é trabalho do `pg_dump`. E o segundo lugar guarda o que a nuvem da pessoa
subir: se o programa da nuvem estiver parado, a cópia não sai do computador.

**Revisão se:** o Docker Desktop passar a recusar pasta de nuvem (não há
documentação que garanta; o atalho confere de dentro do container a cada escolha);
o banco crescer a ponto de uma cópia inteira a cada 6 horas pesar; ou alguém
precisar do programa em dois computadores ao mesmo tempo — isto é uma cópia, e não
uma sincronização.
