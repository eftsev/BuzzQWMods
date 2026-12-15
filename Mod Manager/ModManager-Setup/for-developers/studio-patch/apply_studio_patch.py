"""Adds the "Mod manager…" entry to Question Studio's ··· menu.

    python apply_studio_patch.py <repo>/studio        (the folder with src/ and i18n/)

Inserts the menu code after the "Media engine (FFmpeg)" entry in src/main_window.cpp and adds its
4 strings to all i18n/studio_*.ts files. Safe to run twice.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import add_mod_manager_strings  # noqa: E402

ANCHOR = '    menu->addAction(P("Silnik mediów (FFmpeg)"), this, [this] { chooseMediaFfmpeg(); });\n'
SNIPPET = '''    // Buzz Mod Manager is a separate program installed next to Studio (Install-ModManager.bat).
    menu->addAction(T("Menedżer modów…"), this, [this] {
        const QString folder = QCoreApplication::applicationDirPath();
#ifdef Q_OS_WIN
        const QString program = QDir(folder).filePath("BuzzModManager.exe");
#else
        const QString program = QDir(folder).filePath("BuzzModManager");
#endif
        if (!QFileInfo::exists(program)) {
            QMessageBox::information(this, T("Menedżer modów"),
                                     T("Menedżer modów nie jest zainstalowany w tym folderze. Uruchom "
                                       "Install-ModManager.bat z paczki Buzz Mod Manager i wybierz ten folder: %1")
                                         .arg(QDir::toNativeSeparators(folder)));
            return;
        }
        if (!QProcess::startDetached(program, {QStringLiteral("--project"), folder}, folder))
            QMessageBox::warning(this, T("Menedżer modów"), T("Nie można uruchomić menedżera modów."));
    })->setObjectName("openModManager");
'''


def main(studio: str) -> None:
    path = os.path.join(studio, "src", "main_window.cpp")
    text = open(path, encoding="utf-8", newline="").read()
    nl = "\r\n" if "\r\n" in text else "\n"
    if 'setObjectName("openModManager")' in text:
        print("main_window.cpp: already patched")
    else:
        anchor = ANCHOR.replace("\n", nl)
        if text.count(anchor) != 1:
            sys.exit("main_window.cpp: the FFmpeg menu line wasn't found; add the snippet by hand (see README.md)")
        text = text.replace(anchor, anchor + SNIPPET.replace("\n", nl))
        open(path, "w", encoding="utf-8", newline="").write(text)
        print("main_window.cpp: menu entry added")
    add_mod_manager_strings.main(os.path.join(studio, "i18n"))


if __name__ == "__main__":
    main(sys.argv[1])
