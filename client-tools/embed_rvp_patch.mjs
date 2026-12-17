#!/usr/bin/env node
import fs from 'node:fs';
import zlib from 'node:zlib';
import crypto from 'node:crypto';

function fail(message) {
  throw new Error(message);
}

function parseIndex(data, label) {
  const rows = [];
  let cursor = 0;
  while (cursor < data.length) {
    const start = cursor;
    if (cursor + 4 > data.length) fail(`${label}: truncated name length at ${cursor}`);
    const nameLength = data.readUInt32LE(cursor);
    cursor += 4;
    if (!nameLength || nameLength > 4096 || cursor + nameLength + 21 > data.length) {
      fail(`${label}: invalid index row at ${start}`);
    }
    const name = data.subarray(cursor, cursor + nameLength).toString('utf8');
    cursor += nameLength;
    const flags = data.readUInt8(cursor++);
    const offset = Number(data.readBigUInt64LE(cursor));
    cursor += 8;
    const storedSize = data.readUInt32LE(cursor);
    cursor += 4;
    const rawSize = data.readUInt32LE(cursor);
    cursor += 4;
    const modified = data.readUInt32LE(cursor);
    cursor += 4;
    rows.push({name, flags, offset, storedSize, rawSize, modified});
  }
  return rows;
}

function encodeIndex(rows) {
  const records = [];
  for (const row of rows) {
    const name = Buffer.from(row.name, 'utf8');
    const record = Buffer.alloc(4 + name.length + 1 + 20);
    let cursor = 0;
    record.writeUInt32LE(name.length, cursor);
    cursor += 4;
    name.copy(record, cursor);
    cursor += name.length;
    record.writeUInt8(row.flags, cursor++);
    record.writeBigUInt64LE(BigInt(row.offset), cursor);
    cursor += 8;
    record.writeUInt32LE(row.storedSize, cursor);
    cursor += 4;
    record.writeUInt32LE(row.rawSize, cursor);
    cursor += 4;
    record.writeUInt32LE(row.modified, cursor);
    records.push(record);
  }
  return Buffer.concat(records);
}

function scanZlibRecords(bytes) {
  let cursor = 25;
  let last = null;
  const records = [];
  while (cursor < bytes.length) {
    const result = zlib.inflateSync(bytes.subarray(cursor), {info: true});
    const consumed = result.engine.bytesWritten;
    if (!consumed || cursor + consumed > bytes.length) fail(`invalid zlib record at ${cursor}`);
    last = {offset: cursor, storedSize: consumed, raw: result.buffer};
    records.push({offset: cursor, storedSize: consumed});
    cursor += consumed;
  }
  if (cursor !== bytes.length || !last) fail('base archive has trailing bytes or no resources');
  return {footer: last, records};
}

function unpackPatch(bytes, label) {
  if (bytes.length < 25 || bytes.subarray(0, 4).toString('ascii') !== 'RVP\x02') {
    fail(`${label}: not an RVP v2 archive`);
  }
  const mapSize = bytes.readUInt32BE(16);
  if (mapSize < 8 || mapSize > bytes.length - 25) fail(`${label}: invalid map size`);
  const mapOffset = bytes.length - mapSize;
  const map = zlib.inflateSync(bytes.subarray(mapOffset));
  if (map.length !== bytes.readUInt32BE(12)) fail(`${label}: map length mismatch`);
  const rows = parseIndex(map, label);
  const entries = new Map();
  for (const row of rows) {
    if (row.offset < 25 || row.offset + row.storedSize > mapOffset) {
      fail(`${label}: resource range out of bounds: ${row.name}`);
    }
    let data = bytes.subarray(row.offset, row.offset + row.storedSize);
    if (row.flags & 1) data = zlib.inflateSync(data);
    if (data.length !== row.rawSize) fail(`${label}: resource size mismatch: ${row.name}`);
    const key = row.name.toLowerCase();
    if (entries.has(key)) fail(`${label}: duplicate path ${row.name}`);
    entries.set(key, {row, data});
  }
  return entries;
}

function main() {
  const [basePath, patchPath, outputPath] = process.argv.slice(2);
  if (!basePath || !patchPath || !outputPath) {
    fail('usage: node embed_rvp_patch.mjs <base-data.rvp> <patch.rvp> <output-data.rvp>');
  }
  const base = fs.readFileSync(basePath);
  const patchBytes = fs.readFileSync(patchPath);
  if (base.length < 25 || base.subarray(0, 4).toString('ascii') !== 'RVP\x02') {
    fail('base file is not an RVP v2 archive');
  }

  const scan = scanZlibRecords(base);
  const footer = scan.footer;
  const baseRows = parseIndex(footer.raw, 'base index');
  const dataRecords = scan.records.slice(0, -1);
  if (dataRecords.length !== baseRows.length) {
    fail(`base archive resource/index count mismatch (${dataRecords.length} data records, ${baseRows.length} indexed)`);
  }
  const patchEntries = unpackPatch(patchBytes, 'patch');
  const baseByPath = new Map();
  const baseByOffset = new Map();
  for (let index = 0; index < baseRows.length; index += 1) {
    const row = baseRows[index];
    const key = row.name.toLowerCase();
    if (baseByPath.has(key)) fail(`duplicate base path ${row.name}`);
    if (baseByOffset.has(row.offset)) fail(`duplicate base resource offset ${row.offset}`);
    baseByPath.set(key, index);
    baseByOffset.set(row.offset, index);
  }
  for (const record of dataRecords) {
    if (!baseByOffset.has(record.offset)) fail(`base index does not point to physical record ${record.offset}`);
  }
  if (baseByOffset.size !== dataRecords.length) fail('base index contains unreferenced resource records');

  const updatedRows = baseRows.map(row => ({...row}));
  const patchByPath = new Map(patchEntries);
  for (const key of patchByPath.keys()) {
    if (!baseByPath.has(key)) fail(`patch path is absent from base IPA: ${patchEntries.get(key).row.name}`);
  }
  let writeOffset = 25;
  const chunks = [base.subarray(0, 25)];
  const expected = new Map();

  for (const record of dataRecords) {
    const index = baseByOffset.get(record.offset);
    const oldRow = baseRows[index];
    const key = oldRow.name.toLowerCase();
    const patchEntry = patchEntries.get(key);
    const packed = patchEntry
      ? zlib.deflateSync(patchEntry.data, {level: 9})
      : base.subarray(record.offset, record.offset + record.storedSize);
    updatedRows[index] = {
      ...oldRow,
      flags: patchEntry ? 1 : oldRow.flags,
      offset: writeOffset,
      storedSize: packed.length,
      rawSize: patchEntry ? patchEntry.data.length : oldRow.rawSize,
      modified: patchEntry ? patchEntry.row.modified : oldRow.modified,
    };
    chunks.push(packed);
    if (patchEntry) expected.set(key, patchEntry.data);
    writeOffset += packed.length;
  }

  const indexData = encodeIndex(updatedRows);
  const packedIndex = zlib.deflateSync(indexData, {level: 9});
  chunks.push(packedIndex);
  const output = Buffer.concat(chunks);
  const indexOffset = output.length - packedIndex.length;
  const rebuiltScan = scanZlibRecords(output);
  if (rebuiltScan.records.length !== scan.records.length) {
    fail(`physical record count changed (${scan.records.length} -> ${rebuiltScan.records.length})`);
  }
  const checkRows = parseIndex(zlib.inflateSync(output.subarray(indexOffset)), 'rebuilt index');
  if (checkRows.length !== baseRows.length) fail('rebuilt index row count changed');

  for (const row of checkRows) {
    if (row.offset < 25 || row.offset + row.storedSize > indexOffset) {
      fail(`rebuilt resource range out of bounds: ${row.name}`);
    }
    let data = output.subarray(row.offset, row.offset + row.storedSize);
    if (row.flags & 1) data = zlib.inflateSync(data);
    if (data.length !== row.rawSize) fail(`rebuilt resource size mismatch: ${row.name}`);
    const expectedData = expected.get(row.name.toLowerCase());
    if (expectedData && !data.equals(expectedData)) fail(`rebuilt patch resource mismatch: ${row.name}`);
  }

  fs.writeFileSync(outputPath, output, {flag: 'wx'});
  const sha256 = crypto.createHash('sha256').update(output).digest('hex');
  console.log(`PHYSICAL_RECORDS=${scan.records.length} (preserved)`);
  console.log(`BASE_INDEX_ENTRIES=${baseRows.length}`);
  console.log(`PATCH_RESOURCES=${patchEntries.size}`);
  console.log(`PATCHED_RESOURCE_MATCHES=${expected.size}`);
  console.log(`OUTPUT_SIZE=${output.length}`);
  console.log(`OUTPUT_SHA256=${sha256}`);
  console.log('RVP_EMBED_VALIDATION=OK');
}

main();
