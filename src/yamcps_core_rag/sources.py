"""Contract between the ``rag`` router and the connectors that publish retrieval sources."""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from yamcps_core_rag.context import RagContext

_NAME = re.compile(r"[a-z][a-z0-9-]*")


@dataclass(frozen=True)
class RagSource:
    """One searchable corpus published by a connector.

    Attributes:
        name: Kebab-case name, unique within the publishing connector. The router
            exposes the source as ``<connector-id>/<name>``.
        corpus: Corpus searched inside the context's index.
        context: Lazy index context owned by the publishing connector; building it does
            not open the database nor load a model.
        description: One line telling clients what the source contains.

    Example:
        ```python
        rag = RagContext("docs", RagConfig())
        RagSource("handbook", corpus="handbook", context=rag, description="Team handbook")
        ```
    """

    name: str
    corpus: str
    context: RagContext
    description: str = ""

    def __post_init__(self) -> None:
        """Validate the declaration without touching storage."""
        if not isinstance(self.name, str) or not _NAME.fullmatch(self.name):
            raise ValueError("RagSource name must be a lowercase kebab-case identifier")
        if not isinstance(self.corpus, str) or not self.corpus.strip():
            raise ValueError("RagSource corpus is required")
        if not isinstance(self.context, RagContext):
            raise TypeError("RagSource context must be a RagContext")


class RagSourceProvider(Protocol):
    """Optional hook of a yamcps connector publishing sources to the ``rag`` router."""

    id: str

    def rag_sources(self) -> Iterable[RagSource]:
        """Return the connector's sources; called once after its configuration.

        Returns:
            Source declarations; never read files, load models or use the network here.
        """
        ...


def collect_sources(peers: Mapping[str, Any]) -> dict[str, RagSource]:
    """Collect the sources of the connectors exposing ``rag_sources()``.

    Args:
        peers: Other loaded connectors, as passed to ``configure_peers()``.

    Returns:
        Sources keyed by ``<connector-id>/<name>``, in connector load order.

    Raises:
        ValueError: A hook fails, returns something other than ``RagSource`` or
            repeats a name.
    """
    sources: dict[str, RagSource] = {}
    for connector_id, peer in peers.items():
        hook = getattr(peer, "rag_sources", None)
        if hook is None:
            continue
        try:
            declared = list(hook())
        except Exception as exc:
            raise ValueError(f"Connector {connector_id!r} rag_sources() failed: {exc}") from exc
        for source in declared:
            if not isinstance(source, RagSource):
                raise ValueError(f"Connector {connector_id!r} rag_sources() must return RagSource")
            key = f"{connector_id}/{source.name}"
            if key in sources:
                raise ValueError(f"Duplicate RAG source {key!r}")
            sources[key] = source
    return sources
