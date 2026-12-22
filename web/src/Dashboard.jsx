import { useCallback, useEffect, useState } from 'react';
import { Chart, registerables } from 'chart.js';
import { Bar, Line } from 'react-chartjs-2';
import { api } from './api';
import { fmtTokens, fmtMoney } from './format';
import HeatmapChart from './components/HeatmapChart';
import './app.css';
import Hardware, { useHardware } from './Hardware';
import { AccountCard, AccountsManager, Onboarding, PRICE_KIND, janela } from './Accounts';
import { Limits, Machines } from './Connections';
import { WIDGETS, PRESETS, PERIODS, normalizeLayout, fullWidth } from './layout';
import { useTheme } from './theme';
Chart.register(...registerables);

const money = v => v == null ? '–' : fmtMoney(v, 'BRL');
const REPO = 'https://github.com/astronauta-martech/ai-usage';
const PERIOD_LABEL = Object.fromEntries(PERIODS);
const pctDe = (v, total) => `${total ? Math.round(v / total * 100) : 0}%`;

function Split({ a = 0, b = 0, unidade = '' }) {
  const total = a + b;
  return <div className="split-bloco">
    <div className="split" role="img" aria-label={`Claude ${pctDe(a, total)}, ChatGPT ${pctDe(b, total)}`}>
      {a > 0 && <i data-prov="claude" style={{ flexGrow: a }} />}{b > 0 && <i data-prov="codex" style={{ flexGrow: b }} />}</div>
    <div className="legenda"><span data-prov="claude">Claude {fmtTokens(a)}{unidade} · {pctDe(a, total)}</span><span data-prov="codex">ChatGPT {fmtTokens(b)}{unidade} · {pctDe(b, total)}</span></div>
  </div>;
}

function Modelos({ rows, valor }) {
  const max = Math.max(1, ...rows.map(r => r.tokens));
  return <ul className="modelos">{rows.map(r => <li key={`${r.provider}-${r.model}`} data-prov={r.provider}>
    <span className="nome">{r.model}</span><span className="num">{valor(r)}</span>
    <div className="meter"><i style={{ width: `${r.tokens / max * 100}%` }} /></div></li>)}</ul>;
}

function Tabela({ cab, linhas }) {
  return <details className="tabela"><summary>Ver em tabela</summary><table><thead><tr>{cab.map(c => <th key={c}>{c}</th>)}</tr></thead>
    <tbody>{linhas.map((l, i) => <tr key={i}>{l.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody></table></details>;
}

const opcoes = cor => ({
  responsive: true, maintainAspectRatio: false, animation: false,
  interaction: { mode: 'index', intersect: false },
  plugins: { legend: { align: 'start', labels: { color: cor.texto, usePointStyle: true, boxWidth: 8, boxHeight: 8 } },
    tooltip: { backgroundColor: cor.tinta, titleColor: cor.fundo, bodyColor: cor.fundo, padding: 10, cornerRadius: 6 } },
  scales: { x: { ticks: { color: cor.texto, maxTicksLimit: 8, maxRotation: 0 }, grid: { display: false }, border: { color: cor.fio } },
    y: { ticks: { color: cor.texto, maxTicksLimit: 5, callback: fmtTokens }, grid: { color: cor.fio }, border: { display: false } } },
});

// So' aparece quando ha algo que a pessoa precisa saber.
function Avisos({ state, offline }) {
  const items = [];
  if (offline) items.push({ tom: 'atencao', text: 'O painel local parou de responder. Os números abaixo são os últimos recebidos.' });
  if (state.update?.available) items.push({ text: `Versão ${state.update.latest} disponível (a sua é a ${state.update.current}).`, href: state.update.url });
  return items.length > 0 && <section className="avisos" aria-live="polite">{items.map(it => <p key={it.text} data-tom={it.tom}>{it.text} {it.href && <a href={it.href} target="_blank" rel="noreferrer">Ver o que mudou</a>}</p>)}</section>;
}

const VEREDITO = { SEGURO: ['ok', '✓ Pode'], ATENCAO: ['atencao', '● Com cuidado'], RISCO: ['fim', '▲ Melhor não'], INDETERMINADO: ['', 'Sem dados ainda'] };
function Verdict({ sw, intended, onHours, saving }) {
  const [nivel, rotulo] = VEREDITO[sw.verdict] || VEREDITO.INDETERMINADO;
  return <div className="veredito" data-nivel={nivel}>
    <strong>{rotulo}</strong><p>{sw.message}</p>
    <div className="horas"><span>Pretendo trabalhar mais</span><div className="abas">{[.5, 1, 2, 3, 4].map(h => <button key={h} aria-pressed={intended === h} onClick={() => onHours(h)} disabled={saving}>{String(h).replace('.', ',')}h</button>)}</div></div>
    <p className="nota">{sw.dominant_model ? `Em uso agora: ${sw.dominant_model}` : 'Sem uso recente'}{sw.target_label ? ` · troca para: ${sw.target_label}` : ''}{sw.factor_estimated ? ' · gasto do outro modelo é estimado' : sw.factor ? ` · gasta ${sw.factor}× o atual` : ''}</p>
  </div>;
}

function SystemLinks({ update }) {
  return <>
    <ul className="links">
      <li><a href="/widget" target="_blank" rel="noreferrer">Widget</a><small>Janela pequena, só com o limite</small></li>
      <li><a href={`${REPO}/releases`} target="_blank" rel="noreferrer">App de mesa</a><small>Mac, Windows e Linux</small></li>
      <li><a href={`${REPO}/tree/main/native-mac`} target="_blank" rel="noreferrer">Barra de menu do Mac</a><small>O limite ao lado do relógio</small></li>
      <li><a href={`${REPO}/tree/main/streamdeck`} target="_blank" rel="noreferrer">Stream Deck</a><small>Teclas e botões giratórios</small></li>
      <li><a href={REPO} target="_blank" rel="noreferrer">Código aberto</a><small>{update?.current ? `Versão ${update.current}` : 'Licença MIT'}</small></li>
    </ul></>;
}

function Sobre({ state }) {
  return <div className="lista texto">
    <h3>Seus dados</h3>
    <p>O painel roda neste computador e lê só o que o Claude e o Codex já gravam nele. Não tem login, não abre senha nem chave de acesso e não envia seu uso para lugar nenhum.</p>
    <p>Ele acessa a internet para duas coisas públicas: a cotação do dólar e o aviso de versão nova.</p>
    <h3>Como a conta é feita</h3>
    <p>Tokens vêm dos registros locais e incluem cache. O raciocínio já faz parte da saída e não é somado de novo.</p>
    <p>"Se fosse API" é o que os mesmos tokens custariam pelas tarifas padrão, em dólar, convertidas pelo câmbio do dia. É uma estimativa, não uma fatura. No ChatGPT ficam de fora ferramentas, escrita de cache não registrada e o adicional Fast; conversas, voz e imagens fora do Codex não são medidas.</p>
    <p>Preços conferidos em 05/09/2026: {Object.keys(state.chatgpt?.pricing?.models || {}).map((m, i) => <span key={m}>{i ? ', ' : ''}<a href={`https://developers.openai.com/api/docs/models/${m}`} target="_blank" rel="noreferrer">{m}</a></span>)}. Modelo sem preço publicado aparece sem valor.</p>
    <p><a href="https://chatgpt.com/codex/settings/usage" target="_blank" rel="noreferrer">Uso do Codex</a> · <a href="https://platform.openai.com/usage" target="_blank" rel="noreferrer">Custos da API da OpenAI</a></p>
    <h3>Outros jeitos de ver</h3>
    <SystemLinks update={state.update} />
  </div>;
}

function UsageWidget({ usage, fx, period, setPeriod, scope, setScope, multiMachine }) {
  const c = usage?.claude || {}, o = usage?.codex || {};
  const rows = [...(c.by_model || []).map(m => ({ model: m.model, tokens: m.tokens, cost: m.cost_brl, provider: 'claude' })),
    ...(o.by_model || []).map(m => ({ model: m.model, tokens: m.tokens, cost: m.unpriced_tokens || !fx ? null : m.equivalent_usd * fx, provider: 'codex' }))]
    .filter(r => r.tokens > 0).sort((a, b) => b.tokens - a.tokens);
  return <>
    <div className="abas">{PERIODS.map(([id, l]) => <button key={id} aria-pressed={period === id} onClick={() => setPeriod(id)}>{l}</button>)}</div>
    {multiMachine && <div className="abas">{[['local', 'Este computador'], ['all', 'Todos']].map(([id, l]) => <button key={id} aria-pressed={scope === id} onClick={() => setScope(id)}>{l}</button>)}</div>}
    {!usage ? <p className="nota">Somando…</p> : !rows.length ? <p className="nota">Nenhum uso neste período.</p> : <>
      <div className="numeros"><div><small>Tokens · {PERIOD_LABEL[period].toLowerCase()}</small><b>{fmtTokens(usage.total_tokens)}</b></div>
        <div><small>Se fosse API{o.unpriced_tokens ? ' (parcial)' : ''}</small><b>{money(usage.total_brl)}</b></div></div>
      <Split a={c.total_tokens || 0} b={o.total_tokens || 0} />
      <Modelos rows={rows.slice(0, 6)} valor={r => `${fmtTokens(r.tokens)} · ${money(r.cost)}`} />
      {rows.length > 6 && <Tabela cab={['Modelo', 'Tokens', 'Se fosse API']} linhas={rows.map(r => [r.model, fmtTokens(r.tokens), money(r.cost)])} />}
    </>}
  </>;
}

function ReturnCard({ r, now }) {
  const hoje = new Date(now), dias = new Date(hoje.getFullYear(), hoje.getMonth() + 1, 0).getDate();
  const proj = r.equivalent_brl != null && hoje.getDate() >= 3 ? r.equivalent_brl / hoje.getDate() * dias : null;
  const quem = r.price_unknown || r.price_brl == null ? null : PRICE_KIND[r.price_kind];
  return <article className="conta" data-prov={r.provider}>
    <header><h3>{r.name}</h3><small>{quem || 'Valor não informado'}</small></header>
    <div className="grande">{r.ratio == null ? money(r.equivalent_brl) : `${r.ratio.toFixed(1).replace('.', ',')}×`}<small>{r.ratio == null ? ' se fosse API' : ' o valor pago'}</small></div>
    <dl>{r.ratio != null && <div><dt>Se fosse API</dt><dd>{money(r.equivalent_brl)}</dd></div>}
      <div><dt>{r.price_kind === 'subsidiado' ? 'Minha parte' : 'Mensalidade'}</dt><dd>{r.price_unknown || r.price_brl == null ? 'não informada' : money(r.price_brl)}</dd></div>
      {r.extras_brl > 0 && <div><dt>Extras</dt><dd>{money(r.extras_brl)}</dd></div>}
      <div><dt>Uso no mês</dt><dd>{fmtTokens(r.tokens)} tokens</dd></div>
      {r.terminal_tokens > 0 && <div><dt>Desses, no terminal</dt><dd>{fmtTokens(r.terminal_tokens)}</dd></div>}
      {proj != null && proj > 0 && <div><dt>Fecha o mês perto de</dt><dd>{money(proj)}</dd></div>}</dl>
  </article>;
}

function CostWidget({ returns, now, accounts, onTerminal, onOpenAccounts }) {
  if (!returns) return <p className="nota">Calculando…</p>;
  const claudeAccs = (accounts || []).filter(a => a.provider === 'claude');
  return <>
    <div className="contas">{returns.accounts.map(r => <ReturnCard key={r.id} r={r} now={now} />)}</div>
    <p className="nota">{returns.total_paid_brl ? `No total, você paga ${money(returns.total_paid_brl)} e usou o equivalente a ${money(returns.total_equivalent_brl)} de API neste mês. ` : ''}
      {returns.unknown?.tokens > 0 ? `${fmtTokens(returns.unknown.tokens)} tokens são de uma conta que não está no painel. ` : ''}
      <button className="link" onClick={onOpenAccounts}>Editar valores</button></p>
    {claudeAccs.length > 1 && <label className="campo curto">Sessões do terminal contam para
      <select value={returns.terminal_account} onChange={e => onTerminal(e.target.value)}>{claudeAccs.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}</select></label>}
  </>;
}

function BurnWidget({ state, cg }) {
  const burn = [...Object.entries(state.burn_tokph || {}).map(([model, tokens]) => ({ model, tokens, provider: 'claude' })),
    ...Object.entries(cg.burn_by_model || {}).map(([model, tokens]) => ({ model, tokens, provider: 'codex' }))].filter(r => r.tokens > 0).sort((a, b) => b.tokens - a.tokens);
  if (!burn.length) return <p className="nota">Sem uso nas últimas 2 horas.</p>;
  const soma = p => burn.filter(r => r.provider === p).reduce((a, r) => a + r.tokens, 0);
  return <><div className="numeros"><div><small>Tokens por hora</small><b>{fmtTokens(soma('claude') + soma('codex'))}</b></div></div>
    <Split a={soma('claude')} b={soma('codex')} /><Modelos rows={burn.slice(0, 6)} valor={r => `${fmtTokens(r.tokens)}/h`} /></>;
}

const dia = d => d.slice(5).split('-').reverse().join('/');
function ChartsWidget({ history, cg, cor, now }) {
  const [provider, setProvider] = useState('both');
  const daily = history?.daily || [], od = cg.daily || [];
  const dates = [...new Set([...daily, ...od].map(d => d.day))].filter(d => new Date(d + 'T12:00:00').getTime() >= now - 30 * 86400000).sort().slice(-30);
  const a = dates.map(d => daily.find(r => r.day === d)?.tokens || 0), b = dates.map(d => od.find(r => r.day === d)?.tokens || 0);
  const showA = provider !== 'chatgpt', showB = provider !== 'claude';
  const base = opcoes(cor), serie = { stack: 't', borderColor: cor.fundo, borderWidth: { top: 2 }, borderRadius: 4, maxBarThickness: 22 };
  return <>
    <div className="abas">{[['both', 'Tudo'], ['claude', 'Claude'], ['chatgpt', 'ChatGPT']].map(([id, label]) => <button key={id} aria-pressed={provider === id} onClick={() => setProvider(id)}>{label}</button>)}</div>
    <div className="par"><div><h3>Tokens por dia, últimos 30 dias</h3><div className="grafico"><Bar options={{ ...base, scales: { x: { ...base.scales.x, stacked: true }, y: { ...base.scales.y, stacked: true } }, plugins: { ...base.plugins, tooltip: { ...base.plugins.tooltip, callbacks: { label: t => ` ${t.dataset.label}: ${fmtTokens(t.raw)}` } } } }}
      data={{ labels: dates.map(dia), datasets: [...(showA ? [{ label: 'Claude', data: a, backgroundColor: cor.claude, ...serie }] : []), ...(showB ? [{ label: 'ChatGPT', data: b, backgroundColor: cor.codex, ...serie }] : [])] }} /></div>
      <Tabela cab={['Dia', 'Claude', 'ChatGPT']} linhas={dates.map((d, i) => [dia(d), fmtTokens(a[i]), fmtTokens(b[i])]).reverse()} /></div>
      <div><h3>Média por dia da semana e hora</h3><HeatmapChart claude={showA ? history?.heatmap : []} chatgpt={showB ? cg.heatmap : []} provider={provider} /></div></div>
  </>;
}

function QuotaHistoryWidget({ state, history, cg, cor }) {
  const base = opcoes(cor);
  const quando = v => new Date(v).toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
  const linha = (label, data, color, i) => ({ label, data, borderColor: color, backgroundColor: color, borderWidth: 2, borderDash: i ? [5, 4] : [], pointRadius: data.length < 40 ? 3 : 0, pointHoverRadius: 5, stepped: 'before' });
  const sets = (state.quotas || []).filter(q => q.provider === 'claude').map((q, i) => linha(`Claude · ${janela(q)}`,
    (history?.snapshots || []).filter(r => r.window === q.source_key).map(r => ({ x: +new Date(r.ts), y: r.utilization })), cor.claude, i));
  const rows = (cg.limit_history || []).flatMap(s => s.limits.flatMap(l => ['primary', 'secondary'].filter(k => l[k]).map(k => ({ key: `${l.id}-${k}`, x: +new Date(s.ts), y: l[k].used_percent }))));
  (cg.limits || []).flatMap(l => ['primary', 'secondary'].filter(k => l[k]).map(k => [`${l.id}-${k}`, `ChatGPT · ${janela({ product: l.name, window_hours: l[k].window_minutes / 60 })}`]))
    .forEach(([key, label], i) => sets.push(linha(label, rows.filter(r => r.key === key), cor.codex, i)));
  const vivos = sets.filter(s => s.data.length);
  if (!vivos.length) return <p className="nota">O gráfico começa a se formar conforme as leituras chegam.</p>;
  return <><div className="grafico"><Line options={{ ...base, interaction: { mode: 'nearest', axis: 'x', intersect: false }, scales: { x: { ...base.scales.x, type: 'linear', ticks: { ...base.scales.x.ticks, maxTicksLimit: 5, callback: quando } }, y: { ...base.scales.y, min: 0, max: 100, ticks: { ...base.scales.y.ticks, callback: v => `${v}%` } } },
    plugins: { ...base.plugins, legend: { ...base.plugins.legend, labels: { ...base.plugins.legend.labels, pointStyle: 'line', boxWidth: 26, pointStyleWidth: 26, generateLabels: c => Chart.defaults.plugins.legend.labels.generateLabels(c).map(l => ({ ...l, lineDash: c.data.datasets[l.datasetIndex].borderDash })) } }, tooltip: { ...base.plugins.tooltip, callbacks: { title: t => t[0] ? quando(t[0].parsed.x) : '', label: t => ` ${t.dataset.label}: ${Math.round(t.parsed.y)}%` } } } }} data={{ datasets: vivos }} /></div>
    <Tabela cab={['Leitura', 'Janela', 'Usado']} linhas={vivos.flatMap(s => s.data.map(d => [d.x, s.label, d.y])).sort((p, q) => q[0] - p[0]).slice(0, 40).map(([x, l, y]) => [quando(x), l, `${Math.round(y)}%`])} /></>;
}

function WidgetFrame({ w, layout, cheio, editing, onChange, children, extra }) {
  const collapsed = layout.collapsed.includes(w.id), wide = layout.wide.includes(w.id);
  const toggle = key => {
    const set = new Set(layout[key]);
    if (!set.delete(w.id)) set.add(w.id);
    onChange({ ...layout, [key]: [...set], preset: null });
  };
  const move = d => {
    const vis = layout.order.filter(id => !layout.hidden.includes(id));
    const i = vis.indexOf(w.id), j = i + d;
    if (j < 0 || j >= vis.length) return;
    const order = [...layout.order], a = order.indexOf(vis[i]), b = order.indexOf(vis[j]);
    [order[a], order[b]] = [order[b], order[a]];
    onChange({ ...layout, order, preset: null });
  };
  return <section className="bloco" data-cheio={cheio || undefined} data-fechado={collapsed || undefined} data-widget={w.id}>
    <div className="bloco-topo" data-editando={editing || undefined}><h2>{w.title}</h2>{!editing && !collapsed && extra}
      <div className="ferramentas">{editing && <>
        <button aria-label={`Subir ${w.title}`} title="Subir" onClick={() => move(-1)}>↑</button>
        <button aria-label={`Descer ${w.title}`} title="Descer" onClick={() => move(1)}>↓</button>
        <button onClick={() => toggle('wide')}>{wide ? 'Metade' : 'Inteira'}</button>
        <button onClick={() => toggle('hidden')}>Esconder</button></>}
        <button className="fecha" aria-label={collapsed ? `Abrir ${w.title}` : `Recolher ${w.title}`} aria-expanded={!collapsed} onClick={() => toggle('collapsed')}>{collapsed ? '+' : '−'}</button></div>
    </div>
    {!collapsed && <div className="bloco-corpo">{children}</div>}
  </section>;
}

function Tela({ layout, onChange, theme, onTheme }) {
  return <div className="lista">
    <h3>Aparência</h3>
    <div className="abas">{[['auto', 'Igual ao computador'], ['claro', 'Claro'], ['escuro', 'Escuro']].map(([id, l]) => <button key={id} aria-pressed={theme === id} onClick={() => onTheme(id)}>{l}</button>)}</div>
    <h3>Modelos de tela</h3>
    <div className="modelos-tela">{PRESETS.map(p => <button key={p.id} aria-pressed={layout.preset === p.id} onClick={() => onChange({ ...p.layout, preset: p.id })}><strong>{p.name}</strong><small>{p.desc}</small></button>)}</div>
    <h3>O que aparece</h3>
    {layout.order.map(id => { const w = WIDGETS.find(x => x.id === id); return <label key={id} className="marca"><input type="checkbox" checked={!layout.hidden.includes(id)} onChange={() => { const s = new Set(layout.hidden); if (!s.delete(id)) s.add(id); onChange({ ...layout, hidden: [...s], preset: null }); }} /><span>{w.title}<small>{w.hint}</small></span></label>; })}
    <p className="nota">Para mudar ordem e largura, use "Arrumar tela" no topo.</p>
  </div>;
}

const ABAS = [['contas', 'Contas'], ['limite', 'Limite'], ['computadores', 'Computadores'], ['tela', 'Tela'], ['sobre', 'Sobre']];
function Drawer({ onClose, tab, setTab, accounts, reloadAccounts, reloadState, layout, setLayout, state, save }) {
  useEffect(() => {
    const sai = e => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', sai);
    return () => window.removeEventListener('keydown', sai);
  }, [onClose]);
  return <div className="fundo" onClick={onClose}><aside className="gaveta" role="dialog" aria-modal="true" aria-label="Configurações" onClick={e => e.stopPropagation()}>
    <header><h2>Configurações</h2><button onClick={onClose} aria-label="Fechar" autoFocus>✕</button></header>
    <nav className="abas">{ABAS.map(([id, l]) => <button key={id} aria-pressed={tab === id} onClick={() => setTab(id)}>{l}</button>)}</nav>
    <div className="gaveta-corpo">
      {tab === 'contas' && <AccountsManager data={accounts} reload={reloadAccounts} />}
      {tab === 'limite' && <Limits state={state} data={accounts} reload={async () => { await reloadState(); await reloadAccounts(); }} />}
      {tab === 'computadores' && <Machines reload={reloadState} />}
      {tab === 'tela' && <Tela layout={layout} onChange={setLayout} theme={state.config.theme || 'auto'} onTheme={theme => save({ theme })} />}
      {tab === 'sobre' && <Sobre state={state} />}
    </div>
  </aside></div>;
}

export default function Dashboard() {
  const [state, setState] = useState(null), [history, setHistory] = useState(null);
  const [usage, setUsage] = useState(null), [accounts, setAccounts] = useState(null);
  const [returns, setReturns] = useState(null);
  const [now, setNow] = useState(() => Date.now()), [error, setError] = useState(false);
  const [period, setPeriod] = useState(() => { try { return localStorage.getItem('aiu.period') || 'dia'; } catch { return 'dia'; } });
  const [scope, setScope] = useState('local');
  const [busy, setBusy] = useState(false), [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState('');
  const [drawer, setDrawer] = useState(false), [tab, setTab] = useState('contas');
  const [editing, setEditing] = useState(false);
  const [localLayout, setLocalLayout] = useState(null);
  const { cor } = useTheme(state?.config?.theme);

  const loadState = useCallback(async () => { try { setState(await api.state()); setError(false); } catch { setError(true); } }, []);
  const loadAccounts = useCallback(async () => { try { setAccounts(await api.accounts()); } catch { /* preserva */ } }, []);
  const loadHistory = useCallback(async () => { try { setHistory(await api.history()); } catch { /* preserva */ } }, []);
  const onboarding = accounts && !accounts.onboarded;
  useEffect(() => {
    void loadState(); void loadHistory();
    const a = setInterval(loadState, 10000), b = setInterval(loadHistory, 60000), c = setInterval(() => setNow(Date.now()), 5000);
    return () => { clearInterval(a); clearInterval(b); clearInterval(c); };
  }, [loadState, loadHistory]);
  useEffect(() => {
    void loadAccounts();
    const t = setInterval(loadAccounts, drawer || onboarding ? 4000 : 15000);
    return () => clearInterval(t);
  }, [loadAccounts, drawer, onboarding]);
  useEffect(() => {
    let alive = true;
    const load = () => api.usage(period, scope).then(u => alive && setUsage(u)).catch(() => {});
    load();
    const t = setInterval(load, 30000);
    try { localStorage.setItem('aiu.period', period); } catch { /* sem storage */ }
    return () => { alive = false; clearInterval(t); };
  }, [period, scope]);
  const precos = accounts?.accounts?.map(a => `${a.id}|${a.org}|${a.price_brl}|${a.extra_brl}|${a.price_unknown}|${a.price_kind}`).join(',');
  useEffect(() => {
    let alive = true;
    const load = () => api.returns().then(r => alive && setReturns(r)).catch(() => {});
    load();
    const t = setInterval(load, 60000);
    return () => { alive = false; clearInterval(t); };
  }, [precos]);
  useEffect(() => { if (!notice) return undefined; const t = setTimeout(() => setNotice(''), 8000); return () => clearTimeout(t); }, [notice]);

  const layout = normalizeLayout(localLayout ?? state?.config?.layout);
  const visible = layout.order.filter(id => !layout.hidden.includes(id));
  const hw = useHardware(visible.includes('hardware') && !layout.collapsed.includes('hardware') && !!state && !onboarding);
  const fecha = useCallback(() => setDrawer(false), []);

  async function setLayout(next) {
    setLocalLayout(next);
    try { await api.setConfig({ layout: next }); setState(await api.state()); setLocalLayout(null); } catch { /* fica local */ }
  }
  async function refresh() {
    setBusy(true);
    try { await api.refresh(); await loadState(); await loadHistory(); await loadAccounts(); } catch { setNotice('Não consegui atualizar agora.'); } finally { setBusy(false); }
  }
  async function save(values) { setSaving(true); try { await api.setConfig(values); await loadState(); } catch { setNotice('Não consegui salvar.'); } finally { setSaving(false); } }
  async function openApp(acc) { try { await api.openApp(acc.id); } catch (e) { setNotice(e.message); } }
  const abre = t => { setTab(t); setDrawer(true); };

  if (!state || !accounts) return <main className="inicio"><p role="status">{error ? 'O painel local não está respondendo. Confira se ele está aberto.' : 'Lendo os registros deste computador…'}</p></main>;
  if (onboarding) return <Onboarding data={accounts} state={state} reload={loadAccounts} reloadState={loadState} onDone={async () => { await api.onboarded(true); await loadAccounts(); }} />;

  const cg = state.chatgpt || {}, fx = state.config.usd_brl, accs = accounts.accounts;
  const content = {
    accounts: () => <div className="contas">{accs.map(a => <AccountCard key={a.id} acc={a} now={now} onOpen={openApp} onConfig={() => abre('contas')} />)}</div>,
    verdict: () => state.switch ? <Verdict sw={state.switch} intended={state.config.intended_hours} onHours={h => save({ intended_hours: h })} saving={saving} /> : <p className="nota">Aparece depois da primeira leitura do limite.</p>,
    burn: () => <BurnWidget state={state} cg={cg} />,
    usage: () => <UsageWidget usage={usage} fx={fx} period={period} setPeriod={setPeriod} scope={scope} setScope={setScope} multiMachine={!!state.machines} />,
    cost: () => <CostWidget returns={returns} now={now} accounts={accs} onOpenAccounts={() => abre('contas')} onTerminal={async id => { await api.setTerminal(id); setReturns(await api.returns()); }} />,
    charts: () => <ChartsWidget history={history} cg={cg} cor={cor} now={now} />,
    'quota-history': () => <QuotaHistoryWidget state={state} history={history} cg={cg} cor={cor} />,
    hardware: () => <Hardware hw={hw} />,
    system: () => <SystemLinks update={state.update} />,
  };
  const extras = { accounts: <button className="link" onClick={() => abre('limite')}>De onde vem</button> };
  const cheios = fullWidth(visible, layout.wide);

  return <>
    <header className="barra">
      <div className="marca-topo"><img src="/brand.svg" alt="" width="22" height="22" /><strong>AI Usage</strong></div>
      <span className="status" role="status">{notice || (error ? 'Sem conexão com o painel' : '')}</span>
      <button onClick={refresh} disabled={busy}>{busy ? 'Lendo…' : 'Atualizar'}</button>
      <button className="so-largo" onClick={() => setEditing(e => !e)} aria-pressed={editing}>{editing ? 'Concluir' : 'Arrumar tela'}</button>
      <button className="engrenagem" onClick={() => setDrawer(true)} aria-label="Configurações"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"/><circle cx="12" cy="12" r="3"/></svg><span>Configurações</span></button>
    </header>
    <main className="pagina">
      <Avisos state={state} offline={error} />
      <div className="grade">{visible.map(id => { const w = WIDGETS.find(x => x.id === id); return <WidgetFrame key={id} w={w} layout={layout} cheio={cheios.has(id)} editing={editing} onChange={setLayout} extra={extras[id]}>{content[id]()}</WidgetFrame>; })}</div>
      <footer className="rodape">Tudo lido neste computador. Nada é enviado.{fx ? ` Dólar a ${money(fx)}.` : ''}</footer>
    </main>
    {drawer && <Drawer onClose={fecha} tab={tab} setTab={setTab} accounts={accounts} reloadAccounts={loadAccounts} reloadState={loadState} layout={layout} setLayout={setLayout} state={state} save={save} />}
  </>;
}
