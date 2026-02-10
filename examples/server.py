"""Example FastMCP server with Langfuse observability via fastmcp-langfuse."""

from __future__ import annotations

import json
import os
import random
import time
from datetime import datetime, timezone

from dotenv import load_dotenv
from fastmcp import FastMCP
from fastmcp.telemetry import get_tracer
from langfuse import get_client
from opentelemetry import trace as otel_trace

from fastmcp_langfuse import instrument, langfuse_trace
from settings import settings

# Load .env and init Langfuse before FastMCP uses the OTel provider
load_dotenv()
os.environ.setdefault("OTEL_SERVICE_NAME", settings.service_name)
langfuse = get_client()

mcp = FastMCP("FastMCP-v3 Telemetry Demo")


# -- @langfuse_trace: opt-in decorator (register before instrument) --------

@mcp.tool()
@langfuse_trace
def error_demo() -> str:
    """Always fails -- useful for testing error telemetry."""
    raise RuntimeError("Intentional error for telemetry testing")


# -- instrument(): auto-wraps all handlers registered after this call ------

instrument(mcp, config=settings.to_langfuse_config())


# -- Tools -----------------------------------------------------------------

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
            raise ValueError(f"Expression contains disallowed characters: {expression}")
        calc_result = eval(expression)
        span.set_attribute("calc.result", str(calc_result))

    return {"expression": expression, "result": calc_result}


@mcp.tool()
def summarize_text(text: str, max_words: int = 50) -> dict:
    """Produce a naive word-count summary of the input text."""
    tracer = get_tracer()
    with tracer.start_as_current_span("text_processing") as span:
        words = text.split()
        span.set_attribute("text.word_count", len(words))
        truncated = " ".join(words[:max_words])
        was_truncated = len(words) > max_words
        span.set_attribute("text.was_truncated", was_truncated)

    return {
        "original_word_count": len(words),
        "summary": truncated + ("..." if was_truncated else ""),
        "was_truncated": was_truncated,
    }


# -- Cost tracking: simulated LLM call ------------------------------------

if settings.cost_tracking:

    @mcp.tool()
    def simulated_llm_call(prompt_text: str, model: str = "gpt-4o") -> dict:
        """Simulate an LLM API call with token/cost tracking."""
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
            input_cost = round(input_tokens * 0.0000025, 6)
            output_cost = round(output_tokens * 0.00001, 6)

            span.set_attribute("langfuse.observation.usage_details", json.dumps({
                "input": input_tokens, "output": output_tokens,
                "total": input_tokens + output_tokens,
            }))
            span.set_attribute("langfuse.observation.cost_details", json.dumps({
                "input": input_cost, "output": output_cost,
                "total": round(input_cost + output_cost, 6),
            }))
            span.set_attribute("langfuse.observation.model.parameters", json.dumps({
                "temperature": 0.7, "max_tokens": 512,
            }))

            response_text = (
                f"Simulated response from {model} for: '{prompt_text[:80]}...'"
            )
            span.set_attribute("langfuse.observation.input", prompt_text[:500])
            span.set_attribute("langfuse.observation.output", response_text)

        return {
            "model": model,
            "response": response_text,
            "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens},
            "cost": {"input": input_cost, "output": output_cost,
                     "total": round(input_cost + output_cost, 6)},
            "latency_s": total_time,
            "ttft_s": ttft,
        }


# -- User feedback: score submission ---------------------------------------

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
                name=score_name, value=score_value, trace_id=trace_id,
                data_type="NUMERIC", comment=comment or None,
            )
        else:
            langfuse.score_current_trace(
                name=score_name, value=score_value,
                data_type="NUMERIC", comment=comment or None,
            )
        return {"status": "ok", "score_name": score_name, "score_value": score_value}


# -- Resources -------------------------------------------------------------

@mcp.resource("config://server-info")
def server_info() -> str:
    """Return server metadata as JSON."""
    return json.dumps({
        "name": "FastMCP-v3 Telemetry Demo",
        "version": "0.1.0",
        "environment": settings.environment,
        "started_at": datetime.now(timezone.utc).isoformat(),
    }, indent=2)


@mcp.resource("data://cities/{city}")
def city_data(city: str) -> str:
    """Return fun facts about a city (simulated)."""
    facts = {
        "paris": {"population": "2.1M", "country": "France", "landmark": "Eiffel Tower"},
        "tokyo": {"population": "13.9M", "country": "Japan", "landmark": "Tokyo Tower"},
        "new_york": {"population": "8.3M", "country": "USA", "landmark": "Statue of Liberty"},
    }
    return json.dumps(
        facts.get(city.lower(), {"note": f"No data for '{city}'"}), indent=2,
    )


# -- Prompts ---------------------------------------------------------------

_TRAVEL_PROMPT = (
    "You are an expert travel guide for {destination}. "
    "Provide helpful, concise travel tips including must-see attractions, "
    "local cuisine, transportation, and cultural etiquette."
)

_CODE_REVIEW_PROMPT = (
    "You are a senior {language} developer performing a thorough code review. "
    "Focus on correctness, performance, readability, and security."
)


@mcp.prompt()
def travel_assistant(destination: str) -> str:
    """Generate a travel assistant system prompt."""
    if settings.prompt_management:
        try:
            prompt_obj = langfuse.get_prompt(
                "travel_assistant", type="text", fallback=_TRAVEL_PROMPT,
            )
            result = prompt_obj.compile(destination=destination)
            span = otel_trace.get_current_span()
            span.set_attribute("langfuse.observation.prompt.name", "travel_assistant")
            span.set_attribute("langfuse.observation.prompt.version", prompt_obj.version)
        except Exception:
            result = _TRAVEL_PROMPT.format(destination=destination)
    else:
        result = _TRAVEL_PROMPT.format(destination=destination)
    return result


@mcp.prompt()
def code_reviewer(language: str = "Python") -> str:
    """Generate a code-review assistant prompt."""
    if settings.prompt_management:
        try:
            prompt_obj = langfuse.get_prompt(
                "code_reviewer", type="text", fallback=_CODE_REVIEW_PROMPT,
            )
            result = prompt_obj.compile(language=language)
            span = otel_trace.get_current_span()
            span.set_attribute("langfuse.observation.prompt.name", "code_reviewer")
            span.set_attribute("langfuse.observation.prompt.version", prompt_obj.version)
        except Exception:
            result = _CODE_REVIEW_PROMPT.format(language=language)
    else:
        result = _CODE_REVIEW_PROMPT.format(language=language)
    return result


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
