/*
  Mackenzie - Objetos Inteligentes Conectados | ODS 3 / Meta 3.9
  SIMULACAO: ESP32 + DHT22 (real no simulador) + potenciometro (CO2 FICTICIO) + LED.
  Broker MQTT publico EMQX: broker.emqx.io:1883 (SEM TLS; somente dados de teste).
  Codigo original de demonstracao academica. Nao usar para decisoes de saude.
*/
#include <WiFi.h>
#include <PubSubClient.h>
#include <DHTesp.h>
#include <driver/gpio.h>
#include <esp_timer.h>
#if __has_include(<esp_random.h>)
#include <esp_random.h>
#else
#include <esp_system.h>
#endif
#include <math.h>

const char* WIFI_SSID = "Wokwi-GUEST";
const char* WIFI_SENHA = "";
const char* BROKER_MQTT = "broker.emqx.io";
const uint16_t PORTA_MQTT = 1883;
const char* TOPICO_DADOS = "mackenzie/ods3/qualidadear/projeto2026-7f82/medicoes";
const char* TOPICO_ACK = "mackenzie/ods3/qualidadear/projeto2026-7f82/ack";
const char* TOPICO_COMANDO = "mackenzie/ods3/qualidadear/projeto2026-7f82/comando/led";

const int PIN_DHT = 15;
const int PIN_POT_CO2_SIMULADO = 34;
const int PIN_LED_VERMELHO = 18;
const int LIMIAR_CO2_EXPERIMENTAL_PPM = 1000; // demonstracao, NAO e limite sanitario
const unsigned long PERIODO_LEITURA_MS = 3000;
const unsigned long INTERVALO_TESTE_MS = 3000;
const unsigned long TEMPO_LIMITE_ACK_MS = 10000;
const unsigned int MAX_TENTATIVAS_TESTE = 5;
const unsigned int MEDICOES_POR_CENARIO = 5;

struct Cenario {
  const char* id;
  float temperatura;
  float umidade;
  int co2Simulado;
  bool ledEsperado;
};

const Cenario CENARIOS[] = {
  {"T1", 24, 50,  400, false},
  {"T2", 24, 50, 2000, true },
  {"T3", 18, 50,  400, false},
  {"T4", 30, 50,  400, false},
  {"T5", 24, 30,  400, false},
  {"T6", 24, 70,  400, false},
  {"T7", 30, 70, 2000, true },
};
const unsigned int TOTAL_TESTE = sizeof(CENARIOS) / sizeof(CENARIOS[0]) * MEDICOES_POR_CENARIO;

enum ModoOperacao { NORMAL, TESTE_AUTOMATICO };
ModoOperacao modoOperacao = NORMAL;

struct ExecucaoTeste {
  bool ativa;
  unsigned int confirmadas;
  uint32_t seq;
  unsigned int tentativas;
  unsigned int publicacoes;
  unsigned long ultimaTentativaMs;
  unsigned long primeiroEnvioMs;
  unsigned int amostrasRtt;
  uint64_t somaRttMs;
  char id[33];
  char payload[512];
};
ExecucaoTeste teste = {};

struct SondaSensor {
  uint32_t seq;
  int64_t dhtUs;
  int64_t adcUs;
  int64_t envioUs;
};

struct SondaLed {
  uint32_t numero;
  int64_t recebidoUs;
  int64_t aplicadoUs;
  int anterior;
  int nivel;
};

struct EnsaioDesempenho {
  char id[13];
  SondaSensor sensor;
  SondaLed led;
  bool sensoresCompletos;
};
EnsaioDesempenho desempenho = {};

WiFiClient rede;
PubSubClient mqtt(rede);
DHTesp dht;
unsigned long ultimaLeituraMs = 0;
unsigned long ultimaTentativaWiFiMs = 0;
unsigned long ultimaTentativaMqttMs = 0;
unsigned long instanteUltimoEnvioMs = 0;
uint32_t numeroSequencia = 0;
uint32_t ultimaSequenciaAguardandoAck = 0;
uint32_t totalAck = 0;
uint64_t somaRttMs = 0;
uint32_t totalLeituras = 0;
uint64_t somaLeituraMs = 0;
String modoLed = "AUTO";
bool ledLigado = false;

void atualizarLed(int co2SimuladoPpm) {
  if (modoOperacao == TESTE_AUTOMATICO) ledLigado = (co2SimuladoPpm >= LIMIAR_CO2_EXPERIMENTAL_PPM);
  else if (modoLed == "ON") ledLigado = true;
  else if (modoLed == "OFF") ledLigado = false;
  else ledLigado = (co2SimuladoPpm >= LIMIAR_CO2_EXPERIMENTAL_PPM);
  SondaLed& sonda = desempenho.led;
  const gpio_num_t gpio = static_cast<gpio_num_t>(PIN_LED_VERMELHO);
  bool medir = sonda.recebidoUs > 0 && sonda.aplicadoUs == 0;
  if (medir) sonda.anterior = gpio_get_level(gpio);
  digitalWrite(PIN_LED_VERMELHO, ledLigado ? HIGH : LOW);
  if (medir) {
    sonda.aplicadoUs = esp_timer_get_time();
    sonda.nivel = gpio_get_level(gpio);
    Serial.printf("[PERF] LED aplicado | id=%s:%lu | recebido_us=%lld | aplicado_us=%lld | GPIO18=%d->%d\n",
                  desempenho.id, (unsigned long)sonda.numero, (long long)sonda.recebidoUs,
                  (long long)sonda.aplicadoUs, sonda.anterior, sonda.nivel);
  }
}

void receberEcoDesempenho(const String& mensagem, int64_t retornoUs) {
  SondaSensor& sonda = desempenho.sensor;
  if (sonda.seq == 0) return;
  char esperado[44];
  snprintf(esperado, sizeof(esperado), "PD:%s:%lu", desempenho.id, (unsigned long)sonda.seq);
  if (mensagem != esperado) return;
  char resultado[168];
  snprintf(resultado, sizeof(resultado), "PS:%s:%lu:%lld:%lld:%lld:%lld", desempenho.id,
           (unsigned long)sonda.seq, (long long)sonda.dhtUs, (long long)sonda.adcUs,
           (long long)sonda.envioUs, (long long)retornoUs);
  sonda.seq = 0;
  mqtt.publish(TOPICO_ACK, resultado);
  Serial.printf("[PERF] %s\n", resultado);
}

void tratarComandoLed(String mensagem, int64_t recebidoUs) {
  mensagem.trim();
  mensagem.toUpperCase();
  int separador = mensagem.indexOf(':');
  String comando = mensagem.substring(0, separador < 0 ? mensagem.length() : separador);
  if (comando != "ON" && comando != "OFF" && comando != "AUTO") return;
  if (separador < 0) {
    desempenho.led = {};
  } else {
    if (desempenho.id[0] == '\0' || modoOperacao != NORMAL) return;
    String prefixo = comando + ':' + desempenho.id + ':';
    if (!mensagem.startsWith(prefixo)) return;
    String sufixo = mensagem.substring(prefixo.length());
    if (sufixo.length() == 0 || sufixo.length() > 6) return;
    for (unsigned int i = 0; i < sufixo.length(); i++) {
      if (sufixo[i] < '0' || sufixo[i] > '9') return;
    }
    uint32_t numero = sufixo.toInt();
    if (numero <= desempenho.led.numero) return;
    desempenho.led = {numero, recebidoUs, 0, 0, 0};
    Serial.printf("[PERF] Comando %s recebido | id=%s:%lu | recebido_us=%lld\n", comando.c_str(),
                  desempenho.id, (unsigned long)numero, (long long)recebidoUs);
  }
  modoLed = comando;
  Serial.printf("Comando MQTT recebido: LED %s%s\n", modoLed.c_str(),
                modoOperacao == TESTE_AUTOMATICO ? " (aplicado no modo NORMAL)" : "");
}

void receberAckTeste(const String& mensagem) {
  if (!teste.ativa || teste.publicacoes == 0) return;

  char ackEsperado[48];
  snprintf(ackEsperado, sizeof(ackEsperado), "%s:%lu", teste.id, (unsigned long)teste.seq);
  if (mensagem != ackEsperado) return;

  const Cenario& cenario = CENARIOS[teste.confirmadas / MEDICOES_POR_CENARIO];
  unsigned int medicao = teste.confirmadas % MEDICOES_POR_CENARIO + 1;
  if (teste.publicacoes == 1) {
    unsigned long rtt = millis() - teste.primeiroEnvioMs;
    teste.somaRttMs += rtt;
    teste.amostrasRtt++;
    Serial.printf("[TESTE] ACK recebido | %s %u/%u | seq=%lu | RTT fim-a-fim=%lu ms | media RTT=%.1f ms (%u ACKs)\n",
                  cenario.id, medicao, MEDICOES_POR_CENARIO, (unsigned long)teste.seq, rtt,
                  (double)teste.somaRttMs / teste.amostrasRtt, teste.amostrasRtt);
  } else {
    Serial.printf("[TESTE] ACK recebido | %s %u/%u | seq=%lu | RTT indisponivel apos reenvio\n",
                  cenario.id, medicao, MEDICOES_POR_CENARIO, (unsigned long)teste.seq);
  }

  teste.confirmadas++;
  teste.seq = 0;
  teste.tentativas = 0;
  teste.publicacoes = 0;
  if (teste.confirmadas == TOTAL_TESTE) {
    teste.ativa = false;
    Serial.printf("[TESTE] CONCLUIDO | execucao=%s | %u/%u confirmadas pelo receptor. Envie NORMAL para voltar aos sensores.\n",
                  teste.id, teste.confirmadas, TOTAL_TESTE);
  }
}

void mensagemRecebida(char* topico, byte* dados, unsigned int tamanho) {
  int64_t recebidoUs = esp_timer_get_time();
  String mensagem;
  for (unsigned int i = 0; i < tamanho; i++) mensagem += (char)dados[i];
  if (String(topico) == TOPICO_ACK) {
    if (desempenho.id[0] && mensagem == String("PF:") + desempenho.id) {
      desempenho.sensoresCompletos = true;
      desempenho.sensor = {};
      return;
    }
    if (mensagem.startsWith("PD:")) {
      receberEcoDesempenho(mensagem, recebidoUs);
      return;
    }
    if (modoOperacao == TESTE_AUTOMATICO) {
      receberAckTeste(mensagem);
      return;
    }
    // O ACK do modo NORMAL e numerico. ACKs de teste incluem o ID da execucao.
    if (mensagem.indexOf(':') >= 0) return;
    uint32_t numeroAck = (uint32_t)mensagem.toInt();
    if (numeroAck > 0 && numeroAck == ultimaSequenciaAguardandoAck) {
      unsigned long rtt = millis() - instanteUltimoEnvioMs;
      somaRttMs += rtt;
      totalAck++;
      ultimaSequenciaAguardandoAck = 0;
      Serial.printf("ACK recebido via EMQX | seq=%lu | RTT fim-a-fim=%lu ms | media RTT=%.1f ms (%lu ACKs)\n",
                    (unsigned long)numeroAck, rtt,
                    (double)somaRttMs / totalAck, (unsigned long)totalAck);
    }
  } else if (String(topico) == TOPICO_COMANDO) {
    tratarComandoLed(mensagem, recebidoUs);
  }
}

void conectarWiFi() {
  if (WiFi.status() == WL_CONNECTED) return;
  if (ultimaTentativaWiFiMs > 0 && millis() - ultimaTentativaWiFiMs < 10000) return;
  ultimaTentativaWiFiMs = millis();
  Serial.println("[Wi-Fi] Conectando a Wokwi-GUEST...");
  WiFi.begin(WIFI_SSID, WIFI_SENHA, 6);
  unsigned long inicio = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - inicio < 12000) {
    delay(250); Serial.print(".");
  }
  if (WiFi.status() == WL_CONNECTED) {
    Serial.printf("\n[Wi-Fi] CONECTADO | IP=%s | tempo de conexao=%lu ms\n",
                  WiFi.localIP().toString().c_str(), millis() - inicio);
  } else Serial.println("\n[Wi-Fi] Falha. Nova tentativa em alguns segundos.");
}

void conectarMQTT() {
  if (WiFi.status() != WL_CONNECTED || mqtt.connected()) return;
  if (ultimaTentativaMqttMs > 0 && millis() - ultimaTentativaMqttMs < 4000) return;
  ultimaTentativaMqttMs = millis();
  String idCliente = "esp32-ods3-" + String((uint32_t)ESP.getEfuseMac(), HEX);
  Serial.printf("[MQTT] Conectando a %s:%u...\n", BROKER_MQTT, PORTA_MQTT);
  unsigned long inicio = millis();
  if (mqtt.connect(idCliente.c_str())) {
    Serial.printf("[MQTT] CONECTADO | tempo de conexao=%lu ms\n", millis() - inicio);
    mqtt.subscribe(TOPICO_ACK);
    mqtt.subscribe(TOPICO_COMANDO);
    Serial.printf("[MQTT] Topico de publicacao: %s\n", TOPICO_DADOS);
  } else {
    Serial.printf("[MQTT] Falha | codigo=%d. Tentara novamente.\n", mqtt.state());
  }
}

bool montarPayload(char* payload, size_t capacidade, uint32_t seq, float temperatura,
                   float umidade, int co2SimuladoPpm, unsigned long tempoLeituraMs,
                   const char* camposTeste) {
  bool sintetico = (modoOperacao == TESTE_AUTOMATICO);
  int tamanho = snprintf(payload, capacidade,
    "{\"dispositivo\":\"esp32-ods3\",\"seq\":%lu,\"temperatura_c\":%.1f,\"umidade_pct\":%.1f,"
    "\"co2_simulado_ppm\":%d,\"co2_eh_simulado\":true,\"led_ligado\":%s,"
    "\"tempo_leitura_ms\":%lu,\"uptime_ms\":%lu,\"modo\":\"%s\",\"dados_sinteticos\":%s%s}",
    (unsigned long)seq, temperatura, umidade, co2SimuladoPpm, ledLigado ? "true" : "false",
    tempoLeituraMs, millis(), sintetico ? "TESTE_AUTOMATICO" : "NORMAL",
    sintetico ? "true" : "false", camposTeste);
  return tamanho >= 0 && (size_t)tamanho < capacidade;
}

void pararTeste(const char* situacao) {
  teste.ativa = false;
  Serial.printf("[TESTE] %s | execucao=%s | %u/%u confirmadas\n",
                situacao, teste.id, teste.confirmadas, TOTAL_TESTE);
}

void processarTeste() {
  if (!teste.ativa || !mqtt.connected()) return;

  unsigned long esperaMs = (teste.publicacoes == 0) ? INTERVALO_TESTE_MS : TEMPO_LIMITE_ACK_MS;
  if (millis() - teste.ultimaTentativaMs < esperaMs) return;
  if (teste.tentativas >= MAX_TENTATIVAS_TESTE) {
    pararTeste("INCOMPLETO: medicao sem confirmacao apos tentativas de publicacao");
    return;
  }

  const Cenario& cenario = CENARIOS[teste.confirmadas / MEDICOES_POR_CENARIO];
  unsigned int medicao = teste.confirmadas % MEDICOES_POR_CENARIO + 1;
  if (teste.seq == 0) {
    unsigned long inicioLeitura = millis();
    float temperatura = cenario.temperatura;
    float umidade = cenario.umidade;
    int co2SimuladoPpm = cenario.co2Simulado;
    // Tempo de obter os valores injetados, sem acesso ao DHT22 ou ao ADC.
    unsigned long tempoLeituraMs = millis() - inicioLeitura;
    atualizarLed(co2SimuladoPpm);

    char campos[160];
    snprintf(campos, sizeof(campos),
             ",\"id_execucao\":\"%s\",\"cenario\":\"%s\",\"numero_medicao\":%u,\"led_esperado\":%s",
             teste.id, cenario.id, medicao, cenario.ledEsperado ? "true" : "false");
    teste.seq = ++numeroSequencia;
    if (!montarPayload(teste.payload, sizeof(teste.payload), teste.seq, temperatura, umidade,
                       co2SimuladoPpm, tempoLeituraMs, campos)) {
      pararTeste("INCOMPLETO: JSON excedeu o buffer");
      return;
    }
  }

  teste.ultimaTentativaMs = millis();
  teste.tentativas++;
  bool sucesso = mqtt.publish(TOPICO_DADOS, teste.payload);
  if (sucesso) {
    if (teste.publicacoes == 0) teste.primeiroEnvioMs = teste.ultimaTentativaMs;
    teste.publicacoes++;
  }
  Serial.printf("[TESTE] SINTETICO | execucao=%s | %s | medicao=%u/%u | posicao=%u/%u | seq=%lu | "
                "T=%.1f C | UR=%.1f %% | CO2 SIMULADO=%d ppm | LED esperado=%s efetivo=%s | "
                "publish=%s | tentativa=%u | chamada publish=%lu ms\n",
                teste.id, cenario.id, medicao, MEDICOES_POR_CENARIO, teste.confirmadas + 1, TOTAL_TESTE,
                (unsigned long)teste.seq, cenario.temperatura, cenario.umidade, cenario.co2Simulado,
                cenario.ledEsperado ? "ON" : "OFF", ledLigado ? "ON" : "OFF",
                sucesso ? "OK" : "FALHOU", teste.tentativas, millis() - teste.ultimaTentativaMs);
}

void tratarComandoSerial(String comando) {
  comando.trim();
  comando.toUpperCase();
  if (comando == "TESTE_AUTOMATICO") {
    if (teste.ativa) {
      Serial.printf("[TESTE] Ja em andamento | execucao=%s | %u/%u confirmadas\n",
                    teste.id, teste.confirmadas, TOTAL_TESTE);
      return;
    }
    if (desempenho.led.numero > 0) modoLed = "AUTO";
    desempenho = {};
    modoOperacao = TESTE_AUTOMATICO;
    ultimaSequenciaAguardandoAck = 0;
    teste = {};
    teste.ativa = true;
    teste.ultimaTentativaMs = millis() - INTERVALO_TESTE_MS;
    snprintf(teste.id, sizeof(teste.id), "%08lx%08lx%08lx%08lx",
             (unsigned long)(uint32_t)ESP.getEfuseMac(), (unsigned long)esp_random(),
             (unsigned long)esp_random(), (unsigned long)esp_random());
    Serial.printf("[TESTE] INICIADO | execucao=%s | %u medicoes SINTETICAS | intervalo=%lu ms | aguarda MQTT e ACK do receiver.py\n",
                  teste.id, TOTAL_TESTE, INTERVALO_TESTE_MS);
  } else if (comando == "PARAR") {
    if (teste.ativa) pararTeste("INTERROMPIDO pelo operador");
    else Serial.println("[TESTE] Nenhuma execucao em andamento.");
  } else if (comando == "NORMAL") {
    if (teste.ativa) pararTeste("INTERROMPIDO pelo operador");
    modoOperacao = NORMAL;
    Serial.println("[MODO] NORMAL | leituras do DHT22 virtual e do potenciometro.");
  } else if (comando == "MEDIR FIM") {
    if (desempenho.led.numero > 0) modoLed = "AUTO";
    desempenho = {};
    Serial.println("[PERF] Instrumentacao encerrada.");
  } else if (comando.startsWith("MEDIR ") && modoOperacao == NORMAL && comando.length() == 18) {
    for (unsigned int i = 6; i < comando.length(); i++) {
      if (!isxdigit((unsigned char)comando[i])) return;
    }
    if (desempenho.led.numero > 0) modoLed = "AUTO";
    desempenho = {};
    comando.substring(6).toCharArray(desempenho.id, sizeof(desempenho.id));
    Serial.printf("[PERF] Armado | execucao=%s | DHT22 e potenciometro no modo NORMAL\n", desempenho.id);
  } else if (comando.length() > 0) {
    Serial.println("[MODO] Comandos do serial: TESTE_AUTOMATICO, PARAR, NORMAL, MEDIR ID, MEDIR FIM.");
  }
}

void lerComandosSerial() {
  static char linha[32];
  static size_t tamanho = 0;
  static bool excedeu = false;
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\n' || c == '\r') {
      linha[tamanho] = '\0';
      if (!excedeu && tamanho > 0) tratarComandoSerial(String(linha));
      tamanho = 0;
      excedeu = false;
    } else if (tamanho < sizeof(linha) - 1) {
      linha[tamanho++] = c;
    } else {
      excedeu = true;
    }
  }
}

void realizarLeituraEPublicar() {
  bool ensaioAtivo = desempenho.id[0] != '\0';
  unsigned long inicioLeitura = millis();
  TempAndHumidity medicao = dht.getTempAndHumidity();
  int64_t detectadoDhtUs = ensaioAtivo ? esp_timer_get_time() : 0;
  int adc = analogRead(PIN_POT_CO2_SIMULADO);
  int64_t detectadoAdcUs = ensaioAtivo ? esp_timer_get_time() : 0;
  int co2SimuladoPpm = 400 + (int)round((adc / 4095.0) * 1600.0);
  unsigned long tempoLeituraMs = millis() - inicioLeitura;

  if (dht.getStatus() != DHTesp::ERROR_NONE ||
      isnan(medicao.temperature) || isnan(medicao.humidity)) {
    Serial.printf("[SENSOR] Falha na leitura do DHT22. GPIO=%d | DHTesp=%s\n",
                  PIN_DHT, dht.getStatusString());
    return;
  }
  totalLeituras++;
  somaLeituraMs += tempoLeituraMs;
  atualizarLed(co2SimuladoPpm);
  Serial.printf("[SENSORES] Temperatura=%.1f C | Umidade=%.1f %% | CO2 SIMULADO=%d ppm | LED=%s\n",
                medicao.temperature, medicao.humidity, co2SimuladoPpm, ledLigado ? "ON" : "OFF");

  if (!mqtt.connected()) { Serial.println("[MQTT] Sem conexao, mensagem nao publicada."); return; }
  numeroSequencia++;
  char campos[190] = "";
  SondaSensor& sensor = desempenho.sensor;
  const SondaLed& led = desempenho.led;
  if (ensaioAtivo && sensor.seq && detectadoAdcUs - sensor.envioUs >= 8000000) {
    Serial.printf("[PERF] Sem eco | id=%s:%lu\n", desempenho.id, (unsigned long)sensor.seq);
    sensor.seq = 0;
  }
  bool sondar = ensaioAtivo && !desempenho.sensoresCompletos && sensor.seq == 0;
  if (ensaioAtivo) {
    int prefixo = snprintf(campos, sizeof(campos), ",\"perf_id\":\"%s\",\"perf_sensor\":%s",
                          desempenho.id, sondar ? "true" : "false");
    if (led.aplicadoUs > 0) {
      snprintf(campos + prefixo, sizeof(campos) - prefixo, ",\"perf_led\":[%lu,%lld,%lld,%d,%d]",
               (unsigned long)led.numero, (long long)led.recebidoUs, (long long)led.aplicadoUs,
               led.anterior, led.nivel);
    }
  }
  char payload[480];
  if (!montarPayload(payload, sizeof(payload), numeroSequencia, medicao.temperature,
                     medicao.humidity, co2SimuladoPpm, tempoLeituraMs, campos)) {
    Serial.println("[MQTT] JSON excedeu o buffer.");
    return;
  }
  instanteUltimoEnvioMs = millis();
  ultimaSequenciaAguardandoAck = numeroSequencia;
  if (sondar) sensor = {numeroSequencia, detectadoDhtUs, detectadoAdcUs, esp_timer_get_time()};
  bool sucesso = mqtt.publish(TOPICO_DADOS, payload);
  unsigned long tempoChamadaPublishMs = millis() - instanteUltimoEnvioMs;
  Serial.printf("[MQTT] publish=%s | chamada publish=%lu ms | media leitura=%.1f ms\n",
    sucesso ? "OK" : "FALHOU", tempoChamadaPublishMs,
    (double)somaLeituraMs / totalLeituras);
  if (sucesso) Serial.println(payload);
  else {
    ultimaSequenciaAguardandoAck = 0;
    if (sondar) sensor.seq = 0;
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_LED_VERMELHO, OUTPUT);
  gpio_input_enable(static_cast<gpio_num_t>(PIN_LED_VERMELHO));
  pinMode(PIN_POT_CO2_SIMULADO, INPUT);
  digitalWrite(PIN_LED_VERMELHO, LOW);
  dht.setup(PIN_DHT, DHTesp::DHT22);
  // Respeita um periodo de leitura desde a inicializacao do sensor.
  ultimaLeituraMs = millis();
  mqtt.setServer(BROKER_MQTT, PORTA_MQTT);
  mqtt.setBufferSize(768);
  mqtt.setCallback(mensagemRecebida);
  Serial.println("ODS3 | ESP32 + DHT22 + CO2 SIMULADO + LED + MQTT EMQX");
  Serial.println("Atencao: potenciometro NAO mede CO2; produz valores ficticios para teste.");
  Serial.println("[MODO] NORMAL | Comandos do serial: TESTE_AUTOMATICO, PARAR, NORMAL.");
  conectarWiFi();
  conectarMQTT();
}

void loop() {
  lerComandosSerial();
  if (WiFi.status() != WL_CONNECTED) conectarWiFi();
  if (WiFi.status() == WL_CONNECTED && !mqtt.connected()) conectarMQTT();
  if (mqtt.connected()) mqtt.loop();
  if (modoOperacao == TESTE_AUTOMATICO) {
    processarTeste();
  } else if (millis() - ultimaLeituraMs >= PERIODO_LEITURA_MS) {
    ultimaLeituraMs = millis();
    realizarLeituraEPublicar();
  }
  delay(20);
}
