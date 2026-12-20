"""Pegasus — conferente (Fase 1): um segundo modelo checa se as afirmações importantes da resposta
batem com as fontes enviadas (notas e memória). Se não baterem, o Pegasus avisa na própria resposta.

Quando roda (`CONFERENTE` no .env): `auto` (padrão) só em raciocínio longo ou no modo Avaliar, quando a
resposta usou notas; `sempre`; `desligado`. Usa o papel "especialista" (Claude Sonnet 5.5; no Gemini, o
mesmo modelo da conversa) e respeita a mesma regra de privacidade da conversa.
"""
from __future__ import annotations

import json
import logging
import re

import providers
from providers.base import ProviderError

log = logging.getLogger("pegasus.conferente")

MODOS = ("auto", "sempre", "desligado")

SYSTEM = """Você é o conferente do Pegasus. Recebe FONTES (notas do Vault e memória do usuário) e uma RESPOSTA.
Verifique só as afirmações de fato da resposta que dizem respeito ao usuário, às notas, números, datas,
notas de 1 a 10 e decisões. Opiniões marcadas como "Minha leitura" ou "Palpite" não precisam de fonte.
Uma afirmação é problema se contradiz as fontes ou se afirma como fato algo que não está nelas.
Responda SOMENTE com JSON, sem texto fora dele:
{"ok": true|false, "problemas": [{"trecho": "frase da resposta", "motivo": "por que não bate"}]}
Se tudo bate, responda {"ok": true, "problemas": []}."""


def deve_conferir(cfg: dict, raciocinio: str, mode: str, ctx, provider: str | None = None) -> bool:
    modo = cfg.get("conferente") or "auto"
    if modo == "desligado":
        return False
    if not any(p.tipo == "nota" for p in ctx.pecas):
        return False  # sem notas no contexto não há o que conferir
    # Modelo fraco respondendo com notas no contexto: confere sempre que houver um forte para checar.
    fraco = provider is not None and provider not in providers.STRONG and bool(_fortes(cfg))
    return modo == "sempre" or raciocinio == "longo" or mode == "avaliar" or fraco


def _fortes(cfg: dict) -> list[str]:
    return [n for n in providers.STRONG if providers.get(n).is_configured(cfg)]


def cadeia(cfg: dict, provider: str) -> list[str]:
    """Quem confere: o mesmo provedor da resposta, ou um forte quando a resposta veio de um modelo fraco
    (modelo fraco conferindo a si mesmo não pega quase nada)."""
    if provider in providers.STRONG:
        return [provider]
    return _fortes(cfg) or [provider]


def _parse(text: str) -> dict | None:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
    except ValueError:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("problemas", []), list):
        return None
    probs = [p for p in data.get("problemas", []) if isinstance(p, dict) and p.get("trecho")]
    return {"ok": bool(data.get("ok")) and not probs, "problemas": probs[:5]}


def conferir(cfg: dict, resposta: str, ctx, provider: str) -> dict | None:
    """Devolve {"ok", "problemas", "model"} ou None se não deu para conferir (nunca derruba o chat)."""
    prompt = f"FONTES:\n{ctx.texto}\n\nRESPOSTA:\n{resposta}"
    try:
        r = providers.chat(cfg, system=SYSTEM, messages=[{"role": "user", "content": prompt}], temperature=0,
                           reasoning="curto", role="especialista", chain=cadeia(cfg, provider), nivel=ctx.nivel)
    except ProviderError as e:
        log.warning("Conferente indisponível: %s", e.code)
        return None
    out = _parse(r.text)
    if out is None:
        log.warning("Conferente devolveu algo que não é JSON; ignorado.")
        return None
    out["model"] = r.model
    out["usage"] = r.usage
    return out


def aviso(resultado: dict) -> str:
    """Texto acrescentado à resposta quando o conferente acha problemas."""
    linhas = [f"- \"{p['trecho'][:160]}\": {str(p.get('motivo') or 'não bate com as fontes')[:200]}"
              for p in resultado.get("problemas", [])]
    return "\n\n> **Conferente:** estas afirmações não batem com as suas notas. Confira antes de usar:\n" + \
        "\n".join("> " + l for l in linhas)
