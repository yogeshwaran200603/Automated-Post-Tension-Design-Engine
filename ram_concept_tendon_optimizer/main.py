"""CLI entry point for the RAM Concept Tendon Optimizer.

Usage:
    python -m ram_concept_tendon_optimizer.main \\
        --input-dir ./models \\
        --output-dir ./results \\
        --target-min 26.0 \\
        --target-max 27.0 \\
        --max-iter 10

Exit codes:
    0  All floors converged successfully.
    1  One or more floors failed to converge, or a fatal error occurred.
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path
from typing import TYPE_CHECKING

from ram_concept_tendon_optimizer.exceptions import (
    ConvergenceError,
    GeometryError,
    ModelLoadError,
)
from ram_concept_tendon_optimizer.geometry_reader import GeometryReader
from ram_concept_tendon_optimizer.models import OptimizationStatus
from ram_concept_tendon_optimizer.stress_optimizer import (
    StressOptimizer,
    DEFAULT_MAX_ITERATIONS,
    TARGET_MIN_STRESS_MPA,
    TARGET_MAX_STRESS_MPA,
)
from ram_concept_tendon_optimizer.tendon_engine import (
    TendonEngine,
    DEFAULT_PRIMARY_SPACING_M,
    DEFAULT_PRIMARY_STRAND_COUNT,
)
from ram_concept_tendon_optimizer.utils import (
    OUTPUT_DIR_NAME,
    CSV_FILENAME,
    build_output_path,
    copy_to_temp,
    delete_temp,
    print_summary,
    scan_gc_files,
    setup_logging,
    write_csv_row,
)

if TYPE_CHECKING:
    from ram_concept_tendon_optimizer.models import OptimizationResult

_logger: logging.Logger = logging.getLogger(__name__)


def build_arg_parser() -> argparse.ArgumentParser:
    """Build and return the CLI argument parser.

    Returns:
        An argparse.ArgumentParser configured with all CLI options.
    """
    parser = argparse.ArgumentParser(
        prog="ram_concept_tendon_optimizer",
        description="Automated post-tensioned tendon design for RAM Concept models.",
    )

    parser.add_argument(
        "--input-dir",
        type=str,
        required=True,
        metavar="PATH",
        help="Path to folder containing .gc files (recursive scan)",
    )

    parser.add_argument(
        "--output-dir",
        type=str,
        default=OUTPUT_DIR_NAME,
        metavar="PATH",
        help="Output directory for optimized .gc files and reports",
    )

    parser.add_argument(
        "--target-min",
        type=float,
        default=TARGET_MIN_STRESS_MPA,
        metavar="MPa",
        help="Minimum target concrete service stress (MPa)",
    )

    parser.add_argument(
        "--target-max",
        type=float,
        default=TARGET_MAX_STRESS_MPA,
        metavar="MPa",
        help="Maximum target concrete service stress (MPa)",
    )

    parser.add_argument(
        "--max-iter",
        type=int,
        default=DEFAULT_MAX_ITERATIONS,
        metavar="INT",
        help="Maximum optimizer iterations per floor before ConvergenceError",
    )

    parser.add_argument(
        "--log-level",
        type=str,
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        metavar="LEVEL",
        help="Logging level: DEBUG, INFO, WARNING, ERROR",
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Scan files and validate geometry only, do not run optimizer",
    )

    return parser


def _process_floor(
    model: object,
    floor: object,
    gc_file: Path,
    target_min: float,
    target_max: float,
    max_iter: int,
    dry_run: bool,
) -> OptimizationResult:
    """Process a single floor within a model.

    Args:
        model: Open RamConceptModel instance.
        floor: Floor object from model.floors.
        gc_file: Path to source .gc file.
        target_min: Minimum target stress in MPa.
        target_max: Maximum target stress in MPa.
        max_iter: Maximum optimizer iterations.
        dry_run: If True, skip optimization.

    Returns:
        OptimizationResult for this floor.
    """
    floor_id = str(floor.id)
    _logger.info("  Floor: %s", floor_id)

    try:
        geometry = GeometryReader(model)
        engine = TendonEngine(model, geometry)

        if dry_run:
            _logger.info("  [dry-run] Skipping optimization for floor '%s'", floor_id)
            from ram_concept_tendon_optimizer.models import OptimizationResult
            return OptimizationResult(
                floor_id=floor_id,
                source_file=gc_file.stem,
                iteration_count=0,
                sigma_initial_MPa=0.0,
                sigma_final_MPa=0.0,
                spacing_final_m=DEFAULT_PRIMARY_SPACING_M,
                strand_count=DEFAULT_PRIMARY_STRAND_COUNT,
                status=OptimizationStatus.SKIPPED,
            )

        optimizer = StressOptimizer(
            model=model,
            tendon_engine=engine,
            floor_id=floor_id,
            target_min_MPa=target_min,
            target_max_MPa=target_max,
            max_iterations=max_iter,
        )
        return optimizer.run()

    except ConvergenceError as exc:
        _logger.error("  %s", exc.message)
        from ram_concept_tendon_optimizer.models import OptimizationResult
        return OptimizationResult(
            floor_id=floor_id,
            source_file=gc_file.stem,
            iteration_count=exc.iteration,
            sigma_initial_MPa=0.0,
            sigma_final_MPa=exc.sigma_MPa,
            spacing_final_m=DEFAULT_PRIMARY_SPACING_M,
            strand_count=DEFAULT_PRIMARY_STRAND_COUNT,
            status=OptimizationStatus.FAILED,
        )

    except GeometryError as exc:
        _logger.error(
            "  Geometry error on floor '%s' — %s",
            floor_id, exc.message,
        )
        from ram_concept_tendon_optimizer.models import OptimizationResult
        return OptimizationResult(
            floor_id=floor_id,
            source_file=gc_file.stem,
            iteration_count=0,
            sigma_initial_MPa=0.0,
            sigma_final_MPa=0.0,
            spacing_final_m=DEFAULT_PRIMARY_SPACING_M,
            strand_count=DEFAULT_PRIMARY_STRAND_COUNT,
            status=OptimizationStatus.SKIPPED,
        )


def run_optimization(
    input_dir: str,
    output_dir: str = OUTPUT_DIR_NAME,
    target_min: float = TARGET_MIN_STRESS_MPA,
    target_max: float = TARGET_MAX_STRESS_MPA,
    max_iter: int = DEFAULT_MAX_ITERATIONS,
    dry_run: bool = False,
) -> int:
    """Execute the full optimization workflow.

    Args:
        input_dir: Path to directory containing .gc files.
        output_dir: Output directory for results.
        target_min: Minimum target stress in MPa.
        target_max: Maximum target stress in MPa.
        max_iter: Maximum optimizer iterations per floor.
        dry_run: If True, validate only without optimization.

    Returns:
        Exit code: 0 if all floors converged, 1 if any failed.
    """
    import ram_concept_api
    
    input_path = Path(input_dir).resolve()
    output_path = Path(output_dir).resolve()

    logger = setup_logging(output_path)
    logger.info("RAM Concept Tendon Optimizer v2.0 started")
    logger.info("Input:  %s", input_path)
    logger.info("Output: %s", output_path)
    logger.info(
        "Target stress: [%.1f, %.1f] MPa | max_iter=%d",
        target_min, target_max, max_iter
    )

    gc_files = scan_gc_files(input_path)

    csv_path = output_path / CSV_FILENAME
    results: list[OptimizationResult] = []
    any_failure: bool = False

    for gc_file in gc_files:
        temp_path: Path | None = None
        try:
            logger.info("=" * 60)
            logger.info("Processing: %s", gc_file.name)

            temp_path = copy_to_temp(gc_file)
            model = ram_concept_api.open_model(str(temp_path))

            for floor in model.floors:
                floor_result = _process_floor(
                    model=model,
                    floor=floor,
                    gc_file=gc_file,
                    target_min=target_min,
                    target_max=target_max,
                    max_iter=max_iter,
                    dry_run=dry_run,
                )
                results.append(floor_result)
                write_csv_row(floor_result, csv_path)
                if floor_result.status is OptimizationStatus.FAILED:
                    any_failure = True

            if not dry_run:
                out_path = build_output_path(output_path, gc_file)
                model.save(str(out_path))
                logger.info("Saved optimized model → '%s'", out_path)

            model.close()

        except ModelLoadError as exc:
            logger.error("Model load failed for '%s': %s", gc_file.name, exc.reason)
            any_failure = True

        except Exception as exc:  # noqa: BLE001
            logger.critical(
                "Unexpected error processing '%s': %s",
                gc_file.name, exc, exc_info=True,
            )
            any_failure = True

        finally:
            if temp_path is not None:
                delete_temp(temp_path)

    print_summary(results)

    exit_code = 1 if any_failure else 0
    logger.info("Optimizer finished. Exit code: %d", exit_code)
    return exit_code


def main() -> None:
    """CLI entry point — parse args and call run_optimization()."""
    parser = build_arg_parser()
    args = parser.parse_args()

    log_level = getattr(logging, args.log_level, logging.INFO)

    exit_code = run_optimization(
        input_dir=args.input_dir,
        output_dir=args.output_dir,
        target_min=args.target_min,
        target_max=args.target_max,
        max_iter=args.max_iter,
        dry_run=args.dry_run,
    )
    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
