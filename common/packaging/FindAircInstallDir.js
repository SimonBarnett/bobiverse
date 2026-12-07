// FindAircInstallDir.js - MSI immediate custom action (JScript, FR #10030 / AIRC-HIDE-06).
// Fresh install: INSTALLDIR = directory containing the MSI (parent of OriginalDatabase).
// Upgrade: MajorUpgrade sets WIX_UPGRADE_DETECTED before CostFinalize; pack schedules this CA only when
// NOT Installed AND NOT WIX_UPGRADE_DETECTED (FR #14040 — NOT Installed alone is true for the new ProductCode).
// Keep this file free of hard-coded fleet paths. Pack-BobiverseRelease.ps1 embeds airc MSIs only.
function bobParentDirWithSlash(p) {
    var s = String(p || '').replace(/[\/]+$/, '');
    if (!s) { return ''; }
    var fso = new ActiveXObject('Scripting.FileSystemObject');
    var folder = fso.GetParentFolderName(s);
    if (!folder) { return ''; }
    return folder.replace(/[\/]+$/, '') + '\\';
}
function bobAircInstallDirFromDatabase(db) {
    return bobParentDirWithSlash(db);
}
// MSI entry (CustomAction JScriptCall="FindAircInstallDir"); tests call bobAircInstallDirFromDatabase directly.
function FindAircInstallDir() {
    var db = Session.Property('OriginalDatabase');
    if (!db) { db = Session.Property('DATABASE'); }
    var dir = bobAircInstallDirFromDatabase(db);
    if (!dir) { return 1; }
    Session.Property('INSTALLDIR') = dir;
    return 1;
}