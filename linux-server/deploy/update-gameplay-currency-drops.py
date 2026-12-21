#!/usr/bin/env python3
"""Raise gameplay gold quantities by 2.5x and diamonds by 250x.

The script is deliberately limited to reward quantities in drop.xml,
turntableitem.xml, and worldboss.xml. It does not change purchase prices,
drop rates, quest conditions, or currency costs.
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import shutil
import stat
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


DEFAULT_CONFIG_DIR = Path("/opt/loltk/Server/servermanager/config")
GOLD_NUMERATOR = 5
GOLD_DENOMINATOR = 2
DIAMOND_MULTIPLIER = 250
LEGACY_MARKER = "tk-gameplay-currency-drop-x25-v1"
MARKER = "tk-gameplay-currency-gold-2p5-diamond-250-v2"
CONFIG_FILES = ("drop.xml", "turntableitem.xml", "worldboss.xml")
EXPEDITION_GROUPS = {
    1000: (20, 10, 10),
    1001: (40, 20, 10),
    1002: (40, 20, 10),
}
EXPEDITION_DIAMOND_AMOUNTS = (250, 500, 750)


class ConfigError(Exception):
    """Raised when the live config does not match the expected structure."""


def comment_ranges(text: str) -> list[tuple[int, int]]:
    return [(match.start(), match.end())
            for match in re.finditer(r"<!--[\s\S]*?-->", text)]


def is_commented(position: int, ranges: list[tuple[int, int]]) -> bool:
    return any(start <= position < end for start, end in ranges)


def active_tags(text: str, tag_name: str) -> list[re.Match[str]]:
    comments = comment_ranges(text)
    pattern = rf"<{re.escape(tag_name)}\b[^>]*?/?>"
    return [match for match in re.finditer(pattern, text)
            if not is_commented(match.start(), comments)]


def attribute(tag: str, name: str) -> str | None:
    match = re.search(rf'\b{re.escape(name)}\s*=\s*(["\'])(.*?)\1', tag)
    return match.group(2) if match else None


def set_attribute(tag: str, name: str, value: int) -> str:
    pattern = rf'(\b{re.escape(name)}\s*=\s*)(["\'])(.*?)(\2)'
    if re.search(pattern, tag):
        return re.sub(pattern, lambda match: f"{match.group(1)}{match.group(2)}{value}{match.group(4)}",
                      tag, count=1)
    raise ConfigError(f"Expected attribute {name!r} on a reward row")


def currency_type(tag: str, type_attribute: str) -> str | None:
    value = attribute(tag, type_attribute)
    return value if value in {"1", "4"} else None


def scaled_currency_amount(amount: int, reward_type: str, from_legacy: bool) -> int:
    if reward_type == "1":
        if from_legacy:
            return (amount + 5) // 10
        return (amount * GOLD_NUMERATOR + 1) // GOLD_DENOMINATOR
    return amount * 10 if from_legacy else amount * DIAMOND_MULTIPLIER


def scale_drop_quantities(text: str, from_legacy: bool = False) -> tuple[str, int]:
    ranges = comment_ranges(text)
    matches = list(re.finditer(r"<drop\b[^>]*?/?>", text))
    changes: list[tuple[int, int, str]] = []
    for match in matches:
        if is_commented(match.start(), ranges):
            continue
        tag = match.group(0)
        if currency_type(tag, "t") is None:
            continue
        raw_amount = attribute(tag, "x")
        if raw_amount is None or not raw_amount.isdigit():
            raise ConfigError("A gold/diamond drop has an invalid x amount")
        new_amount = scaled_currency_amount(int(raw_amount), currency_type(tag, "t") or "0", from_legacy)
        changes.append((match.start(), match.end(), set_attribute(tag, "x", new_amount)))
    for start, end, replacement in reversed(changes):
        text = text[:start] + replacement + text[end:]
    return text, len(changes)


def group_matches(text: str) -> list[re.Match[str]]:
    comments = comment_ranges(text)
    return [match for match in re.finditer(r"<a\b[^>]*>[\s\S]*?</a>", text)
            if not is_commented(match.start(), comments)]


def reduce_item_rates(block: str, reserve: int, group_id: int) -> str:
    rows = active_tags(block, "drop")
    item_rows: list[tuple[re.Match[str], int]] = []
    total_rate = 0
    for match in rows:
        tag = match.group(0)
        raw_rate = attribute(tag, "rate")
        if raw_rate is None or not raw_rate.isdigit():
            raise ConfigError(f"Expedition group {group_id} has an invalid drop rate")
        rate = int(raw_rate)
        total_rate += rate
        if attribute(tag, "t") == "7":
            item_rows.append((match, rate))
    if total_rate != 10000:
        raise ConfigError(f"Expedition group {group_id} rate total is {total_rate}, expected 10000")
    item_rate_total = sum(rate for _match, rate in item_rows)
    target_total = item_rate_total - reserve
    if target_total < 0 or not item_rows:
        raise ConfigError(f"Expedition group {group_id} has no room for diamond rewards")

    quotients: list[int] = []
    remainders: list[tuple[int, int]] = []
    for index, (_match, rate) in enumerate(item_rows):
        numerator = rate * target_total
        quotients.append(numerator // item_rate_total)
        remainders.append((numerator % item_rate_total, index))
    leftover = target_total - sum(quotients)
    for _remainder, index in sorted(remainders, key=lambda pair: (-pair[0], pair[1]))[:leftover]:
        quotients[index] += 1

    replacements = []
    for (match, _rate), new_rate in zip(item_rows, quotients, strict=True):
        tag = match.group(0)
        replacements.append((match.start(), match.end(), set_attribute(tag, "rate", new_rate)))
    for start, end, replacement in reversed(replacements):
        block = block[:start] + replacement + block[end:]

    indent_match = re.search(r"(?m)^([ \t]*)<drop\b", block)
    indent = indent_match.group(1) if indent_match else "  "
    rows_to_add = "".join(
        f'{indent}<drop rate="{rate}" t="4" x="{amount}"/>\n'
        for rate, amount in zip(EXPEDITION_GROUPS[group_id], EXPEDITION_DIAMOND_AMOUNTS, strict=True)
    )
    closing = block.rfind("</a>")
    if closing < 0:
        raise ConfigError(f"Expedition group {group_id} is not closed")
    return block[:closing] + rows_to_add + block[closing:]


def add_expedition_diamonds(text: str) -> tuple[str, int]:
    matches = group_matches(text)
    active: dict[int, re.Match[str]] = {}
    for match in matches:
        raw_id = attribute(match.group(0).split(">", 1)[0] + ">", "id")
        if raw_id and raw_id.isdigit():
            group_id = int(raw_id)
            if group_id in EXPEDITION_GROUPS:
                if group_id in active:
                    raise ConfigError(f"Duplicate active drop group {group_id}")
                active[group_id] = match
    if set(active) != set(EXPEDITION_GROUPS):
        missing = sorted(set(EXPEDITION_GROUPS) - set(active))
        raise ConfigError(f"Missing expedition drop groups: {missing}")

    for group_id in sorted(EXPEDITION_GROUPS, reverse=True):
        match = active[group_id]
        updated = reduce_item_rates(match.group(0), sum(EXPEDITION_GROUPS[group_id]), group_id)
        text = text[:match.start()] + updated + text[match.end():]
    return text, len(EXPEDITION_GROUPS) * len(EXPEDITION_DIAMOND_AMOUNTS)


def scale_worldboss(text: str, from_legacy: bool = False) -> tuple[str, int]:
    comments = comment_ranges(text)
    changes: list[tuple[int, int, str]] = []
    row_count = 0
    for match in re.finditer(r"<r\b[^>]*?/?>", text):
        if is_commented(match.start(), comments):
            continue
        tag = match.group(0)
        changed = False
        for index in range(12):
            reward_type = attribute(tag, f"g{index}")
            if reward_type not in {"1", "4"}:
                continue
            amount_key = f"g{index}x"
            raw_amount = attribute(tag, amount_key)
            if raw_amount is None or not raw_amount.isdigit():
                raise ConfigError(f"World boss currency reward is missing {amount_key}")
            tag = set_attribute(tag, amount_key, scaled_currency_amount(int(raw_amount), reward_type, from_legacy))
            changed = True
        if changed:
            row_count += 1
            changes.append((match.start(), match.end(), tag))
    for start, end, replacement in reversed(changes):
        text = text[:start] + replacement + text[end:]
    return text, row_count


def add_marker(text: str) -> str:
    root = re.search(r"<root\b", text)
    if root is None:
        raise ConfigError("Config has no root element")
    return text[:root.start()] + f"<!-- {MARKER} -->\n" + text[root.start():]


def transform_config(name: str, text: str) -> tuple[str, dict[str, int]]:
    if MARKER in text:
        return text, {"already_applied": 1}
    from_legacy = LEGACY_MARKER in text
    try:
        ET.fromstring(text)
    except ET.ParseError as exc:
        raise ConfigError(f"{name} is not valid XML: {exc}") from exc

    summary: dict[str, int] = {}
    if name == "drop.xml":
        text, summary["currency_rows_adjusted"] = scale_drop_quantities(text, from_legacy)
        if not from_legacy:
            text, summary["expedition_diamond_rows_added"] = add_expedition_diamonds(text)
    elif name == "turntableitem.xml":
        text, summary["currency_rows_adjusted"] = scale_drop_quantities(text, from_legacy)
    elif name == "worldboss.xml":
        text, summary["boss_reward_rows_adjusted"] = scale_worldboss(text, from_legacy)
    else:
        raise ConfigError(f"Unsupported config file: {name}")

    if from_legacy:
        text = text.replace(LEGACY_MARKER, MARKER)
    else:
        text = add_marker(text)
    try:
        ET.fromstring(text)
    except ET.ParseError as exc:
        raise ConfigError(f"Updated {name} would not be valid XML: {exc}") from exc
    return text, summary


def write_atomically(path: Path, text: str) -> str:
    current_stat = path.stat()
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    backup = path.with_name(f"{path.name}.bak-currency-gold2p5-diamond250-{stamp}")
    shutil.copy2(path, backup)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(prefix=f".{path.name}.", suffix=".tmp",
                                         dir=path.parent, delete=False) as stream:
            temporary_path = Path(stream.name)
            stream.write(text.encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        if hasattr(os, "chown"):
            os.chown(backup, current_stat.st_uid, current_stat.st_gid)
            os.chown(temporary_path, current_stat.st_uid, current_stat.st_gid)
        os.chmod(backup, stat.S_IMODE(current_stat.st_mode))
        os.chmod(temporary_path, stat.S_IMODE(current_stat.st_mode))
        os.replace(temporary_path, path)
        directory_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink()
            except FileNotFoundError:
                pass
    return backup.name


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config-dir", type=Path, default=DEFAULT_CONFIG_DIR)
    parser.add_argument("--apply", action="store_true", help="write config files and create backups")
    args = parser.parse_args()

    planned: list[tuple[Path, str, dict[str, int]]] = []
    for name in CONFIG_FILES:
        path = args.config_dir / name
        try:
            current = path.read_text(encoding="utf-8-sig")
            updated, summary = transform_config(name, current)
        except (OSError, ConfigError) as exc:
            print(f"ERROR {path}: {exc}")
            return 1
        planned.append((path, updated, summary))

    for path, updated, summary in planned:
        state = "already applied" if summary.get("already_applied") else "planned"
        print(f"{path.name}: {state}; {summary}")

    if not args.apply:
        print("Dry run only. Pass --apply to save changes and create per-file backups.")
        return 0

    for path, updated, summary in planned:
        if summary.get("already_applied"):
            continue
        backup = write_atomically(path, updated)
        print(f"Saved {path.name}; backup: {backup}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
