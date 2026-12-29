#!/usr/bin/env node
// Check doc filenames against the repo convention: <prefix>-NNN-<slug>.md
// NNN is a zero-padded number, slug is lowercase kebab-case.
// Non-recursive: only the files directly inside the given directory are
// checked. Dotfiles, subdirectories, and symlinks are skipped.
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

export function checkDocName(name) {
  if (!name.toLowerCase().endsWith('.md')) return { ok: true, name, reason: 'not-markdown' };
  const m = /^[a-z0-9]+-\d{3}-[a-z0-9]+(?:-[a-z0-9]+)*\.md$/.exec(name);
  if (!m) return { ok: false, name, reason: 'expected <prefix>-NNN-<slug>.md' };
  return { ok: true, name, reason: null };
}

// Filenames listed in <dir>/.name-exceptions (one per line, # comments) are
// exempt from the convention. The file is optional; missing = no exceptions.
export function loadExceptions(dir) {
  try {
    const text = readFileSync(join(dir, '.name-exceptions'), 'utf8');
    return new Set(text.split('\n').map((l) => l.trim()).filter((l) => l && !l.startsWith('#')));
  } catch {
    return new Set();
  }
}

export function scanDir(dir) {
  const names = readdirSync(dir, { withFileTypes: true })
    .filter((d) => d.isFile() && !d.name.startsWith('.'))
    .map((d) => d.name);
  const exempt = loadExceptions(dir);
  const results = names.map((n) => exempt.has(n) ? { ok: true, name: n, reason: 'excepted' } : checkDocName(n));
  return { names, results, failures: results.filter((r) => !r.ok) };
}

export function formatReport({ failures }) {
  if (failures.length === 0) return 'all doc names ok';
  return failures.map((f) => `FAIL ${f.name}: ${f.reason}`).join('\n');
}
