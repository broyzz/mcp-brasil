# mcp-brasil

Ferramentas MCP para consultar dados públicos brasileiros

Em desenvolvimento. O plano está em [docs/spec.md](docs/spec.md).

## Instalação

Você precisa do [uv](https://docs.astral.sh/uv/). Nos comandos, troque `C:/caminho/mcp-brasil` pela pasta em que clonou o projeto.

### Claude Code

Para usar em qualquer pasta:

```powershell
claude mcp add --scope user mcp-brasil -- uv run --directory C:/caminho/mcp-brasil python -m mcp_brasil.main
```

Confira com `claude mcp list` ou digite `/mcp` dentro do Claude Code: devem aparecer 4 ferramentas.

Dentro da pasta deste projeto não é preciso instalar: o arquivo [.mcp.json](.mcp.json) já faz isso. O Claude Code pede sua aprovação na primeira vez.

### VS Code

Para usar em qualquer pasta:

```powershell
code --add-mcp '{"name":"mcp-brasil","command":"uv","args":["run","--directory","C:/caminho/mcp-brasil","python","-m","mcp_brasil.main"]}'
```

Depois abra o chat no modo agente e confira as 4 ferramentas no seletor de ferramentas. Dentro da pasta deste projeto, o arquivo [.vscode/mcp.json](.vscode/mcp.json) já configura o servidor.

## Como rodar

```powershell
uv sync
Copy-Item .env.example .env
uv run python -m mcp_brasil.main
```

## Qualidade

```powershell
uv run pytest
uv run ruff check .
uv run mypy
```
