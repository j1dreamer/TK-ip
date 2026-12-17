"""Legacy player data access. Requires migrated and verified procedures.

P_GET_PLAYER_DATA can create a player when an account has none. Its empty
account branch returns all players, so this wrapper requires a nonempty account.
The recovered P_CREATE_PLAYER chooses MAX(PLAYER_ID)+1 without an observed
lock; concurrent creation can race. Do not expose this path to concurrent
production requests until the database allocation/transaction is fixed and
verified. This module does not authorize callers or implement gameplay.
"""
from account_repository import _query


def get_or_create_for_account(connection, account: str):
    if not isinstance(account, str) or not 1 <= len(account) <= 50 or not account.strip() or '\0' in account:
        raise ValueError('invalid account')
    return _query(connection, 'CALL hp_game_head.P_GET_PLAYER_DATA(%s)', (account,))


def get_by_player_id(connection, player_id: int):
    if isinstance(player_id, bool) or not isinstance(player_id, int) or not 1 <= player_id <= 2147483647:
        raise ValueError('invalid player ID')
    return _query(connection, 'CALL hp_game_head.P_GET_PLAYER_DATA_BY_ID(%s)', (player_id,))
