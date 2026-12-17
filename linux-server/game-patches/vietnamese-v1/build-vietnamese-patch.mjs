#!/usr/bin/env node
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import crypto from 'node:crypto';

const here = path.dirname(new URL(import.meta.url).pathname.replace(/^\/(\w:)/, '$1'));
const defaults = {
  assets: path.resolve(here, '../../../../ios-port/extracted-rvp'),
  item: path.resolve(here, '../../../../ios-port/extracted-rvp/asset_00769.xml'),
  template: path.resolve(here, '../hero-names-vietnam/cn.2.4.63.rvp'),
  output: path.resolve(here, 'cn.2.4.64.rvp'),
};

function args() {
  const result = {...defaults};
  const names = new Map([
    ['--assets', 'assets'], ['--item-xml', 'item'],
    ['--template', 'template'], ['--output', 'output'],
  ]);
  for (let i = 2; i < process.argv.length; i += 2) {
    const key = names.get(process.argv[i]);
    if (!key || !process.argv[i + 1]) {
      throw new Error('Usage: node build-vietnamese-patch.mjs [--assets DIR] [--item-xml FILE] [--template FILE] [--output FILE]');
    }
    result[key] = path.resolve(process.argv[i + 1]);
  }
  return result;
}

function readJson(file) {
  return JSON.parse(fs.readFileSync(path.join(here, file), 'utf8'));
}

function xmlEscape(value) {
  return String(value).replaceAll('&', '&amp;').replaceAll('"', '&quot;')
    .replaceAll('<', '&lt;').replaceAll('>', '&gt;');
}

function attr(tag, name) {
  const match = tag.match(new RegExp(`(?:^|\\s)${name}="([^"]*)"`));
  return match ? match[1] : null;
}

function setAttr(tag, name, value) {
  const pattern = new RegExp(`(\\s${name}=")[^"]*(")`);
  if (!pattern.test(tag)) throw new Error(`Missing XML attribute ${name}`);
  return tag.replace(pattern, (_all, before, after) => `${before}${xmlEscape(value)}${after}`);
}

function hasHan(value) {
  return /[\u3400-\u9fff]/.test(value || '');
}

function assertNoHanFields(tag, fields, label, index, id = null) {
  for (const field of fields) {
    if (hasHan(attr(tag, field))) {
      throw new Error(`${label}: untranslated CJK remains at source index ${index}, id ${id ?? attr(tag, 'id')}, field ${field}`);
    }
  }
}

function replaceElements(xml, tagName, callback) {
  const pattern = new RegExp(`<${tagName}\\b[^>]*>`, 'g');
  const comments = [...xml.matchAll(/<!--[\s\S]*?-->/g)].map(m => [m.index, m.index + m[0].length]);
  let index = 0;
  const changed = xml.replace(pattern, (tag, offset) => {
    if (comments.some(([start, end]) => offset >= start && offset < end)) return tag;
    index += 1;
    return callback(tag, index);
  });
  return {xml: changed, count: index};
}

function applyMapXml(source, tagName, translations, fields, label, allowMissing = false, requireNoHan = false) {
  const records = translations;
  const seen = new Set();
  const result = replaceElements(source, tagName, (tag, index) => {
    const id = attr(tag, 'id');
    if (id === null || !Object.hasOwn(records, id)) {
      if (requireNoHan) assertNoHanFields(tag, fields, label, index, id);
      return tag;
    }
    seen.add(id);
    const record = typeof records[id] === 'string' ? {[fields[0]]: records[id]} : records[id];
    let output = tag;
    for (const field of fields) {
      if (Object.hasOwn(record, field) && attr(output, field) !== null) {
        output = setAttr(output, field, record[field]);
      }
    }
    if (requireNoHan) assertNoHanFields(output, fields, label, index, id);
    return output;
  });
  const missing = Object.keys(records).filter(id => !seen.has(id));
  if (missing.length && !allowMissing) throw new Error(`${label}: translation IDs absent from source: ${missing.slice(0, 20).join(',')}`);
  if (missing.length) console.log(`${label}: skipped ${missing.length} IDs not present in this client build`);
  return {data: Buffer.from(result.xml, 'utf8'), count: result.count, translated: seen.size};
}

function applyIndexedXml(source, tagName, translations, fields, label, requireFullCoverage = false, requireNoHan = false) {
  const byIndex = new Map(translations.map(row => [Number(row.index), row]));
  const activeCount = replaceElements(source, tagName, tag => tag).count;
  const unanchored = translations.filter(row => row.id === undefined || row.id === '');
  const indexOffset = Math.max(0, ...unanchored.map(row => Number(row.index))) - activeCount;
  const effectiveOffset = Math.max(0, indexOffset);
  const byId = new Map();
  for (const row of translations) {
    if (row.id === undefined || row.id === '') continue;
    const group = byId.get(String(row.id)) || [];
    group.push(row);
    byId.set(String(row.id), group);
  }
  const result = replaceElements(source, tagName, (tag, index) => {
    let row = byIndex.get(index + effectiveOffset);
    const sourceId = attr(tag, 'id');
    const idCandidates = sourceId === null ? null : byId.get(String(sourceId));
    if (idCandidates?.length) {
      row = [...idCandidates].sort((a, b) => {
        const da = Math.min(Math.abs(Number(a.index) - index), Math.abs(Number(a.index) - index - 1));
        const db = Math.min(Math.abs(Number(b.index) - index), Math.abs(Number(b.index) - index - 1));
        return da - db;
      })[0];
    }
    if (!row) {
      if (requireNoHan) assertNoHanFields(tag, fields, label, index);
      return tag;
    }
    if (row.id !== undefined && row.id !== '' && attr(tag, 'id') !== String(row.id)) {
      throw new Error(`${label}: source index ${index} has a different ID`);
    }
    let output = tag;
    for (const field of fields) {
      if (Object.hasOwn(row, field) && attr(output, field) !== null) {
        output = setAttr(output, field, row[field]);
      }
    }
    if (requireNoHan) assertNoHanFields(output, fields, label, index);
    return output;
  });
  if (requireFullCoverage && byIndex.size !== result.count) {
    throw new Error(`${label}: expected ${result.count} source entries, found ${byIndex.size}`);
  }
  return {data: Buffer.from(result.xml, 'utf8'), count: result.count, translated: byIndex.size};
}

function applySkillXml(source, translations, label) {
  const comments = [...source.matchAll(/<!--[\s\S]*?-->/g)]
    .map(match => [match.index, match.index + match[0].length]);
  const sourceRows = [];
  let sourceIndex = 0;
  for (const match of source.matchAll(/<skill\b[^>]*>/g)) {
    if (comments.some(([start, end]) => match.index >= start && match.index < end)) continue;
    sourceIndex += 1;
    sourceRows.push({index: sourceIndex, id: attr(match[0], 'id')});
  }
  const sourceById = new Map();
  for (const row of sourceRows) {
    const group = sourceById.get(row.id) || [];
    group.push(row);
    sourceById.set(row.id, group);
  }
  const translationsById = new Map();
  for (const row of translations) {
    const group = translationsById.get(String(row.id)) || [];
    group.push(row);
    translationsById.set(String(row.id), group);
  }
  const assignment = new Map();
  const distance = (translation, sourceRow) => Math.min(
    Math.abs(Number(translation.index) - sourceRow.index),
    Math.abs(Number(translation.index) - 3 - sourceRow.index),
    Math.abs(Number(translation.index) + 3 - sourceRow.index),
  );
  for (const [id, sourceGroup] of sourceById) {
    const candidates = [...(translationsById.get(String(id)) || [])]
      .sort((a, b) => Number(a.index) - Number(b.index));
    const targets = [...sourceGroup].sort((a, b) => a.index - b.index);
    if (candidates.length >= targets.length) {
      const remaining = [...candidates];
      for (const target of targets) {
        let best = 0;
        for (let i = 1; i < remaining.length; i++) {
          if (distance(remaining[i], target) < distance(remaining[best], target)) best = i;
        }
        assignment.set(target.index, remaining.splice(best, 1)[0]);
      }
    } else {
      const remaining = [...targets];
      for (const candidate of candidates) {
        let best = 0;
        for (let i = 1; i < remaining.length; i++) {
          if (distance(candidate, remaining[i]) < distance(candidate, remaining[best])) best = i;
        }
        assignment.set(remaining.splice(best, 1)[0].index, candidate);
      }
    }
  }
  const result = replaceElements(source, 'skill', (tag, index) => {
    const row = assignment.get(index);
    let output = tag;
    if (row) {
      for (const field of ['name', 'desc']) {
        if (Object.hasOwn(row, field) && attr(output, field) !== null) {
          output = setAttr(output, field, row[field]);
        }
      }
    }
    for (const field of ['name', 'desc']) {
      if (hasHan(attr(output, field))) {
        throw new Error(`${label}: untranslated CJK remains at source index ${index}, id ${attr(output, 'id')}, field ${field}`);
      }
    }
    return output;
  });
  return {data: Buffer.from(result.xml, 'utf8'), count: result.count, translated: assignment.size};
}

function crc32(buffer) {
  let crc = 0xffffffff;
  for (const byte of buffer) {
    crc ^= byte;
    for (let bit = 0; bit < 8; bit++) crc = (crc >>> 1) ^ ((crc & 1) ? 0xedb88320 : 0);
  }
  return (crc ^ 0xffffffff) >>> 0;
}

function readTemplate(file) {
  const bytes = fs.readFileSync(file);
  if (bytes.subarray(0, 4).toString('ascii') !== 'RVP\x02' || bytes[24] !== 0x63) {
    throw new Error('Expected an RVP v2 c-template patch');
  }
  const mapSize = bytes.readUInt32BE(16);
  const mapStart = bytes.length - mapSize;
  if (mapSize < 8 || mapStart <= 25) throw new Error('Invalid RVP template metadata');
  const map = zlib.inflateSync(bytes.subarray(mapStart));
  if (map.length !== bytes.readUInt32BE(12)) throw new Error('RVP template map size mismatch');
  return bytes.subarray(0, 25);
}

function makeMapRecord(resource, offset, compressedLength, rawLength, modified) {
  const name = Buffer.from(resource, 'utf8');
  const row = Buffer.alloc(4 + name.length + 1 + 5 * 4);
  let p = 0;
  row.writeUInt32LE(name.length, p); p += 4;
  name.copy(row, p); p += name.length;
  row.writeUInt8(1, p++);
  row.writeUInt32LE(offset, p); p += 4;
  row.writeUInt32LE(0, p); p += 4;
  row.writeUInt32LE(compressedLength, p); p += 4;
  row.writeUInt32LE(rawLength, p); p += 4;
  row.writeUInt32LE(modified, p);
  return row;
}

function main() {
  const options = args();
  const items = Object.assign({}, readJson('item-a-vi.json'), readJson('item-b-vi.json'), readJson('item-c-vi.json'));
  const levels = Object.assign({}, readJson('level-1001-1100-vi.json'),
    readJson('level-1101-1300-vi.json'), readJson('level-b-vi.json'), readJson('level-special-vi.json'));
  // Level data defines auto=0 as user-toggleable after a 3-star clear,
  // auto=1 as forced auto, and auto=2 as disabled. Keep the tutorial manual;
  // allow auto on subsequent campaign stages once they have been cleared.
  levels['1001'].auto = '2';
  for (const id of Object.keys(levels).map(Number)) {
    if (id >= 1002) levels[String(id)].auto = '0';
  }
  const strings = readJson('stringres-a-vi.json').entries;
  const mobs = readJson('mob-vi.json');
  const skills = fs.readdirSync(here)
    .filter(name => /^skill.*-vi\.json$/.test(name))
    .flatMap(name => readJson(name).entries)
    .sort((a, b) => Number(a.index) - Number(b.index));
  const quests = [
    ...readJson('quest-001-100-vi.json').entries,
    ...readJson('quest-101-200-vi.json').entries,
    ...readJson('quest-201-287-vi.json').entries,
  ].sort((a, b) => Number(a.index) - Number(b.index));
  const misc = readJson('quest-misc-vi.json');
  const display = readJson('display-config-vi.json');
  const charlook = readJson('charlook-vi.json');
  const smallGui = readJson('gui-small-vi.json');
  const inputs = [
    {resource: '/config/item.xml', file: options.item, tag: 'item', fields: ['name', 'desc'], map: items, allowMissing: true, noHan: true},
    {resource: '/config/level.xml', file: path.join(options.assets, 'asset_00772.xml'), tag: 'level', fields: ['name', 'desc', 'auto'], map: levels, allowMissing: true, noHan: true},
    {resource: '/config/mob.xml', file: path.join(options.assets, 'asset_00779.xml'), tag: 'm', fields: ['name'], map: mobs.mob, noHan: true},
    {resource: '/config/mobdesc.xml', file: path.join(options.assets, 'asset_00780.xml'), tag: 'm', fields: ['desc'], map: mobs.mobdesc, noHan: true},
    {resource: '/config/stringres.xml', file: path.join(options.assets, 'asset_00800.xml'), tag: 'string', fields: ['str'], rows: strings, full: true, noHan: true},
    {resource: '/config/skillbase.xml', file: path.join(options.assets, 'asset_00794.xml'), tag: 'skill', fields: ['name', 'desc'], rows: skills, noHan: true},
    {resource: '/config/quest.xml', file: path.join(options.assets, 'asset_00792.xml'), tag: 'm', fields: ['name', 'desc'], rows: quests, full: true, noHan: true},
    {resource: '/config/world.xml', file: path.join(options.assets, 'asset_00806.xml'), tag: 'area', fields: ['name'], rows: misc['asset_00806.xml'].entries, noHan: true},
    {resource: '/config/achievement.xml', file: path.join(options.assets, 'asset_00741.xml'), tag: 'a', fields: ['name', 'desc'], rows: misc['asset_00741.xml'].entries, noHan: true},
    {resource: '/config/charlook.xml', file: path.join(options.assets, 'asset_00745.xml'), tag: 'look', fields: ['desc'], rows: charlook.entries, noHan: true},
  ];
  const displayResources = [
    ['asset_00757.xml', '/config/face.xml', 'face', ['str']],
    ['asset_00763.xml', '/config/guilock.xml', 'm', ['prompt']],
    ['asset_00767.xml', '/config/hit_modeleffect.xml', 'effect', ['name']],
    ['asset_00774.xml', '/config/magiceffect.xml', 'effect', ['name', 'effecttext']],
    ['asset_00783.xml', '/config/peakpvpbonus.xml', 'r', ['sender', 'title', 'content']],
    ['asset_00789.xml', '/config/princetrain.xml', 'train', ['name']],
    ['asset_00804.xml', '/config/vip.xml', 'r', ['s']],
    ['asset_00805.xml', '/config/viprecharge.xml', 'r', ['name', 'cost', 'desc', 'first_desc']],
  ];
  for (const [asset, resource, tag, fields] of displayResources) {
    inputs.push({resource, file: path.join(options.assets, asset), tag, fields, rows: display[asset].entries, noHan: true});
  }
  const smallGuiResources = {
    'asset_03738.xml': '/gui/login.xml',
    'asset_03726.xml': '/gui/hire.xml',
    'asset_03655.xml': '/gui/battleresultdata_damage_left.xml',
    'asset_03656.xml': '/gui/battleresultdata_damage_right.xml',
    'asset_03665.xml': '/gui/campsite.xml',
    'asset_03671.xml': '/gui/chat.xml',
    'asset_03682.xml': '/gui/dailylogin.xml',
  };
  for (const [asset, resource] of Object.entries(smallGuiResources)) {
    const groups = new Map();
    for (const row of smallGui[asset].entries) {
      const group = groups.get(row.tag) || [];
      group.push(row);
      groups.set(row.tag, group);
    }
    inputs.push({
      resource,
      file: path.join(options.assets, asset),
      groups: [...groups].map(([tag, rows]) => ({
        tag,
        rows,
        fields: [...new Set(rows.flatMap(row => Object.keys(row).filter(key => !['index', 'id', 'tag'].includes(key))))],
      })),
    });
  }

  const template = readTemplate(options.template);
  const modified = Math.floor(Date.now() / 1000);
  const bodyParts = [];
  const mapRows = [];
  let offset = 25;
  for (const item of inputs) {
    const source = fs.readFileSync(item.file, 'utf8');
    let transformed = item.map
      ? applyMapXml(source, item.tag, item.map, item.fields, item.resource, item.allowMissing || false, item.noHan || false)
      : item.resource === '/config/skillbase.xml'
        ? applySkillXml(source, item.rows, item.resource)
        : item.groups
          ? (() => {
              let data = source;
              let count = 0;
              let translated = 0;
              for (const group of item.groups) {
                const result = applyIndexedXml(data, group.tag, group.rows, group.fields, item.resource, false, true);
                data = result.data.toString('utf8');
                count += result.count;
                translated += result.translated;
              }
              return {data: Buffer.from(data, 'utf8'), count, translated};
            })()
          : applyIndexedXml(source, item.tag, item.rows, item.fields, item.resource, item.full || false, item.noHan || false);
    const packed = zlib.deflateSync(transformed.data, {level: 9});
    bodyParts.push(packed);
    mapRows.push(makeMapRecord(item.resource, offset, packed.length, transformed.data.length, modified));
    offset += packed.length;
    console.log(`${item.resource}: records=${transformed.count} localized=${transformed.translated} raw=${transformed.data.length} compressed=${packed.length}`);
  }
  const mapData = Buffer.concat(mapRows);
  const mapCompressed = zlib.deflateSync(mapData, {level: 9});
  template.writeUInt32BE(mapData.length, 12);
  template.writeUInt32BE(mapCompressed.length, 16);
  const output = Buffer.concat([template, ...bodyParts, mapCompressed]);
  fs.mkdirSync(path.dirname(options.output), {recursive: true});
  fs.writeFileSync(options.output, output);
  const sha = crypto.createHash('sha256').update(output).digest('hex');
  const checksum = crc32(output).toString(16).toUpperCase().padStart(8, '0');
  const entry = `<version value="2.4.64" reboot="false" totalsize="${output.length}">\n` +
    `    <patchfile url="/patch/patch.xml?file=cn.2.4.64.rvp" size="${output.length}" crc="${checksum}"/>\n` +
    '</version>\n';
  fs.writeFileSync(path.join(path.dirname(options.output), 'patch-entry.xml'), entry, 'utf8');
  console.log(`PATCH=${options.output}`);
  console.log(`SIZE=${output.length} CRC32=${checksum} SHA256=${sha}`);
}

main();
