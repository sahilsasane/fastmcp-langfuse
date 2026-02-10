"""
Dataset & experiment runner -- Langfuse Datasets & Experiments.

This standalone script demonstrates Langfuse's Datasets & Experiments
capability:

  1. Creates (or reuses) a ``weather_benchmark`` dataset in Langfuse.
  2. Populates it with test items (city + expected condition).
  3. Calls ``get_weather`` on the running FastMCP server for each item.
  4. Links every resulting trace back to the dataset item so you can
     compare runs in the Langfuse "Experiments" view.

Usage
~~~~~
Start the server first::

    uv run python examples/server.py

Then run the benchmark::

    uv run python examples/benchmark.py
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

os.environ.setdefault("OTEL_SERVICE_NAME", f"{settings.service_name}-benchmark")

# -- Langfuse SDK (before FastMCP) -----------------------------------------
from langfuse import get_client  # noqa: E402

langfuse = get_client()

from fastmcp import Client  # noqa: E402
from fastmcp.telemetry import get_tracer, inject_trace_context  # noqa: E402

SERVER_URL = "http://localhost:8000/mcp"

DATASET_NAME = "weather_benchmark"

TEST_ITEMS = [
    {"city": "Tokyo", "expected_condition": "Sunny"},
    {"city": "Paris", "expected_condition": "Cloudy"},
    {"city": "New York", "expected_condition": "Rainy"},
    {"city": "Sydney", "expected_condition": "Sunny"},
    {"city": "London", "expected_condition": "Rainy"},
]


def ensure_dataset() -> None:
    """Create the dataset and its items if they don't already exist."""
    try:
        langfuse.get_dataset(DATASET_NAME)
        print(f"✅  Dataset '{DATASET_NAME}' already exists")
    except Exception:
        langfuse.create_dataset(name=DATASET_NAME)
        print(f"✅  Created dataset '{DATASET_NAME}'")

    for item in TEST_ITEMS:
        langfuse.create_dataset_item(
            dataset_name=DATASET_NAME,
            input={"city": item["city"]},
            expected_output={"condition": item["expected_condition"]},
        )
    print(f"   Added {len(TEST_ITEMS)} test items")


async def run_experiment(run_name: str) -> None:
    """Execute one experiment run against the dataset."""
    dataset = langfuse.get_dataset(DATASET_NAME)
    client = Client(SERVER_URL)

    tracer = get_tracer("benchmark")

    async with client:
        print(f"\n🔬 Running experiment: {run_name}")
        print("-" * 50)

        for item in dataset.items:
            city = item.input["city"]

            with tracer.start_as_current_span(
                f"benchmark/{city}",
            ) as span:
                span.set_attribute("langfuse.trace.tags", ["benchmark", run_name])
                span.set_attribute("langfuse.trace.metadata.dataset", DATASET_NAME)
                span.set_attribute("langfuse.trace.metadata.run_name", run_name)

                meta = inject_trace_context()

                result = await client.call_tool(
                    "get_weather",
                    {"city": city},
                    meta=meta,
                )
                print(f"   {city}: {result}")

                from opentelemetry.trace import format_trace_id

                trace_id = format_trace_id(span.get_span_context().trace_id)
                item.link(
                    trace_or_observation=None,
                    run_name=run_name,
                    trace_id=trace_id,
                )

    print(f"\n✅  Experiment '{run_name}' complete — view results in Langfuse")


async def main() -> None:
    print("=" * 60)
    print("  Langfuse Datasets & Experiments — Benchmark Runner")
    print("=" * 60)

    ensure_dataset()
    langfuse.flush()

    run_name = f"run-{os.getpid()}"
    await run_experiment(run_name)

    langfuse.flush()
    print(f"\n   Dashboard: {settings.base_url}/datasets/{DATASET_NAME}")


if __name__ == "__main__":
    asyncio.run(main())
