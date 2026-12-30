"""Player Profiles in a Question Studio v0.3.32-1 source tree (called by apply.py). The menu entry shows while the patch
"player-profiles" is on. Texts are English; player_profiles_i18n.json has the translations (Greek so far)."""
import json
import os
import shutil
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.abspath(__file__))

LANGUAGES = "cs da de el en es fi fr hr it nl no pt ru sv".split()

MENU = '''    // Patch player-profiles.
    auto *playerProfiles = menu->addAction(studio::profiles::menuText(), this, [this] {
        visibleDialog = studio::profiles::open(studio.buildSettings()["runtimeRoot"].toString(), this);
    });
    playerProfiles->setObjectName("playerProfiles");
    playerProfiles->setVisible(false);
    studio::profiles::watch(this, [this] { return studio.buildSettings()["runtimeRoot"].toString(); });
    connect(menu, &QMenu::aboutToShow, this, [playerProfiles] {
        playerProfiles->setText(studio::profiles::menuText());
        playerProfiles->setVisible(studio::patches::on("player-profiles"));
    });
'''


def apply(studio, edit, chain, once, after):
    for name in ("player_profiles.h", "player_profiles.cpp"):
        shutil.copyfile(os.path.join(HERE, name), os.path.join(studio, "src", name))
    edit(os.path.join(studio, "CMakeLists.txt"), "src/player_profiles.cpp",
         after("src/mod_setup.cpp src/mod_setup.h", " src/player_profiles.cpp src/player_profiles.h"))
    edit(os.path.join(studio, "src", "main_window.cpp"), "player_profiles.h", chain(
        after('#include "studio_patches.h"\n', '#include "player_profiles.h"\n'),
        after("    studio::patches::installMenu(menu, menu->addSeparator(), this, patchHost);\n", MENU)))
    tests = open(os.path.join(HERE, "tests", "player_profiles_tests.inc"), encoding="utf-8").read()
    edit(os.path.join(studio, "tests", "ui_test.cpp"), "player_profiles.h", chain(
        after('#include "studio_patches.h"\n', '#include "player_profiles.h"\n'),
        once("    void galleryDiscIdentity() {\n", tests + "    void galleryDiscIdentity() {\n")))
    texts = json.load(open(os.path.join(HERE, "player_profiles_i18n.json"), encoding="utf-8"))
    for code in LANGUAGES:
        # Studio's tests want every text in every language; English where there is no translation yet.
        messages = texts.get(code) or {s: s for s in texts["el"]}
        context = "    <context>\n        <name>PlayerProfiles</name>\n" + "".join(
            "        <message>\n            <source>%s</source>\n            <translation>%s</translation>\n"
            "        </message>\n" % (escape(s), escape(t)) for s, t in messages.items()) + "    </context>\n"
        edit(os.path.join(studio, "i18n", "studio_%s.ts" % code), "<name>PlayerProfiles</name>",
             once("</TS>", context + "</TS>"))
