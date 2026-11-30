import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { stripBom } from './allowlist.mjs';
import { resolveAccessToken } from './token.mjs';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

/** CAST IRON: secret paths only under this root (override in tests via opts.passwordsRoot). */
export const DEFAULT_PASSWORDS_ROOT = 'C:\\passwords';

export function isUnderPasswordsRoot(filePath, root = DEFAULT_PASSWORDS_ROOT) {
  const normalized = path.win32.normalize(String(filePath || '')).toLowerCase();
  const base = path.win32.normalize(String(root)).replace(/[\\/]+$/, '').toLowerCase();
  if (!base) return false;
  return normalized === base || normalized.startsWith(`${base}\\`);
}

export function inferAuthMode(instance) {
  const explicit = String(instance?.auth || '').trim().toLowerCase();
  if (explicit === 'password' || explicit === 'bearer') return explicit;
  if (instance?.passwordFile || instance?.credentialTarget) return 'password';
  return 'bearer';
}

function parsePasswordPayload(text) {
  const trimmed = String(text || '').trim();
  if (!trimmed) return { ok: false, reason: 'password_file_empty' };
  try {
    const doc = JSON.parse(stripBom(trimmed));
    if (doc && typeof doc === 'object' && !Array.isArray(doc)) {
      const pwd = String(doc.password || doc.webPassword || doc.PriorityPassword || '').trim();
      if (pwd) return { ok: true, password: pwd, username: String(doc.username || doc.user || '').trim() || undefined };
    }
  } catch {
    /* plain text */
  }
  const line = trimmed.split(/\r?\n/).find((l) => l.trim().length > 0) || '';
  if (!line || line.length > 4096) return { ok: false, reason: 'password_file_invalid' };
  return { ok: true, password: line.trim() };
}

export function loadPasswordFromFile(filePath, opts = {}) {
  const file = String(filePath || '').trim();
  if (!file) return { ok: false, reason: 'password_file_missing' };
  if (!isUnderPasswordsRoot(file, opts.passwordsRoot)) {
    return { ok: false, reason: 'password_path_refused', path: file };
  }
  if (!fs.existsSync(file)) {
    return { ok: false, reason: 'password_file_missing', path: file };
  }
  let text;
  try {
    text = fs.readFileSync(file, 'utf8');
  } catch {
    return { ok: false, reason: 'password_file_unreadable', path: file };
  }
  const parsed = parsePasswordPayload(text);
  if (!parsed.ok) return { ...parsed, path: file };
  return { ok: true, password: parsed.password, username: parsed.username, path: file };
}

export async function readCredentialTarget(target, opts = {}) {
  const name = String(target || '').trim();
  if (!name) return { ok: false, reason: 'credential_target_missing' };
  if (typeof opts.credmanReader === 'function') {
    return opts.credmanReader(name);
  }
  const envPass = String(process.env.PRIORITY_SDK_PASSWORD || '').trim();
  if (envPass) {
    return { ok: true, password: envPass, username: '', source: 'env:PRIORITY_SDK_PASSWORD' };
  }
  if (process.platform !== 'win32') {
    return { ok: false, reason: 'no_cred', target: name };
  }
  const script =
    opts.credmanScript ||
    path.join(__dirname, '..', 'credman', 'Read-CredmanTarget.ps1');
  if (!fs.existsSync(script)) {
    return { ok: false, reason: 'no_cred', target: name, message: 'CredMan helper script missing' };
  }
  const r = spawnSync(
    'powershell',
    ['-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', script, '-Target', name],
    { encoding: 'utf8', timeout: 15_000 },
  );
  const stdout = String(r.stdout || '').trim();
  if (r.status !== 0 || !stdout) {
    return { ok: false, reason: 'no_cred', target: name };
  }
  try {
    const doc = JSON.parse(stdout);
    const password = String(doc.password || '').trim();
    if (!password) return { ok: false, reason: 'no_cred', target: name };
    const username = String(doc.username || doc.UserName || '').trim();
    return { ok: true, password, username: username || undefined, source: 'credentialTarget', target: name };
  } catch {
    return { ok: false, reason: 'no_cred', target: name };
  }
}

/**
 * Resolve WCF login auth: bearer (OIDC) or password (tabula / on-prem).
 * Never return password in error messages.
 */
export async function resolveLoginCredentials(instance, opts = {}) {
  const resolveBearer = opts.resolveBearer || resolveAccessToken;
  const mode = inferAuthMode(instance);
  if (mode === 'bearer') {
    const tok = await resolveBearer(instance, opts);
    if (!tok.ok) return { ok: false, mode: 'bearer', ...tok };
    const { raw, ...rest } = tok;
    return { ok: true, mode: 'bearer', accessToken: rest.accessToken, source: rest.source, path: rest.path };
  }
  if (mode === 'password') {
    let password = '';
    let source = '';
    let username = String(instance.user || '').trim();
    let secretPath = null;
    if (instance.passwordFile) {
      const pf = loadPasswordFromFile(instance.passwordFile, opts);
      if (!pf.ok) return { ok: false, mode: 'password', ...pf };
      password = pf.password;
      if (pf.username) username = pf.username;
      source = 'passwordFile';
      secretPath = pf.path;
    } else if (instance.credentialTarget) {
      const cm = await readCredentialTarget(instance.credentialTarget, opts);
      if (!cm.ok) return { ok: false, mode: 'password', ...cm };
      password = cm.password;
      if (cm.username) username = cm.username;
      source = cm.source || 'credentialTarget';
    } else {
      return {
        ok: false,
        mode: 'password',
        reason: 'password_source_missing',
        message: 'password auth needs passwordFile under C:\\passwords or credentialTarget',
      };
    }
    if (!password) {
      return { ok: false, mode: 'password', reason: 'password_missing' };
    }
    return {
      ok: true,
      mode: 'password',
      password,
      username,
      source,
      path: secretPath,
    };
  }
  return { ok: false, reason: 'auth_mode_unsupported', auth: mode };
}