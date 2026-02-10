"""Test client that exercises every server component to generate rich traces.

Start the server first, then run this client:

    uv run python examples/server.py
    uv run python examples/client.py
"""

from __future__ import annotations

import asyncio
import os

from dotenv import load_dotenv
from fastmcp import Client
from fastmcp.telemetry import get_tracer, inject_trace_context
from langfuse import get_client as _get_langfuse

from settings import settings

load_dotenv()
os.environ.setdefault("OTEL_SERVICE_NAME", f"{settings.service_name}-client")
langfuse = _get_langfuse()

SERVER_URL = "http://localhost:8000/mcp"


async def main() -> None:
    client = Client(SERVER_URL)
    tracer = get_tracer("client")

    async with client:
        def _meta() -> dict | None:
            return inject_trace_context() if settings.distributed_tracing else None

        # Tools
        with tracer.start_as_current_span("client/get_weather"):
            print(await client.call_tool("get_weather", {"city": "Tokyo"}, meta=_meta()))

        with tracer.start_as_current_span("client/calculate"):
            print(await client.call_tool("calculate", {"expression": "(2 + 3) * 7"}, meta=_meta()))

        with tracer.start_as_current_span("client/summarize_text"):
            print(await client.call_tool(
                "summarize_text",
                {"text": "OpenTelemetry is an observability framework for traces metrics and logs.", "max_words": 5},
                meta=_meta(),
            ))

        with tracer.start_as_current_span("client/error_demo"):
            try:
                await client.call_tool("error_demo", {}, meta=_meta())
            except Exception as exc:
                print(f"error_demo (expected): {exc}")

        if settings.cost_tracking:
            with tracer.start_as_current_span("client/simulated_llm_call"):
                print(await client.call_tool(
                    "simulated_llm_call",
                    {"prompt_text": "Explain quantum computing", "model": "gpt-4o"},
                    meta=_meta(),
                ))

        if settings.user_feedback:
            with tracer.start_as_current_span("client/submit_feedback"):
                print(await client.call_tool(
                    "submit_feedback",
                    {"score_name": "helpfulness", "score_value": 0.9, "comment": "Great"},
                    meta=_meta(),
                ))

        # Resources
        with tracer.start_as_current_span("client/read_server_info"):
            print(await client.read_resource("config://server-info", meta=_meta()))

        with tracer.start_as_current_span("client/read_city_data"):
            print(await client.read_resource("data://cities/paris", meta=_meta()))

        # Prompts
        with tracer.start_as_current_span("client/get_travel_prompt"):
            print(await client.get_prompt("travel_assistant", {"destination": "Kyoto"}, meta=_meta()))

        with tracer.start_as_current_span("client/get_code_review_prompt"):
            print(await client.get_prompt("code_reviewer", {"language": "Rust"}, meta=_meta()))

    langfuse.flush()
    print("\nDone -- check Langfuse for traces.")


if __name__ == "__main__":
    asyncio.run(main())
