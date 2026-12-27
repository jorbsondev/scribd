# scribd

Cole o link de um documento do Scribd e receba o PDF, pelo download oficial da sua conta, no perfil do Chrome em que você já está logado.

## Instalar a extensão (uma vez)

1. No Chrome, no perfil logado no Scribd, abra `chrome://extensions`.
2. Ligue o **Modo do desenvolvedor**.
3. Clique em **Carregar sem compactação** e escolha a pasta `extensao`.

A extensão só age em páginas de documento do Scribd abertas pelo programa. Não mova nem apague a pasta.

## Uso

Dê dois cliques em `baixar.bat` e cole o link. Pelo terminal:

```powershell
.\baixar.bat "https://www.scribd.com/document/123456/titulo"
```

O link abre no seu perfil, a extensão clica em Baixar > PDF e o programa copia o arquivo de Downloads para `scribd\downloads`. Sem a extensão, o clique é seu.

Enquanto ele espera, não baixe outro PDF, DOCX ou TXT: o primeiro arquivo novo é o que será copiado.

Opções:

- `--trocar-perfil`: escolhe outro perfil do Chrome, ou `0` para usar o que estiver aberto.
- `--separado`: o programa controla um Chrome com perfil próprio, sem extensão. É preciso entrar no Scribd uma vez nele.

Precisa de Python 3 e do Google Chrome.

## Limites

- Baixa apenas o que a sua conta pode baixar. Não contorna assinatura nem download desativado pelo autor.
- Só documentos e apresentações. Livros e audiolivros não têm download.
- Os termos do Scribd restringem acesso automatizado; use com moderação, para os seus próprios downloads.
- O login do modo `--separado` fica em `%USERPROFILE%\.scribd-baixar`. Apague essa pasta para sair da conta. Nunca a envie a ninguém.
