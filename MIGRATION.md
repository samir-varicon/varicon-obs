# Migration Guide

## Step 1: Install the Package

```bash
cd varicon_observability
pip install -e ".[full]"
```

## Step 2: Update Django Service (varicon)

### Option A: Update asgi.py (Recommended)

```python
# varicon/varicon/asgi.py
import os
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "varicon.settings")

# Add this BEFORE Django imports
from varicon_observability import setup_observability
setup_observability(service_name="varicon-django")

# Rest of your asgi.py code...
from django.core.asgi import get_asgi_application
django_asgi_app = get_asgi_application()
```

### Option B: Update AppConfig (Alternative)

```python
# varicon/varicon/apps.py
from django.apps import AppConfig
from varicon_observability import setup_observability

class VariconConfig(AppConfig):
    name = "varicon"
    
    def ready(self):
        setup_observability(service_name="varicon-django")
```

## Step 3: Update FastAPI Service (integrations_service)

```python
# integrations_service/integration_management/main.py
from fastapi import FastAPI
from varicon_observability import setup_observability

# Add this at the top, before app creation
setup_observability(service_name="integration-service")

app = FastAPI(...)
```

## Step 4: Update Celery (if needed)

```python
# celery.py or celery_config.py
from varicon_observability import setup_observability, setup_celery

setup_observability(service_name="celery-worker")
setup_celery()
```

## Step 5: Remove Old Code (Optional)

After verifying everything works, you can remove:
- `varicon/varicon/otel_config.py` (replaced by package)
- `integrations_service/.../otel_init.py` (replaced by package)

Keep your existing logging code - it will work automatically!

## Verification

1. Check SigNoz dashboard for logs, traces, and metrics
2. Verify logs appear with trace correlation
3. Test that existing logging still works

## Rollback

If issues occur, simply remove the `setup_observability()` call and revert to old code.
