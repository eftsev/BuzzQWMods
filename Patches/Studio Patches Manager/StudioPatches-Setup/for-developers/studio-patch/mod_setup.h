#pragma once
// Mods that are built on the player's PC from the player's own games ("Configure…" in Studio's Mods window).
//
// The mod's manifest.json has, next to the normal keys (Studio without this patch ignores it):
//
//   "configure": {
//     "format": 1,
//     "folder": "builder",          folder in the .buzzmod with the scripts below
//     "setup":  "setup.cmd",        setup.cmd <folder>: gets a private Python once, into <folder>
//     "script": "tool.py",          run with that Python
//     "intro":  "…",                text at the top of the window
//     "sources": [{"id": "qtv_eu", "label": "Buzz! Quiz TV", "region": "Europe", "titleIds": ["BCES00303"]}, …]
//   }
//
// Script:  tool.py build --runtime DIR --data DIR --tools DIR --source id=PATH … [--keep-off]
//          tool.py on|off --runtime DIR --data DIR
// Both print JSON lines: {"progress": 0-100, "text": "…"} …, then {"done": true, "message": "…"} or {"error": "…"}.
// Data (built files, chosen paths, how to put the game back): <runtime>/mod-setup/<mod id>/.
// state.json there has "status": "on" while the built files are in the game.
#include <QJsonObject>
#include <QString>

class QWidget;

namespace studio::modsetup {
bool configurable(const QJsonObject &mod);
// For the mod's line in the list: what is missing, or empty.
QString note(const QString &runtime, const QJsonObject &mod);
// The Configure window.
void configure(const QString &runtime, const QJsonObject &mod, QWidget *parent);
// Puts the built files in the game or takes them out, if needed. Throws std::runtime_error.
void setInGame(const QString &runtime, const QJsonObject &mod, bool on, QWidget *parent);
// Before a mod is uninstalled: puts the game back and deletes what was built. Throws std::runtime_error.
void remove(const QString &runtime, const QJsonObject &mod, QWidget *parent);
// Mods switched or removed outside this window (in the game's menu): makes the game's files follow.
void sync(const QString &runtime, QWidget *parent);
} // namespace studio::modsetup
