"""Question Topics in a Question Studio v0.3.32-1 source tree (called by apply.py). While the patch "question-topics" is on:
a topic box under the question's text, and "Question topics…" in the ··· menu. Texts are English;
question_topics_i18n.json has the translations (Greek so far)."""
import json
import os
import shutil
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.abspath(__file__))

LANGUAGES = "cs da de el en es fi fr hr it nl no pt ru sv".split()

MENU = '''    // Patch question-topics.
    auto *questionTopics = menu->addAction(studio::topics::text("Question topics…"), this, [this] {
        commitEdits();
        if (!studio.busy())
            visibleDialog = studio::topics::open(studio, this);
    });
    questionTopics->setObjectName("questionTopics");
    questionTopics->setVisible(false);
    connect(menu, &QMenu::aboutToShow, this, [this, questionTopics] {
        questionTopics->setText(studio::topics::text("Question topics…"));
        questionTopics->setVisible(studio::patches::on("question-topics"));
        questionTopics->setEnabled(!studio.busy() && studio.totalCount() > 0);
    });
'''

CONTROLLER = '''int StudioController::setTopics(const QHash<QString, QString> &topics) {
    if (busy_)
        return 0;
    QHash<QString, QString> before, after;
    for (const auto &q : model_.document.questions) {
        const auto it = topics.constFind(q.id);
        if (it == topics.cend() || it->trimmed() == q.topic)
            continue;
        before[q.id] = q.topic;
        after[q.id] = it->trimmed();
    }
    if (after.isEmpty())
        return 0;
    history_.push(new Command(QCoreApplication::translate("QuestionTopics", "Question topics"), [this, before, after](bool forward) {
        const auto &values = forward ? after : before;
        for (int row = 0; row < model_.document.questions.size(); ++row) {
            auto q = model_.document.questions[row];
            const auto it = values.constFind(q.id);
            if (it == values.cend())
                continue;
            q.topic = *it;
            model_.replace(row, q);
        }
        notifyContent();
    }));
    return int(after.size());
}
'''


def apply(studio, edit, chain, once, after):
    src = lambda *p: os.path.join(studio, "src", *p)
    for name in ("question_topics.h", "question_topics.cpp"):
        shutil.copyfile(os.path.join(HERE, name), src(name))
    edit(os.path.join(studio, "CMakeLists.txt"), "src/question_topics.cpp",
         after("src/player_profiles.cpp src/player_profiles.h", " src/question_topics.cpp src/question_topics.h"))
    edit(src("controller.h"), "setTopics", after("    int deleteQuestions(const QStringList &ids);\n",
         "    // Patch question-topics: new topics by question id, as one undoable step. Returns how many changed.\n"
         "    int setTopics(const QHash<QString, QString> &topics);\n"))
    edit(src("controller.cpp"), "setTopics", once("void StudioController::select(const QString &id) {\n",
         CONTROLLER + "void StudioController::select(const QString &id) {\n"))
    edit(src("main_window.h"), "topicEdit", chain(
        after("    QPlainTextEdit *questionText = nullptr;\n",
              "    QLineEdit *topicEdit = nullptr; // patch question-topics\n    QWidget *topicRow = nullptr;\n"),
        after("    void applyTickPatch(); // shows or hides it after a switch in Studio Patches Manager\n", "    void showTopic(); // patch question-topics\n")))
    edit(src("main_window.cpp"), "question_topics.h", chain(
        after('#include "player_profiles.h"\n', '#include "question_topics.h"\n'),
        after('''        playerProfiles->setVisible(studio::patches::on("player-profiles"));
    });
''', MENU),
        after('''    questionText->installEventFilter(this);
    form->addWidget(questionText);
''', '''    // Patch question-topics.
    topicRow = new QWidget;
    auto *topicLine = new QHBoxLayout(topicRow);
    topicLine->setContentsMargins(0, 0, 0, 0);
    topicLine->addWidget(label(studio::topics::text("Topic"), "small"));
    topicEdit = new QLineEdit;
    topicEdit->setObjectName("questionTopic");
    topicEdit->setPlaceholderText(studio::topics::text("Shown before the question in High Stakes and On the Spot"));
    topicLine->addWidget(topicEdit, 1);
    connect(topicEdit, &QLineEdit::editingFinished, this, [this] {
        if (!loading && topicRow->isVisibleTo(topicRow->parentWidget()) && topicEdit->text().trimmed() != current()["topic"].toString())
            studio.updateCurrent({{"topic", topicEdit->text()}});
    });
    form->addWidget(topicRow);
'''),
        after('''    if (questionText->toPlainText() != question)
        questionText->setPlainText(question);
''', '''    showTopic();
'''),
        after('''    if (questionText->toPlainText() != q["question"].toString())
        studio.updateCurrent({{"question", questionText->toPlainText()}});
''', '''    if (topicRow->isVisibleTo(topicRow->parentWidget()) && topicEdit->text().trimmed() != q["topic"].toString())
        studio.updateCurrent({{"topic", topicEdit->text()}});
'''),
        once('''        applyTickPatch();
}
''', '''    {
        applyTickPatch();
        if (topicRow)
            showTopic();
    }
}

// Patch question-topics: the box under the question's text, except in rounds that use the topic for something else.
void MainWindow::showTopic() {
    const auto q = current();
    static const QStringList others{"TopRank", "FactOrFiction", "HigherLower", "Virus", "PicturePerfect", "Globetrotter", "Rollover"};
    const bool show = studio::patches::on("question-topics") && !others.contains(q["round_type"].toString());
    const bool was = topicRow->isVisibleTo(topicRow->parentWidget());
    topicRow->setVisible(show);
    // Not over something being typed when the window becomes active again.
    if (loading || !was)
        if (const auto topic = q["topic"].toString(); topicEdit->text() != topic)
            topicEdit->setText(topic);
}
''')))
    read = lambda name: open(os.path.join(HERE, "tests", name), encoding="utf-8").read()
    edit(os.path.join(studio, "tests", "ui_test.cpp"), "question_topics.h", chain(
        after('#include "player_profiles.h"\n', '#include "question_topics.h"\n'),
        once("    void galleryDiscIdentity() {\n",
             read("question_topics_tests.inc") + "    void galleryDiscIdentity() {\n")))
    texts = json.load(open(os.path.join(HERE, "question_topics_i18n.json"), encoding="utf-8"))
    for code in LANGUAGES:
        # Studio's tests want every text in every language; English where there is no translation yet.
        messages = texts.get(code) or {s: s for s in texts["el"]}
        context = "    <context>\n        <name>QuestionTopics</name>\n" + "".join(
            "        <message>\n            <source>%s</source>\n            <translation>%s</translation>\n"
            "        </message>\n" % (escape(s), escape(t)) for s, t in messages.items()) + "    </context>\n"
        edit(os.path.join(studio, "i18n", "studio_%s.ts" % code), "<name>QuestionTopics</name>",
             once("</TS>", context + "</TS>"))
