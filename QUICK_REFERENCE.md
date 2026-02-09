# Varicon Observability - Quick Reference

## Installation

```bash
pip install -e /path/to/varicon-obs
```

---

## Environment Variables

```bash
# Required
OTEL_ENABLED=true
OTEL_EXPORTER_OTLP_ENDPOINT=http://signoz-collector:4317

# Recommended
OTEL_SERVICE_NAME=my-service
OTEL_SERVICE_VERSION=1.0.0
OTEL_DEPLOYMENT_ENVIRONMENT=production
OTEL_EXPORTER_OTLP_PROTOCOL=grpc

# Optional
OTEL_FILTER_DATABASE_SPANS=true
OTEL_FILTER_REDIS_SPANS=false
```

---

## Django Setup (Backend Varicon Style)

### 1. settings.py

```python
from varicon_observability import setup_observability

# At bottom of file
try:
    observability_enabled = setup_observability(
        service_name="varicon-backend",
        enable_traces=True,
        enable_metrics=True,
        enable_logs=True,
        instrument_framework=False,  # False for Django ASGI
    )
except ImportError:
    pass

# In MIDDLEWARE list
MIDDLEWARE = [
    # ... existing middleware ...
    'varicon_observability.django_middleware.TraceContextMiddleware',
    # ... more middleware ...
]
```

### 2. wsgi.py

```python
from django.core.wsgi import get_wsgi_application

application = get_wsgi_application()

try:
    from varicon_observability.logs import attach_log_handlers
    attach_log_handlers()
except ImportError:
    pass
```

### 3. asgi.py

```python
from django.core.asgi import get_asgi_application

django_asgi_app = get_asgi_application()

try:
    from varicon_observability.logs import attach_log_handlers
    attach_log_handlers()
except ImportError:
    pass

try:
    from varicon_observability import instrument_asgi
    application = instrument_asgi(django_asgi_app)
except ImportError:
    application = django_asgi_app
```

### 4. celery.py

```python
from celery import Celery
from celery.signals import worker_process_init

app = Celery("varicon")
app.conf.worker_hijack_root_logger = False  # IMPORTANT!

@worker_process_init.connect
def init_celery_observability(**kwargs):
    from varicon_observability import setup_celery_observability
    setup_celery_observability(service_name="varicon-backend-celery")
```

### 5. Views (When Calling Celery Tasks)

```python
from varicon_observability.celery_helpers import call_task_with_trace_context

def my_view(request):
    # Instead of: my_task.delay(arg1, arg2)
    call_task_with_trace_context(my_task, arg1, arg2, queue="queue_A")
```

---

## FastAPI Setup (Integration Service Style)

### 1. main.py

```python
from fastapi import FastAPI
from varicon_observability import setup_observability, setup_fastapi

# Initialize observability BEFORE creating app
observability_enabled = setup_observability(
    service_name="integration-service",
    enable_traces=True,
    enable_metrics=True,
    enable_logs=True,
    instrument_framework=True,
)

# Create app
app = FastAPI()

# Instrument FastAPI
if observability_enabled:
    setup_fastapi(app)
```

### 2. celery_config.py

```python
from celery import Celery
from celery.signals import worker_process_init

celery_app = make_celery()

@worker_process_init.connect
def init_redis_client(**kwargs):
    from varicon_observability import setup_celery_observability
    from integration_management.common.logger import IntegrationLogger
    
    setup_celery_observability(
        service_name="integration-service-celery",
        logger_class=IntegrationLogger
    )
```

### 3. Route Handlers (When Calling Celery Tasks)

```python
from varicon_observability.celery_helpers import call_task_with_trace_context

@router.post("/sync-bills")
async def sync_bills(tenant_id: str, authorization: str):
    logger.set_tenant_id(str(tenant_id))
    
    call_task_with_trace_context(
        sync_bills_task,
        cmd_id,
        tenant_id,
        authorization
    )
```

---

## Common Code Patterns

### 1. Basic Logging (No Changes Needed!)

```python
import logging
logger = logging.getLogger(__name__)

logger.info("Order created")
# Automatically has: trace_id, span_id, tenant_id
```

### 2. Structured Logging (Recommended)

```python
logger.info("Payment processed", extra={
    "order.id": order_id,
    "payment.amount": 99.99,
    "payment.method": "stripe"
})
```

### 3. Custom Spans

```python
from opentelemetry import trace

tracer = trace.get_tracer(__name__)

with tracer.start_as_current_span("charge_payment") as span:
    span.set_attribute("order.id", order_id)
    span.set_attribute("amount", 99.99)
    # Your code here
```

### 4. Custom Metrics

```python
from opentelemetry import metrics

meter = metrics.get_meter(__name__)

# Counter
orders_counter = meter.create_counter("orders_total")
orders_counter.add(1, {"status": "success"})

# Histogram
response_time = meter.create_histogram("http_response_time_ms")
response_time.record(150, {"endpoint": "/api/orders"})
```

### 5. Setting tenant_id Manually

```python
from varicon_observability.celery_helpers import tenant_context

# In middleware or auth layer
tenant_context.set(str(tenant_id))

# All subsequent logs will have this tenant_id
```

---

## Calling Celery Tasks - Quick Reference

### Old Way (No Tracing)

```python
# ❌ This creates a NEW trace (disconnected)
my_task.delay(arg1, arg2)
my_task.apply_async(args=[arg1, arg2], queue="queue_A")
```

### New Way (With Tracing)

```python
from varicon_observability.celery_helpers import call_task_with_trace_context

# ✅ This passes trace_id to the task
call_task_with_trace_context(my_task, arg1, arg2)

# ✅ With queue
call_task_with_trace_context(my_task, arg1, arg2, queue="queue_A")

# ✅ With kwargs
call_task_with_trace_context(my_task, arg1, arg2, extra_param="value")
```

---

## Searching in SigNoz

### Search by trace_id

```
trace_id = "abc123def456..."
```

Shows ALL logs from API + Celery for that request.

### Search by tenant_id

```
tenant_id = "acme-123"
```

Shows ALL logs from that customer across all services.

### Search by Both

```
trace_id = "abc123..." AND tenant_id = "acme-123"
```

Shows logs for a specific request from a specific customer.

### Search by Custom Attributes

```
order.id = "ORD-789"
payment.status = "failed"
```

---

## Troubleshooting Commands

### Check if observability is enabled

```python
from varicon_observability import ObservabilityConfig
print(ObservabilityConfig.OTEL_ENABLED)
print(ObservabilityConfig.OTEL_EXPORTER_OTLP_ENDPOINT)
```

### Test SigNoz connectivity

```bash
curl -v http://signoz-collector:4317
```

### Check worker logs for observability

```bash
# Look for these messages in Celery worker logs:
"Varicon Observability initialized for Celery worker"
"Celery trace context propagation configured"
"[OTEL_CELERY] ✓ Task ... trace_id: ..."
```

### Common Errors

| Error | Cause | Fix |
|-------|-------|-----|
| `"OTEL_EXPORTER_OTLP_ENDPOINT not set"` | Missing env var | Set in .env |
| `"[OTEL_CELERY] No headers found"` | Not using `call_task_with_trace_context()` | Update task calls |
| `"OpenTelemetry not installed"` | Package not installed | `pip install varicon-obs` |
| Logs don't have trace_id | Handler not attached | Check `attach_log_handlers()` is called |

---

## Key Differences: Django vs FastAPI

| Aspect | Django | FastAPI |
|--------|--------|---------|
| **Setup location** | settings.py | main.py |
| **Extra attach call** | ✅ Yes (wsgi.py/asgi.py) | ❌ No |
| **Middleware** | Manual in MIDDLEWARE list | Auto via setup_fastapi() |
| **instrument_framework** | False (ASGI issues) | True |

---

## File Checklist for New Services

### Web Application
- [ ] Set environment variables
- [ ] Add `setup_observability()` call in startup
- [ ] Add middleware (Django) or call `setup_fastapi()` (FastAPI)
- [ ] Import `call_task_with_trace_context` where needed

### Celery Worker
- [ ] Set `worker_hijack_root_logger = False`
- [ ] Add `@worker_process_init` handler
- [ ] Call `setup_celery_observability()` in handler

---

## Version History

- **1.0.0** - Initial release
- **1.0.1** - Added tenant_id support
- **1.0.2** - Added span filtering
- **1.0.3** - Improved Celery trace propagation

---

## Package Structure

```
varicon_observability/
├── __init__.py              # Public API exports
├── setup.py                 # Main setup functions
├── config.py                # Environment configuration
├── logs.py                  # Logging pipeline
├── traces.py                # Tracing pipeline
├── metrics.py               # Metrics pipeline
├── log_processor.py         # Inject trace_id into logs
├── trace_filter.py          # Add trace_id to Python logs
├── filters.py               # Block noisy logs
├── celery_instrumentation.py  # Worker-side trace extraction
├── celery_helpers.py        # Caller-side trace injection
├── integrations.py          # Framework auto-instrumentation
├── django_middleware.py     # Django request tracing
├── span_filter.py           # Filter DB spans
└── capture.py               # Ensure all logs captured
```

---

## Related Documentation

- [Full Developer Guide](./DEVELOPER_GUIDE.md) - Complete explanation with examples
- [README.md](./varicon_observability/README.md) - Package overview
- [OpenTelemetry Docs](https://opentelemetry.io/docs/) - Official OTel documentation
- [SigNoz Docs](https://signoz.io/docs/) - SigNoz platform documentation
