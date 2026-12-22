#pragma once
// Studio patches: folders in <Studio folder>/patches, turned on and off by Studio Patches Manager.
// patches/patches.json lists the ones that are on ("enabled"); without it Studio behaves as released.
//
// A patch can bring its own tool as a script in its folder, without a new Studio. Its patch.json has:
//
//   "studioTool": {
//     "menu":    "ModPack Builder for RPCS3/PS3…",   ··· menu entry (shown while the patch is on)
//     "script":  "modpack_builder.py",               Python script in the patch's folder
//     "title":   "…", "intro": "…",                  window title and text
//     "list":    true, "listHeading": "…", "empty": "…",   checklist from the script (--list)
//     "save":    {"caption": "…", "filter": "… (*.pkg)", "suggest": "Name.pkg"},   Save-as before running
//     "button":  "Build PKG…",
//     "project": true                                works on packs: Studio saves the open pack before running,
//                                                    passes it as --project, and reloads it after a run whose
//                                                    "done" names it in "reload" (true = the open pack)
//   }
//
// Protocol (stdout, one JSON object per line):
//   <script> --list --root <Studio folder> [--project <open pack>]   ->  {"items": [{"id", "label", "checked", "note"}, …]}
//   <script> --run --root <Studio folder> [--project <open pack>] [--output <file>] [--items id,id]
//       ->  {"progress": 0-100, "text": "…"} …, then {"done": true, "message": "…", "folder": "…",
//            "reload": ["<pack>", …] or true} or {"error": "…"}
// Python: the one chosen for tools before, HostVoice's, the py launcher, or python on PATH.
#include <QJsonObject>
#include <QString>
#include <QStringList>
#include <QVector>
#include <functional>

class QAction;
class QMenu;
class QWidget;

namespace studio::patches {

// Whether the patch is on. Reads patches.json again when it changes, so a switch shows at once.
// BUZZ_STUDIO_PATCHES (comma-separated ids) replaces the file, for tests.
bool on(const QString &id);

struct Tool {
    QString patchId, patchName, folder;
    QJsonObject spec; // patch.json "studioTool"
};

// What a "project" tool may do with the pack open in Studio.
struct Host {
    std::function<QString()> projectPath; // the open pack's .buzz.json, or empty
    std::function<bool()> saveProject;    // saves unsaved edits; false if that failed
    std::function<void()> reloadProject;  // reads the open pack again from its file
};

// The tools of the patches in <root>/patches (on or not).
QVector<Tool> findTools(const QString &root);
// Python 3 for tools, or empty. Never asks.
QStringList pythonCommand();

// Adds the tools of the patches that are on to `menu` before `before`, refreshed each time it opens.
void installMenu(QMenu *menu, QAction *before, QWidget *parent, Host host = {});

} // namespace studio::patches
