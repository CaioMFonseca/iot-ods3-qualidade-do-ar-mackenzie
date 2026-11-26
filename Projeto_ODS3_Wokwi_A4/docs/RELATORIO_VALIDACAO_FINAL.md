# Relatório de validação final do projeto IoT ODS 3

**Universidade Presbiteriana Mackenzie** · Objetos Inteligentes Conectados · **24 de novembro de 2026**

A validação integrada da bateria foi concluída com 35 medições confirmadas.

## Arquivos e correções

| Arquivos | Verificação |
| --- | --- |
| `wokwi/sketch.ino`, `wokwi/diagram.json`, `wokwi/libraries.txt` | Pinos GPIO15, GPIO34 e GPIO18, serial, bibliotecas e simulação com o firmware atual. |
| `python/receiver.py`, `python/requirements.txt` | Protocolo, persistência e conexão direta ao EMQX. Dependências instaladas em pasta isolada. |
| `python/report_metrics.py` | Adicionado o alias `--auto`. A opção `--automatico` continua disponível. |
| `python/dashboard.py` | AppTest do Streamlit com os dois modos e o seletor de execução. |
| `python/test_local.py` | Arquivo criado, pois estava ausente no início da validação. |

A ligação dos pinos, o SSID `Wokwi-GUEST`, o broker `broker.emqx.io:1883`, os tópicos e a matriz T1–T7 coincidem entre firmware, diagrama e Python. A URL pública abriu com um firmware anterior. Os arquivos atuais foram carregados em uma aba temporária para a validação.

## Teste local e preservação dos dados

- A compilação de sintaxe do Python e os quatro testes locais passaram. Os testes usaram um SQLite temporário e um cliente MQTT simulado para verificar ACK após commit, formatos dos ACKs, deduplicação, rejeição de reenvio divergente, falha de escrita e relatório com CSV.
- Em um banco separado com o esquema legado, a migração preservou o conteúdo, aplicou os padrões do modo `NORMAL` e pôde ser repetida sem alterar a linha.
- O AppTest carregou os indicadores do dashboard em `NORMAL` e `TESTE_AUTOMATICO` e mostrou 35 registros ao selecionar a execução desta sessão. O Streamlit emitiu aviso de depreciação para `use_container_width`. A interface funcionou na versão instalada.
- A comparação das linhas anteriores confirmou **36 registros preservados** em `medicoes.db`. O `PRAGMA integrity_check` retornou `ok`. Foram acrescentados 37 registros do teste integrado.

## Teste integrado em modo NORMAL

O ESP32 virtual conectou a `Wokwi-GUEST` e ao EMQX. O receptor conectou ao broker, assinou o tópico de medições e foi executado em uma instância por vez. O cliente de observação recebeu os tópicos de dados e ACK de forma passiva.

| Temperatura (°C) | Umidade (%) | CO₂ simulado (ppm) | LED no serial |
| ---: | ---: | ---: | :---: |
| 24,00 | 50,00 | 869 | OFF |
| 36,00 | 60,00 | 999 | OFF |
| 36,00 | 60,00 | 1001 | ON |

ACKs numéricos conciliados entre Wokwi, broker e SQLite por `seq`. Sequências 1, 37. A comparação inclusiva `>= 1000` está no firmware.

| Métrica em ms | Amostras | Média | Mínimo | Máximo |
| --- | ---: | ---: | ---: | ---: |
| Leitura do ESP32 | 2 | 6,00 | 6,00 | 6,00 |
| INSERT no SQLite | 2 | 20,33 | 6,41 | 34,26 |
| Chamada `publish()` no firmware | 2 | 3,00 | 3,00 | 3,00 |
| RTT no serial do ESP32 | 2 | 52,00 | 52,00 | 52,00 |
| Conexão Wi-Fi na sessão | 1 | 1.250,00 | 1.250,00 | 1.250,00 |
| Conexões MQTT na sessão, incluindo reconexões | 35 | 163,63 | 70,00 | 857,00 |

## Teste integrado em modo TESTE_AUTOMATICO

Execução `00c40a24d41e98be3b034cdbb1faea10`. A captura passiva no broker registrou 35 publicações e 35 ACKs no formato `id_execucao:seq`. O SQLite armazenou **35/35** registros, com 35 ACKs confirmados no serial. Sequências da rodada de 2 a 36.

| Cenário | T (°C) | UR (%) | CO₂ simulado (ppm) | LED esperado | Gravados | Aprovados |
| --- | ---: | ---: | ---: | :---: | ---: | ---: |
| T1 | 24 | 50 | 400 | OFF | 5/5 | 5/5 |
| T2 | 24 | 50 | 2000 | ON | 5/5 | 5/5 |
| T3 | 18 | 50 | 400 | OFF | 5/5 | 5/5 |
| T4 | 30 | 50 | 400 | OFF | 5/5 | 5/5 |
| T5 | 24 | 30 | 400 | OFF | 5/5 | 5/5 |
| T6 | 24 | 70 | 400 | OFF | 5/5 | 5/5 |
| T7 | 30 | 70 | 2000 | ON | 5/5 | 5/5 |

| Métrica em ms | Amostras | Média | Mínimo | Máximo |
| --- | ---: | ---: | ---: | ---: |
| Preparação sintética | 35 | 0,03 | 0,00 | 1,00 |
| INSERT no SQLite | 35 | 22,72 | 1,90 | 615,68 |
| Chamada `publish()` no firmware | 35 | 2,74 | 2,00 | 3,00 |
| Intervalo de chegada no Python, relógio real | 33 | 87.753,17 | 3.040,61 | 169.787,99 |
| Intervalo pelo uptime do ESP32, relógio simulado | 34 | 3.853,32 | 3.008,00 | 5.052,00 |
| RTT no serial do ESP32 | 35 | 284,54 | 44,00 | 948,00 |

O relatório e o CSV foram gerados com `python report_metrics.py --auto` e `python report_metrics.py --auto --csv teste_final_validacao.csv` para a execução acima. O intervalo entre chegadas mede a cadência no receptor. O RTT usa o relógio simulado, da publicação até o ACK.
O relançamento do receptor entre medições confirmadas reiniciou o cálculo de intervalos no Python. O uptime do ESP32 continuou a mesma série.

O firmware registrou `CONCLUIDO` e 35/35.
O ESP32 permaneceu em espera após o encerramento. O comando `NORMAL` retomou as leituras do DHT22 e do potenciômetro. A retomada foi confirmada nos tópicos de medições e de ACK.

## Problemas observados e publicação

O gateway público falhou na primeira tentativa. O reinício conectou o Wokwi ao EMQX. Durante a maior parte da sessão o navegador mostrou 3% da velocidade. O serial registrou reconexões MQTT e algumas leituras normais sem publicação. A rodada automática prosseguiu após reconectar e receber o ACK de cada registro.

O código está tecnicamente apto a ser versionado no GitHub. O `.gitignore` exclui `medicoes.db` e arquivos `.env`. Atualize o projeto na conta do Wokwi antes de usar o link público como evidência de reprodução.

Se precisar repetir, abra o projeto no Chrome em primeiro plano e cole os arquivos atuais de `wokwi/`. No PowerShell, entre na pasta `python/`, instale com `python -m pip install -r requirements.txt` e rode uma única instância de `python -u receiver.py`. Depois de confirmar MQTT no serial, envie `TESTE_AUTOMATICO`, aguarde `CONCLUIDO` com 35/35, envie `NORMAL` e exporte o novo ID com `python report_metrics.py --execucao ID --csv teste_final_validacao.csv`. Use um nome de CSV ainda inexistente.

## Evidências

A pasta `evidencias/validacao_final/` reúne o serial, os logs do receptor, a captura passiva MQTT, o resultado dos testes locais, o relatório de métricas, o CSV da rodada e as capturas disponíveis. Os dados sintéticos do teste local permaneceram em bancos temporários.

[Projeto no Wokwi](https://wokwi.com/projects/481490031168797697) · [Guia de Wi-Fi do Wokwi](https://docs.wokwi.com/guides/esp32-wifi)
