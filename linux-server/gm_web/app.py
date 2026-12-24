from __future__ import annotations

import argparse
import hashlib
import hmac
import ipaddress
import json
import logging
import os
import re
import secrets
import socket
import threading
import time
import unicodedata
from datetime import date, datetime, timedelta, timezone
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from .hero_equipment import equipment_for_hero, max_evolution_stages
from xml.etree import ElementTree

LOG = logging.getLogger("gm_web")
SESSION_SECONDS = 8 * 60 * 60
MAX_BODY = 16 * 1024
MAX_LOOT_BODY = 256 * 1024
MAX_SEARCH = 64
PAGE_SIZE = 50
GIFT_CODE_PATTERN = re.compile(r"[A-Z0-9][A-Z0-9_-]{3,31}")
MAX_GIFT_REWARDS = 12
MAX_REWARD_AMOUNT = 2_147_483_647
MAX_SKILL_POINTS = 32_767
MAX_ITEM_ID = 65_535
WORLD_BOSS_SOCKET = "/run/tk-gm-worldboss-control.sock"
MAX_WORLD_BOSS_RESPONSE = 256 * 1024
MAIL_ATTACHMENT_SLOTS = 12
MAIL_SENDER = "Truyen Ky"
MAIL_TITLE = "Qua tang"
MAIL_TABLES = ("hp_game_head.T_MAIL_WEB", "hp_game_head.T_MAIL")
HERO_GRANT_BATCH_SIZE = 12
HERO_GRANT_PROCESSING_SECONDS = 120
PET_UPDATE_FIELDS = (
    "LV", "EXP", "EVOLVE", "STAR", "EQUIP", "SKILL0", "SKILL1", "SKILL2", "SKILL3",
    "ENCHANT0", "ENCHANT1", "ENCHANT2", "ENCHANT3", "ENCHANT4", "ENCHANT5",
    "CURSKIN", "SKIN0", "SKIN1", "SKIN2", "SKIN3",
)
PASSWORD_ITERATIONS = 310_000

PLAYER_READ_COLUMNS = (
    "PLAYER_ID, ACCOUNT, PLAYER_NAME, LV, EXP, GOLD, FOOD, FRIENDPOINT, "
    "MALLPOINT, VIP, CLIENT_BUILD, STA, PVPRANK, CREATE_TIME, LAST_LOGIN, "
    "LAST_LOGOUT, LOCK_TIME, NO_SPEAKING_TIME"
)
ACCOUNT_LIST_COLUMNS = (
    "p.PLAYER_ID, a.ACCOUNT, p.PLAYER_NAME, p.LV, p.EXP, p.GOLD, p.FOOD, "
    "p.FRIENDPOINT, p.MALLPOINT, p.VIP, p.CLIENT_BUILD, p.STA, p.PVPRANK, "
    "p.CREATE_TIME, p.LAST_LOGIN, p.LAST_LOGOUT, p.LOCK_TIME, p.NO_SPEAKING_TIME"
)
PUBLIC_FIELDS = {
    "PLAYER_ID": "player_id",
    "ACCOUNT": "account",
    "PLAYER_NAME": "name",
    "LV": "level",
    "EXP": "exp",
    "GOLD": "gold",
    "FOOD": "food",
    "FRIENDPOINT": "friendpoint",
    "MALLPOINT": "mallpoint",
    "VIP": "vip",
    "CLIENT_BUILD": "client_build",
    "STA": "stamina",
    "PVPRANK": "pvp_rank",
    "CREATE_TIME": "created_at",
    "LAST_LOGIN": "last_login",
    "LAST_LOGOUT": "last_logout",
    "LOCK_TIME": "lock_time",
    "NO_SPEAKING_TIME": "no_speaking_time",
}
EDITABLE_FIELDS = {
    "level": ("LV", 1, 10_000),
    "exp": ("EXP", 0, 2_147_483_647),
    "gold": ("GOLD", 0, 2_147_483_647),
    "food": ("FOOD", 0, 2_147_483_647),
    "friendpoint": ("FRIENDPOINT", 0, 2_147_483_647),
    "mallpoint": ("MALLPOINT", 0, 2_147_483_647),
    "vip": ("VIP", 0, 255),
    "stamina": ("STA", 0, 32_767),
    "lock_time": ("LOCK_TIME", 0, 2_147_483_647),
    "no_speaking_time": ("NO_SPEAKING_TIME", 0, 2_147_483_647),
}
COOKIE_NAME = "tk_gm_session"


def parse_password_hash(encoded: str) -> tuple[int, bytes, bytes] | None:
    try:
        scheme, rounds, salt_hex, digest_hex = encoded.split("$", 3)
        iterations = int(rounds)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except (ValueError, TypeError):
        return None
    if scheme != "pbkdf2_sha256" or not (100_000 <= iterations <= 2_000_000):
        return None
    if not (16 <= len(salt) <= 64 and len(expected) == 32):
        return None
    return iterations, salt, expected


def verify_password(password: str, encoded: str) -> bool:
    parsed = parse_password_hash(encoded)
    if parsed is None:
        return False
    iterations, salt, expected = parsed
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt,
                                 iterations, dklen=32)
    return hmac.compare_digest(actual, expected)


def _json_value(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat(sep=" ") if isinstance(value, datetime) else value.isoformat()
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def _parse_reward_bundle(raw, legacy_item_id=None, legacy_quantity=None, *, strict=False):
    """Return a validated stored reward list, preserving pre-bundle codes."""
    if raw is not None:
        try:
            rewards = json.loads(raw)
        except (TypeError, ValueError):
            rewards = None
        if isinstance(rewards, list) and rewards:
            return rewards
        if strict:
            raise ValueError("Gift code has an empty or malformed reward bundle")
        return []
    if legacy_item_id:
        return [{"type": "item", "item_id": int(legacy_item_id),
                 "quantity": int(legacy_quantity or 1)}]
    if strict:
        raise ValueError("Gift code has no reward bundle")
    return []


def _validate_rewards(raw, item_ids, hero_ids=None):
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_GIFT_REWARDS:
        raise ValueError("Add from 1 to 12 rewards")
    rewards = []
    for entry in raw:
        if not isinstance(entry, dict):
            raise ValueError("Invalid reward entry")
        kind = entry.get("type")
        if kind == "item":
            item_id, quantity = entry.get("item_id"), entry.get("quantity")
            if (isinstance(item_id, bool) or not isinstance(item_id, int)
                    or not 0 <= item_id <= MAX_ITEM_ID or item_id not in item_ids
                    or isinstance(quantity, bool) or not isinstance(quantity, int)
                    or not 1 <= quantity <= 32_767):
                raise ValueError("Choose a valid item and quantity")
            rewards.append({"type": "item", "item_id": item_id, "quantity": quantity})
        elif kind == "hero":
            hero_id = entry.get("hero_id")
            if (isinstance(hero_id, bool) or not isinstance(hero_id, int)
                    or hero_ids is None or hero_id not in hero_ids):
                raise ValueError("Choose a valid hero")
            rewards.append({"type": "hero", "hero_id": hero_id})
        elif kind == "skill_points":
            amount = entry.get("amount")
            if (isinstance(amount, bool) or not isinstance(amount, int)
                    or not 1 <= amount <= MAX_SKILL_POINTS):
                raise ValueError("Skill points must be from 1 to 32767")
            rewards.append({"type": kind, "amount": amount})
        elif kind in ("diamonds", "mail_diamonds", "player_exp", "vip_exp"):
            amount = entry.get("amount")
            if (isinstance(amount, bool) or not isinstance(amount, int)
                    or not 1 <= amount <= MAX_REWARD_AMOUNT):
                raise ValueError("Reward amount must be from 1 to 2147483647")
            rewards.append({"type": kind, "amount": amount})
        else:
            raise ValueError("Unsupported reward type")
    total_skill_points = sum(reward["amount"] for reward in rewards
                             if reward["type"] == "skill_points")
    if total_skill_points > MAX_SKILL_POINTS:
        raise ValueError("Total skill points must not exceed 32767")
    for kind in ("diamonds", "mail_diamonds", "player_exp", "vip_exp"):
        if sum(reward["amount"] for reward in rewards if reward["type"] == kind) > MAX_REWARD_AMOUNT:
            raise ValueError(f"Total {kind} reward exceeds the game field limit")
    return rewards


def _mail_attachment_pairs(rewards: list[dict]) -> list[tuple[int, int]]:
    pairs = [(8, int(reward["hero_id"])) for reward in rewards if reward["type"] == "hero"]
    pairs.extend((7, int(reward["quantity"]) * 65_536 + int(reward["item_id"]))
                 for reward in rewards if reward["type"] == "item")
    pairs.extend((51, int(reward["amount"])) for reward in rewards if reward["type"] == "vip_exp")
    pairs.extend((4, int(reward["amount"])) for reward in rewards if reward["type"] == "mail_diamonds")
    pairs.extend([(0, 0)] * (MAIL_ATTACHMENT_SLOTS - len(pairs)))
    return pairs


def _gift_mail_body(rewards: list[dict], item_names: dict[int, str], code_id: int,
                    hero_names: dict[int, str] | None = None) -> str:
    attached = []
    for reward in rewards:
        if reward["type"] == "item":
            item_id = reward["item_id"]
            item_name = item_names.get(item_id, f"Vat pham #{item_id}")
            attached.append(f"{item_name} × {reward['quantity']}")
        elif reward["type"] == "hero":
            hero_id = reward["hero_id"]
            hero_name = (hero_names or {}).get(hero_id, f"Tướng #{hero_id}")
            attached.append(hero_name)
        elif reward["type"] == "vip_exp":
            attached.append(f"Kim cuong tang VIP × {reward['amount']}")
        elif reward["type"] == "mail_diamonds":
            attached.append(f"Kim cuong × {reward['amount']}")
    credited = []
    labels = {
        "diamonds": "Kim cương",
        "player_exp": "EXP người chơi",
        "skill_points": "Điểm kỹ năng",
    }
    for reward in rewards:
        if reward["type"] in labels:
            credited.append(f"{labels[reward['type']]} +{reward['amount']}")
    parts = []
    if attached:
        parts.append("Vật phẩm đính kèm: " + ", ".join(attached))
    if credited:
        parts.append("Đã cộng trực tiếp: " + ", ".join(credited))
    return f"Quà từ mã #{code_id}. " + ". ".join(parts) + "."


def _mail_read_columns() -> str:
    columns = ["MailID", "RecverID", "SenderName", "Title", "SendTime", "Content"]
    for slot in range(MAIL_ATTACHMENT_SLOTS):
        columns.extend((f"Attach{slot}", f"AttachNum{slot}"))
    return ",".join(columns)


def _mail_row_matches(row: dict | None, player_id: int, pairs: list[tuple[int, int]],
                      mail_id: int | None = None, content: str | None = None) -> bool:
    if not row:
        return False
    try:
        if (int(row["RecverID"]) != player_id or str(row["SenderName"]) != MAIL_SENDER
                or str(row["Title"]) != MAIL_TITLE
                or (content is not None and str(row["Content"]) != content)
                or (mail_id is not None and int(row["MailID"]) != mail_id)):
            return False
        return all(int(row[f"Attach{slot}"]) == kind
                   and int(row[f"AttachNum{slot}"]) == value
                   for slot, (kind, value) in enumerate(pairs))
    except (KeyError, TypeError, ValueError):
        return False


def _mail_by_id(cursor, mail_id: int, player_id: int, pairs: list[tuple[int, int]],
                content: str):
    for table in MAIL_TABLES:
        cursor.execute(f"SELECT {_mail_read_columns()} FROM {table} WHERE MailID=%s LIMIT 1",
                       (mail_id,))
        row = cursor.fetchone()
        if _mail_row_matches(row, player_id, pairs, mail_id, content):
            return row
    return None


def _mail_by_content(cursor, player_id: int, pairs: list[tuple[int, int]], content: str):
    """Recover a hero grant mail if the process stopped after the game insert."""
    for table in MAIL_TABLES:
        cursor.execute(
            f"SELECT {_mail_read_columns()} FROM {table} "
            "WHERE RecverID=%s AND SenderName=%s AND Title=%s AND Content=%s "
            "ORDER BY MailID DESC LIMIT 1",
            (player_id, MAIL_SENDER, MAIL_TITLE, content))
        row = cursor.fetchone()
        if _mail_row_matches(row, player_id, pairs, content=content):
            return row
    return None


def _mail_candidate(cursor, player_id: int, pairs: list[tuple[int, int]], attempt_at: datetime,
                    content: str):
    """Find a unique recent exact mail after a crash before the claim saved its ID."""
    attempt_epoch = int(attempt_at.replace(tzinfo=timezone.utc).timestamp())
    conditions = ["RecverID=%s", "SenderName=%s", "Title=%s", "Content=%s",
                  "SendTime BETWEEN %s AND %s"]
    values: list[object] = [player_id, MAIL_SENDER, MAIL_TITLE, content,
                            attempt_epoch - 15, attempt_epoch + 300]
    for slot, (kind, value) in enumerate(pairs):
        conditions.extend((f"Attach{slot}=%s", f"AttachNum{slot}=%s"))
        values.extend((kind, value))
    rows_by_id = {}
    for table in MAIL_TABLES:
        cursor.execute(f"SELECT {_mail_read_columns()} FROM {table} WHERE "
                       + " AND ".join(conditions) + " ORDER BY MailID DESC LIMIT 2", tuple(values))
        for row in cursor.fetchall():
            # The same mail can briefly exist in both views with different IDs.
            # The code-specific receipt makes this fingerprint unique per claim.
            fingerprint = (int(row["RecverID"]), str(row["SenderName"]),
                           str(row["Title"]), int(row["SendTime"]), str(row["Content"]),
                           tuple((int(row[f"Attach{slot}"]), int(row[f"AttachNum{slot}"]))
                                 for slot in range(MAIL_ATTACHMENT_SLOTS)))
            rows_by_id[fingerprint] = row
    rows = list(rows_by_id.values())
    if len(rows) != 1 or not _mail_row_matches(rows[0], player_id, pairs):
        return None, len(rows) > 1
    return rows[0], False


def _mail_legacy_marker(cursor, player_id: int, rewards: list[dict], code_id: int, code: str):
    pairs = _mail_attachment_pairs(rewards)
    markers = (f"@@gift_code_id={code_id}", f"@@gift_code={code}")
    rows_by_id = {}
    for table in MAIL_TABLES:
        for marker in markers:
            cursor.execute(
                f"SELECT {_mail_read_columns()} FROM {table} WHERE RecverID=%s "
                "AND RIGHT(Content,CHAR_LENGTH(%s))=%s ORDER BY MailID DESC LIMIT 2",
                (player_id, marker, marker))
            for row in cursor.fetchall():
                if _mail_row_matches(row, player_id, pairs):
                    rows_by_id[int(row["MailID"])] = row
    rows = list(rows_by_id.values())
    if len(rows) != 1:
        return None, len(rows) > 1
    return rows[0], False


def _worldboss_helper(payload: dict) -> dict:
    """Call the fixed root-owned systemd socket helper; no shell or caller path."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(180)
            client.connect(WORLD_BOSS_SOCKET)
            client.sendall(json.dumps(payload, ensure_ascii=False,
                                      separators=(",", ":")).encode("utf-8"))
            client.shutdown(socket.SHUT_WR)
            chunks = []
            total = 0
            while True:
                chunk = client.recv(4096)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_WORLD_BOSS_RESPONSE:
                    raise RuntimeError("Game config helper response is too large")
                chunks.append(chunk)
        response = b"".join(chunks)
    except (OSError, socket.timeout) as exc:
        LOG.warning("game config helper unavailable (%s)", type(exc).__name__)
        raise RuntimeError("Không kết nối được trình quản lý cấu hình game.") from exc
    try:
        result = json.loads(response.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        LOG.error("game config helper returned invalid output")
        raise RuntimeError("Trình quản lý cấu hình game trả kết quả không hợp lệ.")
    if not isinstance(result, dict) or not result.get("ok"):
        message = result.get("message") if isinstance(result, dict) else None
        LOG.warning("game config helper refused request")
        raise RuntimeError(message or "Không thể cập nhật cấu hình game.")
    return result


def _search_fold(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value.casefold().replace("đ", "d"))
    return "".join(char for char in normalized if not unicodedata.combining(char))


def _public_player(row: dict) -> dict:
    return {public: _json_value(row.get(column))
            for column, public in PUBLIC_FIELDS.items()}


class SessionStore:
    def __init__(self):
        self._lock = threading.Lock()
        self._items: dict[str, tuple[str, str, float]] = {}

    def create(self, username: str) -> tuple[str, str]:
        token = secrets.token_urlsafe(32)
        csrf = secrets.token_urlsafe(32)
        now = time.monotonic()
        with self._lock:
            self._prune(now)
            self._items[token] = (username, csrf, now + SESSION_SECONDS)
        return token, csrf

    def get(self, token: str | None):
        if not token:
            return None
        now = time.monotonic()
        with self._lock:
            item = self._items.get(token)
            if item is None:
                self._prune(now)
                return None
            if item[2] <= now:
                del self._items[token]
                return None
            return item

    def remove(self, token: str | None):
        if token:
            with self._lock:
                self._items.pop(token, None)

    def _prune(self, now: float):
        expired = [key for key, value in self._items.items() if value[2] <= now]
        for key in expired:
            del self._items[key]


class LoginLimiter:
    def __init__(self):
        self._lock = threading.Lock()
        self._attempts: dict[str, tuple[int, float]] = {}

    def allowed(self, address: str) -> bool:
        now = time.monotonic()
        with self._lock:
            count, start = self._attempts.get(address, (0, now))
            if now - start >= 300:
                self._attempts[address] = (0, now)
                return True
            return count < 8

    def failed(self, address: str):
        now = time.monotonic()
        with self._lock:
            count, start = self._attempts.get(address, (0, now))
            if now - start >= 300:
                count, start = 0, now
            self._attempts[address] = (count + 1, start)

    def succeeded(self, address: str):
        with self._lock:
            self._attempts.pop(address, None)


class WindowLimiter:
    def __init__(self):
        self._lock = threading.Lock()
        self._windows: dict[str, tuple[int, float]] = {}

    def allow(self, key: str, limit: int, seconds: int) -> bool:
        now = time.monotonic()
        with self._lock:
            count, start = self._windows.get(key, (0, now))
            if now - start >= seconds:
                count, start = 0, now
            if count >= limit:
                self._windows[key] = (count, start)
                return False
            self._windows[key] = (count + 1, start)
            return True


def make_db_connector(options_file: str, mysql_socket: str):
    options_path = Path(options_file)
    if not options_path.is_file():
        raise RuntimeError("GM database options file is missing")
    if options_path.stat().st_mode & 0o007:
        raise RuntimeError("GM database options file must not be world-readable")
    socket_path = Path(mysql_socket)
    if not socket_path.is_socket():
        raise RuntimeError("MySQL Unix socket is unavailable")
    try:
        import pymysql
        from pymysql.cursors import DictCursor
    except ImportError as exc:
        raise RuntimeError("PyMySQL is required for GM database access") from exc

    def connect():
        return pymysql.connect(
            read_default_file=str(options_path),
            read_default_group="client",
            unix_socket=str(socket_path),
            charset="utf8mb4",
            cursorclass=DictCursor,
            connect_timeout=5,
            read_timeout=5,
            write_timeout=5,
            autocommit=True,
        )
    return connect


def player_online_status(last_login, last_logout) -> str:
    """Infer online state from the game's last-login/last-logout timestamps."""
    try:
        login_time = int(last_login or 0)
        logout_time = int(last_logout or 0)
    except (TypeError, ValueError):
        return "unknown"
    if login_time < 0 or logout_time < 0 or (login_time == 0 and logout_time == 0):
        return "unknown"
    if login_time > logout_time:
        return "online"
    if logout_time > login_time:
        return "offline"
    return "unknown"


def upgrade_player_hero_evolve(connect_db, player_id: int, hero_ids: set[int],
                               action: str, hero_id: int | None = None) -> dict:
    """Advance owned heroes to their highest configured EV, preserving other fields."""
    if action not in {"upgrade_one", "upgrade_all"}:
        raise ValueError("Unsupported hero upgrade action")
    caps = max_evolution_stages(hero_ids)
    lock_name = f"tkgm_evolve_{player_id}"
    placeholders = ",".join(["%s"] * (len(PET_UPDATE_FIELDS) + 2))
    updated = []
    skipped = 0
    with connect_db() as db:
        with db.cursor() as cursor:
            cursor.execute("SELECT GET_LOCK(%s,5) AS acquired", (lock_name,))
            lock_row = cursor.fetchone()
            if not lock_row or int(lock_row["acquired"] or 0) != 1:
                raise RuntimeError("Another pet change is already running for this player")
            try:
                cursor.execute(
                    "SELECT PLAYER_ID,LV,LAST_LOGIN,LAST_LOGOUT FROM hp_game_head.t_player "
                    "WHERE PLAYER_ID=%s LIMIT 1", (player_id,))
                player = cursor.fetchone()
                if player is None:
                    raise LookupError("Player not found")
                online_status = player_online_status(
                    player.get("LAST_LOGIN"), player.get("LAST_LOGOUT"))
                if online_status != "offline":
                    raise RuntimeError(
                        "Player is online or the login/logout timestamps cannot confirm they are offline")
                columns = ",".join(("SLOT", *PET_UPDATE_FIELDS))
                cursor.execute(
                    f"SELECT {columns} FROM hp_game_head.t_player_pet WHERE PLAYER_ID=%s",
                    (player_id,))
                rows = {int(row["SLOT"]): row for row in cursor.fetchall()
                        if row.get("SLOT") is not None and int(row["SLOT"]) in hero_ids}
                if action == "upgrade_one":
                    if (isinstance(hero_id, bool) or not isinstance(hero_id, int)
                            or hero_id not in hero_ids):
                        raise ValueError("Choose a valid hero")
                    target_ids = [hero_id]
                    if hero_id not in rows:
                        raise LookupError("That player does not own the selected hero")
                    if hero_id not in caps:
                        raise ValueError("No evolution stages were found for the selected hero")
                else:
                    target_ids = sorted(rows)
                if not target_ids:
                    return {"upgraded": [], "skipped": 0, "owned": 0}
                for slot in target_ids:
                    row = rows[slot]
                    cap = caps.get(slot)
                    if cap is None:
                        skipped += 1
                        continue
                    current_ev = int(row.get("EVOLVE") or 0)
                    if cap <= current_ev:
                        skipped += 1
                        continue
                    values = [row.get(field) for field in PET_UPDATE_FIELDS]
                    values[PET_UPDATE_FIELDS.index("EVOLVE")] = cap
                    args = [player_id, slot, *values]
                    cursor.execute(
                        "CALL hp_game_head.P_UPDATE_PET2(" + placeholders + ")", tuple(args))
                    while cursor.nextset():
                        pass
                    cursor.execute(
                        "SELECT EVOLVE FROM hp_game_head.t_player_pet "
                        "WHERE PLAYER_ID=%s AND SLOT=%s LIMIT 1", (player_id, slot))
                    after = cursor.fetchone()
                    if after is None or int(after.get("EVOLVE") or 0) != cap:
                        raise RuntimeError(f"Could not verify EV for hero {slot}")
                    updated.append({"hero_id": slot, "from": current_ev, "to": cap})
            finally:
                cursor.execute("SELECT RELEASE_LOCK(%s)", (lock_name,))
    return {"upgraded": updated, "skipped": skipped, "owned": len(rows)}


def create_server(*, bind: str, port: int, origin: str, username: str,
                  password_hash: str, connect_db):
    sessions = SessionStore()
    limiter = LoginLimiter()
    api_limiter = WindowLimiter()
    asset_root = Path(__file__).with_name("static")
    try:
        item_ids = {int(value) for value in json.loads(
            Path(__file__).with_name("item-ids.json").read_text(encoding="utf-8"))}
        item_names = {
            int(item_id): str(item.get("name") or f"Vat pham #{item_id}")
            for item_id, item in json.loads(
                Path(__file__).with_name("item-catalog-vi.json").read_text(encoding="utf-8")
            ).items()
        }
        hero_catalog = json.loads(
            Path(__file__).with_name("hero-catalog-vi.json").read_text(encoding="utf-8"))
        if (not isinstance(hero_catalog, list) or len(hero_catalog) != 61
                or any(not isinstance(hero, dict) or not isinstance(hero.get("id"), int)
                       or not isinstance(hero.get("name"), str) or not hero["name"].strip()
                       for hero in hero_catalog)
                or len({hero["id"] for hero in hero_catalog}) != 61):
            raise ValueError("hero catalog must contain 61 unique named player heroes")
        hero_catalog = sorted(hero_catalog, key=lambda hero: hero["id"])
        hero_ids = {hero["id"] for hero in hero_catalog}
        hero_names = {int(hero["id"]): str(hero["name"]) for hero in hero_catalog}
    except (OSError, ValueError, TypeError) as exc:
        raise RuntimeError("GM item or hero catalog is unavailable") from exc
    if not item_ids or not item_ids.issubset(item_names):
        raise RuntimeError("GM item catalog does not cover the client item IDs")
    try:
        game_icon_map = json.loads((asset_root / "game-icons-map.json").read_text(encoding="utf-8"))
        if not isinstance(game_icon_map, dict):
            game_icon_map = {}
    except (OSError, ValueError):
        game_icon_map = {}
    item_icon_ids = game_icon_map.get("items", {}) if isinstance(game_icon_map.get("items", {}), dict) else {}
    hero_icon_ids = game_icon_map.get("heroes", {}) if isinstance(game_icon_map.get("heroes", {}), dict) else {}
    for hero in hero_catalog:
        hero["icon_id"] = hero_icon_ids.get(str(hero["id"]))

    class Handler(BaseHTTPRequestHandler):
        server_version = "TKGM"
        sys_version = ""

        def _headers(self, content_type: str, length: int):
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(length))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "same-origin")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; script-src 'self'; style-src 'self'; "
                             "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; "
                             "base-uri 'none'; form-action 'self'")

        def _send_json(self, status: int, body: dict, *, extra_headers=()):
            encoded = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            self.send_response(status)
            self._headers("application/json; charset=utf-8", len(encoded))
            for key, value in extra_headers:
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(encoded)

        def _send_text(self, status: int, body: str):
            encoded = body.encode("ascii")
            self.send_response(status)
            self._headers("text/plain; charset=us-ascii", len(encoded))
            self.end_headers()
            self.wfile.write(encoded)

        def _redeem_gift_code(self, query_string: str):
            def respond(body: str, outcome: str):
                # Codes and player identifiers never enter the access log.
                LOG.info("gift_redeem outcome=%s", outcome)
                self._send_text(200, body)

            if not api_limiter.allow(f"gift:{self._client_address()}", 12, 60):
                respond("error=1;code=4", "rate_limited")
                return
            params = parse_qs(query_string, keep_blank_values=True)
            raw_player = params.get("user", [""])[0]
            code = params.get("code", [""])[0].strip().upper()
            if not raw_player.isdigit() or not GIFT_CODE_PATTERN.fullmatch(code):
                respond("error=1;code=3", "invalid_request")
                return
            player_id = int(raw_player)
            if not 1 <= player_id <= 2_147_483_647:
                respond("error=1;code=3", "invalid_request")
                return
            code_hash = hashlib.sha256(code.encode("ascii")).digest()
            now = datetime.utcnow()
            try:
                with connect_db() as db:
                    with db.cursor() as cursor:
                        cursor.execute("SELECT PLAYER_ID FROM hp_game_head.t_player WHERE PLAYER_ID=%s LIMIT 1",
                                       (player_id,))
                        if cursor.fetchone() is None:
                            respond("error=1;code=3", "invalid_target")
                            return

                        db.begin()
                        cursor.execute(
                            "SELECT code_id,item_id,quantity,reward_bundle,max_claims,claim_count,expires_at "
                            "FROM hp_gm_head.tk_gift_code WHERE code_hash=%s FOR UPDATE",
                            (code_hash,))
                        gift = cursor.fetchone()
                        if gift is None:
                            db.rollback()
                            respond("error=1;code=3", "invalid_code")
                            return
                        try:
                            rewards = _validate_rewards(
                                _parse_reward_bundle(gift.get("reward_bundle"), gift.get("item_id"),
                                                     gift.get("quantity"), strict=True),
                                item_ids, hero_ids)
                        except (TypeError, ValueError):
                            db.rollback()
                            respond("error=1;code=1", "invalid_bundle")
                            return

                        cursor.execute(
                            "SELECT status,updated_at,delivered_at,stats_applied,mail_id "
                            "FROM hp_gm_head.tk_gift_claim WHERE code_id=%s AND player_id=%s FOR UPDATE",
                            (gift["code_id"], player_id))
                        claim = cursor.fetchone()
                        item_rewards = [reward for reward in rewards if reward["type"] == "item"]
                        stat_rewards = [reward for reward in rewards
                                        if reward["type"] in ("diamonds", "player_exp", "skill_points")]
                        attachment_pairs = _mail_attachment_pairs(rewards)
                        if claim is not None and int(claim.get("stats_applied") or 0) == 2:
                            db.rollback()
                            respond("error=1;code=1", "stats_recovery_required")
                            return
                        claim_status = claim["status"] if claim else None
                        repair_delivered_claim = claim_status == "delivered"
                        should_send_mail = False
                        recovered_mail_id = None

                        if (gift["expires_at"] is not None and gift["expires_at"] <= now
                                and claim is None):
                            db.rollback()
                            respond("error=1;code=3", "expired")
                            return
                        if claim_status == "delivered" and claim.get("mail_id") is not None:
                            # A persisted ID means the mail was already verified;
                            # it may since have been claimed or removed from both views.
                            db.rollback()
                            respond("error=2;code=-10012", "duplicate")
                            return
                        if claim_status == "processing":
                            elapsed = (now - claim["updated_at"]).total_seconds()
                            if elapsed < 120:
                                db.rollback()
                                respond("error=1;code=1", "processing")
                                return

                        if claim is not None and claim.get("mail_id") is not None:
                            recovered_mail_id = int(claim["mail_id"])
                        elif claim is not None:
                            legacy_mail, legacy_ambiguous = _mail_legacy_marker(
                                cursor, player_id, rewards, int(gift["code_id"]), code)
                            candidate = legacy_mail
                            ambiguous = legacy_ambiguous
                            if candidate is None and not ambiguous:
                                attempt_at = (claim.get("delivered_at") if repair_delivered_claim
                                              else claim["updated_at"])
                                if attempt_at is not None:
                                    candidate, ambiguous = _mail_candidate(
                                        cursor, player_id, attachment_pairs, attempt_at,
                                        _gift_mail_body(rewards, item_names, int(gift["code_id"]),
                                                        hero_names))
                            if ambiguous:
                                db.rollback()
                                respond("error=1;code=1", "mail_recovery_ambiguous")
                                return
                            if candidate is not None:
                                recovered_mail_id = int(candidate["MailID"])
                                if repair_delivered_claim:
                                    cursor.execute(
                                        "UPDATE hp_gm_head.tk_gift_claim SET mail_id=%s "
                                        "WHERE code_id=%s AND player_id=%s",
                                        (recovered_mail_id, gift["code_id"], player_id))
                                    db.commit()
                                    respond("error=2;code=-10012", "duplicate")
                                    return
                            else:
                                if repair_delivered_claim:
                                    db.rollback()
                                    respond("error=1;code=1", "legacy_mail_unverified")
                                    return
                                cursor.execute(
                                    "UPDATE hp_gm_head.tk_gift_claim SET updated_at=UTC_TIMESTAMP() "
                                    "WHERE code_id=%s AND player_id=%s",
                                    (gift["code_id"], player_id))
                                should_send_mail = True
                        else:
                            if int(gift["claim_count"]) >= int(gift["max_claims"]):
                                db.rollback()
                                respond("error=1;code=3", "claim_limit")
                                return
                            cursor.execute(
                                "INSERT INTO hp_gm_head.tk_gift_claim "
                                "(code_id,player_id,status,stats_applied,created_at,updated_at,mail_id) "
                                "VALUES (%s,%s,'processing',0,UTC_TIMESTAMP(),UTC_TIMESTAMP(),NULL)",
                                (gift["code_id"], player_id))
                            cursor.execute(
                                "UPDATE hp_gm_head.tk_gift_code SET claim_count=claim_count+1 "
                                "WHERE code_id=%s", (gift["code_id"],))
                            should_send_mail = True

                        # Commit a processing claim and its attempt time before the
                        # non-transactional MyISAM mail insert. A retry can then
                        # identify a mail created just before a process crash.
                        db.commit()

                        # Keep competing attempts out while the procedure and
                        # readback run. The committed claim remains recoverable if
                        # the process exits because this second transaction rolls back.
                        db.begin()
                        cursor.execute(
                            "SELECT status,stats_applied,mail_id FROM hp_gm_head.tk_gift_claim "
                            "WHERE code_id=%s AND player_id=%s FOR UPDATE",
                            (gift["code_id"], player_id))
                        locked_claim = cursor.fetchone()
                        if not locked_claim:
                            db.rollback()
                            respond("error=1;code=1", "claim_missing")
                            return
                        if locked_claim["status"] == "delivered" and not repair_delivered_claim:
                            db.rollback()
                            respond("error=2;code=-10012", "duplicate")
                            return
                        if locked_claim.get("mail_id") is not None:
                            recovered_mail_id = int(locked_claim["mail_id"])
                            should_send_mail = False

                        mail_id = recovered_mail_id
                        if should_send_mail and mail_id is None:
                            content = _gift_mail_body(rewards, item_names, int(gift["code_id"]),
                                                      hero_names)
                            args = [player_id, MAIL_SENDER, MAIL_TITLE, content, 1_296_000]
                            for attachment_type, packed_value in attachment_pairs:
                                args.extend((attachment_type, packed_value))
                            cursor.execute(
                                "CALL hp_game_head.P_CREATE_MAIL_WEB2(" +
                                ",".join(["%s"] * len(args)) + ")", tuple(args))
                            while cursor.nextset():
                                pass
                            cursor.execute("SELECT LAST_INSERT_ID() AS mail_id")
                            last_insert = cursor.fetchone()
                            mail_id = int(last_insert["mail_id"]) if last_insert and last_insert["mail_id"] else 0
                            if mail_id:
                                mail_row = _mail_by_id(cursor, mail_id, player_id,
                                                       attachment_pairs, content)
                                if mail_row is None:
                                    # The game core may move the web mail and assign
                                    # a new MailID before this readback finishes.
                                    mail_row, ambiguous = _mail_candidate(
                                        cursor, player_id, attachment_pairs, now, content)
                                    if ambiguous:
                                        mail_row = None
                                    elif mail_row is not None:
                                        mail_id = int(mail_row["MailID"])
                            else:
                                mail_row = None
                            if mail_row is None:
                                db.rollback()
                                respond("error=1;code=1", "mail_unverified")
                                return
                        if not mail_id:
                            db.rollback()
                            respond("error=1;code=1", "mail_unverified")
                            return

                        if repair_delivered_claim:
                            cursor.execute(
                                "UPDATE hp_gm_head.tk_gift_claim SET mail_id=%s,updated_at=UTC_TIMESTAMP() "
                                "WHERE code_id=%s AND player_id=%s",
                                (mail_id, gift["code_id"], player_id))
                            db.commit()
                            outcome = "mail_repaired"
                        else:
                            stat_state = int(locked_claim.get("stats_applied") or 0)
                            if stat_rewards and stat_state not in (0, 1):
                                db.rollback()
                                respond("error=1;code=1", "stats_recovery_required")
                                return
                            if stat_rewards and stat_state == 0:
                                diamonds = sum(reward["amount"] for reward in stat_rewards
                                               if reward["type"] == "diamonds")
                                player_exp = sum(reward["amount"] for reward in stat_rewards
                                                 if reward["type"] == "player_exp")
                                skill_points = sum(reward["amount"] for reward in stat_rewards
                                                   if reward["type"] == "skill_points")
                                # MyISAM player state cannot commit atomically with
                                # the InnoDB claim row. Persist an applying marker
                                # first so retries stop for reconciliation instead
                                # of automatically granting the same stats twice.
                                cursor.execute(
                                    "UPDATE hp_gm_head.tk_gift_claim SET mail_id=%s,stats_applied=2, "
                                    "updated_at=UTC_TIMESTAMP() "
                                    "WHERE code_id=%s AND player_id=%s",
                                    (mail_id, gift["code_id"], player_id))
                                db.commit()
                                db.begin()
                                cursor.execute(
                                    "UPDATE hp_game_head.t_player SET "
                                    "MALLPOINT=LEAST(2147483647,COALESCE(MALLPOINT,0)+%s), "
                                    "EXP=LEAST(2147483647,COALESCE(EXP,0)+%s), "
                                    "SKILLPOINT=LEAST(32767,COALESCE(SKILLPOINT,0)+%s) WHERE PLAYER_ID=%s",
                                    (diamonds, player_exp, skill_points, player_id))
                            cursor.execute(
                                "UPDATE hp_gm_head.tk_gift_claim SET mail_id=%s, "
                                "stats_applied=IF(%s,1,stats_applied),status='delivered', "
                                "updated_at=UTC_TIMESTAMP(),delivered_at=UTC_TIMESTAMP() "
                                "WHERE code_id=%s AND player_id=%s",
                                (mail_id, 1 if stat_rewards else 0, gift["code_id"], player_id))
                            db.commit()
                            outcome = "success"
                respond("error=0", outcome)
            except Exception as exc:
                LOG.error("gift_redeem outcome=backend_error error_type=%s", type(exc).__name__)
                self._send_text(200, "error=1;code=1")

        def _send_static(self, name: str, content_type: str):
            path = asset_root / name
            try:
                body = path.read_bytes()
            except OSError:
                self._send_json(500, {"error": "GM page unavailable"})
                return
            self.send_response(200)
            self._headers(content_type, len(body))
            self.end_headers()
            self.wfile.write(body)

        def _cookie_token(self):
            cookies = SimpleCookie()
            try:
                cookies.load(self.headers.get("Cookie", ""))
                morsel = cookies.get(COOKIE_NAME)
                return morsel.value if morsel else None
            except Exception:
                return None

        def _client_address(self):
            remote = self.client_address[0]
            if remote in ("127.0.0.1", "::1"):
                forwarded = self.headers.get("X-Forwarded-For", "").split(",", 1)[0].strip()
                try:
                    return str(ipaddress.ip_address(forwarded))
                except ValueError:
                    pass
            return remote

        def _require_origin(self) -> bool:
            if self.headers.get("Origin") != origin:
                self._send_json(403, {"error": "Request origin rejected"})
                return False
            if self.headers.get_content_type() != "application/json":
                self._send_json(415, {"error": "JSON request required"})
                return False
            return True

        def _read_json(self):
            raw_length = self.headers.get("Content-Length", "0")
            path = urlsplit(self.path).path
            body_limit = MAX_LOOT_BODY if path in ("/gm/api/loot-config", "/gm/api/shop-config") else MAX_BODY
            if not raw_length.isdigit() or int(raw_length) > body_limit:
                raise ValueError("Request body is too large")
            raw = self.rfile.read(int(raw_length))
            value = json.loads(raw.decode("utf-8"))
            if not isinstance(value, dict):
                raise ValueError("JSON object required")
            return value

        def _session(self):
            token = self._cookie_token()
            item = sessions.get(token)
            if item is None:
                self._send_json(401, {"error": "Login required"})
                return None
            username_value, csrf, _expires = item
            if not hmac.compare_digest(self.headers.get("X-CSRF-Token", ""), csrf):
                self._send_json(403, {"error": "Request token expired; reload the page"})
                return None
            return token, username_value

        def do_GET(self):
            target = urlsplit(self.path)
            if target.path == "/loginproxy/gift.php":
                self._redeem_gift_code(target.query)
            elif target.path in ("/gm", "/gm/"):
                self._send_static("index.html", "text/html; charset=utf-8")
            elif target.path == "/gm/assets/app.css":
                self._send_static("app.css", "text/css; charset=utf-8")
            elif target.path == "/gm/assets/app.js":
                self._send_static("app.js", "text/javascript; charset=utf-8")
            elif target.path == "/gm/assets/game-icons.svg":
                self._send_static("game-icons.svg", "image/svg+xml; charset=utf-8")
            elif target.path == "/gm/assets/game-icons.webp":
                self._send_static("game-icons.webp", "image/webp")
            elif target.path == "/gm/api/session":
                item = sessions.get(self._cookie_token())
                if item is None:
                    self._send_json(200, {"authenticated": False})
                else:
                    self._send_json(200, {"authenticated": True,
                                          "username": item[0], "csrf": item[1]})
            elif target.path == "/gm/api/gift-codes":
                session = sessions.get(self._cookie_token())
                if session is None:
                    self._send_json(401, {"error": "Login required"})
                    return
                if not api_limiter.allow(f"gift-list:{session[0]}", 30, 60):
                    self._send_json(429, {"error": "Gift code list rate limit reached"})
                    return
                try:
                    with connect_db() as db:
                        with db.cursor() as cursor:
                            cursor.execute(
                            "SELECT code_id,code_hint,item_id,quantity,reward_bundle,claim_count,max_claims,"
                                "expires_at,created_by,created_at FROM hp_gm_head.tk_gift_code "
                                "ORDER BY code_id DESC LIMIT 100")
                            codes = []
                            for row in cursor.fetchall():
                                expires = row["expires_at"]
                                state = ("het han" if expires is not None and expires <= datetime.utcnow()
                                         else "da du luot" if row["claim_count"] >= row["max_claims"]
                                         else "dang dung")
                                rewards = _parse_reward_bundle(
                                    row.get("reward_bundle"), row.get("item_id"), row.get("quantity"))
                                for reward in rewards:
                                    if reward.get("type") == "item":
                                        reward["name"] = item_names.get(int(reward["item_id"]),
                                                                       f"Vat pham #{reward['item_id']}")
                                    elif reward.get("type") == "hero":
                                        reward["name"] = hero_names.get(int(reward["hero_id"]),
                                                                        f"Tướng #{reward['hero_id']}")
                                codes.append({
                                    "code_hint": row["code_hint"], "item_id": row["item_id"],
                                    "quantity": row["quantity"], "rewards": rewards,
                                    "claim_count": row["claim_count"],
                                    "max_claims": row["max_claims"], "expires_at": _json_value(expires),
                                    "created_by": row["created_by"],
                                    "created_at": _json_value(row["created_at"]), "state": state,
                                })
                    self._send_json(200, {"gift_codes": codes})
                except Exception:
                    LOG.exception("GM gift code list failed")
                    self._send_json(503, {"error": "Gift code list unavailable"})
            elif target.path == "/gm/api/worldboss":
                if sessions.get(self._cookie_token()) is None:
                    self._send_json(401, {"error": "Login required"})
                    return
                try:
                    result = _worldboss_helper({"action": "read"})
                    for template in result.get("templates", []):
                        for row in template.get("rows", []):
                            row["item_name"] = item_names.get(
                                int(row["item_id"]), f"Vật phẩm #{row['item_id']}")
                    self._send_json(200, result)
                except RuntimeError as exc:
                    self._send_json(503, {"error": str(exc)})
            elif target.path == "/gm/api/loot-config":
                if sessions.get(self._cookie_token()) is None:
                    self._send_json(401, {"error": "Login required"})
                    return
                session = sessions.get(self._cookie_token())
                if not api_limiter.allow(f"loot-read:{session[0]}", 60, 60):
                    self._send_json(429, {"error": "Reward config read rate limit reached"})
                    return
                params = parse_qs(target.query, keep_blank_values=True)
                file_key = params.get("file", [""])[0]
                raw_group_id = params.get("id", [""])[0]
                if raw_group_id and not raw_group_id.isdigit():
                    self._send_json(400, {"error": "Invalid reward group"})
                    return
                try:
                    if raw_group_id:
                        result = _worldboss_helper({
                            "action": "loot_group_read", "file": file_key,
                            "group_id": int(raw_group_id),
                        })
                        hero_names = {int(hero["id"]): hero["name"] for hero in hero_catalog}
                        for row in result.get("rows", []):
                            kind = int(row["type"])
                            value = int(row["x"])
                            if kind == 7:
                                row["reward_name"] = item_names.get(value, f"Vật phẩm #{value}")
                                row["icon_id"] = item_icon_ids.get(str(value))
                            elif kind == 8:
                                row["reward_name"] = hero_names.get(value, f"Tướng #{value}")
                                row["icon_id"] = hero_icon_ids.get(str(value))
                            elif kind == 34:
                                row["reward_name"] = f"Nhóm phần thưởng #{value}"
                            elif kind == 4:
                                row["reward_name"] = f"Kim cương × {value}"
                            elif kind == 1:
                                row["reward_name"] = f"Vàng × {value}"
                            else:
                                row["reward_name"] = f"Loại {kind} · {value}"
                    else:
                        result = _worldboss_helper({"action": "loot_index"})
                    self._send_json(200, result)
                except RuntimeError as exc:
                    self._send_json(503, {"error": str(exc)})
            elif target.path == "/gm/api/shop-config":
                session = sessions.get(self._cookie_token())
                if session is None:
                    self._send_json(401, {"error": "Login required"})
                    return
                if not api_limiter.allow(f"shop-read:{session[0]}", 60, 60):
                    self._send_json(429, {"error": "Shop config read rate limit reached"})
                    return
                raw_group_id = parse_qs(target.query, keep_blank_values=True).get("id", [""])[0]
                if raw_group_id and not raw_group_id.isdigit():
                    self._send_json(400, {"error": "Invalid shop group"})
                    return
                try:
                    if raw_group_id:
                        result = _worldboss_helper({
                            "action": "shop_group_read", "group_id": int(raw_group_id),
                        })
                        hero_names = {int(hero["id"]): hero["name"] for hero in hero_catalog}
                        for row in result.get("rows", []):
                            kind, value = int(row["type"]), int(row["x"])
                            if kind == 7:
                                row["reward_name"] = item_names.get(value, f"Vật phẩm #{value}")
                                row["icon_id"] = item_icon_ids.get(str(value))
                            elif kind == 8:
                                row["reward_name"] = hero_names.get(value, f"Tướng #{value}")
                                row["icon_id"] = hero_icon_ids.get(str(value))
                            elif kind == 1:
                                row["reward_name"] = f"Vàng × {value}"
                            elif kind == 4:
                                row["reward_name"] = f"Kim cương × {value}"
                            else:
                                row["reward_name"] = f"Loại {kind} · {value}"
                            row["currency_name"] = {1: "Vàng", 4: "Điểm cửa hàng"}.get(
                                int(row["cost"]), f"Loại tiền {row['cost']}")
                    else:
                        result = _worldboss_helper({"action": "shop_index"})
                    self._send_json(200, result)
                except RuntimeError as exc:
                    self._send_json(503, {"error": str(exc)})
            elif target.path == "/gm/api/hero-equipment":
                if sessions.get(self._cookie_token()) is None:
                    self._send_json(401, {"error": "Login required"})
                    return
                value = parse_qs(target.query).get("id", [""])[0]
                if not value:
                    self._send_json(200, {"heroes": hero_catalog})
                    return
                if not value.isdigit() or int(value) not in hero_ids:
                    self._send_json(400, {"error": "Invalid hero ID"})
                    return
                try:
                    stages = equipment_for_hero(int(value), item_names)
                    if any(item['item_id'] not in item_ids for stage in stages for item in stage['items']):
                        raise ValueError('Item missing from gift catalog')
                    self._send_json(200, {"stages": stages})
                except (OSError, ValueError, ElementTree.ParseError):
                    LOG.exception("Hero equipment lookup failed")
                    self._send_json(503, {"error": "Không đọc được dữ liệu trang bị tướng"})
            elif target.path == "/gm/api/item-catalog":
                session = sessions.get(self._cookie_token())
                if session is None:
                    self._send_json(401, {"error": "Login required"})
                    return
                query = parse_qs(target.query, keep_blank_values=True).get("q", [""])[0].strip()
                if len(query) > MAX_SEARCH:
                    self._send_json(400, {"error": "Item search is too long"})
                    return
                folded = _search_fold(query)
                matches = [
                    {"item_id": item_id, "name": item_names[item_id],
                     "icon_id": item_icon_ids.get(str(item_id))}
                    for item_id in sorted(item_ids)
                    if (not folded or folded in str(item_id) or folded in _search_fold(item_names[item_id]))
                ]
                self._send_json(200, {"items": matches if not folded else matches[:100],
                                      "total": len(matches),
                                      "icons": "game-icons.svg"})
            elif target.path == "/gm/api/players":
                session = sessions.get(self._cookie_token())
                if session is None:
                    self._send_json(401, {"error": "Login required"})
                    return
                if not api_limiter.allow(f"search:{session[0]}", 60, 60):
                    self._send_json(429, {"error": "Search rate limit reached"})
                    return
                params = parse_qs(target.query, keep_blank_values=True)
                query = params.get("q", [""])[0].strip()
                raw_page = params.get("page", ["1"])[0]
                if query and len(query) < 2:
                    self._send_json(400, {"error": "Enter at least 2 characters, or clear the search to browse all players"})
                    return
                if len(query) > MAX_SEARCH or not raw_page.isdigit():
                    self._send_json(400, {"error": "Invalid player list request"})
                    return
                page = int(raw_page)
                if not 1 <= page <= 2_000_000:
                    self._send_json(400, {"error": "Invalid page number"})
                    return
                where = ""
                values: tuple = ()
                if query:
                    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                    pattern = f"%{escaped}%"
                    where = (" WHERE CAST(COALESCE(p.PLAYER_ID,0) AS CHAR) LIKE %s "
                             "OR a.ACCOUNT LIKE %s OR p.PLAYER_NAME LIKE %s")
                    values = (pattern, pattern, pattern)
                from_sql = (
                    " FROM hp_account_head.t_mall_account AS a "
                    "LEFT JOIN hp_game_head.t_player AS p ON p.ACCOUNT=a.ACCOUNT"
                )
                try:
                    with connect_db() as db:
                        with db.cursor() as cursor:
                            cursor.execute("SELECT COUNT(*) AS total" + from_sql + where,
                                           values)
                            total = int(cursor.fetchone()["total"])
                            cursor.execute(
                                f"SELECT {ACCOUNT_LIST_COLUMNS}" + from_sql + where +
                                " ORDER BY COALESCE(p.PLAYER_ID,0) DESC,a.ACCOUNT ASC LIMIT %s OFFSET %s",
                                (*values, PAGE_SIZE, (page - 1) * PAGE_SIZE))
                            players = [_public_player(row) for row in cursor.fetchall()]
                    self._send_json(200, {"players": players, "total": total,
                                          "page": page, "page_size": PAGE_SIZE,
                                          "query": query})
                except Exception:
                    LOG.exception("GM player search failed")
                    self._send_json(503, {"error": "Database search failed"})
            elif re.fullmatch(r"/gm/api/player/[0-9]+/heroes", target.path):
                session = sessions.get(self._cookie_token())
                if session is None:
                    self._send_json(401, {"error": "Login required"})
                    return
                player_id = int(target.path.split("/")[4])
                try:
                    with connect_db() as db:
                        with db.cursor() as cursor:
                            cursor.execute(
                                "SELECT PLAYER_ID,LV,LAST_LOGIN,LAST_LOGOUT FROM hp_game_head.t_player "
                                "WHERE PLAYER_ID=%s LIMIT 1", (player_id,))
                            player_row = cursor.fetchone()
                            if player_row is None:
                                self._send_json(404, {"error": "Player not found"})
                                return
                            cursor.execute(
                                "SELECT SLOT,LV,EXP,EVOLVE,STAR,EQUIP FROM hp_game_head.t_player_pet "
                                "WHERE PLAYER_ID=%s",
                                (player_id,))
                            pet_rows = cursor.fetchall()
                            owned_rows = {int(row["SLOT"]): row for row in pet_rows
                                          if row.get("SLOT") is not None
                                          and int(row["SLOT"]) in hero_ids}
                            owned = set(owned_rows)
                            player_level = int(player_row["LV"] or 1) if player_row else 1
                            online_status = player_online_status(
                                player_row.get("LAST_LOGIN"), player_row.get("LAST_LOGOUT"))
                            cursor.execute(
                                "SELECT hero_id,status FROM hp_gm_head.tk_hero_grant "
                                "WHERE player_id=%s", (player_id,))
                            grants = cursor.fetchall()
                    try:
                        evolve_caps = max_evolution_stages(hero_ids)
                    except (OSError, ValueError, ElementTree.ParseError):
                        LOG.exception("Hero evolve caps unavailable")
                        evolve_caps = {}
                    pending = {int(row["hero_id"]) for row in grants
                               if row["status"] in ("processing", "delivered")
                               and int(row["hero_id"]) not in owned}
                    heroes = [{"id": hero["id"], "name": hero["name"],
                               "icon_id": hero.get("icon_id"),
                               "status": ("owned" if hero["id"] in owned else
                                          "pending" if hero["id"] in pending else "missing"),
                               "level": (owned_rows[hero["id"]].get("LV")
                                         if hero["id"] in owned_rows else None),
                               "exp": (owned_rows[hero["id"]].get("EXP")
                                       if hero["id"] in owned_rows else None),
                               "evolve": (owned_rows[hero["id"]].get("EVOLVE")
                                          if hero["id"] in owned_rows else None),
                               "star": (owned_rows[hero["id"]].get("STAR")
                                        if hero["id"] in owned_rows else None),
                               "equip": (owned_rows[hero["id"]].get("EQUIP")
                                         if hero["id"] in owned_rows else None),
                               "max_evolve": evolve_caps.get(hero["id"])}
                              for hero in hero_catalog]
                    self._send_json(200, {
                        "heroes": heroes, "total": len(hero_catalog),
                        "owned": len(owned), "pending": len(pending),
                        "missing": len(hero_catalog) - len(owned | pending),
                        "player_level": player_level,
                        "online_status": online_status,
                    })
                except Exception:
                    LOG.exception("GM hero roster lookup failed player_id=%s", player_id)
                    self._send_json(503, {"error": "Hero roster unavailable"})
            elif re.fullmatch(r"/gm/api/player/[0-9]+", target.path):
                if sessions.get(self._cookie_token()) is None:
                    self._send_json(401, {"error": "Login required"})
                    return
                player_id = int(target.path.rsplit("/", 1)[1])
                try:
                    with connect_db() as db:
                        with db.cursor() as cursor:
                            cursor.execute(
                                f"SELECT {PLAYER_READ_COLUMNS} FROM hp_game_head.t_player WHERE PLAYER_ID=%s LIMIT 1",
                                (player_id,))
                            row = cursor.fetchone()
                    if row is None:
                        self._send_json(404, {"error": "Player not found"})
                    else:
                        self._send_json(200, {"player": _public_player(row)})
                except Exception:
                    LOG.exception("GM player detail lookup failed")
                    self._send_json(503, {"error": "Database lookup failed"})
            else:
                self._send_json(404, {"error": "Not found"})

        def do_POST(self):
            target = urlsplit(self.path)
            if target.path not in ("/gm/api/login", "/gm/api/logout", "/gm/api/gift-codes",
                                   "/gm/api/worldboss", "/gm/api/loot-config", "/gm/api/shop-config") and not re.fullmatch(
                                       r"/gm/api/player/[0-9]+/heroes", target.path):
                self._send_json(404, {"error": "Not found"})
                return
            if not self._require_origin():
                return
            try:
                data = self._read_json()
            except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "Invalid request body"})
                return

            if target.path == "/gm/api/login":
                address = self._client_address()
                if not limiter.allowed(address):
                    self._send_json(429, {"error": "Too many attempts; wait 5 minutes"})
                    return
                submitted_user = data.get("username")
                submitted_password = data.get("password")
                fields_valid = (isinstance(submitted_user, str)
                                and isinstance(submitted_password, str)
                                and len(submitted_user) <= 50
                                and len(submitted_password) <= 256)
                if fields_valid:
                    username_valid = hmac.compare_digest(submitted_user, username)
                    password_valid = verify_password(submitted_password, password_hash)
                    valid = username_valid & password_valid
                else:
                    valid = False
                if not valid:
                    limiter.failed(address)
                    self._send_json(401, {"error": "Invalid username or password"})
                    return
                limiter.succeeded(address)
                token, csrf = sessions.create(username)
                self._send_json(200, {"authenticated": True, "username": username, "csrf": csrf},
                                extra_headers=(("Set-Cookie",
                                                f"{COOKIE_NAME}={token}; Path=/gm; Max-Age={SESSION_SECONDS}; "
                                                "Secure; HttpOnly; SameSite=Strict"),))
                return

            session = self._session()
            if session is None:
                return
            hero_match = re.fullmatch(r"/gm/api/player/([0-9]+)/heroes", target.path)
            if hero_match:
                player_id = int(hero_match.group(1))
                hero_action = data.get("action")
                if hero_action in ("upgrade_one", "upgrade_all"):
                    if data.get("confirm") is not True:
                        self._send_json(400, {"error": "Confirm the hero evolution change"})
                        return
                    refresh_now = data.get("refresh_now", False)
                    if not isinstance(refresh_now, bool):
                        self._send_json(400, {"error": "Refresh choice must be explicit"})
                        return
                    if refresh_now and not api_limiter.allow(
                            f"hero-refresh:{session[1]}", 1, 300):
                        self._send_json(429, {
                            "error": "Chờ 5 phút trước khi yêu cầu nạp lại game core lần nữa"
                        })
                        return
                    if hero_action == "upgrade_one":
                        selected_hero = data.get("hero_id")
                        if (isinstance(selected_hero, bool) or not isinstance(selected_hero, int)
                                or selected_hero not in hero_ids):
                            self._send_json(400, {"error": "Choose a valid hero"})
                            return
                    else:
                        selected_hero = None
                    if not api_limiter.allow(f"hero-upgrade:{session[1]}", 5, 3600):
                        self._send_json(429, {"error": "Hero evolution limit reached"})
                        return
                    try:
                        result = upgrade_player_hero_evolve(
                            connect_db, player_id, hero_ids, hero_action, selected_hero)
                        refresh_status = "not_requested"
                        refresh_message = ""
                        if refresh_now:
                            if result["upgraded"]:
                                try:
                                    refresh = _worldboss_helper({"action": "restart"})
                                    if refresh.get("game_core_active"):
                                        refresh_status = "restarted"
                                        refresh_message = "Game core đã khởi động lại để nạp dữ liệu mới."
                                    else:
                                        refresh_status = "failed"
                                        refresh_message = "Đã nâng phẩm nhưng game core chưa khởi động lại."
                                except RuntimeError:
                                    refresh_status = "failed"
                                    refresh_message = "Đã nâng phẩm nhưng không khởi động lại được game core."
                            else:
                                refresh_status = "no_changes"
                                refresh_message = "Không có thay đổi nên game core không khởi động lại."
                        result["refresh_status"] = refresh_status
                        result["refresh_message"] = refresh_message
                        LOG.info(
                            "gm_audit admin=%s player_id=%s hero_evolve_action=%s upgraded=%s skipped=%s refresh=%s",
                            session[1], player_id, hero_action, len(result["upgraded"]),
                            result["skipped"], refresh_status)
                        self._send_json(200, result)
                    except LookupError as exc:
                        self._send_json(404, {"error": str(exc)})
                    except ValueError as exc:
                        self._send_json(400, {"error": str(exc)})
                    except RuntimeError as exc:
                        LOG.warning(
                            "gm_audit admin=%s player_id=%s hero_evolve_action=%s outcome=blocked detail=%s",
                            session[1], player_id, hero_action, str(exc))
                        self._send_json(409, {"error": str(exc)})
                    except Exception:
                        LOG.exception("GM hero evolve upgrade failed player_id=%s", player_id)
                        self._send_json(503, {"error": "Hero evolution update failed; refresh the roster"})
                    return
                if data.get("confirm") is not True:
                    self._send_json(400, {"error": "Confirm the hero grant request"})
                    return
                if not api_limiter.allow(f"hero-grant:{session[1]}", 3, 3600):
                    self._send_json(429, {"error": "Hero grant limit reached"})
                    return
                lock_name = f"tkgm_heroes_{player_id}"
                try:
                    with connect_db() as db:
                        with db.cursor() as cursor:
                            cursor.execute("SELECT GET_LOCK(%s,5) AS acquired", (lock_name,))
                            lock_row = cursor.fetchone()
                            if not lock_row or int(lock_row["acquired"] or 0) != 1:
                                self._send_json(409, {"error": "A hero grant is already running for this player"})
                                return
                            try:
                                cursor.execute(
                                    "SELECT PLAYER_ID FROM hp_game_head.t_player "
                                    "WHERE PLAYER_ID=%s LIMIT 1", (player_id,))
                                if cursor.fetchone() is None:
                                    self._send_json(404, {"error": "Player not found"})
                                    return
                                cursor.execute(
                                    "SELECT SLOT FROM hp_game_head.t_player_pet WHERE PLAYER_ID=%s",
                                    (player_id,))
                                owned = {int(row["SLOT"]) for row in cursor.fetchall()
                                         if row.get("SLOT") is not None and int(row["SLOT"]) in hero_ids}
                                cursor.execute(
                                    "SELECT hero_id,batch_token,status,mail_id,updated_at "
                                    "FROM hp_gm_head.tk_hero_grant WHERE player_id=%s",
                                    (player_id,))
                                grant_rows = cursor.fetchall()

                                processing_batches = {}
                                for row in grant_rows:
                                    if row["status"] == "processing":
                                        processing_batches.setdefault(row["batch_token"], []).append(row)
                                for token, batch_rows in processing_batches.items():
                                    batch_ids = sorted({int(row["hero_id"]) for row in batch_rows})
                                    pairs = [(8, hero_id) for hero_id in batch_ids]
                                    pairs.extend([(0, 0)] * (MAIL_ATTACHMENT_SLOTS - len(pairs)))
                                    content = f"Bo suu tap tuong #{token}."
                                    mail = None
                                    mail_id = next((int(row["mail_id"]) for row in batch_rows
                                                    if row.get("mail_id") is not None), None)
                                    if mail_id is not None:
                                        mail = _mail_by_id(cursor, mail_id, player_id, pairs, content)
                                    if mail is None:
                                        mail = _mail_by_content(cursor, player_id, pairs, content)
                                    if mail is not None:
                                        db.begin()
                                        cursor.execute(
                                            "UPDATE hp_gm_head.tk_hero_grant SET status='delivered', "
                                            "mail_id=%s,updated_at=UTC_TIMESTAMP() "
                                            "WHERE player_id=%s AND batch_token=%s",
                                            (int(mail["MailID"]), player_id, token))
                                        db.commit()
                                    else:
                                        updated_at = min(row["updated_at"] for row in batch_rows)
                                        age = (datetime.utcnow() - updated_at).total_seconds()
                                        if age >= HERO_GRANT_PROCESSING_SECONDS:
                                            db.begin()
                                            cursor.execute(
                                                "DELETE FROM hp_gm_head.tk_hero_grant "
                                                "WHERE player_id=%s AND batch_token=%s AND status='processing'",
                                                (player_id, token))
                                            db.commit()

                                cursor.execute(
                                    "SELECT hero_id,status FROM hp_gm_head.tk_hero_grant WHERE player_id=%s",
                                    (player_id,))
                                grant_rows = cursor.fetchall()
                                pending = {int(row["hero_id"]) for row in grant_rows
                                           if row["status"] in ("processing", "delivered")
                                           and int(row["hero_id"]) not in owned}
                                missing = [hero_id for hero_id in sorted(hero_ids)
                                           if hero_id not in owned and hero_id not in pending]
                                mails_sent = 0
                                heroes_sent = 0
                                chunks = [missing[i:i + HERO_GRANT_BATCH_SIZE]
                                          for i in range(0, len(missing), HERO_GRANT_BATCH_SIZE)]
                                for chunk in chunks:
                                    token = secrets.token_hex(16)
                                    content = f"Bo suu tap tuong #{token}."
                                    pairs = [(8, hero_id) for hero_id in chunk]
                                    pairs.extend([(0, 0)] * (MAIL_ATTACHMENT_SLOTS - len(pairs)))
                                    db.begin()
                                    for hero_id in chunk:
                                        cursor.execute(
                                            "INSERT INTO hp_gm_head.tk_hero_grant "
                                            "(player_id,hero_id,batch_token,status,mail_id,updated_at) "
                                            "VALUES (%s,%s,%s,'processing',NULL,UTC_TIMESTAMP()) "
                                            "ON DUPLICATE KEY UPDATE batch_token=VALUES(batch_token), "
                                            "status='processing',mail_id=NULL,updated_at=UTC_TIMESTAMP()",
                                            (player_id, hero_id, token))
                                    db.commit()
                                    args = [player_id, MAIL_SENDER, MAIL_TITLE, content, 1_296_000]
                                    for attachment_type, packed_value in pairs:
                                        args.extend((attachment_type, packed_value))
                                    cursor.execute(
                                        "CALL hp_game_head.P_CREATE_MAIL_WEB2(" +
                                        ",".join(["%s"] * len(args)) + ")", tuple(args))
                                    while cursor.nextset():
                                        pass
                                    cursor.execute("SELECT LAST_INSERT_ID() AS mail_id")
                                    inserted = cursor.fetchone()
                                    mail_id = (int(inserted["mail_id"])
                                               if inserted and inserted["mail_id"] else None)
                                    mail = (_mail_by_id(cursor, mail_id, player_id, pairs, content)
                                            if mail_id else None)
                                    if mail is None:
                                        mail = _mail_by_content(cursor, player_id, pairs, content)
                                    if mail is None:
                                        raise RuntimeError("Hero grant mail could not be verified")
                                    db.begin()
                                    cursor.execute(
                                        "UPDATE hp_gm_head.tk_hero_grant SET status='delivered', "
                                        "mail_id=%s,updated_at=UTC_TIMESTAMP() "
                                        "WHERE player_id=%s AND batch_token=%s",
                                        (int(mail["MailID"]), player_id, token))
                                    db.commit()
                                    mails_sent += 1
                                    heroes_sent += len(chunk)

                                cursor.execute(
                                    "SELECT hero_id,status FROM hp_gm_head.tk_hero_grant WHERE player_id=%s",
                                    (player_id,))
                                grant_rows = cursor.fetchall()
                                pending = {int(row["hero_id"]) for row in grant_rows
                                           if row["status"] in ("processing", "delivered")
                                           and int(row["hero_id"]) not in owned}
                                LOG.info(
                                    "gm_audit admin=%s player_id=%s hero_mail_count=%s hero_count=%s",
                                    session[1], player_id, mails_sent, heroes_sent)
                                self._send_json(200, {
                                    "sent": heroes_sent, "mails": mails_sent,
                                    "owned": len(owned), "pending": len(pending),
                                    "missing": len(hero_ids) - len(owned | pending),
                                })
                            finally:
                                cursor.execute("SELECT RELEASE_LOCK(%s)", (lock_name,))
                except Exception:
                    LOG.exception("GM hero grant failed player_id=%s", player_id)
                    self._send_json(503, {"error": "Hero grant failed; refresh the roster before retrying"})
                return
            if target.path == "/gm/api/gift-codes":
                if not api_limiter.allow(f"gift-create:{session[1]}", 10, 3600):
                    self._send_json(429, {"error": "Gift code creation limit reached"})
                    return
                fields = ("count", "max_claims", "expires_in_days")
                values = [data.get(field) for field in fields]
                if any(isinstance(value, bool) or not isinstance(value, int) for value in values):
                    self._send_json(400, {"error": "Code count and limits must be integers"})
                    return
                count, max_claims, expiry_days = values
                if not 1 <= count <= 100 or not 1 <= max_claims <= 1_000_000:
                    self._send_json(400, {"error": "Code count or redemption limit is invalid"})
                    return
                if not 0 <= expiry_days <= 3_650:
                    self._send_json(400, {"error": "Expiry days must be from 0 to 3650"})
                    return
                raw_rewards = data.get("rewards")
                if raw_rewards is None and "item_id" in data and "quantity" in data:
                    raw_rewards = [{"type": "item", "item_id": data.get("item_id"),
                                    "quantity": data.get("quantity")}]
                try:
                    rewards = _validate_rewards(raw_rewards, item_ids, hero_ids)
                except ValueError as exc:
                    self._send_json(400, {"error": str(exc)})
                    return
                custom_code = str(data.get("custom_code") or "").strip().upper()
                if custom_code and (not GIFT_CODE_PATTERN.fullmatch(custom_code) or count != 1):
                    self._send_json(400, {
                        "error": "Custom codes use 4-32 letters, numbers, _ or -; create one custom code at a time"
                    })
                    return
                expires_at = datetime.utcnow() + timedelta(days=expiry_days) if expiry_days else None
                created_codes = []
                legacy_item = next((reward for reward in rewards if reward["type"] == "item"), None)
                item_id = legacy_item["item_id"] if legacy_item else 0
                quantity = legacy_item["quantity"] if legacy_item else 0
                bundle_json = json.dumps(rewards, ensure_ascii=False, separators=(",", ":"))
                try:
                    with connect_db() as db:
                        db.begin()
                        with db.cursor() as cursor:
                            codes_to_create = ([custom_code] if custom_code else
                                               ["TK-" + secrets.token_hex(10).upper()
                                                for _ in range(count)])
                            for code in codes_to_create:
                                code_hash = hashlib.sha256(code.encode("ascii")).digest()
                                cursor.execute("SELECT code_id FROM hp_gm_head.tk_gift_code WHERE code_hash=%s",
                                               (code_hash,))
                                if cursor.fetchone() is not None:
                                    db.rollback()
                                    self._send_json(409, {"error": "This gift code already exists"})
                                    return
                                cursor.execute(
                                    "INSERT INTO hp_gm_head.tk_gift_code "
                                    "(code_hash,code_hint,item_id,quantity,reward_bundle,max_claims,claim_count,expires_at,created_by) "
                                    "VALUES (%s,%s,%s,%s,%s,%s,0,%s,%s)",
                                    (code_hash, code[-6:], item_id, quantity, bundle_json, max_claims,
                                     expires_at, session[1]))
                                created_codes.append(code)
                        db.commit()
                    reward_kinds = ",".join(sorted({reward["type"] for reward in rewards}))
                    LOG.info("gm_audit admin=%s gift_codes_created=%s reward_kinds=%s reward_count=%s max_claims=%s",
                             session[1], len(created_codes), reward_kinds, len(rewards), max_claims)
                    self._send_json(201, {"codes": created_codes})
                except Exception:
                    LOG.exception("GM gift code creation failed admin=%s", session[1])
                    self._send_json(503, {"error": "Gift codes could not be created"})
                return
            if target.path == "/gm/api/worldboss":
                if not api_limiter.allow(f"worldboss:{session[1]}", 10, 3600):
                    self._send_json(429, {"error": "Event change limit reached"})
                    return
                action = data.get("action")
                if action == "update":
                    payload = {
                        "action": "update",
                        "boss_id": data.get("boss_id"),
                        "open_time": data.get("open_time"),
                        "close_time": data.get("close_time"),
                        "rewards": data.get("rewards"),
                        "restart_now": data.get("restart_now") is True,
                    }
                elif action == "restart":
                    payload = {"action": "restart"}
                else:
                    self._send_json(400, {"error": "Unsupported event action"})
                    return
                try:
                    result = _worldboss_helper(payload)
                    LOG.info("gm_audit admin=%s worldboss_action=%s boss_id=%s restart=%s",
                             session[1], action, payload.get("boss_id", "all"),
                             bool(payload.get("restart_now")) or action == "restart")
                    self._send_json(200, result)
                except RuntimeError as exc:
                    self._send_json(503, {"error": str(exc)})
                return
            if target.path == "/gm/api/shop-config":
                if not api_limiter.allow(f"shop-update:{session[1]}", 20, 3600):
                    self._send_json(429, {"error": "Shop config change limit reached"})
                    return
                restart_now = data.get("restart_now")
                if data.get("action") == "restart":
                    payload = {"action": "restart"}
                elif data.get("action") == "update" and isinstance(restart_now, bool):
                    payload = {"action": "shop_update", "group_id": data.get("group_id"),
                               "rows": data.get("rows"), "restart_now": restart_now}
                else:
                    self._send_json(400, {"error": "Unsupported shop config action"})
                    return
                try:
                    result = _worldboss_helper(payload)
                    LOG.info("gm_audit admin=%s shop_action=%s group_id=%s restart=%s",
                             session[1], data.get("action"), data.get("group_id", "-"),
                             bool(data.get("restart_now")) or data.get("action") == "restart")
                    self._send_json(200, result)
                except RuntimeError as exc:
                    self._send_json(503, {"error": str(exc)})
                return
            if target.path == "/gm/api/loot-config":
                if not api_limiter.allow(f"loot-update:{session[1]}", 20, 3600):
                    self._send_json(429, {"error": "Reward config change limit reached"})
                    return
                action = data.get("action")
                if action == "update":
                    restart_now = data.get("restart_now")
                    if not isinstance(restart_now, bool):
                        self._send_json(400, {"error": "Restart choice must be explicit"})
                        return
                    payload = {
                        "action": "loot_update",
                        "file": data.get("file"),
                        "group_id": data.get("group_id"),
                        "rows": data.get("rows"),
                        "restart_now": restart_now,
                    }
                elif action == "wheel_schedule":
                    restart_now = data.get("restart_now")
                    if not isinstance(restart_now, bool):
                        self._send_json(400, {"error": "Restart choice must be explicit"})
                        return
                    payload = {
                        "action": "wheel_schedule_update",
                        "wheel_id": data.get("wheel_id"),
                        "start_time": data.get("start_time"),
                        "end_time": data.get("end_time"),
                        "restart_now": restart_now,
                    }
                elif action == "restart":
                    payload = {"action": "restart"}
                else:
                    self._send_json(400, {"error": "Unsupported reward config action"})
                    return
                try:
                    result = _worldboss_helper(payload)
                    LOG.info("gm_audit admin=%s loot_action=%s file=%s group_id=%s wheel_id=%s restart=%s",
                             session[1], action, data.get("file", "-"),
                             data.get("group_id", "-"), data.get("wheel_id", "-"),
                             bool(data.get("restart_now")) or action == "restart")
                    self._send_json(200, result)
                except RuntimeError as exc:
                    self._send_json(503, {"error": str(exc)})
                return
            sessions.remove(session[0])
            self._send_json(200, {"authenticated": False},
                            extra_headers=(("Set-Cookie",
                                            f"{COOKIE_NAME}=; Path=/gm; Max-Age=0; "
                                            "Secure; HttpOnly; SameSite=Strict"),))

        def do_PATCH(self):
            target = urlsplit(self.path)
            if not re.fullmatch(r"/gm/api/player/[0-9]+", target.path):
                self._send_json(404, {"error": "Not found"})
                return
            if not self._require_origin():
                return
            session = self._session()
            if session is None:
                return
            if not api_limiter.allow(f"update:{session[1]}", 20, 60):
                self._send_json(429, {"error": "Update rate limit reached"})
                return
            try:
                data = self._read_json()
            except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "Invalid request body"})
                return
            if not data or any(key not in EDITABLE_FIELDS for key in data):
                self._send_json(400, {"error": "No valid player fields supplied"})
                return
            changes: dict[str, int] = {}
            for public_field, value in data.items():
                column, minimum, maximum = EDITABLE_FIELDS[public_field]
                if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
                    self._send_json(400, {"error": f"Invalid value for {public_field}"})
                    return
                changes[column] = value
            player_id = int(target.path.rsplit("/", 1)[1])
            try:
                with connect_db() as db:
                    with db.cursor() as cursor:
                        cursor.execute(
                            f"SELECT {PLAYER_READ_COLUMNS} FROM hp_game_head.t_player WHERE PLAYER_ID=%s LIMIT 1",
                            (player_id,))
                        before = cursor.fetchone()
                        if before is None:
                            self._send_json(404, {"error": "Player not found"})
                            return
                        assignments = ", ".join(f"{column}=%s" for column in changes)
                        cursor.execute(f"UPDATE hp_game_head.t_player SET {assignments} WHERE PLAYER_ID=%s",
                                       (*changes.values(), player_id))
                        cursor.execute(
                            f"SELECT {PLAYER_READ_COLUMNS} FROM hp_game_head.t_player WHERE PLAYER_ID=%s LIMIT 1",
                            (player_id,))
                        after = cursor.fetchone()
                change_summary = {
                    EDITABLE_FIELDS[public][0]: {"from": before[EDITABLE_FIELDS[public][0]], "to": value}
                    for public, value in data.items()
                }
                LOG.info("gm_audit admin=%s player_id=%s changes=%s",
                         session[1], player_id,
                         json.dumps(change_summary, ensure_ascii=True, default=str, separators=(",", ":")))
                self._send_json(200, {"player": _public_player(after)})
            except Exception:
                LOG.exception("GM player update failed player_id=%s", player_id)
                self._send_json(503, {"error": "Database update failed"})

        def log_message(self, _format, *args):
            # The default access log includes query strings. Gift redemption
            # carries the full code and player ID there; log only the sanitized
            # outcome category in _redeem_gift_code instead.
            return

    class Server(ThreadingHTTPServer):
        daemon_threads = True
        allow_reuse_address = True

    return Server((bind, port), Handler)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Private TTYX web GM")
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", default=8091, type=int)
    parser.add_argument("--origin", default="https://loltk.teck.io.vn")
    parser.add_argument("--mysql-options", default="/etc/loltk/gm-web.cnf")
    parser.add_argument("--mysql-socket", default="/run/mysqld/mysqld.sock")
    args = parser.parse_args()

    username = os.environ.get("GM_ADMIN_USER", "")
    password_hash = os.environ.get("GM_ADMIN_PASSWORD_HASH", "")
    if not re.fullmatch(r"[A-Za-z0-9_.@-]{3,50}", username):
        parser.error("GM_ADMIN_USER must be configured")
    if parse_password_hash(password_hash) is None:
        parser.error("GM_ADMIN_PASSWORD_HASH must be a valid PBKDF2 hash")
    if not args.origin.startswith("https://"):
        parser.error("GM origin must use HTTPS")
    try:
        connector = make_db_connector(args.mysql_options, args.mysql_socket)
    except RuntimeError as exc:
        parser.error(str(exc))
    server = create_server(bind=args.bind, port=args.port, origin=args.origin,
                           username=username, password_hash=password_hash,
                           connect_db=connector)
    LOG.info("GM web listening on %s:%s", args.bind, args.port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()

