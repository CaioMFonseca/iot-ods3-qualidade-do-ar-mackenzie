"""Gera CSV, tabela do artigo e gráficos a partir do JSONL do ensaio MQTT."""

import argparse
import csv
import json
from pathlib import Path
from statistics import fmean

SENSORES = (
    ("Temperatura DHT22", "T", "dht_us", "temperatura_c", "°C"),
    ("Umidade DHT22", "UR", "dht_us", "umidade_pct", "%"),
    ("CO₂ fictício (potenciômetro)", "CO2", "adc_us", "co2_simulado_ppm", "ppm simulados"),
)
LED = "LED vermelho (GPIO18)"
CAMPOS = (
    "id_medicao", "execucao", "medicao", "dispositivo", "seq_mqtt", "valor", "unidade_valor",
    "duracao_ms", "media_dispositivo_ms", "metodo", "relogio", "limite_inferior_ms",
    "media_limite_inferior_ms", "comando", "gpio_anterior", "gpio_efetivo", "comando_rx_us",
    "aplicado_gpio_us", "recepcao_ate_gpio_ms", "media_recepcao_ate_gpio_ms", "pc_envio_ns",
    "pc_confirmacao_ns", "sensor_detectado_us", "sensor_antes_publish_us", "sensor_eco_us",
)


def ler_ensaio(caminho):
    with caminho.open(encoding="utf-8-sig") as entrada:
        eventos = [json.loads(linha) for linha in entrada if linha.strip()]
    ids = {e["execucao"] for e in eventos}
    if len(ids) != 1:
        raise ValueError("o JSONL deve conter exatamente uma execução")
    identificador = ids.pop()
    sensores = [e for e in eventos if e["evento"] == "medicao_sensor"]
    leds = [e for e in eventos if e["evento"] == "medicao_led"]
    for grupo, campo_id in ((sensores, "seq"), (leds, "tentativa")):
        if len(grupo) > 4 or [e["medicao"] for e in grupo] != list(range(1, len(grupo) + 1)):
            raise ValueError("numeração de amostras inválida")
        if len({e[campo_id] for e in grupo}) != len(grupo):
            raise ValueError("identificadores de amostras duplicados")
    return identificador, eventos[0]["utc"][:10], sensores, leds


def calcular_linhas(identificador, sensores, leds):
    grupos = {}
    for nome, chave, origem, campo, unidade in SENSORES:
        grupo = []
        for e in sensores:
            inicio, envio, eco = e[origem], e["envio_us"], e["eco_us"]
            if not 0 < inicio <= envio <= eco:
                raise ValueError("marcas do sensor em ordem inválida")
            grupo.append(dict(id_medicao=f"{identificador}:S{e['seq']}:{chave}", execucao=identificador,
                              medicao=e["medicao"], dispositivo=nome, seq_mqtt=e["seq"], valor=e[campo],
                              unidade_valor=unidade, duracao_ms=(eco - inicio) / 1000,
                              metodo="Limite superior: detecção até eco do assinante MQTT",
                              relogio="ESP32 simulado", limite_inferior_ms=(envio - inicio) / 1000,
                              sensor_detectado_us=inicio, sensor_antes_publish_us=envio, sensor_eco_us=eco))
        grupos[nome] = grupo
    grupos[LED] = []
    for e in leds:
        rx, gpio = e["comando_rx_us"], e["aplicado_us"]
        envio, retorno = e["envio_ns"], e["retorno_ns"]
        if not 0 < rx <= gpio or not 0 < envio < retorno or e["gpio"] == e["antes"]:
            raise ValueError("marcas ou transição do LED inválidas")
        grupos[LED].append(dict(id_medicao=f"{identificador}:L{e['tentativa']}", execucao=identificador,
                                medicao=e["medicao"], dispositivo=LED, seq_mqtt=e["seq_confirmacao"],
                                valor=e["gpio"], unidade_valor="nível lógico", duracao_ms=(retorno - envio) / 1e6,
                                metodo="Limite superior: envio MQTT até confirmação pós-GPIO",
                                relogio="PC monotônico", comando=e["comando"], gpio_anterior=e["antes"],
                                gpio_efetivo=e["gpio"], comando_rx_us=rx, aplicado_gpio_us=gpio,
                                recepcao_ate_gpio_ms=(gpio - rx) / 1000, pc_envio_ns=envio, pc_confirmacao_ns=retorno))
    for grupo in grupos.values():
        for origem, destino in (("duracao_ms", "media_dispositivo_ms"),
                                ("limite_inferior_ms", "media_limite_inferior_ms"),
                                ("recepcao_ate_gpio_ms", "media_recepcao_ate_gpio_ms")):
            if grupo and origem in grupo[0]:
                media = fmean(linha[origem] for linha in grupo)
                for linha in grupo:
                    linha[destino] = media
    return grupos


def pt(numero, casas=3):
    return f"{numero:.{casas}f}".replace(".", ",")


def faixa(linha, media=False):
    inferior = "media_limite_inferior_ms" if media else "limite_inferior_ms"
    superior = "media_dispositivo_ms" if media else "duracao_ms"
    return f"{pt(linha[inferior])} a {pt(linha[superior])}"


def tabela_artigo(identificador, grupos):
    tabela = ["# 3. Resultados — tempos de resposta", "",
              f"**Tabela 1 — Tempos do ensaio {identificador}, em milissegundos**", "",
              "| Medição | Temperatura DHT22, faixa simulada | Umidade DHT22, faixa simulada | CO₂ fictício, faixa simulada | LED, envio até confirmação (PC) | LED, recepção até GPIO (simulado) |",
              "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for n in range(4):
        sensores = [faixa(grupo[n]) if n < len(grupo) else "—" for nome, grupo in grupos.items() if nome != LED]
        led = grupos[LED][n] if n < len(grupos[LED]) else None
        atuador = [pt(led["duracao_ms"]), pt(led["recepcao_ate_gpio_ms"])] if led else ["—", "—"]
        tabela.append("| " + " | ".join([str(n + 1), *sensores, *atuador]) + " |")
    sensores = [faixa(grupo[0], media=True) if grupo else "—" for nome, grupo in grupos.items() if nome != LED]
    led = grupos[LED][0] if grupos[LED] else None
    atuador = [pt(led["media_dispositivo_ms"]), pt(led["media_recepcao_ate_gpio_ms"])] if led else ["—", "—"]
    tabela.append("| **Média** | " + " | ".join(f"**{v}**" for v in [*sensores, *atuador]) + " |")
    tabela += ["", "Fonte — Elaborada com os dados do ESP32 simulado no Wokwi, do EMQX e do coletor Python.", "",
               "Cada faixa de sensor vai da detecção até o início da publicação (extremo inferior) e da detecção até o retorno do eco de recebimento do assinante MQTT (extremo superior). Os extremos delimitam a posição do recebimento na escala do relógio virtual. Temperatura e umidade compartilham a transação DHT22. O CO₂ é um valor fictício calculado a partir do ADC do potenciômetro.", "",
               "Para o LED, a coluna do PC mede o envio até o retorno da confirmação depois do GPIO. Esse intervalo inclui o retorno MQTT e delimita superiormente o trecho envio–ação em tempo de parede. A coluna do ESP32 mede apenas a espera interna da recepção do comando à ação, em tempo simulado. Cada cálculo usa um relógio próprio.", ""]
    if grupos[LED]:
        tabela += ["**Tabela 2 — Marcas auditáveis do comando e da transição do LED**", "",
                   "| Medição | ID | Comando | Recepção ESP32 (µs) | GPIO aplicado (µs) | Nível GPIO18 |",
                   "| --- | --- | --- | ---: | ---: | --- |"]
        for e in grupos[LED]:
            tabela.append(f"| {e['medicao']} | `{e['id_medicao']}` | {e['comando']} | {e['comando_rx_us']} | "
                          f"{e['aplicado_gpio_us']} | {e['gpio_anterior']} → {e['gpio_efetivo']} |")
        tabela.append("")
    return "\n".join(tabela)


def gerar_graficos(destino, identificador, data, grupos):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    fonte = f"Fonte — Ensaio {identificador} de {data}, Wokwi/ESP32, EMQX e coletor Python."
    plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.labelcolor": "#263546", "text.color": "#172637", "figure.facecolor": "white"})
    nomes = [nome for nome in grupos if nome != LED and grupos[nome]]
    if nomes:
        fig, eixos = plt.subplots(1, len(nomes), figsize=(10.8, 4.5), sharey=True, squeeze=False)
        cores = ("#195b9a", "#1e7869", "#995708")
        for eixo, nome, cor in zip(eixos[0], nomes, cores):
            grupo = grupos[nome]
            x = [e["medicao"] for e in grupo]
            baixo = [e["limite_inferior_ms"] for e in grupo]
            alto = [e["duracao_ms"] for e in grupo]
            eixo.vlines(x, baixo, alto, color=cor, alpha=.55, linewidth=3)
            eixo.scatter(x, baixo, color=cor, marker="_", s=105, zorder=3)
            eixo.scatter(x, alto, color=cor, s=32, zorder=3)
            eixo.axhline(grupo[0]["media_dispositivo_ms"], color="#45566a", linestyle="--", linewidth=1.1)
            eixo.set(title=nome, xlabel="Medição", xticks=list(range(1, 5)), xlim=(.55, 4.45), ylim=(0, None))
            eixo.grid(axis="y", color="#e1e7ed", linewidth=.7)
        eixos[0][0].set_ylabel("Tempo simulado (ms)")
        fig.suptitle("Sensores — limites do tempo até o recebimento MQTT", fontsize=15, fontweight="bold")
        fig.legend(handles=[Line2D([], [], marker="_", linestyle="None", color="#45566a", label="Antes do publish"),
                            Line2D([], [], marker="o", linestyle="None", color="#45566a", label="Até o eco"),
                            Line2D([], [], linestyle="--", color="#45566a", label="Média dos limites superiores")],
                   loc="lower center", bbox_to_anchor=(.5, .074), ncol=3, frameon=False)
        fig.text(.06, .033, fonte, fontsize=9)
        fig.subplots_adjust(bottom=.24, top=.77, wspace=.16)
        fig.savefig(destino / "grafico_sensores.png", dpi=240)
        plt.close(fig)

    if grupo := grupos[LED]:
        fig, eixos = plt.subplots(1, 2, figsize=(10.8, 4.5))
        series = (("Envio MQTT → confirmação recebida", "Tempo de parede no PC (ms)", "duracao_ms", "#195b9a"),
                  ("Recepção no ESP32 → GPIO18", "Tempo simulado (ms)", "recepcao_ate_gpio_ms", "#1e7869"))
        for eixo, (titulo, unidade, campo, cor) in zip(eixos, series):
            posicoes = [e["medicao"] for e in grupo]
            valores = [e[campo] for e in grupo]
            eixo.bar(posicoes, valores, color=cor, width=.54, zorder=2)
            eixo.axhline(fmean(valores), linestyle="--", color="#8a4d0e", linewidth=1.3, zorder=3)
            eixo.set(title=titulo, ylabel=unidade, xlabel="Medição e comando", xticks=posicoes,
                     xticklabels=[f"{e['medicao']} · {e['comando']}" for e in grupo], ylim=(0, max(valores) * 1.17))
            eixo.grid(axis="y", color="#e1e7ed", linewidth=.7)
        fig.suptitle("LED vermelho — resposta a quatro comandos MQTT", fontsize=15, fontweight="bold")
        fig.legend(handles=[Line2D([], [], linestyle="--", color="#8a4d0e", label="Média das medições")],
                   loc="lower center", bbox_to_anchor=(.5, .075), frameon=False)
        fig.text(.06, .033, fonte, fontsize=9)
        fig.subplots_adjust(bottom=.24, top=.77, wspace=.28)
        fig.savefig(destino / "grafico_led.png", dpi=240)
        plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jsonl", type=Path)
    parser.add_argument("destino", type=Path)
    args = parser.parse_args()
    identificador, data, sensores, leds = ler_ensaio(args.jsonl)
    grupos = calcular_linhas(identificador, sensores, leds)
    if not any(grupos.values()):
        parser.error("o ensaio não contém amostras confirmadas")
    args.destino.mkdir(parents=True, exist_ok=True)
    with (args.destino / "medicoes_desempenho.csv").open("w", encoding="utf-8-sig", newline="") as arquivo:
        csv_out = csv.DictWriter(arquivo, fieldnames=CAMPOS)
        csv_out.writeheader()
        for grupo in grupos.values():
            csv_out.writerows({k: round(v, 6) if isinstance(v, float) else v for k, v in e.items()} for e in grupo)
    (args.destino / "TABELA_RESULTADOS_A4.md").write_text(tabela_artigo(identificador, grupos), encoding="utf8")
    gerar_graficos(args.destino, identificador, data, grupos)
    print(f"Execução {identificador}. {len(sensores)}/4 quadros de sensores e {len(leds)}/4 transições de LED.")


if __name__ == "__main__":
    main()
