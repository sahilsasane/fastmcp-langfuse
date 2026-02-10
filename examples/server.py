"""
FastMCP v3 server with Langfuse telemetry via OpenTelemetry.

Architecture
~~~~~~~~~~~~
FastMCP v3 ships with *native* OpenTelemetry instrumentation.  Every tool call,
resource read, and prompt render automatically creates OTel spans -- zero extra
code required on the server side.

The Langfuse Python SDK v3 is itself built on OpenTelemetry.  Calling
``get_client()`` auto-configures a TracerProvider that exports spans to Langfuse.
FastMCP then picks up that provider -- so all its auto-instrumented spans flow
straight into Langfuse with no manual exporter wiring.

Span flow:
    FastMCP auto-instruments  -->  Langfuse SDK (OTel TracerProvider)  -->  Langfuse

Langfuse enrichment (session, env, input/output, trace URLs) is handled
automatically by ``instrument(mcp)`` from the ``fastmcp_langfuse`` library.

Features are gated by env-var toggles defined in ``settings.py``.
"""

from __future__ import annotations

import json
import os
import random
import time
from datetime import datetime, timezone

# -- Load .env before anything else ----------------------------------------
from dotenv import load_dotenv

load_dotenv()

# -- Load settings (pydantic-settings reads .env too) ----------------------
from settings import settings  # noqa: E402

# -- Set OTel service name so Langfuse tags traces properly ----------------
# Must be set before the Langfuse SDK creates its TracerProvider.
os.environ.setdefault("OTEL_SERVICE_NAME", settings.service_name)

# -- Initialize Langfuse SDK -----------------------------------------------
# IMPORTANT: Must happen *before* importing FastMCP so the OTel
# TracerProvider is already registered when FastMCP initialises.
from langfuse import get_client  # noqa: E402

langfuse = get_client()

if langfuse.auth_check():
    print("✅  Langfuse SDK initialized — traces will be exported automatically")
else:
    print("⚠️  Langfuse auth check failed — check LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY")

# -- Log active settings ---------------------------------------------------
print(f"   Service name       : {settings.service_name}")
print(f"   Environment        : {settings.environment}")
print(f"   Sample rate        : {settings.sample_rate}")
print(f"   Distributed tracing: {'on' if settings.distributed_tracing else 'off'}")
print(f"   Session tracking   : {'on' if settings.session_tracking else 'off'}")
print(f"   Prompt management  : {'on' if settings.prompt_management else 'off'}")
print(f"   Cost tracking      : {'on' if settings.cost_tracking else 'off'}")
print(f"   User feedback      : {'on' if settings.user_feedback else 'off'}")
print(f"   Trace URLs         : {'on' if settings.trace_urls else 'off'}")

# -- Now import FastMCP (after Langfuse configured OTel) -------------------
from fastmcp import FastMCP  # noqa: E402
from fastmcp.telemetry import get_tracer  # noqa: E402
from opentelemetry import trace as otel_trace  # noqa: E402

# -- Import the library ----------------------------------------------------
from fastmcp_langfuse import instrument, langfuse_trace  # noqa: E402


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  SERVER INSTANCE
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

mcp = FastMCP(
    "FastMCP-v3 Telemetry Demo",
    instructions=(
        "A demo MCP server showcasing FastMCP v3 features with "
        "Langfuse observability via OpenTelemetry."
    ),
)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  Showcase: @langfuse_trace decorator (fine-grained control)
#
#  Register this handler *before* instrument() to demonstrate the
#  opt-in decorator API.  The decorator adds session/env enrichment
#  and I/O capture -- same effect as instrument(), but explicit.
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


@mcp.tool()
@langfuse_trace
def error_demo() -> str:
    """This tool always fails -- useful for testing error telemetry.

    FastMCP automatically records the exception on the OTel span with
    status=ERROR and a full stack trace, so Langfuse shows it clearly.
    """
    raise RuntimeError("Intentional error for telemetry testing")


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  instrument(mcp) -- auto-wrap ALL subsequent handlers
#
#  Bridge pydantic-settings -> LangfuseConfig via .to_langfuse_config()
#  Every @mcp.tool(), @mcp.resource(), @mcp.prompt() registered after
#  this call gets automatic Langfuse enrichment and I/O capture.
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

instrument(mcp, config=settings.to_langfuse_config())


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  TOOLS -- each call auto-creates an OTel span  `tools/call <name>`
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


@mcp.tool()
def get_weather(city: str) -> dict:
    """Get current weather for a city (simulated)."""
    tracer = get_tracer()
    with tracer.start_as_current_span("fetch_weather_api") as span:
        span.set_attribute("weather.city", city)
        time.sleep(random.uniform(0.05, 0.2))
        temp = round(random.uniform(-5, 40), 1)
        condition = random.choice(["Sunny", "Cloudy", "Rainy", "Snowy", "Windy"])
        span.set_attribute("weather.temperature_c", temp)
        span.set_attribute("weather.condition", condition)

    return {
        "city": city,
        "temperature_c": temp,
        "condition": condition,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@mcp.tool()
def calculate(expression: str) -> dict:
    """Safely evaluate a mathematical expression (e.g. '2 + 3 * 4')."""
    tracer = get_tracer()
    with tracer.start_as_current_span("safe_eval") as span:
        span.set_attribute("calc.expression", expression)
        allowed = set("0123456789+-*/().% ")
        if not all(ch in allowed for ch in expression):
            raise ValueError(
                f"Expression contains disallowed characters: {expression}"
            )
        calc_result = eval(expression)  # safe because we validated chars
        span.set_attribute("calc.result", str(calc_result))

    return {"expression": expression, "result": calc_result}


@mcp.tool()
def summarize_text(text: str, max_words: int = 50) -> dict:
    """Produce a naive word-count summary of the input text."""
    tracer = get_tracer()
    with tracer.start_as_current_span("text_processing") as span:
        words = text.split()
        span.set_attribute("text.word_count", len(words))
        span.set_attribute("text.max_words", max_words)
        truncated = " ".join(words[:max_words])
        was_truncated = len(words) > max_words
        span.set_attribute("text.was_truncated", was_truncated)

    return {
        "original_word_count": len(words),
        "summary": truncated + ("..." if was_truncated else ""),
        "was_truncated": was_truncated,
    }


# -- Cost Tracking: Simulated LLM call ------------------------------------
# The outer enrichment + I/O capture is handled by instrument().
# Only the inner llm_generation child span with cost attributes is manual.

if settings.cost_tracking:

    @mcp.tool()
    def simulated_llm_call(prompt_text: str, model: str = "gpt-4o") -> dict:
        """Simulate an LLM API call with token/cost tracking.

        Demonstrates how Langfuse captures generation-level metrics:
        model name, token usage, cost breakdown, and time-to-first-token.
        """
        tracer = get_tracer()
        with tracer.start_as_current_span("llm_generation") as span:
            span.set_attribute("langfuse.observation.type", "generation")
            span.set_attribute("langfuse.observation.model.name", model)

            ttft = round(random.uniform(0.1, 0.5), 3)
            time.sleep(ttft)
            total_time = round(random.uniform(0.5, 2.0), 3)
            time.sleep(max(0, total_time - ttft))

            input_tokens = len(prompt_text.split()) * 2
            output_tokens = random.randint(50, 300)

            span.set_attribute(
                "langfuse.observation.usage_details",
                json.dumps({
                    "input": input_tokens,
                    "output": output_tokens,
                    "total": input_tokens + output_tokens,
                }),
            )

            input_cost = round(input_tokens * 0.0000025, 6)
            output_cost = round(output_tokens * 0.00001, 6)
            span.set_attribute(
                "langfuse.observation.cost_details",
                json.dumps({
                    "input": input_cost,
                    "output": output_cost,
                    "total": round(input_cost + output_cost, 6),
                }),
            )

            span.set_attribute(
                "langfuse.observation.model.parameters",
                json.dumps({"temperature": 0.7, "max_tokens": 512}),
            )

            response_text = (
                f"This is a simulated response from {model} for the prompt: "
                f"'{prompt_text[:80]}...'. In a real scenario, this would be "
                "the actual LLM completion."
            )
            span.set_attribute("langfuse.observation.input", prompt_text[:500])
            span.set_attribute("langfuse.observation.output", response_text)

        return {
            "model": model,
            "response": response_text,
            "usage": {
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "total_tokens": input_tokens + output_tokens,
            },
            "cost": {
                "input": input_cost,
                "output": output_cost,
                "total": round(input_cost + output_cost, 6),
            },
            "latency_s": total_time,
            "ttft_s": ttft,
        }


# -- User Feedback: Score submission ---------------------------------------

if settings.user_feedback:

    @mcp.tool()
    def submit_feedback(
        score_name: str,
        score_value: float,
        comment: str = "",
        trace_id: str = "",
    ) -> dict:
        """Submit a quality score/feedback to Langfuse."""
        if trace_id:
            langfuse.create_score(
                name=score_name,
                value=score_value,
                trace_id=trace_id,
                data_type="NUMERIC",
                comment=comment or None,
            )
        else:
            langfuse.score_current_trace(
                name=score_name,
                value=score_value,
                data_type="NUMERIC",
                comment=comment or None,
            )

        return {
            "status": "ok",
            "score_name": score_name,
            "score_value": score_value,
            "trace_id": trace_id or "(current)",
        }


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  RESOURCES
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


@mcp.resource("config://server-info")
def server_info() -> str:
    """Return server metadata as JSON."""
    return json.dumps(
        {
            "name": "FastMCP-v3 Telemetry Demo",
            "version": "0.1.0",
            "fastmcp_version": "3.0.0b2",
            "telemetry": "OpenTelemetry -> Langfuse",
            "environment": settings.environment,
            "sample_rate": settings.sample_rate,
            "started_at": datetime.now(timezone.utc).isoformat(),
        },
        indent=2,
    )


@mcp.resource("data://cities/{city}")
def city_data(city: str) -> str:
    """Return fun facts about a city (simulated)."""
    facts = {
        "paris": {"population": "2.1M", "country": "France", "landmark": "Eiffel Tower"},
        "tokyo": {"population": "13.9M", "country": "Japan", "landmark": "Tokyo Tower"},
        "new_york": {"population": "8.3M", "country": "USA", "landmark": "Statue of Liberty"},
    }
    return json.dumps(
        facts.get(city.lower(), {"note": f"No data available for '{city}'"}),
        indent=2,
    )


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  PROMPTS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

_TRAVEL_ASSISTANT_FALLBACK = (
    "You are an expert travel guide for {destination}. "
    "Provide helpful, concise travel tips including must-see attractions, "
    "local cuisine recommendations, transportation advice, and cultural etiquette. "
    "Always mention the best time of year to visit."
)

_CODE_REVIEWER_FALLBACK = (
    "You are a senior {language} developer performing a thorough code review. "
    "Focus on: correctness, performance, readability, and security. "
    "Suggest concrete improvements with code examples where appropriate."
)


@mcp.prompt()
def travel_assistant(destination: str) -> str:
    """Generate a travel assistant system prompt for the given destination."""
    if settings.prompt_management:
        try:
            prompt_obj = langfuse.get_prompt(
                "travel_assistant",
                type="text",
                fallback=_TRAVEL_ASSISTANT_FALLBACK,
            )
            result = prompt_obj.compile(destination=destination)
            span = otel_trace.get_current_span()
            span.set_attribute("langfuse.observation.prompt.name", "travel_assistant")
            span.set_attribute(
                "langfuse.observation.prompt.version", prompt_obj.version
            )
        except Exception:
            result = _TRAVEL_ASSISTANT_FALLBACK.format(destination=destination)
    else:
        result = _TRAVEL_ASSISTANT_FALLBACK.format(destination=destination)

    return result


@mcp.prompt()
def code_reviewer(language: str = "Python") -> str:
    """Generate a code-review assistant prompt."""
    if settings.prompt_management:
        try:
            prompt_obj = langfuse.get_prompt(
                "code_reviewer",
                type="text",
                fallback=_CODE_REVIEWER_FALLBACK,
            )
            result = prompt_obj.compile(language=language)
            span = otel_trace.get_current_span()
            span.set_attribute("langfuse.observation.prompt.name", "code_reviewer")
            span.set_attribute(
                "langfuse.observation.prompt.version", prompt_obj.version
            )
        except Exception:
            result = _CODE_REVIEWER_FALLBACK.format(language=language)
    else:
        result = _CODE_REVIEWER_FALLBACK.format(language=language)

    return result


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  Entrypoint
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

if __name__ == "__main__":
    mcp.run(transport="streamable-http")
