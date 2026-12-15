#!/usr/bin/env python3
"""Generate the client bootstrap XML for an operator-configured server."""
import argparse
import ipaddress
from pathlib import Path
import re
import urllib.parse
import xml.etree.ElementTree as ET

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--host', required=True, help='game endpoint DNS name or IPv4 address; use the WireGuard IP to keep game traffic private')
parser.add_argument('--web-origin', required=True, help='public HTTP(S) origin including port if needed')
parser.add_argument('--gateway-port', type=int, default=8902)
parser.add_argument('--patch-url', required=True, help='verified patch manifest URL for the target client')
parser.add_argument('--handoff-url', help='IPA handoff URL; public HTTP requires the explicit --allow-public-http-handoff flag')
parser.add_argument('--allow-public-http-handoff', action='store_true', help='allow plaintext handoff to a public address; the IPA may send sid in the query string')
parser.add_argument('--name', default='Máy chủ riêng')
parser.add_argument('--area', default='Việt Nam')
parser.add_argument('--output', required=True, type=Path)
args = parser.parse_args()
try:
    ipaddress.IPv4Address(args.host)
except ValueError:
    if not re.fullmatch(r'(?=.{1,253}$)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*', args.host):
        parser.error('host must be a DNS name or IPv4 address')
origin = urllib.parse.urlsplit(args.web_origin)
if origin.scheme not in ('http', 'https') or not origin.hostname or origin.username or origin.password or origin.path not in ('', '/') or origin.query or origin.fragment:
    parser.error('web-origin must be an HTTP(S) origin without credentials or path')
base = args.web_origin.rstrip('/')
if not 1 <= args.gateway_port <= 65535:
    parser.error('gateway port is outside 1..65535')
patch = urllib.parse.urlsplit(args.patch_url)
if patch.scheme not in ('http', 'https') or not patch.hostname or patch.username or patch.password:
    parser.error('patch-url must be an HTTP(S) URL without credentials')
if args.handoff_url:
    handoff_url = args.handoff_url
    handoff = urllib.parse.urlsplit(handoff_url)
    if (handoff.scheme not in ('http', 'https') or not handoff.hostname or
            handoff.username or handoff.password or handoff.query or handoff.fragment or
            handoff.path.rstrip('/') != '/loginproxy/login_query.php'):
        parser.error('handoff-url must end in /loginproxy/login_query.php and have no credentials, query, or fragment')
    public_http_handoff = False
    if handoff.scheme == 'http':
        try:
            handoff_address = ipaddress.IPv4Address(handoff.hostname)
        except ValueError:
            if not args.allow_public_http_handoff:
                parser.error('plain HTTP handoff requires a private IPv4 address unless --allow-public-http-handoff is specified')
            public_http_handoff = True
        else:
            is_private_endpoint = (handoff_address.is_private and not handoff_address.is_loopback
                                   and not handoff_address.is_link_local)
            if not is_private_endpoint:
                if not args.allow_public_http_handoff:
                    parser.error('public HTTP handoff requires --allow-public-http-handoff')
                public_http_handoff = True
    elif args.allow_public_http_handoff:
        parser.error('--allow-public-http-handoff applies only to an HTTP handoff URL')
else:
    if args.allow_public_http_handoff:
        parser.error('--allow-public-http-handoff requires an explicit --handoff-url')
    public_http_handoff = False
    handoff_url = base + '/loginproxy/login_query.php?sid=%s&userId=%s&centerType=%s'
if args.output.exists():
    parser.error('output already exists')
root = ET.Element('root')
ET.SubElement(root, 'r', {
    'id': '1', 'area': args.area, 'name': args.name, 'url': args.host,
    'port': str(args.gateway_port), 'state': '1', 'channel': 'dev',
    'noticeUrl': base + '/patch/notice.txt',
    'ucloginproxy': handoff_url,
    'patchproxy': args.patch_url,
})
ET.indent(root)
with args.output.open('xb') as output:
    ET.ElementTree(root).write(output, encoding='utf-8', xml_declaration=True)
print('Generated', args.output)
if public_http_handoff:
    print('WARNING: public HTTP handoff may expose sid and account credentials.')
