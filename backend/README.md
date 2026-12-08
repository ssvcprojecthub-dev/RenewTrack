# Backend

See the [root README](../README.md) and [architecture docs](../docs/architecture/01-system-architecture.md).

## Dependencies

| File | What | Edited by |
|------|------|-----------|
| `pyproject.toml` | Declared dependencies with **version ranges** | Humans |
| `requirements.txt` | **Pinned** runtime set (what the Docker image installs) | Generated |
| `requirements-dev.txt` | Pinned runtime + test/lint tools (CI and laptops) | Generated |

To add or upgrade a package, edit `pyproject.toml`, then regenerate both lock files:

```bash
make lock            # or, without make, from backend/:
pip install pip-tools
pip-compile --strip-extras --no-emit-index-url -o requirements.txt pyproject.toml
pip-compile --strip-extras --no-emit-index-url --extra=dev -o requirements-dev.txt pyproject.toml
```

Commit `pyproject.toml` and both `requirements*.txt` files in the same PR. Use
`pip-compile --upgrade` (or `--upgrade-package <name>`) to move pins forward.
