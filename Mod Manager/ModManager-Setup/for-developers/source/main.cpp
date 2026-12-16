// Buzz Mod Manager: turns add-on mods for Buzz! Quiz World Recomp on and off, and
// builds them from the user's own game dumps. See docs/DESIGN.md and docs/INTEGRATION.md.
#include "recipe.h"
#include "sources.h"
#include <QAbstractButton>
#include <QApplication>
#include <QCheckBox>
#include <QCloseEvent>
#include <QDateTime>
#include <QDesktopServices>
#include <QDialog>
#include <QDir>
#include <QDirIterator>
#include <QFile>
#include <QFileDialog>
#include <QFileInfo>
#include <QFrame>
#include <QGridLayout>
#include <QHBoxLayout>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLabel>
#include <QLineEdit>
#include <QMessageBox>
#include <QPainter>
#include <QPointer>
#include <QProcess>
#include <QProgressBar>
#include <QPushButton>
#include <QSaveFile>
#include <QScreen>
#include <QScrollArea>
#include <QStyle>
#include <QThread>
#include <QTimer>
#include <QUrl>
#include <QVBoxLayout>
#include <algorithm>
#include <functional>

#ifndef MODMGR_VERSION
#define MODMGR_VERSION "0.1.0"
#endif

using namespace modmgr;

namespace {

const char *kStyle = R"(
QWidget { color: #f5f3ff; font-size: 13px; }
QMainWindow, QDialog, QWidget#root, QScrollArea, QWidget#scrollBody { background: #151527; }
QScrollArea { border: 0; }
QFrame#hero { background: #302451; border: 0; border-bottom: 1px solid #59467b; }
QFrame#card { background: #222239; border: 1px solid #40405c; border-radius: 10px; }
QFrame#advanced { background: #1b1b31; border: 1px solid #40405c; border-radius: 10px; }
QLabel#brand { color: #ffcf63; font-size: 11px; font-weight: bold; letter-spacing: 0.6px; }
QLabel#title { font-size: 22px; font-weight: bold; }
QLabel#modName { font-size: 15px; font-weight: 600; }
QLabel#muted { color: #c4bfd9; }
QLabel#small { color: #c4bfd9; font-size: 11px; }
QLabel#section { color: #c4bfd9; font-size: 10px; letter-spacing: 1px; }
QLabel#ok { color: #8ddeb2; font-size: 11px; }
QLabel#bad { color: #ff9b9b; font-size: 11px; }
QLabel#pending { color: #8f89a8; font-size: 11px; }
QLabel#statusOn { background: #1e3a33; color: #8ddeb2; border-radius: 5px; padding: 3px 8px; font-size: 11px; font-weight: 600; }
QLabel#statusOff { background: #2c2b42; color: #c4bfd9; border-radius: 5px; padding: 3px 8px; font-size: 11px; font-weight: 600; }
QLabel#statusTodo { background: #3a2f22; color: #ffcf63; border-radius: 5px; padding: 3px 8px; font-size: 11px; font-weight: 600; }
QLabel#warning { background: #3a2f22; color: #ffcf63; border-radius: 8px; padding: 10px; }
QLineEdit { background: #1b1b31; border: 1px solid #46445e; border-radius: 6px; padding: 6px 8px; selection-background-color: #6d55a8; }
QLineEdit:focus { border-color: #c4a5ff; }
QPushButton { background: #2c2b42; border: 1px solid #46445e; border-radius: 7px; padding: 6px 14px; }
QPushButton:hover { background: #38365a; }
QPushButton:disabled { color: #77738f; background: #1f1e33; }
QPushButton#primary { background: #ffcf63; color: #271b23; border: 2px solid #ffcf63; font-weight: bold; padding: 6px 20px; }
QPushButton#primary:hover { background: #ffe298; }
QPushButton#primary:disabled { background: #2c2b42; color: #a09ab3; border-color: #46445e; }
QPushButton#link { background: transparent; border: 0; color: #c4a5ff; padding: 4px 2px; text-align: left; }
QPushButton#link:hover { color: #e1d2ff; }
QProgressBar { background: #1b1b31; border: 1px solid #46445e; border-radius: 6px; height: 14px; text-align: center; font-size: 11px; }
QProgressBar::chunk { background: #c4a5ff; border-radius: 5px; }
QMessageBox { background: #151527; }
)";

// ------------------------------------------------------------------ helpers
QJsonObject readJson(const QString &path) {
    QFile file(path);
    if (!file.open(QIODevice::ReadOnly))
        return {};
    return QJsonDocument::fromJson(file.readAll()).object();
}

bool writeJson(const QString &path, const QJsonObject &object, QString *error = nullptr) {
    QDir().mkpath(QFileInfo(path).absolutePath());
    QSaveFile file(path);
    if (!file.open(QIODevice::WriteOnly)) {
        if (error)
            *error = file.errorString();
        return false;
    }
    file.write(QJsonDocument(object).toJson(QJsonDocument::Indented));
    if (!file.commit()) {
        if (error)
            *error = file.errorString();
        return false;
    }
    return true;
}

QStringList toStrings(const QJsonValue &value) {
    QStringList out;
    for (const auto &item : value.toArray())
        out << item.toString();
    return out;
}

SourceSpec parseSpec(const QJsonObject &o) {
    SourceSpec spec;
    spec.id = o.value("id").toString();
    spec.label = o.value("label").toString();
    spec.region = o.value("region").toString();
    spec.titleIds = toStrings(o.value("titleIds"));
    spec.optional = o.value("optional").toBool();
    const auto files = o.value("files").toObject();
    for (auto it = files.begin(); it != files.end(); ++it)
        spec.files.insert(it.key(), toStrings(it.value()));
    return spec;
}

// ------------------------------------------------------------------ project + mods
struct Project {
    QString root;
    QString game() const { return QDir(root).filePath("game"); }
    QString runtime() const { return QDir(game()).filePath("runtime"); }
    QString addons() const { return QDir(root).filePath("addons"); }
    QString enabledFile() const { return QDir(addons()).filePath("addons.json"); }
    QString defaultBase() const {
        const QString disc = QDir(game()).filePath("runtime/disc");
        return QFileInfo(QDir(disc).filePath("PS3_GAME/PARAM.SFO")).isFile() ? QDir::toNativeSeparators(disc) : QString();
    }
    bool prepared() const { return QFileInfo(QDir(game()).filePath("runtime/disc/PS3_GAME/PARAM.SFO")).isFile(); }

    QStringList enabled() const { return toStrings(readJson(enabledFile()).value("enabled")); }
    bool setEnabled(const QString &id, bool on, QString *error) const {
        auto object = readJson(enabledFile());
        QStringList list = toStrings(object.value("enabled"));
        list.removeAll(id);
        if (on)
            list << id;
        object["format"] = 1;
        object["enabled"] = QJsonArray::fromStringList(list);
        object["note"] = "Written by Buzz Mod Manager. The game loads the add-ons listed in 'enabled', "
                         "in this order; see each addons/<id>/addon_manifest.json.";
        return writeJson(enabledFile(), object, error);
    }
};

struct Mod {
    QString id, name, version, description, folder;
    QVector<SourceSpec> sources;
    SourceSpec base;
    QJsonArray buildSteps, pkgSteps;
    QString recipe; // recipe.bmm of a recipe mod (empty for a step-built mod)
    QJsonObject scripts; // a script mod's "scripts" (recipe.h, buildScripts)
    QVector<GameFile> gameFiles; // a game-file mod's "gameFiles" (recipe.h, applyGameFiles)
    // Changes the game's archives when on (recipe or script mod). Mods that do come off newest first.
    bool changesArchives() const { return !recipe.isEmpty() || !scripts.isEmpty(); }
    // Changes the game's files when on (recipe, script or game-file mod). The others only switch
    // features in Question Studio, which reads addons/addons.json.
    bool changesGame() const { return changesArchives() || !gameFiles.isEmpty(); }
    // Needs the user's game copies chosen in Configure and a Save & Build.
    bool needsSetup() const { return !sources.isEmpty() || !buildSteps.isEmpty(); }

    QString configFile() const { return QDir(folder).filePath("config.json"); }
    QJsonObject config() const { return readJson(configFile()); }
    QString addonFolder(const Project &) const { return folder; }
    QString manifestFile(const Project &project) const {
        return QDir(addonFolder(project)).filePath("addon_manifest.json");
    }
    QJsonObject manifest(const Project &project) const { return readJson(manifestFile(project)); }
};

QVector<Mod> loadMods(const Project &project) {
    QVector<Mod> mods;
    const auto folders = QDir(project.addons()).entryInfoList(QDir::Dirs | QDir::NoDotAndDotDot, QDir::Name);
    for (const auto &folder : folders) {
        const auto o = readJson(QDir(folder.absoluteFilePath()).filePath("mod.json"));
        if (o.isEmpty())
            continue;
        Mod mod;
        mod.folder = folder.absoluteFilePath();
        mod.id = o.value("id").toString(folder.fileName());
        mod.name = o.value("name").toString(mod.id);
        mod.version = o.value("version").toString();
        mod.description = o.value("description").toString();
        for (const auto &source : o.value("sources").toArray())
            mod.sources << parseSpec(source.toObject());
        mod.base = parseSpec(o.value("base").toObject());
        if (mod.base.label.isEmpty())
            mod.base.label = "Buzz! Quiz World";
        mod.buildSteps = o.value("build").toArray();
        mod.pkgSteps = o.value("pkg").toArray();
        if (const QString r = o.value("recipe").toString(); !r.isEmpty())
            mod.recipe = QDir(mod.folder).filePath(r);
        mod.scripts = o.value("scripts").toObject();
        for (const auto &value : o.value("gameFiles").toArray()) {
            const auto f = value.toObject();
            mod.gameFiles << GameFile{f.value("name").toString(), f.value("from").toString(f.value("name").toString()),
                                      f.value("original").toString(), f.value("sha256").toString()};
        }
        mods << mod;
    }
    return mods;
}

enum class ModState { SetupRequired, RebuildNeeded, Ready };

ModState modState(const Mod &mod, const Project &project) {
    if (mod.recipe.isEmpty() && !mod.needsSetup()) // script and Studio mods: made when turned on
        return ModState::Ready;
    const auto manifest = mod.manifest(project);
    if (manifest.value("status").toString() != "built")
        return ModState::SetupRequired;
    if (!mod.recipe.isEmpty()) // a recipe build is checked file by file; the paths only matter while building
        return ModState::Ready;
    const auto built = manifest.value("sources").toObject();
    const auto paths = mod.config().value("sources").toObject();
    for (const auto &spec : mod.sources) {
        const QString now = QDir::cleanPath(paths.value(spec.id).toString());
        const QString then = QDir::cleanPath(built.value(spec.id).toObject().value("picked").toString());
        if (now.compare(then, Qt::CaseInsensitive) != 0)
            return ModState::RebuildNeeded;
    }
    return ModState::Ready;
}

// ------------------------------------------------------------------ on / off
// Turns a mod on: a recipe mod adds its built files; a script mod wraps the game's scripts now.
void turnOffMod(const Project &project, const Mod &mod, const Progress &progress, const Log &log);
void turnOnMod(const Project &project, const Mod &mod, const Progress &progress, const Log &log);

// Is the mod of this name on (its changes in the game's files)? Script wrappers name their mod.
ModIsOn modIsOn(const Project &project) {
    const auto mods = loadMods(project);
    return [mods](const QString &name) {
        for (const auto &m : mods)
            if (m.name == name && m.changesGame() && isApplied(m.folder))
                return true;
        return false;
    };
}

// A script mod's archives can hold wrappers of a mod that isn't on: its folder was replaced or
// deleted while it was on (a new version copied over it), so its record of what to take off is
// gone. Every mod that is on comes off (newest first: that cuts the archives back and usually
// removes the leftovers with it), what is still left is put back from the kept originals, and the
// mods go back on (oldest first).
void clearLeftovers(const Project &project, const Mod &mod, const Progress &progress, const Log &log) {
    const auto isOn = modIsOn(project);
    const auto found = scriptLeftovers(mod.scripts, project.runtime(), isOn);
    if (found.isEmpty())
        return;
    log(QStringLiteral("Changes of a mod that isn't on are still in the game's scripts (was its folder replaced "
                       "while it was on?): %1. Clearing them.").arg(found.join(", ")));
    QVector<Mod> on;
    for (const auto &other : loadMods(project))
        if (other.changesArchives() && isApplied(other.folder))
            on << other;
    std::sort(on.begin(), on.end(),
              [](const Mod &a, const Mod &b) { return appliedOrder(a.folder) > appliedOrder(b.folder); });
    for (const auto &other : on) {
        log(QStringLiteral("Taking %1 off for a moment.").arg(other.name));
        removeMod(project.runtime(), other.folder, progress, log);
    }
    if (!scriptLeftovers(mod.scripts, project.runtime(), isOn).isEmpty())
        clearScriptLeftovers(mod.scripts, project.runtime(), isOn, log);
    for (auto it = on.crbegin(); it != on.crend(); ++it) {
        log(QStringLiteral("Putting %1 back on.").arg(it->name));
        turnOnMod(project, *it, progress, log);
    }
}

void turnOnMod(const Project &project, const Mod &mod, const Progress &progress, const Log &log) {
    if (mod.changesGame() && isApplied(mod.folder)) // on again: cleanly, as the newest
        turnOffMod(project, mod, progress, log);
    if (!mod.recipe.isEmpty()) {
        applyMod(Recipe::load(mod.recipe), project.runtime(), mod.folder, progress, log);
    } else if (!mod.scripts.isEmpty()) {
        clearLeftovers(project, mod, progress, log);
        applyFiles(buildScripts(mod.scripts, mod.name, project.runtime(), mod.folder, modIsOn(project), log),
                   project.runtime(), mod.folder, progress, log);
    } else if (!mod.gameFiles.isEmpty()) {
        applyGameFiles(mod.gameFiles, project.runtime(), mod.folder, progress, log);
    }
}

// Turns a mod off. Each mod that is on saved the ends of the archives it changed as they were when
// it went on, so mods come off newest first: the mods turned on after this one come off first and
// go back on afterwards.
void turnOffMod(const Project &project, const Mod &mod, const Progress &progress, const Log &log) {
    if (!isApplied(mod.folder))
        return;
    if (!mod.changesArchives()) { // whole game files: no other mod's changes depend on them
        removeMod(project.runtime(), mod.folder, progress, log);
        return;
    }
    const qint64 order = appliedOrder(mod.folder);
    QVector<Mod> later;
    for (const auto &other : loadMods(project))
        if (other.folder != mod.folder && other.changesArchives() && isApplied(other.folder) &&
            appliedOrder(other.folder) > order)
            later << other;
    std::sort(later.begin(), later.end(),
              [](const Mod &a, const Mod &b) { return appliedOrder(a.folder) > appliedOrder(b.folder); });
    for (const auto &other : later) {
        log(QStringLiteral("Taking %1 off for a moment (it went on later).").arg(other.name));
        removeMod(project.runtime(), other.folder, progress, log);
    }
    removeMod(project.runtime(), mod.folder, progress, log);
    for (auto it = later.crbegin(); it != later.crend(); ++it) {
        log(QStringLiteral("Putting %1 back on.").arg(it->name));
        turnOnMod(project, *it, progress, log);
    }
}

// ------------------------------------------------------------------ build worker
// Runs off the UI thread: checks the dumps, runs the mod's converter steps, writes the
// add-on folder. Converter steps come from mod.json ("build"/"pkg" arrays):
//   {"label": "...", "program": "...", "args": [...], "weight": 10}
// with placeholders {project} {game} {mod} {addon} {base} {output} {source:<id>}.
class Builder : public QObject {
    Q_OBJECT
  public:
    enum class Job { Build, Pkg, Apply, Remove };
    Builder(Project project, Mod mod, QMap<QString, QString> picked, QString base, QString output, Job job)
        : project_(std::move(project)), mod_(std::move(mod)), picked_(std::move(picked)), base_(std::move(base)),
          output_(std::move(output)), job_(job) {}

  signals:
    void progress(int percent, const QString &text);
    void sourceChecked(const QString &id, bool ok, const QString &message);
    void finished(bool ok, const QString &message);

  public slots:
    void run() {
        const auto started = QDateTime::currentDateTime();
        log_.clear();
        static const char *names[] = {"Save & Build", "Build PKG", "Turn on", "Turn off"};
        note(QStringLiteral("Buzz Mod Manager %1 · %2 · %3")
                 .arg(MODMGR_VERSION, names[int(job_)], started.toString(Qt::ISODate)));
        bool ok = false;
        QString message;
        try {
            switch (job_) {
            case Job::Build: message = build(); break;
            case Job::Pkg: message = pkg(); break;
            case Job::Apply: message = apply(); break;
            case Job::Remove: message = remove(); break;
            }
            ok = true;
        } catch (const std::exception &error) {
            message = QString::fromUtf8(error.what());
            note("FAILED: " + message);
        }
        QDir().mkpath(mod_.addonFolder(project_));
        static const char *logs[] = {"build.log", "pkg.log", "on-off.log", "on-off.log"};
        QFile logFile(QDir(mod_.addonFolder(project_)).filePath(logs[int(job_)]));
        if (logFile.open(QIODevice::WriteOnly | QIODevice::Text | (int(job_) >= 2 ? QIODevice::Append : QIODevice::Truncate)))
            logFile.write(log_.join('\n').toUtf8() + '\n');
        emit finished(ok, message);
    }

  private:
    Project project_;
    Mod mod_;
    QMap<QString, QString> picked_;
    QString base_, output_;
    Job job_;
    QStringList log_;
    QMap<QString, CheckResult> checked_;

    void note(const QString &line) { log_ << line; }
    [[noreturn]] void fail(const QString &message) { throw std::runtime_error(message.toStdString()); }

    void checkAll(int from, int to) {
        const int count = int(mod_.sources.size());
        QStringList problems;
        for (int i = 0; i < count; ++i) {
            const auto &spec = mod_.sources[i];
            emit progress(from + (to - from) * i / std::max(1, count), QStringLiteral("Checking %1…").arg(spec.label));
            const QString path = picked_.value(spec.id).trimmed();
            if (path.isEmpty() && spec.optional) {
                emit sourceChecked(spec.id, true, QStringLiteral("Optional: not used."));
                continue;
            }
            const auto result = checkSource(spec, path);
            emit sourceChecked(spec.id, result.ok, result.message);
            note(QStringLiteral("[%1] %2: %3").arg(spec.id, result.ok ? "OK" : "ERROR", result.message));
            if (result.ok)
                checked_.insert(spec.id, result);
            else
                problems << QStringLiteral("%1 (%2): %3").arg(spec.label, spec.region, result.message);
        }
        if (problems.size() == 1)
            fail(problems.first());
        if (!problems.isEmpty())
            fail(QStringLiteral("%1 game copies need attention, see above.").arg(problems.size()));
    }

    QString expand(QString text) const {
        text.replace("{project}", project_.root).replace("{game}", project_.game()).replace("{mod}", mod_.folder)
            .replace("{addon}", mod_.addonFolder(project_)).replace("{base}", base_).replace("{output}", output_);
        for (auto it = checked_.cbegin(); it != checked_.cend(); ++it)
            text.replace(QStringLiteral("{source:%1}").arg(it.key()), it.value().resolvedRoot);
        return text;
    }

    void runSteps(const QJsonArray &steps, int from, int to) {
        int total = 0;
        for (const auto &step : steps)
            total += std::max(1, step.toObject().value("weight").toInt(1));
        int done = 0;
        for (const auto &value : steps) {
            const auto step = value.toObject();
            const QString label = step.value("label").toString("Converting");
            emit progress(from + (to - from) * done / std::max(1, total), label + QStringLiteral("…"));
            QString program = expand(step.value("program").toString());
            if (QFileInfo(program).isRelative() && QFileInfo::exists(QDir(mod_.folder).filePath(program)))
                program = QDir(mod_.folder).filePath(program);
            QStringList args;
            for (const auto &arg : step.value("args").toArray())
                args << expand(arg.toString());
            note(QStringLiteral("$ %1 %2").arg(program, args.join(' ')));
            QProcess process;
            process.setProcessChannelMode(QProcess::MergedChannels);
            process.setWorkingDirectory(mod_.folder);
            process.start(program, args);
            if (!process.waitForStarted(30000))
                fail(QStringLiteral("%1: can't start %2 (%3).").arg(label, program, process.errorString()));
            while (!process.waitForFinished(250)) {
                const auto out = QString::fromUtf8(process.readAll());
                for (const auto &line : out.split('\n', Qt::SkipEmptyParts)) {
                    note(line.trimmed());
                    if (line.startsWith("PROGRESS ")) // "PROGRESS <0-100> <text>" from a converter
                        emit progress(from + (to - from) * done / std::max(1, total), line.section(' ', 2));
                }
            }
            for (const auto &line : QString::fromUtf8(process.readAll()).split('\n', Qt::SkipEmptyParts))
                note(line.trimmed());
            if (process.exitStatus() != QProcess::NormalExit || process.exitCode() != 0)
                fail(QStringLiteral("%1 failed (exit code %2). See %3.")
                         .arg(label).arg(process.exitCode()).arg(QDir::toNativeSeparators(
                             QDir(mod_.addonFolder(project_)).filePath("build.log"))));
            done += std::max(1, step.value("weight").toInt(1));
        }
    }

    QString apply() {
        turnOnMod(project_, mod_, [this](int p, const QString &t) { emit progress(p, t); },
                  [this](const QString &l) { note(l); });
        QString error;
        project_.setEnabled(mod_.id, true, &error);
        return QStringLiteral("%1 is on. Start the game to play with it.").arg(mod_.name);
    }

    QString remove() {
        turnOffMod(project_, mod_, [this](int p, const QString &t) { emit progress(p, t); },
                   [this](const QString &l) { note(l); });
        QString error;
        project_.setEnabled(mod_.id, false, &error);
        return QStringLiteral("%1 is off. The game's original files are back.").arg(mod_.name);
    }

    QString build() {
        checkAll(0, 20);
        const QString addon = mod_.addonFolder(project_);
        if (!mod_.recipe.isEmpty()) {
            const auto recipe = Recipe::load(mod_.recipe);
            auto manifest = readJson(mod_.manifestFile(project_));
            manifest["status"] = "building";
            writeJson(mod_.manifestFile(project_), manifest);
            buildRecipe(recipe, picked_, project_.runtime(), addon,
                        [this](int p, const QString &t) { emit progress(p, t); }, [this](const QString &l) { note(l); });
            QJsonObject sources;
            for (auto it = checked_.cbegin(); it != checked_.cend(); ++it)
                sources.insert(it.key(), QJsonObject{{"picked", QDir::cleanPath(picked_.value(it.key()))},
                                                     {"kind", it.value().kind}, {"titleId", it.value().titleId}});
            QJsonObject out{{"format", 1}, {"id", mod_.id}, {"name", mod_.name}, {"version", mod_.version},
                            {"status", "built"}, {"complete", true}, {"game", recipe.title},
                            {"built", QDateTime::currentDateTime().toString(Qt::ISODate)},
                            {"builtBy", QStringLiteral("Buzz Mod Manager %1").arg(MODMGR_VERSION)},
                            {"files", recipe.entries.size()}, {"sources", sources}};
            QString error;
            if (!writeJson(mod_.manifestFile(project_), out, &error))
                fail(QStringLiteral("Can't write the add-on manifest: %1").arg(error));
            emit progress(100, QStringLiteral("Done."));
            return QStringLiteral("Built: %1 files, all checked. Close this window and turn the mod on.")
                .arg(recipe.entries.size());
        }
        for (const auto &sub : {"files", "portraits"})
            QDir().mkpath(QDir(addon).filePath(sub));
        // A build that fails half-way must not stay "built".
        auto manifest = readJson(mod_.manifestFile(project_));
        manifest["status"] = "building";
        writeJson(mod_.manifestFile(project_), manifest);

        runSteps(mod_.buildSteps, 20, 95);

        emit progress(96, QStringLiteral("Writing the add-on…"));
        QJsonObject sources;
        for (auto it = checked_.cbegin(); it != checked_.cend(); ++it) {
            sources.insert(it.key(), QJsonObject{{"picked", QDir::cleanPath(picked_.value(it.key()))},
                                                 {"root", it.value().resolvedRoot},
                                                 {"kind", it.value().kind},
                                                 {"titleId", it.value().titleId},
                                                 {"title", it.value().title},
                                                 {"archives", it.value().details}});
        }
        // What the converter produced (files/ and portraits/), as paths relative to the add-on.
        QJsonArray files, portraits;
        for (const auto &[sub, list] : {std::pair<QString, QJsonArray *>{"files", &files}, {"portraits", &portraits}}) {
            const QDir dir(QDir(addon).filePath(sub));
            QDirIterator it(dir.absolutePath(), QDir::Files, QDirIterator::Subdirectories);
            while (it.hasNext())
                list->append(dir.relativeFilePath(it.next()));
        }
        const auto converted = readJson(QDir(addon).filePath("content.json")); // written by converter steps
        QJsonObject out{
            {"format", 1},
            {"id", mod_.id},
            {"name", mod_.name},
            {"version", mod_.version},
            {"status", "built"},
            {"built", QDateTime::currentDateTime().toString(Qt::ISODate)},
            {"builtBy", QStringLiteral("Buzz Mod Manager %1").arg(MODMGR_VERSION)},
            {"sources", sources},
            {"files", files},
            {"portraits", portraits},
            {"append", converted.value("append").toObject()},
            {"complete", !files.isEmpty()},
        };
        if (files.isEmpty())
            out["note"] = "Preview build: the game dumps were checked, but this version has no character converter "
                          "yet, so files/ is empty and the game is unchanged.";
        QString error;
        if (!writeJson(mod_.manifestFile(project_), out, &error))
            fail(QStringLiteral("Can't write the add-on manifest: %1").arg(error));
        note(QStringLiteral("Wrote %1 (%2 files, %3 portraits).")
                 .arg(QDir::toNativeSeparators(mod_.manifestFile(project_))).arg(files.size()).arg(portraits.size()));
        emit progress(100, QStringLiteral("Done."));
        return files.isEmpty()
            ? QStringLiteral("All game dumps are OK and the add-on folder was created. This preview version can't "
                             "convert the characters yet, so turning the mod on doesn't change the game for now.")
            : QStringLiteral("Built: %1 files and %2 portraits.").arg(files.size()).arg(portraits.size());
    }

    QString pkg() {
        emit progress(5, QStringLiteral("Checking %1…").arg(mod_.base.label));
        const auto base = checkSource(mod_.base, base_);
        emit sourceChecked("__base", base.ok, base.message);
        note(QStringLiteral("[base] %1: %2").arg(base.ok ? "OK" : "ERROR", base.message));
        if (!base.ok)
            fail(QStringLiteral("%1: %2").arg(mod_.base.label, base.message));
        if (output_.trimmed().isEmpty())
            fail(QStringLiteral("Choose where to save the PKG."));
        const auto manifest = mod_.manifest(project_);
        if (manifest.value("status").toString() != "built")
            fail(QStringLiteral("Build the mod first (Save & Build)."));
        if (mod_.pkgSteps.isEmpty() || !manifest.value("complete").toBool())
            fail(QStringLiteral("The base game is OK, but building a PKG isn't available for this mod yet "
                                "(planned for a later version)."));
        checkAll(10, 20);
        runSteps(mod_.pkgSteps, 20, 100);
        emit progress(100, QStringLiteral("Done."));
        return QStringLiteral("PKG saved in %1.").arg(QDir::toNativeSeparators(output_));
    }
};

// ------------------------------------------------------------------ on/off switch
class Switch : public QAbstractButton {
  public:
    explicit Switch(QWidget *parent = nullptr) : QAbstractButton(parent) {
        setCheckable(true);
        setCursor(Qt::PointingHandCursor);
        setFixedSize(52, 28);
    }
    void setAvailable(bool available) {
        available_ = available;
        update();
    }

  protected:
    void paintEvent(QPaintEvent *) override {
        QPainter p(this);
        p.setRenderHint(QPainter::Antialiasing);
        const bool on = isChecked() && available_;
        p.setPen(QPen(on ? QColor("#8ddeb2") : QColor("#46445e"), 1));
        p.setBrush(on ? QColor("#2f7a5c") : QColor(available_ ? "#2c2b42" : "#1f1e33"));
        p.drawRoundedRect(QRectF(0.5, 0.5, width() - 1, height() - 1), height() / 2.0, height() / 2.0);
        const qreal d = height() - 8;
        const qreal x = on ? width() - d - 4 : 4;
        p.setPen(Qt::NoPen);
        p.setBrush(available_ ? QColor("#f5f3ff") : QColor("#77738f"));
        p.drawEllipse(QRectF(x, 4, d, d));
    }

  private:
    bool available_ = true;
};

QPushButton *makeButton(const QString &text, const char *name = nullptr) {
    auto *button = new QPushButton(text);
    if (name)
        button->setObjectName(name);
    button->setCursor(Qt::PointingHandCursor);
    return button;
}

QLabel *makeLabel(const QString &text, const char *name = nullptr) {
    auto *label = new QLabel(text);
    if (name)
        label->setObjectName(name);
    label->setWordWrap(true);
    label->setTextInteractionFlags(Qt::TextSelectableByMouse);
    return label;
}

void setStatus(QLabel *label, bool ok, const QString &text) {
    label->setObjectName(ok ? "ok" : "bad");
    label->setText((ok ? QStringLiteral("✓  ") : QStringLiteral("✗  ")) + text);
    label->style()->unpolish(label);
    label->style()->polish(label);
}

// ------------------------------------------------------------------ Configure dialog
class ConfigureDialog : public QDialog {
  public:
    ConfigureDialog(const Project &project, const Mod &mod, QWidget *parent)
        : QDialog(parent), project_(project), mod_(mod) {
        setWindowTitle(QStringLiteral("Configure · %1").arg(mod.name));
        setMinimumWidth(760);
        auto *layout = new QVBoxLayout(this);
        layout->setContentsMargins(22, 20, 22, 18);
        layout->setSpacing(12);
        layout->addWidget(makeLabel(mod.name, "title"));
        layout->addWidget(makeLabel(QStringLiteral(
            "Choose your own copy of each game. Use an extracted (JB) game folder or a decrypted .iso. "
            "The Mod Manager only reads them; nothing on them is changed."), "muted"));

        const auto config = mod.config();
        const auto paths = config.value("sources").toObject();
        auto *grid = new QGridLayout;
        grid->setHorizontalSpacing(8);
        grid->setVerticalSpacing(4);
        int row = 0;
        for (const auto &spec : mod.sources) {
            auto *title = makeLabel(QStringLiteral("<b>%1</b>  <span style='color:#c4bfd9'>%2 · %3%4</span>")
                                        .arg(spec.label.toHtmlEscaped(), spec.region.toHtmlEscaped(),
                                             spec.titleIds.join(" / "), spec.optional ? " · optional" : ""));
            title->setTextFormat(Qt::RichText);
            grid->addWidget(title, row++, 0, 1, 3);
            auto *edit = new QLineEdit(paths.value(spec.id).toString());
            edit->setPlaceholderText(QStringLiteral("Game folder (holds PS3_GAME) or .iso file"));
            auto *folder = makeButton(QStringLiteral("Folder…"));
            auto *iso = makeButton(QStringLiteral("ISO…"));
            auto *buttons = new QHBoxLayout;
            buttons->addWidget(folder);
            buttons->addWidget(iso);
            grid->addWidget(edit, row, 0, 1, 2);
            grid->addLayout(buttons, row++, 2);
            auto *status = makeLabel(QStringLiteral("Not checked yet."), "pending");
            grid->addWidget(status, row++, 0, 1, 3);
            grid->setRowMinimumHeight(row++, 8);
            rows_.insert(spec.id, {edit, status});
            connect(folder, &QPushButton::clicked, this, [this, edit, spec] {
                const auto dir = QFileDialog::getExistingDirectory(this, spec.label, startDir(edit->text()));
                if (!dir.isEmpty()) {
                    edit->setText(QDir::toNativeSeparators(dir));
                    check(spec.id);
                }
            });
            connect(iso, &QPushButton::clicked, this, [this, edit, spec] {
                const auto file = QFileDialog::getOpenFileName(this, spec.label, startDir(edit->text()),
                                                               QStringLiteral("PS3 disc image (*.iso)"));
                if (!file.isEmpty()) {
                    edit->setText(QDir::toNativeSeparators(file));
                    check(spec.id);
                }
            });
            connect(edit, &QLineEdit::editingFinished, this, [this, id = spec.id] { check(id); });
        }
        grid->setColumnStretch(0, 1);
        layout->addLayout(grid);

        progress_ = new QProgressBar;
        progress_->setRange(0, 100);
        progress_->setVisible(false);
        progressText_ = makeLabel({}, "muted");
        progressText_->setVisible(false);
        layout->addWidget(progress_);
        layout->addWidget(progressText_);

        // ---- Advanced: Build PKG
        advanced_ = new QFrame;
        advanced_->setObjectName("advanced");
        advanced_->setVisible(false);
        auto *adv = new QVBoxLayout(advanced_);
        adv->setContentsMargins(16, 14, 16, 14);
        adv->setSpacing(8);
        adv->addWidget(makeLabel(QStringLiteral("BUILD PKG FOR PS3 / RPCS3"), "section"));
        adv->addWidget(makeLabel(QStringLiteral(
            "Makes an installable .pkg of this mod for a PlayStation 3 (custom firmware or HEN) or the RPCS3 "
            "emulator, so you can play it outside the Recomp. A PKG patches Buzz! Quiz World's own files, so it also "
            "needs your Buzz! Quiz World copy: by default the one this project was prepared from."), "muted"));
        auto *baseRow = new QHBoxLayout;
        baseEdit_ = new QLineEdit(config.value("base").toString(project.defaultBase()));
        baseEdit_->setPlaceholderText(QStringLiteral("Buzz! Quiz World folder (holds PS3_GAME) or .iso file"));
        auto *baseFolder = makeButton(QStringLiteral("Folder…"));
        auto *baseIso = makeButton(QStringLiteral("ISO…"));
        baseRow->addWidget(new QLabel(QStringLiteral("Buzz! Quiz World")));
        baseRow->addWidget(baseEdit_, 1);
        baseRow->addWidget(baseFolder);
        baseRow->addWidget(baseIso);
        adv->addLayout(baseRow);
        baseStatus_ = makeLabel(project.defaultBase().isEmpty()
                                    ? QStringLiteral("This project has no prepared game; choose your copy.")
                                    : QStringLiteral("Not checked yet."),
                                "pending");
        adv->addWidget(baseStatus_);
        auto *outRow = new QHBoxLayout;
        outputEdit_ = new QLineEdit(config.value("pkgOutput").toString(
            QDir::toNativeSeparators(QDir(project.root).filePath("addons/" + mod.id + "/pkg"))));
        auto *outBrowse = makeButton(QStringLiteral("Folder…"));
        outRow->addWidget(new QLabel(QStringLiteral("Save PKG to")));
        outRow->addWidget(outputEdit_, 1);
        outRow->addWidget(outBrowse);
        adv->addLayout(outRow);
        auto *pkgRow = new QHBoxLayout;
        pkgRow->addStretch();
        pkgButton_ = makeButton(QStringLiteral("Build PKG"));
        pkgRow->addWidget(pkgButton_);
        adv->addLayout(pkgRow);
        pkgProgress_ = new QProgressBar;
        pkgProgress_->setRange(0, 100);
        pkgProgress_->setVisible(false);
        pkgText_ = makeLabel({}, "muted");
        pkgText_->setVisible(false);
        adv->addWidget(pkgProgress_);
        adv->addWidget(pkgText_);
        layout->addWidget(advanced_);
        connect(baseFolder, &QPushButton::clicked, this, [this] {
            const auto dir = QFileDialog::getExistingDirectory(this, mod_.base.label, startDir(baseEdit_->text()));
            if (!dir.isEmpty()) {
                baseEdit_->setText(QDir::toNativeSeparators(dir));
                checkBase();
            }
        });
        connect(baseIso, &QPushButton::clicked, this, [this] {
            const auto file = QFileDialog::getOpenFileName(this, mod_.base.label, startDir(baseEdit_->text()),
                                                           QStringLiteral("PS3 disc image (*.iso)"));
            if (!file.isEmpty()) {
                baseEdit_->setText(QDir::toNativeSeparators(file));
                checkBase();
            }
        });
        connect(baseEdit_, &QLineEdit::editingFinished, this, [this] { checkBase(); });
        connect(outBrowse, &QPushButton::clicked, this, [this] {
            const auto dir = QFileDialog::getExistingDirectory(this, QStringLiteral("Save PKG to"), outputEdit_->text());
            if (!dir.isEmpty())
                outputEdit_->setText(QDir::toNativeSeparators(dir));
        });
        connect(pkgButton_, &QPushButton::clicked, this, [this] { start(Builder::Job::Pkg); });

        // ---- buttons
        auto *buttons = new QHBoxLayout;
        advancedButton_ = makeButton(QStringLiteral("Advanced ▸"), "link");
        connect(advancedButton_, &QPushButton::clicked, this, [this] { showAdvanced(!advanced_->isVisible()); });
        buttons->addWidget(advancedButton_);
        buttons->addStretch();
        closeButton_ = makeButton(QStringLiteral("Cancel"));
        buildButton_ = makeButton(QStringLiteral("Save && Build"), "primary");
        buildButton_->setDefault(true);
        buttons->addWidget(closeButton_);
        buttons->addWidget(buildButton_);
        layout->addLayout(buttons);
        connect(closeButton_, &QPushButton::clicked, this, &QDialog::reject);
        connect(buildButton_, &QPushButton::clicked, this, [this] { start(Builder::Job::Build); });

        // Show what is already set.
        QTimer::singleShot(0, this, [this] {
            for (auto it = rows_.cbegin(); it != rows_.cend(); ++it)
                if (!it->edit->text().trimmed().isEmpty())
                    check(it.key());
        });
    }

    void showAdvanced(bool show) {
        advanced_->setVisible(show);
        advancedButton_->setText(show ? QStringLiteral("Advanced ▾") : QStringLiteral("Advanced ▸"));
        if (show && !baseEdit_->text().trimmed().isEmpty())
            checkBase();
        fit();
    }
    // Wrapped labels change height with the text: grow the dialog so nothing is clipped.
    void fit() {
        QTimer::singleShot(0, this, [this] {
            layout()->activate();
            resize(width(), layout()->totalHeightForWidth(width()));
        });
    }
    void clickBuild() { buildButton_->click(); }
    void clickPkg() { pkgButton_->click(); }
    std::function<void()> onFinished;

  protected:
    void reject() override {
        if (thread_) // a running build can't be cancelled half-way
            return;
        QDialog::reject();
    }
    void closeEvent(QCloseEvent *event) override {
        if (thread_)
            event->ignore();
        else
            QDialog::closeEvent(event);
    }

  private:
    struct Row {
        QLineEdit *edit;
        QLabel *status;
    };
    Project project_;
    Mod mod_;
    QMap<QString, Row> rows_;
    QProgressBar *progress_, *pkgProgress_;
    QLabel *progressText_, *pkgText_;
    QFrame *advanced_;
    QLineEdit *baseEdit_, *outputEdit_;
    QLabel *baseStatus_;
    QPushButton *pkgButton_, *advancedButton_, *closeButton_, *buildButton_;
    QPointer<QThread> thread_;

    static QString startDir(const QString &current) {
        const QFileInfo info(current.trimmed());
        return current.trimmed().isEmpty() ? QString() : (info.isDir() ? info.absoluteFilePath() : info.absolutePath());
    }

    const SourceSpec *spec(const QString &id) const {
        for (const auto &s : mod_.sources)
            if (s.id == id)
                return &s;
        return nullptr;
    }

    void check(const QString &id) {
        const auto *s = spec(id);
        const auto row = rows_.value(id);
        if (!s || !row.edit)
            return;
        if (row.edit->text().trimmed().isEmpty()) {
            row.status->setObjectName(s->optional ? "pending" : "bad");
            row.status->setText(s->optional ? QStringLiteral("Optional: not used.") : QStringLiteral("✗  Not set."));
            row.status->style()->unpolish(row.status);
            row.status->style()->polish(row.status);
            return;
        }
        QApplication::setOverrideCursor(Qt::WaitCursor);
        const auto result = checkSource(*s, row.edit->text());
        QApplication::restoreOverrideCursor();
        setStatus(row.status, result.ok, result.message);
        fit();
    }

    void checkBase() {
        if (baseEdit_->text().trimmed().isEmpty())
            return;
        QApplication::setOverrideCursor(Qt::WaitCursor);
        const auto result = checkSource(mod_.base, baseEdit_->text());
        QApplication::restoreOverrideCursor();
        setStatus(baseStatus_, result.ok, result.message);
        fit();
    }

    bool save() {
        auto config = mod_.config();
        QJsonObject sources;
        for (auto it = rows_.cbegin(); it != rows_.cend(); ++it)
            sources.insert(it.key(), it->edit->text().trimmed());
        config["sources"] = sources;
        config["base"] = baseEdit_->text().trimmed();
        config["pkgOutput"] = outputEdit_->text().trimmed();
        QString error;
        if (!writeJson(mod_.configFile(), config, &error)) {
            QMessageBox::warning(this, windowTitle(), QStringLiteral("Can't save the settings: %1").arg(error));
            return false;
        }
        return true;
    }

    void setBusy(bool busy) {
        for (auto it = rows_.cbegin(); it != rows_.cend(); ++it)
            it->edit->setEnabled(!busy);
        for (auto *b : findChildren<QPushButton *>())
            b->setEnabled(!busy);
        baseEdit_->setEnabled(!busy);
        outputEdit_->setEnabled(!busy);
    }

    void start(Builder::Job job) {
        if (!save())
            return;
        QMap<QString, QString> picked;
        for (auto it = rows_.cbegin(); it != rows_.cend(); ++it)
            picked.insert(it.key(), it->edit->text().trimmed());
        QProgressBar *bar = job == Builder::Job::Build ? progress_ : pkgProgress_;
        QLabel *text = job == Builder::Job::Build ? progressText_ : pkgText_;
        bar->setVisible(true);
        bar->setValue(0);
        text->setVisible(true);
        text->setObjectName("muted");
        text->setText(QStringLiteral("Starting…"));
        text->style()->unpolish(text);
        text->style()->polish(text);
        fit();
        setBusy(true);
        auto *thread = new QThread;
        auto *builder = new Builder(project_, mod_, picked, baseEdit_->text().trimmed(), outputEdit_->text().trimmed(), job);
        builder->moveToThread(thread);
        thread_ = thread;
        connect(thread, &QThread::started, builder, &Builder::run);
        connect(builder, &Builder::progress, this, [bar, text](int percent, const QString &line) {
            bar->setValue(percent);
            text->setText(line);
        });
        connect(builder, &Builder::sourceChecked, this, [this](const QString &id, bool ok, const QString &message) {
            if (id == "__base")
                setStatus(baseStatus_, ok, message);
            else if (rows_.contains(id))
                setStatus(rows_.value(id).status, ok, message);
        });
        connect(builder, &Builder::finished, this, [this, thread, builder, job, bar, text](bool ok, const QString &message) {
            thread->quit();
            thread->wait();
            builder->deleteLater();
            thread->deleteLater();
            thread_ = nullptr;
            setBusy(false);
            text->setObjectName(ok ? "ok" : "bad");
            text->setText((ok ? QStringLiteral("✓  ") : QStringLiteral("✗  ")) + message);
            text->style()->unpolish(text);
            text->style()->polish(text);
            bar->setVisible(ok);
            fit();
            if (ok && job == Builder::Job::Build)
                closeButton_->setText(QStringLiteral("Close"));
            if (onFinished)
                onFinished();
        });
        thread->start();
    }
};

// ------------------------------------------------------------------ main window
class MainWindow : public QWidget {
  public:
    explicit MainWindow(Project project) : project_(std::move(project)) {
        setObjectName("root");
        setWindowTitle(QStringLiteral("Buzz Mod Manager"));
        resize(820, 560);
        auto *outer = new QVBoxLayout(this);
        outer->setContentsMargins(0, 0, 0, 0);
        outer->setSpacing(0);
        auto *hero = new QFrame;
        hero->setObjectName("hero");
        auto *heroLayout = new QVBoxLayout(hero);
        heroLayout->setContentsMargins(24, 16, 24, 16);
        heroLayout->setSpacing(2);
        heroLayout->addWidget(makeLabel(QStringLiteral("BUZZ! QUIZ WORLD RECOMP"), "brand"));
        heroLayout->addWidget(makeLabel(QStringLiteral("Mod manager"), "title"));
        heroLayout->addWidget(makeLabel(QDir::toNativeSeparators(project_.root), "small"));
        outer->addWidget(hero);

        auto *scroll = new QScrollArea;
        scroll->setWidgetResizable(true);
        auto *body = new QWidget;
        body->setObjectName("scrollBody");
        list_ = new QVBoxLayout(body);
        list_->setContentsMargins(24, 18, 24, 18);
        list_->setSpacing(12);
        scroll->setWidget(body);
        outer->addWidget(scroll, 1);

        auto *footer = new QHBoxLayout;
        footer->setContentsMargins(24, 10, 24, 14);
        auto *openAddons = makeButton(QStringLiteral("Open addons folder"));
        connect(openAddons, &QPushButton::clicked, this, [this] {
            QDir().mkpath(project_.addons());
            QDesktopServices::openUrl(QUrl::fromLocalFile(project_.addons()));
        });
        footer->addWidget(openAddons);
        footer->addStretch();
        footer->addWidget(makeLabel(QStringLiteral("Version %1").arg(MODMGR_VERSION), "small"));
        outer->addLayout(footer);
        refresh();
    }

    ConfigureDialog *configure(const QString &id) {
        for (const auto &mod : mods_)
            if (mod.id == id || id.isEmpty()) {
                auto *dialog = new ConfigureDialog(project_, mod, this);
                dialog->setAttribute(Qt::WA_DeleteOnClose);
                dialog->onFinished = [this] { refresh(); };
                connect(dialog, &QDialog::finished, this, [this] { refresh(); });
                dialog->open();
                return dialog;
            }
        return nullptr;
    }

    // Turns a recipe mod on or off with a small progress window.
    void runJob(const Mod &mod, Builder::Job job) {
        auto *dialog = new QDialog(this);
        dialog->setWindowTitle(mod.name);
        dialog->setAttribute(Qt::WA_DeleteOnClose);
        dialog->setMinimumWidth(460);
        auto *layout = new QVBoxLayout(dialog);
        layout->setContentsMargins(20, 18, 20, 18);
        auto *text = makeLabel(job == Builder::Job::Apply ? QStringLiteral("Turning the mod on…")
                                                          : QStringLiteral("Turning the mod off…"), "muted");
        auto *bar = new QProgressBar;
        bar->setRange(0, 100);
        layout->addWidget(text);
        layout->addWidget(bar);
        dialog->setWindowFlag(Qt::WindowCloseButtonHint, false);
        dialog->open();
        auto *thread = new QThread;
        auto *builder = new Builder(project_, mod, {}, {}, {}, job);
        builder->moveToThread(thread);
        connect(thread, &QThread::started, builder, &Builder::run);
        connect(builder, &Builder::progress, dialog, [bar, text](int percent, const QString &line) {
            bar->setValue(percent);
            text->setText(line);
        });
        connect(builder, &Builder::finished, this, [this, thread, builder, dialog](bool ok, const QString &message) {
            thread->quit();
            thread->wait();
            builder->deleteLater();
            thread->deleteLater();
            dialog->close();
            if (!ok)
                QMessageBox::warning(this, windowTitle(), message);
            refresh();
            if (onJobDone)
                onJobDone(ok);
        });
        thread->start();
    }
    std::function<void(bool)> onJobDone;
    const QVector<Mod> &mods() const { return mods_; }

  private:
    Project project_;
    QVector<Mod> mods_;
    QVBoxLayout *list_;

    void refresh() {
        while (auto *item = list_->takeAt(0)) {
            if (auto *w = item->widget())
                w->deleteLater();
            delete item;
        }
        mods_ = loadMods(project_);
        if (!project_.prepared())
            list_->addWidget(makeLabel(QStringLiteral(
                "This folder has no prepared game yet (game\\runtime\\disc). Prepare Buzz! Quiz World with BuzzSetup "
                "first, or start the Mod Manager from your BuzzPrepare folder."), "warning"));
        if (mods_.isEmpty())
            list_->addWidget(makeLabel(QStringLiteral(
                "No mods yet. Put a mod's folder in %1 (each mod is a folder with a mod.json), then reopen the "
                "Mod Manager.").arg(QDir::toNativeSeparators(project_.addons())), "muted"));
        const auto enabled = project_.enabled();
        for (const auto &mod : mods_)
            list_->addWidget(card(mod, mod.changesGame() ? isApplied(mod.folder) : enabled.contains(mod.id)));
        list_->addStretch();
    }

    QWidget *card(const Mod &mod, bool on) {
        auto *frame = new QFrame;
        frame->setObjectName("card");
        auto *row = new QHBoxLayout(frame);
        row->setContentsMargins(18, 14, 18, 14);
        row->setSpacing(16);
        auto *text = new QVBoxLayout;
        text->setSpacing(4);
        auto *name = makeLabel(mod.name + (mod.version.isEmpty() ? QString() : QStringLiteral("  ·  ") + mod.version),
                               "modName");
        text->addWidget(name);
        text->addWidget(makeLabel(mod.description, "muted"));
        const auto state = modState(mod, project_);
        const auto manifest = mod.manifest(project_);
        QString statusText;
        const char *statusName = "statusTodo";
        switch (state) {
        case ModState::SetupRequired:
            statusText = QStringLiteral("Setup required: choose the game copies in Configure");
            break;
        case ModState::RebuildNeeded:
            statusText = QStringLiteral("Rebuild needed: the game paths changed");
            break;
        case ModState::Ready:
            statusName = on ? "statusOn" : "statusOff";
            statusText = on ? QStringLiteral("On") : QStringLiteral("Off");
            if (!mod.changesGame())
                statusText += QStringLiteral(" · Question Studio only");
            else if (!mod.gameFiles.isEmpty())
                statusText += on ? QStringLiteral(" · the game's runtime is replaced")
                                 : QStringLiteral(" · replaces the game's runtime");
            else if (mod.recipe.isEmpty() && !mod.needsSetup())
                statusText += on ? QStringLiteral(" · the game's scripts are changed")
                                 : QStringLiteral(" · nothing to set up");
            else if (!manifest.value("complete").toBool())
                statusText += QStringLiteral(" · built without content: the game is unchanged");
            break;
        }
        auto *status = new QLabel(statusText);
        status->setObjectName(statusName);
        auto *statusRow = new QHBoxLayout;
        statusRow->addWidget(status);
        statusRow->addStretch();
        text->addLayout(statusRow);
        row->addLayout(text, 1);

        auto *controls = new QVBoxLayout;
        controls->setSpacing(8);
        auto *toggle = new Switch;
        toggle->setAvailable(state == ModState::Ready);
        toggle->setChecked(on && state == ModState::Ready);
        toggle->setToolTip(state == ModState::Ready ? QStringLiteral("Turn the mod on or off")
                                                    : QStringLiteral("Configure and build the mod first"));
        auto *configureButton = makeButton(QStringLiteral("Configure…"));
        controls->addWidget(toggle, 0, Qt::AlignRight);
        controls->addWidget(configureButton);
        configureButton->setVisible(mod.needsSetup()); // script and Studio mods have nothing to set up
        row->addLayout(controls);
        const QString id = mod.id;
        connect(configureButton, &QPushButton::clicked, this, [this, id] { configure(id); });
        connect(toggle, &QAbstractButton::clicked, this, [this, id, state, toggle, mod](bool checked) {
            if (state != ModState::Ready) { // not built yet: open Configure instead
                toggle->setChecked(false);
                configure(id);
                return;
            }
            if (mod.changesGame()) { // changes the game's files: run with a progress window
                runJob(mod, checked ? Builder::Job::Apply : Builder::Job::Remove);
                return;
            }
            QString error;
            if (!project_.setEnabled(id, checked, &error))
                QMessageBox::warning(this, windowTitle(), QStringLiteral("Can't save: %1").arg(error));
            QTimer::singleShot(0, this, [this] { refresh(); });
        });
        return frame;
    }
};

QString findProjectRoot(const QString &start) {
    QDir dir(start);
    for (int up = 0; up < 3; ++up) {
        if (QFileInfo(dir.filePath("game")).isDir() || QFileInfo(dir.filePath("BuzzQuestionStudio.exe")).isFile() ||
            QFileInfo(dir.filePath("BuzzSetup.exe")).isFile())
            return dir.absolutePath();
        if (!dir.cdUp())
            break;
    }
    return QDir(start).absolutePath();
}

} // namespace

int main(int argc, char *argv[]) {
    QApplication app(argc, argv);
    QApplication::setApplicationName("Buzz Mod Manager");
    QApplication::setApplicationVersion(MODMGR_VERSION);
    app.setStyle("Fusion");
    app.setStyleSheet(kStyle);

    // --project <dir>   the BuzzPrepare folder (default: this program's folder)
    // --configure <id>  open a mod's Configure screen (--advanced also opens Advanced)
    // --build / --pkg   click Save & Build / Build PKG (with --configure; for tests)
    // --screenshot <png> save the window after a moment (after the build with --build) and quit
    const auto args = QApplication::arguments();
    auto value = [&](const QString &name) {
        const auto i = args.indexOf(name);
        return i >= 0 && i + 1 < args.size() ? args.at(i + 1) : QString();
    };
    Project project{findProjectRoot(value("--project").isEmpty() ? QApplication::applicationDirPath() : value("--project"))};

    // --turn-off-all: put the original game files back for every mod that is on (used by the
    // uninstaller). --set <id> on|off: turn one mod on/off without the window (tests). Exit code 0 = OK.
    if (args.contains("--turn-off-all") || args.contains("--set")) {
        const QString only = value("--set");
        const bool on = args.contains("--set") && value("--set") != "" &&
                        args.indexOf("--set") + 2 < args.size() && args.at(args.indexOf("--set") + 2) == "on";
        QStringList failures;
        auto mods = loadMods(project);
        // All off: newest first, so no mod has to be taken off and put back on.
        std::sort(mods.begin(), mods.end(),
                  [](const Mod &a, const Mod &b) { return appliedOrder(a.folder) > appliedOrder(b.folder); });
        for (const auto &mod : mods) {
            if (!only.isEmpty() && mod.id != only)
                continue;
            try {
                auto progress = [](int, const QString &) {};
                QStringList log;
                auto note = [&log](const QString &l) { log << l; };
                if (on)
                    turnOnMod(project, mod, progress, note);
                else
                    turnOffMod(project, mod, progress, note);
                QString error;
                project.setEnabled(mod.id, on, &error);
            } catch (const std::exception &e) {
                failures << QStringLiteral("%1: %2").arg(mod.name, QString::fromUtf8(e.what()));
            }
        }
        if (!failures.isEmpty()) {
            if (!args.contains("--quiet"))
                QMessageBox::warning(nullptr, QStringLiteral("Buzz Mod Manager"), failures.join("\n\n"));
            return 1;
        }
        return 0;
    }
    MainWindow window(project);
    window.show();

    const QString screenshot = value("--screenshot");
    auto shoot = [&window, screenshot] {
        QWidget *target = QApplication::activeModalWidget() ? QApplication::activeModalWidget() : &window;
        if (auto *dialog = window.findChild<QDialog *>(); dialog && dialog->isVisible())
            target = dialog;
        target->grab().save(screenshot);
        QApplication::quit();
    };
    if (args.contains("--configure")) {
        auto *dialog = window.configure(value("--configure").startsWith("--") ? QString() : value("--configure"));
        if (dialog && args.contains("--advanced"))
            dialog->showAdvanced(true);
        if (dialog && (args.contains("--build") || args.contains("--pkg"))) {
            if (!screenshot.isEmpty())
                dialog->onFinished = [shoot] { QTimer::singleShot(300, shoot); };
            QTimer::singleShot(400, dialog, [dialog, pkg = args.contains("--pkg")] {
                pkg ? dialog->clickPkg() : dialog->clickBuild();
            });
        } else if (!screenshot.isEmpty()) {
            QTimer::singleShot(1200, shoot);
        }
    } else if (args.contains("--toggle")) { // tests: click a mod's switch, screenshot when it's done
        const QString id = value("--toggle");
        QTimer::singleShot(400, &window, [&window, id, screenshot, shoot] {
            for (const auto &mod : window.mods())
                if (mod.id == id) {
                    window.onJobDone = [shoot, screenshot](bool) {
                        QTimer::singleShot(500, [shoot, screenshot] {
                            if (!screenshot.isEmpty())
                                shoot();
                        });
                    };
                    window.runJob(mod, isApplied(mod.folder) ? Builder::Job::Remove : Builder::Job::Apply);
                }
        });
    } else if (!screenshot.isEmpty()) {
        QTimer::singleShot(800, shoot);
    }
    return app.exec();
}

#include "main.moc"
