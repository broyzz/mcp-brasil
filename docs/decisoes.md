# Decisões

Registre aqui: o que foi decidido, o motivo e a alternativa descartada.

## T1: exemplo de tool calling

- **Gemini por REST, com httpx.** O httpx já é dependência e o script mostra o que trafega de verdade. Descartado: instalar o SDK do Google só para isto.
- **Interactions API em modo sem estado (`store: false`).** É a API que a documentação oficial usa hoje para chamada de funções, e assim a conversa não fica guardada no servidor. Descartado: `generateContent`, o formato anterior.
- **Modelo padrão `gemini-helium`, trocável por `GEMINI_MODEL`.** É o modelo dos exemplos oficiais e tem camada gratuita (conferido na página de preços em 26/12/2026).
- **Modo `--simulado`.** Permite ver o ciclo sem chave. Só o modelo é simulado; a BrasilAPI é chamada de verdade. Não prova que a integração com o Gemini funciona.
