# ROOT is the tree to check: the working tree, or the staged copy the pre-commit hook makes.
ROOT ?= .
PYTHON ?= python3

build:
	$(PYTHON) scripts/build.py

check:
	$(PYTHON) -m unittest discover --start-directory $(ROOT)/tests
	$(PYTHON) $(ROOT)/scripts/build.py --check
	$(PYTHON) $(ROOT)/scripts/check_site.py $(ROOT)/site

hooks:
	git config core.hooksPath .githooks

.PHONY: build check hooks
