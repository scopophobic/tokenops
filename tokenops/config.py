from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


APP_DIR = Path.home() / ".tokenops"
CONFIG_PATH = APP_DIR / "config.toml"
DB_PATH = APP_DIR / "tokenops.sqlite3"


@dataclass(frozen=True)
class Config:
    project_path: Path
    log_paths: tuple[Path, ...]
    db_path: Path = DB_PATH


def default_claude_log_roots() -> tuple[Path, ...]:
    return (Path.home() / ".claude" / "projects",)


def default_codex_log_roots() -> tuple[Path, ...]:
    return (Path.home() / ".codex" / "sessions",)


def default_opencode_log_roots() -> tuple[Path, ...]:
    return (
        Path.home() / ".local" / "share" / "opencode" / "opencode.db",
        Path.home() / ".local" / "state" / "opencode" / "prompt-history.jsonl",
    )


def default_log_roots() -> tuple[Path, ...]:
    return (*default_claude_log_roots(), *default_codex_log_roots(), *default_opencode_log_roots())


def write_config(project_path: Path, log_paths: tuple[Path, ...] | None = None) -> Config:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    paths = log_paths or default_log_roots()
    body = [
        f'project_path = "{project_path.expanduser().resolve()}"',
        f'db_path = "{DB_PATH}"',
        "log_paths = [",
        *[f'  "{path.expanduser()}",' for path in paths],
        "]",
        "",
    ]
    CONFIG_PATH.write_text("\n".join(body), encoding="utf-8")
    return Config(project_path.expanduser().resolve(), tuple(path.expanduser() for path in paths))


def read_config() -> Config:
    if not CONFIG_PATH.exists():
        raise FileNotFoundError("TokenOps is not initialized. Run `tokenops init /path/to/project`.")

    values: dict[str, str | list[str]] = {}
    active_list: str | None = None
    items: list[str] = []
    for raw_line in CONFIG_PATH.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if active_list:
            if line == "]":
                values[active_list] = items
                active_list = None
                items = []
            else:
                items.append(line.rstrip(",").strip('"'))
            continue
        if line.endswith("["):
            active_list = line.split("=", 1)[0].strip()
            items = []
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"')

    return Config(
        project_path=Path(str(values["project_path"])).expanduser(),
        db_path=Path(str(values.get("db_path", DB_PATH))).expanduser(),
        log_paths=tuple(Path(path).expanduser() for path in values.get("log_paths", [])),
    )
