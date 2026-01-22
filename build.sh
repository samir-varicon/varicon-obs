#!/bin/bash
# Build script for varicon-observability package

echo "Building varicon-observability package..."

# Install build tools if needed
python3 -m pip install --upgrade build twine wheel

# Build the package
python3 -m build

echo "Build complete! Distribution files are in the dist/ directory."
echo ""
echo "To install locally:"
echo "  pip install dist/varicon_observability-*.whl"
echo ""
echo "To upload to PyPI (requires credentials):"
echo "  python3 -m twine upload dist/*"
