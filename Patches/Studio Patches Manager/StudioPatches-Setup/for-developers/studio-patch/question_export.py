"""Question Export in a Question Studio v0.3.32-1 source tree (called by apply.py). Everything is behind the patch
"question-export". Texts in the 15 interface languages: question_export_i18n.json."""
import json
import os
import re
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.abspath(__file__))

EXPORT = '''int StudioController::exportQuestions(const QStringList &ids, const QUrl &url) {
    if (busy_ || !url.isLocalFile() || ids.isEmpty())
        return 0;
    const auto path = url.toLocalFile();
    const QSet<QString> wanted(ids.begin(), ids.end());
    auto document = model_.document;
    document.questions.clear();
    QSet<int> used;
    for (const auto &q : model_.document.questions) {
        if (!wanted.contains(q.id))
            continue;
        document.questions.push_back(q);
        used << q.subjectId << q.categoryId;
        for (const auto &[subject, category] : q.alsoIn)
            used << subject << category;
    }
    if (document.questions.isEmpty())
        return 0;
    // Keep the custom categories these questions use, with their parent subjects.
    for (bool grew = true; grew;) {
        grew = false;
        for (const auto &category : std::as_const(document.categories))
            if (used.contains(category.id) && category.parent && !used.contains(category.parent)) {
                used << category.parent;
                grew = true;
            }
    }
    document.categories.removeIf([&used](const auto &category) { return !used.contains(category.id); });
    document.packExtra.remove("round_plans"); // the round setup belongs to the pack, not to the questions
    const auto media = studio::collectMedia(document, QFileInfo(path).absolutePath());
    if (!media.ok()) {
        emit errorOccurred(media.error);
        return 0;
    }
    QString error;
    if (!studio::saveDocument(document, path, &error)) {
        emit errorOccurred(error);
        return 0;
    }
    const int count = int(document.questions.size());
    setStatus(media.missing ? tr("Wyeksportowano %1 pytań · brakuje %2 plików mediów").arg(count).arg(media.missing)
                            : tr("Wyeksportowano %1 pytań do %2").arg(count).arg(QFileInfo(path).fileName()));
    return count;
}
int StudioController::deleteQuestions(const QStringList &ids) {
    if (busy_ || ids.isEmpty())
        return 0;
    const QSet<QString> gone(ids.begin(), ids.end());
    const auto before = model_.document.questions;
    QVector<studio::Question> after;
    int firstGone = -1;
    for (int row = 0; row < before.size(); ++row) {
        if (!gone.contains(before[row].id))
            after.push_back(before[row]);
        else if (firstGone < 0)
            firstGone = row;
    }
    const int removed = int(before.size() - after.size());
    if (!removed)
        return 0;
    const auto selected = selected_;
    // Keep the open question if it stays; otherwise open the one that took the first removed one's place.
    auto next = selected;
    if (gone.contains(selected) || selected.isEmpty())
        next = after.isEmpty() ? QString() : after[std::min<qsizetype>(firstGone, after.size() - 1)].id;
    history_.push(new Command(tr("Usunięcie pytań: %1").arg(removed), [this, before, after, selected, next](bool forward) {
        auto document = model_.document;
        document.questions = forward ? after : before;
        model_.reset(document);
        selected_ = forward ? next : selected;
        notifyContent();
    }));
    return removed;
}
'''

CONTROLLER_H = '''    // Patch question-export: saves only these questions (by id), the custom categories they use and
    // their media as a .buzz.json project at url. Returns the number saved (0 on error).
    int exportQuestions(const QStringList &ids, const QUrl &url);
    // Patch question-export: removes these questions (by id) as one undoable step. Returns how many.
    int deleteQuestions(const QStringList &ids);
'''

WINDOW_H = '''    // Patch question-export: question ids ticked in the list, and the row under the search box.
    QSet<QString> ticked;
    QString tickProject;  // the project the ticks belong to
    QPoint lastListClick; // where the last click in the question list was let go (viewport)
    bool ticksOn = false;
    QWidget *tickRow = nullptr;
    QLabel *tickText = nullptr;
    QPushButton *tickNone = nullptr, *tickExport = nullptr, *tickDelete = nullptr;
    QWidget *buildTickRow();
    void applyTickPatch(); // shows or hides it after a switch in Studio Patches Manager
    void refreshTicks();
    void exportTicked();
    void deleteTicked();
'''

WINDOW = '''// Patch question-export: Select shown, Clear, n selected / Delete selected, Export selected.
QWidget *MainWindow::buildTickRow() {
    tickRow = new QWidget;
    tickRow->setObjectName("tickRow");
    auto *lines = new QVBoxLayout(tickRow);
    lines->setContentsMargins(0, 0, 0, 0);
    lines->setSpacing(6);
    auto *ticks = new QHBoxLayout;
    ticks->setSpacing(6);
    auto *actions = new QHBoxLayout; // on their own line, so they are never cut off
    actions->setSpacing(6);
    auto *all = button(T("Zaznacz widoczne"), "quiet");
    all->setObjectName("tickAll");
    all->setToolTip(T("Zaznacza wszystkie pytania na liście (z bieżącym wyszukiwaniem i filtrami)."));
    connect(all, &QPushButton::clicked, this, [this] {
        const auto *model = questionList->model();
        for (int row = 0; row < model->rowCount(); ++row)
            ticked.insert(model->index(row, 0).data(QuestionModel::Uid).toString());
        refreshTicks();
    });
    tickNone = button(T("Odznacz"), "quiet");
    tickNone->setObjectName("tickNone");
    connect(tickNone, &QPushButton::clicked, this, [this] {
        ticked.clear();
        refreshTicks();
    });
    tickText = label({}, "small");
    tickExport = button(T("Eksportuj zaznaczone…"));
    tickExport->setToolTip(T("Zapisuje zaznaczone pytania z ich mediami jako osobny projekt .buzz.json. "
                             "W innym projekcie: Importuj pytania, wybierz ten plik i dodaj do bieżącej paczki."));
    connect(tickExport, &QPushButton::clicked, this, [this] { exportTicked(); });
    tickDelete = button(T("Usuń zaznaczone…"), "danger");
    tickDelete->setToolTip(T("Usuwa zaznaczone pytania z tej paczki (można cofnąć)."));
    connect(tickDelete, &QPushButton::clicked, this, [this] { deleteTicked(); });
    ticks->addWidget(all);
    ticks->addWidget(tickNone);
    ticks->addWidget(tickText, 1);
    actions->addWidget(tickDelete, 1);
    actions->addWidget(tickExport, 1);
    lines->addLayout(ticks);
    lines->addLayout(actions);
    // tickRow is the context: the window is built again when the interface language changes.
    connect(&studio, &StudioController::contentChanged, tickRow, [this] { if (ticksOn) refreshTicks(); });
    connect(&studio, &StudioController::busyChanged, tickRow, [this] { if (ticksOn) refreshTicks(); });
    ticksOn = studio::patches::on("question-export");
    tickRow->setVisible(ticksOn);
    refreshTicks();
    return tickRow;
}

void MainWindow::applyTickPatch() {
    const bool on = studio::patches::on("question-export");
    if (on == ticksOn || !tickRow)
        return;
    ticksOn = on;
    tickRow->setVisible(on);
    refreshTicks();
}

void MainWindow::refreshTicks() {
    if (!tickText)
        return;
    // Another project can have questions with the same ids; a first save only gives this one a name.
    if (tickProject != studio.projectPath()) {
        if (!tickProject.isEmpty())
            ticked.clear();
        tickProject = studio.projectPath();
    }
    // Questions deleted since they were ticked no longer count.
    if (!ticked.isEmpty()) {
        QSet<QString> present;
        for (const auto &q : studio.document().questions)
            present.insert(q.id);
        ticked.intersect(present);
    }
    tickText->setText(ticked.isEmpty() ? T("Nic nie zaznaczono") : T("Zaznaczono: %1").arg(ticked.size()));
    tickNone->setEnabled(!ticked.isEmpty());
    tickExport->setEnabled(!ticked.isEmpty() && !studio.busy());
    tickDelete->setEnabled(!ticked.isEmpty() && !studio.busy());
    if (questionList)
        questionList->viewport()->update();
}

void MainWindow::exportTicked() {
    commitEdits();
    refreshTicks();
    if (ticked.isEmpty() || studio.busy())
        return;
    const auto base = studio.projectPath().isEmpty() ? QStandardPaths::writableLocation(QStandardPaths::DocumentsLocation)
                                                     : QFileInfo(studio.projectPath()).absolutePath();
    auto file = QFileDialog::getSaveFileName(this, T("Eksportuj zaznaczone pytania"),
                                             QDir(base).filePath(T("Wybrane pytania") + ".buzz.json"),
                                             T("Projekt Question Studio (*.buzz.json)"));
    if (file.isEmpty())
        return;
    if (!file.endsWith(".buzz.json", Qt::CaseInsensitive))
        file += file.endsWith(".buzz", Qt::CaseInsensitive) ? ".json" : ".buzz.json";
    const QFileInfo target(file), open(studio.projectPath());
    if (!studio.projectPath().isEmpty() &&
        (target == open || target.absoluteFilePath().compare(open.absoluteFilePath(), Qt::CaseInsensitive) == 0)) {
        QMessageBox::warning(this, T("Eksportuj zaznaczone pytania"), T("Wybierz inny plik niż otwarty projekt."));
        return;
    }
    const int saved = studio.exportQuestions(QStringList(ticked.begin(), ticked.end()), QUrl::fromLocalFile(file));
    if (saved > 0)
        QMessageBox::information(this, T("Eksportuj zaznaczone pytania"),
                                 T("Zapisano %1 pytań w %2 (media w folderze obok pliku).\\n\\n"
                                   "Aby dodać je do innej paczki: otwórz jej projekt, kliknij Importuj pytania, "
                                   "wybierz ten plik i dodaj do bieżącej paczki.")
                                     .arg(saved).arg(QDir::toNativeSeparators(file)));
}

void MainWindow::deleteTicked() {
    commitEdits();
    refreshTicks();
    if (ticked.isEmpty() || studio.busy())
        return;
    QMessageBox box(this);
    box.setObjectName("deleteTicked");
    box.setWindowTitle(T("Usunąć zaznaczone pytania?"));
    box.setText(T("%1 zaznaczonych pytań zostanie usuniętych z tej paczki. Możesz cofnąć tę zmianę (Ctrl+Z).")
                    .arg(ticked.size()));
    box.addButton(T("Anuluj"), QMessageBox::RejectRole);
    auto *remove = box.addButton(T("Usuń"), QMessageBox::AcceptRole);
    remove->setObjectName("danger");
    box.exec();
    if (box.clickedButton() != remove)
        return;
    if (studio.deleteQuestions(QStringList(ticked.begin(), ticked.end())) > 0)
        ticked.clear();
    refreshTicks();
}

void MainWindow::changeEvent(QEvent *event) {
    QMainWindow::changeEvent(event);
    if (event->type() == QEvent::ActivationChange) // e.g. back from Studio Patches Manager
        applyTickPatch();
}

'''


def apply(studio, edit, chain, once, after):
    src = lambda *p: os.path.join(studio, "src", *p)
    edit(src("controller.h"), "exportQuestions", chain(
        after("    QString packTitle() const { return model_.document.title; }\n",
              "    const studio::Document &document() const { return model_.document; }\n"),
        after("    Q_INVOKABLE bool exportProject(const QUrl &url);\n", CONTROLLER_H)))
    edit(src("controller.cpp"), "exportQuestions",
         once("void StudioController::select(const QString &id) {\n",
              EXPORT + "void StudioController::select(const QString &id) {\n"))
    edit(src("main_window.h"), "tickRow", chain(
        after("#include <QPointer>\n", "#include <QPoint>\n#include <QSet>\n"),
        after("    bool eventFilter(QObject *watched, QEvent *event) override;\n",
              "    void changeEvent(QEvent *event) override;\n"),
        after("    QPushButton *mediaUpscaleButton = nullptr;\n", WINDOW_H)))
    edit(src("main_window.cpp"), "buildTickRow", chain(
        after("#include <QMessageBox>\n", "#include <QMouseEvent>\n"),
        once('''    const QString *currentId = nullptr;
    using QStyledItemDelegate::QStyledItemDelegate;
    QSize sizeHint''', '''    const QString *currentId = nullptr;
    // Patch question-export: a checkbox left of each card while *showTicks.
    const bool *showTicks = nullptr;
    const QSet<QString> *ticked = nullptr;
    static constexpr int tickGutter = 30;
    using QStyledItemDelegate::QStyledItemDelegate;
    QSize sizeHint'''),
        once('''        const QRect r = option.rect.adjusted(14, 4, -14, -4);
        const bool chosen = currentId && index.data(QuestionModel::Uid).toString() == *currentId;
''', '''        const bool ticks = showTicks && *showTicks;
        const QRect r = option.rect.adjusted(14 + (ticks ? tickGutter : 0), 4, -14, -4);
        const bool chosen = currentId && index.data(QuestionModel::Uid).toString() == *currentId;
        if (ticks) {
            const bool on = ticked && ticked->contains(index.data(QuestionModel::Uid).toString());
            const QRectF box(option.rect.left() + 16, option.rect.center().y() - 9, 18, 18);
            p->setPen(QPen(on ? QColor("#C4A5FF") : QColor("#6E6A8E"), 1.5));
            p->setBrush(on ? QColor("#7A62B0") : QColor("#1F1F36"));
            p->drawRoundedRect(box.adjusted(0.75, 0.75, -0.75, -0.75), 4, 4);
            p->setBrush(Qt::NoBrush);
            if (on) {
                QPainterPath mark;
                mark.moveTo(box.left() + 4.5, box.center().y() + 0.5);
                mark.lineTo(box.left() + 7.8, box.bottom() - 5);
                mark.lineTo(box.right() - 4, box.top() + 5);
                p->setPen(QPen(QColor("#F5F3FF"), 2, Qt::SolidLine, Qt::RoundCap, Qt::RoundJoin));
                p->drawPath(mark);
            }
        }
'''),
        once('''    countRow->addWidget(clearButton);
    head->addLayout(countRow);
''', '''    countRow->addWidget(clearButton);
    head->addLayout(countRow);
    head->addWidget(buildTickRow());
'''),
        once('''    delegate->currentId = &chosen;
''', '''    delegate->currentId = &chosen;
    delegate->showTicks = &ticksOn;
    delegate->ticked = &ticked;
'''),
        once('''    connect(questionList, &QListView::clicked, this, [this](const QModelIndex &index) {
''', '''    questionList->viewport()->installEventFilter(this);
    connect(questionList, &QListView::clicked, this, [this](const QModelIndex &index) {
        // A click on the checkbox ticks the question instead of opening it.
        if (ticksOn && lastListClick.x() < questionList->visualRect(index).left() + 14 + QuestionDelegate::tickGutter) {
            const auto id = index.data(QuestionModel::Uid).toString();
            if (!ticked.remove(id))
                ticked.insert(id);
            refreshTicks();
            return;
        }
'''),
        once('''bool MainWindow::eventFilter(QObject *watched, QEvent *event) {
''', WINDOW + '''bool MainWindow::eventFilter(QObject *watched, QEvent *event) {
    if (questionList && event->type() == QEvent::MouseButtonRelease && watched == questionList->viewport())
        lastListClick = static_cast<QMouseEvent *>(event)->position().toPoint(); // before clicked() is sent
''')))
    read = lambda name: open(os.path.join(HERE, "tests", name), encoding="utf-8").read()
    edit(os.path.join(studio, "tests", "controller_test.cpp"), "exportQuestions",
         once("    // Mod refined-media: narration clips out to a folder and back by question id (undoable).\n",
              read("question_export_controller_tests.inc") +
              "    // Mod refined-media: narration clips out to a folder and back by question id (undoable).\n"))
    edit(os.path.join(studio, "tests", "ui_test.cpp"), "ticksQuestionsWithCheckboxes",
         once("    void galleryDiscIdentity() {\n",
              read("question_export_ui_tests.inc") + "    void galleryDiscIdentity() {\n"))
    texts = json.load(open(os.path.join(HERE, "question_export_i18n.json"), encoding="utf-8"))
    for code, contexts in texts.items():
        def add(text, contexts=contexts):
            for context, messages in contexts.items():
                start = re.search(r"<context>\s*<name>%s</name>" % context, text).end()
                end = text.index("    </context>", start)
                text = text[:end] + "".join(
                    "        <message>\n            <source>%s</source>\n            <translation>%s</translation>\n"
                    "        </message>\n" % (escape(s), escape(t)) for s, t in messages.items()) + text[end:]
            return text
        edit(os.path.join(studio, "i18n", "studio_%s.ts" % code), "<source>Zaznacz widoczne</source>", add)
