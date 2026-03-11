import argparse
import asyncio
import sys
from pathlib import Path

from src.db.engine import initialize_engine, shutdown_engine


async def run_ingestion(path: str, chunking_method: str) -> None:
    await initialize_engine()

    from src.db.engine import get_db_session
    from src.ingestion.pipeline import IngestionPipeline

    target = Path(path)

    async with get_db_session() as session:
        pipeline = IngestionPipeline(session)

        if target.is_file():
            result = await pipeline.ingest_file(target, chunking_method)
            print(f"\nIngestion Complete:")
            print(f"  Document: {result.filename}")
            print(f"  Status: {result.status}")
            print(f"  Chunks: {result.chunk_count}")
            print(f"  Tokens: {result.total_tokens}")
            print(f"  Embedding tokens: {result.embedding_tokens_used}")
            print(f"  Time: {result.processing_time_ms}ms")
            if result.error:
                print(f"  Error: {result.error}")

        elif target.is_dir():
            result = await pipeline.ingest_directory(target, chunking_method)
            print(f"\nBatch Ingestion Complete:")
            print(f"  Total documents: {result.total_documents}")
            print(f"  Successful: {result.successful}")
            print(f"  Failed: {result.failed}")
            print(f"  Total chunks: {result.total_chunks}")

            for r in result.results:
                status_icon = "✓" if r.status in ("completed", "duplicate") else "✗"
                print(f"  {status_icon} {r.filename}: {r.status} ({r.chunk_count} chunks)")

        else:
            print(f"Path not found: {path}")
            sys.exit(1)

    await shutdown_engine()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Context-Aware Agentic Orchestrator CLI"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    ingest_parser = subparsers.add_parser("ingest", help="Ingest documents into the vector store")
    ingest_parser.add_argument(
        "--path", "-p",
        required=True,
        help="Path to file or directory to ingest",
    )
    ingest_parser.add_argument(
        "--method", "-m",
        default="recursive",
        choices=["recursive", "semantic"],
        help="Chunking method to use",
    )

    args = parser.parse_args()

    if args.command == "ingest":
        asyncio.run(run_ingestion(args.path, args.method))


if __name__ == "__main__":
    main()
