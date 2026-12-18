// Editor de código (Monaco, o mesmo do VS Code), carregado só quando a tela Terminal e editor abre.
// Sem CDN: tudo vai empacotado em static/nova. Só o worker básico e as linguagens mais comuns.
import type * as MonacoNs from 'monaco-editor/editor/editor.api';

let carregando: Promise<typeof MonacoNs> | null = null;

const EXTENSOES: Record<string, string> = {
  py: 'python', js: 'javascript', jsx: 'javascript', mjs: 'javascript', ts: 'typescript', tsx: 'typescript',
  json: 'json', md: 'markdown', html: 'html', css: 'css', yml: 'yaml', yaml: 'yaml', ps1: 'powershell',
  sql: 'sql', sh: 'shell', xml: 'xml', toml: 'ini', ini: 'ini', rs: 'rust', go: 'go', java: 'java',
};

/** Linguagem pelo nome do arquivo ('plaintext' se não conhecer). */
export function linguagemDe(caminho: string): string {
  const ext = caminho.toLowerCase().split('.').pop() || '';
  return caminho.includes('.') ? EXTENSOES[ext] || 'plaintext' : 'plaintext';
}

export function carregarMonaco(): Promise<typeof MonacoNs> {
  if (!carregando) {
    carregando = (async () => {
      const [monaco, worker] = await Promise.all([
        import('monaco-editor/editor/editor.api'),
        import('monaco-editor/editor/editor.worker.js?worker'),
        import('monaco-editor/languages/definitions/python/register.js'),
        import('monaco-editor/languages/definitions/javascript/register.js'),
        import('monaco-editor/languages/definitions/typescript/register.js'),
        import('monaco-editor/languages/definitions/markdown/register.js'),
        import('monaco-editor/languages/definitions/html/register.js'),
        import('monaco-editor/languages/definitions/css/register.js'),
        import('monaco-editor/languages/definitions/yaml/register.js'),
        import('monaco-editor/languages/definitions/powershell/register.js'),
        import('monaco-editor/languages/definitions/sql/register.js'),
        import('monaco-editor/languages/definitions/shell/register.js'),
        import('monaco-editor/languages/definitions/xml/register.js'),
        import('monaco-editor/languages/definitions/ini/register.js'),
      ]);
      const Worker = worker.default as new () => Worker;
      (self as unknown as { MonacoEnvironment: unknown }).MonacoEnvironment = { getWorker: () => new Worker() };
      return monaco as unknown as typeof MonacoNs;
    })();
  }
  return carregando;
}
