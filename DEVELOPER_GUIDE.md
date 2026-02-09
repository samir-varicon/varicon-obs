# Varicon Observability - Developer Handover Guide

## Table of Contents

1. [What is Varicon Observability?](#what-is-varicon-observability)
2. [Core Concepts](#core-concepts)
3. [Architecture Overview](#architecture-overview)
4. [File Reference Guide](#file-reference-guide)
5. [Setup Guide - Backend Varicon (Django)](#setup-guide---backend-varicon-django)
6. [Setup Guide - Integration Service (FastAPI)](#setup-guide---integration-service-fastapi)
7. [How Distributed Tracing Works](#how-distributed-tracing-works)
8. [Troubleshooting](#troubleshooting)

---

## What is Varicon Observability?

**Varicon Observability** is an internal Python package that adds **logging, tracing, and metrics** to Varicon applications. It sends all telemetry data to **SigNoz** (an open-source observability platform) using the **OpenTelemetry** standard.

### What Problems Does It Solve?

| Problem | Solution |
|---------|----------|
| **"Logs are scattered"** | All logs from all services go to one place (SigNoz) |
| **"Can't trace requests across services"** | Distributed tracing with `trace_id` connects API → Celery → Database |
| **"Can't filter logs by customer"** | Every log has `tenant_id` automatically added |
| **"Can't see what's slow"** | Traces show timing breakdown for each operation |
| **"Hard to debug production"** | Search logs by trace_id to see the complete request flow |

### Key Features

- ✅ **Automatic trace context propagation** - trace_id flows from API to Celery tasks
- ✅ **Tenant isolation** - Every log has `tenant_id` for multi-tenant filtering
- ✅ **Zero code changes** - Most instrumentation is automatic
- ✅ **Framework support** - Django, FastAPI, and Celery
- ✅ **Configurable filtering** - Hide noisy logs (database queries, urllib3, etc.)

---

## Core Concepts

### 1. trace_id (128-bit / 32 hex characters)

**What:** A unique identifier for an entire request journey across all services.

**Example:** `a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6`

**Generated:** Automatically by OpenTelemetry when the first span is created (usually by middleware).

**Stays the same across:** API request → Celery task → Database query → External API calls

### 2. span_id (64-bit / 16 hex characters)

**What:** A unique identifier for ONE operation within a trace.

**Example:** `1111111111111111`

**Generated:** Automatically by OpenTelemetry for each span (operation).

**Changes:** Each operation (API call, task execution, function call) gets its own span_id.

### 3. tenant_id (Application-specific)

**What:** Identifies which customer/tenant the request belongs to.

**Example:** `acme-123` or `a7c80e71-a482-4759-a829-9bcfdf024ecf`

**Generated:** By your application - extracted from JWT token, API header, or request.

**Stored in:** `contextvars.ContextVar` (thread-safe storage that persists within a request).

### 4. Span

**What:** A timed block of code representing an operation.

**Example:**
```python
with tracer.start_as_current_span("process_payment"):
    # Everything here is timed and traced
    charge_stripe(amount)
```

**Hierarchy:**
```
POST /api/orders (parent span)
├── process_payment (child span)
├── send_email (child span)
└── update_inventory (child span)
```

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                    Your Application Code                        │
│                                                                 │
│  logger.info("Order created")                                  │
│  with tracer.start_span("process"): ...                        │
│  orders_counter.add(1)                                         │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│              Varicon Observability Package                      │
│                                                                 │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐        │
│  │   logs.py    │  │  traces.py   │  │  metrics.py  │        │
│  │              │  │              │  │              │        │
│  │ Log Pipeline │  │Trace Pipeline│  │Metric Export │        │
│  └──────────────┘  └──────────────┘  └──────────────┘        │
│         │                  │                  │                │
│         └──────────────────┼──────────────────┘                │
│                            ▼                                    │
│                  ┌──────────────────┐                          │
│                  │  OTLP Exporters  │                          │
│                  │   (gRPC/HTTP)    │                          │
│                  └──────────────────┘                          │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
                    ┌──────────────────┐
                    │  SigNoz Backend  │
                    │  (Observability  │
                    │    Platform)     │
                    └──────────────────┘
```

---

## File Reference Guide

### Core Files (In Order of Importance)

| File | Purpose | When It Runs |
|------|---------|--------------|
| `setup.py` | Main entry point - orchestrates everything | App startup |
| `config.py` | Reads environment variables | On import |
| `logs.py` | Sets up logging pipeline to SigNoz | App startup |
| `traces.py` | Sets up tracing pipeline to SigNoz | App startup |
| `metrics.py` | Sets up metrics pipeline to SigNoz | App startup |
| `log_processor.py` | Injects trace_id & tenant_id into logs | Every log |
| `trace_filter.py` | Adds trace_id to Python LogRecords | Every log |
| `filters.py` | Blocks noisy logs (urllib3, boto3) | Every log |
| `celery_instrumentation.py` | Auto-extracts trace from task headers | Celery startup |
| `celery_helpers.py` | Helper to inject trace when calling tasks | When calling tasks |
| `integrations.py` | Auto-instruments Django/FastAPI | App startup |
| `django_middleware.py` | Creates spans for Django requests | Every HTTP request |
| `span_filter.py` | Filters DB query spans from traces | Every span |
| `capture.py` | Ensures all logs are captured | App startup |

---

### 1. `config.py` - Configuration

**Purpose:** Central configuration from environment variables.

**Key settings:**
```python
OTEL_ENABLED = os.getenv("OTEL_ENABLED", "true")
OTEL_SERVICE_NAME = os.getenv("OTEL_SERVICE_NAME", "varicon-service")
OTEL_EXPORTER_OTLP_ENDPOINT = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
OTEL_FILTER_DATABASE_SPANS = os.getenv("OTEL_FILTER_DATABASE_SPANS", "true")
```

**Example `.env` file:**
```bash
OTEL_ENABLED=true
OTEL_SERVICE_NAME=varicon-backend
OTEL_EXPORTER_OTLP_ENDPOINT=http://signoz-collector:4317
OTEL_EXPORTER_OTLP_PROTOCOL=grpc
OTEL_DEPLOYMENT_ENVIRONMENT=production
OTEL_FILTER_DATABASE_SPANS=true
```

---

### 2. `setup.py` - Main Orchestrator

**Purpose:** The main function that sets up everything.

**Key functions:**

#### `setup_observability()`

Sets up logs, traces, and metrics for web applications.

```python
def setup_observability(
    service_name: str = None,
    enable_traces: bool = True,
    enable_metrics: bool = True,
    enable_logs: bool = True,
    instrument_framework: bool = True,
) -> bool:
    # 1. Setup tracing
    # 2. Setup metrics
    # 3. Setup logging + attach handlers
    # 4. Auto-instrument frameworks
```

**Used in:** Django settings.py, FastAPI main.py

#### `setup_celery_observability()`

Complete setup for Celery workers (logs + traces + Celery instrumentation).

```python
def setup_celery_observability(
    service_name: str = "integration-service-celery",
    logger_class = None,
) -> bool:
    # 1. Calls setup_observability() for general setup
    # 2. Calls setup_celery_instrumentation() for trace propagation
```

**Used in:** Celery worker initialization (`@worker_process_init`)

---

### 3. `logs.py` - Logging Pipeline

**Purpose:** Sets up the pipeline that sends logs to SigNoz.

**What it does:**
1. Creates `LoggerProvider` with service metadata
2. Creates `OTLPLogExporter` (gRPC or HTTP)
3. Adds `BatchLogRecordProcessor` (batches logs for efficiency)
4. Adds `TraceContextLogProcessor` (injects trace_id)
5. Attaches `LoggingHandler` to Python's root logger

**Key function:** `attach_log_handlers()`

Attaches OpenTelemetry handlers to all loggers:
- Root logger
- Framework loggers (django, fastapi, uvicorn, celery)
- Application loggers

---

### 4. `log_processor.py` - Trace & Tenant Injection

**Purpose:** Injects `trace_id`, `span_id`, and `tenant_id` into every log record before export.

**How it works:**
```python
class TraceContextLogProcessor(LogRecordProcessor):
    def on_emit(self, log_record):
        # Get current span
        span = trace.get_current_span()
        
        # Extract trace_id and span_id
        log_record.attributes["trace_id"] = format(span_context.trace_id, "032x")
        log_record.attributes["span_id"] = format(span_context.span_id, "016x")
        
        # Add tenant_id from context variable
        tenant_id = tenant_context.get()
        log_record.attributes["tenant_id"] = tenant_id
```

**This runs AUTOMATICALLY for every log.**

---

### 5. `trace_filter.py` - Python LogRecord Enhancement

**Purpose:** Adds trace_id to standard Python `LogRecord` objects (for console output and formatters).

**Difference from log_processor.py:**

| File | Works on | For |
|------|----------|-----|
| `trace_filter.py` | Python LogRecord | Console output, file handlers |
| `log_processor.py` | OpenTelemetry LogRecord | SigNoz export |

**Enables:**
```python
# Django settings.py
LOGGING = {
    'formatters': {
        'verbose': {
            'format': '[%(levelname)s] trace=%(trace_id)s | %(message)s'
        }
    }
}

# Console output:
# [INFO] trace=abc123... | Order created
```

---

### 6. `filters.py` - Noise Reduction

**Purpose:** Blocks noisy third-party logs from going to SigNoz.

**Blocked loggers:**
- `urllib3` - HTTP connection pool messages
- `opentelemetry` - Internal OTel debug logs
- `requests`, `httpx` - HTTP library logs
- `botocore`, `boto3` - AWS SDK logs

**Without this filter:** 10,000+ debug logs per minute from libraries.  
**With this filter:** Only your application logs.

---

### 7. `traces.py` - Tracing Pipeline

**Purpose:** Sets up distributed tracing.

**What it does:**
1. Creates `TracerProvider`
2. Creates `OTLPSpanExporter` to send traces to SigNoz
3. Adds `DatabaseSpanFilter` to hide DB query spans (optional)
4. Auto-instruments HTTP libraries (requests, httpx, redis)

**Configuration:**
```python
setup_tracing(filter_database_spans=True)  # Hide DB queries
setup_tracing(filter_database_spans=False) # Show DB queries
```

---

### 8. `span_filter.py` - Database Span Filtering

**Purpose:** Filters out database query spans to reduce noise in traces.

**Why needed:** A simple API call might generate 50+ database query spans:
```
GET /users/123
├── SELECT * FROM auth_user WHERE id = 123
├── SELECT * FROM user_profile WHERE user_id = 123
├── SELECT * FROM user_settings WHERE user_id = 123
... (47 more DB queries)
```

**With filter:**
```
GET /users/123
└── format_user_response
```

Much cleaner! You still have logs if you need to debug DB issues.

---

### 9. `celery_instrumentation.py` - Worker-Side Trace Extraction

**Purpose:** Automatically extracts trace context when Celery tasks start.

**Key signal handlers:**

#### `@before_task_publish` (Sender side - optional)
Injects trace into headers when task is published.

#### `@task_prerun` (Receiver side - CRITICAL!)
Extracts trace from headers when task starts:
```python
@task_prerun.connect
def extract_trace_context_on_prerun(task=None, **kwargs):
    # 1. Get headers from message
    headers = task.request.get('headers')
    
    # 2. Extract trace_id from traceparent
    parent_context = extract(headers)
    
    # 3. Extract tenant_id
    tenant_id = headers.get('x-tenant-id')
    tenant_context.set(tenant_id)
    
    # 4. Create child span with SAME trace_id
    span = tracer.start_span(context=parent_context)
    
    # 5. Make it current
    otel_context.attach(span)
```

#### `@task_postrun` (Cleanup)
Ends span and cleans up context when task finishes.

**When to use:** Called automatically by `setup_celery_observability()` - you don't call this directly.

---

### 10. `celery_helpers.py` - Caller-Side Trace Injection

**Purpose:** Helper function to inject trace context when calling Celery tasks.

**Key function:**

```python
def call_task_with_trace_context(task, *args, queue=None, **kwargs):
    """
    Call a Celery task with trace and tenant context propagation.
    
    Instead of:
        my_task.delay(arg1, arg2)
    
    Use:
        call_task_with_trace_context(my_task, arg1, arg2, queue="queue_A")
    """
```

**What it does:**
1. Gets current `trace_id` from active span
2. Gets `tenant_id` from context variable
3. Packages them into headers: `traceparent`, `x-tenant-id`
4. Calls task with these headers

**When to use:** Explicitly call this from Django views or FastAPI endpoints when triggering Celery tasks.

---

### 11. `integrations.py` - Framework Auto-Instrumentation

**Purpose:** Automatically instruments Django, FastAPI, Celery, etc.

**Functions:**
- `setup_django()` - Instruments Django HTTP requests
- `setup_fastapi(app)` - Instruments FastAPI endpoints
- `setup_celery()` - Delegates to custom Celery instrumentation
- `instrument_asgi(app)` - Instruments ASGI applications

**When called:** Automatically by `setup_observability(instrument_framework=True)`.

---

### 12. `django_middleware.py` - Django Request Tracing

**Purpose:** Middleware that creates spans and extracts tenant_id for Django requests.

**What it does per request:**
1. Extracts `tenant_id` from headers (`Tenant-Id`, `X-Tenant-Id`) or request attribute
2. Stores `tenant_id` in `tenant_context`
3. Creates a span for the request (generates `trace_id` if first span)
4. Adds HTTP metadata (method, URL, status code)

**Setup:**
```python
# settings.py
MIDDLEWARE = [
    'varicon_observability.django_middleware.TraceContextMiddleware',
    # ... other middleware
]
```

---

### 13. `metrics.py` - Metrics Pipeline

**Purpose:** Sets up metrics collection (counters, histograms).

**Example usage:**
```python
from opentelemetry import metrics

meter = metrics.get_meter(__name__)
orders_counter = meter.create_counter("orders_created")
response_time = meter.create_histogram("http_request_duration_ms")

# In your code
orders_counter.add(1, {"region": "us-east"})
response_time.record(150)
```

---

### 14. `capture.py` - Logger Safety Net

**Purpose:** Ensures no logs escape to stdout without going through OpenTelemetry.

**What it does:**
- Attaches OpenTelemetry handler to root logger
- Forces all loggers to propagate to root (`logger.propagate = True`)

**When called:** Automatically by `setup_observability()`.

---

## Setup Guide - Backend Varicon (Django)

### 1. Django Settings (`varicon/settings.py`)

```python
# Import at top of file
from varicon_observability import setup_observability

# Initialize observability (add at bottom of settings.py)
try:
    observability_enabled = setup_observability(
        service_name="varicon-backend",
        enable_traces=True,
        enable_metrics=True,
        enable_logs=True,
        instrument_framework=False,  # False for Django ASGI
    )
    
    if observability_enabled:
        import logging
        logger = logging.getLogger(__name__)
        logger.info("Varicon Observability initialized")
except ImportError:
    pass

# Add middleware to MIDDLEWARE list
MIDDLEWARE = [
    # ... other middleware ...
    'varicon_observability.django_middleware.TraceContextMiddleware',  # Add this
    # ... more middleware ...
]
```

### 2. WSGI Application (`varicon/wsgi.py`)

```python
from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "varicon.settings")
application = get_wsgi_application()

# Re-attach log handlers after Django initialization
try:
    from varicon_observability.logs import attach_log_handlers
    attach_log_handlers()
except ImportError:
    pass
```

**Why needed:** Django modifies loggers during initialization, so we re-attach handlers after Django is fully loaded.

### 3. ASGI Application (`varicon/asgi.py`)

```python
from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "varicon.settings")
django_asgi_app = get_asgi_application()

# Re-attach log handlers
try:
    from varicon_observability.logs import attach_log_handlers
    attach_log_handlers()
except ImportError:
    pass

# Instrument ASGI app
try:
    from varicon_observability import instrument_asgi
    application = instrument_asgi(django_asgi_app)
except ImportError:
    application = django_asgi_app
```

### 4. Celery Worker (`varicon/celery.py`)

```python
from celery import Celery
from celery.signals import worker_process_init

app = Celery("varicon")

# CRITICAL: Prevent Celery from hijacking the root logger
app.conf.worker_hijack_root_logger = False

@worker_process_init.connect
def init_celery_observability(**kwargs):
    """Initialize observability for each worker process."""
    from varicon_observability import setup_celery_observability
    
    setup_celery_observability(
        service_name="varicon-backend-celery",
        logger_class=None  # Or your custom logger class
    )
```

### 5. Calling Celery Tasks from Views

```python
# project/entrypoints/route_handlers.py

from varicon_observability.celery_helpers import call_task_with_trace_context

class ProjectViewSet(viewsets.ModelViewSet):
    def list(self, request):
        logger.info("Fetching projects")  # trace_id: abc123
        
        queryset = Project.objects.all()
        
        # Call task with trace context
        call_task_with_trace_context(
            fetch_project_test_data,
            queue="queue_A"
        )
        
        return Response(data)
```

### 6. Celery Task Definition

```python
# project/tasks.py

@celery_app.task
def fetch_project_test_data():
    LOGGER.info("Fetching project test data")  # trace_id: abc123 (SAME!)
    # No special code needed - trace context is automatic!
    return True
```

---

## Setup Guide - Integration Service (FastAPI)

### 1. FastAPI Main Application (`main.py`)

```python
import logging
from fastapi import FastAPI
from varicon_observability import (
    setup_observability,
    setup_fastapi,
    ObservabilityConfig
)

# Initialize observability BEFORE creating app
observability_enabled = setup_observability(
    service_name="integration-service",
    enable_traces=True,
    enable_metrics=True,
    enable_logs=True,
    instrument_framework=True,
)

if observability_enabled:
    logger = logging.getLogger(__name__)
    logger.info("Varicon Observability initialized successfully")

# Create FastAPI app
app = FastAPI(title="Integrations API")

# Instrument FastAPI after app creation
if observability_enabled:
    try:
        setup_fastapi(app)
        logger.info("FastAPI instrumented with Varicon Observability")
    except Exception as e:
        logger.warning(f"Failed to instrument FastAPI: {e}")

# Add your routes, middleware, etc.
```

### 2. Celery Worker (`celery_config.py`)

```python
from celery import Celery
from celery.signals import worker_process_init

celery_app = make_celery()

@worker_process_init.connect
def init_redis_client(**kwargs):
    """Initialize observability for each worker process."""
    from varicon_observability import setup_celery_observability
    from integration_management.common.logger import IntegrationLogger
    
    setup_celery_observability(
        service_name="integration-service-celery",
        logger_class=IntegrationLogger
    )
```

### 3. Calling Celery Tasks from FastAPI

```python
# xero/bills/entrypoints/route_handler.py

from varicon_observability.celery_helpers import call_task_with_trace_context

@router.post("/sync-bills")
async def sync_bills(
    cmd: SyncBillsCommand,
    authorization: str = Header(...),
    tenant_id: str = Depends(get_tenant_id),
):
    logger.info(f"Authorization: {authorization}")
    logger.info(f"Tenant ID: {tenant_id}")
    
    # Set tenant_id in logger context
    logger.set_tenant_id(str(tenant_id))
    
    # Call task with trace context
    call_task_with_trace_context(
        sync_bills_task,
        cmd.id if cmd else None,
        tenant_id,
        authorization
    )
    
    return {"message": "SYNC is in progress"}
```

### 4. Celery Task Definition

```python
# xero/tasks.py

@celery_app.task
def sync_bills_task(cmd_id, tenant_id, authorization):
    logger.info(f"Starting sync for tenant {tenant_id}")  # trace_id: abc123 (SAME!)
    # Sync logic here...
    logger.info("Sync completed")
```

---

## How Distributed Tracing Works

### Complete Flow Example

**Scenario:** User from ACME Corp creates an order. System processes payment and sends email.

---

### Step 1: HTTP Request Arrives

```
GET /api/projects?page=1
Headers:
  Tenant-Id: acme-123
```

**Django Middleware (automatic):**
```python
# TraceContextMiddleware runs
tenant_context.set("acme-123")  # Store tenant
span = tracer.start_as_current_span("GET /api/projects")
# Generates: trace_id: abc123..., span_id: 1111...
```

**Now active:**
```
trace_id:  abc123def456...
span_id:   1111111111111111
tenant_id: acme-123
```

---

### Step 2: View Code Logs

```python
# route_handlers.py
logger.info(f"Request: {request.query_params}")
```

**What happens (automatic):**

```
Log goes through filters:
  ├── TraceContextFilter
  │   ├── Gets trace_id from current span: abc123...
  │   ├── Gets span_id from current span: 1111...
  │   └── Gets tenant_id from context: acme-123
  │
  └── TraceContextLogProcessor
      └── Also adds trace_id, tenant_id for SigNoz export
```

**Log in SigNoz:**
```json
{
  "message": "Request: {'page': '1'}",
  "trace_id": "abc123def456...",
  "span_id": "1111111111111111",
  "tenant_id": "acme-123",
  "service.name": "varicon-backend"
}
```

---

### Step 3: Call Celery Task

```python
# route_handlers.py
call_task_with_trace_context(fetch_project_test_data, queue="queue_A")
```

**What happens inside:**

```python
# celery_helpers.py

carrier = {}

# 1. Inject trace_id
inject(carrier)
# carrier = {"traceparent": "00-abc123def456...-1111111111111111-01"}
#                            ^ver ^trace_id        ^span_id      ^flags

# 2. Inject tenant_id
carrier['x-tenant-id'] = tenant_context.get()  # "acme-123"

# 3. Send task
task.apply_async(headers=carrier)
```

**Message sent to queue:**
```json
{
  "task": "fetch_project_test_data",
  "headers": {
    "traceparent": "00-abc123def456...-1111111111111111-01",
    "x-tenant-id": "acme-123"
  }
}
```

---

### Step 4: Worker Receives Task

**The `@task_prerun` handler (registered by `setup_celery_observability`) fires automatically:**

```python
# celery_instrumentation.py

@task_prerun.connect
def extract_trace_context_on_prerun(task=None, **kwargs):
    # 1. Read headers from message
    headers = task.request.get('headers')
    # {"traceparent": "00-abc123...", "x-tenant-id": "acme-123"}
    
    # 2. Extract tenant_id and store it
    tenant_id = headers.get('x-tenant-id')  # "acme-123"
    tenant_context.set(tenant_id)
    
    # 3. Extract trace_id from traceparent
    parent_context = extract(headers)
    # Parses: trace_id = abc123..., parent_span_id = 1111...
    
    # 4. Create child span with SAME trace_id
    span = tracer.start_span(
        name="celery.task.execute",
        context=parent_context  # ← Links to parent!
    )
    # span has:
    #   trace_id: abc123... (SAME as Django!)
    #   span_id: 2222... (NEW)
    #   parent: 1111... (links to Django span)
    
    # 5. Attach span to make it current
    new_context = trace.set_span_in_context(span)
    otel_context.attach(new_context)
    
    logger.info(f"[OTEL_CELERY] Task trace_id: abc123..., tenant_id: acme-123")
```

---

### Step 5: Task Executes and Logs

```python
# tasks.py
@celery_app.task
def fetch_project_test_data():
    LOGGER.info("Fetching project test data")
```

**Log processing (automatic):**

```
LOGGER.info("Fetching project test data")
     │
     ├── TraceContextFilter
     │   ├── Gets trace_id from current span: abc123... (SAME!)
     │   └── Gets tenant_id from context: acme-123 (SAME!)
     │
     └── Log sent to SigNoz
```

**Log in SigNoz:**
```json
{
  "message": "Fetching project test data",
  "trace_id": "abc123def456...",  // SAME as Django!
  "span_id": "2222222222222222",
  "tenant_id": "acme-123",         // SAME as Django!
  "service.name": "varicon-backend-celery"
}
```

---

### Step 6: View in SigNoz

**Logs filtered by trace_id:**

| Time | Service | Tenant | Message |
|------|---------|--------|---------|
| 10:30:01.100 | varicon-backend | acme-123 | Request: {'page': '1'} |
| 10:30:01.200 | varicon-backend | acme-123 | Page: [<Project...>] |
| 10:30:01.500 | varicon-backend-celery | acme-123 | Fetching project test data |

**Trace view (waterfall):**

```
trace_id: abc123def456...
tenant_id: acme-123

GET /api/projects (span_id: 1111...) ─────────── 500ms
└── celery.task.execute (span_id: 2222..., parent: 1111) ── 200ms
    └── celery.task_name: fetch_project_test_data
```

---

## Complete Setup Checklist

### For Web Applications (Django/FastAPI)

- [ ] Set environment variables (OTEL_ENABLED, OTEL_SERVICE_NAME, OTEL_EXPORTER_OTLP_ENDPOINT)
- [ ] Call `setup_observability()` in settings.py or main.py
- [ ] Add TraceContextMiddleware (Django only)
- [ ] For WSGI: Call `attach_log_handlers()` in wsgi.py
- [ ] For ASGI: Call `attach_log_handlers()` in asgi.py
- [ ] Import `call_task_with_trace_context` in views/endpoints that call Celery tasks
- [ ] Replace `task.delay()` with `call_task_with_trace_context(task, ...)`

### For Celery Workers

- [ ] Set `worker_hijack_root_logger = False` in Celery config
- [ ] Add `@worker_process_init` signal handler
- [ ] Call `setup_celery_observability()` in the handler
- [ ] No changes needed in task functions (automatic!)

---

## Environment Variables Reference

### Required

```bash
OTEL_ENABLED=true
OTEL_EXPORTER_OTLP_ENDPOINT=http://signoz-collector:4317
```

### Recommended

```bash
OTEL_SERVICE_NAME=varicon-backend
OTEL_SERVICE_VERSION=2.1.0
OTEL_DEPLOYMENT_ENVIRONMENT=production
OTEL_EXPORTER_OTLP_PROTOCOL=grpc
```

### Optional

```bash
# Filtering
OTEL_FILTER_DATABASE_SPANS=true
OTEL_FILTER_REDIS_SPANS=false

# Headers (for auth)
OTEL_EXPORTER_OTLP_HEADERS=api-key=abc123,x-auth=xyz
```

---

## Troubleshooting

### Logs Not Appearing in SigNoz

**Check:**
1. `OTEL_ENABLED=true` and `OTEL_EXPORTER_OTLP_ENDPOINT` is set
2. SigNoz collector is reachable (test with curl)
3. Check application logs for errors: `"Failed to setup logging"`
4. Verify LoggingHandler is attached: Look for log message "OpenTelemetry logging configured"

### Celery Logs Missing trace_id

**Check:**
1. `setup_celery_observability()` is called in `@worker_process_init`
2. `call_task_with_trace_context()` is used instead of `.delay()`
3. Look for log: `"[OTEL_CELERY] ✓ Task ... trace_id: ..."`
4. If you see: `"[OTEL_CELERY] No headers found"` - the task wasn't called with trace context

### Traces Disconnected Between API and Celery

**Most common cause:** Using `task.delay()` instead of `call_task_with_trace_context()`.

**Fix:**
```python
# ❌ OLD
my_task.delay(arg1, arg2)

# ✅ NEW
call_task_with_trace_context(my_task, arg1, arg2, queue="queue_A")
```

### Django Logs Missing After Restart

**Cause:** Django recreated loggers after `setup_observability()` ran.

**Fix:** Make sure `attach_log_handlers()` is called in wsgi.py/asgi.py (after `get_wsgi_application()`).

---

## Common Patterns

### Pattern 1: Simple API Endpoint

```python
from fastapi import FastAPI
import logging

logger = logging.getLogger(__name__)

@app.post("/orders")
async def create_order(data: OrderData):
    # This log automatically has trace_id and tenant_id
    logger.info("Creating order", extra={"customer_id": data.customer_id})
    
    order = await create_order_in_db(data)
    
    logger.info(f"Order {order.id} created")
    
    return {"order_id": order.id}
```

### Pattern 2: Custom Span

```python
from opentelemetry import trace

tracer = trace.get_tracer(__name__)

def process_payment(order_id, amount):
    with tracer.start_as_current_span("process_payment") as span:
        span.set_attribute("order.id", order_id)
        span.set_attribute("payment.amount", amount)
        
        # This HTTP call is auto-traced!
        response = httpx.post("https://stripe.com/charge", ...)
        
        span.set_attribute("payment.status", response.status_code)
        logger.info(f"Payment processed: {amount}")
```

### Pattern 3: Calling Celery from API

```python
from varicon_observability.celery_helpers import call_task_with_trace_context

@app.post("/send-report")
async def send_report(report_id: str):
    logger.info(f"Queueing report {report_id}")  # trace_id: xyz123
    
    # This passes trace_id to the Celery task
    call_task_with_trace_context(
        generate_and_email_report,
        report_id,
        queue="report_queue"
    )
    
    return {"status": "queued"}
```

### Pattern 4: Celery Task with Logging

```python
@celery_app.task
def generate_and_email_report(report_id):
    logger.info(f"Generating report {report_id}")  # trace_id: xyz123 (SAME!)
    
    # Generate report...
    report_data = fetch_report_data(report_id)
    
    logger.info("Report generated, sending email")
    send_email(...)
    
    logger.info("Email sent successfully")
```

---

## Quick Reference: Key Functions

### For Application Startup

```python
# Web app (Django/FastAPI)
from varicon_observability import setup_observability, setup_fastapi

setup_observability(service_name="my-service")
setup_fastapi(app)  # FastAPI only

# Celery worker
from varicon_observability import setup_celery_observability

@worker_process_init.connect
def init_observability(**kwargs):
    setup_celery_observability(service_name="my-service-celery")
```

### For Calling Celery Tasks

```python
from varicon_observability.celery_helpers import call_task_with_trace_context

# Instead of: my_task.delay(arg1, arg2)
call_task_with_trace_context(my_task, arg1, arg2, queue="queue_A")
```

### For Custom Tracing

```python
from opentelemetry import trace

tracer = trace.get_tracer(__name__)

with tracer.start_as_current_span("operation_name") as span:
    span.set_attribute("key", "value")
    # Your code here
```

### For Custom Metrics

```python
from opentelemetry import metrics

meter = metrics.get_meter(__name__)
counter = meter.create_counter("operation_count")
counter.add(1, {"status": "success"})
```

---

## Comparison: Backend Varicon vs Integration Service

| Aspect | Backend Varicon (Django) | Integration Service (FastAPI) |
|--------|-------------------------|------------------------------|
| **Framework** | Django + ASGI/WSGI | FastAPI + Uvicorn |
| **Observability init** | `settings.py` | `main.py` |
| **Extra handler attach** | ✅ Yes (in wsgi.py/asgi.py) | ❌ No (not needed) |
| **Middleware** | TraceContextMiddleware in settings | Auto by setup_fastapi() |
| **Celery worker init** | `celery.py` with `@worker_process_init` | `celery_config.py` with `@worker_process_init` |
| **Call tasks** | `call_task_with_trace_context()` | `call_task_with_trace_context()` |

---

## Key Differences Explained

### Why Django Needs Extra `attach_log_handlers()` Call

**Django:**
```
1. settings.py loads → setup_observability() → attach handlers ✅
2. Django initialization → modifies/creates loggers ❌
3. wsgi.py/asgi.py loads → attach_log_handlers() again ✅
```

**FastAPI:**
```
1. main.py loads → setup_observability() → attach handlers ✅
2. FastAPI doesn't mess with loggers ✅
3. One call is enough!
```

### Why Both `celery_instrumentation.py` AND `celery_helpers.py` Needed

| File | Side | Does What |
|------|------|-----------|
| `celery_helpers.py` | **Sender** (API) | Injects trace_id into task headers |
| `celery_instrumentation.py` | **Receiver** (Worker) | Extracts trace_id from headers |

**Analogy:** 
- `celery_helpers.py` = Writing a phone number on a letter
- `celery_instrumentation.py` = Having a phone to receive the call

You need both!

---

## Visual Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    WEB APPLICATION                              │
│               (Django / FastAPI Process)                        │
│                                                                 │
│  1. setup_observability()                                      │
│     ├── Creates LoggerProvider                                 │
│     ├── Creates TracerProvider                                 │
│     └── attach_log_handlers()                                  │
│                                                                 │
│  2. Middleware creates span                                    │
│     ├── trace_id: abc123... (GENERATED)                        │
│     ├── tenant_id: acme-123 (FROM HEADER)                      │
│     └── tenant_context.set("acme-123")                         │
│                                                                 │
│  3. Your view code                                             │
│     ├── logger.info("...") → trace_id: abc123, tenant: acme-123│
│     └── call_task_with_trace_context(task, args)               │
│         └── Injects: traceparent + x-tenant-id into headers    │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
                              │
                              │ Message with headers:
                              │ traceparent: "00-abc123...-1111...-01"
                              │ x-tenant-id: "acme-123"
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                    CELERY WORKER                                │
│                  (Separate Process)                             │
│                                                                 │
│  1. setup_celery_observability()                               │
│     ├── Creates LoggerProvider                                 │
│     ├── Creates TracerProvider                                 │
│     └── Registers @task_prerun/@task_postrun handlers          │
│                                                                 │
│  2. @task_prerun (automatic)                                   │
│     ├── Extracts: trace_id: abc123... (FROM HEADERS)           │
│     ├── Extracts: tenant_id: acme-123 (FROM HEADERS)           │
│     ├── tenant_context.set("acme-123")                         │
│     ├── Creates child span (trace_id: abc123, span_id: 2222)   │
│     └── otel_context.attach(span)                              │
│                                                                 │
│  3. Your task code                                             │
│     └── logger.info("...") → trace_id: abc123, tenant: acme-123│
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
                    ┌──────────────────┐
                    │      SigNoz      │
                    │                  │
                    │  All logs have   │
                    │  same trace_id!  │
                    └──────────────────┘
```

---

## Real-World Benefits

### Before Varicon Observability

**Developer:** "User reports order #789 failed. Let me check..."

```bash
# Check Django logs
$ grep "ORD-789" django.log
[INFO] Order ORD-789 created

# Check Celery logs (different server)
$ ssh celery-worker
$ grep "ORD-789" celery.log
[ERROR] Email sending failed for ORD-789

# No way to see the FULL flow!
```

### After Varicon Observability

**Developer:** "User reports order #789 failed. Let me check..."

```
1. Go to SigNoz
2. Search: "ORD-789"
3. Click the trace_id
4. See EVERYTHING in one view:
   ├── [10:30:01] Django: Order ORD-789 created
   ├── [10:30:02] Django: Payment processed
   ├── [10:30:03] Celery: Sending email for ORD-789
   ├── [10:30:05] Celery: Email sending failed - SMTP timeout
   └── [10:30:05] Celery: Retrying...

5. Root cause found in 30 seconds! 🎉
```

---

## Migration Guide

### Existing Code That Needs Updates

#### 1. Replace `task.delay()` Calls

**Before:**
```python
send_email_task.delay(order_id, customer_email)
```

**After:**
```python
from varicon_observability.celery_helpers import call_task_with_trace_context

call_task_with_trace_context(
    send_email_task,
    order_id,
    customer_email,
    queue="email_queue"  # Optional
)
```

#### 2. Update Celery Worker Initialization

**Before:**
```python
# celery.py
app = Celery("myapp")
# No observability setup
```

**After:**
```python
# celery.py
from celery.signals import worker_process_init

app = Celery("myapp")
app.conf.worker_hijack_root_logger = False  # IMPORTANT!

@worker_process_init.connect
def init_observability(**kwargs):
    from varicon_observability import setup_celery_observability
    setup_celery_observability(service_name="myapp-celery")
```

---

## Testing Observability Setup

### 1. Check Configuration

```python
from varicon_observability import ObservabilityConfig

print(f"Enabled: {ObservabilityConfig.OTEL_ENABLED}")
print(f"Service: {ObservabilityConfig.OTEL_SERVICE_NAME}")
print(f"Endpoint: {ObservabilityConfig.OTEL_EXPORTER_OTLP_ENDPOINT}")
```

### 2. Test Logging

```python
import logging
logger = logging.getLogger(__name__)

logger.info("Test log message")
```

Check SigNoz for this log within 30 seconds.

### 3. Test Tracing

```python
from opentelemetry import trace

tracer = trace.get_tracer(__name__)

with tracer.start_as_current_span("test_span"):
    logger.info("Inside test span")
```

Check SigNoz traces for "test_span".

### 4. Test Celery Trace Propagation

```python
# In view/endpoint
call_task_with_trace_context(test_task)

# In task
@celery_app.task
def test_task():
    logger.info("Test task executed")
```

Check SigNoz - both logs should have the same trace_id.

---

## Best Practices

### 1. Always Use trace_id for Customer Support

When a customer reports an issue:
1. Get the transaction ID, order ID, or timestamp
2. Search in SigNoz by that ID
3. Get the trace_id from the log
4. Filter all logs by that trace_id
5. See the complete flow across all services

### 2. Use Structured Logging

**Good:**
```python
logger.info("Order created", extra={
    "order.id": order_id,
    "order.amount": 99.99,
    "customer.id": customer_id
})
```

**Bad:**
```python
logger.info(f"Order {order_id} for ${99.99} created for customer {customer_id}")
```

The first approach makes logs searchable in SigNoz by attributes.

### 3. Use Custom Spans for Important Operations

```python
with tracer.start_as_current_span("charge_stripe") as span:
    span.set_attribute("amount", 99.99)
    result = stripe.charge(...)
    span.set_attribute("charge.id", result.id)
```

This shows up as a separate block in the trace waterfall.

### 4. Set tenant_context Early

```python
# In middleware or auth layer
from varicon_observability.celery_helpers import tenant_context

tenant_context.set(str(tenant_id))
```

This ensures all logs have the correct tenant_id.

---

## FAQ

### Q: Do I need to change existing logging code?

**A:** No! Existing `logger.info()` calls work as-is. They automatically get `trace_id` and `tenant_id` added.

### Q: What if I don't want to send DB query spans?

**A:** Set `OTEL_FILTER_DATABASE_SPANS=true` (default). Database queries still appear in logs but not in traces.

### Q: Can I disable observability in development?

**A:** Yes! Set `OTEL_ENABLED=false` or don't set `OTEL_EXPORTER_OTLP_ENDPOINT`.

### Q: How much overhead does this add?

**A:** Minimal:
- Logging: ~1-2ms per log (batched)
- Tracing: ~0.5-1ms per span
- Metrics: ~0.1ms per metric point

### Q: What if SigNoz is down?

**A:** Logs/traces buffer in memory and retry automatically. If buffers fill, oldest data is dropped. Your application continues running normally.

### Q: Do I need to call `setup_observability()` in every file?

**A:** No! Call it ONCE at application startup (settings.py, main.py, or celery.py). It sets up global state that all code uses automatically.

---

## Summary: Two Setup Locations

### 1. Web Application (Django or FastAPI)

**Purpose:** Handle incoming HTTP requests

**Setup:**
- `setup_observability()` - once in settings.py or main.py
- `call_task_with_trace_context()` - when calling Celery tasks

**Result:** HTTP requests get traced, logs get trace_id

---

### 2. Celery Worker

**Purpose:** Execute background tasks

**Setup:**
- `setup_celery_observability()` - once per worker process in `@worker_process_init`

**Result:** Tasks receive trace_id from caller, logs get trace_id

---

## Contact & Support

For issues or questions:
1. Check SigNoz dashboard: [Your SigNoz URL]
2. Review this guide
3. Check OpenTelemetry docs: https://opentelemetry.io/docs/
4. Contact DevOps team

---

**Last Updated:** February 2026  
**Package Version:** 1.0.3  
**Maintained By:** Varicon DevOps Team
