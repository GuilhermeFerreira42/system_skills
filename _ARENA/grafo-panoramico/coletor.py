#!/usr/bin/env python3
"""Grafo Panorâmico — coletor agnóstico (somente leitura, só biblioteca padrão).

Lê um projeto qualquer, monta o grafo de arquivos/imports com evidência
arquivo:linha e gera um HTML único offline com zoom por nível
(grupos -> arquivos), vista cidade (peso) e regras declaradas do projeto.

Uso:
  python3 coletor.py <pasta-do-projeto> [--regras regras.json] [--saida mapa.html]
                     [--json grafo.json] [--titulo "Nome"] [--incluir-testes]

Adaptadores: TypeScript/JavaScript (import/export/dynamic) e Python
(import/from). A estrutura vem de leitura mecânica do código — nunca de IA.
"""
import argparse, json, re, sys
from collections import defaultdict
from pathlib import Path

EXTS = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py"}
IGNORAR_DIRS = {"node_modules", ".git", "dist", "build", ".next", "__pycache__",
                "coverage", "test-results", ".cache", "arquivo_morto"}
TESTE_RE = re.compile(r"(__tests__|\.test\.|\.spec\.|(^|/)e2e/|(^|/)tests?/)")
IMP_TS = re.compile(r"""(?:from|import|require\()\s*\(?\s*['"]([^'"]+)['"]""")
IMP_PY = re.compile(r"^\s*(?:from\s+([\w\.]+)\s+import|import\s+([\w\.]+))", re.M)
EXPORT_TS = re.compile(r"export\s+(?:default\s+)?(?:const|function|class|interface|type|enum|abstract\s+class)\s+([A-Za-z_$][\w$]*)")
EXPORT_LIST = re.compile(r"export\s+(?:type\s+)?\{([^}]+)\}")
DEF_PY = re.compile(r"^(?:def|class)\s+([A-Za-z_]\w*)", re.M)
CORES = ["#65dbc9", "#f2c14e", "#7ab8f5", "#c792ea", "#9ccc65", "#ff8a80",
         "#4dd0e1", "#ffb74d", "#a1887f", "#90a4ae", "#f06292", "#aed581",
         "#7986cb", "#4db6ac", "#dce775", "#ba68c8", "#64b5f6", "#e57373"]


def eh_teste(rel):
    return bool(TESTE_RE.search(rel))


def grupo_padrao(rel):
    partes = rel.split("/")
    if "src" in partes:
        i = partes.index("src")
        return "/".join(partes[: i + 2]) if len(partes) > i + 1 else rel
    return "/".join(partes[:2]) if len(partes) > 1 else "(raiz)"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("projeto")
    ap.add_argument("--regras")
    ap.add_argument("--saida", default="grafo-panoramico.html")
    ap.add_argument("--json", default="grafo.json")
    ap.add_argument("--titulo")
    ap.add_argument("--incluir-testes", action="store_true",
                    help="inclui testes no grafo principal (padrão: fora, mas contados)")
    args = ap.parse_args()

    raiz = Path(args.projeto).resolve()
    if not raiz.is_dir():
        sys.exit(f"pasta não encontrada: {raiz}")
    regras = json.loads(Path(args.regras).read_text()) if args.regras else {}
    grupos_cfg = regras.get("grupos", [])

    def grupo_de(rel):
        melhor, tam = None, -1
        for g in grupos_cfg:
            for p in g.get("padroes", []):
                if (rel == p or rel.startswith(p)) and len(p) > tam:
                    melhor, tam = g, len(p)
        if melhor:
            return melhor["id"], melhor["nome"], melhor.get("cor"), melhor.get("pai"), melhor.get("andar"), melhor.get("andar_nome")
        nome = grupo_padrao(rel)
        return "g-" + re.sub(r"[^a-z0-9]+", "-", nome.lower()).strip("-"), nome, None, None, None, None

    arquivos = []
    for f in sorted(raiz.rglob("*")):
        if not f.is_file() or f.suffix not in EXTS:
            continue
        rel = str(f.relative_to(raiz))
        if any(p in IGNORAR_DIRS for p in rel.split("/")):
            continue
        arquivos.append((f, rel))

    por_caminho = {rel: rel for _, rel in arquivos}
    sem_ext = {}
    for _, rel in arquivos:
        sem_ext[re.sub(r"\.(ts|tsx|js|jsx|mjs|cjs|py)$", "", rel)] = rel
        if rel.endswith("/index.ts") or rel.endswith("/index.tsx") or rel.endswith("/__init__.py"):
            sem_ext[rel.rsplit("/", 1)[0]] = rel

    nos, arestas, externos = {}, [], defaultdict(set)
    for f, rel in arquivos:
        texto = f.read_text(errors="ignore")
        linhas = texto.splitlines()
        gid, gnome, gcor, gpai, gandar, gandar_nome = grupo_de(rel)
        exports = EXPORT_TS.findall(texto)
        for grupo in EXPORT_LIST.findall(texto):
            for item in grupo.split(","):
                item = item.strip().removeprefix("type ").strip()
                if item:
                    exports.append(item.split(" as ")[-1].strip())
        if f.suffix == ".py":
            exports += DEF_PY.findall(texto)
        nos[rel] = {
            "id": rel, "nome": f.name, "grupo": gid, "grupo_nome": gnome,
            "linhas": len(linhas), "teste": eh_teste(rel),
            "exports": sorted(set(exports))[:30],
            "fan_in": 0, "fan_out": 0, "externos": [],
        }
        if gcor:
            nos[rel]["grupo_cor"] = gcor
        if gpai:
            nos[rel]["grupo_pai"] = gpai
        if gandar is not None:
            nos[rel]["grupo_andar"] = gandar
            nos[rel]["grupo_andar_nome"] = gandar_nome

        for i, linha in enumerate(linhas, 1):
            alvos = []
            if f.suffix == ".py":
                m = IMP_PY.match(linha)
                if m:
                    mod = (m.group(1) or m.group(2)).replace(".", "/")
                    alvos = [mod, mod + "/__init__"]
                    base = str(Path(rel).parent)
                    alvos += [f"{base}/{mod}"]
            else:
                m = IMP_TS.search(linha)
                if m:
                    spec = m.group(1)
                    if spec.startswith("."):
                        alvo = str((Path(rel).parent / spec))
                        # normaliza ../
                        partes = []
                        for p in alvo.split("/"):
                            if p == "..":
                                if partes:
                                    partes.pop()
                            elif p not in (".", ""):
                                partes.append(p)
                        alvos = ["/".join(partes)]
                    else:
                        externos[rel].add(spec.split("/")[0] if not spec.startswith("@")
                                          else "/".join(spec.split("/")[:2]))
            for alvo in alvos:
                destino = por_caminho.get(alvo) or sem_ext.get(alvo) or \
                    sem_ext.get(alvo + "/index") or sem_ext.get(alvo + "/__init__")
                if destino and destino != rel:
                    arestas.append({"origem": rel, "destino": destino,
                                    "evidencia": f"{rel}:{i} — {linha.strip()[:100]}"})
                    break

    # dedup arestas mantendo primeira evidência
    vistas, arestas_unicas = set(), []
    for a in arestas:
        chave = (a["origem"], a["destino"])
        if chave not in vistas:
            vistas.add(chave)
            arestas_unicas.append(a)
    arestas = arestas_unicas
    for a in arestas:
        nos[a["origem"]]["fan_out"] += 1
        nos[a["destino"]]["fan_in"] += 1
    for rel, ext in externos.items():
        nos[rel]["externos"] = sorted(ext)

    # ciclos (SCC de Tarjan, iterativo)
    adj = defaultdict(list)
    for a in arestas:
        adj[a["origem"]].append(a["destino"])
    indice, pilha, na_pilha, sccs, contador = {}, [], set(), [], [0]
    sys.setrecursionlimit(100000)

    def tarjan(v):
        indice[v] = contador[0]; low = contador[0]; contador[0] += 1
        pilha.append(v); na_pilha.add(v)
        for w in adj[v]:
            if w not in indice:
                low = min(low, tarjan(w))
            elif w in na_pilha:
                low = min(low, indice[w])
        if low == indice[v]:
            comp = []
            while True:
                w = pilha.pop(); na_pilha.discard(w); comp.append(w)
                if w == v:
                    break
            if len(comp) > 1:
                sccs.append(sorted(comp))
        return low

    for v in list(nos):
        if v not in indice:
            tarjan(v)
    em_ciclo = {n for comp in sccs for n in comp}
    for rel in em_ciclo:
        nos[rel]["ciclo"] = True

    # regras declaradas do projeto
    violacoes = []
    for regra in regras.get("proibidas", []):
        for a in arestas:
            if a["origem"].startswith(regra["de"]) and a["destino"].startswith(regra["para"]):
                violacoes.append({"regra": regra["nome"], "origem": a["origem"],
                                  "destino": a["destino"], "evidencia": a["evidencia"]})
    for teto in regras.get("tetos", []):
        for rel, no in nos.items():
            if rel.startswith(teto["padrao"]) and no["linhas"] > teto["max_linhas"]:
                violacoes.append({"regra": teto["nome"], "origem": rel, "destino": "",
                                  "evidencia": f"{rel} tem {no['linhas']} linhas (teto {teto['max_linhas']})"})

    # grupos agregados
    grupos = {}
    for no in nos.values():
        g = grupos.setdefault(no["grupo"], {"id": no["grupo"], "nome": no["grupo_nome"],
                                            "cor": no.get("grupo_cor"), "pai": no.get("grupo_pai"), "andar": no.get("grupo_andar"), "andar_nome": no.get("grupo_andar_nome"), "arquivos": 0,
                                            "linhas": 0, "fan_in": 0, "fan_out": 0, "testes": 0})
        g["arquivos"] += 1; g["linhas"] += no["linhas"]; g["testes"] += 1 if no["teste"] else 0
    arestas_grupo = defaultdict(int)
    for a in arestas:
        go, gd = nos[a["origem"]]["grupo"], nos[a["destino"]]["grupo"]
        if go != gd:
            arestas_grupo[(go, gd)] += 1
            grupos[go]["fan_out"] += 1; grupos[gd]["fan_in"] += 1
    for i, g in enumerate(sorted(grupos.values(), key=lambda x: -x["linhas"])):
        g["cor"] = g["cor"] or CORES[i % len(CORES)]

    dados = {
        "_meta": {
            "titulo": args.titulo or regras.get("titulo") or raiz.name,
            "subtitulo": regras.get("subtitulo", "Grafo panorâmico — estrutura lida mecanicamente do código, com evidência"),
            "vocabulario": regras.get("vocabulario", {"grupo": "Grupo", "arquivo": "Arquivo"}),
            "total_arquivos": len(nos), "total_testes": sum(1 for n in nos.values() if n["teste"]),
            "total_arestas": len(arestas), "ciclos": len(sccs),
            "incluir_testes": args.incluir_testes,
        },
        "grupos": sorted(grupos.values(), key=lambda x: -x["linhas"]),
        "nos": sorted(nos.values(), key=lambda n: -n["linhas"]),
        "arestas": arestas,
        "arestas_grupo": [{"origem": o, "destino": d, "peso": p}
                          for (o, d), p in sorted(arestas_grupo.items(), key=lambda x: -x[1])],
        "ciclos": sccs,
        "violacoes": violacoes,
        "regras": regras.get("descricao_regras", []),
    }

    Path(args.json).write_text(json.dumps(dados, ensure_ascii=False, indent=1))
    template = (Path(__file__).parent / "template.html").read_text()
    html = template.replace("__TITULO__", dados["_meta"]["titulo"]) \
                   .replace("__DADOS_JSON__", json.dumps(dados, ensure_ascii=False))
    Path(args.saida).write_text(html)
    print(f"arquivos={len(nos)} (testes={dados['_meta']['total_testes']}) grupos={len(grupos)} "
          f"arestas={len(arestas)} ciclos={len(sccs)} violacoes={len(violacoes)}")
    print(f"HTML: {args.saida} ({len(html.encode())//1024} KB) · JSON: {args.json}")
    hubs = sorted(nos.values(), key=lambda n: -(n["fan_in"] + n["fan_out"]))[:8]
    print("centros de gravidade (fan-in+fan-out):")
    for h in hubs:
        print(f"  {h['fan_in']+h['fan_out']:3d}  {h['id']}  ({h['linhas']} linhas)")


if __name__ == "__main__":
    main()
