PYTHON ?= python3
.PHONY: check demo bench
check:
	$(PYTHON) -m compileall -q xmlstream tests benchmarks
	$(PYTHON) -m unittest discover -s tests -v
demo:
	$(PYTHON) -m xmlstream --query '//item'
bench:
	$(PYTHON) benchmarks/run.py
