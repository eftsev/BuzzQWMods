# Question Studio: "Mod manager…" menu entry

Adds **Mod manager…** to Studio's `···` menu, after "Media engine (FFmpeg)". It opens
`BuzzModManager.exe` from Studio's own folder. If the Mod Manager isn't installed there, it says so and
names the folder.

## 1. `studio/src/main_window.cpp`

After the line
`menu->addAction(P("Silnik mediów (FFmpeg)"), this, [this] { chooseMediaFfmpeg(); });`
add:

```cpp
    // Buzz Mod Manager is a separate program installed next to Studio (Install-ModManager.bat).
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
```

The includes it needs (QCoreApplication, QDir, QFileInfo, QMessageBox, QProcess) are already in that file.

## 2. Translations

```
python add_mod_manager_strings.py <repo>/build-files/studio/i18n
```

This adds the 4 strings to all 15 `studio_*.ts` files, in context `Main`. It's safe to run twice.

Tested on Studio 0.3.0 (Qt 6.8.3): all 7 ctest suites pass.
