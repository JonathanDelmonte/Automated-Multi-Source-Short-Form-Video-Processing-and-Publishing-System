# Automated Multi-Source Short-Form Video Processing and Publishing System

Sistema self-hosted que recebe vídeo longo de qualquer origem, gera cortes verticais
com template de marca fixo e publica por uma camada de drivers intercambiáveis.

**Status:** em uso. O motor roda no computador de quem usa (Docker ou o instalador
para Windows) e o painel, no site. As Fases 0 a 4 estão completas, e a Fase 7 — a
plataforma organizada por canal — está em
[`docs/PLANO-DA-PLATAFORMA.md`](docs/PLANO-DA-PLATAFORMA.md).

## Restrições travadas

| Restrição | Decisão |
|---|---|
| Custo | 100% gratuito na fase inicial. Nenhuma API paga, nenhuma mensalidade. |
| Escopo | Uso pessoal agora, com multi-tenancy prevista no schema desde o primeiro commit. |
| Publicação | Camada de drivers intercambiáveis — quatro modos, por plataforma e por conta. |
| Automação | Processo inteiro automatizado. Nenhuma etapa que exija abrir um app de terceiro. |
| Base | Fork de `mutonby/openshorts` (MIT, sem o diretório `cloud/` — ver ADR-001). |

## Pipeline

```
01 Ingest     SourceAdapter resolve a origem e entrega um arquivo canônico
02 Probe      ffprobe + extração de áudio 16k mono
03 Transcribe faster-whisper com timestamp por palavra + diarização
04 Detect     cascata de LLM sobre a transcrição, retorna índices de palavra
05 Reframe    falante ativo → caminho de câmera suavizado
06 Compose    template aplicado: legenda, logo, hook, outro, BGM
07 Publish    driver resolvido por plataforma, conta e modo
```

## Documentação

Comece pelo plano de ação.

| Documento | Papel |
|---|---|
| [`docs/COMO-EXECUTAR.md`](docs/COMO-EXECUTAR.md) | **para rodar agora** — passo a passo, com as armadilhas do código |
| [`docs/PLANO-DE-ACAO.md`](docs/PLANO-DE-ACAO.md) | ordem de execução, fases e critérios de pronto |
| [`docs/PLANO-TECNICO.md`](docs/PLANO-TECNICO.md) | documento de origem v2 — arquitetura, o *que* e o *porquê* |
| [`docs/AUDITORIA-VERIFICACAO.md`](docs/AUDITORIA-VERIFICACAO.md) | verificação das premissas do plano, com fontes |
| [`docs/PLANO-DA-PLATAFORMA.md`](docs/PLANO-DA-PLATAFORMA.md) | a Fase 7: canais, criação e automação, e as decisões do autor |
| [`docs/DECISOES.md`](docs/DECISOES.md) | ADR-001 a 018 — decisões travadas |

## Stack

Toda gratuita: `faster-whisper` (transcrição), `pyannote` (diarização), cascata de LLM
free tier com Ollama local como piso, MediaPipe (tracking), `ffmpeg` (composição),
`yt-dlp`/`streamlink` (ingestão), PostgreSQL, Redis, disco local, YouTube Data API.
