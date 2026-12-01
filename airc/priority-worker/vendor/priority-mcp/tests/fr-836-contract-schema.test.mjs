/**
 * FR #836: publish reply envelope schema + golden fixtures (offline, no secrets).
 */
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { readAllowlist, selectInstance } from '../lib/allowlist.mjs';
import { exitCodeForFail } from '../lib/json-out.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..');
const REPO = path.resolve(ROOT, '..', '..', '..');
const SCHEMA = path.join(REPO, 'schemas', 'wcf-cli-reply.schema.json');

function loadJson(p) {
  return JSON.parse(fs.readFileSync(p, 'utf8'));
}

function assertMatchesSchema(doc, schema) {
  assert.equal(typeof doc, 'object');
  assert.notEqual(doc, null);
  for (const req of schema.required || []) {
    assert.ok(req in doc, `missing required ${req}`);
  }
  if ('ok' in doc) assert.equal(typeof doc.ok, 'boolean');
  if ('reason' in doc && doc.reason != null) assert.equal(typeof doc.reason, 'string');
  if (Array.isArray(doc.errors)) {
    for (const row of doc.errors) {
      assert.equal(typeof row.source, 'string');
      assert.equal(typeof row.severity, 'string');
      assert.equal(typeof row.text, 'string');
    }
  }
}

test('FR-836: schema file exists', () => {
  assert.ok(fs.existsSync(SCHEMA));
  const schema = loadJson(SCHEMA);
  assert.equal(schema.required?.[0], 'ok');
});

test('FR-836: golden prepare fixtures validate envelope', () => {
  const schema = loadJson(SCHEMA);
  for (const name of ['reply-prepare-success.json', 'reply-prepare-fail.json']) {
    const doc = loadJson(path.join(ROOT, 'fixtures', name));
    assertMatchesSchema(doc, schema);
    const text = JSON.stringify(doc);
    assert.doesNotMatch(text, /eyJ[A-Za-z0-9_-]+\./);
    assert.doesNotMatch(text, /"password"\s*:/i);
  }
});

test('FR-836: prepare_gate_failed + unavailable => exit 4', () => {
  const fail = loadJson(path.join(ROOT, 'fixtures', 'reply-prepare-fail.json'));
  assert.equal(
    exitCodeForFail(fail.reason, { walkOk: fail.walkOk, gate: fail.gate }),
    4,
  );
});

test('FR-836: allowlist refuses embedded password before login', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'fr836-'));
  const p = path.join(dir, 'bad.json');
  fs.writeFileSync(
    p,
    JSON.stringify({
      instances: [
        {
          id: 'x',
          host: 'h.example.invalid',
          tenant: 't',
          company: 'c',
          user: 'u',
          password: 'FAKE_EXAMPLE',
        },
      ],
    }),
  );
  const r = readAllowlist(p);
  assert.equal(r.ok, false);
  assert.equal(r.reason, 'instances_secret_key_forbidden');
});

test('FR-836: tokenFile must live under PRIORITY_PASSWORDS_ROOT', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'fr836-tf-'));
  const p = path.join(dir, 'ok.json');
  fs.writeFileSync(
    p,
    JSON.stringify({
      instances: [
        {
          id: 'a',
          host: 'p.priority-connect.online',
          tenant: 'ten',
          company: 'co',
          user: 'u@x.com',
          tokenFile: 'D:\\temp\\tokens.json',
        },
      ],
    }),
  );
  const allow = readAllowlist(p);
  const r = selectInstance(allow, 'a');
  assert.equal(r.ok, false);
  assert.equal(r.reason, 'token_file_outside_passwords');
});