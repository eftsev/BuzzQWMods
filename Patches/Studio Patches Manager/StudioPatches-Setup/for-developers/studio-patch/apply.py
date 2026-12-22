"""Adds Studio Patches Manager support to a Question Studio source tree (v0.3.31).

    python apply.py <repo>/studio

- src/studio_patches.h/.cpp: which patches are on, and the tools they bring (··· menu)
- src/main_window.cpp: "Studio patches…" in the ··· menu, and those tools below it
- CMakeLists.txt, i18n/studio_*.ts (4 strings), tests/ui_test.cpp (tests/studio_patches_tests.inc)
Safe to run twice. With no patches/patches.json Studio works as released.
"""
import os
import re
import shutil
import sys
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
    open(path, "w", encoding="utf-8", newline="").write(change(flat).replace("\n", nl))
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


def main(studio):
    for name in ("studio_patches.h", "studio_patches.cpp"):
        shutil.copyfile(os.path.join(HERE, name), os.path.join(studio, "src", name))
    edit(os.path.join(studio, "src", "main_window.cpp"), "openStudioPatches", chain(
        after('#include "ps3_pkg_export.h"\n', '#include "studio_patches.h"\n'),
        lambda t: after('    menu->addAction(P("Silnik mediów (FFmpeg)"), this, [this] { chooseMediaFfmpeg(); });\n',
                        MENU)(t).replace(MENU + "    menu->addSeparator();\n", MENU, 1)))
    edit(os.path.join(studio, "CMakeLists.txt"), "studio_patches.cpp", after(
        "src/host_voice_dialog.h src/pronounce_dialog.cpp src/pronounce_dialog.h",
        "\n    src/studio_patches.cpp src/studio_patches.h"))
    tests = open(os.path.join(HERE, "tests", "studio_patches_tests.inc"), encoding="utf-8").read()
    edit(os.path.join(studio, "tests", "ui_test.cpp"), "studio_patches.h", chain(
        after('#include "source_movie.h"\n', '#include "studio_patches.h"\n'),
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


if __name__ == "__main__":
    main(sys.argv[1])
