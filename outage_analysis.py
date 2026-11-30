"""Análisis no invasivo de reportes Tuya: correlaciones, no diagnósticos causales."""
from datetime import datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Santiago")
WATCHED = ("cur_power", "cur_voltage", "cur_current", "fault", "switch_1")
SCALE = {"cur_power": 10.0, "cur_voltage": 10.0, "cur_current": 1000.0}

def to_number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (ValueError, TypeError):
        return None

def normalize_reports(raw_logs):
    """Unifica DP con el mismo timestamp. Conserva faltantes como None."""
    times = {}
    for log in raw_logs:
        if not isinstance(log, dict) or log.get("code") not in WATCHED:
            continue
        try:
            ms = int(log["event_time"])
        except (ValueError, TypeError, KeyError):
            continue
        code = log["code"]
        row = times.setdefault(ms, {"event_time": ms})
        v = log.get("value")
        if code in SCALE:
            raw = to_number(v)
            row[code] = None if raw is None else raw / SCALE[code]
        elif code == "fault":
            row[code] = str(v) if v is not None else None
        else:
            row[code] = v
    return [times[t] for t in sorted(times)]

def analyze_outages(rows, max_context_minutes=45):
    """Detecta transiciones de reportes de potencia, NO tiempo exacto sin producir.
    
    Se informa intervalo entre reportes y, cuando procede, el máximo intervalo
    posible de duración. La telemetría sin muestras no prueba generación cero.
    """
    powers = [r for r in rows if r.get("cur_power") is not None]
    outages = []
    for i, row in enumerate(powers):
        if row["cur_power"] != 0:
            continue
        previous = powers[i - 1] if i else None
        later = next((r for r in powers[i + 1:] if r["cur_power"] > 0), None)
        # Agrupar ceros consecutivos hasta la próxima potencia positiva.
        if i and powers[i - 1]["cur_power"] == 0:
            continue
        # Cero sin medición positiva previa puede ser un evento abierto.
        start_ms = row["event_time"]
        end_ms = later["event_time"] if later else None
        def fmt(ms):
            return datetime.fromtimestamp(ms / 1000, TZ).strftime("%d/%m/%Y %H:%M:%S") if ms else "No registrado"
        sec = (end_ms - start_ms) / 1000 if end_ms is not None else None
        prev_gap = (start_ms - previous["event_time"]) / 1000 if previous else None
        next_gap = sec
        # Voltaje/corriente: solo datos del mismo timestamp, sin rellenar con el último valor.
        context = [r for r in rows if r["event_time"] >= start_ms - max_context_minutes * 60000
                   and r["event_time"] <= (end_ms or start_ms)]
        faults = [r for r in context if r.get("fault") not in (None, "", "0")]
        switches = [r for r in context if "switch_1" in r]
        zero_current = row.get("cur_current") == 0 if "cur_current" in row else None
        voltage = row.get("cur_voltage")
        outages.append({
            "Inicio (primer 0 W)": fmt(start_ms),
            "Siguiente reporte >0 W": fmt(end_ms),
            "Minutos hasta próximo reporte": round(next_gap / 60, 1) if next_gap is not None else None,
            "Potencia previa (W)": previous.get("cur_power") if previous else None,
            "Separación previa (min)": round(prev_gap / 60, 1) if prev_gap is not None else None,
            "Corriente 0 A confirmada": ("Sí" if zero_current else "No" if zero_current is False else "Sin dato"),
            "Voltaje al reportar 0 W (V)": voltage,
            "Falla no cero en contexto": ", ".join(sorted(set(r["fault"] for r in faults))) if faults else "No observada",
            "Eventos de switch_1": len(switches),
            "Advertencia": "Intervalo entre reportes; no equivale a duración exacta de falla",
        })
    return outages
