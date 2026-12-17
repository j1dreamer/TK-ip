#!/usr/bin/env node
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import crypto from 'node:crypto';
import {fileURLToPath} from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const source = path.join(here, 'cn.2.4.67.rvp');
const output = path.join(here, 'cn.2.4.68.rvp');

function parseRvp(file) {
  const bytes = fs.readFileSync(file);
  if (bytes.subarray(0, 4).toString('ascii') !== 'RVP\x02') throw new Error('Not an RVP v2 archive.');
  const mapLength = bytes.readUInt32BE(16);
  const mapStart = bytes.length - mapLength;
  const map = zlib.inflateSync(bytes.subarray(mapStart));
  if (map.length !== bytes.readUInt32BE(12)) throw new Error('RVP map length mismatch.');
  const entries = new Map();
  let p = 0;
  while (p < map.length) {
    const nameLength = map.readUInt32LE(p); p += 4;
    const name = map.subarray(p, p + nameLength).toString('utf8'); p += nameLength;
    const flags = map[p++];
    const offset = map.readUInt32LE(p); p += 8;
    const packedLength = map.readUInt32LE(p); p += 4;
    const rawLength = map.readUInt32LE(p); p += 8;
    if (offset < 25 || offset + packedLength > mapStart) throw new Error('Invalid resource range: ' + name);
    let data = bytes.subarray(offset, offset + packedLength);
    if (flags & 1) data = zlib.inflateSync(data);
    if (data.length !== rawLength) throw new Error('Resource length mismatch: ' + name);
    entries.set(name, data);
  }
  return {header: Buffer.from(bytes.subarray(0, 25)), entries};
}

function writeRvp(header, entries) {
  const bodies = [];
  const rows = [];
  let offset = 25;
  const modified = Math.floor(Date.now() / 1000);
  for (const [name, raw] of entries) {
    const packed = zlib.deflateSync(raw, {level: 9});
    const nameBytes = Buffer.from(name, 'utf8');
    const row = Buffer.alloc(4 + nameBytes.length + 1 + 20);
    let p = 0;
    row.writeUInt32LE(nameBytes.length, p); p += 4;
    nameBytes.copy(row, p); p += nameBytes.length;
    row.writeUInt8(1, p++);
    row.writeUInt32LE(offset, p); p += 4;
    row.writeUInt32LE(0, p); p += 4;
    row.writeUInt32LE(packed.length, p); p += 4;
    row.writeUInt32LE(raw.length, p); p += 4;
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
const stringRes = patch.entries.get('/config/stringres.xml');
if (!stringRes) throw new Error('Missing /config/stringres.xml.');
let xml = stringRes.toString('utf8');
const rows = [...xml.matchAll(/<string\b[^>]*\bid="CLIENT_VERSION"[^>]*\/?\s*>/g)];
if (rows.length !== 1) throw new Error(`Expected one CLIENT_VERSION row, found ${rows.length}.`);
const oldTag = rows[0][0];
const oldValue = oldTag.match(/\bstr="([^"]*)"/);
if (!oldValue) throw new Error('CLIENT_VERSION has no str attribute.');
const newTag = oldTag.replace(oldValue[0], 'str="Phiên bản: %d.%d.%d Bản dựng (%d.%d.%d) [PATCH 2.4.68 OK]"');
xml = xml.replace(oldTag, newTag);
patch.entries.set('/config/stringres.xml', Buffer.from(xml, 'utf8'));

const bytes = writeRvp(patch.header, [...patch.entries]);
fs.writeFileSync(output, bytes);
const check = parseRvp(output);
if (check.entries.size !== patch.entries.size) throw new Error('Round-trip resource count mismatch.');
for (const [name, data] of patch.entries) {
  if (!check.entries.get(name)?.equals(data)) throw new Error('Round-trip mismatch: ' + name);
}
const entry = `<version value="2.4.68" reboot="true" totalsize="${bytes.length}">\n` +
  `    <patchfile url="/patch/cn.2.4.68.rvp" size="${bytes.length}" crc="${crc32(bytes).toString(16).toUpperCase().padStart(8, '0')}"/>\n` +
  '</version>\n';
fs.writeFileSync(path.join(here, 'patch-entry-2.4.68.xml'), entry, 'utf8');
console.log(`PATCH=${output}`);
console.log(`SIZE=${bytes.length}`);
console.log(`CRC32=${crc32(bytes).toString(16).toUpperCase().padStart(8, '0')}`);
console.log(`SHA256=${crypto.createHash('sha256').update(bytes).digest('hex')}`);
console.log(`RESOURCE_COUNT=${check.entries.size}`);
console.log('CANARY=[PATCH 2.4.68 OK]');
