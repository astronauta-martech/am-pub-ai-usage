import { useEffect, useState } from 'react';

// Tema: 'auto' segue o computador. As cores vivem em app.css; aqui so' as que
// o Chart.js precisa receber prontas (ele nao le variavel de CSS).
const CORES = {
  claro: { claude: '#d4622a', codex: '#0f8f74', texto: '#55538e', fio: 'rgba(5,2,89,.10)', fundo: '#ffffff', tinta: '#050259' },
  escuro: { claude: '#d97a45', codex: '#22a583', texto: '#a6a9b4', fio: 'rgba(255,255,255,.10)', fundo: '#15171c', tinta: '#f2f3f5' },
};
const midia = window.matchMedia('(prefers-color-scheme: dark)');

export function useTheme(escolha = 'auto') {
  const [sistema, setSistema] = useState(midia.matches);
  useEffect(() => {
    const muda = e => setSistema(e.matches);
    midia.addEventListener('change', muda);
    return () => midia.removeEventListener('change', muda);
  }, []);
  const tema = escolha === 'claro' || escolha === 'escuro' ? escolha : sistema ? 'escuro' : 'claro';
  useEffect(() => { document.documentElement.dataset.tema = tema; }, [tema]);
  return { tema, cor: CORES[tema] };
}
