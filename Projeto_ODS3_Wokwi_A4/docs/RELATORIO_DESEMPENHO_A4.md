# Ensaio de desempenho experimental — Projeto IoT ODS 3

**Universidade Presbiteriana Mackenzie · Objetos Inteligentes Conectados · 26 de novembro de 2026**

A execução `11CB8F666DDD` confirmou, pelo EMQX, quatro quadros com temperatura, umidade e CO₂ fictício e quatro transições do LED. Cada quadro veio do DHT22 virtual e do ADC do potenciômetro em modo `NORMAL`. O ensaio do LED executou dois acionamentos `ON` e dois `OFF`, com confirmação do nível lógico do GPIO18. As medições, a média por dispositivo e as marcas de tempo estão na [tabela da seção 3](TABELA_RESULTADOS_A4.md) e no [CSV](../evidencias/desempenho_a4/medicoes_desempenho.csv).

| Caminho | N | Resultado médio em ms |
| --- | ---: | ---: |
| Temperatura DHT22 até recebimento MQTT, faixa simulada | 4 | 12,919 a 561,758 |
| Umidade DHT22 até recebimento MQTT, faixa simulada | 4 | 12,919 a 561,758 |
| CO₂ fictício até recebimento MQTT, faixa simulada | 4 | 12,784 a 561,623 |
| Envio do comando do LED até confirmação, tempo de parede no PC | 4 | 3.298,070 |
| Recepção do comando do LED até escrita no GPIO18, tempo simulado | 4 | 2.292,636 |

## Método e limites

**Sensores.** A detecção corresponde ao instante imediatamente posterior ao retorno de `getTempAndHumidity()` para os dois campos do DHT22 e de `analogRead()` para o potenciômetro. O ESP32 marca a detecção e o instante imediatamente anterior a `publish()`, em microssegundos de `esp_timer_get_time()`. Um assinante Python recebe o quadro do EMQX e enfileira o eco `PD:ID:seq` antes de escrever a evidência em disco. O ESP32 marca a recepção do eco com o mesmo relógio e devolve as quatro marcas correlacionadas por ID e `seq`. A comunicação com a plataforma é demonstrada pelo quadro recebido no Python e pelo eco correspondente. O receptor SQLite continua enviando seu próprio ACK e permanece fora da cadeia de medição do eco.

O recebimento na plataforma ocorre depois do início da publicação e antes de o ESP32 receber o eco. Por essa ordem causal, `t_antes_publish − t_detecção` e `t_eco − t_detecção` fornecem uma faixa para o evento na escala de tempo simulada. O extremo superior contém o trânsito de retorno e o processamento do eco. A faixa começa quando uma leitura válida fica disponível. A leitura simultânea do DHT22 explica a igualdade entre temperatura e umidade. Quatro quadros distintos foram coletados no mesmo cenário de 24 °C, 50% e 869 ppm fictícios.

**LED.** O coletor marca `perf_counter_ns()` imediatamente antes de publicar `ON:ID:n` ou `OFF:ID:n`, no tópico existente `/comando/led`. O ESP32 marca a entrada do callback e o instante logo após `digitalWrite()`, com leitura de retorno do GPIO18 para observar a transição efetiva. A aplicação ocorre na próxima leitura normal, como ocorre para os comandos originais. A confirmação segue junto da próxima medição em `/medicoes`. O coletor mede `t_confirmação − t_envio` no seu próprio relógio de parede e o CSV calcula `t_GPIO − t_recepção` com os dois timestamps do ESP32. A primeira duração contém os dois trajetos MQTT e fornece um limite superior para o comando remoto até a ação. A segunda mede diretamente a etapa interna, incluindo a espera pela próxima amostra. A Tabela 2 identifica cada comando, sua recepção e sua aplicação.

Os resultados valem para a fase de envio observada, logo depois que o coletor recebeu um quadro. Outros pontos do ciclo de amostragem podem produzir esperas internas diferentes. A instrumentação acrescenta marcações e logs. A medição física de luminosidade também exigiria um fotodiodo ou instrumento equivalente. Nesta execução, cada diferença de tempo usa um único relógio. É possível obter um valor unidirecional de parede em uma montagem física com um instrumento de dois canais no mesmo relógio. O primeiro canal deve receber um pulso do ESP32 ao concluir a leitura e o segundo um pulso gerado pelo assinante imediatamente ao receber o MQTT. Registre e calibre o custo do marcador do assinante. Para o LED, marque no primeiro canal o envio no publicador e no segundo observe o GPIO18 ou a saída do fotodiodo. Esse é um procedimento verificável para um ensaio futuro de latência unidirecional direta.

## Figuras

![Quatro faixas de tempo simulado para temperatura, umidade e CO₂ fictício](../evidencias/desempenho_a4/grafico_sensores.png)

![Quatro comandos do LED, com tempo de parede e espera interna em eixos separados](../evidencias/desempenho_a4/grafico_led.png)

## Reprodução

1. Carregue os três arquivos de `wokwi/` e inicie a simulação. Use uma sessão do ESP32 por vez. O firmware começa em `NORMAL` e o potenciômetro inicial produz 869 ppm fictícios. Aguarde `Wokwi-GUEST` e o EMQX conectarem.
2. Na pasta `python/`, instale `requirements.txt` e mantenha uma única instância de `python -u receiver.py` em execução. Em outro PowerShell, gere um novo identificador e inicie o coletor.

   ```powershell
   python -m pip install -r requirements.txt
   $rodada = [guid]::NewGuid().ToString('N').Substring(0, 12).ToUpperInvariant()
   python -u medir_desempenho.py $rodada "ensaio-$rodada.jsonl"
   ```

3. Quando o coletor confirmar a assinatura, envie no Monitor Serial o comando `MEDIR` com o ID exibido, por exemplo `MEDIR 11CB8F666DDD`. O coletor usa os quatro primeiros quadros com eco correlacionado e quatro mudanças efetivas de GPIO. Ele alterna os comandos a partir do estado observado, confirma `AUTO` ao terminar e imprime `fim_coleta`. Use `MEDIR FIM` no serial para desligar a instrumentação e voltar ao fluxo usual. Um novo ensaio requer um ID e um arquivo de saída inéditos.
4. Gere novamente a tabela, os gráficos e o CSV a partir da evidência bruta. O Matplotlib é usado somente na geração dos gráficos.

   ```powershell
   python -m pip install matplotlib
   python relatorio_desempenho.py "ensaio-$rodada.jsonl" "evidencias-$rodada"
   ```

## Regressão e sincronização

- O firmware compilou e executou no Wokwi. A primeira tentativa teve falha no gateway público. Após reiniciar, o ESP32 conectou ao Wi-Fi `Wokwi-GUEST` e ao broker `broker.emqx.io:1883`. O serial e o banco conciliaram as sequências com ACK numérico no modo `NORMAL`.
- A regressão variou o DHT22 de 24 °C e 50% a 30 °C e 65%. Com o LED em `AUTO`, o potenciômetro deixou o LED desligado a 999 ppm simulados e ligado a 1.001 ppm. O teste de compatibilidade confirmou também os comandos MQTT literais `ON`, `OFF` e `AUTO`.
- A nova bateria `00c40a247e6c8d4cf151d14afd38bbe3` produziu 35 registros no SQLite, 35 ACKs no serial e 7/7 cenários aprovados. Ela encerrou a sequência de 21 a 55 e aceitou `NORMAL` em seguida. A auditoria do SQLite verificou os 202 registros anteriores, 48 novas linhas normais e 35 da regressão, com integridade `ok`. Os quatro testes locais existentes e a compilação de sintaxe Python passaram.
- O projeto público do Wokwi apresenta um `sketch.ino` anterior, sem `TESTE_AUTOMATICO` e a instrumentação. O `diagram.json` tem diferenças de posicionamento e carece das conexões do Monitor Serial `TX0 → RX` e `RX0 → TX` que existem no arquivo local. A lista de bibliotecas coincide. A execução foi feita numa aba temporária com os três arquivos locais mais recentes. Para reproduzir pelo mesmo link público, a conta proprietária precisa salvar o `sketch.ino` e o `diagram.json` atualizados. [Projeto no Wokwi](https://wokwi.com/projects/481490031168797697)

O firmware de partida corresponde à versão validada na [rodada anterior](RELATORIO_VALIDACAO_FINAL.md), com SHA-256 de `sketch.ino` começando por `4500c82b`. O `sketch.ino` instrumentado e executado neste ensaio tem SHA-256 começando por `7268b4a2`. Foram acrescentados `python/medir_desempenho.py` e `python/relatorio_desempenho.py`. A eletrônica manteve DHT22 no GPIO15, potenciômetro no GPIO34 e LED no GPIO18. A identificação da instrumentação é carregada como extensão opcional dos tópicos e comandos existentes.

## Evidências e referências

- [Captura MQTT bruta do ensaio](../evidencias/desempenho_a4/ensaio-bruto.jsonl) e [Monitor Serial](../evidencias/desempenho_a4/serial-desempenho.txt).
- [Regressão de 35 amostras](../evidencias/desempenho_a4/regressao-35.txt), [testes locais](../evidencias/desempenho_a4/testes-locais.txt), [comandos clássicos](../evidencias/desempenho_a4/comandos-classicos.txt) e [auditoria do banco](../evidencias/desempenho_a4/auditoria-banco.json).
- [Wokwi — rede e relógio do simulador](https://docs.wokwi.com/guides/esp32-wifi), [Espressif — ESP Timer](https://docs.espressif.com/projects/esp-idf/en/latest/esp32/api-reference/system/esp_timer.html), [Espressif — leitura de GPIO](https://docs.espressif.com/projects/esp-idf/en/latest/esp32/api-reference/peripherals/gpio.html) e [Eclipse Paho — cliente MQTT](https://eclipse.dev/paho/files/paho.mqtt.python/html/).
