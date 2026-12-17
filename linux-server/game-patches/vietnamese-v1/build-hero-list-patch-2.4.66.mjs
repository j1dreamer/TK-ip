#!/usr/bin/env node
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import crypto from 'node:crypto';

const here = path.dirname(new URL(import.meta.url).pathname.replace(/^\/(\w:)/, '$1'));
const repoRoot = path.resolve(here, '../../../../');
const fullJobXml = path.join(repoRoot, 'ios-port/extracted-rvp/asset_00771.xml');
const currentPatch = path.join(here, 'cn.2.4.65.rvp');
const previousHeroPatch = path.join(here, '../hero-names-vietnam/cn.2.4.63.rvp');
const output = path.join(here, 'cn.2.4.66.rvp');
const han = /[\u3400-\u9fff]/;

function parseRvp(file) {
  const bytes = fs.readFileSync(file);
  if (bytes.subarray(0, 4).toString('ascii') !== 'RVP\x02') throw new Error(`Not RVP v2: ${file}`);
  const mapSize = bytes.readUInt32BE(16);
  const mapStart = bytes.length - mapSize;
  if (mapSize < 8 || mapStart <= 25) throw new Error(`Invalid RVP map: ${file}`);
  const mapData = zlib.inflateSync(bytes.subarray(mapStart));
  if (mapData.length !== bytes.readUInt32BE(12)) throw new Error(`RVP map size mismatch: ${file}`);
  const entries = new Map();
  let p = 0;
  while (p < mapData.length) {
    const nameLength = mapData.readUInt32LE(p); p += 4;
    const name = mapData.subarray(p, p + nameLength).toString('utf8'); p += nameLength;
    const flags = mapData.readUInt8(p++);
    const offset = mapData.readUInt32LE(p); p += 4;
    p += 4;
    const storedLength = mapData.readUInt32LE(p); p += 4;
    const rawLength = mapData.readUInt32LE(p); p += 4;
    p += 4;
    let data = bytes.subarray(offset, offset + storedLength);
    if (flags & 1) data = zlib.inflateSync(data);
    if (data.length !== rawLength) throw new Error(`Resource length mismatch: ${name}`);
    entries.set(name, data);
  }
  return {header: Buffer.from(bytes.subarray(0, 25)), entries};
}

function getAttr(tag, name) {
  const match = tag.match(new RegExp(`(?:^|\\s)${name}="([^"]*)"`));
  return match ? match[1] : null;
}

function setAttr(tag, name, value) {
  const re = new RegExp(`(\\s${name}=")[^"]*(")`);
  if (!re.test(tag)) throw new Error(`Missing XML attribute ${name}`);
  const escaped = String(value).replaceAll('&', '&amp;').replaceAll('"', '&quot;')
    .replaceAll('<', '&lt;').replaceAll('>', '&gt;');
  return tag.replace(re, (_m, before, after) => `${before}${escaped}${after}`);
}

function crc32(buffer) {
  let crc = 0xffffffff;
  for (const byte of buffer) {
    crc ^= byte;
    for (let bit = 0; bit < 8; bit++) crc = (crc >>> 1) ^ ((crc & 1) ? 0xedb88320 : 0);
  }
  return (crc ^ 0xffffffff) >>> 0;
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

const previous = parseRvp(previousHeroPatch);
const current = parseRvp(currentPatch);
const previousJob = previous.entries.get('/config/job.xml');
if (!previousJob || !current.entries.has('/config/item.xml') ||
    !current.entries.has('/config/skillbase.xml') || !current.entries.has('/config/skillbase.bin')) {
  throw new Error('Required previous patch resources are missing.');
}

const names = new Map();
for (const match of previousJob.toString('utf8').matchAll(/<m\b[^>]*>/g)) {
  const id = getAttr(match[0], 'id');
  const name = getAttr(match[0], 'name');
  if (id !== null && name !== null) names.set(id, name);
}
for (const [id, name] of Object.entries({
  46: 'Annie',
  52: 'Braum',
  56: 'Vladimir',
  57: 'Lulu',
  58: 'Anivia',
  61: 'Volibear',
  68: 'Tryndamere Ma Hóa',
  69: 'Lucian Ma Hóa',
  70: 'Veigar Ma Hóa',
  193: 'Lulu Biến Cừu',
  194: 'Pix của Lulu',
})) names.set(id, name);

const source = fs.readFileSync(fullJobXml, 'utf8');
let rows = 0;
const jobXml = source.replace(/<m\b[^>]*>/g, tag => {
  const id = getAttr(tag, 'id');
  const name = names.get(id);
  if (id === null || name === undefined) throw new Error(`No Vietnamese/Latin job name for source row id=${id}`);
  rows++;
  if (han.test(name)) throw new Error(`CJK remains in job name id=${id}`);
  return setAttr(tag, 'name', name);
});
if (rows !== 113) throw new Error(`Expected 113 source job rows, found ${rows}`);
const heroIds = [...jobXml.matchAll(/<m\b[^>]*\bid="(\d+)"[^>]*>/g)]
  .map(match => Number(match[1])).filter(id => id > 0 && id <= 127);
if (heroIds.length !== 61 || new Set(heroIds).size !== 61) {
  throw new Error(`Expected 61 unique player hero rows, found ${heroIds.length}`);
}
for (const id of [46, 52, 56, 57, 58, 61, 68, 69, 70]) {
  if (!new RegExp(`<m\\b[^>]*\\bid="${id}"[^>]*\\bname="[^"]+"`).test(jobXml)) {
    throw new Error(`Missing requested hero id=${id}`);
  }
}

const entries = [
  ['/config/job.xml', Buffer.from(jobXml, 'utf8')],
  ['/config/item.xml', current.entries.get('/config/item.xml')],
  ['/config/skillbase.xml', current.entries.get('/config/skillbase.xml')],
  ['/config/skillbase.bin', current.entries.get('/config/skillbase.bin')],
];
const outputBytes = writeRvp(current.header, entries);
fs.writeFileSync(output, outputBytes);
const checksum = crc32(outputBytes).toString(16).toUpperCase().padStart(8, '0');
const sha = crypto.createHash('sha256').update(outputBytes).digest('hex');
const entry = `<version value="2.4.66" reboot="false" totalsize="${outputBytes.length}">\n` +
  `    <patchfile url="/patch/patch.xml?file=cn.2.4.66.rvp" size="${outputBytes.length}" crc="${checksum}"/>\n` +
  '</version>\n';
fs.writeFileSync(path.join(here, 'patch-entry-2.4.66.xml'), entry, 'utf8');
console.log(`JOB_ROWS=${rows} PLAYER_HERO_ROWS=${heroIds.length}`);
console.log(`PATCH=${output} SIZE=${outputBytes.length} CRC32=${checksum} SHA256=${sha}`);
