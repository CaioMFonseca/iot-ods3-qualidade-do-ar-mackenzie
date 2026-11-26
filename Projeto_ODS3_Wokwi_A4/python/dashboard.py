"""Dashboard Streamlit do prototipo; execute: streamlit run dashboard.py."""
import sqlite3
from pathlib import Path
import pandas as pd
import streamlit as st

DB = Path(__file__).resolve().parent / "medicoes.db"
st.set_page_config(page_title="ODS 3 - Qualidade do Ar", layout="wide")
st.title("Monitoramento IoT de ambiente interno — ODS 3")
if st.button("Atualizar dados"):
    st.rerun()

if not DB.exists():
    st.warning("Banco ainda nao encontrado. Execute python receiver.py e a simulacao Wokwi.")
    st.stop()

with sqlite3.connect(DB) as conn:
    df = pd.read_sql_query("SELECT * FROM medicoes ORDER BY id ASC", conn)
if df.empty:
    st.info("Ainda nao ha medicoes para exibir.")
    st.stop()

if "modo" not in df:
    df["modo"] = "NORMAL"
modo = st.selectbox("Modo de operação", ["NORMAL", "TESTE_AUTOMATICO"])
df = df[df["modo"] == modo]
if df.empty:
    st.info("Ainda não há medições para este modo.")
    st.stop()
if modo == "TESTE_AUTOMATICO":
    execucoes = df["id_execucao"].iloc[::-1].drop_duplicates().tolist()
    execucao = st.selectbox("Execução", execucoes)
    df = df[df["id_execucao"] == execucao]
    st.caption("Temperatura, umidade e CO₂ são valores sintéticos injetados pelo firmware.")
else:
    st.caption("Temperatura e umidade do DHT22 virtual. CO₂ fictício calculado a partir do potenciômetro.")

df["recebido_utc"] = pd.to_datetime(df["recebido_utc"], utc=True)
ult = df.iloc[-1]
c1, c2, c3, c4 = st.columns(4)
c1.metric("Temperatura", f"{ult.temperatura_c:.1f} °C")
c2.metric("Umidade relativa", f"{ult.umidade_pct:.1f} %")
c3.metric("CO₂ simulado", f"{int(ult.co2_simulado_ppm)} ppm")
c4.metric("LED", "LIGADO" if ult.led_ligado else "DESLIGADO")
st.write(f"Registros: {len(df)} | ultima leitura: {ult.recebido_utc.strftime('%d/%m/%Y %H:%M:%S UTC')}")
for col, label in (("temperatura_c", "Temperatura (°C)"),
                   ("umidade_pct", "Umidade relativa (%)"),
                   ("co2_simulado_ppm", "CO₂ FICTÍCIO (ppm)")):
    st.subheader(label)
    st.line_chart(df.set_index("recebido_utc")[[col]])

st.subheader("Desempenho observado")
a, b, c = st.columns(3)
a.metric("Média da preparação sintética" if modo == "TESTE_AUTOMATICO" else "Média da leitura",
         f"{df.tempo_leitura_ms.mean():.2f} ms")
b.metric("Média da gravação SQLite", f"{df.tempo_gravacao_ms.mean():.2f} ms")
c.metric("Intervalo médio de chegadas", f"{df.intervalo_recebimento_ms.mean():.0f} ms" if len(df)>1 else "—")
st.caption("Intervalo entre chegadas nao e latencia de rede. RTT via MQTT aparece no Serial Monitor do ESP32.")
st.dataframe(df.tail(25).iloc[::-1], use_container_width=True)
