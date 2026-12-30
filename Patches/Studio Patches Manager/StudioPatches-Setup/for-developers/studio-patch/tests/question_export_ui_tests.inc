    void ticksQuestionsWithCheckboxes() {
        // Patch question-export.
        const auto old = qgetenv("BUZZ_STUDIO_PATCHES");
        const auto restore = qScopeGuard([old] {
            old.isNull() ? qunsetenv("BUZZ_STUDIO_PATCHES") : qputenv("BUZZ_STUDIO_PATCHES", old);
        });
        qputenv("BUZZ_STUDIO_PATCHES", "question-export");
        Localization localization(nullptr, "en");
        StudioController controller;
        controller.newProject(true);
        const int total = controller.totalCount();
        QVERIFY(controller.visibleCount() >= 2);
        MainWindow window(controller, localization);
        window.resize(1400, 900);
        window.show();
        QVERIFY(QTest::qWaitForWindowExposed(&window));
        auto *list = window.findChild<QListView *>("questionList");
        auto *row = window.findChild<QWidget *>("tickRow");
        QVERIFY(list && row && row->isVisible());
        auto *all = window.findChild<QPushButton *>("tickAll");
        auto *none = window.findChild<QPushButton *>("tickNone");
        QPushButton *exportButton = nullptr, *deleteButton = nullptr;
        for (auto *b : row->findChildren<QPushButton *>()) {
            if (b->text() == "Export selected…") exportButton = b;
            if (b->text() == "Delete selected…") deleteButton = b;
        }
        QVERIFY(all && none && exportButton && deleteButton);
        QVERIFY(!exportButton->isEnabled() && !deleteButton->isEnabled());
        const auto first = list->model()->index(0, 0), second = list->model()->index(1, 0);
        const auto box = [list](const QModelIndex &i) {
            return QPoint(list->visualRect(i).left() + 24, list->visualRect(i).center().y());
        };
        const auto opened = controller.current()["id"].toString();
        // A click on the box ticks the question and does not open it.
        QTest::mouseClick(list->viewport(), Qt::LeftButton, {}, box(second));
        QVERIFY(exportButton->isEnabled() && deleteButton->isEnabled());
        QCOMPARE(controller.current()["id"].toString(), opened);
        window.grab().save(QDir::temp().filePath("question-export-window.png"));
        // A click on the card opens it as before.
        QTest::mouseClick(list->viewport(), Qt::LeftButton, {}, list->visualRect(first).center());
        QCOMPARE(controller.current()["id"].toString(), first.data(QuestionModel::Uid).toString());
        none->click();
        QVERIFY(!deleteButton->isEnabled());
        // Delete asks first: Cancel keeps everything, Delete is one undoable step.
        const auto answer = [&window](const QString &text) {
            QTimer::singleShot(0, &window, [text] {
                auto *asking = qobject_cast<QMessageBox *>(QApplication::activeModalWidget());
                QVERIFY(asking);
                for (auto *b : asking->buttons())
                    if (b->text() == text)
                        return b->click();
                asking->reject();
                QFAIL("button not found");
            });
        };
        QTest::mouseClick(list->viewport(), Qt::LeftButton, {}, box(second));
        answer("Cancel");
        deleteButton->click();
        QCOMPARE(controller.totalCount(), total);
        answer("Delete");
        deleteButton->click();
        QCOMPARE(controller.totalCount(), total - 1);
        QVERIFY(!deleteButton->isEnabled());
        controller.undo();
        QCOMPARE(controller.totalCount(), total);
        QVERIFY(!deleteButton->isEnabled()); // brought back, not ticked
        all->click();
        QVERIFY(exportButton->isEnabled());
        // A different project never inherits the ticks, even with the same question ids.
        QTemporaryDir temp;
        QVERIFY(temp.isValid());
        QVERIFY(controller.saveFile(QUrl::fromLocalFile(temp.filePath("one.buzz.json"))));
        QVERIFY(exportButton->isEnabled()); // a first save keeps them
        QVERIFY(QFile::copy(temp.filePath("one.buzz.json"), temp.filePath("two.buzz.json")));
        controller.openFile(QUrl::fromLocalFile(temp.filePath("two.buzz.json")));
        QTRY_VERIFY(!controller.busy());
        QTRY_VERIFY(!exportButton->isEnabled());
        // Off: no boxes, and clicks there open questions.
        qputenv("BUZZ_STUDIO_PATCHES", "");
        QEvent activate(QEvent::ActivationChange);
        QApplication::sendEvent(&window, &activate);
        QVERIFY(!row->isVisible());
        const auto other = list->model()->index(1, 0);
        QTest::mouseClick(list->viewport(), Qt::LeftButton, {}, box(other));
        QCOMPARE(controller.current()["id"].toString(), other.data(QuestionModel::Uid).toString());
    }
