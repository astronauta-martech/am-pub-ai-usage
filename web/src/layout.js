// Widgets do painel: ordem, quem aparece, quem esta minimizado e quem ocupa
// a largura inteira. O layout fica no servidor (config.layout), entao vale
// para qualquer navegador ou perfil do Chrome que abrir o localhost.

export const WIDGETS = [
  { id: 'accounts', title: 'Quanto ainda dá para usar', hint: 'Limite de 5 horas e de 7 dias de cada conta' },
  { id: 'verdict', title: 'Posso trocar de modelo?', hint: 'Resposta pela janela mais apertada' },
  { id: 'burn', title: 'Ritmo agora', hint: 'Tokens por hora, por modelo, nas últimas 2 horas' },
  { id: 'usage', title: 'Consumo', hint: 'Tokens e quanto custariam pela API' },
  { id: 'quota-history', title: 'Limite nas últimas 48 horas', hint: 'Como cada janela encheu e renovou' },
  { id: 'cost', title: 'Vale a assinatura?', hint: 'Mensalidade de cada conta contra o preço de API no mês' },
  { id: 'charts', title: 'Quando você usa', hint: 'Tokens por dia, e por dia e hora' },
  { id: 'hardware', title: 'Este computador', hint: 'Processador, memória, disco, rede e bateria' },
  { id: 'system', title: 'Outros jeitos de ver', hint: 'Widget, app de mesa, barra de menu e Stream Deck' },
];

const ALL = WIDGETS.map(w => w.id);

export const PRESETS = [
  { id: 'completo', name: 'Completo', desc: 'Tudo aberto', layout: { order: ALL, hidden: [], collapsed: [], wide: ['accounts', 'cost', 'charts', 'hardware', 'system'] } },
  { id: 'limites', name: 'Limites', desc: 'Contas e ritmo, sem custo', layout: { order: ['accounts', 'verdict', 'burn', 'quota-history', 'usage'], hidden: ['cost', 'charts', 'hardware', 'system'], collapsed: [], wide: ['accounts'] } },
  { id: 'custos', name: 'Custos', desc: 'Consumo, retorno e gráficos', layout: { order: ['cost', 'usage', 'burn', 'charts', 'accounts'], hidden: ['verdict', 'quota-history', 'hardware', 'system'], collapsed: [], wide: ['cost', 'charts', 'accounts'] } },
  { id: 'minimo', name: 'Mínimo', desc: 'Só o limite das contas', layout: { order: ['accounts'], hidden: ALL.filter(i => i !== 'accounts'), collapsed: [], wide: ['accounts'] } },
];

// Quem fica sozinho numa linha ocupa a linha: sem buraco na grade.
export function fullWidth(visible, wide) {
  const cheios = new Set(visible.filter(id => wide.includes(id)));
  let sozinho = null;
  for (const id of visible) {
    if (cheios.has(id)) { if (sozinho) cheios.add(sozinho); sozinho = null; }
    else sozinho = sozinho ? null : id;
  }
  if (sozinho) cheios.add(sozinho);
  return cheios;
}

export function normalizeLayout(raw) {
  const base = PRESETS[0].layout;
  const l = raw && typeof raw === 'object' ? raw : base;
  const order = (l.order || []).filter(id => ALL.includes(id));
  for (const id of ALL) if (!order.includes(id)) order.push(id);
  const pick = k => (Array.isArray(l[k]) ? l[k] : base[k]).filter(id => ALL.includes(id));
  return { order, hidden: pick('hidden'), collapsed: pick('collapsed'), wide: pick('wide'), preset: l.preset ?? (raw ? null : 'completo') };
}

export const PERIODS = [
  ['dia', 'Hoje'],
  ['24h', '24 horas'],
  ['7d', '7 dias'],
  ['semana', 'Esta semana'],
  ['mes', 'Este mês'],
  ['geral', 'Total'],
];
