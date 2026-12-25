"""
See the pieces of one real summary arrive. Calls the real Gemini, with a made-up note.

    python -m scripts.try_stream
    python -m scripts.try_stream --points 1
    python -m scripts.try_stream --stop-after 1
"""

import argparse
import asyncio
import logging
import time
from contextlib import aclosing

from app.ai.call_log import log_call
from app.ai.client import AiError, GeminiClient, connect_to_gemini
from app.ai.summary import stream_summary
from app.core.config import settings
from app.core.logging import setup_logging

NOTE = """Kal client se baat hui, login ke liye OTP use karenge, password nahi.
Friday tak API ready karni hai aur Bilal ko design bhejna hai.
Budget ka abhi final nahi hua, agle hafte dobara call hogi."""


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--points", type=int, default=3, help="the most points in the summary")
    parser.add_argument("--stop-after", type=int, help="leave after this many pieces")
    options = parser.parse_args()
    if not settings.gemini_api_key or not settings.gemini_api_key.get_secret_value():
        parser.exit(1, "Add GEMINI_API_KEY to .env first.\n")

    setup_logging("WARNING")
    logging.getLogger("app.ai.calls").setLevel("INFO")
    gemini = connect_to_gemini(settings.gemini_api_key.get_secret_value())
    ai = GeminiClient(gemini, model=settings.gemini_model, record=log_call)
    started = time.perf_counter()
    count = 0
    try:
        async with aclosing(stream_summary(ai, NOTE, max_points=options.points)) as pieces:
            async for piece in pieces:
                count += 1
                print(f"{time.perf_counter() - started:5.2f} s  {piece!r}", flush=True)
                if count == options.stop_after:
                    break
    except AiError as error:
        print(f"Failed: {error.problem}. {error}")
    finally:
        await gemini.aio.aclose()


if __name__ == "__main__":
    asyncio.run(main())
