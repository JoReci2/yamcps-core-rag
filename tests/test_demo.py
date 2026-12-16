"""The demo source searched through the rag connector, with the real MCP client."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from mcp import Client, StdioServerParameters
from yamcps.testing import assert_plugin_contract, connect, create_test_server

SOURCE = "demo-rag/examples"


class DemoTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name) / "rag"
        environment = patch.dict(os.environ, {"YAMCPS_RAG_DIR": str(self.root)})
        environment.start()
        self.addCleanup(environment.stop)

    async def test_contracts(self) -> None:
        await assert_plugin_contract("rag")
        await assert_plugin_contract("demo-rag")
        self.assertFalse(self.root.exists())

    async def test_routed_search_in_memory(self) -> None:
        server = create_test_server(["rag", "demo-rag"])
        self.assertFalse(self.root.exists())
        async with connect(server) as client:
            sources = await client.call_tool("rag_sources")
            self.assertEqual(sources["result"][0]["source"], SOURCE)
            status = await client.call_tool("rag_status")
            self.assertIn("synchronize", status["result"][0]["error"])
            empty = await client.call_tool("rag_search", {"query": "horaires"})
            self.assertEqual(empty["hits"], [])
            self.assertIn(SOURCE, empty["unavailable"])
            await client.call_tool("demo_rag_ingest")
            found = await client.call_tool(
                "rag_search", {"query": "horaires", "sources": [SOURCE], "limit": 1}
            )
            [hit] = found["hits"]
            self.assertEqual(hit["source"], SOURCE)
            self.assertEqual(hit["document_id"], "horaires-bibliotheque")
            passage = await client.call_tool(
                "rag_get_passage", {"source": SOURCE, "passage_id": hit["passage_id"]}
            )
            self.assertEqual(passage["text"], hit["text"])
            document = await client.call_tool(
                "rag_get_document",
                {"source": SOURCE, "document_id": hit["document_id"], "revision": "1"},
            )
            self.assertIn("mardi", document["text"])
            self.assertIn("mardi", await client.read_text(hit["source_uri"]))
            status = await client.call_tool("rag_status", {"source": SOURCE})
            self.assertEqual(status["result"][0]["documents"], 2)
        self.assertTrue((self.root / "demo-rag.sqlite3").is_file())

    async def test_stdio(self) -> None:
        parameters = StdioServerParameters(
            command=sys.executable,
            args=["-m", "yamcps", "serve", "--connector", "rag", "--connector", "demo-rag"],
            env={**os.environ, "YAMCPS_RAG_DIR": str(self.root)},
        )
        async with Client(parameters) as client:
            await client.call_tool("demo_rag_ingest", {})
            result: Any = await client.call_tool("rag_search", {"query": "emprunter"})
        self.assertIn("emprunt-livres", str(result))


if __name__ == "__main__":
    unittest.main()
