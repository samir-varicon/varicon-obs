# Varicon Observability Package

This package provides OpenTelemetry-based observability (logging, tracing, and metrics) for Varicon applications.

## Overview

The Varicon Observability package is a reusable module that sets up OpenTelemetry instrumentation for Python applications. It supports:

- **Logging**: Capture and export application logs to OTLP endpoints
- **Tracing**: Distributed tracing for FastAPI, Celery, and HTTP clients
- **Metrics**: Application performance and business metrics
- **Framework Integration**: Automatic instrumentation for common frameworks

## Package Structure

```
varicon_observability/
├── __init__.py           # Public API exports
├── setup.py              # Main setup_observability() function
├── config.py             # Configuration from environment variables
├── logs.py               # OpenTelemetry logging setup
├── traces.py             # OpenTelemetry tracing setup
├── metrics.py            # OpenTelemetry metrics setup
├── integrations.py       # Framework-specific instrumentation
├── filters.py            # Log filters to reduce noise
└── capture.py            # Ensure all logs are captured
```

## Usage

### Basic Setup

```python
from integration_management.varicon_observability import setup_observability

# Initialize observability
observability_enabled = setup_observability(
    service_name="my-service",
    enable_traces=True,
    enable_metrics=True,
    enable_logs=True,
    instrument_framework=True,
)

if observability_enabled:
    print("Observability initialized")
else:
    print("Observability disabled or failed")
```

### FastAPI Integration

```python
from fastapi import FastAPI
from integration_management.varicon_observability import setup_observability, setup_fastapi

# Initialize observability first
setup_observability(service_name="my-api")

# Create FastAPI app
app = FastAPI()

# Instrument FastAPI
setup_fastapi(app)
```

### Celery Integration

```python
from celery import Celery
from celery.signals import worker_process_init
from integration_management.varicon_observability import setup_observability

@worker_process_init.connect
def setup_worker_observability(**kwargs):
    setup_observability(
        service_name="my-service-celery",
        instrument_framework=True,
    )

app = Celery("my-app")
```

## Configuration

Set these environment variables:

```bash
# Enable/disable
OTEL_ENABLED=true

# Service info
OTEL_SERVICE_NAME=my-service
OTEL_SERVICE_VERSION=1.0.0
OTEL_DEPLOYMENT_ENVIRONMENT=production

# Exporter
OTEL_EXPORTER_OTLP_ENDPOINT=http://collector:4318
OTEL_EXPORTER_OTLP_PROTOCOL=grpc  # or http/protobuf
OTEL_EXPORTER_OTLP_HEADERS=key1=value1,key2=value2  # Optional
```

## API Reference

### `setup_observability()`

Main setup function that initializes OpenTelemetry.

**Parameters:**
- `service_name` (str, optional): Service name (overrides env var)
- `enable_traces` (bool, default=True): Enable distributed tracing
- `enable_metrics` (bool, default=True): Enable metrics collection
- `enable_logs` (bool, default=True): Enable log export
- `instrument_framework` (bool, default=True): Auto-instrument frameworks

**Returns:**
- `bool`: True if observability was enabled, False otherwise

**Example:**
```python
success = setup_observability(
    service_name="my-service",
    enable_traces=True,
    enable_metrics=False,  # Disable metrics
    enable_logs=True,
)
```

### `setup_fastapi(app)`

Instrument a FastAPI application.

**Parameters:**
- `app` (FastAPI, optional): FastAPI app instance to instrument

**Returns:**
- `bool`: True if instrumentation succeeded

**Example:**
```python
from fastapi import FastAPI
from integration_management.varicon_observability import setup_fastapi

app = FastAPI()
setup_fastapi(app)
```

### `setup_celery()`

Instrument Celery.

**Returns:**
- `bool`: True if instrumentation succeeded

**Example:**
```python
from integration_management.varicon_observability import setup_celery

setup_celery()
```

### `setup_django()`

Instrument Django and Psycopg2.

**Returns:**
- `bool`: True if instrumentation succeeded

**Example:**
```python
from integration_management.varicon_observability import setup_django

# Call early in Django initialization
setup_django()
```

### `ObservabilityConfig`

Configuration class that reads from environment variables.

**Attributes:**
- `OTEL_ENABLED` (bool): Whether observability is enabled
- `OTEL_SERVICE_NAME` (str): Service name
- `OTEL_SERVICE_VERSION` (str): Service version
- `OTEL_DEPLOYMENT_ENVIRONMENT` (str): Environment (dev/staging/prod)
- `OTEL_EXPORTER_OTLP_ENDPOINT` (str): OTLP endpoint URL
- `OTEL_EXPORTER_OTLP_PROTOCOL` (str): Protocol (grpc/http)
- `OTEL_EXPORTER_OTLP_HEADERS` (str): Headers as CSV

**Methods:**
- `parse_headers()`: Parse headers string into dict

**Example:**
```python
from integration_management.varicon_observability import ObservabilityConfig

print(f"Service: {ObservabilityConfig.OTEL_SERVICE_NAME}")
print(f"Endpoint: {ObservabilityConfig.OTEL_EXPORTER_OTLP_ENDPOINT}")

headers = ObservabilityConfig.parse_headers()
```

## Features

### Automatic Instrumentation

When `instrument_framework=True`, the following are automatically instrumented:

- **FastAPI**: HTTP requests, middleware, dependencies
- **HTTPX**: HTTP client requests
- **Requests**: HTTP client requests (legacy)
- **Redis**: Redis operations
- **Celery**: Task execution, broker operations
- **Psycopg2**: Database queries (if Django detected)

### Log Filtering

Noisy loggers are automatically filtered to reduce noise:

- `urllib3`
- `opentelemetry.*`
- `requests`
- `httpx`
- `botocore` / `boto3`

You can modify the filter list in `filters.py`.

### Context Propagation

Traces are automatically propagated across:
- HTTP requests (via `traceparent` header)
- Celery tasks (via message headers)
- Database queries (via span context)

### Resource Attributes

All telemetry includes these resource attributes:
- `service.name`: Service name
- `service.version`: Service version
- `deployment.environment`: Environment

## Advanced Usage

### Custom Spans

Create custom spans in your code:

```python
from opentelemetry import trace

tracer = trace.get_tracer(__name__)

def process_order(order_id):
    with tracer.start_as_current_span("process_order") as span:
        span.set_attribute("order.id", order_id)
        # Your code here
```

### Structured Logging

Add structured attributes to logs:

```python
import logging

logger = logging.getLogger(__name__)

logger.info("Order processed", extra={
    "order.id": order_id,
    "customer.id": customer_id,
    "amount": 99.99,
})
```

### Custom Metrics

Create custom metrics:

```python
from opentelemetry import metrics

meter = metrics.get_meter(__name__)

# Counter
orders_counter = meter.create_counter(
    "orders.processed",
    description="Number of orders processed",
)
orders_counter.add(1, {"order.type": "standard"})

# Histogram
order_duration = meter.create_histogram(
    "orders.duration",
    unit="ms",
    description="Order processing duration",
)
order_duration.record(150, {"order.type": "standard"})
```

## Troubleshooting

### Observability not initializing

1. Check `OTEL_ENABLED=true`
2. Check `OTEL_EXPORTER_OTLP_ENDPOINT` is set
3. Check collector is reachable
4. Check application logs for errors

### Logs not appearing

1. Verify LoggingHandler is attached to root logger
2. Check log level (should be DEBUG or INFO)
3. Verify OTLP endpoint is accepting logs
4. Check for errors in application logs

### Traces not appearing

1. Verify tracing is enabled: `enable_traces=True`
2. Check trace exporter is configured
3. Verify OTLP endpoint supports traces
4. Check for errors in application logs

### High memory usage

1. Reduce batch size in `logs.py`:
   ```python
   BatchLogRecordProcessor(exporter, max_queue_size=512)
   ```

2. Increase export interval:
   ```python
   BatchLogRecordProcessor(exporter, schedule_delay_millis=10000)
   ```

3. Use sampling for traces (see traces.py)

## Best Practices

1. **Initialize once**: Call `setup_observability()` once at application startup
2. **Service naming**: Use descriptive service names (e.g., "integration-service-celery" for workers)
3. **Environment variables**: Use env vars for configuration, not hardcoded values
4. **Error handling**: The package handles errors gracefully and logs them
5. **Testing**: Use the test script to verify observability is working
6. **Backward compatibility**: Existing logging continues to work alongside OpenTelemetry

## Testing

Use the provided test script:

```bash
python test_observability.py
```

This tests:
- Configuration loading
- Endpoint connectivity
- Observability initialization
- Log capture
- Trace creation

## Version History

- **1.0.0** (2026-01-24): Initial release
  - OpenTelemetry logging, tracing, and metrics
  - FastAPI, Celery, and HTTP client instrumentation
  - Configurable via environment variables
  - Log filtering and capture
  - Backward compatible with existing logging

## License

Internal Varicon package - not for public distribution.

## Support

For issues or questions:
1. Check the main documentation: `VARICON_OBSERVABILITY_INTEGRATION.md`
2. Review OpenTelemetry docs: https://opentelemetry.io/docs/
3. Contact the DevOps team

