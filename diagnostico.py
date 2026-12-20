"""Status do Pegasus: cada peça diz se funciona, o que falta (chave ou configuração) ou se está quebrada.

Nada aqui chama a internet nem gasta crédito: confere chaves, pastas e serviços locais. O teste de verdade de
cada chave continua no botão "Testar" de Configurações. Nunca devolve o valor de uma chave, só o nome dela.

Estados:
- ok: pronto para usar.
- falta: precisa de uma chave ou configuração (o campo `como` diz qual).
- desligado: a pessoa desligou ou ainda não ligou; não é erro.
- quebrado: deveria funcionar e não funciona (o campo `como` diz o que tentar).
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

import config

log = logging.getLogger("pegasus.diagnostico")

OK, FALTA, DESLIGADO, QUEBRADO = "ok", "falta", "desligado", "quebrado"


def _item(pid: str, grupo: str, nome: str, estado: str, detalhe: str, como: str = "", chaves=()) -> dict:
    return {"id": pid, "grupo": grupo, "nome": nome, "estado": estado, "detalhe": detalhe, "como": como,
            "configuracao": list(chaves)}


# ------------------------------------------------------------------ cada peça

def _modelos(cfg: dict) -> list[dict]:
    import providers
    out = []
    nomes = {"claude": ("Claude", "ANTHROPIC_API_KEY"), "gemini": ("Gemini", "GEMINI_API_KEY"),
             "groq": ("Groq", "GROQ_API_KEY")}
    configurados = providers.configured(cfg)
    for pid, (nome, chave) in nomes.items():
        if pid in configurados:
            out.append(_item(f"modelo_{pid}", "Modelos", nome, OK, "Chave salva. Use \"Testar\" em Configurações "
                             "para conferir se ela ainda vale e tem crédito.", chaves=[chave]))
        else:
            out.append(_item(f"modelo_{pid}", "Modelos", nome, FALTA, "Sem chave: este modelo fica de fora.",
                             f"Cole a chave em Configurações › Chaves de IA ({chave}).", [chave]))
    st = providers.status(cfg)
    chain = st.get("chain") or []
    if not chain:
        out.append(_item("conversa", "Modelos", "Conversa", QUEBRADO, "Nenhum modelo pode conversar agora.",
                         "Cole pelo menos uma chave (Claude ou Gemini; o Groq também serve para conversa comum).",
                         ["ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GROQ_API_KEY"]))
    else:
        sem_cota = st.get("sem_cota") or {}
        detalhe = "Ordem: " + " › ".join(chain)
        if sem_cota:
            detalhe += ". Sem cota agora: " + ", ".join(sem_cota)
        forte = "" if st.get("strong_active") else (" Só o Groq está conversando: ele é mais fraco e não recebe "
                                                    "seu perfil.")
        out.append(_item("conversa", "Modelos", "Conversa", OK if st.get("strong_active") else FALTA,
                         detalhe + "." + forte,
                         "" if st.get("strong_active") else "Para respostas melhores sem gastar: crie uma chave "
                         "grátis do Gemini no Google AI Studio e cole em Configurações › Chaves de IA "
                         "(GEMINI_API_KEY). Ela libera as mãos no computador e a conferência por modelo forte. "
                         "No plano grátis, o Google pode usar o que você manda para melhorar os modelos dele.",
                         ["GEMINI_API_KEY", "CHAT_PROVEDOR"]))
    return out


def _pesquisa(cfg: dict) -> dict:
    from research import busca
    e = busca.estado(cfg)
    if e["ativa"]:
        return _item("pesquisa", "Conversa", "Pesquisa na web", OK,
                     "Pelo SearXNG deste PC." if e["fonte"] == "searxng" else
                     "Pela busca reserva (sem Docker). O SearXNG deixa mais estável (docs/PESQUISA.md).",
                     chaves=["PESQUISA", "PESQUISA_RESERVA", "SEARXNG_URL"])
    estado = DESLIGADO if cfg.get("pesquisa") == "desligado" else QUEBRADO
    return _item("pesquisa", "Conversa", "Pesquisa na web", estado, e["motivo"],
                 "Ligue em Configurações › Pesquisa na web, ou rode `uv sync` se a busca reserva não estiver "
                 "instalada.", ["PESQUISA", "PESQUISA_RESERVA", "SEARXNG_URL"])


def _vault(cfg: dict) -> dict:
    p = Path(cfg.get("obsidian_vault_path") or "").expanduser()
    if not p.is_absolute():
        return _item("vault", "Notas", "Vault do Obsidian", QUEBRADO, "O caminho do Vault não está completo.",
                     "Use o caminho completo em OBSIDIAN_VAULT_PATH no .env (ex.: C:\\Users\\...\\Pegasus-Vault).",
                     ["OBSIDIAN_VAULT_PATH"])
    if not p.is_dir():
        return _item("vault", "Notas", "Vault do Obsidian", QUEBRADO, "A pasta do Vault não existe.",
                     "Confira OBSIDIAN_VAULT_PATH no .env.", ["OBSIDIAN_VAULT_PATH"])
    if not os.access(p, os.W_OK):
        return _item("vault", "Notas", "Vault do Obsidian", QUEBRADO, "Sem permissão para gravar no Vault.",
                     "Confira se a pasta não está só para leitura ou travada pelo OneDrive.", ["OBSIDIAN_VAULT_PATH"])
    return _item("vault", "Notas", "Vault do Obsidian", OK, "Pasta encontrada e com permissão de escrita.",
                 chaves=["OBSIDIAN_VAULT_PATH"])


def _indice(cfg: dict) -> dict:
    if not cfg.get("busca_semantica", True):
        return _item("indice", "Notas", "Busca por significado", DESLIGADO, "Desligada: a busca nas notas usa só "
                     "palavras.", "Ligue BUSCA_SEMANTICA=true no .env.", ["BUSCA_SEMANTICA"])
    import indice
    st = indice.status(cfg) or {}
    if st.get("erro"):
        return _item("indice", "Notas", "Busca por significado", QUEBRADO, f"O índice deu erro: {st['erro']}"[:200],
                     "Feche o Pegasus, rode `uv sync` e abra de novo; o índice é refeito sozinho.", ["BUSCA_SEMANTICA"])
    if st.get("ocupado"):
        return _item("indice", "Notas", "Busca por significado", OK, "Montando o índice agora.", chaves=["BUSCA_SEMANTICA"])
    return _item("indice", "Notas", "Busca por significado", OK,
                 f"{st.get('notas', 0)} notas no índice.", chaves=["BUSCA_SEMANTICA"])


def _notion(cfg: dict) -> dict:
    p = str(cfg.get("notion_vault_path") or "").strip()
    if not p:
        return _item("notion", "Notas", "Cópia do Notion", DESLIGADO, "Sem cofre do Notion configurado.",
                     "Depois de importar, preencha NOTION_VAULT_PATH (docs/NOTION.md).", ["NOTION_VAULT_PATH"])
    if not Path(p).expanduser().is_dir():
        return _item("notion", "Notas", "Cópia do Notion", QUEBRADO, "A pasta do cofre do Notion não existe.",
                     "Confira NOTION_VAULT_PATH ou rode a importação (docs/NOTION.md).", ["NOTION_VAULT_PATH"])
    return _item("notion", "Notas", "Cópia do Notion", OK, "O Pegasus lê essa cópia como contexto (só leitura).",
                 chaves=["NOTION_VAULT_PATH"])


def _voz(cfg: dict) -> list[dict]:
    out = []
    if cfg.get("groq_api_key"):
        out.append(_item("ditado", "Voz", "Ditado (falar para escrever)", OK, "Pelo Whisper do Groq.",
                         chaves=["GROQ_API_KEY"]))
    else:
        out.append(_item("ditado", "Voz", "Ditado (falar para escrever)", FALTA, "Sem chave do Groq.",
                         "Cole a chave do Groq em Configurações (GROQ_API_KEY).", ["GROQ_API_KEY"]))
    import voz
    st = voz.status(cfg)
    if st["motor"] == "kokoro":
        out.append(_item("leitura", "Voz", "Ler respostas em voz alta", OK, "Voz Kokoro, gerada no PC.",
                         chaves=["VOZ_MOTOR"]))
    elif not st["instalado"]:
        out.append(_item("leitura", "Voz", "Ler respostas em voz alta", FALTA, "Usando a voz do navegador; a "
                         "biblioteca do Kokoro não está instalada.", "Rode `uv sync`.", ["VOZ_MOTOR"]))
    else:
        out.append(_item("leitura", "Voz", "Ler respostas em voz alta", FALTA if cfg.get("voz_motor") != "navegador"
                         else DESLIGADO, "Usando a voz do navegador.",
                         "Para a voz natural, baixe o Kokoro em Configurações › Voz (cerca de 350 MB).", ["VOZ_MOTOR"]))
    import voz_propria
    pr = voz_propria.prontidao()
    srv = voz_propria.servidor(cfg)
    if cfg.get("voz_motor") != "propria" and pr["gravacoes"] == 0:
        out.append(_item("minha_voz", "Voz", "Minha voz (XTTS)", DESLIGADO, "Sem gravações da sua voz.",
                         "Veja como gravar em docs/VOZ.md (Minha voz).", ["VOZ_MOTOR", "VOZ_PROPRIA_URL"]))
    elif pr["gravacoes_boas"] and srv["rodando"]:
        out.append(_item("minha_voz", "Voz", "Minha voz (XTTS)", OK, pr["texto"], chaves=["VOZ_MOTOR"]))
    else:
        falta = [] if pr["gravacoes_boas"] else ["grave e envie as amostras em Configurações › Voz"]
        if not srv["rodando"]:
            falta.append("ligue o servidor da voz (comando em Configurações › Voz › Minha voz)")
        out.append(_item("minha_voz", "Voz", "Minha voz (XTTS)", FALTA, pr["texto"],
                         "Falta: " + "; ".join(falta) + ".", ["VOZ_MOTOR", "VOZ_PROPRIA_URL"]))
    return out


def _maos(cfg: dict) -> list[dict]:
    from maos import permissoes
    out = []
    if cfg.get("maos") == "desligado":
        out.append(_item("maos", "Computador", "Mãos no computador (arquivos)", DESLIGADO, "Desligado no .env.",
                         "MAOS=auto para ligar.", ["MAOS"]))
    else:
        raizes = permissoes.raizes(cfg)
        if not raizes:
            out.append(_item("maos", "Computador", "Mãos no computador (arquivos)", FALTA, "Nenhuma pasta liberada.",
                             "Coloque as pastas em Configurações › Mãos no computador.", ["MAOS_PASTAS"]))
        else:
            out.append(_item("maos", "Computador", "Mãos no computador (arquivos)", OK,
                             f"{len(raizes)} pasta(s) liberada(s). Escrever e rodar comando sempre pedem aprovação.",
                             chaves=["MAOS_PASTAS"]))
    from maos import claude_code
    achado = claude_code.localizar(cfg)
    out.append(_item("claude_code", "Computador", "Claude Code no terminal", OK if achado else FALTA,
                     "Encontrado." if achado else "O comando `claude` não foi encontrado neste PC.",
                     "" if achado else "Instale o Claude Code ou preencha CLAUDE_CODE_CAMINHO.",
                     ["CLAUDE_CODE_CAMINHO"]))
    return out


def _extras(cfg: dict) -> list[dict]:
    out = []
    out.append(_item("espelho", "Extras", "Diário do espelho", OK if cfg.get("perfil_ativo") else DESLIGADO,
                     "Anotando sinais." if cfg.get("perfil_ativo") else "Desligado (nada é anotado).",
                     "" if cfg.get("perfil_ativo") else "Ligue em Configurações › Conversa.", ["PERFIL_ATIVO"]))
    import pendentes
    pe = pendentes.status(cfg)
    if not pe["ativo"]:
        out.append(_item("pendentes", "Extras", "Pasta de pendentes do celular", DESLIGADO, "Sem pasta.",
                         "Escolha em Configurações › Pasta de pendentes.", ["PENDENTES_PASTA"]))
    else:
        out.append(_item("pendentes", "Extras", "Pasta de pendentes do celular",
                         OK if pe["pasta_existe"] else QUEBRADO,
                         f"{pe['na_fila']} arquivo(s) na fila." if pe["pasta_existe"] else "A pasta não existe.",
                         "" if pe["pasta_existe"] else "Confira o caminho e se o OneDrive está ligado.",
                         ["PENDENTES_PASTA"]))
    try:
        import celular
        ce = celular.status(cfg)
        if not ce["ativo"]:
            out.append(_item("celular", "Extras", "Pegasus no celular", DESLIGADO, "Desligado.",
                             "Veja docs/CELULAR.md.", ["CELULAR_ATIVO", "CELULAR_ENDERECO"]))
        elif not (ce["senha_definida"] and ce["endereco"]):
            out.append(_item("celular", "Extras", "Pegasus no celular", FALTA, "Ligado, mas sem senha ou endereço.",
                             "Defina os dois em Configurações › Celular.", ["CELULAR_ENDERECO"]))
        else:
            out.append(_item("celular", "Extras", "Pegasus no celular", OK, f"Em {ce['link']} (com o Tailscale).",
                             chaves=["CELULAR_ENDERECO"]))
    except ImportError:
        pass
    try:
        import midia
        img_pago = bool(cfg.get("gemini_api_key") and cfg.get("midia_modelo_imagem"))
        img_local = bool(cfg.get("midia_fluxo_imagem"))
        out.append(_item("imagem", "Extras", "Gerar imagem", OK if (img_pago or img_local) else FALTA,
                         "Pago (Gemini)" * img_pago + (" e " if img_pago and img_local else "") + "local (ComfyUI)" * img_local
                         or "Sem chave do Gemini e sem fluxo do ComfyUI.",
                         "" if (img_pago or img_local) else "Cole a chave do Gemini ou configure o ComfyUI (docs/MIDIA.md).",
                         ["GEMINI_API_KEY", "MIDIA_MODELO_IMAGEM", "MIDIA_FLUXO_IMAGEM"]))
        vid = bool(cfg.get("gemini_api_key") and cfg.get("midia_modelo_video")) or bool(cfg.get("midia_fluxo_video"))
        out.append(_item("video", "Extras", "Gerar vídeo", OK if vid else DESLIGADO,
                         "Configurado." if vid else "Sem modelo de vídeo e sem fluxo do ComfyUI.",
                         "" if vid else "Escolha um modelo em Imagem e vídeo › Configurar (docs/MIDIA.md).",
                         ["MIDIA_MODELO_VIDEO", "MIDIA_FLUXO_VIDEO"]))
        placa = midia.placa()
        out.append(_item("placa", "Extras", "Placa de vídeo", OK if placa["encontrada"] else DESLIGADO,
                         f"{placa['nome']} ({placa['vram_gb']} GB)." if placa["encontrada"] else
                         "Nenhuma placa NVIDIA: o modo local de imagem e vídeo fica lento demais."))
    except ImportError:
        pass
    return out


def _opencode(cfg: dict, bridge_erro: str | None) -> dict:
    if bridge_erro:
        return _item("opencode", "Extras", "Agentes do OpenCode", DESLIGADO, "Módulo do OpenCode não carregado.",
                     "Opcional. Veja a documentação do OpenCode no repositório.")
    cli = Path(str(cfg.get("opencode_cli_path") or "")).expanduser()
    return _item("opencode", "Extras", "Agentes do OpenCode", OK if cli.is_file() else FALTA,
                 "CLI encontrado." if cli.is_file() else "O executável do OpenCode não foi encontrado.",
                 "" if cli.is_file() else "Instale o OpenCode ou corrija OPENCODE_CLI_PATH.", ["OPENCODE_CLI_PATH"])


# ------------------------------------------------------------------ tudo junto

def _seguro(nome: str, fn, *a) -> list[dict]:
    try:
        r = fn(*a)
        return r if isinstance(r, list) else [r]
    except Exception as e:  # uma peça com defeito não derruba a tela de status
        log.warning("Status: %s falhou: %s", nome, type(e).__name__)
        return [_item(nome, "Outros", nome, QUEBRADO, f"Não deu para checar: {type(e).__name__}.",
                      "Veja o pegasus.log na pasta de dados.")]


def geral(cfg: dict | None = None, bridge_erro: str | None = None) -> dict:
    cfg = cfg or config.load_config()
    itens: list[dict] = []
    for nome, fn in (("modelos", _modelos), ("pesquisa", _pesquisa), ("vault", _vault), ("indice", _indice),
                     ("notion", _notion), ("voz", _voz), ("maos", _maos), ("extras", _extras)):
        itens += _seguro(nome, fn, cfg)
    itens += _seguro("opencode", _opencode, cfg, bridge_erro)
    resumo = {e: sum(1 for i in itens if i["estado"] == e) for e in (OK, FALTA, DESLIGADO, QUEBRADO)}
    return {"itens": itens, "resumo": resumo}
