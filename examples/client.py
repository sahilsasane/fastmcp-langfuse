"""
Test client that exercises every server component to generate rich traces.

Distributed tracing
~~~~~~~~~~~~~~~~~~~
The client initialises the Langfuse SDK so it has its own OTel
TracerProvider.  Each call is wrapped in a client-side span and the
trace context is injected into the ``meta`` dict via
``inject_trace_context()``.  The server extracts this context, so
client and server spans appear as **one unified trace** in Langfuse.

Usage
~~~~~
Start the server first::

    uv run python examples/server.py

Then in another terminal::

    uv run python examples/client.py
"""

from __future__ import annotations

import asyncio
import os
import sys

from dotenv import load_dotenv

load_dotenv()

# -- Settings --------------------------------------------------------------
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))
from settings import settings  # noqa: E402

os.environ.setdefault("OTEL_SERVICE_NAME", f"{settings.service_name}-client")

# -- Langfuse SDK (before FastMCP import, enables distributed tracing) -----
from langfuse import get_client as _get_langfuse  # noqa: E402

langfuse = _get_langfuse()

# -- FastMCP imports -------------------------------------------------------
from fastmcp import Client  # noqa: E402
from fastmcp.telemetry import get_tracer, inject_trace_context  # noqa: E402

SERVER_URL = "http://localhost:8000/mcp"


async def main() -> None:
    client = Client(SERVER_URL)
    tracer = get_tracer("client")

    async with client:
        print("=" * 60)
        print("  FastMCP v3 — Telemetry Test Client")
        print("  Distributed tracing:", "on" if settings.distributed_tracing else "off")
        print("=" * 60)

        def _meta() -> dict | None:
            """Inject OTel trace context into meta for distributed tracing."""
            if settings.distributed_tracing:
                return inject_trace_context()
            return None

        # -- 1. List available tools ---------------------------------------
        tools = await client.list_tools()
        print(f"\n📦 Available tools ({len(tools)}):")
        for t in tools:
            print(f"   • {t.name}: {t.description}")

        # -- 2. Call get_weather -------------------------------------------
        with tracer.start_as_current_span("client/get_weather"):
            print("\n🌤️  Calling get_weather('Tokyo')...")
            result = await client.call_tool(
                "get_weather", {"city": "Tokyo"}, meta=_meta()
            )
            print(f"   → {result}")

        # -- 3. Call calculate ---------------------------------------------
        with tracer.start_as_current_span("client/calculate"):
            print("\n🔢 Calling calculate('(2 + 3) * 7')...")
            result = await client.call_tool(
                "calculate", {"expression": "(2 + 3) * 7"}, meta=_meta()
            )
            print(f"   → {result}")

        # -- 4. Call summarize_text ----------------------------------------
        long_text = (
            "OpenTelemetry is an open-source observability framework for "
            "generating, collecting, and exporting telemetry data such as "
            "traces, metrics, and logs. It provides vendor-neutral APIs and "
            "SDKs that enable developers to instrument their applications "
            "without being locked into any specific backend. FastMCP v3 "
            "ships with native OpenTelemetry instrumentation, creating "
            "spans for every tool call, resource read, and prompt render."
        )
        with tracer.start_as_current_span("client/summarize_text"):
            print("\n📝 Calling summarize_text (max_words=15)...")
            result = await client.call_tool(
                "summarize_text",
                {"text": long_text, "max_words": 15},
                meta=_meta(),
            )
            print(f"   → {result}")

        # -- 5. Call error_demo (expect failure) ---------------------------
        with tracer.start_as_current_span("client/error_demo"):
            print("\n💥 Calling error_demo (intentional failure)...")
            try:
                result = await client.call_tool("error_demo", {}, meta=_meta())
                print(f"   → {result}")
            except Exception as exc:
                print(f"   → Error (expected): {exc}")

        # -- 6. Simulated LLM call (cost tracking) ------------------------
        if settings.cost_tracking:
            with tracer.start_as_current_span("client/simulated_llm_call"):
                print("\n🤖 Calling simulated_llm_call...")
                result = await client.call_tool(
                    "simulated_llm_call",
                    {
                        "prompt_text": "Explain quantum computing in simple terms",
                        "model": "gpt-4o",
                    },
                    meta=_meta(),
                )
                print(f"   → {result}")

        # -- 7. Submit feedback (user feedback) ----------------------------
        if settings.user_feedback:
            with tracer.start_as_current_span("client/submit_feedback"):
                print("\n⭐ Submitting feedback score...")
                result = await client.call_tool(
                    "submit_feedback",
                    {
                        "score_name": "helpfulness",
                        "score_value": 0.9,
                        "comment": "Weather data was accurate and fast",
                    },
                    meta=_meta(),
                )
                print(f"   → {result}")

        # -- 8. Read resources ---------------------------------------------
        with tracer.start_as_current_span("client/read_server_info"):
            print("\n📄 Reading resource config://server-info ...")
            result = await client.read_resource(
                "config://server-info", meta=_meta()
            )
            print(f"   → {result}")

        with tracer.start_as_current_span("client/read_city_data"):
            print("\n📄 Reading resource data://cities/paris ...")
            result = await client.read_resource(
                "data://cities/paris", meta=_meta()
            )
            print(f"   → {result}")

        # -- 9. Get prompts ------------------------------------------------
        with tracer.start_as_current_span("client/get_travel_prompt"):
            print("\n💬 Getting prompt travel_assistant(destination='Kyoto')...")
            result = await client.get_prompt(
                "travel_assistant", {"destination": "Kyoto"}, meta=_meta()
            )
            print(f"   → {result}")

        with tracer.start_as_current_span("client/get_code_review_prompt"):
            print("\n💬 Getting prompt code_reviewer(language='Rust')...")
            result = await client.get_prompt(
                "code_reviewer", {"language": "Rust"}, meta=_meta()
            )
            print(f"   → {result}")

        print("\n" + "=" * 60)
        print("  All calls complete — check Langfuse for traces!")
        print("=" * 60)

    langfuse.flush()


if __name__ == "__main__":
    asyncio.run(main())
