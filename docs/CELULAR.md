# Pegasus no celular (Fase 8)

O Pegasus continua escutando só em `127.0.0.1`. Quem leva ele até o celular é o **Tailscale**: o comando
`tailscale serve` publica a porta do Pegasus só para os aparelhos da sua rede Tailscale, com HTTPS. Nada fica
aberto para a internet. Por cima disso, o Pegasus pede uma senha.

## Como ligar (uma vez)

1. Instale o Tailscale no PC e no celular e entre com a mesma conta nos dois.
2. No painel do Tailscale, ligue **MagicDNS** e **HTTPS Certificates** (o `tailscale serve` avisa se faltar).
3. No PC, num terminal, rode:

   ```
   tailscale serve --bg 4790
   ```

   (troque 4790 se você mudou `PEGASUS_PORT`). O comando mostra o endereço, algo como
   `https://meu-pc.tail1234.ts.net`. Ele continua valendo depois de reiniciar o PC.
4. No Pegasus, abra **Configurações › Celular**:
   - cole o endereço (`meu-pc.tail1234.ts.net`) e clique em **Salvar endereço**;
   - escolha uma senha (mínimo 8 caracteres) e clique em **Salvar senha**;
   - marque **Permitir acesso pelo celular**.
5. No celular, com o Tailscale ligado, abra o endereço e entre com a senha. A sessão dura 30 dias.

## O que dá para fazer pelo celular

Conversar, ler e criar notas, ver projetos, a biblioteca e o espelho: tudo que não muda o PC por conta própria.

**Só no PC**, mesmo com a senha: mudar configurações e chaves, aprovar ou recusar as mãos no computador, terminal,
OpenCode, autoedição do código, abrir pastas do PC e trocar a senha do celular.

## Segurança

- Pedido que chega pelo proxy (Host do Tailscale ou cabeçalhos `X-Forwarded-*`, `Forwarded`, `Tailscale-User-*`)
  é tratado como "de fora". O navegador do próprio PC não manda nenhum deles e segue como antes.
- De fora, nada passa com o acesso desligado, sem senha ou com um Host diferente do endereço salvo.
- A senha nunca é guardada: só um hash PBKDF2 em `PEGASUS_DATA_DIR/celular.json`. A sessão é um cookie
  `HttpOnly`, `Secure`, `SameSite=Strict`, assinado com um segredo desse mesmo arquivo.
- 5 senhas erradas travam a entrada por 15 minutos.
- Trocar a senha ou clicar em **Desconectar todos os celulares** derruba todas as sessões.
- Para desligar de vez: desmarque a opção e rode `tailscale serve reset` no PC.
