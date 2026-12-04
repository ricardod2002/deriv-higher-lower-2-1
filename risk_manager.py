from dataclasses import dataclass
from typing import Optional
import config


@dataclass
class SessionStatus:
    closed: bool
    reason: str = ""


class RiskManager:
    def __init__(
        self,
        session_risk: float = config.RIESGO_SESION,
        session_target: float = config.META_SESION,
    ):
        self.session_risk = float(session_risk)
        self.session_target = float(session_target)
        self.pnl_session = 0.0
        self.attempt = 1
        self.stop_floor = -self.session_risk
        self.trailing_active = False
        self.total_trades = 0
        self.wins = 0
        self.losses = 0
        self.closed = False
        self.close_reason = ""

    def _update_trailing_stop(self) -> None:
        if self.session_target <= 0:
            return
        for trigger_ratio, floor_ratio in config.TRAILING_LEVELS:
            if self.pnl_session >= self.session_target * trigger_ratio:
                new_floor = round(self.session_target * floor_ratio, 2)
                if new_floor > self.stop_floor:
                    self.stop_floor = new_floor
                    self.trailing_active = True

    def check_session_status(self) -> SessionStatus:
        if self.closed:
            return SessionStatus(True, self.close_reason)

        if self.pnl_session >= self.session_target - 0.01:
            self.closed = True
            self.close_reason = "META_SESION_ALCANZADA"
            return SessionStatus(True, self.close_reason)

        remaining_buffer = self.pnl_session - self.stop_floor
        if remaining_buffer < config.MIN_STAKE:
            self.closed = True
            self.close_reason = (
                "TRAILING_STOP_ALCANZADO" if self.trailing_active else "STOP_SESION_ALCANZADO"
            )
            return SessionStatus(True, self.close_reason)

        if self.attempt > len(config.LADDER_WEIGHTS):
            self.closed = True
            self.close_reason = "ESCALERA_4_INTENTOS_AGOTADA"
            return SessionStatus(True, self.close_reason)

        return SessionStatus(False, "")

    def get_next_stake(self, net_payout_ratio: float = config.TARGET_NET_PAYOUT) -> Optional[float]:
        status = self.check_session_status()
        if status.closed:
            return None

        # 1. Stake base según escalera de 4 intentos (2:1 break-even)
        weight = config.LADDER_WEIGHTS[self.attempt - 1]
        ladder_stake = self.session_risk * weight

        # 2. Recorte cerca de la meta de sesión
        remaining_to_target = max(0.0, self.session_target - self.pnl_session)
        effective_ratio = max(net_payout_ratio, 0.1)
        target_cap_stake = remaining_to_target / effective_ratio
        stake = min(ladder_stake, target_cap_stake)

        # 3. Protección de piso (Stop de sesión o Trailing Stop)
        max_allowed_risk = max(0.0, self.pnl_session - self.stop_floor)
        stake = min(stake, max_allowed_risk)

        stake = round(stake, 2)
        if stake < config.MIN_STAKE:
            if remaining_to_target <= config.MIN_STAKE * effective_ratio:
                self.closed = True
                self.close_reason = "META_SESION_ALCANZADA"
            else:
                self.closed = True
                self.close_reason = (
                    "TRAILING_STOP_ALCANZADO" if self.trailing_active else "STOP_SESION_ALCANZADO"
                )
            return None

        return stake

    def record_trade_result(self, stake: float, won: bool, net_payout_ratio: float) -> float:
        self.total_trades += 1
        if won:
            pnl_trade = round(stake * net_payout_ratio, 2)
            self.wins += 1
            self.pnl_session = round(self.pnl_session + pnl_trade, 2)
            self.attempt = 1  # Reinicia escalera tras ganar
        else:
            pnl_trade = round(-stake, 2)
            self.losses += 1
            self.pnl_session = round(self.pnl_session + pnl_trade, 2)
            self.attempt += 1

        self._update_trailing_stop()
        self.check_session_status()
        return pnl_trade
