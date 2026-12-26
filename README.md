# MCP Brasil

[![CI](https://github.com/broyzz/mcp-brasil/actions/workflows/ci.yml/badge.svg)](https://github.com/broyzz/mcp-brasil/actions/workflows/ci.yml)
[![Python 3.13+](https://img.shields.io/badge/python-3.13+-blue.svg)](pyproject.toml)
[![Licença MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-green.svg)](LICENSE)

Servidor [MCP](https://modelcontextprotocol.io/) em Python que permite a assistentes de IA, como Claude Code e VS Code, consultar CNPJ, CEP, bancos e feriados nacionais.

> **In English:** an MCP server that gives AI assistants reliable access to Brazilian public data (companies, postal codes, banks and holidays), with input validation, retries, rate limiting, on-disk caching and personal data filtering. Typed Python, with tests that run offline.

## Exemplo

Você pergunta ao assistente: *"Qual é a razão social do CNPJ 00.000.000/0001-91?"*. Ele chama `consultar_cnpj` e recebe:

```json
{
  "encontrado": true,
  "mensagem": "Empresa encontrada.",
  "dados": {
    "cnpj": "00.000.000/0001-91",
    "razao_social": "BANCO DO BRASIL SA",
    "situacao": "ATIVA",
    "atividade_principal": "Bancos múltiplos, com carteira comercial",
    "cidade": "BRASILIA",
    "estado": "DF"
  }
}
```

Se o número tiver um erro de digitação, como `00.000.000/0001-92`, o servidor percebe pelo dígito verificador e avisa, sem chamar a API.

## Comece em um minuto

Com o [uv](https://docs.astral.sh/uv/) e o Claude Code instalados, rode:

```shell
claude mcp add --scope user mcp-brasil -- uvx --from git+https://github.com/broyzz/mcp-brasil mcp-brasil-consultas
```

Abra o Claude Code e pergunte: *"Qual é o endereço do CEP 01001-000?"*. Não precisa de chave de API. Para o VS Code, veja [Instalação](#instalação).

## Problema

Assistentes de IA não têm acesso confiável a dados brasileiros atualizados. Sem uma ferramenta, o modelo pode inventar um endereço ou uma razão social. Este projeto liga o assistente à [BrasilAPI](https://brasilapi.com.br/), que é pública e gratuita, e cuida do que costuma dar errado: entrada inválida, serviço fora do ar, repetição de consultas e exposição de dados pessoais.

## Ferramentas

| Ferramenta | O que devolve |
| --- | --- |
| `consultar_cnpj(cnpj)` | Razão social, situação, atividade principal, cidade e estado |
| `consultar_cep(cep)` | Rua, bairro, cidade e estado |
| `buscar_banco(termo)` | Código e nome, buscando por código ou parte do nome |
| `listar_feriados(ano)` | Feriados nacionais do ano, com dia da semana |

O CNPJ alfanumérico, emitido desde 2026, é aceito.

## Instalação

Você precisa do [uv](https://docs.astral.sh/uv/) e do Git. O uv baixa o Python 3.13 se for preciso. Não é preciso clonar o projeto.

### Claude Code

Use o comando de [Comece em um minuto](#comece-em-um-minuto). Confira com `claude mcp list` ou digite `/mcp` dentro do Claude Code: devem aparecer 4 ferramentas.

### VS Code

```shell
code --add-mcp '{"name":"mcp-brasil","command":"uvx","args":["--from","git+https://github.com/broyzz/mcp-brasil","mcp-brasil-consultas"]}'
```

Depois abra o chat no modo agente e confira as 4 ferramentas no seletor de ferramentas.

### A partir do código

```shell
git clone https://github.com/broyzz/mcp-brasil.git
cd mcp-brasil
uv sync
```

Dentro da pasta do projeto, o Claude Code e o VS Code já encontram o servidor pelos arquivos [.mcp.json](.mcp.json) e [.vscode/mcp.json](.vscode/mcp.json). O Claude Code pede sua aprovação na primeira vez.

O pacote se chama `mcp-brasil-consultas`, porque `mcp-brasil` já é o nome de outro projeto no PyPI. Ele ainda não foi publicado lá.

### Configuração opcional

| Variável de ambiente | Padrão | Para que serve |
| --- | --- | --- |
| `MCP_BRASIL_LOG_LEVEL` | `INFO` | Detalhe do log, enviado à saída de erro |
| `MCP_BRASIL_CACHE_DIR` | `~/.cache/mcp-brasil` | Pasta do cache |

## Arquitetura

```mermaid
flowchart LR
    A[Assistente de IA] -- stdio --> B[servidor.py<br>ferramentas MCP]
    B --> C[consultas.py<br>regras]
    C --> D[validacao.py<br>recusa entrada errada]
    C --> E[(cache.py<br>SQLite)]
    C --> F[cliente.py<br>tempo máximo e novas tentativas]
    F -- HTTPS --> G[BrasilAPI]
```

1. O modelo lê a descrição das ferramentas e pede uma delas. Quem executa é o servidor.
2. A entrada é validada. Se estiver errada, nada sai do computador.
3. O cache é consultado: 1 dia para CNPJ e 30 dias para o resto.
4. Sem cache, a BrasilAPI é chamada: até 10 segundos por chamada, 3 tentativas e uma chamada por segundo.
5. A resposta volta só com os campos necessários.

## Decisões

As principais, com o motivo. A lista completa está em [docs/decisoes.md](docs/decisoes.md).

- **"Não encontrado" não é erro.** O modelo recebe `encontrado: false` e não confunde um CEP inexistente com um serviço fora do ar.
- **Sócios e CPF não são repassados.** A BrasilAPI devolve nomes de sócios, e a razão social de um MEI pode conter o CPF. O servidor descarta os dois.
- **Cache em disco.** O servidor nasce e morre com a sessão do assistente, então um cache em memória não duraria 30 dias.
- **Erros escritos para o modelo.** Cada mensagem diz o que houve e o que fazer, como conferir o número com o usuário ou tentar mais tarde.

## Resultados

### Tempo com e sem cache

Medido em 26/12/2026 na BrasilAPI real, com 5 consultas por ferramenta. É uma amostra pequena, feita em um só computador. [Relatório](avaliacao/resultados/2026-12-26-latencia.md).

| Ferramenta | Sem cache (mediana) | Com cache (mediana) |
| --- | --- | --- |
| `consultar_cnpj` | 30,5 ms | 1,5 ms |
| `consultar_cep` | 27,5 ms | 1,4 ms |
| `buscar_banco` | 47,5 ms | 1,2 ms |
| `listar_feriados` | 28,1 ms | 1,6 ms |

### Escolha da ferramenta pelo modelo

**Ainda não executada com um modelo real**, por isso não há números aqui. O avaliador está pronto e testado com respostas simuladas. São [30 perguntas](avaliacao/perguntas.json), 7 delas sem necessidade de ferramenta, e a meta é acertar 27. As perguntas estão sem revisão humana.

## Limitações

- Os dados são os da BrasilAPI e podem estar desatualizados ou errados.
- Para CEP, a BrasilAPI responde 404 tanto quando o número não existe quanto quando os serviços que ela consulta falham. Nos dois casos o servidor diz "não encontrado".
- A busca de bancos usa a razão social. "Nubank" não aparece; "Nu Pagamentos" ou o código 260, sim.
- Carnaval e Corpus Christi vêm na lista de feriados, mas costumam ser ponto facultativo. Feriados estaduais e municipais não vêm.
- O CNPJ alfanumérico foi testado com o exemplo oficial da Receita. Nenhum CNPJ real nesse formato foi consultado com sucesso.
- O cache guarda no seu computador, sem criptografia, os CNPJs e CEPs consultados. Para limpar, apague a pasta do cache.
- No VS Code, a configuração foi conferida, mas o uso pela tela do chat não.

## Projetos parecidos

Existem vários servidores MCP para dados brasileiros, e alguns fazem bem mais do que este:

- [mcp-brasil](https://pypi.org/project/mcp-brasil/), no PyPI: dezenas de fontes do governo e centenas de ferramentas. Não tem relação com este projeto, apesar do nome.
- [monkaS013/brasilapi-mcp](https://github.com/monkaS013/brasilapi-mcp): também usa a BrasilAPI e inclui FIPE e DDD.
- [CleitonMarques-oss/mcp-cnpj-server](https://github.com/CleitonMarques-oss/mcp-cnpj-server): só CNPJ, incluindo o alfanumérico.

Este é um projeto de estudo, pequeno de propósito: quatro ferramentas, código curto, falhas tratadas e uma avaliação que qualquer pessoa pode repetir. Se você precisa de mais fontes de dados, use um dos outros.

## Quando não usar MCP

Se só um programa seu vai chamar a função, o tool calling direto é mais simples, como em [exemplos/tool_calling_manual.py](exemplos/tool_calling_manual.py). O MCP compensa quando vários assistentes precisam das mesmas ferramentas.

## Conceitos e onde aparecem

| Conceito | Arquivo |
| --- | --- |
| Tool calling manual | [exemplos/tool_calling_manual.py](exemplos/tool_calling_manual.py) |
| Servidor MCP e descrição de ferramentas | [src/mcp_brasil/servidor.py](src/mcp_brasil/servidor.py) |
| Transporte por stdio e log na saída de erro | [src/mcp_brasil/main.py](src/mcp_brasil/main.py) |
| Saída estruturada com Pydantic | [src/mcp_brasil/modelos.py](src/mcp_brasil/modelos.py) |
| Validação e dígito verificador | [src/mcp_brasil/validacao.py](src/mcp_brasil/validacao.py) |
| Tempo máximo, novas tentativas e limite de frequência | [src/mcp_brasil/cliente.py](src/mcp_brasil/cliente.py) |
| Cache com validade | [src/mcp_brasil/cache.py](src/mcp_brasil/cache.py) |
| Proteção de dados pessoais | [src/mcp_brasil/consultas.py](src/mcp_brasil/consultas.py) |
| Erros que o modelo entende | [src/mcp_brasil/erros.py](src/mcp_brasil/erros.py) |
| Teste sem internet, pelo protocolo MCP | [tests/test_servidor.py](tests/test_servidor.py) |
| Avaliação da escolha de ferramentas | [avaliacao/avaliar.py](avaliacao/avaliar.py) |
| Medição de tempo | [avaliacao/latencia.py](avaliacao/latencia.py) |

## Desenvolvimento

O passo a passo para testar está em [docs/como-testar.md](docs/como-testar.md), e a conferência de cada requisito em [docs/criterios-de-aceite.md](docs/criterios-de-aceite.md).

```powershell
uv sync
uv run pytest
uv run ruff check .
uv run mypy
```

Os testes não usam a internet, e o CI roda no Linux e no Windows. Sugestões e correções são bem-vindas por issue ou pull request.

## Licença

[MIT](LICENSE). Os dados vêm da [BrasilAPI](https://github.com/BrasilAPI/BrasilAPI), que tem seus próprios termos de uso. Este projeto não tem vínculo com ela.
