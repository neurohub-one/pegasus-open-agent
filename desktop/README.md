# Pegasus desktop (Tauri)

Janela própria para a interface nova (`/nova/`), feita com [Tauri 2](https://v2.tauri.app). Substitui a janela do Edge (`--app`) que o atalho abria.

O app não traz cópia da interface nem do backend. Ao abrir, ele:

1. acha a pasta do Pegasus (variável `PEGASUS_HOME`, que o atalho passa, ou a pasta acima do executável, ou a última que deu certo);
2. se o servidor ainda não responde em `127.0.0.1:<PEGASUS_PORT>`, sobe ele com o mesmo launcher dos atalhos (`scripts/launch_pegasus.pyw --daemon-only`);
3. abre `http://127.0.0.1:<porta>/nova/`.

Segurança: a página do servidor não recebe nenhuma API do Tauri. A janela só navega dentro do próprio Pegasus; links externos (fontes da web, por exemplo) abrem no navegador padrão. Um segundo clique no atalho traz a janela que já está aberta.

## Compilar no Windows (uma vez)

Pré-requisitos: [Rust](https://rustup.rs) com o toolchain MSVC (o instalador do rustup oferece o Visual Studio Build Tools), Node.js e o WebView2 (já vem no Windows 11).

```powershell
cd desktop
npm install
npm run build
```

O resultado fica em `desktop/src-tauri/target/release/`:

- `pegasus.exe`: o app. Os atalhos do Pegasus (`scripts/launch_pegasus.vbs`) passam a abrir ele sozinhos, sem precisar instalar.
- `bundle/nsis/Pegasus_0.1.0_x64-setup.exe`: instalador opcional (só para o seu usuário, sem admin). O app instalado também é achado pelo atalho.

Para testar sem compilar a versão final: `npm run dev` (com o servidor do Pegasus rodando).

## Testes

```powershell
npm test
```
