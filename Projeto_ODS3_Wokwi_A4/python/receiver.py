"""Recebe medições MQTT, grava no SQLite e confirma o seq ao ESP32."""

import json
import math
import re
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import paho.mqtt.client as mqtt

BROKER = "broker.emqx.io"
PORT = 1883
BASE = "mackenzie/ods3/qualidadear/projeto2026-7f82"
TOPICO_DADOS = BASE + "/medicoes"
TOPICO_ACK = BASE + "/ack"
DB = Path(__file__).resolve().parent / "medicoes.db"

CAMPOS_NOVOS = {
    "modo": "TEXT NOT NULL DEFAULT 'NORMAL'",
    "dados_sinteticos": "INTEGER NOT NULL DEFAULT 0",
    "id_execucao": "TEXT",
    "cenario": "TEXT",
    "numero_medicao": "INTEGER",
    "led_esperado": "INTEGER",
    "co2_eh_simulado": "INTEGER NOT NULL DEFAULT 1",
    "uptime_ms": "INTEGER",
}
CAMPOS_MENSAGEM = (
    "dispositivo", "seq", "temperatura_c", "umidade_pct", "co2_simulado_ppm",
    "led_ligado", "tempo_leitura_ms", *CAMPOS_NOVOS,
)


def abrir_banco(caminho):
    banco = sqlite3.connect(caminho)
    try:
        with banco:
            banco.execute("BEGIN IMMEDIATE")
            banco.execute("""CREATE TABLE IF NOT EXISTS medicoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                recebido_utc TEXT NOT NULL,
                dispositivo TEXT NOT NULL,
                seq INTEGER NOT NULL,
                temperatura_c REAL NOT NULL,
                umidade_pct REAL NOT NULL,
                co2_simulado_ppm INTEGER NOT NULL,
                led_ligado INTEGER NOT NULL,
                tempo_leitura_ms REAL NOT NULL,
                tempo_gravacao_ms REAL NOT NULL,
                intervalo_recebimento_ms REAL
            )""")
            colunas = {linha[1] for linha in banco.execute("PRAGMA table_info(medicoes)")}
            for nome, definicao in CAMPOS_NOVOS.items():
                if nome not in colunas:
                    banco.execute(f"ALTER TABLE medicoes ADD COLUMN {nome} {definicao}")
            banco.execute("""CREATE UNIQUE INDEX IF NOT EXISTS idx_medicoes_experimento
                ON medicoes (id_execucao, cenario, numero_medicao)
                WHERE modo = 'TESTE_AUTOMATICO'""")
    except sqlite3.Error:
        banco.close()
        raise
    return banco


def booleano(valor):
    if isinstance(valor, bool) or (type(valor) is int and valor in (0, 1)):
        return int(valor)
    raise ValueError("campo booleano inválido")


def normalizar_mensagem(payload):
    dados = json.loads(payload)
    if not isinstance(dados, dict):
        raise ValueError("esperado um objeto JSON")

    modo = dados.get("modo", "NORMAL")
    if modo not in ("NORMAL", "TESTE_AUTOMATICO"):
        raise ValueError("modo de operação desconhecido")
    sintetico = booleano(dados.get("dados_sinteticos", False))
    if sintetico != (modo == "TESTE_AUTOMATICO"):
        raise ValueError("dados_sinteticos incompatível com o modo")

    seq = dados["seq"]
    if type(seq) is not int or not 1 <= seq <= 0xFFFFFFFF:
        raise ValueError("seq inválido")
    co2 = dados["co2_simulado_ppm"]
    if type(co2) is not int:
        raise ValueError("co2_simulado_ppm deve ser um inteiro")
    temperatura = float(dados["temperatura_c"])
    umidade = float(dados["umidade_pct"])
    tempo_leitura = float(dados["tempo_leitura_ms"])
    if not all(map(math.isfinite, (temperatura, umidade, tempo_leitura))) or tempo_leitura < 0:
        raise ValueError("medição ou tempo de leitura inválido")

    registro = {
        "dispositivo": str(dados["dispositivo"]), "seq": seq,
        "temperatura_c": temperatura, "umidade_pct": umidade,
        "co2_simulado_ppm": co2,
        "led_ligado": booleano(dados["led_ligado"]), "tempo_leitura_ms": tempo_leitura,
        "modo": modo, "dados_sinteticos": sintetico, "id_execucao": None,
        "cenario": None, "numero_medicao": None, "led_esperado": None,
        "co2_eh_simulado": booleano(dados.get("co2_eh_simulado", True)),
        "uptime_ms": dados.get("uptime_ms"),
    }
    if registro["uptime_ms"] is not None and (
        type(registro["uptime_ms"]) is not int or registro["uptime_ms"] < 0
    ):
        raise ValueError("uptime_ms inválido")
    if modo == "TESTE_AUTOMATICO":
        execucao = dados["id_execucao"]
        cenario = dados["cenario"]
        numero = dados["numero_medicao"]
        if not isinstance(execucao, str) or not re.fullmatch(r"[0-9a-f]{32}", execucao):
            raise ValueError("identificador de execução inválido")
        if cenario not in ("T1", "T2", "T3", "T4", "T5", "T6", "T7"):
            raise ValueError("cenário inválido")
        if type(numero) is not int or not 1 <= numero <= 5:
            raise ValueError("número de medição inválido")
        registro.update(id_execucao=execucao, cenario=cenario, numero_medicao=numero,
                        led_esperado=booleano(dados["led_esperado"]))
    return registro


def gravar_medicao(banco, registro):
    campos = ", ".join(CAMPOS_MENSAGEM)
    parametros = ", ".join(f":{campo}" for campo in CAMPOS_MENSAGEM)
    with banco:
        inicio = time.perf_counter()
        cur = banco.execute(f"""INSERT INTO medicoes (
            recebido_utc, intervalo_recebimento_ms, tempo_gravacao_ms, {campos}
        ) VALUES (:recebido_utc, :intervalo_recebimento_ms, 0, {parametros})
        ON CONFLICT (id_execucao, cenario, numero_medicao)
        WHERE modo = 'TESTE_AUTOMATICO' DO NOTHING""", registro)
        # Tempo da operação INSERT. O ACK é emitido somente após o commit.
        tempo_gravacao = (time.perf_counter() - inicio) * 1000
        if cur.rowcount == 0:
            existente = banco.execute(f"""SELECT {campos} FROM medicoes
                WHERE id_execucao = :id_execucao AND cenario = :cenario
                  AND numero_medicao = :numero_medicao AND modo = 'TESTE_AUTOMATICO'""", registro).fetchone()
            if existente != tuple(registro[campo] for campo in CAMPOS_MENSAGEM):
                raise ValueError("reenvio divergente para a mesma execução, cenário e medição")
            return None
        banco.execute("UPDATE medicoes SET tempo_gravacao_ms = ? WHERE id = ?",
                      (tempo_gravacao, cur.lastrowid))
    return tempo_gravacao


def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code.is_failure:
        print(f"[MQTT] Conexão recusada | retorno={reason_code}")
        return
    print(f"[MQTT] Conectado a {BROKER}:{PORT} | retorno={reason_code}")
    client.subscribe(TOPICO_DADOS, qos=0)
    print(f"[MQTT] Escutando: {TOPICO_DADOS}")


def on_message(client, userdata, msg):
    agora = time.perf_counter()
    try:
        registro = normalizar_mensagem(msg.payload)
        chave = (registro["dispositivo"], registro["modo"], registro["id_execucao"])
        anterior = userdata["ultimo_recebimento"]
        intervalo = (agora - anterior[1]) * 1000 if anterior and anterior[0] == chave else None
        registro.update(recebido_utc=datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                        intervalo_recebimento_ms=intervalo)
        gravacao = gravar_medicao(userdata["banco"], registro)
    except (ValueError, TypeError, KeyError, OverflowError, sqlite3.Error) as erro:
        print(f"[ERRO] Medição rejeitada: {erro}")
        return

    seq = registro["seq"]
    execucao = registro["id_execucao"]
    ack = f"{execucao}:{seq}" if execucao else str(seq)
    resultado = client.publish(TOPICO_ACK, ack, qos=0)
    status_ack = "ACK enviado" if resultado.rc == mqtt.MQTT_ERR_SUCCESS else f"ACK indisponível (rc={resultado.rc})"
    if gravacao is None:
        print(f"[REENVIO] execucao={execucao} seq={seq} | {status_ack}")
        return

    userdata["ultimo_recebimento"] = (chave, agora)
    prefixo = "[DADO] NORMAL"
    if execucao:
        cenario = registro["cenario"]
        numero = registro["numero_medicao"]
        posicao = (int(cenario[1:]) - 1) * 5 + numero
        prefixo = f"[TESTE] SINTÉTICO execucao={execucao} {cenario} medicao={numero}/5 posicao={posicao:02d}/35"
    led = "ON" if registro["led_ligado"] else "OFF"
    print(f"{prefixo} {registro['recebido_utc']} seq={seq} T={registro['temperatura_c']} °C "
          f"UR={registro['umidade_pct']}% CO2_SIM={registro['co2_simulado_ppm']} ppm "
          f"LED={led} gravacao={gravacao:.2f} ms | {status_ack}")


def main():
    banco = abrir_banco(DB)
    estado = {"banco": banco, "ultimo_recebimento": None}
    cliente = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"python-ods3-{uuid4().hex[:12]}",
                          userdata=estado)
    cliente.on_connect = on_connect
    cliente.on_message = on_message
    print("Broker público de testes. Use somente dados didáticos.")
    print(f"Banco: {DB}")
    try:
        cliente.connect(BROKER, PORT, keepalive=60)
        cliente.loop_forever()
    except KeyboardInterrupt:
        print("Encerrado pelo usuário.")
    finally:
        cliente.disconnect()
        banco.close()


if __name__ == "__main__":
    main()
