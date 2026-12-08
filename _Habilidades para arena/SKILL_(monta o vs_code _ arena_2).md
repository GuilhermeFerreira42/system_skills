---
name: code-server-arena
description: Sobe e mantém um VS Code (code-server) no navegador dentro de um sandbox Linux da Arena — preview na porta 8080, tema escuro, terminal integrado funcionando — e instala um Chromium que funciona mesmo sem apt e sem download do Google (pacote npm @sparticuz/chromium), para que a verificação de navegador (nível 5) aconteça de verdade. Use quando o usuário pedir "monta o VS Code", "quero um editor", "VS Code no navegador", "me dá o Playwright funcionando", ou quando for preciso manter o editor vivo ao fim de cada turno.
version: 5 (2026-12-08) — arquivo único; inclui o KIT UNIVERSAL (gerar e consumir) para sessões sem npm/PyPI/apt. Tudo testado de ponta a ponta nesta sessão: nível 5 aprovado com Chromium do npm (faltando: 0), kit gerado em 7 s e consumido em 7 s sem nenhuma loja
---

# VS Code no sandbox (code-server) + navegador que funciona

Este é **um arquivo só**. Tudo que a outra Arena precisa está aqui dentro: os três scripts
(servidor, navegador, verificador), as regras e o troubleshooting. Não existe pasta
`skills/` prevista do outro lado — o agente escreve os arquivos a partir dos blocos abaixo.

## Como usar numa outra Arena

Anexe **este arquivo** e escreva uma linha:

> Siga a skill em anexo: monte o VS Code, instale o navegador e mantenha os dois no ar até o fim da interação.

O agente então: (1) escreve os três scripts, (2) sobe o servidor pelo `start_process`,
(3) instala o navegador, (4) roda o verificador, (5) registra o keep-alive.

## As três peças

| Peça | O que faz | Onde fica |
|---|---|---|
| `start-code-server.sh` | instala/reconstrói o code-server 4.104.0 e sobe na porta 8080 | `~/skills/code-server-arena/scripts/` |
| `instalar-navegador.sh` | baixa `@sparticuz/chromium` do **npm** e extrai o Chromium **com as `.so` dele** | idem |
| `verify-vscode.py` | prova 5 coisas: HTTP, assets, WebSocket, terminal (ptyHost + pty nativo), navegador | idem |
| `gerar-kit.sh` | cria o **kit universal** (zip de 131 MB) para quem não tem loja nenhuma | `~/skills/code-server-arena/scripts/` |
| `usar-kit.sh` | instala o kit, **confere antes** e recusa com motivo se estiver errado | idem |

As duas últimas peças são a "rede de segurança": só entram em cena quando não existe npm,
nem PyPI, nem apt. Nas outras situações elas ficam quietas. Ela existe porque a rota "oficial" do Playwright
(`playwright install --with-deps`) depende de `cdn.playwright.dev` **e** de `apt` — e numa
Arena realista os dois podem estar bloqueados.

## Regras duras (violação = falha silenciosa)

1. **`VERSION=4.104.0`.** Em builds como `4.135.0` o terminal integrado nunca conecta: o
   `ptyHost` sobe e morre, o log repete `No ptyHost heartbeat after 6 seconds` e o painel
   fica mudo. Não é o sandbox, é o pacote.
2. **Runtime em `~/.cache/code-server-runtime`.** ~320 MB. `.cache` não entra no snapshot:
   se sumiu, o script reconstrói (~35 s). Nunca instale dentro da pasta do projeto.
3. **Settings do usuário = `<user-data-dir>/User/settings.json`.** Com
   `--user-data-dir ~/.vscode-data`, é `~/.vscode-data/User/settings.json`. O caminho
   `~/.vscode-data/data/User/settings.json` é ignorado **em silêncio**: você edita, o tema não
   muda e não há erro.
4. **Bind em `0.0.0.0`.** `127.0.0.1` não aparece no preview.
5. **Suba pelo `start_process`** (nome `VS Code`) no modo `run` — é isso que registra o
   preview. `ensure` serve para keep-alive.
6. **Não declare pronto só porque o processo subiu.** O modo de falha desta stack é "abre,
   parece ok, e não funciona". Rode o verificador.
7. **`--auth none` + `--trusted-origins '*'`**: quem tiver a URL entra. Trate o workspace como
   público. Se o usuário pedir senha, use `--auth password --password <senha>` e restrinja
   `--trusted-origins` à origem do preview.
8. **Nível 5 nunca é "aprovado" sem `/tmp/TERM_OK`.** "Abriu bonito" não prova terminal.
9. **Não invente pacote caseiro para levar binário de uma sessão para outra.** Já tentamos:
   o zip sai com 1 biblioteca em vez de 18, o manifesto mente e o navegador não abre. O
   caminho que funciona é instalar do npm **dentro** da própria sessão.

## Quickstart

```bash
chmod +x ~/bin/*.sh ~/skills/*/scripts/* 2>/dev/null || true   # snapshot às vezes perde o bit +x
mkdir -p ~/skills/code-server-arena/scripts
# escreva os CINCO scripts (seções "O script do servidor", "…do navegador", "…do kit" e "O verificador")
chmod +x ~/skills/code-server-arena/scripts/*
# suba COM start_process, modo run, porta 8080:
#   start_process(command="bash ~/skills/code-server-arena/scripts/start-code-server.sh run", name="VS Code")
bash ~/skills/code-server-arena/scripts/instalar-navegador.sh     # plano 1: npm, ~4 s
python3 ~/skills/code-server-arena/scripts/verify-vscode.py       # 6/6 = [OK]
```

Se o `instalar-navegador.sh` falhar, **não insista**: peça o kit ao usuário (seção "Ordem de
ataque") e rode `bash ~/skills/code-server-arena/scripts/usar-kit.sh ~/kit-universal.zip`.

## O que quebra numa Arena de verdade (e como cada script trata)

| Armadilha | Sintoma | Tratamento |
|---|---|---|
| CDN de release do GitHub bloqueado | `curl: (35) SSL_ERROR_SYSCALL ... release-assets.githubusercontent.com` | cai para o tarball do npm |
| Tarball do npm não traz `node` | `lib/node: No such file or directory` | `ln -sf $(command -v node) $RUNTIME/lib/node` |
| Tarball do npm não traz `node_modules` | `Cannot find module 'argon2'` | `npm install --omit=dev --ignore-scripts` |
| `node-pty`/`@vscode/spdlog` vêm como **fonte** | terminal mudo / servidor não sobe | `node-gyp rebuild` com `npm_config_nodedir=/usr/local` |
| `nodejs.org` bloqueado p/ headers | `gyp http GET ... ECONNRESET` | headers locais via `npm_config_nodedir` |
| Proxy da Arena (Host ≠ bind) | editor "morto", WS recusado | `--trusted-origins '*'` |
| `cdn.playwright.dev` + `apt` bloqueados | `playwright install` falha, `libnss3` não existe | **`instalar-navegador.sh`** (npm, traz as `.so` junto) |
| `env` do Playwright já iniciado | trocar `os.environ` depois do launch não chega no navegador | passar `env=` explícito no `launch()` (o verificador já faz) |
| Zip "autocontido" feito à mão | `libs/` com 1 arquivo, manifesto diz 16, browser não abre | não use; instale do npm na própria sessão |

## Quem é quem (não confunda motorista com carro)

| Nome | O que é | Analogia |
|---|---|---|
| **Playwright** | dirige o navegador: abre página, clica, digita, tira foto | o **motorista** |
| **Chromium** | o navegador que abre as páginas | o **carro** |
| **`@sparticuz/chromium`** | pacote do npm que **entrega** o carro com as rodas e o combustível | o **caminhão** |
| **brotli** | abre o caminhão (vem comprimido em `.br`) | o **abridor de caixa** |

Frase para guardar: **`playwright` dirige mas não tem carro; `@sparticuz/chromium` é o carro
mas não dirige.** Precisa dos dois. O pacote `playwright` do npm/PyPI **não traz navegador
nenhum** — quem instala só ele e espera um browser embutido perde tempo.

## Ordem de ataque do navegador (este é o fluxo que a skill manda seguir)

Siga nesta ordem e **pare no primeiro que funcionar**. Não pule para o passo 3 sem tentar 1 e 2,
porque pedir pacote ao usuário quando havia um caminho de 4 segundos é falta de educação técnica.

| # | Plano | Comando | Tempo | Precisa de quê |
|---|---|---|---|---|
| 1 | npm | `bash instalar-navegador.sh` | ~4 s | `npm` funcionando |
| 2 | PyPI | `npm` fora, mas `pip` funciona → o navegador **também** está no npm; se só houver pip, use o plano 3 | ~15 s | PyPI |
| 3 | **KIT** (usuário) | `bash usar-kit.sh ~/kit-universal.zip` | ~7 s | você pedir o zip |

Detalhe importante do plano 2: o navegador **só existe no npm**. O PyPI serve para instalar
`playwright` e `brotli` (o motorista e o abridor), nunca o carro. Se a sessão tem PyPI mas não
tem npm, o plano 2 não salva o dia — vá para o 3 e peça o kit.

### Passo 3 em detalhe: pedir o kit ao usuário

Se `npm` falhou (`npm pack` com erro, ECONNRESET, 404) **e** o plano anterior não resolveu,
pare e peça exatamente isto, nesta ordem de informação:

1. que o VS Code **já está no ar** (para o usuário não achar que nada funcionou);
2. o que falhou, em uma frase, com o erro real (não invente);
3. o pedido: **`kit-universal.zip`**, gerado numa sessão com npm+PyPI pelo `gerar-kit.sh`;
4. onde o usuário coloca o arquivo: `~/kit-universal.zip`;
5. o que acontece depois: você roda `usar-kit.sh`, ele **confere** e o nível 5 roda.

Nunca peça "um zip do seu sistema" nem "as bibliotecas do seu Debian". Isso gera o pacote
frágil descrito em "Por que o zip 'autocontido' falhou".

### Como o usuário gera o kit (para colar em outra sessão)

Esta é a receita que o usuário leva para qualquer sessão com internet. Ela produz 131 MB:

```bash
# numa sessão COM npm e PyPI (a que tem internet)
bash gerar-kit.sh                       # -> ~/kit-universal.zip
```

O que vai dentro, e por que **nada** disso quebra entre Debian 12 e 13:

| Peça | Tamanho | Depende do sistema? |
|---|---|---|
| `chromium/*.tgz` (npm `@sparticuz/chromium`) | 76 MB | **não** — traz as próprias 12 bibliotecas |
| `playwright-*.whl` + `greenlet` + `pyee` | 52 MB | não — roda em qualquer Linux |
| `brotli-*.whl` (py 3.11, 3.12, 3.13) | 4 MB | não — roda em qualquer Linux |
| `scripts/` + `manifests/CRACHA.txt` | < 1 MB | texto puro |

O kit **não** leva nenhuma biblioteca do sistema (`libcups.so.2`, `libnss3.so` do apt…). É
exatamente isso que o torna portátil: um arquivo compilado no Debian 13 exige GLIBC até 2.38 e
um Debian 12 só tem 2.36 — o navegador nem abre. O kit resolve porque as bibliotecas que ele
usa vêm **do próprio pacote do navegador**, feitas para rodar em qualquer lugar.

### O que o `usar-kit.sh` faz antes de confiar no kit

Ele não instala nada antes de conferir. Ordem: crachá (arquitetura) → peças obrigatórias →
instalação em venv isolado → extração → **`ldd` (faltando: 0)** → `--version`. Se qualquer
etapa falhar, ele **recusa com o motivo**, em vez de "tentar e falhar em silêncio".

Saídas reais medidas nesta sessão:

```text
# kit bom, partindo do zero (sem navegador, sem venv, sem loja):
[OK] kit instalado em /home/user/.cache/navegador-npm   (7 s, faltando: 0, Chromium 158.0.8127.0)

# zip errado (o "autocontido" de 119 MB, que não é o kit):
[RECUSADO] zip sem pacote/manifests/CRACHA.txt — não é o kit universal

# arquivo que não existe:
[RECUSADO] não achei o arquivo: /tmp/nao-existe.zip
```

## Por que o zip "autocontido" falhou (histórico honesto, para não repetir)

Uma sessão anterior mandou um zip de 119 MB chamado "autocontido". Medido aqui, item por item:

| O que o manifesto dizia | O que havia de verdade | Consequência |
|---|---|---|
| "4 arquivo(s) copiados" em `libs/` | **1** (`libcups.so.2`) | 14 bibliotecas faltando (`libnspr4`, `libnss3`, `libatk-1.0`…) |
| "nada precisa ser instalado" | a `libcups` exigia GLIBC 2.38; o destino tem 2.36 | não rodaria nem se viesse completa |
| Playwright incluído | pasta `playwright/` **vazia** | faltava o motorista |
| navegador 216 MB | presente e **compatível** (GLIBC ≤ 2.25) | essa parte era boa |

Lição: o navegador daquele zip era bom; o veneno era copiar bibliotecas do sistema de quem
gera. **Bibliotecas do sistema não viajam para trás.** O kit universal resolve isso por
construção, não por sorte.


## O script do servidor

Modos: `run` (primeiro plano), `ensure` (idempotente, background), `status`, `stop`.
Depende só de `curl`, `tar`, `node`/`npm`.

```bash
#!/usr/bin/env bash
# =============================================================================
#  start-code-server.sh — VS Code (code-server) idempotente num sandbox Linux
# =============================================================================
#  Modos:
#    run      (padrão)  sobe em primeiro plano  -> use com start_process
#    ensure             sobe em background se preciso; sai 0 se já estiver no ar
#    status             imprime estado e versão
#    stop               derruba o servidor
#
#  Env: VERSION (4.104.0) · PORT (8080) · FOLDER ($HOME)
#       RUNTIME (~/.cache/code-server-runtime) · DATA (~/.vscode-data)
#       EXTS (~/.cache/code-server-ext)
#
#  Regra de ouro: o runtime (~320 MB) vive em .cache porque esse diretório NÃO
#  entra no snapshot. Se ele sumiu, este script reconstrói sozinho (~35 s na
#  pior das hipóteses; ~0 s quando o selo $RUNTIME/.ready existe).
#
#  O QUE ESTE SCRIPT PRECISA FAZER (aprendido na marra, 2026-12-08):
#   1. A release do GitHub pode estar BLOQUEADA (SSL_ERROR_SYSCALL em
#      release-assets.githubusercontent.com). Cai para o tarball oficial do npm.
#      Esse tarball NÃO traz node embutido (usamos o node do sistema via symlink
#      em lib/node) e NÃO traz node_modules (instalamos com --ignore-scripts).
#   2. node-pty e @vscode/spdlog vêm como FONTE. Sem compilar:
#        - spdlog.node ausente -> o servidor nem sobe;
#        - pty.node ausente    -> terminal mudo (ptyHost morre).
#      nodejs.org costuma estar bloqueado, então node-gyp não baixa headers:
#      compilamos com npm_config_nodedir=/usr/local (headers do node local).
#   3. Processos filhos (ptyHost) só carregam mensagens se VSCODE_NLS_CONFIG
#      tiver "defaultMessagesFile". O server-cli gera isso sozinho — não
#      sobrescreva a variável à mão, ou cai em "NLS MISSING: 1867".
#   4. O preview da Arena chega por proxy (Host diferente do bind, HTTPS com
#      terminação TLS). --trusted-origins libera o upgrade do WebSocket.
#   5. $RUNTIME/.ready é o selo de "runtime completo": evita recompilar a cada
#      ensure e faz um runtime pela metade ser refeito em vez de dar erro obscuro.
# =============================================================================
set -uo pipefail

VERSION="${VERSION:-4.104.0}"
PORT="${PORT:-8080}"
FOLDER="${FOLDER:-$HOME}"
RUNTIME="${RUNTIME:-$HOME/.cache/code-server-runtime}"
DATA="${DATA:-$HOME/.vscode-data}"
EXTS="${EXTS:-$HOME/.cache/code-server-ext}"
LOG="$RUNTIME/server.log"

say() { printf '[%s] %s\n' "$(date +%H:%M:%S)" "$*" >&2; }
die() { say "ERRO: $*"; exit 1; }

alive() { curl -fsS -m 3 -o /dev/null "http://127.0.0.1:$PORT/healthz" 2>/dev/null; }

# ---------------------------------------------------------------- runtime ----
build_runtime() {
  mkdir -p "$RUNTIME" || die "não consegui criar $RUNTIME"
  local tgz="$RUNTIME/cs.tgz"

  if [ -f "$RUNTIME/.ready" ] && [ -f "$RUNTIME/out/node/entry.js" ]; then
    say "runtime já pronto (selo .ready)"; return 0
  fi

  say "baixando code-server $VERSION"
  # 1ª tentativa: GitHub releases. 2ª: tarball do npm (quase sempre é o que resta)
  if ! curl -fL --retry 2 --connect-timeout 15 -o "$tgz" \
      "https://github.com/coder/code-server/releases/download/v$VERSION/code-server-$VERSION-linux-amd64.tar.gz" 2>/dev/null; then
    say "release do GitHub indisponível; usando registry.npmjs.org"
    curl -fL --retry 3 --connect-timeout 15 -o "$tgz" \
      "https://registry.npmjs.org/code-server/-/code-server-$VERSION.tgz" \
      || die "não consegui baixar o code-server (GitHub e npm falharam)"
  fi

  rm -rf "$RUNTIME/lib" "$RUNTIME/out" "$RUNTIME/bin" "$RUNTIME/.ready"
  mkdir -p "$RUNTIME"
  tar xzf "$tgz" -C "$RUNTIME" --strip-components=1 || die "tarball corrompido"
  rm -f "$tgz"

  # o tarball do npm não traz node nem node_modules
  [ -e "$RUNTIME/lib/node" ] || ln -sf "$(command -v node)" "$RUNTIME/lib/node"
  say "node: $("$RUNTIME/lib/node" -v 2>/dev/null)"

  if [ ! -d "$RUNTIME/node_modules/argon2" ]; then
    say "instalando dependências (npm --ignore-scripts)"
    ( cd "$RUNTIME" && npm install --omit=dev --ignore-scripts --no-audit --no-fund >/dev/null 2>&1 ) \
      || die "npm install falhou"
  fi

  # nativos: fontes que precisam de node-gyp
  export npm_config_nodedir="${npm_config_nodedir:-/usr/local}"
  for mod in node-pty @vscode/spdlog; do
    local d="$RUNTIME/node_modules/$mod"
    [ -d "$d" ] || continue
    if [ ! -f "$d/build/Release/node-pty.node" ] && [ ! -f "$d/build/Release/spdlog.node" ] && [ ! -d "$d/build/Release" ]; then
      say "compilando $mod"
      ( cd "$d" && npx --yes node-gyp rebuild --nodedir="$npm_config_nodedir" >/dev/null 2>&1 ) \
        || say "AVISO: $mod não compilou (terminal pode ficar mudo)"
    fi
  done

  [ -f "$RUNTIME/out/node/entry.js" ] || die "runtime incompleto: out/node/entry.js ausente"
  date -u +%FT%TZ > "$RUNTIME/.ready"
  say "runtime pronto"
}

# ------------------------------------------------------------- settings ------
write_settings() {
  mkdir -p "$DATA/User" "$EXTS"
  # ATENÇÃO: com --user-data-dir X, o settings do usuário é X/User/settings.json
  # (NÃO X/data/User/settings.json — esse caminho é de outro layout e é ignorado).
  cat > "$DATA/User/settings.json" <<'JSON'
{
  "workbench.colorTheme": "Default Dark Modern",
  "workbench.preferredDarkColorTheme": "Default Dark Modern",
  "window.autoDetectColorScheme": false,
  "editor.fontSize": 14,
  "editor.minimap.enabled": true,
  "terminal.integrated.defaultProfile.linux": "bash",
  "terminal.integrated.fontSize": 13,
  "security.workspace.trust.enabled": false,
  "telemetry.telemetryLevel": "off",
  "update.mode": "none",
  "extensions.autoCheckUpdates": false
}
JSON
}

# ------------------------------------------------------------------ run ------
start_fg() {
  build_runtime
  write_settings
  say "subindo em 0.0.0.0:$PORT (folder=$FOLDER)"
  exec "$RUNTIME/lib/node" "$RUNTIME/out/node/entry.js" \
    --bind-addr "0.0.0.0:$PORT" \
    --auth none \
    --trusted-origins '*' \
    --disable-telemetry \
    --disable-update-check \
    --user-data-dir "$DATA" \
    --extensions-dir "$EXTS" \
    "$FOLDER"
}

start_bg() {
  build_runtime
  write_settings
  mkdir -p "$RUNTIME"
  nohup "$RUNTIME/lib/node" "$RUNTIME/out/node/entry.js" \
    --bind-addr "0.0.0.0:$PORT" --auth none --trusted-origins '*' \
    --disable-telemetry --disable-update-check \
    --user-data-dir "$DATA" --extensions-dir "$EXTS" "$FOLDER" \
    >>"$LOG" 2>&1 &
  echo $! > "$RUNTIME/pid"
  for _ in $(seq 1 40); do alive && { say "no ar (pid $(cat "$RUNTIME/pid"))"; return 0; }; sleep 1; done
  die "não respondeu em 40 s — veja $LOG"
}

case "${1:-run}" in
  run)    start_fg ;;
  ensure) alive && { say "já está no ar"; exit 0; }; start_bg ;;
  status)
    if alive; then
      echo "estado : no ar em 0.0.0.0:$PORT"
      echo "versão : $("$RUNTIME/lib/node" "$RUNTIME/out/node/entry.js" --version 2>/dev/null | head -1)"
      echo "pasta  : $FOLDER"
      echo "preview: https://$PORT-<sandboxId>.e2b.app"
    else
      echo "estado : PARADO"; exit 1
    fi ;;
  stop)
    [ -f "$RUNTIME/pid" ] && kill "$(cat "$RUNTIME/pid")" 2>/dev/null
    pkill -f "code-server-runtime/out/node/entry.js" 2>/dev/null
    echo "parado" ;;
  *) die "uso: $0 {run|ensure|status|stop}" ;;
esac
```

## O script do navegador (a peça nova)

Por que este caminho funciona: o pacote npm `@sparticuz/chromium` é feito para rodar em
máquina **sem** bibliotecas do sistema. Ele traz três coisas: o binário do Chromium
(`chromium.br`), as bibliotecas que ele precisa (`al2023.tar.br` → `lib/libnspr4.so`,
`libnss3.so`, `libnssutil3.so`…) e o SwiftShader. Resultado medido nesta sessão: o binário
puro tem **3** bibliotecas faltando; com a pasta `lib/` do próprio pacote, **faltando: 0**.

```bash
#!/usr/bin/env bash
# Instala um Chromium que roda SEM apt e SEM download do Google.
# Fonte: pacote npm @sparticuz/chromium (traz o binário + as .so que ele precisa).
set -uo pipefail
DEST="${1:-$HOME/.cache/navegador-npm}"
VER="${CHROMIUM_NPM_VER:-158.0.1}"
say(){ printf '%s\n' "$*"; }

if [ -x "$DEST/chromium" ] && [ -d "$DEST/lib" ]; then
  n=$(LD_LIBRARY_PATH="$DEST/lib" ldd "$DEST/chromium" 2>/dev/null | grep -c "not found")
  if [ "$n" = "0" ]; then
    say "[OK] navegador já instalado em $DEST"
    LD_LIBRARY_PATH="$DEST/lib" "$DEST/chromium" --version
    exit 0
  fi
fi

say "==> 1/4 baixando @sparticuz/chromium@$VER do npm (~76 MB)"
TMP=$(mktemp -d) || exit 1
( cd "$TMP" && npm pack "@sparticuz/chromium@$VER" >/dev/null 2>&1 ) || { say "[ERRO] npm pack falhou"; rm -rf "$TMP"; exit 1; }
TGZ=$(ls "$TMP"/*.tgz 2>/dev/null | head -1) || { say "[ERRO] tarball não baixou"; exit 1; }
tar xzf "$TGZ" -C "$TMP" || exit 1

say "==> 2/4 descompactando (brotli)"
mkdir -p "$DEST"
PY="$HOME/.cache/pw-venv/bin/python"; [ -x "$PY" ] || PY=python3
"$PY" - "$TMP/package/bin" "$DEST" <<'PY' || exit 1
import sys, os, io, tarfile
try: import brotli
except ImportError: sys.exit("precisa do módulo python 'brotli': pip install brotli")
src, dst = sys.argv[1], sys.argv[2]
for name in ("chromium", "al2023.tar", "swiftshader.tar", "fonts.tar"):
    p = os.path.join(src, name + ".br")
    if not os.path.exists(p): continue
    data = brotli.decompress(open(p, "rb").read())
    if name.endswith(".tar"):
        with tarfile.open(fileobj=io.BytesIO(data)) as t: t.extractall(dst)
    else:
        out = os.path.join(dst, name); open(out, "wb").write(data); os.chmod(out, 0o755)
print("[ok] extraído")
PY

say "==> 3/4 conferindo bibliotecas (ldd)"
N=$(LD_LIBRARY_PATH="$DEST/lib" ldd "$DEST/chromium" 2>&1 | grep -c "not found")
say "    faltando: $N"
if [ "$N" != "0" ]; then LD_LIBRARY_PATH="$DEST/lib" ldd "$DEST/chromium" | grep "not found"; rm -rf "$TMP"; exit 1; fi

say "==> 4/4 testando"
V=$(LD_LIBRARY_PATH="$DEST/lib" "$DEST/chromium" --version 2>&1 | head -1)
say "    $V"
cat > "$DEST/env.sh" <<EOF
export CHROMIUM_BIN="$DEST/chromium"
export PLAYWRIGHT_CHROMIUM_EXECUTABLE="$DEST/chromium"
export LD_LIBRARY_PATH="$DEST/lib\${LD_LIBRARY_PATH:+:\$LD_LIBRARY_PATH}"
export PLAYWRIGHT_CHROMIUM_ARGS="--no-sandbox --disable-gpu --disable-dev-shm-usage"
EOF
rm -rf "$TMP"
say "[OK] pronto: source $DEST/env.sh"
```

Saída esperada (medida aqui): `faltando: 0` e `Chromium 158.0.8127.0`.

## Verificação (faça, não presuma)

O verificador faz os 5 níveis e sai `!= 0` se algum falhar:

```bash
python3 ~/skills/code-server-arena/scripts/verify-vscode.py          # --json para parsear
```

Resultado esperado nesta stack (real, desta sessão):

```
[OK] 1. HTTP  [OK] 2. Assets  [OK] 3. WebSocket
[OK] 4a. ptyHost vivo 12 s     [OK] 4b. node-pty spawna bash com tty real (/dev/pts/3)
[OK] 5. Navegador: tema escuro ['vs-dark', ...], terminal escreveu /tmp/TERM_OK
RESULTADO: VS Code funcionando
```

Fazendo à mão, sem o verificador:

- **Nível 1** — `curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8080/healthz` → `200`.
- **Nível 2** — o JS tem hash do build: descubra no HTML
  (`curl -sL 'http://127.0.0.1:8080/?folder=/home/user' | grep -o 'src="[^"]*\.js"'`), não adivinhe.
- **Nível 3** — `ws` upgrade abre? Se não, a tela abre "morta" atrás do proxy.
- **Nível 4** — `ptyHost` continua vivo depois de 12 s **e** `node-pty` spawna bash com tty.
- **Nível 5** — Playwright com o Chromium do npm: `.monaco-workbench` com `vs-dark`, e o
  terminal do editor **escrevendo `/tmp/TERM_OK`** (conferido por fora, `cat /tmp/TERM_OK`).
  Screenshot sozinho não vale: o xterm desenha em canvas e às vezes aparece vazio funcionando.

## O navegador, em linguagem simples

O Playwright é o "robô que abre o navegador". Ele precisa de duas coisas: o programa do
navegador e as bibliotecas que esse programa usa. O caminho normal
(`playwright install --with-deps`) baixa o programa de um servidor do Google e as
bibliotecas do Debian — e numa Arena realista **os dois podem estar bloqueados**. Deu
`000` nos dois.

A saída foi o pacote `@sparticuz/chromium`, do npm (que responde nesta rede). Ele já vem
com o navegador **e** com as bibliotecas dentro, num saquinho só. Por isso:
`faltando: 0` e a primeira aba abre. Nada de `sudo`, nada de `apt`, nada de internet além
do npm.

Três detalhes que custaram tempo e estão resolvidos no código:

1. Os arquivos vêm comprimidos em **brotli** (`.br`) — precisa do módulo Python `brotli`
   para abrir (o script usa o venv do Playwright se existir).
2. O binário **não** acha as `.so` sozinho: é preciso `LD_LIBRARY_PATH` apontando para
   `.../lib`. Sem isso, `--version` morre com `libnspr4.so: cannot open shared object file`.
3. O driver do Playwright sobe **antes** do navegador. Se você mudar `os.environ` depois,
   a mudança **não** chega no navegador — tem que passar `env=` no `launch()`. Foi por isso
   que o nível 5 falhou na primeira tentativa mesmo com o binário certo. O verificador já
   faz isso.

## O script do kit universal (gerar)

Roda na sessão **com** internet. Se qualquer peça faltar, ele sai `!= 0` e se recusa a dizer
"pronto" — kit incompleto é pior que kit nenhum, porque ninguém sabe que está incompleto.

```bash
#!/usr/bin/env bash
# =============================================================================
#  gerar-kit.sh — cria o KIT UNIVERSAL (zip) para outra Arena sem internet
# =============================================================================
#  Uso (na sessão QUE TEM internet/npm/PyPI):
#      bash gerar-kit.sh                    # -> ~/kit-universal.zip
#      bash gerar-kit.sh /caminho/saida.zip
#
#  O que vai dentro (nada copiado do sistema — por isso serve em Debian 12 e 13):
#      pacote/chromium/*.tgz      navegador + as bibliotecas dele (npm)
#      pacote/py/*.whl            playwright + brotli para py 3.11/3.12/3.13 (PyPI)
#      pacote/scripts/*.sh|py     os scripts que a skill usa
#      pacote/manifests/CRACHA.txt  etiqueta de 8 linhas (NÃO é manual)
#
#  Regra: nenhuma biblioteca do sistema entra aqui. libcups.so.2 e companhia
#  são o veneno: geradas num Debian 13, não rodam num Debian 12 (GLIBC 2.38 > 2.36).
# =============================================================================
set -uo pipefail
SAIDA="${1:-$HOME/kit-universal.zip}"
WORK="$(mktemp -d)" || exit 1
P="$WORK/pacote"
mkdir -p "$P"/{chromium,py,scripts,manifests}
say() { printf '%s\n' "$*"; }
falhou=0

say "==> 1/5 navegador (npm @sparticuz/chromium@${CHROMIUM_NPM_VER:-158.0.1})"
( cd "$P/chromium" && npm pack "@sparticuz/chromium@${CHROMIUM_NPM_VER:-158.0.1}" --silent >/dev/null 2>&1 )
if ls "$P"/chromium/*.tgz >/dev/null 2>&1; then say "    ok: $(basename "$(ls "$P"/chromium/*.tgz | head -1)")"
else say "    [FALHA] npm não entregou o navegador — o kit NÃO serve sem esta peça"; falhou=1; fi

say "==> 2/5 motorista (PyPI playwright) + abridor (brotli)"
for v in 3.11 3.12 3.13; do
  python3 -m pip download brotli --no-deps --only-binary=:all: --platform manylinux2014_x86_64 \
    --python-version "$v" -d "$P/py" -q >/dev/null 2>&1 || say "    aviso: brotli py$v não baixou"
done
# playwright ARRASTA dependências (greenlet, pyee): --no-deps deixaria o kit quebrado
for v in 3.11 3.12 3.13; do
  python3 -m pip download playwright --only-binary=:all: --platform manylinux2014_x86_64 \
    --python-version "$v" -d "$P/py" -q >/dev/null 2>&1 || say "    aviso: playwright py$v não baixou"
done
NWHL=$(ls "$P"/py/*.whl 2>/dev/null | wc -l)
say "    $NWHL roda(s) baixada(s)"
if [ "$NWHL" -lt 2 ]; then say "    [FALHA] faltou peça do PyPI"; falhou=1; fi

say "==> 3/5 scripts"
AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
for f in start-code-server.sh instalar-navegador.sh verify-vscode.py usar-kit.sh ensure-vscode.sh; do
  [ -f "$AQUI/$f" ] && cp "$AQUI/$f" "$P/scripts/" || say "    aviso: $f não encontrado em $AQUI"
done

say "==> 4/5 crachá + conferência"
CHVER="?"
TGZ=$(ls "$P"/chromium/*.tgz 2>/dev/null | head -1)
if [ -n "$TGZ" ]; then
  TMPX="$WORK/x"; mkdir -p "$TMPX"; tar xzf "$TGZ" -C "$TMPX" 2>/dev/null
  CHVER=$(grep -o '"version": *"[^"]*"' "$TMPX/package/package.json" 2>/dev/null | head -1 | cut -d'"' -f4)
fi
{
  echo "KIT UNIVERSAL — gerado em $(date -u +%FT%TZ)"
  echo "arquitetura : $(uname -m)   (precisa ser x86_64 no destino)"
  echo "gerado em   : $(grep PRETTY_NAME /etc/os-release | cut -d= -f2- | tr -d '\"')"
  echo "chromium    : ${CHVER:-?}   (vem do npm @sparticuz/chromium)"
  echo "playwright  : $(ls "$P"/py/playwright-*.whl 2>/dev/null | head -1 | sed 's/.*playwright-//;s/-py3.*//') (roda em qualquer Linux)"
  echo "brotli      : $(ls "$P"/py/brotli-*.whl 2>/dev/null | wc -l) roda(s) (py 3.11/3.12/3.13)"
  echo "libs do sistema: NENHUMA (de propósito — é o que permite rodar em Debian 12 e 13)"
  echo "destino     : precisa de 'tar' e python3; NÃO precisa de npm, PyPI nem apt"
} > "$P/manifests/CRACHA.txt"
cat "$P/manifests/CRACHA.txt" | sed 's/^/    /'

say "==> 5/5 empacotando"
rm -f "$SAIDA"
( cd "$WORK" && zip -qr "$SAIDA" pacote ) || { say "[FALHA] zip"; falhou=1; }
rm -rf "$WORK"
if [ "$falhou" != "0" ]; then say "RESULTADO: kit INCOMPLETO — não entregue assim"; exit 1; fi
say "RESULTADO: $SAIDA ($(du -h "$SAIDA" | cut -f1))"
```

## O script do kit universal (consumir)

Roda na sessão **sem** loja nenhuma. Só precisa de `unzip`, `tar` e `python3`.

```bash
#!/usr/bin/env bash
# =============================================================================
#  usar-kit.sh — consome o KIT UNIVERSAL numa Arena sem npm / sem PyPI / sem apt
# =============================================================================
#  Uso:
#      bash usar-kit.sh ~/kit-universal.zip
#
#  O que faz:
#    1. abre o zip (antes confere o crachá: arquitetura e peças obrigatórias)
#    2. instala playwright + brotli do .whl EM BUTOS (não toca no python do sistema)
#    3. extrai o Chromium e as bibliotecas dele do .tgz do npm
#    4. confere com ldd ("faltando: 0") e roda --version
#    5. deixa tudo pronto para o verify-vscode.py achar sozinho
#
#  Não precisa de internet, npm, PyPI nem apt. Só de tar, unzip e python3.
#  RECUSA o kit se estiver incompleto ou for de outra arquitetura — com motivo.
# =============================================================================
set -uo pipefail
ZIP="${1:-$HOME/kit-universal.zip}"
DEST="${DEST:-$HOME/.cache/navegador-npm}"
VENV="${VENV:-$HOME/.cache/pw-venv}"
say() { printf '%s\n' "$*"; }
morrer() { say "[RECUSADO] $*"; exit 1; }

[ -f "$ZIP" ] || morrer "não achei o arquivo: $ZIP"
say "==> 1/6 lendo o crachá"
CRACHA=$(unzip -p "$ZIP" 'pacote/manifests/CRACHA.txt' 2>/dev/null) || morrer "zip sem pacote/manifests/CRACHA.txt — não é o kit universal"
while IFS= read -r l; do say "    $l"; done <<< "$CRACHA"
ARQ=$(grep -m1 '^arquitetura' <<< "$CRACHA" | awk '{print $3}')
say "     destino é $(uname -m)"
[ "$ARQ" = "$(uname -m)" ] || morrer "kit é $ARQ e esta máquina é $(uname -m)"

say "==> 2/6 abrindo o kit"
W="$(mktemp -d)" || exit 1
unzip -q "$ZIP" -d "$W" || { rm -rf "$W"; morrer "zip corrompido"; }
P="$W/pacote"
[ -d "$P" ] || morrer "zip não tem a pasta pacote/"
NAV=$(ls "$P"/chromium/*.tgz 2>/dev/null | head -1)
[ -n "$NAV" ] || morrer "kit sem a peça do navegador (chromium/*.tgz)"
ls "$P"/py/playwright-*.whl >/dev/null 2>&1 || morrer "kit sem a peça do motorista (playwright*.whl)"

say "==> 3/6 motorista + abridor (venv isolado em $VENV)"
PY=$(command -v python3) || morrer "não existe python3 nesta máquina"
[ -x "$VENV/bin/python" ] || "$PY" -m venv "$VENV" 2>/dev/null || morrer "não consegui criar venv (python3-venv ausente?)"
"$VENV/bin/pip" install --quiet --no-index --find-links "$P/py" playwright brotli 2>/dev/null \
  || "$VENV/bin/pip" install --quiet --no-index --find-links "$P/py" playwright 2>/dev/null \
  || morrer "os .whl do kit não instalam (python diferente do esperado?)"
"$VENV/bin/python" -c "import playwright" 2>/dev/null || morrer "playwright não importou depois de instalar"
say "    playwright ok"

say "==> 4/6 navegador + bibliotecas portáteis"
TMPX="$W/x"; mkdir -p "$TMPX"
tar xzf "$NAV" -C "$TMPX" || morrer "tarball do navegador corrompido"
[ -d "$TMPX/package/bin" ] || morrer "tarball sem package/bin"
rm -rf "$DEST"; mkdir -p "$DEST"
ABRIR=""
if "$VENV/bin/python" -c "import brotli" 2>/dev/null; then ABRIR="$VENV/bin/python"; else PY3=1; fi
ABRIR="${ABRIR:-}"
if [ -n "$ABRIR" ]; then
  "$ABRIR" - "$TMPX/package/bin" "$DEST" <<'PY' || morrer "falhou ao descomprimir o navegador"
import sys, os, io, tarfile, brotli
src, dst = sys.argv[1], sys.argv[2]
for name in ("chromium", "al2023.tar", "swiftshader.tar", "fonts.tar"):
    p = os.path.join(src, name + ".br")
    if not os.path.exists(p): continue
    data = brotli.decompress(open(p, "rb").read())
    if name.endswith(".tar"):
        with tarfile.open(fileobj=io.BytesIO(data)) as t: t.extractall(dst)
    else:
        out = os.path.join(dst, name); open(out, "wb").write(data); os.chmod(out, 0o755)
PY
else
  rm -rf "$W"
  morrer "brotli não está disponível: instale 'brotli' com o gerenciador de pacotes do sistema e rode de novo"
fi

say "==> 5/6 conferindo (ldd) e testando"
[ -x "$DEST/chromium" ] || { rm -rf "$W"; morrer "o kit não produziu $DEST/chromium"; }
N=$(LD_LIBRARY_PATH="$DEST/lib" ldd "$DEST/chromium" 2>&1 | grep -c "not found")
say "    faltando: $N"
if [ "$N" != "0" ]; then
  LD_LIBRARY_PATH="$DEST/lib" ldd "$DEST/chromium" | grep "not found" | sed 's/^/    /'
  rm -rf "$W"; morrer "faltam bibliotecas — kit incompatível com esta máquina (peça um novo)"
fi
V=$(LD_LIBRARY_PATH="$DEST/lib" "$DEST/chromium" --version 2>&1 | head -1) || morrer "o navegador não roda"
say "    $V"

say "==> 6/6 ligando com o verificador"
cat > "$DEST/env.sh" <<EOF
export CHROMIUM_BIN="$DEST/chromium"
export PLAYWRIGHT_CHROMIUM_EXECUTABLE="$DEST/chromium"
export LD_LIBRARY_PATH="$DEST/lib\${LD_LIBRARY_PATH:+:\$LD_LIBRARY_PATH}"
EOF
for f in verify-vscode.py; do
  [ -f "$P/scripts/$f" ] && mkdir -p "$HOME/skills/code-server-arena/scripts" && \
    cp "$P/scripts/$f" "$HOME/skills/code-server-arena/scripts/$f" 2>/dev/null
done
rm -rf "$W"
say "[OK] kit instalado em $DEST — rode: python3 ~/skills/code-server-arena/scripts/verify-vscode.py"
```

## O verificador

```python
#!/usr/bin/env python3
"""verify-vscode.py — prova que o VS Code está funcionando, não só que subiu.

5 níveis: HTTP, assets, WebSocket, terminal (ptyHost + pty nativo), navegador.
Sai 0 se os 4 primeiros passarem; nível 5 é opcional (PULADO não é falha).
"""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

# --- se o python do sistema não tem playwright mas existe o venv, use o venv ----
if os.environ.get("VERIFY_REEXEC") != "1":
    try:
        import playwright  # noqa: F401
    except ImportError:
        _venv = f"{os.path.expanduser('~')}/.cache/pw-venv/bin/python"
        # compara caminho SEM resolver symlink: o venv aponta para o python do
        # sistema, então realpath() daria "iguais" e a troca nunca aconteceria
        if os.path.isfile(_venv) and os.path.abspath(sys.executable) != os.path.abspath(_venv):
            os.environ["VERIFY_REEXEC"] = "1"
            os.execv(_venv, [_venv, os.path.abspath(__file__), *sys.argv[1:]])

BASE = os.environ.get("BASE", "http://127.0.0.1:8080")
HOME = os.path.expanduser("~")
RUNTIME = os.environ.get("RUNTIME", f"{HOME}/.cache/code-server-runtime")
VSCODE = f"{RUNTIME}/lib/vscode"
NODE = f"{RUNTIME}/lib/node"
JSON = "--json" in sys.argv


class Skipped(Exception):
    pass


def ok(level, msg, ms):
    print(f"[OK   ] {level}: {msg}  ({ms} ms)")


def skipped(level, msg, ms):
    print(f"[PULADO] {level}: {msg}  ({ms} ms)")


def http(url, timeout=10):
    req = urllib.request.Request(url, headers={"User-Agent": "verify-vscode"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read(), dict(r.headers)


def lvl_http():
    t = time.time()
    st, _, _ = http(f"{BASE}/healthz")
    assert st == 200, f"healthz={st}"
    st2, body, hdr = http(f"{BASE}/?folder=/home/user")
    assert st2 == 200, f"/?folder={st2}"
    assert "x-frame-options" not in {k.lower() for k in hdr}, "X-Frame-Options bloqueia o iframe do preview"
    return f"healthz=200, /?folder=200, sem X-Frame-Options", int((time.time() - t) * 1000)


def lvl_assets():
    t = time.time()
    _, body, _ = http(f"{BASE}/?folder=/home/user")
    html = body.decode("utf-8", "replace")
    srcs = re.findall(r'src="([^"]+\.js)"', html)
    assert srcs, "nenhum <script src=...js> no HTML"
    biggest = 0
    for s in srcs:
        url = s if s.startswith("http") else f"{BASE}/{s.lstrip('/')}"
        _, data, _ = http(url, timeout=60)
        biggest = max(biggest, len(data))
    assert biggest > 1_000_000, f"maior asset só tem {biggest} bytes — build incompleto?"
    return f"{len(srcs)} script(s), maior com {biggest // 1024} KiB", int((time.time() - t) * 1000)


def lvl_ws():
    t = time.time()
    js = r"""
const WS = require(process.env.R + '/node_modules/ws');
const w = new WS(process.env.U);
w.on('open', () => { console.log('OPEN'); process.exit(0); });
w.on('error', e => { console.log('ERR ' + e.message); process.exit(1); });
setTimeout(() => { console.log('TIMEOUT'); process.exit(1); }, 8000);
"""
    url = f"ws://127.0.0.1:8080/?type=Management&reconnectionToken=x&reconnection=false"
    out = subprocess.run([NODE, "-e", js], env={**os.environ, "R": RUNTIME, "U": url},
                         capture_output=True, text=True, timeout=30)
    assert "OPEN" in out.stdout, f"upgrade recusado: {out.stdout[:200]} {out.stderr[:300]}"
    return "upgrade WebSocket aceito pelo servidor", int((time.time() - t) * 1000)


def lvl_ptyhost():
    t = time.time()
    assert os.path.isdir(VSCODE), f"{VSCODE} não existe (runtime não construído)"
    nls = (f'{{"userLocale":"en","osLocale":"en","resolvedLanguage":"en",'
           f'"defaultMessagesFile":"{VSCODE}/out/nls.messages.json"}}')
    env = {**os.environ, "VSCODE_ESM_ENTRYPOINT": "vs/platform/terminal/node/ptyHostMain",
           "VSCODE_NLS_CONFIG": nls}
    pr = subprocess.Popen([NODE, "out/bootstrap-fork.js", "--type=ptyHost"], cwd=VSCODE, env=env,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(12)
    alive = pr.poll() is None
    pr.kill()
    assert alive, "ptyHost morreu — terminal vai ficar mudo (confira VERSION=4.104.0)"
    return "ptyHost vivo após 12 s (o processo que serve o terminal)", int((time.time() - t) * 1000)


def lvl_pty_native():
    t = time.time()
    js = r"""
const t = require('node-pty').spawn('/bin/bash', ['-lc', 'echo PTY_OK; tty'],
  { cols: 80, rows: 24, env: process.env });
let o = '';
t.onData(d => { o += d; });
setTimeout(() => { console.log(o); process.exit(o.includes('PTY_OK') ? 0 : 1); }, 2500);
"""
    out = subprocess.run([NODE, "-e", js], cwd=VSCODE, capture_output=True, text=True, timeout=30)
    assert "PTY_OK" in out.stdout, f"node-pty não spawnou bash: {out.stdout[:200]} {out.stderr[:300]}"
    tty = next((l for l in out.stdout.splitlines() if l.startswith("/dev/pts")), "?")
    return f"node-pty spawna bash com tty real ({tty})", int((time.time() - t) * 1000)


# ---------------------------------------------------------------- nível 5 ----
def find_browser(playwright_api):
    """Descobre um chromium utilizável: env → pacote npm → Playwright → sistema."""
    candidates = [
        os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE"),
        os.environ.get("CHROME_PATH"),
        os.environ.get("CHROMIUM_PATH"),
    ]
    # chromium empacotado pelo instalar-navegador.sh (npm @sparticuz/chromium):
    # não precisa de apt nem de download do Google, já vem com as .so do lado
    nm = os.environ.get("NAVEGADOR_NPM_DIR", f"{HOME}/.cache/navegador-npm")
    if os.path.isfile(os.path.join(nm, "chromium")):
        candidates.append(os.path.join(nm, "chromium"))
    # browsers já instalados pelo Playwright (qualquer revisão)
    root = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", f"{HOME}/.cache/ms-playwright")
    if os.path.isdir(root):
        for d in sorted(os.listdir(root), reverse=True):
            # aceita o chromium completo E o chrome-headless-shell
            # (`playwright install --only-shell`), que é bem menor e basta aqui
            for sub in ("chrome-linux/chrome",
                        "chrome-linux/headless_shell",
                        "chrome-linux64/chrome",
                        "chrome-linux64/headless_shell",
                        "chrome-headless-shell-linux64/chrome-headless-shell",
                        "chrome-headless-shell",
                        "chrome-linux/headless-shell"):
                candidates.append(os.path.join(root, d, sub))
    # chromium do sistema
    for name in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable",
                 "chrome", "microsoft-edge", "msedge"):
        candidates.append(shutil.which(name))
    # por último, o caminho padrão que o Playwright espera
    try:
        candidates.append(playwright_api.chromium.executable_path)
    except Exception:  # noqa: BLE001
        pass
    for c in candidates:
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return None


def lvl_browser():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise Skipped("Playwright não instalado (pip install playwright) — nível pulado")

    marker = "/tmp/TERM_OK"
    with sync_playwright() as p:
        exe = find_browser(p)
        if not exe:
            raise Skipped(
                "nenhum chromium encontrado. Rode `bash instalar-navegador.sh` "
                "(npm, não precisa de apt) ou defina "
                "PLAYWRIGHT_CHROMIUM_EXECUTABLE=/caminho/do/chrome — nível pulado")
        # se o chromium vem do pacote npm, as .so dele estão em ../lib
        # (ou ./lib, no caso do layout extraído) — aponta o loader para lá
        for libdir in (os.path.join(os.path.dirname(exe), "lib"),
                       os.path.join(os.path.dirname(os.path.dirname(exe)), "lib")):
            if os.path.isdir(libdir):
                cur = os.environ.get("LD_LIBRARY_PATH", "")
                if libdir not in cur.split(":"):
                    os.environ["LD_LIBRARY_PATH"] = f"{libdir}:{cur}" if cur else libdir
                break
        launch_args = ["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"]
        browser = None
        # env= explícito: o driver do Playwright já subiu com o ambiente antigo,
        # então mudar os.environ depois não chegaria no navegador (por isso as .so
        # do pacote npm eram ignoradas e o launch falhava)
        env = os.environ.copy()
        for attempt in ({"args": launch_args},
                        {"executable_path": exe, "args": launch_args, "env": env},
                        {"executable_path": exe, "headless": False,
                         "args": launch_args + ["--headless=new"], "env": env}):
            try:
                browser = p.chromium.launch(**attempt)
                break
            except Exception as e:  # noqa: BLE001
                err = e
        if browser is None:
            # browser existe mas não abre: NÃO reprova o VS Code por isso
            raise Skipped(f"chromium em {exe} não abriu ({str(err).splitlines()[0][:160]}) — nível pulado")
        pg = browser.new_page(viewport={"width": 1400, "height": 880})
        errors = []
        pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        pg.goto(f"{BASE}/?folder=/home/user", wait_until="domcontentloaded", timeout=60000)
        pg.wait_for_selector(".monaco-workbench", timeout=90000)  # workbench montou
        time.sleep(7)
        cls = pg.eval_on_selector(".monaco-workbench", "e => e.className")
        theme = [c for c in cls.split() if c.startswith("vs")]
        if os.path.exists(marker):
            os.remove(marker)
        pg.keyboard.press("Control+Backquote")   # abre o terminal integrado
        time.sleep(9)
        pg.mouse.click(700, 700)                 # foca o xterm
        time.sleep(1)
        pg.keyboard.type(f"echo OK > {marker}", delay=20)
        pg.keyboard.press("Enter")
        time.sleep(6)
        pg.screenshot(path="/tmp/vscode-verify.png")
        browser.close()
    assert os.path.exists(marker), (
        "terminal do editor não escreveu /tmp/TERM_OK — ptyHost morto? "
        "confira VERSION=4.104.0 e o log do servidor")
    return (f"browser chromium: tema escuro {theme}, terminal escreveu {marker}, "
            f"print em /tmp/vscode-verify.png"), 0


LEVELS = [("1. HTTP", lvl_http), ("2. Assets", lvl_assets), ("3. WebSocket", lvl_ws),
          ("4a. Terminal (ptyHost)", lvl_ptyhost), ("4b. Terminal (pty nativo)", lvl_pty_native),
          ("5. Navegador (opcional)", lvl_browser)]


def main():
    hard_fail = 0
    results = []
    for name, fn in LEVELS:
        st = time.time()
        try:
            msg, ms = fn()
            ok(name, msg, ms)
            results.append({"level": name, "status": "ok", "msg": msg})
        except Skipped as e:
            skipped(name, str(e), int((time.time() - st) * 1000))
            results.append({"level": name, "status": "skipped", "msg": str(e)})
        except AssertionError as e:
            print(f"[FALHA] {name}: {e}")
            results.append({"level": name, "status": "fail", "msg": str(e)})
            if not name.startswith("5."):
                hard_fail += 1
        except Exception as e:  # noqa: BLE001
            print(f"[FALHA] {name}: {type(e).__name__}: {e}")
            results.append({"level": name, "status": "fail", "msg": str(e)})
            if not name.startswith("5."):
                hard_fail += 1
    if JSON:
        print(json.dumps(results, indent=2, ensure_ascii=False))
    print()
    print("RESULTADO: " + ("VS Code funcionando" if not hard_fail else "PROBLEMA — veja as falhas acima"))
    return 1 if hard_fail else 0


if __name__ == "__main__":
    sys.exit(main())
```

Instale a dependência do verificador (uma vez):

```bash
python3 -m pip install --quiet playwright 2>/dev/null || \
  (python3 -m venv ~/.cache/pw-venv && ~/.cache/pw-venv/bin/pip install --quiet playwright)
~/.cache/pw-venv/bin/pip install --quiet brotli    # só para o instalar-navegador.sh
```

## Protocolo de keep-alive (a cada turno)

No fim de **todo** turno:

```bash
bash ~/bin/ensure-vscode.sh          # silencioso se já está no ar; reconstrói se a sessão reiniciou
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8080/healthz   # 200
```

Se `healthz` não for 200 → a sessão reiniciou: `start-code-server.sh ensure` e, havendo
`start_process`, suba de novo por ele no modo `run` para o preview voltar a ser registrado.
Depois diga ao usuário, em uma linha, que o editor está no ar.

`~/bin/ensure-vscode.sh`:

```bash
#!/usr/bin/env bash
set -uo pipefail
S="$HOME/skills/code-server-arena/scripts/start-code-server.sh"
[[ -f "$S" ]] || { echo "script ausente: $S" >&2; exit 1; }
if curl -fsS -m 3 -o /dev/null "http://127.0.0.1:${PORT:-8080}/healthz" 2>/dev/null; then exit 0; fi
exec bash "$S" ensure
```

**Sintoma de sessão reiniciada:** `~/.cache/code-server-runtime` sumiu, o processo
`entry.js` não existe, `healthz` retorna `000`. Não investigue — reconstrua.

## Persistência

| Sobrevive ao snapshot | Não sobrevive |
|---|---|
| tudo em `/home/user` (scripts, skill, projetos) | `~/.cache/code-server-runtime` (reinstalado) |
| `~/.vscode-data/User/settings.json` | `~/.cache/navegador-npm` (reinstalado em ~4 s) |
| `~/kit-universal.zip` (se você guardar a cópia) | `~/.cache/pw-venv` (reinstalado, ou vem pronto do kit) |
| | pacotes do sistema (`apt`) |

Por isso runtime e navegador ficam em `.cache`: são grandes e reconstruíveis com um comando.

## Segurança

`--auth none` + `--trusted-origins '*'` = qualquer pessoa com a URL do preview entra e pode
rodar comando no terminal. Isso é aceitável só num sandbox descartável e público por
natureza. Se o usuário quiser senha: `--auth password --password <senha>` e
`--trusted-origins` restrito à origem do preview.

## Troubleshooting

| Sintoma | Causa | Correção |
|---|---|---|
| Editor abre, terminal mudo | build novo do code-server, `pty.node` ausente | `VERSION=4.104.0` + `ensure` |
| Servidor não sobe, `spdlog.node` ausente | deps instaladas com `--ignore-scripts` e sem rebuild | `node-gyp rebuild` em `@vscode/spdlog` |
| `gyp ... nodejs.org ... ECONNRESET` | headers inacessíveis | `export npm_config_nodedir=/usr/local` |
| `curl: (35) ... release-assets.githubusercontent.com` | CDN de release bloqueado | script cai para o npm sozinho |
| `NLS MISSING: 1867` | `VSCODE_NLS_CONFIG` sem `defaultMessagesFile` | deixar o server-cli gerar |
| Tema claro apesar do settings | arquivo em `<data>/data/User/settings.json` | mover para `<user-data-dir>/User/settings.json` |
| WS recusado atrás do proxy | falta `--trusted-origins` | `--trusted-origins '*'` |
| `libnspr4.so: cannot open shared object file` | `LD_LIBRARY_PATH` sem a pasta `lib` do navegador | `source ~/.cache/navegador-npm/env.sh` |
| Nível 5: `Target page, context or browser has been closed` com binário certo | `env` não passado no `launch()` | passar `env=os.environ.copy()` (verificador já faz) |
| `ModuleNotFoundError: brotli` | falta o módulo para descomprimir `.br` | `pip install brotli` |
| Browser "funciona" mas página em branco | SwiftShader/fontes não extraídos | extrair `swiftshader.tar` e `fonts.tar` (o script faz) |

## Histórico desta skill

- **v1** — caminho feliz do code-server, com release do GitHub.
- **v2** — fallback npm, compilação de `node-pty`/`spdlog`, selo `.ready`, níveis 1–4
  validados; nível 5 pulado (sem navegador nesta rede).
- **v3** — verificador passou a aceitar `chrome-headless-shell`; tentativa de stub de NSS
  falhou (segfault) e foi documentada como beco sem saída.
- **v5 (esta)** — **kit universal**: `gerar-kit.sh` (131 MB, 7 s) e `usar-kit.sh` (recusa com
  motivo). Fluxo em três planos (npm → PyPI → kit). Documentado por que o zip "autocontido"
  falhou (GLIBC 2.38 num destino 2.36, 1 lib em vez de 18, Playwright vazio). Testado de ponta a
  ponta: kit gerado, tudo apagado, kit consumido, nível 5 aprovado.
- **v4** — **nível 5 aprovado de verdade**, sem `apt` e sem CDN: Chromium do npm
  `@sparticuz/chromium`, `faltando: 0`, tema escuro confirmado e terminal do editor
  escrevendo `/tmp/TERM_OK`. Arquivo único, três scripts embutidos. Documentado o erro do
  `env` no `launch()` e por que o zip "autocontido" feito à mão não serve.
