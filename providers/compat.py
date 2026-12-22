"""Pegasus — provedores no formato da OpenAI (Chat Completions): NVIDIA e modelo local.

- **nvidia**: a API da NVIDIA (build.nvidia.com), com a chave `NVIDIA_API_KEY` (começa com `nvapi-`).
  Nível "público" na regra de privacidade, como a Groq.
- **local**: um servidor de modelo rodando neste PC (Ollama, LM Studio, NIM local, llama.cpp...). Usa
  `LOCAL_IA_URL` quando preenchido; vazio, procura sozinho o Ollama (porta 11434) e o LM Studio (1234).
  Nada sai do computador, então ele pode receber a conversa e as notas.

Os dois falam o mesmo protocolo da Groq, então reaproveitam a conversão de mensagens e ferramentas dela.
"""
from __future__ import annotations

import json
import logging
import os
import socket
import threading
import time
import urllib.error
import urllib.request

import config
from providers import groq as _g
from providers.base import NIVEL_FORTE, NIVEL_PUBLICO, ChatResult, ProviderError

log = logging.getLogger("pegasus.compat")

USER_AGENT = "Pegasus/1.0"
LOCAL_PORTAS = ("http://127.0.0.1:11434/v1", "http://127.0.0.1:1234/v1")  # Ollama, LM Studio
_DETECTA_TTL = 60.0


class _Compat:
    NAME = ""
    NIVEL = NIVEL_PUBLICO
    ROTULO = ""
    TIMEOUT = 60

    # ---------------------------------------------------------------- configuração
    def base_url(self, cfg: dict) -> str:
        raise NotImplementedError

    def key(self, cfg: dict) -> str:
        return ""

    def modelo(self, cfg: dict) -> str:
        raise NotImplementedError

    def is_configured(self, cfg: dict) -> bool:
        return bool(self.base_url(cfg) and self.modelo(cfg))

    # ---------------------------------------------------------------- HTTP
    def _erro(self, msg: str, status: int = 502, code: str = "", upstream=None) -> ProviderError:
        return ProviderError(msg, status=status, code=code or f"{self.NAME}_error", upstream_status=upstream,
                             provider=self.NAME)

    def _headers(self, cfg: dict) -> dict:
        h = {"User-Agent": USER_AGENT, "Accept": "application/json", "Content-Type": "application/json"}
        k = self.key(cfg)
        if k:
            h["Authorization"] = f"Bearer {k}"
        return h

    def _abrir(self, cfg: dict, path: str, body: bytes | None, timeout: float):
        req = urllib.request.Request(self.base_url(cfg).rstrip("/") + path, data=body, headers=self._headers(cfg),
                                     method="POST" if body is not None else "GET")
        try:
            return urllib.request.urlopen(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            try:
                detalhe = config.redact(_g._error_detail(e.read()))
            except Exception:
                detalhe = ""
            if e.code == 401:
                raise self._erro(f"Chave {self.ROTULO} inválida ou expirada. Atualize em Configurações.", 401,
                                 f"{self.NAME}_unauthorized", 401) from None
            if e.code == 429:
                err = self._erro(f"Limite de uso {self.ROTULO} atingido.", 502, f"{self.NAME}_http_429", 429)
                err.retry_after = _g.retry_after(e)
                raise err from None
            raise self._erro(f"Erro {self.ROTULO}: {detalhe or 'HTTP ' + str(e.code)}",
                             502 if e.code >= 500 else 400, f"{self.NAME}_http_{e.code}", e.code) from None
        except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError) as e:
            reason = getattr(e, "reason", e)
            if isinstance(reason, (socket.timeout, TimeoutError)) or "timed out" in str(reason).lower():
                raise self._erro(f"{self.ROTULO} demorou demais para responder.", 504, f"{self.NAME}_timeout") from None
            raise self._erro(f"Sem conexão com {self.ROTULO}.", 502, f"{self.NAME}_network") from None

    # ---------------------------------------------------------------- conversa
    def chat(self, cfg: dict, *, system: str, messages: list, tools=None, temperature: float = 0.3,
             reasoning: str = "curto", on_text=None, model: str | None = None) -> ChatResult:
        modelo = model or self.modelo(cfg)
        if not modelo:
            raise self._erro(f"{self.ROTULO} sem modelo escolhido.", 400, f"{self.NAME}_sem_modelo")
        wire = _g._to_openai_messages(system, messages)
        payload = _g._chat_payload(modelo, wire, temperature, tools, reasoning, stream=bool(on_text))
        payload.pop("reasoning_effort", None)
        payload["max_tokens"] = payload.pop("max_completion_tokens")
        self._ajustar(payload, modelo, reasoning)
        if on_text:
            payload.pop("stream_options", None)
        t0 = time.perf_counter()
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        texto, pend, usage, fim = [], {}, {"input_tokens": 0, "output_tokens": 0}, ""
        with self._abrir(cfg, "/chat/completions", body, self.TIMEOUT) as resp:
            if on_text:
                for raw in resp:
                    linha = raw.decode("utf-8", errors="replace").strip()
                    if not linha.startswith("data:"):
                        continue
                    dado = linha[5:].strip()
                    if dado == "[DONE]":
                        break
                    try:
                        ev = json.loads(dado)
                    except ValueError:
                        continue
                    u = _g._usage(ev)
                    if u["input_tokens"] or u["output_tokens"]:
                        usage = u
                    for ch in ev.get("choices") or []:
                        d = ch.get("delta") or {}
                        if d.get("content"):
                            texto.append(d["content"])
                            on_text(d["content"])
                        for tc in d.get("tool_calls") or []:
                            slot = pend.setdefault(tc.get("index", 0), {"id": "", "function": {"name": "", "arguments": ""}})
                            slot["id"] = tc.get("id") or slot["id"]
                            fn = tc.get("function") or {}
                            slot["function"]["name"] += fn.get("name") or ""
                            slot["function"]["arguments"] += fn.get("arguments") or ""
                        fim = ch.get("finish_reason") or fim
                calls = _g._parse_tool_calls([pend[i] for i in sorted(pend)])
            else:
                try:
                    data = json.loads(resp.read().decode("utf-8"))
                    ch = data["choices"][0]
                    msg = ch["message"]
                except (ValueError, KeyError, IndexError, TypeError):
                    raise self._erro(f"Resposta inesperada de {self.ROTULO}.") from None
                texto.append(msg.get("content") or "")
                calls = _g._parse_tool_calls(msg.get("tool_calls"))
                usage = _g._usage(data)
                fim = ch.get("finish_reason") or ""
        content = _g.sem_raciocinio("".join(texto))
        if not content.strip() and not calls:
            raise self._erro(f"{self.ROTULO} devolveu uma resposta vazia.", 502, f"{self.NAME}_empty", 503)
        return ChatResult(text=content, model=modelo, provider=self.NAME, tool_calls=calls, usage=usage,
                          latency_ms=int((time.perf_counter() - t0) * 1000), stop_reason=fim)

    def _ajustar(self, payload: dict, modelo: str, reasoning: str) -> None:
        """Parâmetros próprios de cada modelo (padrão: nenhum)."""

    def test_connection(self, cfg: dict) -> dict:
        try:
            with self._abrir(cfg, "/models", None, 10) as resp:
                data = json.loads(resp.read().decode("utf-8") or "{}")
            return {"ok": True, "message": f"{self.ROTULO} respondeu.", "models_available": len(data.get("data") or [])}
        except ProviderError as e:
            return {"ok": False, "error": e.message, "status": e.status}
        except ValueError:
            return {"ok": False, "error": f"{self.ROTULO} respondeu algo inesperado.", "status": 502}


NVIDIA_MODELO = "nvidia/nemotron-3.5-super-vl-120b-a12b"
NVIDIA_RESERVA = "moonshotai/kimi-k3.1-pro"
NVIDIA_ANTIGO = "meta/llama-3.3-70b-instruct"  # padrão até 22/12/2026: quem ficou com ele no .env passa ao novo


class Nvidia(_Compat):
    """NVIDIA (build.nvidia.com), API no formato da OpenAI. Dois modelos na mesma chave (pedido do Lucas,
    22/12/2026): o Nemotron 3.5 Super na frente e o Kimi K3.1 Pro de reserva. Se o primeiro falhar antes de
    escrever qualquer coisa na tela (modelo fora do ar, nome errado, demora, resposta vazia), o segundo tenta.
    Chave errada e limite de uso não trocam de modelo: valem para a conta inteira."""

    NAME = "nvidia"
    NIVEL = NIVEL_PUBLICO
    ROTULO = "da NVIDIA"
    TIMEOUT = 120  # modelos grandes, às vezes pensando antes de responder
    NAO_TROCA = ("nvidia_unauthorized", "nvidia_http_429")

    def key(self, cfg):
        return (cfg.get("nvidia_api_key") or os.environ.get("NVIDIA_API_KEY") or "").strip()

    def base_url(self, cfg):
        return (cfg.get("nvidia_url") or "https://integrate.api.nvidia.com/v1").strip() if self.key(cfg) else ""

    def modelo(self, cfg):
        m = (cfg.get("nvidia_modelo") or "").strip()
        return NVIDIA_MODELO if not m or m == NVIDIA_ANTIGO else m

    def modelos(self, cfg) -> list[str]:
        """O modelo principal e, se não estiver desligado, o de reserva (sem repetir)."""
        reserva = str(cfg.get("nvidia_modelo_reserva") if cfg.get("nvidia_modelo_reserva") is not None
                      else NVIDIA_RESERVA).strip()
        out = [self.modelo(cfg)]
        if reserva and reserva != "desligado" and reserva not in out:
            out.append(reserva)
        return out

    def _ajustar(self, payload: dict, modelo: str, reasoning: str) -> None:
        nome = modelo.casefold()
        if "nemotron" in nome:
            # Nemotron 3.5: o "pensar" é ligado pelo template do chat; só no raciocínio longo (é mais lento).
            payload["chat_template_kwargs"] = {"enable_thinking": reasoning == "longo"}
        elif "kimi" in nome or "moonshot" in nome:
            payload["reasoning_effort"] = "high" if reasoning == "longo" else "low"

    def chat(self, cfg: dict, *, system: str, messages: list, tools=None, temperature: float = 0.3,
             reasoning: str = "curto", on_text=None, model: str | None = None) -> ChatResult:
        if model:
            return super().chat(cfg, system=system, messages=messages, tools=tools, temperature=temperature,
                                reasoning=reasoning, on_text=on_text, model=model)
        escritos = []

        def acompanhar(pedaco):
            escritos.append(pedaco)
            on_text(pedaco)

        candidatos = self.modelos(cfg)
        for i, m in enumerate(candidatos):
            try:
                return super().chat(cfg, system=system, messages=messages, tools=tools, temperature=temperature,
                                    reasoning=reasoning, on_text=acompanhar if on_text else None, model=m)
            except ProviderError as e:
                ultimo = i == len(candidatos) - 1
                if ultimo or escritos or e.code in self.NAO_TROCA:
                    raise
                log.warning("NVIDIA: modelo %s falhou (%s); tentando %s.", m, e.code, candidatos[i + 1])
        raise self._erro("NVIDIA sem modelo escolhido.", 400, "nvidia_sem_modelo")


class Local(_Compat):
    NAME = "local"
    NIVEL = NIVEL_FORTE  # não sai do computador
    ROTULO = "do modelo local"
    TIMEOUT = 180  # modelo no próprio PC pode ser lento

    def __init__(self):
        self._lock = threading.Lock()
        self._achado: tuple[float, str, str] | None = None  # (quando, url, modelo)

    def _detectar(self, cfg) -> tuple[str, str]:
        """Procura um servidor local (Ollama, LM Studio). Guarda a resposta por 1 minuto."""
        if (cfg.get("local_ia_url") or "").strip() == "desligado":
            return "", ""
        with self._lock:
            if self._achado and time.monotonic() - self._achado[0] < _DETECTA_TTL:
                return self._achado[1], self._achado[2]
        url, modelo = "", ""
        candidatos = [(cfg.get("local_ia_url") or "").strip()] if (cfg.get("local_ia_url") or "").strip() else LOCAL_PORTAS
        for base in candidatos:
            try:
                req = urllib.request.Request(base.rstrip("/") + "/models", headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=0.6) as r:
                    data = json.loads(r.read().decode("utf-8") or "{}")
                ids = [str(m.get("id")) for m in data.get("data") or [] if isinstance(m, dict) and m.get("id")]
                ids = [i for i in ids if "embed" not in i.lower()]
                if ids or cfg.get("local_ia_modelo"):
                    url, modelo = base, (cfg.get("local_ia_modelo") or "").strip() or ids[0]
                    break
            except Exception:
                continue
        with self._lock:
            self._achado = (time.monotonic(), url, modelo)
        return url, modelo

    def esquecer(self):
        with self._lock:
            self._achado = None

    def base_url(self, cfg):
        return self._detectar(cfg)[0]

    def modelo(self, cfg):
        return self._detectar(cfg)[1]


nvidia = Nvidia()
local = Local()
