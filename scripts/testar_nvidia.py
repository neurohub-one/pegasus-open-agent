"""Pegasus — teste rápido dos modelos da NVIDIA (build.nvidia.com), sem abrir o app.

Segue a ideia da skill `nim-smoke-check` da NVIDIA (github.com/NVIDIA/skills): para cada modelo, testa o que o
Pegasus usa e diz "ok" ou "falhou" por item, sem mudar nada. Itens: resposta simples, resposta ao vivo
(streaming), chamada de ferramenta e o modo "pensar" (raciocínio longo).

A chave vem do `.env` do Pegasus (NVIDIA_API_KEY) ou do ambiente. Ela nunca é mostrada.

Uso (na pasta do Pegasus, no Git Bash):
    uv run python scripts/testar_nvidia.py            # os dois modelos do .env (NVIDIA_MODELO e a reserva)
    uv run python scripts/testar_nvidia.py --modelo moonshotai/kimi-k3.1-pro
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
import providers  # noqa: E402
from providers.base import ProviderError  # noqa: E402

FERRAMENTA = {"name": "somar", "description": "Soma dois números inteiros.",
              "input_schema": {"type": "object", "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}},
                               "required": ["a", "b"]}}
SISTEMA = "Você é um teste automático. Responda em português, em uma frase curta."


def _itens(nv, cfg, modelo):
    def simples():
        r = nv.chat(cfg, system=SISTEMA, messages=[{"role": "user", "content": "Diga só: ok"}], model=modelo)
        return r.text.strip()[:60]

    def ao_vivo():
        pedacos = []
        r = nv.chat(cfg, system=SISTEMA, messages=[{"role": "user", "content": "Conte de 1 a 3."}], model=modelo,
                    on_text=pedacos.append)
        if not pedacos:
            raise ProviderError("não veio nada ao vivo", code="sem_stream")
        return f"{len(pedacos)} pedaço(s): {r.text.strip()[:40]}"

    def ferramenta():
        r = nv.chat(cfg, system="Use a ferramenta somar para responder.",
                    messages=[{"role": "user", "content": "Quanto é 2 + 3? Use a ferramenta."}],
                    tools=[FERRAMENTA], model=modelo)
        if not r.tool_calls:
            raise ProviderError("o modelo respondeu sem chamar a ferramenta", code="sem_ferramenta")
        c = r.tool_calls[0]
        return f"{c['name']}({c['input']})"

    def pensar():
        r = nv.chat(cfg, system=SISTEMA, messages=[{"role": "user", "content": "Quanto é 17 x 3?"}], model=modelo,
                    reasoning="longo")
        return r.text.strip()[:60]

    return (("resposta simples", simples), ("ao vivo (streaming)", ao_vivo), ("ferramenta", ferramenta),
            ("pensar (raciocínio longo)", pensar))


def checar(cfg: dict, modelos: list[str] | None = None, saida=print) -> dict:
    """{modelo: {item: (ok, detalhe)}}. Não levanta erro: cada item falha sozinho."""
    nv = providers.PROVIDERS["nvidia"]
    if not nv.key(cfg):
        saida("Sem NVIDIA_API_KEY. Crie a chave em build.nvidia.com e cole em Configurações › Modelos "
              "ou no .env (NVIDIA_API_KEY=nvapi-...).")
        return {}
    resultado = {}
    for modelo in modelos or nv.modelos(cfg):
        saida(f"\n== {modelo}")
        resultado[modelo] = {}
        for nome, fn in _itens(nv, cfg, modelo):
            t0 = time.perf_counter()
            try:
                detalhe, ok = fn(), True
            except ProviderError as e:
                detalhe, ok = config.redact(e.message)[:200], False
            seg = time.perf_counter() - t0
            resultado[modelo][nome] = (ok, detalhe)
            saida(f"  {'ok     ' if ok else 'FALHOU '} {nome} ({seg:.1f} s): {detalhe}")
    return resultado


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Teste rápido dos modelos da NVIDIA no Pegasus.")
    ap.add_argument("--modelo", action="append", help="modelo a testar (pode repetir); padrão: os do .env")
    args = ap.parse_args(argv)
    res = checar(config.load_config(), args.modelo)
    if not res:
        return 2
    falhas = sum(1 for itens in res.values() for ok, _ in itens.values() if not ok)
    print(f"\n{falhas} item(ns) com falha." if falhas else "\nTudo certo.")
    return 1 if falhas else 0


if __name__ == "__main__":
    raise SystemExit(main())
