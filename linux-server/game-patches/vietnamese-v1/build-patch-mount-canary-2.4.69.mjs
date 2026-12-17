#!/usr/bin/env node
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import crypto from 'node:crypto';
import {fileURLToPath} from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const source = path.join(here, 'cn.2.4.68.rvp');
const output = path.join(here, 'cn.2.4.69.rvp');
const marker = '[PATCH 2.4.69 HERO DATA]';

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
    if (offset < 25 || offset + storedLength > mapStart) throw new Error('Invalid resource range: ' + name);
    let data = bytes.subarray(offset, offset + storedLength);
    if (flags & 1) data = zlib.inflateSync(data);
    if (data.length !== rawLength) throw new Error('Resource length mismatch: ' + name);
    if (entries.has(name.toLowerCase())) throw new Error('Duplicate resource path: ' + name);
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
    const row = Buffer.alloc(4 + nameBytes.length + 1 + 20);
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

const parsed = parseRvp(source);
if (parsed.entries.size !== 27) throw new Error(`Expected 27 cumulative resources, got ${parsed.entries.size}.`);
for (const required of ['/config/job.xml', '/config/stringres.xml', '/config/skillbase.xml', '/config/skillbase.bin']) {
  if (!parsed.entries.has(required)) throw new Error('Missing resource: ' + required);
}

const jobResource = parsed.entries.get('/config/job.xml');
let jobXml = jobResource.data.toString('utf8');
const playerRows = [...jobXml.matchAll(/<m\b[^>]*>/g)].map(match => {
  const tag = match[0];
  const id = tag.match(/(?:^|\s)id="(\d+)"/);
  const name = tag.match(/(?:^|\s)name="([^"]*)"/);
  return id && name ? {id: Number(id[1]), name: name[1], tag} : null;
}).filter(row => row && row.id > 0 && row.id <= 127);
if (playerRows.length !== 61 || new Set(playerRows.map(row => row.id)).size !== 61) {
  throw new Error(`Expected all 61 supported playable hero IDs, got ${playerRows.length}.`);
}
for (const id of [46, 52, 53, 54, 56, 57, 58, 61, 68, 69, 70]) {
  if (!playerRows.some(row => row.id === id)) throw new Error(`Missing supported hero ID ${id}.`);
}
if (playerRows.some(row => /[\u3400-\u9fff]/.test(row.name))) {
  throw new Error('A CJK hero name remains in the playable roster.');
}

const alistar = playerRows.filter(row => row.id === 25);
if (alistar.length !== 1 || alistar[0].name !== 'Alista') {
  throw new Error('Expected the existing ID 25 label "Alista" before correcting it.');
}
jobXml = jobXml.replace(alistar[0].tag, alistar[0].tag.replace(/(\sname=")[^"]*(")/, '$1Alistar$2'));
parsed.entries.set('/config/job.xml', {name: jobResource.name, data: Buffer.from(jobXml, 'utf8'), modified: jobResource.modified});

const stringResource = parsed.entries.get('/config/stringres.xml');
let stringXml = stringResource.data.toString('utf8');
const clientVersionRows = [...stringXml.matchAll(/<string\b[^>]*\bid="CLIENT_VERSION"[^>]*\/?\s*>/g)];
if (clientVersionRows.length !== 1) throw new Error(`Expected one CLIENT_VERSION row, got ${clientVersionRows.length}.`);
const oldTag = clientVersionRows[0][0];
const oldValue = oldTag.match(/\bstr="([^"]*)"/);
if (!oldValue || !oldValue[1].includes('[PATCH 2.4.68 OK]')) throw new Error('Expected the 2.4.68 mount canary.');
const newTag = oldTag.replace(oldValue[0], `str="${oldValue[1].replace('[PATCH 2.4.68 OK]', marker)}"`);
stringXml = stringXml.replace(oldTag, newTag);
parsed.entries.set('/config/stringres.xml', {name: stringResource.name, data: Buffer.from(stringXml, 'utf8'), modified: stringResource.modified});

const skillXml = parsed.entries.get('/config/skillbase.xml').data.toString('utf8');
for (const phrase of ['Đòn đánh thường của Xin Zhao', 'Quét sạch quân thù', 'Đâm liên tiếp ba lần', 'Tiếng thét chiến trận', 'Xung phong bất khuất', 'Thách đấu']) {
  if (!skillXml.includes(phrase)) throw new Error('Missing translated Xin Zhao skill: ' + phrase);
}

const outputBytes = writeRvp(parsed.header, parsed.entries);
fs.writeFileSync(output, outputBytes);
const roundTrip = parseRvp(output);
if (roundTrip.entries.size !== parsed.entries.size) throw new Error('Round-trip resource count mismatch.');
for (const [key, value] of parsed.entries) {
  if (!roundTrip.entries.get(key)?.data.equals(value.data)) throw new Error('Round-trip mismatch: ' + key);
}
const checksum = crc32(outputBytes).toString(16).toUpperCase().padStart(8, '0');
const sha = crypto.createHash('sha256').update(outputBytes).digest('hex');
const entry = `<version value="2.4.69" reboot="true" totalsize="${outputBytes.length}">\n` +
  `    <patchfile url="/patch/cn.2.4.69.rvp" size="${outputBytes.length}" crc="${checksum}"/>\n` +
  '</version>\n';
fs.writeFileSync(path.join(here, 'patch-entry-2.4.69.xml'), entry, 'utf8');
console.log(`RESOURCE_COUNT=${roundTrip.entries.size}`);
console.log(`PLAYABLE_HERO_IDS=${playerRows.length}`);
console.log('ROSTER_FIX=25:Alista->Alistar');
console.log(`CANARY=${marker}`);
console.log(`PATCH=${output} SIZE=${outputBytes.length} CRC32=${checksum} SHA256=${sha}`);
