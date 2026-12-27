// Só age em links abertos pelo programa (terminados em #baixar-pdf).
// Usa o botão oficial: se o Scribd bloquear, apenas avisa.
(() => {
  if (location.hash !== "#baixar-pdf") return;
  // Tira a marca para que recarregar a página não baixe de novo.
  history.replaceState(history.state, "", location.pathname + location.search);

  const BOTAO_DOWNLOAD =
    /^\s*(download|baixar|fazer (o )?download)( now| agora| pdf| document| this document| este documento)?\s*$/i;
  const pausa = (ms) => new Promise((ok) => setTimeout(ok, ms));
  const visivel = (el) => el.getClientRects().length > 0;
  const texto = (el) => (el.getAttribute("aria-label") || el.textContent || "").trim();
  const achar = (raiz, seletor, padrao) =>
    [...raiz.querySelectorAll(seletor)].find(
      (el) => visivel(el) && (!padrao || padrao.test(texto(el)))
    );

  async function esperar(procurar, limite) {
    const fim = Date.now() + limite;
    while (Date.now() < fim) {
      const achado = procurar();
      if (achado) return achado;
      await pausa(300);
    }
    return null;
  }

  function avisar(mensagem) {
    const faixa = document.createElement("div");
    faixa.id = "aviso-baixar-pdf";
    faixa.textContent = "Baixar em PDF: " + mensagem;
    faixa.style.cssText =
      "position:fixed;left:16px;bottom:16px;z-index:2147483647;max-width:360px;" +
      "padding:12px 16px;border-radius:8px;background:#111;color:#fff;font:14px sans-serif";
    document.body.appendChild(faixa);
  }

  async function baixar() {
    const botao = await esperar(
      () =>
        achar(document, '[data-e2e="multi-format-download-button"]') ||
        achar(document, "button", BOTAO_DOWNLOAD),
      30000
    );
    if (!botao) return avisar("não achei o botão Baixar. Clique nele você mesmo.");
    await pausa(1500); // a página ainda está ligando os botões
    botao.click();
    await pausa(2500);

    if (achar(document, '[data-e2e^="download-paywall"]')) {
      return avisar("o Scribd pede assinatura (ou o envio de um documento seu) para baixar.");
    }

    // Quando o Scribd pergunta o formato, escolhe PDF e confirma.
    const janelas = [...document.querySelectorAll('[role="dialog"]')].filter(visivel);
    const janela = janelas[janelas.length - 1];
    if (!janela) return;
    const opcao = [...janela.querySelectorAll("label, input, button, a, [role='radio']")].find(
      (el) => {
        const nome = texto(el) || el.value || "";
        return visivel(el) && nome.length < 40 && /\bpdf\b/i.test(nome);
      }
    );
    if (opcao) {
      opcao.click();
      await pausa(800);
    }
    const confirmar = achar(janela, "button, a", BOTAO_DOWNLOAD);
    if (confirmar) confirmar.click();
  }

  if (document.readyState === "complete") baixar();
  else window.addEventListener("load", baixar, { once: true });
})();
