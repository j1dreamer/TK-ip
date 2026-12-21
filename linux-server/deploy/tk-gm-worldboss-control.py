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
from xml.etree import ElementTree

CONFIG_DIR = Path("/opt/loltk/Server/servermanager/config")
CONFIG = CONFIG_DIR / "worldboss.xml"
DROP_CONFIG = CONFIG_DIR / "drop.xml"
TURNTABLE_CONFIG = CONFIG_DIR / "turntable.xml"
TURNTABLE_ITEM_CONFIG = CONFIG_DIR / "turntableitem.xml"
ITEM_IDS = Path("/opt/loltk/linux-server/gm_web/item-ids.json")
ITEM_CATALOG = Path("/opt/loltk/linux-server/gm_web/item-catalog-vi.json")
HERO_CATALOG = Path("/opt/loltk/linux-server/gm_web/hero-catalog-vi.json")
SERVICE = "ttyx-wine-core.service"
VN_UTC_OFFSET_HOURS = 7
BOSS_IDS = {1, 2, 3, 6}
REWARD_TEMPLATE_IDS = {0, 1}
MAX_INPUT = 256 * 1024
MAX_AMOUNT = 2_147_483_647
MAX_STACK = 32_767
MAX_ITEM_ID = 65_535
MAX_POOL_ROWS = 512
CHEST_GROUP_IDS = set(range(10, 33))
CHEST_GROUP_CATEGORIES = {
    **{group_id: "friend" for group_id in (10, 17, 20)},
    **{group_id: "gold" for group_id in (11, 18, 21)},
}
LOOT_CATEGORY_LABELS = {
    "friend": "Rương tình bạn",
    "gold": "Rương vàng",
    "diamond": "Rương kim cương",
    "bronze": "Vòng quay đồng",
    "silver": "Vòng quay bạc",
    "activity": "Vòng quay sự kiện",
    "mixed": "Nhiều loại vòng quay",
    "other": "Vòng quay khác",
}
WHEEL_TABLE_CATEGORIES = {0: "bronze", 1: "silver", 4: "activity"}
LEGACY_LABEL_TRANSLATIONS = (
    ("卖钱专用", "Dùng để bán lấy vàng"),
    ("随机抽到紫色装备", "Ngẫu nhiên nhận trang bị tím"),
    ("随机抽到橙色装备卷轴", "Ngẫu nhiên nhận bản vẽ trang bị cam"),
    ("随机抽到橙色装备残卷", "Ngẫu nhiên nhận mảnh bản vẽ trang bị cam"),
    ("可顶替部分英雄魂石", "Có thể thay thế một phần mảnh tướng"),
    ("英雄升级专用", "Dùng để tăng kinh nghiệm tướng"),
    ("附魔专用", "Dùng để nâng cấp"),
    ("第3～n次", "từ lần 3"), ("第3-n次", "từ lần 3"),
    ("前10次", "10 lần đầu"), ("前3次", "3 lần đầu"),
    ("第2次", "lần 2"), ("第1次", "lần 1"),
    ("10连抽", "rút 10 lần"), ("首次抽取", "lần rút đầu"),
    ("免费", "miễn phí "), ("必掉英雄", "bảo đảm nhận tướng"),
    ("必得道具", "bảo đảm nhận vật phẩm"), ("显示组", "nhóm hiển thị"),
    ("普通抽", "rút thường"), ("抽", "rút"), ("青铜", "Đồng · "),
    ("白银", "Bạc · "), ("黄金", "Vàng · "), ("友情", "Tình bạn · "),
    ("金币", "Vàng · "), ("钻石", "Kim cương · "),
    ("充值玩家", "Người chơi đã nạp · "),
    ("非充值", "Người chơi chưa nạp · "), ("第", "lần "), ("次组", ""),
    ("组", "nhóm"),
)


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


def wheel_window_open(value: str) -> bool | None:
    parts = value.split()
    if len(parts) != 4:
        return None
    try:
        opening = dt.datetime.strptime(" ".join(parts[:2]), "%Y/%m/%d %H:%M:%S")
        closing = dt.datetime.strptime(" ".join(parts[2:]), "%Y/%m/%d %H:%M:%S")
    except ValueError:
        return None
    opening = opening.replace(tzinfo=dt.timezone.utc)
    closing = closing.replace(tzinfo=dt.timezone.utc)
    now = dt.datetime.now(dt.timezone.utc)
    return opening <= now <= closing


def wheel_window_to_vietnam(value: str) -> str:
    """Convert the game's UTC wheel window to the Vietnam-time admin display."""
    parts = value.split()
    if len(parts) != 4:
        return value
    try:
        opening = dt.datetime.strptime(" ".join(parts[:2]), "%Y/%m/%d %H:%M:%S")
        closing = dt.datetime.strptime(" ".join(parts[2:]), "%Y/%m/%d %H:%M:%S")
    except ValueError:
        return value
    offset = dt.timedelta(hours=VN_UTC_OFFSET_HOURS)
    return f"{(opening + offset):%Y/%m/%d %H:%M:%S} {(closing + offset):%Y/%m/%d %H:%M:%S}"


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
        bonus_rewards = []
        for index in range(2, 12):
            reward_type = attr(tag, f"g{index}")
            if reward_type is None:
                continue
            reward_x = attr(tag, f"g{index}x")
            reward_y = attr(tag, f"g{index}y")
            if reward_x is None or reward_y is None:
                raise RequestError(f"Reward template {template_id} contains an incomplete bonus reward")
            bonus_rewards.append({"type": int(reward_type), "x": int(reward_x), "y": int(reward_y)})
        rows.append({"rankrange": rank, "gold": int(gold),
                     "item_id": int(item_id), "quantity": int(quantity),
                     "bonus_rewards": bonus_rewards})
    if not rows:
        raise RequestError(f"Reward template {template_id} has no editable rows")
    if len({row["rankrange"] for row in rows}) != len(rows):
        raise RequestError(f"Reward template {template_id} has duplicate rank ranges")
    return block, rows


def read_only_reward_rows(text: str, template_id: int, item_names: dict[int, str]) -> list[dict]:
    comments = comment_ranges(text)
    blocks = [match for match in re.finditer(r"<rewardtemplate\b[^>]*>[\s\S]*?</rewardtemplate>", text)
              if not is_commented(match.start(), comments)
              and attr(match.group(0).split(">", 1)[0] + ">", "id") == str(template_id)]
    if len(blocks) != 1:
        raise RequestError(f"Expected one active reward template {template_id}")
    block = blocks[0].group(0)
    block_comments = comment_ranges(block)
    rows = []
    for match in re.finditer(r"<r\b[^>]*>", block):
        if is_commented(match.start(), block_comments):
            continue
        tag = match.group(0)
        rank = attr(tag, "rankrange")
        if not rank:
            raise RequestError(f"Reward template {template_id} contains a row without a rank range")
        display_rewards = []
        for index in range(12):
            reward_type = attr(tag, f"g{index}")
            if reward_type is None:
                continue
            reward_x = attr(tag, f"g{index}x")
            reward_y = attr(tag, f"g{index}y")
            if reward_type == "1" and reward_x is not None:
                display_rewards.append({"label": f"Vàng × {int(reward_x):,}"})
            elif reward_type == "7" and reward_x is not None and reward_y is not None:
                name = item_names.get(int(reward_x), f"Vật phẩm #{reward_x}")
                display_rewards.append({"label": f"{name} × {int(reward_y)}"})
            elif reward_type == "43" and reward_x is not None and reward_y is not None:
                display_rewards.append({"label": f"Lượt quay loại {int(reward_x)} × {int(reward_y)}"})
            else:
                value = f" · mã {reward_x}" if reward_x is not None else ""
                amount = f" × {reward_y}" if reward_y is not None else ""
                display_rewards.append({"label": f"Quà loại {reward_type}{value}{amount}"})
        if not display_rewards:
            raise RequestError(f"Reward template {template_id} contains an empty reward row")
        rows.append({"rankrange": rank, "display_rewards": display_rewards})
    if not rows:
        raise RequestError(f"Reward template {template_id} has no displayable rows")
    return rows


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
    try:
        item_names = {
            int(item_id): str(item.get("name") or f"Vật phẩm #{item_id}")
            for item_id, item in json.loads(ITEM_CATALOG.read_text(encoding="utf-8")).items()
        }
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        raise RequestError("Vietnamese item catalog is unavailable") from exc
    templates = []
    for template_id in sorted(REWARD_TEMPLATE_IDS):
        _block, rows = reward_rows(text, template_id)
        for row in rows:
            row["item_name"] = item_names.get(row["item_id"], f"Vật phẩm #{row['item_id']}")
            for bonus in row["bonus_rewards"]:
                if bonus["type"] == 7:
                    bonus["item_name"] = item_names.get(bonus["x"], f"Vật phẩm #{bonus['x']}")
                elif bonus["type"] == 43:
                    bonus["label"] = f"Lượt quay loại {bonus['x']} × {bonus['y']}"
                else:
                    bonus["label"] = f"Quà loại {bonus['type']} · mã {bonus['x']} × {bonus['y']}"
        templates.append({"id": template_id,
                          "label": ("Baron chưa bị hạ · mẫu quà #0" if template_id == 0
                                    else "Baron bị hạ · mẫu quà #1"),
                          "description": ("Nhánh thưởng khi Baron còn sống; mỗi dòng áp dụng theo hạng gây sát thương."
                                          if template_id == 0 else
                                          "Nhánh thưởng sau khi Baron chết; mỗi dòng áp dụng theo hạng gây sát thương."),
                          "editable": True,
                          "rows": rows})
    for template_id in (6, 7):
        rows = read_only_reward_rows(text, template_id, item_names)
        templates.append({"id": template_id,
                          "label": ("Người Đá chưa bị hạ · mẫu quà #6" if template_id == 6
                                    else "Người Đá bị hạ · mẫu quà #7"),
                          "description": ("Nhánh thưởng khi Người Đá còn sống; mỗi dòng áp dụng theo hạng gây sát thương."
                                          if template_id == 6 else
                                          "Nhánh thưởng sau khi Người Đá chết; mỗi dòng áp dụng theo hạng gây sát thương."),
                          "editable": False,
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


def load_hero_ids() -> set[int]:
    try:
        values = json.loads(HERO_CATALOG.read_text(encoding="utf-8"))
        ids = {int(hero["id"]) for hero in values
               if isinstance(hero, dict) and isinstance(hero.get("id"), int)}
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise RequestError("Vietnamese hero catalog is unavailable") from exc
    if not ids:
        raise RequestError("Vietnamese hero catalog is empty")
    return ids


def service_active() -> bool:
    result = subprocess.run(["systemctl", "is-active", "--quiet", SERVICE],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            timeout=8, check=False)
    return result.returncode == 0


def save_atomically(path: Path, text: str) -> str:
    current_stat = path.stat()
    ttyx_uid = pwd.getpwnam("ttyx").pw_uid
    ttyx_gid = grp.getgrnam("ttyx").gr_gid
    if current_stat.st_uid != ttyx_uid or current_stat.st_gid != ttyx_gid:
        raise RequestError("Config owner changed; refusing to write")
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    backup = path.with_name(path.name + ".bak-gm-" + stamp)
    shutil.copy2(path, backup)
    os.chown(backup, current_stat.st_uid, current_stat.st_gid)
    os.chmod(backup, stat.S_IMODE(current_stat.st_mode))
    temporary = path.with_name(path.name + ".tmp-gm-" + stamp)
    try:
        with temporary.open("xb") as stream:
            stream.write(text.encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        os.chown(temporary, current_stat.st_uid, current_stat.st_gid)
        os.chmod(temporary, stat.S_IMODE(current_stat.st_mode))
        os.replace(temporary, path)
        dir_fd = os.open(path.parent, os.O_RDONLY)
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
    # The game stores a UTC daily window; its Vietnam-time display may cross midnight.
    if closing <= opening:
        raise RequestError("The converted schedule must stay within one UTC day")
    match = matching_tag(text, "worldboss", "id", str(boss_id))
    tag = match.group(0)
    desc = f"Mỗi ngày {open_time}-{close_time} (giờ Việt Nam)"
    for key, value in (("opening_time", opening), ("closing_time", closing), ("desc", desc)):
        tag = set_attr(tag, key, value)
    return text[:match.start()] + tag + text[match.end():]


def active_group_matches(text: str) -> list[re.Match[str]]:
    comments = comment_ranges(text)
    return [match for match in re.finditer(r"<a\b[^>]*>[\s\S]*?</a>", text)
            if not is_commented(match.start(), comments)]


def group_match(text: str, group_id: int) -> re.Match[str]:
    matches = [match for match in active_group_matches(text)
               if attr(match.group(0).split(">", 1)[0] + ">", "id") == str(group_id)]
    if len(matches) != 1:
        raise RequestError(f"Expected one active drop group {group_id}")
    return matches[0]


def group_label(block: str, fallback: str) -> str:
    for comment in re.findall(r"<!--[\s\S]*?-->", block):
        value = re.sub(r"^<!--|-->$", "", comment).strip()
        value = " ".join(value.split())
        if value:
            return translate_legacy_label(value)[:120]
    return fallback


def translate_legacy_label(value: str) -> str:
    translated = value
    for source, target in LEGACY_LABEL_TRANSLATIONS:
        translated = translated.replace(source, target)
    return " ".join(translated.split())


def indexed_group_rows(block: str) -> tuple[list[dict], str | None]:
    """Read rows for indexing without applying the editor's safe row limit."""
    comments = comment_ranges(block)
    rows = []
    for match in re.finditer(r"<drop\b[^>]*>", block):
        if is_commented(match.start(), comments):
            continue
        tag = match.group(0)
        rate, kind, value = attr(tag, "rate"), attr(tag, "t"), attr(tag, "x")
        if rate is None or kind is None or value is None:
            raise RequestError("A drop row is missing rate, type or value")
        try:
            rows.append({"rate": int(rate), "type": int(kind), "x": int(value),
                         "y": int(attr(tag, "y")) if attr(tag, "y") is not None else None,
                         "icon": int(attr(tag, "icon")) if attr(tag, "icon") is not None else None,
                         "desc": translate_legacy_label(attr(tag, "desc") or "") or None})
        except ValueError as exc:
            return rows, "A drop row contains a non-numeric value"
    if not rows:
        return rows, "Drop group has no rows"
    if len(rows) > MAX_POOL_ROWS:
        return rows, "Group exceeds the safe editor row limit"
    return rows, None


def safe_indexed_group_rows(block: str) -> tuple[list[dict], str | None]:
    try:
        return indexed_group_rows(block)
    except RequestError as exc:
        return [], str(exc)


def group_rows(block: str) -> list[dict]:
    rows, issue = indexed_group_rows(block)
    if issue == "Drop group has no rows":
        raise RequestError(issue)
    if issue == "Group exceeds the safe editor row limit":
        raise RequestError("Drop group has too many rows to edit safely")
    if issue:
        raise RequestError(issue)
    return rows


def group_row_count(block: str) -> int:
    comments = comment_ranges(block)
    return sum(1 for match in re.finditer(r"<drop\b[^>]*>", block)
               if not is_commented(match.start(), comments))


def wheel_category(table_ids: list[int] | set[int]) -> str:
    categories = {WHEEL_TABLE_CATEGORIES.get(table_id, "other") for table_id in table_ids}
    if not categories:
        return "other"
    if len(categories) == 1:
        return next(iter(categories))
    return "mixed"


def turntable_references(turntable_text: str) -> tuple[dict[int, dict], set[int], set[int]]:
    comments = comment_ranges(turntable_text)
    tables: dict[int, dict] = {}
    display_ids: set[int] = set()
    pool_ids: set[int] = set()
    for match in re.finditer(r"<tb\b[^>]*>", turntable_text):
        if is_commented(match.start(), comments):
            continue
        tag = match.group(0)
        raw_id = attr(tag, "id")
        if raw_id is None or not raw_id.isdigit():
            raise RequestError("A turntable entry has an invalid id")
        table_id = int(raw_id)
        display = attr(tag, "dg")
        if display is None or not display.isdigit():
            raise RequestError(f"Turntable {table_id} is missing its display group")
        display_id = int(display)
        display_ids.add(display_id)
        pools = []
        pools_by_mode = {}
        for key in ("dg1", "dg2", "dg3", "dg4", "dgjp1", "dgjp2", "dgjp3", "dgjp4"):
            value = attr(tag, key)
            if value is not None:
                if not value.isdigit():
                    raise RequestError(f"Turntable {table_id} has an invalid {key} group")
                pool_id = int(value)
                pools.append(pool_id)
                pools_by_mode[key] = pool_id
                pool_ids.add(pool_id)
        raw_level = attr(tag, "lv")
        raw_cost_type = attr(tag, "cost")
        raw_cost = attr(tag, "costx")
        if (raw_level is None or not raw_level.isdigit() or raw_cost_type is None
                or not raw_cost_type.isdigit() or raw_cost is None or not raw_cost.isdigit()):
            raise RequestError(f"Turntable {table_id} has invalid level or spin cost")
        raw_jackpot_enabled = attr(tag, "jpenable")
        raw_countcut = attr(tag, "countcut") or ""
        if raw_jackpot_enabled not in {"0", "1"}:
            raise RequestError(f"Turntable {table_id} has an invalid jackpot setting")
        count_cut = raw_countcut.split(",") if raw_countcut else []
        if any(not value.isdigit() or int(value) < 1 for value in count_cut):
            raise RequestError(f"Turntable {table_id} has invalid draw-count thresholds")
        tables[table_id] = {
            "id": table_id, "display_group": display_id, "pool_groups": pools,
            "pools_by_mode": pools_by_mode,
            "time_window_utc": attr(tag, "time") or "",
            "time_window": wheel_window_to_vietnam(attr(tag, "time") or ""),
            "showtime_window": attr(tag, "showtime") or "",
            "min_level": int(raw_level), "cost_type": int(raw_cost_type),
            "cost": int(raw_cost),
            "count_cut": [int(value) for value in count_cut],
            "jackpot_enabled": raw_jackpot_enabled == "1",
        }
    if not tables:
        raise RequestError("No active turntable definitions were found")
    return tables, display_ids, pool_ids


def loot_index() -> dict:
    drop_text = DROP_CONFIG.read_bytes().decode("utf-8")
    wheel_text = TURNTABLE_ITEM_CONFIG.read_bytes().decode("utf-8")
    turntable_text = TURNTABLE_CONFIG.read_bytes().decode("utf-8")
    ElementTree.fromstring(drop_text)
    ElementTree.fromstring(wheel_text)
    ElementTree.fromstring(turntable_text)

    chest_groups = []
    drop_ids = {int(attr(match.group(0).split(">", 1)[0] + ">", "id"))
                for match in active_group_matches(drop_text)
                if (attr(match.group(0).split(">", 1)[0] + ">", "id") or "").isdigit()}
    for group_id in sorted(CHEST_GROUP_IDS & drop_ids):
        block = group_match(drop_text, group_id).group(0)
        rows, issue = safe_indexed_group_rows(block)
        category = CHEST_GROUP_CATEGORIES.get(group_id, "diamond")
        category_label = LOOT_CATEGORY_LABELS[category]
        comment = group_label(block, "")
        label = f"{category_label} · nhóm {group_id}"
        if comment:
            label += f" · {comment}"
        row_count = group_row_count(block)
        # One oversized or malformed chest group should not hide all the other
        # groups. Keep it visible in the index, but never offer unsafe edits.
        rate_total = sum(row["rate"] for row in rows)
        chest_groups.append({"file": "drop", "id": group_id, "label": label[:180],
                             "row_count": row_count, "rate_total": rate_total,
                             "role": "chest", "category": category,
                             "category_label": category_label,
                             "editable": issue is None,
                             "edit_reason": issue or ""})

    tables, display_ids, pool_ids = turntable_references(turntable_text)
    wheel_ids = {int(attr(match.group(0).split(">", 1)[0] + ">", "id"))
                 for match in active_group_matches(wheel_text)
                 if (attr(match.group(0).split(">", 1)[0] + ">", "id") or "").isdigit()}
    if not (display_ids | pool_ids).issubset(wheel_ids):
        raise RequestError("Turntable config points to a missing reward group")

    display_labels: dict[int, str] = {}
    group_context: dict[int, set[int]] = {}
    for table_id, table in tables.items():
        display = table["display_group"]
        display_block = group_match(wheel_text, display).group(0)
        group_name = group_label(display_block, f"Nhóm hiển thị {display}")
        category = WHEEL_TABLE_CATEGORIES.get(table_id, "other")
        category_label = LOOT_CATEGORY_LABELS[category]
        table["label"] = group_name
        table["category"] = category
        table["category_label"] = category_label
        pending = [display, *table["pool_groups"]]
        seen: set[int] = set()
        while pending:
            group_id = pending.pop()
            if group_id in seen:
                continue
            seen.add(group_id)
            group_context.setdefault(group_id, set()).add(table_id)
            try:
                nested_block = group_match(wheel_text, group_id).group(0)
                nested_rows, _issue = indexed_group_rows(nested_block)
            except RequestError:
                # Do not make one malformed reward group take down the index.
                continue
            for row in nested_rows:
                if row["type"] == 34 and row["x"] in wheel_ids and row["x"] not in seen:
                    pending.append(row["x"])

        display_rows, _display_issue = safe_indexed_group_rows(display_block)
        for row in display_rows:
            if row["type"] == 34 and row["x"] in wheel_ids and row.get("desc"):
                display_labels.setdefault(row["x"], row["desc"][:120])

    reachable = set(group_context)

    wheel_groups = []
    for group_id in sorted(reachable):
        block = group_match(wheel_text, group_id).group(0)
        rows, issue = safe_indexed_group_rows(block)
        row_count = group_row_count(block)
        table_ids = sorted(group_context.get(group_id, set()))
        category = wheel_category(table_ids)
        category_label = LOOT_CATEGORY_LABELS[category]
        if group_id in display_ids:
            role = "display"
            title = f"{category_label} · hiển thị nhóm {group_id}"
            windows = [tables[table_id]["time_window"] for table_id in table_ids
                       if tables[table_id]["time_window"]]
            if windows:
                title += f" · lịch {windows[0]}"
        elif group_id in pool_ids:
            role = "pool"
            title = f"{category_label} · nhóm xác suất {group_id}"
            windows = [tables[table_id]["time_window"] for table_id in table_ids
                       if tables[table_id]["time_window"]]
            if windows:
                title += f" · lịch {windows[0]}"
        else:
            role = "reward"
            title = f"{category_label} · phần thưởng nhóm {group_id}"
            if group_id in display_labels:
                title += f" · {display_labels[group_id]}"
        comment = group_label(block, "")
        if comment and role != "reward":
            title += f" · {comment}"
        wheel_groups.append({"file": "turntableitem", "id": group_id,
                             "label": title[:180], "row_count": row_count,
                             "rate_total": sum(row["rate"] for row in rows),
                             "role": role, "editable": issue is None,
                             "edit_reason": issue or "", "table_ids": table_ids,
                             "category": category, "category_label": category_label})

    wheel_tables = [{"id": table_id, "category": table["category"],
                     "category_label": table["category_label"],
                     "label": f"{table['category_label']} · vòng {table_id} · {table['label']}" +
                     (f" · lịch {table['time_window']}" if table["time_window"] else ""),
                     "min_level": table["min_level"],
                     "free_spin_pool_group": table["pools_by_mode"].get("dg1"),
                     "diamond_pool_groups": [table["pools_by_mode"][key]
                                              for key in ("dg2", "dg3", "dg4")
                                              if key in table["pools_by_mode"]],
                     "diamond_cost_per_draw": table["cost"] if table["cost_type"] == 4 else None,
                     "diamond_cost_x10": table["cost"] * 10 if table["cost_type"] == 4 else None,
                     "count_cut": table["count_cut"],
                     "jackpot_enabled": table["jackpot_enabled"],
                     "jackpot_pool_groups": [table["pools_by_mode"][key]
                                             for key in ("dgjp1", "dgjp2", "dgjp3", "dgjp4")
                                             if key in table["pools_by_mode"]],
                     "time_window": table["time_window"],
                     "showtime_window": table["showtime_window"],
                     "wheel_open": wheel_window_open(table["time_window_utc"])}
                    for table_id, table in sorted(tables.items())]
    return {"ok": True, "chest_groups": chest_groups,
            "wheel_groups": wheel_groups, "wheel_tables": wheel_tables,
            "game_core_active": service_active()}


def allowed_loot_group(file_key: object, group_id: object) -> tuple[Path, str, str]:
    if isinstance(group_id, bool) or not isinstance(group_id, int):
        raise RequestError("Select a valid reward group")
    if file_key == "drop":
        if group_id not in CHEST_GROUP_IDS:
            raise RequestError("Only the configured chest draw groups can be edited")
        path = DROP_CONFIG
        text = path.read_bytes().decode("utf-8")
        if not any(int(attr(m.group(0).split(">", 1)[0] + ">", "id")) == group_id
                   for m in active_group_matches(text)
                   if (attr(m.group(0).split(">", 1)[0] + ">", "id") or "").isdigit()):
            raise RequestError("That chest group is not active")
        return path, text, "chest"
    if file_key == "turntableitem":
        index = loot_index()
        group = next((item for item in index["wheel_groups"] if item["id"] == group_id), None)
        if group is None:
            raise RequestError("That wheel reward group is not connected to a configured wheel")
        return TURNTABLE_ITEM_CONFIG, TURNTABLE_ITEM_CONFIG.read_bytes().decode("utf-8"), group["role"]
    raise RequestError("Select a supported loot config")


def loot_group_read(file_key: object, group_id: object) -> dict:
    path, text, role = allowed_loot_group(file_key, group_id)
    block = group_match(text, int(group_id)).group(0)
    label = group_label(block, f"Nhóm {group_id}")
    if file_key == "turntableitem":
        meta = next((item for item in loot_index()["wheel_groups"]
                     if item["id"] == int(group_id)), None)
        if meta is not None:
            label = meta["label"]
    return {"ok": True, "file": file_key, "id": int(group_id),
            "label": label, "role": role,
            "rows": group_rows(block),
            "rate_total": sum(row["rate"] for row in group_rows(block)),
            "game_core_active": service_active()}


def validate_loot_update(file_key: object, group_id: object, updates: object) -> tuple[Path, str, str, list[dict]]:
    path, current, role = allowed_loot_group(file_key, group_id)
    block = group_match(current, int(group_id)).group(0)
    original = group_rows(block)
    if not isinstance(updates, list) or len(updates) != len(original):
        raise RequestError("Keep every configured row in the selected reward group")
    if len(updates) > MAX_POOL_ROWS:
        raise RequestError("Reward group contains too many rows to edit")
    normalized = []
    seen = set()
    item_ids = None
    hero_ids = None
    for entry in updates:
        if not isinstance(entry, dict):
            raise RequestError("Reward row is invalid")
        index = entry.get("index")
        if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(original) or index in seen:
            raise RequestError("Reward row index is invalid or repeated")
        seen.add(index)
        before = original[index]
        if role == "display":
            if (entry.get("rate") != before["rate"] or entry.get("type") != before["type"]
                    or entry.get("x") != before["x"] or entry.get("y") != before["y"]):
                raise RequestError("Display-only wheel rows cannot change their prize or rate")
            icon = entry.get("icon")
            desc = entry.get("desc")
            if (isinstance(icon, bool) or not isinstance(icon, int) or not 0 <= icon <= MAX_ITEM_ID
                    or not isinstance(desc, str) or len(desc) > 120 or any(ord(ch) < 32 for ch in desc)):
                raise RequestError("Enter a valid wheel icon and description")
            normalized.append({"index": index, "icon": icon, "desc": desc})
            continue

        rate, value, kind = entry.get("rate"), entry.get("x"), entry.get("type")
        if kind != before["type"]:
            raise RequestError("Reward type cannot be changed in place")
        if (isinstance(rate, bool) or not isinstance(rate, int) or not 0 <= rate <= MAX_AMOUNT
                or isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_AMOUNT):
            raise RequestError("Rate and reward value must be valid non-negative numbers")
        if kind == 7:
            if item_ids is None:
                item_ids = load_item_ids()
            if value not in item_ids:
                raise RequestError("Choose an item from the game item catalog")
        elif kind == 8:
            if hero_ids is None:
                hero_ids = load_hero_ids()
            if value not in hero_ids:
                raise RequestError("Choose a hero from the game hero catalog")
        if before["y"] is None:
            if entry.get("y") is not None:
                raise RequestError("This reward type has no quantity field")
            quantity = None
        else:
            quantity = entry.get("y")
            if (isinstance(quantity, bool) or not isinstance(quantity, int)
                    or not 0 <= quantity <= MAX_AMOUNT):
                raise RequestError("Quantity or level is invalid")
            if kind == 7 and not 1 <= quantity <= MAX_STACK:
                raise RequestError("Item quantity must be from 1 to 32767")
        if kind == 34:
            try:
                group_match(current, value)
            except RequestError as exc:
                raise RequestError("Nested reward group must exist in the selected config") from exc
        normalized.append({"index": index, "rate": rate, "type": kind,
                           "x": value, "y": quantity})
    if seen != set(range(len(original))):
        raise RequestError("Include each existing reward row exactly once")
    if role != "display" and sum(row["rate"] for row in normalized) != sum(row["rate"] for row in original):
        raise RequestError("Keep the group's total rate unchanged when redistributing chances")
    return path, current, role, normalized


def apply_loot_update(current: str, group_id: int, role: str, updates: list[dict]) -> str:
    match = group_match(current, group_id)
    block = match.group(0)
    comments = comment_ranges(block)
    index = 0

    def update_row(row_match: re.Match[str]) -> str:
        nonlocal index
        if is_commented(row_match.start(), comments):
            return row_match.group(0)
        if index >= len(updates):
            raise RequestError("Reward group changed while applying edits")
        values = updates[index]
        tag = row_match.group(0)
        index += 1
        if role == "display":
            tag = set_attr(tag, "icon", str(values["icon"]))
            return set_attr(tag, "desc", values["desc"])
        tag = set_attr(tag, "rate", str(values["rate"]))
        tag = set_attr(tag, "x", str(values["x"]))
        if values["y"] is not None:
            tag = set_attr(tag, "y", str(values["y"]))
        return tag

    updated = re.sub(r"<drop\b[^>]*>", update_row, block)
    if index != len(updates):
        raise RequestError("Reward group changed while applying edits")
    result = current[:match.start()] + updated + current[match.end():]
    try:
        ElementTree.fromstring(result)
    except ElementTree.ParseError as exc:
        raise RequestError("Generated reward XML is invalid") from exc
    return result


def update_loot(request: dict) -> dict:
    file_key = request.get("file")
    group_id = request.get("group_id")
    restart_now = request.get("restart_now")
    if not isinstance(restart_now, bool):
        raise RequestError("Restart choice must be explicit")
    path, current, role, normalized = validate_loot_update(
        file_key, group_id, request.get("rows"))
    updated = apply_loot_update(current, int(group_id), role, normalized)
    backup = save_atomically(path, updated)
    if restart_now:
        active = restart_core()
        message = ("Đã lưu và khởi động lại game core." if active else
                   "Đã lưu cấu hình; game core chưa khởi động lại. Có thể bấm Áp dụng để thử lại.")
    else:
        active = service_active()
        message = "Đã lưu cấu hình. Cần khởi động lại game core để áp dụng."
    return {"ok": True, "saved": True, "backup": backup,
            "restart_now": restart_now, "game_core_active": active,
            "message": message}


def reachable_group_data(text: str, roots: set[int], excluded: set[int] | None = None) -> dict[int, tuple[list[dict], str | None]]:
    """Read each active group reachable through t=34 once, keeping unsafe groups visible."""
    excluded = excluded or set()
    active_ids = set()
    for match in active_group_matches(text):
        raw_id = attr(match.group(0).split(">", 1)[0] + ">", "id")
        if raw_id and raw_id.isdigit():
            active_ids.add(int(raw_id))
    missing = (roots - excluded) - active_ids
    if missing:
        raise RequestError("A configured reward pool points to a missing group")
    pending = sorted(roots - excluded, reverse=True)
    groups: dict[int, tuple[list[dict], str | None]] = {}
    while pending:
        group_id = pending.pop()
        if group_id in groups or group_id in excluded:
            continue
        block = group_match(text, group_id).group(0)
        rows, issue = safe_indexed_group_rows(block)
        groups[group_id] = (rows, issue)
        # Oversized groups still return parsed rows, so their nested groups can
        # be reported too. Malformed groups are skipped safely.
        for row in rows:
            child_id = row["x"]
            if row["type"] == 34 and child_id in active_ids and child_id not in excluded:
                if child_id not in groups:
                    pending.append(child_id)
    return groups


def allocate_weighted_rate(total: int, weights: list[tuple[int, int]]) -> dict[int, int]:
    """Allocate an integer total proportionally, using row order to break ties."""
    weight_total = sum(weight for _index, weight in weights)
    if total < 0 or weight_total <= 0:
        raise RequestError("A reward group has no positive rate to redistribute")
    result: dict[int, int] = {}
    remainders = []
    for index, weight in weights:
        value, remainder = divmod(total * weight, weight_total)
        result[index] = value
        remainders.append((remainder, index))
    remaining = total - sum(result.values())
    for _remainder, index in sorted(remainders, key=lambda pair: (-pair[0], pair[1]))[:remaining]:
        result[index] += 1
    return result


def halve_hero_rates(text: str, groups: dict[int, tuple[list[dict], str | None]],
                     file_key: str) -> tuple[str, list[dict], list[dict]]:
    new_rates: dict[int, list[int]] = {}
    changed = []
    skipped = []
    for group_id, (rows, issue) in sorted(groups.items()):
        hero_indexes = [index for index, row in enumerate(rows) if row["type"] == 8]
        if not hero_indexes:
            if issue:
                skipped.append({"file": file_key, "id": group_id, "reason": issue})
            continue
        if issue:
            skipped.append({"file": file_key, "id": group_id, "reason": issue})
            continue
        if any(not 0 <= row["rate"] <= MAX_AMOUNT for row in rows):
            skipped.append({"file": file_key, "id": group_id,
                            "reason": "A reward rate is outside the safe range"})
            continue
        hero_total = sum(rows[index]["rate"] for index in hero_indexes)
        nonhero_indexes = [index for index, row in enumerate(rows) if row["type"] != 8]
        nonhero_weights = [(index, rows[index]["rate"]) for index in nonhero_indexes]
        if hero_total <= 0:
            skipped.append({"file": file_key, "id": group_id,
                            "reason": "Hero reward rows have no positive rate"})
            continue
        nonhero_total = sum(weight for _index, weight in nonhero_weights)
        if nonhero_total <= 0:
            skipped.append({"file": file_key, "id": group_id,
                            "reason": "No positive non-hero rate is available for redistribution"})
            continue

        # Keep the closest whole-number half (rounding up); move the rest to
        # non-hero rows in proportion to their existing rates.
        new_hero_total = (hero_total + 1) // 2
        removed = hero_total - new_hero_total
        updated = [row["rate"] for row in rows]
        updated_hero = allocate_weighted_rate(
            new_hero_total, [(index, rows[index]["rate"]) for index in hero_indexes])
        updated_nonhero = allocate_weighted_rate(
            nonhero_total + removed, nonhero_weights)
        for index, rate in updated_hero.items():
            updated[index] = rate
        for index, rate in updated_nonhero.items():
            updated[index] = rate
        if any(rate > MAX_AMOUNT for rate in updated):
            skipped.append({"file": file_key, "id": group_id,
                            "reason": "Redistribution would exceed the safe row-rate limit"})
            continue
        old_total = sum(row["rate"] for row in rows)
        if sum(updated) != old_total:
            raise RequestError("Internal rate redistribution did not preserve the pool total")
        new_rates[group_id] = updated
        changed.append({"file": file_key, "id": group_id, "hero_rows": len(hero_indexes),
                        "old_hero_rate": hero_total, "new_hero_rate": new_hero_total,
                        "rate_total": old_total})

    if not new_rates:
        return text, changed, skipped

    replacements = []
    for group_id, rates in new_rates.items():
        match = group_match(text, group_id)
        block = match.group(0)
        comments = comment_ranges(block)
        index = 0

        def update_row(row_match: re.Match[str]) -> str:
            nonlocal index
            if is_commented(row_match.start(), comments):
                return row_match.group(0)
            if index >= len(rates):
                raise RequestError("Reward group changed while applying the rate reduction")
            tag = set_attr(row_match.group(0), "rate", str(rates[index]))
            index += 1
            return tag

        updated_block = re.sub(r"<drop\b[^>]*>", update_row, block)
        if index != len(rates):
            raise RequestError("Reward group changed while applying the rate reduction")
        replacements.append((match.start(), match.end(), updated_block))
    updated_text = text
    for start, end, replacement in sorted(replacements, reverse=True):
        updated_text = updated_text[:start] + replacement + updated_text[end:]
    try:
        ElementTree.fromstring(updated_text)
    except ElementTree.ParseError as exc:
        raise RequestError("Generated reward XML is invalid") from exc
    return updated_text, changed, skipped


def update_hero_rates(request: dict) -> dict:
    restart_now = request.get("restart_now")
    if not isinstance(restart_now, bool):
        raise RequestError("Restart choice must be explicit")
    preview_only = request.get("preview_only", False)
    if not isinstance(preview_only, bool):
        raise RequestError("Preview choice must be explicit")
    if preview_only and restart_now:
        raise RequestError("Preview cannot restart the game core")

    drop_text = DROP_CONFIG.read_bytes().decode("utf-8")
    wheel_text = TURNTABLE_ITEM_CONFIG.read_bytes().decode("utf-8")
    turntable_text = TURNTABLE_CONFIG.read_bytes().decode("utf-8")
    ElementTree.fromstring(drop_text)
    ElementTree.fromstring(wheel_text)
    ElementTree.fromstring(turntable_text)

    drop_group_ids = {int(attr(match.group(0).split(">", 1)[0] + ">", "id"))
                      for match in active_group_matches(drop_text)
                      if (attr(match.group(0).split(">", 1)[0] + ">", "id") or "").isdigit()
                      and int(attr(match.group(0).split(">", 1)[0] + ">", "id")) in CHEST_GROUP_IDS}
    _tables, display_ids, pool_ids = turntable_references(turntable_text)
    drop_groups = reachable_group_data(drop_text, drop_group_ids)
    wheel_groups = reachable_group_data(wheel_text, pool_ids, display_ids)

    updated_drop, drop_changes, drop_skipped = halve_hero_rates(drop_text, drop_groups, "drop")
    updated_wheel, wheel_changes, wheel_skipped = halve_hero_rates(
        wheel_text, wheel_groups, "turntableitem")
    changes = drop_changes + wheel_changes
    skipped = drop_skipped + wheel_skipped
    if not changes:
        return {"ok": False, "saved": False, "changed_groups": [],
                "skipped_groups": skipped,
                "message": "Không tìm thấy nhóm có tướng trực tiếp để giảm tỉ lệ an toàn."}

    summary = {"changed_groups": changes,
               "changed_group_count": len(changes),
               "changed_hero_rows": sum(group["hero_rows"] for group in changes),
               "removed_rate": sum(group["old_hero_rate"] - group["new_hero_rate"] for group in changes),
               "skipped_groups": skipped}
    if preview_only:
        return {"ok": True, "saved": False, "preview": True, **summary,
                "message": f"Bản xem trước: sẽ giảm tỉ lệ tướng trong {len(changes)} nhóm; "
                           f"bỏ qua {len(skipped)} nhóm không an toàn."}

    backups = []
    if updated_drop != drop_text:
        backups.append({"file": "drop", "name": save_atomically(DROP_CONFIG, updated_drop)})
    if updated_wheel != wheel_text:
        backups.append({"file": "turntableitem", "name": save_atomically(TURNTABLE_ITEM_CONFIG, updated_wheel)})

    if restart_now:
        active = restart_core()
        message = ("Đã giảm một nửa tỉ lệ rơi tướng trực tiếp và khởi động lại game core."
                   if active else "Đã lưu tỉ lệ mới; game core chưa khởi động lại. Có thể bấm Áp dụng để thử lại.")
    else:
        active = service_active()
        message = "Đã giảm một nửa tỉ lệ rơi tướng trực tiếp. Cần khởi động lại game core để áp dụng."
    return {"ok": True, "saved": True, **summary, "backups": backups,
            "restart_now": restart_now, "game_core_active": active,
            "message": message}


def wheel_schedule_value(value: object, field: str) -> tuple[dt.datetime, str]:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", value):
        raise RequestError(f"Enter a valid event-wheel {field} date and time")
    try:
        parsed = dt.datetime.strptime(value, "%Y-%m-%dT%H:%M")
    except ValueError as exc:
        raise RequestError(f"Enter a valid event-wheel {field} date and time") from exc
    if not 2000 <= parsed.year <= 2100:
        raise RequestError("Event-wheel dates must be between 2000 and 2100")
    utc_value = parsed - dt.timedelta(hours=VN_UTC_OFFSET_HOURS)
    if not 2000 <= utc_value.year <= 2100:
        raise RequestError("Converted event-wheel dates must be between 2000 and 2100")
    return parsed, utc_value.strftime("%Y/%m/%d %H:%M:00")


def update_wheel_schedule(request: dict) -> dict:
    if request.get("wheel_id") != 4:
        raise RequestError("Only the event wheel has an editable schedule")
    restart_now = request.get("restart_now")
    if not isinstance(restart_now, bool):
        raise RequestError("Restart choice must be explicit")
    start, start_value = wheel_schedule_value(request.get("start_time"), "start")
    end, end_value = wheel_schedule_value(request.get("end_time"), "end")
    if start >= end:
        raise RequestError("Event-wheel end time must be after its start time")

    current = TURNTABLE_CONFIG.read_bytes().decode("utf-8")
    match = matching_tag(current, "tb", "id", "4")
    tag = match.group(0)
    updated_tag = set_attr(tag, "time", f"{start_value} {end_value}")
    showtime_value = (start.strftime("%Y/%m/%d %H:%M:00") + " "
                      + end.strftime("%Y/%m/%d %H:%M:00"))
    updated_tag = set_attr(updated_tag, "showtime", showtime_value)
    updated = current[:match.start()] + updated_tag + current[match.end():]
    try:
        ElementTree.fromstring(updated)
    except ElementTree.ParseError as exc:
        raise RequestError("Generated event-wheel XML is invalid") from exc

    backup = save_atomically(TURNTABLE_CONFIG, updated)
    if restart_now:
        active = restart_core()
        message = ("Đã lưu lịch và khởi động lại game core." if active else
                   "Đã lưu lịch; game core chưa khởi động lại. Có thể bấm Áp dụng để thử lại.")
    else:
        active = service_active()
        message = "Đã lưu lịch theo giờ Việt Nam (UTC+7). Cần khởi động lại game core để áp dụng."
    return {"ok": True, "saved": True, "backup": backup,
            "restart_now": restart_now, "game_core_active": active,
            "message": message}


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
        if action == "loot_index":
            reply(**loot_index())
            return 0
        if action == "loot_group_read":
            reply(**loot_group_read(request.get("file"), request.get("group_id")))
            return 0
        if action == "loot_update":
            reply(**update_loot(request))
            return 0
        if action == "hero_rate_reduce":
            reply(**update_hero_rates(request))
            return 0
        if action == "wheel_schedule_update":
            reply(**update_wheel_schedule(request))
            return 0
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
        backup = save_atomically(CONFIG, updated)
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
        reply(ok=False, message="Không đọc hoặc ghi được cấu hình game.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

