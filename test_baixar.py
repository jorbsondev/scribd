"""Testes. A página do Scribd é simulada: nada é acessado na internet."""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from baixar_scribd import (
    baixar,
    baixar_no_chrome,
    caminho_livre,
    deslogado,
    escolher_perfil,
    perfis_do_chrome,
    validar_link,
)

PAGINA = """<!doctype html>
<a href="#">Manual em PDF relacionado</a>
<button onclick="document.querySelector('dialog').show()">Download</button>
<dialog>
  <label><input type="radio" name="f"> PDF</label>
  <a href="/document/1/arquivo" download="teste.pdf">Download</a>
</dialog>"""


def simular(html):
    """Responde no lugar do Scribd; o endereço /arquivo entrega um PDF."""

    def responder(rota):
        if rota.request.url.endswith("/arquivo"):
            rota.fulfill(
                body=b"%PDF-1.4 teste",
                headers={
                    "content-type": "application/pdf",
                    "content-disposition": 'attachment; filename="teste.pdf"',
                },
            )
        else:
            rota.fulfill(body=html, content_type="text/html")

    return responder


class Link(unittest.TestCase):
    def test_aceita_links_compartilhados(self):
        for link in (
            "https://www.scribd.com/document/123/Titulo?secret_password=abc",
            "pt.scribd.com/presentation/9/x",
            ' "http://scribd.com/doc/5/y" ',
        ):
            self.assertTrue(validar_link(link).startswith("https://"), link)

    def test_recusa_outros_links(self):
        for link in (
            "https://exemplo.com/document/1/a",
            "https://scribd.com.exemplo.com/document/1/a",
            "https://www.scribd.com/book/1/a",
            "file:///C:/segredo.txt",
        ):
            with self.assertRaises(ValueError, msg=link):
                validar_link(link)

    def test_nao_sobrescreve(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "a_b.pdf").touch()
            self.assertEqual(caminho_livre(Path(tmp), "a:b.pdf").name, "a_b (2).pdf")


class ChromeNormal(unittest.TestCase):
    def test_copia_o_arquivo_novo_e_ignora_os_antigos(self):
        with tempfile.TemporaryDirectory() as tmp:
            origem, saida = Path(tmp) / "Downloads", Path(tmp) / "saida"
            origem.mkdir()
            (origem / "antigo.pdf").write_bytes(b"antigo")

            def abrir(link):  # simula o clique em Download
                (origem / "parcial.crdownload").write_bytes(b"pela metade")
                (origem / "novo.pdf").write_bytes(b"%PDF novo")

            destino = baixar_no_chrome(
                "link", saida, origem, abrir, espera=5, intervalo=0.05
            )
            self.assertEqual(destino, saida / "novo.pdf")
            self.assertEqual(destino.read_bytes(), b"%PDF novo")
            self.assertTrue((origem / "novo.pdf").exists())

    def test_desiste_sem_arquivo_novo(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(TimeoutError):
                baixar_no_chrome(
                    "link",
                    Path(tmp) / "saida",
                    Path(tmp),
                    lambda link: None,
                    espera=0.2,
                    intervalo=0.05,
                )

    def test_pergunta_o_perfil_uma_vez(self):
        with tempfile.TemporaryDirectory() as tmp:
            estado = Path(tmp) / "Local State"
            estado.write_text(
                json.dumps(
                    {
                        "profile": {
                            "info_cache": {
                                "Default": {"name": "Casa"},
                                "Profile 1": {"name": "Trabalho"},
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )
            perfis = perfis_do_chrome(estado)
            salvo = Path(tmp) / "escolha.txt"
            with mock.patch("builtins.input", return_value="2") as pergunta:
                self.assertEqual(escolher_perfil(perfis, salvo), "Profile 1")
                self.assertEqual(escolher_perfil(perfis, salvo), "Profile 1")
            self.assertEqual(pergunta.call_count, 1)
            with mock.patch("builtins.input", return_value="0"):
                self.assertIsNone(escolher_perfil(perfis, salvo, trocar=True))
            self.assertIsNone(escolher_perfil(perfis, salvo))  # lembrou o 0


@unittest.skipUnless(
    importlib.util.find_spec("playwright"), "Playwright não instalado"
)
class Extensao(unittest.TestCase):
    """Roda o script da extensão dentro de uma página simulada."""

    PAGINA = """<!doctype html>
<button data-e2e="multi-format-download-button"
  onclick="document.querySelector('[role=dialog]').hidden = false">Baixar</button>
<div role="dialog" hidden>
  <label><input type="radio" name="f"> PDF</label>
  <a href="/document/1/arquivo" download="teste.pdf">Baixar</a>
</div>"""
    BLOQUEADA = """<!doctype html>
<button data-e2e="multi-format-download-button"
  onclick="document.querySelector('div').hidden = false">Baixar</button>
<div hidden><button data-e2e="download-paywall-modal-upload-cta">x</button></div>"""

    def abrir(self, html, marca, conferir):
        from playwright.sync_api import sync_playwright

        baixados = []
        with sync_playwright() as p:
            navegador = p.chromium.launch(channel="chrome")
            contexto = navegador.new_context(accept_downloads=True)
            contexto.add_init_script(path=Path(__file__).parent / "extensao/baixar.js")
            contexto.route("**/*", simular(html))
            aba = contexto.new_page()
            aba.on("download", baixados.append)
            aba.goto("https://www.scribd.com/document/1/teste" + marca)
            conferir(aba)
            navegador.close()
        return baixados

    def test_clica_em_baixar_pdf(self):
        baixados = self.abrir(
            self.PAGINA, "#baixar-pdf", lambda aba: aba.wait_for_timeout(8000)
        )
        self.assertEqual([d.suggested_filename for d in baixados], ["teste.pdf"])

    def test_nao_age_em_link_comum(self):
        baixados = self.abrir(
            self.PAGINA, "", lambda aba: aba.wait_for_timeout(5000)
        )
        self.assertEqual(baixados, [])

    def test_avisa_o_bloqueio(self):
        def conferir(aba):
            aba.wait_for_selector("#aviso-baixar-pdf", timeout=10000)
            self.assertIn("assinatura", aba.inner_text("#aviso-baixar-pdf"))

        self.assertEqual(self.abrir(self.BLOQUEADA, "#baixar-pdf", conferir), [])


@unittest.skipUnless(
    importlib.util.find_spec("playwright"), "Playwright não instalado"
)
class Download(unittest.TestCase):
    def test_clica_e_salva(self):
        from playwright.sync_api import sync_playwright

        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
            navegador = p.chromium.launch(channel="chrome")
            contexto = navegador.new_context(accept_downloads=True)
            contexto.route("**/*", simular(PAGINA))
            destino = baixar(
                contexto,
                "https://www.scribd.com/document/1/teste",
                Path(tmp),
                espera=10,
            )
            self.assertEqual(destino.read_bytes(), b"%PDF-1.4 teste")
            navegador.close()


@unittest.skipUnless(
    importlib.util.find_spec("playwright"), "Playwright não instalado"
)
class Bloqueio(unittest.TestCase):
    def test_avisa_quando_o_scribd_bloqueia(self):
        from playwright.sync_api import sync_playwright

        pagina = """<!doctype html>
<button>Fazer login</button>
<button data-e2e="multi-format-download-button"
  onclick="document.querySelector('div').hidden = false">Baixar</button>
<div hidden><button data-e2e="download-paywall-modal-upload-cta">x</button></div>"""

        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
            navegador = p.chromium.launch(channel="chrome")
            contexto = navegador.new_context()
            contexto.route(
                "**/*",
                lambda rota: rota.fulfill(body=pagina, content_type="text/html"),
            )
            aba = contexto.new_page()
            aba.goto("https://www.scribd.com/document/1/teste")
            self.assertTrue(deslogado(aba))
            with self.assertRaisesRegex(RuntimeError, "assinatura"):
                baixar(contexto, aba.url, Path(tmp), espera=5)
            navegador.close()


if __name__ == "__main__":
    unittest.main()
