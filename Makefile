NUM    ?= 91
SEED   ?= 2026
PYTHON ?= .venv/bin/python3

.PHONY: environment pacs-clean pacs-conditioned check clean

environment: pacs-clean pacs-conditioned

pacs-clean:
	$(PYTHON) scripts/build_pacs/build_clean_pacs.py --num $(NUM) --seed $(SEED)

pacs-conditioned:
	$(PYTHON) scripts/build_pacs/build_conditioned_pacs.py --num $(NUM) --seed $(SEED)

check:
	@$(PYTHON) -c "import json, collections; \
	c, d = [json.load(open(f'evaluation/ground-truth/{n}-pacs.json')) for n in ('clean', 'conditioned')]; \
	print(len(c['patients']), 'clean patients,', len(d['patients']), 'conditioned patients'); \
	print('IDs match:', set(c['patients']) <= set(d['patients'])); \
	[print(n, name) for name, n in collections.Counter(x['condition'] for x in d['conditions']).items()]"

clean:
	rm -rf environment/pacs/clean-pacs environment/pacs/conditioned-pacs
	rm -f evaluation/ground-truth/clean-pacs.json evaluation/ground-truth/conditioned-pacs.json