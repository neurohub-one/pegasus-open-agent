// Temas como troca de variáveis CSS. O tema padrão vem embutido; o tema dev só é baixado quando ativado.

export type Theme = 'padrao' | 'dev';
export const THEMES: { id: Theme; label: string }[] = [
  { id: 'padrao', label: 'Padrão' },
  { id: 'dev', label: 'Dev' },
];

const KEY = 'pegasus.tema';
const loaders: Record<Theme, (() => Promise<unknown>) | null> = {
  padrao: null,
  dev: () => import('./themes/dev.css'),
};
const loaded = new Set<Theme>(['padrao']);

export function savedTheme(): Theme {
  try {
    const t = localStorage.getItem(KEY);
    return t === 'dev' ? 'dev' : 'padrao';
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
