# Critérios de aceite

Conferidos em 26/12/2026. "Simulado" quer dizer que a BrasilAPI foi substituída no teste automático. "Real" quer dizer que houve consulta pela internet.

| Requisito | Critério | Situação | Como foi conferido |
| --- | --- | --- | --- |
| R1 | CNPJ com e sem pontuação dá o mesmo resultado | Atendido | Simulado: `test_cnpj_com_e_sem_pontuacao_da_o_mesmo_resultado`. Real: Banco do Brasil e Petrobras |
| R2 | CEP inexistente não parece falha do sistema | Atendido | Simulado: `test_cep_inexistente_nao_parece_falha`. Real: CEP 00000-000 no Claude Code |
| R3 | O termo "001" traz o Banco do Brasil | Atendido | Simulado: `test_busca_banco`. Real: pergunta no Claude Code |
| R4 | 7 de setembro está na lista de 2026 | Atendido | Simulado: `test_lista_feriados`. Real: pergunta no Claude Code |
| R5 | CNPJ com dígito errado não gera chamada externa | Atendido | Simulado: `test_cnpj_invalido_nao_chama_a_api`, que conta as chamadas |
| R6 | De duas consultas iguais, só a primeira chama a API | Atendido | Simulado: `test_so_a_primeira_consulta_chama_a_api_ate_vencer`. Real: medição de tempo |
| R7 | Erro 500 seguido de sucesso devolve o resultado | Atendido | Só simulado: `test_erro_temporario_seguido_de_sucesso` |
| R7 | Erro 404 não gera nova tentativa | Atendido | Só simulado: `test_404_nao_tem_nova_tentativa` |
| R8 | As 4 ferramentas aparecem no Claude Code | Atendido | Real: Claude Code 2.1.358, a partir de um clone limpo |
| R9 | O relatório mostra os acertos por ferramenta | **Pendente** | Só simulado: `test_avaliacao_completa_com_gemini_simulado`. Falta a execução com o Gemini |
