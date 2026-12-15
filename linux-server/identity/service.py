"""Experimental HTTP or HTTPS endpoint for IPA-shaped identity requests.

The SQLite and legacy-MySQL backends have separate limits documented alongside
their implementations; neither establishes full IPA compatibility.
"""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import os
import secrets
import sqlite3
import ssl
import threading
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from ios_auth_request import parse_auth_query
from ios_auth_response import encode_auth_response
from identity.proxy_bridge import handle_query as handle_game_proxy_query

ITERATIONS = 310_000
SALT_BYTES = 16
HASH_BYTES = 32


class IdentityStore:
    def __init__(self, database: str):
        self.database = str(database)
        Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        with closing(self._connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS identity_users (
                username TEXT PRIMARY KEY COLLATE BINARY,
                salt BLOB NOT NULL,
                password_hash BLOB NOT NULL,
                iterations INTEGER NOT NULL
            )""")
        if os.name != 'nt':
            os.chmod(self.database, 0o600)

    def _connect(self):
        db = sqlite3.connect(self.database, timeout=5, isolation_level='IMMEDIATE')
        db.execute('PRAGMA busy_timeout=5000')
        return db

    @staticmethod
    def _derive(password: str, salt: bytes, iterations: int) -> bytes:
        return hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt,
                                   iterations, dklen=HASH_BYTES)

    def register(self, username: str, password: str) -> bool:
        salt = secrets.token_bytes(SALT_BYTES)
        digest = self._derive(password, salt, ITERATIONS)
        with self._lock, closing(self._connect()) as db, db:
            try:
                db.execute('INSERT INTO identity_users VALUES (?, ?, ?, ?)',
                           (username, salt, digest, ITERATIONS))
            except sqlite3.IntegrityError:
                return False
        return True

    def verify(self, username: str, password: str) -> bool:
        with self._lock, closing(self._connect()) as db, db:
            row = db.execute('SELECT salt,password_hash,iterations FROM identity_users WHERE username=?',
                             (username,)).fetchone()
        if row is None:
            # Equalize the expensive operation for missing names.
            self._derive(password, bytes(SALT_BYTES), ITERATIONS)
            return False
        expected = self._derive(password, row[0], row[2])
        return hmac.compare_digest(expected, row[1])


def dispatch(store, query: str) -> tuple[int, str]:
    """Return status/message for the observed {status,msg} callback shape.

    Status zero is the statically observed IPA success branch. Nonzero status
    values below are service-defined and have not been validated against IPA.
    """
    try:
        request = parse_auth_query(query)
    except ValueError:
        return 2, 'Invalid request'
    if request.action == 'register':
        registered = store.register(request.username, request.password)
        if registered is None:
            return 5, 'Registration unavailable'
        if registered:
            return 0, 'Registration successful'
        return 3, 'Account already exists'
    if store.verify(request.username, request.password):
        return 0, 'Login successful'
    return 1, 'Invalid username or password'


class _QuietHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def create_server(database: str, cert_file: str | None = None,
                  key_file: str | None = None,
                  host: str = '127.0.0.1', port: int = 8443, *,
                  tls: bool = True) -> ThreadingHTTPServer:
    return create_server_for_store(IdentityStore(database), cert_file, key_file,
                                   host, port, tls=tls)


def create_server_for_store(store, cert_file: str | None, key_file: str | None,
                            host: str = '127.0.0.1', port: int = 8443, *,
                            game_proxy_center_types: frozenset[str] = frozenset(),
                            tls: bool = True
                            ) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        server_version = 'IdentityService'
        sys_version = ''

        def do_GET(self):
            target = urlsplit(self.path)
            # /a is the compact fallback patched into the fixed-size IPA
            # CFString. The selected-server path remains /loginproxy/auth.php.
            if target.path in ('/a', '/auth.php', '/loginproxy/auth.php'):
                try:
                    status, message = dispatch(store, target.query)
                except Exception:
                    # Request targets contain the plaintext password.
                    status, message = 4, 'Authentication service unavailable'
                action = 'unknown'
                for part in target.query.split('&'):
                    key, separator, value = part.partition('=')
                    if separator and key == 'action':
                        action = value[:16]
                        break
                print(f'identity_access path={target.path} action={action} code={status}',
                      flush=True)
                self._send_auth(status, message)
                return
            if target.path in ('/login_query.php', '/loginproxy/login_query.php'):
                if not game_proxy_center_types:
                    print(f'identity_access path={target.path} route=game_proxy disabled',
                          flush=True)
                    self._send_proxy(503, b'error=3;')
                    return
                body = handle_game_proxy_query(
                    store, target.query,
                    allowed_center_types=game_proxy_center_types)
                result = body.split(b';', 1)[0].decode('ascii', errors='replace')
                print(f'identity_access path={target.path} route=game_proxy result={result}',
                      flush=True)
                self._send_proxy(200, body)
                return
            self._send_auth(404, 'Not found')

        def do_POST(self):
            self._send_auth(405, 'Method not allowed', http_status=405)

        def _send_auth(self, status, message, *, http_status=None):
            body = encode_auth_response(status, message)
            self.send_response(http_status if http_status is not None else
                               (404 if status == 404 else 200))
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Pragma', 'no-cache')
            self.end_headers()
            self.wfile.write(body)

        def _send_proxy(self, http_status, body):
            self.send_response(http_status)
            self.send_header('Content-Type', 'text/plain; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Pragma', 'no-cache')
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, _format, *args):
            # The access lines above omit query strings because auth URLs carry
            # plaintext credentials and handoff URLs carry SIDs.
            return

    server = _QuietHTTPServer((host, port), Handler)
    if tls:
        if not cert_file or not key_file:
            raise ValueError('TLS requires both certificate and key files')
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(certfile=cert_file, keyfile=key_file)
        server.socket = context.wrap_socket(server.socket, server_side=True)
    return server


def main():
    import argparse
    parser = argparse.ArgumentParser(description='IPA-shaped identity service')
    parser.add_argument('--backend', choices=('sqlite-test', 'legacy-mysql-test'),
                        default='sqlite-test')
    parser.add_argument('--database')
    parser.add_argument('--mysql-options')
    parser.add_argument('--mysql-socket',
                        help='Unix socket path; overrides host/socket values from the client options file')
    parser.add_argument('--enable-game-proxy', action='store_true',
                        help='enable the IPA login_query.php handoff for the legacy MySQL backend')
    parser.add_argument('--allow-center-type', action='append', default=[],
                        help='allowed IPA centerType; may be repeated and is required with --enable-game-proxy')
    parser.add_argument('--cert')
    parser.add_argument('--key')
    parser.add_argument('--http', action='store_true',
                        help='serve plain HTTP; allowed only on a loopback IP behind a TLS proxy')
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8443)
    args = parser.parse_args()
    if args.http:
        try:
            if not ipaddress.ip_address(args.host).is_loopback:
                parser.error('--http requires a loopback IP address such as 127.0.0.1')
        except ValueError:
            parser.error('--http requires a literal loopback IP address such as 127.0.0.1')
        if args.cert or args.key:
            parser.error('--cert and --key cannot be used with --http')
    elif not args.cert or not args.key:
        parser.error('--cert and --key are required unless --http is selected')
    if args.enable_game_proxy:
        if args.backend != 'legacy-mysql-test':
            parser.error('--enable-game-proxy requires --backend legacy-mysql-test')
        if not args.allow_center_type:
            parser.error('--enable-game-proxy requires at least one --allow-center-type')
    elif args.allow_center_type:
        parser.error('--allow-center-type requires --enable-game-proxy')
    if args.backend == 'sqlite-test':
        if not args.database:
            parser.error('--database is required for sqlite-test')
        store = IdentityStore(args.database)
    else:
        if not args.mysql_options:
            parser.error('--mysql-options is required for legacy-mysql-test')
        try:
            import pymysql
        except ImportError:
            parser.error('install PyMySQL to use legacy-mysql-test')
        options_file = Path(args.mysql_options)
        if not options_file.is_file():
            parser.error('MySQL options file must exist')
        if os.name != 'nt' and options_file.stat().st_mode & 0o077:
            parser.error('MySQL options file must be mode 600 or stricter')

        def connect_mysql():
            connection_options = {
                'read_default_file': str(options_file),
                'read_default_group': 'client',
                'autocommit': True,
                'connect_timeout': 5,
                'read_timeout': 5,
                'write_timeout': 5,
            }
            if args.mysql_socket:
                connection_options['unix_socket'] = args.mysql_socket
            return pymysql.connect(**connection_options)

        from .legacy_mysql import LegacyMySQLLoginStore
        store = LegacyMySQLLoginStore(connect_mysql)
    server = create_server_for_store(
        store, args.cert, args.key, args.host, args.port,
        game_proxy_center_types=frozenset(args.allow_center_type),
        tls=not args.http)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
