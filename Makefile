.PHONY: all lint fmt test clean help build push docker-build docker-push

all: lint test

lint:
\truff check .
\truff format --check .

fmt:
\truff check --fix .
\truff format .

test:
\tpytest tests/ -v

build:
\tpython -m build

push:
\ttwine upload dist/*

docker-build:
\tdocker build -t oaklight/filewright:latest -t oaklight/filewright:$$(grep '__version__' src/filewright/__init__.py | cut -d'"' -f2) .

docker-push:
\tdocker push oaklight/filewright:latest
\tdocker push oaklight/filewright:$$(grep '__version__' src/filewright/__init__.py | cut -d'"' -f2)

clean:
\tfind . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
\tfind . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
\tfind . -type f -name "*.pyc" -delete 2>/dev/null || true

help:
\t@echo "Available targets:"
\t@echo "  lint   - Run ruff check + format check"
\t@echo "  fmt    - Auto-fix lint issues + format code"
\t@echo "  test   - Run pytest"
\t@echo "  build  - Build wheel + sdist"
\t@echo "  push   - Push to PyPI"
\t@echo "  docker-build - Build Docker image"
\t@echo "  docker-push  - Push Docker image"
\t@echo "  clean  - Remove build artifacts"
\t@echo "  help   - Show this help message"
