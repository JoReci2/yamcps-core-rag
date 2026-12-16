"""Routing, source contract and diagnostics of the rag connector."""

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from yamcps import Status
from yamcps.testing import collect_doctor_checks

from yamcps_core_rag import (
    Document,
    RagConfig,
    RagConnector,
    RagContext,
    RagSource,
    collect_sources,
)


class Peer:
    def __init__(self, identifier: str, *sources: RagSource) -> None:
        self.id = identifier
        self._sources = list(sources)

    def register(self, server: object) -> None:
        pass

    def rag_sources(self) -> list[RagSource]:
        return self._sources


class RouterTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def context(self, name: str, config: RagConfig | None = None) -> RagContext:
        return RagContext(name, config or RagConfig(), root=self.root)

    def source(self, peer: str, corpus: str, text: str) -> RagSource:
        context = self.context(peer)
        document = Document(corpus=corpus, document_id=corpus, revision="1", text=text)
        context.index.sync(corpus, [document])
        return RagSource(corpus, corpus=corpus, context=context, description=f"{corpus} docs")

    def router(self, **peers: Any) -> RagConnector:
        connector = RagConnector()
        connector.configure_peers(peers)
        return connector

    def test_search_merges_sources_by_score(self) -> None:
        router = self.router(
            alpha=Peer("alpha", self.source("alpha", "guide", "library opening hours")),
            beta=Peer("beta", self.source("beta", "faq", "opening")),
            plain=object(),
        )
        self.assertEqual(list(router.sources), ["alpha/guide", "beta/faq"])
        result = router.search("library opening")
        self.assertEqual([hit["source"] for hit in result["hits"]], ["alpha/guide", "beta/faq"])
        self.assertEqual(
            router.search("opening", ["beta/faq"], limit=1)["hits"][0]["source"], "beta/faq"
        )
        self.assertEqual(result["unavailable"], {})

    def test_unknown_source_and_limits(self) -> None:
        router = self.router()
        with self.assertRaisesRegex(ValueError, "available: none"):
            router.search("query", ["missing/source"])
        with self.assertRaisesRegex(ValueError, "between 1 and 20"):
            router.search("query", limit=21)
        with self.assertRaisesRegex(ValueError, "Unknown RAG source"):
            router.status("missing/source")

    def test_status_reports_missing_index(self) -> None:
        source = RagSource("docs", corpus="docs", context=self.context("empty"))
        [entry] = self.router(empty=Peer("empty", source)).status()
        self.assertEqual((entry["source"], entry["corpus"]), ("empty/docs", "docs"))
        self.assertIn("synchronize", entry["error"])

    def test_invalid_declarations(self) -> None:
        context = self.context("docs")
        for kwargs, error in (
            ({"name": "Bad Name", "corpus": "c", "context": context}, ValueError),
            ({"name": "ok", "corpus": " ", "context": context}, ValueError),
            ({"name": "ok", "corpus": "c", "context": object()}, TypeError),
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(error):
                RagSource(**kwargs)

        class Broken(Peer):
            def rag_sources(self) -> list[RagSource]:
                raise RuntimeError("boom")

        source = RagSource("docs", corpus="docs", context=context)
        for peer, message in (
            (Broken("broken"), "rag_sources\\(\\) failed: boom"),
            (Peer("wrong", "not a source"), "must return RagSource"),  # type: ignore[arg-type]
            (Peer("twice", source, source), "Duplicate RAG source 'twice/docs'"),
        ):
            with self.subTest(peer=peer.id), self.assertRaisesRegex(ValueError, message):
                collect_sources({peer.id: peer})


class DoctorTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.model = Path(directory.name) / "model"

    def checks(self, config: RagConfig, installed: bool = True) -> list[Any]:
        source = RagSource("docs", corpus="docs", context=RagContext("docs", config))
        with patch("importlib.util.find_spec", return_value=object() if installed else None):
            return collect_doctor_checks(RagConnector(), Peer("docs", source))

    def test_no_source_is_a_warning(self) -> None:
        [check] = collect_doctor_checks(RagConnector())
        self.assertEqual((check.status, check.subject), (Status.WARNING, "rag/sources"))

    def test_backends_without_models(self) -> None:
        [factory] = self.checks(RagConfig(index_factory=lambda path: None))  # type: ignore[arg-type,return-value]
        self.assertEqual((factory.status, factory.subject), (Status.OK, "rag/source docs/docs"))
        self.assertIn("lexical", self.checks(RagConfig())[0].detail)

    def test_model_states(self) -> None:
        config = RagConfig(model_path=self.model)
        self.assertIn("embeddings]", self.checks(config, installed=False)[0].fix)
        self.assertIn("not found", self.checks(config)[0].detail)
        self.model.mkdir()
        self.assertIn("modules.json missing", self.checks(config)[0].detail)
        (self.model / "modules.json").write_text("{}", encoding="utf-8")
        self.assertIn("not a Sentence", self.checks(config)[0].detail)
        modules = [{"path": "", "type": "sentence_transformers.models.Transformer"}]
        (self.model / "modules.json").write_text(json.dumps(modules), encoding="utf-8")
        missing = self.checks(config)[0]
        self.assertEqual(missing.status, Status.ERROR)
        self.assertIn("yamcps rag models download", missing.fix)
        (self.model / "model.safetensors").write_bytes(b"0")
        self.assertEqual(self.checks(config)[0].status, Status.OK)


if __name__ == "__main__":
    unittest.main()
