    void selectedQuestionsExportWithTheirCategoriesAndMediaAndImportIntoAnotherProject() {
        // Patch question-export.
        QTemporaryDir temp;
        QVERIFY(temp.isValid());
        auto document = studio::exampleDocument();
        QVERIFY(document.questions.size() >= 3);
        document.questions.resize(3);
        for (int i = 0; i < 3; ++i)
            document.questions[i].id = QString("q%1").arg(i);
        QFile picture(temp.filePath("picture.png"));
        QVERIFY(picture.open(QIODevice::WriteOnly));
        picture.write("not really a png");
        picture.close();
        document.questions[1].image = picture.fileName();
        const auto sourcePath = temp.filePath("source/source.buzz.json");
        QVERIFY(QDir().mkpath(temp.filePath("source")));
        QString error;
        QVERIFY2(studio::saveDocument(document, sourcePath, &error), qPrintable(error));

        StudioController c;
        c.openFile(QUrl::fromLocalFile(sourcePath));
        QTRY_VERIFY(!c.busy());
        c.select("q1");
        const int subject = c.addPackSubject({{"pl", "Wybrany temat"}, {"en", "Chosen topic"}});
        QVERIFY(subject > 0);
        const int child = c.packCategories().last().toMap()["id"].toInt();
        c.updateCurrent({{"subject", subject}, {"category", child}});
        c.addPackSubject({{"pl", "Nieużywany"}, {"en", "Unused"}});
        QVERIFY(c.document().categories.size() >= 3);

        const auto exportPath = temp.filePath("out/picked.buzz.json");
        QVERIFY(QDir().mkpath(temp.filePath("out")));
        QCOMPARE(c.exportQuestions({"q1", "q2", "missing"}, QUrl::fromLocalFile(exportPath)), 2);
        QCOMPARE(c.exportQuestions({}, QUrl::fromLocalFile(exportPath)), 0);
        QCOMPARE(c.totalCount(), 3); // the open project is not changed

        // Delete selected: one undoable step; unknown ids are ignored.
        c.select("q2");
        QCOMPARE(c.deleteQuestions({"q0", "q2", "missing"}), 2);
        QCOMPARE(c.totalCount(), 1);
        QCOMPARE(c.current()["id"].toString(), QString("q1"));
        QCOMPARE(c.deleteQuestions({"missing"}), 0);
        c.undo();
        QCOMPARE(c.totalCount(), 3);
        QCOMPARE(c.current()["id"].toString(), QString("q2"));
        QCOMPARE(c.document().questions[2].id, QString("q2"));
        c.redo();
        QCOMPARE(c.totalCount(), 1);
        c.undo();

        const auto exported = studio::loadDocument(exportPath);
        QVERIFY2(exported.ok(), qPrintable(exported.error));
        QCOMPARE(exported.document.questions.size(), 2);
        QCOMPARE(exported.document.questions[0].id, QString("q1"));
        QCOMPARE(exported.document.categories.size(), 2); // the used subject and subcategory, not "Unused"
        QVERIFY(exported.document.roundPlans() == studio::defaultRoundPlans() || exported.document.roundPlans().isEmpty());
        const QFileInfo copied(exported.document.questions[0].image);
        QVERIFY2(copied.isFile(), qPrintable(exported.document.questions[0].image));
        QVERIFY(copied.absoluteFilePath().startsWith(QFileInfo(temp.filePath("out")).absoluteFilePath()));

        // Another project: Import questions > add to the current pack.
        auto other = studio::exampleDocument();
        other.questions.resize(1);
        other.questions[0].id = "own";
        const auto otherPath = temp.filePath("other/other.buzz.json");
        QVERIFY(QDir().mkpath(temp.filePath("other")));
        QVERIFY2(studio::saveDocument(other, otherPath, &error), qPrintable(error));
        StudioController d;
        d.openFile(QUrl::fromLocalFile(otherPath));
        QTRY_VERIFY(!d.busy());
        d.openFile(QUrl::fromLocalFile(exportPath), true);
        QTRY_VERIFY(!d.busy());
        QCOMPARE(d.totalCount(), 3);
        d.select("q1");
        QCOMPARE(d.current()["id"].toString(), QString("q1"));
        QVERIFY(studio::isCustomCategory(d.current()["subject"].toInt()));
    }
    void deletingEveryQuestionCanBeUndone() {
        StudioController c;
        c.newProject(true);
        const int total = c.totalCount();
        QVERIFY(total >= 2);
        QStringList all;
        for (const auto &q : c.document().questions)
            all << q.id;
        QCOMPARE(c.deleteQuestions(all), total); // everything: an empty pack is fine
        QCOMPARE(c.totalCount(), 0);
        QVERIFY(c.current()["id"].toString().isEmpty());
        c.undo();
        QCOMPARE(c.totalCount(), total);
        QCOMPARE(c.document().questions.first().id, all.first());
    }
