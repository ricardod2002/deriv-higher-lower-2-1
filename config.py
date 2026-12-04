import os

# --- Conexión Deriv (API pública v1) ---
DERIV_WS_URL = "wss://api.derivws.com/trading/v1/options/ws/public"

# --- 10 índices sintéticos de Deriv ---
SYMBOLS = [
    "R_10", "R_25", "R_50", "R_75", "R_100",
    "1HZ10V", "1HZ25V", "1HZ50V", "1HZ75V", "1HZ100V",
]

# --- Parámetros del contrato Higher / Lower (barrera desplazada 2:1) ---
CONTRACT_HIGHER = "HIGHER"        # API v1 de Deriv: Higher con barrera positiva (+offset)
CONTRACT_LOWER = "LOWER"          # API v1 de Deriv: Lower con barrera negativa (-offset)
DURATION_MINUTES = 3              # Expiración de 3 minutos
DURATION_SECONDS = DURATION_MINUTES * 60
TARGET_NET_PAYOUT = 2.00          # Pago neto objetivo 2:1 (payout total = 3.0x stake)
PAYOUT_TOLERANCE = 0.10           # Tolerancia aceptable alrededor de 2.00x
MIN_STAKE = 0.35                  # Stake mínimo permitido por Deriv

# --- Gestión de riesgo por sesión (1:1 independiente por horario) ---
RIESGO_SESION = float(os.getenv("RIESGO_SESION", "10.0"))
META_SESION = float(os.getenv("META_SESION", str(RIESGO_SESION)))

# Escalera break-even de 4 intentos para pago neto 2:1 (suma exacta = 1.0000)
# Fórmula: w1 = 1 / (1 + 1/R)^3; w2 = w1/R; w3 = w2*(1+1/R); w4 = w3*(1+1/R)
LADDER_WEIGHTS = [0.2963, 0.1481, 0.2222, 0.3334]

# Trailing Stop de sesión: (porcentaje_de_meta_alcanzado, nuevo_piso_como_porcentaje_de_meta)
TRAILING_LEVELS = [
    (0.55, 0.00),  # Al +55% de la meta (1er win en intento 1 = +59.3%) -> piso en $0 (break-even)
    (0.80, 0.50),  # Al +80% de la meta -> piso sube a +50% de la meta
]

# --- Estrategia matemática: Higher/Lower tendencial 5 capas (velas M1) ---
CANDLE_GRANULARITY = 60           # Velas de 1 minuto (60s)
CANDLE_LOOKBACK = 100             # Velas recientes para EMA(50), ADX(14), ATR(14) y RSI(14)
EMA_FAST = 9
EMA_MID = 21
EMA_SLOW = 50
EMA_SLOPE_LOOKBACK = 5            # Pendiente de EMA(21) respecto a hace 5 velas
ADX_PERIOD = 14
ADX_MIN = 22.0                    # Fuerza tendencial mínima (y ADX subiendo)
DONCHIAN_PERIOD = 8               # Ruptura de máximo/mínimo de las últimas 8 velas
ATR_PERIOD = 14
BODY_RATIO_MIN = 0.55             # Cuerpo >= 55% del rango de la vela
CANDLE_MIN_ATR = 0.7              # Rango mínimo de la vela en múltiplos de ATR(14)
CANDLE_MAX_ATR = 1.8              # Rango máximo (evita velas clímax agotadas)
IMPULSE_MIN_ATR = 0.6             # Distancia mínima desde EMA(21) en múltiplos de ATR
IMPULSE_MAX_ATR = 2.0             # Distancia máxima desde EMA(21)
RSI_PERIOD = 14
RSI_HIGHER_MIN = 55.0
RSI_HIGHER_MAX = 74.0
RSI_LOWER_MIN = 26.0
RSI_LOWER_MAX = 45.0
SYMBOL_COOLDOWN_SECONDS = 180     # Enfriamiento por símbolo tras operar (3 min)

# --- Sesiones diarias (Hora Caracas, UTC-4) ---
CARACAS_UTC_OFFSET = -4
# Nombre de sesión -> (hora_inicio_str, hora_fin_str, max_horas_job)
# Nota: GitHub Actions corta jobs a las 6h máx., por eso el tope seguro por ejecución es 5.5h.
SESSIONS = {
    "MAÑANA": {"label": "MAÑANA (07:00-12:00)", "start": "07:00", "end": "12:00", "max_hours": 4.9},
    "TARDE":  {"label": "TARDE (14:00-19:30)",  "start": "14:00", "end": "19:30", "max_hours": 5.5},
    "NOCHE":  {"label": "NOCHE (22:00-03:30)",  "start": "22:00", "end": "03:30", "max_hours": 5.5},
}
SESSION_NAME = os.getenv("SESSION_NAME", "").strip().upper()
MAX_SESSION_HOURS = float(os.getenv("MAX_SESSION_HOURS", "0"))  # 0 = usa max_hours de la sesión

# --- Reporte a Google Sheets / Drive (Apps Script vía GitHub Secrets) ---
APPS_SCRIPT_URL = os.getenv("APPS_SCRIPT_URL", "")
APPS_SCRIPT_SECRET = os.getenv("APPS_SCRIPT_SECRET", "")
