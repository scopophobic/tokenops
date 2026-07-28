from __future__ import annotations

import os
import sys
from typing import Any


RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
CYAN = "\033[38;5;45m"
PURPLE = "\033[38;5;141m"
GREEN = "\033[38;5;84m"
YELLOW = "\033[38;5;220m"
RED = "\033[38;5;203m"
GRAY = "\033[38;5;245m"


def render(data: dict[str, Any], *, width: int | None = None, color: bool | None = None) -> str:
    width = max(72, min(width or _terminal_width(), 118))
    use_color = _supports_color() if color is None else color
    c = (lambda value, code: f"{code}{value}{RESET}") if use_color else (lambda value, code: str(value))
    summary = data["summary"]
    usage = data["usage"]
    productivity = data["productivity"]
    scores = data.get("scores") or []
    models = data.get("models") or []
    quality = data.get("quality") or {}
    observed = usage.get("observed") or {}
    scored = usage.get("scored") or {}

    lines = [
        c("╭" + "─" * (width - 2) + "╮", CYAN),
        c("│", CYAN) + _center("TOKENOPS  ◈  AI ENGINEERING OBSERVATORY", width - 2, c, BOLD + PURPLE) + c("│", CYAN),
        c("│", CYAN) + _center(str(data.get("project") or ""), width - 2, c, DIM + GRAY) + c("│", CYAN),
        c("├" + "─" * (width - 2) + "┤", CYAN),
    ]
    cards = [
        ("EXPERIMENT", str(summary.get("score", 0)), "efficiency heuristic"),
        ("ESTIMATE", str(productivity.get("score", 0)), f"{productivity.get('confidence', 'none')} confidence"),
        ("TOKENS", _compact(observed.get("total_tokens", 0)), f"{observed.get('sessions', 0)} sessions"),
        ("STRUCTURAL", str(summary.get("nodes_shipped", 0)), "weighted changes"),
    ]
    lines.extend(_cards(cards, width, c))
    coverage = round(100 * int(scored.get("proven_sessions") or 0) / max(1, int(observed.get("sessions") or 0)))
    lines.extend(_section("EVIDENCE HEALTH", width, c))
    lines.append(_row("Coverage", _bar(coverage, 24, c), f"{coverage:>3}%", width, c))
    quality_rate = round(100 * int(quality.get("passed") or 0) / max(1, int(quality.get("checks") or 0))) if quality.get("checks") else 0
    lines.append(_row("Quality checks", _bar(quality_rate, 24, c), f"{quality_rate:>3}%", width, c))
    churn_health = max(0, round(100 - float(summary.get("average_churn") or 0) * 25))
    lines.append(_row("Rework control", _bar(churn_health, 24, c), f"{churn_health:>3}%", width, c))

    lines.extend(_section("EFFICIENCY TREND", width, c))
    trend = [int(item.get("score") or 0) for item in scores[-32:]]
    lines.append(c("│", CYAN) + "  " + c(_sparkline(trend, max(12, width - 28)), GREEN) + "  " + c(f"avg {summary.get('average_score', 0)}", GRAY) + " " * max(0, width - 10 - len(_sparkline(trend, max(12, width - 28))) - len(f"avg {summary.get('average_score', 0)}")) + c("│", CYAN))

    lines.extend(_section("MODEL SIGNALS", width, c))
    if not models:
        lines.append(_plain("No scored model evidence yet. Run ingest, then score.", width, c))
    for model in models[:4]:
        name = f"{model['provider']}/{model['model']}"[:28]
        detail = f"score {model['average_score']:>5}  tokens/node {model.get('tokens_per_node') or '—'}  {model['confidence']}"
        lines.append(_plain(f"{name:<29} {detail}", width, c))

    lines.extend(_section("RECENT EVIDENCE", width, c))
    if not scores:
        lines.append(_plain("No structurally evidenced sessions yet.", width, c))
    for item in reversed(scores[-4:]):
        label = f"{item.get('provider', 'unknown'):<10} score {item.get('score', 0):>3}  Δ {item.get('weighted_delta', 0):>3}  {_compact(item.get('total_tokens', 0)):>7} tokens"
        lines.append(_plain(label, width, c))
    lines.append(c("╰" + "─" * (width - 2) + "╯", CYAN))
    lines.append(c("  Scores are evidence-weighted signals, not absolute developer productivity.", DIM + GRAY))
    return "\n".join(lines)


def _section(title: str, width: int, c: Any) -> list[str]:
    return [c("├─", CYAN) + c(f" {title} ", BOLD + PURPLE) + c("─" * max(0, width - len(title) - 6) + "┤", CYAN)]


def _cards(cards: list[tuple[str, str, str]], width: int, c: Any) -> list[str]:
    inner = width - 4
    cell = inner // 4
    def line(index: int, code: str = "") -> str:
        values = [card[index] for card in cards]
        return c("│", CYAN) + " " + "".join(c(str(value).center(cell), code) for value in values)[:inner] + " " + c("│", CYAN)
    return [line(0, DIM + GRAY), line(1, BOLD + GREEN), line(2, GRAY)]


def _row(label: str, bar: str, value: str, width: int, c: Any) -> str:
    body = f"  {label:<18} {bar} {value}"
    visible = 2 + 18 + 1 + 24 + 1 + len(value)
    return c("│", CYAN) + body + " " * max(0, width - 2 - visible) + c("│", CYAN)


def _plain(text: str, width: int, c: Any) -> str:
    value = "  " + text[: width - 6]
    return c("│", CYAN) + value + " " * (width - 2 - len(value)) + c("│", CYAN)


def _bar(value: int, size: int, c: Any) -> str:
    filled = round(max(0, min(100, value)) * size / 100)
    code = GREEN if value >= 70 else YELLOW if value >= 40 else RED
    return c("█" * filled, code) + c("░" * (size - filled), GRAY)


def _sparkline(values: list[int], size: int) -> str:
    if not values:
        return "·" * size
    ticks = "▁▂▃▄▅▆▇█"
    sampled = values[-size:]
    return "".join(ticks[min(7, max(0, round(value / 100 * 7)))] for value in sampled).ljust(size, "·")


def _center(value: str, width: int, c: Any, code: str) -> str:
    return c(value[:width].center(width), code)


def _compact(value: Any) -> str:
    number = float(value or 0)
    for suffix, threshold in (("B", 1e9), ("M", 1e6), ("K", 1e3)):
        if abs(number) >= threshold:
            return f"{number / threshold:.1f}".rstrip("0").rstrip(".") + suffix
    return str(int(number))


def _terminal_width() -> int:
    return os.get_terminal_size().columns if sys.stdout.isatty() else 96


def _supports_color() -> bool:
    return sys.stdout.isatty() and os.environ.get("NO_COLOR") is None and os.environ.get("TERM") != "dumb"
