    // Patch player-profiles. A made-up save with the game's layout.
    static QByteArray testSave(const QStringList &names) {
        QByteArray d(196608, '\0');
        const auto put = [&d](int at, quint32 v) { qToBigEndian(v, d.data() + at); };
        d.replace(16, 16, "MAGICSAVESUPPORT");
        d.replace(304, 11, "TrophyJudge");
        put(324, 35008);
        d.replace(336, 14, "ProfileManager");
        put(35008, 0xd0d0baba);
        d.replace(63728, 16, "[SENTINEL-BYTES]");
        for (int i = 0; i < 32; ++i) {
            const int r = 35052 + 896 * i;
            for (const int at : {180, 184, 204, 208})
                put(r + at, 0xffffffff);
            if (i >= names.size())
                continue;
            for (int c = 0; c < names[i].size(); ++c)
                qToBigEndian(quint16(names[i][c].unicode()), d.data() + r + 8 + 2 * c);
            put(r + 136, 1);
            put(r + 148, 10 + i); // games
            put(r + 152, i);      // won
            put(r + 164, 30);     // rounds
            put(r + 328 + 32, 40); // answers, correct
            put(r + 328 + 36, 20);
            for (int k = 0; k < names.size(); ++k)
                if (k != i)
                    put(64172 + 4 * (32 * i + k), 100 * i + k);
        }
        return d;
    }
    static quint32 versus(const QByteArray &d, int a, int b) {
        return qFromBigEndian<quint32>(d.constData() + 64172 + 4 * (32 * a + b));
    }
    void playerProfilesInASave() {
        using namespace studio;
        const auto full = testSave({"Άννα", "Bob", "Cy"});
        QVERIFY(profiles::valid(full));
        QVERIFY(!profiles::valid(full.left(1000)));
        QCOMPARE(profiles::used(full), (QVector<int>{0, 1, 2}));

        // Deleting is what an empty slot looks like, with nothing left of the player anywhere.
        auto save = full;
        profiles::remove(save, {1});
        QCOMPARE(profiles::used(save), (QVector<int>{0, 2}));
        QCOMPARE(save.mid(35052 + 896, 896), full.mid(35052 + 896 * 9, 896));
        for (int i = 0; i < 32; ++i)
            QVERIFY(!versus(save, 1, i) && !versus(save, i, 1));
        QCOMPARE(versus(save, 0, 2), 2u);

        // Out to a file and back: same bytes, rivalries included.
        profiles::Set set;
        QVERIFY(profiles::fromFile(profiles::toFile(profiles::take(full, {0, 1, 2})), set));
        auto empty = testSave({});
        auto done = profiles::add(empty, set, profiles::Clash::Combine);
        QVERIFY(done.error.isEmpty());
        QCOMPARE(done.added, 3);
        QCOMPARE(empty, full);
        QCOMPARE(profiles::add(empty, set, profiles::Clash::Combine).skipped, 3); // twice is not double
        QCOMPARE(empty, full);

        // Same name (any case): records add up in the player's own slot; others keep theirs.
        auto mine = testSave({"Zoe", "Eve", "BOB"});
        done = profiles::add(mine, profiles::take(full, {1, 2}), profiles::Clash::Combine);
        QCOMPARE(done.combined, 1);
        QCOMPARE(done.added, 1);
        const auto bob = profiles::stats(mine.mid(35052 + 896 * 2, 896));
        QCOMPARE(bob.name, QString("BOB"));
        QCOMPARE(bob.games, 12 + 11);
        QCOMPARE(bob.won, 2 + 1);
        QCOMPARE(bob.answered, 80);
        QCOMPARE(bob.correct, 40);
        QCOMPARE(versus(mine, 2, 3), 102u); // Bob and Cy, now in slots 2 and 3
        QCOMPARE(versus(mine, 2, 0), 200u); // Bob and Zoe, as before

        mine = testSave({"Bob"});
        QCOMPARE(profiles::add(mine, profiles::take(full, {1}), profiles::Clash::Skip).skipped, 1);
        QCOMPARE(mine, testSave({"Bob"}));
        QCOMPARE(profiles::add(mine, profiles::take(full, {1}), profiles::Clash::Replace).replaced, 1);
        QCOMPARE(mine.mid(35052, 896), full.mid(35052 + 896, 896));

        // No room: nothing changes.
        QStringList many;
        for (int i = 0; i < 31; ++i)
            many << QString("P%1").arg(i);
        auto crowded = testSave(many);
        const auto before = crowded;
        QVERIFY(!profiles::add(crowded, set, profiles::Clash::Combine).error.isEmpty());
        QCOMPARE(crowded, before);
        QVERIFY(!profiles::fromFile("{}", set));
    }
    // What each player used most, counted from save to save.
    void playerProfilesHistory() {
        using namespace studio;
        const auto put = [](QByteArray &d, int slot, int at, quint32 v) { qToBigEndian(v, d.data() + 35052 + 896 * slot + at); };
        const auto play = [&](QByteArray &d, int slot, int games, int character, int skin, int buzzer) {
            put(d, slot, 148, games);
            put(d, slot, 180, character);
            put(d, slot, 204, skin);
            put(d, slot, 208, buzzer);
        };
        const auto most = [](const QJsonObject &all, const QByteArray &d, const QString &name, int slot) {
            return profiles::mostUsed(all[name].toObject(), profiles::look(d.mid(35052 + 896 * slot, 896)));
        };
        auto save = testSave({"Ann", "Bob"});
        play(save, 0, 2, 34, 2, 0);
        play(save, 1, 0, 41, 1, 12);
        auto all = profiles::counted({}, save);
        QCOMPARE(most(all, save, "ann", 0), (QStringList{"Aorta", "Aorta 3", "Baby"}));
        QCOMPARE(most(all, save, "bob", 1), (QStringList{"–", "–", "–"})); // never played
        QCOMPARE(all["bob"].toObject()["name"].toString(), QString("Bob"));
        QCOMPARE(profiles::counted(all, save), all);
        // One game with another look does not change what was used most; the latest look does change.
        play(save, 0, 3, 9, 2, 5);
        all = profiles::counted(all, save);
        QCOMPARE(most(all, save, "ann", 0), (QStringList{"Aorta", "Aorta 3", "Baby"}));
        QCOMPARE(profiles::lookTexts(profiles::look(save.mid(35052, 896))), (QStringList{"Cheery", "Cheery 3", "Chuckle"}));
        play(save, 0, 4, 9, 2, 5); // 2 and 2: the one in use now
        QCOMPARE(most(profiles::counted(all, save), save, "ann", 0), (QStringList{"Cheery", "Cheery 3", "Chuckle"}));
        play(save, 0, 3, 9, 2, 5);
        // The latest look is that of the last game, not what a default has put in the save since.
        play(save, 0, 3, 43, 1, 7);
        all = profiles::counted(all, save);
        QCOMPARE(profiles::latestLook(all["ann"].toObject(), {}), (profiles::Look{9, 2, 5}));
        play(save, 0, 3, 9, 2, 5);

        // An imported player brings the counts, through a file too.
        auto set = profiles::take(save, {0});
        set.used = {all["ann"].toObject()};
        profiles::Set back;
        QVERIFY(profiles::fromFile(profiles::toFile(set), back));
        QCOMPARE(back.used, set.used);
        auto other = testSave({"Zoe", "ANN"});
        play(other, 1, 1, 34, 2, 0);
        const auto before = other;
        const auto theirs = profiles::counted({}, before);
        QCOMPARE(profiles::add(other, back, profiles::Clash::Combine).combined, 1);
        const auto sum = profiles::imported(theirs, before, other, back, profiles::Clash::Combine);
        QCOMPARE(sum["ann"].toObject()["games"].toInt(), 4);
        QCOMPARE(sum["ann"].toObject()["characters"].toObject()["34"].toInt(), 3);
        QCOMPARE(sum["ann"].toObject()["characters"].toObject()["9"].toInt(), 1);
        QCOMPARE(profiles::counted(sum, other), sum); // nothing is counted twice
        play(save, 0, 0, 7, 0, 1); // a new player with an old name
        QCOMPARE(most(profiles::counted(all, save), save, "ann", 0), (QStringList{"–", "–", "–"}));
    }
    // The start of characterlist.clu: compiled Lua with the list as its first table.
    static QByteArray characterList(const QVector<int> &ids) {
        const int words = 39 + int(ids.size());
        QByteArray d(36 + 4 * words, '\0');
        const auto put = [&d](int at, quint32 v) { qToBigEndian(v, d.data() + at); };
        d.replace(0, 12, QByteArray("\033Lua\121\0\0\4\4\4\4\0", 12));
        put(28, words);
        for (int i = 0; i < ids.size(); ++i)
            put(32 + 4 * (36 + i), quint32(i) << 14 | quint32(i + 2) << 6 | 1);
        put(32 + 4 * words, quint32(ids.size()));
        for (const int id : ids) {
            const auto text = "Character_" + QByteArray::number(id) + '\0';
            QByteArray head(5, '\4');
            qToBigEndian(quint32(text.size()), head.data() + 1);
            d += head + text;
        }
        return d;
    }
    static void writeCharacters(const QString &runtime, const QVector<int> &ids) {
        const auto game = runtime + "/disc/PS3_GAME/USRDIR/GAME/";
        QVERIFY(QDir().mkpath(game));
        studio::pack::Entries files{{"Global/SCRIPTS/characterlist.clu", characterList(ids)}};
        for (const int id : ids)
            files << qMakePair(QString("Global/SCRIPTS/character_%1.clu").arg(id),
                               QByteArray("\0BZ9_GUI_COSTUME_SEL_X\0BZ9_GUI_COSTUME_SEL_X_A\0", 47));
        studio::pack::writeArchive(game + "GLOBALSCRIPTS.PAK", files);
    }
    // The look chosen for the next games goes into the save, with the character's place in this game's list.
    void playerProfilesDefaults() {
        using namespace studio;
        QTemporaryDir folder;
        const auto runtime = folder.path();
        QVERIFY(profiles::cast(runtime).ids.isEmpty());
        const QVector<int> own{7, 40, 41, 42, 9, 6, 38, 37, 24, 43, 32, 4};
        writeCharacters(runtime, own);
        QCOMPARE(profiles::cast(runtime).ids, own);
        QCOMPARE(profiles::cast(runtime).skins[41], 2);

        auto save = testSave({"Ann", "Bob"});
        const auto original = save;
        const auto at = [&](int slot, int field) { return qFromBigEndian<quint32>(save.constData() + 35052 + 896 * slot + field); };
        auto players = profiles::counted({}, save);
        QVERIFY(!profiles::applyDefaults(save, players, profiles::cast(runtime)));
        auto ann = players["ann"].toObject();
        profiles::setDefaultLook(ann, {34, 1, 12}); // not in this game yet: left alone
        players["ann"] = ann;
        QVERIFY(!profiles::applyDefaults(save, players, profiles::cast(runtime)));
        QCOMPARE(save, original);
        writeCharacters(runtime, own + QVector<int>{44, 34});
        QVERIFY(profiles::applyDefaults(save, players, profiles::cast(runtime)));
        QCOMPARE(at(0, 180), 34u);
        QCOMPARE(at(0, 184), 13u);
        QCOMPARE(at(0, 204), 1u);
        QCOMPARE(at(0, 208), 12u);
        QCOMPARE(save.mid(35052 + 896), original.mid(35052 + 896)); // Bob and everything after
        QVERIFY(!profiles::applyDefaults(save, players, profiles::cast(runtime)));
        profiles::setDefaultLook(ann, {34, 2, 12}); // no such skin
        players["ann"] = ann;
        QVERIFY(!profiles::applyDefaults(save, players, profiles::cast(runtime)));
        profiles::setDefaultLook(ann, {});
        QCOMPARE(profiles::defaultLook(ann).character, -1);

        // The game learns about added characters from the folder of the mod that brought them, while it is on.
        const auto copy = runtime + "/mods/some.roster/assets/GLOBALSCRIPTS.PAK";
        const auto disc = runtime + "/disc/PS3_GAME/USRDIR/GAME/GLOBALSCRIPTS.PAK";
        const auto bytes = [](const QString &path) {
            QFile f(path);
            return f.open(QIODevice::ReadOnly) ? f.readAll() : QByteArray();
        };
        writeText(runtime + "/mods/some.roster/info", "x");
        writeText(runtime + "/mod-setup/some.roster/state.json", "{}");
        profiles::shareCharacters(runtime);
        QVERIFY(!QFileInfo::exists(copy));
        writeText(runtime + "/mod-setup/some.roster/state.json", "{\"status\": \"on\"}");
        profiles::shareCharacters(runtime);
        QCOMPARE(bytes(copy), bytes(disc));
        writeCharacters(runtime, own + QVector<int>{44, 34, 36});
        profiles::shareCharacters(runtime);
        QCOMPARE(bytes(copy), bytes(disc));
        writeText(runtime + "/mod-setup/some.roster/state.json", "{}");
        profiles::shareCharacters(runtime);
        QVERIFY(!QFileInfo::exists(copy));
    }
    // Pictures come from the game's archives: a made-up game with one character and two skins.
    void playerProfilesPictures() {
        const auto u16 = [](QByteArray &d, int at, quint16 v) { qToBigEndian(v, d.data() + at); };
        const auto u32 = [](QByteArray &d, int at, quint32 v) { qToBigEndian(v, d.data() + at); };
        QTemporaryDir folder;
        const auto game = folder.filePath("disc/PS3_GAME/USRDIR/GAME/");
        QVERIFY(QDir().mkpath(game));
        studio::pack::writeArchive(game + "GLOBALSCRIPTS.PAK",
                                   {{"Global/SCRIPTS/character_41.clu",
                                     QByteArray("x\0BZ9_GUI_CONT_SEL_Knight\0BZ9_GUI_COSTUME_SEL_Knight\0BZ9_GUI_COSTUME_SEL_Knight_A\0", 82)}});
        // One 4x4 texture of plain red (RGB565, little endian), stored without compression.
        QByteArray texture(136, '\0');
        u32(texture, 4, 8);
        texture[24] = char(0x86);
        u16(texture, 32, 4);
        u16(texture, 34, 4);
        texture[129] = char(0xf8);
        QByteArray list(128, '\0');
        u16(list, 4, 1);
        u32(list, 16 + 12, 0xd9b0ca7a); // the real game's number for BZ9_GUI_COSTUME_SEL_Knight_A
        u32(list, 16 + 16, 128 - 24);
        list += texture;
        QByteArray file("segs");
        file.resize(24, '\0');
        u16(file, 6, 1);
        u16(file, 16, quint16(list.size()));
        u16(file, 18, quint16(list.size()));
        u32(file, 20, 24);
        file += list;
        studio::pack::writeArchive(game + "GLOBAL.PAK", {{"Global/GRAPHICS/BZ3_GUI/ContSel.ete", file}});
        const auto found = studio::profiles::skinPictures(folder.path(), {"41/0", "41/1", "41/7", "9/0"});
        QCOMPARE(found.keys(), QStringList{"41/1"});
        QCOMPARE(found["41/1"].size(), QSize(4, 4));
        QCOMPARE(found["41/1"].pixelColor(3, 3), QColor(255, 0, 0));
        file.truncate(200); // damaged or missing: no pictures, no error
        studio::pack::writeArchive(game + "GLOBAL.PAK", {{"Global/GRAPHICS/BZ3_GUI/ContSel.ete", file}});
        QVERIFY(studio::profiles::skinPictures(folder.path(), {"41/1"}).isEmpty());
        QVERIFY(studio::profiles::skinPictures(folder.filePath("none"), {"41/1"}).isEmpty());
    }
    void playerProfilesWindow() {
        const auto old = qgetenv("BUZZ_STUDIO_PATCHES");
        const auto restore = qScopeGuard([old] {
            old.isNull() ? qunsetenv("BUZZ_STUDIO_PATCHES") : qputenv("BUZZ_STUDIO_PATCHES", old);
        });
        QTemporaryDir folder;
        const auto path = folder.filePath("game/runtime/gamedata/dev_hdd0/home/00000001/savedata/BCES00647/SAVEDATA");
        const auto original = testSave({"Ann", "Bob", "Cy"});
        writeText(path, original);
        writeCharacters(folder.filePath("game/runtime"), {7, 40, 41, 42, 9, 6, 38, 37, 24, 43, 32, 4});
        const auto read = [&] {
            QFile f(path);
            return f.open(QIODevice::ReadOnly) ? f.readAll() : QByteArray();
        };
        QCOMPARE(QFileInfo(studio::profiles::findSave(folder.path())), QFileInfo(path));
        QCOMPARE(QFileInfo(studio::profiles::findSave(folder.filePath("game/runtime"))), QFileInfo(path));

        Localization localization(nullptr, "en");
        StudioController controller;
        controller.newProject(true, "pl");
        MainWindow window(controller, localization);
        auto *entry = window.findChild<QAction *>("playerProfiles");
        QVERIFY(entry);
        qputenv("BUZZ_STUDIO_PATCHES", "");
        refreshMenu(window);
        QVERIFY(!entry->isVisible());
        qputenv("BUZZ_STUDIO_PATCHES", "player-profiles");
        refreshMenu(window);
        QVERIFY(entry->isVisible());

        QPointer<QDialog> dialog = studio::profiles::open(folder.filePath("game/runtime"), &window);
        auto *table = dialog->findChild<QTableWidget *>("profileTable");
        QCOMPARE(table->columnCount(), 17);
        QVERIFY(QFileInfo::exists(folder.filePath("game/runtime/profile-history.json")));
        const auto history = studio::profiles::readHistory(path);
        QCOMPARE(history.size(), 3);
        QCOMPARE(table->rowCount(), 3);
        QCOMPARE(table->item(0, 0)->text(), QString("Cy")); // most wins first
        QVERIFY(dialog->findChild<QLabel *>("profileRecords")->text().contains("Most wins: <b>Cy</b>"));
        auto *remove = dialog->findChild<QPushButton *>("profilesDelete");
        auto *undo = dialog->findChild<QPushButton *>("profilesUndo");
        QVERIFY(!remove->isEnabled() && !undo->isEnabled());
        // Cards first: a click shows the details; the choice is kept in the table.
        auto *cards = dialog->findChild<QListWidget *>("profileCards");
        QCOMPARE(cards->count(), 3);
        QCOMPARE(cards->item(0)->text(), QString("Cy"));
        cards->setCurrentRow(1);
        QVERIFY(remove->isEnabled());
        QCOMPARE(dialog->findChild<QScrollArea *>("profileDetails")->findChild<QLabel *>("heading")->text(), QString("Bob"));
        // A default look for Bob: chosen from the pictures, written to the save, kept, removed and undone.
        const auto press = [&](const char *name) {
            dialog->findChild<QScrollArea *>("profileDetails")->widget()->findChild<QPushButton *>(name)->click();
            QTest::qWait(50);
        };
        QTimer::singleShot(200, [] {
            auto *choose = QApplication::activeModalWidget();
            QCOMPARE(choose->objectName(), QString("defaultLookDialog"));
            auto *characters = choose->findChild<QListWidget *>("lookCharacters");
            QCOMPARE(characters->count(), 12);
            characters->setCurrentRow(9);
            auto *skins = choose->findChild<QListWidget *>("lookSkins");
            QCOMPARE(skins->count(), 2);
            skins->setCurrentRow(1);
            choose->findChild<QComboBox *>("lookBuzzer")->setCurrentIndex(5);
            choose->findChild<QPushButton *>("lookUse")->click();
        });
        press("profileLookChoose");
        QTRY_COMPARE(studio::profiles::look(read().mid(35052 + 896, 896)), (studio::profiles::Look{43, 1, 5}));
        QCOMPARE(studio::profiles::defaultLook(studio::profiles::readHistory(path)["bob"].toObject()),
                 (studio::profiles::Look{43, 1, 5}));
        QCOMPARE(cards->currentItem()->text(), QString("Bob"));
        press("profileLookRemove");
        QCOMPARE(studio::profiles::readHistory(path), history);
        undo->click();
        undo->click();
        QCOMPARE(read(), original);
        QCOMPARE(studio::profiles::readHistory(path), history);
        const int kept = int(QDir(folder.filePath("game/runtime/profile-backups")).entryList(QDir::Files).size());
        dialog->findChild<QPushButton *>("profilesView")->click();
        QVERIFY(remove->isEnabled());
        QCOMPARE(table->selectedItems().size(), 17);
        QCOMPARE(table->selectedItems().first()->text(), QString("Bob"));
        const auto deleteFirst = [&](QMessageBox::StandardButton answer) {
            table->selectRow(0);
            QTimer::singleShot(0, [answer] {
                if (auto *box = qobject_cast<QMessageBox *>(QApplication::activeModalWidget()))
                    box->button(answer)->click();
            });
            remove->click();
        };
        deleteFirst(QMessageBox::No);
        QCOMPARE(read(), original);
        deleteFirst(QMessageBox::Yes);
        QCOMPARE(table->rowCount(), 2);
        QCOMPARE(studio::profiles::used(read()), (QVector<int>{0, 1}));
        const QDir backups(folder.filePath("game/runtime/profile-backups"));
        QCOMPARE(backups.entryList(QDir::Files).size(), kept + 1);
        QCOMPARE(studio::profiles::readHistory(path).size(), 2);
        undo->click();
        QCOMPARE(studio::profiles::readHistory(path), history);
        QCOMPARE(read(), original);
        QCOMPARE(table->rowCount(), 3);

        // The game saved in the meantime: that save is kept.
        const auto played = testSave({"Ann", "Bob", "Cy", "Dee"});
        writeText(path, played);
        QVERIFY(!studio::profiles::replaceSave(path, original, original).isEmpty());
        QCOMPARE(read(), played);
        dialog->close();
    }
