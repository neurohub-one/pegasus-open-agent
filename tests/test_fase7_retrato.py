"""Fase 7, parte 2: termômetro (contas do Python) e retrato semanal (modelo forte, nível "perfil")."""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_retrato_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import config  # noqa: E402
import perfil  # noqa: E402
import providers  # noqa: E402
from providers.base import ChatResult  # noqa: E402
from test_providers import GEMINI_KEY, GROQ_KEY, Patch  # noqa: E402

AGORA = datetime(2026, 12, 20, 12, 0).timestamp()
DIA = 86400


def cfg(**over):
    c = config.load_config()
    c.update({"perfil_ativo": True, "groq_api_key": "", "anthropic_api_key": "", "gemini_api_key": GEMINI_KEY,
              "chat_provedor": "auto", "groq_reserva_conversa": False, "limite_mensal_usd": 0})
    c.update(over)
    return c


def semana(c, semanas_atras, textos, hora=10, inbox=0, andou=0):
    """Anota mensagens espalhadas numa semana (semanas_atras=0 é a semana atual)."""
    for i, t in enumerate(textos):
        ts = datetime.fromtimestamp(AGORA - semanas_atras * 7 * DIA - (i % 6 + 0.5) * DIA)
        ts = ts.replace(hour=hora).timestamp()
        ex = [{"type": "create_note", "path": "01-Inbox/x.md"}] * (inbox if i == 0 else 0) + \
             [{"type": "create_note", "path": "03-Decisoes/x.md"}] * (andou if i == 0 else 0)
        perfil.registrar(c, t, executadas=ex, agora=ts)


class Base(unittest.TestCase):
    def setUp(self):
        perfil.apagar_tudo()
        self.addCleanup(perfil.apagar_tudo)


class TestTermometro(Base):
    def test_semana_igual_ao_normal_nao_aponta_nada(self):
        c = cfg()
        for k in range(0, 4):
            semana(c, k, ["roteiro do curso"] * 6, inbox=2, andou=1)
        t = perfil.termometro(AGORA)
        self.assertTrue(t["suficiente"])
        self.assertEqual(t["semanas_no_normal"], 3)
        self.assertFalse(any(f["fora_do_padrao"] for f in t["frentes"]))
        foco = next(f for f in t["frentes"] if f["id"] == "foco_execucao")
        self.assertEqual((foco["semana"], foco["normal"]), (50, 50))
        self.assertEqual(len(t["frentes"]), 7)  # as 7 frentes do plano

    def test_semana_fora_do_padrao(self):
        c = cfg()
        for k in range(1, 4):
            semana(c, k, ["roteiro do curso animado"] * 6, hora=9, andou=2)
        semana(c, 0, ["travei no orçamento da loja, cansado"] * 6, hora=23)
        t = perfil.termometro(AGORA)
        fora = {f["id"]: f for f in t["frentes"] if f["fora_do_padrao"]}
        self.assertEqual(fora["energia_rotina"]["direcao"], "acima")     # tarde da noite
        self.assertEqual(fora["estado_emocional"]["semana"], 100)
        self.assertEqual(fora["autossabotagem"]["direcao"], "acima")
        self.assertEqual(fora["jeito_decidir"]["direcao"], "abaixo")
        self.assertIn("orcamento", t["temas"]["novos"])

    def test_pouco_dado_nao_aponta(self):
        c = cfg()
        semana(c, 1, ["roteiro"] * 6)
        semana(c, 0, ["travei"] * 2, hora=23)
        t = perfil.termometro(AGORA)
        self.assertFalse(t["suficiente"])
        self.assertFalse(any(f["fora_do_padrao"] for f in t["frentes"]))


class TestRetrato(Base):
    def fake_chat(self, texto="- Você escreve mais de manhã (6 de 6 mensagens).\\nPara observar: o que muda à noite?"):
        enviados = []

        def chat(cfg_, **kw):
            enviados.append(kw)
            return ChatResult(text=texto, model="gemini-fake", provider=kw["chain"][0])

        Patch(self)(providers, "chat", chat)
        return enviados

    def test_retrato_vai_so_para_modelo_forte_e_so_com_contas(self):
        c = cfg(groq_api_key=GROQ_KEY)
        for k in range(0, 3):
            semana(c, k, ["roteiro do curso segredo-xyz"] * 5)
        enviados = self.fake_chat()
        r = perfil.gerar_retrato(c, AGORA)
        self.assertEqual(enviados[0]["nivel"], "perfil")
        self.assertEqual(enviados[0]["chain"], ["gemini"])  # o Groq nunca entra
        corpo = enviados[0]["messages"][0]["content"]
        self.assertIn('"termometro"', corpo)
        self.assertNotIn("segredo-xyz roteiro", corpo)  # só palavras de tema soltas, nunca a frase
        self.assertEqual(perfil.ultimo_retrato()["texto"], r["texto"])
        self.assertFalse(perfil.retrato_vencido(AGORA + 6 * DIA))
        self.assertTrue(perfil.retrato_vencido(AGORA + 7 * DIA))
        # o anterior vai junto na semana seguinte, para dizer o que mudou
        perfil.gerar_retrato(c, AGORA + 7 * DIA)
        dados = json.loads(enviados[1]["messages"][0]["content"].split("\n", 1)[1])
        self.assertEqual(dados["retrato_anterior"], r["texto"])

    def test_sem_modelo_forte_ou_poucos_sinais_ou_desligado(self):
        self.fake_chat()
        semana(cfg(), 0, ["roteiro"] * 3)
        with self.assertRaisesRegex(perfil.PerfilErro, "poucos sinais"):
            perfil.gerar_retrato(cfg(), AGORA)
        semana(cfg(), 1, ["roteiro"] * 8)
        with self.assertRaisesRegex(perfil.PerfilErro, "Claude ou pelo Gemini"):
            perfil.gerar_retrato(cfg(gemini_api_key="", groq_api_key=GROQ_KEY, chat_provedor="groq"), AGORA)
        with self.assertRaisesRegex(perfil.PerfilErro, "desligado"):
            perfil.gerar_retrato(cfg(perfil_ativo=False), AGORA)
        self.assertIsNone(perfil.checar_retrato(cfg(gemini_api_key=""), AGORA))  # checagem automática: silêncio

    def test_checagem_semanal_e_apagar(self):
        enviados = self.fake_chat()
        c = cfg()
        semana(c, 0, ["roteiro"] * 6)
        semana(c, 1, ["roteiro"] * 6)
        self.assertIsNotNone(perfil.checar_retrato(c, AGORA))
        self.assertIsNone(perfil.checar_retrato(c, AGORA + DIA))  # ainda não venceu
        self.assertEqual(len(enviados), 1)
        perfil.apagar_tudo()
        self.assertIsNone(perfil.ultimo_retrato())  # o retrato some junto com o diário


if __name__ == "__main__":
    unittest.main()
