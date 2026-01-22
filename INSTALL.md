# Installation Guide

## Local Installation (Development)

```bash
cd varicon_observability
pip install -e .
```

Or with optional dependencies:

```bash
pip install -e ".[full]"
```

## Install from Git Repository

```bash
pip install git+https://github.com/your-org/varicon-observability.git
```

Or with optional dependencies:

```bash
pip install "git+https://github.com/your-org/varicon-observability.git#egg=varicon-observability[full]"
```

## Build and Install from Source

```bash
cd varicon_observability
python -m build
pip install dist/varicon_observability-1.0.0-py3-none-any.whl
```

## Publish to PyPI (Optional)

If you want to publish to PyPI:

```bash
cd varicon_observability
python -m build
python -m twine upload dist/*
```

## Installation Options

- Basic: `pip install varicon-observability`
- Django: `pip install varicon-observability[django]`
- FastAPI: `pip install varicon-observability[fastapi]`
- Celery: `pip install varicon-observability[celery]`
- Full: `pip install varicon-observability[full]`
