import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, mkdirSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { checkDocName, scanDir, formatReport } from './doc-name-check.mjs';

function makeTempDocs(entries) {
  const dir = mkdtempSync(join(tmpdir(), 'doc-name-check-'));
  for (const [name, kind] of entries) {
    if (kind === 'dir') mkdirSync(join(dir, name));
    else writeFileSync(join(dir, name), '');
  }
  return dir;
}

test('accepts the repo convention', () => {
  for (const name of [
    'guide-057-lightpanda-text-extraction-engine.md',
    'a-000-b.md',
  ]) {
    assert.equal(checkDocName(name).ok, true, name);
  }
});

test('rejects malformed names', () => {
  for (const name of [
    'Guide-057-thing.md', // uppercase prefix
    'guide-57-thing.md', // number not zero-padded
    'guide-0570-thing.md', // number too long
    'guide-057-.md', // missing slug
    'guide-057-Thing.md', // uppercase in slug
    'guide-057-thing--x.md', // empty slug segment
    'GUIDE-057-thing.MD', // uppercase extension counts as markdown
  ]) {
    assert.equal(checkDocName(name).ok, false, name);
  }
});

test('non-markdown files pass without a name check', () => {
  const r = checkDocName('README');
  assert.equal(r.ok, true);
  assert.equal(r.reason, 'not-markdown');
});

test('scanDir checks files only: skips dirs, dotfiles', () => {
  const dir = makeTempDocs([
    ['guide-001-alpha.md', 'file'],
    ['claws.md', 'file'],
    ['notes.md', 'dir'],
    ['.hidden.md', 'file'],
    ['README', 'file'],
  ]);
  try {
    const scanned = scanDir(dir);
    assert.deepEqual(scanned.names.sort(), ['README', 'claws.md', 'guide-001-alpha.md']);
    assert.deepEqual(scanned.failures.map((f) => f.name), ['claws.md']);
    assert.match(formatReport(scanned), /^FAIL claws\.md/);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('scanDir honors .name-exceptions', () => {
  const dir = makeTempDocs([
    ['claws.md', 'file'],
    ['guide-001-alpha.md', 'file'],
    ['notes.txt', 'file'],
  ]);
  writeFileSync(join(dir, '.name-exceptions'), '# exempt from convention\nclaws.md\n\n');
  try {
    const scanned = scanDir(dir);
    assert.deepEqual(scanned.failures.map((f) => f.name), []);
    const entry = scanned.results.find((r) => r.name === 'claws.md');
    assert.equal(entry.ok, true);
    assert.equal(entry.reason, 'excepted'); // distinguishable from conforming names
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('stale exception entries are harmless', () => {
  const dir = makeTempDocs([['guide-001-alpha.md', 'file']]);
  writeFileSync(join(dir, '.name-exceptions'), 'gone.md\nREADME.md\n');
  try {
    const scanned = scanDir(dir);
    assert.deepEqual(scanned.failures.map((f) => f.name), []);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('missing .name-exceptions file means no exceptions', () => {
  const dir = makeTempDocs([['claws.md', 'file']]);
  try {
    const scanned = scanDir(dir);
    assert.deepEqual(scanned.failures.map((f) => f.name), ['claws.md']);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('CLI exit codes: 0 pass, 1 failure, 2 usage, 2 bad dir', () => {
  const cli = fileURLToPath(new URL('./doc-name-check-cli.mjs', import.meta.url));
  const good = makeTempDocs([['guide-001-alpha.md', 'file']]);
  const bad = makeTempDocs([['claws.md', 'file']]);
  try {
    assert.equal(spawnSync(process.execPath, [cli, good]).status, 0);
    assert.equal(spawnSync(process.execPath, [cli, bad]).status, 1);
    assert.equal(spawnSync(process.execPath, [cli]).status, 2);
    assert.equal(spawnSync(process.execPath, [cli, join(good, 'missing')]).status, 2);
    assert.equal(spawnSync(process.execPath, [cli, join(good, 'guide-001-alpha.md')]).status, 2);
  } finally {
    rmSync(good, { recursive: true, force: true });
    rmSync(bad, { recursive: true, force: true });
  }
});
