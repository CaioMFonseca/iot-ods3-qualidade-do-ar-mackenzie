# Roteiro de apresentacao (duracao estimada: 5m20s)

**Importante:** gravar a propria demonstracao; nao e um video gerado automaticamente. O video deve conter a aparicao do(a) aluno(a), link publicado no YouTube e duracao total entre 3 e 7 minutos.

00:00-00:35 | Apresentacao pessoal e projeto: ODS 3 / Meta 3.9, qualidade do ar de ambientes de trabalho. Mostrar rosto.
00:35-01:15 | Diagrama Wokwi: ESP32, DHT22, potenciometro, LED e resistores. Explicar que o SCD40 seria real, mas o potenciometro simula CO2; nao e uma medida verdadeira de CO2.
01:15-02:00 | Mostrar codigo/Monitor Serial: conectar Wi-Fi Wokwi-GUEST, IP e conectar broker EMQX (broker.emqx.io, 1883); MQTT OK.
02:00-02:50 | Mostrar MQTTX Web conectado por WSS ao mesmo broker, inscrito no topico /medicoes; demonstrar mensagens JSON chegando em tempo real.
02:50-03:40 | Alterar controles DHT22 (temperatura/umidade) e girar potenciometro para exceder limite experimental; mostrar LED ligar e mensagem MQTT atualizar.
03:40-04:20 | Mostrar terminal Python recebendo via EMQX e salvando no SQLite. Exibir ACK e RTT medio no Serial.
04:20-04:55 | Rodar report_metrics.py e exibir media de tempo de leitura, gravacao e intervalos reais; explicar periodo observado.
04:55-05:20 | Mostrar repositorio GitHub publico, apontar o codigo, diagrama, bibliografia, evidencias e link no artigo; mostrar conclusoes e limitacoes do simulador.

**Checagens indispensaveis:** capture a tela com URL real do projeto Wokwi; o monitor serial Wi-Fi CONECTADO e MQTT CONECTADO; MQTTX Web recebendo mensagens; LED alterando; GitHub publico; YouTube publico ou nao listado com link funcional.
