#!/usr/bin/env node
import { statSync } from 'node:fs';
import { formatReport, scanDir } from './doc-name-check.mjs';

const dir = process.argv[2];
if (!dir) {
  console.error('usage: doc-name-check-cli.mjs <dir>');
  process.exit(2);
}
try {
  if (!statSync(dir).isDirectory()) {
    console.error(`doc-name-check: not a directory: ${dir}`);
    process.exit(2);
  }
} catch (err) {
  if (err.code === 'ENOENT' || err.code === 'ENOTDIR') {
    console.error(`doc-name-check: no such directory: ${dir}`);
    process.exit(2);
  }
  throw err;
}
const scanned = scanDir(dir);
console.log(formatReport(scanned));
process.exit(scanned.failures.length === 0 ? 0 : 1);
