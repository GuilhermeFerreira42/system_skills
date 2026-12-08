---
name: code-server-arena
description: Sobe e mantém um VS Code (code-server) no navegador dentro de um sandbox Linux da Arena — preview na porta 8080, tema escuro, terminal integrado funcionando. Idempotente entre sessões, com verificação real e protocolo de keep-alive. Use quando o usuário pedir "monta o VS Code", "quero um editor", "VS Code no navegador", ou quando for preciso manter o editor vivo ao fim de cada turno.
version: 2 (2026-12-08) — testada numa Arena onde o CDN do GitHub, nodejs.org e os CDNs de browser estão bloqueados
---

# VS Code no sandbox (code-server)

## Como usar esta skill em outra Arena

Anexe **este arquivo** na conversa e escreva uma linha:

> Siga a skill em anexo: monte o VS Code e mantenha ele no ar até o fim da interação.

O arquivo é autossuficiente: script completo, verificador, regras e troubleshooting. O agente
só precisa de shell e rede. Ele deve (1) escrever os dois scripts, (2) subir pelo
`start_process`, (3) verificar de verdade, e (4) deixar a regra de keep-alive registrada
(modelo em "Protocolo de keep-alive").

## O que esta skill entrega

Um VS Code completo no preview da porta **8080**, aberto em `/home/user`, tema escuro,
terminal integrado rodando bash de verdade, Git, busca, markdown com preview. Depois de
qualquer reinício de sessão, **um comando** reconstrói tudo (~35 s na pior hipótese).

O que ela resolve — e que não é óbvio:

1. O sandbox **apaga os pacotes instalados** entre sessões. Só arquivos em `/home/user`
   sobrevivem (e `.cache`, `.local`, `node_modules` NÃO entram no snapshot). Runtime se
   reinstala, configuração se persiste.
2. O build mais recente do code-server **tem o terminal quebrado**. A versão daqui funciona.
3. O settings do usuário tem um caminho que **parece** certo e é ignorado — o tema escuro
   depende de acertar esse caminho.
4. **Nada disso é garantido pela sua memória da skill antiga**: numa Arena real, o CDN do
   GitHub e o `nodejs.org` estavam bloqueados, e o pacote que sobrou (npm) **não traz
   binário nativo**. Sem tratar isso, o servidor não sobe ou o terminal fica mudo.

## Regras duras (violação = falha silenciosa)

1. **Use `VERSION=4.104.0`.** Em builds como `4.135.0` (Code 1.135.0) o terminal integrado
   **nunca conecta**: o `ptyHost` sobe e morre, o log repete
   `No ptyHost heartbeat after 6 seconds` e o painel do terminal fica mudo, sem shell.
   Não é o sandbox — é o pacote. Não "atualize por segurança".
2. **Runtime sempre em `~/.cache/code-server-runtime`.** ~320 MB. Em `.cache` ele fica fora
   do snapshot. Nunca instale o code-server dentro da pasta do projeto.
3. **Settings do usuário = `<user-data-dir>/User/settings.json`.** Com
   `--user-data-dir ~/.vscode-data`, o arquivo é `~/.vscode-data/User/settings.json`. O
   caminho `~/.vscode-data/data/User/settings.json` é de outro layout e é **ignorado em
   silêncio** — você edita, o tema não muda, e não há erro.
4. **Bind em `0.0.0.0`**, sempre. `127.0.0.1` não aparece no preview.
5. **Para o preview existir, suba com o `start_process`** (nome: `VS Code`) usando o modo
   `run`. O modo `ensure` (destacado) serve para keep-alive e para quando não houver
   `start_process`.
6. **Não declare pronto só porque o processo subiu.** Verifique `healthz` **e** o terminal
   com efeito colateral (o verificador faz isso). O modo de falha desta stack é "abre, parece
   ok, e não funciona".
7. **`--auth none` + `--trusted-origins '*'`**: quem tiver a URL do preview entra. Trate o
   workspace como público. Se o usuário pedir senha, troque para `--auth password --password
   <senha>` **e restrinja `--trusted-origins`** à origem do preview.
8. **Keep-alive ao fim de cada turno** (protocolo abaixo).

## Quickstart

```bash
# 0. se o snapshot restaurou os arquivos sem bit de execução, conserte:
chmod +x ~/bin/*.sh ~/skills/*/scripts/* 2>/dev/null || true

# 1. escreva os scripts (conteúdo completo nas seções "O script" e "O verificador")
mkdir -p ~/skills/code-server-arena/scripts
$EDITOR ~/skills/code-server-arena/scripts/start-code-server.sh
$EDITOR ~/skills/code-server-arena/scripts/verify-vscode.py
chmod +x ~/skills/code-server-arena/scripts/*

# 2. suba COM start_process (é isso que registra o preview), modo run, porta 8080
#    start_process(command="bash ~/skills/code-server-arena/scripts/start-code-server.sh run", name="VS Code")

# 3. verifique
python3 ~/skills/code-server-arena/scripts/verify-vscode.py
```

Pronto: o preview da porta 8080 abre o VS Code em `/home/user`.

## O que quebra numa Arena de verdade (e como o script trata)

| Armadilha | Sintoma | Tratamento no script |
|---|---|---|
| CDN de release do GitHub bloqueado | `curl: (35) OpenSSL SSL_connect: SSL_ERROR_SYSCALL in connection to release-assets.githubusercontent.com:443` | fallback para `https://registry.npmjs.org/code-server/-/code-server-<v>.tgz` |
| Tarball do npm não traz `node` | `lib/node: No such file or directory` | `ln -sf $(command -v node) $RUNTIME/lib/node` |
| Tarball do npm não traz `node_modules` | `Cannot find module 'argon2'` / servidor não sobe | `npm install --omit=dev --ignore-scripts` |
| `node-pty` e `@vscode/spdlog` vêm como **fonte** | terminal mudo / servidor nem sobe | `node-gyp rebuild` nos dois, com `npm_config_nodedir=/usr/local` |
| `nodejs.org` bloqueado p/ headers | `gyp http GET https://nodejs.org/... ECONNRESET` | headers locais via `npm_config_nodedir`, nunca baixar |
| Proxy da Arena (Host ≠ bind) | editor abre e fica "morto"; WS recusado | `--trusted-origins '*'` |
| Sessão morre no meio do build | runtime pela metade, erro obscuro depois | selo `$RUNTIME/.ready`; sem selo, refaz |

## O script

Um único arquivo, sem dependências além de `curl`, `tar`, `node`/`npm`. Modos: `run` (primeiro
plano), `ensure` (idempotente, background), `status`, `stop`.

```bash
#!/usr/bin/env bash
# =============================================================================
#  start-code-server.sh — VS Code (code-server) idempotente num sandbox Linux
# =============================================================================
#  Modos:
#    run      (padrão)  sobe em primeiro plano  → use com start_process
#    ensure             sobe em background se preciso; sai 0 se já estiver no ar
#    status             imprime estado e versão
#    stop               derruba o servidor
#
#  Env: VERSION (4.104.0) · PORT (8080) · FOLDER ($HOME)
#       RUNTIME (~/.cache/code-server-runtime) · DATA (~/.vscode-data)
#       EXTS (~/.cache/code-server-ext)
#
#  Regra de ouro: o runtime (~320 MB) vive em .cache porque esse diretório NÃO
#  entra no snapshot do sandbox. Se ele sumiu, este script reconstrói sozinho
#  (~35 s na pior das hipóteses; ~0 s quando o selo $RUNTIME/.ready existe).
#
#  O QUE ESTE SCRIPT PRECISA FAZER (aprendido na marra, 2026-12-08):
#   1. A release do GitHub pode estar BLOQUEADA (SSL_ERROR_SYSCALL em
#      release-assets.githubusercontent.com). Cai para o tarball oficial do npm.
#      Esse tarball NÃO traz node embutido (usamos o node do sistema via symlink
#      em lib/node) e NÃO traz node_modules (instalamos com --ignore-scripts).
#   2. node-pty e @vscode/spdlog vêm como FONTE. Sem compilar:
#        - spdlog.node ausente → o servidor nem sobe;
#        - pty.node ausente    → terminal mudo (ptyHost morre).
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
set -euo pipefail

VERSION="${VERSION:-4.104.0}"
PORT="${PORT:-8080}"
FOLDER="${FOLDER:-$HOME}"
RUNTIME="${RUNTIME:-$HOME/.cache/code-server-runtime}"
DATA="${DATA:-$HOME/.vscode-data}"
EXTS="${EXTS:-$HOME/.cache/code-server-ext}"
MODE="${1:-run}"
RELEASE="code-server-${VERSION}-linux-amd64"
TARBALL_URL="https://github.com/coder/code-server/releases/download/v${VERSION}/${RELEASE}.tar.gz"
NPM_URL="https://registry.npmjs.org/code-server/-/code-server-${VERSION}.tgz"
NODE_BIN="$(command -v node || echo /usr/local/bin/node)"
NODE_GYP="/usr/local/lib/node_modules/npm/node_modules/node-gyp/bin/node-gyp.js"
READY="$RUNTIME/.ready"
export npm_config_nodedir="${npm_config_nodedir:-/usr/local}"

log() { printf '==> %s\n' "$*"; }

health() { curl -fsS -m 3 -o /dev/null "http://127.0.0.1:${PORT}/healthz" 2>/dev/null; }

runtime_ok() {
  [[ -f "$READY" ]] \
    && [[ -f "$RUNTIME/out/node/entry.js" ]] \
    && [[ -x "$RUNTIME/lib/node" ]] \
    && [[ -f "$RUNTIME/lib/vscode/node_modules/node-pty/build/Release/pty.node" ]] \
    && [[ -f "$RUNTIME/lib/vscode/node_modules/@vscode/spdlog/build/Release/spdlog.node" ]]
}

# ---------------------------------------------------------------- runtime ----
download() {
  local url="$1" out="$2"
  log "baixando $(basename "$url")"
  curl -fsSL --retry 3 --retry-delay 2 --connect-timeout 15 -o "$out" "$url"
}

build_addon() { # $1 = diretório do addon
  local dir="$1"
  [[ -d "$dir" ]] || return 0
  log "compilando addon nativo: ${dir#"$RUNTIME"/}"
  ( cd "$dir" && node "$NODE_GYP" rebuild >/dev/null 2>&1 ) || return 1
}

install_runtime() {
  if runtime_ok; then
    return 0
  fi
  log "runtime incompleto — reconstruindo code-server ${VERSION}"
  rm -rf "$RUNTIME"
  mkdir -p "$RUNTIME"
  local dl="$RUNTIME/.dl.tar.gz"

  # 1) fonte: release do GitHub (preferida) ou tarball do npm (fallback)
  if ! download "$TARBALL_URL" "$dl" 2>/dev/null; then
    log "release do GitHub inacessível — usando tarball oficial do npm"
    download "$NPM_URL" "$dl"
  fi
  tar -xzf "$dl" -C "$RUNTIME" --strip-components=1
  rm -f "$dl"

  # 2) node do sistema (o pacote npm não embute node)
  ln -sf "$NODE_BIN" "$RUNTIME/lib/node"
  chmod +x "$RUNTIME/lib/node" "$RUNTIME/bin/code-server" 2>/dev/null || true

  # 3) dependências do code-server (argon2 é nativo → build local)
  log "instalando dependências do code-server"
  ( cd "$RUNTIME" && npm install --omit=dev --ignore-scripts --no-audit --no-fund >/dev/null 2>&1 )
  if [[ -d "$RUNTIME/node_modules/argon2" ]]; then
    ( cd "$RUNTIME/node_modules/argon2" && node "$NODE_GYP" rebuild \
        --module_name=argon2 \
        --module_path="$RUNTIME/node_modules/argon2/lib/binding/napi-v3" >/dev/null 2>&1 ) \
      || log "AVISO: argon2 não compilou (só afeta --auth password)"
  fi

  # 4) dependências de runtime do VS Code (node-pty = terminal, spdlog = log)
  log "instalando dependências do VS Code (node-pty, spdlog, ripgrep…)"
  ( cd "$RUNTIME/lib/vscode" && npm install --omit=dev --ignore-scripts --no-save \
      --no-audit --no-fund >/dev/null 2>&1 )
  build_addon "$RUNTIME/lib/vscode/node_modules/node-pty" || log "FALHOU: node-pty (terminal não vai abrir)"
  build_addon "$RUNTIME/lib/vscode/node_modules/@vscode/spdlog" || log "FALHOU: spdlog (servidor não sobe)"

  # 5) prova de vida do terminal, sem navegador: pty.node + bash de verdade
  log "verificando terminal (node-pty + bash)"
  if ( cd "$RUNTIME/lib/vscode" && node -e "
      const pty = require('node-pty');
      const t = pty.spawn('/bin/bash', ['-lc', 'echo PTY_OK'], { cols: 80, rows: 24, cwd: process.env.HOME, env: process.env });
      let out = '';
      t.onData(d => out += d);
      setTimeout(() => { process.exit(out.includes('PTY_OK') ? 0 : 1); }, 2500);
    " >/dev/null 2>&1 ); then
    log "terminal OK (pty nativo spawna bash)"
  else
    log "AVISO: teste do terminal falhou — veja o log em $DATA/server.log"
  fi

  # 6) selo: só marca pronto se o essencial existe
  if [[ -f "$RUNTIME/lib/vscode/node_modules/node-pty/build/Release/pty.node" \
        && -f "$RUNTIME/lib/vscode/node_modules/@vscode/spdlog/build/Release/spdlog.node" ]]; then
    printf '%s\n' "${VERSION} $(date -u +%FT%TZ)" > "$READY"
  else
    log "AVISO: runtime incompleto — NÃO marquei como pronto (próximo ensure refaz o build)"
  fi
}

# ------------------------------------------------------------- settings ------
# ATENÇÃO: com --user-data-dir X, o settings do usuário é X/User/settings.json
# (NÃO X/data/User/settings.json — esse caminho é de outro layout e é ignorado).
seed_settings() {
  mkdir -p "$DATA/User" "$EXTS" "$HOME/.vscode"
  if [[ ! -f "$DATA/User/settings.json" ]]; then
    cat > "$DATA/User/settings.json" <<'JSON'
{
  "workbench.colorTheme": "Default Dark Modern",
  "window.autoDetectColorScheme": false,
  "telemetry.telemetryLevel": "off",
  "update.mode": "none",
  "extensions.autoUpdate": false,
  "terminal.integrated.gpuAcceleration": "off",
  "editor.accessibilitySupport": "off"
}
JSON
    log "settings de usuário criados (tema escuro) em $DATA/User/settings.json"
  fi
  if [[ ! -f "$HOME/.vscode/settings.json" ]]; then
    cat > "$HOME/.vscode/settings.json" <<'JSON'
{
  "terminal.integrated.env.linux": { "PATH": "/home/user/bin:${env:PATH}" },
  "terminal.integrated.defaultProfile.linux": "bash",
  "terminal.integrated.cwd": "/home/user",
  "editor.minimap.enabled": false,
  "files.watcherExclude": { "**/.cache/**": true, "**/node_modules/**": true },
  "files.exclude": { "**/.cache": true, "**/.local": true, "**/.vscode-data": true, "**/__pycache__": true }
}
JSON
    log "workspace settings criados em $HOME/.vscode/settings.json"
  fi
}

start_foreground() {
  install_runtime; seed_settings
  log "$("$RUNTIME/lib/node" "$RUNTIME/out/node/entry.js" --version 2>/dev/null | head -1)"
  log "http://0.0.0.0:${PORT}  •  pasta: $FOLDER"
  cd "$RUNTIME"
  # shellcheck disable=SC2046,SC2086
  exec $RUNTIME/lib/node out/node/entry.js \
    --bind-addr "0.0.0.0:${PORT}" --auth none \
    --disable-telemetry --disable-update-check --disable-workspace-trust \
    --trusted-origins '*' --disable-getting-started-override \
    --user-data-dir "$DATA" --extensions-dir "$EXTS" "$FOLDER"
}

start_detached() {
  cd "$RUNTIME"
  setsid nohup ./lib/node out/node/entry.js \
    --bind-addr "0.0.0.0:${PORT}" --auth none \
    --disable-telemetry --disable-update-check --disable-workspace-trust \
    --trusted-origins '*' --disable-getting-started-override \
    --user-data-dir "$DATA" --extensions-dir "$EXTS" "$FOLDER" \
    > "$DATA/server.log" 2>&1 < /dev/null &
  disown || true
}

wait_healthy() {
  local i
  for i in $(seq 1 90); do
    health && return 0
    sleep 1
  done
  return 1
}

case "$MODE" in
  run|start)
    start_foreground
    ;;
  ensure)
    if health; then
      echo "code-server já está no ar em :${PORT}"
      exit 0
    fi
    log "code-server fora do ar — subindo"
    install_runtime; seed_settings
    mkdir -p "$DATA"
    start_detached
    if wait_healthy; then
      echo "code-server no ar em :${PORT} ($("$RUNTIME/lib/node" "$RUNTIME/out/node/entry.js" --version 2>/dev/null | head -1))"
    else
      echo "FALHOU: sem healthz em ${PORT} — veja $DATA/server.log" >&2
      tail -20 "$DATA/server.log" >&2 || true
      exit 1
    fi
    ;;
  status)
    if health; then
      echo "no ar em :${PORT}"
      "$RUNTIME/lib/node" "$RUNTIME/out/node/entry.js" --version 2>/dev/null | head -1
      if [[ -f "$RUNTIME/lib/vscode/node_modules/node-pty/build/Release/pty.node" ]]; then
        echo "terminal: presente (pty.node compilado)"
      else
        echo "terminal: AUSENTE (pty.node não compilado — rode ensure)"
      fi
      [[ -f "$READY" ]] && echo "runtime: selo .ready ($(cat "$READY"))" || echo "runtime: SEM selo .ready"
    else
      echo "fora do ar (healthz falhou em :${PORT})"
      [[ -d "$RUNTIME" ]] && echo "runtime presente em $RUNTIME" || echo "runtime ausente em $RUNTIME"
      exit 1
    fi
    ;;
  stop)
    pkill -f "out/node/entry.js --bind-addr 0.0.0.0:${PORT}" && echo "parado" || echo "nada rodando em :${PORT}"
    ;;
  *)
    sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'
    ;;
esac
```

## Verificação (faça, não presuma)

**Nível 1 — servidor:**

```bash
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8080/healthz            # 200
curl -s -o /dev/null -w '%{http_code}\n' 'http://127.0.0.1:8080/?folder=/home/user'  # 200
curl -sD - -o /dev/null 'http://127.0.0.1:8080/?folder=/home/user' | grep -i x-frame  # vazio = ok no iframe
```

**Nível 2 — assets.** O caminho do JS tem hash do build: **descubra no HTML**, não adivinhe.

```bash
curl -sL 'http://127.0.0.1:8080/?folder=/home/user' | grep -o 'src="[^"]*\.js"'
```

**Nível 3 — WebSocket.** É o canal que o editor usa; se o upgrade falha, a tela abre "morta".

```bash
node -e "const WS=require(process.env.R+'/node_modules/ws');const w=new WS('ws://127.0.0.1:8080/?type=Management&reconnectionToken=x&reconnection=false');w.on('open',()=>{console.log('OPEN');process.exit(0)});w.on('error',e=>{console.log('ERR',e.message);process.exit(1)})" # R=~/.cache/code-server-runtime
```

**Nível 4 — terminal (o teste que importa, sem navegador).** O terminal é onde esta stack
quebra. Prove duas coisas: (a) o `ptyHost` **continua vivo**; (b) o `node-pty` nativo spawna
bash com tty real.

```bash
# (a) sobe o ptyHost exatamente como o servidor sobe e exige que ele continue vivo
cd ~/.cache/code-server-runtime/lib/vscode
VSCODE_ESM_ENTRYPOINT=vs/platform/terminal/node/ptyHostMain \
VSCODE_NLS_CONFIG="{\"userLocale\":\"en\",\"osLocale\":\"en\",\"resolvedLanguage\":\"en\",\"defaultMessagesFile\":\"$PWD/out/nls.messages.json\"}" \
node out/bootstrap-fork.js --type=ptyHost &  sleep 12  # kill -0 ainda vivo?
# (b) spawn real
cd ~/.cache/code-server-runtime/lib/vscode && node -e "
const t=require('node-pty').spawn('/bin/bash',['-lc','echo PTY_OK; tty'],{cols:80,rows:24,env:process.env});
let o=''; t.onData(d=>o+=d); setTimeout(()=>{console.log(o);process.exit(o.includes('PTY_OK')?0:1)},2500)"
```

**Nível 5 — navegador (Playwright).** É a prova "de olho": tema escuro
(`.monaco-workbench` com `vs-dark`) + terminal do editor escrevendo um arquivo, conferido
**por fora**. Não confie em screenshot: o xterm desenha em canvas e às vezes aparece vazio
mesmo funcionando.

```python
# pip install playwright
from playwright.sync_api import sync_playwright
import time, os
marker = "/tmp/TERM_OK"
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
    pg = b.new_page(viewport={"width": 1400, "height": 880})
    pg.goto("http://127.0.0.1:8080/?folder=/home/user", wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_selector(".monaco-workbench", timeout=90000)   # workbench montou
    time.sleep(7)
    print("tema:", [c for c in pg.eval_on_selector(".monaco-workbench", "e => e.className").split() if c.startswith("vs")])
    pg.keyboard.press("Control+Backquote"); time.sleep(9)      # abre o terminal
    pg.mouse.click(700, 700); time.sleep(1)                    # foca o xterm
    pg.keyboard.type(f"echo OK > {marker}", delay=20)
    pg.keyboard.press("Enter"); time.sleep(6)
    pg.screenshot(path="/tmp/vscode-verify.png")
    b.close()
print("terminal escreveu:", os.path.exists(marker))
```

Depois: `cat /tmp/TERM_OK` → `OK` = terminal funciona de verdade. Se o arquivo não existir, o
`ptyHost` está morto: confira a versão (regra 1) e o log do servidor.

**Atalho:** o verificador abaixo faz os 5 níveis e sai `!= 0` se falhar:

```bash
python3 ~/skills/code-server-arena/scripts/verify-vscode.py          # --json para parsear
```

### Sobre o Playwright (importante)

* **O nível 5 é o preferido** quando existe browser. O verificador procura, nesta ordem:
  `$PLAYWRIGHT_CHROMIUM_EXECUTABLE`, `$CHROME_PATH`, `$CHROMIUM_PATH`, browsers já
  instalados em `$PLAYWRIGHT_BROWSERS_PATH` (ou `~/.cache/ms-playwright`), chromium do
  sistema (`chromium`, `chromium-browser`, `google-chrome`, `chrome`, `microsoft-edge`) e,
  por último, o caminho que o próprio Playwright espera.
* **Se não houver browser, ele PULA o nível 5** explicando o motivo — e continua valendo a
  prova dos níveis 1–4. Numa Arena onde `cdn.playwright.dev`, `storage.googleapis.com` e
  `dl.google.com` estavam bloqueados, foi exatamente isso que aconteceu: `pip install
  playwright` funciona, `playwright install chromium` não.
* **Há um caso em que o Playwright funciona e mesmo assim não abre janela:** binário presente
  mas incompatível com o sandbox (faltando libs do sistema, ou segfault ao criar a primeira
  aba — aconteceu com um chromium estático do npm). Nesse caso o verificador também **pula**,
  com a mensagem do erro, em vez de reprovar o VS Code por um problema do browser.
* Se o seu python não tem Playwright mas existe venv com ele em `~/.cache/pw-venv`,
  `~/skills/.venv`, ou `$VSCODE_VERIFY_PYTHON`, o verificador **se reexecuta** nesse
  interpretador sozinho.

## Protocolo de keep-alive (a cada turno)

O VS Code tem que estar no ar quando a interação termina. No fim de todo turno:

1. `bash ~/bin/ensure-vscode.sh` (silencioso se já está no ar; reconstrói se a sessão
   reiniciou) — ou `.../start-code-server.sh status` para olhar sem agir.
2. `healthz` 200 → nada a fazer, siga.
3. Não respondeu → **a sessão reiniciou**. Rode
   `bash ~/skills/code-server-arena/scripts/start-code-server.sh ensure` e, se houver
   `start_process`, suba por ele no modo `run` para o preview voltar a ser registrado.
4. Confirme com `status` e diga ao usuário em uma linha que o editor está no ar (e que pode
   recarregar o preview).

**Atalho `~/bin/ensure-vscode.sh`:**

```bash
#!/usr/bin/env bash
set -uo pipefail
S="$HOME/skills/code-server-arena/scripts/start-code-server.sh"
[[ -f "$S" ]] || { echo "script ausente: $S" >&2; exit 1; }
if curl -fsS -m 3 -o /dev/null "http://127.0.0.1:${PORT:-8080}/healthz" 2>/dev/null; then exit 0; fi
exec bash "$S" ensure
```

**Sintoma de sessão reiniciada:** `~/.cache/code-server-runtime` não existe, o processo
`entry.js` sumiu, e `curl :8080/healthz` retorna `000`. Se o usuário disser "sumiu o VS
Code" / "o preview caiu": é isso. Não investigue, reconstrua.

## Troubleshooting

| Sintoma | Causa | Correção |
|---|---|---|
| Editor abre, terminal mudo, sem shell | build novo do code-server, `pty.node` ausente, ou `No ptyHost heartbeat` | `VERSION=4.104.0` + `ensure` (recompila `node-pty`) |
| Servidor não sobe, `spdlog.node` ausente | deps instaladas com `--ignore-scripts` | `node-gyp rebuild` em `@vscode/spdlog` |
| `gyp ... nodejs.org ... ECONNRESET` | headers inacessíveis | `export npm_config_nodedir=/usr/local` |
| `curl: (35) ... release-assets.githubusercontent.com` | CDN de release bloqueado | o script já cai para o npm |
| `NLS MISSING: 1867` no log do ptyHost | `VSCODE_NLS_CONFIG` sem `defaultMessagesFile` | deixar o `server-cli` gerar; não sobrescrever |
| Tema claro apesar do settings | settings em `<data>/data/User/settings.json` | mover para `<user-data-dir>/User/settings.json` |
| Editor "morto", WS recusado atrás do proxy | `--trusted-origins` ausente | subir com `--trusted-origins '*'` |
| `healthz` 000 e runtime ausente | sessão reiniciou e `.cache` foi limpo | `ensure` |
| Preview em branco / conexão recusada | bind em `127.0.0.1` ou subiu sem `start_process` | `0.0.0.0` + `start_process` |
| `Executable doesn't exist ... ms-playwright` | browsers vivem em `.cache` e somem | `python -m playwright install chromium` (se o CDN abrir) |
| `Error: write EPIPE` ao abrir | cliente antigo tentando reconectar | recarregar o preview |
| 404 de `vsda_bg.wasm` / `vsda.js` | assinatura web do Copilot, não vem na release | inofensivo |
| `Permission denied` ao rodar script | snapshot restaura arquivos como 644 | `chmod +x ~/bin/*.sh ~/skills/*/scripts/*` |

## Persistência

| Sobrevive à sessão | Não sobrevive |
|---|---|
| arquivos do projeto, `~/.vscode-data` (settings/atalhos), `~/.vscode/settings.json` | runtime (~320 MB em `.cache`), extensões, processos |

## Fluxo alternativo: usuário manda um tarball do code-server

Se a pessoa anexar um `restore-code-server.sh` (do tipo que espera um
`code-server-workspace.txt` = tarball gzip renomeado contendo o fonte + `node_modules`),
**confira se o tarball existe de fato** em `/home/user/uploads/`:

- **Existe:** `mv` para `.tar.gz`, extraia, rode o script do usuário, e siga esta skill para
  verificação, tema e keep-alive.
- **Não existe (caso comum):** não tente adivinhar nem compile do fonte. Use esta skill.

## Segurança

`--auth none` em porta exposta pelo proxy do sandbox. A URL é aleatória e morre com a
sessão; ainda assim, trate o workspace como público. Para senha:
`--auth password --password <senha>` no lugar de `--auth none`, e troque
`--trusted-origins '*'` pela origem do seu preview.

## O verificador

Salve como `~/skills/code-server-arena/scripts/verify-vscode.py`
(versão em uso nesta sessão: 5 níveis, com descoberta de browser e reexecução em venv):

```python
#!/usr/bin/env python3
"""verify-vscode.py — prova que o VS Code (code-server) está REALMENTE funcionando.

Níveis (todos rodam; nenhum é "achismo"):

  1. HTTP      healthz 200, workbench renderizável, /?folder= 200, sem X-Frame-Options
  2. ASSETS    o JS do workbench é servido (o caminho tem hash do build, então é
               descoberto no HTML — não adivinhe)
  3. WEBSOCKET o endpoint de conexão do VS Code aceita o upgrade (é o que o
               navegador usa; se isso falha, o editor abre "morto")
  4. TERMINAL  sobe o ptyHost exatamente como o servidor sobe (bootstrap-fork +
               VSCODE_ESM_ENTRYPOINT=vs/platform/terminal/node/ptyHostMain) e
               exige que ele continue vivo; depois spawna bash de verdade pelo
               node-pty nativo e exige PTY_OK. Este é o teste que pega o bug
               clássico "terminal mudo" (ptyHost morrendo / node-pty sem binário).
  5. NAVEGADOR (opcional) Playwright de verdade: tema escuro no
               `.monaco-workbench` + terminal do editor escrevendo um arquivo em
               disco (o teste que a skill original pede). Procura o browser
               nesta ordem: $PLAYWRIGHT_CHROMIUM_EXECUTABLE, $CHROME_PATH,
               browsers do Playwright já instalados, chromium do sistema.
               Se não achar nenhum, o nível é PULADO (com o motivo) e os níveis
               1–4 continuam valendo como prova.

Uso:  python3 verify-vscode.py [--json] [--port 8080]
Saída: exit 0 = tudo que deu para testar passou.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request

PORT = 8080
ARGS = sys.argv[1:]
if "--port" in ARGS:
    PORT = int(ARGS[ARGS.index("--port") + 1])
JSON_OUT = "--json" in ARGS
BASE = f"http://127.0.0.1:{PORT}"
HOME = os.path.expanduser("~")
RUNTIME = f"{HOME}/.cache/code-server-runtime"
VSCODE = f"{RUNTIME}/lib/vscode"
NODE = f"{RUNTIME}/lib/node" if os.path.exists(f"{RUNTIME}/lib/node") else shutil.which("node")

results = []

# Se o python atual não tem Playwright, mas existe um venv conhecido com ele,
# reexecuta este script com aquele interpretador (os níveis 1–4 não precisam dele,
# o 5 sim). Ordem: $VSCODE_VERIFY_PYTHON → ~/.cache/pw-venv → ~/skills/.venv.
try:
    import playwright  # noqa: F401
except ImportError:
    for cand in (os.environ.get("VSCODE_VERIFY_PYTHON"),
                 f"{HOME}/.cache/pw-venv/bin/python",
                 f"{HOME}/skills/.venv/bin/python"):
        # NÃO compare realpath: um venv aponta para o mesmo /usr/bin/python3 e o
        # que muda é o pyvenv.cfg ao lado — comparar realpath aborta o reexec.
        if cand and os.access(cand, os.X_OK) and os.path.abspath(cand) != os.path.abspath(sys.executable):
            try:
                os.execv(cand, [cand, os.path.abspath(__file__), *sys.argv[1:]])
            except Exception:  # noqa: BLE001
                pass
            break



def check(name, fn, hint=""):
    t0 = time.time()
    try:
        detail = fn()
        results.append({"level": name, "ok": True, "detail": detail,
                        "ms": round((time.time() - t0) * 1000)})
    except Skipped as e:
        results.append({"level": name, "ok": True, "skipped": True,
                        "detail": str(e), "ms": round((time.time() - t0) * 1000)})
    except Exception as e:  # noqa: BLE001
        results.append({"level": name, "ok": False,
                        "detail": f"{e}" + (f" — {hint}" if hint else ""),
                        "ms": round((time.time() - t0) * 1000)})


class Skipped(Exception):
    pass


def http(path, timeout=15):
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "verify-vscode"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read(), dict(r.headers)


# ---------------------------------------------------------------- nível 1 ----
def lvl_http():
    st, body, _ = http("/healthz")
    assert st == 200, f"healthz devolveu {st}"
    st2, page, hdrs = http("/?folder=/home/user")
    assert st2 == 200, f"/?folder=/home/user devolveu {st2}"
    assert b"workbench" in page, "HTML não parece ser o do VS Code"
    assert "x-frame-options" not in {k.lower() for k in hdrs}, \
        "X-Frame-Options presente — o preview em iframe quebraria"
    return "healthz=200, /?folder=200, sem X-Frame-Options"


# ---------------------------------------------------------------- nível 2 ----
def lvl_assets():
    _, page, _ = http("/?folder=/home/user")
    html = page.decode("utf-8", "replace")
    scripts = re.findall(r'src="([^"]+\.js)"', html)
    assert scripts, "nenhum <script src> no HTML do workbench"
    biggest = 0
    for s in scripts:
        st, body, _ = http("/" + s.lstrip("/"), timeout=60)
        assert st == 200, f"asset {s} devolveu {st}"
        biggest = max(biggest, len(body))
    assert biggest > 1_000_000, f"maior asset só tem {biggest} bytes — build incompleto?"
    return f"{len(scripts)} script(s), maior com {biggest // 1024} KiB"


# ---------------------------------------------------------------- nível 3 ----
def lvl_websocket():
    _, page, _ = http("/?folder=/home/user")
    m = re.search(r'window\.productConfiguration\s*=\s*(\{.*?\});', page.decode("utf-8", "replace"))
    ws_base = f"ws://127.0.0.1:{PORT}"
    path_prefix = ""
    if m:
        try:
            cfg = json.loads(m.group(1))
            path_prefix = (cfg.get("codeServerVersion") and "") or ""
        except Exception:  # noqa: BLE001
            pass
    url = f"{ws_base}{path_prefix}/?type=Management&reconnectionToken=verify&reconnection=false"
    js = f"""
    const WS = require({json.dumps(RUNTIME + '/node_modules/ws')});
    const ws = new WS({json.dumps(url)});
    ws.on('open', () => {{ console.log('OPEN'); ws.close(); process.exit(0); }});
    ws.on('error', e => {{ console.log('ERR ' + e.message); process.exit(1); }});
    setTimeout(() => {{ console.log('TIMEOUT'); process.exit(2); }}, 8000);
    """
    out = subprocess.run([NODE, "-e", js], capture_output=True, text=True, timeout=30)
    assert "OPEN" in out.stdout, f"upgrade WebSocket recusado: {out.stdout.strip()} {out.stderr.strip()[:200]}"
    return "upgrade WebSocket aceito pelo servidor"


# ---------------------------------------------------------------- nível 4 ----
def lvl_terminal_ptyhost():
    """O ptyHost é o processo que o VS Code sobe para cada terminal.
    Se ele morre, o terminal fica mudo sem erro visível na UI."""
    env = {
        "PATH": os.environ["PATH"],
        "HOME": HOME,
        "VSCODE_ESM_ENTRYPOINT": "vs/platform/terminal/node/ptyHostMain",
        "VSCODE_PIPE_LOGGING": "true",
        "VSCODE_VERBOSE_LOGGING": "true",
        "VSCODE_HANDLES_UNCAUGHT_ERRORS": "true",
        "VSCODE_NLS_CONFIG": json.dumps({
            "userLocale": "en", "osLocale": "en", "resolvedLanguage": "en",
            "defaultMessagesFile": f"{VSCODE}/out/nls.messages.json",
        }),
    }
    log = "/tmp/ptyhost-verify.log"
    with open(log, "wb") as fh:
        p = subprocess.Popen(
            [NODE, "out/bootstrap-fork.js", "--type=ptyHost", "--logsPath=/tmp/verify-logs"],
            cwd=VSCODE, env=env, stdout=fh, stderr=fh,
            preexec_fn=os.setsid,
        )
    try:
        time.sleep(12)
        alive = p.poll() is None
    finally:
        if p.poll() is None:
            os.killpg(os.getpgid(p.pid), 15)
    assert alive, "ptyHost MORREU (terminal ficaria mudo) — veja " + log
    return "ptyHost vivo após 12 s (o processo que serve o terminal)"


def lvl_terminal_native():
    """node-pty nativo + bash de verdade — prova que existe shell, não só tela."""
    js = """
    const pty = require('node-pty');
    const t = pty.spawn('/bin/bash', ['-lc', 'echo PTY_OK; tty'], {
      name: 'xterm-256color', cols: 80, rows: 24, cwd: process.env.HOME, env: process.env,
    });
    let out = '';
    t.onData(d => out += d);
    setTimeout(() => { process.stdout.write(out); process.exit(out.includes('PTY_OK') ? 0 : 1); }, 2500);
    """
    out = subprocess.run([NODE, "-e", js], cwd=VSCODE, capture_output=True, text=True, timeout=30)
    assert "PTY_OK" in out.stdout, f"node-pty não spawnou bash: {out.stdout[:200]} {out.stderr[:300]}"
    tty = next((l for l in out.stdout.splitlines() if l.startswith("/dev/pts")), "?")
    return f"node-pty spawna bash com tty real ({tty})"


# ---------------------------------------------------------------- nível 5 ----
def find_browser(playwright_api):
    """Descobre um chromium utilizável: env → Playwright → sistema."""
    candidates = [
        os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE"),
        os.environ.get("CHROME_PATH"),
        os.environ.get("CHROMIUM_PATH"),
    ]
    # browsers já instalados pelo Playwright (qualquer revisão)
    root = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", f"{HOME}/.cache/ms-playwright")
    if os.path.isdir(root):
        for d in sorted(os.listdir(root), reverse=True):
            for sub in ("chrome-linux/chrome", "chrome-linux/headless_shell",
                        "chrome-linux64/chrome", "chrome-linux/headless-shell"):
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
                "nenhum chromium encontrado (cdn.playwright.dev bloqueado; rode "
                "`python -m playwright install chromium` ou defina "
                "PLAYWRIGHT_CHROMIUM_EXECUTABLE=/caminho/do/chrome) — nível pulado")
        launch_args = ["--no-sandbox", "--disable-dev-shm-usage"]
        browser = None
        for attempt in ({"args": launch_args},
                        {"executable_path": exe, "args": launch_args},
                        {"executable_path": exe, "headless": False,
                         "args": launch_args + ["--headless=new"]}):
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
        pg.keyboard.press("Control+Backquote")  # abre o terminal
        time.sleep(9)
        pg.mouse.click(700, 700)                # foca o xterm
        time.sleep(1)
        pg.keyboard.type(f"echo OK > {marker}", delay=20)
        pg.keyboard.press("Enter")
        time.sleep(6)
        shot = "/tmp/vscode-verify.png"
        pg.screenshot(path=shot)
        browser.close()

    assert "vs-dark" in " ".join(theme), f"tema não é escuro: {theme} (settings no caminho errado?)"
    assert os.path.exists(marker), (
        "o terminal do editor não escreveu o arquivo — ptyHost morto (versão/pty.node?)")
    return f"browser {os.path.basename(exe)}: tema escuro {theme}, terminal escreveu {marker}, print em {shot}"


check("1. HTTP", lvl_http)
check("2. Assets", lvl_assets, "o build do VS Code pode estar incompleto")
check("3. WebSocket", lvl_websocket)
check("4a. Terminal (ptyHost)", lvl_terminal_ptyhost)
check("4b. Terminal (pty nativo)", lvl_terminal_native)
check("5. Navegador (opcional)", lvl_browser)

ok = all(r["ok"] for r in results)
if JSON_OUT:
    print(json.dumps({"ok": ok, "port": PORT, "results": results}, ensure_ascii=False, indent=2))
else:
    for r in results:
        tag = "PULADO" if r.get("skipped") else ("OK   " if r["ok"] else "FALHA")
        print(f"[{tag}] {r['level']}: {r['detail']}  ({r['ms']} ms)")
    print("\nRESULTADO:", "VS Code funcionando" if ok else "PROBLEMA ENCONTRADO")
sys.exit(0 if ok else 1)
```

## Histórico desta skill

* **v1** — release do GitHub, terminal na 4.104.0, tema escuro, keep-alive.
* **v2 (2026-12-08)** — testada numa Arena onde o CDN do GitHub e o `nodejs.org` estão
  bloqueados: fallback para o tarball do npm, node do sistema, `node-pty`/`spdlog`
  compilados com headers locais, `--trusted-origins` para o proxy, selo `.ready`, verificador
  ampliado (assets, WebSocket, ptyHost, pty nativo) e nível de Playwright com descoberta de
  browser + reexecução em venv.
