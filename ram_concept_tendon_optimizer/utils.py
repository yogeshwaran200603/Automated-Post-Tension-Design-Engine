"""File I/O helpers, logging, CSV audit logging, and temp-file management.

File I/O helpers, logging configuration, CSV audit logging, and temp-file
lifecycle management for the RAM Concept Tendon Optimizer.

This module contains only pure functions — no classes. All functions use
pathlib.Path for file system operations. Never use os.path.
"""

from __future__ import annotations

import datetime
import logging
import shutil
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

import pandas as pd

from ram_concept_tendon_optimizer.exceptions import ModelLoadError

if TYPE_CHECKING:
    from ram_concept_tendon_optimizer.models import OptimizationResult

_logger: logging.Logger = logging.getLogger(__name__)

OUTPUT_DIR_NAME: str = "Automated_Results"
"""Default output directory name."""

LOG_FILENAME: str = "run.log"
"""Name of the log file written inside the output directory."""

CSV_FILENAME: str = "validation_log.csv"
"""Name of the CSV audit log written inside the output directory."""

CSV_COLUMNS: list[str] = [
    "floor_id",
    "source_file",
    "iteration_count",
    "sigma_initial_MPa",
    "sigma_final_MPa",
    "spacing_final_m",
    "strand_count",
    "status",
]
"""Ordered column names for the CSV audit log."""

LOG_FORMAT: str = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
"""Logging format string used for both stream and file handlers."""

GC_GLOB_PATTERN: str = "**/*.gc"
"""Glob pattern for discovering RAM Concept files recursively."""


def setup_logging(output_dir: Path, level: int = logging.INFO) -> logging.Logger:
    """Configure logging to both stdout and file.

    Args:
        output_dir: Directory where log file will be written.
        level: Logging level (e.g., logging.INFO, logging.DEBUG).

    Returns:
        The configured root logger for the package.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    log_path = output_dir / LOG_FILENAME

    formatter = logging.Formatter(LOG_FORMAT)

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(formatter)

    file_handler = logging.FileHandler(log_path, mode="a", encoding="utf-8")
    file_handler.setFormatter(formatter)

    root_logger = logging.getLogger("ram_concept_tendon_optimizer")
    root_logger.setLevel(level)
    root_logger.addHandler(stream_handler)
    root_logger.addHandler(file_handler)
    root_logger.propagate = False

    return root_logger


def scan_gc_files(input_dir: Path) -> list[Path]:
    """Discover all .gc files in a directory tree.

    Args:
        input_dir: Root directory to scan recursively.

    Returns:
        Sorted list of .gc file paths found.

    Raises:
        ModelLoadError: If directory does not exist or no .gc files found.
    """
    if not input_dir.is_dir():
        raise ModelLoadError(str(input_dir), "directory does not exist")

    files = sorted(input_dir.glob(GC_GLOB_PATTERN))

    if not files:
        raise ModelLoadError(str(input_dir), "no .gc files found")

    _logger.info("Discovered %d .gc files in '%s'", len(files), input_dir)
    return files


def copy_to_temp(source: Path) -> Path:
    """Create a temporary copy of a .gc file.

    Args:
        source: Path to source .gc file.

    Returns:
        Path to the temporary copy.
    """
    tmp = tempfile.NamedTemporaryFile(
        suffix=".gc",
        prefix=f"rco_{source.stem}_",
        delete=False,
    )
    tmp.close()
    tmp_path = Path(tmp.name)
    shutil.copy2(source, tmp_path)
    _logger.debug("Copied '%s' → temp '%s'", source, tmp_path)
    return tmp_path


def delete_temp(temp_path: Path) -> None:
    """Delete a temporary file.

    Args:
        temp_path: Path to the temp file to delete.

    Returns:
        None
    """
    try:
        temp_path.unlink(missing_ok=True)
        _logger.debug("Deleted temp file '%s'", temp_path)
    except OSError as exc:
        _logger.warning("Could not delete temp file '%s': %s", temp_path, exc)


def build_output_path(output_dir: Path, source_file: Path) -> Path:
    """Build output path for an optimized .gc file.

    Args:
        output_dir: Output directory.
        source_file: Source .gc file for naming.

    Returns:
        Path object for the output file.
    """
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{timestamp}_{source_file.stem}.gc"
    return output_dir / filename


def write_csv_row(result: OptimizationResult, csv_path: Path) -> None:
    """Append an OptimizationResult row to the CSV audit log.

    Args:
        result: OptimizationResult to record.
        csv_path: Path to the CSV file.

    Returns:
        None
    """
    row_df = pd.DataFrame([result.as_csv_row()])
    header_needed = not csv_path.exists()
    row_df.to_csv(
        csv_path,
        mode="a",
        header=header_needed,
        index=False,
        columns=CSV_COLUMNS,
    )
    _logger.debug(
        "Written CSV row for floor '%s' to '%s'",
        result.floor_id, csv_path,
    )


def print_summary(results: list[OptimizationResult]) -> None:
    """Log a formatted summary table of all optimization results.

    Args:
        results: List of OptimizationResult instances.

    Returns:
        None (all output via logger).
    """
    from ram_concept_tendon_optimizer.models import OptimizationStatus

    converged = [r for r in results if r.status is OptimizationStatus.CONVERGED]
    failed = [r for r in results if r.status is OptimizationStatus.FAILED]
    skipped = [r for r in results if r.status is OptimizationStatus.SKIPPED]

    header = (
        f"{'Floor':<20} {'File':<30} {'Iters':>6} "
        f"{'σ_init':>10} {'σ_final':>10} "
        f"{'Spc(m)':>8} {'n':>4} {'Status':<12}"
    )
    separator = "-" * len(header)
    rows = []

    for r in results:
        rows.append(
            f"{r.floor_id:<20} {r.source_file:<30} {r.iteration_count:>6} "
            f"{r.sigma_initial_MPa:>10.3f} {r.sigma_final_MPa:>10.3f} "
            f"{r.spacing_final_m:>8.3f} {r.strand_count:>4} {r.status.name:<12}"
        )

    _logger.info("\n%s\n%s\n%s", separator, header, separator)
    for row in rows:
        _logger.info(row)
    _logger.info(separator)
    _logger.info(
        "SUMMARY: %d converged | %d failed | %d skipped | %d total",
        len(converged), len(failed), len(skipped), len(results),
    )
