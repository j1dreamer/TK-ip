"""Narrow experimental login bridge to restored legacy game procedures.

The IPA-to-server password transformation is unknown. This adapter explicitly
tries MD5(raw UTF-8 password), and refuses accounts whose state cannot be
conservatively interpreted from the recovered procedure result.
"""
from __future__ import annotations

import hashlib

from account_repository import lookup_account


class LegacyMySQLLoginStore:
    def __init__(self, connection_factory):
        self._connect = connection_factory

    def register(self, username: str, password: str) -> None:
        # P_CREATE_ACCOUNT has no reliable result for duplicates and its
        # uniqueness/race guarantees have not been established.
        return None

    def verify(self, username: str, password: str) -> bool:
        digest = hashlib.md5(password.encode('utf-8'), usedforsecurity=False).hexdigest()
        connection = self._connect()
        try:
            cursor = connection.cursor()
            try:
                # The recovered login procedure does not return DEVICEID, and
                # accepts NULL device ID. Refuse device-bound accounts rather
                # than silently bypassing device-lock behavior.
                cursor.execute(
                    'SELECT DEVICEID FROM hp_account_head.t_mall_account '
                    'WHERE ACCOUNT = %s LIMIT 2', (username,))
                account_rows = cursor.fetchall()
            finally:
                cursor.close()
            if len(account_rows) != 1 or account_rows[0][0] not in (None, ''):
                return False

            rows = lookup_account(connection, username, digest, None)
            # Current procedure evidence selects 15 columns. Reject an
            # unexpected result shape, ambiguity, non-NULL expiry/lock date,
            # or phone lock rather than interpreting unknown account state.
            if len(rows) != 1 or len(rows[0]) != 15:
                return False
            row = rows[0]
            # PyMySQL returns BIT(1) as bytes on the restored MySQL 5.5
            # schema; only the explicit zero bit is equivalent to integer 0.
            if row[4] is not None or row[10] is not None or row[11] not in (None, 0, False, b'\x00', b'0'):
                return False
            # The legacy manager also reads network and secondary account
            # restrictions. Their full semantics are not yet recovered: fail
            # closed instead of silently accepting accounts with such values.
            if any(row[index] not in (None, '') for index in (6, 7, 8, 12, 14)):
                return False
            if row[13] not in (None, 2):
                return False
            return True
        finally:
            connection.close()
