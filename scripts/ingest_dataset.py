import argparse
import asyncio
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.config import Settings
from backend.db import close_database, configure_database, get_sessionmaker, init_db
from backend.ingestion.service import ingest_dataset


async def run(dataset_root: Path, database_url: str) -> None:
    configure_database(Settings(database_url=database_url))
    try:
        await init_db()
        sessionmaker = get_sessionmaker()
        async with sessionmaker() as session:
            report = await ingest_dataset(session, dataset_root)
        print(report.model_dump_json(indent=2))
    finally:
        await close_database()


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest the synthetic enterprise dataset.")
    parser.add_argument("--dataset-root", default="datasets")
    parser.add_argument("--database-url", default="sqlite+aiosqlite:///./enterprise_rag.db")
    args = parser.parse_args()
    asyncio.run(run(Path(args.dataset_root), args.database_url))


if __name__ == "__main__":
    main()
