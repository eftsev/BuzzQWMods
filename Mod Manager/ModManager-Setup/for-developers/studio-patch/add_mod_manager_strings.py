"""Adds the Studio strings of the "Mod manager…" menu entry to all studio/i18n/studio_*.ts files.

    python add_mod_manager_strings.py <path to studio/i18n>

Safe to run twice: strings that are already present are skipped.
"""
import os
import re
import sys
from xml.sax.saxutils import escape

SRC = [
    "Menedżer modów…",
    "Menedżer modów",
    "Menedżer modów nie jest zainstalowany w tym folderze. Uruchom Install-ModManager.bat z paczki Buzz Mod Manager i wybierz ten folder: %1",
    "Nie można uruchomić menedżera modów.",
]
T = {
    "en": ["Mod manager…", "Mod manager", "Mod Manager isn't installed in this folder. Run Install-ModManager.bat from the Buzz Mod Manager package and choose this folder: %1", "Can't start the Mod Manager."],
    "de": ["Mod-Manager…", "Mod-Manager", "Der Mod-Manager ist in diesem Ordner nicht installiert. Starte Install-ModManager.bat aus dem Buzz-Mod-Manager-Paket und wähle diesen Ordner: %1", "Der Mod-Manager kann nicht gestartet werden."],
    "fr": ["Gestionnaire de mods…", "Gestionnaire de mods", "Le gestionnaire de mods n'est pas installé dans ce dossier. Lancez Install-ModManager.bat depuis le paquet Buzz Mod Manager et choisissez ce dossier : %1", "Impossible de lancer le gestionnaire de mods."],
    "it": ["Gestore mod…", "Gestore mod", "Il gestore mod non è installato in questa cartella. Avvia Install-ModManager.bat dal pacchetto Buzz Mod Manager e scegli questa cartella: %1", "Impossibile avviare il gestore mod."],
    "es": ["Gestor de mods…", "Gestor de mods", "El gestor de mods no está instalado en esta carpeta. Ejecuta Install-ModManager.bat del paquete Buzz Mod Manager y elige esta carpeta: %1", "No se puede iniciar el gestor de mods."],
    "nl": ["Modbeheer…", "Modbeheer", "Modbeheer is niet in deze map geïnstalleerd. Start Install-ModManager.bat uit het Buzz Mod Manager-pakket en kies deze map: %1", "Modbeheer kan niet worden gestart."],
    "pt": ["Gestor de mods…", "Gestor de mods", "O gestor de mods não está instalado nesta pasta. Execute Install-ModManager.bat do pacote Buzz Mod Manager e escolha esta pasta: %1", "Não é possível iniciar o gestor de mods."],
    "sv": ["Modhanterare…", "Modhanterare", "Modhanteraren är inte installerad i den här mappen. Kör Install-ModManager.bat från Buzz Mod Manager-paketet och välj den här mappen: %1", "Det går inte att starta modhanteraren."],
    "da": ["Modhåndtering…", "Modhåndtering", "Modhåndteringen er ikke installeret i denne mappe. Kør Install-ModManager.bat fra Buzz Mod Manager-pakken, og vælg denne mappe: %1", "Modhåndteringen kan ikke startes."],
    "no": ["Modbehandler…", "Modbehandler", "Modbehandleren er ikke installert i denne mappen. Kjør Install-ModManager.bat fra Buzz Mod Manager-pakken og velg denne mappen: %1", "Kan ikke starte modbehandleren."],
    "fi": ["Modien hallinta…", "Modien hallinta", "Modien hallintaa ei ole asennettu tähän kansioon. Suorita Install-ModManager.bat Buzz Mod Manager -paketista ja valitse tämä kansio: %1", "Modien hallintaa ei voi käynnistää."],
    "ru": ["Менеджер модов…", "Менеджер модов", "Менеджер модов не установлен в этой папке. Запустите Install-ModManager.bat из пакета Buzz Mod Manager и выберите эту папку: %1", "Не удаётся запустить менеджер модов."],
    "cs": ["Správce modů…", "Správce modů", "Správce modů není v této složce nainstalován. Spusťte Install-ModManager.bat z balíčku Buzz Mod Manager a vyberte tuto složku: %1", "Správce modů nelze spustit."],
    "el": ["Διαχείριση mod…", "Διαχείριση mod", "Η Διαχείριση mod δεν είναι εγκατεστημένη σε αυτόν τον φάκελο. Τρέξε το Install-ModManager.bat από το πακέτο Buzz Mod Manager και διάλεξε αυτόν τον φάκελο: %1", "Δεν είναι δυνατή η εκκίνηση της Διαχείρισης mod."],
    "hr": ["Upravitelj modova…", "Upravitelj modova", "Upravitelj modova nije instaliran u ovoj mapi. Pokreni Install-ModManager.bat iz paketa Buzz Mod Manager i odaberi ovu mapu: %1", "Nije moguće pokrenuti upravitelj modova."],
}


def main(folder: str) -> None:
    for code, translations in T.items():
        path = os.path.join(folder, f"studio_{code}.ts")
        if not os.path.exists(path):
            print(f"skip {code}: no {path}")
            continue
        text = open(path, encoding="utf-8", newline="").read()
        nl = "\r\n" if "\r\n" in text else "\n"
        match = re.search(r"<context>\s*<name>Main</name>", text)
        end = text.index("</context>", match.end())
        block = text[match.end():end]
        add = ""
        for source, translation in zip(SRC, translations):
            if f"<source>{escape(source)}</source>" in block:
                continue
            add += (f"{nl}        <message>{nl}            <location filename=\"../src/main_window.cpp\" />{nl}"
                    f"            <source>{escape(source)}</source>{nl}"
                    f"            <translation>{escape(translation)}</translation>{nl}        </message>")
        head = text[:end].rstrip(" ").rstrip("\r\n")
        text = head + add + nl + "    " + text[end:]
        open(path, "w", encoding="utf-8", newline="").write(text)
        print(code, add.count("<message>"), "added")


if __name__ == "__main__":
    main(sys.argv[1])
