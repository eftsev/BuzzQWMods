    // Studio patches (patches/<folder>/patch.json, switched in patches/patches.json).
    static void writeText(const QString &path, const QByteArray &text) {
        QVERIFY(QDir().mkpath(QFileInfo(path).absolutePath()));
        QFile file(path);
        QVERIFY(file.open(QIODevice::WriteOnly));
        QCOMPARE(file.write(text), qint64(text.size()));
    }
    static void refreshMenu(MainWindow &window) {
        auto *entry = window.findChild<QAction *>("openStudioPatches");
        QVERIFY(entry);
        for (auto *object : entry->associatedObjects())
            if (auto *menu = qobject_cast<QMenu *>(object))
                emit menu->aboutToShow();
    }
    void patchToolIsInTheMenuOnlyWhileThePatchIsOn() {
        const QDir root(QCoreApplication::applicationDirPath() + "/patches");
        QVERIFY2(!root.exists(), "left over from an earlier run");
        const auto clean = qScopeGuard([&] { QDir(root).removeRecursively(); });
        Localization localization(nullptr, "en");
        StudioController controller;
        controller.newProject(true, "pl");
        MainWindow window(controller, localization);
        refreshMenu(window); // no patches folder: Studio as released
        QVERIFY(!window.findChild<QAction *>("studioTool_test-tool"));
        writeText(root.filePath("Test Tool/patch.json"),
                  R"({"id": "test-tool", "name": "Test Tool", "studioTool": {"menu": "Test tool…", "script": "tool.py"}})");
        refreshMenu(window);
        QVERIFY(!window.findChild<QAction *>("studioTool_test-tool"));
        writeText(root.filePath("patches.json"), R"({"format": 1, "enabled": ["test-tool"]})");
        refreshMenu(window);
        auto *entry = window.findChild<QAction *>("studioTool_test-tool");
        QVERIFY(entry);
        QCOMPARE(entry->text(), QString("Test tool…"));
        writeText(root.filePath("patches.json"), R"({"format": 1, "enabled": []})");
        refreshMenu(window);
        QVERIFY(!window.findChild<QAction *>("studioTool_test-tool"));
    }
    void projectPatchToolSavesAndReloadsTheOpenPack() {
        if (studio::patches::pythonCommand().isEmpty())
            QSKIP("No Python 3 on this computer.");
        const QDir root(QCoreApplication::applicationDirPath() + "/patches");
        QVERIFY2(!root.exists(), "left over from an earlier run");
        const auto clean = qScopeGuard([&] { QDir(root).removeRecursively(); });
        writeText(root.filePath("Test Tool/patch.json"),
                  R"({"id": "test-tool", "name": "Test Tool",
                      "studioTool": {"menu": "Test tool…", "script": "tool.py", "list": true, "project": true}})");
        // Marks the text of every question, only if Studio saved the unsaved edit first.
        writeText(root.filePath("Test Tool/tool.py"), R"(import json, sys
a = sys.argv
if "--list" in a:
    print(json.dumps({"items": [{"id": "x", "label": "All", "checked": True}]}))
else:
    path = a[a.index("--project") + 1]
    pack = json.load(open(path, encoding="utf-8"))
    if not any("EDITED" in q["question"] for q in pack["questions"]):
        print(json.dumps({"error": "not saved"})); sys.exit(1)
    for q in pack["questions"]:
        q["question"] += " BY TOOL"
    json.dump(pack, open(path, "w", encoding="utf-8"))
    print(json.dumps({"progress": 50, "text": "half"}))
    print(json.dumps({"done": True, "message": "ok", "reload": [path]}))
)");
        writeText(root.filePath("patches.json"), R"({"enabled": ["test-tool"]})");
        QTemporaryDir folder;
        Localization localization(nullptr, "en");
        StudioController controller;
        controller.newProject(true, "pl");
        QVERIFY(controller.totalCount() >= 2);
        const auto pack = QUrl::fromLocalFile(folder.filePath("p.buzz.json"));
        QVERIFY(controller.saveFile(pack));
        MainWindow window(controller, localization);
        window.show();
        QStringList ids;
        for (const auto &q : QJsonDocument::fromJson([&] {
                 QFile f(pack.toLocalFile());
                 return f.open(QIODevice::ReadOnly) ? f.readAll() : QByteArray();
             }()).object()["questions"].toArray())
            ids << q.toObject()["id"].toString();
        controller.select(ids.at(1));
        auto *text = find<QPlainTextEdit>(window, "questionText");
        QVERIFY(text);
        text->setPlainText("EDITED question");
        refreshMenu(window);
        auto *entry = window.findChild<QAction *>("studioTool_test-tool");
        QVERIFY(entry);
        QString message;
        bool ran = false;
        QTimer driver;
        connect(&driver, &QTimer::timeout, &window, [&] {
            auto *modal = QApplication::activeModalWidget();
            if (auto *box = qobject_cast<QMessageBox *>(modal)) {
                message = box->text();
                box->accept();
            } else if (modal && modal->objectName() == "studioTool_test-tool") {
                if (!ran) {
                    ran = true;
                    modal->findChild<QPushButton *>("studioToolRun")->click();
                } else if (!message.isEmpty()) {
                    static_cast<QDialog *>(modal)->reject();
                }
            }
        });
        driver.start(50);
        entry->trigger(); // returns when the tool's window is closed
        driver.stop();
        QCOMPARE(message, QString("ok"));
        QTRY_COMPARE(controller.current().value("question").toString(), QString("EDITED question BY TOOL"));
        QCOMPARE(controller.current().value("id").toString(), ids.at(1));
        QVERIFY(!controller.dirty());
    }
    // Mods built from the player's own games: button in the Mods window, folder checks, on/off/remove.
    void modWithConfigure() {
        const auto real = qEnvironmentVariable("MODSETUP_RUNTIME"); // a throwaway prepared game: does it all for real
        QTemporaryDir temp;
        const auto runtime = real.isEmpty() ? temp.filePath("runtime") : real;
        QVERIFY(QDir().mkpath(runtime + "/dev_hdd0"));
        auto mod = qEnvironmentVariable("MODSETUP_MOD");
        if (real.isEmpty()) {
            mod = temp.filePath("mod");
            writeText(mod + "/manifest.json", R"({"apiVersion": 4, "id": "test.setup", "name": "Setup test", "version": "1.0.0",
                "type": "frontend", "entry": "scripts/init.lua", "language": "all",
                "configure": {"format": 1, "folder": "builder", "setup": "setup.cmd", "script": "tool.py", "intro": "Intro",
                              "sources": [{"id": "umq", "label": "A game", "region": "Europe", "titleIds": ["BCES00831"]}]}})");
            writeText(mod + "/scripts/init.lua", "Buzz.on('frontend.boot', function() end)");
            writeText(mod + "/builder/tool.py", "print()");
        }
        studio::mods::install(runtime, mod);
        QJsonObject info;
        for (const auto &v : studio::mods::list(runtime))
            if (v.toObject().contains("configure")) info = v.toObject();
        const auto id = info["id"].toString();
        QVERIFY(studio::modsetup::configurable(info));
        QVERIFY(!studio::modsetup::note(runtime, info).isEmpty() || !real.isEmpty());

        Localization localization(nullptr, "en");
        StudioController controller;
        MainWindow window(controller, localization);
        window.show();
        QAction *open = nullptr;
        refreshMenu(window);
        for (auto *a : window.findChildren<QAction *>())
            if (a->text() == "Mods…") open = a;
        QVERIFY(open);
        open->trigger();
        auto *path = window.findChild<QLineEdit *>("modsRuntime");
        QVERIFY(path);
        path->setText(runtime);
        auto *dialog = path->window();
        QTest::qWait(300); // the list is filled again once after opening
        auto *button = dialog->findChild<QPushButton *>("configure_" + id);
        QVERIFY(button);
        const auto shots = qEnvironmentVariable("MODSETUP_SHOTS");
        if (!shots.isEmpty()) dialog->grab().save(shots + "/mods.png");

        const auto sources = qEnvironmentVariable("MODSETUP_SOURCES").split('|', Qt::SkipEmptyParts);
        QString message;
        bool checked = false, clicked = false;
        QTimer driver;
        connect(&driver, &QTimer::timeout, &window, [&] {
            auto *modal = QApplication::activeModalWidget();
            if (auto *box = qobject_cast<QMessageBox *>(modal)) {
                message = box->text();
                if (auto *yes = box->button(QMessageBox::Yes)) yes->click();
                else box->accept();
            } else if (modal && modal->objectName() == "configureMod" && !clicked) {
                auto *build = modal->findChild<QPushButton *>("configureBuild");
                clicked = true;
                if (real.isEmpty()) {
                    auto *edit = modal->findChild<QLineEdit *>("source_umq");
                    edit->setText(temp.path());
                    checked = !build->isEnabled();
                    static_cast<QDialog *>(modal)->reject();
                    return;
                }
                const QStringList ids{"umq", "qtv_eu", "qtv_us"};
                for (int i = 0; i < 3; ++i)
                    modal->findChild<QLineEdit *>("source_" + ids[i])->setText(sources.value(i));
                checked = build->isEnabled();
                modal->grab().save(shots + "/configure.png");
                QTimer::singleShot(40000, modal, [modal, shots] { modal->grab().save(shots + "/building.png"); });
                QTimer::singleShot(0, build, &QPushButton::click); // not from here: this timer must go on
            } else if (modal && modal->objectName() == "configureMod" && !message.isEmpty()) {
                static_cast<QDialog *>(modal)->reject();
            }
        });
        driver.start(100);
        button->click();
        QTRY_VERIFY_WITH_TIMEOUT(clicked && (!QApplication::activeModalWidget() || QApplication::activeModalWidget() == dialog),
                                 600000);
        QVERIFY(checked);
        if (!real.isEmpty()) {
            qInfo().noquote() << "BUILD:" << message;
            const auto state = [&] {
                QFile f(runtime + "/mod-setup/" + id + "/state.json");
                return f.open(QIODevice::ReadOnly) ? QJsonDocument::fromJson(f.readAll())["status"].toString() : QString();
            };
            QCOMPARE(state(), QString("on"));
            QTest::qWait(300);
            dialog->grab().save(shots + "/after.png");
            const auto now = [&] {
                for (const auto &v : studio::mods::list(runtime))
                    if (v.toObject()["id"] == id) return v.toObject();
                return QJsonObject();
            };
            studio::modsetup::setInGame(runtime, now(), false, dialog);
            studio::mods::enable(runtime, id, false);
            QCOMPARE(state(), QString());
            studio::mods::enable(runtime, id, true);
            studio::modsetup::sync(runtime, dialog); // switched on elsewhere
            QCOMPARE(state(), QString("on"));
        }
        driver.stop();
        dialog->close();
        if (real.isEmpty()) {
            studio::modsetup::remove(runtime, info, &window);
            studio::mods::uninstall(runtime, id);
            QVERIFY(studio::mods::list(runtime).isEmpty());
        }
    }
