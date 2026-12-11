# ROOT is the tree to check: the working tree, or the staged copy the pre-commit hook makes.
ROOT ?= .
PYTHON ?= python3

build:
	$(PYTHON) scripts/build.py

check:
	$(PYTHON) -m unittest discover --start-directory $(ROOT)/tests
	$(PYTHON) $(ROOT)/scripts/check_reports.py --reports-dir $(ROOT)/reports
	$(PYTHON) $(ROOT)/scripts/build.py --check
	$(PYTHON) $(ROOT)/scripts/check_site.py $(ROOT)/site

hooks:
	git config core.hooksPath .githooks

# Prints the A4 plan with headless Chromium (not in CI); rerun after data/plan.json changes.
pdf:
	$(PYTHON) scripts/build.py
	$(PYTHON) scripts/pdf.py
	$(PYTHON) scripts/build.py

.PHONY: build check hooks pdf
