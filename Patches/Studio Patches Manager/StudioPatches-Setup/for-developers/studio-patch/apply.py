"""Adds Studio Patches Manager support to a Question Studio source tree (v0.3.32-1).

    python apply.py <repo>/studio

- src/studio_patches.h/.cpp: which patches are on, and the tools they bring (··· menu)
- src/main_window.cpp: "Studio patches…" in the ··· menu, and those tools below it
- src/mod_setup.h/.cpp: the "Configure…" button of mods that are built from the player's own games (Mods window)
- big_packs.py, src/big_packs.h/.cpp: up to 5000 categories per pack while the patch "big-packs" is on
- question_export.py: checkboxes in the question list while the patch "question-export" is on
- player_profiles.py, src/player_profiles.h/.cpp: "Player profiles…" in the ··· menu while the patch "player-profiles" is on
- question_topics.py, src/question_topics.h/.cpp: a topic for every question while the patch "question-topics" is on
- CMakeLists.txt, i18n/studio_*.ts (4 strings), tests/ui_test.cpp (tests/studio_patches_tests.inc)
Safe to run twice. With no patches/patches.json Studio works as released.
"""
import os
import re
import shutil
import sys

import big_packs
import player_profiles
import question_export
import question_topics
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.abspath(__file__))

MENU = '''    // Studio Patches Manager is a separate program next to Studio (Install-StudioPatches.bat).
    menu->addAction(T("Łatki Studio…"), this, [this] {
        const QString folder = QCoreApplication::applicationDirPath();
#ifdef Q_OS_WIN
        const QString program = QDir(folder).filePath("StudioPatchesManager.exe");
#else
        const QString program = QDir(folder).filePath("StudioPatchesManager");
#endif
        if (!QFileInfo::exists(program)) {
            QMessageBox::information(this, T("Łatki Studio"),
                                     T("Studio Patches Manager nie jest zainstalowany w tym folderze. Uruchom "
                                       "Install-StudioPatches.bat w tym folderze: %1")
                                         .arg(QDir::toNativeSeparators(folder)));
            return;
        }
        if (!QProcess::startDetached(program, {QStringLiteral("--project"), folder}, folder))
            QMessageBox::warning(this, T("Łatki Studio"), T("Nie można uruchomić Studio Patches Manager."));
    })->setObjectName("openStudioPatches");
    // Tools that patches bring as scripts (patch.json "studioTool"), listed while their patch is on.
    studio::patches::Host patchHost;
    patchHost.projectPath = [this] { return studio.projectPath(); };
    patchHost.saveProject = [this] {
        commitEdits();
        if (studio.busy())
            return false;
        return !studio.dirty() || studio.projectPath().isEmpty() || studio.saveFile();
    };
    patchHost.reloadProject = [this] {
        const auto path = studio.projectPath();
        if (path.isEmpty() || studio.busy())
            return;
        // Read it again and go back to the question that was open.
        const auto selected = studio.current().value("id").toString();
        auto *once = new QMetaObject::Connection;
        *once = connect(&studio, &StudioController::busyChanged, this, [this, selected, once] {
            if (studio.busy())
                return;
            disconnect(*once);
            delete once;
            // Studio puts the loaded pack in place (and selects its first question) right after this signal.
            QTimer::singleShot(0, this, [this, selected] { studio.select(selected); });
        });
        studio.openFile(QUrl::fromLocalFile(path));
    };
    studio::patches::installMenu(menu, menu->addSeparator(), this, patchHost);
'''

SRC = [
    "Łatki Studio…",
    "Łatki Studio",
    "Studio Patches Manager nie jest zainstalowany w tym folderze. Uruchom Install-StudioPatches.bat w tym folderze: %1",
    "Nie można uruchomić Studio Patches Manager.",
]
T = {
    "en": ["Studio patches…", "Studio patches", "Studio Patches Manager isn't installed in this folder. Run Install-StudioPatches.bat in this folder: %1", "Can't start Studio Patches Manager."],
    "de": ["Studio-Patches…", "Studio-Patches", "Studio Patches Manager ist in diesem Ordner nicht installiert. Starte Install-StudioPatches.bat in diesem Ordner: %1", "Studio Patches Manager kann nicht gestartet werden."],
    "fr": ["Correctifs de Studio…", "Correctifs de Studio", "Studio Patches Manager n'est pas installé dans ce dossier. Lancez Install-StudioPatches.bat dans ce dossier : %1", "Impossible de lancer Studio Patches Manager."],
    "it": ["Patch di Studio…", "Patch di Studio", "Studio Patches Manager non è installato in questa cartella. Avvia Install-StudioPatches.bat in questa cartella: %1", "Impossibile avviare Studio Patches Manager."],
    "es": ["Parches de Studio…", "Parches de Studio", "Studio Patches Manager no está instalado en esta carpeta. Ejecuta Install-StudioPatches.bat en esta carpeta: %1", "No se puede iniciar Studio Patches Manager."],
    "nl": ["Studio-patches…", "Studio-patches", "Studio Patches Manager is niet in deze map geïnstalleerd. Start Install-StudioPatches.bat in deze map: %1", "Studio Patches Manager kan niet worden gestart."],
    "pt": ["Patches do Studio…", "Patches do Studio", "O Studio Patches Manager não está instalado nesta pasta. Execute Install-StudioPatches.bat nesta pasta: %1", "Não é possível iniciar o Studio Patches Manager."],
    "sv": ["Studio-patchar…", "Studio-patchar", "Studio Patches Manager är inte installerat i den här mappen. Kör Install-StudioPatches.bat i den här mappen: %1", "Det går inte att starta Studio Patches Manager."],
    "da": ["Studio-patches…", "Studio-patches", "Studio Patches Manager er ikke installeret i denne mappe. Kør Install-StudioPatches.bat i denne mappe: %1", "Studio Patches Manager kan ikke startes."],
    "no": ["Studio-patcher…", "Studio-patcher", "Studio Patches Manager er ikke installert i denne mappen. Kjør Install-StudioPatches.bat i denne mappen: %1", "Kan ikke starte Studio Patches Manager."],
    "fi": ["Studion korjaukset…", "Studion korjaukset", "Studio Patches Manageria ei ole asennettu tähän kansioon. Suorita Install-StudioPatches.bat tässä kansiossa: %1", "Studio Patches Manageria ei voi käynnistää."],
    "ru": ["Патчи Studio…", "Патчи Studio", "Studio Patches Manager не установлен в этой папке. Запустите Install-StudioPatches.bat в этой папке: %1", "Не удаётся запустить Studio Patches Manager."],
    "cs": ["Záplaty Studia…", "Záplaty Studia", "Studio Patches Manager není v této složce nainstalován. Spusťte Install-StudioPatches.bat v této složce: %1", "Studio Patches Manager nelze spustit."],
    "el": ["Διορθώσεις Studio…", "Διορθώσεις Studio", "Το Studio Patches Manager δεν είναι εγκατεστημένο σε αυτόν τον φάκελο. Τρέξε το Install-StudioPatches.bat σε αυτόν τον φάκελο: %1", "Δεν είναι δυνατή η εκκίνηση του Studio Patches Manager."],
    "hr": ["Zakrpe za Studio…", "Zakrpe za Studio", "Studio Patches Manager nije instaliran u ovoj mapi. Pokreni Install-StudioPatches.bat u ovoj mapi: %1", "Nije moguće pokrenuti Studio Patches Manager."],
}


def edit(path, marker, change):
    text = open(path, encoding="utf-8", newline="").read()
    nl = "\r\n" if "\r\n" in text else "\n"
    flat = text.replace("\r\n", "\n")
    if marker in flat:
        print("already patched:", os.path.basename(path))
        return
    changed = change(flat).replace("\n", nl)  # before the file is opened: a failed change must not empty it
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(changed)
    print("patched:", os.path.basename(path))


def after(anchor, addition):
    def change(text):
        if text.count(anchor) != 1:
            sys.exit("Anchor not found once (different Studio version?): " + anchor.strip())
        return text.replace(anchor, anchor + addition)
    return change


def chain(*changes):
    def change(text):
        for c in changes:
            text = c(text)
        return text
    return change


def once(old, new):
    def change(text):
        if text.count(old) != 1:
            sys.exit("Anchor not found once (different Studio version?): " + old.strip())
        return text.replace(old, new)
    return change


# The Mods window: a button at the side of the mods that have "configure", and on/off/remove for their files.
MODS = chain(
    after('#include "studio_patches.h"\n', '#include "mod_setup.h"\n'),
    once("""                auto *item = new QListWidgetItem(heading + "\\n" + id + "     " + description, list);
                item->setData(Qt::UserRole, mod);
""", """                if (const auto missing = studio::modsetup::note(root->text(), mod); !missing.isEmpty())
                    heading += "     •     " + missing;
                auto *item = new QListWidgetItem(heading + "\\n" + id + "     " + description, list);
                item->setData(Qt::UserRole, mod);
                if (studio::modsetup::configurable(mod)) {
                    auto *side = new QWidget;
                    side->setObjectName("modSide");
                    side->setStyleSheet("#modSide { background: transparent; }");
                    auto *row = new QHBoxLayout(side);
                    row->setContentsMargins(0, 0, 12, 0);
                    row->addStretch();
                    auto *setup = button(QCoreApplication::translate("ModSetup", "Configure…"));
                    setup->setObjectName("configure_" + id);
                    row->addWidget(setup);
                    // Later: refreshing the list deletes this button.
                    connect(setup, &QPushButton::clicked, dialog, [=] {
                        studio::modsetup::configure(root->text(), mod, dialog);
                        emit root->textChanged(root->text());
                    }, Qt::QueuedConnection);
                    list->setItemWidget(item, side);
                }
"""),
    once("""            studio::mods::enable(root->text(), mod["id"].toString(), !mod["enabled"].toBool());
""", """            const bool enabled = !mod["enabled"].toBool();
            studio::modsetup::setInGame(root->text(), mod, enabled, dialog);
            studio::mods::enable(root->text(), mod["id"].toString(), enabled);
"""),
    once("""            const auto id = item->data(Qt::UserRole).toJsonObject()["id"].toString();
            if (confirmMod(ui.mods, QString::fromUtf8(ui.confirm).arg(id)))
                studio::mods::uninstall(root->text(), id);
""", """            const auto mod = item->data(Qt::UserRole).toJsonObject();
            const auto id = mod["id"].toString();
            if (confirmMod(ui.mods, QString::fromUtf8(ui.confirm).arg(id))) {
                studio::modsetup::remove(root->text(), mod, dialog);
                studio::mods::uninstall(root->text(), id);
            }
"""),
    once("""        QMessageBox::information(dialog, ui.mods, result + "\\n" + out + "/mods");
    });
    refresh();
""", """        QMessageBox::information(dialog, ui.mods, result + "\\n" + out + "/mods");
    });
    refresh();
    QTimer::singleShot(0, dialog, [=] {
        if (root->text().isEmpty()) return;
        try { studio::modsetup::sync(root->text(), dialog); }
        catch (const std::exception &e) { QMessageBox::warning(dialog, ui.mods, QString::fromUtf8(e.what())); }
        refresh();
    });
"""))


def main(studio):
    for name in ("studio_patches.h", "studio_patches.cpp", "mod_setup.h", "mod_setup.cpp"):
        shutil.copyfile(os.path.join(HERE, name), os.path.join(studio, "src", name))
    edit(os.path.join(studio, "src", "main_window.cpp"), "openStudioPatches", chain(
        after('#include "ps3_pkg_export.h"\n', '#include "studio_patches.h"\n'),
        lambda t: after('    menu->addAction(P("Silnik mediów (FFmpeg)"), this, [this] { chooseMediaFfmpeg(); });\n',
                        MENU)(t).replace(MENU + "    menu->addSeparator();\n", MENU, 1)))
    edit(os.path.join(studio, "src", "main_window.cpp"), "mod_setup.h", MODS)
    edit(os.path.join(studio, "CMakeLists.txt"), "studio_patches.cpp", after(
        "src/host_voice_dialog.h src/pronounce_dialog.cpp src/pronounce_dialog.h",
        "\n    src/studio_patches.cpp src/studio_patches.h"))
    edit(os.path.join(studio, "CMakeLists.txt"), "mod_setup.cpp", after(
        "src/studio_patches.cpp src/studio_patches.h", " src/mod_setup.cpp src/mod_setup.h"))
    tests = open(os.path.join(HERE, "tests", "studio_patches_tests.inc"), encoding="utf-8").read()
    edit(os.path.join(studio, "tests", "ui_test.cpp"), "studio_patches.h", chain(
        after('#include "source_movie.h"\n', '#include "studio_patches.h"\n#include "mod_setup.h"\n#include "mods.h"\n'),
        lambda t: t.replace("};\nQTEST_MAIN(UiTest)", tests + "};\nQTEST_MAIN(UiTest)", 1)))
    for code, translations in T.items():
        def add(text, translations=translations):
            start = re.search(r"<context>\s*<name>Main</name>", text).end()
            end = text.index("    </context>", start)
            messages = "".join("        <message>\n            <source>%s</source>\n"
                               "            <translation>%s</translation>\n        </message>\n"
                               % (escape(s), escape(t)) for s, t in zip(SRC, translations))
            return text[:end] + messages + text[end:]
        edit(os.path.join(studio, "i18n", "studio_%s.ts" % code), escape(SRC[0]), add)
    big_packs.apply(studio, edit, chain, once, after)
    question_export.apply(studio, edit, chain, once, after)
    player_profiles.apply(studio, edit, chain, once, after)
    question_topics.apply(studio, edit, chain, once, after)


if __name__ == "__main__":
    main(sys.argv[1])
