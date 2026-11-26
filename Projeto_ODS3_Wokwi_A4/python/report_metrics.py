"""Resume as medições normais ou uma execução dos sete cenários sintéticos."""

import argparse
import csv
import sqlite3
from contextlib import closing
from pathlib import Path
from statistics import fmean

DB = Path(__file__).resolve().parent / "medicoes.db"
MEDICOES_POR_CENARIO = 5
CENARIOS = {
    "T1": (24, 50, 400, 0),
    "T2": (24, 50, 2000, 1),
    "T3": (18, 50, 400, 0),
    "T4": (30, 50, 400, 0),
    "T5": (24, 30, 400, 0),
    "T6": (24, 70, 400, 0),
    "T7": (30, 70, 2000, 1),
}
CAMPOS_AVALIADOS = ("temperatura_c", "umidade_pct", "co2_simulado_ppm", "led_ligado")
CAMPOS_CSV = (
    "id_execucao", "modo", "dados_sinteticos", "cenario", "numero_medicao", "resultado", "falhas",
    "recebido_utc", "dispositivo", "seq", "temperatura_c", "umidade_pct", "co2_simulado_ppm",
    "co2_eh_simulado", "led_esperado", "led_ligado", "temperatura_esperada_c", "umidade_esperada_pct",
    "co2_esperado_ppm", "led_esperado_do_cenario", "tempo_leitura_ms", "tempo_gravacao_ms",
    "intervalo_recebimento_ms", "uptime_ms",
)


def media(registros, campo):
    valores = [r[campo] for r in registros if r[campo] is not None]
    return f"{fmean(valores):.2f}" if valores else "—"


def imprimir_tempos(registros, sinteticos=False):
    medida = "Tempo médio de preparação dos dados sintéticos" if sinteticos else "Tempo médio de leitura no ESP32"
    print(f"{medida}: {media(registros, 'tempo_leitura_ms')} ms")
    gravacao = "Tempo médio do INSERT no SQLite" if sinteticos else "Tempo médio de gravação no SQLite"
    print(f"{gravacao}: {media(registros, 'tempo_gravacao_ms')} ms")
    print(f"Intervalo médio entre chegadas MQTT: {media(registros, 'intervalo_recebimento_ms')} ms")
    print("Para RTT fim a fim consulte o Monitor Serial do ESP32.")


def relatorio_normal(banco, tem_modo):
    filtro = "WHERE modo = 'NORMAL'" if tem_modo else ""
    registros = list(banco.execute(f"SELECT * FROM medicoes {filtro}"))
    print(f"Número de medições no modo NORMAL: {len(registros)}")
    if registros:
        imprimir_tempos(registros)
        valores = [r["co2_simulado_ppm"] for r in registros]
        print(f"CO2 fictício mínimo/máximo: {min(valores)}/{max(valores)} ppm")


def avaliar_medicao(execucao, cenario, numero, esperado, registro):
    falhas = []
    if registro is None:
        falhas.append("medição ausente")
        resultado = "AUSENTE"
    else:
        for campo, valor in zip(CAMPOS_AVALIADOS, esperado):
            if registro[campo] != valor:
                falhas.append(f"{campo} recebido {registro[campo]} esperado {valor}")
        if registro["led_esperado"] != esperado[3]:
            falhas.append("led_esperado da mensagem diverge do cenário")
        if not registro["dados_sinteticos"] or not registro["co2_eh_simulado"]:
            falhas.append("origem sintética da medição divergente")
        resultado = "REPROVADO" if falhas else "APROVADO"

    return {
        **(dict(registro) if registro is not None else {}),
        "id_execucao": execucao, "modo": "TESTE_AUTOMATICO", "cenario": cenario,
        "numero_medicao": numero, "resultado": resultado, "falhas": " | ".join(falhas),
        "temperatura_esperada_c": esperado[0], "umidade_esperada_pct": esperado[1],
        "co2_esperado_ppm": esperado[2], "led_esperado_do_cenario": esperado[3],
    }


def relatorio_automatico(banco, execucao):
    registros = list(banco.execute("""SELECT * FROM medicoes
        WHERE modo = 'TESTE_AUTOMATICO' AND id_execucao = ? ORDER BY id""", (execucao,)))
    por_medicao = {(r["cenario"], r["numero_medicao"]): r for r in registros}
    linhas = []
    cenarios_aprovados = 0
    print(f"Execução {execucao} | valores sintéticos")
    for cenario, esperado in CENARIOS.items():
        avaliacoes = [
            avaliar_medicao(execucao, cenario, numero, esperado, por_medicao.get((cenario, numero)))
            for numero in range(1, MEDICOES_POR_CENARIO + 1)
        ]
        recebidas = [a for a in avaliacoes if a["resultado"] != "AUSENTE"]
        aprovado = all(a["resultado"] == "APROVADO" for a in avaliacoes)
        cenarios_aprovados += aprovado
        status = "APROVADO" if aprovado else "REPROVADO"
        print(f"{cenario} {status} | {len(recebidas)}/{MEDICOES_POR_CENARIO} registros | "
              f"médias T={media(recebidas, 'temperatura_c')} °C, UR={media(recebidas, 'umidade_pct')}%, "
              f"CO2={media(recebidas, 'co2_simulado_ppm')} ppm")
        for avaliacao in avaliacoes:
            if avaliacao["falhas"]:
                print(f"  Medição {avaliacao['numero_medicao']} | {avaliacao['falhas']}")
        linhas.extend(avaliacoes)

    contagens = {status: sum(linha["resultado"] == status for linha in linhas)
                 for status in ("APROVADO", "REPROVADO", "AUSENTE")}
    print(f"Total de registros: {len(registros)}/{len(linhas)}")
    print(f"Cenários aprovados: {cenarios_aprovados}/{len(CENARIOS)} | reprovados: {len(CENARIOS) - cenarios_aprovados}")
    print(f"Medições aprovadas: {contagens['APROVADO']} | divergentes: {contagens['REPROVADO']} | ausentes: {contagens['AUSENTE']}")
    imprimir_tempos(registros, sinteticos=True)
    return linhas


def exportar_csv(caminho, linhas):
    with caminho.open("x", newline="", encoding="utf-8-sig") as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=CAMPOS_CSV, extrasaction="ignore")
        escritor.writeheader()
        escritor.writerows(linhas)
    print(f"CSV: {caminho.resolve()}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--automatico", "--auto", action="store_true", help="relata a execução automática mais recente")
    parser.add_argument("--execucao", help="seleciona uma execução automática pelo identificador do serial")
    parser.add_argument("--csv", type=Path, help="exporta a execução para um novo arquivo CSV")
    args = parser.parse_args()
    if not DB.exists():
        parser.exit(1, "Banco medicoes.db ausente. Execute receiver.py e a simulação primeiro.\n")

    with closing(sqlite3.connect(DB.resolve().as_uri() + "?mode=ro", uri=True)) as banco:
        banco.row_factory = sqlite3.Row
        colunas = {linha[1] for linha in banco.execute("PRAGMA table_info(medicoes)")}
        if not (args.automatico or args.execucao or args.csv):
            relatorio_normal(banco, "modo" in colunas)
            return
        if "id_execucao" not in colunas:
            parser.exit(1, "Use o receiver.py atualizado para aplicar a migração do SQLite.\n")

        execucao = args.execucao
        if not execucao:
            ultima = banco.execute("""SELECT id_execucao FROM medicoes WHERE modo = 'TESTE_AUTOMATICO'
                ORDER BY id DESC LIMIT 1""").fetchone()
            if ultima is None:
                parser.exit(1, "Nenhuma medição de teste automático registrada.\n")
            execucao = ultima["id_execucao"]
        linhas = relatorio_automatico(banco, execucao)
        if args.csv:
            try:
                exportar_csv(args.csv, linhas)
            except OSError as erro:
                parser.exit(1, f"Falha ao exportar CSV: {erro}\n")


if __name__ == "__main__":
    main()
