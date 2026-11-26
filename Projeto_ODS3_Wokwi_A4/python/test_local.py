"""Testes locais de protocolo e persistência, com banco temporário e cliente MQTT simulado."""

import csv
import io
import json
import sqlite3
import sys
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import receiver
import report_metrics


class ClienteLocal:
    def __init__(self, caminho):
        self.caminho = caminho
        self.acks = []

    def publish(self, topico, ack, qos):
        execucao, _, seq = ack.rpartition(":")
        with closing(sqlite3.connect(self.caminho)) as auditoria:
            existente = auditoria.execute(
                "SELECT 1 FROM medicoes WHERE seq = ? AND id_execucao IS ?", (int(seq), execucao or None)
            ).fetchone()
        if existente is None:
            raise AssertionError("ACK enviado antes do commit")
        self.acks.append((topico, ack, qos))
        return SimpleNamespace(rc=0)


class TesteLocal(unittest.TestCase):
    def setUp(self):
        diretorio = self.enterContext(TemporaryDirectory())
        self.caminho = Path(diretorio) / "medicoes.db"
        self.banco = receiver.abrir_banco(self.caminho)
        self.addCleanup(self.banco.close)
        self.cliente = ClienteLocal(self.caminho)
        self.estado = {"banco": self.banco, "ultimo_recebimento": None}
        self.execucao = "0123456789abcdef" * 2

    def mensagem(self, seq, **campos):
        return {"dispositivo": "esp32-ods3", "seq": seq, "temperatura_c": 24, "umidade_pct": 50,
                "co2_simulado_ppm": 400, "led_ligado": False, "tempo_leitura_ms": 6, **campos}

    def enviar(self, dados):
        saida = io.StringIO()
        with redirect_stdout(saida):
            receiver.on_message(self.cliente, self.estado, SimpleNamespace(payload=json.dumps(dados).encode()))
        return saida.getvalue()

    def sintetica(self, cenario, medicao, seq):
        t, ur, co2, led = report_metrics.CENARIOS[cenario]
        return self.mensagem(seq, modo="TESTE_AUTOMATICO", dados_sinteticos=True, id_execucao=self.execucao,
                             cenario=cenario, numero_medicao=medicao, temperatura_c=t, umidade_pct=ur,
                             co2_simulado_ppm=co2, led_ligado=led, led_esperado=led)

    def test_normal_e_reabertura_preservam_registro(self):
        self.assertIn("[DADO] NORMAL", self.enviar(self.mensagem(7)))
        self.assertEqual(self.cliente.acks, [(receiver.TOPICO_ACK, "7", 0)])
        with closing(receiver.abrir_banco(self.caminho)) as reaberto:
            self.assertEqual(reaberto.execute("SELECT seq, modo FROM medicoes").fetchall(), [(7, "NORMAL")])
            self.assertEqual(reaberto.execute("PRAGMA integrity_check").fetchone(), ("ok",))

    def test_ack_qualificado_e_reenvio(self):
        dados = self.sintetica("T1", 1, 8)
        self.enviar(dados)
        self.assertIn("[REENVIO]", self.enviar(dados))
        self.assertIn("reenvio divergente", self.enviar({**dados, "temperatura_c": 27}))
        self.assertEqual(self.cliente.acks, [(receiver.TOPICO_ACK, f"{self.execucao}:8", 0)] * 2)
        self.assertEqual(self.banco.execute("SELECT COUNT(*) FROM medicoes").fetchone(), (1,))

    def test_banco_indisponivel_nao_confirma(self):
        self.banco.execute("PRAGMA query_only = ON")
        self.assertIn("[ERRO]", self.enviar(self.mensagem(9)))
        self.assertEqual(self.cliente.acks, [])

    def test_relatorio_auto_com_sete_cenarios_e_csv(self):
        self.enviar(self.mensagem(1))
        for indice, cenario in enumerate(report_metrics.CENARIOS):
            for medicao in range(1, 6):
                self.enviar(self.sintetica(cenario, medicao, indice * 5 + medicao + 1))
        csv_final = self.caminho.with_suffix(".csv")
        saida = io.StringIO()
        with patch.object(report_metrics, "DB", self.caminho), redirect_stdout(saida):
            for opcao in ("--auto", "--automatico"):
                with patch.object(sys, "argv", ["report_metrics.py", opcao]):
                    report_metrics.main()
            with patch.object(sys, "argv", ["report_metrics.py", "--auto", "--csv", str(csv_final)]):
                report_metrics.main()
        self.assertEqual(saida.getvalue().count("Cenários aprovados: 7/7"), 3)
        with csv_final.open(encoding="utf-8-sig", newline="") as arquivo:
            linhas = list(csv.DictReader(arquivo))
        self.assertEqual(len(linhas), 35)
        self.assertEqual({r["resultado"] for r in linhas}, {"APROVADO"})
        self.assertEqual({r["id_execucao"] for r in linhas}, {self.execucao})


if __name__ == "__main__":
    unittest.main(verbosity=2)
