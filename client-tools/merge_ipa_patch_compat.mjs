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
  // The iOS binary has this shared effect label outside skillbase.xml.
  const bomb = Buffer.from('炸弹', 'utf8');
  let bombCursor = 0;
  while ((bombCursor = sourceBytes.indexOf(bomb, bombCursor)) >= 0) {
    if (bombCursor > 0 && sourceBytes[bombCursor - 1] === bomb.length) {
      const target = Buffer.from('Bom', 'utf8');
      replacements.push({start: bombCursor - 1, end: bombCursor + bomb.length,
        data: Buffer.concat([Buffer.from([target.length]), target])});
      slots += 1;
    }
    bombCursor += bomb.length;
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

function applyItemOverrides(xml, overrides) {
  let matched = 0;
  const output = xml.replace(/<item\b[^<>]*>/g, tag => {
    const id = xmlAttr(tag, 'id');
    const row = overrides[id];
    if (!row) return tag;
    let result = tag;
    for (const field of ['name', 'desc']) {
      if (typeof row[field] === 'string') result = setAttr(result, field, row[field]);
    }
    if (result !== tag) matched += 1;
    return result;
  });
  const unresolved = [];
  for (const tag of output.matchAll(/<item\b[^<>]*>/g)) {
    const id = xmlAttr(tag[0], 'id');
    const name = xmlAttr(tag[0], 'name');
    const desc = xmlAttr(tag[0], 'desc');
    if (HAN.test(name) || HAN.test(desc)) unresolved.push(id);
  }
  if (unresolved.length) fail(`item names/descriptions still contain CJK after overrides: ${unresolved.join(', ')}`);
  return {xml: output, matched};
}

function validateMergedItemXml(xml) {
  const unresolved = [];
  for (const tag of xml.matchAll(/<item\b[^<>]*>/g)) {
    const id = xmlAttr(tag[0], 'id');
    const name = xmlAttr(tag[0], 'name');
    const desc = xmlAttr(tag[0], 'desc');
    if (HAN.test(name) || HAN.test(desc) || /\?{2,}/.test(name) || /\?{2,}/.test(desc)) {
      unresolved.push(id);
    }
  }
  if (unresolved.length) {
    fail(`merged IPA item names/descriptions still contain CJK or question-mark placeholders: ${unresolved.join(', ')}`);
  }
}

function validateHeroRosterXml(xml, catalog) {
  const rows = elementTags(xml).filter(item => item.tag === 'm');
  const unresolved = [];
  for (const hero of catalog) {
    const matches = rows.filter(item => item.id === String(hero.id));
    if (!matches.length || matches.some(item => {
      const name = xmlAttr(item.raw, 'name');
      return !name || HAN.test(name) || /\?{2,}/.test(name);
    })) unresolved.push(`${hero.id}:${hero.name}`);
  }
  if (unresolved.length) {
    fail(`merged IPA roster is missing or has unresolved hero names: ${unresolved.join(', ')}`);
  }
}

function applySkillXmlFixups(xml) {
  let fixed = 0;
  const comments = [...xml.matchAll(/<!--[\s\S]*?-->/g)].map(match => [match.index, match.index + match[0].length]);
  const output = xml.replace(/<skill\b[^<>]*>/g, (tag, offset) => {
    if (comments.some(([start, end]) => offset >= start && offset < end)) return tag;
    if (xmlAttr(tag, 'id') !== '5000' || !HAN.test(xmlAttr(tag, 'desc'))) return tag;
    fixed += 1;
    return setAttr(tag, 'desc', 'Tăng chỉ số cho tướng khi sử dụng trang phục.');
  });
  const unresolved = activeSkills(output).filter(row => HAN.test(row.name) || HAN.test(row.desc)
    || /\?{2,}/.test(row.name) || /\?{2,}/.test(row.desc));
  if (unresolved.length) fail(`active skill names/descriptions still contain CJK: ${unresolved.map(row => row.id).join(', ')}`);
  return {xml: output, fixed};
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

  const itemOverridePath = path.resolve(HERE, '../linux-server/game-patches/vietnamese-v1/item-extra-vi.json');
  const itemOverrides = JSON.parse(fs.readFileSync(itemOverridePath, 'utf8'));
  const itemKey = '/config/item.xml';
  const itemPatch = patchResources.get(itemKey);
  if (!itemPatch) fail(`resource missing from source patch: ${itemKey}`);
  const itemFix = applyItemOverrides(itemPatch.toString('utf8'), itemOverrides);
  patchResources.set(itemKey, Buffer.from(itemFix.xml, 'utf8'));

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
    if (!patchBytes) {
      reports.push(`${resource}: absent from source patch`);
      continue;
    }
    if (!baseBytes) fail(`resource missing from IPA base: ${resource}`);
    const result = mergeXml(baseBytes, patchBytes, resource, groups);
    let output = result.data;
    if (resource === '/config/stringres.xml' || resource === '/gui/login.xml') {
      output = Buffer.from(output.toString('utf8').replace(/\s*\[PATCH\s+2\.4\.\d+[^\]]*\]/g, ''), 'utf8');
    }
    if (!output.equals(baseBytes)) merged.set(resource, output);
    reports.push(`${resource}: id=${result.stats.idMatches} index=${result.stats.indexMatches} changed=${result.stats.attrsChanged} skipped=${result.stats.skippedMissing}`);
  }

  const finalItemXml = merged.get(itemKey) ?? originalResources.get(itemKey);
  validateMergedItemXml(finalItemXml.toString('utf8'));
  const heroCatalog = JSON.parse(fs.readFileSync(
    path.resolve(HERE, '../linux-server/gm_web/hero-catalog-vi.json'), 'utf8'));
  const finalJobXml = merged.get('/config/job.xml') ?? originalResources.get('/config/job.xml');
  validateHeroRosterXml(finalJobXml.toString('utf8'), heroCatalog);

  const skillXmlKey = '/config/skillbase.xml';
  const skillBinKey = '/config/skillbase.bin';
  const skillXmlFix = applySkillXmlFixups(merged.get(skillXmlKey).toString('utf8'));
  merged.set(skillXmlKey, Buffer.from(skillXmlFix.xml, 'utf8'));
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
  console.log(`ITEM_OVERRIDES_APPLIED=${itemFix.matched} ITEM_OVERRIDES_DEFINED=${Object.keys(itemOverrides).length}`);
  console.log(`SKILL_XML_CJK_FIXUPS=${skillXmlFix.fixed}`);
  console.log(`SKILL_XML_ROWS=${skillBin.rows} IPA_SKILL_ID_MATCHES=${skillBin.matchedRows} TRANSLATED_TEXT_GROUPS=${skillBin.translatedGroups} BINARY_GROUPS=${skillBin.binaryGroups} SKIPPED_GROUPS=${skillBin.missingGroups} BINARY_SLOTS=${skillBin.slots}`);
  for (const report of reports) console.log(report);
  console.log(`OUTPUT_SIZE=${overlay.length}`);
  console.log('IOS_BASE_COMPAT_MERGE=OK');
}

main();
