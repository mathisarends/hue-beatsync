# Repository coding guidelines

Smelt enforces most conventions (`smelt.yml`). These need judgment:

- Write no comments, and docstrings only on protocols, abstract classes and the
  Pydantic models whose descriptions FastAPI publishes. Put a reason that code
  cannot express into a name or `docs/design.md`.
- Use one leading dot for imports within the current package and absolute
  imports when reaching outside it. `__init__.py` files import relatively. Avoid
  repository-root import side effects.
- Names imported by another module are part of the defining module's public API
  and have no underscore prefix.
- Keep the package-level API explicit through `hue_beatsync.__init__`. A name may
  be public in a submodule without being re-exported at package level.
- Raise subclasses of `BeatSyncError` from `hue_beatsync/errors.py`, never builtin
  exceptions.
- Record breaking changes in `CHANGELOG.md` with before and after.
- Commit completed changes in small, coherent steps when working across multiple
  concerns.
- Before editing Python, run `uv run smelt context <path> --guide` for the file
  and its tests. Afterwards run
  `uv run smelt check --changed --strict-coverage --fail-on warning`.
