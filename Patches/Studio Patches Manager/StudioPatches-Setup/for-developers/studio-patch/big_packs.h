#pragma once
// Big Packs (a Studio patch): up to 5000 categories per pack instead of 499.
// Category numbers above 999 need the patch's game part, which Studio Patches Manager puts in
// (patch.json "gamePatches"). With the patch off, Studio behaves as released.
#include <QString>

namespace studio {
// The highest category number a game without Big Packs accepts. It silently ignores higher ones.
inline constexpr int stockCategoryIdLimit = 999;
bool bigPacksOn();      // safe on any thread
int maxPackCategories(); // 499, or 5000
int maxCategoryId();     // 999, or 9999 (10000 up are a project's own ids)
// A "...499..." message (already translated) with the current limit in it.
QString withCategoryLimit(QString message);
// Why the game that owns `runtimeRoot` can't use numbers above 999, or empty.
QString bigPacksGameProblem(const QString &runtimeRoot);
} // namespace studio
