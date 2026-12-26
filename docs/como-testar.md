# Como testar

Comandos do zero, no PowerShell, com o resultado esperado de cada um.

## 1. Preparar

Instale o [uv](https://docs.astral.sh/uv/) e, na pasta do projeto, rode:

```powershell
uv sync
```

## 2. Testes automáticos

Não usam a internet.

```powershell
uv run pytest
uv run ruff check .
uv run mypy
```

**Esperado:** todos os testes passam, e o ruff e o mypy não apontam problemas.

## 3. Tool calling manual

```powershell
uv run python exemplos/tool_calling_manual.py --simulado
```

**Esperado:** o modelo simulado pede `consultar_cep`, o código consulta a BrasilAPI de verdade e a resposta final cita "Praça da Sé". Sem `--simulado`, o script usa o Gemini e precisa da chave (passo 6).

## 4. No Claude Code

Abra o Claude Code na pasta do projeto, aprove o servidor `mcp-brasil` e digite `/mcp`.

```powershell
claude
```

**Esperado:** o servidor aparece conectado, com 4 ferramentas. Depois tente:

| Pergunta | Esperado |
| --- | --- |
| Qual é a razão social do CNPJ 00.000.000/0001-91? | Banco do Brasil SA, ativa, Brasília/DF |
| E do CNPJ 00.000.000/0001-92? | Aviso de que os dígitos verificadores não conferem |
| Qual é o endereço do CEP 01001-000? | Praça da Sé, Sé, São Paulo/SP |
| E do CEP 00000-000? | CEP não encontrado, sem falar em falha do sistema |
| Que banco tem o código 001? | Banco do Brasil |
| Qual é o código do Itaú? | 341 |
| Quais são os feriados nacionais de 2026? | A lista inclui 7 de setembro, segunda-feira |

Para usar em outras pastas ou no VS Code, siga a [instalação do README](../README.md#instalação).

## 5. Tempo com e sem cache

```powershell
uv run python -m avaliacao.latencia
```

**Esperado:** em cerca de 30 segundos aparece uma tabela em que o tempo com cache é bem menor. O relatório fica em `avaliacao/resultados`.

## 6. Avaliação com o Gemini

Crie uma chave no [Google AI Studio](https://aistudio.google.com/apikey), copie o arquivo de exemplo e preencha `GEMINI_API_KEY` no `.env`, que não vai para o Git:

```powershell
Copy-Item .env.example .env
```

```powershell
uv run python -m avaliacao.avaliar
```

**Esperado:** um relatório com os acertos por ferramenta, salvo em `avaliacao/resultados`. A meta é 27 de 30. As perguntas vão uma por vez, 10 por minuto, então leva pelo menos 3 minutos.

O limite do nível gratuito varia por conta e aparece no [Google AI Studio](https://aistudio.google.com/rate-limit). O script espera e tenta de novo quando o limite por minuto estoura. Se ele parar antes do fim, por exemplo porque a cota do dia acabou, nenhum relatório é salvo e as respostas obtidas ficam guardadas: rode o mesmo comando depois para continuar. Para ir mais devagar, coloque `GEMINI_POR_MINUTO=5` no `.env`.

Para trocar o modelo, mude `GEMINI_MODEL` no `.env`.

## 7. Pacote

```powershell
uv build
```

**Esperado:** a pasta `dist` recebe um arquivo `.whl` e um `.tar.gz`. Nada é publicado.

## Se algo der errado

- **O servidor não conecta:** rode `uv run python -m mcp_brasil.main`. Ele deve ficar parado, esperando o assistente, sem mostrar erro. Saia com Ctrl+C.
- **Resultado antigo:** apague a pasta `.cache/mcp-brasil`, dentro da sua pasta de usuário.
- **Mais detalhes no log:** defina a variável de ambiente `MCP_BRASIL_LOG_LEVEL=DEBUG`.
