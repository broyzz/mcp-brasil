# mcp-brasil

Ferramentas MCP para consultar dados públicos brasileiros

Em desenvolvimento. O plano está em [docs/spec.md](docs/spec.md).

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
