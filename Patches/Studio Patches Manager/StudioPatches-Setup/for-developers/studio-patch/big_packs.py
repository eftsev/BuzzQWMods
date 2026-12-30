"""Big Packs in a Question Studio v0.3.32-1 source tree (called by apply.py). Everything is behind the patch "big-packs"."""
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
CATEGORY_ERROR = '''            fail(QCoreApplication::translate("PackBuilder",
                                             "Kategorie paczki nie mieszczą się w rejestrze 1–999."));
'''


def apply(studio, edit, chain, once, after):
    src = lambda *p: os.path.join(studio, "src", *p)
    for name in ("big_packs.h", "big_packs.cpp"):
        shutil.copyfile(os.path.join(HERE, name), src(name))
    edit(os.path.join(studio, "CMakeLists.txt"), "src/big_packs.cpp",
         once("add_library(studio_core STATIC src/document.cpp", "add_library(studio_core STATIC src/big_packs.cpp src/big_packs.h src/document.cpp"))
    edit(src("document.h"), '#include "big_packs.h"',
         chain(once("inline constexpr int maxPackCategories = 499;\n", ""),
               once("#pragma once\n", '#pragma once\n#include "big_packs.h"\n')))
    edit(src("document.cpp"), "maxPackCategories()", chain(
        once("into.categories.size() >= studio::maxPackCategories)", "into.categories.size() >= studio::maxPackCategories())"),
        once('''QCoreApplication::translate("Document", "Projekt może mieć najwyżej 499 kategorii własnych.")
''', '''studio::withCategoryLimit(QCoreApplication::translate(
                                                  "Document", "Projekt może mieć najwyżej 499 kategorii własnych."))
'''),
        once("needed > studio::maxPackCategories ||", "needed > studio::maxPackCategories() ||"),
        once("size() > studio::maxPackCategories)", "size() > studio::maxPackCategories())")))
    edit(src("controller.cpp"), "maxPackCategories()", chain(
        once("size() > studio::maxPackCategories ||", "size() > studio::maxPackCategories() ||"),
        once("+ 2 > studio::maxPackCategories)", "+ 2 > studio::maxPackCategories())")))
    edit(src("main_window.cpp"), "maxPackCategories()", chain(
        once("subsList.size() > studio::maxPackCategories)", "subsList.size() > studio::maxPackCategories())"),
        once('showError(T("Paczka może mieć najwyżej 499 kategorii własnych."))',
             'showError(studio::withCategoryLimit(T("Paczka może mieć najwyżej 499 kategorii własnych.")))'),
        once("base->setRange(500, 999);", "base->setRange(500, studio::maxCategoryId());")))
    edit(src("pack_codec.cpp"), "QHash<double, int> numbers", chain(
        once('''    auto constant = [&](QVariant value) {
''', '''    // Looked up by value: a pack with thousands of categories has 100,000 constants and more.
    QHash<QString, int> strings;
    QHash<double, int> numbers;
    int bools[2] = {-1, -1};
    const auto find = [](auto &map, const auto &key) -> int & {
        const auto it = map.find(key);
        return it != map.end() ? *it : *map.insert(key, -1);
    };
    auto constant = [&](QVariant value) {
'''),
        once('''        for (int i = 0; i < p.constants.size(); ++i)
            if (p.constants[i].metaType() == value.metaType() && p.constants[i] == value)
                return i;
        p.constants << value;
        return int(p.constants.size() - 1);
''', '''        const int type = value.metaType().id();
        int &index = type == QMetaType::Bool      ? bools[value.toBool()]
                     : type == QMetaType::QString ? find(strings, value.toString())
                                                  : find(numbers, value.toDouble());
        if (index < 0) {
            if (p.constants.size() >= 262144) // LOADK has 18 bits for it
                fail(QCoreApplication::translate("PackBuilder", "Za dużo stałych tabeli CLU."));
            index = int(p.constants.size());
            p.constants << value;
        }
        return index;
''')))
    edit(src("pack_builder.cpp"), "maxCategoryId()", chain(
        once("c.id > 999 ||", "c.id > studio::maxCategoryId() ||"),
        once('''            const int index = slot++;
            return (index''', '''            const int index = slot++;
            // The two ranges below hold 32 numbers per category up to 999 only. Big Packs' categories have
            // 64 each above them; all stay under 2^24, where the game's float numbers are exact.
            if (categoryId > studio::stockCategoryIdLimit) {
                if (index >= 64)
                    fail(QStringLiteral("Too many rounds for one category"));
                return 10200000 + categoryId * 64 + index;
            }
            return (index'''),
        once("        if (base > 1000 - count)\n", "        if (base + count - 1 > studio::maxCategoryId())\n"),
        once("    for (int base = 500; base <= 1000 - count; ++base)\n",
             "    // From 500 up, so a pack only goes past 999 when it has to.\n"
             "    for (int base = 500; base + count - 1 <= studio::maxCategoryId(); ++base)\n"),
        once("request.categoryBase > 999)))", "request.categoryBase > studio::maxCategoryId())))"),
        once("if (count > studio::maxPackCategories)", "if (count > studio::maxPackCategories())"),
        once("        if (categoryBase + count > 1000)\n" + CATEGORY_ERROR,
             "        if (categoryBase + count - 1 > studio::maxCategoryId())\n" + CATEGORY_ERROR +
             '''        if (categoryBase + count - 1 > studio::stockCategoryIdLimit) {
            if (request.savePkg)
                fail(QCoreApplication::translate(
                    "PackBuilder", "This pack needs category numbers above 999, which a PS3 and RPCS3 ignore. "
                                   "Use at most 499 categories for a PKG."));
            if (const auto problem = request.install ? studio::bigPacksGameProblem(request.runtimeRoot) : QString();
                !problem.isEmpty())
                fail(problem);
        }
''')))
    edit(os.path.join(studio, "tests", "controller_test.cpp"), "maxPackCategories()",
         lambda t: t.replace("studio::maxPackCategories", "studio::maxPackCategories()"))
    tests = open(os.path.join(HERE, "tests", "big_packs_tests.inc"), encoding="utf-8").read()
    edit(os.path.join(studio, "tests", "builder_test.cpp"), "bigPacksBuild",
         once("    void mergingProjectsReusesCategoriesWithTheSameNames() {\n",
              tests + "    void mergingProjectsReusesCategoriesWithTheSameNames() {\n"))
