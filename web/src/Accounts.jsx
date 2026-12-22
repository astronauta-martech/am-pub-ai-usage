import { useState } from 'react';
import { api } from './api';
import { Limits, Machines } from './Connections';

const PLAN = {
  pro: 'Pro', max_5x: 'Max 5x', max_20x: 'Max 20x', team_standard: 'Team', team_premium: 'Team Premium',
  enterprise: 'Enterprise', plus: 'Plus', prolite: 'Pro Lite',
};
const NOME = { claude: 'Claude', codex: 'ChatGPT' };

export function tempo(ms) {
  const h = ms / 3600000;
  if (h >= 24) return `${Math.floor(h / 24)}d${Math.floor(h % 24) ? ` ${Math.floor(h % 24)}h` : ''}`;
  if (h >= 1) return `${Math.floor(h)}h ${String(Math.floor((h % 1) * 60)).padStart(2, '0')}min`;
  return `${Math.max(1, Math.floor(h * 60))}min`;
}
export function since(iso, now) {
  const ms = now - new Date(iso);
  if (!Number.isFinite(ms)) return null;
  if (ms < 90000) return 'agora';
  if (ms < 3600000) return `há ${Math.round(ms / 60000)} min`;
  return ms < 172800000 ? `há ${Math.round(ms / 3600000)} h` : `há ${Math.round(ms / 86400000)} dias`;
}

const subtitulo = acc => [NOME[acc.provider], PLAN[acc.plan] || acc.plan, acc.email].filter(Boolean).join(' · ');

export function janela(q) {
  const tempo = q.window_hours === 168 ? '7 dias' : `${q.window_hours} horas`;
  return q.product && q.product !== 'Codex' ? `${q.product} · ${tempo}` : tempo;
}

function QuotaRow({ q, now }) {
  const v = q.utilization, proj = q.projected;
  const nivel = v == null ? null : v >= 90 ? 'fim' : v >= 70 ? 'atencao' : null;
  const reset = new Date(q.resets_at || NaN) - now;
  const pe = q.renewed ? 'Já renovou. O valor novo aparece na próxima leitura.'
    : v == null ? 'Sem leitura desta janela.'
      : reset > 0 ? `Renova em ${tempo(reset)}` : '';
  return <div className="quota" data-nivel={nivel}>
    <div className="quota-top">
      <span>{janela(q)}</span>
      {nivel && <em>{nivel === 'fim' ? '▲ quase no fim' : '● atenção'}</em>}
    </div>
    <div className="quota-num">{v == null ? '–' : Math.round(v)}{v != null && <small>% usado</small>}</div>
    <div className="meter" role="img" aria-label={v == null ? 'sem leitura' : `${Math.round(v)}% usado`}>
      <i style={{ width: `${Math.min(100, v || 0)}%` }} />
      {proj != null && proj > (v || 0) + 1 && <b style={{ left: `${Math.min(100, proj)}%` }} title={`No ritmo atual, chega a ${Math.round(proj)}% antes de renovar`} />}
    </div>
    {pe && <p>{pe}{proj != null && v != null && proj > v + 1 && <><br />{proj >= 100 ? 'No ritmo atual, acaba antes' : `No ritmo atual, chega a ${Math.round(proj)}%`}</>}</p>}
  </div>;
}

export function AccountCard({ acc, now, onOpen, onConfig }) {
  const quotas = acc.quotas || [];
  const lido = since(acc.snapshot_ts, now);
  return <article className="conta" data-prov={acc.provider}>
    <header><h3>{acc.name}</h3><small>{subtitulo(acc)}</small></header>
    {quotas.length ? <div className="quotas">{quotas.map(q => <QuotaRow key={q.key} q={q} now={now} />)}</div>
      : <div className="vazio"><strong>Ainda sem leitura</strong>
        <p>{acc.provider === 'codex' ? 'Aparece depois da próxima conversa no Codex deste computador.'
          : acc.org ? 'Aparece assim que o Claude deste computador registrar o limite.'
            : 'O painel ainda não sabe qual conta deste computador é esta.'}</p>
        {acc.provider === 'claude' && !acc.org && <button className="link" onClick={onConfig}>Escolher a conta</button>}</div>}
    {quotas.length > 0 && acc.provider === 'claude' && !acc.org && <button className="link solto" onClick={onConfig}>Dizer qual conta é esta</button>}
    <footer>{lido && <small>Lido {lido}{acc.limit_source === 'app' ? ' pelo aplicativo, que não informa quando renova' : ''}</small>}
      {acc.app && <button className="link" onClick={() => onOpen(acc)}>Abrir {acc.app_name}</button>}</footer>
  </article>;
}

const fmtBRL = v => (v == null ? '' : v.toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }));

export const PRICE_KIND = {
  proprio: 'Eu pago',
  subsidiado: 'Eu pago uma parte',
  empresa: 'A empresa paga',
};

function MoneyField({ label, value, onSave, disabled }) {
  const [text, setText] = useState(fmtBRL(value));
  const commit = () => {
    const t = text.trim();
    const v = t === '' ? null : Number(t.replace(/\./g, '').replace(',', '.'));
    if (v !== null && (!Number.isFinite(v) || v < 0)) return;
    if (v !== value) onSave(v);
  };
  return <label className="campo" data-off={disabled || undefined}>{label}<span className="reais"><i>R$</i><input inputMode="decimal" value={text} placeholder="0,00" disabled={disabled}
    onChange={e => setText(e.target.value)} onBlur={commit} onKeyDown={e => e.key === 'Enter' && e.currentTarget.blur()} /></span></label>;
}

function AccountEditor({ acc, data, onChange, simples }) {
  const [name, setName] = useState(acc.name);
  const [msg, setMsg] = useState('');
  const [confirma, setConfirma] = useState(false);
  const run = async (fn, ok) => {
    try { await fn(); setMsg(ok || ''); await onChange(); } catch (e) { setMsg(e.message || 'Não deu certo.'); }
  };
  const salva = (mudanca, ok) => run(() => api.updateAccount(acc.id, mudanca), ok);
  const achadas = data.found || [];
  return <section className="editor" data-prov={acc.provider}>
    <label className="campo">Nome<input value={name} maxLength={40} onChange={e => setName(e.target.value)}
      onBlur={() => name !== acc.name && salva({ name }, 'Nome salvo.')} /></label>
    <small>{subtitulo(acc)}{acc.provider === 'claude' && !acc.org ? ' · conta ainda não identificada' : ''}</small>
    {acc.provider === 'claude' && achadas.length > 0 && (!simples || !acc.org) && (!acc.org || achadas.length > 1) && <label className="campo">De onde vem o limite
      <select value={acc.org || ''} onChange={e => run(() => api.setSource(acc.id, e.target.value || null), 'Salvo.')}>
        <option value="">Ainda não sei</option>
        {acc.org && !achadas.some(f => f.org === acc.org) && <option value={acc.org}>{acc.email || 'Conta já identificada'}</option>}
        {achadas.map(f => <option key={f.org} value={f.org}>{[f.app, f.email, f.week != null && `${Math.round(f.week)}% da semana`].filter(Boolean).join(' · ')}</option>)}
      </select></label>}
    {!simples && <>
      <label className="campo">Quem paga
        <select value={acc.price_kind || 'proprio'} disabled={acc.price_unknown} onChange={e => salva({ price_kind: e.target.value }, 'Salvo.')}>
          {Object.entries(PRICE_KIND).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </select></label>
      <div className="dupla">
        <MoneyField label={acc.price_kind === 'empresa' ? 'A empresa paga por mês' : acc.price_kind === 'subsidiado' ? 'Minha parte por mês' : 'Mensalidade'}
          value={acc.price_brl} disabled={acc.price_unknown} onSave={v => salva({ price_brl: v }, 'Valor salvo.')} />
        <MoneyField label="Extras pagos neste mês" value={acc.extra_brl} disabled={acc.price_unknown} onSave={v => salva({ extra_brl: v }, 'Extras salvos.')} />
      </div>
      <label className="marca"><input type="checkbox" checked={!!acc.price_unknown} onChange={e => salva({ price_unknown: e.target.checked }, 'Salvo.')} />Não sei o valor agora</label>
      <label className="campo">Aplicativo que abre esta conta
        <select value={acc.app || ''} onChange={e => salva({ app: e.target.value || null }, 'Salvo.')}>
          <option value="">Nenhum</option>
          {data.apps.map(a => <option key={a.path} value={a.path}>{a.name}</option>)}
        </select></label>
      {acc.provider === 'claude' && acc.id !== 'principal' && (confirma
        ? <div className="acoes"><span>Tirar "{acc.name}" do painel?</span><button className="perigo" onClick={() => run(() => api.removeAccount(acc.id))}>Tirar</button><button onClick={() => setConfirma(false)}>Cancelar</button></div>
        : <button className="link" onClick={() => setConfirma(true)}>Tirar do painel</button>)}
    </>}
    {msg && <p role="status" className="msg">{msg}</p>}
  </section>;
}

export function AccountsManager({ data, reload, simples }) {
  if (!data) return <p className="nota">Procurando contas neste computador…</p>;
  return <div className="lista">
    {data.accounts.map(a => <AccountEditor key={a.id} acc={a} data={data} onChange={reload} simples={simples} />)}
    <p className="nota">As contas aparecem sozinhas quando são usadas no Claude ou no Codex deste computador. Aqui você só dá nome e valor.</p>
  </div>;
}

export function Onboarding({ data, state, reload, reloadState, onDone }) {
  const [busy, setBusy] = useState(false);
  return <main className="inicio">
    <div className="marca-topo"><img src="/brand.svg" alt="" width="26" height="26" /><strong>AI Usage</strong></div>
    <h1>Seu uso de IA, sem precisar entrar em conta nenhuma</h1>
    <p className="abre">O painel lê o que o Claude e o Codex já registram neste computador. Não pede login nem senha, e seus dados de uso não saem daqui.</p>
    <section><h2>Contas encontradas</h2><AccountsManager data={data} reload={reload} simples /></section>
    <section><h2>Limite ao vivo</h2><Limits state={state} data={data} reload={async () => { await reloadState(); await reload(); }} /></section>
    <details><summary>Usa mais de um computador?</summary><Machines reload={reloadState} /></details>
    <button className="principal" disabled={busy} onClick={async () => { setBusy(true); try { await onDone(); } finally { setBusy(false); } }}>Abrir o painel</button>
  </main>;
}
