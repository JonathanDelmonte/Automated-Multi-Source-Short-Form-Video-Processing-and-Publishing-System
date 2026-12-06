import React, { useState, useEffect, useMemo, useRef } from 'react';
import { Link2, Upload, FileVideo, X, Info, Loader2, ChevronDown } from 'lucide-react';
import { getApiUrl } from '../config';
import { useAuth } from '../contexts/AuthContext';
import { lerTemplates } from '../lib/automacao';
import {
    CHAVE_DAS_ESCOLHAS, ESCOLHAS_PADRAO, ESTILO_PADRAO, ESTILOS_DE_LEGENDA, PAUSA_MAX_S,
    SEGUNDOS_POR_EMOJI, camposDoPedido, lerEscolhas, modelosParaEscolher, opcoesDoMotor,
    valorDoEstilo, valorDoTemplate,
} from '../lib/qualidade';

const SUPPORTED_PLATFORMS = [
    'YouTube', 'Vimeo', 'TikTok', 'X / Twitter', 'Twitch',
    'Facebook', 'Instagram', 'Dailymotion', 'Reddit', 'Streamable',
];

export default function MediaInput({ onProcess, isProcessing }) {
    const [youtubeUrlEnabled, setYoutubeUrlEnabled] = useState(true);
    // File upload is the primary path; the link is secondary.
    const [mode, setMode] = useState('file'); // 'file' | 'url'
    const [url, setUrl] = useState('');
    const [file, setFile] = useState(null);
    const [acknowledged, setAcknowledged] = useState(false);
    const [outputFormat, setOutputFormat] = useState('vertical'); // vertical | horizontal | square
    const [showInfo, setShowInfo] = useState(false);
    // Advanced generation controls — empty string means "let the AI decide",
    // which keeps the default pipeline behavior untouched.
    const [showAdvanced, setShowAdvanced] = useState(false);
    const [targetClips, setTargetClips] = useState('');
    const [clipMinSeconds, setClipMinSeconds] = useState('');
    const [clipMaxSeconds, setClipMaxSeconds] = useState('');
    // Auto-hook: burn the AI hook text into every clip. On by default; the
    // choice persists so turning it off sticks across sessions.
    const [autoHook, setAutoHook] = useState(() => {
        try { return localStorage.getItem('os_auto_hook') !== '0'; } catch { return true; }
    });
    const [autoHookStyle, setAutoHookStyle] = useState(() => {
        try { return localStorage.getItem('os_auto_hook_style') || 'classic'; } catch { return 'classic'; }
    });
    // Layout: 'auto' lets the AI pick per video (server default); the others
    // force one on so a podcast host who knows what they uploaded doesn't
    // depend on the detector, and 'none' keeps the plain single crop.
    const [layout, setLayout] = useState(() => {
        try { return localStorage.getItem('os_layout') || 'auto'; } catch { return 'auto'; }
    });
    // O acabamento (7.2): tirar as pausas longas, o estilo da legenda, a IA que
    // escolhe os momentos e os emojis. Só aparece o que o motor deste
    // computador sabe fazer (um de antes ignoraria os campos em silêncio), e a
    // escolha fica guardada para o próximo vídeo.
    const { qualidadeNoMotor, localLlm } = useAuth();
    const opcoes = useMemo(() => opcoesDoMotor(qualidadeNoMotor), [qualidadeNoMotor]);
    const modelos = useMemo(() => modelosParaEscolher(localLlm), [localLlm]);
    const [escolhas, setEscolhas] = useState(() => {
        try { return lerEscolhas(localStorage.getItem(CHAVE_DAS_ESCOLHAS)); } catch { return { ...ESCOLHAS_PADRAO }; }
    });
    const [templates, setTemplates] = useState([]);
    const mudar = (campo, valor) => setEscolhas((e) => ({ ...e, [campo]: valor }));
    const modeloEscolhido = modelos.find((m) => m.id === escolhas.modelo) || null;
    const temAcabamento = opcoes.silencios || opcoes.emojis || opcoes.estilos.length > 0
        || (opcoes.modelo && modelos.length > 1);
    const infoRef = useRef(null);

    // Os templates salvos entram no seletor de estilo. Sem banco (503), só os
    // estilos prontos.
    useEffect(() => {
        if (!opcoes.estilos.length) return undefined;
        let vivo = true;
        lerTemplates().then((r) => { if (vivo && r.ok) setTemplates(r.data?.templates || []); });
        return () => { vivo = false; };
    }, [opcoes.estilos.length]);

    // Close the compatibility popover on any outside click.
    useEffect(() => {
        if (!showInfo) return;
        const onClick = (e) => {
            if (infoRef.current && !infoRef.current.contains(e.target)) setShowInfo(false);
        };
        document.addEventListener('mousedown', onClick);
        return () => document.removeEventListener('mousedown', onClick);
    }, [showInfo]);

    useEffect(() => {
        fetch(getApiUrl('/api/config'))
            .then((r) => r.ok ? r.json() : null)
            .then((cfg) => {
                if (cfg && cfg.youtubeUrlEnabled === false) {
                    setYoutubeUrlEnabled(false);
                    setMode('file');
                }
            })
            .catch(() => {});
    }, []);

    // A link pasted in the landing hero: preload it here so the user picks up
    // where they left off. Not auto-submitted — the rights attestation below
    // has to be ticked by the user.
    useEffect(() => {
        let pending = null;
        try {
            pending = localStorage.getItem('os_pending_url');
            if (pending) localStorage.removeItem('os_pending_url');
        } catch { /* ignore */ }
        if (pending) {
            setMode('url');
            setUrl(pending);
        }
    }, []);

    const handleSubmit = (e) => {
        e.preventDefault();
        if (!acknowledged) return;
        const advanced = {
            targetClips: targetClips || null,
            clipMinSeconds: clipMinSeconds || null,
            clipMaxSeconds: clipMaxSeconds || null,
            autoHook,
            autoHookStyle,
            layout,
            qualidade: camposDoPedido(escolhas, opcoes, { modelos, templates }),
        };
        try {
            localStorage.setItem('os_auto_hook', autoHook ? '1' : '0');
            localStorage.setItem('os_auto_hook_style', autoHookStyle);
            localStorage.setItem('os_layout', layout);
            localStorage.setItem(CHAVE_DAS_ESCOLHAS, JSON.stringify(escolhas));
        } catch { /* ignore */ }
        if (mode === 'url' && url) {
            onProcess({ type: 'url', payload: url, acknowledged: true, outputFormat, ...advanced });
        } else if (mode === 'file' && file) {
            onProcess({ type: 'file', payload: file, acknowledged: true, outputFormat, ...advanced });
        }
    };

    const handleDrop = (e) => {
        e.preventDefault();
        if (e.dataTransfer.files && e.dataTransfer.files[0]) {
            setFile(e.dataTransfer.files[0]);
            setMode('file');
        }
    };

    return (
        <div className="card p-4 sm:p-6 animate-fade">
            <div className="flex gap-4 sm:gap-6 mb-6 border-b border-rule" data-tutorial="source-tabs">
                <button
                    onClick={() => setMode('file')}
                    className={`flex items-center gap-2 pb-3 px-1 -mb-px border-b-2 text-sm lowercase whitespace-nowrap transition-colors ${mode === 'file'
                        ? 'text-ink border-brass'
                        : 'text-muted border-transparent hover:text-ink2'
                        }`}
                >
                    <Upload size={16} className={`hidden sm:block ${mode === 'file' ? 'text-brass' : ''}`} />
                    enviar arquivo
                </button>
                {youtubeUrlEnabled && (
                    <button
                        onClick={() => setMode('url')}
                        className={`flex items-center gap-2 pb-3 px-1 -mb-px border-b-2 text-sm lowercase whitespace-nowrap transition-colors ${mode === 'url'
                            ? 'text-ink border-brass'
                            : 'text-muted border-transparent hover:text-ink2'
                            }`}
                    >
                        <Link2 size={16} className={`hidden sm:block ${mode === 'url' ? 'text-brass' : ''}`} />
                        link do vídeo
                    </button>
                )}
            </div>

            <form onSubmit={handleSubmit}>
                {mode === 'url' ? (
                    <div className="space-y-4" data-tutorial="drop-zone">
                        <div className="relative">
                            <input
                                type="url"
                                value={url}
                                onChange={(e) => setUrl(e.target.value)}
                                placeholder="https://... cole o link de um vídeo"
                                className="input-field pr-11"
                                required
                            />
                            <div className="absolute inset-y-0 right-2 flex items-center" ref={infoRef}>
                                <button
                                    type="button"
                                    onClick={() => setShowInfo((v) => !v)}
                                    aria-label="sites aceitos"
                                    className="p-1.5 text-muted hover:text-brass transition-colors"
                                >
                                    <Info size={16} />
                                </button>
                                {showInfo && (
                                    <div className="absolute right-0 top-full mt-2 w-64 z-20 card p-4 text-left animate-fade">
                                        <p className="eyebrow mb-2">Cole um link de</p>
                                        <div className="flex flex-wrap gap-1.5">
                                            {SUPPORTED_PLATFORMS.map((p) => (
                                                <span key={p} className="text-xs px-2 py-0.5 rounded-full bg-paper3 text-ink2">
                                                    {p}
                                                </span>
                                            ))}
                                        </div>
                                        <p className="text-xs text-muted mt-2.5 leading-relaxed">
                                            …e mais de mil outros sites. Se o link tem um vídeo público, quase sempre dá para buscar.
                                        </p>
                                    </div>
                                )}
                            </div>
                        </div>
                    </div>
                ) : (
                    <div
                        data-tutorial="drop-zone"
                        className={`border-2 border-dashed rounded-card p-6 sm:p-8 text-center transition-colors ${file ? 'border-brass' : 'border-rule2 hover:border-brass'
                            }`}
                        onDragOver={(e) => e.preventDefault()}
                        onDrop={handleDrop}
                    >
                        {file ? (
                            <div className="flex items-center justify-center gap-3 text-ok min-w-0">
                                <FileVideo size={18} className="shrink-0" />
                                <span className="font-medium truncate">{file.name}</span>
                                <button
                                    type="button"
                                    onClick={() => setFile(null)}
                                    className="p-1 text-muted hover:text-ink hover:bg-paper3 rounded-full transition-colors"
                                >
                                    <X size={16} />
                                </button>
                            </div>
                        ) : (
                            <label className="cursor-pointer block">
                                <input
                                    type="file"
                                    accept="video/*"
                                    onChange={(e) => setFile(e.target.files?.[0] || null)}
                                    className="hidden"
                                />
                                <Upload className="mx-auto mb-3 text-muted" size={18} />
                                <p className="text-ink2 lowercase">clique para enviar ou arraste o vídeo aqui</p>
                                <p className="readout mt-2">MP4 ou MOV, até 500 MB</p>
                            </label>
                        )}
                    </div>
                )}

                {/* Output format selector */}
                <div className="mt-5" data-tutorial="output-format">
                    <p className="eyebrow mb-2">formato</p>
                    <div className="grid grid-cols-3 gap-2">
                        {[
                            { value: 'vertical', label: '9:16', hint: 'Shorts · Reels · TikTok', w: 18, h: 32 },
                            { value: 'square', label: '1:1', hint: 'posts no feed', w: 28, h: 28 },
                            { value: 'horizontal', label: '16:9', hint: 'deitado · YouTube', w: 36, h: 20 },
                        ].map((f) => {
                            const active = outputFormat === f.value;
                            return (
                                <button
                                    key={f.value}
                                    type="button"
                                    onClick={() => setOutputFormat(f.value)}
                                    className={`py-3 px-2 rounded-input border flex flex-col items-center gap-2 transition-colors
                                        ${active ? 'border-[color:var(--color-accent)] text-ink' : 'border-rule2 text-muted hover:border-[color:var(--color-accent)]'}`}
                                >
                                    {/* Aspect-ratio glyph */}
                                    <span
                                        className="rounded-[3px] border-2 transition-colors"
                                        style={{
                                            width: `${f.w}px`,
                                            height: `${f.h}px`,
                                            borderColor: active ? 'var(--color-accent)' : 'var(--color-rule-2)',
                                            backgroundColor: active ? 'color-mix(in srgb, var(--color-accent) 22%, transparent)' : 'transparent',
                                        }}
                                    />
                                    <span className="block font-mono text-sm leading-none">{f.label}</span>
                                    <span className="block text-[11px] sm:text-[10px] leading-tight text-center text-muted">{f.hint}</span>
                                </button>
                            );
                        })}
                    </div>
                </div>

                {/* O acabamento dos cortes (7.2). Fora das opções avançadas: é
                    escolha de todo vídeo, não ajuste fino. */}
                {temAcabamento && (
                    <div className="mt-5 space-y-3" data-acabamento>
                        <p className="eyebrow">acabamento</p>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                            {opcoes.estilos.length > 0 && (
                                <label className="block min-w-0">
                                    <span className="text-xs text-ink2">estilo da legenda</span>
                                    <select
                                        value={escolhas.estilo}
                                        onChange={(e) => mudar('estilo', e.target.value)}
                                        className="input-field mt-1.5 text-sm"
                                        data-estilo-da-legenda
                                    >
                                        <option value="">{ESTILOS_DE_LEGENDA[ESTILO_PADRAO]} (o padrão)</option>
                                        <optgroup label="estilos prontos">
                                            {opcoes.estilos.filter((id) => id !== ESTILO_PADRAO).map((id) => (
                                                <option key={id} value={valorDoEstilo(id)}>{ESTILOS_DE_LEGENDA[id] || id}</option>
                                            ))}
                                        </optgroup>
                                        {templates.length > 0 && (
                                            <optgroup label="templates salvos">
                                                {templates.map((t) => (
                                                    <option key={t.id} value={valorDoTemplate(t.id)}>{t.name}</option>
                                                ))}
                                            </optgroup>
                                        )}
                                    </select>
                                </label>
                            )}
                            {opcoes.modelo && modelos.length > 1 && (
                                <label className="block min-w-0">
                                    <span className="text-xs text-ink2">IA que escolhe os momentos</span>
                                    <select
                                        value={modeloEscolhido ? modeloEscolhido.id : 'auto'}
                                        onChange={(e) => mudar('modelo', e.target.value)}
                                        className="input-field mt-1.5 text-sm"
                                        data-modelo-da-ia
                                    >
                                        <option value="auto">automática (a ordem de sempre)</option>
                                        {modelos.map((m) => (
                                            <option key={m.id} value={m.id}>{m.nome}</option>
                                        ))}
                                    </select>
                                    <span className="block mt-1 text-[11px] leading-snug text-muted">
                                        {modeloEscolhido
                                            ? `${modeloEscolhido.nome} tenta primeiro; se falhar, as outras ficam de reserva.${modeloEscolhido.treina ? ' Esta pode usar o que você manda para treinar.' : ''}`
                                            : 'Se uma falhar, a seguinte responde.'}
                                    </span>
                                </label>
                            )}
                        </div>
                        {(opcoes.silencios || opcoes.emojis) && (
                            <div className="space-y-2.5">
                                {opcoes.silencios && (
                                    <label className="flex items-start gap-2 text-xs text-ink2 cursor-pointer select-none">
                                        <input
                                            type="checkbox"
                                            checked={escolhas.removerSilencios}
                                            onChange={(e) => mudar('removerSilencios', e.target.checked)}
                                            className="mt-px w-4 h-4 shrink-0 accent-[var(--color-accent)] cursor-pointer"
                                            data-remover-silencios
                                        />
                                        <span className="min-w-0">
                                            tirar as pausas longas
                                            <span className="block text-[11px] text-muted leading-snug">
                                                Uma pausa entre falas encolhe para {String(PAUSA_MAX_S).replace('.', ',')} s. Nenhuma palavra sai.
                                            </span>
                                        </span>
                                    </label>
                                )}
                                {opcoes.emojis && (
                                    <label className="flex items-start gap-2 text-xs text-ink2 cursor-pointer select-none">
                                        <input
                                            type="checkbox"
                                            checked={escolhas.emojis}
                                            onChange={(e) => mudar('emojis', e.target.checked)}
                                            className="mt-px w-4 h-4 shrink-0 accent-[var(--color-accent)] cursor-pointer"
                                            data-emojis
                                        />
                                        <span className="min-w-0">
                                            emojis na legenda
                                            <span className="block text-[11px] text-muted leading-snug">
                                                Um emoji colorido sobre a palavra que ele ilustra (dinheiro 💰, praia 🏖️), no máximo um a cada {SEGUNDOS_POR_EMOJI} s.
                                            </span>
                                        </span>
                                    </label>
                                )}
                            </div>
                        )}
                    </div>
                )}

                {/* Advanced generation controls — collapsed by default; blank = AI decides */}
                <div className="mt-4">
                    <button
                        type="button"
                        onClick={() => setShowAdvanced((v) => !v)}
                        className="flex items-center gap-1.5 text-xs text-muted hover:text-ink2 lowercase transition-colors"
                    >
                        <ChevronDown size={14} className={`transition-transform ${showAdvanced ? 'rotate-180' : ''}`} />
                        opções avançadas
                        {(targetClips || clipMinSeconds || clipMaxSeconds || !autoHook) && (
                            <span className="text-brass">·</span>
                        )}
                    </button>
                    {showAdvanced && (
                        /* Stacked on a phone: three number fields side by side leaves
                           ~100px each, which crushes both label and value. */
                        <div className="mt-3 grid grid-cols-1 sm:grid-cols-3 gap-3 sm:gap-2 animate-fade">
                            <div>
                                <p className="eyebrow mb-1.5">quantos cortes</p>
                                <input
                                    type="number" min="1" max="15" step="1"
                                    value={targetClips}
                                    onChange={(e) => setTargetClips(e.target.value)}
                                    placeholder="auto"
                                    className="input-field"
                                />
                            </div>
                            <div>
                                <p className="eyebrow mb-1.5">duração mínima (s)</p>
                                <input
                                    type="number" min="5" max="175" step="1"
                                    value={clipMinSeconds}
                                    onChange={(e) => setClipMinSeconds(e.target.value)}
                                    placeholder="15"
                                    className="input-field"
                                />
                            </div>
                            <div>
                                <p className="eyebrow mb-1.5">duração máxima (s)</p>
                                <input
                                    type="number" min="10" max="180" step="1"
                                    value={clipMaxSeconds}
                                    onChange={(e) => setClipMaxSeconds(e.target.value)}
                                    placeholder="60"
                                    className="input-field"
                                />
                            </div>
                            <p className="col-span-1 sm:col-span-3 text-[11px] leading-relaxed text-muted">
                                É um alvo, não uma garantia: a IA devolve menos cortes quando o
                                vídeo não rende tantos. Em branco, ela decide.
                            </p>
                            <div className="col-span-1 sm:col-span-3 flex flex-wrap items-center justify-between gap-3 pt-3 sm:pt-1 border-t border-rule">
                                <span className="text-xs text-ink2">enquadramento vertical</span>
                                <select
                                    value={layout}
                                    onChange={(e) => setLayout(e.target.value)}
                                    className="input-field !w-auto text-xs py-1.5"
                                    aria-label="enquadramento vertical"
                                >
                                    <option value="auto">automático (a IA escolhe por vídeo)</option>
                                    <option value="split">duas pessoas, uma em cima da outra</option>
                                    <option value="screencast">tela em cima, quem apresenta embaixo</option>
                                    <option value="none">só um recorte</option>
                                </select>
                            </div>
                            <div className="col-span-1 sm:col-span-3 flex flex-wrap items-center justify-between gap-3 pt-3 sm:pt-1 border-t border-rule">
                                <label className="flex items-center gap-2 text-xs text-ink2 cursor-pointer select-none">
                                    <input
                                        type="checkbox"
                                        checked={autoHook}
                                        onChange={(e) => setAutoHook(e.target.checked)}
                                        className="w-4 h-4 shrink-0 accent-[var(--color-accent)] cursor-pointer"
                                    />
                                    gancho automático nos cortes
                                </label>
                                {autoHook && (
                                    <select
                                        value={autoHookStyle}
                                        onChange={(e) => setAutoHookStyle(e.target.value)}
                                        className="input-field !w-auto text-xs py-1.5"
                                    >
                                        <option value="classic">clássico</option>
                                        <option value="dark">escuro</option>
                                        <option value="yellow">amarelo</option>
                                        <option value="red">vermelho</option>
                                        <option value="outline">contorno</option>
                                        <option value="outline_yellow">contorno amarelo</option>
                                    </select>
                                )}
                            </div>
                        </div>
                    )}
                </div>

                <label className="flex items-start gap-2.5 mt-5 text-left text-[13px] sm:text-xs leading-relaxed text-muted cursor-pointer select-none">
                    <input
                        type="checkbox"
                        checked={acknowledged}
                        onChange={(e) => setAcknowledged(e.target.checked)}
                        className="mt-0.5 w-4 h-4 shrink-0 accent-[var(--color-accent)] cursor-pointer"
                    />
                    <span>
                        Confirmo que o conteúdo é meu ou que tenho o direito de processá-lo, e respondo pelo que eu enviar.
                    </span>
                </label>

                <button
                    type="submit"
                    data-tutorial="generate"
                    disabled={isProcessing || !acknowledged || (mode === 'url' && !url) || (mode === 'file' && !file)}
                    className="w-full btn-primary mt-4"
                >
                    {isProcessing ? (
                        <>
                            <Loader2 size={16} className="animate-spin" />
                            enviando…
                        </>
                    ) : (
                        <>
                            gerar cortes
                        </>
                    )}
                </button>
            </form>
        </div>
    );
}
