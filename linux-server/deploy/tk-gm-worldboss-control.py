#!/usr/bin/env python3
"""Narrow privileged editor for the three existing Baron schedules/rewards."""
from __future__ import annotations

import datetime as dt
import grp
import html
import json
import os
import pwd
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

CONFIG = Path("/opt/loltk/Server/servermanager/config/worldboss.xml")
ITEM_IDS = Path("/opt/loltk/linux-server/gm_web/item-ids.json")
SERVICE = "ttyx-wine-core.service"
VN_UTC_OFFSET_HOURS = 7
BOSS_IDS = {1, 2, 3, 6}
REWARD_TEMPLATE_IDS = {0, 1}
MAX_INPUT = 64 * 1024
MAX_AMOUNT = 2_147_483_647
MAX_STACK = 32_767
MAX_ITEM_ID = 65_535


class RequestError(Exception):
    pass


def reply(**value: object) -> None:
    sys.stdout.write(json.dumps(value, ensure_ascii=False, separators=(",", ":")))
    sys.stdout.write("\n")


def read_request() -> dict:
    raw = sys.stdin.buffer.read(MAX_INPUT + 1)
    if len(raw) > MAX_INPUT:
        raise RequestError("Request too large")
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RequestError("Invalid JSON") from exc
    if not isinstance(value, dict):
        raise RequestError("JSON object required")
    return value


def comment_ranges(text: str) -> list[tuple[int, int]]:
    return [(match.start(), match.end()) for match in re.finditer(r"<!--[\s\S]*?-->", text)]


def is_commented(offset: int, comments: list[tuple[int, int]]) -> bool:
    return any(start <= offset < end for start, end in comments)


def attr(tag: str, name: str) -> str | None:
    match = re.search(rf'(?<![\w:-]){re.escape(name)}="([^"]*)"', tag)
    return match.group(1) if match else None


def set_attr(tag: str, name: str, value: str) -> str:
    pattern = re.compile(rf'(?<![\w:-])({re.escape(name)}=")[^"]*(")')
    updated, count = pattern.subn(lambda match: match.group(1) + html.escape(value, quote=True) + match.group(2), tag, count=1)
    if count != 1:
        raise RequestError(f"Missing XML attribute {name}")
    return updated


def matching_tag(text: str, tag_name: str, key: str, value: str) -> re.Match[str]:
    comments = comment_ranges(text)
    pattern = re.compile(rf"<{re.escape(tag_name)}\b[^>]*>")
    matches = [match for match in pattern.finditer(text)
               if not is_commented(match.start(), comments) and attr(match.group(0), key) == value]
    if len(matches) != 1:
        raise RequestError(f"Expected one active {tag_name} {key}={value}")
    return matches[0]


def utc_to_vietnam_time(expression: str) -> str:
    match = re.fullmatch(r"h(\d{1,2});n(\d{1,2})", expression)
    if not match:
        raise RequestError("Baron time is not in the supported daily format")
    hour, minute = map(int, match.groups())
    if hour > 23 or minute > 59:
        raise RequestError("Baron time is outside the day")
    return f"{(hour + VN_UTC_OFFSET_HOURS) % 24:02d}:{minute:02d}"


def vietnam_time_to_utc(value: object) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
        raise RequestError("Enter a Vietnam time as HH:MM")
    hour, minute = map(int, value.split(":"))
    utc_hour = (hour - VN_UTC_OFFSET_HOURS) % 24
    return f"h{utc_hour:02d};n{minute:02d}"


def reward_rows(text: str, template_id: int) -> tuple[re.Match[str], list[dict]]:
    comments = comment_ranges(text)
    blocks = [match for match in re.finditer(r"<rewardtemplate\b[^>]*>[\s\S]*?</rewardtemplate>", text)
              if not is_commented(match.start(), comments)
              and attr(match.group(0).split(">", 1)[0] + ">", "id") == str(template_id)]
    if len(blocks) != 1:
        raise RequestError(f"Expected one active reward template {template_id}")
    block = blocks[0]
    comments = comment_ranges(block.group(0))
    rows: list[dict] = []
    for match in re.finditer(r"<r\b[^>]*>", block.group(0)):
        if is_commented(match.start(), comments):
            continue
        tag = match.group(0)
        rank = attr(tag, "rankrange")
        gold = attr(tag, "g0x")
        item_id = attr(tag, "g1x")
        quantity = attr(tag, "g1y")
        if (not rank or attr(tag, "g0") != "1" or attr(tag, "g1") != "7"
                or gold is None or item_id is None or quantity is None):
            raise RequestError(f"Reward template {template_id} contains an unsupported reward row")
        rows.append({"rankrange": rank, "gold": int(gold),
                     "item_id": int(item_id), "quantity": int(quantity)})
    if not rows:
        raise RequestError(f"Reward template {template_id} has no editable rows")
    if len({row["rankrange"] for row in rows}) != len(rows):
        raise RequestError(f"Reward template {template_id} has duplicate rank ranges")
    return block, rows


def read_configuration(text: str) -> dict:
    bosses = []
    for boss_id in sorted(BOSS_IDS):
        match = matching_tag(text, "worldboss", "id", str(boss_id))
        tag = match.group(0)
        opening = attr(tag, "opening_time")
        closing = attr(tag, "closing_time")
        if opening is None or closing is None:
            raise RequestError(f"Baron {boss_id} is missing its schedule")
        bosses.append({"id": boss_id, "open_time": utc_to_vietnam_time(opening),
                       "close_time": utc_to_vietnam_time(closing),
                       "name": "Người Đá Cổ Đại" if boss_id == 6 else f"Nashi Baron · độ khó {boss_id}"})
    templates = []
    for template_id in sorted(REWARD_TEMPLATE_IDS):
        _block, rows = reward_rows(text, template_id)
        templates.append({"id": template_id,
                          "label": "Thưởng xếp hạng" if template_id == 0 else "Thưởng khi hạ Baron",
                          "rows": rows})
    return {"ok": True, "timezone": "Asia/Ho_Chi_Minh (UTC+7)", "bosses": bosses,
            "templates": templates,
            "game_core_active": service_active()}


def load_item_ids() -> set[int]:
    try:
        values = json.loads(ITEM_IDS.read_text(encoding="utf-8"))
        ids = {int(value) for value in values}
    except (OSError, ValueError, TypeError) as exc:
        raise RequestError("Vietnamese item catalog is unavailable") from exc
    if not ids:
        raise RequestError("Vietnamese item catalog is empty")
    return ids


def service_active() -> bool:
    result = subprocess.run(["systemctl", "is-active", "--quiet", SERVICE],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            timeout=8, check=False)
    return result.returncode == 0


def save_atomically(text: str) -> str:
    current_stat = CONFIG.stat()
    ttyx_uid = pwd.getpwnam("ttyx").pw_uid
    ttyx_gid = grp.getgrnam("ttyx").gr_gid
    if current_stat.st_uid != ttyx_uid or current_stat.st_gid != ttyx_gid:
        raise RequestError("Worldboss config owner changed; refusing to write")
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    backup = CONFIG.with_name(CONFIG.name + ".bak-gm-" + stamp)
    shutil.copy2(CONFIG, backup)
    os.chown(backup, current_stat.st_uid, current_stat.st_gid)
    os.chmod(backup, stat.S_IMODE(current_stat.st_mode))
    temporary = CONFIG.with_name(CONFIG.name + ".tmp-gm-" + stamp)
    try:
        with temporary.open("xb") as stream:
            stream.write(text.encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        os.chown(temporary, current_stat.st_uid, current_stat.st_gid)
        os.chmod(temporary, stat.S_IMODE(current_stat.st_mode))
        os.replace(temporary, CONFIG)
        dir_fd = os.open(CONFIG.parent, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass
    return backup.name


def validate_reward_update(current: str, updates: object) -> dict[int, dict[str, dict]]:
    if not isinstance(updates, list) or len(updates) > 100:
        raise RequestError("Reward rows are invalid")
    allowed_items = load_item_ids()
    normalized: dict[int, dict[str, dict]] = {}
    for template_id in sorted(REWARD_TEMPLATE_IDS):
        _block, rows = reward_rows(current, template_id)
        normalized[template_id] = {row["rankrange"]: {} for row in rows}
    for row in updates:
        if not isinstance(row, dict):
            raise RequestError("Reward row is invalid")
        template_id = row.get("template_id")
        rank = row.get("rankrange")
        if (isinstance(template_id, bool) or not isinstance(template_id, int)
                or template_id not in normalized or not isinstance(rank, str)
                or rank not in normalized[template_id]
                or normalized[template_id][rank]):
            raise RequestError("Reward row does not match the configured rank bands")
        gold, item_id, quantity = row.get("gold"), row.get("item_id"), row.get("quantity")
        if (isinstance(gold, bool) or not isinstance(gold, int) or not 0 <= gold <= MAX_AMOUNT
                or isinstance(item_id, bool) or not isinstance(item_id, int)
                or not 0 <= item_id <= MAX_ITEM_ID or item_id not in allowed_items
                or isinstance(quantity, bool) or not isinstance(quantity, int) or not 1 <= quantity <= MAX_STACK):
            raise RequestError("Use a valid gold amount, item and quantity")
        normalized[template_id][rank] = {"gold": gold, "item_id": item_id, "quantity": quantity}
    if any(not value for template in normalized.values() for value in template.values()):
        raise RequestError("Include every configured rank band for both reward templates")
    if sum(len(value) for value in normalized.values()) != len(updates):
        raise RequestError("Reward rows contain duplicates")
    return normalized


def apply_reward_update(text: str, normalized: dict[int, dict[str, dict]]) -> str:
    for template_id, by_rank in normalized.items():
        block_match, _rows = reward_rows(text, template_id)
        block = block_match.group(0)
        comments = comment_ranges(block)
        updated_count = 0
        def update_row(match: re.Match[str]) -> str:
            nonlocal updated_count
            tag = match.group(0)
            if is_commented(match.start(), comments):
                return tag
            rank = attr(tag, "rankrange")
            values = by_rank.get(rank or "")
            if values is None:
                return tag
            updated_count += 1
            for key, value in (("g0x", values["gold"]),
                               ("g1x", values["item_id"]),
                               ("g1y", values["quantity"])):
                tag = set_attr(tag, key, str(value))
            return tag
        updated_block = re.sub(r"<r\b[^>]*>", update_row, block)
        if updated_count != len(by_rank):
            raise RequestError(f"Reward template {template_id} changed while applying edits")
        text = text[:block_match.start()] + updated_block + text[block_match.end():]
    return text


def update_schedule(text: str, boss_id: int, open_time: str, close_time: str) -> str:
    if isinstance(boss_id, bool) or not isinstance(boss_id, int) or boss_id not in BOSS_IDS:
        raise RequestError("Only configured world bosses can be edited")
    opening = vietnam_time_to_utc(open_time)
    closing = vietnam_time_to_utc(close_time)
    if close_time <= open_time or closing <= opening:
        raise RequestError("Keep the daily schedule within the same Vietnam and UTC day")
    match = matching_tag(text, "worldboss", "id", str(boss_id))
    tag = match.group(0)
    desc = f"Mỗi ngày {open_time}-{close_time} (giờ Việt Nam)"
    for key, value in (("opening_time", opening), ("closing_time", closing), ("desc", desc)):
        tag = set_attr(tag, key, value)
    return text[:match.start()] + tag + text[match.end():]


def restart_core() -> bool:
    try:
        restart = subprocess.run(["systemctl", "restart", SERVICE],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 timeout=120, check=False)
        return restart.returncode == 0 and service_active()
    except subprocess.TimeoutExpired:
        return False


def main() -> int:
    try:
        request = read_request()
        action = request.get("action")
        if action not in {"read", "update", "restart"}:
            raise RequestError("Unsupported action")
        text = CONFIG.read_bytes().decode("utf-8")
        if action == "read":
            reply(**read_configuration(text))
            return 0
        if action == "restart":
            active = restart_core()
            reply(ok=True, saved=False, game_core_active=active,
                  message="Đã khởi động lại game core." if active else "Yêu cầu khởi động lại chưa thành công.")
            return 0 if active else 1

        boss_id = request.get("boss_id")
        open_time = request.get("open_time")
        close_time = request.get("close_time")
        restart_now = request.get("restart_now")
        if not isinstance(restart_now, bool):
            raise RequestError("Restart choice must be explicit")
        if boss_id == 6:
            updated = text
        else:
            normalized = validate_reward_update(text, request.get("rewards"))
            updated = apply_reward_update(text, normalized)
        updated = update_schedule(updated, boss_id, open_time, close_time)
        # Re-parse the generated XML declarations before persisting.
        read_configuration(updated)
        backup = save_atomically(updated)
        if restart_now:
            active = restart_core()
            message = ("Đã lưu và khởi động lại game core." if active else
                       "Đã lưu cấu hình; game core chưa khởi động lại. Có thể bấm Áp dụng để thử lại.")
        else:
            active = service_active()
            message = "Đã lưu cấu hình. Cần khởi động lại game core để áp dụng."
        reply(ok=True, saved=True, backup=backup, restart_now=restart_now,
              game_core_active=active, message=message)
        return 0
    except RequestError as exc:
        reply(ok=False, message=str(exc))
        return 1
    except Exception as exc:  # Keep paths and exception details out of the admin response.
        reply(ok=False, message="Không đọc hoặc ghi được cấu hình world boss.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

