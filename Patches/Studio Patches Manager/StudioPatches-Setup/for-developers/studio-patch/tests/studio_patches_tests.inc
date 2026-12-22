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
