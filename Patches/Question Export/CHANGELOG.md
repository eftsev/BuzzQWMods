# Question Export changelog

## 1.2 (2026-12-28)

- Studio Patches Manager version for v0.3.32-1 (`studio-patch/question_export.py`).
- Ticks are dropped when another project is opened, so they can't land on questions with the same ids there.

## 1.1 (2026-12-20)

- *Delete selected…* (red, next to *Export selected…*): asks once, then removes every ticked question as one
  undo step (`StudioController::deleteQuestions(ids)`; Ctrl+Z restores them all in their places). The open
  question stays open if it was not deleted; otherwise the question that took its place opens.
- Delete / Export moved to their own line under Select shown / Clear, so the buttons are not cut off in a
  narrow question list.
- Strings in all 15 interface languages (`studio-mods-tools/add_question_delete_strings.py`).
- Tests: controller delete/undo/redo; UI test checks the button shows and enables with a tick.

## 1.0 (2026-12-20)

First version.

- Question list: a checkbox left of every card (mod feature `question-export`, Studio `QuestionDelegate`).
  A click on the box toggles it; a click elsewhere opens the question as before.
- Row under the search box: *Select shown* (every question the current search and filters show), *Clear*,
  the count, and *Export selected…*.
- `StudioController::exportQuestions(ids, url)`: copies the project, keeps only the ticked questions and the
  custom categories they use (plus parents), clears the round plans, copies the media next to the file
  (`collectMedia`) and saves it with `saveDocument`. The open project is not changed.
- Import back with the existing *Import questions → add to the current pack* (merges categories, matches ids).
- Strings in Greek and English (other interface languages show the English text).
- Test: `ControllerTest::selectedQuestionsExportWithTheirCategoriesAndMediaAndImportIntoAnotherProject`
  (export of 2 of 3 questions with a custom category and a picture, then appended to another project).
