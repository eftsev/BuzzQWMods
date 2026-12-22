#pragma once
// Recipe mods: a mod folder ships recipe.bmm (see tools/make_mod.py), which rebuilds every file of
// the mod from the user's own game copies. Built files go to <addon>/files/<archive>/<entry>.
// Turning the mod on adds them to the game's archives (originals backed up in <addon>/original/);
// turning it off puts the originals back.
#include <QByteArray>
#include <QJsonArray>
#include <QMap>
#include <QString>
#include <QStringList>
#include <QVector>
#include <functional>

namespace modmgr {

using Progress = std::function<void(int percent, const QString &text)>;
using Log = std::function<void(const QString &line)>;

struct Recipe {
    QString file, title;
    QJsonArray sources, archives, entries;
    qint64 opsStart = 0, opCount = 0, blobStart = 0;
    static Recipe load(const QString &path); // throws std::runtime_error
    QStringList sourceIds() const;            // the dumps it reads ("game" excluded)
};

// Title ID of the prepared game in <runtime>/disc (empty if none).
QString gameTitle(const QString &runtime);

// Rebuilds all files into <addon>/files. picked: source id -> folder or .iso the user chose.
// runtime: the project's game/runtime folder (its untouched files).
void buildRecipe(const Recipe &recipe, const QMap<QString, QString> &picked, const QString &runtime,
                 const QString &addon, const Progress &progress, const Log &log);

// What a mod adds to the game's archives: the built files in <addon>/files.
// archives: [{path, create?}], entries: [{archive, name, size}] (as in a recipe).
struct AddonFiles {
    QString title;
    QJsonArray archives, entries;
};
AddonFiles recipeFiles(const Recipe &recipe);

// Script mods (mod.json "scripts"): wrap some of the game's own Lua scripts. Each wrapped script
// stays in the archive under a new name (<name>_<suffix>.clu, the original bytecode, unchanged);
// in its place goes a Lua source wrapper that includes the original, then the mod's library, then
// calls the library's hook. Everything is made from the game's own files when the mod is turned
// on; nothing from the game ships with the mod. Writes <addon>/files and returns what to add.
// isOn(name): is the mod of that name on? A script already wrapped by a mod that is on is wrapped
// again (the wrappers chain), so several mods can change the same script.
using ModIsOn = std::function<bool(const QString &modName)>;
AddonFiles buildScripts(const QJsonObject &scripts, const QString &modName, const QString &runtime,
                        const QString &addon, const ModIsOn &isOn, const Log &log);
// Wrappers in a script mod's archives left by mods that aren't on (a mod folder replaced or deleted
// while its mod was on: nothing knows how to take them off). One line per entry, for the log.
QStringList scriptLeftovers(const QJsonObject &scripts, const QString &runtime, const ModIsOn &isOn);
// Puts back what those wrappers stand in for (the kept originals) and takes their kept copies and
// libraries out of the archives' directories.
void clearScriptLeftovers(const QJsonObject &scripts, const QString &runtime, const ModIsOn &isOn, const Log &log);

bool isApplied(const QString &addon);
// When the mod was turned on (ms since epoch; 0 if off). Mods come off newest first.
qint64 appliedOrder(const QString &addon);
bool isBuilt(const QString &addon);
// Is the game (BuzzQuizWorldRecomp.exe) running? Files can't be changed while it is.
bool gameRunning();
void applyMod(const Recipe &recipe, const QString &runtime, const QString &addon, const Progress &progress,
              const Log &log);
// Adds built files to the game's archives (originals' ends backed up in <addon>/original).
void applyFiles(const AddonFiles &files, const QString &runtime, const QString &addon, const Progress &progress,
                const Log &log);
void removeMod(const QString &runtime, const QString &addon, const Progress &progress, const Log &log);

// Game-file mods (mod.json "gameFiles"): replace whole files of the game folder (the folder holding
// runtime\), such as a fixed BuzzQuizWorldRecomp.exe. Each file names the game's file it replaces,
// the mod's file that goes in its place, and both SHA-256s: the mod goes on only over the exact
// original it was made from, which is backed up in <addon>/original/game/ and put back when it goes
// off (unless the game's file was replaced meanwhile, by a runtime update: then that stays).
// Only the names in gameFileNames() may be replaced.
struct GameFile {
    QString name;     // the game's file, e.g. BuzzQuizWorldRecomp.exe
    QString from;     // the mod's file, relative to the mod folder
    QString original; // SHA-256 of the game's file this mod replaces
    QString patched;  // SHA-256 of the mod's file
};
QStringList gameFileNames();
void applyGameFiles(const QVector<GameFile> &files, const QString &runtime, const QString &addon,
                    const Progress &progress, const Log &log);

} // namespace modmgr
