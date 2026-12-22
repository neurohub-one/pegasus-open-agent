# Créditos de código de terceiros

## Open Ultron (e OpenJarvis)

Partes do Pegasus foram adaptadas do **Open Ultron** (https://github.com/codeWithNitish01/OpenUltron),
licença Apache 2.0. O texto completo da licença está em [licenses/APACHE-2.0-OpenUltron.txt](licenses/APACHE-2.0-OpenUltron.txt).

O que foi adaptado (traduzido para português, ajustado e testado no Pegasus; não é cópia literal):

| Arquivo do Pegasus | Origem no Open Ultron | O que mudou |
|---|---|---|
| `vazamento.py` | `src/ultron/server/ultron_safety.py` (`redact`) | Padrões em português, separador "é" só com valor que tem número ou símbolo, cartão só nos formatos de bandeira, limpeza das mensagens da conversa e uso só para modelos fora do computador |
| `research/seguranca.py` (`sinais_de_injecao`, `neutralizar`) | `src/ultron/security/injection_scanner.py` | Padrões em português, marcas do próprio Pegasus, uso nas páginas da Hyper Research |
| `vault.agora_local` | `src/ultron/prompt/time_context.py` (ideia) | Reescrito: data, dia da semana, hora e fuso do computador |

Aviso (NOTICE) do Open Ultron, como a licença pede:

```
Ultron (Open Ultron)
Copyright 2026 Nitish (https://github.com/codeWithNitish01)

This software is a derivative work based on OpenJarvis
(https://github.com/open-jarvis/OpenJarvis), used under the Apache License,
Version 2.0. The Apache License and the original copyright notices are retained
in the LICENSE file, as required.

OpenJarvis
Copyright The OpenJarvis Authors and contributors.
Developed at Hazy Research and the Scaling Intelligence Lab, Stanford University.
Authors: Jon Saad-Falcon, Avanika Narayan, Robby Manihani, Tanvir Bhathal,
Herumb Shandilya, Hakki Orhun Akengin, Gabriel Bo, Andrew Park, Matthew Hart,
Caia Costello, Chuan Li, Christopher Re and Azalia Mirhoseini.
Paper: "OpenJarvis: Personal AI, On Personal Devices", arXiv:2605.17172.

Open Ultron is an independent project and is not affiliated with or endorsed
by the OpenJarvis authors or Stanford University.
```

O Pegasus não é afiliado ao Open Ultron, ao OpenJarvis nem à Universidade Stanford.
