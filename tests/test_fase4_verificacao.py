"""Fase 4: ciclo de verificação do OpenCode (critérios de aceite, conferência e devolução).

Sem IA real. A integração usa um opencode-cli de mentira (script) que só termina o trabalho quando o
Pegasus devolve com o erro.
"""
import json
import os
import stat
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_verif_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import chat_store  # noqa: E402
import config  # noqa: E402
import opencode_bridge  # noqa: E402
import providers  # noqa: E402
import vault  # noqa: E402
import verificacao as vf  # noqa: E402
from providers.base import ChatResult  # noqa: E402

IS_POSIX = os.name != "nt"
CLAUDE_KEY = "sk-ant-" + "v" * 30

SPEC = """# SPEC — Teste

## Objetivo
Criar o arquivo pronto.

## Critérios de Pronto
- arquivo criado

## Critérios de Aceite
- [comando] `test -f pronto.txt`
- [arquivo] pronto.txt
- [contém] pronto.txt :: tudo certo
- [manual] O relato explica o que foi feito
- linha solta que não é critério
- [contem] sem separador

## Outra seção
- [arquivo] nao-conta.txt
"""


def _cfg(tmp: Path, **over):
    cfg = config.load_config()
    cfg.update({"obsidian_vault_path": str(tmp / "vault"), "anthropic_api_key": "", "gemini_api_key": "",
                "groq_api_key": "", "chat_provedor": "auto", "maos_tempo_limite": 10,
                "opencode_db_path": str(tmp / "nao-existe.db")})
    cfg.update(over)
    return cfg


class Base(unittest.TestCase):
    def setUp(self):
        chat_store.init()
        self.tmp = Path(tempfile.mkdtemp(prefix="verif_t_"))
        self.work = self.tmp / "work"
        self.work.mkdir()
        (self.tmp / "vault").mkdir()
        self.cfg = _cfg(self.tmp)


class TestCriterios(Base):
    def test_extrai_so_a_secao_certa(self):
        cs = vf.extrair_criterios(SPEC)
        self.assertEqual([(c.tipo, c.texto) for c in cs], [
            ("comando", "test -f pronto.txt"), ("arquivo", "pronto.txt"),
            ("contem", "pronto.txt :: tudo certo"), ("manual", "O relato explica o que foi feito")])
        self.assertEqual((cs[2].arquivo, cs[2].trecho), ("pronto.txt", "tudo certo"))
        self.assertEqual(vf.extrair_criterios("# SPEC\n\n## Objetivo\nx"), [])

    @unittest.skipUnless(IS_POSIX, "usa comandos do bash")
    def test_conferencia_medivel(self):
        cs = [c for c in vf.extrair_criterios(SPEC) if c.tipo != "manual"]
        conf = vf.conferir(self.cfg, cs, self.work)
        self.assertEqual([r.ok for r in conf.resultados], [False, False, False])
        (self.work / "pronto.txt").write_text("Tudo certo por aqui", encoding="utf-8")
        conf = vf.conferir(self.cfg, cs, self.work)
        self.assertTrue(conf.aprovada, conf.resultados)
        # Caminho fora da pasta e comando da lista de bloqueados (inofensivo se rodasse) falham sem rodar.
        ruins = [vf.Criterio("arquivo", "../fora.txt", arquivo="../fora.txt"),
                 vf.Criterio("arquivo", "/etc/hostname", arquivo="/etc/hostname"),
                 vf.Criterio("comando", "cat .env")]
        conf = vf.conferir(self.cfg, ruins, self.work)
        self.assertEqual([r.ok for r in conf.resultados], [False, False, False])
        self.assertIn("bloqueado", conf.resultados[2].detalhe)

    def test_manual_sem_modelo_forte_fica_para_a_pessoa(self):
        r = vf.julgar_manuais(self.cfg, [vf.Criterio("manual", "x")], "relato", [])
        self.assertEqual((r[0].ok, r[0].detalhe[:10]), (None, "a conferir"))

    def test_manual_julgado_pelo_modelo_forte(self):
        cfg = dict(self.cfg, anthropic_api_key=CLAUDE_KEY)
        resp = ChatResult(text='```json\n{"criterios": [{"n": 1, "ok": false, "motivo": "não explicou"}]}\n```',
                          model="m", provider="claude")
        with mock.patch.object(providers, "chat", return_value=resp) as chat:
            r = vf.julgar_manuais(cfg, [vf.Criterio("manual", "explica")], "relato", [])
        self.assertEqual(chat.call_args.kwargs["chain"], ["claude"])  # só modelo forte julga
        self.assertEqual((r[0].ok, r[0].detalhe), (False, "revisor: não explicou"))
        with mock.patch.object(providers, "chat", return_value=ChatResult(text="sei lá", model="m", provider="claude")):
            r = vf.julgar_manuais(cfg, [vf.Criterio("manual", "explica")], "relato", [])
        self.assertIsNone(r[0].ok)

    def test_mensagem_de_retorno_tem_o_erro_exato(self):
        conf = vf.Conferencia([vf.Resultado("comando", "pytest", False, "código de saída 1", "E   assert 1 == 2"),
                               vf.Resultado("arquivo", "a.txt", True, "ok")])
        msg = vf.mensagem_de_retorno(conf, 1)
        self.assertIn("assert 1 == 2", msg)
        self.assertIn("devolução 1 de 3", msg)
        self.assertNotIn("a.txt", msg)
        self.assertIn("❌", vf.relatorio_md(conf, 0))


class TestCiclo(Base):
    def _run(self, tentativa=0, spec=SPEC):
        vp = self.cfg["obsidian_vault_path"]
        rel = vault.create_note(vp, "04-Projetos-OpenCode", "Teste",
                                vault.compose_note({"tipo": "projeto-opencode", "status": "enviado"}, spec),
                                slug_suffix="spec")
        chat = chat_store.create_chat("Teste", kind="opencode")
        rid = chat_store.create_opencode_run({"title": "Teste", "agent": "dev", "spec_path": rel, "status": "done",
                                              "exit_code": 0, "chat_id": chat["id"], "workdir": str(self.work),
                                              "verificar": 1, "tentativa": tentativa})
        return rid, chat["id"], rel

    @unittest.skipUnless(IS_POSIX, "usa comandos do bash")
    def test_falha_devolve_e_depois_para(self):
        rid, chat_id, _ = self._run()
        devolver = mock.Mock()
        out = vf.depois_da_execucao(self.cfg, rid, devolver=devolver)
        self.assertEqual(out["status"], "devolvida")
        cfg_, run_, msg, tent = devolver.call_args.args
        self.assertEqual((run_["id"], tent), (rid, 1))
        self.assertIn("pronto.txt", msg)
        # Não confere duas vezes a mesma execução.
        self.assertIsNone(vf.depois_da_execucao(self.cfg, rid, devolver=devolver))
        rid3, chat3, rel3 = self._run(tentativa=vf.MAX_DEVOLUCOES)
        out = vf.depois_da_execucao(self.cfg, rid3, devolver=devolver)
        self.assertEqual(out["status"], "parada")
        self.assertEqual(devolver.call_count, 1)
        self.assertIn("Parei aqui", chat_store.get_messages(chat3)[-1]["content"])
        fm, _ = vault.split_frontmatter(vault.read_note(self.cfg["obsidian_vault_path"], rel3)["content"])
        self.assertEqual(fm["conferencia"], "falhou")

    @unittest.skipUnless(IS_POSIX, "usa comandos do bash")
    def test_aprovada_marca_o_spec(self):
        (self.work / "pronto.txt").write_text("tudo certo", encoding="utf-8")
        rid, chat_id, rel = self._run()
        out = vf.depois_da_execucao(self.cfg, rid, devolver=mock.Mock())
        self.assertEqual(out["status"], "aprovada")
        fm, _ = vault.split_frontmatter(vault.read_note(self.cfg["obsidian_vault_path"], rel)["content"])
        self.assertEqual(fm["conferencia"], "aprovada")
        ultima = chat_store.get_messages(chat_id)[-1]["content"]
        self.assertIn("Entrega aprovada", ultima)
        self.assertIn("❔", ultima)  # o [manual] fica para a pessoa (sem modelo forte)

    def test_execucao_com_erro_ou_sem_criterios_e_pulada(self):
        rid, chat_id, _ = self._run()
        chat_store.update_opencode_run(rid, status="error", exit_code=1)
        self.assertEqual(vf.depois_da_execucao(self.cfg, rid, devolver=mock.Mock())["status"], "pulada")
        rid, chat_id, _ = self._run(spec="# SPEC\n\n## Objetivo\nx\n")
        self.assertEqual(vf.depois_da_execucao(self.cfg, rid, devolver=mock.Mock())["status"], "pulada")


FAKE_CLI = r'''
import sys, pathlib
msg = sys.argv[-1]
if "conferência automática" in msg:
    pathlib.Path("pronto.txt").write_text("tudo certo", encoding="utf-8")
    print("Corrigi: criei pronto.txt.")
else:
    print("Fiz metade do trabalho.")
'''


@unittest.skipUnless(IS_POSIX, "o opencode-cli de mentira é um script do shell")
class TestIntegracaoComOpenCode(Base):
    def test_spec_volta_corrigido_e_passa(self):
        fake_py = self.tmp / "fake_cli.py"
        fake_py.write_text(FAKE_CLI, encoding="utf-8")
        cli = self.tmp / "opencode-cli"
        cli.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{fake_py}" "$@"\n', encoding="utf-8")
        cli.chmod(cli.stat().st_mode | stat.S_IEXEC)
        cfg = dict(self.cfg, opencode_cli_path=str(cli), opencode_workdir=str(self.work))
        spec = SPEC.replace("- [manual] O relato explica o que foi feito\n", "")
        out = opencode_bridge.start_run(cfg, {"title": "Teste ciclo", "agent": "dev", "spec_markdown": spec,
                                              "workdir": str(self.work)})
        chat_id = out["chat"]["id"]
        fim = time.time() + 30
        textos = []
        while time.time() < fim:
            textos = [m["content"] for m in chat_store.get_messages(chat_id)]
            if any("Entrega aprovada" in t or "Parei aqui" in t for t in textos):
                break
            time.sleep(0.3)
        tudo = "\n---\n".join(textos)
        self.assertIn("Fiz metade", tudo)
        self.assertIn("Pegasus devolveu ao OpenCode", tudo)
        self.assertIn("Corrigi", tudo)
        self.assertIn("Entrega aprovada", tudo, tudo)
        runs = chat_store.list_opencode_runs_for_chat(chat_id, 5)
        self.assertEqual(sorted(r["tentativa"] for r in runs), [0, 1])
        self.assertTrue(all(r["verificacao_json"] for r in runs))
        self.assertEqual(json.loads(runs[0]["verificacao_json"])["resumo"]["falhas"], 0)


if __name__ == "__main__":
    unittest.main()
