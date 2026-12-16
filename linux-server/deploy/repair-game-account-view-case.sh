#!/usr/bin/env bash
set -euo pipefail

if [[ $(id -u) -ne 0 ]]; then
    echo 'Run as root: sudo bash repair-game-account-view-case.sh' >&2
    exit 1
fi

if command -v mariadb >/dev/null 2>&1; then
    dbcli=$(command -v mariadb)
elif command -v mysql >/dev/null 2>&1; then
    dbcli=$(command -v mysql)
else
    echo 'Neither mariadb nor mysql client is installed.' >&2
    exit 1
fi

db_query() {
    "$dbcli" --protocol=socket --user=root --batch --skip-column-names "$@"
}

case_mode=$(db_query -e 'SELECT @@lower_case_table_names')
if [[ "$case_mode" != 0 && "$case_mode" != 1 ]]; then
    echo "Unsupported lower_case_table_names value: $case_mode" >&2
    exit 1
fi

source_table=$(db_query -e "SELECT COUNT(*) FROM information_schema.tables WHERE BINARY TABLE_SCHEMA=BINARY 'hp_account_head' AND BINARY TABLE_NAME=BINARY 't_mall_account' AND TABLE_TYPE='BASE TABLE'")
if [[ "$source_table" != 1 ]]; then
    echo 'Expected hp_account_head.t_mall_account base table is missing; no changes made.' >&2
    exit 1
fi

required_columns=$(db_query -e "SELECT COUNT(DISTINCT COLUMN_NAME) FROM information_schema.columns WHERE BINARY TABLE_SCHEMA=BINARY 'hp_account_head' AND BINARY TABLE_NAME=BINARY 't_mall_account' AND COLUMN_NAME IN ('ID','ACCOUNT','DEVICEID','POINT','BONUS','VALIDE_DATE','PASSWORD','ADV_PASSWORD','REALNAME','CREATETIME','EXPIRETIME','POINTTYPE','IP','IPMASK','LV','LOCK_TIME','PHONE_LOCK','ID_CARD','FATIGUE_TYPE','GUARD_PWD','LAST_LOGIN_SERVER')")
if [[ "$required_columns" != 21 ]]; then
    echo "Account source schema is incomplete ($required_columns/21 required columns); no changes made." >&2
    exit 1
fi

object_type() {
    local name=$1
    db_query -e "SELECT TABLE_TYPE FROM information_schema.tables WHERE BINARY TABLE_SCHEMA=BINARY 'hp_game_head' AND BINARY TABLE_NAME=BINARY '$name' LIMIT 1"
}

create_view() {
    local name=$1
    "$dbcli" --protocol=socket --user=root hp_game_head <<SQL
CREATE ALGORITHM=UNDEFINED DEFINER='root'@'localhost' SQL SECURITY DEFINER VIEW \`$name\` AS
SELECT
    \`ID\` AS \`ID\`,
    \`ACCOUNT\` AS \`ACCOUNT\`,
    \`DEVICEID\` AS \`DEVICEID\`,
    \`POINT\` AS \`POINT\`,
    \`BONUS\` AS \`BONUS\`,
    \`VALIDE_DATE\` AS \`VALIDE_DATE\`,
    \`PASSWORD\` AS \`PASSWORD\`,
    \`ADV_PASSWORD\` AS \`ADV_PASSWORD\`,
    \`REALNAME\` AS \`REALNAME\`,
    \`CREATETIME\` AS \`CREATETIME\`,
    \`EXPIRETIME\` AS \`EXPIRETIME\`,
    \`POINTTYPE\` AS \`POINTTYPE\`,
    \`IP\` AS \`IP\`,
    \`IPMASK\` AS \`IPMASK\`,
    \`LV\` AS \`LV\`,
    \`LOCK_TIME\` AS \`LOCK_TIME\`,
    \`PHONE_LOCK\` AS \`PHONE_LOCK\`,
    \`ID_CARD\` AS \`ID_CARD\`,
    \`FATIGUE_TYPE\` AS \`FATIGUE_TYPE\`,
    \`GUARD_PWD\` AS \`GUARD_PWD\`,
    \`LAST_LOGIN_SERVER\` AS \`LAST_LOGIN_SERVER\`
FROM \`hp_account_head\`.\`t_mall_account\`;
SQL
    echo "Created hp_game_head.$name view."
}

ensure_view() {
    local name=$1
    local kind
    kind=$(object_type "$name")
    if [[ -z "$kind" ]]; then
        create_view "$name"
    elif [[ "$kind" == VIEW ]]; then
        echo "Already present: hp_game_head.$name"
    else
        echo "hp_game_head.$name exists as $kind; refusing to replace it." >&2
        exit 1
    fi
}

if [[ "$case_mode" == 0 ]]; then
    # The recovered procedure uses T_ACCOUNT in FROM and t_account as a qualifier.
    ensure_view T_ACCOUNT
    ensure_view t_account
else
    # With case-folding enabled, a single lower-case view resolves both spellings.
    kind_upper=$(object_type T_ACCOUNT)
    kind_lower=$(object_type t_account)
    if [[ -n "$kind_upper" && "$kind_upper" != VIEW ]] || [[ -n "$kind_lower" && "$kind_lower" != VIEW ]]; then
        echo 'hp_game_head already has a non-view t_account object; refusing to change it.' >&2
        exit 1
    fi
    if [[ -z "$kind_upper" && -z "$kind_lower" ]]; then
        create_view t_account
    else
        echo 'Account view already present under case-insensitive table naming.'
    fi
fi

db_query -e 'SELECT 1 FROM hp_game_head.T_ACCOUNT LIMIT 0' >/dev/null
db_query -e "CALL hp_game_head.P_LOGINSERVER_CHECKACCOUNT2('__case_repair_probe__','00000000000000000000000000000000','__case_repair_probe__')" >/dev/null
db_query -e "CALL hp_game_head.P_LOGINSERVER_CHECKDEVICEID('__case_repair_probe__')" >/dev/null

echo 'ACCOUNT_VIEW_QUERY_OK'
echo 'LOGIN_PROCEDURE_READ_ONLY_PROBE_OK'
echo 'DEVICE_PROCEDURE_READ_ONLY_PROBE_OK'
echo 'No account rows or player data were changed.'
