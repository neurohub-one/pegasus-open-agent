# Nova interface do Pegasus (Fase 3)

React + TypeScript com Vite. O Tauri (app de desktop) entra no último PR da Fase 3.

- **Uso diário não precisa de Node.** A tela compilada fica em `static/nova/` (versionada) e o próprio
  Pegasus a serve em `http://127.0.0.1:4790/nova/`. A tela antiga continua em `/` até a nova cobrir tudo.
- **Mexer na tela:** `cd ui`, `npm install` uma vez, depois `npm run dev` (abre em `http://127.0.0.1:5173/nova/`
  e repassa `/api` para o Pegasus; outra porta: `PEGASUS_URL=http://127.0.0.1:PORTA npm run dev`).
- **Antes do commit:** `npm test` e `npm run build` (o build atualiza `static/nova/`; commite os dois juntos).

## Temas

Cada tema é só um arquivo de variáveis CSS em `src/themes/`. O padrão (preto e branco com neon) vem embutido;
o dev (monoespaçado, sem enfeite) só é baixado quando ativado. A escolha fica salva no navegador.
Para um tema novo: crie `src/themes/<nome>.css` com `:root[data-theme='<nome>'] { ... }` e registre em `src/theme.ts`.
