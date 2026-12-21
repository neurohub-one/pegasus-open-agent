// Temas como troca de variáveis CSS. O Preto vem embutido; o Branco só é baixado quando ativado.

export type Theme = 'padrao' | 'branco';
export const THEMES: { id: Theme; label: string }[] = [
  { id: 'padrao', label: 'Preto' },
  { id: 'branco', label: 'Branco' },
];

const KEY = 'pegasus.tema';
const loaders: Record<Theme, (() => Promise<unknown>) | null> = {
  padrao: null,
  branco: () => import('./themes/branco.css'),
};
const loaded = new Set<Theme>(['padrao']);

export function savedTheme(): Theme {
  try {
    const t = localStorage.getItem(KEY);
    return t === 'branco' ? 'branco' : 'padrao';
  } catch {
    return 'padrao';
  }
}

export async function applyTheme(theme: Theme): Promise<void> {
  const load = loaders[theme];
  if (load && !loaded.has(theme)) {
    await load();
    loaded.add(theme);
  }
  document.documentElement.dataset.theme = theme;
  try {
    localStorage.setItem(KEY, theme);
  } catch {
    // sem localStorage: a troca vale só nesta janela
  }
}
