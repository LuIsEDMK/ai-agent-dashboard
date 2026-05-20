# AI Agent Dashboard

A real-time observability dashboard for local LLM agents running via [Ollama](https://ollama.com) + PostgreSQL.

## Overview

This project has two parts:

| File | Purpose |
|------|---------|
| `agent_dashboard.py` | Streamlit dashboard — visualises runs, latency, tool usage and token consumption |
| `teste1.ipynb` | Development notebook — `AgentTracer` class, ReAct agent loop, and live test runs |

### Architecture

```
Ollama (local LLMs)
       │
       ▼
AgentTracer  ──► PostgreSQL (agente_dashboard)
                      │
                      ▼
             Streamlit Dashboard
```

**Database tables:** `agent_runs` · `spans` · `llm_calls` · `tool_calls` · `run_metrics`

## Setup

### 1. Prerequisites

- Python 3.10+
- PostgreSQL running locally
- Ollama with at least one model pulled (e.g. `ollama pull llama3.1:8b`)

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure the database

```bash
cp .env.example .env
# Edit .env and set your DB_URL
```

```env
DB_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/agente_dashboard
```

### 4. Run the dashboard

```bash
python agent_dashboard.py
```

The app opens automatically at `http://localhost:8501`.

## Dashboard features

- **KPI cards** — total runs, success rate, average latency, token consumption
- **Duration chart** — per-run latency coloured by success/error
- **Tool usage** — success vs error breakdown per tool
- **Model latency** — average + P95 per model
- **Cumulative tokens** — token spend over time
- **Run log** — filterable table with all run details

## AgentTracer (notebook)

`AgentTracer` is a lightweight tracing class that logs every LLM call, tool call and span to PostgreSQL with zero external dependencies beyond SQLAlchemy.

```python
tracer = AgentTracer(engine, agent_name="my_agent")
tracer.start_run(task_description="My task")

with tracer.span("reasoning", span_type="llm") as span_id:
    result = tracer.llm_call(span_id, model="llama3.1:8b", messages=[...])

tracer.finish_run(status="success")
```

## License

MIT
