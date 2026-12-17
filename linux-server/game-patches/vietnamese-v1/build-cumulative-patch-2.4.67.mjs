#!/usr/bin/env node
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import crypto from 'node:crypto';

const here = path.dirname(new URL(import.meta.url).pathname.replace(/^\/(\w:)/, '$1'));
const versions = ['2.4.64', '2.4.65', '2.4.66'];
const output = path.join(here, 'cn.2.4.67.rvp');

function parseRvp(file) {
  const bytes = fs.readFileSync(file);
  if (bytes.subarray(0, 4).toString('ascii') !== 'RVP\x02') throw new Error('Not RVP v2: ' + file);
  const mapSize = bytes.readUInt32BE(16);
  const mapStart = bytes.length - mapSize;
  if (mapSize < 8 || mapStart <= 25) throw new Error('Invalid RVP map: ' + file);
  const mapData = zlib.inflateSync(bytes.subarray(mapStart));
  if (mapData.length !== bytes.readUInt32BE(12)) throw new Error('RVP map size mismatch: ' + file);
  const entries = new Map();
  let p = 0;
  while (p < mapData.length) {
    const nameLength = mapData.readUInt32LE(p); p += 4;
    if (p + nameLength + 21 > mapData.length) throw new Error('Truncated RVP row: ' + file);
    const name = mapData.subarray(p, p + nameLength).toString('utf8'); p += nameLength;
    const flags = mapData.readUInt8(p++);
    const offset = mapData.readUInt32LE(p); p += 8;
    const storedLength = mapData.readUInt32LE(p); p += 4;
    const rawLength = mapData.readUInt32LE(p); p += 8;
    if (offset < 25 || offset + storedLength > mapStart) throw new Error('Invalid resource range: ' + name);
    let data = bytes.subarray(offset, offset + storedLength);
    if (flags & 1) data = zlib.inflateSync(data);
    if (data.length !== rawLength) throw new Error('Resource length mismatch: ' + name);
    entries.set(name, data);
  }
  return {header: Buffer.from(bytes.subarray(0, 25)), entries};
}

function writeRvp(header, entries) {
  const bodyParts = [];
  const mapRows = [];
  let offset = 25;
  const modified = Math.floor(Date.now() / 1000);
  for (const [name, raw] of entries) {
    const packed = zlib.deflateSync(raw, {level: 9});
    const nameBytes = Buffer.from(name, 'utf8');
    const record = Buffer.alloc(4 + nameBytes.length + 1 + 5 * 4);
    let p = 0;
    record.writeUInt32LE(nameBytes.length, p); p += 4;
    nameBytes.copy(record, p); p += nameBytes.length;
    record.writeUInt8(1, p++);
    record.writeUInt32LE(offset, p); p += 4;
    record.writeUInt32LE(0, p); p += 4;
    record.writeUInt32LE(packed.length, p); p += 4;
    record.writeUInt32LE(raw.length, p); p += 4;
    record.writeUInt32LE(modified, p);
    mapRows.push(record);
    bodyParts.push(packed);
    offset += packed.length;
  }
  const mapData = Buffer.concat(mapRows);
  const packedMap = zlib.deflateSync(mapData, {level: 9});
  const finalHeader = Buffer.from(header);
  finalHeader.writeUInt32BE(mapData.length, 12);
  finalHeader.writeUInt32BE(packedMap.length, 16);
  return Buffer.concat([finalHeader, ...bodyParts, packedMap]);
}

function crc32(bytes) {
  let crc = 0xffffffff;
  for (const byte of bytes) {
    crc ^= byte;
    for (let bit = 0; bit < 8; bit++) crc = (crc >>> 1) ^ ((crc & 1) ? 0xedb88320 : 0);
  }
  return (crc ^ 0xffffffff) >>> 0;
}

const merged = new Map();
let header;
for (const version of versions) {
  const patch = parseRvp(path.join(here, 'cn.' + version + '.rvp'));
  header = patch.header;
  for (const [name, data] of patch.entries) merged.set(name, data);
}
for (const required of [
  '/config/job.xml',
  '/config/item.xml',
  '/config/stringres.xml',
  '/config/skillbase.xml',
  '/config/skillbase.bin',
]) {
  if (!merged.has(required)) throw new Error('Cumulative patch is missing ' + required);
}

const bytes = writeRvp(header, [...merged]);
fs.writeFileSync(output, bytes);
const checksum = crc32(bytes).toString(16).toUpperCase().padStart(8, '0');
const sha = crypto.createHash('sha256').update(bytes).digest('hex');
const entry =
  '<version value="2.4.67" reboot="true" totalsize="' + bytes.length + '">\n' +
  '    <patchfile url="/patch/patch.xml?file=cn.2.4.67.rvp" size="' + bytes.length + '" crc="' + checksum + '"/>\n' +
  '</version>\n';
fs.writeFileSync(path.join(here, 'patch-entry-2.4.67.xml'), entry, 'utf8');

const check = parseRvp(output);
if (check.entries.size !== merged.size) throw new Error('Round-trip resource count mismatch.');
for (const [name, data] of merged) {
  if (!check.entries.has(name) || !check.entries.get(name).equals(data)) {
    throw new Error('Round-trip resource mismatch: ' + name);
  }
}
console.log('CUMULATIVE_FROM=' + versions.join(','));
console.log('RESOURCE_COUNT=' + merged.size + ' REBOOT=true');
console.log('PATCH=' + output + ' SIZE=' + bytes.length + ' CRC32=' + checksum + ' SHA256=' + sha);
