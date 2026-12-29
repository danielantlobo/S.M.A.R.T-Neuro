NUM    ?= 91
SEED   ?= 2026
PYTHON ?= .venv/bin/python3

.PHONY: environment pacs-clean pacs-conditioned check clean inspect

environment: pacs-clean pacs-conditioned inspect

pacs-clean:
	$(PYTHON) scripts/build_pacs/build_clean_pacs.py --num $(NUM) --seed $(SEED)

pacs-conditioned:
	$(PYTHON) scripts/build_pacs/build_conditioned_pacs.py --num $(NUM) --seed $(SEED)

inspect:
	npx @modelcontextprotocol/inspector --config mcp.json

check:
	$(PYTHON) scripts/check.py

clean:
	rm -rf environment/pacs/clean-pacs environment/pacs/conditioned-pacs
	rm -f evaluation/ground-truth/clean-pacs.json evaluation/ground-truth/conditioned-pacs.json