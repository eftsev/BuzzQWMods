#include "studio_patches.h"
#include <QAction>
#include <QApplication>
#include <QCheckBox>
#include <QCoreApplication>
#include <QDateTime>
#include <QDesktopServices>
#include <QDialog>
#include <QDir>
#include <QFileDialog>
#include <QFileInfo>
#include <QHBoxLayout>
#include <QJsonArray>
#include <QJsonDocument>
#include <QLabel>
#include <QMenu>
#include <QMessageBox>
#include <QPointer>
#include <QProcess>
#include <QProgressBar>
#include <QPushButton>
#include <QScrollArea>
#include <QSettings>
#include <QStandardPaths>
#include <QUrl>
#include <QVBoxLayout>

namespace studio::patches {
namespace {
QString tr(const char *text) { return QCoreApplication::translate("StudioPatches", text); }
QString studioRoot() { return QCoreApplication::applicationDirPath(); }

// Whether `command` runs Python 3 (the Microsoft Store's python.exe placeholder doesn't).
bool isPython3(const QStringList &command) {
    if (command.isEmpty())
        return false;
    QProcess p;
    p.start(command.first(), command.mid(1) + QStringList{"-c", "import sys; print(sys.version_info[0])"});
    if (!p.waitForFinished(8000)) {
        p.kill();
        p.waitForFinished(1000);
        return false;
    }
    return p.exitStatus() == QProcess::NormalExit && p.exitCode() == 0 &&
           p.readAllStandardOutput().trimmed() == "3";
}

QStringList askForPython(QWidget *parent) {
    QMessageBox::information(parent, tr("Python needed"),
                             tr("This tool is a Python script, and no Python 3 was found on this PC. Install Python 3 "
                                "from python.org (or choose an existing python.exe, e.g. BuzzToolkit's) in the next "
                                "window."));
    const auto file = QFileDialog::getOpenFileName(parent, tr("Choose python.exe"), {},
#ifdef Q_OS_WIN
                                                   tr("Python (python.exe)")
#else
                                                   {}
#endif
    );
    if (file.isEmpty())
        return {};
    if (!isPython3({file})) {
        QMessageBox::warning(parent, tr("Python needed"), tr("%1 is not Python 3.").arg(QDir::toNativeSeparators(file)));
        return {};
    }
    QSettings().setValue("studioPatches/python", file);
    return {file};
}

struct Item {
    QString id, label, note;
    bool checked = false;
};

class ToolDialog final : public QDialog {
  public:
    ToolDialog(const Tool &tool, QStringList python, Host host, QWidget *parent)
        : QDialog(parent), tool_(tool), python_(std::move(python)), host_(std::move(host)) {
        const auto &s = tool_.spec;
        setObjectName("studioTool_" + tool_.patchId);
        setWindowTitle(s.value("title").toString(tool_.patchName));
        resize(620, s.value("list").toBool() ? 520 : 260);
        auto *layout = new QVBoxLayout(this);
        if (const auto intro = s.value("intro").toString(); !intro.isEmpty()) {
            auto *label = new QLabel(intro);
            label->setWordWrap(true);
            layout->addWidget(label);
        }
        if (s.value("list").toBool()) {
            if (const auto heading = s.value("listHeading").toString(); !heading.isEmpty())
                layout->addWidget(new QLabel(QStringLiteral("<b>%1</b>").arg(heading.toHtmlEscaped())));
            auto *scroll = new QScrollArea;
            scroll->setWidgetResizable(true);
            auto *list = new QWidget;
            auto *rows = new QVBoxLayout(list);
            QString error;
            const auto items = loadItems(error);
            for (const auto &item : items) {
                auto *box = new QCheckBox(item.label);
                box->setObjectName("toolItem_" + item.id);
                box->setChecked(item.checked);
                box->setProperty("itemId", item.id);
                rows->addWidget(box);
                if (!item.note.isEmpty()) {
                    auto *note = new QLabel(item.note);
                    note->setWordWrap(true);
                    note->setIndent(24);
                    note->setStyleSheet(QStringLiteral("color: palette(mid);"));
                    rows->addWidget(note);
                }
                boxes_ << box;
                connect(box, &QCheckBox::toggled, this, [this] { updateButton(); });
            }
            if (items.isEmpty()) {
                auto *none = new QLabel(!error.isEmpty() ? error : s.value("empty").toString(tr("Nothing to choose.")));
                none->setWordWrap(true);
                rows->addWidget(none);
            }
            rows->addStretch();
            scroll->setWidget(list);
            layout->addWidget(scroll, 1);
        } else {
            layout->addStretch();
        }
        progress_ = new QProgressBar;
        progress_->setRange(0, 100);
        progress_->setVisible(false);
        layout->addWidget(progress_);
        status_ = new QLabel;
        status_->setWordWrap(true);
        status_->setVisible(false);
        layout->addWidget(status_);
        auto *buttons = new QHBoxLayout;
        buttons->addStretch();
        run_ = new QPushButton(s.value("button").toString(tr("Run")));
        run_->setObjectName("studioToolRun");
        run_->setDefault(true);
        close_ = new QPushButton(tr("Close"));
        buttons->addWidget(run_);
        buttons->addWidget(close_);
        layout->addLayout(buttons);
        connect(run_, &QPushButton::clicked, this, [this] { start(); });
        connect(close_, &QPushButton::clicked, this, &QDialog::reject);
        updateButton();
    }

    void reject() override {
        if (process_ && process_->state() != QProcess::NotRunning)
            return; // the tool can't be stopped half-way
        QDialog::reject();
    }

  private:
    QString script() const { return QDir(tool_.folder).filePath(tool_.spec.value("script").toString()); }
    QStringList baseArgs() const {
        return python_.mid(1) + QStringList{"-I", "-X", "utf8", script()};
    }
    bool usesProject() const { return tool_.spec.value("project").toBool(); }
    QString projectPath() const {
        return usesProject() && host_.projectPath ? host_.projectPath() : QString();
    }
    QStringList projectArgs() const {
        const auto path = projectPath();
        return path.isEmpty() ? QStringList{} : QStringList{"--project", QDir::toNativeSeparators(path)};
    }
    // Whether the tool's "done" asks for the open pack to be read again.
    bool reloadAsked(const QString &open) const {
        const auto reload = done_.value("reload");
        if (reload.isBool())
            return reload.toBool();
        const auto mine = QFileInfo(open).absoluteFilePath();
        for (const auto &v : reload.toArray())
            if (QFileInfo(v.toString()).absoluteFilePath().compare(mine, Qt::CaseInsensitive) == 0)
                return true;
        return false;
    }

    QVector<Item> loadItems(QString &error) {
        QApplication::setOverrideCursor(Qt::WaitCursor);
        QProcess p;
        p.start(python_.first(), baseArgs() + QStringList{"--list", "--root", studioRoot()} + projectArgs());
        const bool finished = p.waitForFinished(120000);
        QApplication::restoreOverrideCursor();
        QVector<Item> out;
        if (!finished) {
            p.kill();
            error = tr("The tool didn't answer.");
            return out;
        }
        const auto doc = QJsonDocument::fromJson(p.readAllStandardOutput().trimmed().split('\n').last()).object();
        if (doc.contains("error") || !doc.contains("items")) {
            error = doc.value("error").toString(tr("The tool failed: %1")
                                                   .arg(QString::fromLocal8Bit(p.readAllStandardError()).trimmed()));
            return out;
        }
        for (const auto &v : doc.value("items").toArray()) {
            const auto o = v.toObject();
            out << Item{o.value("id").toString(), o.value("label").toString(), o.value("note").toString(),
                        o.value("checked").toBool()};
        }
        return out;
    }

    QStringList chosen() const {
        QStringList ids;
        for (auto *box : boxes_)
            if (box->isChecked())
                ids << box->property("itemId").toString();
        return ids;
    }
    bool running() const { return process_ && process_->state() != QProcess::NotRunning; }
    void updateButton() {
        run_->setEnabled(!running() && (!tool_.spec.value("list").toBool() || !chosen().isEmpty()));
    }

    void start() {
        if (usesProject() && host_.saveProject && !host_.saveProject()) {
            QMessageBox::warning(this, windowTitle(), tr("Save the open pack first, then run the tool again."));
            return;
        }
        ranOn_ = projectPath();
        QStringList args = baseArgs() + QStringList{"--run", "--root", studioRoot()} + projectArgs();
        const auto save = tool_.spec.value("save").toObject();
        if (!save.isEmpty()) {
            QSettings settings;
            const QString key = "studioPatches/" + tool_.patchId + "/lastOutput";
            QString suggested = settings.value(key).toString();
            if (suggested.isEmpty())
                suggested = QDir(QStandardPaths::writableLocation(QStandardPaths::DocumentsLocation))
                                .filePath(save.value("suggest").toString());
            QString path = QFileDialog::getSaveFileName(this, save.value("caption").toString(tr("Save as")), suggested,
                                                        save.value("filter").toString());
            if (path.isEmpty())
                return;
            const auto suffix = QFileInfo(save.value("suggest").toString()).suffix();
            if (!suffix.isEmpty() && QFileInfo(path).suffix().compare(suffix, Qt::CaseInsensitive) != 0)
                path += '.' + suffix;
            settings.setValue(key, path);
            args << "--output" << QDir::toNativeSeparators(path);
        }
        if (tool_.spec.value("list").toBool())
            args << "--items" << chosen().join(',');
        for (auto *box : boxes_)
            box->setEnabled(false);
        close_->setEnabled(false);
        progress_->setValue(0);
        progress_->setVisible(true);
        status_->setText(tr("Working…"));
        status_->setVisible(true);
        done_ = {};
        error_.clear();
        buffer_.clear();
        process_ = new QProcess(this);
        connect(process_, &QProcess::readyReadStandardOutput, this, [this] { readOutput(); });
        connect(process_, &QProcess::finished, this, [this] { finished(); });
        connect(process_, &QProcess::errorOccurred, this, [this](QProcess::ProcessError e) {
            if (e == QProcess::FailedToStart)
                finished();
        });
        process_->start(python_.first(), args);
        updateButton();
    }

    void readOutput() {
        buffer_ += process_->readAllStandardOutput();
        for (qsizetype nl; (nl = buffer_.indexOf('\n')) >= 0;) {
            const auto line = buffer_.left(nl).trimmed();
            buffer_.remove(0, nl + 1);
            const auto o = QJsonDocument::fromJson(line).object();
            if (o.contains("progress")) {
                progress_->setValue(o.value("progress").toInt());
                status_->setText(o.value("text").toString());
            } else if (o.contains("error")) {
                error_ = o.value("error").toString();
            } else if (o.value("done").toBool()) {
                done_ = o;
            }
        }
    }

    void finished() {
        if (!process_ || finishing_)
            return;
        finishing_ = true;
        readOutput();
        const auto stderrText = QString::fromLocal8Bit(process_->readAllStandardError()).trimmed();
        const bool started = process_->error() != QProcess::FailedToStart;
        process_->deleteLater();
        process_ = nullptr;
        finishing_ = false;
        for (auto *box : boxes_)
            box->setEnabled(true);
        close_->setEnabled(true);
        progress_->setVisible(false);
        updateButton();
        if (done_.isEmpty()) {
            status_->setText(tr("The tool stopped without finishing."));
            QString message = error_;
            if (message.isEmpty())
                message = started ? tr("The tool stopped unexpectedly.\n\n%1").arg(stderrText.right(2000))
                                  : tr("Python could not be started.");
            QMessageBox::warning(this, windowTitle(), message);
            return;
        }
        status_->setText(tr("Done."));
        if (!ranOn_.isEmpty() && host_.reloadProject && projectPath() == ranOn_ && reloadAsked(ranOn_))
            host_.reloadProject();
        QMessageBox box(QMessageBox::Information, windowTitle(), done_.value("message").toString(tr("Done.")),
                        QMessageBox::Ok, this);
        const QString folder = done_.value("folder").toString();
        QAbstractButton *open = folder.isEmpty() ? nullptr : box.addButton(tr("Open folder"), QMessageBox::ActionRole);
        box.exec();
        if (open && box.clickedButton() == open)
            QDesktopServices::openUrl(QUrl::fromLocalFile(folder));
    }

    Tool tool_;
    QStringList python_;
    QList<QCheckBox *> boxes_;
    QProgressBar *progress_ = nullptr;
    QLabel *status_ = nullptr;
    QPushButton *run_ = nullptr, *close_ = nullptr;
    Host host_;
    QString ranOn_;
    QPointer<QProcess> process_;
    QByteArray buffer_;
    QJsonObject done_;
    QString error_;
    bool finishing_ = false;
};

void openTool(const Tool &tool, const Host &host, QWidget *parent) {
    if (!QFileInfo::exists(QDir(tool.folder).filePath(tool.spec.value("script").toString()))) {
        QMessageBox::warning(parent, tool.patchName,
                             tr("The tool's script is missing from %1. Copy the patch's folder again.")
                                 .arg(QDir::toNativeSeparators(tool.folder)));
        return;
    }
    QApplication::setOverrideCursor(Qt::WaitCursor);
    QStringList python = pythonCommand();
    QApplication::restoreOverrideCursor();
    if (python.isEmpty())
        python = askForPython(parent);
    if (python.isEmpty())
        return;
    ToolDialog dialog(tool, python, host, parent);
    dialog.exec();
}
} // namespace

bool on(const QString &id) {
    if (const auto forced = qEnvironmentVariable("BUZZ_STUDIO_PATCHES"); !forced.isNull())
        return forced.split(QLatin1Char(','), Qt::SkipEmptyParts).contains(id);
    // Only the UI thread asks, so the cache needs no lock.
    static QDateTime stamp;
    static qint64 size = -1;
    static QStringList enabled;
    const QFileInfo info(QDir(studioRoot()).filePath("patches/patches.json"));
    const auto now = info.exists() ? info.lastModified() : QDateTime();
    const qint64 nowSize = info.exists() ? info.size() : -1;
    if (now != stamp || nowSize != size) {
        stamp = now;
        size = nowSize;
        enabled.clear();
        QFile file(info.filePath());
        if (file.open(QIODevice::ReadOnly))
            for (const auto &value : QJsonDocument::fromJson(file.readAll()).object().value("enabled").toArray())
                enabled << value.toString();
    }
    return enabled.contains(id);
}

QVector<Tool> findTools(const QString &root) {
    QVector<Tool> out;
    const QDir patches(QDir(root).filePath("patches"));
    for (const auto &folder : patches.entryList(QDir::Dirs | QDir::NoDotAndDotDot, QDir::Name)) {
        QFile f(patches.filePath(folder + "/patch.json"));
        if (!f.open(QIODevice::ReadOnly))
            continue;
        const auto json = QJsonDocument::fromJson(f.readAll()).object();
        const auto spec = json.value("studioTool").toObject();
        const auto id = json.value("id").toString();
        if (id.isEmpty() || spec.value("menu").toString().isEmpty() || spec.value("script").toString().isEmpty())
            continue;
        out << Tool{id, json.value("name").toString(id), patches.filePath(folder), spec};
    }
    return out;
}

QStringList pythonCommand() {
    static QStringList cached;
    if (!cached.isEmpty() && isPython3(cached))
        return cached;
    QList<QStringList> candidates;
    QSettings settings;
    for (const auto *key : {"studioPatches/python", "hostVoice/python"})
        if (const auto p = settings.value(key).toString(); !p.isEmpty())
            candidates << QStringList{p};
#ifdef Q_OS_WIN
    if (const auto py = QStandardPaths::findExecutable("py"); !py.isEmpty())
        candidates << QStringList{py, "-3"};
#endif
    for (const auto *name : {"python", "python3"})
        if (const auto p = QStandardPaths::findExecutable(name); !p.isEmpty())
            candidates << QStringList{p};
    for (const auto &c : candidates)
        if (isPython3(c))
            return cached = c;
    return {};
}

void installMenu(QMenu *menu, QAction *before, QWidget *parent, Host host) {
    auto *added = new QList<QPointer<QAction>>;
    QObject::connect(menu, &QObject::destroyed, menu, [added] { delete added; });
    QObject::connect(menu, &QMenu::aboutToShow, menu, [menu, before, parent, added, host] {
        for (const auto &a : *added)
            delete a.data();
        added->clear();
        for (const auto &tool : findTools(studioRoot())) {
            if (!on(tool.patchId))
                continue;
            auto *action = new QAction(tool.spec.value("menu").toString(), menu);
            action->setObjectName("studioTool_" + tool.patchId);
            QObject::connect(action, &QAction::triggered, parent, [tool, host, parent] { openTool(tool, host, parent); });
            menu->insertAction(before, action);
            added->append(action);
        }
    });
}

} // namespace studio::patches
