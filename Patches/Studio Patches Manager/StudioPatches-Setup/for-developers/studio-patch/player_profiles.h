#pragma once
// Patch player-profiles: the players saved by the game (names, characters, looks and totals).
//
// The game's save (SAVEDATA, 196608 bytes, big endian) keeps 32 profiles of 896 bytes from 35052:
//   +0 country, UTF-16 [4]   +8 name, UTF-16 [32]   +72 name again
//   +136 used   +148 games   +152 won   +156 last place   +164 rounds   +168 rounds won   +176 rounds chosen
//   +180 character   +184 its place in the list   +204 skin (from 0)   +208 buzzer sound (all ffffffff in an unused one)
//   +216 seconds played (float)   +220 seconds of answering (float)   +320 costume changes
//   +328 7 x (answered, correct)      +384 32 round types x (?, played, ?, won)
// and from 64172 a 32 x 32 table of who did what to whom, by profile number. Deleting a profile in the game
// blanks its record and clears its row and column; so does this. Checked against the game's own code.
#include <QByteArray>
#include <QDialog>
#include <QHash>
#include <QImage>
#include <QJsonObject>
#include <QString>
#include <QSet>
#include <QVector>
#include <functional>

namespace studio::profiles {
struct Stats {
    QString name;
    int games = 0, won = 0, last = 0, rounds = 0, roundsWon = 0, answered = 0, correct = 0;
    double seconds = 0;
};
// Profiles taken out of a save: whole records, and what they did to each other (records x records).
struct Set {
    QVector<QByteArray> records;
    QVector<quint32> versus;
    QVector<QJsonObject> used; // what each one's history says (see below), or empty
};
enum class Clash { Combine, Replace, Skip };
struct Added {
    int added = 0, combined = 0, replaced = 0, skipped = 0;
    QString error; // nothing was changed
};

bool valid(const QByteArray &save);
QVector<int> used(const QByteArray &save); // slots
Stats stats(const QByteArray &record);
Set take(const QByteArray &save, const QVector<int> &which);
void remove(QByteArray &save, const QVector<int> &which);
// Players are matched by name. Combining the same history again changes nothing.
Added add(QByteArray &save, const Set &set, Clash clash);

QByteArray toFile(const Set &set); // .buzzprofiles
// A .buzzprofiles file or a whole SAVEDATA.
bool fromFile(const QByteArray &data, Set &set);

// The game saves only the last character, skin and buzzer sound. What a player used most is counted here, in
// <runtime>/profile-history.json, by name: {"name", "games", "characters": {"41": 2}, "skins": {"41/1": 2},
// "buzzers": {"12": 2}, "latest": look, "default": look}. "games" is how many games the save had at the last look,
// "latest" the look of the last of them, "default" the look chosen for the next ones ({"character", "skin", "buzzer"}).
struct Look {
    int character = -1, skin = -1, buzzer = -1;
    bool operator==(const Look &o) const { return character == o.character && skin == o.skin && buzzer == o.buzzer; }
};
Look look(const QByteArray &record);
QString historyPath(const QString &savePath);
QJsonObject readHistory(const QString &savePath); // the players
bool writeHistory(const QString &savePath, const QJsonObject &players);
// Counts the games played since the last time, with the look each player has now. A player seen for the first
// time starts with all their games on that look.
QJsonObject counted(QJsonObject players, const QByteArray &save);
// After add(): the imported games count for the look they were played with.
QJsonObject imported(QJsonObject players, const QByteArray &before, const QByteArray &after, const Set &set, Clash clash);
Look latestLook(const QJsonObject &player, const Look &now);
Look defaultLook(const QJsonObject &player); // character -1: none
void setDefaultLook(QJsonObject &player, const Look &look);
// The characters of the prepared game in the order of its list, and how many skins each has. The game goes by the
// place in that list, which the save has next to the character.
struct Cast {
    QVector<int> ids;
    QHash<int, int> skins;
};
Cast cast(const QString &runtime);
// Gives every player with a default that look in the save, which is what the game offers them next. A character
// that is not in the game now is left for later. Returns whether anything changed.
bool applyDefaults(QByteArray &save, const QJsonObject &players, const Cast &cast);
// At start the game replaces saved characters it doesn't know, and learns about added ones only from archives in the
// mods' own "assets" folders. A mod built with Configure puts its characters into the game's files instead, so its
// folder gets a copy of the game's current GLOBALSCRIPTS.PAK (the same content: nothing else changes).
void shareCharacters(const QString &runtime);
// Texts for the table: character, skin, buzzer sound; "–" if there is none.
QStringList mostUsed(const QJsonObject &player, const Look &now);
QStringList lookTexts(const Look &look);
// The most used skin (with its character) and buzzer sound.
Look mostUsedLook(const QJsonObject &player, const Look &now);
// The game's own pictures from its skin select screen, read from the player's prepared game; none are in this code.
// Keys are "character/skin". A picture that isn't there is left out.
QHash<QString, QImage> skinPictures(const QString &runtime, const QSet<QString> &wanted);
// Keeps counting while Studio is open and the patch is on, and puts the default looks back after a game.
void watch(QObject *owner, const std::function<QString()> &runtime);

// The save below a BuzzPrepare, runtime or savedata folder, or empty.
QString findSave(const QString &folder);
// Whether the game next to this save is running (it would overwrite the change).
bool gameRunning(const QString &savePath);

// Makes a backup in <runtime>/profile-backups and replaces the save. `before` must still be its content.
// Returns an error, or empty.
QString replaceSave(const QString &path, const QByteArray &before, const QByteArray &after);

QString menuText();
// `runtime` is used if this Studio has no game of its own.
QDialog *open(const QString &runtime, QWidget *parent);
} // namespace studio::profiles
