// Studio Patches Manager: turns patches for Buzz! Question Studio on and off.
// Game mods are .buzzmod files, installed from Studio's own Mods window. A patch can bring one ("gameMod" in
// patch.json): turning the patch on installs it with that Studio, turning it off uninstalls it. Besides that a patch
// may only change a few bytes of the game's program ("gamePatches"), for limits no mod can reach: only in a program
// with the exact SHA-256 the patch was made for, and turning the patch off puts those bytes back.
//
// A patch is a folder in <BuzzPrepare>/patches with a patch.json (docs/PATCHES.md). Which ones are on
// is kept in patches/patches.json ("enabled"); the patched Studio reads it each time it needs it.
#include <QAbstractButton>
#include <QApplication>
#include <QCryptographicHash>
#include <QDesktopServices>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QFrame>
#include <QHBoxLayout>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLabel>
#include <QMessageBox>
#include <QPainter>
#include <QProcess>
#include <QPushButton>
#include <QSaveFile>
#include <QScrollArea>
#include <QTextStream>
#include <QTimer>
#include <QUrl>
#include <QVBoxLayout>
#include <algorithm>

namespace {

const char *kStyle = R"(
QWidget { color: #f5f3ff; font-size: 13px; }
QMainWindow, QDialog, QWidget#root, QScrollArea, QWidget#scrollBody { background: #151527; }
QScrollArea { border: 0; }
QFrame#hero { background: #302451; border: 0; border-bottom: 1px solid #59467b; }
QFrame#card { background: #222239; border: 1px solid #40405c; border-radius: 10px; }
QLabel#brand { color: #ffcf63; font-size: 11px; font-weight: bold; letter-spacing: 0.6px; }
QLabel#title { font-size: 22px; font-weight: bold; }
QLabel#modName { font-size: 15px; font-weight: 600; }
QLabel#muted { color: #c4bfd9; }
QLabel#small { color: #c4bfd9; font-size: 11px; }
QLabel#statusOn { background: #1e3a33; color: #8ddeb2; border-radius: 5px; padding: 3px 8px; font-size: 11px; font-weight: 600; }
QLabel#statusOff { background: #2c2b42; color: #c4bfd9; border-radius: 5px; padding: 3px 8px; font-size: 11px; font-weight: 600; }
QLabel#statusTodo { background: #3a2f22; color: #ffcf63; border-radius: 5px; padding: 3px 8px; font-size: 11px; font-weight: 600; }
QLabel#warning { background: #3a2f22; color: #ffcf63; border-radius: 8px; padding: 10px; }
QPushButton { background: #2c2b42; border: 1px solid #46445e; border-radius: 7px; padding: 6px 14px; }
QPushButton:hover { background: #38365a; }
QPushButton:disabled { color: #77738f; background: #1f1e33; }
QMessageBox { background: #151527; }
)";

// ------------------------------------------------------------------ patches
struct Patch {
    QString id, name, version, description;
    QJsonArray game; // "gamePatches"
    QString modId, modFile; // "gameMod"
};

QString sha256(const QByteArray &data) {
    return QString::fromLatin1(QCryptographicHash::hash(data, QCryptographicHash::Sha256).toHex());
}

// Writes a file in one step, so a failure leaves the old one.
bool replaceFile(const QString &path, const QByteArray &data) {
    QSaveFile file(path);
    return file.open(QIODevice::WriteOnly) && file.write(data) == data.size() && file.commit();
}

// Puts a patch's changes in the game's program (on) or takes them out. The program and the hash of it in
// game-build.json, which the launcher compares, change together. An unknown program is never written to.
bool setGamePatch(const QString &root, const Patch &patch, bool on, QString *error) {
    if (patch.game.isEmpty())
        return true;
    const QDir game(QDir(root).filePath("game"));
    const auto exePath = game.filePath("BuzzQuizWorldRecomp.exe"), infoPath = game.filePath("game-build.json");
    const auto fail = [&](const QString &message) {
        *error = message;
        return false;
    };
    QFile exeFile(exePath), infoFile(infoPath);
    if (!exeFile.open(QIODevice::ReadOnly) || !infoFile.open(QIODevice::ReadOnly))
        return on ? fail(QStringLiteral("No prepared game in %1. Prepare the game with BuzzSetup first.")
                             .arg(QDir::toNativeSeparators(game.path())))
                  : true;
    auto exe = exeFile.readAll();
    const auto info = infoFile.readAll();
    exeFile.close();
    infoFile.close();
    const auto now = sha256(exe);
    for (const auto &value : patch.game) {
        const auto o = value.toObject();
        const auto original = o.value("original").toString().toLower(), patched = o.value("patched").toString().toLower();
        const auto wanted = on ? patched : original;
        // game-build.json with the wanted hash, whichever of the two it has (also after an interrupted switch).
        auto newInfo = info;
        newInfo.replace((on ? original : patched).toLatin1(), wanted.toLatin1());
        if (now == wanted) {
            if (newInfo != info && !replaceFile(infoPath, newInfo))
                return fail(QStringLiteral("Can't write %1.").arg(QDir::toNativeSeparators(infoPath)));
            return true;
        }
        if (now != (on ? original : patched))
            continue;
        for (const auto &item : o.value("edits").toArray()) {
            const auto edit = item.toObject();
            const auto from = QByteArray::fromHex(edit.value(on ? "from" : "to").toString().toLatin1());
            const auto to = QByteArray::fromHex(edit.value(on ? "to" : "from").toString().toLatin1());
            const auto offset = qsizetype(edit.value("offset").toDouble(-1));
            if (offset < 0 || from.isEmpty() || from.size() != to.size() || exe.mid(offset, from.size()) != from)
                return fail(QStringLiteral("The patch's list of game changes is damaged. Copy its folder again."));
            exe.replace(offset, to.size(), to);
        }
        if (sha256(exe) != wanted || newInfo.count(wanted.toLatin1()) != 1)
            return fail(QStringLiteral("The game's files don't match this patch, so nothing was changed."));
        if (!replaceFile(exePath, exe))
            return fail(QStringLiteral("Can't change the game's program. Close Buzz! Quiz World and try again."));
        if (!replaceFile(infoPath, newInfo)) {
            for (const auto &item : o.value("edits").toArray()) {
                const auto edit = item.toObject();
                const auto back = QByteArray::fromHex(edit.value(on ? "from" : "to").toString().toLatin1());
                exe.replace(qsizetype(edit.value("offset").toDouble()), back.size(), back);
            }
            replaceFile(exePath, exe);
            return fail(QStringLiteral("Can't write %1.").arg(QDir::toNativeSeparators(infoPath)));
        }
        return true;
    }
    // Off: a program this patch doesn't know came with a game update, which already took the change out.
    return on ? fail(QStringLiteral("%1 doesn't know this version of the game, so it wasn't turned on. It needs a "
                                    "version of the patch made for it.").arg(patch.name))
              : true;
}

// Installs a patch's own game mod (on) or uninstalls it, with Studio's own mod installer.
bool setGameMod(const QString &root, const QString &studio, const Patch &patch, bool on, QString *error) {
    if (patch.modId.isEmpty())
        return true;
    const auto runtime = QDir(root).filePath("game/runtime");
    const bool installed = QFileInfo::exists(runtime + "/mods/" + patch.modId + "/info"); // the folder stays
    if (!on && !installed)
        return true;
    if (!QFileInfo::exists(runtime)) {
        *error = QStringLiteral("No prepared game in %1. Prepare the game with BuzzSetup first.")
                     .arg(QDir::toNativeSeparators(QDir(root).filePath("game")));
        return false;
    }
    if (on && !QFileInfo::exists(patch.modFile)) {
        *error = QStringLiteral("The patch's game mod is missing. Copy its folder again.");
        return false;
    }
    QProcess process;
    process.start(studio, QStringList{"--mods", on ? "install" : "uninstall", "--runtime", runtime} +
                              (on ? QStringList{"--file", patch.modFile} : QStringList{"--id", patch.modId}));
    const bool finished = process.waitForStarted() && process.waitForFinished(60000);
    const auto reply = QJsonDocument::fromJson(process.readAllStandardOutput()).object();
    if (finished && process.exitStatus() == QProcess::NormalExit && process.exitCode() == 0 && reply.value("ok").toBool())
        return true;
    if (!finished)
        process.kill();
    const auto reason = reply.value("error").toString();
    *error = QStringLiteral("Can't change the game's mods. Close Buzz! Quiz World and try again.") +
             (reason.isEmpty() ? QString() : "\n" + reason);
    return false;
}

struct Project {
    QString root;
    QString patches() const { return QDir(root).filePath("patches"); }
    QString enabledFile() const { return QDir(patches()).filePath("patches.json"); }
    QString studio() const {
#ifdef Q_OS_WIN
        return QDir(root).filePath("BuzzQuestionStudio.exe");
#else
        return QDir(root).filePath("BuzzQuestionStudio");
#endif
    }

    static QJsonObject readJson(const QString &path) {
        QFile file(path);
        return file.open(QIODevice::ReadOnly) ? QJsonDocument::fromJson(file.readAll()).object() : QJsonObject();
    }

    // Whether the Studio in this folder is the one with the "Studio patches" menu entry.
    bool studioPatched() const {
        QFile file(studio());
        return file.open(QIODevice::ReadOnly) && file.readAll().contains("openStudioPatches");
    }

    QVector<Patch> load() const {
        QVector<Patch> out;
        const QDir dir(patches());
        for (const auto &folder : dir.entryList(QDir::Dirs | QDir::NoDotAndDotDot, QDir::Name)) {
            const auto o = readJson(dir.filePath(folder + "/patch.json"));
            if (o.isEmpty())
                continue;
            const auto id = o.value("id").toString(folder);
            const auto mod = o.value("gameMod").toObject();
            out << Patch{id, o.value("name").toString(id), o.value("version").toString(),
                         o.value("description").toString(), o.value("gamePatches").toArray(),
                         mod.value("id").toString(),
                         dir.filePath(folder + "/" + QFileInfo(mod.value("file").toString()).fileName())};
        }
        return out;
    }

    QStringList enabled() const {
        QStringList out;
        for (const auto &item : readJson(enabledFile()).value("enabled").toArray())
            out << item.toString();
        return out;
    }

    bool setEnabled(const QStringList &ids, QString *error) const {
        QDir().mkpath(patches());
        QSaveFile file(enabledFile());
        const QJsonObject object{{"format", 1},
                                 {"enabled", QJsonArray::fromStringList(ids)},
                                 {"note", "Written by Studio Patches Manager: the patches that are on."}};
        if (file.open(QIODevice::WriteOnly) && file.write(QJsonDocument(object).toJson()) > 0 && file.commit())
            return true;
        *error = QStringLiteral("Can't save %1: %2").arg(QDir::toNativeSeparators(enabledFile()), file.errorString());
        return false;
    }

    bool set(const QString &id, bool on, QString *error) const {
        for (const auto &patch : load())
            if (patch.id == id && (!setGamePatch(root, patch, on, error) || !setGameMod(root, studio(), patch, on, error)))
                return false;
        auto ids = enabled();
        ids.removeAll(id);
        if (on)
            ids << id;
        return setEnabled(ids, error);
    }
};

// ------------------------------------------------------------------ window
QLabel *makeLabel(const QString &text, const char *name) {
    auto *label = new QLabel(text);
    label->setObjectName(name);
    label->setWordWrap(true);
    label->setTextFormat(Qt::PlainText);
    return label;
}

class Switch : public QAbstractButton {
  public:
    explicit Switch(QWidget *parent = nullptr) : QAbstractButton(parent) {
        setCheckable(true);
        setCursor(Qt::PointingHandCursor);
        setFixedSize(52, 28);
    }

  protected:
    void paintEvent(QPaintEvent *) override {
        QPainter p(this);
        p.setRenderHint(QPainter::Antialiasing);
        const bool on = isChecked();
        p.setPen(QPen(on ? QColor("#8ddeb2") : QColor("#46445e"), 1));
        p.setBrush(on ? QColor("#2f7a5c") : QColor("#2c2b42"));
        p.drawRoundedRect(QRectF(0.5, 0.5, width() - 1, height() - 1), height() / 2.0, height() / 2.0);
        const qreal d = height() - 8;
        const qreal x = on ? width() - d - 4 : 4;
        p.setPen(Qt::NoPen);
        p.setBrush(QColor("#f5f3ff"));
        p.drawEllipse(QRectF(x, 4, d, d));
    }
};

class MainWindow : public QWidget {
  public:
    explicit MainWindow(Project project) : project_(std::move(project)) {
        setObjectName("root");
        setWindowTitle(QStringLiteral("Studio Patches Manager"));
        resize(820, 560);
        auto *outer = new QVBoxLayout(this);
        outer->setContentsMargins(0, 0, 0, 0);
        outer->setSpacing(0);
        auto *hero = new QFrame;
        hero->setObjectName("hero");
        auto *heroLayout = new QVBoxLayout(hero);
        heroLayout->setContentsMargins(24, 16, 24, 16);
        heroLayout->setSpacing(2);
        heroLayout->addWidget(makeLabel(QStringLiteral("BUZZ! QUESTION STUDIO"), "brand"));
        heroLayout->addWidget(makeLabel(QStringLiteral("Studio Patches Manager"), "title"));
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
        footer->setSpacing(8);
        auto *open = new QPushButton(QStringLiteral("Open patches folder"));
        connect(open, &QPushButton::clicked, this, [this] {
            QDir().mkpath(project_.patches());
            QDesktopServices::openUrl(QUrl::fromLocalFile(project_.patches()));
        });
        auto *reload = new QPushButton(QStringLiteral("Refresh"));
        connect(reload, &QPushButton::clicked, this, [this] { refresh(); });
        footer->addWidget(open);
        footer->addWidget(reload);
        footer->addStretch();
        auto *version = makeLabel(QStringLiteral("Version " MANAGER_VERSION), "small");
        version->setWordWrap(false);
        footer->addWidget(version);
        outer->addLayout(footer);
        refresh();
    }

  private:
    Project project_;
    QVBoxLayout *list_;

    void refresh() {
        while (auto *item = list_->takeAt(0)) {
            if (auto *w = item->widget())
                w->deleteLater();
            delete item;
        }
        if (!project_.studioPatched())
            list_->addWidget(makeLabel(
                QStringLiteral("The Question Studio in this folder doesn't have patch support, so patches have no "
                               "effect in it. Run Install-StudioPatches.bat again (a Studio update replaces it)."),
                "warning"));
        const auto patches = project_.load();
        if (patches.isEmpty())
            list_->addWidget(makeLabel(QStringLiteral("No patches yet. Put a patch's folder in %1 (each patch is a "
                                                      "folder with a patch.json), then click Refresh.")
                                           .arg(QDir::toNativeSeparators(project_.patches())),
                                       "muted"));
        const auto enabled = project_.enabled();
        for (const auto &patch : patches)
            list_->addWidget(card(patch, enabled.contains(patch.id)));
        list_->addStretch();
    }

    QWidget *card(const Patch &patch, bool on) {
        auto *frame = new QFrame;
        frame->setObjectName("card");
        auto *row = new QHBoxLayout(frame);
        row->setContentsMargins(18, 14, 18, 14);
        row->setSpacing(16);
        auto *text = new QVBoxLayout;
        text->setSpacing(4);
        text->addWidget(makeLabel(
            patch.name + (patch.version.isEmpty() ? QString() : QStringLiteral("  ·  ") + patch.version), "modName"));
        text->addWidget(makeLabel(patch.description, "muted"));
        auto *status = new QLabel(on ? QStringLiteral("On") : QStringLiteral("Off"));
        status->setObjectName(on ? "statusOn" : "statusOff");
        auto *statusRow = new QHBoxLayout;
        statusRow->addWidget(status);
        statusRow->addStretch();
        text->addLayout(statusRow);
        row->addLayout(text, 1);
        auto *toggle = new Switch;
        toggle->setChecked(on);
        toggle->setToolTip(QStringLiteral("Turn the patch on or off"));
        toggle->setAccessibleName(patch.name);
        row->addWidget(toggle, 0, Qt::AlignTop);
        connect(toggle, &QAbstractButton::clicked, this, [this, id = patch.id](bool checked) {
            QString error;
            QApplication::setOverrideCursor(Qt::WaitCursor); // changing the game's program can take 20 seconds
            const bool ok = project_.set(id, checked, &error);
            QApplication::restoreOverrideCursor();
            if (!ok)
                QMessageBox::warning(this, windowTitle(), error);
            QTimer::singleShot(0, this, [this] { refresh(); });
        });
        return frame;
    }
};

} // namespace

int main(int argc, char *argv[]) {
    QApplication app(argc, argv);
    QApplication::setApplicationName("Studio Patches Manager");
    QApplication::setApplicationVersion(MANAGER_VERSION);
    app.setStyle("Fusion");
    app.setStyleSheet(kStyle);

    // --project <dir>     the BuzzPrepare folder (default: this program's folder)
    // --set <id> on|off   turn one patch on or off without the window
    // --turn-off-all      turn every patch off without the window (the uninstaller)
    // --screenshot <png>  save a picture of the window and quit
    const auto args = QApplication::arguments();
    auto value = [&](const QString &name, int offset = 1) {
        const auto i = args.indexOf(name);
        return i >= 0 && i + offset < args.size() ? args.at(i + offset) : QString();
    };
    const auto root = value("--project");
    const Project project{QDir(root.isEmpty() ? QApplication::applicationDirPath() : root).absolutePath()};

    QString error;
    if (args.contains("--turn-off-all")) {
        bool ok = true;
        for (const auto &id : project.enabled())
            ok = ok && project.set(id, false, &error);
        if (ok)
            return 0;
        QTextStream(stderr) << error << Qt::endl;
        return 1;
    }
    if (args.contains("--set")) {
        const auto id = value("--set"), state = value("--set", 2);
        const auto patches = project.load();
        const bool known = std::any_of(patches.begin(), patches.end(), [&](const Patch &p) { return p.id == id; });
        if (!known || (state != "on" && state != "off"))
            error = QStringLiteral("Usage: --set <id of an installed patch> on|off");
        else if (project.set(id, state == "on", &error))
            return 0;
        QTextStream(stderr) << error << Qt::endl;
        return 1;
    }

    MainWindow window(project);
    window.show();
    if (const auto png = value("--screenshot"); !png.isEmpty())
        QTimer::singleShot(800, &window, [&window, png] {
            window.grab().save(png);
            QApplication::quit();
        });
    return app.exec();
}
