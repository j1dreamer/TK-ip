#!/usr/bin/env node
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import crypto from 'node:crypto';
import {fileURLToPath} from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const source = process.argv[2];
const output = path.join(here, 'cn.2.4.71.rvp');
if (!source) throw new Error('Usage: node build-ios-compatible-patch-2.4.71.mjs <ios-compatible-overlay.rvp>');

function parseRvp(file) {
  const bytes = fs.readFileSync(file);
  if (bytes.length < 25 || bytes.subarray(0, 4).toString('ascii') !== 'RVP\x02') {
    throw new Error('Not an RVP v2 archive: ' + file);
  }
  const mapLength = bytes.readUInt32BE(16);
  const mapStart = bytes.length - mapLength;
  if (mapLength < 8 || mapStart <= 25) throw new Error('Invalid RVP map.');
  const map = zlib.inflateSync(bytes.subarray(mapStart));
  if (map.length !== bytes.readUInt32BE(12)) throw new Error('RVP map length mismatch.');
  const entries = new Map();
  let p = 0;
  while (p < map.length) {
    const nameLength = map.readUInt32LE(p); p += 4;
    if (!nameLength || p + nameLength + 21 > map.length) throw new Error('Truncated RVP index.');
    const name = map.subarray(p, p + nameLength).toString('utf8'); p += nameLength;
    const flags = map[p++];
    const offset = Number(map.readBigUInt64LE(p)); p += 8;
    const storedLength = map.readUInt32LE(p); p += 4;
    const rawLength = map.readUInt32LE(p); p += 4;
    const modified = map.readUInt32LE(p); p += 4;
    if (offset < 25 || offset + storedLength > mapStart) throw new Error('Invalid range: ' + name);
    let data = bytes.subarray(offset, offset + storedLength);
    if (flags & 1) data = zlib.inflateSync(data);
    if (data.length !== rawLength) throw new Error('Resource size mismatch: ' + name);
    if (entries.has(name.toLowerCase())) throw new Error('Duplicate resource: ' + name);
    entries.set(name.toLowerCase(), {name, data, modified});
  }
  return {header: Buffer.from(bytes.subarray(0, 25)), entries};
}

function writeRvp(header, entries) {
  const bodies = [];
  const rows = [];
  let offset = 25;
  for (const {name, data, modified} of entries.values()) {
    const packed = zlib.deflateSync(data, {level: 9});
    const nameBytes = Buffer.from(name, 'utf8');
    const row = Buffer.alloc(4 + nameBytes.length + 21);
    let p = 0;
    row.writeUInt32LE(nameBytes.length, p); p += 4;
    nameBytes.copy(row, p); p += nameBytes.length;
    row.writeUInt8(1, p++);
    row.writeBigUInt64LE(BigInt(offset), p); p += 8;
    row.writeUInt32LE(packed.length, p); p += 4;
    row.writeUInt32LE(data.length, p); p += 4;
    row.writeUInt32LE(modified, p);
    rows.push(row);
    bodies.push(packed);
    offset += packed.length;
  }
  const map = Buffer.concat(rows);
  const packedMap = zlib.deflateSync(map, {level: 9});
  const finalHeader = Buffer.from(header);
  finalHeader.writeUInt32BE(map.length, 12);
  finalHeader.writeUInt32BE(packedMap.length, 16);
  return Buffer.concat([finalHeader, ...bodies, packedMap]);
}

function crc32(bytes) {
  let value = 0xffffffff;
  for (const byte of bytes) {
    value ^= byte;
    for (let bit = 0; bit < 8; bit++) value = (value >>> 1) ^ ((value & 1) ? 0xedb88320 : 0);
  }
  return (value ^ 0xffffffff) >>> 0;
}

const patch = parseRvp(source);
if (patch.entries.size !== 25) throw new Error(`Expected 25 iOS-merged resources, found ${patch.entries.size}.`);

const stringKey = '/config/stringres.xml';
const stringRes = patch.entries.get(stringKey);
if (!stringRes) throw new Error('Missing ' + stringKey);
let stringXml = stringRes.data.toString('utf8');
const versionRow = stringXml.match(/<string\b[^>]*\bid="CLIENT_VERSION"[^>]*\/?\s*>/);
if (!versionRow || !versionRow[0].includes('[PATCH 2.4.70 MOUNT CHECK]')) {
  throw new Error('Expected the 2.4.70 CLIENT_VERSION marker.');
}
stringXml = stringXml.replace(versionRow[0], versionRow[0].replace(
  '[PATCH 2.4.70 MOUNT CHECK]', '[PATCH 2.4.71 IOS DATA]',
));
patch.entries.set(stringKey, {...stringRes, data: Buffer.from(stringXml, 'utf8')});

const loginKey = '/gui/login.xml';
const login = patch.entries.get(loginKey);
if (!login) throw new Error('Missing ' + loginKey);
let loginXml = login.data.toString('utf8');
const buttons = [...loginXml.matchAll(/<button\b[^>]*\bid="login\.button\.login"[^>]*>/g)];
if (buttons.length !== 1) throw new Error(`Expected one login button, found ${buttons.length}.`);
const button = buttons[0][0];
if (!button.includes('Đăng nhập [PATCH 2.4.70]')) throw new Error('Expected the 2.4.70 GUI marker.');
loginXml = loginXml.replace(button, button.replace('Đăng nhập [PATCH 2.4.70]', 'Đăng nhập [PATCH 2.4.71]'));
patch.entries.set(loginKey, {...login, data: Buffer.from(loginXml, 'utf8')});

const bytes = writeRvp(patch.header, patch.entries);
fs.writeFileSync(output, bytes, {flag: 'wx'});
const roundTrip = parseRvp(output);
if (roundTrip.entries.size !== patch.entries.size) throw new Error('Round-trip resource count mismatch.');
for (const [key, value] of patch.entries) {
  if (!roundTrip.entries.get(key)?.data.equals(value.data)) throw new Error('Round-trip mismatch: ' + key);
}
const checksum = crc32(bytes).toString(16).toUpperCase().padStart(8, '0');
const sha = crypto.createHash('sha256').update(bytes).digest('hex');
const entry = `<version value="2.4.71" reboot="true" totalsize="${bytes.length}">\n` +
  `    <patchfile url="/patch/cn.2.4.71.rvp" size="${bytes.length}" crc="${checksum}"/>\n` +
  '</version>\n';
fs.writeFileSync(path.join(here, 'patch-entry-2.4.71.xml'), entry, {flag: 'wx'});
console.log(`IOS_BASE_SHA256=8518f8d7b554528186909509c06ce6a120ef7611b2e38533534cd9c04eb5363f`);
console.log(`RESOURCE_COUNT=${roundTrip.entries.size}`);
console.log(`PATCH=${output} SIZE=${bytes.length} CRC32=${checksum} SHA256=${sha}`);
