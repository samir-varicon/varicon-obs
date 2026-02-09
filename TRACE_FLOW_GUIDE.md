# Varicon Observability - Trace & Tenant Flow Diagram

This document shows exactly how `trace_id` and `tenant_id` flow through the system.

---

## Scenario: Customer Creates an Order

**Customer:** ACME Corp  
**Tenant ID:** `acme-123`  
**Action:** POST /api/orders  
**Flow:** API creates order → Celery sends confirmation email

---

## Complete Flow Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                          1. CUSTOMER BROWSER                                 │
│                                                                             │
│  POST /api/orders                                                           │
│  Headers:                                                                   │
│    Authorization: Bearer eyJhbGc...                                         │
│    Tenant-Id: acme-123                                                      │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                     2. DJANGO / FASTAPI SERVER                              │
│                                                                             │
│  ┌────────────────────────────────────────────────────────────────────┐    │
│  │ TraceContextMiddleware (Automatic)                                 │    │
│  │                                                                    │    │
│  │ ① Extract tenant_id from headers                                   │    │
│  │    tenant_id = request.headers.get('Tenant-Id')                    │    │
│  │    → "acme-123"                                                    │    │
│  │                                                                    │    │
│  │ ② Store in thread-safe storage                                     │    │
│  │    tenant_context.set("acme-123")  📦                              │    │
│  │                                                                    │    │
│  │ ③ Create span (OpenTelemetry GENERATES trace_id)                   │    │
│  │    with tracer.start_as_current_span("POST /api/orders"):          │    │
│  │        trace_id:  abc123def456789... ← GENERATED (NEW)            │    │
│  │        span_id:   1111111111111111   ← GENERATED (NEW)            │    │
│  │        tenant_id: acme-123           ← FROM HEADER                 │    │
│  └────────────────────────────────────────────────────────────────────┘    │
│                                      │                                      │
│  ┌────────────────────────────────────────────────────────────────────┐    │
│  │ Your View Code                                                     │    │
│  │                                                                    │    │
│  │ logger.info("Creating order") ← LOG #1                             │    │
│  │   TraceContextFilter automatically adds:                           │    │
│  │   ✓ trace_id: abc123def456...                                     │    │
│  │   ✓ span_id:  1111111111111111                                    │    │
│  │   ✓ tenant_id: acme-123                                           │    │
│  │                                                                    │    │
│  │ order = Order.objects.create(...)                                  │    │
│  │                                                                    │    │
│  │ logger.info(f"Order {order.id} created") ← LOG #2                  │    │
│  │   ✓ trace_id: abc123def456... (SAME)                              │    │
│  │   ✓ span_id:  1111111111111111 (SAME)                             │    │
│  │   ✓ tenant_id: acme-123 (SAME)                                    │    │
│  │                                                                    │    │
│  │ call_task_with_trace_context(send_email_task, order.id)           │    │
│  └────────────────────────────────────────────────────────────────────┘    │
│                                      │                                      │
└──────────────────────────────────────┼──────────────────────────────────────┘
                                       │
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│              3. call_task_with_trace_context() FUNCTION                     │
│                   (celery_helpers.py)                                       │
│                                                                             │
│  ① carrier = {}                                                             │
│                                                                             │
│  ② inject(carrier)  ← OpenTelemetry extracts current span context          │
│     carrier = {                                                             │
│       "traceparent": "00-abc123def456...-1111111111111111-01"              │
│                       ││  └─ trace_id     └─ span_id      └─flags          │
│                       │└─ version (always 00)                               │
│     }                                                                       │
│                                                                             │
│  ③ current_tenant = tenant_context.get()  ← Get from storage               │
│     carrier['x-tenant-id'] = 'acme-123'                                     │
│                                                                             │
│  ④ task.apply_async(args=args, headers=carrier, queue="queue_A")           │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
                                       │
                                       │ Celery Message:
                                       │ {
                                       │   "task": "send_email_task",
                                       │   "args": ["order-123"],
                                       │   "headers": {
                                       │     "traceparent": "00-abc123...-1111...-01",
                                       │     "x-tenant-id": "acme-123"
                                       │   },
                                       │   "queue": "queue_A"
                                       │ }
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                        4. REDIS / RABBITMQ                                   │
│                     (Message Queue - In Transit)                            │
└─────────────────────────────────────────────────────────────────────────────┘
                                       │
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                          5. CELERY WORKER                                    │
│                                                                             │
│  ┌────────────────────────────────────────────────────────────────────┐    │
│  │ Worker Startup (ONE TIME)                                          │    │
│  │                                                                    │    │
│  │ @worker_process_init.connect                                       │    │
│  │ def init_celery_observability():                                   │    │
│  │     setup_celery_observability()                                   │    │
│  │         └── Registers @task_prerun/@task_postrun signal handlers   │    │
│  └────────────────────────────────────────────────────────────────────┘    │
│                                      │                                      │
│  ┌────────────────────────────────────────────────────────────────────┐    │
│  │ @task_prerun Signal Fires (EVERY TASK - Automatic)                │    │
│  │     (celery_instrumentation.py)                                    │    │
│  │                                                                    │    │
│  │ ① headers = task.request.get('headers')                             │    │
│  │    {                                                               │    │
│  │      "traceparent": "00-abc123def456...-1111111111111111-01",     │    │
│  │      "x-tenant-id": "acme-123"                                     │    │
│  │    }                                                               │    │
│  │                                                                    │    │
│  │ ② Extract tenant_id                                                │    │
│  │    tenant_id = headers.get('x-tenant-id')  → "acme-123"           │    │
│  │    tenant_context.set("acme-123")  📦                              │    │
│  │                                                                    │    │
│  │ ③ Extract trace context from traceparent                           │    │
│  │    parent_context = extract(headers)                               │    │
│  │    Parses: trace_id = abc123def456...                             │    │
│  │            parent_span_id = 1111111111111111                       │    │
│  │                                                                    │    │
│  │ ④ Create CHILD span with SAME trace_id                             │    │
│  │    span = tracer.start_span(                                       │    │
│  │        name="celery.task.execute",                                 │    │
│  │        context=parent_context  ← Links to parent span!             │    │
│  │    )                                                               │    │
│  │    span now has:                                                   │    │
│  │      trace_id: abc123def456... (SAME AS API! ✅)                   │    │
│  │      span_id:  2222222222222222 (NEW for this operation)          │    │
│  │      parent:   1111111111111111 (links to API span)               │    │
│  │                                                                    │    │
│  │ ⑤ Make span current (so logs can access it)                        │    │
│  │    new_context = trace.set_span_in_context(span)                   │    │
│  │    otel_context.attach(new_context)                                │    │
│  │                                                                    │    │
│  │ ⑥ Verify                                                            │    │
│  │    logger.info("[OTEL_CELERY] ✓ Task trace_id: abc123...")        │    │
│  └────────────────────────────────────────────────────────────────────┘    │
│                                      │                                      │
│  ┌────────────────────────────────────────────────────────────────────┐    │
│  │ Your Task Code Executes                                            │    │
│  │                                                                    │    │
│  │ @celery_app.task                                                   │    │
│  │ def send_email_task(order_id):                                     │    │
│  │     logger.info(f"Sending email for {order_id}") ← LOG #3          │    │
│  │       TraceContextFilter automatically adds:                       │    │
│  │       ✓ trace_id: abc123def456... (SAME AS API! ✅)                │    │
│  │       ✓ span_id:  2222222222222222 (Celery span)                  │    │
│  │       ✓ tenant_id: acme-123 (SAME AS API! ✅)                      │    │
│  │                                                                    │    │
│  │     send_email(...)                                                │    │
│  │                                                                    │    │
│  │     logger.info("Email sent") ← LOG #4                             │    │
│  │       ✓ trace_id: abc123def456... (STILL SAME! ✅)                 │    │
│  │       ✓ tenant_id: acme-123 (STILL SAME! ✅)                       │    │
│  └────────────────────────────────────────────────────────────────────┘    │
│                                      │                                      │
│  ┌────────────────────────────────────────────────────────────────────┐    │
│  │ @task_postrun Signal Fires (Cleanup - Automatic)                  │    │
│  │                                                                    │    │
│  │ ① span.end()  ← End the Celery span                                │    │
│  │ ② otel_context.detach()  ← Restore previous context               │    │
│  │ ③ tenant_context.set("unknown-tenant")  ← Reset tenant             │    │
│  └────────────────────────────────────────────────────────────────────┘    │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
                                       │
                                       │ All logs & spans exported via OTLP
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                           6. SIGNOZ BACKEND                                  │
│                                                                             │
│  Logs Table:                                                                │
│  ┌────────────┬──────────────────┬──────────┬──────────────────────────┐   │
│  │ Time       │ Service          │ Tenant   │ Message                  │   │
│  ├────────────┼──────────────────┼──────────┼──────────────────────────┤   │
│  │ 10:30:01   │ varicon-backend  │ acme-123 │ Creating order           │   │
│  │ 10:30:02   │ varicon-backend  │ acme-123 │ Order ORD-789 created    │   │
│  │ 10:30:03   │ varicon-backend  │ acme-123 │ [TRACE_INJECT] trace...  │   │
│  │ 10:30:04   │ varicon-backend- │ acme-123 │ [OTEL_CELERY] ✓ Task...  │   │
│  │            │     celery       │          │                          │   │
│  │ 10:30:04   │ varicon-backend- │ acme-123 │ Sending email for ORD... │   │
│  │            │     celery       │          │                          │   │
│  │ 10:30:05   │ varicon-backend- │ acme-123 │ Email sent               │   │
│  │            │     celery       │          │                          │   │
│  └────────────┴──────────────────┴──────────┴──────────────────────────┘   │
│                                                                             │
│  ALL have trace_id: abc123def456789...                                     │
│                                                                             │
│  Traces View:                                                               │
│  ┌────────────────────────────────────────────────────────────────────┐    │
│  │ trace_id: abc123def456789...                                      │    │
│  │ tenant_id: acme-123                                               │    │
│  │                                                                   │    │
│  │ POST /api/orders (span: 1111...) ─────────────────── 1000ms      │    │
│  │ ├── http.method: POST                                             │    │
│  │ ├── http.url: /api/orders                                         │    │
│  │ ├── http.status_code: 201                                         │    │
│  │ ├── tenant_id: acme-123                                           │    │
│  │ │                                                                 │    │
│  │ └── celery.task.execute (span: 2222..., parent: 1111) ── 800ms   │    │
│  │     ├── celery.task_name: send_email_task                         │    │
│  │     ├── celery.task_id: abc-def-123                               │    │
│  │     └── tenant_id: acme-123                                       │    │
│  └────────────────────────────────────────────────────────────────────┘    │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Data Flow: Step by Step

### Step 1: Request Arrives

```
INPUT:  HTTP headers contain tenant_id
        ↓
STORE:  tenant_context.set("acme-123")
        ↓
OUTPUT: Every log from this thread has tenant_id
```

### Step 2: Middleware Creates Span

```
INPUT:  First span for this request
        ↓
GENERATE: trace_id = abc123def456... (random 128-bit)
          span_id = 1111111111111111 (random 64-bit)
        ↓
STORE:  In "current span" context
        ↓
OUTPUT: Every log from this thread has trace_id and span_id
```

### Step 3: Call Celery Task

```
INPUT:  Current span context + tenant_context
        ↓
EXTRACT: trace_id from span
         tenant_id from context
        ↓
FORMAT: traceparent = "00-<trace_id>-<span_id>-01"
        ↓
INJECT: Into task message headers
        ↓
OUTPUT: Message with trace context
```

### Step 4: Worker Receives Message

```
INPUT:  Task message with headers
        ↓
EXTRACT: trace_id from traceparent
         tenant_id from x-tenant-id
        ↓
STORE:  tenant_context.set(tenant_id)
        ↓
CREATE: Child span with SAME trace_id
        ↓
ATTACH: Make span current
        ↓
OUTPUT: Every log from this task has SAME trace_id and tenant_id
```

---

## The traceparent Header Format

```
traceparent: 00-abc123def456789...-1111111111111111-01
             │  │                  │                 │
             │  │                  │                 └─ Flags (01=sampled)
             │  │                  └─ Parent span_id (16 hex chars)
             │  └─ trace_id (32 hex chars)
             └─ Version (always 00)
```

This is the **W3C Trace Context** standard that OpenTelemetry uses.

---

## Key Storage Mechanisms

### 1. trace_id & span_id Storage

**Where:** OpenTelemetry Span Context  
**How accessed:** `trace.get_current_span().get_span_context()`  
**Scope:** Thread-local (each thread has its own)  
**Lifetime:** Duration of the span  

```python
span = trace.get_current_span()
ctx = span.get_span_context()
trace_id = format(ctx.trace_id, "032x")
span_id = format(ctx.span_id, "016x")
```

### 2. tenant_id Storage

**Where:** Python `contextvars.ContextVar`  
**How accessed:** `tenant_context.get()`  
**Scope:** Context-local (follows async/thread context)  
**Lifetime:** Set at start of request/task, reset at end  

```python
from varicon_observability.celery_helpers import tenant_context

# Set
tenant_context.set("acme-123")

# Get
tenant_id = tenant_context.get()  # "acme-123"
```

---

## Propagation Methods

### HTTP → API (Automatic)

```
Request Headers: Tenant-Id: acme-123
        ↓
Django/FastAPI Middleware extracts it
        ↓
tenant_context.set("acme-123")
```

### API → Celery (Manual)

```
call_task_with_trace_context(task, args)
        ↓
Injects headers: traceparent, x-tenant-id
        ↓
Celery message carries them
```

### Celery → Task (Automatic)

```
@task_prerun signal fires
        ↓
Extracts from message headers
        ↓
Creates span + sets tenant_context
```

---

## Timeline View

```
Time    │ Location    │ trace_id        │ span_id  │ tenant_id │ Event
────────┼─────────────┼─────────────────┼──────────┼───────────┼─────────────────────
10:30:01│ Django      │ abc123... (NEW) │ 1111...  │ acme-123  │ Request arrives
10:30:01│ Django      │ abc123...       │ 1111...  │ acme-123  │ LOG: Creating order
10:30:02│ Django      │ abc123...       │ 1111...  │ acme-123  │ LOG: Order created
10:30:02│ Django      │ abc123...       │ 1111...  │ acme-123  │ Call Celery task
        │             │                 │          │           │
10:30:03│ Queue       │ abc123...       │ -        │ acme-123  │ Message in transit
        │             │                 │          │           │
10:30:04│ Celery      │ abc123... (GET) │ 2222(NEW)│ acme-123  │ Task starts
10:30:04│ Celery      │ abc123...       │ 2222...  │ acme-123  │ LOG: Sending email
10:30:05│ Celery      │ abc123...       │ 2222...  │ acme-123  │ LOG: Email sent
10:30:05│ Celery      │ -               │ -        │ reset     │ Task cleanup
```

**Notice:** trace_id stays `abc123...` throughout!

---

## What Gets Automatically Added to Every Log

```python
# You write this:
logger.info("Order created")

# SigNoz receives this:
{
  "timestamp": "2026-02-08T10:30:01.123Z",
  "body": "Order created",
  "severity_text": "INFO",
  
  # Automatically added by varicon_observability:
  "trace_id": "abc123def456789...",
  "span_id": "1111111111111111",
  "trace_flags": 1,
  "tenant_id": "acme-123",
  
  # Service metadata:
  "service.name": "varicon-backend",
  "service.version": "1.0.0",
  "deployment.environment": "production",
  
  # Source information:
  "code.filepath": "project/views.py",
  "code.function": "create_order",
  "code.lineno": 123
}
```

---

## Span Hierarchy Example

```
trace_id: abc123def456...

POST /api/orders (span_id: 1111, parent: none)
├── authenticate (span_id: 1a1a, parent: 1111)
├── create_order (span_id: 1b1b, parent: 1111)
│   ├── validate_inventory (span_id: 1c1c, parent: 1b1b)
│   └── charge_payment (span_id: 1d1d, parent: 1b1b)
│       └── HTTP POST stripe.com (span_id: 1e1e, parent: 1d1d)
└── celery.task.execute (span_id: 2222, parent: 1111)
    └── send_email (span_id: 2a2a, parent: 2222)
        └── HTTP POST sendgrid.com (span_id: 2b2b, parent: 2a2a)
```

**All spans have the SAME trace_id: `abc123def456...`**

---

## Two Critical Functions Compared

### celery_helpers.py (Sender)

```python
def call_task_with_trace_context(task, *args, **kwargs):
    """RUN THIS: When you CALL a task from API/view"""
    
    carrier = {}
    inject(carrier)  # Add trace_id
    carrier['x-tenant-id'] = tenant_context.get()  # Add tenant_id
    
    return task.apply_async(headers=carrier)
```

**When:** Every time you call a Celery task from web code  
**Where:** Django views, FastAPI endpoints  
**Does:** Puts trace_id into message headers  

---

### celery_instrumentation.py (Receiver)

```python
@task_prerun.connect
def extract_trace_context_on_prerun(task=None, **kwargs):
    """RUNS AUTOMATICALLY: When worker RECEIVES a task"""
    
    headers = task.request.get('headers')
    parent_context = extract(headers)  # Get trace_id
    tenant_context.set(headers.get('x-tenant-id'))  # Get tenant_id
    
    span = tracer.start_span(context=parent_context)
    otel_context.attach(span)
```

**When:** Automatically when ANY task starts  
**Where:** Celery worker  
**Does:** Extracts trace_id from headers, creates child span  

---

## Debugging Checklist

### "My Celery logs don't have trace_id"

Check these in order:

```
1. Did you call setup_celery_observability() in worker?
   └─ Check worker logs for: "Varicon Observability initialized for Celery worker"

2. Did you use call_task_with_trace_context() to call the task?
   └─ Check API logs for: "[TRACE_INJECT] Injecting trace_id ... into task"

3. Did the worker receive the headers?
   └─ Check worker logs for: "[OTEL_CELERY] ✓ Task ... trace_id: ..."

4. Are filters working?
   └─ Check if TraceContextFilter is attached to logger
```

### "My API logs don't have trace_id"

Check these in order:

```
1. Is observability enabled?
   └─ Check for: "Varicon Observability initialized"

2. Is middleware installed? (Django)
   └─ Check MIDDLEWARE list has TraceContextMiddleware

3. Is FastAPI instrumented? (FastAPI)
   └─ Check for: "FastAPI instrumented with Varicon Observability"

4. Are log handlers attached?
   └─ Check for: "OpenTelemetry logging configured"
```

---

## Summary: The Two Sides

```
┌──────────────────────┐              ┌──────────────────────┐
│   SENDER (API)       │              │  RECEIVER (Worker)   │
│                      │              │                      │
│ call_task_with_      │   Message    │ @task_prerun         │
│ trace_context()      │   with       │ (auto-registered)    │
│                      │   headers    │                      │
│ ① Get trace_id       │─────────────▶│ ① Read headers       │
│ ② Put in headers     │              │ ② Extract trace_id   │
│ ③ Send message       │              │ ③ Create child span  │
│                      │              │ ④ Attach span        │
└──────────────────────┘              └──────────────────────┘
        ▲                                      ▲
        │                                      │
    celery_helpers.py              celery_instrumentation.py
    (Manual - you call it)         (Automatic - setup once)
```

**Both needed for end-to-end tracing!**

---

## When You See These Logs, Everything is Working

### In API/Web Logs:

```
[INFO] Varicon Observability initialized successfully
[INFO] FastAPI instrumented with Varicon Observability
[INFO] Request: {'page': '1'}
[INFO] [TRACE_INJECT] Injecting trace_id abc123... into task my_task
```

### In Celery Worker Logs:

```
[INFO] Varicon Observability initialized for Celery worker
[INFO] Celery trace context propagation configured
[INFO] [OTEL_CELERY] ✓ Task my_task trace_id: abc123..., tenant_id: acme-123
[INFO] Sending email for order ORD-789
```

---

## SigNoz Query Examples

### Get all logs for a specific trace

```
Filter: trace_id = "abc123def456..."
```

### Get all logs for a tenant

```
Filter: tenant_id = "acme-123"
```

### Get all logs for a tenant today

```
Filter: tenant_id = "acme-123" AND timestamp >= today
```

### Get failed operations for a tenant

```
Filter: tenant_id = "acme-123" AND (level = "ERROR" OR level = "CRITICAL")
```

### Get logs for specific order

```
Filter: attributes["order.id"] = "ORD-789"
```

---

## Common Mistakes & Fixes

| Mistake | Why It's Wrong | Fix |
|---------|---------------|-----|
| `my_task.delay(args)` | Doesn't pass trace_id | Use `call_task_with_trace_context()` |
| Setup in multiple places | Can cause duplicate handlers | Setup once at startup |
| Missing worker_hijack_root_logger=False | Celery removes OTel handlers | Set to False in celery config |
| Not setting tenant_context | Logs won't have tenant_id | Call `tenant_context.set()` early |

---

## Remember

1. **Setup once** - `setup_observability()` in web app, `setup_celery_observability()` in worker
2. **Use helpers** - `call_task_with_trace_context()` when calling tasks
3. **Trust the system** - trace_id and tenant_id are added automatically
4. **Search in SigNoz** - Filter by trace_id to see complete flow
5. **Both sides needed** - Sender (celery_helpers) + Receiver (celery_instrumentation)

---

**Quick Start:** See DEVELOPER_GUIDE.md for complete setup instructions.
