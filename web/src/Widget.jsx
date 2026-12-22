import { useEffect, useState } from 'react';
import { getCurrentWindow } from '@tauri-apps/api/window';
import { api } from './api';
import { janela, since, tempo } from './Accounts';
import { fmtTokens } from './format';
import { useTheme } from './theme';
import './widget.css';

async function openDashboard() {
  if (window.__TAURI__?.core?.invoke) await window.__TAURI__.core.invoke('open_dashboard');
  else window.open(window.location.origin + '/', '_blank', 'noopener');
}

function Quota({ q, now }) {
  const v = q.utilization, reset = new Date(q.resets_at || NaN) - now;
  const nivel = v == null ? null : v >= 90 ? 'fim' : v >= 70 ? 'atencao' : null;
  return <span className="aw-quota" data-nivel={nivel}>
    <span className="aw-topo"><span>{janela(q)}</span><strong>{v == null ? '–' : `${Math.round(v)}%`}</strong></span>
    <span className="aw-trilho"><i style={{ width: `${Math.min(100, Math.max(0, v || 0))}%` }} /></span>
    <small>{q.renewed ? 'já renovou' : reset > 0 ? `renova em ${tempo(reset)}` : nivel === 'fim' ? '▲ quase no fim' : 'usado'}</small>
  </span>;
}

function Account({ acc, now, onOpen }) {
  const quotas = acc.quotas || [], lido = since(acc.snapshot_ts, now);
  return <button className="aw-account" data-prov={acc.provider} onClick={onOpen} title={`Abrir ${acc.name} no painel completo`}>
    <span className="aw-nome"><strong>{acc.name}</strong><small>{lido ? `lido ${lido}` : 'sem leitura'}</small></span>
    {quotas.length ? <span className="aw-quotas">{quotas.map(q => <Quota key={q.key} q={q} now={now} />)}</span>
      : <span className="aw-empty">Aparece depois do próximo uso neste computador</span>}
  </button>;
}

export default function Widget() {
  const [state, setState] = useState(null), [error, setError] = useState(''), [now, setNow] = useState(Date.now());
  const native = !!window.__TAURI__?.core;
  useTheme(state?.config?.theme);
  useEffect(() => {
    let alive = true;
    async function load() { try { const s = await api.state(); if (alive) { setState(s); setError(''); } } catch { if (alive) setError('Painel desligado. Tentando de novo.'); } }
    void load(); const poll = setInterval(load, 10000), clock = setInterval(() => setNow(Date.now()), 1000);
    return () => { alive = false; clearInterval(poll); clearInterval(clock); };
  }, []);
  async function open() { try { await openDashboard(); } catch { setError('Não foi possível abrir o navegador.'); } }
  const burn = Object.values(state?.burn_tokph || {}).reduce((a, b) => a + b, 0) + (state?.chatgpt?.burn_tokph || 0);
  return <main className="aw-shell"><section className="aw-widget">
    <header className="aw-header" onMouseDown={e => { if (native && e.button === 0 && !e.target.closest('button')) getCurrentWindow().startDragging().catch(() => {}); }}>
      <button className="aw-brand" onClick={open} title="Abrir painel completo"><img src="/brand.svg" alt="" /><strong>AI Usage</strong></button>
      {native && <div className="aw-controls"><button title="Minimizar" aria-label="Minimizar" onClick={() => getCurrentWindow().minimize()}>−</button><button title="Ocultar" aria-label="Ocultar" onClick={() => getCurrentWindow().hide()}>×</button></div>}
    </header>
    <div className="aw-accounts">{(state?.accounts || []).map(a => <Account key={a.id} acc={a} now={now} onOpen={open} />)}
      {!state && !error && <p className="aw-empty">Lendo os registros deste computador…</p>}</div>
    <footer className="aw-footer"><span role="status">{error || (state ? `${fmtTokens(burn)} tokens por hora` : '')}</span><button onClick={open}>Abrir o painel</button></footer>
  </section></main>;
}
