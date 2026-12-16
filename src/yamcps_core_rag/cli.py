"""``yamcps rag`` commands, published through the ``yamcps.cli`` entry point group."""

import argparse
from pathlib import Path

from yamcps import CommandError

from yamcps_core_rag.download import ModelDownloadError, download_model

MODELS_PATH = "~/.local/share/yamcps/models"


def _download(args: argparse.Namespace) -> None:
    try:
        path = download_model(args.repo_id, revision=args.revision, destination=args.destination)
    except ModelDownloadError as exc:
        raise CommandError(str(exc)) from None
    print(path)


def _run(args: argparse.Namespace) -> None:
    if (args.rag_command, args.models_command) == ("models", "download"):
        _download(args)


def register(parser: argparse.ArgumentParser) -> None:
    """Add the ``yamcps rag`` subcommands.

    Args:
        parser: Subparser created by yamcps for the ``rag`` command.
    """
    parser.description = "Manage the local models used by the rag connector."
    actions = parser.add_subparsers(dest="rag_command", required=True, metavar="ACTION")
    models = actions.add_parser(
        "models",
        help="Manage local models for semantic search",
        description="Manage local Sentence Transformers models for semantic search.",
    )
    model_actions = models.add_subparsers(dest="models_command", required=True, metavar="ACTION")
    download = model_actions.add_parser(
        "download",
        help="Download a model for local semantic search",
        description=(
            "Download a pinned Hugging Face Sentence Transformers snapshot and print its "
            "local directory. Requires the 'embeddings' extra of yamcps-core-rag."
        ),
        epilog="example: yamcps rag models download sentence-transformers/all-MiniLM-L6-v2",
    )
    download.add_argument(
        "repo_id", metavar="REPO_ID", help="Download this model, such as organization/model"
    )
    download.add_argument(
        "--revision", default="main", metavar="REVISION", help="Download this branch, tag or commit"
    )
    download.add_argument(
        "--destination",
        type=Path,
        metavar="PATH",
        help=(
            "Save the model in this new directory "
            f"(default: $YAMCPS_MODELS_DIR or {MODELS_PATH}, then REPO/COMMIT)"
        ),
    )
    parser.set_defaults(handler=_run)
