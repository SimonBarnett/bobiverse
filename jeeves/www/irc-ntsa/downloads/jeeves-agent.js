/* Jeeves Agent card. Download appears when a non-draft jeeves-mcp
 * release includes JeevesAgent.exe. Otherwise the card says
 * "not yet released" and has no download link.
 */
(function (root) {
  var API = 'https://api.github.com/repos/SimonBarnett/jeeves-mcp/releases?per_page=100';
  var NOTES = 'https://github.com/SimonBarnett/jeeves-mcp/releases';
  var ASSET = 'JeevesAgent.exe';
  var EMPTY = 'not yet released';

  function assetNamed(rel, name) {
    var assets = (rel && rel.assets) || [];
    var i;
    for (i = 0; i < assets.length; i++) {
      if (assets[i] && String(assets[i].name) === name) return assets[i];
    }
    return null;
  }

  function pick(releases) {
    var list = releases || [];
    var pass, i, rel;
    for (pass = 0; pass < 2; pass++) {
      for (i = 0; i < list.length; i++) {
        rel = list[i];
        if (!rel || rel.draft) continue;
        if (pass === 0 && rel.prerelease) continue;
        if (assetNamed(rel, ASSET)) return rel;
      }
    }
    return null;
  }

  function clearAssets(el) {
    if (!el) return;
    while (el.firstChild) el.removeChild(el.firstChild);
  }

  function addLink(el, href, label, className) {
    var a = document.createElement('a');
    a.className = className;
    a.href = href;
    a.textContent = label;
    if (label === 'Download Jeeves Agent') a.setAttribute('data-role', 'msi');
    if (label === 'sha256') a.setAttribute('data-role', 'sha256');
    el.appendChild(a);
  }

  function downloadHref(rel, name) {
    var asset = assetNamed(rel, name);
    if (asset && asset.browser_download_url) return String(asset.browser_download_url);
    var tag = encodeURIComponent(String(rel.tag_name || ''));
    return 'https://github.com/SimonBarnett/jeeves-mcp/releases/download/' + tag + '/' + name;
  }

  function showEmpty(card) {
    var versionEl = card.querySelector('[data-role="version"]');
    if (versionEl) versionEl.textContent = EMPTY;
    clearAssets(card.querySelector('[data-role="assets"]'));
    var notes = card.querySelector('[data-role="release-notes"]');
    if (notes && notes.parentNode) notes.parentNode.removeChild(notes);
  }

  function showRelease(card, rel) {
    var versionEl = card.querySelector('[data-role="version"]');
    var tag = String(rel.tag_name || '');
    var published = String(rel.published_at || '');
    var day = published.length >= 10 ? published.slice(0, 10) : '';
    var line = tag;
    if (day) line = tag + ' - ' + day;
    if (versionEl) versionEl.textContent = line;
    var assetsEl = card.querySelector('[data-role="assets"]');
    clearAssets(assetsEl);
    if (assetsEl) {
      addLink(assetsEl, downloadHref(rel, ASSET), 'Download Jeeves Agent', 'btn btn-gold');
      if (assetNamed(rel, ASSET + '.sha256')) {
        addLink(assetsEl, downloadHref(rel, ASSET + '.sha256'), 'sha256', 'btn btn-ghost');
      }
    }
    var notes = card.querySelector('[data-role="release-notes"]');
    if (!notes) {
      notes = document.createElement('a');
      notes.className = 'btn btn-ghost';
      notes.setAttribute('data-role', 'release-notes');
      notes.textContent = 'Release notes';
      if (assetsEl) assetsEl.appendChild(notes);
      else card.appendChild(notes);
    }
    notes.href = (rel.html_url && String(rel.html_url)) || NOTES;
  }

  function refresh(card, fetchImpl) {
    var fn = fetchImpl || fetch;
    return fn(API, { headers: { Accept: 'application/vnd.github+json' } })
      .then(function (r) { return r.ok ? r.json() : Promise.reject(r.status); })
      .then(function (payload) {
        var rel = pick(payload);
        if (!rel) { showEmpty(card); return; }
        showRelease(card, rel);
      })
      .catch(function () { showEmpty(card); });
  }

  function boot() {
    var card = document.querySelector('[data-product="jeeves-agent"]');
    if (!card) return;
    refresh(card);
  }

  var api = { refresh: refresh, pick: pick, EMPTY: EMPTY, ASSET: ASSET };
  root.BobiverseJeevesAgentDownloads = api;
  if (typeof document !== 'undefined') {
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', boot);
    } else {
      boot();
    }
  }
})(typeof globalThis !== 'undefined' ? globalThis : this);
