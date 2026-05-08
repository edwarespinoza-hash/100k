"""
dashboard.py — Dashboard Live T-Money Sport
===========================================
Streamlit app que lee `normalized_events.jsonl` en tiempo real
y muestra una tabla con cuotas en vivo, con:
  - Resaltado verde si Profit > 0% (arbitraje)
  - Contador de eventos capturados
  - Auto-refresh cada 0.5 segundos
  - Historial de los últimos 200 eventos
"""

import json
import time
from collections import deque
from datetime import datetime
from pathlib import Path

import streamlit as st

# ── Configuración de página ───────────────────────────────────────────────────
st.set_page_config(
    page_title="T-Money Live Monitor",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="collapsed",
)

NORM_FILE  = Path("normalized_events.jsonl")
MAX_EVENTS = 200

# ── CSS premium ───────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');

html, body, [class*="css"] { font-family: 'Inter', sans-serif; }

.stApp { background: #0a0e1a; color: #e0e6ff; }

.header-box {
    background: linear-gradient(135deg, #1a1f35 0%, #0d1226 100%);
    border: 1px solid #2a3060;
    border-radius: 12px;
    padding: 20px 28px;
    margin-bottom: 20px;
    display: flex;
    align-items: center;
    gap: 16px;
}

.metric-card {
    background: #111827;
    border: 1px solid #1e2a4a;
    border-radius: 10px;
    padding: 16px 20px;
    text-align: center;
}
.metric-val { font-size: 2rem; font-weight: 700; color: #7c9eff; }
.metric-lbl { font-size: 0.75rem; color: #6b7a9a; text-transform: uppercase; letter-spacing: 1px; }

/* Tabla */
.stDataFrame { background: transparent !important; }
table { width: 100% !important; border-collapse: separate; border-spacing: 0 4px; }
thead th {
    background: #1e2a4a !important;
    color: #7c9eff !important;
    font-size: 0.72rem !important;
    text-transform: uppercase;
    letter-spacing: 0.8px;
    padding: 10px 12px !important;
    border: none !important;
}
tbody tr {
    background: #111827;
    transition: background 0.15s;
}
tbody tr:hover { background: #1a2540 !important; }
tbody td {
    padding: 8px 12px !important;
    border: none !important;
    border-bottom: 1px solid #1a2030 !important;
    font-size: 0.82rem !important;
}

.profit-pos { color: #10d97e; font-weight: 700; }
.profit-neg { color: #e05c5c; }
.pulse { animation: pulse 1.5s infinite; }
@keyframes pulse { 0%,100%{opacity:1} 50%{opacity:0.5} }
</style>
""", unsafe_allow_html=True)

# ── Header ────────────────────────────────────────────────────────────────────
st.markdown("""
<div class="header-box">
    <span style="font-size:2rem">⚡</span>
    <div>
        <h1 style="margin:0;font-size:1.4rem;font-weight:700;color:#e0e6ff">
            T-Money Sport — Monitor WS/SSE Live</h1>
        <p style="margin:0;font-size:0.8rem;color:#6b7a9a">
            Captura de cuotas en tiempo real · Filtro heartbeat activo · Reconexión automática</p>
    </div>
    <span class="pulse" style="margin-left:auto;font-size:0.75rem;color:#10d97e">● LIVE</span>
</div>
""", unsafe_allow_html=True)

# ── Estado de sesión ──────────────────────────────────────────────────────────
if "events"      not in st.session_state:
    st.session_state.events      = deque(maxlen=MAX_EVENTS)
if "seen_lines"  not in st.session_state:
    st.session_state.seen_lines  = 0
if "arb_count"   not in st.session_state:
    st.session_state.arb_count   = 0
if "total_count" not in st.session_state:
    st.session_state.total_count = 0

# ── Leer nuevos eventos ───────────────────────────────────────────────────────
def load_new_events():
    if not NORM_FILE.exists():
        return
    try:
        lines = NORM_FILE.read_text(encoding="utf-8", errors="ignore").splitlines()
    except Exception:
        return

    new_lines = lines[st.session_state.seen_lines:]
    st.session_state.seen_lines = len(lines)

    for line in new_lines:
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
            st.session_state.events.append(rec)
            st.session_state.total_count += 1
            if rec.get("profit", -99) > 0:
                st.session_state.arb_count += 1
        except json.JSONDecodeError:
            continue

load_new_events()

events = list(st.session_state.events)

# ── Métricas ──────────────────────────────────────────────────────────────────
c1, c2, c3, c4 = st.columns(4)
with c1:
    st.markdown(f"""
    <div class="metric-card">
        <div class="metric-val">{st.session_state.total_count}</div>
        <div class="metric-lbl">Frames capturados</div>
    </div>""", unsafe_allow_html=True)

with c2:
    arb_count = st.session_state.arb_count
    st.markdown(f"""
    <div class="metric-card">
        <div class="metric-val" style="color:#10d97e">{arb_count}</div>
        <div class="metric-lbl">Arbitrajes ({'Profit > 0%'})</div>
    </div>""", unsafe_allow_html=True)

with c3:
    ws_count = sum(1 for e in events if e.get("tipo") == "ws")
    st.markdown(f"""
    <div class="metric-card">
        <div class="metric-val" style="color:#f59e0b">{ws_count}</div>
        <div class="metric-lbl">Frames WebSocket</div>
    </div>""", unsafe_allow_html=True)

with c4:
    last_ts = events[-1].get("ts", 0) if events else 0
    last_upd = datetime.fromtimestamp(last_ts).strftime("%H:%M:%S") if last_ts else "—"
    st.markdown(f"""
    <div class="metric-card">
        <div class="metric-val" style="font-size:1.4rem">{last_upd}</div>
        <div class="metric-lbl">Última actualización</div>
    </div>""", unsafe_allow_html=True)

st.markdown("<br>", unsafe_allow_html=True)

# ── Toggle Modo Manual / Automático ──────────────────────────────────────────
AUTO_MODE_FILE = Path("auto_mode.json")

def get_auto_mode() -> bool:
    try:
        if AUTO_MODE_FILE.exists():
            return json.loads(AUTO_MODE_FILE.read_text(encoding="utf-8")).get("auto_mode", False)
    except Exception:
        pass
    return False

def set_auto_mode(val: bool):
    AUTO_MODE_FILE.write_text(json.dumps({"auto_mode": val}), encoding="utf-8")

current_mode = get_auto_mode()

# Status badge HTML
if current_mode:
    status_html = """
    <div style="background:linear-gradient(135deg,#065f46,#047857);border:2px solid #10d97e;
                border-radius:10px;padding:12px 20px;text-align:center;margin-bottom:10px">
        <span style="font-size:1.2rem;font-weight:700;color:#10d97e">🤖 MODO AUTOMÁTICO ACTIVADO</span><br>
        <span style="font-size:0.75rem;color:#6ee7b7">Escaneando oportunidades resaltadas automáticamente</span>
    </div>"""
else:
    status_html = """
    <div style="background:linear-gradient(135deg,#1e2a4a,#1a1f35);border:2px solid #3b4f7a;
                border-radius:10px;padding:12px 20px;text-align:center;margin-bottom:10px">
        <span style="font-size:1.2rem;font-weight:700;color:#94a3b8">🖐️ MODO MANUAL</span><br>
        <span style="font-size:0.75rem;color:#64748b">Haz clic en oportunidades manualmente desde la tabla</span>
    </div>"""

st.markdown(status_html, unsafe_allow_html=True)

mode_col1, mode_col2, mode_col3 = st.columns([1, 2, 1])
with mode_col2:
    btn_label = "⚙️ Cambiar a MODO MANUAL" if current_mode else "⚙️ Cambiar a MODO AUTOMÁTICO"
    if st.button(btn_label, key="auto_toggle", use_container_width=True,
                 help="Alterna entre modo manual y automático"):
        set_auto_mode(not current_mode)
        st.rerun()

st.markdown("<br>", unsafe_allow_html=True)

# ── Tabla de eventos ──────────────────────────────────────────────────────────
if not events:
    st.info("⏳ Esperando frames... Asegúrate de que `ws_interceptor.py` y `normalizer.py` están corriendo.")
else:
    # Construir HTML de tabla manualmente para colores custom
    rows_html = ""
    for ev in reversed(events):  # más reciente primero
        ts_str    = datetime.fromtimestamp(ev.get("ts", 0)).strftime("%H:%M:%S")
        evento    = str(ev.get("evento", "—"))[:50]
        o1        = f"{ev.get('casa_1', '—'):.2f}" if ev.get("casa_1") else "—"
        ox        = f"{ev.get('casa_x'):.2f}"      if ev.get("casa_x") else "—"
        o2        = f"{ev.get('casa_2', '—'):.2f}" if ev.get("casa_2") else "—"
        profit    = ev.get("profit", None)
        tipo      = ev.get("tipo", "ws").upper()

        if profit is not None:
            p_class = "profit-pos" if profit > 0 else "profit-neg"
            p_str   = f"<span class='{p_class}'>{profit:+.3f}%</span>"
        else:
            p_str   = "—"

        tipo_badge = (
            f"<span style='background:#1e3a5f;color:#7cc4ff;"
            f"padding:2px 7px;border-radius:4px;font-size:0.7rem'>{tipo}</span>"
        )

        rows_html += f"""
        <tr>
            <td style='color:#6b7a9a'>{ts_str}</td>
            <td>{evento}</td>
            <td style='text-align:center;color:#f3d478'>{o1}</td>
            <td style='text-align:center;color:#c084fc'>{ox}</td>
            <td style='text-align:center;color:#f3d478'>{o2}</td>
            <td style='text-align:center'>{p_str}</td>
            <td style='text-align:center'>{tipo_badge}</td>
        </tr>"""

    table_html = f"""
    <table>
        <thead>
            <tr>
                <th>Hora</th>
                <th>Evento</th>
                <th style='text-align:center'>Casa 1</th>
                <th style='text-align:center'>Casa X</th>
                <th style='text-align:center'>Casa 2</th>
                <th style='text-align:center'>Profit</th>
                <th style='text-align:center'>Tipo</th>
            </tr>
        </thead>
        <tbody>
            {rows_html}
        </tbody>
    </table>"""

    st.markdown(table_html, unsafe_allow_html=True)

# ── Raw log (expandible) ──────────────────────────────────────────────────────
st.markdown("<br>", unsafe_allow_html=True)
with st.expander("🔍 Ver frames crudos (últimos 5)"):
    raw_file = Path("raw_frames.jsonl")
    if raw_file.exists():
        lines = raw_file.read_text(encoding="utf-8", errors="ignore").splitlines()
        for line in lines[-5:]:
            st.code(line[:500], language="json")
    else:
        st.write("No hay frames capturados todavía.")

# ── Auto-refresh ──────────────────────────────────────────────────────────────
time.sleep(0.5)
st.rerun()
