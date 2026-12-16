"""Example retrieval source: ingests two documents, searched through the rag connector."""

import asyncio
from collections.abc import Iterable
from pathlib import Path

from mcp.server import MCPServer

from yamcps_core_rag import Document, Index, RagConfig, RagContext, RagSource, RetrievalIndex


def create_index(path: Path) -> RetrievalIndex:
    """Build a local lexical backend without downloading or loading a model.

    Args:
        path: Database path resolved by the host for this connector.

    Returns:
        Backend implementing the public retrieval contract.
    """
    return Index(path, source_namespace="demo-rag")


class DemoRagConnector:
    """Publish a lexical source; ingestion stays an explicit tool of this plugin."""

    id = "demo-rag"
    api_version = 1

    def __init__(self) -> None:
        """Create the lazy index context without touching storage."""
        self._rag = RagContext(self.id, RagConfig(index_factory=create_index))

    def rag_sources(self) -> Iterable[RagSource]:
        """Publish the examples corpus to the rag connector.

        Returns:
            One source, searched with rag_search after demo_rag_ingest.
        """
        return [
            RagSource(
                "examples",
                corpus="examples",
                context=self._rag,
                description="Two fictional documents about a neighbourhood library",
            )
        ]

    def _index(self) -> RetrievalIndex:
        return self._rag.index

    def _ingest(self) -> dict[str, int]:
        return self._index().sync(
            "examples",
            [
                Document(
                    corpus="examples",
                    document_id="horaires-bibliotheque",
                    revision="1",
                    text=(
                        "Horaires : la bibliothèque du quartier ouvre du mardi au samedi, de 10 h à 18 h. "
                        "Elle est fermée le dimanche et le lundi."
                    ),
                    source_namespace="demo-rag",
                    metadata={"type": "information", "theme": "horaires"},
                ),
                Document(
                    corpus="examples",
                    document_id="emprunt-livres",
                    revision="1",
                    text=(
                        "Une carte de bibliothèque permet d’emprunter cinq livres pendant "
                        "trois semaines. Le prêt peut être renouvelé une fois si aucun autre "
                        "lecteur n’a réservé le livre."
                    ),
                    source_namespace="demo-rag",
                    metadata={"type": "guide", "theme": "emprunts"},
                ),
            ],
        )

    def register(self, server: MCPServer) -> None:
        """Register explicit ingestion and the source resource; search is rag_search.

        Args:
            server: MCP server receiving the demo handlers.
        """

        @server.tool()
        async def demo_rag_ingest() -> dict[str, int]:
            """Replace the examples corpus with two bundled fictional documents.

            Returns:
                Updated, unchanged and deleted document counts.
            """
            return await asyncio.to_thread(self._ingest)

        @server.resource("demo-rag://source/{corpus}/{document_id}/{revision}")
        async def source(corpus: str, document_id: str, revision: str) -> str:
            """Read the exact indexed revision referenced by a search result.

            Args:
                corpus: Corpus containing the source.
                document_id: Exact source identifier.
                revision: Exact indexed revision.

            Returns:
                Complete extracted source text.

            Raises:
                ValueError: The requested revision is unavailable.
            """
            return await asyncio.to_thread(
                lambda: self._index().get_document(corpus, document_id, revision).text
            )
