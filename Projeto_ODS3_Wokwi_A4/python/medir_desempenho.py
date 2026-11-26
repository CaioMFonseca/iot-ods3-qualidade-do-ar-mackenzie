"""Coleta a resposta de sensores e do LED no EMQX, em uma execução identificada."""

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic, perf_counter_ns
from uuid import uuid4

import paho.mqtt.client as mqtt

from receiver import BASE, BROKER, PORT, TOPICO_ACK, TOPICO_DADOS

TOPICO_COMANDO = BASE + "/comando/led"
AMOSTRAS = 4
PRAZO_LED_NS = 240_000_000_000


class Coleta:
    def __init__(self, identificador, arquivo):
        self.id = identificador
        self.arquivo = arquivo
        self.data_sensor = {}
        self.sensores = 0
        self.leds = 0
        self.auto = False
        self.tentativa = 0
        self.comando = None

    def registrar(self, evento, **campos):
        utc = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        registro = dict(evento=evento, execucao=self.id, utc=utc, **campos)
        self.arquivo.write(json.dumps(registro, ensure_ascii=False) + "\n")
        self.arquivo.flush()
        print(evento, json.dumps(campos, ensure_ascii=False), flush=True)

    def enviar_comando(self, cliente, ligado):
        comando = "AUTO" if self.leds == AMOSTRAS else ("OFF" if ligado else "ON")
        self.tentativa += 1
        payload = f"{comando}:{self.id}:{self.tentativa}"
        envio_ns = perf_counter_ns()
        resultado = cliente.publish(TOPICO_COMANDO, payload, qos=0, retain=False)
        self.registrar("comando_enviado", payload=payload, envio_ns=envio_ns, retorno=int(resultado.rc))
        if resultado.rc == mqtt.MQTT_ERR_SUCCESS:
            self.comando = (self.tentativa, comando, envio_ns)

    def receber_led(self, dados, agora_ns):
        if self.comando is None:
            return
        resposta = dados.get("perf_led")
        if not isinstance(resposta, list) or len(resposta) != 5 or any(type(v) is not int for v in resposta):
            return
        numero, rx_us, gpio_us, antes, nivel = resposta
        tentativa, comando, envio_ns = self.comando
        if numero != tentativa:
            return
        self.comando = None
        valores_validos = 0 < rx_us <= gpio_us and antes in (0, 1) and nivel in (0, 1)
        if comando == "AUTO":
            self.auto = valores_validos and nivel == int(dados["co2_simulado_ppm"] >= 1000)
            self.registrar("restauro_auto", tentativa=tentativa, confirmado=self.auto, gpio=nivel,
                           co2_simulado_ppm=dados["co2_simulado_ppm"], seq=dados["seq"])
            return
        if not valores_validos or nivel != (comando == "ON") or nivel == antes or agora_ns <= envio_ns:
            self.registrar("comando_sem_transicao_valida", tentativa=tentativa, retorno=resposta)
            return
        self.leds += 1
        self.registrar("medicao_led", medicao=self.leds, tentativa=tentativa, comando=comando, antes=antes,
                       gpio=nivel, comando_rx_us=rx_us, aplicado_us=gpio_us, envio_ns=envio_ns,
                       retorno_ns=agora_ns, seq_confirmacao=dados["seq"])

    def receber_dados(self, cliente, dados, agora_ns):
        if not isinstance(dados, dict) or dados.get("perf_id") != self.id or dados.get("modo") != "NORMAL":
            return
        if dados.get("dados_sinteticos") is not False or dados.get("co2_eh_simulado") is not True:
            return
        seq = dados.get("seq")
        if type(seq) is not int or not {"temperatura_c", "umidade_pct", "co2_simulado_ppm", "led_ligado"} <= dados.keys():
            return
        if dados.get("perf_sensor") and seq not in self.data_sensor:
            if self.sensores < AMOSTRAS:
                envio_ns = perf_counter_ns()
                resultado = cliente.publish(TOPICO_ACK, f"PD:{self.id}:{seq}", qos=0, retain=False)
                if resultado.rc == mqtt.MQTT_ERR_SUCCESS:
                    self.data_sensor[seq] = dados
                self.registrar("sonda_recebida", seq=seq, recebido_ns=agora_ns, eco_pedido_ns=envio_ns,
                               retorno=int(resultado.rc), payload=dados)
            else:
                cliente.publish(TOPICO_ACK, f"PF:{self.id}", qos=0, retain=False)
        self.receber_led(dados, agora_ns)
        if self.comando is not None and agora_ns - self.comando[2] >= PRAZO_LED_NS:
            self.registrar("comando_sem_confirmacao", tentativa=self.comando[0], comando=self.comando[1])
            self.comando = None
        if self.comando is None and not self.auto:
            self.enviar_comando(cliente, dados["led_ligado"])

    def receber_ack(self, cliente, payload):
        partes = payload.split(":")
        if partes[:2] != ["PS", self.id] or len(partes) != 7:
            return
        try:
            seq, dht_us, adc_us, envio_us, eco_us = map(int, partes[2:])
        except ValueError:
            return
        dados = self.data_sensor.pop(seq, None)
        if dados is None or self.sensores == AMOSTRAS:
            return
        if not 0 < dht_us <= adc_us <= envio_us <= eco_us:
            self.registrar("marcacao_sensor_invalida", payload=payload)
            return
        self.sensores += 1
        self.registrar("medicao_sensor", medicao=self.sensores, seq=seq, dht_us=dht_us, adc_us=adc_us,
                       envio_us=envio_us, eco_us=eco_us, temperatura_c=dados["temperatura_c"],
                       umidade_pct=dados["umidade_pct"], co2_simulado_ppm=dados["co2_simulado_ppm"])
        if self.sensores == AMOSTRAS:
            cliente.publish(TOPICO_ACK, f"PF:{self.id}", qos=0, retain=False)

    def ao_receber(self, cliente, _, mensagem):
        agora_ns = perf_counter_ns()
        if mensagem.retain:
            return
        try:
            payload = mensagem.payload.decode("utf8")
            if mensagem.topic == TOPICO_DADOS:
                self.receber_dados(cliente, json.loads(payload), agora_ns)
            elif mensagem.topic == TOPICO_ACK:
                self.receber_ack(cliente, payload)
        except (UnicodeError, json.JSONDecodeError):
            pass

    @property
    def completa(self):
        return self.sensores == self.leds == AMOSTRAS and self.auto


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id", help="12 caracteres hexadecimais novos, usados também no Monitor Serial")
    parser.add_argument("saida", type=Path, help="novo arquivo JSONL para a evidência bruta")
    parser.add_argument("--timeout", type=float, default=2400, help="limite total em segundos de parede")
    args = parser.parse_args()
    identificador = args.id.upper()
    if not re.fullmatch(r"[0-9A-F]{12}", identificador) or args.timeout <= 0:
        parser.error("informe um ID hexadecimal de 12 caracteres e timeout positivo")

    with args.saida.open("x", encoding="utf8") as arquivo:
        coleta = Coleta(identificador, arquivo)
        cliente = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"ods3-perf-{uuid4().hex[:12]}")

        def conectar(client, _, flags, codigo, propriedades):
            if not codigo.is_failure:
                client.subscribe([(TOPICO_DADOS, 0), (TOPICO_ACK, 0)])

        def inscrito(client, _, mid, codigos, propriedades):
            if len(codigos) == 2 and not any(c.is_failure for c in codigos):
                coleta.registrar("inscricao_confirmada", broker=f"{BROKER}:{PORT}",
                                  comando_serial=f"MEDIR {identificador}")

        cliente.on_connect = conectar
        cliente.on_subscribe = inscrito
        cliente.on_message = coleta.ao_receber
        cliente.connect(BROKER, PORT, keepalive=60)
        limite = monotonic() + args.timeout
        try:
            while not coleta.completa and monotonic() < limite:
                if cliente.loop(timeout=0.5) != mqtt.MQTT_ERR_SUCCESS:
                    coleta.registrar("conexao_coletor_interrompida")
                    break
        finally:
            cliente.disconnect()
            coleta.registrar("fim_coleta", sensores=coleta.sensores, led=coleta.leds, auto=coleta.auto)
        if not coleta.completa:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
