// Run from the repository root with the OpenSpec version pinned in CI.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { cpSync, lstatSync, mkdtempSync, readdirSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';

function openspec(cwd, ...args) {
  try {
    return execFileSync('openspec', args, {
      cwd, encoding: 'utf8', timeout: 60_000,
      env: { ...process.env, OPENSPEC_TELEMETRY: '0' },
      stdio: ['ignore', 'pipe', 'pipe'],
    });
  } catch (error) {
    // JSON archive diagnostics go to stdout, including the missing requirement name.
    throw new Error(error.stdout || error.message, { cause: error });
  }
}

function copyInput(root, source) {
  cpSync(source, join(root, source), {
    recursive: true,
    filter(path) {
      assert(!lstatSync(path).isSymbolicLink(), `Archive input must not link outside the copy: ${path}`);
      return true;
    },
  });
}

test('Current specs and change deltas validate', () => {
  // OpenSpec 2.4 treats long published requirements as style warnings.
  openspec('.', 'validate', '--all');
  openspec('.', 'validate', '--changes', '--strict');
});

const changes = 'openspec/changes';
for (const entry of readdirSync(changes, { withFileTypes: true })) {
  const name = entry.name;
  assert(!entry.isSymbolicLink(), `Unexpected change symlink: ${name}`);
  if (!entry.isDirectory() || name === 'archive') continue;

  test(`Archive ${name}`, () => {
    // Each change must work against the same baseline, regardless of archive order.
    const root = mkdtempSync(join(tmpdir(), 'openspec-archive-'));
    try {
      for (const input of ['specs', 'config.yaml']) {
        copyInput(root, join('openspec', input));
      }
      copyInput(root, join(changes, name));
      const { archive } = JSON.parse(openspec(root, 'archive', '--yes', '--json', '--', name));
      assert(archive, `OpenSpec returned no archive result for ${name}`);
      assert.equal(archive.change, name);
      // OpenSpec treats a stale REMOVED target or discarded Purpose as a successful archive.
      assert.deepEqual(archive.warnings ?? [], []);
      openspec(root, 'validate', '--specs');
    } finally {
      rmSync(root, { recursive: true, force: true });
    }
  });
}
