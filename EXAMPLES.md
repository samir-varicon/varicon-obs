# Usage Examples

## Django Service (varicon)

```python
# varicon/varicon/asgi.py
import os
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "varicon.settings")

from varicon_observability import setup_observability
setup_observability(service_name="varicon-django")

from django.core.asgi import get_asgi_application
django_asgi_app = get_asgi_application()
```

## FastAPI Service (integrations_service)

```python
# integrations_service/main.py
from fastapi import FastAPI
from varicon_observability import setup_observability

app = FastAPI()

setup_observability(service_name="integration-service")
```

## Celery Workers

```python
# celery.py or celery_config.py
from varicon_observability import setup_observability
from varicon_observability.integrations import setup_celery

setup_observability(service_name="celery-worker")
setup_celery()
```

## Custom Usage

```python
from varicon_observability import setup_observability

setup_observability(
    service_name="my-service",
    enable_traces=True,
    enable_metrics=True,
    enable_logs=True,
    instrument_framework=True
)
```

## Custom Metrics

```python
from varicon_observability import setup_observability, get_meter, get_request_counter, get_request_duration_histogram

setup_observability(service_name="my-service")

# Create custom metrics
meter = get_meter()
counter = meter.create_counter("orders.total", unit="1", description="Total orders")
counter.add(1, {"status": "completed"})

# Use built-in helpers for HTTP metrics
get_request_counter().add(1, {"endpoint": "/api/orders"})
get_request_duration_histogram().record(150.5, {"endpoint": "/api/orders"})  # 150.5ms
```

## Environment Variables

```bash
export OTEL_ENABLED=true
export OTEL_SERVICE_NAME=varicon-django
export OTEL_EXPORTER_OTLP_ENDPOINT=http://signoz-otel-collector:4318
export OTEL_EXPORTER_OTLP_PROTOCOL=grpc
export OTEL_EXPORTER_OTLP_HEADERS=signoz-ingestion-key=your-key
export OTEL_METRIC_EXPORT_INTERVAL=60000  # Metrics export interval in ms
```
