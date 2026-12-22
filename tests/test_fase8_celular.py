"""Fase 8: Pegasus no celular pelo `tailscale serve`, com senha (celular.py).

O servidor segue em 127.0.0.1. Pedidos que chegam pelo proxy (Host do Tailscale ou cabeçalhos de proxy) só
passam com o acesso ligado, senha definida, Host certo e sessão válida; algumas rotas nunca passam de fora.
"""
import http.client
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path

if "PEGASUS_DATA_DIR" not in os.environ:
    _TMP = Path(tempfile.mkdtemp(prefix="pegasus_celular_"))
    os.environ["PEGASUS_DATA_DIR"] = str(_TMP / "data")
    os.environ["PEGASUS_ENV_PATH"] = str(_TMP / ".env")
os.environ.setdefault("PEGASUS_OPENCODE_PROCURAR", "0")  # não enxerga o OpenCode instalado neste PC
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import celular  # noqa: E402
import config  # noqa: E402
import server  # noqa: E402

TS = "meu-pc.tail1234.ts.net"
SENHA = "cavalo-alado-42"


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        config.ensure_env()
        cls.httpd = server.create_server(port=0)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def setUp(self):
        celular.apagar_senha()
        celular._limpar_falhas()
        config.save_config({"celular_ativo": "false", "celular_endereco": ""})
        self.addCleanup(celular.apagar_senha)
        self.addCleanup(celular._limpar_falhas)
        self.addCleanup(lambda: config.save_config({"celular_ativo": "false", "celular_endereco": ""}))

    def ligar(self):
        config.save_config({"celular_ativo": "true", "celular_endereco": TS})
        celular.definir_senha(SENHA)

    def req(self, method, path, body=None, headers=None, remoto=True, cookie=None):
        h = {}
        if remoto:
            h.update({"Host": TS, "X-Forwarded-For": "100.64.0.7", "X-Forwarded-Proto": "https"})
        if cookie:
            h["Cookie"] = f"{celular.COOKIE}={cookie}"
        if body is not None and "Content-Type" not in (headers or {}):
            h["Content-Type"] = "application/json"
        h.update(headers or {})
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request(method, path, body=body, headers=h)
        r = c.getresponse()
        out = r.status, r.read(), dict(r.getheaders())
        c.close()
        return out

    def entrar(self, senha=SENHA):
        return self.req("POST", celular.LOGIN_PATH, body=f"senha={senha}".encode(),
                        headers={"Content-Type": "application/x-www-form-urlencoded", "Origin": f"https://{TS}"})


class TestDesligado(Base):
    def test_de_fora_nada_passa_com_acesso_desligado(self):
        s, body, _ = self.req("GET", "/api/health")
        self.assertEqual(s, 403)
        self.assertIn("desligado", body.decode())

    def test_ligado_sem_senha_continua_fechado(self):
        config.save_config({"celular_ativo": "true", "celular_endereco": TS})
        self.assertEqual(self.req("GET", "/api/health")[0], 403)

    def test_pc_continua_igual(self):
        self.assertEqual(self.req("GET", "/api/health", remoto=False)[0], 200)

    def test_cabecalho_de_proxy_com_host_local_conta_como_de_fora(self):
        s, _, _ = self.req("GET", "/api/health", remoto=False,
                           headers={"Host": f"127.0.0.1:{self.port}", "X-Forwarded-For": "100.64.0.7"})
        self.assertEqual(s, 403)


class TestEntrar(Base):
    def test_sem_sessao_pagina_vai_para_o_login_e_api_da_401(self):
        self.ligar()
        s, _, h = self.req("GET", "/")
        self.assertEqual(s, 303)
        self.assertEqual(h.get("location"), celular.LOGIN_PATH)
        s, body, _ = self.req("GET", "/api/health")
        self.assertEqual(s, 401)
        self.assertIn("precisa_entrar", body.decode())
        s, body, _ = self.req("GET", celular.LOGIN_PATH)
        self.assertEqual(s, 200)
        self.assertIn('type="password"', body.decode())

    def test_entrar_cria_sessao_e_libera(self):
        self.ligar()
        s, _, h = self.entrar()
        self.assertEqual(s, 303)
        cookie = h.get("set-cookie", "")
        self.assertIn("HttpOnly", cookie)
        self.assertIn("Secure", cookie)
        self.assertIn("SameSite=Strict", cookie)
        token = cookie.split(";")[0].split("=", 1)[1]
        self.assertEqual(self.req("GET", "/api/health", cookie=token)[0], 200)

    def test_senha_errada_e_trava(self):
        self.ligar()
        for _ in range(celular.MAX_FALHAS):
            self.assertEqual(self.entrar("errada-demais")[0], 401)
        s, body, _ = self.entrar()
        self.assertEqual(s, 429, "travado mesmo com a senha certa")
        self.assertIn("Espere", body.decode())

    def test_host_estranho_e_origem_estranha(self):
        self.ligar()
        token = celular.criar_sessao()
        self.assertEqual(self.req("GET", "/api/health", cookie=token, headers={"Host": "outro.ts.net"})[0], 403)
        s, _, _ = self.req("POST", "/api/chats", body=b"{}", cookie=token, headers={"Origin": "https://mal.example"})
        self.assertEqual(s, 403)

    def test_sessao_falsa_ou_antiga_nao_vale(self):
        self.ligar()
        token = celular.criar_sessao()
        exp, nonce, assin = token.split(".")
        self.assertEqual(self.req("GET", "/api/health", cookie=f"{int(exp) + 999}.{nonce}.{assin}")[0], 401)
        celular.encerrar_sessoes()
        self.assertEqual(self.req("GET", "/api/health", cookie=token)[0], 401)
        self.assertFalse(celular.sessao_valida(celular.criar_sessao(agora=0)))

    def test_trocar_a_senha_derruba_as_sessoes(self):
        self.ligar()
        token = celular.criar_sessao()
        celular.definir_senha("outra-senha-boa")
        self.assertEqual(self.req("GET", "/api/health", cookie=token)[0], 401)


class TestSoNoPc(Base):
    def test_rotas_perigosas_nunca_de_fora(self):
        self.ligar()
        token = celular.criar_sessao()
        o = {"Origin": f"https://{TS}"}
        for metodo, caminho in (("POST", "/api/config"), ("POST", "/api/celular/senha"),
                                ("POST", "/api/celular/encerrar"), ("POST", "/api/maos/aprovacoes/x/aprovar"),
                                ("GET", "/api/terminal/sessoes"), ("POST", "/api/autoedicao"),
                                ("GET", "/api/opencode/status"), ("POST", "/api/system/open-vault-folder")):
            s, body, _ = self.req(metodo, caminho, body=b"{}" if metodo == "POST" else None, cookie=token, headers=o)
            self.assertEqual(s, 403, f"{metodo} {caminho}")
            self.assertIn("só pode ser feito no PC", body.decode())
        self.assertEqual(self.req("GET", "/api/config", cookie=token)[0], 200, "ler a configuração pode")

    def test_senha_definida_no_pc(self):
        s, _, _ = self.req("POST", "/api/celular/senha", body=b'{"senha": "curta"}', remoto=False)
        self.assertEqual(s, 400)
        s, body, _ = self.req("POST", "/api/celular/senha", body=('{"senha": "%s"}' % SENHA).encode(), remoto=False)
        self.assertEqual(s, 200)
        self.assertIn('"senha_definida": true', body.decode())
        bruto = (Path(config.DATA_DIR) / "celular.json").read_text(encoding="utf-8")
        self.assertNotIn(SENHA, bruto, "a senha nunca é guardada")
        self.assertNotIn(SENHA, config.ENV_PATH.read_text(encoding="utf-8"))

    def test_status_no_pc(self):
        self.ligar()
        s, body, _ = self.req("GET", "/api/celular", remoto=False)
        self.assertEqual(s, 200)
        texto = body.decode()
        self.assertIn(TS, texto)
        self.assertIn("tailscale serve --bg", texto)
        self.assertIn('"de_fora": false', texto)


class TestConfig(unittest.TestCase):
    def test_endereco_validado(self):
        try:
            self.assertEqual(config.save_config({"celular_endereco": f"https://{TS.upper()}/"})["celular_endereco"], TS)
            with self.assertRaises(ValueError):
                config.save_config({"celular_endereco": "nao é host"})
            self.assertFalse(config.DEFAULTS["celular_ativo"] == "true")
        finally:
            config.save_config({"celular_endereco": "", "celular_ativo": "false"})


if __name__ == "__main__":
    unittest.main()
