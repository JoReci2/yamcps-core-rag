"""Retrieval for yamcps: library, ``rag`` router connector and ``yamcps rag`` commands.

Source plugins build a lazy :class:`RagContext` for their index and publish it with
``rag_sources() -> Iterable[RagSource]``; the ``rag`` connector discovers them through
yamcps' ``configure_peers()`` hook and exposes the ``rag_*`` MCP tools.
"""

from yamcps_core_rag.connector import RagConnector
from yamcps_core_rag.context import RagConfig, RagContext
from yamcps_core_rag.contracts import RetrievalIndex
from yamcps_core_rag.embeddings import Embedder, LocalSentenceTransformer
from yamcps_core_rag.index import Index
from yamcps_core_rag.models import Document, Passage, SearchHit
from yamcps_core_rag.sources import RagSource, RagSourceProvider, collect_sources

__all__ = [
    "Document",
    "Embedder",
    "Index",
    "LocalSentenceTransformer",
    "Passage",
    "RagConfig",
    "RagConnector",
    "RagContext",
    "RagSource",
    "RagSourceProvider",
    "RetrievalIndex",
    "SearchHit",
    "collect_sources",
]
