# fastmcp-langfuse

Langfuse observability integration for [FastMCP v3](https://gofastmcp.com) servers -- one-line setup.

```python
from langfuse import get_client
get_client()

from fastmcp import FastMCP
from fastmcp_langfuse import instrument

mcp = FastMCP("My Server")
instrument(mcp)

@mcp.tool()
def anything(x: str) -> str:   # fully traced
    return "hello"
```

Three imports, one `instrument()` call. Every tool, resource, and prompt gets automatic Langfuse enrichment.

## Install

```bash
pip install fastmcp-langfuse
# or
uv add fastmcp-langfuse
```

> **Note**: You also need `langfuse` installed in your project (the library sets OTel span attributes that the Langfuse SDK exports, but doesn't import `langfuse` itself).

## What it does

For every `@mcp.tool()`, `@mcp.resource()`, and `@mcp.prompt()` registered after `instrument(mcp)`:

- **Input/output capture** -- serialises function arguments as input and return value as output on both the trace and observation level
- **Session & user tracking** -- sets `langfuse.session.id` and `langfuse.user.id` from FastMCP's request context
- **Environment & release** -- tags `langfuse.environment` and `langfuse.release`
- **Trace URLs** -- prints clickable Langfuse trace URLs to the server console

## Configuration

### Option A: keyword arguments

```python
instrument(
    mcp,
    environment="production",
    release="v1.2.3",
    session_tracking=True,
    trace_urls=False,
    base_url="https://cloud.langfuse.com",
)
```

### Option B: config object

```python
from fastmcp_langfuse import LangfuseConfig

config = LangfuseConfig(
    environment="production",
    release="v1.2.3",
    trace_urls=False,
)
instrument(mcp, config=config)
```

### `LangfuseConfig` fields

| Field              | Type   | Default                         | Description                                          |
|--------------------|--------|---------------------------------|------------------------------------------------------|
| `environment`      | `str`  | `""`                            | Value for `langfuse.environment` span attribute       |
| `release`          | `str`  | `""`                            | Value for `langfuse.release` span attribute           |
| `session_tracking` | `bool` | `True`                          | Set session/user IDs from FastMCP context             |
| `trace_urls`       | `bool` | `True`                          | Print Langfuse trace URLs to console                  |
| `base_url`         | `str`  | `https://cloud.langfuse.com`    | Langfuse instance URL (for building trace links)      |

## Fine-grained control with `@langfuse_trace`

For handlers that need opt-in tracing (e.g., registered before `instrument()`), use the decorator directly:

```python
from fastmcp_langfuse import langfuse_trace

@mcp.tool()
@langfuse_trace
def my_tool(x: str) -> str:
    return "hello"
```

Both `instrument()` and `@langfuse_trace` share the same core wrapping logic.

## How it works

```
FastMCP auto-creates OTel spans
        |
        v
fastmcp_langfuse wrapper (_wrap_handler)
    1. Gets the current OTel span
    2. Enriches it (session, env, release, trace URL)
    3. Serialises function args as input
    4. Calls the original handler
    5. Serialises the return value as output
        |
        v
Langfuse SDK exports enriched spans to Langfuse
```

The library only depends on `opentelemetry-api` and `fastmcp`. It sets Langfuse-specific span attributes (`langfuse.session.id`, `langfuse.trace.input`, etc.) that the Langfuse SDK recognises when exporting -- it never imports `langfuse` directly.

## Examples

The `examples/` directory contains a full working demo:

```bash
cd examples
cp .env.example .env
# edit .env with your LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY

# Install dev deps (langfuse, pydantic-settings, python-dotenv)
uv add --dev langfuse pydantic-settings python-dotenv

# Start server
uv run python examples/server.py

# In another terminal -- run the test client
uv run python examples/client.py

# Optional -- run benchmarks
uv run python examples/benchmark.py
```

The example `settings.py` shows how to bridge **pydantic-settings** with `LangfuseConfig`:

```python
from fastmcp_langfuse import LangfuseConfig

class LangfuseSettings(BaseSettings):
    environment: str = "development"
    # ... other fields ...

    def to_langfuse_config(self) -> LangfuseConfig:
        return LangfuseConfig(
            environment=self.environment,
            release=self.release,
            session_tracking=self.session_tracking,
            trace_urls=self.trace_urls,
            base_url=self.base_url,
        )
```

## License

MIT
