---
name: grafo-panoramico
description: Gera uma vista panorâmica em grafo de qualquer projeto (HTML único offline, zoom grupos -> arquivos, vista cidade por peso, regras declaradas do projeto pintadas quando quebradas), a partir de leitura mecânica dos imports com evidência arquivo:linha. Agnóstica: núcleo não conhece o projeto; vocabulário, grupos e regras vêm de um arquivo de regras opcional. Somente leitura sobre o projeto analisado.
---

# Grafo Panorâmico

Transforma um projeto qualquer numa vista de cima navegável: de longe os
grupos e os fios entre eles; perto, os arquivos, quem depende de quem, onde
está o peso e onde uma regra declarada foi quebrada.

## Princípios

1. **Estrutura mecânica, nunca imaginada.** Nós e fios vêm de leitura dos
   imports/exports reais, cada fio com evidência `arquivo:linha`. A IA só
   explica; se errar a explicação, o grafo continua certo.
2. **Agnóstico no núcleo, do projeto nas regras.** O coletor não sabe o que
   é bairro, casa ou síndico. Vocabulário, agrupamentos, áreas proibidas e
   tetos moram num `regras.json` opcional, fora do código analisado.
   Sem regras, agrupa por pasta e funciona igual.
3. **Somente leitura.** Nada é alterado, instalado ou executado dentro do
   projeto analisado. Saída: um HTML offline + o JSON do grafo (versionável,
   comparável entre versões).
4. **Zoom por nível, não espaguete.** Grupos primeiro; arquivos do grupo (com
   vizinhos) ou projeto inteiro sob demanda; testes fora por padrão, com
   interruptor para mostrar.

## Uso

```bash
python3 coletor.py <pasta-do-projeto> \
  [--regras regras.json] [--saida mapa.html] [--json grafo.json] \
  [--titulo "Nome do projeto"] [--incluir-testes]
```

Só biblioteca padrão do Python 3. Adaptadores atuais: TypeScript/JavaScript
(`import`/`export ... from`/dinâmico/`require`) e Python (`import`/`from`).
Pastas ignoradas: `node_modules`, `.git`, `dist`, `build`, `coverage`,
`arquivo_morto` e afins.

## Arquivo de regras (opcional)

```json
{
  "titulo": "Nome",
  "subtitulo": "frase de contexto",
  "vocabulario": {"grupo": "Bairro/Casa", "arquivo": "Módulo"},
  "grupos": [
    {"id": "casa-x", "nome": "Casa X", "cor": "#65dbc9",
     "pai": "Bairro 1", "andar": 1, "andar_nome": "Tela",
     "padroes": ["src/casas/x/", "src/services/x/"]}
  ],
  "proibidas": [
    {"nome": "Bairro 1 não importa a inteligência",
     "de": "src/bairro1/", "para": "src/bairros/2-inteligencia/"}
  ],
  "tetos": [
    {"nome": "Síndico não passa de 940 linhas",
     "padrao": "src/App.tsx", "max_linhas": 940}
  ],
  "descricao_regras": ["texto humano das regras, mostrado no painel"]
}
```

Grupo casa pelo padrão mais longo que prefixa o caminho do arquivo.
Violação de regra proibida ou teto aparece no painel e no JSON.

## O que o HTML mostra

- **Caixas (condomínio)**: caixas dentro de caixas — bairro (`pai` no arquivo
  de regras) contém casas, casa contém os arquivos como pontinhos; tamanho
  proporcional às linhas. Vista principal de lugar/agrupamento.
- **Matriz**: linha usa coluna, número = nº de ligações entre grupos; clicar
  numa célula lista as ligações com evidência. Sem espaguete.
- **Andares**: camadas horizontais empilhadas (`andar`/`andar_nome` nas
  regras), casas como caixas no andar, fios só das ligações fortes.
- **Hierarquia (camadas)**: grupos em colunas por profundidade de
  dependência; duplo clique abre os arquivos do grupo em camadas.
- **Arquivos em camadas**: todos os arquivos em colunas por nível.
- **Arquivos**: projeto inteiro (sem testes, salvo interruptor), cor por
  grupo, tamanho por linhas + ligações, seta na direção da dependência,
  contorno vermelho em quem está em ciclo, busca por arquivo/export,
  filtro “só vizinhos do selecionado”.
- **Cidade**: retângulos por grupo, área proporcional às linhas — onde o
  peso mora.
- **Painel**: centros de gravidade (fan-in + fan-out), regras declaradas,
  violações com evidência, ciclos, e por arquivo: exports, pacotes externos,
  quem depende dele e de quem ele depende, sempre com `arquivo:linha`.

## Limites honestos

- Mostra estrutura (imports), não comportamento em execução: chamadas
  dinâmicas, rotas HTTP e fluxo de dados não entram nesta versão.
- Import por apelido de caminho (`@/…`, paths do tsconfig) pode não resolver
  e fica fora do grafo; import relativo resolve.
- Explicação em linguagem simples de cada nó é trabalho de quem apresenta o
  mapa, não do coletor.

## Validação antes de entregar

1. Conferir contagens impressas pelo coletor (arquivos, grupos, ligações,
   ciclos, violações) contra o projeto.
2. HTML sem placeholder (`__DADOS_JSON__`, `__TITULO__`), tamanho > 30 KB.
3. Sintaxe do JS embutido conferida (ex.: extrair o `<script>` e
   `node --check`), e checklist manual de cliques para o dono quando não
   houver navegador automatizado — nunca fingir validação visual.
