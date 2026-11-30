"""Vista Cloud de solo lectura para Tuya. No almacena secretos ni datos privados."""
from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import json

import pandas as pd
import plotly.express as px
import streamlit as st
from tuya_connector import TuyaOpenAPI

st.set_page_config(page_title="Microinversor Solar Monitor", page_icon="☀️", layout="wide")
st.title("☀️ Microinversor Solar Monitor")
st.caption("Vista Cloud · Tuya API · datos consultados bajo demanda. El historial de esta vista solo dura la sesión abierta.")

REQUIRED = ("TUYA_ACCESS_ID", "TUYA_ACCESS_SECRET", "TUYA_DEVICE_ID")
missing = [key for key in REQUIRED if not st.secrets.get(key)]
if missing:
    st.warning("Falta configurar los secretos de Tuya en Streamlit Cloud: " + ", ".join(missing))
    st.info("En la configuración de la aplicación, abre **Settings → Secrets**. Nunca agregues credenciales al repositorio.")
    st.stop()

ID = str(st.secrets["TUYA_ACCESS_ID"])
SECRET = str(st.secrets["TUYA_ACCESS_SECRET"])
DEVICE = str(st.secrets["TUYA_DEVICE_ID"])
ENDPOINT = str(st.secrets.get("TUYA_ENDPOINT", "https://openapi.tuyaus.com"))
TZ = ZoneInfo("America/Santiago")

@st.cache_resource(show_spinner=False)
def create_api(access_id: str, secret: str, endpoint: str):
    api = TuyaOpenAPI(endpoint, access_id, secret)
    auth = api.connect()
    if not isinstance(auth, dict) or not auth.get("success") or not api.is_connect():
        raise RuntimeError("No se pudo autenticar con Tuya; revisa credenciales, endpoint y restricciones de IP.")
    return api

def fetch_status() -> dict:
    api = create_api(ID, SECRET, ENDPOINT)
    url = f"/v1.0/iot-03/devices/{DEVICE}/status"
    response = api.get(url)
    if isinstance(response, dict) and response.get("code") in (1010, 1011, 1012):
        create_api.clear()
        api = create_api(ID, SECRET, ENDPOINT)
        response = api.get(url)
    if not isinstance(response, dict) or not response.get("success"):
        code = response.get("code") if isinstance(response, dict) else "?"
        raise RuntimeError(f"Consulta Tuya rechazada (código {code}). Revisa los permisos de la API.")
    values = response.get("result")
    if not isinstance(values, list):
        raise RuntimeError("Tuya no entregó datos de estado.")
    raw = {x["code"]: x.get("value") for x in values if isinstance(x, dict) and "code" in x}
    def val(key, scale):
        try:
            value = raw.get(key)
            return None if value is None or isinstance(value, bool) else float(value) / scale
        except (TypeError, ValueError):
            return None
    temp_code = str(st.secrets.get("TEMP_DP_CODE", "")).strip()
    temp_scale = float(st.secrets.get("TEMP_DP_SCALE", 1))
    # No se atribuye temperatura a una variable no identificada.
    temperature = val(temp_code, temp_scale) if temp_code and temp_scale > 0 else None
    return {
        "temperatura_c": temperature,
        "temperatura_dp": temp_code if temp_code in raw else None,
        "codigos_disponibles": sorted(raw.keys()),
        "hora": datetime.now(TZ).isoformat(),
        "potencia_w": val("cur_power", 10),
        "voltaje_v": val("cur_voltage", 10),
        "corriente_a": val("cur_current", 1000),
        "fault": raw.get("fault"),
        "energia_bruta": raw.get("add_ele"),
    }

def fetch_fault_logs(days: int) -> pd.DataFrame:
    """Recupera reportes fault desde Tuya Cloud; requiere permiso API de logs."""
    api = create_api(ID, SECRET, ENDPOINT)
    end_ms = int(datetime.now(TZ).timestamp() * 1000)
    start_ms = int((datetime.now(TZ) - timedelta(days=days)).timestamp() * 1000)
    rows = []
    cursor = ""
    for _ in range(15):  # Límite explícito de páginas y uso de API
        params = {
            "codes": "fault", "start_time": start_ms, "end_time": end_ms,
            "size": 100, "last_row_key": cursor,
        }
        response = api.get(f"/v2.0/cloud/thing/{DEVICE}/report-logs", params)
        if isinstance(response, dict) and response.get("code") in (1010, 1011, 1012):
            create_api.clear()
            api = create_api(ID, SECRET, ENDPOINT)
            response = api.get(f"/v2.0/cloud/thing/{DEVICE}/report-logs", params)
        if not isinstance(response, dict) or not response.get("success"):
            code = response.get("code") if isinstance(response, dict) else "?"
            raise RuntimeError(f"Tuya rechazó el historial de fallas (código {code}). Verifica permisos para Get Status Reporting Log.")
        result = response.get("result") or {}
        for event in result.get("logs", []):
            if event.get("code") != "fault":
                continue
            timestamp = event.get("event_time")
            if timestamp is None:
                continue
            try:
                when = datetime.fromtimestamp(int(timestamp)/1000, TZ)
            except (ValueError, TypeError, OSError, OverflowError):
                continue
            value = event.get("value")
            rows.append({
                "Fecha y hora": when.strftime("%Y-%m-%d %H:%M:%S"),
                "Código": str(value),
                "Estado": "Sin falla reportada" if value in (0, "0", None, "", False) else "Falla reportada",
            })
        more = bool(result.get("has_more"))
        next_cursor = result.get("last_row_key") or ""
        if not more or not next_cursor or next_cursor == cursor:
            break
        cursor = next_cursor
    if not rows:
        return pd.DataFrame(columns=["Fecha y hora", "Código", "Estado"])
    return pd.DataFrame(rows).drop_duplicates().sort_values("Fecha y hora", ascending=False).reset_index(drop=True)


if "historial" not in st.session_state:
    st.session_state.historial = []

@st.fragment(run_every="120s")
def mostrar():
    try:
        data = fetch_status()
    except Exception as exc:
        st.error(str(exc))
        st.caption("Si aparece un bloqueo IP, recuerda que Streamlit Cloud utiliza direcciones de salida distintas de tu hogar.")
        return

    st.success("Consulta Tuya correcta")
    st.caption("Lectura recibida: " + datetime.fromisoformat(data["hora"]).strftime("%d/%m/%Y %H:%M:%S") + " (Santiago)")
    a,b,c,d,e = st.columns(5)
    def fmt(v, digits=1):
        return "N/D" if v is None else f"{v:,.{digits}f}"
    a.metric("⚡ Potencia", fmt(data["potencia_w"]) + " W")
    b.metric("🔌 Voltaje", fmt(data["voltaje_v"]) + " V")
    c.metric("〰️ Corriente", fmt(data["corriente_a"], 3) + " A")
    d.metric("🛡️ Código de falla", str(data["fault"]))
    e.metric("🌡️ Temperatura", (fmt(data["temperatura_c"]) + " °C") if data["temperatura_c"] is not None else "No disponible")
    if data["temperatura_c"] is None:
        st.caption("Tuya no ha confirmado una variable térmica para este inversor. Configura TEMP_DP_CODE y TEMP_DP_SCALE en Secrets solo tras verificar el DP y su unidad.")
    with st.expander("Variables disponibles en la respuesta Tuya"):
        st.code(", ".join(data["codigos_disponibles"]))
    if "fault_eventos_sesion" not in st.session_state:
        st.session_state.fault_eventos_sesion = []
    if history := st.session_state.historial:
        previous = history[-1].get("fault")
        if previous != data["fault"]:
            st.session_state.fault_eventos_sesion.append({
                "Fecha y hora": datetime.fromisoformat(data["hora"]).strftime("%Y-%m-%d %H:%M:%S"),
                "Código anterior": str(previous), "Código nuevo": str(data["fault"])
            })
    if st.session_state.fault_eventos_sesion:
        with st.expander("Cambios de códigos de falla durante esta sesión"):
            st.dataframe(pd.DataFrame(st.session_state.fault_eventos_sesion), hide_index=True, use_container_width=True)

    history = st.session_state.historial
    if not history or history[-1]["hora"] != data["hora"]:
        history.append(data)
        if len(history) > 2000:
            del history[:-2000]
    frame = pd.DataFrame(history)
    if len(frame) > 1:
        frame["fecha"] = pd.to_datetime(frame["hora"])
        fig = px.line(frame, x="fecha", y="potencia_w",
                      title="Potencia durante esta sesión", labels={"fecha":"Hora","potencia_w":"Potencia (W)"})
        st.plotly_chart(fig, use_container_width=True)
        st.download_button("Descargar lecturas de esta sesión", frame.to_csv(index=False).encode("utf-8"),
                           "lecturas_sesion.csv", mime="text/csv")
    st.caption("Los datos aquí no se guardan permanentemente. La vista no calcula ahorro ni energía diaria sin un historial persistente.")
mostrar()

st.divider()
st.subheader("🛡️ Historial de códigos de error")
st.caption("Consulta los reportes reales de la variable fault almacenados por Tuya. El valor 0 se conserva como evento de recuperación. La disponibilidad depende de la retención y permisos del servicio.")
days = st.selectbox("Período a consultar", [1, 3, 7], index=1, format_func=lambda n: f"Últimos {n} día(s)")
if st.button("Consultar historial de Tuya", type="primary"):
    try:
        st.session_state.fault_logs = fetch_fault_logs(days)
        st.session_state.fault_days = days
    except Exception as exc:
        st.error(str(exc))
if "fault_logs" in st.session_state:
    logs = st.session_state.fault_logs
    if logs.empty:
        st.info("No se encontraron cambios de fault en el período seleccionado. No significa que el inversor nunca haya tenido fallas.")
    else:
        st.dataframe(logs, hide_index=True, use_container_width=True)
        st.download_button("Descargar historial de fallas (CSV)", logs.to_csv(index=False).encode("utf-8-sig"),
                           file_name="historial_fallas_tuya.csv", mime="text/csv")
