#include "player_profiles.h"
#include "pack_format.h"
#include "studio_patches.h"
#include <QComboBox>
#include <QCoreApplication>
#include <QDateTime>
#include <QDir>
#include <QFile>
#include <QFileDialog>
#include <QFileInfo>
#include <QFrame>
#include <QGuiApplication>
#include <QGridLayout>
#include <QHash>
#include <QHBoxLayout>
#include <QHeaderView>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLabel>
#include <QListWidget>
#include <QMessageBox>
#include <QPainter>
#include <QPainterPath>
#include <QPushButton>
#include <QRegularExpression>
#include <QSaveFile>
#include <QScreen>
#include <QScrollArea>
#include <QStackedWidget>
#include <QTableWidget>
#include <QTimer>
#include <QVBoxLayout>
#include <QtEndian>
#include <algorithm>
#include <cmath>
#include <cstring>
#include <functional>
#include <memory>

namespace studio::profiles {
namespace {
constexpr int saveSize = 196608, firstRecord = 35052, recordSize = 896, slotCount = 32, versusAt = 64172;
constexpr int nameAt = 8, usedAt = 136, gamesAt = 148, wonAt = 152, lastAt = 156, roundsAt = 164, roundsWonAt = 168,
              chosenAt = 176, secondsAt = 216, answerSecondsAt = 220, costumesAt = 320, questionsAt = 328, typesAt = 384,
              characterAt = 180, placeAt = 184, skinAt = 204, buzzerAt = 208, buzzerCount = 30;

QString tr(const char *text) { return QCoreApplication::translate("PlayerProfiles", text); }
quint32 get(const QByteArray &d, int at) { return qFromBigEndian<quint32>(d.constData() + at); }
void put(QByteArray &d, int at, quint32 v) { qToBigEndian(v, d.data() + at); }
float getFloat(const QByteArray &d, int at) {
    const quint32 bits = get(d, at);
    float v;
    std::memcpy(&v, &bits, sizeof v);
    return std::isfinite(v) && v > 0 ? v : 0.f;
}
void putFloat(QByteArray &d, int at, float v) {
    quint32 bits;
    std::memcpy(&bits, &v, sizeof bits);
    put(d, at, bits);
}
int versusCell(int row, int column) { return versusAt + 4 * (slotCount * row + column); }
QByteArray record(const QByteArray &save, int slot) { return save.mid(firstRecord + recordSize * slot, recordSize); }
void setRecord(QByteArray &save, int slot, const QByteArray &r) {
    save.replace(firstRecord + recordSize * slot, recordSize, r);
}
bool isUsed(const QByteArray &r) { return get(r, usedAt) != 0; }
QString nameOf(const QByteArray &r) {
    QString name;
    for (int i = 0; i < 32; ++i) {
        const auto c = qFromBigEndian<quint16>(r.constData() + nameAt + 2 * i);
        if (!c)
            break;
        name += QChar(c);
    }
    return name.trimmed();
}
void clearVersus(QByteArray &save, int slot) {
    for (int i = 0; i < slotCount; ++i) {
        put(save, versusCell(slot, i), 0);
        put(save, versusCell(i, slot), 0);
    }
}
void blank(QByteArray &save, int slot) {
    QByteArray r(recordSize, '\0');
    for (const int at : {180, 184, 204, 208})
        put(r, at, 0xffffffff);
    setRecord(save, slot, r);
    clearVersus(save, slot);
}
// The totals that add up. Everything else (look, best game, last result) stays the player's own.
QVector<int> counters() {
    QVector<int> at{gamesAt, wonAt, lastAt, roundsAt, roundsWonAt, chosenAt, costumesAt};
    for (int i = 0; i < 14; ++i)
        at << questionsAt + 4 * i;
    for (int i = 0; i < 32; ++i)
        at << typesAt + 16 * i + 4 << typesAt + 16 * i + 12;
    return at;
}
bool sameHistory(const QByteArray &a, const QByteArray &b) {
    for (const int at : counters())
        if (get(a, at) != get(b, at))
            return false;
    return get(a, secondsAt) == get(b, secondsAt) && get(a, answerSecondsAt) == get(b, answerSecondsAt);
}
quint32 sum(quint32 a, quint32 b) { return quint32(std::min<quint64>(quint64(a) + b, 0x7fffffff)); }

QByteArray readFile(const QString &path) {
    QFile f(path);
    return f.open(QIODevice::ReadOnly) && f.size() <= 64 * 1024 * 1024 ? f.readAll() : QByteArray();
}
QString runtimeOf(const QString &savePath) { // …/runtime/gamedata/dev_hdd0/home/N/savedata/ID/SAVEDATA
    QDir dir(QFileInfo(savePath).absolutePath());
    while (dir.dirName() != "gamedata")
        if (!dir.cdUp())
            return {};
    return dir.cdUp() ? dir.absolutePath() : QString();
}
} // namespace

bool valid(const QByteArray &d) {
    return d.size() == saveSize && d.mid(16, 16) == "MAGICSAVESUPPORT" &&
           d.mid(336, 15) == QByteArray("ProfileManager\0", 15) && get(d, 35008) == 0xd0d0baba &&
           d.mid(63728, 16) == "[SENTINEL-BYTES]" && d.mid(304, 11) == "TrophyJudge" && get(d, 324) == 35008;
}

QVector<int> used(const QByteArray &save) {
    QVector<int> out;
    for (int i = 0; valid(save) && i < slotCount; ++i)
        if (isUsed(record(save, i)))
            out << i;
    return out;
}

Stats stats(const QByteArray &r) {
    Stats s;
    s.name = nameOf(r);
    s.games = int(get(r, gamesAt));
    s.won = int(get(r, wonAt));
    s.last = int(get(r, lastAt));
    s.rounds = int(get(r, roundsAt));
    s.roundsWon = int(get(r, roundsWonAt));
    s.seconds = getFloat(r, secondsAt);
    for (int i = 0; i < 7; ++i) {
        s.answered += int(get(r, questionsAt + 8 * i));
        s.correct += int(get(r, questionsAt + 8 * i + 4));
    }
    return s;
}

Set take(const QByteArray &save, const QVector<int> &which) {
    Set out;
    for (const int row : which) {
        out.records << record(save, row);
        for (const int column : which)
            out.versus << get(save, versusCell(row, column));
    }
    return out;
}

void remove(QByteArray &save, const QVector<int> &which) {
    for (const int slot : which)
        blank(save, slot);
}

Added add(QByteArray &save, const Set &set, Clash clash) {
    Added out;
    const int n = int(set.records.size());
    if (!valid(save) || set.versus.size() != n * n) {
        out.error = tr("This is not a Buzz! Quiz World save.");
        return out;
    }
    auto next = save;
    QVector<int> target(n, -1); // where each one's rivalries go
    for (int i = 0; i < n; ++i) {
        const auto &r = set.records[i];
        if (r.size() != recordSize || !isUsed(r) || nameOf(r).isEmpty()) {
            ++out.skipped;
            continue;
        }
        int slot = -1, empty = -1;
        for (int k = 0; k < slotCount; ++k) {
            const auto mine = record(next, k);
            if (!isUsed(mine)) {
                if (empty < 0)
                    empty = k;
            } else if (slot < 0 && nameOf(mine).compare(nameOf(r), Qt::CaseInsensitive) == 0) {
                slot = k;
            }
        }
        if (slot < 0) {
            if (empty < 0) {
                out = {};
                out.error = tr("The game keeps at most 32 players. Delete some first.");
                return out;
            }
            clearVersus(next, empty);
            setRecord(next, empty, r);
            target[i] = empty;
            ++out.added;
            continue;
        }
        auto mine = record(next, slot);
        if (clash == Clash::Skip || mine == r || (clash == Clash::Combine && sameHistory(mine, r))) {
            ++out.skipped;
        } else if (clash == Clash::Replace) {
            clearVersus(next, slot);
            setRecord(next, slot, r);
            target[i] = slot;
            ++out.replaced;
        } else {
            for (const int at : counters())
                put(mine, at, sum(get(mine, at), get(r, at)));
            for (const int at : {secondsAt, answerSecondsAt})
                putFloat(mine, at, getFloat(mine, at) + getFloat(r, at));
            setRecord(next, slot, mine);
            target[i] = slot;
            ++out.combined;
        }
    }
    for (int a = 0; a < n; ++a)
        for (int b = 0; b < n; ++b)
            if (target[a] >= 0 && target[b] >= 0 && target[a] != target[b]) {
                const int at = versusCell(target[a], target[b]);
                put(next, at, sum(get(next, at), set.versus[n * a + b]));
            }
    save = next;
    return out;
}

Look look(const QByteArray &r) { return {int(get(r, characterAt)), int(get(r, skinAt)), int(get(r, buzzerAt))}; }

QString historyPath(const QString &savePath) {
    const auto runtime = runtimeOf(savePath);
    return runtime.isEmpty() ? savePath + "-profile-history.json" : runtime + "/profile-history.json";
}
QJsonObject readHistory(const QString &savePath) {
    return QJsonDocument::fromJson(readFile(historyPath(savePath))).object()["players"].toObject();
}
bool writeHistory(const QString &savePath, const QJsonObject &players) {
    const auto text =
        QJsonDocument(QJsonObject{{"format", 1}, {"type", "buzz-quiz-world-history"}, {"players", players}}).toJson();
    const auto old = readFile(historyPath(savePath));
    if (old == text)
        return true;
    if (!old.isEmpty() && !QJsonDocument::fromJson(old).isObject()) // damaged: keep it aside
        QFile::copy(historyPath(savePath), historyPath(savePath) + ".damaged");
    QSaveFile out(historyPath(savePath));
    return out.open(QIODevice::WriteOnly) && out.write(text) == text.size() && out.commit();
}

namespace {
constexpr const char *kinds[] = {"characters", "skins", "buzzers"};
QString keyOf(const QByteArray &r) { return nameOf(r).toCaseFolded(); }
int gamesOf(const QByteArray &r) { return int(get(r, gamesAt)); }
void credit(QJsonObject &player, const Look &l, int games) {
    if (games <= 0 || l.character < 0)
        return;
    const auto count = [&](const char *kind, int value, const QString &key) {
        if (value < 0)
            return;
        auto all = player[QLatin1String(kind)].toObject();
        all[key] = all[key].toInt() + games;
        player[QLatin1String(kind)] = all;
    };
    count(kinds[0], l.character, QString::number(l.character));
    count(kinds[1], l.skin, QStringLiteral("%1/%2").arg(l.character).arg(l.skin));
    count(kinds[2], l.buzzer, QString::number(l.buzzer));
}
QJsonObject toJson(const Look &l) { return {{"character", l.character}, {"skin", l.skin}, {"buzzer", l.buzzer}}; }
Look fromJson(const QJsonObject &o) { return {o["character"].toInt(-1), o["skin"].toInt(-1), o["buzzer"].toInt(-1)}; }
QJsonObject firstSeen(const QByteArray &r) {
    QJsonObject player{{"name", nameOf(r)}, {"games", gamesOf(r)}, {"latest", toJson(look(r))}};
    credit(player, look(r), gamesOf(r));
    return player;
}
} // namespace

QJsonObject counted(QJsonObject players, const QByteArray &save) {
    for (const int slot : used(save)) {
        const auto r = record(save, slot);
        const auto key = keyOf(r);
        auto player = players[key].toObject();
        const int seen = player.value("games").toInt(), games = gamesOf(r);
        if (player.isEmpty() || games < seen) { // fewer games: another player with that name
            player = firstSeen(r);
        } else {
            credit(player, look(r), games - seen);
            player["games"] = games;
            // Without a new game the save may just have the default look in it.
            if (games > seen || !player.contains("latest"))
                player["latest"] = toJson(look(r));
        }
        players[key] = player;
    }
    return players;
}

QJsonObject imported(QJsonObject players, const QByteArray &before, const QByteArray &after, const Set &set, Clash clash) {
    const auto find = [](const QByteArray &save, const QString &key) {
        for (const int slot : used(save))
            if (keyOf(record(save, slot)) == key)
                return record(save, slot);
        return QByteArray();
    };
    for (int i = 0; i < set.records.size(); ++i) {
        const auto &r = set.records[i];
        const auto key = keyOf(r);
        const auto old = find(before, key), now = find(after, key);
        if (now.isEmpty() || now == old)
            continue;
        auto theirs = set.used.value(i);
        if (theirs.isEmpty() || theirs["games"].toInt() != gamesOf(r))
            theirs = firstSeen(r);
        if (old.isEmpty() || clash == Clash::Replace) {
            players[key] = theirs;
            continue;
        }
        auto mine = players[key].toObject();
        for (const auto *kind : kinds) {
            auto all = mine[QLatin1String(kind)].toObject();
            const auto more = theirs[QLatin1String(kind)].toObject();
            for (auto it = more.begin(); it != more.end(); ++it)
                all[it.key()] = all[it.key()].toInt() + it.value().toInt();
            mine[QLatin1String(kind)] = all;
        }
        mine["name"] = nameOf(now);
        mine["games"] = gamesOf(now);
        players[key] = mine;
    }
    return players;
}

namespace {
QString characterName(int id) {
    static const QHash<int, const char *> names{
        {2, "Dwayne"},    {3, "Pelvis"},     {4, "Claude"},   {5, "Stevie"}, {6, "Quizman"}, {7, "Overlord"}, {8, "Trixie"},
        {9, "Cheery"},    {12, "Gina"},      {13, "Ash"},     {18, "Leon"},  {24, "El Hefe"}, {25, "Sakura"}, {32, "Donna"},
        {34, "Aorta"},    {35, "Rockelle"},  {36, "Ballerina"}, {37, "Hugo"}, {38, "Larry"}, {39, "General"}, {40, "Gran"},
        {41, "Arthur"},   {42, "Flora"},     {43, "Yogi"},    {44, "Razor"}, {46, "Robbie"}};
    if (id < 0)
        return QStringLiteral("–");
    return names.contains(id) ? tr(names[id]) : tr("Character %1").arg(id);
}
QString skinName(int character, int skin) {
    return character < 0 || skin < 0 ? QStringLiteral("–")
                                     : QStringLiteral("%1 %2").arg(characterName(character)).arg(skin + 1);
}
QString buzzerName(int id) {
    static const char *const names[] = {
        "Baby",   "Belch", "Brass",  "Buzzer",  "Chipmunk",  "Chuckle", "Clown",    "Cow",  "Cuckoo", "Didgeridoo",
        "Dive",   "DJ",    "Doorbell", "Girl laugh", "Jazz", "Kazoo",   "Knight",   "Monkey", "Punchline", "Referee",
        "Ricochet", "Rock", "School", "Siren",   "Squeaky",  "Stadium", "Tequila",  "Train", "Warning", "Whip"};
    if (id < 0)
        return QStringLiteral("–");
    return id < int(std::size(names)) ? tr(names[id]) : tr("Sound %1").arg(id + 1);
}
} // namespace

QStringList lookTexts(const Look &l) {
    return {characterName(l.character), skinName(l.character, l.skin), buzzerName(l.buzzer)};
}
namespace {
QString skinKey(const Look &l) { return QStringLiteral("%1/%2").arg(l.character).arg(l.skin); }
// Equal counts: the one in use now, if it is among them.
QString top(const QJsonObject &player, const char *kind, const QString &current) {
    const auto all = player[QLatin1String(kind)].toObject();
    QString best;
    int count = 0;
    for (auto it = all.begin(); it != all.end(); ++it) {
        const int v = it.value().toInt();
        if (v > count || (v == count && v > 0 && it.key() == current)) {
            best = it.key();
            count = v;
        }
    }
    return best;
}
int idOf(const QString &key) { return key.isEmpty() ? -1 : key.toInt(); }
} // namespace
Look mostUsedLook(const QJsonObject &player, const Look &now) {
    const auto skin = top(player, kinds[1], skinKey(now));
    return {idOf(skin.section('/', 0, 0)), idOf(skin.section('/', 1)), idOf(top(player, kinds[2], QString::number(now.buzzer)))};
}
QStringList mostUsed(const QJsonObject &player, const Look &now) {
    const auto l = mostUsedLook(player, now);
    return {characterName(idOf(top(player, kinds[0], QString::number(now.character)))), skinName(l.character, l.skin),
            buzzerName(l.buzzer)};
}

namespace {
// The game's textures: "segs" blocks (deflate) around a list of textures, each found by the hash of its name.
QByteArray unpackSegments(const QByteArray &d) {
    if (!d.startsWith("segs") || d.size() < 16)
        return d;
    const int count = qFromBigEndian<quint16>(d.constData() + 6);
    QByteArray out;
    for (int i = 0; i < count; ++i) {
        const int row = 16 + 8 * i;
        if (row + 8 > d.size())
            return {};
        const int packed = qFromBigEndian<quint16>(d.constData() + row), full = qFromBigEndian<quint16>(d.constData() + row + 2);
        const quint32 at = get(d, row + 4);
        const auto part = d.mid(at & ~1u, packed ? packed : 65536);
        out += at & 1 ? pack::inflateZipMember(part, full ? full : 65536) : part;
    }
    return out;
}
quint32 textureHash(const QString &name) {
    quint32 crc = 0xffffffff;
    for (const uchar c : (name + ".GTF").toUpper().toLatin1()) {
        crc ^= c;
        for (int i = 0; i < 8; ++i)
            crc = crc >> 1 ^ (crc & 1 ? 0xedb88320u : 0);
    }
    return crc; // not inverted at the end, unlike a ZIP's
}
// `d` from its 128-byte header; DXT1 only, which all of these pictures are.
QImage textureImage(const QByteArray &d) {
    if (d.size() < 128 || (uchar(d[24]) & ~0x60) != 0x86)
        return {};
    const int w = qFromBigEndian<quint16>(d.constData() + 32), h = qFromBigEndian<quint16>(d.constData() + 34);
    if (!w || !h || w > 2048 || h > 2048 || w % 4 || h % 4 || d.size() < 128 + w * h / 2)
        return {};
    QImage image(w, h, QImage::Format_RGB32);
    const auto *block = reinterpret_cast<const uchar *>(d.constData()) + 128;
    for (int y = 0; y < h; y += 4)
        for (int x = 0; x < w; x += 4, block += 8) {
            const int c[2] = {qFromLittleEndian<quint16>(block), qFromLittleEndian<quint16>(block + 2)};
            const quint32 bits = qFromLittleEndian<quint32>(block + 4);
            int p[4][3];
            for (int i = 0; i < 2; ++i) {
                p[i][0] = (c[i] >> 11 & 31) * 255 / 31;
                p[i][1] = (c[i] >> 5 & 63) * 255 / 63;
                p[i][2] = (c[i] & 31) * 255 / 31;
            }
            for (int k = 0; k < 3; ++k) {
                p[2][k] = c[0] > c[1] ? (2 * p[0][k] + p[1][k]) / 3 : (p[0][k] + p[1][k]) / 2;
                p[3][k] = c[0] > c[1] ? (p[0][k] + 2 * p[1][k]) / 3 : 0;
            }
            for (int i = 0; i < 16; ++i) {
                const auto *q = p[bits >> 2 * i & 3];
                reinterpret_cast<QRgb *>(image.scanLine(y + i / 4))[x + i % 4] = qRgb(q[0], q[1], q[2]);
            }
        }
    return image;
}
} // namespace

Look latestLook(const QJsonObject &player, const Look &now) {
    return player.contains("latest") ? fromJson(player["latest"].toObject()) : now;
}
Look defaultLook(const QJsonObject &player) { return fromJson(player["default"].toObject()); }
void setDefaultLook(QJsonObject &player, const Look &l) {
    if (l.character < 0)
        player.remove("default");
    else
        player["default"] = toJson(l);
}

namespace {
const QString discFolder = QStringLiteral("/disc/PS3_GAME/USRDIR/GAME/");
QString scriptsFile(const QString &runtime) {
    const auto newer = runtime + "/dev_hdd0/game/BCES00647/USRDIR/Patched/GLOBALSCRIPTS.SDAT.dec";
    return QFileInfo::exists(newer) ? newer : runtime + discFolder + "GLOBALSCRIPTS.PAK";
}
// Each character's script names its pictures in the order of its skins (also those that mods added).
QStringList pictureNames(pack::Archive &scripts, const QString &character) {
    static const QRegularExpression picture("[A-Za-z0-9]+_GUI_COSTUME_SEL_[A-Za-z0-9_]+");
    QStringList list;
    const auto file = "Global/SCRIPTS/character_" + character + ".clu";
    if (scripts.entries.contains(file))
        for (auto it = picture.globalMatch(QString::fromLatin1(scripts.read(file))); it.hasNext();)
            if (const auto name = it.next().captured(); !list.contains(name))
                list << name;
    return list;
}
// The first list in characterlist.clu (compiled Lua 5.1, big endian), read the way the game's PC port reads it.
QVector<int> characterList(const QByteArray &d) {
    if (d.size() < 36 || !d.startsWith(QByteArray("\033Lua\121\0\0\4\4\4\4\0", 12)))
        return {};
    const quint32 words = get(d, 28);
    if (words < 51 || words > 71 || d.size() < qint64(36 + 4 * words))
        return {};
    qint64 at = 32 + 4 * words;
    const quint32 count = get(d, int(at));
    at += 4;
    QVector<int> constants;
    for (quint32 i = 0; i < count && count <= 128; ++i) {
        if (at + 5 > d.size() || d[at] != 4)
            return {};
        const quint32 n = get(d, int(at) + 1);
        at += 5;
        if (!n || n > d.size() - at)
            return {};
        const auto text = d.mid(at, n - 1);
        constants << (text.startsWith("Character_") ? text.mid(10).toInt() : 0);
        at += n;
    }
    QVector<int> ids;
    for (quint32 i = 0; i < words - 39; ++i) {
        const quint32 step = get(d, int(32 + 4 * (36 + i)));
        const int id = constants.value(int(step >> 14));
        if ((step & 16383) != (1u | (i + 2) << 6) || !id || ids.contains(id))
            return {};
        ids << id;
    }
    return ids;
}
QVector<int> characterList(pack::Archive &scripts) {
    const QString name = "Global/SCRIPTS/characterlist.clu";
    return scripts.entries.contains(name) ? characterList(scripts.read(name)) : QVector<int>();
}
} // namespace

Cast cast(const QString &runtime) {
    Cast out;
    if (runtime.isEmpty())
        return out;
    try {
        pack::Archive scripts(scriptsFile(runtime));
        out.ids = characterList(scripts);
        for (const int id : out.ids)
            out.skins[id] = int(pictureNames(scripts, QString::number(id)).size());
    } catch (const std::exception &) { // no prepared game here
    }
    return out;
}

bool applyDefaults(QByteArray &save, const QJsonObject &players, const Cast &cast) {
    bool changed = false;
    for (const int slot : used(save)) {
        auto r = record(save, slot);
        const auto l = defaultLook(players[keyOf(r)].toObject());
        const int place = int(cast.ids.indexOf(l.character));
        if (l.character < 0 || place < 0 || l.skin < 0 || l.skin >= cast.skins.value(l.character) || l.buzzer < 0 ||
            l.buzzer >= buzzerCount)
            continue;
        put(r, characterAt, quint32(l.character));
        put(r, placeAt, quint32(place));
        put(r, skinAt, quint32(l.skin));
        put(r, buzzerAt, quint32(l.buzzer));
        if (r != record(save, slot)) {
            setRecord(save, slot, r);
            changed = true;
        }
    }
    return changed;
}

void shareCharacters(const QString &runtime) {
    if (runtime.isEmpty())
        return;
    const QDir setups(runtime + "/mod-setup");
    const QFileInfo source(runtime + discFolder + "GLOBALSCRIPTS.PAK");
    for (const auto &id : setups.entryList(QDir::Dirs | QDir::NoDotAndDotDot)) {
        const auto folder = runtime + "/mods/" + id, target = folder + "/assets/GLOBALSCRIPTS.PAK";
        const QFileInfo copy(target);
        const auto state = QJsonDocument::fromJson(readFile(setups.filePath(id + "/state.json"))).object();
        const bool on = state["status"].toString() == "on" && QFileInfo::exists(folder + "/info") && source.isFile();
        if (on ? copy.size() == source.size() && copy.lastModified() >= source.lastModified() : !copy.exists())
            continue;
        if (!on) {
            QFile::remove(target);
            continue;
        }
        try {
            pack::Archive scripts(source.filePath());
            if (characterList(scripts).size() <= 12) // nothing the game wouldn't know
                continue;
        } catch (const std::exception &) {
            continue;
        }
        const auto data = readFile(source.filePath());
        QSaveFile out(target);
        if (data.size() == source.size() && QDir().mkpath(folder + "/assets") && out.open(QIODevice::WriteOnly) &&
            out.write(data) == data.size())
            out.commit(); // refused while the game has it open: next time
    }
}

QHash<QString, QImage> skinPictures(const QString &runtime, const QSet<QString> &wanted) {
    QHash<QString, QImage> out;
    if (runtime.isEmpty() || wanted.isEmpty())
        return out;
    try {
        QHash<quint32, QString> names;
        pack::Archive scripts(scriptsFile(runtime));
        QHash<QString, QStringList> lists;
        for (const auto &key : wanted) {
            const auto character = key.section('/', 0, 0);
            if (!lists.contains(character))
                lists[character] = pictureNames(scripts, character);
            if (const auto name = lists[character].value(key.section('/', 1).toInt()); !name.isEmpty())
                names[textureHash(name)] = key;
        }
        pack::Archive global(runtime + discFolder + "GLOBAL.PAK");
        const auto d = unpackSegments(global.read("Global/GRAPHICS/BZ3_GUI/ContSel.ete"));
        const int count = d.size() < 16 ? 0 : qFromBigEndian<quint16>(d.constData() + 4);
        for (int i = 0; i < count && 48 + 32 * i <= d.size(); ++i) {
            const int row = 16 + 32 * i;
            const auto key = names.value(get(d, row + 12));
            const qint64 at = qint64(row) + 8 + get(d, row + 16);
            if (key.isEmpty() || at + 128 > d.size())
                continue;
            if (const auto image = textureImage(d.mid(at, 128 + qint64(get(d, int(at) + 4)))); !image.isNull())
                out[key] = image;
        }
    } catch (const std::exception &) { // no prepared game here, or another version: cards show a letter
    }
    return out;
}

QByteArray toFile(const Set &set) {
    QJsonArray players, versus;
    for (int i = 0; i < set.records.size(); ++i) {
        const auto &r = set.records[i];
        const auto s = stats(r);
        players << QJsonObject{{"used", set.used.value(i)}, {"name", s.name}, {"games", s.games}, {"won", s.won}, {"lastPlace", s.last},
                               {"rounds", s.rounds}, {"roundsWon", s.roundsWon}, {"answered", s.answered},
                               {"correct", s.correct}, {"secondsPlayed", std::round(s.seconds)},
                               {"record", QString::fromLatin1(r.toBase64())}}; // only "record" and "used" are read back
    }
    for (const auto v : set.versus)
        versus << double(v);
    return QJsonDocument(QJsonObject{{"format", 1}, {"type", "buzz-quiz-world-profiles"}, {"players", players},
                                     {"versus", versus}})
        .toJson();
}

bool fromFile(const QByteArray &data, Set &set) {
    set = {};
    if (valid(data)) {
        set = take(data, used(data));
        return true;
    }
    const auto o = QJsonDocument::fromJson(data).object();
    if (o["type"].toString() != "buzz-quiz-world-profiles" || o["format"].toInt() != 1)
        return false;
    const auto players = o["players"].toArray(), versus = o["versus"].toArray();
    if (players.size() > slotCount || versus.size() != players.size() * players.size())
        return false;
    for (const auto &p : players) {
        const auto r = QByteArray::fromBase64(p.toObject()["record"].toString().toLatin1());
        if (r.size() != recordSize)
            return false;
        set.records << r;
        set.used << p.toObject()["used"].toObject();
    }
    for (const auto &v : versus)
        set.versus << quint32(std::clamp(v.toDouble(), 0.0, 2147483647.0));
    return true;
}

QString findSave(const QString &folder) {
    if (folder.isEmpty())
        return {};
    QString best;
    QDateTime newest;
    const auto look = [&](const QString &path) {
        const QFileInfo info(path);
        if (info.isFile() && info.size() == saveSize && (best.isEmpty() || info.lastModified() > newest) &&
            valid(readFile(path))) {
            best = info.absoluteFilePath();
            newest = info.lastModified();
        }
    };
    const QDir root(folder);
    look(root.filePath("SAVEDATA"));
    for (const auto *sub : {"", "game/runtime/", "BuzzPrepare/game/runtime/", "runtime/", "build-files/dist/runtime/",
                            "BuzzPrepare/build-files/dist/runtime/", "recompdata/game/runtime/"})
        for (const auto *data : {"gamedata/", "", "../../saves/"}) {
            const QDir home(root.filePath(QString::fromLatin1(sub) + data + "dev_hdd0/home"));
            for (const auto &user : home.entryList(QDir::Dirs | QDir::NoDotAndDotDot)) {
                const QDir saves(home.filePath(user + "/savedata"));
                for (const auto &id : saves.entryList(QDir::Dirs | QDir::NoDotAndDotDot))
                    look(saves.filePath(id + "/SAVEDATA"));
            }
            if (!best.isEmpty())
                return best;
        }
    return best;
}

bool gameRunning(const QString &savePath) {
#ifdef Q_OS_WIN
    // Windows does not open a running program for writing.
    const auto runtime = runtimeOf(savePath);
    QFile exe(QDir(runtime).filePath("../BuzzQuizWorldRecomp.exe"));
    return !runtime.isEmpty() && exe.exists() && !exe.open(QIODevice::ReadWrite | QIODevice::ExistingOnly);
#else
    Q_UNUSED(savePath)
    return false;
#endif
}

QString replaceSave(const QString &path, const QByteArray &before, const QByteArray &after) {
    if (!valid(before) || !valid(after))
        return tr("This is not a Buzz! Quiz World save.");
    if (gameRunning(path))
        return tr("The game is running and would overwrite the change. Close the game first.");
    if (readFile(path) != before)
        return tr("The game has saved since this window was opened. The list was read again; please repeat the change.");
    const auto runtime = runtimeOf(path);
    const QDir backups(runtime.isEmpty() ? QFileInfo(path).absolutePath() + "-profile-backups"
                                         : runtime + "/profile-backups");
    const auto stamp = QDateTime::currentDateTime().toString("yyyy-MM-dd HH-mm-ss-zzz");
    QSaveFile backup(backups.filePath(stamp + " SAVEDATA"));
    if (!QDir().mkpath(backups.path()) || !backup.open(QIODevice::WriteOnly) || backup.write(before) != before.size() ||
        !backup.commit())
        return tr("The backup could not be written, so nothing was changed: %1")
            .arg(QDir::toNativeSeparators(backup.fileName()));
    QSaveFile out(path);
    if (!out.open(QIODevice::WriteOnly) || out.write(after) != after.size() || !out.commit())
        return tr("Can't write %1.").arg(QDir::toNativeSeparators(path));
    return {};
}

namespace {
class Cell final : public QTableWidgetItem {
  public:
    Cell(const QString &text, double value) : QTableWidgetItem(text), value_(value) {
        setTextAlignment(Qt::AlignRight | Qt::AlignVCenter);
    }
    bool operator<(const QTableWidgetItem &other) const override {
        const auto *cell = dynamic_cast<const Cell *>(&other);
        return cell ? value_ < cell->value_ : QTableWidgetItem::operator<(other);
    }

  private:
    double value_;
};
QString shortText(const Look &l) { // the skin's text has the character's name in it
    return l.character < 0 ? QStringLiteral("–") : skinName(l.character, l.skin) + " · " + buzzerName(l.buzzer);
}
QString percent(int part, int all) {
    return all > 0 ? QString::number(std::lround(100.0 * part / all)) + '%' : QStringLiteral("–");
}

QTableWidget *makeTable() {
    auto *table = new QTableWidget;
    const QStringList headings{tr("Player"),     tr("Games"),   tr("Wins"),    tr("Win %"),       tr("Last place"), tr("Rounds"),
                               tr("Rounds won"), tr("Answers"), tr("Correct"), tr("Time played"),
                               tr("Most used\ncharacter"), tr("Most used\nskin"), tr("Most used\nbuzzer sound"),
                               tr("Latest\ncharacter"), tr("Latest\nskin"), tr("Latest\nbuzzer sound"),
                               tr("Default look")};
    table->setColumnCount(int(headings.size()));
    table->setHorizontalHeaderLabels(headings);
    table->verticalHeader()->hide();
    // Studio's style has no colours for tables: white on white with a light Windows theme.
    table->setStyleSheet("QTableWidget{background:#222239;color:#f5f3ff;gridline-color:#40405c;border:1px solid #40405c;}"
                         "QTableWidget::item:selected{background:#3a2f5c;color:#ffcf63;}");
    table->setEditTriggers(QAbstractItemView::NoEditTriggers);
    table->setSelectionBehavior(QAbstractItemView::SelectRows);
    table->setSelectionMode(QAbstractItemView::ExtendedSelection);
    table->horizontalHeader()->setSectionResizeMode(QHeaderView::ResizeToContents);
    table->horizontalHeader()->setSortIndicator(2, Qt::DescendingOrder);
    return table;
}

// `ids` (slot or position) are kept in the rows, so sorting is free.
void fillTable(QTableWidget *table, const QVector<QByteArray> &records, const QVector<int> &ids,
               const QVector<QJsonObject> &used) {
    table->setSortingEnabled(false);
    table->setRowCount(int(records.size()));
    QVector<int> order(records.size());
    for (int i = 0; i < order.size(); ++i)
        order[i] = i;
    std::stable_sort(order.begin(), order.end(), [&](int a, int b) { // equal wins: more rounds won first
        return stats(records[a]).roundsWon > stats(records[b]).roundsWon;
    });
    for (int row = 0; row < order.size(); ++row) {
        const auto s = stats(records[order[row]]);
        auto *name = new QTableWidgetItem(s.name);
        name->setData(Qt::UserRole, ids[order[row]]);
        table->setItem(row, 0, name);
        const auto number = [&](int column, int v) { table->setItem(row, column, new Cell(QString::number(v), v)); };
        const auto share = [&](int column, int part, int all) {
            table->setItem(row, column, new Cell(percent(part, all), all > 0 ? double(part) / all : -1));
        };
        number(1, s.games);
        number(2, s.won);
        share(3, s.won, s.games);
        number(4, s.last);
        number(5, s.rounds);
        number(6, s.roundsWon);
        number(7, s.answered);
        share(8, s.correct, s.answered);
        const int minutes = int(s.seconds / 60);
        table->setItem(row, 9, new Cell(QStringLiteral("%1:%2").arg(minutes / 60).arg(minutes % 60, 2, 10, QLatin1Char('0')),
                                        s.seconds));
        const auto player = used.value(order[row]);
        const auto now = latestLook(player, look(records[order[row]]));
        const auto texts = mostUsed(player, now) + lookTexts(now) + QStringList{shortText(defaultLook(player))};
        for (int i = 0; i < texts.size(); ++i)
            table->setItem(row, 10 + i, new QTableWidgetItem(texts[i]));
    }
    table->setSortingEnabled(true);
}
QVector<int> chosen(const QTableWidget *table) {
    QVector<int> out;
    for (int row = 0; row < table->rowCount(); ++row)
        if (table->item(row, 0)->isSelected())
            out << table->item(row, 0)->data(Qt::UserRole).toInt();
    std::sort(out.begin(), out.end());
    return out;
}

QVector<QJsonObject> usedBy(const QVector<QByteArray> &records, const QJsonObject &players) {
    QVector<QJsonObject> out;
    for (const auto &r : records)
        out << players[keyOf(r)].toObject();
    return out;
}
int wide(int width, const QWidget *widget) { return std::min(width, widget->screen()->availableGeometry().width() - 40); }

QPixmap framed(const QImage &image, const QString &name, int size, qreal ratio) {
    QPixmap out(QSize(size, size) * ratio);
    out.setDevicePixelRatio(ratio);
    out.fill(Qt::transparent);
    QPainter p(&out);
    p.setRenderHints(QPainter::Antialiasing | QPainter::SmoothPixmapTransform);
    QPainterPath shape;
    shape.addRoundedRect(QRectF(0, 0, size, size), 10, 10);
    p.setClipPath(shape);
    if (!image.isNull()) {
        p.drawImage(QRectF(0, 0, size, size),
                    image.scaled(out.size(), Qt::IgnoreAspectRatio, Qt::SmoothTransformation));
        return out;
    }
    p.fillRect(0, 0, size, size, QColor("#40405c")); // no picture: the name's first letter
    auto font = QGuiApplication::font();
    font.setPixelSize(size / 2);
    font.setBold(true);
    p.setFont(font);
    p.setPen(QColor("#c4bfd9"));
    p.drawText(QRect(0, 0, size, size), Qt::AlignCenter, name.isEmpty() ? QStringLiteral("?") : name.left(1).toUpper());
    return out;
}

const char *const gridStyle = "QListWidget{border:0;background:transparent;font-size:13px;font-weight:600;}"
                              "QListWidget::item{background:#222239;color:#f5f3ff;border:2px solid #40405c;"
                              "border-radius:10px;padding:5px;margin:3px;}"
                              "QListWidget::item:hover{border-color:#8f7bd0;}"
                              "QListWidget::item:selected{background:#302451;color:#ffcf63;border-color:#ffcf63;}";

// The look a player starts with: character, skin (both from the game's pictures) and buzzer sound.
class LookDialog final : public QDialog {
  public:
    // `others`: the other players' defaults, by name.
    LookDialog(const QString &name, const Look &start, const Cast &cast, const QHash<QString, QImage> &pictures,
               const QVector<QPair<QString, Look>> &others, QWidget *parent)
        : QDialog(parent), cast_(cast), pictures_(pictures), others_(others) {
        setObjectName("defaultLookDialog");
        setWindowTitle(QStringLiteral("%1: %2").arg(studio::profiles::tr("Default look"), name));
        resize(wide(1120, this), std::min(720, screen()->availableGeometry().height() - 60));
        auto *layout = new QVBoxLayout(this);
        auto *lists = new QHBoxLayout;
        characters_ = grid("lookCharacters", 84);
        skins_ = grid("lookSkins", 130);
        const auto column = [&](const char *title, QListWidget *list, int stretch) {
            auto *box = new QVBoxLayout;
            auto *label = new QLabel(studio::profiles::tr(title));
            label->setObjectName("packTitle");
            box->addWidget(label);
            box->addWidget(list, 1);
            lists->addLayout(box, stretch);
        };
        column("Character", characters_, 5);
        column("Skin", skins_, 4);
        layout->addLayout(lists, 1);
        auto *row = new QHBoxLayout;
        row->addWidget(new QLabel(studio::profiles::tr("Buzzer sound:")));
        buzzer_ = new QComboBox;
        buzzer_->setObjectName("lookBuzzer");
        for (int i = 0; i < buzzerCount; ++i)
            buzzer_->addItem(buzzerName(i), i);
        buzzer_->setCurrentIndex(std::clamp(start.buzzer, 0, buzzerCount - 1));
        row->addWidget(buzzer_);
        row->addStretch();
        layout->addLayout(row);
        shared_ = new QLabel;
        shared_->setObjectName("lookShared");
        shared_->setTextFormat(Qt::PlainText);
        shared_->setWordWrap(true);
        layout->addWidget(shared_);
        auto *buttons = new QHBoxLayout;
        buttons->addStretch();
        auto *use = new QPushButton(studio::profiles::tr("Use as default"));
        use->setObjectName("lookUse");
        use->setDefault(true);
        auto *cancel = new QPushButton(studio::profiles::tr("Cancel"));
        buttons->addWidget(use);
        buttons->addWidget(cancel);
        layout->addLayout(buttons);
        connect(use, &QPushButton::clicked, this, &QDialog::accept);
        connect(cancel, &QPushButton::clicked, this, &QDialog::reject);

        for (const int id : cast_.ids)
            if (cast_.skins.value(id) > 0)
                addItem(characters_, {id, 0, 0}, characterName(id), 84, id);
        connect(characters_, &QListWidget::currentRowChanged, this, [this] { showSkins(0); });
        connect(skins_, &QListWidget::currentRowChanged, this, [this] { showShared(); });
        connect(buzzer_, &QComboBox::currentIndexChanged, this, [this] { showShared(); });
        int at = 0;
        for (int i = 0; i < characters_->count(); ++i)
            if (characters_->item(i)->data(Qt::UserRole).toInt() == start.character)
                at = i;
        characters_->setCurrentRow(at);
        if (characters_->currentItem() && characters_->currentItem()->data(Qt::UserRole).toInt() == start.character)
            showSkins(start.skin);
        characters_->scrollToItem(characters_->currentItem());
    }
    Look chosenLook() const {
        const auto *character = characters_->currentItem(), *skin = skins_->currentItem();
        return character && skin ? Look{character->data(Qt::UserRole).toInt(), skin->data(Qt::UserRole).toInt(),
                                        buzzer_->currentData().toInt()}
                                 : Look{};
    }

  private:
    static QListWidget *grid(const char *name, int size) {
        auto *list = new QListWidget;
        list->setObjectName(name);
        list->setViewMode(QListView::IconMode);
        list->setResizeMode(QListView::Adjust);
        list->setMovement(QListView::Static);
        list->setIconSize(QSize(size, size));
        list->setGridSize(QSize(size + 26, size + 46));
        list->setTextElideMode(Qt::ElideRight);
        list->setStyleSheet(gridStyle);
        return list;
    }
    void addItem(QListWidget *list, const Look &l, const QString &text, int size, int value) {
        const auto image = framed(pictures_.value(skinKey(l)), text, size, devicePixelRatioF());
        QIcon icon(image);
        icon.addPixmap(image, QIcon::Selected);
        auto *item = new QListWidgetItem(icon, text);
        item->setData(Qt::UserRole, value);
        item->setTextAlignment(Qt::AlignHCenter | Qt::AlignBottom);
        item->setSizeHint(QSize(size + 26, size + 44));
        item->setToolTip(text);
        list->addItem(item);
    }
    void showSkins(int current) {
        const auto *item = characters_->currentItem();
        skins_->clear();
        if (!item)
            return;
        const int id = item->data(Qt::UserRole).toInt();
        for (int i = 0; i < cast_.skins.value(id); ++i)
            addItem(skins_, {id, i, 0}, skinName(id, i), 130, i);
        skins_->setCurrentRow(current >= 0 && current < skins_->count() ? current : 0);
        showShared();
    }
    void showShared() { // two players can't have the same character or sound in one game
        const auto mine = chosenLook();
        QStringList lines;
        for (const auto &[name, l] : others_) {
            if (l.character == mine.character)
                lines << studio::profiles::tr("%1 has the same character as default. Whoever is ready first gets it; the game "
                                              "asks the other player to choose another one.").arg(name);
            if (l.buzzer == mine.buzzer)
                lines << studio::profiles::tr("%1 has the same buzzer sound as default. Whoever is ready first gets it; the "
                                              "game asks the other player to choose another one.").arg(name);
        }
        shared_->setText(lines.join('\n'));
        shared_->setVisible(!lines.isEmpty());
    }

    Cast cast_;
    QHash<QString, QImage> pictures_;
    QVector<QPair<QString, Look>> others_;
    QListWidget *characters_ = nullptr, *skins_ = nullptr;
    QComboBox *buzzer_ = nullptr;
    QLabel *shared_ = nullptr;
};

// Counts what was played and puts the default looks back into the save. False: try again later.
bool keepUp(const QString &path) {
    const auto save = readFile(path);
    if (!valid(save))
        return false;
    const auto players = counted(readHistory(path), save);
    if (!writeHistory(path, players))
        return false;
    bool any = false;
    for (const auto &p : players)
        any = any || defaultLook(p.toObject()).character >= 0;
    if (!any)
        return true;
    if (gameRunning(path))
        return false;
    auto after = save;
    return !applyDefaults(after, players, cast(runtimeOf(path))) || replaceSave(path, save, after).isEmpty();
}

class ProfilesDialog final : public QDialog {
  public:
    ProfilesDialog(const QString &path, QWidget *parent) : QDialog(parent), path_(path) {
        setObjectName("playerProfilesDialog");
        setAttribute(Qt::WA_DeleteOnClose);
        setWindowTitle(tr("Player profiles"));
        resize(wide(1240, this), std::min(760, screen()->availableGeometry().height() - 60));
        auto *layout = new QVBoxLayout(this);
        records_ = new QLabel;
        records_->setObjectName("profileRecords");
        records_->setWordWrap(true);
        layout->addWidget(records_);
        table_ = makeTable();
        table_->setObjectName("profileTable");
        cards_ = new QListWidget;
        cards_->setObjectName("profileCards");
        cards_->setViewMode(QListView::IconMode);
        cards_->setResizeMode(QListView::Adjust);
        cards_->setMovement(QListView::Static);
        cards_->setSelectionMode(QAbstractItemView::ExtendedSelection);
        cards_->setIconSize(QSize(cardPicture, cardPicture));
        cards_->setGridSize(QSize(cardPicture + 32, cardPicture + 60));
        cards_->setSpacing(6);
        cards_->setTextElideMode(Qt::ElideRight);
        cards_->setStyleSheet("QListWidget{border:0;background:transparent;font-size:16px;font-weight:600;}"
                              "QListWidget::item{background:#222239;color:#f5f3ff;border:2px solid #40405c;"
                              "border-radius:12px;padding:8px;margin:5px;}"
                              "QListWidget::item:hover{border-color:#8f7bd0;}"
                              "QListWidget::item:selected{background:#302451;color:#ffcf63;border-color:#ffcf63;}");
        auto *people = new QWidget;
        auto *side = new QHBoxLayout(people);
        side->setContentsMargins(0, 0, 0, 0);
        side->addWidget(cards_, 1);
        details_ = new QScrollArea;
        details_->setObjectName("profileDetails");
        details_->setWidgetResizable(true);
        details_->setHorizontalScrollBarPolicy(Qt::ScrollBarAlwaysOff);
        details_->setFixedWidth(384);
        side->addWidget(details_);
        views_ = new QStackedWidget;
        views_->addWidget(people);
        views_->addWidget(table_);
        layout->addWidget(views_, 1);
        auto *note = new QLabel(tr("Click a player for the details; hold Ctrl to choose several. The game keeps totals per player, not a list of past games. "
                                   "Every change makes a backup first.\nDefault look: what the game offers the player at \"Ready!\". After a game with "
                                   "another look, Studio puts it back once the game is closed.\nMost used: Studio counts every new game with the look the "
                                   "player had. Keep Studio open while you play, or open it after each game: games played "
                                   "without it all count for the latest look."));
        note->setWordWrap(true);
        layout->addWidget(note);
        where_ = new QLabel;
        where_->setWordWrap(true);
        where_->setTextInteractionFlags(Qt::TextSelectableByMouse);
        layout->addWidget(where_);
        auto *buttons = new QHBoxLayout;
        const auto add = [&](const QString &text, const char *name, void (ProfilesDialog::*run)()) {
            auto *b = new QPushButton(text);
            b->setObjectName(name);
            b->setAutoDefault(false);
            connect(b, &QPushButton::clicked, this, run);
            buttons->addWidget(b);
            return b;
        };
        importGame_ = add(tr("Import from another game…"), "profilesImportGame", &ProfilesDialog::importGame);
        importFile_ = add(tr("Import file…"), "profilesImportFile", &ProfilesDialog::importFile);
        export_ = add(tr("Export selected…"), "profilesExport", &ProfilesDialog::exportSelected);
        delete_ = add(tr("Delete selected…"), "profilesDelete", &ProfilesDialog::deleteSelected);
        undo_ = add(tr("Undo"), "profilesUndo", &ProfilesDialog::undo);
        buttons->addStretch();
        view_ = add(tr("Show as table"), "profilesView", &ProfilesDialog::switchView);
        add(tr("Close"), "profilesClose", &ProfilesDialog::closeWindow);
        layout->addLayout(buttons);
        connect(table_, &QTableWidget::itemSelectionChanged, this, [this] { updateButtons(); });
        connect(cards_, &QListWidget::itemSelectionChanged, this, [this] {
            showDetails();
            updateButtons();
        });
        connect(cards_, &QListWidget::currentRowChanged, this, [this] { showDetails(); });
        if (!path_.isEmpty())
            keepUp(path_);
        reload();
    }

  private:
    static constexpr int cardPicture = 130;

    QVector<int> selected() const {
        if (views_->currentIndex() == 1)
            return chosen(table_);
        QVector<int> out;
        for (const auto *item : cards_->selectedItems())
            out << item->data(Qt::UserRole).toInt();
        std::sort(out.begin(), out.end());
        return out;
    }
    void switchView() {
        const auto slots_ = selected();
        const bool table = views_->currentIndex() == 0;
        views_->setCurrentIndex(table ? 1 : 0);
        view_->setText(table ? tr("Show as cards") : tr("Show as table"));
        if (table) {
            table_->clearSelection();
            for (int row = 0; row < table_->rowCount(); ++row)
                if (slots_.contains(table_->item(row, 0)->data(Qt::UserRole).toInt()))
                    for (int column = 0; column < table_->columnCount(); ++column)
                        table_->item(row, column)->setSelected(true);
            if (width() < wide(1500, this))
                resize(wide(1500, this), height());
        } else {
            for (int i = 0; i < cards_->count(); ++i) {
                const bool on = slots_.contains(cards_->item(i)->data(Qt::UserRole).toInt());
                if (on && slots_.size() == 1)
                    cards_->setCurrentRow(i, QItemSelectionModel::NoUpdate);
                cards_->item(i)->setSelected(on);
            }
        }
        updateButtons();
    }
    QPixmap picture(const Look &l, const QString &name, int size) const {
        return framed(pictures_.value(skinKey(l)), name, size, devicePixelRatioF());
    }

    void loadPictures(QSet<QString> wanted) {
        wanted -= tried_;
        tried_ += wanted;
        pictures_.insert(skinPictures(runtimeOf(path_), wanted));
    }

    void showCards(const QVector<QByteArray> &records, const QVector<int> &slots_) {
        QSet<QString> wanted;
        QVector<int> order;
        for (int i = 0; i < records.size(); ++i) {
            const auto player = players_[keyOf(records[i])].toObject();
            const auto now = latestLook(player, look(records[i]));
            for (const auto &l : {now, mostUsedLook(player, now), defaultLook(player)})
                if (l.character >= 0 && l.skin >= 0)
                    wanted << skinKey(l);
            order << i;
        }
        loadPictures(wanted);
        std::stable_sort(order.begin(), order.end(), [&](int a, int b) {
            const auto x = stats(records[a]), y = stats(records[b]);
            return x.won != y.won ? x.won > y.won : x.roundsWon > y.roundsWon;
        });
        cards_->clear();
        for (const int i : order) {
            const auto name = stats(records[i]).name;
            const auto player = players_[keyOf(records[i])].toObject();
            const auto now = latestLook(player, look(records[i]));
            auto shown = defaultLook(player);
            if (shown.character < 0)
                shown = mostUsedLook(player, now);
            if (shown.character < 0) // no game yet
                shown = now;
            const auto image = picture(shown, name, cardPicture);
            QIcon icon(image);
            icon.addPixmap(image, QIcon::Selected); // not tinted
            auto *item = new QListWidgetItem(icon, name);
            item->setData(Qt::UserRole, slots_[i]);
            item->setTextAlignment(Qt::AlignHCenter | Qt::AlignBottom);
            item->setSizeHint(QSize(cardPicture + 32, cardPicture + 58));
            item->setToolTip(name);
            cards_->addItem(item);
        }
        showDetails();
    }

    void showDetails() {
        auto *item = cards_->currentItem();
        const auto some = cards_->selectedItems();
        if (!item || !item->isSelected())
            item = some.isEmpty() ? nullptr : some.last();
        auto *panel = new QFrame;
        panel->setObjectName("card");
        auto *layout = new QVBoxLayout(panel);
        layout->setContentsMargins(16, 14, 16, 14);
        const auto label = [](const QString &text, const char *name) {
            auto *l = new QLabel;
            l->setTextFormat(Qt::PlainText);
            l->setText(text);
            l->setObjectName(name);
            l->setWordWrap(true);
            return l;
        };
        if (!item) {
            auto *hint = label(tr("Click a player to see the details."), "muted");
            hint->setAlignment(Qt::AlignCenter);
            layout->addWidget(hint, 1);
            details_->setWidget(panel);
            return;
        }
        const auto r = record(save_, item->data(Qt::UserRole).toInt());
        const auto s = stats(r);
        const auto history = players_[keyOf(r)].toObject();
        const auto now = latestLook(history, look(r));
        layout->addWidget(label(s.name, "heading"));
        const auto fixed = defaultLook(history);
        layout->addWidget(label(tr("Default look"), "muted"));
        auto *start = new QHBoxLayout;
        start->setSpacing(12);
        if (fixed.character >= 0) {
            auto *image = new QLabel;
            image->setPixmap(picture(fixed, s.name, 96));
            start->addWidget(image, 0, Qt::AlignTop);
        }
        auto *choice = new QVBoxLayout;
        const auto texts = lookTexts(fixed);
        auto *what = label(fixed.character < 0 ? tr("None: the look of the last game stays.") : texts[1],
                           fixed.character < 0 ? "muted" : "packTitle");
        choice->addWidget(what);
        if (fixed.character >= 0)
            choice->addWidget(label(tr("Buzzer: %1").arg(texts[2]), "muted"));
        auto *looksButtons = new QHBoxLayout;
        const auto button = [&](const QString &text, const char *name, bool remove) {
            auto *b = new QPushButton(text);
            b->setObjectName(name);
            b->setAutoDefault(false);
            const auto key = keyOf(r);
            // Later: the panel with this button is rebuilt by it.
            connect(b, &QPushButton::clicked, this, [this, key, remove] {
                QTimer::singleShot(0, this, [this, key, remove] { chooseLook(key, remove); });
            });
            looksButtons->addWidget(b);
        };
        button(fixed.character < 0 ? tr("Choose…") : tr("Change…"), "profileLookChoose", false);
        if (fixed.character >= 0)
            button(tr("Remove"), "profileLookRemove", true);
        looksButtons->addStretch();
        choice->addLayout(looksButtons);
        choice->addStretch();
        start->addLayout(choice, 1);
        layout->addLayout(start);
        layout->addSpacing(8);
        auto *looks = new QGridLayout;
        looks->setHorizontalSpacing(12);
        const auto usedLook = mostUsedLook(history, now);
        const auto side = [&](int column, const QString &title, const Look &l, const QStringList &texts) {
            looks->setColumnStretch(column, 1);
            looks->addWidget(label(title, "muted"), 0, column);
            auto *image = new QLabel;
            image->setPixmap(picture(l, s.name, 160));
            looks->addWidget(image, 1, column);
            // The skin's text has the character's name in it, unless two characters are level.
            const bool same = texts[1].startsWith(texts[0]);
            auto *what = label(same ? texts[1] : texts[0] + " · " + texts[1], "packTitle");
            looks->addWidget(what, 2, column);
            looks->addWidget(label(tr("Buzzer: %1").arg(texts[2]), "muted"), 3, column, Qt::AlignTop);
        };
        if (usedLook.character >= 0)
            side(0, tr("Most used"), usedLook, mostUsed(history, now));
        side(usedLook.character >= 0 ? 1 : 0, tr("Latest"), now, lookTexts(now));
        if (usedLook.character < 0)
            looks->setColumnStretch(1, 1);
        layout->addLayout(looks);
        layout->addSpacing(8);
        auto *numbers = new QGridLayout;
        numbers->setColumnStretch(0, 1);
        numbers->setVerticalSpacing(7);
        const auto line = [&](const QString &what, const QString &value) {
            const int row = numbers->rowCount();
            numbers->addWidget(label(what, "muted"), row, 0);
            auto *l = label(value, "packTitle");
            l->setWordWrap(false);
            numbers->addWidget(l, row, 1, Qt::AlignRight);
        };
        const auto withShare = [](int part, int all) {
            return all > 0 ? QStringLiteral("%1 (%2)").arg(part).arg(percent(part, all)) : QString::number(part);
        };
        const int minutes = int(s.seconds / 60);
        line(tr("Games"), QString::number(s.games));
        line(tr("Wins"), withShare(s.won, s.games));
        line(tr("Last place"), withShare(s.last, s.games));
        line(tr("Rounds"), QString::number(s.rounds));
        line(tr("Rounds won"), withShare(s.roundsWon, s.rounds));
        line(tr("Answers"), QString::number(s.answered));
        line(tr("Correct"), withShare(s.correct, s.answered));
        line(tr("Time played"), QStringLiteral("%1:%2").arg(minutes / 60).arg(minutes % 60, 2, 10, QLatin1Char('0')));
        layout->addLayout(numbers);
        layout->addStretch();
        details_->setWidget(panel);
    }

    // Not QDialog's, which would look the texts up under another name.
    static QString tr(const char *text) { return studio::profiles::tr(text); }
    void closeWindow() { reject(); }
    void warn(const QString &text) { QMessageBox::warning(this, windowTitle(), text); }

    void reload() {
        const auto shown = views_->currentIndex() == 0 && cards_->selectedItems().size() == 1
                              ? cards_->selectedItems().first()->text() : QString();
        save_ = path_.isEmpty() ? QByteArray() : readFile(path_);
        const auto slots_ = used(save_);
        const auto set = take(save_, slots_);
        if (valid(save_)) {
            players_ = counted(readHistory(path_), save_);
            writeHistory(path_, players_);
        }
        fillTable(table_, set.records, slots_, usedBy(set.records, players_));
        showCards(set.records, slots_);
        for (int i = 0; i < cards_->count(); ++i)
            if (!shown.isEmpty() && cards_->item(i)->text() == shown)
                cards_->setCurrentRow(i);
        where_->setText(path_.isEmpty()
                            ? tr("No save was found. Start the game once and create a player, then open this window again.")
                            : tr("Save: %1").arg(QDir::toNativeSeparators(path_)));
        showRecords(set.records);
        updateButtons();
    }

    void showRecords(const QVector<QByteArray> &records) {
        const auto best = [&](const std::function<double(const Stats &)> &value) {
            double top = 0;
            QStringList names;
            for (const auto &r : records) {
                const auto s = stats(r);
                const double v = value(s);
                if (v > top) {
                    top = v;
                    names.clear();
                }
                if (v > 0 && v == top)
                    names << s.name;
            }
            return names.isEmpty() ? QStringLiteral("–") : names.join(", ").toHtmlEscaped();
        };
        const auto line = [](const QString &what, const QString &who) {
            return QStringLiteral("%1 <b>%2</b>").arg(what.toHtmlEscaped(), who);
        };
        records_->setText(
            QStringList{line(tr("Most wins:"), best([](const Stats &s) { return s.won; })),
                        line(tr("Most rounds won:"), best([](const Stats &s) { return s.roundsWon; })),
                        line(tr("Best answers (from 20):"),
                             best([](const Stats &s) { return s.answered >= 20 ? double(s.correct) / s.answered : 0; })),
                        line(tr("Most time played:"), best([](const Stats &s) { return s.seconds; }))}
                .join(QStringLiteral(" &nbsp;•&nbsp; ")));
    }

    void updateButtons() {
        const bool any = !selected().isEmpty(), ready = valid(save_);
        importGame_->setEnabled(ready);
        importFile_->setEnabled(ready);
        export_->setEnabled(any);
        delete_->setEnabled(any);
        undo_->setEnabled(!undos_.isEmpty());
    }

    // `players` is the history that goes with `after`.
    bool store(QByteArray after, const QJsonObject &players, bool undoable = true) {
        const auto before = save_;
        const auto history = players_;
        applyDefaults(after, players, cast(runtimeOf(path_)));
        const auto error = replaceSave(path_, before, after);
        if (error.isEmpty())
            writeHistory(path_, players);
        if (error.isEmpty() && undoable)
            undos_ << qMakePair(before, history);
        if (!error.isEmpty() && readFile(path_) != before)
            undos_.clear(); // played since: going back would lose that game
        reload();
        if (!error.isEmpty())
            warn(error);
        return error.isEmpty();
    }

    void undo() {
        if (undos_.isEmpty())
            return;
        const auto before = undos_.last();
        if (store(before.first, before.second, false)) {
            undos_.removeLast();
            updateButtons();
        }
    }

    void chooseLook(const QString &key, bool remove) {
        auto player = players_[key].toObject();
        if (player.isEmpty())
            return;
        Look l;
        if (!remove) {
            const auto game = cast(runtimeOf(path_));
            if (game.ids.isEmpty())
                return warn(tr("The characters of this game can't be read. Prepare the game with BuzzPrepare first."));
            QSet<QString> wanted;
            for (const int id : game.ids)
                for (int i = 0; i < game.skins.value(id); ++i)
                    wanted << QStringLiteral("%1/%2").arg(id).arg(i);
            loadPictures(wanted);
            QVector<QPair<QString, Look>> others;
            for (const int slot : used(save_)) {
                const auto r = record(save_, slot);
                const auto theirs = defaultLook(players_[keyOf(r)].toObject());
                if (keyOf(r) != key && theirs.character >= 0)
                    others << qMakePair(nameOf(r), theirs);
            }
            auto from = defaultLook(player);
            for (const int slot : used(save_))
                if (from.character < 0 && keyOf(record(save_, slot)) == key)
                    from = latestLook(player, look(record(save_, slot)));
            if (const auto most = mostUsedLook(player, from); defaultLook(player).character < 0 && most.character >= 0)
                from = most;
            LookDialog dialog(player["name"].toString(), from, game, pictures_, others, this);
            if (dialog.exec() != QDialog::Accepted || (l = dialog.chosenLook()).character < 0)
                return;
        }
        setDefaultLook(player, l);
        auto players = players_;
        players[key] = player;
        store(save_, players);
    }

    void deleteSelected() {
        const auto which = selected();
        QStringList names;
        for (const auto &r : take(save_, which).records)
            names << stats(r).name;
        if (names.isEmpty() ||
            QMessageBox::question(this, windowTitle(),
                                  tr("Delete these players and their records from the game?\n\n%1").arg(names.join(", ")),
                                  QMessageBox::Yes | QMessageBox::No, QMessageBox::No) != QMessageBox::Yes)
            return;
        auto after = save_;
        remove(after, which);
        auto players = players_;
        for (const auto &r : take(save_, which).records)
            players.remove(keyOf(r));
        store(after, players);
    }

    void exportSelected() {
        auto set = take(save_, selected());
        set.used = usedBy(set.records, players_);
        const auto suggested = set.records.size() == 1 ? stats(set.records[0]).name : tr("Players");
        auto path = QFileDialog::getSaveFileName(this, tr("Export players"), QDir::home().filePath(suggested + ".buzzprofiles"),
                                                 tr("Buzz players (*.buzzprofiles)"));
        if (path.isEmpty())
            return;
        if (QFileInfo(path).suffix().compare("buzzprofiles", Qt::CaseInsensitive) != 0)
            path += ".buzzprofiles";
        QSaveFile out(path);
        const auto text = toFile(set);
        if (!out.open(QIODevice::WriteOnly) || out.write(text) != text.size() || !out.commit())
            warn(tr("Can't write %1.").arg(QDir::toNativeSeparators(path)));
    }

    void importGame() {
        const auto folder = QFileDialog::getExistingDirectory(this, tr("Choose the other game's BuzzPrepare folder"));
        if (folder.isEmpty())
            return;
        const auto other = findSave(folder);
        if (other.isEmpty())
            return warn(tr("No save was found in %1.").arg(QDir::toNativeSeparators(folder)));
        if (QFileInfo(other) == QFileInfo(path_))
            return warn(tr("That is this game's own save."));
        choose(readFile(other), counted(readHistory(other), readFile(other)));
    }

    void importFile() {
        const auto path = QFileDialog::getOpenFileName(
            this, tr("Import players"), {}, tr("Buzz players and saves (*.buzzprofiles *SAVEDATA)") + ";;*");
        if (!path.isEmpty())
            choose(readFile(path), {});
    }

    void choose(const QByteArray &file, const QJsonObject &history) {
        Set all;
        if (!fromFile(file, all))
            return warn(tr("This file has no Buzz! Quiz World players."));
        if (!history.isEmpty())
            all.used = usedBy(all.records, history);
        for (int i = 0; i < all.records.size(); ++i) {
            all.used.resize(all.records.size());
            if (all.used[i].isEmpty())
                all.used[i] = firstSeen(all.records[i]);
        }
        if (all.records.isEmpty())
            return warn(tr("There are no players in it."));
        QDialog dialog(this);
        dialog.setObjectName("profilesImportDialog");
        dialog.setWindowTitle(tr("Import players"));
        dialog.resize(wide(1460, &dialog), 520);
        auto *layout = new QVBoxLayout(&dialog);
        layout->addWidget(new QLabel(tr("Choose the players to import (Ctrl or Shift for several).")));
        auto *table = makeTable();
        QVector<int> ids;
        for (int i = 0; i < all.records.size(); ++i)
            ids << i;
        fillTable(table, all.records, ids, all.used);
        table->selectAll();
        layout->addWidget(table, 1);
        auto *row = new QHBoxLayout;
        row->addWidget(new QLabel(tr("If a player with that name is already here:")));
        auto *clash = new QComboBox;
        clash->setObjectName("profilesClash");
        clash->addItem(tr("Add the records together"), int(Clash::Combine));
        clash->addItem(tr("Replace the one here"), int(Clash::Replace));
        clash->addItem(tr("Skip"), int(Clash::Skip));
        row->addWidget(clash);
        row->addStretch();
        auto *run = new QPushButton(tr("Import"));
        run->setObjectName("profilesImportRun");
        run->setDefault(true);
        auto *cancel = new QPushButton(tr("Cancel"));
        row->addWidget(run);
        row->addWidget(cancel);
        layout->addLayout(row);
        connect(run, &QPushButton::clicked, &dialog, &QDialog::accept);
        connect(cancel, &QPushButton::clicked, &dialog, &QDialog::reject);
        connect(table, &QTableWidget::itemSelectionChanged, run, [=] { run->setEnabled(!chosen(table).isEmpty()); });
        if (dialog.exec() != QDialog::Accepted)
            return;
        const auto which = chosen(table);
        Set picked;
        for (const int a : which) {
            picked.records << all.records[a];
            picked.used << all.used[a];
            for (const int b : which)
                picked.versus << all.versus[all.records.size() * a + b];
        }
        auto after = save_;
        const auto how = Clash(clash->currentData().toInt());
        const auto done = add(after, picked, how);
        if (!done.error.isEmpty())
            return warn(done.error);
        if (after == save_ || store(after, imported(players_, save_, after, picked, how)))
            QMessageBox::information(this, windowTitle(),
                                     tr("New: %1 · added together: %2 · replaced: %3 · skipped or already the same: %4")
                                         .arg(done.added).arg(done.combined).arg(done.replaced).arg(done.skipped));
    }

    QString path_;
    QByteArray save_;
    QJsonObject players_; // the history
    QVector<QPair<QByteArray, QJsonObject>> undos_;
    QHash<QString, QImage> pictures_;
    QSet<QString> tried_; // looked up already, found or not
    QTableWidget *table_ = nullptr;
    QListWidget *cards_ = nullptr;
    QScrollArea *details_ = nullptr;
    QStackedWidget *views_ = nullptr;
    QPushButton *view_ = nullptr;
    QLabel *records_ = nullptr, *where_ = nullptr;
    QPushButton *importGame_ = nullptr, *importFile_ = nullptr, *export_ = nullptr, *delete_ = nullptr, *undo_ = nullptr;
};
} // namespace

QString menuText() { return tr("Player profiles…"); }

namespace {
// This Studio's own game first: the folder in the settings is shared by every Studio on the PC.
QString currentSave(const QString &runtime) {
    const auto path = findSave(QCoreApplication::applicationDirPath());
    return path.isEmpty() ? findSave(runtime) : path;
}
} // namespace

void watch(QObject *owner, const std::function<QString()> &runtime) {
    struct State {
        QString path;
        QDateTime done;
    };
    auto *timer = new QTimer(owner);
    timer->setInterval(5000);
    QObject::connect(timer, &QTimer::timeout, owner, [runtime, state = std::make_shared<State>()] {
        if (!studio::patches::on("player-profiles"))
            return;
        if (!QFileInfo::exists(state->path))
            state->path = currentSave(runtime());
        shareCharacters(runtimeOf(state->path));
        const auto changed = QFileInfo(state->path).lastModified();
        // Not while the game may still be writing.
        if (state->path.isEmpty() || changed == state->done || changed.secsTo(QDateTime::currentDateTime()) < 2)
            return;
        if (keepUp(state->path))
            state->done = changed;
    });
    timer->start();
}

QDialog *open(const QString &runtime, QWidget *parent) {
    const auto path = currentSave(runtime);
    auto *dialog = new ProfilesDialog(path, parent);
    dialog->open();
    return dialog;
}
} // namespace studio::profiles
