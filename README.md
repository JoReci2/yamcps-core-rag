# yamcps-core-rag

Recherche documentaire (RAG) pour [yamcps](https://github.com/JoReci2/yamcps), sous forme de
plugin. Le connecteur `rag` découvre les sources publiées par les autres plugins et expose une
recherche commune aux clients MCP. Le paquet fournit aussi la bibliothèque d’indexation (SQLite,
recherche lexicale ou hybride) et la commande `yamcps rag models download`.

Requiert yamcps 0.6 ou plus récent, qui ne contient plus de RAG.

## Installation

```sh
python -m pip install yamcps-core-rag
# Recherche sémantique avec un modèle local (facultatif) :
python -m pip install 'yamcps-core-rag[embeddings]'
```

Installer ensuite au moins un plugin source, puis démarrer le serveur. Sans `--connector`, tous
les plugins installés sont chargés. Avec une sélection, inclure `rag` **et** les sources :

```sh
yamcps serve --connector rag --connector docs
```

`yamcps doctor` vérifie les sources chargées et leurs modèles locaux.

## Outils MCP

| Outil | Rôle |
| --- | --- |
| `rag_sources` | Liste les sources (`<connecteur>/<nom>`), leur corpus et leur description |
| `rag_search` | Recherche dans toutes les sources ou celles listées dans `sources`, avec `filters` et `limit` (1 à 20). Retourne les passages classés avec leur source, et les sources indisponibles avec la raison |
| `rag_get_passage` | Relit un passage cité (`source`, `passage_id`) |
| `rag_get_document` | Lit la révision complète d’un document cité |
| `rag_status` | Nombre de documents et de passages, dernière modification ou erreur par source |

L’ingestion reste un outil de chaque plugin source : le routeur ne lit jamais les sources
lui-même.

## Modèles locaux

```sh
yamcps rag models download sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
```

Le modèle est téléchargé à une révision figée dans `$YAMCPS_MODELS_DIR` (par défaut
`~/.local/share/yamcps/models/<organisation>--<modele>/<commit>`), ou dans `--destination`.
La commande affiche le chemin à renseigner dans la configuration du plugin source. Le serveur ne
télécharge jamais de modèle au démarrage. Pour une machine hors ligne, télécharger ailleurs puis
copier le dossier.

## Publier une source depuis un plugin

Un plugin source est un connecteur yamcps ordinaire qui déclare
`rag_sources() -> Iterable[RagSource]`. Il crée lui-même son `RagContext`, paresseux : aucun
fichier n’est ouvert et aucun modèle n’est chargé avant le premier accès à `context.index`.

```python
from collections.abc import Iterable

from yamcps_core_rag import Document, RagConfig, RagContext, RagSource


class DocsConnector:
    id = "docs"
    api_version = 1

    def __init__(self) -> None:
        self.rag = RagContext(self.id, RagConfig())

    def rag_sources(self) -> Iterable[RagSource]:
        return [
            RagSource(
                "handbook", corpus="handbook", context=self.rag, description="Manuel de l’équipe"
            )
        ]

    def register(self, server):
        @server.tool()
        def docs_ingest() -> dict[str, int]:
            """Synchronise le corpus complet."""
            return self.rag.index.sync("handbook", [Document(...)])
```

- Le connecteur `rag` appelle `rag_sources()` une fois, via le hook `configure_peers()` de
  yamcps, **après** la configuration du plugin source (secrets et paramètres déjà injectés).
  Le hook ne doit ni lire de fichier, ni charger de modèle, ni appeler le réseau.
- La source est exposée sous `<identifiant du connecteur>/<nom>` (`docs/handbook`). Un nom est
  en kebab-case et unique dans son connecteur.
- `RagConfig(model_path=...)` active la recherche hybride avec un modèle local ;
  `RagConfig(index_factory=...)` fournit un backend propre au plugin implémentant
  `RetrievalIndex`. La base par défaut est `$YAMCPS_RAG_DIR/<connecteur>.sqlite3`
  (`~/.local/share/yamcps/rag`).
- Dépendances du plugin : `yamcps-core-rag>=0.1,<0.2` et `yamcps>=0.6,<0.7`.

Le plugin [yamcps-demo-rag](plugins/yamcps-demo-rag) est un exemple complet, sans réseau ni
modèle.

## Migrer depuis le RAG intégré à yamcps 0.5

| yamcps 0.5 | yamcps 0.6 + yamcps-core-rag |
| --- | --- |
| `from yamcps.rag import …`, `from yamcps import RagConfig, RagContext` | `from yamcps_core_rag import …` |
| Hooks `rag_config()` + `configure_rag(context)` | `RagContext(self.id, config)` dans le plugin + `rag_sources()` |
| Outils de recherche propres au plugin | `rag_search` du connecteur `rag` (les outils existants peuvent rester) |
| `pip install 'yamcps[rag]'` | `pip install 'yamcps-core-rag[embeddings]'` |
| `yamcps models download` | `yamcps rag models download` |
| `create_test_server(..., rag_dir=)` | Variable d’environnement `YAMCPS_RAG_DIR` dans le test |

yamcps 0.6 refuse au chargement un connecteur qui déclare encore `rag_config` ou
`configure_rag`. Les index SQLite existants restent lisibles : le chemin par défaut et le format
sont inchangés.

## Développement

Voir [AGENTS.md](AGENTS.md) pour les commandes de validation.
