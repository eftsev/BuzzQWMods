    // Big Packs (Studio patch): 5000 categories build with unique round numbers, one subject more does not.
    void bigPacksBuildFiveThousandCategories() {
        QTemporaryDir temp;
        QVERIFY(temp.isValid());
        const auto old = qgetenv("BUZZ_STUDIO_PATCHES");
        qputenv("BUZZ_STUDIO_PATCHES", "big-packs");
        const auto restore = qScopeGuard([&] {
            old.isNull() ? qunsetenv("BUZZ_STUDIO_PATCHES") : qputenv("BUZZ_STUDIO_PATCHES", old);
        });
        auto req = request(temp.path());
        auto model = req.document.questions.first();
        model.image.clear();
        model.speech.clear();
        req.document.questions.clear();
        const auto add = [&](int n) { // a subject with one subcategory and one question
            const int subject = 10001 + 2 * n;
            req.document.categories
                << studio::CustomCategory{subject, 0, QJsonObject{{"en", QString("S%1").arg(n)}}}
                << studio::CustomCategory{subject + 1, subject, QJsonObject{{"en", QString("C%1").arg(n)}}};
            auto q = model;
            q.id = QString("q%1").arg(n);
            q.text = QString("Question %1?").arg(n);
            q.subjectId = subject;
            q.categoryId = subject + 1;
            req.document.questions << q;
        };
        for (int n = 0; n < 2500; ++n)
            add(n);
        req.categoryBase = 500;
        const auto built = studio::buildPack(req);
        QVERIFY2(built.ok(), qPrintable(built.error));
        const auto saved = studio::parseJson(studio::serialize(req.document));
        QVERIFY2(saved.ok(), qPrintable(saved.error));
        qputenv("BUZZ_STUDIO_PATCHES", "");
        QVERIFY(!studio::buildPack(req).ok());
        QVERIFY(!studio::parseJson(studio::serialize(req.document)).ok());
        qputenv("BUZZ_STUDIO_PATCHES", "big-packs");
        add(2500);
        QVERIFY(!studio::buildPack(req).ok());
    }
