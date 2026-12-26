# Decisões

O que foi decidido em cada tarefa, o motivo e, quando houve, a alternativa descartada.

## T1: exemplo de tool calling

- **Gemini por REST, com httpx.** O httpx já é dependência e o script mostra o que trafega de verdade. Descartado: instalar o SDK do Google só para isto.
- **Interactions API em modo sem estado (`store: false`).** É a API que a documentação oficial usa hoje para chamada de funções, e assim a conversa não fica guardada no servidor. Descartado: `generateContent`, o formato anterior.
- **Modelo padrão `gemini-helium`, trocável por `GEMINI_MODEL`.** É o modelo dos exemplos oficiais e tem camada gratuita (conferido na página de preços em 26/12/2026).
- **Modo `--simulado`.** Permite ver o ciclo sem chave. Só o modelo é simulado; a BrasilAPI é chamada de verdade. Não prova que a integração com o Gemini funciona.

## T2: validação

- **CNPJ alfanumérico aceito.** A [regra oficial da Receita](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/cnpj/cnpj-alfanumerico.pdf) usa módulo 11 com o código ASCII menos 48; o exemplo dela (`12.ABC.345/01DE-35`) está nos testes. Em 26/12/2026 a BrasilAPI aceitou esse formato: respondeu "não encontrado" (404) para o exemplo, e não "inválido" (400). Não localizamos um CNPJ alfanumérico real para confirmar uma consulta com sucesso.
- **CNPJ com todos os caracteres iguais é recusado.** `00000000000000` passa na conta dos dígitos, mas não é um CNPJ real.
- **Só pontuação e espaços são removidos.** Qualquer outro caractere torna a entrada inválida, em vez de ser ignorado e virar outro número.

## T3: cliente da BrasilAPI

- **Nova tentativa só em erro temporário:** 5xx, 429, demora e queda de conexão. Um 404 ou 400 daria a mesma resposta de novo.
- **O tempo máximo de 10 segundos vale para a chamada inteira.** O `timeout` do httpx conta cada etapa em separado, então uma resposta a conta-gotas poderia passar disso.
- **No máximo uma chamada por segundo.** Os [termos da BrasilAPI](https://github.com/BrasilAPI/BrasilAPI#termos-de-uso) pedem um volume parecido com o de uma pessoa e proíbem varreduras, mas não dão um número. O valor de 1 segundo é escolha nossa. O limite vale por processo.
- **O `Retry-After` é respeitado até 10 segundos**, para o assistente não ficar parado.

## T4: servidor MCP

- **"Não encontrado" é uma resposta normal, com `encontrado: false`.** Só entrada inválida e falha do serviço voltam como erro do MCP. Assim o modelo não confunde um dado inexistente com um sistema fora do ar.
- **Sócios, telefone e endereço da empresa são descartados.** A BrasilAPI devolve nomes de sócios, mas consultar pessoas físicas está fora do escopo.
- **CPF removido da razão social.** A razão social de um MEI pode terminar com o CPF do titular.
- **Configurações com o prefixo `MCP_BRASIL_`, lidas só do ambiente.** O servidor inicia na pasta em que o assistente estiver aberto, e um `.env` de outro projeto não pode interferir. O `.env` fica só para os scripts que usam o Gemini.

## T5: outras ferramentas

- **A lista completa de bancos é baixada e filtrada aqui.** A BrasilAPI só busca por código exato. Com a lista, uma chamada atende a qualquer termo.
- **Código com 3 números, como `001`.** A API devolve `1`, mas o código usado no país tem zeros à esquerda.
- **A busca usa a razão social.** "Nubank" não aparece, porque o registro é "NU PAGAMENTOS". A mensagem avisa disso. Descartado: manter uma lista própria de marcas, que ficaria desatualizada.
- **No máximo 10 bancos por resposta**, com o total informado, para não encher o contexto do modelo.
- **Carnaval e Corpus Christi ficam na lista**, porque a BrasilAPI os marca como nacionais, mas a resposta avisa que costumam ser ponto facultativo.

## T6: cache

- **SQLite em disco, em `~/.cache/mcp-brasil`.** O assistente inicia e encerra o servidor junto com a sessão, então um cache em memória nunca chegaria a 30 dias. O SQLite já vem com o Python e aceita dois assistentes abertos ao mesmo tempo. Descartado: Redis, que exigiria instalar outro serviço.
- **Só os campos devolvidos ao modelo são guardados.** Os nomes de sócios não vão para o disco.
- **"Não encontrado" e falhas não são guardados.** O dado pode passar a existir, e uma falha não pode durar 30 dias.
- **Problema no arquivo de cache não derruba a consulta.** Ele gera um aviso no log e a API é chamada.

## T7: instalação

- **`uv run --directory` em vez de caminho para o Python.** O uv cria o ambiente sozinho na primeira execução, e o comando é o mesmo nos dois programas.
- **Configuração do projeto versionada** (`.mcp.json` e `.vscode/mcp.json`), para quem clonar já ter as ferramentas.
- **Como foi testado em 26/12/2026:** no Claude Code 2.1.358 as 4 ferramentas apareceram e uma pergunta real usou `buscar_banco`. No VS Code 1.120.0, o comando `--add-mcp` gravou a configuração correta em um perfil separado, mas a tela do chat não foi aberta.

## T8: avaliação

- **As descrições avaliadas vêm do próprio servidor MCP.** Se alguém mudar uma descrição, a avaliação mede a versão nova.
- **Só a primeira decisão do modelo é corrigida, e a ferramenta não é executada.** É o que o requisito pede, e evita chamadas à BrasilAPI.
- **Formas diferentes do mesmo valor contam como certas**, como CEP com e sem hífen. A comparação usa a mesma validação do servidor.
- **Chamar a ferramenta sem precisar conta como erro.** Há perguntas de conversa, uma sobre CPF e uma sem o número do CNPJ, em que o certo é perguntar.
- **Falha do Gemini não vira erro do modelo.** O comando termina com erro e só salva o relatório quando todas as perguntas têm resposta. Uma resposta vazia ou interrompida também é falha: antes, ela contaria como acerto nas perguntas que não pedem ferramenta.
- **Uma pergunta por vez, 10 por minuto, ajustável por `GEMINI_POR_MINUTO`.** A documentação não publica o limite gratuito dos modelos de texto, então o valor é escolha nossa. Descartado: enviar 5 ao mesmo tempo, que estoura o limite com facilidade.
- **As respostas ficam guardadas até a avaliação terminar.** A cota diária pode ser menor que 30. O arquivo é local, fica fora do Git e só vale para o mesmo modelo e as mesmas descrições. Respostas erradas também são guardadas, porque repetir até acertar falsearia o resultado.
- **Chave inválida, cota do dia esgotada ou serviço fora do ar param a avaliação na hora.** As perguntas seguintes falhariam pelo mesmo motivo. Os códigos seguem a [documentação de erros](https://aistudio.google.com/docs/api-errors).
- **Gemini por REST, sem SDK**, como na T1. O modelo é trocado por `GEMINI_MODEL`.

## T9: pacote

- **Nome `mcp-brasil-consultas`.** Em 26/12/2026, `mcp-brasil` já pertencia a outro projeto no PyPI, e este nome estava livre. O módulo Python continua `mcp_brasil`: o `uvx` isola cada pacote, mas instalar os dois projetos no mesmo ambiente daria conflito.
- **O pacote fonte leva só a pasta `src`.** O padrão da ferramenta incluiria arquivos locais que não estão no Git.
- **Licença MIT.** É curta, conhecida e permite usar, alterar e distribuir o código, mantendo o aviso de autoria.

## Repositório público

- **Instalação direto do GitHub com `uvx --from git+...`.** Quem visita o repositório testa com um comando, sem clonar e sem depender do PyPI.
- **CI no Linux e no Windows.** O projeto é desenvolvido no Windows, e quem instala pode usar outro sistema.
