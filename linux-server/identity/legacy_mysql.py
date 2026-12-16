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

    def register(self, username: str, password: str) -> bool:
        """Create an account with the same fields as the recovered procedure.

        A MySQL named lock serializes registrations made through this service.
        The account is re-read after insertion so success means the
        expected password digest is actually present.
        """
        digest = hashlib.md5(password.encode('utf-8'), usedforsecurity=False).hexdigest()
        lock_suffix = hashlib.sha256(username.casefold().encode('utf-8')).hexdigest()[:40]
        lock_name = f'tk_register_{lock_suffix}'
        connection = self._connect()
        try:
            cursor = connection.cursor()
            lock_acquired = False
            try:
                cursor.execute('SELECT GET_LOCK(%s, 5)', (lock_name,))
                lock_row = cursor.fetchone()
                lock_acquired = bool(lock_row and lock_row[0] == 1)
                if not lock_acquired:
                    raise TimeoutError('account registration lock unavailable')

                cursor.execute(
                    'SELECT COUNT(*) FROM hp_account_head.t_mall_account WHERE ACCOUNT = %s',
                    (username,))
                if cursor.fetchone()[0]:
                    return False

                # P_CREATE_ACCOUNT's recovered body only inserts these four
                # fields. Use the equivalent statement directly so live
                # deployments do not depend on a possibly missing legacy
                # routine DEFINER account.
                cursor.execute(
                    'INSERT INTO hp_account_head.t_mall_account '
                    '(ACCOUNT, PASSWORD, CREATETIME, GUARD_PWD) '
                    'VALUES (%s, %s, NOW(), %s)',
                    (username, digest, ''))

                cursor.execute(
                    'SELECT COUNT(*) FROM hp_account_head.t_mall_account '
                    'WHERE ACCOUNT = %s AND PASSWORD = %s',
                    (username, digest))
                return cursor.fetchone()[0] == 1
            finally:
                if lock_acquired:
                    try:
                        cursor.execute('SELECT RELEASE_LOCK(%s)', (lock_name,))
                        cursor.fetchone()
                    except Exception:
                        pass
                cursor.close()
        finally:
            connection.close()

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
