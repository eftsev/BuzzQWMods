#include "mod_setup.h"
#include "mods.h"
#include "pack_format.h"
#include <QCoreApplication>
#include <QDialog>
#include <QDir>
#include <QEventLoop>
#include <QFileDialog>
#include <QFileInfo>
#include <QHBoxLayout>
#include <QJsonArray>
#include <QJsonDocument>
#include <QLabel>
#include <QLineEdit>
#include <QMessageBox>
#include <QProcess>
#include <QProgressBar>
#include <QPushButton>
#include <QSaveFile>
#include <QVBoxLayout>
#include <QtEndian>
#include <functional>
#include <stdexcept>

namespace studio::modsetup {
namespace {
QString tr(const char *text) { return QCoreApplication::translate("ModSetup", text); }
[[noreturn]] void fail(const QString &message) { throw std::runtime_error(message.toStdString()); }

QJsonObject readJson(const QString &path) {
    QFile f(path);
    return f.open(QIODevice::ReadOnly) ? QJsonDocument::fromJson(f.readAll()).object() : QJsonObject();
}
QString setupRoot(const QString &runtime) { return QDir(runtime).absoluteFilePath("mod-setup"); }
QString dataDir(const QString &runtime, const QString &id) { return setupRoot(runtime) + "/" + id; }
bool built(const QString &data) { return QFileInfo::exists(data + "/files.pak"); }
// "on", "changing" (stopped half-way; both directions can continue from it) or empty.
QString gameState(const QString &data) { return readJson(data + "/state.json").value("status").toString(); }

// TITLE_ID of an extracted game folder, or empty.
QString titleId(const QString &folder) {
    QFile f(QDir(folder).filePath("PS3_GAME/PARAM.SFO"));
    if (!f.open(QIODevice::ReadOnly))
        return {};
    const auto d = f.read(64 * 1024);
    auto u32 = [&](qint64 at) { return at + 4 <= d.size() ? qFromLittleEndian<quint32>(d.constData() + at) : 0u; };
    auto u16 = [&](qint64 at) { return at + 2 <= d.size() ? qFromLittleEndian<quint16>(d.constData() + at) : quint16(0); };
    if (!d.startsWith(QByteArray("\0PSF", 4)))
        return {};
    const qint64 keys = u32(8), values = u32(12);
    for (quint32 i = 0, n = qMin(u32(16), 256u); i < n; ++i) {
        const qint64 at = 20 + 16 * qint64(i);
        const auto key = d.mid(keys + u16(at), 9);
        if (key == QByteArray("TITLE_ID\0", 9)) {
            const auto value = d.mid(values + u32(at + 12), u32(at + 4));
            return QString::fromLatin1(value.constData(), qstrnlen(value.constData(), value.size())).trimmed();
        }
    }
    return {};
}

// Copies the builder out of the installed .buzzmod.
void unpackTool(const QString &runtime, const QJsonObject &mod, const QString &data) {
    const auto file = QDir(runtime).absoluteFilePath("mods/" + mod["id"].toString() + ".all.buzzmod");
    const auto folder = mod["configure"].toObject()["folder"].toString() + "/";
    pack::Archive zip(file);
    const auto tool = data + "/tool";
    QDir(tool).removeRecursively();
    for (const auto &name : zip.entries.keys()) {
        if (!name.startsWith(folder) || name.endsWith('/') || name.contains(".."))
            continue;
        const auto target = tool + "/" + name.mid(folder.size());
        QDir().mkpath(QFileInfo(target).absolutePath());
        QSaveFile out(target);
        const auto bytes = zip.read(name);
        if (!out.open(QIODevice::WriteOnly) || out.write(bytes) != bytes.size() || !out.commit())
            fail(tr("Can't write %1.").arg(QDir::toNativeSeparators(target)));
    }
}

struct Result {
    QString message, error;
};
using Progress = std::function<void(int, const QString &)>;

// Runs one program and reads its JSON lines; the window stays alive meanwhile.
Result runLines(const std::function<void(QProcess &)> &start, const Progress &progress) {
    QProcess p;
    Result r;
    QByteArray buffer;
    auto read = [&] {
        buffer += p.readAllStandardOutput();
        for (qsizetype nl; (nl = buffer.indexOf('\n')) >= 0;) {
            const auto o = QJsonDocument::fromJson(buffer.left(nl).trimmed()).object();
            buffer.remove(0, nl + 1);
            if (o.contains("progress"))
                progress(o["progress"].toInt(), o["text"].toString());
            else if (o.contains("error"))
                r.error = o["error"].toString();
            else if (o["done"].toBool())
                r.message = o["message"].toString();
        }
    };
    QEventLoop loop;
    QObject::connect(&p, &QProcess::readyReadStandardOutput, &loop, read);
    QObject::connect(&p, &QProcess::finished, &loop, &QEventLoop::quit);
    QObject::connect(&p, &QProcess::errorOccurred, &loop, [&](QProcess::ProcessError e) {
        if (e == QProcess::FailedToStart)
            loop.exit(1);
    });
    start(p);
    if (p.state() != QProcess::NotRunning)
        loop.exec();
    read();
    if (p.error() == QProcess::FailedToStart)
        r.error = tr("The builder could not be started.");
    else if (r.error.isEmpty() && (p.exitStatus() != QProcess::NormalExit || p.exitCode() != 0))
        r.error = tr("The builder stopped unexpectedly.\n\n%1")
                      .arg(QString::fromUtf8(p.readAllStandardError()).trimmed().right(1500));
    return r;
}

// Gets the private Python (first time only), then runs the mod's script.
Result runTool(const QString &data, const QJsonObject &spec, const QStringList &args, const Progress &progress) {
#ifdef Q_OS_WIN
    const auto python = data + "/python";
    if (!QFileInfo::exists(python + "/ready.txt")) {
        const auto setup = runLines(
            [&](QProcess &p) {
                const auto native = [](const QString &s) { return "\"" + QDir::toNativeSeparators(s) + "\""; };
                p.setProgram(qEnvironmentVariable("ComSpec", "cmd.exe"));
                p.setNativeArguments("/d /s /c \"" + native(data + "/tool/" + spec["setup"].toString()) + " " +
                                     native(python) + "\"");
                p.start();
            },
            progress);
        if (!setup.error.isEmpty())
            return setup;
    }
    return runLines(
        [&](QProcess &p) {
            p.start(python + "/python.exe", QStringList{"-X", "utf8", data + "/tool/" + spec["script"].toString()} + args);
        },
        progress);
#else
    Q_UNUSED(data); Q_UNUSED(spec); Q_UNUSED(args); Q_UNUSED(progress);
    return {{}, tr("Building this mod works on Windows only.")};
#endif
}

class ConfigureDialog final : public QDialog {
  public:
    ConfigureDialog(QString runtime, QJsonObject mod, QWidget *parent)
        : QDialog(parent), runtime_(std::move(runtime)), mod_(std::move(mod)), spec_(mod_["configure"].toObject()),
          data_(dataDir(runtime_, mod_["id"].toString())) {
        setObjectName("configureMod");
        setWindowTitle(tr("Configure: %1").arg(mod_["name"].toString()));
        resize(720, 420);
        auto *col = new QVBoxLayout(this);
        auto *intro = new QLabel(spec_["intro"].toString());
        intro->setWordWrap(true);
        intro->setTextFormat(Qt::PlainText);
        col->addWidget(intro);
        const auto saved = readJson(data_ + "/config.json")["sources"].toObject();
        for (const auto &value : spec_["sources"].toArray()) {
            const auto s = value.toObject();
            QStringList ids;
            for (const auto &id : s["titleIds"].toArray())
                ids << id.toString();
            auto *caption = new QLabel(QStringLiteral("%1 (%2, %3)").arg(s["label"].toString(), s["region"].toString(),
                                                                       ids.join(" / ")));
            caption->setTextFormat(Qt::PlainText);
            auto *mark = new QLabel;
            mark->setTextFormat(Qt::PlainText);
            auto *top = new QHBoxLayout;
            top->addWidget(caption);
            top->addStretch();
            top->addWidget(mark);
            col->addSpacing(6);
            col->addLayout(top);
            auto *edit = new QLineEdit(QDir::toNativeSeparators(saved[s["id"].toString()].toString()));
            edit->setObjectName("source_" + s["id"].toString());
            auto *folder = new QPushButton(tr("Folder…"));
            auto *iso = new QPushButton(tr(".iso…"));
            auto *row = new QHBoxLayout;
            row->addWidget(edit, 1);
            row->addWidget(folder);
            row->addWidget(iso);
            col->addLayout(row);
            connect(folder, &QPushButton::clicked, this, [this, edit, s] {
                const auto p = QFileDialog::getExistingDirectory(this, s["label"].toString(), startAt(edit));
                if (!p.isEmpty())
                    edit->setText(QDir::toNativeSeparators(p));
            });
            connect(iso, &QPushButton::clicked, this, [this, edit, s] {
                const auto p = QFileDialog::getOpenFileName(this, s["label"].toString(), startAt(edit), "ISO (*.iso *.ISO)");
                if (!p.isEmpty())
                    edit->setText(QDir::toNativeSeparators(p));
            });
            connect(edit, &QLineEdit::textChanged, this, [this] { check(); });
            rows_ << Row{s["id"].toString(), ids, edit, mark};
            controls_ << edit << folder << iso;
        }
        col->addStretch();
        status_ = new QLabel;
        status_->setObjectName("configureStatus");
        status_->setWordWrap(true);
        status_->setTextFormat(Qt::PlainText);
        col->addWidget(status_);
        progress_ = new QProgressBar;
        progress_->setRange(0, 100);
        progress_->hide();
        col->addWidget(progress_);
        build_ = new QPushButton(tr("Save && Build"));
        build_->setObjectName("configureBuild");
        build_->setDefault(true);
        close_ = new QPushButton(tr("Close"));
        close_->setObjectName("configureClose");
        auto *buttons = new QHBoxLayout;
        buttons->addStretch();
        buttons->addWidget(build_);
        buttons->addWidget(close_);
        col->addLayout(buttons);
        connect(build_, &QPushButton::clicked, this, [this] { build(); });
        connect(close_, &QPushButton::clicked, this, &QDialog::reject);
        status_->setText(built(data_) ? tr("Built. Build again only if you want to start over.")
                                      : tr("Building takes a few minutes and needs about 4 GB of free space. The first "
                                           "time it also downloads about 70 MB."));
        check();
    }
    void reject() override {
        if (!running_)
            QDialog::reject();
    }

  private:
    struct Row {
        QString id;
        QStringList titles;
        QLineEdit *edit;
        QLabel *mark;
    };
    QString startAt(QLineEdit *edit) const {
        for (auto *e : {edit, rows_.isEmpty() ? edit : rows_.first().edit})
            if (const QFileInfo i(e->text()); !e->text().isEmpty() && i.exists())
                return i.absolutePath();
        return {};
    }
    void check() {
        bool all = true;
        for (const auto &row : rows_) {
            const auto path = row.edit->text().trimmed();
            const QFileInfo info(path);
            bool ok = false;
            QString text;
            if (path.isEmpty())
                text = {};
            else if (info.isFile())
                ok = path.endsWith(".iso", Qt::CaseInsensitive), text = ok ? QStringLiteral("✓ .iso") : QStringLiteral("✗");
            else {
                auto id = titleId(path);
                if (id.isEmpty() && info.fileName().compare("PS3_GAME", Qt::CaseInsensitive) == 0)
                    id = titleId(info.absolutePath());
                ok = row.titles.contains(id);
                text = ok ? "✓ " + id : id.isEmpty() ? tr("✗ no PS3_GAME folder in it") : tr("✗ this is %1").arg(id);
            }
            row.mark->setText(text);
            all = all && ok;
        }
        build_->setEnabled(all && !running_);
    }
    void build() {
        QJsonObject sources;
        const auto tools = QCoreApplication::applicationDirPath() + "/build-files/tools/questions";
        QStringList args{"build", "--runtime", runtime_, "--data", data_, "--tools", tools};
        for (const auto &row : rows_) {
            const auto path = QDir::fromNativeSeparators(row.edit->text().trimmed());
            sources[row.id] = path;
            args << "--source" << row.id + "=" + path;
        }
        if (!mod_["enabled"].toBool(true))
            args << "--keep-off";
        running_ = true;
        for (auto *w : controls_)
            w->setEnabled(false);
        close_->setEnabled(false);
        check();
        progress_->setValue(0);
        progress_->show();
        Result r;
        try {
            QDir().mkpath(data_);
            QSaveFile config(data_ + "/config.json");
            if (!config.open(QIODevice::WriteOnly) || config.write(QJsonDocument(QJsonObject{{"sources", sources}}).toJson()) < 0 ||
                !config.commit())
                fail(tr("Can't write %1.").arg(QDir::toNativeSeparators(config.fileName())));
            unpackTool(runtime_, mod_, data_);
            r = runTool(data_, spec_, args, [this](int n, const QString &text) {
                progress_->setValue(n);
                status_->setText(text);
            });
        } catch (const std::exception &e) {
            r.error = QString::fromUtf8(e.what());
        }
        running_ = false;
        for (auto *w : controls_)
            w->setEnabled(true);
        close_->setEnabled(true);
        progress_->hide();
        check();
        status_->setText(r.error.isEmpty() ? r.message : r.error);
        if (r.error.isEmpty())
            QMessageBox::information(this, windowTitle(), r.message);
        else
            QMessageBox::warning(this, windowTitle(), r.error);
    }

    QString runtime_;
    QJsonObject mod_, spec_;
    QString data_;
    QList<Row> rows_;
    QList<QWidget *> controls_;
    QLabel *status_ = nullptr;
    QProgressBar *progress_ = nullptr;
    QPushButton *build_ = nullptr, *close_ = nullptr;
    bool running_ = false;
};

// A small window with only a progress bar; it can't be closed half-way.
class BusyDialog final : public QDialog {
  public:
    BusyDialog(const QString &title, QWidget *parent) : QDialog(parent) {
        setWindowTitle(title);
        setMinimumWidth(420);
        auto *col = new QVBoxLayout(this);
        text = new QLabel(tr("Working…"));
        bar = new QProgressBar;
        bar->setRange(0, 100);
        col->addWidget(text);
        col->addWidget(bar);
        setModal(true);
        show();
    }
    void reject() override {}
    QLabel *text;
    QProgressBar *bar;
};

void runSwitch(const QString &runtime, const QString &data, const QJsonObject &spec, const QString &title, bool on,
               QWidget *parent) {
    Result r;
    {
        BusyDialog busy(title, parent);
        r = runTool(data, spec, {on ? "on" : "off", "--runtime", runtime, "--data", data},
                    [&busy](int n, const QString &text) {
                        busy.bar->setValue(n);
                        busy.text->setText(text);
                    });
    }
    if (!r.error.isEmpty())
        fail(r.error);
}
} // namespace

bool configurable(const QJsonObject &mod) {
    const auto spec = mod["configure"].toObject();
    return spec["format"].toInt() == 1 && !spec["folder"].toString().isEmpty() && !spec["script"].toString().isEmpty() &&
           !spec["sources"].toArray().isEmpty() && mod["language"].toString("all") == "all";
}

QString note(const QString &runtime, const QJsonObject &mod) {
    return configurable(mod) && !built(dataDir(runtime, mod["id"].toString())) ? tr("press Configure to build it") : QString();
}

void configure(const QString &runtime, const QJsonObject &mod, QWidget *parent) {
    ConfigureDialog(runtime, mod, parent).exec();
}

void setInGame(const QString &runtime, const QJsonObject &mod, bool on, QWidget *parent) {
    const auto data = dataDir(runtime, mod["id"].toString());
    const auto state = gameState(data);
    if (!configurable(mod) || (on ? state == "on" || !built(data) : state.isEmpty()))
        return;
    unpackTool(runtime, mod, data);
    runSwitch(runtime, data, mod["configure"].toObject(), mod["name"].toString(), on, parent);
}

void remove(const QString &runtime, const QJsonObject &mod, QWidget *parent) {
    if (!configurable(mod))
        return;
    setInGame(runtime, mod, false, parent);
    QDir(dataDir(runtime, mod["id"].toString())).removeRecursively();
}

void sync(const QString &runtime, QWidget *parent) {
    const QDir root(setupRoot(runtime));
    if (!root.exists())
        return;
    QStringList known;
    for (const auto &value : mods::list(runtime)) {
        const auto mod = value.toObject();
        if (!configurable(mod))
            continue;
        known << mod["id"].toString();
        setInGame(runtime, mod, mod["enabled"].toBool(), parent);
    }
    // Uninstalled elsewhere: its own copy of the builder still knows how to put the game back.
    for (const auto &id : root.entryList(QDir::Dirs | QDir::NoDotAndDotDot)) {
        const auto data = root.filePath(id);
        if (!known.contains(id) && !gameState(data).isEmpty() && QFileInfo::exists(data + "/tool/tool.py"))
            runSwitch(runtime, data, {{"script", "tool.py"}, {"setup", "setup.cmd"}}, id, false, parent);
    }
}
} // namespace studio::modsetup
