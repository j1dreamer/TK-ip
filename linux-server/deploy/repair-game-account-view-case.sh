#!/usr/bin/env bash
set -euo pipefail
umask 077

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

ensure_view t_account

required_view_columns=$(db_query -e "SELECT COUNT(DISTINCT COLUMN_NAME) FROM information_schema.columns WHERE BINARY TABLE_SCHEMA=BINARY 'hp_game_head' AND BINARY TABLE_NAME=BINARY 't_account' AND COLUMN_NAME IN ('ACCOUNT','PASSWORD','DEVICEID','POINT','POINTTYPE','EXPIRETIME','IP','IPMASK','ADV_PASSWORD','LV','LOCK_TIME','PHONE_LOCK','ID_CARD','FATIGUE_TYPE','GUARD_PWD')")
if [[ "$required_view_columns" != 15 ]]; then
    echo "hp_game_head.t_account is missing required login columns ($required_view_columns/15); no routines changed." >&2
    exit 1
fi

create_account_procedure() {
    local name=$1
    "$dbcli" --protocol=socket --user=root hp_game_head <<SQL
DELIMITER //
CREATE DEFINER='root'@'localhost' PROCEDURE \`$name\`(IN sAccount VARCHAR(50), IN sMD5Password VARCHAR(33), IN sDeviceID VARCHAR(50))
BEGIN
    DECLARE locktime DATE;
    SELECT LOCK_TIME INTO locktime FROM t_locked_device WHERE DEVICE_ID=sDeviceID;
    SELECT ACCOUNT, \`PASSWORD\`, POINT, POINTTYPE, EXPIRETIME, NOW(), IP, IPMASK, ADV_PASSWORD, LV,
           CASE
               WHEN (sDeviceID IS NULL OR locktime IS NULL) THEN t_account.LOCK_TIME
               WHEN (locktime > t_account.LOCK_TIME OR t_account.LOCK_TIME IS NULL) THEN locktime
               ELSE t_account.LOCK_TIME
           END AS LOCK_TIME,
           IFNULL(PHONE_LOCK, 0), IFNULL(ID_CARD, ''), IFNULL(FATIGUE_TYPE, 2), IFNULL(GUARD_PWD, '')
      FROM t_account AS t_account
     WHERE ACCOUNT=sAccount AND \`PASSWORD\`=sMD5Password;
END//
DELIMITER ;
SQL
}

create_device_procedure() {
    local name=$1
    "$dbcli" --protocol=socket --user=root hp_game_head <<SQL
DELIMITER //
CREATE DEFINER='root'@'localhost' PROCEDURE \`$name\`(IN sDeviceID VARCHAR(50))
BEGIN
    SELECT ACCOUNT, \`PASSWORD\`, POINT, POINTTYPE, EXPIRETIME, NOW(), IP, IPMASK, ADV_PASSWORD, LV, LOCK_TIME,
           IFNULL(PHONE_LOCK, 0) AS PHONE_LOCK, IFNULL(ID_CARD, ''), IFNULL(FATIGUE_TYPE, 2), IFNULL(GUARD_PWD, '')
      FROM t_account
     WHERE DEVICEID=sDeviceID;
END//
DELIMITER ;
SQL
}

cleanup_probes() {
    db_query -e "DROP PROCEDURE IF EXISTS hp_game_head.\`$probe_account\`; DROP PROCEDURE IF EXISTS hp_game_head.\`$probe_device\`" >/dev/null 2>&1 || true
}

account_proc_fixed=$(db_query -e "SELECT COUNT(*) FROM information_schema.routines WHERE ROUTINE_SCHEMA='hp_game_head' AND ROUTINE_NAME='P_LOGINSERVER_CHECKACCOUNT2' AND ROUTINE_TYPE='PROCEDURE' AND ROUTINE_DEFINITION LIKE '%FROM t_account AS t_account%' AND ROUTINE_DEFINITION LIKE '%sMD5Password%'")
device_proc_fixed=$(db_query -e "SELECT COUNT(*) FROM information_schema.routines WHERE ROUTINE_SCHEMA='hp_game_head' AND ROUTINE_NAME='P_LOGINSERVER_CHECKDEVICEID' AND ROUTINE_TYPE='PROCEDURE' AND ROUTINE_DEFINITION LIKE '%FROM t_account%' AND ROUTINE_DEFINITION LIKE '%DEVICEID%'")

if [[ "$account_proc_fixed" == 1 && "$device_proc_fixed" == 1 ]]; then
    echo 'Login procedures already use lower-case table names.'
else
    account_proc_legacy=$(db_query -e "SELECT COUNT(*) FROM information_schema.routines WHERE ROUTINE_SCHEMA='hp_game_head' AND ROUTINE_NAME='P_LOGINSERVER_CHECKACCOUNT2' AND ROUTINE_TYPE='PROCEDURE' AND ROUTINE_DEFINITION LIKE '%FROM T_ACCOUNT%' AND ROUTINE_DEFINITION LIKE '%t_locked_device%' AND ROUTINE_DEFINITION LIKE '%sMD5Password%'")
    device_proc_legacy=$(db_query -e "SELECT COUNT(*) FROM information_schema.routines WHERE ROUTINE_SCHEMA='hp_game_head' AND ROUTINE_NAME='P_LOGINSERVER_CHECKDEVICEID' AND ROUTINE_TYPE='PROCEDURE' AND ROUTINE_DEFINITION LIKE '%FROM T_ACCOUNT%' AND ROUTINE_DEFINITION LIKE '%DEVICEID%'")
    if [[ "$account_proc_legacy" != 1 || "$device_proc_legacy" != 1 ]]; then
        echo 'Expected legacy login procedures were not found; no routines changed.' >&2
        exit 1
    fi

    backup_file="/root/tk-login-routines-$(date -u +%Y%m%dT%H%M%SZ)-$$.txt"
    "$dbcli" --protocol=socket --user=root --batch --raw -e \
        'SHOW CREATE PROCEDURE hp_game_head.P_LOGINSERVER_CHECKACCOUNT2; SHOW CREATE PROCEDURE hp_game_head.P_LOGINSERVER_CHECKDEVICEID' \
        > "$backup_file"
    chmod 600 "$backup_file"
    echo "Saved original routine definitions to $backup_file"

    probe_suffix=$$
    probe_account="P_LOGINSERVER_CHECKACCOUNT2_CASEPROBE$probe_suffix"
    probe_device="P_LOGINSERVER_CHECKDEVICEID_CASEPROBE$probe_suffix"
    trap cleanup_probes EXIT

    create_account_procedure "$probe_account"
    create_device_procedure "$probe_device"
    db_query -e "CALL hp_game_head.\`$probe_account\`('__case_repair_probe__','00000000000000000000000000000000','__case_repair_probe__')" >/dev/null
    db_query -e "CALL hp_game_head.\`$probe_device\`('__case_repair_probe__')" >/dev/null
    cleanup_probes
    trap - EXIT
    echo 'LOWERCASE_ALIAS_PROBE_OK'

    db_query -e 'DROP PROCEDURE hp_game_head.P_LOGINSERVER_CHECKACCOUNT2; DROP PROCEDURE hp_game_head.P_LOGINSERVER_CHECKDEVICEID'
    create_account_procedure P_LOGINSERVER_CHECKACCOUNT2
    create_device_procedure P_LOGINSERVER_CHECKDEVICEID
fi

db_query -e 'SELECT 1 FROM hp_game_head.t_account LIMIT 0' >/dev/null
db_query -e "CALL hp_game_head.P_LOGINSERVER_CHECKACCOUNT2('__case_repair_probe__','00000000000000000000000000000000','__case_repair_probe__')" >/dev/null
db_query -e "CALL hp_game_head.P_LOGINSERVER_CHECKDEVICEID('__case_repair_probe__')" >/dev/null

echo 'ACCOUNT_VIEW_QUERY_OK'
echo 'LOGIN_PROCEDURE_READ_ONLY_PROBE_OK'
echo 'DEVICE_PROCEDURE_READ_ONLY_PROBE_OK'
echo 'Login procedures now use a consistent lower-case table alias.'
echo 'No account rows or player data were changed.'
