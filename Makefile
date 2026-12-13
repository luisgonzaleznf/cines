PYTHON ?= .venv/bin/python
PY_CINES ?= .venv/bin/cines
DIST ?= dist
GO_REFERENCE := 657c80479fdc04a0308bbfdc1eb20f46896c6fb8
REFERENCE_DIR := $(CURDIR)/dist/reference-$(GO_REFERENCE)

.PHONY: build check check-python check-remoto test smoke fmt-check reference check-reference parity package-macos package-linux

build:
	uv build --wheel --out-dir "$(DIST)"

fmt-check:
	.venv/bin/ruff check src tests scripts remoto/generar.py
	.venv/bin/ruff format --check src tests scripts remoto/generar.py

test:
	PYTHONPATH="$(CURDIR)/src" "$(PYTHON)" -m unittest discover -s tests

smoke:
	PYTHONPATH="$(CURDIR)/src" PATH="$(abspath $(dir $(PY_CINES))):$$PATH" "$(PYTHON)" scripts/test_mcp.py

check-python: test smoke
check-remoto:
	"$(PYTHON)" remoto/generar.py
	node --test remoto/*.test.mjs

check: fmt-check check-python
ifeq ($(GITHUB_ACTIONS),true)
check: check-remoto
endif

# Solo para paridad o paquetes históricos. No afecta al paquete Python.
reference:
	@git cat-file -e "$(GO_REFERENCE)^{commit}" || { echo "Se necesita el historial de Git de CINES"; exit 1; }
	@mkdir -p "$(REFERENCE_DIR)"
	@git archive --format=tar "$(GO_REFERENCE)" | tar -xf - -C "$(REFERENCE_DIR)"

check-reference: reference
	$(MAKE) -C "$(REFERENCE_DIR)" check

parity: reference
	$(MAKE) -C "$(REFERENCE_DIR)" build
	PYTHONPATH="$(CURDIR)/src" "$(PYTHON)" scripts/parity.py "$(REFERENCE_DIR)/dist/native/cines" "$(abspath $(PY_CINES))"

package-macos package-linux: reference
	$(MAKE) -C "$(REFERENCE_DIR)" $@ DIST="$(abspath $(DIST))"
