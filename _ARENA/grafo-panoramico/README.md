# Grafo Panorâmico — skill portátil

Gera um HTML único offline com a vista panorâmica de **qualquer projeto**
(TypeScript/JavaScript ou Python): grupos, arquivos, quem depende de quem,
onde está o peso e regras declaradas quebradas. Somente leitura sobre o
projeto analisado. Só precisa de Python 3 (biblioteca padrão, sem instalar nada).

## Como dar para uma IA
1. Descompacte o ZIP.
2. Diga à IA: "Leia grafo-panoramico/SKILL.md e siga as instruções para
   gerar o grafo panorâmico do projeto em <pasta>."
3. Ela roda o coletor e entrega `mapa.html` + `grafo.json`.

## Como rodar na mão
```bash
python3 grafo-panoramico/coletor.py <pasta-do-projeto> --saida mapa.html --json grafo.json --titulo "Meu Projeto"
```
Sem arquivo de regras, agrupa por pasta. Com `--regras regras.json`, usa o
vocabulário, os grupos e as regras do seu projeto (exemplo em `exemplo/`).

## Arquivos
- `SKILL.md` — instruções completas para a IA
- `coletor.py` — coletor mecânico de imports (evidência arquivo:linha)
- `template.html` — modelo do HTML gerado (offline, sem dependências)
- `exemplo/regras-exemplo.json` — regras de exemplo para adaptar
