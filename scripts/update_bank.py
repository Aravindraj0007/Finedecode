# =============================================================================
# FinDecode - Update Bank Documents Script
# =============================================================================
# Ingests (or re-ingests) the PDFs of one institution folder under
# RAW_DATA_DIR into the bank knowledge collection, without rebuilding the
# whole collection.
#
# Usage:
#   python scripts/update_bank.py --bank sbi
#   python scripts/update_bank.py --bank "axis bank"
#
# --bank is the folder name inside RAW_DATA_DIR (e.g. data/raw/sbi).
# =============================================================================

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

# Add the project root to sys.path so backend modules can be imported.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import settings  # noqa: E402
from scripts import ingest_all  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    """Parse --bank and ingest that folder. Returns an exit code."""
    parser = argparse.ArgumentParser(description="Ingest one bank folder from RAW_DATA_DIR into Qdrant.")
    parser.add_argument("--bank", required=True, help="Folder name under RAW_DATA_DIR, e.g. sbi or 'axis bank'.")
    args = parser.parse_args(argv)

    if not (Path(settings.RAW_DATA_DIR) / args.bank).is_dir():
        parser.error(f"folder not found: {Path(settings.RAW_DATA_DIR) / args.bank}")
    return ingest_all.main([args.bank])


if __name__ == "__main__":
    sys.exit(main())
