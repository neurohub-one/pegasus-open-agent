import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';

// A tela compilada vai para static/nova/ e é servida pelo FastAPI em /nova/ (o uso diário não precisa de Node).
// No desenvolvimento (`npm run dev`), o Vite repassa /api para o Pegasus rodando em 127.0.0.1.
const PEGASUS = process.env.PEGASUS_URL || 'http://127.0.0.1:4790';

export default defineConfig({
  base: '/nova/',
  plugins: [react()],
  server: { port: 5173, strictPort: true, proxy: { '/api': { target: PEGASUS, changeOrigin: false } } },
  build: {
    outDir: '../static/nova',
    emptyOutDir: true,
    // Nomes fixos: diffs pequenos no Git a cada build (o servidor já manda Cache-Control: no-store).
    rollupOptions: {
      output: {
        entryFileNames: 'assets/[name].js',
        chunkFileNames: 'assets/[name].js',
        assetFileNames: 'assets/[name][extname]',
      },
    },
  },
  test: { environment: 'node' },
});
