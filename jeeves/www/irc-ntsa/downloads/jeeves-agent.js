/* FR #14063: Jeeves Agent card from SimonBarnett/jeeves-mcp releases. */
(function (root) {
  var OWNER_REPO = 'SimonBarnett/jeeves-mcp';
  var API = 'https://api.github.com/repos/' + OWNER_REPO + '/releases?per_page=100';
  var DOWNLOAD_PREFIX = 'https://github.com/' + OWNER_REPO + '/releases/download/';
  var NOTES_FALLBACK = 'https://github.com/' + OWNER_REPO + '/releases';
  var INSTALLER_RE = /^JeevesAgent\.exe$/i;
  var SHA_RE = /^JeevesAgent\.exe\.sha256$/i;
  var EMPTY = 'not yet released';

  function assetNames(rel) {
    var out = [];
    var assets = (rel && rel.assets) || [];
    for (var i = 0; i < assets.length; i++) {
      var name = assets[i] && assets[i].name ? String(assets[i].name) : '';
      if (name) out.push(name);
    }
    return out;
  }

  function hasInstaller(rel) {
    var names = assetNames(rel);
    for (var i = 0; i < names.length; i++) {
      if (INSTALLER_RE.test(names[i])) return true;
    }
    return false;
  }

  function pickLatest(releases) {
    var list = releases || [];
    var i, rel;
    for (i = 0; i < list.length; i++) {
      rel = list[i];
      if (!rel || rel.draft || rel.prerelease) continue;
      if (hasInstaller(rel)) return rel;
    }
    for (i = 0; i < list.length; i++) {
      rel = list[i];
      if (!rel || rel.draft) continue;
      if (hasInstaller(rel)) return rel;
    }
    return null;
  }

  function assetHref(tag, name) {
    return DOWNLOAD_PREFIX + encodeURIComponent(tag) + '/' + encodeURIComponent(name);
  }

  function notesHref(tag) {
    var t = String(tag || '');
    if (!t) return NOTES_FALLBACK;
    return 'https://github.com/' + OWNER_REPO + '/releases/tag/' + encodeURIComponent(t);
  }

  function actionsEl(card) {
    return card.querySelector('[data-role="card-actions"]') ||
      card.querySelector('.card-actions');
  }

  function clearActionLinks(actions) {
    if (!actions) return;
    var kids = actions.children || [];
    var i;
    for (i = kids.length - 1; i >= 0; i--) {
      var node = kids[i];
      var role = node.getAttribute && node.getAttribute('data-role');
      if (role === 'installer' || role === 'msi' || role === 'sha256' || role === 'download') {
        actions.removeChild(node);
      }
    }
  }

  function addLink(actions, href, label, className, role) {
    var a = document.createElement('a');
    a.className = className;
    a.href = href;
    a.textContent = label;
    a.setAttribute('data-role', role);
    actions.insertBefore(a, actions.firstChild);
  }

  function setNotes(card, tag) {
    var notes = card.querySelector('[data-role="release-notes"]');
    if (!notes) return;
    notes.href = notesHref(tag);
  }

  function showEmpty(card) {
    var versionEl = card.querySelector('[data-role="version"]');
    if (versionEl) versionEl.textContent = EMPTY;
    clearActionLinks(actionsEl(card));
    setNotes(card, '');
  }

  function showRelease(card, rel) {
    var versionEl = card.querySelector('[data-role="version"]');
    var tag = String(rel.tag_name || '');
    var title = String(rel.name || tag || 'Jeeves Agent');
    if (versionEl) versionEl.textContent = title;
    setNotes(card, tag);
    var actions = actionsEl(card);
    if (!actions) return;
    clearActionLinks(actions);
    var assets = rel.assets || [];
    var i, name;
    for (i = 0; i < assets.length; i++) {
      name = assets[i] && assets[i].name ? String(assets[i].name) : '';
      if (!name) continue;
      if (INSTALLER_RE.test(name)) {
        addLink(actions, assetHref(tag, name), 'Download Jeeves Agent', 'btn btn-gold', 'installer');
      } else if (SHA_RE.test(name)) {
        addLink(actions, assetHref(tag, name), 'sha256', 'btn btn-ghost', 'sha256');
      }
    }
  }

  function refresh(card, fetchImpl) {
    var fn = fetchImpl || fetch;
    return fn(API, { headers: { Accept: 'application/vnd.github+json' } })
      .then(function (r) { return r.ok ? r.json() : Promise.reject(r.status); })
      .then(function (payload) {
        var list = Array.isArray(payload) ? payload : [];
        var picked = pickLatest(list);
        if (!picked) {
          showEmpty(card);
          return;
        }
        showRelease(card, picked);
      })
      .catch(function () { showEmpty(card); });
  }

  root.BobiverseJeevesAgentDownloads = {
    pickLatest: pickLatest,
    hasInstaller: hasInstaller,
    refresh: refresh,
    EMPTY: EMPTY,
    API: API
  };

  if (typeof document !== 'undefined' && document.querySelector) {
    var card = document.querySelector('[data-product="jeeves-agent"]');
    if (card && typeof fetch === 'function') {
      refresh(card, fetch);
    }
  }
})(typeof globalThis !== 'undefined' ? globalThis : this);