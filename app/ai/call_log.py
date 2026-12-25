"""Writes one log line for every AI call: numbers only, never words."""

import logging
from dataclasses import asdict

from app.ai.client import AiCall

logger = logging.getLogger("app.ai.calls")


def log_call(call: AiCall) -> None:
    cost = "unknown" if call.cost_usd is None else f"${call.cost_usd:.6f}"
    logger.info(
        "%s %s: %s tokens in, %s out, cost %s, first piece %s ms, total %s ms",
        call.purpose,
        call.end,
        call.input_tokens,
        call.output_tokens,
        cost,
        call.first_piece_ms,
        call.duration_ms,
        extra=asdict(call),
    )
