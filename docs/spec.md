# Spec: MCP Brasil

Situação: aprovada para desenvolvimento. Os números são metas, não resultados.

## Problema
Assistentes de IA não têm acesso confiável a dados brasileiros atualizados, e cada equipe refaz as mesmas integrações.

## Objetivo
Oferecer ferramentas testadas para qualquer assistente compatível com MCP consultar CNPJ, CEP, bancos e feriados.

## Fora do escopo
- Dados que exigem senha ou pagamento
- Consulta de CPF ou de pessoas físicas
- Gravar ou alterar dados em outros sistemas
- Servidor remoto com login: a primeira versão roda no computador do usuário

## Requisitos
- **R1. CNPJ:** devolver razão social, situação, atividade principal, cidade e estado.
- **R2. CEP:** devolver rua, bairro, cidade e estado.
- **R3. Banco:** buscar por código ou por parte do nome.
- **R4. Feriados:** listar os feriados nacionais de um ano.
- **R5. Validação:** recusar entradas inválidas antes de chamar a API.
- **R6. Cache:** reaproveitar resultados, com validade diferente para cada tipo.
- **R7. Falhas:** tentar de novo em erros temporários e explicar o problema de forma que o modelo entenda.
- **R8. Instalação:** funcionar no Claude Code e no VS Code, com instruções.
- **R9. Avaliação:** medir se o modelo escolhe a ferramenta e os argumentos certos.

## Interface
Servidor MCP por entrada e saída padrão (stdio), sem porta.
- `consultar_cnpj(cnpj)`
- `consultar_cep(cep)`
- `buscar_banco(termo)`
- `listar_feriados(ano)`

Fonte dos dados: BrasilAPI. O projeto Central de Atendimento poderá usar estas ferramentas, então não mude os nomes sem avisar.

## Critérios de aceite
- **R1:** dado um CNPJ com ou sem pontuação, então o resultado é o mesmo.
- **R2:** dado um CEP inexistente, então a mensagem diz que ele não foi encontrado, sem parecer falha do sistema.
- **R3:** dado o termo "001", então o Banco do Brasil aparece.
- **R4:** dado o ano de 2026, então 7 de setembro está na lista.
- **R5:** dado um CNPJ com dígito verificador errado, então nenhuma chamada externa é feita.
- **R6:** dadas duas consultas iguais em sequência, então só a primeira chama a API.
- **R7:** dado um erro 500 seguido de sucesso, então o usuário recebe o resultado.
- **R7:** dado um erro 404, então não há nova tentativa.
- **R8:** dadas as instruções do README, então as 4 ferramentas aparecem no Claude Code.
- **R9:** dadas as perguntas de avaliação, então o relatório mostra os acertos por ferramenta.

## Erros e limites
- Tempo máximo de 10 segundos por chamada e até 3 tentativas.
- Respeitar as regras de uso da BrasilAPI e limitar a frequência.
- Mensagens de log vão para a saída de erro, porque a saída padrão pertence ao MCP.
- Aceitar o CNPJ alfanumérico: conferir a regra oficial da Receita e se a API já o aceita.
- Os testes automáticos não dependem da internet.

## Métricas
- 30 perguntas em português, incluindo algumas que não precisam de ferramenta.
- Ferramenta e argumentos certos: meta de 27 em 30.
- Tempo com e sem cache.

## Tarefas
- [x] **T1.** Exemplo de tool calling manual em um script, só para aprender.
- [x] **T2.** Validação de CNPJ e CEP, com testes.
- [x] **T3.** Cliente da BrasilAPI, com tempo máximo e novas tentativas.
- [x] **T4.** Servidor MCP com uma ferramenta.
- [x] **T5.** As outras três ferramentas.
- [x] **T6.** Cache.
- [x] **T7.** Instalação no Claude Code e no VS Code.
- [ ] **T8.** Avaliação e README.
- [x] **T9.** Pacote pronto para o PyPI (sem publicar).

## Decisões tomadas
- O cache vale 1 dia para CNPJ e 30 dias para os outros.
- Pesquisar servidores parecidos e explicar o diferencial no README, sem exagerar.
- O nome `mcp-brasil` já está ocupado no PyPI (conferido em 26/12/2026). O pacote se chama `mcp-brasil-consultas`, fica pronto, mas não é publicado. O servidor e as ferramentas mantêm os nomes.
- A avaliação usa o Gemini, trocável por configuração.
- O repositório será público, com licença MIT, e deve poder ser instalado direto do GitHub. Motivo: o projeto faz parte do portfólio do autor.
