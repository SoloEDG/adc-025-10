PYTHON ?= python3
.PHONY: check demo bench verify
check:
	$(PYTHON) -m compileall -q xmlstream tests benchmarks
	$(PYTHON) -m unittest discover -s tests -v
demo:
	$(PYTHON) -m xmlstream --query '//item'
bench:
	$(PYTHON) benchmarks/run.py
verify:
	$(PYTHON) benchmarks/verify_document_mode.py
