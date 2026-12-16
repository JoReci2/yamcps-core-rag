# Consignes du dépôt yamcps-core-rag

Plugin yamcps qui fournit la recherche documentaire. Le moteur yamcps (≥ 0.6) ne contient aucun
code RAG ; ce dépôt n’utilise que ses points d’extension génériques : `configure_peers()`,
`doctor_checks()` et l’entry point `yamcps.cli`.

- `src/yamcps_core_rag` : bibliothèque (`models`, `contracts`, `index`, `embeddings`,
  `context`, `download`), contrat des sources (`sources.py`), connecteur `rag` (`connector.py`)
  et commandes `yamcps rag` (`cli.py`).
- `plugins/yamcps-demo-rag` : source de démonstration, sans réseau ni modèle.
- `tests` : tests unitaires et intégrations MCP (mémoire et stdio) via `yamcps.testing`.

## Règles

- Mêmes conventions que yamcps : Python ≥ 3.12, Ruff (ligne de 100), mypy strict, docstrings
  Google en anglais, guides en français, aide CLI en anglais.
- Pas d’appel réseau à l’import ni au démarrage ; aucun modèle chargé ni téléchargé au démarrage.
  `rag_sources()` ne fait aucune E/S.
- Outils MCP préfixés `rag_`. Ne jamais afficher de secret (le jeton `HF_TOKEN` n’est jamais écrit).
- Garder le format SQLite et les chemins par défaut (`YAMCPS_RAG_DIR`, `YAMCPS_MODELS_DIR`)
  compatibles avec les index créés par yamcps 0.5.

## Validation

```sh
python -m pip install "yamcps @ git+https://github.com/JoReci2/yamcps@main"  # tant que 0.6 n’est pas publié
python -m pip install --no-deps -e . -e plugins/yamcps-demo-rag
python -m pip install pydantic pytest pytest-asyncio ruff mypy coverage bandit radon build
ruff format --check . && ruff check .
mypy src plugins/*/src
radon cc src plugins/*/src -s -a
bandit -r src plugins/*/src
coverage run --source=yamcps_core_rag,yamcps_demo_rag -m pytest -q
coverage report --show-missing --fail-under=90
python -m unittest discover -s tests -p 'test_*.py'
python -m build && python -m build plugins/yamcps-demo-rag --outdir plugins/yamcps-demo-rag/dist
```

Ne jamais publier sur PyPI ni créer de release sans instruction explicite.
