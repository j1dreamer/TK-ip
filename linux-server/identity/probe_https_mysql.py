"""Loopback-only synthetic HTTPS probe against an isolated recovered database."""
import argparse
import json
import ssl
import threading
import urllib.parse
import urllib.request
import uuid

import pymysql
from identity.legacy_mysql import LegacyMySQLLoginStore
from identity.service import create_server_for_store


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--socket', required=True)
    parser.add_argument('--cert', required=True)
    parser.add_argument('--key', required=True)
    args = parser.parse_args()
    name = 'tkprobe' + uuid.uuid4().hex[:16]
    password = 'synthetic-only-password'

    def connect():
        return pymysql.connect(unix_socket=args.socket, user='root', autocommit=True)

    db = connect()
    created = False
    server = None
    try:
        with db.cursor() as cursor:
            cursor.execute('CALL hp_account_head.P_CREATE_ACCOUNT(%s, MD5(%s), %s)',
                           (name, password, ''))
            created = True
            while cursor.nextset():
                pass
        server = create_server_for_store(LegacyMySQLLoginStore(connect), args.cert,
                                         args.key, '127.0.0.1', 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        context = ssl.create_default_context(cafile=args.cert)

        def request(secret):
            query = urllib.parse.urlencode({'action': 'login', 'user': name, 'pass': secret})
            url = f'https://localhost:{server.server_port}/loginproxy/auth.php?{query}'
            with urllib.request.urlopen(url, context=context, timeout=5) as response:
                return json.load(response)['status']

        correct, incorrect = request(password), request('incorrect-synthetic-password')
        print('Correct password status:', correct)
        print('Incorrect password status:', incorrect)
        if correct != 0 or incorrect == 0:
            raise SystemExit('HTTPS identity probe failed')
    finally:
        if server is not None:
            server.shutdown()
            server.server_close()
        if created:
            with db.cursor() as cursor:
                cursor.execute('DELETE FROM hp_account_head.t_mall_account '
                               'WHERE ACCOUNT=%s AND PASSWORD=MD5(%s)', (name, password))
                print('Synthetic accounts removed:', cursor.rowcount)
        db.close()


if __name__ == '__main__':
    main()
