DIST ?= dist
BUILD_FLAGS := -mod=readonly -trimpath -buildvcs=false
MAC := $(DIST)/darwin-arm64/cines
LINUX := $(DIST)/linux-amd64/cines
NATIVE := $(DIST)/native/cines

.PHONY: build check fmt-check vet test smoke macos linux package-macos package-linux

build:
	go build $(BUILD_FLAGS) -o "$(NATIVE)" ./cmd/cines

fmt-check:
	@files=$$(gofmt -l cmd internal) || exit 1; \
	if test -n "$$files"; then printf '%s\n' "$$files"; exit 1; fi

vet:
	go vet -mod=readonly ./...

test:
	go test -mod=readonly -count=1 -timeout 90s ./...

smoke: build
	@set -eu; profile=$$(mktemp -d); trap 'rmdir "$$profile"' EXIT; \
	result=$$(CINES_HOME="$$profile" "$(NATIVE)" cartelera --demo --vose --text \
	  --ocupado 17:00-19:00 --ida 15 --vuelta 20 --antes-de 23:30); \
	printf '%s\n' "$$result"; \
	printf '%s\n' "$$result" | grep -Fq 'La última órbita'; \
	printf '%s\n' "$$result" | grep -Fq 'Vuelta 22:53'

check: fmt-check vet test smoke
	go mod verify

# La referencia Go y el candidato Python se ejecutan en perfiles temporales.
PYTHON ?= .venv/bin/python
PY_CINES ?= .venv/bin/cines

.PHONY: check-python parity
check-python:
	PYTHONPATH="$(CURDIR)/src" "$(PYTHON)" -m unittest discover -s tests
	PYTHONPATH="$(CURDIR)/src" PATH="$(abspath $(dir $(PY_CINES))):$$PATH" "$(PYTHON)" scripts/test_mcp.py

parity: build
	PYTHONPATH="$(CURDIR)/src" "$(PYTHON)" scripts/parity.py "$(abspath $(NATIVE))" "$(abspath $(PY_CINES))"

macos:
	@test "$$(uname -sm)" = "Darwin arm64" || { echo "Se requiere un Mac con Apple Silicon en modo nativo"; exit 1; }
	GOOS=darwin GOARCH=arm64 CGO_ENABLED=1 go build $(BUILD_FLAGS) -o "$(MAC)" ./cmd/cines

linux:
	GOOS=linux GOARCH=amd64 GOAMD64=v1 CGO_ENABLED=0 go build $(BUILD_FLAGS) -o "$(LINUX)" ./cmd/cines

# Un único ejecutable por paquete, con metadatos fijos para tar y gzip.
define PACK_SCRIPT
import gzip, os, sys, tarfile
src, dest = sys.argv[1:]
with open(src, "rb") as data, open(dest, "wb") as target:
    with gzip.GzipFile(filename="", mode="wb", fileobj=target, mtime=0) as out:
        with tarfile.open(fileobj=out, mode="w", format=tarfile.USTAR_FORMAT) as tar:
            info = tarfile.TarInfo("cines")
            info.mode = 0o755
            info.size = os.fstat(data.fileno()).st_size
            tar.addfile(info, data)
endef
export PACK_SCRIPT

package-macos: macos
	python3 -c "$$PACK_SCRIPT" "$(MAC)" "$(DIST)/cines-darwin-arm64.tar.gz"

package-linux: linux
	python3 -c "$$PACK_SCRIPT" "$(LINUX)" "$(DIST)/cines-linux-amd64.tar.gz"
