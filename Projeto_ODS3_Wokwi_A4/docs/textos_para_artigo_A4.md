# Trechos a incluir no artigo (revisar depois dos testes, sem inventar resultados)

## Metodologia - adaptacao para simulacao

Para a verificacao do prototipo, sera utilizado o simulador Wokwi com uma placa virtual ESP32 DevKit v1, sensor DHT22, potenciometro e LED vermelho com resistor limitador. O DHT22 fornecera leituras de temperatura e umidade, modificaveis durante a simulacao. Como o sensor SCD40 previsto para a montagem fisica nao esta contemplado nesta implementacao virtual, sera empregado um potenciometro conectado ao GPIO34 para produzir valores FICTICIOS equivalentes a uma escala de 400 a 2.000 ppm. Esses valores nao representam medidas reais de CO2, servindo apenas para validar a logica do sistema. O LED conectado ao GPIO18 sera acionado quando a leitura simulada atingir 1.000 ppm, limite definido exclusivamente para demonstracao e sem carater clinico ou normativo. Na simulacao, a linha de dados do DHT22 sera ligada diretamente ao GPIO15, conforme o exemplo do Wokwi. O LED usara um resistor de 220 Ohm em serie (WOKWI, s.d.; ESPRESSIF SYSTEMS, s.d.).

O firmware sera desenvolvido em linguagem C++ com framework Arduino no editor do Wokwi, utilizando as bibliotecas DHT sensor library for ESPx e PubSubClient. A placa virtual se conectara a rede Wi-Fi Wokwi-GUEST e publicara as mensagens a cada tres segundos no broker publico EMQX (broker.emqx.io, porta TCP 1883) sob o topico mackenzie/ods3/qualidadear/projeto2026-7f82/medicoes. A aplicacao Python assinara esse topico, persistira os dados no banco SQLite e enviara o identificador recebido como confirmacao por um topico de ACK, permitindo estimar o tempo de ida e volta entre ESP32 e aplicacao atraves do broker. O servico publico e utilizado somente para testes e trafega dados sem criptografia nessa porta (EMQ TECHNOLOGIES, s.d.; OASIS, 2014).

**[INSERIR FIGURA: captura real da montagem no Wokwi; Fonte: elaboracao propria no Wokwi (2026).]**
**[INSERIR FIGURA: fluxograma do firmware; Fonte: elaboracao propria (2026).]**

## Resultados - completar apos ensaio REAL

A simulacao foi executada em [DATA], durante [MINUTOS] minutos. O sistema registrou [N] mensagens MQTT. O monitor serial exibiu a conexao Wi-Fi a rede Wokwi-GUEST e a conexao MQTT ao broker EMQX, enquanto o cliente MQTTX/Python recebeu as publicacoes. Ao alterar a temperatura e a umidade do DHT22 e variar o potenciometro, observou-se [DESCREVER O QUE FOI TESTADO E VISTO]. Quando o valor FICTICIO de CO2 atingiu [VALOR] ppm, o LED [ESTADO].

Tempos medios medidos durante o ensaio (nao preencher sem medir): leitura DHT22/potenciometro = [X] ms; gravacao SQLite = [Y] ms; intervalo entre chegadas MQTT = [Z] ms; RTT de mensagens confirmadas = [W] ms. Os valores foram calculados a partir de [N] mensagens, usando o script report_metrics.py e os registros seriais. O intervalo entre mensagens e a duracao local da operacao publish nao devem ser interpretados como latencia de entrega MQTT.

## Conclusoes - preencher com base nos resultados

Quanto ao objetivo proposto, [FOI / NAO FOI] demonstrada a integracao do sensor DHT22, da entrada simulada de CO2, do atuador LED, da conexao Wi-Fi e da troca de dados MQTT em tempo real. O principal ganho foi [DESCREVER]. As limitacoes observadas foram [DESCREVER], especialmente o fato de que o potenciometro nao mensura CO2 real e de que o broker publico nao fornece isolamento nem confidencialidade. Como desenvolvimento futuro, recomenda-se construir a versao fisica com ESP32-DevKitC V4 e sensor SCD40, avaliar calibracao e empregar canal MQTT autenticado e criptografado.

## Links exigidos na entrega (so depois de publicar)

Repositorio GitHub: https://github.com/[USUARIO]/[REPOSITORIO]
Simulacao Wokwi: https://wokwi.com/projects/[ID_REAL]
Video YouTube: https://www.youtube.com/watch?v=[ID_REAL]

**Nunca deixar os colchetes no artigo enviado.**

## Referencias complementares para cadastrar em ABNT e citar no texto

WOKWI. ESP32 WiFi Networking. Disponivel em: https://docs.wokwi.com/guides/esp32-wifi. Acesso em: 23 nov. 2026.

WOKWI. DHT22 Reference. Disponivel em: https://docs.wokwi.com/parts/wokwi-dht22. Acesso em: 23 nov. 2026.

WOKWI. Potentiometer Reference. Disponivel em: https://docs.wokwi.com/parts/wokwi-potentiometer. Acesso em: 23 nov. 2026.

EMQ TECHNOLOGIES. Free Public MQTT Broker. Disponivel em: https://www.emqx.com/en/mqtt/public-mqtt5-broker. Acesso em: 23 nov. 2026.

MQTTX. MQTTX Web - Documentation. Disponivel em: https://mqttx.app/docs/web/faq. Acesso em: 23 nov. 2026.
