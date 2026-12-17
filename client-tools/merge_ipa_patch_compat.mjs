#!/usr/bin/env node
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import {fileURLToPath} from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const DEFAULT_SKILL_XML = path.resolve(HERE, '../../ios-port/extracted-rvp/asset_00794.xml');

const HAN = /[\u3400-\u9fff]/;
const XML_FIELDS = {
  '/config/job.xml': {m: ['name']},
  '/config/item.xml': {item: ['name', 'desc']},
  '/config/level.xml': {level: ['name', 'desc', 'auto']},
  '/config/mob.xml': {m: ['name']},
  '/config/mobdesc.xml': {m: ['desc']},
  '/config/stringres.xml': {string: ['str']},
  '/config/skillbase.xml': {skill: ['name', 'desc']},
  '/config/quest.xml': {m: ['name', 'desc']},
  '/config/world.xml': {area: ['name']},
  '/config/achievement.xml': {a: ['name', 'desc']},
  '/config/charlook.xml': {look: ['desc']},
  '/config/face.xml': {face: ['str']},
  '/config/guilock.xml': {m: ['prompt']},
  '/config/hit_modeleffect.xml': {effect: ['name']},
  '/config/magiceffect.xml': {effect: ['name', 'effecttext']},
  '/config/peakpvpbonus.xml': {r: ['sender', 'title', 'content']},
  '/config/princetrain.xml': {train: ['name']},
  '/config/vip.xml': {r: ['s']},
  '/config/viprecharge.xml': {r: ['name', 'cost', 'desc', 'first_desc']},
};
const GUI_ASSETS = {
  'asset_03738.xml': '/gui/login.xml',
  'asset_03726.xml': '/gui/hire.xml',
  'asset_03655.xml': '/gui/battleresultdata_damage_left.xml',
  'asset_03656.xml': '/gui/battleresultdata_damage_right.xml',
  'asset_03665.xml': '/gui/campsite.xml',
  'asset_03671.xml': '/gui/chat.xml',
  'asset_03682.xml': '/gui/dailylogin.xml',
};

function fail(message) { throw new Error(message); }

function parseIndex(data, label) {
  const rows = [];
  let cursor = 0;
  while (cursor < data.length) {
    const start = cursor;
    if (cursor + 4 > data.length) fail(`${label}: truncated row at ${cursor}`);
    const nameLength = data.readUInt32LE(cursor);
    cursor += 4;
    if (!nameLength || nameLength > 4096 || cursor + nameLength + 21 > data.length) {
      fail(`${label}: invalid row at ${start}`);
    }
    const name = data.subarray(cursor, cursor + nameLength).toString('utf8');
    cursor += nameLength;
    const flags = data.readUInt8(cursor++);
    const offset = Number(data.readBigUInt64LE(cursor)); cursor += 8;
    const storedSize = data.readUInt32LE(cursor); cursor += 4;
    const rawSize = data.readUInt32LE(cursor); cursor += 4;
    const modified = data.readUInt32LE(cursor); cursor += 4;
    rows.push({name, flags, offset, storedSize, rawSize, modified});
  }
  return rows;
}

function decodeRow(bytes, row, label) {
  if (row.offset < 25 || row.offset + row.storedSize > bytes.length) {
    fail(`${label}: resource out of bounds: ${row.name}`);
  }
  let data = bytes.subarray(row.offset, row.offset + row.storedSize);
  if (row.flags & 1) data = zlib.inflateSync(data);
  if (data.length !== row.rawSize) fail(`${label}: raw size mismatch: ${row.name}`);
  return data;
}

function scanBase(bytes) {
  let cursor = 25;
  let last = null;
  const records = [];
  while (cursor < bytes.length) {
    const result = zlib.inflateSync(bytes.subarray(cursor), {info: true});
    const consumed = result.engine.bytesWritten;
    if (!consumed || cursor + consumed > bytes.length) fail(`invalid base stream at ${cursor}`);
    last = {offset: cursor, storedSize: consumed, raw: result.buffer};
    records.push({offset: cursor, storedSize: consumed});
    cursor += consumed;
  }
  if (cursor !== bytes.length || !last) fail('invalid base archive tail');
  return {rows: parseIndex(last.raw, 'base index'), dataRecords: records.slice(0, -1)};
}

function attrMap(tag) {
  const out = new Map();
  const re = /([A-Za-z_][\w:.-]*)\s*=\s*"([^"]*)"/g;
  for (const match of tag.matchAll(re)) out.set(match[1], match[2]);
  return out;
}

function decodeXml(value) {
  return value.replace(/&quot;/g, '"').replace(/&apos;/g, "'")
    .replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&')
    .replace(/&#(\d+);/g, (_m, n) => String.fromCodePoint(Number(n)))
    .replace(/&#x([\da-f]+);/gi, (_m, n) => String.fromCodePoint(parseInt(n, 16)));
}

function escapeXml(value) {
  return String(value).replaceAll('&', '&amp;').replaceAll('"', '&quot;')
    .replaceAll('<', '&lt;').replaceAll('>', '&gt;');
}

function setAttr(tag, key, value) {
  const safe = key.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const re = new RegExp(`(\\s${safe}\\s*=\\s*)"[^"]*"`);
  if (!re.test(tag)) return tag;
  return tag.replace(re, (_m, prefix) => `${prefix}"${escapeXml(value)}"`);
}

function elementTags(xml) {
  const out = [];
  const re = /<([A-Za-z_][\w:.-]*)\b[^<>]*>/g;
  for (const match of xml.matchAll(re)) {
    const attrs = attrMap(match[0]);
    out.push({tag: match[1], raw: match[0], start: match.index, end: match.index + match[0].length,
      id: attrs.has('id') ? decodeXml(attrs.get('id')) : null, attrs});
  }
  return out;
}

function mergeXml(baseBytes, patchBytes, resource, groups) {
  const baseXml = baseBytes.toString('utf8');
  const patchXml = patchBytes.toString('utf8');
  const baseTags = elementTags(baseXml);
  const patchTags = elementTags(patchXml);
  const edits = [];
  const stats = {idMatches: 0, indexMatches: 0, attrsChanged: 0, skippedHan: 0, skippedMissing: 0};

  for (const [tagName, fields] of Object.entries(groups)) {
    const baseGroup = baseTags.filter(item => item.tag === tagName);
    const patchGroup = patchTags.filter(item => item.tag === tagName);
    const patchById = new Map();
    for (const entry of patchGroup) {
      if (entry.id === null) continue;
      const items = patchById.get(entry.id) ?? [];
      items.push(entry);
      patchById.set(entry.id, items);
    }
    for (let index = 0; index < baseGroup.length; index += 1) {
      const target = baseGroup[index];
      let source = null;
      if (target.id !== null) {
        const queue = patchById.get(target.id);
        if (queue?.length) { source = queue.shift(); stats.idMatches += 1; }
      }
      if (!source && baseGroup.length === patchGroup.length) {
        const atIndex = patchGroup[index];
        if (target.id === null && atIndex?.id === null) {
          source = atIndex;
          stats.indexMatches += 1;
        }
      }
      if (!source) { stats.skippedMissing += 1; continue; }
      let output = target.raw;
      for (const field of fields) {
        if (!target.attrs.has(field) || !source.attrs.has(field)) continue;
        const value = decodeXml(source.attrs.get(field));
        if (HAN.test(value)) { stats.skippedHan += 1; continue; }
        const old = decodeXml(target.attrs.get(field));
        if (old !== value) {
          output = setAttr(output, field, value);
          stats.attrsChanged += 1;
        }
      }
      if (output !== target.raw) edits.push({start: target.start, end: target.end, output});
    }
  }

  edits.sort((a, b) => b.start - a.start);
  let result = baseXml;
  for (const edit of edits) result = result.slice(0, edit.start) + edit.output + result.slice(edit.end);
  return {data: Buffer.from(result, 'utf8'), stats};
}

function xmlAttr(tag, key) {
  return attrMap(tag).has(key) ? decodeXml(attrMap(tag).get(key)) : '';
}

function activeSkills(xml) {
  const clean = xml.replace(/<!--[\s\S]*?-->/g, m => ' '.repeat(m.length));
  const out = [];
  for (const match of clean.matchAll(/<skill\b[^>]*>/g)) {
    out.push({id: xmlAttr(match[0], 'id'), name: xmlAttr(match[0], 'name'), desc: xmlAttr(match[0], 'desc')});
  }
  return out;
}

function replaceSkillBinary(sourceBytes, sourceXml, translatedXml) {
  const sourceRows = activeSkills(sourceXml);
  const translatedRows = activeSkills(translatedXml);
  const targetById = new Map();
  for (const row of translatedRows) {
    const queue = targetById.get(row.id) ?? [];
    queue.push(row);
    targetById.set(row.id, queue);
  }
  const uses = new Map();
  let matchedRows = 0;
  for (const sourceRow of sourceRows) {
    const targetQueue = targetById.get(sourceRow.id);
    const targetRow = targetQueue?.shift();
    if (!targetRow) continue;
    matchedRows += 1;
    for (const field of ['name', 'desc']) {
      const from = sourceRow[field];
      const to = targetRow[field];
      if (!from || !to || from === to || !HAN.test(from) || HAN.test(to)) continue;
      const list = uses.get(from) ?? [];
      list.push(to);
      uses.set(from, list);
    }
  }
  const replacements = [];
  let slots = 0;
  let missingGroups = 0;
  for (const [from, targetsIn] of uses) {
    const needle = Buffer.from(from, 'utf8');
    if (!needle.length || needle.length > 255) continue;
    const positions = [];
    let cursor = 0;
    while ((cursor = sourceBytes.indexOf(needle, cursor)) >= 0) {
      if (cursor > 0 && sourceBytes[cursor - 1] === needle.length) positions.push(cursor);
      cursor += needle.length;
    }
    if (!positions.length) { missingGroups += 1; continue; }
    if (positions.length > targetsIn.length) fail(`too many iOS binary occurrences for skill text: ${from.slice(0, 32)}`);
    let targets = targetsIn;
    if (positions.length < targetsIn.length) {
      const counts = new Map();
      for (const item of targetsIn) counts.set(item, (counts.get(item) ?? 0) + 1);
      const canonical = [...counts].sort((a, b) => b[1] - a[1])[0][0];
      targets = Array(positions.length).fill(canonical);
    }
    for (let i = 0; i < positions.length; i += 1) {
      const target = Buffer.from(targets[i], 'utf8');
      if (target.length > 255) fail(`translated skill string exceeds 255 bytes: ${from.slice(0, 32)}`);
      replacements.push({start: positions[i] - 1, end: positions[i] + needle.length,
        data: Buffer.concat([Buffer.from([target.length]), target])});
      slots += 1;
    }
  }
  replacements.sort((a, b) => a.start - b.start);
  for (let i = 1; i < replacements.length; i += 1) {
    if (replacements[i].start < replacements[i - 1].end) fail('overlapping skill binary strings');
  }
  const chunks = [];
  let cursor = 0;
  for (const item of replacements) {
    chunks.push(sourceBytes.subarray(cursor, item.start), item.data);
    cursor = item.end;
  }
  chunks.push(sourceBytes.subarray(cursor));
  if (!slots) fail('no translated skill strings matched the IPA skill binary');
  return {data: Buffer.concat(chunks), rows: sourceRows.length, matchedRows, slots,
    translatedGroups: uses.size, binaryGroups: uses.size - missingGroups, missingGroups};
}

function encodeIndex(rows) {
  const records = [];
  for (const row of rows) {
    const name = Buffer.from(row.name, 'utf8');
    const record = Buffer.alloc(4 + name.length + 1 + 20);
    let p = 0;
    record.writeUInt32LE(name.length, p); p += 4;
    name.copy(record, p); p += name.length;
    record.writeUInt8(row.flags, p++);
    record.writeBigUInt64LE(BigInt(row.offset), p); p += 8;
    record.writeUInt32LE(row.storedSize, p); p += 4;
    record.writeUInt32LE(row.rawSize, p); p += 4;
    record.writeUInt32LE(row.modified, p);
    records.push(record);
  }
  return Buffer.concat(records);
}

function writePatch(templateHeader, entries) {
  const chunks = [];
  const rows = [];
  let offset = 25;
  const modified = Math.floor(Date.now() / 1000);
  for (const [name, data] of entries) {
    const packed = zlib.deflateSync(data, {level: 9});
    rows.push({name, flags: 1, offset, storedSize: packed.length, rawSize: data.length, modified});
    chunks.push(packed);
    offset += packed.length;
  }
  const rawIndex = encodeIndex(rows);
  const packedIndex = zlib.deflateSync(rawIndex, {level: 9});
  const header = Buffer.from(templateHeader);
  header.writeUInt32BE(rawIndex.length, 12);
  header.writeUInt32BE(packedIndex.length, 16);
  return Buffer.concat([header, ...chunks, packedIndex]);
}

function main() {
  const [basePath, patchPath, outputPath, skillXmlPath = DEFAULT_SKILL_XML] = process.argv.slice(2);
  if (!basePath || !patchPath || !outputPath) {
    fail('usage: node merge_ipa_patch_compat.mjs <base-data.rvp> <patch.rvp> <output-patch.rvp> [skill-source.xml]');
  }
  const base = fs.readFileSync(basePath);
  const patch = fs.readFileSync(patchPath);
  const baseArchive = scanBase(base);
  const baseByPath = new Map(baseArchive.rows.map(row => [row.name.toLowerCase(), row]));
  const originalResources = new Map();
  for (const row of baseArchive.rows) originalResources.set(row.name.toLowerCase(), decodeRow(base, row, 'base'));
  const patchMapSize = patch.readUInt32BE(16);
  const patchMap = zlib.inflateSync(patch.subarray(patch.length - patchMapSize));
  if (patchMap.length !== patch.readUInt32BE(12)) fail('source patch map size mismatch');
  const patchRows = parseIndex(patchMap, 'source patch index');
  const patchResources = new Map(patchRows.map(row => [row.name.toLowerCase(), decodeRow(patch, row, 'source patch')]));

  const specs = structuredClone(XML_FIELDS);
  for (const [asset, resource] of Object.entries(GUI_ASSETS)) {
    const jsonPath = path.join(path.dirname(patchPath), 'gui-small-vi.json');
    const json = JSON.parse(fs.readFileSync(jsonPath, 'utf8'))[asset];
    if (!json?.entries) fail(`missing GUI translation rows for ${asset}`);
    const tags = {};
    for (const row of json.entries) {
      const fields = Object.keys(row).filter(key => !['index', 'id', 'tag'].includes(key));
      tags[row.tag] = [...new Set([...(tags[row.tag] ?? []), ...fields])];
    }
    specs[resource] = tags;
  }

  const merged = new Map();
  const reports = [];
  for (const [resource, groups] of Object.entries(specs)) {
    const key = resource.toLowerCase();
    const baseBytes = originalResources.get(key);
    const patchBytes = patchResources.get(key);
    if (!baseBytes || !patchBytes) fail(`resource missing from IPA or patch: ${resource}`);
    const result = mergeXml(baseBytes, patchBytes, resource, groups);
    if (!result.data.equals(baseBytes)) merged.set(resource, result.data);
    reports.push(`${resource}: id=${result.stats.idMatches} index=${result.stats.indexMatches} changed=${result.stats.attrsChanged} skipped=${result.stats.skippedMissing}`);
  }

  const skillXmlKey = '/config/skillbase.xml';
  const skillBinKey = '/config/skillbase.bin';
  const skillBin = replaceSkillBinary(
    originalResources.get(skillBinKey),
    fs.readFileSync(skillXmlPath, 'utf8'),
    merged.get(skillXmlKey).toString('utf8'),
  );
  merged.set(skillBinKey, skillBin.data);

  if (!merged.size) fail('no IPA resources changed');
  const patchEntries = [...merged.entries()];
  const overlay = writePatch(patch.subarray(0, 25), patchEntries);
  fs.writeFileSync(outputPath, overlay, {flag: 'wx'});
  console.log(`BASE_INDEX_ENTRIES=${baseArchive.rows.length}`);
  console.log(`SOURCE_PATCH_RESOURCES=${patchResources.size}`);
  console.log(`COMPAT_OVERLAY_RESOURCES=${merged.size}`);
  console.log(`SKILL_XML_ROWS=${skillBin.rows} IPA_SKILL_ID_MATCHES=${skillBin.matchedRows} TRANSLATED_TEXT_GROUPS=${skillBin.translatedGroups} BINARY_GROUPS=${skillBin.binaryGroups} SKIPPED_GROUPS=${skillBin.missingGroups} BINARY_SLOTS=${skillBin.slots}`);
  for (const report of reports) console.log(report);
  console.log(`OUTPUT_SIZE=${overlay.length}`);
  console.log('IOS_BASE_COMPAT_MERGE=OK');
}

main();
