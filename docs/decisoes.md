# Decisões

Registre aqui: o que foi decidido, o motivo e a alternativa descartada.

## T1: exemplo de tool calling

- **Gemini por REST, com httpx.** O httpx já é dependência e o script mostra o que trafega de verdade. Descartado: instalar o SDK do Google só para isto.
- **Interactions API em modo sem estado (`store: false`).** É a API que a documentação oficial usa hoje para chamada de funções, e assim a conversa não fica guardada no servidor. Descartado: `generateContent`, o formato anterior.
- **Modelo padrão `gemini-helium`, trocável por `GEMINI_MODEL`.** É o modelo dos exemplos oficiais e tem camada gratuita (conferido na página de preços em 26/12/2026).
- **Modo `--simulado`.** Permite ver o ciclo sem chave. Só o modelo é simulado; a BrasilAPI é chamada de verdade. Não prova que a integração com o Gemini funciona.

## T2: validação

- **CNPJ alfanumérico aceito.** A [regra oficial da Receita](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/cnpj/cnpj-alfanumerico.pdf) usa módulo 11 com o código ASCII menos 48; o exemplo dela (`12.ABC.345/01DE-35`) está nos testes. Em 26/12/2026 a BrasilAPI aceitou esse formato: respondeu "não encontrado" (404) para o exemplo, e não "inválido" (400). Não localizamos um CNPJ alfanumérico real para confirmar uma consulta com sucesso.
- **CNPJ com todos os caracteres iguais é recusado.** `00000000000000` passa na conta dos dígitos, mas não é um CNPJ real.
- **Só pontuação e espaços são removidos.** Qualquer outro caractere torna a entrada inválida, em vez de ser ignorado e virar outro número.
