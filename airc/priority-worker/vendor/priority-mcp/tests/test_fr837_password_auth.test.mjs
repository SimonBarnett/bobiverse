/**
 * FR #837: tabula password auth alongside Bearer.
 */
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  inferAuthMode,
  isUnderPasswordsRoot,
  loadPasswordFromFile,
  resolveLoginCredentials,
} from '../lib/credentials.mjs';
import { buildLoginConfig, loginSession } from '../lib/session.mjs';
import { redact, fail } from '../lib/json-out.mjs';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

test('inferAuthMode: passwordFile implies password', () => {
  assert.equal(
    inferAuthMode({
      auth: '',
      passwordFile: 'C:\\passwords\\example-tabula.json',
    }),
    'password',
  );
  assert.equal(inferAuthMode({ tokenFile: 'C:\\passwords\\x.json' }), 'bearer');
  assert.equal(inferAuthMode({ auth: 'password', credentialTarget: 'Priority/x' }), 'password');
});

test('password path outside C:\\passwords refused', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'fr837-'));
  const p = path.join(dir, 'secret.json');
  fs.writeFileSync(p, JSON.stringify({ password: 'FAKE_tabula_pwd' }));
  const r = loadPasswordFromFile(p);
  assert.equal(r.ok, false);
  assert.equal(r.reason, 'password_path_refused');
});

test('allowlist row loads password from under passwordsRoot without echo', async () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'pwdroot-'));
  const secret = path.join(root, 'tabula-fixture.json');
  const fake = 'FAKE_tabula_pwd_fr837';
  fs.writeFileSync(secret, JSON.stringify({ password: fake }));
  const instance = {
    id: 'onprem',
    host: 'prioritydev.example.invalid',
    tenant: 'tabula',
    company: 'base',
    user: 'tabuser',
    tabulaini: 'tabula.ini',
    passwordFile: secret,
    wcfUrl: 'https://prioritydev.example.invalid/wcf/service.svc',
  };
  const cred = await resolveLoginCredentials(instance, { passwordsRoot: root });
  assert.equal(cred.ok, true);
  assert.equal(cred.mode, 'password');
  assert.equal(cred.password, fake);
  assert.equal(cred.source, 'passwordFile');
  const cfg = buildLoginConfig(instance, cred, { tabulaini: 'tabula.ini' });
  assert.equal(cfg.username, 'tabuser');
  assert.equal(cfg.tabulaini, 'tabula.ini');
  assert.equal(cfg.password, fake);
  assert.equal(cfg.accessToken, undefined);
  const echoed = JSON.stringify(redact({ cfg }));
  assert.doesNotMatch(echoed, new RegExp(fake.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')));
  assert.match(echoed, /"password":"<redacted>"/);
});

test('Bearer path still resolves when token env set', async () => {
  const prev = process.env.PRIORITY_SAAS_TOKEN;
  process.env.PRIORITY_SAAS_TOKEN = 'FAKE_bearer_fr837';
  try {
    const instance = {
      id: 'saas',
      host: 'p.priority-connect.online',
      tenant: 't',
      company: 'c',
      user: 'u@x.com',
      tokenFile: 'C:\\passwords\\missing.json',
    };
    const cred = await resolveLoginCredentials(instance);
    assert.equal(cred.ok, true);
    assert.equal(cred.mode, 'bearer');
    assert.equal(cred.accessToken, 'FAKE_bearer_fr837');
    const cfg = buildLoginConfig(instance, cred, { tabulaini: 'tabx.ini' });
    assert.equal(cfg.accessToken, 'FAKE_bearer_fr837');
    assert.equal(cfg.password, undefined);
  } finally {
    if (prev === undefined) delete process.env.PRIORITY_SAAS_TOKEN;
    else process.env.PRIORITY_SAAS_TOKEN = prev;
  }
});

test('loginSession password mode uses SDK password without secret in failure JSON', async () => {
  const fake = 'FAKE_fr837_login_secret';
  const sdk = {
    login: async (cfg) => {
      assert.equal(cfg['password'] || cfg.password, fake);
      assert.equal(cfg.tabulaini, 'tabula.ini');
      throw new Error(`Authentication failed for user ${cfg.username}`);
    },
  };
  const instance = {
    user: 'tabuser',
    company: 'base',
    tabulaini: 'tabula.ini',
    wcfUrl: 'https://h.example.invalid/wcf/service.svc',
    url: 'https://h.example.invalid',
  };
  const auth = { mode: 'password', password: fake, username: 'tabuser' };
  const r = await loginSession(instance, auth, { sdk, probe: { ok: true, tabulaini: 'tabula.ini' } });
  assert.equal(r.ok, false);
  assert.equal(r.reason, 'login_failed');
  const blob = JSON.stringify(r);
  assert.doesNotMatch(blob, new RegExp(fake));
});

test('fail() never echoes password field values', () => {
  const prev = process.exitCode;
  let stdout = '';
  const orig = process.stdout.write;
  process.stdout.write = (chunk) => {
    stdout += String(chunk);
    return true;
  };
  try {
    fail('login_failed', { password: 'FAKE_should_not_appear', hint: 'check creds' });
    const parsed = JSON.parse(stdout.trim());
    assert.equal(parsed.password, '<redacted>');
    assert.doesNotMatch(stdout, /FAKE_should_not_appear/);
  } finally {
    process.stdout.write = orig;
    process.exitCode = prev;
  }
});

test('isUnderPasswordsRoot accepts normalized C:\\passwords paths', () => {
  assert.equal(isUnderPasswordsRoot('C:\\passwords\\customer.json'), true);
  assert.equal(isUnderPasswordsRoot('D:\\passwords\\nope.json'), false);
});

test('credentialTarget uses credmanReader inject', async () => {
  const instance = {
    id: 'c',
    host: 'h.example.invalid',
    tenant: 't',
    company: 'co',
    user: 'allowuser',
    credentialTarget: 'Priority/FormPrep/fixture',
    tabulaini: 'tabula.ini',
  };
  const cred = await resolveLoginCredentials(instance, {
    credmanReader: async (target) => ({
      ok: true,
      password: 'FAKE_credman_pwd',
      username: 'creduser',
      target,
    }),
  });
  assert.equal(cred.ok, true);
  assert.equal(cred.username, 'creduser');
  assert.equal(cred.password, 'FAKE_credman_pwd');
});