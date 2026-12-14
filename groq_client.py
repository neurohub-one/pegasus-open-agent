"""Compatibilidade: o cliente Groq mudou para `providers/groq.py` (Fase 1).

`import groq_client` continua funcionando e devolve o MESMO módulo (não uma cópia), então código antigo
e testes que trocam `groq_client._request` continuam afetando o cliente de verdade.
"""
import sys

from providers import groq as _groq

sys.modules[__name__] = _groq
