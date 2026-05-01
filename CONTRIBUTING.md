# Contributing to RAM Concept Tendon Optimizer

Thank you for your interest in contributing to this project! This document outlines the
development guidelines and workflow.

## Development Setup

1. Clone the repository and navigate to the project directory:
   ```bash
   git clone <repo-url>
   cd ram_concept_tendon_optimizer
   ```

2. Create a virtual environment:
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. Install development dependencies:
   ```bash
   pip install -e ".[dev]"
   ```

## Code Style & Quality

### Type Checking

All code must pass strict mypy validation:
```bash
mypy --strict ram_concept_tendon_optimizer/
```

### Linting

Code must pass ruff checks:
```bash
ruff check ram_concept_tendon_optimizer/
```

### Formatting

Code must be properly formatted. Use ruff to format:
```bash
ruff format ram_concept_tendon_optimizer/
```

## Testing

Run the full test suite:
```bash
pytest tests/ -v
```

Run tests with coverage:
```bash
pytest tests/ --cov=ram_concept_tendon_optimizer --cov-report=html
```

## Core Development Rules

1. **Never use `print()`** — always use the logging module
2. **Never use `os.path`** — always use `pathlib.Path`
3. **Never use threading/asyncio** — all processing must be sequential
4. **Always raise custom exceptions** — never raise bare `Exception`
5. **Always include type hints** — full PEP-526 annotations required
6. **Always include docstrings** — Google-style format on all public methods
7. **Always define constants at module level** — `SCREAMING_SNAKE_CASE` naming

## File Organization

```
geometry_reader.py   → GeometryReader class only
tendon_engine.py     → TendonEngine class + constants
stress_optimizer.py  → StressOptimizer class + constants
models.py            → dataclasses and enums only (no logic)
exceptions.py        → exception classes only (no logic)
utils.py             → pure functions (no classes)
main.py              → run_optimization() + CLI parser + main()
```

## Commit Message Format

Use descriptive commit messages following this pattern:

```
[TYPE] Brief description (imperative mood)

Longer explanation if needed. Reference issue numbers like #123.

- Bullet point for specific changes
- Another change if applicable
```

Where TYPE is one of:
- `feat:` New feature
- `fix:` Bug fix
- `refactor:` Code refactoring without behavior change
- `test:` Test additions or modifications
- `docs:` Documentation updates
- `perf:` Performance improvements

Example:
```
feat: Add high-stress zone classification for column regions

- Implement circular zone geometry around column centroids
- Add ZoneType enum to distinguish PRIMARY vs HIGH_STRESS regions
- Update TendonEngine.place_tendons() to apply higher strand counts
  in high-stress zones

Closes #42
```

## Pull Request Process

1. Ensure all tests pass: `pytest tests/ -v`
2. Ensure code quality checks pass: `mypy --strict` and `ruff check`
3. Update documentation if adding new features
4. Add tests for any new functionality
5. Keep commits atomic and well-described
6. Reference any related GitHub issues

## API Compatibility

This project targets `ram_concept_api >= 8.0`. When modifying code that uses the API:

1. Always check the API version requirement in `requirements.txt`
2. Add comments referencing API documentation if using undocumented features
3. Never assume API method signatures — test against the actual API
4. Keep error handling robust to gracefully handle API version differences

## Architectural Constraints

### Single-Threaded Processing

The RAM Concept API is **not thread-safe**. All model access MUST be sequential,
even if it appears to be a performance bottleneck. The following are forbidden:

- `threading.Thread`
- `concurrent.futures.ThreadPoolExecutor`
- `asyncio`
- `multiprocessing`

### Units

- **Distance**: Always measured in metres (float)
- **Stress**: Always measured in megapascals (float)
- No silent unit conversions — validate at boundaries

### Data Structures

Use dataclasses from `models.py` for all structured domain data. Never use
plain `dict` for:
- Tendons
- Zones
- Edges
- Geometry data
- Optimization results

## Questions?

If you have questions or need clarification on any guideline, please open a GitHub Discussion
or contact the maintainers.

Thank you for contributing!
