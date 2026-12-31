# Como executar na sua máquina

> **Este guia é para Windows.** Os comandos são do **Prompt de Comando (CMD)**
> e do **PowerShell**, e cada linha é um comando inteiro.
>
> A versão anterior deste arquivo tinha comandos de Linux, com a barra `\` no
> fim da linha. Aquilo é "continuação de linha" do bash: o Linux junta as
> linhas, o CMD do Windows **não** — ele executa cada pedaço como se fosse um
> comando separado, e é por isso que aparecia
> `'-H' não é reconhecido como um comando interno`. Culpa do arquivo, não sua.
>
> Para macOS e Linux, veja o [Apêndice B](#apêndice-b--macos-e-linux).

São quatro coisas, e só a terceira demora:

| # | O quê | Tempo |
|---|---|---|
| 0 | Baixar o projeto para o seu computador | 3 min |
| 1 | Pegar as chaves de API (grátis) | 5 min |
| 2 | Criar o arquivo `.env` e colar as chaves | 2 min |
| 3 | `docker compose up -d --build` | 15–40 min **na primeira vez**, segundos depois |
| 4 | Mandar um vídeo pelo navegador | 5–20 min |

Nada aqui custa dinheiro. Nenhuma chave paga foi configurada, e a Fase 0.3
removeu as integrações que pediriam uma.

---

## O jeito sem Docker: o ajudante

Para usar o Virtu Clips em outro computador — ou no seu, sem Docker —, nada deste guia
é preciso: abra **https://virtu-clips.zirtuno.workers.dev**, clique em **Baixar o
Virtu Clips para Windows** e abra o arquivo. Ele instala o motor em
`%LOCALAPPDATA%\VirtuClips` sem pedir administrador, usa a placa de vídeo se houver,
fica como ícone perto do relógio, liga com o Windows e se atualiza sozinho. Os
projetos ficam em `%LOCALAPPDATA%\VirtuClips\dados`, e desinstalar não os apaga. As
decisões estão no ADR-012.

Quando sai uma versão nova, o site mostra **"O motor deste computador está atrás do
site"** com o botão **atualizar agora**: o ajudante troca na hora, em vez de esperar
as até 6 horas da conferência sozinha — pelo mesmo caminho de sempre, que sobe a
versão nova numa porta de teste e volta atrás se ela não passar. Se houver vídeo
sendo processado, ele espera terminar. O motor para por um ou dois minutos (mais,
quando as dependências mudam) e a página recarrega sozinha quando ele volta.
Um ajudante instalado até a versão 540 é de antes do botão: nele o aviso explica
isso, e a atualização sozinha o traz na próxima volta.

O resto deste guia é o caminho do Docker, que continua valendo no seu computador. Os
dois convivem: o Docker usa a porta 8000 e o ajudante a 8001, e quando o Docker está
de pé o ajudante para o motor dele e deixa o site falar com o Docker.

### Roteiro: testar o ajudante no seu PC (uma vez, antes de mandar para alguém)

O Windows do GitHub prova a instalação — inclusive como um usuário **sem**
administrador, que é o caso do erro 448 de 24-set-2026 —, um vídeo inteiro no
processador, a atualização sozinha e a desinstalação. Não prova a placa, o YouTube, o
ícone nem o aviso do Windows: isso só numa máquina de verdade.

1. **Feche o Docker Desktop** (ícone da baleia perto do relógio → *Quit Docker
   Desktop*). Não é obrigatório, mas assim o teste é do ajudante e não do Docker.
2. Abra o site. Em poucos segundos aparece a logo, "procurando o Virtu Clips neste
   computador" e o botão **Baixar o Virtu Clips para Windows**. Clique.
3. Abra o `Instalar-Virtu-Clips.exe` baixado. **Confira:** o Windows mostra "O Windows
   protegeu o computador"? *Mais informações* → *Executar assim mesmo* resolve? O
   instalador é escuro, com a logo.

   O `Cortes-Ajudante.exe` que deu o erro 448 pode ir para a lixeira: é a versão
   com o defeito. Não precisa desinstalar o que ele deixou antes — o instalador
   novo reconhece aquela instalação, pergunta **Reinstalar** ou **Desinstalar**
   (escolha Reinstalar), traz a pasta de projetos para o lugar novo e, antes de
   copiar qualquer arquivo, apaga o resto: a pasta `%LOCALAPPDATA%\Cortes` (com o
   Python pela metade que deu o erro), os atalhos "Cortes", a entrada antiga em
   *Aplicativos* (que passa a se chamar Virtu Clips) e as duas coisas que aquela
   tentativa fez fora da pasta antes de falhar — o registro do Python dela no
   Windows e um `python3.11.exe` em `%USERPROFILE%\.local\bin`. Um Python que
   você tenha instalado por conta própria não é tocado. O Windows do GitHub parte
   de uma cópia dessa instalação quebrada a cada versão. Ali, **Desinstalar** rodaria o
   desinstalador *antigo*, que mostra um erro inofensivo sobre um `python.exe` que
   nunca chegou a existir — por isso, Reinstalar.
4. O motor é baixado **dentro da própria janela do instalador** — não abre mais
   janela do PowerShell. Acima da barra aparece o passo ("Passo 2 de 4: bibliotecas
   do motor…"), a barra anda enquanto trabalha, e a caixa escura embaixo mostra cada
   linha do que está sendo baixado. Com a RTX 3060 ele baixa também as bibliotecas de
   CUDA do whisper (~1 GB a mais), então pode levar uns 10 minutos. **Confira:** o
   passo 3 diz "placa NVIDIA encontrada (NVIDIA GeForce RTX 3060)", e a última tela
   do instalador termina com "O motor vai usar a placa NVIDIA (…)".
5. No fim, o site abre sozinho. **Confira:** o ícone "V" perto do relógio (talvez na
   setinha ^); passando o mouse, **"Virtu Clips: pronto (placa de vídeo)"**. Se
   disser "(processador)" ou "(processador; faltam as bibliotecas da placa)", me mande
   o arquivo abaixo.

   ```
   %LOCALAPPDATA%\VirtuClips\dados\logs\instalacao.log
   ```

6. **As chaves de IA: o site pede, e você cola.** Na primeira vez aparece "Falta uma
   chave de IA" → *colocar a chave* → **Configurações → Chaves de IA**. Cada IA
   gratuita tem um bloco com o botão **criar chave grátis**, que abre a página onde
   ela é criada: copie e cole no campo, e **salvar**. O programa confere a chave com
   a IA antes de guardar — "Funcionou" ou "recusou esta chave" aparece embaixo do
   campo. As recomendadas são a do Gemini e a do Groq; as outras ficam em "mais IAs
   gratuitas, de reserva". A chave fica guardada no programa deste computador (não
   no navegador), então vale para qualquer navegador daqui e sobrevive a atualizar
   e a reinstalar. Ninguém precisa copiar arquivo nenhum.
7. Cole um link do YouTube e processe. **Confira:** o download funciona (sem cookies),
   e no log do job a linha do whisper diz `cuda`. O tempo total deve ficar perto do
   que o Docker faz com o mesmo vídeo.
8. **A convivência:** abra o Docker Desktop e rode `atalhos\atualizar.bat`.
   **Confira:** os containers sobem (agora com o nome `virtu-clips-*`), e em até um
   minuto o ícone do ajudante passa a dizer "outro motor do Virtu Clips (o Docker) já
   está atendendo". Recarregue o site (F5): ele passa a falar com o Docker.

**Quem instalou até a versão 538 num computador com placa NVIDIA** ficou com o motor
no processador, e sem saber: aquele instalador abria o PowerShell de 32 bits, que não
enxerga o `nvidia-smi`, e concluía "sem placa". Não é preciso fazer nada — a próxima
atualização sozinha (o ajudante confere de 6 em 6 horas e troca quando ninguém está
usando) refaz as dependências pelo PowerShell de 64 bits, acha a placa e baixa as
bibliotecas dela. Para ter a placa na hora, basta abrir o instalador novo e escolher
**Reinstalar**: os projetos ficam, e o que já foi baixado não é baixado de novo.

Para tirar o ajudante, qualquer um dos três caminhos abre o mesmo desinstalador: abrir
o instalador de novo e escolher **Desinstalar**; o menu do ícone perto do relógio →
**Desinstalar o Virtu Clips…**; ou Configurações do Windows → Aplicativos → **Virtu
Clips** → Desinstalar. Os projetos continuam em `%LOCALAPPDATA%\VirtuClips\dados`.
E se algo quebrar, abrir o instalador e escolher **Reinstalar** conserta sem perder
projeto nenhum — o Windows do GitHub testa exatamente isso a cada versão.

**O que me mandar de volta:** o que aconteceu em cada "Confira", o bloco de
**Configurações → Versões** (botão **copiar**), e, se algo falhar, os arquivos da
pasta `%LOCALAPPDATA%\VirtuClips\dados\logs`.

---

## Antes de começar

- **Docker Desktop** instalado **e aberto** — veja o quadro abaixo se ainda não
  tem. Ele precisa estar rodando (o ícone da baleia perto do relógio, sem
  "starting"). Com o Docker fechado, todo comando `docker` responde
  `error during connect: the docker daemon is not running`; com ele **não
  instalado**, a resposta é outra: `'docker' não é reconhecido como um comando
  interno`. Nenhuma das duas é problema do projeto.
- **8 GB de RAM livres.** É o que o estágio de transcrição pede.
- **~15 GB de disco.** A imagem com torch e as libs de CUDA é gorda.
- **GPU NVIDIA é opcional.** Sem ela tudo roda em CPU, só mais devagar: a
  transcrição de um vídeo de 10 min leva minutos em vez de segundos.

### Instalando o Docker Desktop

**O Docker não é "só para o backend": é o que roda tudo.** Os três serviços
(backend Python, painel React, renderer em Node) sobem por ele. A alternativa
seria instalar na mão Python 3.11, Node, `ffmpeg` e a stack de ML inteira —
torch, torchvision, ultralytics, mediapipe, faster-whisper, uns 2 GB de
bibliotecas — e acertar as versões de todas. O Docker é o atalho, não um
requisito a mais.

1. Baixe em **docker.com/products/docker-desktop** (Windows, AMD64).
2. Rode o instalador. Ele abre uma tela **Configuration** com três escolhas:

   | Opção | O que marcar | Por quê |
   |---|---|---|
   | Per-user / All-users | **Per-user (Recommended)** | não pede senha de administrador, e já usa o WSL 2 sozinho. All-users também funciona — serve para quem precisa de Windows Containers ou do backend Hyper-V, e este projeto não precisa de nenhum dos dois |
   | Use WSL 2 instead of Hyper-V | **marcado** | é o backend que roda os containers Linux do projeto |
   | Allow Windows Containers | **desmarcado** | o projeto roda containers **Linux**. O próprio instalador avisa do risco, e ligar isso não traz nada aqui |

   **Ao marcar Per-user, as duas caixas ficam cinzas — e isso está certo.**
   Cinza ali não é "desligado", é "não há o que decidir": o Per-user só sabe
   usar o WSL 2 (a caixa fica cinza **e marcada**) e não suporta Windows
   Containers (cinza e desmarcada). A escolha entre WSL 2 e Hyper-V só existe
   no All-users, que é por isso que as caixas aparecem embaixo dele. O texto
   do próprio instalador diz: *"Per-user installation… Uses the WSL 2
   backend. Windows Containers and the Hyper-V backend require an all-users
   installation."*

3. **Reinicie o computador** se ele pedir — mas confira antes se precisa
   mesmo (passo 6). O reboot só é necessário quando o instalador teve de
   **ligar recursos do Windows** que estavam desligados (Virtual Machine
   Platform e WSL): recurso recém-ativado só vale depois do boot. Se já
   estavam ligados, não há o que esperar.
4. Abra o Docker Desktop e espere o ícone da baleia parar de dizer "starting".
5. **Feche e reabra o Prompt de Comando** — sem isso ele não enxerga o
   `docker`, porque o `PATH` só é lido na abertura da janela.
6. Confira com **`docker ps`**, não com `docker --version`.

   `docker --version` só imprime a versão do cliente e **não fala com o
   motor** — ele responde certinho com o engine parado, então não detecta
   justamente a falha que o reboot conserta. Já o `docker ps` precisa
   conversar com o engine dentro do WSL 2.

   - Respondeu uma lista vazia (só o cabeçalho `CONTAINER ID  IMAGE …`):
     está tudo no ar, **sem precisar reiniciar**.
   - `cannot connect to the Docker daemon`, ou reclamação de WSL: abra o
     Docker Desktop e espere a baleia. Se persistir, **aí** reinicie.

O que a sua máquina precisa ter:

| Requisito | Detalhe |
|---|---|
| Windows 10 **22H2 (build 19045)** ou maior | **Home serve.** No WSL 2 o Home é suportado — em Home é, aliás, o único backend possível |
| **WSL na versão empacotada** (2.1.5+), não o componente embutido | é o requisito que mais trava, e o embutido não se anuncia como velho — veja o quadro logo abaixo |
| Virtualização ligada na BIOS/UEFI | Confira no Gerenciador de Tarefas → Desempenho → CPU: "Virtualização: Ativado". Se estiver desativada, é uma opção da BIOS (`Intel VT-x` ou `AMD-V`) |
| Processador 64-bit com SLAT | Qualquer CPU dos últimos ~12 anos tem |

Para descobrir a sua versão do Windows: tecla Windows → digite `winver` →
Enter.

#### "There was a problem with WSL" — o WSL embutido não serve

Se o Docker Desktop abrir um diálogo **There was a problem with WSL** citando
`wsl.exe --version: exit status 1` e, no lugar de uma versão, a **tela de
ajuda** do `wsl.exe` (`Uso: wsl.exe [Argument]`), o diagnóstico é exato: essa
é a assinatura do **WSL antigo, o que vem embutido no Windows**. O `--version`
só existe no WSL novo, empacotado à parte; o antigo, ao receber um argumento
que não conhece, imprime o manual e sai com erro — e é isso que o Docker lê
como falha.

Não é o reboot que está faltando: é o WSL moderno que não está instalado. Em
**PowerShell como Administrador**:

```powershell
wsl --install
```

Liga os recursos do Windows que faltam (Virtual Machine Platform e WSL), baixa
o WSL empacotado e instala um Ubuntu junto — que o Docker não usa e não
atrapalha.

**Reinicie depois deste comando.** Aqui o reboot é obrigatório, pela razão do
passo 3: ele ligou recursos do Windows, e recurso recém-ativado só vale depois
do boot.

Confirme com `wsl --version`: tem de imprimir números de versão. Se ainda vier
a tela de ajuda, instale **"Windows Subsystem for Linux"** pela Microsoft
Store, ou o MSI de `github.com/microsoft/WSL/releases`.

Numa build mais antiga que 22H2 — o 19044 (21H2), por exemplo — o WSL
empacotado não instala, e aí é preciso atualizar o Windows antes.

---

## Passo 0 — Baixar o projeto

**O guia presumia que o projeto já estava na sua máquina, e não dizia como
colocá-lo lá.** Sem a pasta do projeto, o `.env` do passo 2 não tem onde morar.

### Se você já tem o projeto

Pelo **GitHub Desktop** ou por um clone anterior, então **não clone de novo** —
um segundo clone vira uma segunda cópia, e você acaba editando o `.env` de uma
enquanto o Docker sobe a outra.

O que você precisa é só do caminho dela. No GitHub Desktop:
**Repository → Show in Explorer**, e o caminho está na barra de endereço. O
padrão do GitHub Desktop é
`C:\Users\<seu usuário>\Documents\GitHub\<nome do repositório>`.

Guarde esse caminho: é ele que vai depois de todo `cd /d` deste guia, no lugar
de `C:\cortes`. Confirme que está atualizado (**Fetch origin**, e depois
**Pull origin** se aparecer — o Fetch sozinho baixa mas não aplica) e siga
para o passo 1.

### Se você ainda não tem

Primeiro confira se você tem o **git**. Abra o **Prompt de Comando** (tecla
Windows → digite `cmd` → Enter — **não precisa ser como Administrador**) e rode:

```bat
git --version
```

Se responder algo como `git version 2.x`, siga. Se responder
`'git' não é reconhecido`, instale de **git-scm.com/download/win** (next, next,
finish serve), feche o Prompt de Comando, abra de novo e repita.

Agora baixe o projeto. **Estas quatro linhas são pra copiar e colar como estão**
— aqui não tem nada para substituir:

```bat
cd /d C:\
git clone https://github.com/JonathanDelmonte/Automated-Multi-Source-Short-Form-Video-Processing-and-Publishing-System.git cortes
cd /d C:\cortes
dir .env.example
```

O `cortes` no fim do `git clone` é de propósito: sem ele a pasta ficaria com o
nome inteiro do repositório, e você teria de digitá-lo em todo comando daqui
para frente. Assim o projeto mora em **`C:\cortes`**, e é esse o caminho de
todos os passos seguintes.

O `dir .env.example` é a conferência: se listar o arquivo, você está na pasta
certa. Se disser `Arquivo não encontrado`, o clone não terminou ou você está em
outra pasta — rode `cd /d C:\cortes` de novo.

Não é preciso trocar de branch: `main` é a branch padrão do repositório, então
o `clone` já traz ela.

**Para atualizar depois**, quando eu subir mudanças novas:

```bat
cd /d C:\cortes
git pull
```

O `git pull` não mexe no seu `.env` — ele não está versionado, justamente para
as suas chaves nunca irem parar no GitHub.

#### Os atalhos (o equivalente ao `pnpm dev`)

Estão na pasta **`atalhos\`**, não na raiz — eram dez arquivos misturados com o
código, e em ordem alfabética ficavam espalhados entre `app.py` e `subtitles.py`.
A pasta inteira é conveniência de quem roda no Windows e pode ser apagada sem
afetar o projeto (há um `LEIA-ME.txt` lá dentro dizendo isso).

Dê **duplo clique** no Explorer, ou digite o nome no Prompt de Comando. Todos
entram na pasta certa sozinhos, então não é preciso `cd` nenhum.

**E todos abrem o Docker Desktop se ele não estiver rodando.** Sem isso, o erro
que aparecia era este:

```
failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine
```

Ele não diz *"abra o Docker Desktop"* — diz que não achou um cano. Parece
problema do projeto, e é do Windows: o Docker Desktop não estava no ar. Agora
`_garantir-docker.bat` (chamado pelos outros) abre o programa e espera o motor
responder, até 3 minutos.

| Arquivo | Quando |
|---|---|
| **`subir.bat`** | **o do dia a dia.** Sobe em segundos, sem reconstruir. Usa a placa NVIDIA sozinho quando há uma |
| `parar.bat` | para tudo de verdade (`docker compose down`) |
| `atualizar.bat` | `git pull` + sobe. Avisa se as dependências mudaram. Para mudança de código, o botão **atualizar agora** do site faz o mesmo (veja abaixo) |
| `reconstruir.bat` | só quando muda `requirements.txt`, `package.json` ou o `Dockerfile`. Com placa, já constrói com as libs de CUDA |
| `subir-gpu.bat`, `reconstruir-gpu.bat` | ficaram pelo costume: fazem o mesmo que os dois de cima |
| `abrir-painel.bat` | abre `localhost:5175` no navegador |
| `abrir-pasta-dos-cortes.bat` | abre no Explorer a pasta `output`, onde ficam os vídeos |
| `conferir-gpu.bat` | responde se a placa chegou ao container |
| `ver-log.bat` | mostra o log do backend ao vivo. **A única janela que fica rolando** |
| `_garantir-docker.bat` | não se roda direto: é o pedaço que os outros chamam para abrir o Docker |
| `_modo-gpu.bat`, `_subir.bat` | não se rodam direto: decidem se há placa e sobem (veja abaixo) |

**A placa NVIDIA é decidida num lugar só, e pela máquina** (desde 22-set-2026).
Antes havia um `subir` para CPU e outro para GPU, e o `atualizar.bat` subia pelo
de CPU: bastava atualizar uma vez para o `docker compose up -d` **recriar** o
backend sem a placa — sem erro, sem aviso. O whisper voltava ao `small` em CPU,
e um vídeo de 10 minutos passava a levar 5 só para transcrever.

Agora todo atalho que sobe pergunta ao `nvidia-smi` do Windows (que vem com o
driver da NVIDIA) e escolhe os arquivos do compose sozinho. A **primeira linha**
que ele escreve diz o que decidiu:

```
Placa NVIDIA encontrada: subindo com a GPU.
```

Se o Docker recusar a placa — o Docker Desktop fora do motor WSL 2, por
exemplo —, ele sobe em CPU para não ficar fora do ar e diz isso com todas as
letras. Devagar é melhor que parado; devagar **em silêncio** era o defeito.

**Todos sobem em modo destacado (`-d`) e devolvem o terminal**, desde
13-set-2026. Antes ficavam anexados ao log, e daí vinha uma confusão razoável:
a janela nunca fechava, cada atalho aberto virava mais uma janela rolando
`GET /health/ready ... 200 OK` para sempre, e ficava parecendo que havia quatro
sistemas rodando ao mesmo tempo. **Não havia: é uma pilha só.** `docker compose
up` não sobe nada novo se os containers já estão de pé — ele só se *anexa* ao
log deles. Quatro janelas eram quatro leituras do mesmo log.

Com `-d`, fechar a janela não para nada (e nunca parava — veja `atalhos\parar.bat`
abaixo). Quando o log for de fato necessário, ele tem um atalho próprio:
`atalhos\ver-log.bat`.

**O `--build` não é o normal, é a exceção.** Ele reconstrói a imagem inteira —
os 15 a 40 minutos. Só faz sentido quando muda a *lista de dependências*, e isso
acontece raramente. O resto do tempo é `atalhos\subir.bat`.

#### Atualizar pelo site: o botão

Quando o motor fica para trás do que está publicado, o site mostra **"O motor deste
computador está atrás do site"** com o botão **atualizar agora**. Ele faz, pelo
navegador, o que o `atualizar.bat` faz quando só o código mudou: baixa a `main`,
avança a pasta do projeto (só para a frente — nunca mistura com mudança sua),
reinicia o backend e, se o painel mudou, o painel. Em uns 10 a 20 segundos a
página recarrega sozinha, já na versão nova.

**Ele recusa, dizendo por quê, quando a atualização não é só código:**

| O que a versão nova muda | O que o aviso manda |
|---|---|
| `requirements.txt`, algum `package.json`, algum `Dockerfile`, `render-service/`, `remotion/` ou o mapa de fontes | `atualizar.bat` e depois `reconstruir.bat` (15 a 40 min): isso mora *dentro* da imagem, e subir o código novo sem ela quebraria o motor |
| `docker-compose.yml` | `atualizar.bat`: é a configuração dos containers, e só o `docker compose up` a aplica |
| arquivo que você mexeu à mão, commit seu que a `main` não tem, outra branch | resolver pelo GitHub Desktop; o botão não sobrescreve nada |
| vídeo sendo processado | esperar terminar |

**A primeira vez ainda é pelo atalho**: o motor que está rodando precisa já ter o
botão. Rode `atalhos\atualizar.bat` uma vez; daí em diante, é pelo site.

O botão reinicia o container **saindo** e deixando o `restart: unless-stopped` do
`docker-compose.yml` subi-lo de novo — é o `docker compose restart` do atalho, feito
de dentro. Por isso ele só funciona no motor subido pelos atalhos (o
`docker-compose.yml` deste projeto): subido de outro jeito, pode não haver quem o
levante de volta, e aí o aviso manda o atalho.

#### Depois do `git pull`, o que é preciso rodar

**Quase sempre nada, e o motivo não é óbvio.** O `docker-compose.yml` monta a
sua pasta *dentro* do container (`- .:/app` no backend, `- ./dashboard:/app` no
frontend). Não é cópia: é a mesma pasta vista de dois lugares. No instante em
que o `git pull` termina, os arquivos novos já estão lá dentro.

O que varia é se o processo que está rodando **percebe**:

| Processo | Percebe sozinho? | Por quê |
|---|---|---|
| **Vite** (frontend) | **sim**, com polling | vigia os arquivos — mas no Windows precisa de `VITE_USE_POLLING=1`, veja o quadro abaixo |
| **uvicorn** (backend) | **no Windows, não** | roda com `--reload`, e o `--reload` depende dos mesmos eventos que não chegam. Por isso o `atalhos\atualizar.bat` reinicia o backend por conta própria (~3 s) |
| **a imagem** (torch, node_modules) | só com `--build` | pacote instalado mora na imagem, não na pasta montada |

> **O bind mount do Windows não repassa evento de arquivo, e isso custou uma
> aba inteira.** A aba **Projetos** foi ao GitHub, o `git pull` a trouxe para o
> disco, o backend já respondia ao endpoint novo dela (`GET /api/jobs 200 OK`
> no log) — e ela não aparecia na barra lateral. O arquivo estava lá dentro; o
> que faltou foi alguém *avisar* o Vite. O Docker Desktop no Windows monta uma
> pasta do `C:\` dentro de um container Linux atravessando uma camada que não
> traduz as notificações do sistema de arquivos, então o inotify do container
> nunca dispara: o dev server segue servindo o grafo de módulos que leu quando
> subiu, indefinidamente. É por isso que recriar o container "resolvia" — na
> subida ele relê tudo do disco.
>
> Duas correções, uma para cada lado: o `docker-compose.yml` liga
> `VITE_USE_POLLING=1` no frontend (o `vite.config.js` troca os eventos por uma
> varredura a cada 300 ms; é barato porque só olha `dashboard/`), e o
> `atalhos\atualizar.bat` reinicia o backend explicitamente em vez de torcer para o
> `--reload` perceber — no backend a mesma varredura sairia cara, porque o
> repositório inteiro está montado em `/app` e `output/` cresce a cada job.

Daí a tabela:

> **Use o `atalhos\atualizar.bat` em vez de `git pull` na mão.** Ele faz o pull
> **e** reinicia os dois processos. Um `git pull` sozinho põe os arquivos no
> disco e não avisa ninguém — e é assim que se chega numa tela preta sem
> mensagem nenhuma (17-set-2026).

| O que mudou no `pull` | O que rodar |
|---|---|
| só `docs/*.md` | nada |
| `.jsx`, `.css` **editados** | nada — o polling do Vite pega (com `Ctrl+F5` se teimar) |
| arquivos de frontend **acrescentados ou apagados** | `atalhos\atualizar.bat` (reinicia o painel). O polling vigia o conteúdo dos arquivos que o Vite já carregou; o **grafo de módulos** ele monta na subida. Um arquivo novo não entra nesse grafo, e o painel abre **em preto** — sem erro e sem log |
| `.py` | `atalhos\atualizar.bat` já reinicia o backend; à mão, `docker compose restart backend` |
| `vite.config.js` | `docker compose restart frontend` (~3 s) |
| `docker-compose.yml` | `docker compose up -d` (recria o container, sem rebuild) |
| `requirements.txt`, `package.json`, `Dockerfile` | `docker compose up -d --build` |

**`--build` é o caro, e quase nunca é o certo.** Ele reconstrói a imagem — os
15 a 40 minutos da primeira vez. Só faz sentido quando muda a *lista de
dependências*, nunca quando muda só o código.

> **Sobre o `--reload` do backend**, porque a primeira versão disto estava
> errada: não basta acrescentar a flag. O `requirements.txt` fixa
> `uvicorn==0.46.0`, o pacote simples, e sem o `watchfiles` o uvicorn cai num
> reloader por polling (`StatReload`) que **registra em log que os
> `--reload-exclude` não têm efeito** e varre a árvore inteira atrás de `.py` a
> cada ciclo — `output/` incluído, que cresce a cada job. Por isso o
> `watchfiles` está fixado no `requirements.txt`, e por isso ligar isto custou
> **um** `docker compose up --build`.
>
> O que ele **não** resolve é o bind mount do Windows: o `watchfiles` também
> espera eventos do sistema de arquivos, e eles não atravessam. Ele tem um modo
> de polling (`WATCHFILES_FORCE_POLLING=1`), e deliberadamente não está ligado —
> o repositório inteiro está montado em `/app`, então a varredura passaria por
> `output/` a cada ciclo, que é exatamente o problema do `StatReload` de volta
> por outra porta. Em vez disso o `atalhos\atualizar.bat` reinicia o backend quando o
> `pull` traz código: são ~3 s, e não custam CPU o dia inteiro.

---

## Passo 1 — As chaves

> **O caminho mais fácil agora é pelo site** (25-set-2026): **Configurações → Chaves
> de IA**, um bloco por IA gratuita, com o botão que abre a página de criar a chave.
> Colar ali vale igual ao `.env`, sem arquivo nenhum — e a chave colada vence a do
> `.env` (tirá-la pelo botão **remover** devolve a do `.env`). O `.env` continua
> valendo, e este passo continua explicando cada chave; só não é mais o único
> jeito.

### 1a. Groq — esta destrava o painel

> ### Groq com **Q** não é Grok com **K**
>
> São coisas diferentes, de empresas diferentes, e o nome parecido é azar
> nosso:
>
> | | O que é | Usamos? |
> |---|---|---|
> | **Groq** (com Q) | Empresa de **chips** que roda modelos abertos (Llama) muito rápido. Tem camada grátis de verdade, sem cartão. | **Sim.** É o primeiro provedor da cascata. |
> | **Grok** (com K) | O modelo de IA da xAI, do Elon Musk. É pago. | **Não.** Não aparece em lugar nenhum do projeto. |
>
> O projeto inteiro é de ferramentas gratuitas (é a restrição nº 1 do Plano
> Técnico). Nada do Elon Musk entra aqui.

1. Vá a **console.groq.com** e entre com Google ou GitHub.
2. **API Keys → Create API Key**.
3. Copie o valor. Ele **começa com `gsk_`**.

Não pede cartão.

**Por que esta é a que importa:** com ela no `.env`, o painel para de exigir a
chave do Gemini para aceitar um vídeo (`App.jsx:587`,
`geminiOk = !!apiKey || !!localLlm`). Só com a do Groq você já consegue rodar o
pipeline inteiro de ponta a ponta.

### 1b. Gemini (Google) — opcional, mas você vai querer

> ### A chave começa com `AQ.` ou com `AIza` — as duas são válidas
>
> O Google está trocando o formato das chaves do Gemini: as antigas começam com
> `AIza`, e as novas, emitidas pelo AI Studio desde meados de 2026, começam com
> **`AQ.`**. Não há botão para escolher: a conta emite uma ou outra, e a que o
> AI Studio te der é a certa.
>
> O caminho é **aistudio.google.com/apikey** → **"Criar chave de API"** →
> **"Copiar chave"**. O valor que aparece no campo "Chave de API" é a chave,
> comece ele como começar.
>
> **Uma ressalva que importa para este projeto, e ela é boa notícia:** as chaves
> `AQ.` funcionam no endpoint nativo do Gemini
> (`generativelanguage.googleapis.com`) e dão 401 nas rotas
> "compatíveis com OpenAI". Este projeto fala com o Gemini pelo SDK oficial
> (`from google import genai`, `main.py:21`), que é o caminho nativo — a
> ramificação está em `main.py:1499`, onde só provedor **com** `base_url` vai
> ao caminho compatível com OpenAI, e o Gemini é justamente o que tem
> `base_url=None` (`llm_cascade.py:101`). Groq e Cerebras é que usam a rota
> compatível, e as chaves deles não têm esse problema.
>
> Onde isso morde: se alguém apontar `LLM_BASE_URL` para o endpoint
> compatível-com-OpenAI do Google usando uma chave `AQ.`, o 401 é esperado e
> não é bug deste repositório. Use o caminho nativo.

Três estágios do pipeline **só falam Gemini** e degradam sem a chave: a escolha
de layout, o detector de conteúdo em tela e o caminho para vídeo sem fala. A
cascata também manda fonte longa para ele, porque o contexto de 1M token é o
único que aguenta uma live inteira.

> ⚠️ **O alerta do §3 do Plano Técnico continua valendo:** a camada grátis do
> Google usa o conteúdo enviado para treinar os modelos deles fora da
> UE/UK/EEA, e o Brasil está incluído. Para conteúdo seu, costuma ser
> aceitável. Para conteúdo de cliente, não é.

### 1b+. Mais IAs gratuitas, para quando uma delas falhar (opcional)

As duas chaves acima já bastam. As de baixo servem de **reserva**: quando o Groq e
o Gemini falham na mesma chamada (fila cheia, fora do ar, cota do dia — como o
`503 ... high demand` do Google), o programa passa na hora para a próxima que
tiver chave, em vez de esperar. Todas são **gratuitas e sem cartão** (conferido em
24-set-2026; o porquê de cada uma está no ADR-011 de `docs/DECISOES.md`).

**Você já ganhou três sem fazer nada:** a mesma chave do Groq agora também usa o
**Qwen** e o gpt-oss-20b (o Groq dá uma cota separada para cada modelo), e a mesma
do Google usa um segundo modelo Gemini.

Para cada uma que quiser, crie a chave no site e cole a linha no fim do `.env`,
como no passo 2:

| IA | Onde criar a chave | Linha para o `.env` |
|---|---|---|
| **Nemotron** (NVIDIA) | build.nvidia.com → entrar → "Get API Key" | `NVIDIA_API_KEY=...` |
| **Mistral** (pede telefone) | console.mistral.ai/api-keys | `MISTRAL_API_KEY=...` |
| **Ollama Cloud** | ollama.com/settings/keys | `OLLAMA_CLOUD_API_KEY=...` |
| **OpenRouter** (50 por dia) | openrouter.ai/keys | `OPENROUTER_API_KEY=...` |
| **Cloudflare** (duas linhas) | dash.cloudflare.com/profile/api-tokens (permissão "Workers AI") | `CLOUDFLARE_API_TOKEN=...` e `CLOUDFLARE_ACCOUNT_ID=...` |
| **GLM** (Z.ai, servidor na China) | z.ai/manage-apikey/apikey-list | `ZAI_API_KEY=...` |

Depois de colar, rode `atalhos\atualizar.bat` (ou `subir.bat`) para o servidor
ler o `.env` de novo. O log do próximo vídeo lista, na linha `Analyzing with a
cascata`, todas as IAs que entraram.

> ⚠️ **Várias delas usam o conteúdo para treino** — o log do job diz quais (Gemini,
> NVIDIA, Mistral, OpenRouter e Z.ai). Na Mistral dá para desligar em Settings →
> Privacy. Para vídeo seu, costuma ser aceitável; para vídeo de cliente, não.
>
> O **Cerebras** não entra nesta lista: deixou de ser gratuito em julho de 2026.

### 1c. Uma regra sobre as chaves

**Chave de API é senha.** Não cole em chat, em issue, em print ou em commit —
inclusive porque robôs varrem esses lugares. Se uma chave já saiu do seu
computador, **revogue e crie outra**: no Groq é `console.groq.com` → API Keys →
o lixo ao lado da chave → Create API Key. No Google é
`aistudio.google.com/apikey` → excluir → criar. Leva 30 segundos e não quebra
nada, porque a chave nova entra no mesmo lugar do `.env`.

---

## Passo 2 — O arquivo `.env`

**Este é o mecanismo, e ele não é óbvio:** o `docker-compose.yml` não declara
`environment:` nem `env_file:` para o backend. A configuração chega porque a
pasta inteira do projeto é montada dentro do container em `/app` (a linha
`- .:/app`) e o `load_dotenv()` lê `/app/.env`.

**Ou seja: o arquivo `.env` na raiz do projeto é o painel de controle.** É lá
que as chaves moram, e é o único lugar.

No **Prompt de Comando**, rode uma linha de cada vez (com o projeto em
`C:\cortes`, como no passo 0):

```bat
cd /d C:\cortes
copy .env.example .env
notepad .env
```

> ### Duas formas de criar o `.env` no lugar errado
>
> **Pelo Explorer** (botão direito → Novo → Documento de Texto): o Windows
> esconde a extensão e você fica com `.env.txt`, que o programa não lê e você
> não vê no nome.
>
> **Rodando `notepad .env` fora da pasta do projeto.** Esta é a pior das duas,
> porque nada dá erro: o Notepad simplesmente abre um arquivo novo e vazio, e
> ao salvar cria o `.env` na pasta em que o Prompt de Comando estava — muitas
> vezes `C:\Windows\system32`, que é a pasta de sistema do Windows. O arquivo
> fica perfeito e no lugar errado, e o container nunca vai lê-lo.
>
> As duas se evitam com a mesma disciplina: **`cd /d C:\cortes` primeiro**, e
> `copy .env.example .env` antes do `notepad` — assim o Notepad abre um arquivo
> que já existe, com o conteúdo do exemplo dentro. Se ele abrir **vazio**, você
> está na pasta errada: feche sem salvar e volte ao `cd`.

O Notepad abre um arquivo com muito comentário. **Não precisa mexer em nada do
que já está lá.** Vá até o **fim do arquivo**, dê Enter, e cole estas três
linhas:

```
GROQ_API_KEY=cole_a_sua_do_groq_aqui
GEMINI_API_KEY=cole_a_sua_do_gemini_aqui
MIN_SOURCE_SECONDS=20
```

Salve (Ctrl+S) e feche.

**Só uma coisa quebra de verdade: o `#` no começo da linha.** O `#` é
comentário, e a linha vira decoração — é por isso que colar no fim do arquivo
é mais seguro do que caçar a linha comentada lá no meio.

O resto o parser tolera. Medido com o `python-dotenv==1.2.2` que o
`requirements.txt` fixa, que é o mesmo que o `load_dotenv()` do `app.py` usa:

| O que você escreveu | Vale? |
|---|---|
| `GROQ_API_KEY=gsk_123` | sim |
| `GROQ_API_KEY= gsk_123` (espaço depois do `=`) | **sim** |
| `GROQ_API_KEY = gsk_123` (espaço dos dois lados) | **sim** |
| `GROQ_API_KEY=gsk_123   ` (espaço no fim) | sim, é aparado |
| `GROQ_API_KEY="gsk_123"` (com aspas) | sim, as aspas saem |
| `#GROQ_API_KEY=gsk_123` | **não** — é a única que falha |

Colar sem espaço continua sendo o hábito melhor, porque nem todo programa que
lê `.env` é tão tolerante quanto este. Mas se você já colou com espaço, **não
precisa voltar para arrumar**: aqui funciona.

**Por que `MIN_SOURCE_SECONDS=20`:** o padrão é 45, e o código rejeita qualquer
fonte mais curta que isso **antes de começar** (`app.py:61`). É a armadilha
número um de quem testa com um vídeo curto. Depois do primeiro teste você pode
apagar essa linha.

Se você só tem a chave do Groq, ponha só ela. A linha do Gemini pode ficar de
fora até você pegar a chave certa.

---

## Passo 3 — Subir

No mesmo Prompt de Comando. O `cd` está repetido de propósito: `docker compose`
procura o `docker-compose.yml` na pasta em que você está, e de outra pasta ele
não acha nada.

```bat
cd /d C:\cortes
docker compose up -d --build
```

(`docker compose`, com espaço e sem hífen. O `docker-compose` com hífen é a v1,
antiga.)

A primeira vez leva de 15 a 40 minutos: a imagem instala torch, torchvision,
ultralytics, mediapipe e faster-whisper. **As seguintes sobem em segundos.**

O `-d` é o que faz o terminal voltar quando termina, em vez de ficar anexado ao
log para sempre. A construção continua aparecendo na tela — ela demora, convém
ver. Para parar tudo depois: `atalhos\parar.bat`, ou `docker compose down`.

Sobem três serviços:

| Serviço | Porta | O quê |
|---|---|---|
| backend | **8000** | FastAPI + fila de jobs |
| frontend | **5175** | o painel |
| renderer | 3100 | serviço de render em Node (Remotion) |

### Com GPU NVIDIA

Pelos atalhos, **não há passo nenhum**: `atalhos\reconstruir.bat` constrói a
imagem com as libs de CUDA e `atalhos\subir.bat` reserva a placa, os dois
sozinhos quando o `nvidia-smi` do Windows responde.

Por baixo, continuam sendo **dois** passos — e faltar o segundo era a armadilha:
instalar as libs de CUDA na imagem não faz o container enxergar a placa. À mão:

```bat
cd /d C:\Users\User\Documents\GitHub\Automated-Multi-Source-Short-Form-Video-Processing-and-Publishing-System
docker compose -f docker-compose.yml -f docker-compose.gpu.yml build backend
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d
```

O `docker-compose.gpu.yml` é uma **sobreposição**: ele passa `GPU=1` ao build,
reserva a GPU para o container e liga `WHISPER_MODEL=large-v3-turbo` +
`WHISPER_DEVICE=cuda`. **Todo comando `docker compose` à mão precisa dele**, ou o
`up` recria o backend sem a placa.
Ficou em arquivo separado de propósito — a reserva de dispositivo é exigência,
não preferência, e numa máquina sem placa o `up` falharia em vez de cair para
CPU.

No Windows basta o driver NVIDIA normal (ele traz suporte a WSL 2 desde 2021).
**Não se instala driver dentro do WSL.**

**Confirme que a placa chegou**, porque a falha aqui é silenciosa:

```bat
docker compose exec backend python diagnostico.py
```

A linha `placa p/ o whisper` responde. `sim` é GPU de verdade; `nao` significa
que ela não chegou ao container — e aí o `WHISPER_DEVICE=cuda` cai para CPU
sozinho, sem erro nenhum. Funciona, só que lento, que é o pior modo de falhar.

**A pergunta é feita ao `ctranslate2`, e não ao `torch`** — é o ctranslate2 que
o faster-whisper usa de fato. Não é preciosismo: os dois são bibliotecas
diferentes com exigências diferentes de CUDA/cuDNN, e o caso em que o torch
enxerga a placa e o ctranslate2 não é conhecido. `torch.cuda.is_available()`
respondendo `True` com a transcrição rodando em CPU é exatamente a falha
silenciosa disfarçada de conferência feita.

**Subiu quando o `-d` devolver o terminal e os três aparecerem de pé:**

```bat
docker compose ps
```

```
NAME               STATUS
virtu-clips-backend     Up 20 seconds (healthy)
virtu-clips-frontend    Up 19 seconds
virtu-clips-renderer    Up 19 seconds
```

O log do frontend anuncia `Local: http://localhost:5173/`. Esse `5173` é a
porta **dentro** do container; na sua máquina o painel atende em **5175** (o
`docker-compose.yml` mapeia `"5175:5173"`). Não é erro — só não adianta digitar
o que está escrito no log.

**No log, `GET /health/ready ... 200 OK` a cada poucos segundos, sem parar, é o
normal.** É o `HEALTHCHECK` do Dockerfile perguntando ao backend se ele
continua vivo, e `200` é a resposta certa. Linhas idênticas rolando para sempre
têm a cara exata de um loop travado; aqui são a aparência de um sistema
saudável. (`atalhos\ver-log.bat` é o atalho para ver isso quando você quiser.)

**Fechar a janela não para nada** — e nunca parou, mesmo antes do `-d`: os três
serviços têm `restart: unless-stopped` no compose, então o Docker os religa. O
único jeito de encerrar de verdade é `atalhos\parar.bat` (`docker compose down`).

---

## Passo 4 — Conferir que as chaves chegaram (pelo navegador)

**Sem comando nenhum.** Abra estes dois endereços no Chrome ou no Edge:

| Endereço | O que deve aparecer |
|---|---|
| http://localhost:8000/health | `{"status":"ok"}` |
| http://localhost:8000/api/config | um JSON com `"billingEnabled":false` |

No `/api/config`, procure o campo **`localLlm`**. Com a chave do Groq no `.env`,
ele vem parecido com isto:

```json
"localLlm": { "provider": "cascade", "model": "openai/gpt-oss-120b", ... }
```

**Se vier `"localLlm": null`, a chave não chegou ao container.** Pelo site
(**Configurações → Chaves de IA**) isso não acontece: o bloco diz na hora se a chave
foi guardada e se a IA a aceitou. Pelo `.env`, quase sempre é uma destas três:

1. o arquivo virou `.env.txt` (veja o passo 2);
2. tem `#` no começo da linha — **espaço em volta do `=` não atrapalha**, isso
   foi medido com o `python-dotenv` que o projeto usa (a tabela está no passo 2);
3. o `docker compose` subiu de outra pasta.

Depois de corrigir o `.env`, é preciso **reiniciar** para ele ser lido de novo:
`atalhos\parar.bat` e depois `atalhos\subir.bat` (essa segunda vez é rápida, não reconstrói).

E o painel abre em **http://localhost:5175**.

---

## Passo 5 — O primeiro vídeo

**Use um arquivo do seu computador, não um link do YouTube.** Duas razões: o §8
do Plano Técnico registra que baixar do YouTube com `yt-dlp` fere os Termos de
Serviço deles, e um upload tira a rede da equação no primeiro teste — se falhar,
você sabe que o problema é o pipeline, não o download.

> **O que o campo de link aceita, desde 13-set-2026** (Fase 1, blocos 1.1 e 1.2):
>
> | Cola isto | Acontece |
> |---|---|
> | vídeo do YouTube | baixa (o log diz `🔌 Fonte: YouTube`) |
> | VOD da Twitch (`/videos/<número>`) | baixa, avisando que VOD expira em 7 a 60 dias |
> | clip da Twitch (`/clip/...` ou `clips.twitch.tv/...`) | baixa |
> | link do Google Drive (`/file/d/...`) | baixa; privado precisa de `GDRIVE_COOKIES` |
> | link direto de um `.mp4` | baixa do IP da sua máquina, sem proxy |
> | **canal da Twitch ao vivo** (`twitch.tv/<canal>`) | **grava 15 min e corta esse pedaço** |
> | lista de vídeos do canal (`twitch.tv/<canal>/videos`) | recusa na hora: é listagem, não vídeo |
>
> **A live é gravada em blocos, e isso é de propósito.** Não dá para baixar o
> que ainda não aconteceu: gravar uma live de 4h inteira seria um job de 4
> horas, que ocuparia a fila a tarde toda e não sobreviveria a um `git pull`
> com rebuild no meio. Então cada job grava um pedaço de 15 minutos
> (`TWITCH_LIVE_BLOCK_MINUTES` no `.env` muda isso, até 2h) e corta esse
> pedaço. Para cobrir mais, é enviar de novo — a automação disso é a Fase 4.
>
> Enquanto grava, a barra fica em "recebendo o vídeo" pelos 15 minutos. É
> esperado, e o log diz: `🔴 Gravando 15 min da transmissão ao vivo`.
>
> VOD de sub-only precisa de conta inscrita: `TWITCH_COOKIES` no `.env`, no
> mesmo formato do `YOUTUBE_COOKIES`. Clip e VOD público não precisam de nada.

Pegue algo com **2 a 5 minutos de alguém falando** — podcast, aula, uma live
sua. Fala é o que o detector lê; vídeo sem fala cai no caminho por frames, que
exige Gemini.

No painel em `localhost:5175`: escolha o arquivo, confirme que tem direitos
sobre ele, e envie. Acompanhe o log na tela.

O que deve acontecer, na ordem:

```
01 ingest      →  o arquivo é recebido
02 probe       →  resolução e cenas
03 transcribe  →  baixa o modelo whisper na 1ª vez (alguns minutos), transcreve
04 detect      →  a cascata de LLM pontua janelas e detalha as melhores
05/06 render   →  corta, reenquadra em 9:16, queima legenda
```

Os cortes saem na pasta `output\<job-id>\` do projeto. Cada um vem com
`_metadata.json`, título e descrição gerados.

### Onde os projetos ficam (e por que o Docker mostra tão pouco)

**No seu disco, na pasta do projeto — nunca dentro do Docker.** O
`docker-compose.yml` monta a pasta do repositório dentro do container, então o
programa roda no Docker mas escreve direto aqui:

```
C:\Users\User\Documents\GitHub\Automated-Multi-Source-Short-Form-Video-Processing-and-Publishing-System\output\<job-id>\
```

Apagar o container, reconstruir a imagem ou desinstalar o Docker não leva os
cortes junto. O `416MB / 15.21GB` que o Docker Desktop mostra é **memória**
(RAM) do container naquele instante, não espaço em disco — e ela sobe enquanto
um vídeo processa (o modelo de transcrição e os quadros ficam na memória) e
desce depois. O `Disk: ... GB used` do rodapé do Docker Desktop também não são
vídeos: são as imagens do programa (Python, torch com CUDA, ffmpeg).

**Com placa NVIDIA, abrir o painel já sobe o modelo de transcrição** (desde
24-set-2026). Ele fica carregado na placa enquanto o painel estiver aberto — é
o que tira uns 15 a 25 s de cada vídeo — e sai sozinho 10 minutos depois que
você fecha a aba (`ASR_RESIDENTE_OCIOSO_MIN` no `.env` muda isso). Nesse tempo
a memória do container e a da placa ficam mais altas mesmo sem vídeo nenhum
processando: é o modelo esperando, não vazamento. Não ocupa disco.

`atalhos\abrir-pasta-dos-cortes.bat` abre essa pasta no Explorer.

Na pasta de cada projeto há mais de uma versão de cada corte: `..._clip_1.mp4`
é o reenquadrado limpo, `hooked_..._clip_1.mp4` tem o gancho e
`subtitled_...` tem a legenda por cima — o painel mostra e baixa a mais
completa. O vídeo original baixado também fica ali, porque o editor de cortes
recorta dele de novo.

**Nada é apagado sozinho desde 22-set-2026.** Até então uma limpeza automática
apagava o projeto 24 horas depois, e outra apagava os mais antigos quando a
pasta passava de 25 GB. Agora quem apaga é você, pelo ícone de lixeira na aba
**Projetos** — que leva a pasta inteira, o vídeo enviado daquele projeto e o
registro dele no banco (menos o de um corte já publicado, que é o histórico de
métricas). Se algum arquivo estiver aberto em outro programa (um player, a
pasta aberta no Explorer, o antivírus), o painel diz qual e pede para fechar e
apagar de novo, em vez de dizer "apagado" com o vídeo ainda no disco.

Quem quiser a limpeza automática de volta põe no `.env`:

```
JOB_RETENTION_SECONDS=86400   # apaga projeto com mais de 24 h
OUTPUT_MAX_GB=25              # apaga os mais antigos acima de 25 GB
```

---

## Passo 6 — Ler o relatório de custo

É o que fecha o critério de saída da Fase 0, e o que a Fase 1 precisa. No fim
do log do job, na janela do Prompt de Comando:

```
📊 Custo deste job:
   01_ingest                 0.8s
   02_probe                  6.2s
   03_transcribe          1310.0s
   04_detect                18.1s  1 chamada(s)  31200 tokens  [groq]
   05_06_render            960.0s (ocupado 2700s em 9x)
   └ 05_corte               50.0s
   └ 06_legenda             77.0s
   └ 06_reenquadra         173.0s
   TOTAL                  2295.1s  1 chamada(s)  31200 tokens
   12.4 min de fala → 2516 tokens/min falado
```

As linhas com `└` são os passes **dentro** do render, e não somam com ele: a
cadeia de um corte é corte → reenquadramento → [marca d'água] → [gancho] →
legenda, e cada seta é um encode inteiro do clipe.

O `(ocupado ... em 9x)` aparece quando um estágio rodou em paralelo: o primeiro
número é o tempo que **você esperou**, o segundo é o trabalho gasto somando os
`CLIP_WORKERS`. Até 16-set-2026 só existia o segundo, apresentado como se fosse
o primeiro — o render vinha multiplicado por 3 e o relatório acusava a
transcrição no lugar dele.

Também em `output\<job-id>\<nome>.timings.json`, e no `/api/status/<job-id>`,
campo `timings`.

**O número que importa é o último.** `tokens/min falado` é o que permite
calcular, por medição e não por estimativa, quanto custaria uma live de 4 h — e
é o insumo para calibrar o pré-filtro heurístico na Fase 1. O ADR-004 estimou
~75.000 tokens para uma live de 4 h; este número diz se a estimativa estava
certa.

### Se o YouTube recusar o download

**Colar o link e pronto é o caminho normal — cookies não são pré-requisito.**
O download sai anonimamente pelo cliente `tv` do yt-dlp, que é o único que o
YouTube ainda serve sem conta e sem token. No log isso aparece assim:

```
🔓 Sem cookies (YOUTUBE_COOKIES nao esta no .env e nao ha jar na pasta):
   usando os clientes anonimos do yt-dlp (tv, default).
```

Se mesmo assim o job morrer com:

```
ERROR: Sign in to confirm you're not a bot.
```

então uma de duas coisas aconteceu, e **elas têm consertos diferentes** — não
adivinhe qual, meça:

```
atalhos\testar-youtube.bat https://youtu.be/xxxxxxxx
```

Ele tenta um cliente por vez e imprime uma tabela. Leia assim:

- **Algum candidato passou** → é a lista de clientes que envelheceu. O próprio
  relatório imprime a linha a colar no `.env` (por exemplo `YT_CLIENTS_ANON=ios`).
  Cole, rode `atalhos\atualizar.bat` e mande o vídeo de novo. Não precisa
  reconstruir a imagem.
- **Nenhum passou, e todos no anti-bot** → é o IP desta casa, não a lista.
  Trocar de cliente não resolve. As saídas são esperar algumas horas, sair por
  outra rede, ou dar os cookies de uma conta — que é o que vem abaixo.

> Por que isso muda sozinho: quem decide qual cliente é servido é o YouTube, e
> a resposta troca sem aviso. Em 6-set-2026 a lista padrão devolvia 1080p sem
> cookies; em 22-set-2026 a mesma lista respondia "sign in to confirm you're
> not a bot", com o mesmo código, na mesma casa. Por isso a lista é variável de
> ambiente e existe um comando que a mede.

#### Dar cookies de uma conta (só se o passo acima disser que é o IP)

**São três passos, e o arquivo vai na pasta do projeto** — não
dentro do `.env`. A variável `YOUTUBE_COOKIES` continua valendo e vence quando
existe, mas ela guarda o *conteúdo inteiro* do arquivo, dezenas de linhas: é o
mecanismo de um deploy em nuvem, onde segredo se entrega por ambiente. Aqui o
repositório está montado dentro do container, então o arquivo basta.

1. No Chrome/Edge, instale uma extensão de exportar cookies no formato
   **Netscape** (procure por "cookies.txt").
2. Abra **youtube.com logado**, clique na extensão e exporte. O arquivo sai
   como `www.youtube.com_cookies.txt`.
3. Salve esse arquivo na **raiz do projeto**, ao lado do `docker-compose.yml`.
   Não precisa renomear: o adapter do YouTube aceita esse nome e também
   `cookies.txt`.

Não precisa reiniciar nada — o `main.py` é um processo novo a cada job e lê o
arquivo na hora. Mande o vídeo de novo e o log passa a dizer
`🍪 ... achei www.youtube.com_cookies.txt na pasta do projeto`.

> **O arquivo é credencial viva.** Quem o tiver entra na sua conta sem senha e
> sem 2FA. Ele está no `.gitignore` (desde 22-set-2026), então não sobe num
> `git push` — mas não o mande por e-mail, chat nem o cole num issue. Para
> revogar, basta sair da conta do YouTube naquele navegador: os cookies
> exportados morrem junto.

Se voltar a falhar depois de semanas, é a sessão que expirou: exporte de novo
por cima.

---

### Se estiver lento

```bat
docker compose exec backend python diagnostico.py
```

Ele junta a medição com o ambiente e conclui só quando tem as duas metades. "A
transcrição é 70% do tempo" não é defeito nenhum num vídeo muito falado; "o
whisper está em CPU" é apenas verdade numa máquina sem placa. Juntas, viram o
próximo passo.

Dois padrões vêm de fábrica e nenhum dos dois reclama:

| Variável | Nasce | Numa máquina com placa |
|---|---|---|
| `WHISPER_DEVICE` | `cpu` | `cuda` (+ `WHISPER_COMPUTE=float16`) |
| `FFMPEG_ENCODER` | `x264` | `auto` (usa h264_nvenc, cai para x264 sozinho) |

O segundo pesa mais do que parece: **não é um encode por corte**, são 3 a 5 do
mesmo clipe, e os dois primeiros a `-crf 18`.

Rode o diagnóstico **dentro do container** (`docker compose exec`). Fora dele as
sondagens não alcançam a placa nem o ffmpeg da imagem, e a resposta que ele dá é
"não deu para saber" — que ele nunca apresenta como "não".

---

## Passo 7 — O banco (não é mais opcional)

Desde a Fase 3 o pipeline **escreve** no banco: cada job deixa uma linha em
`sources`, uma em `jobs` e uma por corte em `clips` — e é a linha de `clips` que
permite publicar depois. Sem banco o pipeline continua funcionando (ele falha
aberto de propósito), mas a aba **Publicação** fica sem nada para mostrar.

Com o stack no ar, abra **outro** Prompt de Comando (o primeiro está ocupado
mostrando o log):

```bat
cd /d C:\cortes
docker compose exec backend alembic upgrade head
docker compose exec backend python db_seed.py --no-ddl
```

Cria `data\cortes.db` com as nove tabelas, o tenant fixo e o template padrão.

---

## Passo 8 — Publicar

Abra a **Agenda** no painel (ou a aba **Agenda** de um canal).

### O caminho que já funciona sem configurar nada

**Pacote do dia.** Um botão, um ZIP: os cortes do dia mais um `.txt` por corte
com título, descrição e hashtags — sem rótulo e sem cabeçalho, para selecionar
tudo e colar. É o driver `manual`, e ele é o padrão de propósito: automatiza o
trabalho todo menos abrir o app e apertar publicar.

**Escolha a plataforma antes de baixar** (YouTube, TikTok ou Instagram, acima
do botão): a legenda de cada corte é escrita para ela. No Instagram, com no
máximo 5 hashtags — é o limite do app desde dez-2025, e ele ignora as que
passam.

Dentro do ZIP há um `LEIA-ME.txt` com a ordem sugerida, que é a ordem em que a
detecção já entregou — do melhor para o pior.

Depois de postar no app, marque **"já publiquei"** na fila e **cole o link do
post** (o "copiar link" do app serve, inclusive o link curto do TikTok). É com o
link que o programa mede as visualizações do que foi postado à mão.

**Publicar no canal**: escolha o canal inteiro como destino e cada corte vira um
galho por conta (YouTube, TikTok, Instagram), cada um com o texto da plataforma
dele — e, ao agendar, com horário próprio.

### Para o YouTube subir sozinho (pelo site, sem terminal)

Duas partes, as duas uma vez só.

**1. O cadastro do aplicativo** (Configurações → **aplicativos**). O site tem o
passo a passo com os links; em resumo, no <https://console.cloud.google.com>:

1. criar um projeto;
2. ativar a **YouTube Data API v3** (e a **YouTube Analytics API**, para medir);
3. configurar a tela de consentimento como **Externo** e colocá-la **"Em
   produção"** — em "Teste" a conexão expira a cada 7 dias;
4. em *Clientes*, criar um cliente OAuth do tipo **App para computador** (não
   "Aplicativo da Web");
5. colar o **ID do cliente** e a **chave secreta** no site (ou o JSON baixado,
   inteiro, no primeiro campo). O programa confere com o Google antes de guardar.

**2. Conectar cada conta.** Na visão geral do canal (ou em Configurações →
contas), a conta do YouTube ganha dois botões:

- **conectar para publicar** — o programa sobe os cortes sozinho. Não lê nem
  apaga nada;
- **conectar para medir** — o programa lê visualizações, retenção, curtidas,
  comentários e compartilhamentos. Não publica.

O botão abre a tela do Google numa aba nova. Na hora, o Google avisa que o app
"não foi verificado": para uso próprio, clique em **Avançado → Acessar**. Depois
de autorizar, o Google devolve você **para este computador** (`localhost`), e a
aba diz "Conectado"; a tela do site percebe sozinha. **Abra o painel neste
computador** para conectar: o Google só devolve para `localhost`, e o painel
aberto de outro aparelho da rede não conecta.

O terminal continua valendo para quem prefere (`python youtube_oauth.py`, e
`--leitura` para medir), e as variáveis do `.env` também.

**São 100 envios por dia**, numa cota só de envio (desde jun-2026; eram 6 pela
regra antiga). O que passar disso **cai na fila manual sozinho** — não vira
erro. A cota é do projeto no Google Cloud (os canais conectados pelo mesmo
cadastro dividem as 100) e zera à meia-noite no horário do Pacífico.

**Até o Google aprovar a auditoria do seu projeto, o vídeo enviado pela API sobe
privado.** Você o deixa público no YouTube Studio, ou posta pelo pacote do dia.

### Para o TikTok subir sozinho (serve para testar, até a auditoria)

**Leia isto antes, porque é do TikTok e não do programa:** até o TikTok aprovar
a auditoria do seu app, o que sobe pela API **sai só para você** (privado), **a
conta precisa estar privada no app na hora do post**, e no máximo 5 contas por
dia postam pelo seu app. Serve para conferir que o caminho funciona; para
postar público, o caminho continua sendo o pacote do dia.

**1. O cadastro do app** (Configurações → **aplicativos**, cartão do TikTok),
no <https://developers.tiktok.com/apps/>:

1. criar um app;
2. em *Products*, adicionar o **Login Kit**, o **Content Posting API** (para
   publicar; nele, ligar o **Direct Post**) e a **Display API** (para medir);
3. no Login Kit, plataforma **Desktop**, cadastrar os dois endereços de volta:
   `http://localhost:*/` e `http://127.0.0.1:*/` (o `*` vale qualquer porta —
   cobre o site, o painel do Docker e o ajudante);
4. conferir em *Scopes* que estão o `user.info.basic`, o `video.publish`
   (publicar) e o `video.list` (medir);
5. para não esperar a revisão do app: criar um **Sandbox** e pôr a sua conta do
   TikTok em *Target users*;
6. colar o **client key** e o **client secret** (os do Sandbox, se for o caso)
   no site.

**2. Conectar a conta.** Na visão geral do canal, a conta do TikTok ganha
**conectar para publicar** e **conectar para medir** — duas autorizações, como
no YouTube: a que posta não lê, a que lê não posta. O botão abre a tela do
TikTok; depois de autorizar, ela devolve você **para este computador**, e a tela
do site percebe sozinha. Medir só alcança vídeo **público**: o post privado de
antes da auditoria não tem número do lado do TikTok.

**O primeiro post de verdade** (é o que o CI não consegue provar): deixe a conta
privada no app do TikTok, publique um corte nela pela fila e confira no app que
o vídeo apareceu, só para você, com a legenda certa. Se o TikTok recusar, a
linha da fila diz o motivo em português — "a conta precisa estar PRIVADA no
app", "o seu app já teve 5 contas postando hoje" — e o corte não se perde.

Quando o app passar na auditoria, ponha `TIKTOK_APP_AUDITADO=1` no `.env`: aí o
programa passa a pedir "público" quando você pedir e o TikTok oferecer.

### E o Instagram

Nesta versão, o Instagram é **pelo pacote do dia**: escolha "Instagram" acima do
botão do pacote, poste no app e cole o link em **"já publiquei"** — é com o link
que o programa acompanha o post. **Medir** o Instagram é por um token colado na
conta (o Passo 12 tem o passo a passo). Publicar sozinho no Instagram ficou para depois
de propósito: a API oficial busca o vídeo num endereço público da internet, que
um programa no seu computador não tem, e conta profissional do Instagram não
pode ser privada, então não haveria post de teste. O porquê inteiro está no
`docs/PLANO-DA-PLATAFORMA.md` (7.3d).

### Na primeira vez, publique privado

O padrão já é `private`. Publique um corte, confira no YouTube Studio que o
título, a descrição e o vídeo estão certos, e só então mude. **Este é o primeiro
caminho do projeto que sai da sua máquina**: um erro no resto custa um job
refeito, um erro aqui é um vídeo no seu canal.

Se você pedir `public` e o vídeo subir como `private`, o painel diz isso na
linha do resultado — costuma ser o app OAuth que ainda não passou pela
verificação do Google, e não um erro do projeto.

---

## Passo 9 — Definir o dono (e só então pensar em expor)

Abra o painel. Se ninguém tem senha ainda, a primeira tela pede **um e-mail e uma
senha** — é o dono da instalação.

**Isso não cria uma conta nova.** Dá senha e e-mail de verdade ao usuário que o banco
já tinha e que já é dono de tudo: os projetos, os templates, as contas de publicação.
Nada muda de lugar; você só passa a conseguir entrar.

A partir daí o painel pede login, e cada conta só enxerga o que é dela — projetos,
arquivos, clipes e fila.

### Antes de abrir para a internet

Até esta fase o aviso era simples: **não exponha**. Não havia autenticação nenhuma.
Agora tem condição, e ela é uma só: **defina o dono antes.** Enquanto ninguém tem
senha, qualquer um que alcance a porta 8000 processa, apaga e baixa os seus vídeos.

Três coisas continuam valendo mesmo com o dono definido, e nenhuma é pequena:

- **Não há HTTPS aqui.** A senha e o token viajam como a conexão os carregar. Expor
  significa pôr um proxy com TLS na frente (Caddy, nginx, Cloudflare Tunnel), não
  abrir a porta no roteador.
- **`/thumbnails/` ainda é público.** As sessões de thumbnail não têm carimbo de dono.
- **Não há recuperação de senha nem 2FA.** Perder a senha do dono significa mexer no
  banco à mão. É ferramenta pessoal; o preço é esse.

### Uma segunda conta

Pela API, logado como dono:

```bat
curl -X POST http://localhost:8000/api/usuarios ^
  -H "Authorization: Bearer SEU_TOKEN" ^
  -H "Content-Type: application/json" ^
  -d "{\"email\":\"outra@exemplo.com\",\"senha\":\"uma-senha-boa\"}"
```

Ela nasce num espaço próprio e não vê nada do seu. Para alguém que deva ver os **seus**
projetos, mande `"tenant": "mesmo"`.

---

## Passo 10 — Deixar publicar sozinho

Na **Agenda** (ou no botão **publicar** da tela do projeto), o botão **agendar** espalha os cortes do projeto pelas próximas
janelas em vez de publicar na hora. O padrão: **3 por dia**, às 11h, 15h e 19h, com
pelo menos 3 h entre um e outro e **±25 minutos de variação**.

A variação não é enfeite nem configuração opcional: publicar 12:00:00 todo dia é um
dos sinais que a detecção de automação cruza. Pedir zero não desliga — cai num piso de
5 minutos (ADR-007).

Os números estão no `.env` (`SCHEDULE_PER_DAY`, `SCHEDULE_WINDOWS`,
`SCHEDULE_MIN_GAP_MINUTES`) porque **são chutes informados, não verdade**: descobrir o
horário certo exige retenção medida, e isso é a Fase 5.

O teto duro é outro e não é escolha nossa: a cota de envios do YouTube (**100 por
dia**). O agendador nunca o ultrapassa.

**As horas são as do seu relógio**, no Docker também (consertado na 7.5): o
painel manda o fuso do navegador ao programa a cada vez que abre, e as janelas
valem nele — antes, no Docker, 11h, 15h e 19h viravam 8h, 12h e 16h em
Brasília, porque o container roda em UTC. **Se você pôs
`SCHEDULE_WINDOWS=14,18,22` no `.env` por causa do aviso antigo, tire a linha**:
agora ela postaria às 14h, 18h e 22h.

**Cada canal pode ter as próprias janelas**: no canal, **Ajustes → agenda do
canal** (as horas e quantos posts por dia). Os números do `.env` ficam como o
padrão de quem não escolheu.

**A agenda é por conta, e o atrasado tem trava.** Um horário novo respeita os
posts que a conta já tem. E se o computador estiver desligado na hora marcada,
quando ele voltar sai **um** post por conta (se já faz 3 h desde o último) e os
outros vão para as janelas seguintes — nunca vários juntos.

---

## Passo 11 — Descobrir por que está devagar

Na aba **Publicação**, o cartão **onde vai o tempo**. Ele lê as medições que as suas
execuções já deixaram — não precisa rodar nada de novo.

O número grande é o **fator**: quantos minutos de processamento cada minuto de vídeo
custou. Um vídeo de 10 minutos que leva 40 dá `4,0×`. É o único número que dá para
comparar entre execuções, porque não depende de quão longo era o vídeo.

Abaixo dele, uma barra por estágio, **na ordem em que acontecem** — ler nessa ordem é
o que deixa ver onde ele engasga.

As observações apontam para coisas que dá para conferir, não para palpites. A mais
provável, se a transcrição dominar:

> **Sem GPU, a transcrição roda em CPU.** Desde 22-set-2026 o log do job diz qual
> whisper rodou (`🎙️ [ASR] whisper small em CPU ...`), porque antes isso não
> aparecia em lugar nenhum. Numa máquina com placa, `atalhos\subir.bat` a devolve —
> e `atalhos\diagnostico.bat` diz, se não devolver, onde a corrente arrebentou.

Se o tempo estiver **fora de estágio nenhum**, o relatório diz isso também — aí é fila,
subida do subprocesso, ou um pedaço que ninguém instrumentou, e não o pipeline.

---

## Passo 12 — Análises: medir o que foi postado

A aba **Análises** de cada canal (Geral e uma por plataforma), a página
**Análises** do menu (todos os canais lado a lado) e os **números do dia** no
Início se enchem sozinhos: o programa lê as plataformas a cada 6 horas. Para
isso, cada conta precisa estar **conectada para medir** — é outra autorização,
separada da de publicar:

- **YouTube**: o botão **conectar para medir** da conta (visualizações,
  retenção, curtidas, comentários e compartilhamentos). O terminal continua
  valendo (`python youtube_oauth.py --leitura`).
- **TikTok**: o botão **conectar para medir** (visualizações, curtidas,
  comentários e compartilhamentos; o TikTok não dá retenção). O app precisa ter
  a **Display API** e o escopo `video.list` (Passo 8).
- **Instagram**: **colar o token**. A Meta só devolve o login para endereço
  HTTPS, e o programa atende em `localhost` — então, no Instagram, conectar para
  medir é colar o token que o painel do app da Meta gera. O cartão da conta tem
  o passo a passo; em resumo:
  1. a conta do Instagram precisa ser **profissional** (criador de conteúdo ou
     empresa), no próprio app;
  2. em <https://developers.facebook.com/apps/>, criar um app com o caso de uso
     de gerenciar mensagens e conteúdo no Instagram;
  3. em **Instagram → configuração da API com login do Instagram**, deixar
     marcadas `instagram_business_basic` e `instagram_business_manage_insights`;
  4. enquanto o app estiver em desenvolvimento, a conta entra como
     **testadora** (Funções do app → convidar; aceitar no Instagram, em
     Configurações → Apps e sites);
  5. em **gerar tokens de acesso**, adicionar a conta, **gerar token**, copiar e
     colar na conta, no site.

  O programa confere com o Instagram **de quem é o token** antes de guardar: de
  outra conta, ele recusa e diz qual é. O token dura 60 dias e o programa o
  renova sozinho uma vez por semana, enquanto o computador ligar; se o
  computador ficar dois meses desligado, a conta diz "token vencido" e pede um
  novo.

**Para não esperar 6 horas**, o botão **medir agora** das Análises pede uma
coleta na hora e diz quantos cortes foram medidos.

### O que as telas dizem, e o que elas não dizem

- **Um traço (—) é "não medido", nunca zero.** Retenção no TikTok é sempre um
  traço: o TikTok não dá.
- **"Visualizações ganhas por dia"** soma o que cada corte ganhou naquele dia.
  Um corte antigo medido pela primeira vez **não** despeja as visualizações da
  vida inteira num dia só: ele entra a partir do dia seguinte. Os primeiros dias
  depois de conectar podem ficar vazios por isso.
- **"O horário de postar"** compara as visualizações do **primeiro dia** de cada
  post, por faixa (madrugada, manhã, tarde, noite, na hora do seu navegador). Ele
  só aponta uma faixa quando há pelo menos **5 posts medidos em duas faixas** e a
  melhor passa a segunda por **25%**; antes disso, mostra os números e diz o que
  falta. É um indício, não uma regra: os horários da Agenda continuam seus.
- **"A IA acertou?"** compara a nota que a IA deu a cada corte com o que ele
  rendeu, **cada plataforma sozinha**. Com menos de **10 cortes medidos numa
  plataforma**, não sai coeficiente nenhum: com poucos cortes, um número alto
  acontece por acaso. Isso é a resposta certa, não uma falha.

### Roteiro de teste (7.4)

1. **YouTube**: conectar para medir uma conta que já tem um corte publicado
   (pela API ou à mão, com o link no "já publiquei"). Apertar **medir agora**.
   Conferir na aba Análises do canal que as visualizações batem com as do
   YouTube Studio (o Studio pode estar um pouco à frente: a leitura é de quando
   você apertou).
2. **TikTok**: pôr a **Display API** e o `video.list` no app, **conectar para
   medir**, e medir um vídeo **público** (postado à mão, com o link colado).
3. **Instagram**: gerar o token no painel da Meta, colar na conta e medir um
   reel postado com o link colado.
4. Abrir **Análises** no menu (os canais lado a lado) e o **Início** (os números
   do dia), no computador e no celular.

**O que me mandar de volta**: os números da tela ao lado dos do app de cada
plataforma, e a mensagem de erro de qualquer conta que não mediu (ela aparece em
"medir agora" e no log do programa).

---

## Passo 13 — Automação: o canal que trabalha sozinho

Cada canal tem uma **receita** (aba **Automação** do canal): de onde vêm os
vídeos e como cortar. Com ela ligada, o programa acha um vídeo, corta, espera a
sua aprovação (se o canal pedir) e agenda os cortes nas janelas do canal, com o
crédito do autor na descrição quando a licença pede.

**O programa precisa estar aberto para a receita andar.** Ele olha as receitas a
cada 5 minutos; com o computador desligado, nada acontece, e o post cuja hora
passou sai quando ele voltar, um de cada vez (a trava do Passo 10).

- **No ajudante**, ele já abre com o Windows.
- **No Docker**, o Docker Desktop precisa abrir com o Windows: **Settings →
  General**, a opção de iniciar o Docker Desktop quando você entra no computador
  ("Start Docker Desktop when you sign in", ou "log in", conforme a versão). Os
  três containers voltam sozinhos com ele — a menos que você tenha usado o
  `atalhos\parar.bat`, que os desliga de vez (`docker compose down`): aí só
  voltam com o `atalhos\subir.bat`.

**As quatro fontes:**

- **busca por tema**: o programa procura no YouTube só vídeos marcados como
  **Creative Commons** e confere a licença na página de cada vídeo antes de
  aceitar. Com uma conta do YouTube **conectada para medir** (Passo 12), a busca
  vai pela API do Google (100 buscas por dia); sem, pela página do YouTube, sem
  cota. O que fica de fora aparece em **fora**, com o motivo;
- **links**: vídeos, playlists ou canais, um por linha (de um canal, os vídeos
  mais recentes);
- **live da Twitch**: quando o canal está no ar, um bloco da live vira cortes;
- **pasta**: os vídeos que você puser na pasta do canal. A aba mostra o
  caminho; no Docker ela fica dentro da pasta do projeto:

  ```
  C:\Users\User\Documents\GitHub\Automated-Multi-Source-Short-Form-Video-Processing-and-Publishing-System\data\entrada\<nome-do-canal>
  ```

  e no ajudante, em `%LOCALAPPDATA%\VirtuClips\dados\data\entrada\<nome-do-canal>`.
  Um arquivo que mudou nos últimos 2 minutos espera (pode estar sendo copiado),
  e o original fica na pasta.

**Links, live e pasta pedem que você confirme ter os direitos** sobre aqueles
vídeos; a busca não, porque só traz licença conferida. Trocar a fonte pede a
confirmação de novo.

**O que cada canal decide nos Ajustes:** a **agenda do canal** (as horas e quantos
por dia) e o **feito para crianças** — no nicho infantil ele já vem marcado; com
ele, todo envio pela API sai marcado como conteúdo para crianças no YouTube, e o
LEIA-ME do pacote do dia lembra de marcar quando o post é à mão. Se o canal
**revisa antes de postar**, os cortes esperam na **caixa de aprovação** da aba
Automação; aprovado, o corte entra na agenda do canal.

### Roteiro de teste (7.5)

1. **O canal infantil, com aprovação.** Na aba Automação, **usar o modelo** do
   nicho (ou escrever o tema), deixar "mais de 20 min", **salvar e ligar**, e
   apertar **verificar agora** (para não esperar os 5 minutos). A receita busca,
   escolhe o primeiro vídeo da fila e começa a cortar: o projeto aparece em
   Projetos. Na caixa de entrada, conferir que os de **fora** dizem o motivo.
2. Quando o projeto terminar, os cortes aparecem na **caixa de aprovação**.
   Aprovar um: ele entra na agenda do canal, um post por conta, nas horas do
   canal — conferir no **calendário** da Agenda. Recusar outro: ele fica no
   projeto e não vai ao ar.
3. **O crédito.** Baixar o pacote do dia (ou abrir a legenda ao lado do corte):
   no fim do texto, "Créditos: …" com o título, o autor, o link do vídeo e a
   licença. Postado pela API, o crédito vai no fim da descrição do YouTube e da
   legenda do TikTok.
4. **Um canal sem aprovação**, com **links** (confirmar os direitos): os cortes
   vão direto para a agenda.
5. **A pasta**: copiar um vídeo para a pasta de um canal com a fonte "pasta",
   esperar 2 minutos e apertar **ler a pasta agora**.
6. **Deixar o computador ligado com o programa aberto** e voltar no dia
   seguinte: no calendário, os posts de ontem aparecem apagados ("saiu"), na
   hora do seu relógio. Com a conta do YouTube conectada para publicar, o vídeo
   do canal infantil aparece no YouTube Studio como "para crianças".

**O que me mandar de volta**: a linha de situação da receita (logo no topo da
aba Automação), o motivo de qualquer vídeo que ficou de fora e que você achou
que devia ter entrado, e o log do projeto de qualquer corte que falhou.

## Passo 14 — Série em partes: uma live vira Parte 1, 2, 3...

Em **Criar → Série em partes**, cole o link de uma live gravada (o vídeo salvo da
Twitch ou do YouTube) ou de um vídeo longo, ou envie o arquivo. O programa divide
o vídeo **inteiro** em partes de cerca de 1 minuto (ou 30 s, 1 min 30 s, 2 min,
3 min), na ordem, cortadas nas pausas da fala, com "Parte N" no título e nos 5
primeiros segundos do vídeo (ou o tempo todo, ou nunca).

- **Não precisa de chave de IA**: nenhuma IA escolhe trecho. A transcrição
  continua — é ela que acha as pausas e faz a legenda.
- **Com um arquivo**, o formulário já diz quantas partes vão sair (o navegador lê
  a duração sem enviar nada).
- **Só um trecho do vídeo** ("começar em" e "terminar em") serve para pular a
  abertura da live, por exemplo.
- **Uma live da Twitch no ar** (o link do canal, e não o de um vídeo salvo): o
  programa grava um bloco de 30 min a 2 h e divide o bloco. Para a live inteira,
  use o link do vídeo salvo depois que ela acabar.
- **"Agendar no canal quando ficar pronta"** vem marcado quando você escolhe um
  canal: ao terminar, as partes vão para a agenda do canal, na ordem, nas horas
  dele — 3 por dia por padrão, então uma live de 1 hora (60 partes) vira 20 dias
  de posts. Numa série não há "publicar agora", que soltaria todas de uma vez.

**Na ordem, sempre.** Cada conta solta uma parte depois da outra. Se uma falhar
(o YouTube recusou, a internet caiu), as seguintes daquela conta esperam — na
Agenda aparece "a parte 3 falhou · 57 paradas atrás dela" — até você apertar
**tentar de novo** (a seta em círculo) ou **pular esta parte** (a lixeira). Aí a
próxima sai na hora, se a trava do Passo 10 deixar, e as outras ganham horários
novos, na ordem. As outras contas do canal não esperam por ela.

**A playlist no YouTube é opcional**: em **Configurações → Contas**, na conta do
YouTube, **conectar para playlists**. O Google não tem uma permissão só para
playlists: a tela dele vai pedir a de **gerenciar a sua conta do YouTube**. O
programa só a usa para criar a playlist de cada série e pôr as partes nela, na
ordem. Sem essa conexão, a série sai igual, sem playlist.

### Roteiro de teste (7.6)

1. **Uma live de mais ou menos 1 hora.** Criar → Série em partes, escolher um
   canal com contas, colar o link do vídeo salvo de uma live (sua ou sem direitos
   autorais), deixar "1 min", confirmar os direitos e **criar a série**. Quando
   terminar, conferir na tela do projeto: cerca de 60 partes (a duração dividida
   por 1 min), na ordem, com "Parte 1", "Parte 2"... no título de cada cartão e
   nos primeiros segundos de cada vídeo.
2. **Sem buraco e sem repetição.** Assistir ao fim da Parte 1 e ao começo da
   Parte 2: a fala continua de onde parou, sem frase cortada no meio e sem trecho
   repetido. Fazer o mesmo em mais duas ou três emendas.
3. **Na Agenda**, a série aparece num item só, com uma linha por conta ("0 de 60
   publicadas · próxima: parte 1 · <hora>"). **ver as 60 partes** abre a lista
   em ordem, e o calendário mostra as partes nas horas do canal.
4. **Postando.** Deixar o programa aberto: a Parte 1 sai na primeira janela, a 2
   na seguinte, e assim por diante, em cada conta. Com a conta do YouTube
   conectada para publicar, os títulos no YouTube Studio são "<nome> - Parte N".
5. **A playlist.** Conectar a conta do YouTube para playlists. Em até 5 minutos
   depois de a Parte 1 sair, aparece no canal uma playlist com o nome da série
   (YouTube Studio → Conteúdo → Playlists), e cada parte entra nela, na ordem,
   conforme vai ao ar. Na Agenda, o link **playlist** aparece ao lado da série.
6. **Se uma parte falhar de verdade**, conferir que as seguintes daquela conta
   dizem "parada" e que **tentar de novo** a faz sair e destrava as outras, na
   ordem. Para ver o **pular** sem esperar uma falha: em "ver as partes", a
   lixeira de uma parte agendada a tira da série, e as seguintes continuam.
7. **Parar no meio.** Durante uma série longa, fechar o programa (ou reiniciar o
   computador) e abrir de novo: o projeto continua de onde parou — o log diz "N
   de 60 partes já estavam prontas" — sem refazer as prontas.

**O que me mandar de volta**: a emenda que ficou esquisita (o número das duas
partes e o que foi cortado ou repetido), o log do projeto se alguma parte não
saiu, e a linha da série na Agenda se ela parou sem você entender por quê.

---

## Passo 15 — Vídeo criado por IA: a historinha no estilo do canal

O programa escreve o roteiro, desenha as cenas, grava a narração, põe a legenda e
monta um vídeo vertical de 20 s a 1 min 30 s, **no estilo salvo no canal**. Nada é
pago: tudo sai das cotas grátis de duas chaves que você já pode ter.

**As chaves** (Configurações → Chaves de IA):
- **Cloudflare** (o token com permissão *Workers AI* e o ID da conta): faz as
  imagens. A cota grátis é de uns 8 vídeos de 8 cenas por dia; ela volta à
  meia-noite UTC (21h em Brasília).
- **Gemini**: faz a voz, numa chamada por vídeo. No plano grátis, o Google pode
  usar o que você manda para treinar os modelos (a tela das chaves já avisa).

**O estilo** fica no canal, na aba **Criar** (abaixo dos tipos de vídeo). Tudo é
escolha sua, nada vem do nicho:
- o formato (história, fatos curiosos, explicação, livre), para quem é, o tom e as
  regras do canal ("toda história termina com uma lição sobre amizade");
- a duração e quantas cenas (cada cena é uma imagem);
- o visual: um dos atalhos (livro infantil, animação 3D, anime, aquarela,
  quadrinhos, realista, pixel art) ou "descrevo eu", mais o que nunca aparece;
- **os personagens** (até 4): nome, como ele é e **a imagem de referência**.
  **gerar a imagem** faz uma (gasta uma imagem da cota); não gostou, **gerar
  outra**; ou **enviar uma imagem** sua. É essa imagem que vai em toda cena em que
  o personagem aparece — é o que faz a Lulu de hoje ser a mesma de amanhã. Sem
  ela, o programa não cria;
- a voz (30 vozes, com o jeito de cada uma), o jeito de falar ("conte como uma avó
  carinhosa") e **ouvir** — a primeira amostra de cada voz gasta uma narração da
  cota do dia; ouvir de novo não gasta;
- a legenda (sete estilos, ou sem legenda).

**Um vídeo**: Criar → **Vídeo criado por IA**, escolher o canal, escrever a ideia
(ou não: sem ideia, o roteiro inventa uma e nunca repete um tema que o canal já
fez) e **criar o vídeo**. Ele vira um projeto, com a barra dizendo o passo, e dali
vai para a agenda como qualquer corte.

**Se ele parar no meio** (a cota do dia acabou, o computador desligou), a tela do
projeto mostra **continuar de onde parou**: o roteiro, as imagens e a narração
que já saíram ficam guardados e não gastam a cota de novo.

**O canal criando sozinho**: na aba **Automação** do canal, **a receita de IA**.
Escreva as ideias, uma por linha (cada uma vira um vídeo, na ordem), um tema para
quando elas acabarem, e quantos vídeos por dia. **ligar a receita de IA** só
funciona com o estilo pronto. Ela faz um vídeo de cada vez, espera quando a agenda
já tem posts para dois dias, e manda o vídeo pronto para a caixa de aprovação (se
o canal revisa antes de postar) ou direto para a agenda.

### Roteiro de teste (7.7)

1. **O estilo.** Num canal (de preferência um novo, "Historinhas da Lulu"), aba
   Criar: montar o estilo com um personagem (nome e uma descrição bem visual:
   "coelhinha branca, orelhas compridas, laço vermelho na orelha esquerda"),
   **salvar o estilo** e **gerar a imagem** dela. Gerar outra até gostar. Ouvir
   duas ou três vozes e escolher uma.
2. **O primeiro vídeo.** Criar → Vídeo criado por IA, o canal, uma ideia ("a Lulu
   aprende a dividir a cenoura") e **criar o vídeo**. Esperar: o log diz cada
   cena, a narração e a montagem. No fim, assistir: vertical, a voz escolhida, a
   legenda com o nome da Lulu **escrito certo**, cada imagem trocando quando a fala
   dela começa.
3. **O segundo vídeo, com outra ideia** ("a Lulu tem medo do escuro"). A pergunta
   do "pronto quando": **a Lulu é reconhecivelmente a mesma** nos dois vídeos, e o
   visual é o mesmo? Mande os dois.
4. **Trocar a legenda depois.** Na tela do projeto, a legenda do vídeo: trocar o
   estilo. Ela troca, sem ficar uma legenda por cima da outra.
5. **Parar no meio.** Durante um vídeo, fechar o programa (ou o Docker) e abrir de
   novo: o projeto aparece com **continuar de onde parou**. Continuar e conferir no
   log que as imagens prontas não foram feitas de novo.
6. **A receita.** Na Automação, três ideias na lista, **ligar a receita de IA** e
   **verificar agora**: ela cria o primeiro vídeo; quando ele termina, o vídeo vai
   para a agenda do canal (ou para a caixa de aprovação), e a próxima volta cria o
   segundo, com a segunda ideia.

**O que me mandar de volta**: os dois vídeos do passo 3 (ou prints de uma cena de
cada), a voz que você escolheu e se ela soou natural, e o log do projeto de
qualquer vídeo que não saiu. Se a Lulu mudar de cara entre as cenas, a cena e o
que ela fazia.

---

## Passo 16 — Vídeo longo: o episódio e a compilação para o YouTube

Criar → **Vídeo longo** tem dois caminhos. Os dois saem **horizontais**
(1920x1080), com **capítulos** na descrição, e **vão só para o YouTube** (e,
desde a 7.10, para o Bilibili, o do vídeo longo na China): TikTok e Instagram são
a tela em pé. Publicado no canal inteiro, o vídeo longo abre só esses galhos, e o
pacote do dia do TikTok e do Instagram não o leva.

**O episódio criado por IA** é o vídeo do Passo 15, deitado e mais longo — as
mesmas chaves (Cloudflare e Gemini) e o mesmo estilo salvo no canal:
- **a duração**, de 2 a 10 minutos, com uma imagem a cada 15 segundos (um
  episódio de 5 minutos tem 20 cenas). A tela diz quantas imagens ainda cabem
  hoje; um episódio de 10 minutos (40 imagens) cabe na cota grátis de um dia;
- **a história**: avulso, uma história que já existe (o episódio novo continua de
  onde o último parou, e o título sai "A Lulu na floresta - Episódio 2: ...") ou
  **começar uma história nova**. Enquanto o episódio anterior não terminou, o
  próximo espera: é do resumo dele que o novo continua;
- **a ideia**, opcional: numa história, sem ideia ela continua de onde parou.

A narração sai em **blocos de uns 2 minutos e meio**, cada um uma chamada da cota de
voz do dia. Um episódio de 5 minutos leva uns 15 a 30 minutos neste computador. Se
parar no meio, **continuar de onde parou**, como no vídeo curto: as imagens e os
blocos de narração prontos ficam guardados.

**A compilação dos cortes** junta cortes que você já tem — de um projeto ou de
vários, na ordem que você escolher — num vídeo de "melhores momentos". Cada corte
sai do **vídeo de origem, deitado**, quando ele ainda está no disco; sem ele, entra
o próprio corte em pé, no meio da tela, sobre um fundo desfocado (a tela avisa
antes). Cada corte abre um capítulo com o título dele, a legenda vem da
transcrição dos projetos, e o crédito das fontes Creative Commons entra na
descrição sozinho. Nada ali gasta cota. Atalho: na tela de um projeto de cortes,
**vídeo longo com estes cortes** já abre a compilação com todos escolhidos.

**Subir para o YouTube**: acima de 64 MB o envio é em pedaços, e se a conexão cair
no meio o programa pergunta ao YouTube até onde chegou e continua dali.

### Roteiro de teste (7.8)

1. **O primeiro episódio.** Criar → Vídeo longo, o canal da Lulu (o do Passo 15,
   com o estilo pronto), **3 minutos**, história → **começar uma história nova**
   ("A Lulu na floresta"), uma ideia ("a Lulu se perde e acha um amigo") e
   **criar o episódio**. Esperar: o log diz cada cena, cada bloco da narração e os
   capítulos. No fim, assistir: deitado, a Lulu com a cara de sempre, a voz sem
   emenda aparente entre um bloco e outro, a legenda embaixo e menor que a do
   vídeo curto, e os capítulos na tela do projeto (clicar num pula para ele).
2. **O episódio 2.** De novo, a mesma história, **sem ideia**: a tela diz "Este
   será o episódio 2". Assistir: ele continua a história do 1? O título sai "A
   Lulu na floresta - Episódio 2: ..."?
3. **Esperar o anterior.** Criar o episódio 3 e, enquanto ele roda, voltar ao
   Criar e escolher a mesma história: o botão fica desligado, dizendo que o 3
   ainda não terminou.
4. **A compilação.** Num projeto de cortes de um vídeo do YouTube (o do Passo 5
   serve), **vídeo longo com estes cortes**: os cortes vêm escolhidos, na ordem.
   Dar um título, **montar a compilação** e assistir: deitado, cada corte do vídeo
   original (não o corte em pé), meio segundo de escuro entre eles, os capítulos
   com os títulos dos cortes.
5. **Subir.** Publicar a compilação (ou um episódio) numa conta do YouTube
   **conectada** (Passo 8): no YouTube Studio, os capítulos aparecem na barra do
   vídeo e a descrição tem a lista. Publicando no canal inteiro, conferir na fila
   que só o galho do YouTube saiu.
6. **O pacote do dia.** Na Agenda, o pacote do TikTok não conta o vídeo longo; o
   do YouTube conta.

**O que me mandar de volta**: os dois episódios (ou prints de uma cena de cada) e se
o 2 continuou o 1, se a voz teve emenda perceptível entre os blocos, o link da
compilação no YouTube (ou um print dos capítulos na barra), e o log de qualquer
vídeo que não saiu.

---

## Passo 17 — Plataformas chinesas: Douyin, Kuaishou, Bilibili e Xiaohongshu

As quatro entram como o **Instagram** do Passo 8: **pelo pacote do dia**. Nenhuma
deixa uma pessoa de fora da China publicar pela API, então o programa entrega o
corte e o texto prontos, e quem aperta publicar é você. Duas coisas mudam:

- **o texto vai em chinês**: título, descrição e tags de cada corte são traduzidos
  pelas IAs grátis das Configurações (as mesmas do Passo 2), e a tradução fica
  guardada na pasta do projeto — o segundo pacote do dia não gasta cota de novo.
  Se nenhuma IA responder, vai o texto original, e o LEIA-ME do pacote diz qual
  corte ficou assim;
- **cada app tem as regras dele**: no Douyin, no Bilibili e no Xiaohongshu a
  primeira linha do `.txt` é o **título**, já no tamanho do campo (30, 80 e 20
  caracteres), e o resto é o texto; as **tags do Bilibili** vêm na última linha,
  sem `#`, para colar uma de cada vez no campo 标签; o Kuaishou tem um campo só.

O **vídeo em si continua como foi feito**, com a fala e a legenda no idioma
original. O vídeo longo (Passo 16) vai também para o Bilibili.

Para ter conta lá (o cartão de cada conta diz o mesmo): o **Douyin** pede telefone
chinês e a verificação de nome real, que em geral recusa passaporte; o
**Kuaishou** aceita passaporte pela leitura do chip (NFC); o **Bilibili** pede a
verificação de nome real para publicar, e aceita passaporte; o **Xiaohongshu**
aceita telefone de fora da China, sem documento. Os números dos posts ficam só
dentro do app: o programa não os mede.

### Roteiro de teste (7.10)

1. **A conta.** Nos ajustes de um canal, em "contas do canal", escolher o ícone do
   **Xiaohongshu** (ou de outra das quatro): aparece a frase do que o cadastro
   pede. Pôr um @ qualquer e salvar. A visão geral do canal mostra a conta com o
   caminho dela (pacote do dia, texto em chinês).
2. **Publicar no canal.** Num projeto do canal, **publicar** no canal inteiro: na
   fila (Agenda), o galho da conta chinesa aparece ao lado dos outros. Abrir a
   pasta dos cortes (`atalhos\abrir-pasta-dos-cortes.bat`): ao lado do corte há um
   `.xiaohongshu.txt` com o título em chinês na primeira linha.
3. **O pacote do dia.** Na Agenda, o pacote agora tem o botão da plataforma
   chinesa. Baixar e abrir o ZIP: o LEIA-ME diz em que campo vai cada linha, e os
   `.txt` estão em chinês. (Sem nenhuma chave de IA, eles saem em português e o
   LEIA-ME marca quais.)
4. **O "já publiquei".** Se você tiver conta numa delas: postar um corte, tocar em
   **compartilhar → copiar link** no app e colar no "já publiquei" **do jeito que
   veio** — o app copia um texto inteiro com o link no meio, e o programa tira o
   link de lá.

**O que me mandar de volta**: um `.txt` de cada plataforma que você testou (ou um
print), se o título coube no campo do app sem cortar no meio de uma palavra
estranha, e — se chegou a postar — o texto que o "copiar link" do app colou.

---

## Passo 18 — Frota: o celular que posta

A frota é para postar **pelo app do celular** — o caminho do Instagram, que não
tem API para quem usa o programa no próprio PC. O programa põe o corte no
celular e abre o app na tela de postar, com a legenda pronta; quem toca em
publicar é você. Numa conta que você escolher, ele mesmo pode tocar — depois de
você ensinar o caminho uma vez e de um ensaio passar.

**O que é preciso, uma vez:**

- **O adb**, a ferramenta oficial do Google que fala com o celular. O jeito mais
  fácil é rodar `atalhos\celulares.bat`: ele procura o adb e, se não achar,
  pergunta se pode instalar. Ou, no Prompt de Comando:

  ```
  winget install --id Google.PlatformTools
  ```

- **No celular, a depuração USB**: **Configurações → Sobre o telefone →** tocar 7
  vezes em **Número da versão** (aparece "você agora é um desenvolvedor"); depois
  **Configurações → Opções do desenvolvedor → Depuração USB**. Ligar o cabo no PC
  e aceitar no celular o aviso "permitir depuração USB" (marque "sempre permitir
  deste computador").
- **Só para o automático: o teclado ADBKeyBoard** no celular. O comando de
  digitar do Android não escreve acento nem emoji, e é por ele que o motor
  digita a legenda. Baixe o APK na página de versões (Releases) do ADBKeyBoard,
  no próprio celular, e instale — o Android pede para permitir instalar de fonte
  desconhecida. Não precisa escolher o teclado: o motor o liga só durante o post e
  devolve o seu.

**Com o Docker**, o painel fala com o adb do Windows: depois de reiniciar o
computador, rode `atalhos\celulares.bat` de novo, senão a página Frota diz que
não alcançou o adb. **Com o ajudante**, nada disso: ele liga o adb sozinho.

### Roteiro de teste (7.9)

1. **Ligar a frota.** No menu, **Frota**: a página mostra os limites (o que a
   frota não faz) e pede para ligar. Marcar a caixa e **ligar a frota**.
2. **O adb.** Com o celular no cabo, rodar `atalhos\celulares.bat`: ele lista o
   celular como `device` (ou `unauthorized`, até você aceitar o aviso no
   celular). Voltar ao painel: em **vistos pelo adb** aparece o celular. **Se a
   página disser que não alcançou o adb do Windows** enquanto o `celulares.bat`
   mostra o celular, é a primeira coisa que preciso saber: é o Docker que não
   está levando o `host.docker.internal` ao adb. Anote, e siga pelo ajudante,
   que fala com o adb direto.
3. **Pôr na frota.** **pôr na frota** no celular. O cartão dele mostra a tela ao
   vivo; abrindo o aparelho: o modelo, o Android, a bateria e o controle remoto
   (tocar na imagem toca no celular).
4. **A conta.** Em **contas neste aparelho**, escolher a conta do Instagram de um
   canal e **pôr no aparelho**. O modo começa em **você (o vídeo abre no app)**.
5. **Entregar.** Num projeto do canal, **publicar** na conta do Instagram (ou no
   canal inteiro). O celular acende, a galeria ganha o vídeo na pasta **Virtu
   Clips** e o Instagram abre na tela do Reels com ele. Na fila (Agenda), o galho
   diz o aparelho e "entregue: esperando você publicar". Termine no celular:
   colar a legenda (está na fila e num `.txt` na pasta Download/Virtu Clips do
   celular), publicar e marcar **já publiquei** com o link.
6. **Ensinar** (para o automático). Na página do aparelho, em **ensinar e ensaiar
   cada app**, **ensinar** no Instagram. A tela do celular aparece com o que dá
   para tocar contornado. Clique no que você tocaria para postar o vídeo de teste
   (o **Avançar**, por exemplo); no campo da legenda, clique nele — o motor digita
   um texto de teste; no botão de publicar, troque para **marcar o botão de
   publicar** e clique nele — o motor anota sem tocar. **salvar o roteiro**.
   Depois saia do app no celular sem publicar o vídeo de teste.
7. **Ensaiar.** **ensaiar**: o motor refaz o caminho com outro vídeo de teste,
   digita "Ensaio do Virtu Clips: ação, coração e emoji 🎬 #teste" e para no
   botão de publicar. Tem de sair **o ensaio passou**. Confira no celular que a
   legenda saiu **com acento e emoji**, e saia do app sem publicar.
8. **O automático** (só se quiser: é o que a plataforma pode punir). Em **quem
   toca em publicar**, escolher **o motor**: aparece a frase do consentimento.
   Marcar e **salvar**. Publicar um corte nessa conta: o motor faz o caminho e
   toca em publicar. Em **o que ele fez**, o post aparece com a tela de cada
   passo.

**O que me mandar de volta**: o que o `celulares.bat` mostrou e se o painel viu
o celular (o passo 2 é a pergunta mais importante); se o Instagram abriu direto
na tela do Reels; um print da tela do ensino, com os contornos; o resultado do
ensaio e se a legenda saiu com acento e emoji; e, se ligar o automático, as telas
de um post em **o que ele fez**. Se algo parar, o texto que aparece no histórico
e as telas guardadas: são elas que dizem em que passo foi.

---

## Passo 19 — Qualidade dos cortes: pausas, emojis e o carregamento com número

> **Esta atualização pede o `reconstruir.bat`, uma vez.** O `atualizar.bat` vai
> parar dizendo que as dependências mudaram: o Google tirou do ar a versão do
> MediaPipe (o detector de rostos) que o programa usava, e a imagem passa a
> instalar a 0.10.21. São os ~40 minutos de sempre, só desta vez; até lá, o
> programa que está rodando continua funcionando. No ajudante não há nada a
> fazer: a atualização sozinha reinstala as dependências (a troca leva uns
> minutos a mais).

No **Criar**, embaixo do formato, há agora o **acabamento**:

- **estilo da legenda**: os estilos prontos (o karaokê amarelo é o de sempre) e
  os templates que você salvou;
- **IA que escolhe os momentos**: aparece quando há mais de uma IA com chave nas
  Configurações. A escolhida tenta primeiro; se falhar, as outras respondem;
- **tirar as pausas longas**: uma pausa entre falas encolhe para 0,4 s. Nenhuma
  palavra sai;
- **emojis na legenda**: um emoji colorido logo acima da legenda, na hora da
  palavra que ele ilustra, no máximo um a cada 6 s.

As escolhas ficam guardadas para o próximo vídeo. As duas caixas também estão na
receita do canal (aba **Automação**), e a dos emojis está no **subtitles** de
cada corte.

Enquanto o vídeo processa, a tela do projeto mostra, embaixo das etapas, **uma
linha por corte** e o **tempo estimado**. Só o enquadramento tem porcentagem — é
a única parte medida, e a mais longa —; as outras aparecem pelo nome. O tempo
estimado aparece depois de **3 vídeos processados** neste computador (a tela diz
quantos já foram): ele vem de quanto esses vídeos levaram, e a série em partes
conta à parte.

### Roteiro de teste (7.2)

1. **O carregamento** — é o "pronto quando" da etapa. Se este computador ainda
   não processou 3 vídeos, processe até chegar lá. No vídeo seguinte, com a tela
   do projeto aberta:
   - a linha de cada corte passa por **cortando**, **enquadrando 12%** ... **100%**,
     **pondo o gancho**, **pondo a legenda** e **pronto**;
   - **compare com o log** (o botão de copiar o log leva a hora na frente): a
     linha `⏱️ corte N: ffmpeg do reenquadramento, X quadros em Y s` sai quando o
     corte N chega a 100%, e o X é o total de quadros daquele corte;
   - anote o **faltam cerca de N min** assim que aparecer, e a hora em que o
     vídeo terminou: a diferença é o erro da estimativa.
2. **As pausas.** Um vídeo com pausas (uma conversa, um podcast), com **tirar as
   pausas longas** marcado. O log diz `🤫 Remover silêncios: ...`, e o corte sai
   mais curto, sem palavra cortada e com a boca no tempo da voz.
3. **Os emojis.** **emojis na legenda** marcado, num vídeo que fale de coisas
   concretas (dinheiro, comida, viagem): o emoji aparece colorido logo acima da
   legenda, na hora da palavra. Depois, no **subtitles** de um corte, desmarcar
   **emojis na legenda** e aplicar: o corte sai sem eles; reabrindo, a caixa
   continua desmarcada.
4. **O estilo e a IA.** Escolher **no meio da tela** e, se houver mais de uma IA,
   uma diferente da automática: a legenda sai no meio do quadro, e a linha
   `💰 Total cost (...)` do log diz qual IA respondeu.

**O que me mandar de volta**: o log do vídeo do item 1 (o botão de copiar) e
dois prints do carregamento, um no meio do enquadramento e outro perto do fim,
com a hora em que terminou — é com eles que confiro se a porcentagem e o tempo
estimado batem; um corte com as pausas tiradas e o mesmo sem (se a fala soou
emendada, é o 0,4 s que precisa mudar); um print de um emoji fora do lugar, se
algum sair; e **a sua lista** do que melhorar nos cortes, que é a outra metade
desta etapa.

---

## Passo 20 — Avisos no celular, saúde das contas e uso

Esta atualização não pede reconstruir nada: o `atalhos\atualizar.bat` (ou o
botão **atualizar agora** do site) basta. No ajudante, ela chega sozinha.

**Os avisos no celular** — em **Configurações → avisos no celular**:

1. **criar meu tópico**: o programa sorteia um nome, como
   `virtu-gato-ponte-azul-mel-42`. **Esse nome é a senha dos avisos**: quem o
   souber lê o que chega. Não o mande para ninguém.
2. Instale o app **ntfy** no celular (os botões da tela levam à loja), toque em
   **+** e assine **exatamente** esse nome. O servidor fica o padrão.
3. **mandar um teste**: em alguns segundos chega "Os avisos do Virtu Clips
   chegam aqui".

Em **o que avisar**, desmarque o que não quiser receber — "postou", por exemplo,
se o canal posta muito. O aviso continua aparecendo no **Início**, em
**avisos**, com o celular configurado ou não.

O aviso mais importante é o **programa desligado**: se o PC estiver desligado
(ou o programa fechado) na hora de um post, chega no celular "O post das 19:00
não saiu", meia hora depois da hora dele. Esse aviso sai do servidor do ntfy, e
não do seu computador — é por isso que ele chega com o PC desligado. Quando o
programa volta, chega "O Virtu Clips voltou", e o post atrasado sai pela trava de
sempre.

**A saúde das contas**: no **Início** aparecem as contas que pedem alguém, com o
que fazer (conectar de novo, um vídeo que o YouTube recusou, posts falhando, o
alcance que caiu). Em **Configurações → contas**, cada conta ganha o selo dela e
o ritmo (o último post, os agendados).

**Uso e limites**, nas Configurações: quanto cada IA gratuita já usou hoje e a
hora em que zera, a cota do YouTube, a criação por IA, os avisos do dia e o
disco.

### Roteiro de teste (7.11)

1. **O teste chega.** Os três passos acima. Se não chegar em um minuto, a frase
   embaixo do botão diz o que o servidor respondeu; confira o nome no app letra
   por letra.
2. **Um aviso de verdade.** Processe um vídeo curto pelo **Criar**: quando ele
   terminar, chega "Um vídeo ficou pronto", e o mesmo aviso aparece no Início.
3. **O programa desligado** — é o "pronto quando" da etapa, e o único que não dá
   para provar daqui. Precisa de um post agendado: a **Agenda** mostra a hora de
   cada um. Se não houver nenhum, no canal, **Ajustes → agenda do canal**, ponha
   uma janela na próxima hora cheia e agende um corte de um projeto dele (a hora
   marcada varia até 25 minutos para cada lado). **Antes da hora do post**, feche
   o programa: `atalhos\parar.bat` no Docker, ou **Sair** no ícone perto do
   relógio, no ajudante. Meia hora depois da hora do post, o aviso tem de chegar
   no celular. Depois, abra o programa de novo (`atalhos\subir.bat`, ou o
   atalho do Virtu Clips): chega "O Virtu Clips voltou".
4. **Uso e limites.** Depois do vídeo do item 2, a IA que respondeu (a linha
   `💰 Total cost (...)` do log diz qual) aparece com os tokens de hoje.

**O que me mandar de volta**: um print do aviso de teste e do aviso do programa
desligado no celular, com a hora em que este chegou e a hora do post; se o teste
não chegou, a frase da tela; e um print de **uso e limites** depois do vídeo.

---

## Passo 21 — Backup: as cópias, a nuvem e voltar para uma delas

Esta atualização não pede reconstruir nada: o `atalhos\atualizar.bat` (ou o
botão **atualizar agora** do site) basta. No ajudante, ela chega sozinha.

**As cópias já saem sozinhas.** Desde esta versão, com o programa aberto, ele
guarda várias vezes por dia uma cópia dos canais, das contas, da agenda, das
receitas e do que já foi postado. A primeira sai segundos depois de ele abrir.
Para ver: **Configurações → backup**. Os vídeos não entram nela.

**Guarde também em outro lugar.** Até aqui as cópias estão no mesmo disco do
programa: se ele morrer, elas vão junto. Escolha a pasta da sua nuvem (OneDrive,
Google Drive, Dropbox) ou outro disco:

- **No Docker** (o seu caso): dois cliques em `atalhos\backup.bat`. Abre uma janela
  de escolher pasta, o programa reinicia com ela, e o atalho confere se o Docker
  chegou lá. Para trocar de pasta ou parar, rode o mesmo atalho de novo.

  ```
  C:\Users\User\Documents\GitHub\Automated-Multi-Source-Short-Form-Video-Processing-and-Publishing-System\atalhos\backup.bat
  ```

- **No ajudante**: Configurações → backup → **escolher uma pasta**. O programa já
  sugere as nuvens e os discos que achou.

No Google Drive, abra as Preferências dele e troque "Fazer streaming" por
**"Espelhar arquivos"**: sem isso o Meu Drive é um disco de mentira, e o Docker não
chega nele. HD externo, pendrive e pasta de rede só funcionam no ajudante: no
Docker, com o disco desligado, o programa não abriria.

**O que mais vai para lá** você marca na mesma tela, em **em outro lugar**. Nada
vem marcado:

| Caixa | O que é | Marcar? |
|---|---|---|
| os cortes prontos | os vídeos de cada projeto, com a legenda | sim, se couber: é o que deixa a agenda continuar num computador novo |
| os vídeos originais | o vídeo inteiro de onde os cortes saíram | só se você costuma refazer cortes no editor; são os maiores |
| as chaves de IA e as conexões das contas | o que publica nas suas contas | só numa pasta que ninguém mais abre |

**Voltar para uma cópia** (um canal apagado sem querer, por exemplo): em
Configurações → backup, **voltar para uma cópia** → **voltar para esta**, na linha
dela. A tela mostra o que há na cópia ao lado do que há agora, e nada muda até o
botão. Voltam os canais, as contas ligadas a eles, a agenda, as receitas e os
estilos. Ficam como estão os projetos, os vídeos, o que já foi postado, as chaves e
a senha. O programa reinicia em menos de um minuto.

**Depois de voltar, nada é postado até você conferir.** Aparece em toda tela "Os
posts e a automação estão parados", e em Configurações → backup, a lista dos posts
daquela agenda cuja hora já passou. Para cada um, **já saiu**, **não saiu** ou
**tirar da agenda**; no fim, **terminar e voltar a postar**. É o que impede o mesmo
corte de sair duas vezes. Se você se arrepender, o botão **desfazer** está ali. Na
dúvida sobre um post, tire-o da agenda: ele continua na **Agenda**, como cancelado, e
o botão **pôr de volta na fila** o traz de volta depois de você conferir.

**Num computador novo** (ou depois de formatar):

1. Instale o Virtu Clips e escolha **a mesma pasta** de antes. Se ela é do OneDrive,
   espere os arquivos baixarem: no Explorador de Arquivos, botão direito em
   `Virtu Clips` → **Sempre manter neste dispositivo**. Num computador novo ele
   mostra os arquivos antes de trazê-los.
2. Em Configurações → backup, na parte **trazer de volta**, aparece a instalação
   antiga: **voltar para a última**.
3. Feche o programa no computador antigo, se ele ainda estiver em uso: os dois
   postariam a mesma agenda.
4. Na conferência, **trazer de volta** traz os projetos, e **terminar e voltar a
   postar** solta a agenda.
5. Marque de novo as caixas do que vai para a pasta — e, se as chaves não estavam
   nela, cole as de IA e conecte as contas.

Sem a pasta, mas com o arquivo `.zip` de uma cópia, o caminho é o mesmo, pelo botão
**tenho o arquivo de uma cópia**.

O arquivo `.env` em si não vai na cópia; as chaves que ele guarda vão.

### Roteiro de teste (7.12)

1. **A cópia saiu sozinha.** Atualize, espere um minuto e abra Configurações →
   backup: **neste computador** diz "Última cópia: hoje às …".
2. **A pasta da nuvem chega ao Docker** — é o que só o seu PC prova. Rode o
   `atalhos\backup.bat` e escolha a pasta do **OneDrive**. No fim ele diz "Pronto.
   As copias passam a ir para la tambem, sozinhas", e o painel abre no backup. Em
   poucos minutos, **em outro lugar** diz "… cópias guardadas lá", e no OneDrive há
   uma pasta `Virtu Clips` com um `.zip` dentro. Se ele disser "O Docker nao chegou
   nessa pasta", nada foi mudado: copie o texto da janela e me mande.
3. **Voltar de verdade, sem risco.** Crie um canal de mentira, "Teste do backup".
   Clique em **fazer uma cópia agora**. Apague o canal. Volte para a cópia que
   acabou de fazer: a página recarrega sozinha, o canal está de volta, e a
   conferência aparece. **terminar e voltar a postar**, e apague o canal de mentira.
   Se houver posts na agenda, faça isso longe da hora deles.
4. **O computador reiniciado.** Reinicie o Windows e olhe **em outro lugar** de novo:
   a pasta tem de continuar lá.

**O que me mandar de volta**: um print de Configurações → backup depois do item 2 e
outro da conferência no item 3; se o atalho reclamar, o texto da janela preta; e, se
usar o Google Drive no lugar do OneDrive, diga qual foi.

---

## Armadilhas, todas vindas do código (ou do Windows)

| Sintoma | Causa | Solução |
|---|---|---|
| `'-H' não é reconhecido como um comando interno` | comando de Linux quebrado em várias linhas com `\` | não existe mais neste guia; cada linha aqui é um comando inteiro |
| `O sistema não pode encontrar o caminho especificado` num `cd` | o caminho era um exemplo, ou o projeto não foi baixado | passo 0: o projeto vai para `C:\cortes` e é esse o caminho literal |
| `notepad .env` abre um arquivo **vazio** | você não está na pasta do projeto; o Notepad vai criar um `.env` onde o CMD estiver (`C:\Windows\system32`, por exemplo) | feche **sem salvar**, `cd /d C:\cortes`, `copy .env.example .env`, e só então `notepad .env` |
| `'git' não é reconhecido` | git não instalado | git-scm.com/download/win, depois feche e reabra o Prompt de Comando |
| `'docker' não é reconhecido` | Docker Desktop não instalado (≠ fechado) | instale (quadro em "Antes de começar") e **reabra o Prompt** — o `PATH` só é lido na abertura |
| Docker Desktop não inicia, fala em virtualização | virtualização desligada na BIOS | Gerenciador de Tarefas → Desempenho → CPU mostra o estado; ligar é opção da BIOS |
| "There was a problem with WSL", `wsl.exe --version: exit status 1` com a tela de ajuda no lugar da versão | o WSL é o embutido no Windows, e o Docker precisa do empacotado (2.1.5+) | `wsl --install` em PowerShell **como Administrador**, e **reiniciar** — ver o quadro em "Antes de começar" |
| `the docker daemon is not running` | Docker Desktop fechado | abra o Docker Desktop e espere o ícone parar de dizer "starting" |
| `.env` não tem efeito, `localLlm: null` | o arquivo virou `.env.txt`, ou tem `#`/espaços na linha | passo 2; depois reinicie o `docker compose` |
| Notepad não acha o `.env` | o Explorer esconde arquivos que começam com ponto | abra pelo comando `notepad .env` dentro da pasta |
| `curl` se comporta estranho no PowerShell | lá `curl` é apelido do `Invoke-WebRequest`, que não aceita as opções do curl de verdade | use `curl.exe`, ou o `Invoke-RestMethod` do Apêndice A |
| "fonte muito curta" antes de começar | `MIN_SOURCE_SECONDS=45` | `MIN_SOURCE_SECONDS=20` no `.env` (passo 2) |
| Aviso de qualidade baixa | `QUALITY_GATE_MIN_HEIGHT=720` | é só aviso; ou baixe o valor |
| Upload acima de 2 GB recusado | `MAX_FILE_SIZE_MB=2048` | limite do upstream. A Fase 1 sobe para 10 GB |
| Transcrição travada minutos na 1ª vez | está baixando o modelo whisper | normal, só na primeira |
| "no usable clips" | fala esparsa, ou nenhum trecho passou do piso de score | vídeo com mais fala contínua |
| `invalid_api_key` no log | chave do Groq errada ou revogada | crie outra em console.groq.com |
| `401` ou `API_KEY_INVALID` no Gemini | chave errada, **ou** uma chave `AQ.` mandada para uma rota compatível-com-OpenAI | o projeto usa o SDK nativo e não tem esse problema; se você apontou `LLM_BASE_URL` para o Google, tire |
| Um segundo clone do projeto | clonei de novo tendo o GitHub Desktop | use uma pasta só: o `.env` fica na que o `docker compose` sobe |
| `model_decommissioned` no log | o Groq trocou o nome do modelo | `GROQ_MODEL=<nome novo>` no `.env` resolve na hora; me avise que eu corrijo no `llm_cascade.py` |
| `BILLING_ENABLED` dá erro na subida | **é intencional** (ADR-001): o módulo comercial foi removido | não ligue essa flag |
| Um job continua rodando depois de fechar o terminal | os serviços têm `restart: unless-stopped` — fechar a janela **não** os para | `docker compose down` (com `down`, não fechando a janela) |
| Um job "cancelado" volta a processar sozinho | corrigido em 13-set-2026: o manifesto de resume o re-enfileirava | use o botão **cancelar** no painel, que apaga o manifesto |
| Poucos cortes num vídeo longo | o teto padrão é 12 | `CLIP_TARGET_MAX=25` no `.env` + `docker compose restart backend` |
| Build morre sem espaço | a imagem com torch é gorda | `docker system prune -a` e ~15 GB livres |
| `failed to solve: invalid file request .cache/huggingface/...` no build | o modelo do Whisper é baixado para `.cache/` dentro da pasta do projeto, e o cache do HuggingFace usa **links simbólicos** que o contexto de build do Docker não segue | corrigido em 13-set-2026: `.cache/`, `output/`, `uploads/` e `data/` entraram no `.dockerignore`. Se aparecer, `git pull` |
| O build leva minutos "transferindo contexto" | `output/` estava sendo copiado a cada build | mesmo conserto acima |
| Log rolando sem parar com `GET /health/ready 200 OK` | **não é erro**: é o HEALTHCHECK do Dockerfile confirmando que o backend está vivo | nada a fazer; `200 OK` é a resposta certa |
| A linha do frontend anuncia `localhost:5173` | é a porta dentro do container | no navegador é **5175** (`"5175:5173"` no compose) |
| A Frota diz que não alcançou o adb do Windows | o adb não está ligado (o computador reiniciou) ou não está instalado | `atalhos\celulares.bat`. Se ele mostra o celular e a página continua sem ver, me avise e use o ajudante (Passo 18) |
| O celular aparece como "esperando autorizar" | o aviso de depuração USB não foi aceito no celular | destravar o celular, aceitar o aviso e marcar "sempre permitir" |
| O ensaio diz que o ADBKeyBoard não está instalado | sem ele o motor não digita a legenda com acento e emoji | instalar o ADBKeyBoard no celular (Passo 18); a entrega funciona sem ele |
| O carregamento não mostra o tempo estimado | este computador tem menos de 3 vídeos medidos do mesmo tipo (a série conta à parte) | processar mais vídeos; a tela diz quantos já foram (Passo 19) |
| O aviso de teste não chega no celular | o app assinou outro nome (uma letra trocada), ou o Android pôs o ntfy na economia de bateria | confira o nome letra por letra; nas configurações do Android, tire o ntfy da economia de bateria (Passo 20) |
| O `backup.bat` diz que o Docker não chegou na pasta | a pasta é o disco virtual do Google Drive, ou o Docker Desktop não consegue ler dela | no Google Drive, "Espelhar arquivos"; em qualquer nuvem, escolha uma pasta comum deste computador (Passo 21) |
| O `backup.bat` recusa o HD externo | com o disco desligado, o Docker não abriria o programa | a pasta de uma nuvem ou outro disco de dentro; o HD externo funciona no ajudante (Passo 21) |
| "Os posts e a automação estão parados" em toda tela | uma cópia voltou, e falta conferir a lista | Configurações → backup → **terminar e voltar a postar** (Passo 21) |
| O backup diz que a pasta não estava lá quando o programa abriu | a pasta mudou de nome ou de lugar | se voltou, `atalhos\subir.bat`; se mudou, `atalhos\backup.bat` |
| Voltar para uma cópia (ou trazer projetos) diz "Não consegui ler o arquivo" | ele ainda está só na nuvem, com o OneDrive fechado ou sem internet | botão direito em `Virtu Clips` → "Sempre manter neste dispositivo", esperar baixar e tentar de novo (Passo 21) |
| `reconstruir.bat` para em `No matching distribution found for mediapipe==0.10.14` | a pasta do projeto é de antes de 6-dez-2026, e o Google apagou essa versão do PyPI | `atualizar.bat` primeiro (ele traz a 0.10.21), depois o `reconstruir.bat` |

---

## Apêndice A — Testar a chave do Groq sem subir nada

Só se você quiser conferir a chave **antes** de esperar o build. O passo 4 testa
a mesma coisa pelo navegador, então isto é atalho, não obrigação.

Abra o **PowerShell** (tecla Windows → digite `powershell` → Enter) e rode as
duas linhas abaixo, uma de cada vez. **Cada linha é um comando inteiro** — não
tem `\` no fim:

```powershell
$k = "gsk_COLE_A_SUA_CHAVE_AQUI"
Invoke-RestMethod -Uri "https://api.groq.com/openai/v1/chat/completions" -Method Post -Headers @{ Authorization = "Bearer $k" } -ContentType "application/json" -Body '{"model":"openai/gpt-oss-120b","messages":[{"role":"user","content":"responda apenas: ok"}]}' | ConvertTo-Json -Depth 6
```

**Funcionou** se vier um JSON com `"content": "ok"` e um bloco `usage` com
contagem de tokens. Esse `usage` é o mesmo campo que a cascata usa para debitar
do orçamento diário (`output/.llm_budget.json`).

**Não funcionou** se vier `invalid_api_key` (chave errada) ou
`model_decommissioned` (o Groq trocou o nome do modelo — veja a tabela de
armadilhas).

### E a do Gemini

Esta é um GET simples, sem corpo — ela só pergunta ao Google quais modelos a
chave enxerga, que é o teste mais barato de "a chave é válida":

```powershell
$g = "COLE_A_SUA_CHAVE_AQUI"
Invoke-RestMethod -Uri "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-lite:generateContent" -Method Post -Headers @{ "x-goog-api-key" = $g } -ContentType "application/json" -Body '{"contents":[{"parts":[{"text":"responda apenas: ok"}]}]}' | ConvertTo-Json -Depth 8
```

**Funcionou** se vier um JSON com `"text": "ok"`.

Este teste chama `generateContent` de propósito, e não a listagem de modelos.
Listar modelos é mais curto, mas passa em casos em que gerar falha — e gerar é
o que o pipeline faz. Testar o que se vai usar custa a mesma linha.

O `x-goog-api-key` no cabeçalho é o mesmo mecanismo que o SDK oficial usa por
dentro, então este teste percorre o caminho real do projeto.

---

## Apêndice B — macOS e Linux

Os mesmos passos; muda só a forma dos comandos.

```bash
git clone https://github.com/JonathanDelmonte/Automated-Multi-Source-Short-Form-Video-Processing-and-Publishing-System.git cortes
cd cortes
cp .env.example .env
nano .env          # ou o editor que preferir
docker compose up -d --build
```

E a conferência do passo 4 pode ser por terminal:

```bash
curl http://localhost:8000/health
curl http://localhost:8000/api/config
```

O teste do Apêndice A, em uma linha:

```bash
curl -s https://api.groq.com/openai/v1/chat/completions -H "Authorization: Bearer $GROQ_API_KEY" -H "Content-Type: application/json" -d '{"model":"openai/gpt-oss-120b","messages":[{"role":"user","content":"responda apenas: ok"}]}'
```

E rodar um vídeo pelo terminal em vez do painel:

```bash
docker compose exec backend python main.py -i /app/uploads/seu_video.mp4 -o /app/output/teste
```

---

## O que me mandar de volta

Quatro coisas, e com elas eu ajusto a Fase 1 sobre comportamento real em vez de
suposição:

1. **O bloco `📊 Custo deste job`** inteiro — é o que valida ou corrige a
   estimativa de tokens do ADR-004.
2. **O que aparece em `/api/config`**, para eu confirmar que a cascata foi
   reconhecida. **Menos o valor das chaves** — elas não aparecem nesse JSON, e
   não devem aparecer no que você colar.
3. **Qualquer erro**, com as ~30 linhas de log em volta.
4. **O bloco de Configurações → Versões** (botão **copiar**): a versão do
   programa, a do site e o navegador, numa linha cada. Sem ele, "no meu
   computador não funciona" começa por adivinhar qual versão estava rodando.
