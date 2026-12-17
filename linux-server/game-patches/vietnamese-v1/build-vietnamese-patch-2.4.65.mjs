#!/usr/bin/env node
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import crypto from 'node:crypto';

const here = path.dirname(new URL(import.meta.url).pathname.replace(/^\/(\w:)/, '$1'));
const repoRoot = path.resolve(here, '../../../../');
const assets = path.join(repoRoot, 'ios-port/extracted-rvp');
const priorVi = path.join(here, 'cn.2.4.64.rvp');
const heroPatch = path.join(here, '../hero-names-vietnam/cn.2.4.63.rvp');
const skillSourceXml = path.join(assets, 'asset_00794.xml');
const skillSourceBin = path.join(assets, 'asset_00793.bin');
const output = path.join(here, 'cn.2.4.65.rvp');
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
    p += 4; // Reserved word.
    const storedLength = mapData.readUInt32LE(p); p += 4;
    const rawLength = mapData.readUInt32LE(p); p += 4;
    const modified = mapData.readUInt32LE(p); p += 4;
    let data = bytes.subarray(offset, offset + storedLength);
    if (flags & 1) data = zlib.inflateSync(data);
    if (data.length !== rawLength) throw new Error(`Resource length mismatch: ${name}`);
    entries.set(name, data);
  }
  return {header: Buffer.from(bytes.subarray(0, 25)), entries};
}

function xmlEscape(value) {
  return String(value).replaceAll('&', '&amp;').replaceAll('"', '&quot;')
    .replaceAll('<', '&lt;').replaceAll('>', '&gt;');
}

function xmlDecode(value) {
  return String(value).replaceAll('&quot;', '"').replaceAll('&apos;', "'")
    .replaceAll('&lt;', '<').replaceAll('&gt;', '>').replaceAll('&amp;', '&')
    .replace(/&#(\d+);/g, (_m, n) => String.fromCodePoint(Number(n)))
    .replace(/&#x([\da-f]+);/gi, (_m, n) => String.fromCodePoint(parseInt(n, 16)));
}

function normalizeControlCodes(value) {
  return value.replace(/\\{2,}(?=(?:ce[\da-f]{6}|c[\da-f]{6}|n))/gi, '\\');
}

function attr(tag, name) {
  const match = tag.match(new RegExp(`(?:^|\\s)${name}="([^"]*)"`));
  return match ? match[1] : null;
}

function setAttr(tag, name, value) {
  const re = new RegExp(`(\\s${name}=")[^"]*(")`);
  if (!re.test(tag)) throw new Error(`Missing XML attribute ${name}`);
  return tag.replace(re, (_m, before, after) => `${before}${xmlEscape(value)}${after}`);
}

function replaceActiveSkills(xml, callback) {
  const comments = [...xml.matchAll(/<!--[\s\S]*?-->/g)].map(m => [m.index, m.index + m[0].length]);
  let index = 0;
  return xml.replace(/<skill\b[^>]*>/g, (tag, offset) => {
    if (comments.some(([start, end]) => offset >= start && offset < end)) return tag;
    index += 1;
    return callback(tag, index);
  });
}

function normalizeSkillXml(xml) {
  const overrides = new Map([
    [507, {desc: String.raw`\ce0dfdcHồi máu bản thân và đồng minh yếu nhất; tăng giáp, kháng phép, né đòn toàn đội. Nếu chỉ hồi mình, hiệu quả gấp đôi.`}],
    [565, {desc: String.raw`\ce0dfdcBùng nổ thịnh nộ! Tăng tạm thời tỉ lệ chí mạng và sát thương chí mạng, tung bốn đòn liên tiếp vào kẻ địch gần nhất, gây \c47bfe2sát thương vật lý\ce0dfdc và khiến mục tiêu trọng thương.`}],
  ]);
  return replaceActiveSkills(xml, (original, index) => {
    let tag = original;
    const current = Object.fromEntries(['name', 'desc'].map(key => [key, attr(tag, key)]));
    for (const field of ['name', 'desc']) {
      const override = overrides.get(index)?.[field];
      const value = normalizeControlCodes(override ?? current[field] ?? '');
      if (value !== (current[field] ?? '')) tag = setAttr(tag, field, value);
    }
    return tag;
  });
}

function parseActiveSkills(xml) {
  const rows = [];
  replaceActiveSkills(xml, (tag, index) => {
    rows.push({index, id: attr(tag, 'id'), name: attr(tag, 'name'), desc: attr(tag, 'desc')});
    return tag;
  });
  return rows;
}

function findLengthPrefixedPositions(buffer, text) {
  const needle = Buffer.from(text, 'utf8');
  if (!needle.length || needle.length > 255) return [];
  const positions = [];
  let from = 0;
  while ((from = buffer.indexOf(needle, from)) >= 0) {
    if (from > 0 && buffer[from - 1] === needle.length) positions.push(from);
    from += needle.length;
  }
  return positions;
}

function translateSkillBinary(sourceBytes, sourceXml, translatedXml) {
  const sourceRows = parseActiveSkills(sourceXml);
  const translatedRows = parseActiveSkills(translatedXml);
  if (sourceRows.length !== translatedRows.length) throw new Error('Skill XML row counts differ.');

  const sourceUses = new Map();
  for (let i = 0; i < sourceRows.length; i++) {
    for (const field of ['name', 'desc']) {
      const from = xmlDecode(sourceRows[i][field] ?? '');
      const to = normalizeControlCodes(xmlDecode(translatedRows[i][field] ?? ''));
      if (!from || !to || from === to || !han.test(from)) continue;
      const uses = sourceUses.get(from) ?? [];
      uses.push(to);
      sourceUses.set(from, uses);
    }
  }

  const replacements = [];
  let translatedSlots = 0;
  let reducedDuplicateGroups = 0;
  for (const [from, uses] of sourceUses) {
    const positions = findLengthPrefixedPositions(sourceBytes, from);
    if (!positions.length) throw new Error(`Skill binary text not found: ${from.slice(0, 48)}`);
    if (positions.length > uses.length) throw new Error(`Unexpected duplicate skill binary slots for: ${from.slice(0, 48)}`);
    let targets = uses;
    if (positions.length < uses.length) {
      // Three legacy labels are deduplicated in the binary variant. Pick their most common translation.
      reducedDuplicateGroups += 1;
      const counts = new Map();
      for (const target of uses) counts.set(target, (counts.get(target) ?? 0) + 1);
      const canonical = [...counts].sort((a, b) => b[1] - a[1])[0][0];
      targets = Array(positions.length).fill(canonical);
    }
    for (let i = 0; i < positions.length; i++) {
      const target = Buffer.from(targets[i], 'utf8');
      if (target.length > 255) throw new Error(`Translated skill string exceeds binary limit (${target.length} bytes), row group: ${from.slice(0, 48)}`);
      replacements.push({start: positions[i] - 1, end: positions[i] + Buffer.byteLength(from, 'utf8'), data: Buffer.concat([Buffer.from([target.length]), target])});
      translatedSlots += 1;
    }
  }

  // Two effect records use this standalone label in the packed table, outside skillbase.xml.
  for (const pos of findLengthPrefixedPositions(sourceBytes, '炸弹')) {
    const value = Buffer.from('Bom', 'utf8');
    replacements.push({start: pos - 1, end: pos + Buffer.byteLength('炸弹', 'utf8'), data: Buffer.concat([Buffer.from([value.length]), value])});
    translatedSlots += 1;
  }

  replacements.sort((a, b) => a.start - b.start);
  for (let i = 1; i < replacements.length; i++) {
    if (replacements[i].start < replacements[i - 1].end) throw new Error('Overlapping skill binary string records.');
  }
  const parts = [];
  let cursor = 0;
  for (const item of replacements) {
    parts.push(sourceBytes.subarray(cursor, item.start), item.data);
    cursor = item.end;
  }
  parts.push(sourceBytes.subarray(cursor));
  const output = Buffer.concat(parts);
  const remaining = collectLengthPrefixedHan(output);
  if (remaining.length) throw new Error(`CJK remains in skill binary records: ${remaining.slice(0, 12).join(' | ')}`);
  return {data: output, translatedSlots, reducedDuplicateGroups, rows: sourceRows.length};
}

function collectLengthPrefixedHan(buffer) {
  const decoder = new TextDecoder('utf-8', {fatal: true});
  const candidates = [];
  for (let i = 0; i < buffer.length; i++) {
    const n = buffer[i];
    if (!n || i + 1 + n > buffer.length) continue;
    let text;
    try { text = decoder.decode(buffer.subarray(i + 1, i + 1 + n)); } catch { continue; }
    if (!han.test(text) || text.includes('\0') || /[\x00-\x08\x0b\x0c\x0e-\x1f]/.test(text)) continue;
    candidates.push({start: i + 1, end: i + 1 + n, text});
  }
  candidates.sort((a, b) => a.start - b.start || b.end - a.end);
  const keep = [];
  let end = -1;
  for (const candidate of candidates) {
    if (candidate.start < end) continue;
    keep.push(candidate.text);
    end = candidate.end;
  }
  return [...new Set(keep)];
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

function crc32(buffer) {
  let crc = 0xffffffff;
  for (const byte of buffer) {
    crc ^= byte;
    for (let bit = 0; bit < 8; bit++) crc = (crc >>> 1) ^ ((crc & 1) ? 0xedb88320 : 0);
  }
  return (crc ^ 0xffffffff) >>> 0;
}

const oldVietnamese = parseRvp(priorVi);
const oldHero = parseRvp(heroPatch);
for (const key of ['/config/item.xml', '/config/skillbase.xml']) if (!oldVietnamese.entries.has(key)) throw new Error(`Missing from .64: ${key}`);
if (!oldHero.entries.has('/config/job.xml')) throw new Error('Missing job names from .63.');

const skillXml = normalizeSkillXml(oldVietnamese.entries.get('/config/skillbase.xml').toString('utf8'));
const skillBin = translateSkillBinary(fs.readFileSync(skillSourceBin), fs.readFileSync(skillSourceXml, 'utf8'), skillXml);
const entries = [
  ['/config/job.xml', oldHero.entries.get('/config/job.xml')],
  ['/config/item.xml', oldVietnamese.entries.get('/config/item.xml')],
  ['/config/skillbase.xml', Buffer.from(skillXml, 'utf8')],
  ['/config/skillbase.bin', skillBin.data],
];
const outputBytes = writeRvp(oldVietnamese.header, entries);
fs.writeFileSync(output, outputBytes);
const checksum = crc32(outputBytes).toString(16).toUpperCase().padStart(8, '0');
const sha = crypto.createHash('sha256').update(outputBytes).digest('hex');
const entry = `<version value="2.4.65" reboot="false" totalsize="${outputBytes.length}">\n` +
  `    <patchfile url="/patch/patch.xml?file=cn.2.4.65.rvp" size="${outputBytes.length}" crc="${checksum}"/>\n` +
  '</version>\n';
fs.writeFileSync(path.join(here, 'patch-entry-2.4.65.xml'), entry, 'utf8');
console.log(`SKILL_ROWS=${skillBin.rows} SKILL_BINARY_TRANSLATED_SLOTS=${skillBin.translatedSlots} DEDUP_GROUPS=${skillBin.reducedDuplicateGroups}`);
console.log(`PATCH=${output} SIZE=${outputBytes.length} CRC32=${checksum} SHA256=${sha}`);
