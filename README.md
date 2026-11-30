# Microinversor Solar Monitor

Monitor doméstico de generación solar para dispositivos compatibles con Tuya Cloud, desarrollado con Python, Streamlit y SQLite.

Funciones previstas: potencia, tensión, corriente, generación horaria, ahorro estimado, diagnóstico, alertas, meteorología y respaldos.

## Seguridad
Nunca publiques el archivo `.env`, la base de datos `data/`, respaldos, credenciales, identificadores de dispositivos ni claves locales. Configura las credenciales exclusivamente en tu equipo.

## Instalación
El paquete completo de código de la versión 1.8 está preparado para incorporarse al repositorio. Crea tu archivo `.env` a partir de `.env.example` y mantén el puerto 8501 restringido a tu LAN.


## Streamlit Cloud: temperatura y códigos de fallas

La aplicación `streamlit_app.py` consulta `fault` en el endpoint de estado. El botón **Consultar historial de Tuya** recupera reportes de `fault` usando `GET /v2.0/cloud/thing/{device_id}/report-logs`, con un período seleccionable de 1, 3 o 7 días. El resultado puede descargarse como CSV; la retención la determina Tuya y esta versión Cloud no almacena eventos permanentemente.

El monitor **no puede deducir una temperatura interna** a partir de `voltage_coe`, `electric_coe` o `power_coe`. Para mostrar una lectura térmica real, primero confirma el código DP y la escala del producto en Tuya API Explorer. Después agrega, opcionalmente, a los Secrets de Streamlit:

```toml
TEMP_DP_CODE = "CODIGO_DP_VERIFICADO"
TEMP_DP_SCALE = 10
```

El valor `10` es solo un ejemplo de divisor; utiliza la escala real documentada del DP. Si no existe esa variable, deja ambos secretos sin configurar y el panel mostrará **No disponible**. No publiques valores reales de Secrets.

Para el historial de errores, verifica que tu proyecto tenga autorización para **Get Status Reporting Log** de Tuya. No confundas el código de falla con un diagnóstico textual del fabricante: el valor distinto de cero indica un reporte de falla, pero su interpretación exige la tabla de códigos del dispositivo.
