    void questionTopicsInTheEditorAndInTheirWindow() {
        // Patch question-topics.
        const auto old = qgetenv("BUZZ_STUDIO_PATCHES");
        const auto restore = qScopeGuard([old] {
            old.isNull() ? qunsetenv("BUZZ_STUDIO_PATCHES") : qputenv("BUZZ_STUDIO_PATCHES", old);
        });
        QTemporaryDir temp;
        auto document = studio::exampleDocument();
        QVERIFY(document.questions.size() >= 3);
        document.questions.resize(3);
        for (int i = 0; i < 3; ++i) {
            document.questions[i].id = QString("q%1").arg(i);
            document.questions[i].text = QString("Question %1").arg(i);
            document.questions[i].topic = i == 0 ? "Rivers" : "";
            document.questions[i].extra.remove("round_type");
        }
        auto country = document.questions[0];
        country.id = "globe";
        country.topic = "Greece";
        country.extra["round_type"] = "Globetrotter";
        document.questions << country;
        const auto path = temp.filePath("topics.buzz.json");
        QString error;
        QVERIFY2(studio::saveDocument(document, path, &error), qPrintable(error));

        qputenv("BUZZ_STUDIO_PATCHES", "");
        Localization localization(nullptr, "en");
        StudioController controller;
        controller.openFile(QUrl::fromLocalFile(path));
        QTRY_VERIFY(!controller.busy());
        MainWindow window(controller, localization);
        window.resize(1400, 900);
        window.show();
        QVERIFY(QTest::qWaitForWindowExposed(&window));
        controller.select("q0");
        auto *box = window.findChild<QLineEdit *>("questionTopic");
        auto *action = window.findChild<QAction *>("questionTopics");
        QVERIFY(box && action);
        QVERIFY(!box->isVisible()); // off: Studio as released
        refreshMenu(window);
        QVERIFY(!action->isVisible());

        qputenv("BUZZ_STUDIO_PATCHES", "question-topics");
        refreshMenu(window);
        QVERIFY(action->isVisible());
        controller.select("q1");
        controller.select("q0");
        QVERIFY(box->isVisible());
        QCOMPARE(box->text(), QString("Rivers"));
        QTest::qWait(100);
        window.grab().save(QDir::temp().filePath("question-topics-editor.png"));
        const auto topic = [&](int i) { return controller.document().questions[i].topic; };
        // Typing in the editor; also when another question is opened right away.
        controller.select("q1");
        QCOMPARE(box->text(), QString());
        box->setFocus();
        QTest::keyClicks(box, "Capitals ");
        QTest::keyClick(box, Qt::Key_Return);
        QCOMPARE(topic(1), QString("Capitals"));
        controller.undo();
        QCOMPARE(topic(1), QString());
        QCOMPARE(box->text(), QString());
        // Globetrotter's topic is the place: its own box, not this one.
        controller.select("globe");
        QVERIFY(!box->isVisible());

        controller.select("q0");
        action->trigger();
        auto *dialog = window.findChild<QDialog *>("questionTopicsDialog");
        QVERIFY(dialog);
        auto *table = dialog->findChild<QTableWidget *>("topicsTable");
        auto *missing = dialog->findChild<QCheckBox *>("topicsMissing");
        auto *many = dialog->findChild<QLineEdit *>("topicsMany");
        QCOMPARE(table->rowCount(), 3); // not Globetrotter's
        const auto shown = [&] {
            int n = 0;
            for (int row = 0; row < table->rowCount(); ++row) n += !table->isRowHidden(row);
            return n;
        };
        missing->setChecked(true);
        QCOMPARE(shown(), 2);
        // A topic in the table; Enter opens the next one, and the row stays although it has a topic now.
        table->editItem(table->item(1, 3));
        auto *editor = table->findChild<QLineEdit *>();
        QVERIFY(editor);
        QTest::keyClicks(editor, "Lakes");
        QTest::keyClick(editor, Qt::Key_Return);
        QTRY_COMPARE(topic(1), QString("Lakes")); // Qt stores a cell after the key press
        QCOMPARE(shown(), 2);
        QTRY_COMPARE(table->currentRow(), 2);
        QTRY_VERIFY(table->findChild<QLineEdit *>());
        for (auto *open : table->findChildren<QLineEdit *>()) QTest::keyClick(open, Qt::Key_Escape);
        // Several at once is one step.
        missing->setChecked(false);
        table->selectAll();
        many->setText("Geography");
        dialog->findChild<QPushButton *>("topicsApply")->click();
        QCOMPARE(topic(0), QString("Geography"));
        QCOMPARE(topic(2), QString("Geography"));
        QCOMPARE(topic(3), QString("Greece"));
        dialog->grab().save(QDir::temp().filePath("question-topics-window.png"));
        dialog->findChild<QPushButton *>("topicsUndo")->click();
        QCOMPARE(topic(0), QString("Rivers"));
        QCOMPARE(topic(1), QString("Lakes"));
        QCOMPARE(topic(2), QString());
        QCOMPARE(table->item(0, 3)->text(), QString("Rivers"));
        // Hidden questions are never changed.
        dialog->findChild<QLineEdit *>("topicsSearch")->setText("Question 2");
        QCOMPARE(shown(), 1);
        table->selectAll();
        dialog->findChild<QPushButton *>("topicsNames")->click();
        QCOMPARE(topic(0), QString("Rivers"));
        QCOMPARE(topic(2), studio::topics::categoryName(controller.document(), controller.document().questions[2]));
        QVERIFY(!topic(2).isEmpty());
        dialog->close();

        // Saved with the project.
        QVERIFY(controller.saveFile());
        QTRY_VERIFY(!controller.busy());
        const auto again = studio::loadDocument(path);
        QVERIFY(again.ok());
        QCOMPARE(again.document.questions[1].topic, QString("Lakes"));
    }
