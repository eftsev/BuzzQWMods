#pragma once
// Patch question-topics: the topic players see before the question in High Stakes and On the Spot.
// Every question has that field (Question::topic, saved and exported by Studio); released Studio only offers a box
// for it in Globetrotter and Rollover, where it is the place or the category to choose. Those are left alone here.
#include <QDialog>
#include <QString>

class StudioController;

namespace studio {
struct Document;
struct Question;
namespace topics {
QString text(const char *source); // in Studio's language
bool has(const Question &question); // shows its topic before the question
// Its subcategory (or category) by name in the pack's language.
QString categoryName(const Document &document, const Question &question);
QDialog *open(StudioController &studio, QWidget *parent);
} // namespace topics
} // namespace studio
