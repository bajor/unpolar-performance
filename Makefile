# ROOT is the tree to check: the working tree, or the staged copy the pre-commit hook makes.
ROOT ?= .
PYTHON ?= python3
_IS_DARWIN := $(filter Darwin,$(shell uname -s))
_SHOULD_OFFLOAD := $(if $(and $(_IS_DARWIN),$(strip $(UNPOLAR_LINUX_HOST)),$(if $(filter 1,$(UNPOLAR_LOCAL_ONLY)),,yes),$(if $(filter .,$(ROOT)),yes,)),1,0)

export UNPOLAR_OFFLOAD_CMD = $(value CMD)

build:
	$(PYTHON) scripts/build.py

check-local:
	$(PYTHON) -m unittest discover --start-directory $(ROOT)/tests
	$(PYTHON) $(ROOT)/scripts/check_reports.py --reports-dir $(ROOT)/reports
	$(PYTHON) $(ROOT)/scripts/build.py --check
	$(PYTHON) $(ROOT)/scripts/check_site.py $(ROOT)/site

check:
ifeq ($(_SHOULD_OFFLOAD),1)
	$(PYTHON) tools/rex-offload -- make check-local
else
	$(MAKE) check-local
endif

hooks:
	git config core.hooksPath .githooks

# Prints the A4 plan with headless Chromium (not in CI); rerun after data/plan.json changes.
pdf: mac-preflight
	$(PYTHON) scripts/build.py
	$(PYTHON) scripts/pdf.py
	$(PYTHON) scripts/build.py

mac-preflight:
	$(PYTHON) tools/rex-offload --mac-preflight

offload-check-host:
	$(PYTHON) tools/rex-offload --check

offload-build:
	$(PYTHON) tools/rex-offload -- make build

offload-check:
	$(PYTHON) tools/rex-offload -- make check-local

offload-cmd:
	$(PYTHON) tools/rex-offload --cmd-env UNPOLAR_OFFLOAD_CMD

.PHONY: build check-local check hooks pdf mac-preflight offload-check-host offload-build offload-check offload-cmd
