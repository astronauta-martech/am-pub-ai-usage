import { useCallback, useEffect, useState } from 'react';
import { api } from './api';
import { since } from './Accounts';

function useAcao(reload) {
  const [msg, setMsg] = useState(''), [busy, setBusy] = useState(false);
  const run = async (fn, ok) => {
    setBusy(true);
    try { await fn(); setMsg(ok || ''); await reload?.(); } catch (e) { setMsg(e.message || 'Não deu certo.'); } finally { setBusy(false); }
  };
  return { msg, busy, run };
}

// De onde vem o limite, e a linha de status do Claude Code.
export function Limits({ state, data, reload }) {
  const { msg, busy, run } = useAcao(reload);
  const sl = state.statusline || {};
  return <div className="lista">
    <section className="editor">
      <div className="linha"><div><h4>Claude no terminal</h4>
        <p>{sl.active ? 'Ligado. Cada resposta do Claude Code atualiza o limite aqui, com o horário em que renova.'
          : 'Para quem usa o Claude Code no terminal: o limite passa a atualizar a cada resposta, com o horário em que renova.'}</p></div>
        <button className={sl.active ? '' : 'principal'} disabled={busy || (!sl.active && !sl.claude_code)} onClick={() => run(() => api.statusline(!sl.active), sl.active ? 'Desligado. Sua configuração voltou como era.' : 'Ligado. Vale a partir da próxima resposta no terminal.')}>{sl.active ? 'Desligar' : 'Ligar'}</button></div>
      {!sl.claude_code && <p className="nota">O Claude Code não foi encontrado neste computador.</p>}
      {sl.other && <p className="nota">Você já tem uma linha de status. Ela continua igual; o painel só lê junto.</p>}
      {!sl.active && sl.claude_code && <p className="nota">Muda uma opção nas configurações do Claude Code (settings.json), com cópia do arquivo anterior.</p>}
      {(msg || sl.error) && <p role="status" className="msg">{msg || sl.error}</p>}
    </section>
    <section className="editor"><h4>Aplicativo do Claude</h4>
      <p>Sempre ligado, sem configurar nada. O aplicativo anota o limite de tempos em tempos, então o número pode ter algumas horas. Ele não informa quando renova.</p></section>
    <section className="editor"><h4>ChatGPT</h4><p>Vem dos registros do Codex e atualiza a cada conversa nele.</p></section>
    {data?.old_login > 0 && <OldLogin reload={reload} />}
  </div>;
}

function OldLogin({ reload }) {
  const { msg, busy, run } = useAcao(reload);
  return <section className="editor"><div className="linha"><div><h4>Login de uma versão antiga</h4>
    <p>Uma versão anterior do painel guardou seu login neste computador. Ele não é mais usado.</p></div>
    <button disabled={busy} onClick={() => run(api.deleteOldLogin)}>Apagar</button></div>
    {msg && <p role="status" className="msg">{msg}</p>}</section>;
}

export function Machines({ reload }) {
  const [info, setInfo] = useState(null), [name, setName] = useState(''), [dir, setDir] = useState(''), [outra, setOutra] = useState(false);
  const load = useCallback(async () => {
    try {
      const m = await api.machines();
      setInfo(m); setName(n => n || m.name || '');
      setDir(d => d || m.suggestions[0]?.dir || ''); if (!m.suggestions.length) setOutra(true);
    } catch { /* tenta de novo ao reabrir */ }
  }, []);
  useEffect(() => { void load(); }, [load]);
  const { msg, busy, run } = useAcao(async () => { await load(); await reload?.(); });
  if (!info) return <p className="nota">Carregando…</p>;
  const s = info.sync;
  if (s) return <div className="lista"><section className="editor">
    <h4>Somando os computadores</h4>
    <ul className="maquinas">{(s.machines || []).map(m => <li key={m.name}><span>{m.name}{m.local ? ' (este)' : ''}</span><small>{(m.updated_at ? `atualizado ${since(m.updated_at, Date.now())}` : '')}</small></li>)}</ul>
    {s.error && <p className="msg">{s.error}</p>}
    <p className="nota caminho">{s.dir}</p>
    {(s.machines || []).length < 2 && <p>Agora faça o mesmo no outro computador, com a mesma pasta e outro nome.</p>}
    {!info.locked && <button disabled={busy} onClick={() => run(api.leaveMachines, 'Parou de somar. Os arquivos da pasta continuam lá.')}>Parar de somar</button>}
    {msg && <p role="status" className="msg">{msg}</p>}
  </section></div>;
  return <div className="lista"><section className="editor">
    <p>Escolha uma pasta que aparece em todos os seus computadores, como a do iCloud ou do Google Drive. Cada um grava ali só horário, modelo e quantidade de tokens, nunca as conversas.</p>
    <label className="campo">Nome deste computador<input value={name} maxLength={40} onChange={e => setName(e.target.value)} /></label>
    <fieldset><legend>Pasta</legend>
      {info.suggestions.map(o => <label key={o.dir} className="marca"><input type="radio" name="pasta" checked={!outra && dir === o.dir} onChange={() => { setOutra(false); setDir(o.dir); }} />{o.name}</label>)}
      <label className="marca"><input type="radio" name="pasta" checked={outra} onChange={() => { setOutra(true); setDir(''); }} />Outra pasta</label>
      {outra && <label className="campo">Caminho da pasta<input value={dir} placeholder="/Users/voce/MinhaPasta" onChange={e => setDir(e.target.value)} /></label>}
    </fieldset>
    <button className="principal" disabled={busy || !dir || !name.trim()} onClick={() => run(() => api.joinMachines(dir, name))}>Somar os computadores</button>
    {msg && <p role="status" className="msg">{msg}</p>}
  </section></div>;
}
