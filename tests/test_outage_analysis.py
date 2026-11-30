from outage_analysis import normalize_reports, analyze_outages

def test_zero_power_correlated_without_inventing_duration():
    base = 1796057076745
    logs = [
        {"event_time": base, "code": "cur_power", "value": "3078"},
        {"event_time": base, "code": "cur_voltage", "value": "2165"},
        {"event_time": base+70000, "code": "cur_power", "value": "0"},
        {"event_time": base+70000, "code": "cur_current", "value": "0"},
        {"event_time": base+70000, "code": "cur_voltage", "value": "2169"},
        {"event_time": base+1000000, "code": "cur_power", "value": "2126"},
    ]
    rows = normalize_reports(logs)
    output = analyze_outages(rows)
    assert len(output) == 1
    assert output[0]["Potencia previa (W)"] == 307.8
    assert output[0]["Corriente 0 A confirmada"] == "Sí"
    assert output[0]["Voltaje al reportar 0 W (V)"] == 216.9
    assert output[0]["Minutos hasta próximo reporte"] == 15.5
    assert output[0]["Falla no cero en contexto"] == "No observada"

def test_no_fabricated_fault_or_measures():
    logs = [{"event_time": 1796057000000, "code": "cur_power", "value": "0"}]
    results = analyze_outages(normalize_reports(logs))
    assert results[0]["Corriente 0 A confirmada"] == "Sin dato"
    assert results[0]["Voltaje al reportar 0 W (V)"] is None
    assert results[0]["Siguiente reporte >0 W"] == "No registrado"

def test_missing_timestamp_ignored():
    assert normalize_reports([{"code": "cur_power", "value": "50"}]) == []
