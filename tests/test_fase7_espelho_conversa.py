"""Fase 7, parte 3: espelho na conversa com a regra anti-viés.

O comentário ("Pelo seu padrão") é montado pelo Python a partir do diário, fica fora da resposta e nunca entra no
pedido ao modelo; não aparece no modo Avaliar nem com modo de conversa; o placar e as notas não mudam.
"""
import os
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_espelho_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import brain  # noqa: E402
import chat_store  # noqa: E402
import config  # noqa: E402
import perfil  # noqa: E402
import vault  # noqa: E402
from test_providers import GROQ_KEY, FakeGroq  # noqa: E402

NOITE = datetime(2026, 12, 20, 20, 0).timestamp()
DIA = 86400


class Base(unittest.TestCase):
    def setUp(self):
        perfil.apagar_tudo()
        self.addCleanup(perfil.apagar_tudo)
        self.tmp = Path(tempfile.mkdtemp(prefix="pegasus_espelho_vault_"))
        self.vp = str(self.tmp / "Vault")
        vault.ensure_vault(self.vp)
        chat_store.init()

    def cfg(self, **over):
        c = config.load_config()
        c.update({"obsidian_vault_path": self.vp, "busca_semantica": False, "groq_api_key": "",
                  "anthropic_api_key": "", "gemini_api_key": "", "chat_provedor": "auto",
                  "groq_reserva_conversa": False, "perfil_ativo": True})
        c.update(over)
        return c

    def tema_parado(self, agora=NOITE):
        for i in range(4):
            perfil.registrar(self.cfg(), "pensando na barbearia de novo", agora=agora - (i + 1) * DIA)


class TestComentario(Base):
    def test_tema_que_volta_sem_andar(self):
        self.tema_parado()
        c = perfil.comentario(self.cfg(), "Quero começar a barbearia", chat_id="c1", agora=NOITE)
        self.assertEqual(c["tipo"], "tema_parado")
        self.assertEqual(c["rotulo"], "Pelo seu padrão")
        self.assertIn("barbearia em 4 mensagens", c["texto"])
        self.assertIsNone(perfil.comentario(self.cfg(), "Quero começar a barbearia", chat_id="c1", agora=NOITE + 60))
        self.assertIsNotNone(perfil.comentario(self.cfg(), "Quero começar a barbearia", chat_id="c2", agora=NOITE))
        self.assertIsNotNone(perfil.comentario(self.cfg(), "Quero começar a barbearia", chat_id="c1",
                                               agora=NOITE + DIA + 60))  # passou 24 h

    def test_quando_nao_aparece(self):
        self.tema_parado()
        msg = "Quero começar a barbearia"
        self.assertIsNone(perfil.comentario(self.cfg(perfil_ativo=False), msg, agora=NOITE))
        self.assertIsNone(perfil.comentario(self.cfg(), msg, mode="avaliar", agora=NOITE))  # placar: nunca
        self.assertIsNone(perfil.comentario(self.cfg(), msg, modo_conversa="critico", agora=NOITE))
        self.assertIsNone(perfil.comentario(self.cfg(), "O que é uma barbearia?", agora=NOITE))  # não é plano

    def test_horario_em_que_as_ideias_andam(self):
        manha = datetime(2026, 12, 20, 9, 0).timestamp()
        for i in range(5):
            perfil.registrar(self.cfg(), "decidi o orçamento", agora=manha - (i + 1) * DIA,
                             executadas=[{"type": "create_note", "path": "03-Decisoes/x.md"}])
        c = perfil.comentario(self.cfg(), "Qual o próximo passo do site?", agora=NOITE)
        self.assertEqual(c["tipo"], "horario")
        self.assertIn("100% das suas ideias que andaram", c["texto"])
        self.assertIn("de manhã", c["texto"])
        self.assertIsNone(perfil.comentario(self.cfg(), "Qual o próximo passo do site?", agora=manha))  # já é manhã


class TestAntiVies(Base):
    def test_comentario_fica_fora_da_resposta_e_do_pedido(self):
        self.tema_parado(agora=datetime.now().timestamp())
        fake = FakeGroq(self, [{"content": "Vamos pelo primeiro passo."}])
        out = brain.handle_chat(self.cfg(groq_api_key=GROQ_KEY), {"message": "Quero começar a barbearia"})
        esp = out["assistant_message"]["meta"]["espelho"]
        self.assertIn("barbearia", esp["texto"])
        self.assertNotIn(esp["texto"], out["assistant_message"]["content"])
        enviado = str(fake.sent)
        self.assertNotIn("Pelo seu padrão", enviado)  # o perfil nunca vai no pedido ao modelo
        self.assertNotIn("O que está travando", enviado)
        guardada = chat_store.get_messages(out["chat_id"])[-1]
        self.assertEqual(guardada["content"], out["assistant_message"]["content"])

    def test_placar_e_nota_iguais_com_e_sem_espelho(self):
        self.tema_parado(agora=datetime.now().timestamp())
        avaliar = {"tool_calls": [("create_note", {
            "folder": "02-Ideias-Avaliadas", "title": "Barbearia online", "body": "Agenda para barbearia.",
            "scores": {"retorno": 8, "velocidade": 6, "esforco": 4}})], "content": ""}
        resultados = []
        for ligado in (True, False):
            self.vp = str(self.tmp / f"Vault-{ligado}")  # cofre novo em cada rodada: mesmo ponto de partida
            vault.ensure_vault(self.vp)
            fake = FakeGroq(self, [avaliar, {"content": "Avaliei."}])
            out = brain.handle_chat(self.cfg(groq_api_key=GROQ_KEY, perfil_ativo=ligado),
                                    {"message": "Quero começar a barbearia, avalie", "mode": "avaliar"})
            acao = out["assistant_message"]["actions"][0]
            nota = vault.read_note(self.vp, acao["path"])
            resultados.append((acao["score"], nota["content"], fake.sent[0]["messages"][0]["content"],
                               "espelho" in out["assistant_message"]["meta"]))
        self.assertEqual(resultados[0][0], resultados[1][0])  # placar igual
        self.assertEqual(resultados[0][1], resultados[1][1])  # nota igual
        self.assertEqual(resultados[0][2], resultados[1][2])  # mesmo pedido ao modelo
        self.assertFalse(resultados[0][3])                    # e nada de espelho no modo Avaliar


if __name__ == "__main__":
    unittest.main()
