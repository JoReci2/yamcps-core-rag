# yamcps-demo-rag

Source RAG de démonstration pour le connecteur `rag` de `yamcps-core-rag`, sans réseau ni modèle.

```sh
python -m pip install -e . -e plugins/yamcps-demo-rag
yamcps serve --connector rag --connector demo-rag
```

1. Appeler `demo_rag_ingest` pour indexer deux documents fictifs sur une bibliothèque.
2. Appeler `rag_sources` : la source `demo-rag/examples` apparaît.
3. Appeler `rag_search` avec `{"query": "horaires"}`.
4. Lire l’URI `demo-rag://source/examples/horaires-bibliotheque/1` retournée, ou appeler
   `rag_get_document`.

La base est créée au premier appel d’ingestion dans
`~/.local/share/yamcps/rag/demo-rag.sqlite3`, ou sous `YAMCPS_RAG_DIR` si défini.
