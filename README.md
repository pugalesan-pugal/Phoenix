# Generic Phoenix Observability

Reusable Python tracing helper for AI agents and other Python applications.

## Install

```bash
pip install -r requirements.txt
```

Start Phoenix separately for local development:

```bash
pip install arize-phoenix
phoenix serve
```

Configure the variables in `.env.example` in your process environment. This module does not load `.env` files automatically.

## Use

```python
from observability import init_observability

obs = init_observability(app_name="my-agent")

try:
    with obs.trace_operation("agent.run", inputs={"task": "example"}) as span:
        with obs.trace_operation("agent.plan"):
            pass
        with obs.trace_operation("agent.execute") as child:
            child.set_attribute("tool.name", "example-tool")
        span.set_attribute("output.value", "completed")
finally:
    obs.shutdown()
```

Open http://localhost:6006 and select the `my-agent` project.

## Notes
- Phoenix is a separate service.
- Configure one Phoenix project per Python process because the OpenTelemetry provider is process-global.
- Install relevant OpenInference instrumentor packages before enabling auto-instrumentation.
- Review `AGENT.md` for coding-agent integration instructions.
- Do not send secrets or sensitive business/customer data to telemetry.
