# IoT para Monitoramento e Analise da Qualidade do Ar - ODS 3

Projeto academico de IoT (Meta 3.9 do ODS 3) com ESP32, sensor DHT22, atuador LED, rede Wi-Fi, protocolo MQTT, broker EMQX e aplicativo Python/SQLite.

> **Diferenca importante:** o projeto fisico preve sensor SCD40 para CO2 real. No Wokwi, o potenciometro produz um **valor ficticio de CO2** (400 a 2000 ppm). O codigo nao mede CO2 verdadeiro; o limite experimental de 1000 ppm nao e regulatorio/medico.

## 1. Simulacao no Wokwi

1. Abra https://wokwi.com/projects/new/esp32 e entre na conta para salvar um projeto proprio.
2. Substitua `sketch.ino` pelo conteudo de `wokwi/sketch.ino`.
3. Substitua `diagram.json` pelo conteudo de `wokwi/diagram.json`.
4. Crie/atualize `libraries.txt` com o conteudo de `wokwi/libraries.txt` (bibliotecas **DHT sensor library for ESPx** e **PubSubClient**).
5. Clique em **Start Simulation** e veja o Serial Monitor em 115200 baud.
6. Confira as linhas `[Wi-Fi] CONECTADO`, `[MQTT] CONECTADO`, o topico e as mensagens JSON.
7. Clique no sensor DHT22 para mudar temperatura e umidade. Gire o potenciometro para alterar CO2 FICTICIO. O LED acende quando `co2_simulado_ppm >= 1000`.
8. Salve seu projeto e copie o link PUBLICO do seu Wokwi (a ser colocado no artigo/GitHub).

### Conexoes do `diagram.json`

| Componente | Pino ESP32 | Funcao |
|---|---|---|
| DHT22: SDA | GPIO15 | Temperatura/umidade |
| DHT22: VCC/GND | 3V3/GND | Alimentacao |
| Potenciometro: SIG | GPIO34 | Valor FICTICIO de CO2 |
| Potenciometro: VCC/GND | 3V3/GND | Alimentacao |
| LED vermelho | GPIO18 -> resistor 220 Ohm -> anodo do LED -> GND | Atuador |


### Correcao de pinos no Wokwi

No `diagram.json`, `D15`, `D34` e `D18` correspondem aos GPIOs 15, 34 e 18 do sketch. O DHT22 simulado usa a ligacao direta de `SDA` a `D15`, com `VCC` em `3V3`, `GND` em `GND.1` e o terminal `NC` livre, conforme o [exemplo ESP32 + DHT22 do Wokwi](https://wokwi.com/projects/322410731508073042).

## 2. MQTT e observacao em tempo real

- Broker: **EMQX Public Broker**
- Host: `broker.emqx.io`
- MQTT TCP (ESP32 e Python): **1883**, SEM criptografia
- MQTTX Web: `wss://broker.emqx.io:8084/mqtt` (WSS no navegador)
- Publicacoes: `mackenzie/ods3/qualidadear/projeto2026-7f82/medicoes`
- ACK: `mackenzie/ods3/qualidadear/projeto2026-7f82/ack`
- Comandos opcionais de LED: `mackenzie/ods3/qualidadear/projeto2026-7f82/comando/led` (mensagens `ON`, `OFF` ou `AUTO`)

Abra https://mqttx.app/web-client (MQTTX Web) e crie uma conexao com a URL WSS acima. Inscreva-se no topico de medicoes e clique em conectar. Inicie o Wokwi para que as mensagens aparecam em tempo real. O MQTTX Web pode solicitar os campos host, porta e path separadamente: host `broker.emqx.io`, porta `8084`, path `/mqtt`, transporte `WSS`.

> Broker publico e nao autenticado na porta 1883. Use somente valores didaticos sem dados pessoais e nao controle equipamentos reais por este endereco.

## 3. Aplicativo Python e banco SQLite

No terminal, a partir da pasta `python/`:

```bash
python -m pip install -r requirements.txt
python receiver.py
```

O receptor assina o topico MQTT, armazena no arquivo local `medicoes.db` e publica ACK para medir o RTT fim a fim observado pelo ESP32. Apos receber pelo menos 10 mensagens, em outro terminal:

```bash
python report_metrics.py
```

Exibe quantitativo, tempos medios REAIS de leitura, gravacao e intervalo entre mensagens; o **tempo medio de ida-e-volta (RTT)** aparece no Serial Monitor do Wokwi quando o Python responde ACK. Nao invente valores no artigo. Evidencie como os dados foram coletados e o numero de amostras.

O receptor cria o banco SQLite na primeira execução. Os bancos e seus arquivos auxiliares ficam na máquina local. As evidências da entrega estão no [CSV da validação integrada](evidencias/validacao_final/teste_final_validacao.csv), no [CSV de desempenho](evidencias/desempenho_a4/medicoes_desempenho.csv) e nos relatórios correspondentes.

### Bateria de testes automática

O firmware inicia em `NORMAL`, com leituras do DHT22 virtual e do potenciômetro. Use os comandos no campo de entrada do Monitor Serial do Wokwi e pressione Enter.

| Comando | Comportamento |
|---|---|
| `TESTE_AUTOMATICO` | Inicia uma execução identificada, com cinco medições em cada cenário de T1 a T7. |
| `PARAR` | Interrompe a execução e deixa a publicação em espera. |
| `NORMAL` | Interrompe um teste ativo e volta às leituras do DHT22 virtual e do potenciômetro. |

Antes de iniciar, rode `python -u receiver.py` na pasta `python/` e aguarde `[MQTT] Escutando`. Use uma única instância do receptor atualizada. Ao abrir `medicoes.db`, o receptor adiciona as colunas da bateria e mantém as medições anteriores no modo `NORMAL`. No PowerShell, acompanhe `execucao=`, o cenário, `medicao`, `posicao=01/35` até `35/35`, `seq` e `ACK enviado`. No serial, confira o cenário, os valores sintéticos, o LED esperado e efetivo, o resultado do `publish` e o RTT quando disponível. Após `[TESTE] CONCLUIDO`, o ESP32 fica em espera até um novo comando.

A temperatura, a umidade e o CO₂ do teste vêm da tabela do firmware, identificados por `modo=TESTE_AUTOMATICO` e `dados_sinteticos=true`. No teste, o LED segue o limiar de 1.000 ppm. Os comandos MQTT `ON`, `OFF` e `AUTO` continuam sendo aplicados no modo `NORMAL`.

`INTERVALO_TESTE_MS` em `sketch.ino` define o intervalo mínimo entre registros (3.000 ms de simulação por padrão). O firmware só avança quando o receptor confirma a gravação. Após 10 s sem ACK, reenvia o mesmo registro. O receptor usa execução, cenário e número da medição para gravar uma única vez e confirmar novamente. Após cinco tentativas sem confirmação a execução termina como `INCOMPLETO`. Uma desconexão pausa a bateria até o MQTT reconectar, ou até o operador interromper a execução.

No mesmo tópico de ACK, o modo normal usa `seq` e o teste usa `id_execucao:seq`. O RTT de teste é calculado no serial quando houve uma única publicação do registro. Após um reenvio, o serial informa que o RTT está indisponível para aquele ACK.

Em outro PowerShell, na pasta `python/`, gere o relatório e exporte um CSV com nome novo.

```powershell
python report_metrics.py --automatico --csv teste-automatico.csv
```

Use `--execucao ID` para selecionar uma execução específica pelo ID exibido no serial. O relatório compara os valores e o LED de cada uma das cinco medições com o esperado. O CSV contém as 35 posições previstas e marca as que ficaram ausentes. O comando `python report_metrics.py` continua mostrando apenas o histórico `NORMAL`.

No teste sintético, `tempo_leitura_ms` registra o tempo de obter os valores predefinidos. Para novos registros, `tempo_gravacao_ms` mede a operação `INSERT`. O SQLite confirma a transação antes do ACK. O intervalo entre chegadas é exibido separadamente do RTT.

### Dashboard (opcional, mas recomendado)

Com o receptor `receiver.py` ativo e dados chegando, abra outro terminal na pasta `python`:

```bash
streamlit run dashboard.py
```

Acesse a URL local apresentada e clique em **Atualizar dados** para recarregar as medicoes. Selecione `NORMAL` para os sensores ou `TESTE_AUTOMATICO` e o ID da execução para os dados sintéticos recebidos pelo MQTT.

### Ensaio de desempenho da A4

O ensaio de 26/11/2026 confirmou quatro quadros de sensores e quatro transições do LED por MQTT. O relatório documenta os relógios, o significado dos limites de tempo e o procedimento de reprodução.

- [Método, resultados e regressão](docs/RELATORIO_DESEMPENHO_A4.md)
- [Tabela pronta para a seção 3 do artigo](docs/TABELA_RESULTADOS_A4.md)
- [CSV com as 16 observações](evidencias/desempenho_a4/medicoes_desempenho.csv)
- [Gráfico dos sensores](evidencias/desempenho_a4/grafico_sensores.png) e [gráfico do LED](evidencias/desempenho_a4/grafico_led.png)

## 4. GitHub - lista de publicacao

- [ ] Projeto publico e de autoria do aluno (codigo, diagrama.json, libraries.txt, Python)
- [ ] README com objetivo, ODS 3, montagem, ferramentas, simulacao, broker MQTT e instrucoes de reproducao
- [ ] Fonte do fluxograma e do esquema/diagrama de montagem
- [ ] Screenshots de testes reais em `evidencias/` (Wokwi, MQTTX, terminal e resultados)
- [ ] Artigo PDF da versao realmente concluida; referencias
- [ ] Link do simulador Wokwi publico (colar apos salvar)
- [ ] Link do video YouTube (colar apos publicar)
- [ ] Conferir e acrescentar **TODOS os itens do Item 9 do enunciado completo**, nao disponibilizado neste recorte

## 5. Artigo e video

- Atualize Materiais e Metodos explicando a adaptacao SCD40 -> potenciometro, o IDE/editor Wokwi e broker EMQX.
- Inclua **fluxograma** (`docs/fluxograma.png`) e captura de tela da **montagem no Wokwi** (nao substitua por um fluxo teorico).
- Preencha Resultados e Conclusoes com medições reais e respostas as perguntas da disciplina.
- Insira os links REAIS do GitHub e do YouTube no artigo PDF final.
- Video de 3 a 7 minutos com apresentacao pessoal, conexao Wi-Fi e MQTT em tempo real, broker observado no MQTTX, sensores, LED e medias.
- Roteiro completo em `docs/roteiro_video.md`.

## 6. Fontes tecnicas

- https://docs.wokwi.com/guides/esp32-wifi
- https://docs.wokwi.com/parts/wokwi-dht22
- https://docs.wokwi.com/parts/wokwi-potentiometer
- https://docs.wokwi.com/diagram-format
- https://www.emqx.com/en/mqtt/public-mqtt5-broker
- https://mqttx.app/docs/web/faq
- https://docs.emqx.com/en/cloud/latest/connect_to_deployments/js_sdk.html

**Evidências da entrega:** guarde os registros da sua rodada no Wokwi, o log do receptor e o CSV. Identifique as evidências do modo `NORMAL` e da bateria com valores sintéticos ao apresentar os resultados.
