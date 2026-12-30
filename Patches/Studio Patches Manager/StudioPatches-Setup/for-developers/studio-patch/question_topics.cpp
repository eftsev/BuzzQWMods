#include "question_topics.h"
#include "controller.h"
#include <QCheckBox>
#include <QComboBox>
#include <QCompleter>
#include <QCoreApplication>
#include <QHBoxLayout>
#include <QHeaderView>
#include <QKeyEvent>
#include <QLabel>
#include <QLineEdit>
#include <QMap>
#include <QPushButton>
#include <QSet>
#include <QStringListModel>
#include <QTableWidget>
#include <QTimer>
#include <QTranslator>
#include <QVBoxLayout>
#include <memory>

namespace studio::topics {
QString text(const char *source) { return QCoreApplication::translate("QuestionTopics", source); }
bool has(const Question &question) { return question.classicRound().isEmpty(); }

namespace {
// Studio's own categories have a Polish name in the code and the others in its translations.
QString builtInName(int id, const QString &language) {
    const auto name = studio::categoryName(id);
    static QMap<QString, std::shared_ptr<QTranslator>> loaded;
    auto &translator = loaded[language];
    if (!translator) {
        translator = std::make_shared<QTranslator>();
        (void)translator->load(":/i18n/studio_" + language + ".qm");
    }
    const auto translated = translator->translate("Main", name.toUtf8().constData());
    return translated.isEmpty() ? name : translated;
}
QString nameOf(const Document &document, int id, const QString &language) {
    return isCustomCategory(id) ? document.categoryLabel(id) : builtInName(id, language);
}

enum Column { Text, Answer, Category, Topic, Columns };

// Enter in a topic goes on to the topic of the next question that is shown.
class Table final : public QTableWidget {
  public:
    using QTableWidget::QTableWidget;

  protected:
    void closeEditor(QWidget *editor, QAbstractItemDelegate::EndEditHint hint) override {
        const int row = editor ? indexAt(editor->geometry().center()).row() : currentRow();
        QTableWidget::closeEditor(editor, hint);
        if (hint != QAbstractItemDelegate::SubmitModelCache)
            return;
        for (int next = row + 1; next < rowCount(); ++next)
            if (!isRowHidden(next)) {
                QTimer::singleShot(0, this, [this, next] {
                    setCurrentCell(next, Topic);
                    editItem(item(next, Topic));
                });
                return;
            }
    }
};

class TopicsDialog final : public QDialog {
  public:
    TopicsDialog(StudioController &studio, QWidget *parent) : QDialog(parent), studio_(studio) {
        setObjectName("questionTopicsDialog");
        setAttribute(Qt::WA_DeleteOnClose);
        setWindowTitle(text("Question topics"));
        resize(1100, 680);
        auto *layout = new QVBoxLayout(this);
        auto *intro = new QLabel(text("The topic is the line players see before the question in High Stakes and On the Spot. "
                                      "Keep it short, and don't give the answer away. It isn't a category and uses no "
                                      "category slots. Double-click a topic to write one; Enter goes to the next question."));
        intro->setWordWrap(true);
        layout->addWidget(intro);

        auto *filters = new QHBoxLayout;
        search_ = new QLineEdit;
        search_->setObjectName("topicsSearch");
        search_->setPlaceholderText(text("Search…"));
        search_->setClearButtonEnabled(true);
        filters->addWidget(search_, 2);
        category_ = new QComboBox;
        category_->setObjectName("topicsCategory");
        filters->addWidget(category_, 1);
        source_ = new QComboBox;
        source_->setObjectName("topicsSource");
        filters->addWidget(source_, 1);
        missing_ = new QCheckBox(text("Only without a topic"));
        missing_->setObjectName("topicsMissing");
        filters->addWidget(missing_);
        layout->addLayout(filters);

        table_ = new Table;
        table_->setObjectName("topicsTable");
        table_->setColumnCount(Columns);
        table_->setHorizontalHeaderLabels({text("Question"), text("Correct answer"), text("Category"), text("Topic")});
        table_->verticalHeader()->hide();
        table_->setSelectionBehavior(QAbstractItemView::SelectRows);
        table_->setSelectionMode(QAbstractItemView::ExtendedSelection);
        table_->setEditTriggers(QAbstractItemView::DoubleClicked | QAbstractItemView::EditKeyPressed);
        table_->setWordWrap(false);
        auto *header = table_->horizontalHeader();
        header->setSectionResizeMode(QHeaderView::Interactive);
        header->setSectionResizeMode(Text, QHeaderView::Stretch);
        header->resizeSection(Answer, 170);
        header->resizeSection(Category, 190);
        header->resizeSection(Topic, 270);
        header->setSectionsClickable(true);
        layout->addWidget(table_, 1);

        auto *bulk = new QHBoxLayout;
        bulk->addWidget(new QLabel(text("Topic for the selected questions:")));
        many_ = new QLineEdit;
        many_->setObjectName("topicsMany");
        many_->setPlaceholderText(text("Ctrl or Shift selects several"));
        auto *completer = new QCompleter(this);
        completer->setModel(known_ = new QStringListModel(completer));
        completer->setCaseSensitivity(Qt::CaseInsensitive);
        completer->setFilterMode(Qt::MatchContains);
        many_->setCompleter(completer);
        bulk->addWidget(many_, 1);
        const auto add = [&](QHBoxLayout *row, const QString &label, const char *name, auto run) {
            auto *b = new QPushButton(label);
            b->setObjectName(name);
            b->setAutoDefault(false);
            connect(b, &QPushButton::clicked, this, run);
            row->addWidget(b);
            return b;
        };
        apply_ = add(bulk, text("Apply"), "topicsApply", [this] { applyMany(); });
        names_ = add(bulk, text("Use the category's name"), "topicsNames", [this] { applyNames(); });
        clear_ = add(bulk, text("Clear"), "topicsClear", [this] {
            QHash<QString, QString> changes;
            for (const auto &id : selected())
                changes[id] = QString();
            change(changes);
        });
        layout->addLayout(bulk);

        auto *bottom = new QHBoxLayout;
        count_ = new QLabel;
        count_->setObjectName("topicsCount");
        bottom->addWidget(count_, 1);
        undo_ = add(bottom, text("Undo"), "topicsUndo", [this] {
            if (undos_ <= 0 || studio_.busy())
                return;
            --undos_;
            studio_.undo();
            refreshTopics();
        });
        add(bottom, text("Close"), "topicsClose", [this] { reject(); });
        layout->addLayout(bottom);

        fill();
        connect(search_, &QLineEdit::textChanged, this, [this] { filter(); });
        connect(category_, &QComboBox::currentIndexChanged, this, [this] { filter(); });
        connect(source_, &QComboBox::currentIndexChanged, this, [this] { filter(); });
        connect(missing_, &QCheckBox::toggled, this, [this] { filter(); });
        connect(many_, &QLineEdit::textChanged, this, [this] { updateButtons(); });
        connect(many_, &QLineEdit::returnPressed, this, [this] { applyMany(); });
        connect(table_, &QTableWidget::itemSelectionChanged, this, [this] { updateButtons(); });
        connect(table_, &QTableWidget::itemChanged, this, [this](QTableWidgetItem *item) {
            if (!filling_ && item->column() == Topic)
                change({{idOf(item->row()), item->text()}});
        });
        // Only on a click: sorting while typing would move the rows.
        connect(header, &QHeaderView::sectionClicked, this, [this](int column) {
            descending_ = column == sorted_ && !descending_;
            sorted_ = column;
            table_->sortItems(column, descending_ ? Qt::DescendingOrder : Qt::AscendingOrder);
            table_->horizontalHeader()->setSortIndicatorShown(true);
            table_->horizontalHeader()->setSortIndicator(column, descending_ ? Qt::DescendingOrder : Qt::AscendingOrder);
            filter(); // hidden rows are kept by position, not by question
        });
        search_->setFocus();
    }

  protected:
    // Enter must not press a button or close the window.
    void keyPressEvent(QKeyEvent *event) override {
        if (event->key() == Qt::Key_Return || event->key() == Qt::Key_Enter)
            return;
        QDialog::keyPressEvent(event);
    }

  private:
    QString idOf(int row) const { return table_->item(row, Text)->data(Qt::UserRole).toString(); }

    void fill() {
        filling_ = true;
        const auto &document = studio_.document();
        const auto language = studio_.packLanguage();
        QMap<QString, int> categories, sources;
        QVector<const Question *> questions;
        for (const auto &q : document.questions)
            if (has(q) && q.includedIn(language))
                questions << &q;
        table_->setRowCount(int(questions.size()));
        QHash<int, QString> names;
        const auto name = [&](int id) {
            auto &value = names[id];
            if (value.isEmpty())
                value = nameOf(document, id, language);
            return value;
        };
        for (int row = 0; row < questions.size(); ++row) {
            const auto &q = *questions[row];
            const int id = q.categoryId ? q.categoryId : q.subjectId;
            const auto category = id ? name(id) : q.category;
            const auto source = q.source.isEmpty() ? QStringLiteral("Własne") : q.source;
            const auto cell = [&](int column, const QString &value) {
                auto *item = new QTableWidgetItem(value);
                item->setToolTip(value);
                if (column != Topic)
                    item->setFlags(item->flags() & ~Qt::ItemIsEditable);
                table_->setItem(row, column, item);
                return item;
            };
            auto shown = q.text;
            cell(Text, shown.replace('\n', ' '))->setData(Qt::UserRole, q.id);
            table_->item(row, Text)->setData(Qt::UserRole + 1, source);
            cell(Answer, q.answers.value(q.correct));
            cell(Category, category);
            cell(Topic, q.topic);
            ++categories[category];
            ++sources[source];
        }
        category_->addItem(text("All categories"));
        for (auto it = categories.cbegin(); it != categories.cend(); ++it)
            category_->addItem(QStringLiteral("%1 (%2)").arg(it.key()).arg(it.value()), it.key());
        source_->addItem(text("All sources"));
        for (auto it = sources.cbegin(); it != sources.cend(); ++it)
            source_->addItem(QStringLiteral("%1 (%2)").arg(QCoreApplication::translate("Main", it.key().toUtf8().constData()))
                                 .arg(it.value()), it.key());
        source_->setVisible(sources.size() > 1);
        filling_ = false;
        afterChange();
        filter();
    }

    void filter() {
        const auto words = search_->text().split(' ', Qt::SkipEmptyParts);
        const auto category = category_->currentData().toString(), source = source_->currentData().toString();
        table_->clearSelection();
        table_->setUpdatesEnabled(false);
        for (int row = 0; row < table_->rowCount(); ++row) {
            bool show = (category_->currentIndex() <= 0 || table_->item(row, Category)->text() == category) &&
                        (source_->currentIndex() <= 0 || table_->item(row, Text)->data(Qt::UserRole + 1).toString() == source) &&
                        (!missing_->isChecked() || table_->item(row, Topic)->text().trimmed().isEmpty());
            for (const auto &word : words) {
                bool found = false;
                for (int column = 0; column < Columns && !found; ++column)
                    found = table_->item(row, column)->text().contains(word, Qt::CaseInsensitive);
                show = show && found;
            }
            table_->setRowHidden(row, !show);
        }
        table_->setUpdatesEnabled(true);
        updateCount();
        updateButtons();
    }

    QStringList selected() const {
        QStringList out;
        for (const auto &index : table_->selectionModel()->selectedRows())
            if (!table_->isRowHidden(index.row()))
                out << idOf(index.row());
        return out;
    }

    void applyMany() {
        const auto topic = many_->text().trimmed();
        if (topic.isEmpty())
            return;
        QHash<QString, QString> changes;
        for (const auto &id : selected())
            changes[id] = topic;
        change(changes);
    }
    void applyNames() {
        const auto ids = selected();
        const QSet<QString> wanted(ids.begin(), ids.end());
        QHash<QString, QString> changes;
        for (const auto &q : studio_.document().questions)
            if (wanted.contains(q.id))
                changes[q.id] = categoryName(studio_.document(), q);
        change(changes);
    }

    // Goes straight into the open pack, as one step that can be undone here or later with Ctrl+Z.
    void change(const QHash<QString, QString> &changes) {
        if (studio_.setTopics(changes) > 0)
            ++undos_;
        refreshTopics();
    }
    void refreshTopics() {
        QHash<QString, QString> now;
        for (const auto &q : studio_.document().questions)
            now[q.id] = q.topic;
        filling_ = true;
        for (int row = 0; row < table_->rowCount(); ++row) {
            const auto topic = now.value(idOf(row));
            auto *item = table_->item(row, Topic);
            if (item->text() != topic) {
                item->setText(topic);
                item->setToolTip(topic);
            }
        }
        filling_ = false;
        afterChange();
    }
    void afterChange() {
        QSet<QString> topics;
        for (int row = 0; row < table_->rowCount(); ++row)
            topics.insert(table_->item(row, Topic)->text());
        topics.remove(QString());
        auto list = QStringList(topics.begin(), topics.end());
        list.sort(Qt::CaseInsensitive);
        known_->setStringList(list);
        updateCount();
        updateButtons();
    }
    void updateCount() {
        int without = 0, shown = 0;
        for (int row = 0; row < table_->rowCount(); ++row) {
            without += table_->item(row, Topic)->text().trimmed().isEmpty();
            shown += !table_->isRowHidden(row);
        }
        count_->setText(text("Questions: %1 · without a topic: %2 · shown: %3").arg(table_->rowCount()).arg(without).arg(shown));
    }
    void updateButtons() {
        const bool any = !table_->selectionModel()->selectedRows().isEmpty();
        apply_->setEnabled(any && !many_->text().trimmed().isEmpty());
        names_->setEnabled(any);
        clear_->setEnabled(any);
        undo_->setEnabled(undos_ > 0);
    }

    StudioController &studio_;
    Table *table_ = nullptr;
    QLineEdit *search_ = nullptr, *many_ = nullptr;
    QComboBox *category_ = nullptr, *source_ = nullptr;
    QCheckBox *missing_ = nullptr;
    QLabel *count_ = nullptr;
    QPushButton *apply_ = nullptr, *names_ = nullptr, *clear_ = nullptr, *undo_ = nullptr;
    QStringListModel *known_ = nullptr;
    int undos_ = 0, sorted_ = -1;
    bool filling_ = false, descending_ = false;
};
} // namespace

QString categoryName(const Document &document, const Question &question) {
    const int id = question.categoryId ? question.categoryId : question.subjectId;
    return id ? nameOf(document, id, document.language) : question.category;
}

QDialog *open(StudioController &studio, QWidget *parent) {
    auto *dialog = new TopicsDialog(studio, parent);
    dialog->open();
    return dialog;
}
} // namespace studio::topics
