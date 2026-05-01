# RAM Concept Tendon Optimizer

End-to-end automated post-tensioned (PT) tendon design tool for Bentley RAM Concept
`.gc` files. Replaces iterative manual tendon placement and stress convergence workflows
with a single CLI command.

## Requirements

- Python 3.11 or higher
- Bentley RAM Concept API ≥ 8.0 (must be installed and licensed separately)
- pandas ≥ 2.0

## Installation

```bash
pip install -r requirements.txt
```

For development (includes linting tools and test runner):

```bash
pip install -r requirements.txt pytest pytest-mock ruff mypy
```

## Usage

### Basic run

```bash
python -m ram_concept_tendon_optimizer.main \
    --input-dir ./models \
    --output-dir ./results
```

### Custom stress targets

```bash
python -m ram_concept_tendon_optimizer.main \
    --input-dir ./models \
    --target-min 25.5 \
    --target-max 27.5 \
    --max-iter 15
```

### Dry run (scan and validate geometry only)

```bash
python -m ram_concept_tendon_optimizer.main \
    --input-dir ./models \
    --dry-run
```

### All options

```
--input-dir   PATH     (required) Folder containing .gc files (recursive)
--output-dir  PATH     Output directory [default: Automated_Results]
--target-min  FLOAT    Min target stress MPa [default: 26.0]
--target-max  FLOAT    Max target stress MPa [default: 27.0]
--max-iter    INT      Max iterations per floor [default: 10]
--log-level   LEVEL    DEBUG | INFO | WARNING | ERROR [default: INFO]
--dry-run              Validate geometry only; skip optimization
```

## Class Diagram (ASCII)

```
┌─────────────────────────────────────────────────────────────────────┐
│                        ram_concept_tendon_optimizer                  │
│                                                                      │
│  ┌─────────────────┐     ┌─────────────────┐     ┌───────────────┐  │
│  │  GeometryReader │◄────│  TendonEngine   │◄────│StressOptimizer│  │
│  │                 │     │                 │     │               │  │
│  │ +get_slab_edges │     │ +place_tendons  │     │ +run()        │  │
│  │ +get_supports   │     │ +apply_profile  │     │ +get_sigma()  │  │
│  │ +get_hs_zones   │     │ +update_spacing │     │               │  │
│  │ +get_midspans   │     │                 │     │               │  │
│  └─────────────────┘     └─────────────────┘     └───────────────┘  │
│          │                        │                       │          │
│          └────────────────────────┴───────────────────────┘          │
│                                   │ uses                              │
│                    ┌──────────────┴──────────────┐                   │
│                    │          models.py           │                   │
│                    │  Edge · Zone · Tendon        │                   │
│                    │  TendonLayout                │                   │
│                    │  OptimizationResult          │                   │
│                    │  OptimizationStatus (Enum)   │                   │
│                    │  ZoneType (Enum)             │                   │
│                    └─────────────────────────────┘                   │
│                                                                      │
│                    ┌─────────────────────────────┐                   │
│                    │       exceptions.py          │                   │
│                    │  ConvergenceError            │                   │
│                    │  GeometryError               │                   │
│                    │  UnitError                   │                   │
│                    │  ModelLoadError              │                   │
│                    │  SpacingBoundsError          │                   │
│                    │  StrandCountBoundsError      │                   │
│                    └─────────────────────────────┘                   │
└─────────────────────────────────────────────────────────────────────┘
```

## Optimization Algorithm Flowchart (ASCII)

```
START
  │
  ▼
place_tendons(spacing=1.5m, strands=3)
apply_vertical_profile()
  │
  ▼
model.calculate_all()
sigma_initial = get_sigma()
iteration = 0
  │
  ▼
┌─────────────────────────────────┐
│     while iteration < max_iter  │
└────────────────┬────────────────┘
                 │
                 ▼
    26.0 ≤ sigma ≤ 27.0?
           │
      YES  │  NO
       ┌───┘  └────────────────────────┐
       ▼                               ▼
   CONVERGED                    sigma > 27.0?
   return result             ┌────────┤
                         YES │        │ NO (sigma < 26.0)
                             ▼        ▼
                      spacing -= 0.1  spacing += 0.1
                             │        │
                      spacing < MIN?  │
                         YES │        │
                             ▼        │
                      strand_count += 1
                             │
                             └──────────┐
                                        ▼
                             update_spacing(new_spacing)
                             apply_vertical_profile()
                             model.calculate_all()
                             sigma = get_sigma()
                             iteration += 1
                                        │
                                        └──► back to while
  │
  ▼ (iteration == max_iter)
ConvergenceError(floor_id, sigma, iteration)
```

## Output File Structure

```
Automated_Results/
├── run.log                         # Full timestamped log
├── validation_log.csv              # Per-floor audit trail
├── 20250101_120000_building_a.gc   # Optimized model files
├── 20250101_120312_building_b.gc
└── ...
```

## CSV Column Reference

| Column | Type | Description |
|---|---|---|
| `floor_id` | str | RAM Concept floor identifier |
| `source_file` | str | Stem of originating .gc file |
| `iteration_count` | int | Optimizer iterations consumed |
| `sigma_initial_MPa` | float | Stress before optimization (MPa) |
| `sigma_final_MPa` | float | Stress at termination (MPa) |
| `spacing_final_m` | float | Tendon spacing at convergence (m) |
| `strand_count` | int | Final strand count per tendon |
| `status` | str | CONVERGED \| FAILED \| SKIPPED |

## Known Limitations

1. **Thread safety**: The RAM Concept API is not thread-safe. All processing is single-threaded
   and sequential. Do not wrap calls in concurrent executors.
2. **API version lock**: Tested against `ram_concept_api >= 8.0`. Earlier versions may use
   different method signatures. Check Bentley's changelog before downgrading.
3. **Stress metric**: Uses `model.get_peak_concrete_service_stress()` which returns the global
   peak across all load combinations. Per-combination stress analysis is not implemented.
4. **Slab geometry**: Assumes a single slab layer named `"Slab Area"`. Multi-layer slabs or
   custom layer names require modifying `SLAB_LAYER_NAME` in `geometry_reader.py`.
5. **Profiling method**: Only `IncrementalDeflection` profile type is supported. Parabolic
   and manual profile methods are not implemented.
6. **Batch interruption**: If interrupted mid-batch, already-written CSV rows and output `.gc`
   files are preserved. Re-run from the same input directory to process remaining files (already
   processed files will be re-processed unless you remove them from the input).

## License

MIT License. See `LICENSE` for details.
This tool is not affiliated with or endorsed by Bentley Systems Incorporated.
