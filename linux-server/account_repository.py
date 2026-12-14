"""Access legacy account procedures using a caller-provided DB-API connection.

This module only retrieves records; it does not authenticate a client or decide
whether an account is allowed to log in. Returned rows can contain secrets.
"""
import re

_MD5_HEX = re.compile(r'[0-9a-fA-F]{32}\Z')


def _query(connection, sql, arguments):
    cursor = connection.cursor()
    try:
        cursor.execute(sql, arguments)
        rows = cursor.fetchall()
        # CALL can leave additional result sets; consume them before reuse of the
        # connection. No extra result set is interpreted as an account record.
        nextset = getattr(cursor, 'nextset', None)
        if nextset:
            while nextset():
                if cursor.description:
                    cursor.fetchall()
        return rows
    finally:
        cursor.close()


def lookup_account(connection, account: str, password_md5: str, device_id: str | None):
    """Retrieve the original procedure result; do not log arguments or rows."""
    if not isinstance(account, str) or not 1 <= len(account) <= 50 or '\0' in account:
        raise ValueError('invalid account')
    if not isinstance(password_md5, str) or not _MD5_HEX.fullmatch(password_md5):
        raise ValueError('password hash must contain exactly 32 hexadecimal characters')
    if device_id is not None and (not isinstance(device_id, str) or len(device_id) > 50 or '\0' in device_id):
        raise ValueError('invalid device ID')
    return _query(connection, 'CALL hp_game_head.P_LOGINSERVER_CHECKACCOUNT2(%s, %s, %s)',
                  (account, password_md5, device_id))


def lookup_device(connection, device_id: str):
    """Retrieve all rows for a device; a caller must reject ambiguous results."""
    if not isinstance(device_id, str) or not 1 <= len(device_id) <= 50 or '\0' in device_id:
        raise ValueError('invalid device ID')
    return _query(connection, 'CALL hp_game_head.P_LOGINSERVER_CHECKDEVICEID(%s)', (device_id,))
