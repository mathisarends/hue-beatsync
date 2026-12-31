# Repository coding guidelines

Smelt enforces most conventions (`smelt.yml`). These need judgment:

- Write no comments, and docstrings only on protocols, abstract classes and the
  Pydantic models whose descriptions FastAPI publishes. Put a reason that code
  cannot express into a name or `docs/design.md`.
- Use one leading dot for imports within the current package and absolute
  imports outside it. `__init__.py` files import relatively. Avoid
  repository-root import side effects.
- Names imported by another module have no underscore prefix. They need no
  re-export: `hue_beatsync.__init__` lists the package-level API explicitly.
- Raise subclasses of `BeatSyncError` from `hue_beatsync/errors.py`, never builtin
  exceptions.
- Record breaking changes in `CHANGELOG.md` with before and after.
- Commit in small, coherent steps.
- After editing Python, run `uv run smelt check --changed` and fix the findings.
  Before you finish, the checks in `docs/development.md` must pass.
