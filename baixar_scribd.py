"""Salva em PDF um documento do Scribd usando o download oficial da sua conta.

Você cola o link, ele abre no perfil do Chrome em que você já está logado, a
extensão da pasta `extensao` clica em Baixar > PDF e o programa copia o arquivo
para a pasta downloads. Sem a extensão, o clique é seu.

Modo --separado: o programa controla um Chrome com perfil próprio, onde é
preciso entrar na conta do Scribd uma vez.

Só baixa o que a sua conta já pode baixar: não contorna assinatura nem
documento com download desativado.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path
from urllib.parse import urlsplit

PASTA = Path(__file__).resolve().parent
ERRO_LOG = PASTA / "erro.log"
# Fora do projeto de propósito: guarda os cookies do seu login.
PERFIL = Path.home() / ".scribd-baixar" / "perfil-chrome"
PERFIL_ESCOLHIDO = Path.home() / ".scribd-baixar" / "perfil-escolhido.txt"

EXTENSOES = {".pdf", ".docx", ".txt"}  # formatos que o Scribd entrega

BOTAO_DOWNLOAD = re.compile(
    r"^\s*(download|baixar|fazer (o )?download)"
    r"( now| agora| pdf| document| this document| este documento)?\s*$",
    re.IGNORECASE,
)
OPCAO_PDF = re.compile(r"\bpdf\b", re.IGNORECASE)
BOTAO_LOGIN = re.compile(r"^\s*(fazer login|entrar|sign in|log ?in)\s*$", re.IGNORECASE)
# Marcas que a própria página do Scribd usa.
BOTAO_PRINCIPAL = '[data-e2e="multi-format-download-button"]'
AVISO_BLOQUEIO = '[data-e2e^="download-paywall"]'


def registrar_erro():
    """Guarda o erro atual em erro.log, para investigar depois."""
    with ERRO_LOG.open("a", encoding="utf-8") as log:
        log.write(f"\n--- {time.strftime('%d/%m/%Y %H:%M:%S')}\n")
        log.write(traceback.format_exc())


def validar_link(link):
    """Devolve o link limpo ou levanta ValueError explicando o problema."""
    link = link.strip().strip("\"'")
    if "://" not in link:
        link = "https://" + link
    partes = urlsplit(link)
    host = (partes.hostname or "").lower()
    if partes.scheme not in ("http", "https") or not (
        host == "scribd.com" or host.endswith(".scribd.com")
    ):
        raise ValueError("não é um link do scribd.com")
    if not re.match(r"^/(document|doc|presentation)/\d+", partes.path):
        raise ValueError(
            "o link precisa ser de um documento ou apresentação "
            "(scribd.com/document/123/...). Livros e audiolivros não têm download."
        )
    return partes._replace(scheme="https").geturl()


def caminho_livre(pasta, nome):
    """Nome de arquivo válido no Windows, sem sobrescrever o que já existe."""
    nome = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", nome).strip(" .") or "documento.pdf"
    base, ext = Path(nome).stem[:150], Path(nome).suffix
    destino = pasta / f"{base}{ext}"
    n = 2
    while destino.exists():
        destino = pasta / f"{base} ({n}){ext}"
        n += 1
    return destino


# --- Modo padrão: o seu Chrome e o seu perfil -----------------------------

MARCA = "baixar-pdf"  # a extensão só age em links com esta marca


def achar_chrome():
    for variavel in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        base = os.environ.get(variavel)
        if base:
            exe = Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe"
            if exe.is_file():
                return exe
    raise RuntimeError("Google Chrome não encontrado.")


def perfis_do_chrome(estado):
    """Lista (pasta, nome) dos perfis, lida do arquivo 'Local State'."""
    try:
        cache = json.loads(estado.read_text(encoding="utf-8"))["profile"]["info_cache"]
    except (OSError, ValueError, KeyError):
        return []
    perfis = []
    for pasta, info in sorted(cache.items()):
        nome = info.get("name") or pasta
        if info.get("user_name"):
            nome += f" ({info['user_name']})"
        perfis.append((pasta, nome))
    return perfis


def escolher_perfil(perfis, salvo, trocar=False):
    """Pergunta uma vez qual perfil usar e guarda a resposta.

    None significa não escolher: o Chrome usa o perfil que está em uso.
    """
    if len(perfis) <= 1:
        return perfis[0][0] if perfis else None
    pastas = [pasta for pasta, _ in perfis]
    if not trocar and salvo.is_file():
        anterior = salvo.read_text(encoding="utf-8").strip()
        if not anterior:
            return None
        if anterior in pastas:
            return anterior
    print("Em qual perfil do Chrome você está logado no Scribd?")
    print("  0. O que estiver aberto (o último que você usou)")
    for n, (_, nome) in enumerate(perfis, 1):
        print(f"  {n}. {nome}")
    while True:
        resposta = input("Número: ").strip()
        if resposta.isdigit() and int(resposta) <= len(perfis):
            break
    escolhido = pastas[int(resposta) - 1] if int(resposta) else ""
    salvo.parent.mkdir(parents=True, exist_ok=True)
    salvo.write_text(escolhido, encoding="utf-8")
    return escolhido or None


def pasta_downloads():
    """Pasta Downloads do Windows, mesmo que tenha sido movida."""
    try:
        import winreg

        chave = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, chave) as k:
            valor, _ = winreg.QueryValueEx(k, "{374DE290-123F-4565-9164-39C4925E467B}")
        return Path(os.path.expandvars(valor))
    except (ImportError, OSError):
        return Path.home() / "Downloads"


def _documentos(pasta):
    """Documentos da pasta e a data de modificação de cada um."""
    achados = {}
    for arquivo in pasta.iterdir():
        if arquivo.suffix.lower() in EXTENSOES:
            try:
                achados[arquivo] = arquivo.stat().st_mtime_ns
            except OSError:
                continue
    return achados


def baixar_no_chrome(link, pasta, origem, abrir, espera=600, intervalo=1.0):
    """Abre o link e copia para `pasta` o documento novo que surgir em `origem`."""
    if not origem.is_dir():
        raise RuntimeError(f"pasta de downloads não encontrada: {origem}")
    antes = _documentos(origem)
    abrir(urlsplit(link)._replace(fragment=MARCA).geturl())
    print(
        "  Aguardando o arquivo (Ctrl+C para desistir).\n"
        "  Se nada baixar em alguns segundos, a extensão não está neste perfil: "
        "clique em Baixar > PDF."
    )
    tamanhos = {}
    limite = time.monotonic() + espera
    while time.monotonic() < limite:
        time.sleep(intervalo)
        for arquivo, data in _documentos(origem).items():
            if antes.get(arquivo) == data:
                continue
            try:
                tamanho = arquivo.stat().st_size
            except OSError:
                continue
            # Só copia quando o tamanho para de mudar.
            if tamanho and tamanhos.get(arquivo) == tamanho:
                pasta.mkdir(parents=True, exist_ok=True)
                destino = caminho_livre(pasta, arquivo.name)
                shutil.copy2(arquivo, destino)  # o original fica em Downloads
                return destino
            tamanhos[arquivo] = tamanho
    raise TimeoutError(
        "nenhum arquivo novo apareceu. O documento pode não permitir download, "
        "ou a sua conta não tem assinatura."
    )


def modo_chrome(links, saida, trocar_perfil):
    chrome = achar_chrome()
    estado = Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/User Data/Local State"
    perfil = escolher_perfil(perfis_do_chrome(estado), PERFIL_ESCOLHIDO, trocar_perfil)
    opcao = [f"--profile-directory={perfil}"] if perfil else []

    falhas = 0
    for link in links:
        print(f"Baixando: {link}")
        try:
            destino = baixar_no_chrome(
                link,
                saida,
                pasta_downloads(),
                lambda url: subprocess.Popen([str(chrome), *opcao, url]),
            )
        except (OSError, RuntimeError) as erro:
            registrar_erro()
            print(f"  ERRO: {erro}")
            falhas += 1
            continue
        print(f"  Salvo em: {destino}")
    return 1 if falhas else 0


# --- Modo --separado: perfil próprio, controlado pelo programa ------------


def _clicar_primeiro(alvo, padrao, papeis=("button", "link")):
    """Clica no primeiro elemento visível com esse nome. Devolve True se clicou."""
    from playwright.sync_api import Error

    for papel in papeis:
        for item in alvo.get_by_role(papel, name=padrao).all():
            try:
                if item.is_visible():
                    item.click(timeout=5000)
                    return True
            except Error:
                continue
    return False


def _visivel(elementos):
    return any(e.is_visible() for e in elementos.all())


def deslogado(pagina):
    """True se a página ainda oferece o botão de login."""
    return any(
        _visivel(pagina.get_by_role(papel, name=BOTAO_LOGIN))
        for papel in ("button", "link")
    )


def _clicar_download(pagina):
    for botao in pagina.locator(BOTAO_PRINCIPAL).all():
        if botao.is_visible():
            botao.click(timeout=5000)
            return True
    return _clicar_primeiro(pagina, BOTAO_DOWNLOAD)


def baixar(contexto, link, pasta, espera=300):
    """Abre o link, pede o download e devolve o caminho do arquivo salvo."""
    baixados = []

    def vigiar(pagina):
        pagina.on("download", baixados.append)

    pagina = contexto.new_page()
    vigiar(pagina)
    contexto.on("page", vigiar)  # o download pode sair em uma aba nova
    try:
        pagina.goto(link, wait_until="domcontentloaded", timeout=60000)
        pagina.wait_for_timeout(3000)

        if _clicar_download(pagina):
            pagina.wait_for_timeout(2000)
            if not baixados and _visivel(pagina.locator(AVISO_BLOQUEIO)):
                raise RuntimeError(
                    "o Scribd não liberou o download para esta conta: ele pede "
                    "assinatura (ou o envio de um documento seu)."
                )
            janela = pagina.get_by_role("dialog")
            if not baixados and janela.count():
                _clicar_primeiro(
                    janela.last, OPCAO_PDF, ("radio", "button", "link", "menuitem")
                )
                pagina.wait_for_timeout(1000)
                if not baixados:
                    _clicar_primeiro(janela.last, BOTAO_DOWNLOAD)

        if not baixados:
            pagina.wait_for_timeout(2000)
        if not baixados:
            print(
                "  Se o download não começou, clique em Download > PDF na janela "
                "do Chrome.\n  Eu salvo o arquivo assim que ele chegar "
                "(Ctrl+C para desistir)."
            )
        limite = time.monotonic() + espera
        while not baixados:
            if time.monotonic() > limite:
                raise TimeoutError(
                    "nenhum download começou. O documento pode não permitir "
                    "download, ou a sua conta não tem assinatura."
                )
            pagina.wait_for_timeout(500)

        arquivo = baixados[0]
        falha = arquivo.failure()
        if falha:
            raise RuntimeError(f"o download falhou: {falha}")
        pasta.mkdir(parents=True, exist_ok=True)
        destino = caminho_livre(pasta, arquivo.suggested_filename)
        arquivo.save_as(destino)
        return destino
    finally:
        contexto.remove_listener("page", vigiar)


def modo_separado(links, saida):
    from playwright.sync_api import Error, sync_playwright

    falhas = 0
    with sync_playwright() as p:
        PERFIL.mkdir(parents=True, exist_ok=True)
        try:
            contexto = p.chromium.launch_persistent_context(
                PERFIL, channel="chrome", headless=False, accept_downloads=True
            )
        except Error:
            registrar_erro()
            print(
                "Não consegui abrir o Chrome. Feche a janela do Chrome que o "
                "programa abriu antes (e a janela preta antiga) e tente de novo."
            )
            return 1
        try:
            inicial = contexto.pages[0] if contexto.pages else contexto.new_page()
            try:
                inicial.goto(links[0], wait_until="domcontentloaded", timeout=60000)
            except Error:
                registrar_erro()
                print("A página demorou ou não abriu. Confira a janela do Chrome.")
            inicial.wait_for_timeout(3000)
            if deslogado(inicial):
                input(
                    "Só desta vez: entre na sua conta do Scribd na janela do Chrome "
                    "que abriu.\nDepois pressione Enter aqui para continuar..."
                )
            for link in links:
                print(f"Baixando: {link}")
                try:
                    destino = baixar(contexto, link, saida)
                except (Error, TimeoutError, RuntimeError) as erro:
                    registrar_erro()
                    print(f"  ERRO: {erro}")
                    falhas += 1
                    continue
                print(f"  Salvo em: {destino}")
                if destino.suffix.lower() != ".pdf":
                    print("  Atenção: o Scribd entregou um formato diferente de PDF.")
        finally:
            contexto.close()
    return 1 if falhas else 0


def main():
    # O console do Windows nem sempre está em UTF-8.
    sys.stdout.reconfigure(errors="replace")

    args = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    args.add_argument("links", nargs="*", help="links compartilhados do Scribd")
    args.add_argument("-o", "--saida", type=Path, default=PASTA / "downloads")
    args.add_argument(
        "--separado",
        action="store_true",
        help="usa um perfil próprio do programa, sem precisar da extensão",
    )
    args.add_argument(
        "--trocar-perfil",
        action="store_true",
        help="pergunta de novo qual perfil do Chrome usar",
    )
    opcoes = args.parse_args()

    links = opcoes.links or input("Cole o link do Scribd: ").split()
    try:
        links = [validar_link(x) for x in links]
    except ValueError as erro:
        print(f"Link recusado: {erro}")
        return 2
    if not links:
        return 2

    if opcoes.separado:
        return modo_separado(links, opcoes.saida)
    return modo_chrome(links, opcoes.saida, opcoes.trocar_perfil)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        print("\nCancelado.")
        sys.exit(130)
    except Exception as erro:
        registrar_erro()
        print(f"ERRO: {erro}\nDetalhes em {ERRO_LOG}")
        sys.exit(1)
