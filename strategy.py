from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
import numpy as np
import config


@dataclass
class Signal:
    symbol: str
    direction: str          # "HIGHER" o "LOWER"
    entry_price: float
    candle_epoch: int
    ema_fast: float
    ema_mid: float
    ema_slow: float
    adx: float
    plus_di: float
    minus_di: float
    atr: float
    rsi: float
    impulse_atr: float      # (Close - EMA21) / ATR
    body_ratio: float
    donchian_level: float
    recent_range: float


def compute_ema(values: np.ndarray, period: int) -> np.ndarray:
    """EMA estándar inicializada con SMA de los primeros `period` valores."""
    ema = np.full(len(values), np.nan, dtype=float)
    if len(values) < period:
        return ema
    ema[period - 1] = float(np.mean(values[:period]))
    alpha = 2.0 / (period + 1.0)
    for i in range(period, len(values)):
        ema[i] = alpha * values[i] + (1.0 - alpha) * ema[i - 1]
    return ema


def compute_rsi(closes: np.ndarray, period: int = config.RSI_PERIOD) -> np.ndarray:
    """RSI de Wilder."""
    rsi = np.full(len(closes), np.nan, dtype=float)
    if len(closes) <= period:
        return rsi

    deltas = np.diff(closes)
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)

    avg_gain = float(np.mean(gains[:period]))
    avg_loss = float(np.mean(losses[:period]))

    rsi[period] = 100.0 if avg_loss == 0 else 100.0 - (100.0 / (1.0 + avg_gain / avg_loss))
    for i in range(period, len(deltas)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        rsi[i + 1] = 100.0 if avg_loss == 0 else 100.0 - (100.0 / (1.0 + avg_gain / avg_loss))
    return rsi


def compute_atr_and_adx(
    highs: np.ndarray,
    lows: np.ndarray,
    closes: np.ndarray,
    period: int = config.ADX_PERIOD,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Calcula ATR, ADX, +DI y -DI usando suavizado de Wilder."""
    n = len(closes)
    atr = np.full(n, np.nan, dtype=float)
    adx = np.full(n, np.nan, dtype=float)
    plus_di = np.full(n, np.nan, dtype=float)
    minus_di = np.full(n, np.nan, dtype=float)

    if n < period * 2 + 1:
        return atr, adx, plus_di, minus_di

    tr = np.zeros(n, dtype=float)
    plus_dm = np.zeros(n, dtype=float)
    minus_dm = np.zeros(n, dtype=float)

    for i in range(1, n):
        hl = highs[i] - lows[i]
        hc = abs(highs[i] - closes[i - 1])
        lc = abs(lows[i] - closes[i - 1])
        tr[i] = max(hl, hc, lc)

        up_move = highs[i] - highs[i - 1]
        down_move = lows[i - 1] - lows[i]
        plus_dm[i] = up_move if (up_move > down_move and up_move > 0) else 0.0
        minus_dm[i] = down_move if (down_move > up_move and down_move > 0) else 0.0

    # Suavizado inicial de Wilder
    tr_s = float(np.sum(tr[1 : period + 1]))
    pdm_s = float(np.sum(plus_dm[1 : period + 1]))
    mdm_s = float(np.sum(minus_dm[1 : period + 1]))

    dx = np.full(n, np.nan, dtype=float)
    atr[period] = tr_s / period
    if tr_s > 0:
        pdi = 100.0 * (pdm_s / tr_s)
        mdi = 100.0 * (mdm_s / tr_s)
        plus_di[period] = pdi
        minus_di[period] = mdi
        dx[period] = 100.0 * abs(pdi - mdi) / (pdi + mdi) if (pdi + mdi) > 0 else 0.0

    for i in range(period + 1, n):
        tr_s = tr_s - (tr_s / period) + tr[i]
        pdm_s = pdm_s - (pdm_s / period) + plus_dm[i]
        mdm_s = mdm_s - (mdm_s / period) + minus_dm[i]
        atr[i] = tr_s / period
        if tr_s > 0:
            pdi = 100.0 * (pdm_s / tr_s)
            mdi = 100.0 * (mdm_s / tr_s)
            plus_di[i] = pdi
            minus_di[i] = mdi
            dx[i] = 100.0 * abs(pdi - mdi) / (pdi + mdi) if (pdi + mdi) > 0 else 0.0

    first_adx_idx = period * 2 - 1
    valid_dx = dx[period : first_adx_idx + 1]
    if not np.any(np.isnan(valid_dx)):
        adx[first_adx_idx] = float(np.mean(valid_dx))
        for i in range(first_adx_idx + 1, n):
            if not np.isnan(dx[i]):
                adx[i] = (adx[i - 1] * (period - 1) + dx[i]) / period

    return atr, adx, plus_di, minus_di


class HigherLowerStrategy:
    """Estrategia de 5 capas en confluencia para Higher / Lower 2:1 en velas M1."""

    def __init__(self) -> None:
        self.last_signal_epoch: Dict[str, int] = {}

    def evaluate(
        self,
        symbol: str,
        candles: List[dict],
        live_price: float,
        current_epoch: int,
    ) -> Optional[Signal]:
        """Evalúa la última vela M1 cerrada (candles[-1]) con los 5 filtros."""
        min_needed = max(config.EMA_SLOW + config.EMA_SLOPE_LOOKBACK, config.ADX_PERIOD * 2 + 5)
        if len(candles) < min_needed:
            return None

        last_candle = candles[-1]
        candle_epoch = int(last_candle["epoch"])

        # Enfriamiento por símbolo y evitar duplicar señal en la misma vela
        prev_epoch = self.last_signal_epoch.get(symbol, 0)
        if candle_epoch <= prev_epoch or (current_epoch - prev_epoch) < config.SYMBOL_COOLDOWN_SECONDS:
            return None

        opens = np.array([float(c["open"]) for c in candles], dtype=float)
        highs = np.array([float(c["high"]) for c in candles], dtype=float)
        lows = np.array([float(c["low"]) for c in candles], dtype=float)
        closes = np.array([float(c["close"]) for c in candles], dtype=float)

        ema_f = compute_ema(closes, config.EMA_FAST)
        ema_m = compute_ema(closes, config.EMA_MID)
        ema_s = compute_ema(closes, config.EMA_SLOW)
        atr, adx, plus_di, minus_di = compute_atr_and_adx(highs, lows, closes, config.ADX_PERIOD)
        rsi = compute_rsi(closes, config.RSI_PERIOD)

        idx = len(candles) - 1
        vals = (
            ema_f[idx], ema_m[idx], ema_s[idx],
            ema_m[idx - config.EMA_SLOPE_LOOKBACK],
            atr[idx], adx[idx], adx[idx - 1],
            plus_di[idx], minus_di[idx], rsi[idx],
        )
        if any(np.isnan(v) for v in vals) or atr[idx] <= 0:
            return None

        c_open = opens[idx]
        c_high = highs[idx]
        c_low = lows[idx]
        c_close = closes[idx]
        c_range = c_high - c_low
        if c_range <= 0:
            return None

        # --- Capa 2: Fuerza tendencial real (ADX >= 22 y subiendo) ---
        if adx[idx] < config.ADX_MIN or adx[idx] <= adx[idx - 1]:
            return None

        # --- Capa 4: Calidad de vela (cuerpo sólido + tamaño sano en ATR) ---
        body_ratio = abs(c_close - c_open) / c_range
        candle_atr_ratio = c_range / atr[idx]
        if body_ratio < config.BODY_RATIO_MIN:
            return None
        if not (config.CANDLE_MIN_ATR <= candle_atr_ratio <= config.CANDLE_MAX_ATR):
            return None

        # Niveles Donchian de las últimas N velas previas
        donchian_high = float(np.max(highs[idx - config.DONCHIAN_PERIOD : idx]))
        donchian_low = float(np.min(lows[idx - config.DONCHIAN_PERIOD : idx]))
        impulse_atr = (c_close - ema_m[idx]) / atr[idx]
        recent_range = float(np.max(highs[idx - 19 : idx + 1]) - np.min(lows[idx - 19 : idx + 1]))

        direction: Optional[str] = None
        donchian_level = 0.0

        # --- Evaluación HIGHER ---
        higher_trend = (
            ema_f[idx] > ema_m[idx] > ema_s[idx]
            and ema_m[idx] > ema_m[idx - config.EMA_SLOPE_LOOKBACK]
            and plus_di[idx] > minus_di[idx]
        )
        higher_breakout = c_close > c_open and c_close > donchian_high
        higher_zone = (
            config.IMPULSE_MIN_ATR <= impulse_atr <= config.IMPULSE_MAX_ATR
            and config.RSI_HIGHER_MIN <= rsi[idx] <= config.RSI_HIGHER_MAX
        )
        if higher_trend and higher_breakout and higher_zone:
            direction = "HIGHER"
            donchian_level = donchian_high

        # --- Evaluación LOWER ---
        lower_trend = (
            ema_f[idx] < ema_m[idx] < ema_s[idx]
            and ema_m[idx] < ema_m[idx - config.EMA_SLOPE_LOOKBACK]
            and minus_di[idx] > plus_di[idx]
        )
        lower_breakout = c_close < c_open and c_close < donchian_low
        lower_zone = (
            -config.IMPULSE_MAX_ATR <= impulse_atr <= -config.IMPULSE_MIN_ATR
            and config.RSI_LOWER_MIN <= rsi[idx] <= config.RSI_LOWER_MAX
        )
        if direction is None and lower_trend and lower_breakout and lower_zone:
            direction = "LOWER"
            donchian_level = donchian_low

        if direction is None:
            return None

        self.last_signal_epoch[symbol] = current_epoch
        return Signal(
            symbol=symbol,
            direction=direction,
            entry_price=live_price,
            candle_epoch=candle_epoch,
            ema_fast=round(float(ema_f[idx]), 5),
            ema_mid=round(float(ema_m[idx]), 5),
            ema_slow=round(float(ema_s[idx]), 5),
            adx=round(float(adx[idx]), 2),
            plus_di=round(float(plus_di[idx]), 2),
            minus_di=round(float(minus_di[idx]), 2),
            atr=round(float(atr[idx]), 5),
            rsi=round(float(rsi[idx]), 2),
            impulse_atr=round(float(impulse_atr), 2),
            body_ratio=round(float(body_ratio), 2),
            donchian_level=round(donchian_level, 5),
            recent_range=recent_range,
        )
