"""Pegasus — trava de vazamento: tira segredos do texto antes de ele sair do computador para uma IA.

A regra de privacidade (docs/PRIVACIDADE.md) diz que chaves de API nunca vão em prompt. Até aqui isso dependia
de ninguém pôr a chave no texto. Só que a pessoa pode colar uma chave, uma senha ou um código de verificação na
conversa, e uma nota do Vault ou a saída de um comando pode trazer um token. Esta trava é a última barreira:
`providers.chat` passa o pedido inteiro por `limpar_mensagens` antes de mandar para qualquer modelo fora do
computador. O modelo local (Ollama, LM Studio) recebe tudo, porque nada sai do PC.

O que some (vira `[oculto]`):
- as chaves configuradas no `.env` e os formatos conhecidos (Groq, Claude, Gemini; via `config.redact`);
- chaves e tokens de outros serviços (OpenAI, NVIDIA, GitHub, AWS, Slack, Stripe, Hugging Face, Telegram),
  JWT e blocos de chave privada;
- valores rotulados: "senha: ...", "password=...", "PIN: ...", "CVV ...", "token: ...", "api key = ...";
- códigos de verificação ("código de verificação 482913", "your OTP is 5521");
- números de cartão (13 a 19 dígitos que passam no teste de Luhn).

É por padrão de texto, então um formato de segredo diferente pode passar; as chaves do próprio `.env` sempre
somem, porque são comparadas pelo valor exato.

Adaptado de `src/ultron/server/ultron_safety.py` do Open Ultron (https://github.com/codeWithNitish01/OpenUltron),
Copyright 2026 Nitish, licença Apache 2.0, por sua vez derivado do OpenJarvis (Apache 2.0). Mudanças: padrões em
português, separador "é" só com valor que tem número ou símbolo, cartão só com o primeiro dígito de bandeiras
conhecidas, e a limpeza percorre as mensagens da conversa. Créditos e licença: THIRD_PARTY_NOTICES.md.
"""
from __future__ import annotations

import copy
import re

import config

OCULTO = "[oculto]"

_PADROES = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)", re.S),
    re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}"),                                   # OpenAI, OpenRouter, Anthropic
    re.compile(r"\b(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{16,}"),               # Stripe
    re.compile(r"\bgsk_[A-Za-z0-9]{16,}"),                                      # Groq
    re.compile(r"\bnvapi-[A-Za-z0-9_\-]{20,}"),                                 # NVIDIA
    re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}"),                                   # Google
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}|\bgithub_pat_[A-Za-z0-9_]{20,}"),  # GitHub
    re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),                               # AWS
    re.compile(r"\bxox[abposr]-[A-Za-z0-9\-]{10,}"),                            # Slack
    re.compile(r"\bhf_[A-Za-z0-9]{30,}"),                                       # Hugging Face
    re.compile(r"\b\d{8,10}:AA[A-Za-z0-9_\-]{30,}"),                            # robô do Telegram
    re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}"),  # JWT
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9_\-.=]{20,}"),                        # cabeçalho de autorização
)

_ROTULO = (r"senha|password|passcode|passwd|pwd|pin|cvv|cvc|token|secret|segredo|"
           r"api[ _\-]?key|chave d[ae] api|access[ _\-]?token|auth[ _\-]?token")
_VALOR = r"[^\s\"'`<>,;]"
# "senha: hunter2", "password = abc", "token: xyz" (dois-pontos ou igual: qualquer valor de 3+ caracteres).
_ROTULADO = re.compile(rf"(?i)\b({_ROTULO})(\s*[:=]\s*)({_VALOR}{{3,}})")
# "minha senha é hunter2!", "the password is 1234": só quando o valor tem número ou símbolo, para não
# esconder palavras comuns ("a senha é importante").
_ROTULADO_E = re.compile(r"(?i)\b(senha|password|passcode|pin|cvv|cvc)(\s+(?:é|e|is|era|was)\s+)"
                         r"((?=[^\s\"'`<>,;]*[\d!@#$%&*?+=_\-])[^\s\"'`<>,;]{3,})")
# "código de verificação: 482913", "seu código de acesso é 5521", "your OTP is 482913".
_CODIGO = re.compile(
    r"(?i)\b(otp|2fa|one[- ]time(?: code| password)?|verification code|security code|login code|"
    r"c[oó]digo (?:de |do )?(?:verifica[cç][aã]o|confirma[cç][aã]o|acesso|seguran[cç]a|login|"
    r"autentica[cç][aã]o|sms|uso [uú]nico))\b"
    r"([^.\n\d]{0,40}?)\b(\d{4,8})\b")
# Cartão: 13 a 19 dígitos seguidos, ou em grupos de 4 (Amex: 4-6-5), começando como as bandeiras conhecidas.
# Telefone com DDD ("65 99999-9999") não tem esse formato.
_CARTAO = re.compile(r"(?<![\d.,+])(?:[2-6]\d{12,18}|[2-6]\d{3}(?:[ \-]\d{4}){3}(?:[ \-]\d{1,3})?"
                     r"|3[47]\d{2}[ \-]\d{6}[ \-]\d{5})(?!\d)")


def _luhn(digitos: str) -> bool:
    total, dobra = 0, False
    for ch in reversed(digitos):
        d = int(ch)
        if dobra:
            d = d * 2 - 9 if d > 4 else d * 2
        total, dobra = total + d, not dobra
    return total % 10 == 0


def _cartao(m: re.Match) -> str:
    digitos = re.sub(r"\D", "", m.group(0))
    return OCULTO if 13 <= len(digitos) <= 19 and _luhn(digitos) else m.group(0)


def limpar(texto) -> str:
    """Devolve o texto sem chaves, tokens, senhas rotuladas, códigos de verificação e números de cartão."""
    if not texto:
        return texto if isinstance(texto, str) else ""
    s = config.redact(str(texto))
    s = re.sub(r"[A-Za-z0-9_\-]*••••", OCULTO, s)  # a chave do .env que o config.redact já mascarou
    for rx in _PADROES:
        s = rx.sub(OCULTO, s)
    s = _ROTULADO.sub(lambda m: m.group(1) + m.group(2) + OCULTO, s)
    s = _ROTULADO_E.sub(lambda m: m.group(1) + m.group(2) + OCULTO, s)
    s = _CODIGO.sub(lambda m: m.group(1) + m.group(2) + OCULTO, s)
    return _CARTAO.sub(_cartao, s)


def tem_segredo(texto) -> bool:
    return bool(texto) and limpar(texto) != str(texto)


# Campos de mensagem que carregam texto de verdade. Ficam de fora os que são estrutura (ids, nomes de
# ferramenta), os argumentos de chamada de ferramenta (JSON que o próprio modelo escreveu) e as imagens.
_CAMPOS_TEXTO = ("content", "text")


def _limpar_valor(valor, contador: list):
    if isinstance(valor, str):
        novo = limpar(valor)
        if novo != valor:
            contador[0] += 1
        return novo
    if isinstance(valor, list):
        return [_limpar_valor(v, contador) for v in valor]
    if isinstance(valor, dict):
        if valor.get("type") in ("image", "image_url", "input_image", "document"):
            return valor
        return {k: (_limpar_valor(v, contador) if k in _CAMPOS_TEXTO else v) for k, v in valor.items()}
    return valor


def limpar_mensagens(messages: list) -> tuple[list, int]:
    """Cópia das mensagens com o texto limpo, e quantos textos mudaram. A lista original não muda."""
    contador = [0]
    limpas = [_limpar_valor(copy.copy(m), contador) if isinstance(m, dict) else m for m in (messages or [])]
    return limpas, contador[0]


def limpar_pedido(system: str, messages: list) -> tuple[str, list, int]:
    """Limpa o prompt de sistema e as mensagens de um pedido. Devolve (system, messages, quantos mudaram)."""
    novo_system = limpar(system or "")
    limpas, n = limpar_mensagens(messages)
    return novo_system, limpas, n + (1 if novo_system != (system or "") else 0)
