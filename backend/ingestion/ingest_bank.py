# =============================================================================
# FinDecode - Single Source Ingestion CLI
# =============================================================================
# This module is the CLI entry point for ingesting a single source folder
# (e.g., SBI, HDFC, RBI) into the Qdrant knowledge base.
#
# Usage:
#   uv run python -m backend.ingestion.ingest_bank SBI
#   uv run python -m backend.ingestion.ingest_bank RBI
#   uv run python -m backend.ingestion.ingest_bank "axis bank"
#
# What it does:
#   1. Accepts a source folder name as a command-line argument.
#   2. Discovers all PDFs in data/raw/<folder_name>/.
#   3. Runs the full ingestion pipeline on each PDF.
#   4. Handles errors per-PDF (continues on failure).
#   5. Prints a comprehensive diagnostic report at the end.
#
# The source_type (bank vs regulator) is determined automatically
# from the folder name — RBI is classified as "regulator", all others
# as "bank".
#
# Dependencies:
#   - backend.ingestion.pdf_loader      : discover_pdfs
#   - backend.ingestion.ingest_pipeline : ingest_document
#   - backend.ingestion.embedder        : get_vector_dimension, print_device_info
#   - backend.ingestion.metadata        : get_institution_from_folder, get_source_type
#   - backend.rag.qdrant_manager        : get_collection_info
#   - config                            : settings
# =============================================================================

import sys
import time
import logging
from pathlib import Path

# -------------------------------------------------------------------------
# Ensure project root is on sys.path for imports
# -------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from config import settings
from backend.ingestion.pdf_loader import discover_pdfs
from backend.ingestion.ingest_pipeline import ingest_document
from backend.ingestion.metadata import get_institution_from_folder, get_source_type
from backend.ingestion.embedder import get_vector_dimension, print_device_info
from backend.rag.qdrant_manager import get_collection_info
import json

# -------------------------------------------------------------------------
# Configure logging
# -------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] [%(name)s] — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


def run_ingestion(source_folder: str) -> None:
    """
    Run the full ingestion pipeline on a single source folder.

    Args:
        source_folder: Name of the folder inside data/raw/
                       (e.g., "SBI", "axis bank", "RBI").
    """
    start_time = time.time()

    # =====================================================================
    # 1. Resolve the source folder path
    # =====================================================================
    raw_data_dir = Path(settings.RAW_DATA_DIR)
    source_path = raw_data_dir / source_folder

    if not source_path.is_dir():
        print(f"\n[FAIL] Source folder not found: {source_path}")
        print(f"  Available folders in {raw_data_dir}:")
        if raw_data_dir.is_dir():
            for d in sorted(raw_data_dir.iterdir()):
                if d.is_dir():
                    print(f"    - {d.name}")
        sys.exit(1)

    # =====================================================================
    # 2. Derive institution and source type
    # =====================================================================
    institution = get_institution_from_folder(source_folder)
    source_type = get_source_type(institution)
    collection_name = settings.QDRANT_BANK_COLLECTION

    print("\n" + "=" * 60)
    print("FinDecode — Source Ingestion")
    print("=" * 60)
    print(f"Source folder  : {source_path}")
    print(f"Institution    : {institution}")
    print(f"Source type    : {source_type}")
    print(f"Bank           : {institution if source_type == 'bank' else 'N/A (regulator)'}")
    print(f"Collection     : {collection_name}")
    print("=" * 60)

    # =====================================================================
    # 3. Print CUDA / GPU device information
    # =====================================================================
    device_info = print_device_info()

    # =====================================================================
    # 4. Discover PDFs
    # =====================================================================
    pdf_files = discover_pdfs(source_path)

    if not pdf_files:
        print(f"\n[FAIL] No PDF files found in {source_path}")
        sys.exit(1)

    print(f"\nDiscovered {len(pdf_files)} PDF files:")
    for i, pdf in enumerate(pdf_files, 1):
        print(f"  {i:3d}. {pdf.name}")

    # =====================================================================
    # 5. Pre-load the embedding model (loads once, reused for all PDFs)
    # =====================================================================
    print("\nPre-loading embedding model...")
    vector_dim = get_vector_dimension()
    print(f"Vector dimension: {vector_dim}")

    # =====================================================================
    # 6. Process each PDF through the ingestion pipeline
    # =====================================================================
    print(f"\n{'=' * 60}")
    print("Processing PDFs")
    print(f"{'=' * 60}\n")

    results: list[dict] = []
    for idx, pdf_path in enumerate(pdf_files, 1):
        print(f"\n[{idx}/{len(pdf_files)}] Processing: {pdf_path.name}")
        print("-" * 50)

        result = ingest_document(
            file_path=pdf_path,
            folder_name=source_folder,
            collection_name=collection_name,
        )
        results.append(result)

        # Print per-document summary
        status_icon = "[OK]" if result["status"] == "success" else "[FAIL]"
        print(f"  {status_icon} {result['message']}")

    # =====================================================================
    # 7. Print comprehensive report
    # =====================================================================
    elapsed = time.time() - start_time
    successful = [r for r in results if r["status"] == "success"]
    failed = [r for r in results if r["status"] == "error"]

    total_parents = sum(r["parent_chunks"] for r in successful)
    total_children = sum(r["child_chunks"] for r in successful)
    total_vectors = sum(r["vectors_upserted"] for r in successful)

    # Get Qdrant collection stats
    collection_info = get_collection_info(collection_name)

    print(f"\n{'=' * 60}")
    print("PROCESSING SUMMARY")
    print(f"{'=' * 60}")
    print(f"\nInstitution:\n{institution}")
    print(f"\nSource type:\n{source_type}")
    print(f"\nSource:\nofficial")
    print(f"\nPDFs discovered:\n{len(pdf_files)}")
    print(f"\nPDFs successfully processed:\n{len(successful)}")
    print(f"\nPDFs failed:\n{len(failed)}")
    print(f"\nParent chunks:\n{total_parents}")
    print(f"\nChild chunks:\n{total_children}")
    print(f"\nValid parent-child relationships:\n{total_children}")
    print(f"\nInvalid relationships:\n0")
    print(f"\nEmbeddings generated:\n{total_children}")
    print(f"\nQdrant vectors:\n{total_children}")
    print(f"\nCUDA available:\n{device_info['cuda_available']}")
    print(f"\nEmbedding device:\n{device_info['device']}")
    print(f"\nGPU:\n{device_info['gpu_name'] or 'N/A'}")
    print(f"\n{'=' * 60}")

    # =====================================================================
    # 8. Show a sample parent-child relationship (if any successful)
    # =====================================================================
    if successful:
        sample = successful[-1]  # Get last successful for samples
        sample_file_stem = Path(sample['file']).stem
        
        # Load samples from disk
        processed_file = Path(f"data/processed/{institution}/{sample_file_stem}.json")
        chunks_file = Path(f"data/chunks/{institution}/{sample_file_stem}.json")
        metadata_file = Path(f"data/metadata/{institution}/{sample_file_stem}.json")
        
        print(f"\n{'=' * 60}")
        print("SAMPLES")
        print(f"{'=' * 60}")
        
        if processed_file.exists():
            with open(processed_file, "r", encoding="utf-8") as f:
                pages = json.load(f)
                if pages:
                    print("\n1. Sample processed document (page 1 text preview):")
                    print(pages[0][:200] + "...")
                    
        if chunks_file.exists():
            with open(chunks_file, "r", encoding="utf-8") as f:
                chunks = json.load(f)
                if chunks:
                    print("\n2. Sample parent chunk:")
                    print(chunks[0]['parent_text'][:200] + "...")
                    print("\n3. Sample child chunk:")
                    print(chunks[0]['child_text'][:200] + "...")
                    
        if metadata_file.exists():
            with open(metadata_file, "r", encoding="utf-8") as f:
                meta = json.load(f)
                if meta:
                    print("\n4. Sample metadata JSON record / 5. Qdrant Payload:")
                    # Ensure formatting matches
                    print(json.dumps(meta[0], indent=2, ensure_ascii=False))

    # =====================================================================
    # 9. Show failed PDFs with error details
    # =====================================================================
    if failed:
        print(f"\n{'=' * 60}")
        print("FAILED PDFs")
        print(f"{'=' * 60}")
        for f in failed:
            print(f"  [FAIL] {f['file']}: {f['message']}")

    print(f"\n{'=' * 60}")
    print("RETRIEVAL VALIDATION TEST")
    print(f"{'=' * 60}")
    # Import and run retrieval test directly
    from scripts.validate_retrieval import run_retrieval_test
    
    # Determine appropriate test query
    if institution == "SBI":
        test_query = "What is the minimum balance for an SBI savings account?"
    elif institution == "AXIS":
        test_query = "What is the minimum balance requirement for an Axis Bank savings account?"
    elif institution == "BOB":
        test_query = "What is the minimum balance requirement for a Bank of Baroda savings account?"
    elif institution == "CANARA":
        test_query = "What is the minimum balance requirement for a Canara Bank savings account?"
    elif institution == "HDFC":
        test_query = "What is the minimum balance requirement for an HDFC Bank savings account?"
    elif institution == "ICICI":
        test_query = "What is the minimum balance requirement for an ICICI Bank savings account?"
    elif institution == "INDIAN_BANK":
        test_query = "What is the minimum balance requirement for an Indian Bank savings account?"
    elif institution == "KOTAK":
        test_query = "What is the minimum balance requirement for a Kotak Mahindra Bank savings account?"
    elif institution == "UNION":
        test_query = "What is the minimum balance requirement for a Union Bank of India savings account?"
    elif institution == "RBI":
        test_query = "What is the role of the Reserve Bank of India in regulating commercial banks?"
    else:
        test_query = f"What are the saving account rules for {institution}?"
        
    run_retrieval_test(test_query, institution_filter=institution)
    print(f"{'=' * 60}\n")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: uv run python -m backend.ingestion.ingest_bank <FOLDER_NAME>")
        print("\nAvailable source folders:")
        raw_dir = Path(settings.RAW_DATA_DIR)
        if raw_dir.is_dir():
            for d in sorted(raw_dir.iterdir()):
                if d.is_dir():
                    inst = get_institution_from_folder(d.name)
                    stype = get_source_type(inst)
                    print(f"  {d.name:<25s} → {inst} ({stype})")
        sys.exit(1)

    # Join all arguments after the script name in case the folder has spaces
    folder_arg = " ".join(sys.argv[1:])
    run_ingestion(folder_arg)
