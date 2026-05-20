
import os
import sys
import subprocess
import threading
import webbrowser
import time

if __name__ == "__main__" and not os.environ.get("_ST_LAUNCHED"):
    os.environ["_ST_LAUNCHED"] = "1"

    def _open_browser():
        time.sleep(1.5)
        webbrowser.open("http://localhost:8501")

    threading.Thread(target=_open_browser, daemon=True).start()
    subprocess.run([
        sys.executable, "-m", "streamlit", "run", __file__,
        "--server.headless", "true"
    ])
    sys.exit()

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
from sqlalchemy import create_engine, text
import os

# ── Config ────────────────────────────────────────────────────
st.set_page_config(
    page_title = "AI Agent Dashboard",
    page_icon  = "🤖",
    layout     = "wide"
)

st.markdown("""
<style>
    .metric-card {
        background: #1e1e2e;
        border: 1px solid #313244;
        border-radius: 12px;
        padding: 20px;
        text-align: center;
    }
    .metric-value { font-size: 2rem; font-weight: bold; color: #cdd6f4; }
    .metric-label { font-size: 0.85rem; color: #a6adc8; margin-top: 4px; }
    .success { color: #a6e3a1; }
    .error   { color: #f38ba8; }
</style>
""", unsafe_allow_html=True)

# ── Conexão ───────────────────────────────────────────────────
@st.cache_resource
def get_engine():
    url = os.getenv("DB_URL")
    if not url:
        st.error("⚠️ Set the **DB_URL** environment variable (see `.env.example`).")
        st.stop()
    return create_engine(url)

engine = get_engine()

# ── Dados ─────────────────────────────────────────────────────
@st.cache_data(ttl=30)
def load_runs():
    return pd.read_sql("""
        SELECT
            r.run_id,
            LEFT(r.task_description, 40) || '...' AS tarefa,
            r.status,
            r.duration_ms,
            r.total_tokens,
            r.started_at,
            COUNT(DISTINCT l.llm_call_id)  AS llm_calls,
            COUNT(DISTINCT t.tool_call_id) AS tool_calls,
            COALESCE(MAX(l.model_name), 'N/A') AS modelo
        FROM agent_runs r
        LEFT JOIN spans      s ON s.run_id  = r.run_id
        LEFT JOIN llm_calls  l ON l.span_id = s.span_id
        LEFT JOIN tool_calls t ON t.span_id = s.span_id
        WHERE r.status IN ('success', 'error')
        GROUP BY r.run_id, r.task_description, r.status,
                 r.duration_ms, r.total_tokens, r.started_at
        ORDER BY r.started_at DESC
    """, engine)

@st.cache_data(ttl=30)
def load_tools():
    return pd.read_sql("""
        SELECT tool_name, status, COUNT(*) AS total, AVG(duration_ms) AS avg_ms
        FROM tool_calls GROUP BY tool_name, status
    """, engine)

@st.cache_data(ttl=30)
def load_models():
    return pd.read_sql("""
        SELECT model_name,
               COUNT(*)  AS calls,
               AVG(latency_ms) AS avg_latency,
               PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY latency_ms) AS p95,
               SUM(prompt_tokens + completion_tokens) AS total_tokens
        FROM llm_calls GROUP BY model_name
    """, engine)

# ── Sidebar filtros ───────────────────────────────────────────
st.sidebar.title("🔎 Filtros")

df_runs   = load_runs()
df_tools  = load_tools()
df_models = load_models()

modelos_disponiveis = ["Todos"] + sorted(df_runs.modelo.unique().tolist())
modelo_sel = st.sidebar.selectbox("Modelo", modelos_disponiveis)

status_sel = st.sidebar.multiselect(
    "Status", ["success", "error"], default=["success", "error"])

if modelo_sel != "Todos":
    df_runs = df_runs[df_runs.modelo == modelo_sel]
df_runs = df_runs[df_runs.status.isin(status_sel)]

st.sidebar.markdown("---")
st.sidebar.metric("Runs filtrados", len(df_runs))
if st.sidebar.button("🔄 Atualizar dados"):
    st.cache_data.clear()
    st.rerun()

# ── Header ────────────────────────────────────────────────────
st.title("🤖 AI Agent Performance Dashboard")
st.caption("Monitoramento em tempo real de agentes LLM locais via Ollama + PostgreSQL")
st.divider()

# ── KPI Cards ─────────────────────────────────────────────────
total    = len(df_runs)
success  = len(df_runs[df_runs.status == "success"])
errors   = len(df_runs[df_runs.status == "error"])
taxa     = round(success / total * 100, 1) if total > 0 else 0
avg_lat  = round(df_runs.duration_ms.mean() / 1000, 2) if total > 0 else 0
tokens   = int(df_runs.total_tokens.sum())

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("🚀 Total Runs",     total)
c2.metric("✅ Sucessos",        success)
c3.metric("❌ Erros",           errors)
c4.metric("📊 Taxa Sucesso",   f"{taxa}%")
c5.metric("⏱️ Latência Média", f"{avg_lat}s")
st.divider()

# ── Gráficos principais ───────────────────────────────────────
col1, col2 = st.columns(2)

with col1:
    st.subheader("⏱️ Duração por Run")
    colors = ["#a6e3a1" if s == "success" else "#f38ba8" for s in df_runs.status]
    fig1 = go.Figure(go.Bar(
        x=list(range(len(df_runs))), y=df_runs.duration_ms,
        marker_color=colors, hovertext=df_runs.tarefa,
        hovertemplate="<b>%{hovertext}</b><br>%{y}ms<extra></extra>"
    ))
    fig1.update_layout(height=300, margin=dict(l=0,r=0,t=10,b=0),
                       paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    fig1.update_yaxes(gridcolor="rgba(128,128,128,0.15)")
    st.plotly_chart(fig1, width='stretch')

with col2:
    st.subheader("🔧 Ferramentas — Sucesso vs Erro")
    df_tp = df_tools.pivot_table(
        index="tool_name", columns="status", values="total", fill_value=0).reset_index()
    fig2 = go.Figure()
    if "success" in df_tp.columns:
        fig2.add_trace(go.Bar(x=df_tp.tool_name, y=df_tp["success"],
                              name="Sucesso", marker_color="#a6e3a1"))
    if "error" in df_tp.columns:
        fig2.add_trace(go.Bar(x=df_tp.tool_name, y=df_tp["error"],
                              name="Erro", marker_color="#f38ba8"))
    fig2.update_layout(height=300, barmode="group",
                       margin=dict(l=0,r=0,t=10,b=0),
                       paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    fig2.update_yaxes(gridcolor="rgba(128,128,128,0.15)")
    st.plotly_chart(fig2, width='stretch')

col3, col4 = st.columns(2)

with col3:
    st.subheader("🧠 Latência por Modelo (P95)")
    fig3 = go.Figure()
    fig3.add_trace(go.Bar(
        x=df_models.model_name, y=df_models.avg_latency,
        name="Média", marker_color="#89b4fa",
        error_y=dict(type="data",
                     array=(df_models.p95 - df_models.avg_latency).clip(lower=0))
    ))
    fig3.update_layout(height=300, margin=dict(l=0,r=0,t=10,b=0),
                       paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    fig3.update_yaxes(gridcolor="rgba(128,128,128,0.15)")
    st.plotly_chart(fig3, width='stretch')

with col4:
    st.subheader("📈 Tokens Acumulados")
    df_runs_ord = df_runs.sort_values("started_at")
    df_runs_ord["tokens_cum"] = df_runs_ord.total_tokens.cumsum()
    fig4 = go.Figure(go.Scatter(
        x=list(range(len(df_runs_ord))), y=df_runs_ord.tokens_cum,
        mode="lines+markers", fill="tozeroy",
        line=dict(color="#cba6f7", width=2),
        fillcolor="rgba(203,166,247,0.15)"
    ))
    fig4.update_layout(height=300, margin=dict(l=0,r=0,t=10,b=0),
                       paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    fig4.update_yaxes(gridcolor="rgba(128,128,128,0.15)")
    st.plotly_chart(fig4, width='stretch')

st.divider()

# ── Tabela detalhada ──────────────────────────────────────────
st.subheader("📋 Log de Runs")
df_display = df_runs.copy()
df_display["status"] = df_display["status"].map(
    {"success": "✅ success", "error": "❌ error"})
df_display["duration_ms"] = df_display["duration_ms"].apply(
    lambda x: f"{x:.0f}ms" if pd.notna(x) else "-")
st.dataframe(
    df_display[["tarefa","status","duration_ms","total_tokens","llm_calls","tool_calls","modelo"]],
    width='stretch', height=350
)
