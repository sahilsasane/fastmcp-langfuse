"""Langfuse Datasets & Experiments benchmark runner.

Creates a weather_benchmark dataset, runs get_weather for each item, and
links traces to dataset items for comparison in the Langfuse Experiments view.

    uv run python examples/server.py
    uv run python examples/benchmark.py
"""

from __future__ import annotations

import asyncio
import os

from dotenv import load_dotenv
from fastmcp import Client
from fastmcp.telemetry import get_tracer, inject_trace_context
from langfuse import get_client
from opentelemetry.trace import format_trace_id

from settings import settings

load_dotenv()
os.environ.setdefault("OTEL_SERVICE_NAME", f"{settings.service_name}-benchmark")
langfuse = get_client()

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
    """Create the dataset and populate it with test items."""
    try:
        langfuse.get_dataset(DATASET_NAME)
    except Exception:
        langfuse.create_dataset(name=DATASET_NAME)

    for item in TEST_ITEMS:
        langfuse.create_dataset_item(
            dataset_name=DATASET_NAME,
            input={"city": item["city"]},
            expected_output={"condition": item["expected_condition"]},
        )


async def run_experiment(run_name: str) -> None:
    """Execute one experiment run against the dataset."""
    dataset = langfuse.get_dataset(DATASET_NAME)
    client = Client(SERVER_URL)
    tracer = get_tracer("benchmark")

    async with client:
        for item in dataset.items:
            city = item.input["city"]

            with tracer.start_as_current_span(f"benchmark/{city}") as span:
                span.set_attribute("langfuse.trace.tags", ["benchmark", run_name])
                span.set_attribute("langfuse.trace.metadata.dataset", DATASET_NAME)

                result = await client.call_tool(
                    "get_weather", {"city": city}, meta=inject_trace_context(),
                )
                print(f"  {city}: {result}")

                trace_id = format_trace_id(span.get_span_context().trace_id)
                item.link(trace_or_observation=None, run_name=run_name, trace_id=trace_id)


async def main() -> None:
    ensure_dataset()
    langfuse.flush()

    run_name = f"run-{os.getpid()}"
    await run_experiment(run_name)

    langfuse.flush()
    print(f"\nDone -- view at {settings.base_url}/datasets/{DATASET_NAME}")


if __name__ == "__main__":
    asyncio.run(main())
