# Quick Start - Installation

## Option 1: Install from Local Directory (Recommended for Development)

```bash
cd varicon_observability
pip install -e .
```

## Option 2: Build and Install Wheel

```bash
cd varicon_observability
./build.sh
pip install dist/varicon_observability-*.whl
```

## Option 3: Install from Git (if published)

```bash
pip install git+https://github.com/your-org/varicon-observability.git
```

## Verify Installation

```python
python -c "from varicon_observability import setup_observability; print('✓ Installed successfully')"
```

## Usage

```python
from varicon_observability import setup_observability

setup_observability(service_name="my-service")
```

That's it! All logs, traces, and metrics will be sent to SigNoz.
