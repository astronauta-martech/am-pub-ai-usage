import { useState } from 'react';
import { fmtTokens } from '../format';

const DAYS = ['Dom', 'Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb'];
const ORDEM = [1, 2, 3, 4, 5, 6, 0]; // segunda a domingo
const HORAS = [...Array(24).keys()];

// Uma cor so', do claro ao escuro: responde "quando eu uso mais". A divisao por
// ferramenta esta' no filtro acima e na linha de detalhe.
export default function HeatmapChart({ claude = [], chatgpt = [], provider }) {
  const [sel, setSel] = useState(null);
  const pega = (rows, d, h) => rows.find(r => r.dow === d && r.hour === h)?.avg_tokens || 0;
  const cel = (d, h) => { const a = pega(claude || [], d, h), b = pega(chatgpt || [], d, h); return { d, h, a, b, t: a + b }; };
  const todas = ORDEM.flatMap(d => HORAS.map(h => cel(d, h)));
  const max = Math.max(...todas.map(c => c.t));
  if (!max) return <p className="nota">Ainda sem histórico suficiente.</p>;
  const pico = todas.reduce((m, c) => (c.t > m.t ? c : m));
  const c = sel || pico;
  return <div className="calor" data-prov={provider === 'claude' ? 'claude' : provider === 'chatgpt' ? 'codex' : undefined} onMouseLeave={() => setSel(null)}>
    <p className="calor-detalhe"><strong>{sel ? '' : 'Pico: '}{DAYS[c.d]}, {c.h}h às {c.h + 1}h</strong> {c.t ? [c.a && `Claude ${fmtTokens(c.a)}`, c.b && `ChatGPT ${fmtTokens(c.b)}`].filter(Boolean).join(' · ') : 'sem uso'}</p>
    <div className="calor-grade" role="img" aria-label={`Uso por dia e hora. Pico: ${DAYS[pico.d]} às ${pico.h}h, ${fmtTokens(pico.t)} tokens em média.`}>
      {ORDEM.map(d => [<span key={d} className="calor-dia">{DAYS[d]}</span>, ...HORAS.map(h => {
        const x = todas.find(k => k.d === d && k.h === h);
        return <i key={`${d}-${h}`} data-sel={c.d === d && c.h === h || undefined} style={{ '--forca': x.t ? `${Math.round(14 + 86 * Math.sqrt(x.t / max))}%` : '0%' }} onMouseEnter={() => setSel(x)} onClick={() => setSel(x)} />;
      })])}
      <span />{HORAS.map(h => <span key={h} className="calor-hora">{h % 6 === 0 ? `${h}h` : ''}</span>)}
    </div>
  </div>;
}
