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
    nomes = {"groq": ("Groq", "GROQ_API_KEY", "Cole a chave grátis da Groq em Configurações › Modelos."),
             "gemini": ("Gemini", "GEMINI_API_KEY", "Opcional: chave grátis do Google AI Studio em Configurações › Modelos."),
             "nvidia": ("NVIDIA", "NVIDIA_API_KEY", "Opcional: chave nvapi- do build.nvidia.com em Configurações › Modelos."),
             "local": ("Modelo local", "LOCAL_IA_URL", "Opcional: abra o Ollama ou o LM Studio neste PC; o Pegasus acha sozinho."),
             "claude": ("Claude", "ANTHROPIC_API_KEY", "Opcional: chave paga da Anthropic.")}
    configurados = providers.configured(cfg)
    for pid, (nome, chave, como) in nomes.items():
        if pid in configurados:
            det = "Ligado." if pid != "local" else (
                f"Achei um servidor neste PC com o modelo {providers.PROVIDERS['local'].modelo(cfg)}.")
            out.append(_item(f"modelo_{pid}", "Modelos", nome, OK, det, chaves=[chave]))
        else:
            out.append(_item(f"modelo_{pid}", "Modelos", nome, DESLIGADO if pid != "groq" else FALTA,
                             "Não ligado: fica de fora da conversa.", como, [chave]))
    st = providers.status(cfg)
    chain = st.get("chain") or []
    if not chain:
        out.append(_item("conversa", "Modelos", "Conversa", QUEBRADO, "Nenhum modelo pode conversar agora.",
                         "Cole pelo menos uma chave (a da Groq é grátis) ou abra um modelo local (Ollama).",
                         ["GROQ_API_KEY", "GEMINI_API_KEY", "NVIDIA_API_KEY"]))
    else:
        sem_cota = st.get("sem_cota") or {}
        detalhe = ("Tenta nesta ordem e pula para o próximo se um falhar: "
                   + " › ".join(providers.NOMES.get(n, n) for n in chain))
        if sem_cota:
            detalhe += ". No limite agora: " + ", ".join(providers.NOMES.get(n, n) for n in sem_cota)
        out.append(_item("conversa", "Modelos", "Conversa", OK, detalhe + ".", chaves=["CHAT_PROVEDOR", "MODELOS_RESERVA"]))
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
    return out


def _maos(cfg: dict) -> list[dict]:
    from maos import permissoes
    out = []
    if cfg.get("maos") == "desligado":
        out.append(_item("maos", "Computador", "Pastas do computador", DESLIGADO, "Desligado no .env.",
                         "MAOS=auto para ligar.", ["MAOS"]))
    else:
        raizes = permissoes.raizes(cfg)
        if not raizes:
            out.append(_item("maos", "Computador", "Pastas do computador", FALTA, "Nenhuma pasta liberada.",
                             "Libere uma pasta pelo \"+\" da conversa ou em Configurações › Pastas e terminal.", ["MAOS_PASTAS"]))
        else:
            out.append(_item("maos", "Computador", "Pastas do computador", OK,
                             f"{len(raizes)} pasta(s) liberada(s). Escrever e rodar comando sempre pedem aprovação.",
                             chaves=["MAOS_PASTAS"]))
    from maos import claude_code
    achado = claude_code.localizar(cfg)
    out.append(_item("claude_code", "Computador", "Claude Code no terminal", OK if achado else FALTA,
                     "Encontrado." if achado else "O comando `claude` não foi encontrado neste PC.",
                     "" if achado else "Instale o Claude Code ou preencha CLAUDE_CODE_CAMINHO.",
                     ["CLAUDE_CODE_CAMINHO"]))
    return out


def _opencode(cfg: dict, bridge_erro: str | None) -> dict:
    if bridge_erro:
        return _item("opencode", "Extras", "Agentes do OpenCode", DESLIGADO, "Módulo do OpenCode não carregado.",
                     "Opcional. Veja a documentação do OpenCode no repositório.")
    from providers import opencode as oc
    cli = oc.achar_cli(cfg)
    return _item("opencode", "Modelos", "OpenCode (no \"+\" da conversa ou como último recurso)", OK if cli else FALTA,
                 f"Encontrado: {cli.name} (pasta {cli.parent.name})." if cli else "O OpenCode não foi encontrado neste PC.",
                 "" if cli else "Opcional. Instale o OpenCode Desktop ou corrija OPENCODE_CLI_PATH.", ["OPENCODE_CLI_PATH"])


def _tamanho(n: int) -> str:
    if n < 1024:
        return f"{n} bytes"
    if n < 1024 * 1024:
        return f"{n / 1024:.0f} KB"
    return f"{n / (1024 * 1024):.1f} MB"


def _navegador(cfg: dict, pasta_logs=None, real=None) -> dict:
    """Fase 6: OpenCode Navegador (leitura pública). Diz se está ligado, se o navegador real está instalado e quanto
    log há em PEGASUS_DATA_DIR/navegador/. Não abre navegador, não lê o conteúdo dos logs, não mostra caminho."""
    import navegador_executor as nx
    ligado = str(cfg.get("navegador") or "").strip().lower() == "ligado"
    real = real if real is not None else nx.navegador_real()
    logs = nx.resumo_logs(pasta_logs if pasta_logs is not None else nx.pasta_de_logs())
    chaves = ["NAVEGADOR", "NAVEGADOR_INTERVALO_S", "NAVEGADOR_LOG_MAX_KB", "NAVEGADOR_LOG_MAX_ARQUIVOS",
              "NAVEGADOR_LOG_DIAS"]
    instalar = "No PC: `uv sync --extra navegador` e `uv run playwright install chromium`."
    if not real["playwright"]:
        situacao = "navegador real não instalado"
    elif real["chromium"] is False:
        situacao = "Playwright instalado, Chromium não"
    elif real["chromium"] is None:
        situacao = "Playwright instalado (não deu para confirmar o Chromium)"
    else:
        situacao = "navegador real instalado"
    registro = (f"Logs: {logs['arquivos']} arquivo(s), cerca de {_tamanho(logs['bytes'])}." if logs["arquivos"]
                else "Sem logs ainda.")
    if not ligado:
        return _item("navegador", "Extras", "Navegador (leitura pública)", DESLIGADO,
                     f"Desligado (NAVEGADOR=desligado): a pesquisa não abre navegador. {situacao.capitalize()}. "
                     f"{registro}", "Opcional. Para usar como reserva da pesquisa: NAVEGADOR=ligado no .env. "
                     + instalar, chaves)
    if not real["playwright"] or real["chromium"] is False:
        return _item("navegador", "Extras", "Navegador (leitura pública)", FALTA,
                     f"Ligado, mas {situacao}: a pesquisa segue sem ele. {registro}",
                     instalar if not real["playwright"] else "No PC: `uv run playwright install chromium`.", chaves)
    return _item("navegador", "Extras", "Navegador (leitura pública)", OK,
                 f"Ligado como reserva da pesquisa, só leitura; {situacao}. {registro}", chaves=chaves)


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
                     ("voz", _voz), ("maos", _maos)):
        itens += _seguro(nome, fn, cfg)
    itens += _seguro("opencode", _opencode, cfg, bridge_erro)
    itens += _seguro("navegador", _navegador, cfg)
    resumo = {e: sum(1 for i in itens if i["estado"] == e) for e in (OK, FALTA, DESLIGADO, QUEBRADO)}
    return {"itens": itens, "resumo": resumo}
