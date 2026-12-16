"""The ``rag`` connector: routes MCP retrieval requests to the sources of other plugins."""

import asyncio
import importlib.util
import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from mcp.server import MCPServer
from yamcps import Check, Status

from yamcps_core_rag.models import SearchHit
from yamcps_core_rag.sources import RagSource, collect_sources

MAX_RESULTS = 20


def model_problem(path: Path) -> str | None:
    """Describe what makes a local Sentence Transformers model unusable.

    Args:
        path: Model directory.

    Returns:
        The problem, or None when the directory looks like a usable model.
    """
    if not path.is_dir():
        return "not found"
    try:
        modules = json.loads((path / "modules.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "modules.json missing or invalid"
    if not isinstance(modules, list) or not modules:
        return "modules.json is not a Sentence Transformers pipeline"
    weights = (*path.rglob("*.safetensors"), *path.rglob("*.bin"))
    return None if weights else "model weights missing"


class RagConnector:
    """Expose one search over every source published by the loaded connectors."""

    id = "rag"
    api_version = 1

    def __init__(self) -> None:
        """Create the router without reading storage; sources arrive with the peers."""
        self._sources: dict[str, RagSource] = {}

    @property
    def sources(self) -> Mapping[str, RagSource]:
        """Sources keyed by ``<connector-id>/<name>``."""
        return self._sources

    def configure_peers(self, peers: Mapping[str, Any]) -> None:
        """Collect the sources declared by the other loaded connectors.

        Args:
            peers: Other loaded connectors, keyed by identifier.

        Raises:
            ValueError: A peer declares invalid or duplicate sources.
        """
        self._sources = collect_sources(peers)

    def _source(self, name: str) -> RagSource:
        try:
            return self._sources[name]
        except KeyError:
            known = ", ".join(self._sources) or "none; install and select a source plugin"
            raise ValueError(f"Unknown RAG source {name!r}; available: {known}") from None

    def search(
        self,
        query: str,
        sources: Iterable[str] | None = None,
        *,
        filters: dict[str, str] | None = None,
        limit: int = 5,
    ) -> dict[str, Any]:
        """Search the selected sources and merge their passages by score.

        Args:
            query: Nonempty query, at most 4000 characters.
            sources: Source names; None searches every source.
            filters: Exact metadata equalities combined with AND.
            limit: Maximum results, between 1 and 20.

        Returns:
            ``hits`` (each with its ``source``) and ``unavailable`` sources with the reason.

        Raises:
            ValueError: A source is unknown or the limit is out of range.
        """
        if not 1 <= limit <= MAX_RESULTS:
            raise ValueError(f"limit must be between 1 and {MAX_RESULTS}")
        names = list(self._sources) if sources is None else list(sources)
        ranked: list[tuple[str, SearchHit]] = []
        unavailable: dict[str, str] = {}
        for name in names:
            source = self._source(name)
            try:
                hits = source.context.index.search(
                    query, source.corpus, filters=filters, limit=limit
                )
            except ValueError as exc:
                unavailable[name] = str(exc)
                continue
            ranked.extend((name, hit) for hit in hits)
        ranked.sort(key=lambda item: item[1].score, reverse=True)
        return {
            "hits": [{"source": name, **hit.model_dump()} for name, hit in ranked[:limit]],
            "unavailable": unavailable,
        }

    def status(self, source: str | None = None) -> list[dict[str, Any]]:
        """Report counts per source; an index never synchronized is reported, not raised.

        Args:
            source: One source name, or None for every source.

        Returns:
            One entry per source with its description and index status.
        """
        if source is not None:
            self._source(source)
        names = list(self._sources) if source is None else [source]
        result = []
        for name in names:
            item = self._sources[name]
            entry: dict[str, Any] = {"source": name, "description": item.description}
            try:
                entry.update(item.context.index.status(item.corpus))
            except ValueError as exc:
                entry.update(corpus=item.corpus, error=str(exc))
            result.append(entry)
        return result

    def doctor_checks(self) -> Iterable[Check]:
        """Check the local models declared by the sources, without loading them.

        Returns:
            One check per source, or a warning when no source is loaded.
        """
        if not self._sources:
            yield Check(
                Status.WARNING,
                "sources",
                "no connector publishes rag_sources()",
                "Install a source plugin, or select it with --connector",
            )
            return
        installed = importlib.util.find_spec("sentence_transformers") is not None
        for name, source in self._sources.items():
            yield self._model_check(name, source, installed)

    @staticmethod
    def _model_check(name: str, source: RagSource, installed: bool) -> Check:
        config = source.context.config
        subject = f"source {name}"
        if config.index_factory is not None:
            return Check(Status.OK, subject, "plugin-owned backend; its models are not checked")
        if config.model_path is None:
            return Check(Status.OK, subject, "lexical search, no model required")
        path = config.model_path.expanduser().absolute()
        if not installed:
            return Check(
                Status.ERROR,
                subject,
                "sentence-transformers not installed",
                "pip install 'yamcps-core-rag[embeddings]'",
            )
        if problem := model_problem(path):
            fix = f"yamcps rag models download <organization/model> --destination {path}"
            return Check(Status.ERROR, subject, f"model {path}: {problem}", fix)
        return Check(Status.OK, subject, f"model ready: {path}")

    def register(self, server: MCPServer) -> None:
        """Register the routed retrieval tools.

        Args:
            server: MCP server receiving the ``rag_`` tools.
        """

        @server.tool()
        async def rag_sources() -> list[dict[str, str]]:
            """List the searchable sources published by the loaded plugins.

            Returns:
                Source names, corpora and descriptions.
            """
            return [
                {"source": name, "corpus": source.corpus, "description": source.description}
                for name, source in self._sources.items()
            ]

        @server.tool()
        async def rag_search(
            query: str,
            sources: list[str] | None = None,
            filters: dict[str, str] | None = None,
            limit: int = 5,
        ) -> dict[str, Any]:
            """Search documents across sources and return cited passages.

            Args:
                query: Text or identifier to search for.
                sources: Source names from rag_sources; omit to search all of them.
                filters: Exact metadata values that every passage must match.
                limit: Maximum number of passages, between 1 and 20.

            Returns:
                Ranked passages with their source, citation and offsets, plus the
                sources that could not be searched.
            """
            return await asyncio.to_thread(
                self.search, query, sources, filters=filters, limit=limit
            )

        @server.tool()
        async def rag_get_passage(source: str, passage_id: str) -> dict[str, Any]:
            """Read a passage cited by rag_search.

            Args:
                source: Source name returned with the passage.
                passage_id: Passage identifier returned by rag_search.

            Returns:
                The passage with its source reference and offsets.
            """
            index = self._source(source).context.index
            passage = await asyncio.to_thread(index.get_passage, passage_id)
            return passage.model_dump()

        @server.tool()
        async def rag_get_document(source: str, document_id: str, revision: str) -> dict[str, Any]:
            """Read the complete indexed revision of a cited document.

            Args:
                source: Source name returned with the passage.
                document_id: Document identifier of the passage.
                revision: Exact revision of the passage.

            Returns:
                The document with its extracted text and metadata.
            """
            item = self._source(source)
            document = await asyncio.to_thread(
                item.context.index.get_document, item.corpus, document_id, revision
            )
            return document.model_dump()

        @server.tool()
        async def rag_status(source: str | None = None) -> list[dict[str, Any]]:
            """Report document and passage counts of each source.

            Args:
                source: One source name; omit for every source.

            Returns:
                Counts, last change and errors such as an index never synchronized.
            """
            return await asyncio.to_thread(self.status, source)
