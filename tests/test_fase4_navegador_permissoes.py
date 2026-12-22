"""Fase 4: política de permissões em 3 níveis do OpenCode Navegador (navegador_protocolo.avaliar/confirmar).

Contrato em docs/INTENCAO_E_NAVEGADOR.md, seção 3. Nada aqui abre navegador: só a decisão e o log."""
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import navegador_protocolo as nav  # noqa: E402
LIBERADO = nav.Politica(sites_autenticados=("exemplo-social.com",))


class TestNiveis(unittest.TestCase):
    def test_nivel1_leitura_publica_roda_direto(self):
        d = nav.avaliar({"acao": "abrir", "url": "https://www.google.com/search?q=cafe"})
        self.assertEqual((d["nivel"], d["nome_nivel"], d["desfecho"], d["proximo"]),
                         (1, "leitura_publica", "aprovado", "executar"))
        self.assertFalse(d["requer_confirmacao"])
        for acao in ({"acao": "ler"}, {"acao": "rolar"}, {"acao": "extrair", "alvo": {"seletor": "table"}},
                     {"acao": "clicar", "alvo": {"seletor": "#aba-2", "texto_esperado": "Próxima página"}},
                     {"acao": "digitar", "alvo": {"seletor": "input[name=q]"}, "texto": "café especial"}):
            self.assertEqual(nav.avaliar(acao)["nivel"], 1, acao)

    def test_nivel1_pode_pedir_confirmacao_simples(self):
        d = nav.avaliar({"acao": "ler"}, politica=nav.Politica(nivel1="confirmar"))
        self.assertEqual((d["nivel"], d["desfecho"], d["proximo"]), (1, "aguardando_confirmacao", "perguntar_a_pessoa"))

    def test_nivel2_so_em_site_liberado_pela_pessoa(self):
        url = "https://www.exemplo-social.com/feed"
        sem = nav.avaliar({"acao": "ler"}, autenticada=True, url_atual=url)
        self.assertEqual((sem["nivel"], sem["desfecho"]), (2, "negado"))
        self.assertIn("NAVEGADOR_SITES_AUTENTICADOS", sem["motivo"])
        com = nav.avaliar({"acao": "ler"}, autenticada=True, url_atual=url, politica=LIBERADO)
        self.assertEqual((com["nivel"], com["nome_nivel"], com["desfecho"]), (2, "leitura_autenticada", "aprovado"))
        # outro site, mesmo com a lista
        fora = nav.avaliar({"acao": "abrir", "url": "https://banco.example/extrato"}, autenticada=True, politica=LIBERADO)
        self.assertEqual(fora["desfecho"], "negado")
        # subdomínio do liberado vale; domínio parecido não
        self.assertEqual(nav.avaliar({"acao": "ler"}, autenticada=True, url_atual="https://m.exemplo-social.com/x",
                                     politica=LIBERADO)["desfecho"], "aprovado")
        self.assertEqual(nav.avaliar({"acao": "ler"}, autenticada=True, url_atual="https://exemplo-social.com.golpe.io/",
                                     politica=LIBERADO)["desfecho"], "negado")

    def test_nivel2_clique_so_e_leitura_quando_declarado_e_sem_cara_de_efeito(self):
        url = "https://exemplo-social.com/perfil"
        aba = {"acao": "clicar", "alvo": {"seletor": "a.aba", "texto_esperado": "Sobre"}, "somente_leitura": True}
        self.assertEqual(nav.avaliar(aba, autenticada=True, url_atual=url, politica=LIBERADO)["nivel"], 2)
        sem_declarar = {"acao": "clicar", "alvo": {"seletor": "a.aba", "texto_esperado": "Sobre"}}
        self.assertEqual(nav.avaliar_nivel(sem_declarar, autenticada=True), 3)
        mentiroso = {"acao": "clicar", "alvo": {"seletor": "button", "texto_esperado": "Curtir"}, "somente_leitura": True}
        self.assertEqual(nav.avaliar_nivel(mentiroso, autenticada=True), 3)
        busca = {"acao": "digitar", "alvo": {"seletor": "input.busca"}, "texto": "x"}
        self.assertEqual(nav.avaliar_nivel(busca, autenticada=True), 3)  # digitar logado é sempre 3

    def test_nivel3_sempre_pausa_e_pede_o_sim(self):
        url = "https://exemplo-social.com/feed"
        casos = [{"acao": a} for a in ("enviar_mensagem", "publicar", "comentar", "curtir", "alterar_configuracao",
                                       "comprar", "excluir", "apagar", "enviar_formulario", "seguir")]
        casos += [{"acao": "clicar", "alvo": {"seletor": "button", "texto_esperado": t}}
                  for t in ("Enviar", "Publicar", "Comentar", "Curtir", "Salvar alterações", "Comprar agora", "Excluir",
                            "Send", "Post", "Like", "Delete")]
        for politica in (LIBERADO, nav.Politica(sites_autenticados=("exemplo-social.com",), nivel1="direto")):
            for acao in casos:
                for autenticada in (False, True):
                    d = nav.avaliar(acao, autenticada=autenticada, url_atual=url, politica=politica)
                    self.assertEqual(d["nivel"], 3, acao)
                    self.assertEqual(d["desfecho"], "aguardando_confirmacao", acao)
                    self.assertTrue(d["requer_confirmacao"])
                    self.assertEqual(d["proximo"], "perguntar_a_pessoa")

    def test_nivel3_logado_fora_da_lista_e_negado_antes_de_perguntar(self):
        d = nav.avaliar({"acao": "publicar"}, autenticada=True, url_atual="https://outra.com/x", politica=LIBERADO)
        self.assertEqual((d["nivel"], d["desfecho"]), (3, "negado"))


class TestConfirmacao(unittest.TestCase):
    def setUp(self):
        self.acao = {"acao": "clicar", "alvo": {"seletor": "button", "texto_esperado": "Publicar"}}
        self.d = nav.avaliar(self.acao, autenticada=True, url_atual="https://exemplo-social.com/", politica=LIBERADO)

    def test_sim_da_pessoa_aprova(self):
        ok = nav.confirmar(self.d, self.acao, True)
        self.assertEqual((ok["desfecho"], ok["proximo"], ok["confirmado_por"]), ("aprovado", "executar", "pessoa"))
        self.assertFalse(ok["requer_confirmacao"])

    def test_nao_ou_resposta_ambigua_nega(self):
        for r in (False, None, "sim", 1, "true"):
            self.assertEqual(nav.confirmar(self.d, self.acao, r)["desfecho"], "negado", r)

    def test_acao_trocada_depois_da_pergunta_e_negada(self):
        outra = {**self.acao, "alvo": {"seletor": "button", "texto_esperado": "Excluir conta"}}
        d = nav.confirmar(self.d, outra, True)
        self.assertEqual(d["desfecho"], "negado")
        self.assertIn("mudou", d["motivo"])

    def test_nao_reabre_decisao_negada_ou_bloqueada(self):
        neg = nav.avaliar({"acao": "login"})
        self.assertEqual(nav.confirmar(neg, {"acao": "login"}, True)["desfecho"], "negado")
        blq = nav.avaliar({"acao": "ler"}, bloqueio="captcha")
        self.assertEqual(nav.confirmar(blq, {"acao": "ler"}, True)["desfecho"], "bloqueado_anti_bot")


class TestSegurancaDaConta(unittest.TestCase):
    def test_nunca_entra_em_conta(self):
        for p in (None, LIBERADO):
            d = nav.avaliar({"acao": "login", "url": "https://exemplo-social.com/login"}, politica=p)
            self.assertEqual(d["desfecho"], "negado")
            self.assertIn("nunca entra em conta", d["motivo"])

    def test_nunca_digita_nem_guarda_segredo(self):
        for acao in ({"acao": "digitar", "alvo": {"seletor": "input[type=password]"}, "texto": "x"},
                     {"acao": "digitar", "alvo": {"seletor": "#senha"}, "texto": "x"},
                     {"acao": "digitar", "alvo": {"seletor": "input[autocomplete=one-time-code]"}, "texto": "1"},
                     {"acao": "abrir", "url": "https://a.com", "cookie": "sessao=1"},
                     {"acao": "ler", "token": "abc"}):
            d = nav.avaliar(acao, autenticada=True, url_atual="https://exemplo-social.com/", politica=LIBERADO)
            self.assertEqual(d["desfecho"], "negado", acao)

    def test_log_nao_guarda_segredo(self):
        linha = nav.registro("s", 1, {"acao": "abrir", "url": "https://a.com", "cookie": "SEGREDO1",
                                      "alvo": {"seletor": "#q", "password": "SEGREDO2"}, "texto": "SEGREDO3"}, "ok")
        for s in ("SEGREDO1", "SEGREDO2", "SEGREDO3"):
            self.assertNotIn(s, linha)


class TestAntiBot(unittest.TestCase):
    def test_bloqueio_vence_qualquer_nivel_e_nao_contorna(self):
        for sinal in ("captcha", "verificacao_humana", "acesso_negado", "limite_do_site", "muro_de_login"):
            for acao in ({"acao": "ler"}, {"acao": "publicar"}):
                d = nav.avaliar(acao, bloqueio=sinal, politica=nav.Politica(nivel1="direto"))
                self.assertEqual((d["desfecho"], d["proximo"]), ("bloqueado_anti_bot", "devolver_para_pessoa"))
                self.assertIn("não tente de novo nem contorne", d["motivo"])

    def test_sinal_do_site_vira_bloqueio(self):
        for status, titulo in ((403, ""), (429, ""), (200, "Verify you are human")):
            s = nav.sinal_de_bloqueio(status, titulo)
            self.assertEqual(nav.avaliar({"acao": "ler"}, bloqueio=s)["desfecho"], "bloqueado_anti_bot")

    def test_ritmo_continua_fixo(self):
        self.assertGreaterEqual(nav.INTERVALO_MIN_S, 2.0)
        self.assertLessEqual(nav.MAX_PAGINAS_POR_MINUTO, 10)
        src = (RAIZ / "navegador_protocolo.py").read_text(encoding="utf-8")
        for proibido in ("random", "stealth", "user_agent", "proxy"):
            self.assertNotIn("import " + proibido, src)
        self.assertNotIn("random.", src)


class TestRegistro(unittest.TestCase):
    def test_linha_tem_nivel_e_desfecho(self):
        acao = {"acao": "publicar"}
        d = nav.avaliar(acao)
        linha = json.loads(nav.registro_da_decisao("s9", 4, acao, d, relogio=lambda: 2.0))
        self.assertEqual((linha["v"], linha["nivel"], linha["desfecho"], linha["resultado"]),
                         (2, 3, "aguardando_confirmacao", "perguntar_a_pessoa"))
        neg = nav.avaliar({"acao": "login"})
        linha = json.loads(nav.registro_da_decisao("s9", 5, {"acao": "login"}, neg))
        self.assertEqual(linha["desfecho"], "negado")
        self.assertTrue(linha["erro"])
        for desfecho in nav.DESFECHOS:
            self.assertEqual(json.loads(nav.registro("s", 1, {"acao": "ler"}, "ok", nivel=1, desfecho=desfecho))
                             ["desfecho"], desfecho)

    def test_desfecho_desconhecido_e_recusado(self):
        with self.assertRaises(ValueError):
            nav.registro("s", 1, {"acao": "ler"}, "ok", desfecho="talvez")

    def test_registro_antigo_continua_funcionando(self):
        linha = json.loads(nav.registro("s", 1, {"acao": "ler"}, "ok"))
        self.assertIsNone(linha["nivel"])
        self.assertEqual(linha["desfecho"], "")


class TestAmbiente(unittest.TestCase):
    def test_politica_do_ambiente(self):
        p = nav.politica_do_ambiente({"NAVEGADOR_SITES_AUTENTICADOS": " Exemplo-Social.com, .outro.org ,,",
                                      "NAVEGADOR_NIVEL1": "confirmar"})
        self.assertEqual(p.sites_autenticados, ("exemplo-social.com", "outro.org"))
        self.assertEqual(p.nivel1, "confirmar")
        vazio = nav.politica_do_ambiente({})
        self.assertEqual((vazio.sites_autenticados, vazio.nivel1), ((), "direto"))
        # valor estranho cai no lado seguro
        self.assertEqual(nav.politica_do_ambiente({"NAVEGADOR_NIVEL1": "turbo"}).nivel1, "confirmar")

    def test_env_example_documenta_as_chaves(self):
        env = (RAIZ / ".env.example").read_text(encoding="utf-8")
        self.assertIn("NAVEGADOR_NIVEL1=direto", env)
        self.assertIn("NAVEGADOR_SITES_AUTENTICADOS=\n", env)

    def test_contrato_tem_a_matriz(self):
        doc = (RAIZ / "docs" / "INTENCAO_E_NAVEGADOR.md").read_text(encoding="utf-8")
        for termo in ("Nível 1", "Nível 2", "Nível 3", "bloqueado_anti_bot", "aguardando_confirmacao",
                      "NAVEGADOR_SITES_AUTENTICADOS"):
            self.assertIn(termo, doc)


class TestPassoAPassoDosAgentes(unittest.TestCase):
    """O guia e o script precisam andar juntos: os comandos do passo a passo existem e o script aceita as opções."""

    def test_guia_tem_os_4_passos_com_os_comandos_certos(self):
        guia = (RAIZ / "docs" / "GUIA.md").read_text(encoding="utf-8")
        i = guia.index("## Trazer os 6 agentes do OpenCode")
        trecho = guia[i:guia.index("\n## ", i + 5)]
        for termo in ("**Simulação**", "**Revisão manual**", "**Gravação**", "**Sanity check e limpeza opcional**",
                      "python scripts/trazer_agentes_opencode.py --fundir-video\n",
                      "python scripts/trazer_agentes_opencode.py --fundir-video --gravar",
                      "python scripts/check_secrets.py --staged", "indice-notion", "NOTION_VAULT_PATH",
                      "<CHAVE_REMOVIDA>", "<PASTA_DO_USUARIO>"):
            self.assertIn(termo, trecho)
        sys.path.insert(0, str(RAIZ / "scripts"))
        import trazer_agentes_opencode as ta
        self.assertIn(ta.MARCA_VIDEO, trecho)

    def test_script_aceita_as_opcoes_do_guia(self):
        import contextlib
        import io
        import tempfile
        sys.path.insert(0, str(RAIZ / "scripts"))
        import trazer_agentes_opencode as ta
        with tempfile.TemporaryDirectory() as vazio, contextlib.redirect_stdout(io.StringIO()):
            # pasta sem agentes: simula, não grava nada e diz que não achou os arquivos
            self.assertEqual(ta.main(["--origem", vazio, "--fundir-video"]), 1)
            self.assertEqual(list(Path(vazio).iterdir()), [])

    def test_check_secrets_tem_o_modo_staged(self):
        src = (RAIZ / "scripts" / "check_secrets.py").read_text(encoding="utf-8")
        self.assertIn('"--staged"', src)


if __name__ == "__main__":
    unittest.main()
