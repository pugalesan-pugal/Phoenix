# Agent Instructions: Integrate Generic Phoenix Observability

## Goal
Instrument this Python agent with the shared `observability.py` module. Preserve existing business logic and behavior.

## Setup
1. Install dependencies: `pip install -r requirements.txt`.
2. Ensure a Phoenix server or approved collector is already running.
3. Configure `PHOENIX_COLLECTOR_ENDPOINT` and `PHOENIX_PROJECT`.
4. Enable `ENABLE_TRACING=true`.
5. Enable `ENABLE_AUTO_INSTRUMENTATION=true` only after installing the matching OpenInference instrumentor packages.
6. Never commit credentials or `.env` files.

## Integration rules
- Initialize observability once at application startup:
  ```python
  from observability import init_observability
  obs = init_observability(app_name="descriptive-agent-name")
  ```
- Wrap meaningful stages with `obs.trace_operation(...)`, such as `agent.run`, `planner.plan`, `retriever.search`, `tool.execute`, `llm.generate`, and `response.compose`.
- Use nested operations to create parent-child spans.
- Add useful attributes such as model name, tool name, environment, and status.
- Only attach inputs and outputs when safe and permitted. Never attach passwords, tokens, secrets, personal data, or confidential payloads.
- Let exceptions propagate; the tracing context records the error and re-raises it.
- Call `obs.shutdown()` once during orderly process shutdown, after outstanding work completes.

## Example
```python
from observability import init_observability

obs = init_observability(app_name="support-agent")

def run_agent(question: str):
    with obs.trace_operation(
        "agent.run",
        inputs={"question": "[use a safe summary if sensitive]"},
    ) as span:
        with obs.trace_operation("agent.retrieve"):
            documents = retrieve(question)

        with obs.trace_operation("agent.respond") as response_span:
            answer = generate_answer(question, documents)
            response_span.set_attribute("output.value", answer[:1000])

        span.set_attribute("agent.status", "completed")
        return answer

try:
    run_agent("Example question")
finally:
    obs.shutdown()
```

## Validation
- [ ] Phoenix endpoint is reachable.
- [ ] Traces appear under the configured Phoenix project.
- [ ] Agent stages appear as spans with parent-child relationships.
- [ ] Exceptions are marked as errors.
- [ ] No secrets or sensitive data appear in traces.
- [ ] The agent still works with `ENABLE_TRACING=false`.

## Limitations
- OpenTelemetry uses a process-wide global tracer provider. Configure one Phoenix project per Python process.
- Auto-instrumentation only works for libraries with compatible instrumentor packages installed.
- This module provides tracing, not automatic evaluations, evaluation datasets, or full metrics/log aggregation.
- Do not start or stop the Phoenix server from the agent; manage it separately.
