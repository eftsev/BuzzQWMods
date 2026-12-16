#include "recipe.h"
#include "sources.h"
#include <QCryptographicHash>
#include <QDateTime>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonDocument>
#include <QJsonObject>
#include <QProcess>
#include <QRegularExpression>
#include <QSet>
#include <QTemporaryDir>
#include <QSaveFile>
#include <QtEndian>
#include <algorithm>
#include <array>
#include <memory>
#include <stdexcept>

namespace modmgr {
namespace {

[[noreturn]] void fail(const QString &message) { throw std::runtime_error(message.toStdString()); }

quint32 crc32(const QByteArray &data) {
    static const auto table = [] {
        std::array<quint32, 256> t{};
        for (quint32 i = 0; i < 256; ++i) {
            quint32 c = i;
            for (int k = 0; k < 8; ++k)
                c = (c & 1) ? 0xEDB88320u ^ (c >> 1) : c >> 1;
            t[i] = c;
        }
        return t;
    }();
    quint32 c = 0xFFFFFFFFu;
    for (const char ch : data)
        c = table[(c ^ quint8(ch)) & 0xFF] ^ (c >> 8);
    return c ^ 0xFFFFFFFFu;
}

QString resolve(QString path, const QString &title) { return path.replace("{title}", title); }

QString sha1(const QByteArray &data) { return QString::fromLatin1(QCryptographicHash::hash(data, QCryptographicHash::Sha1).toHex()); }

QJsonObject readJsonFile(const QString &path) {
    QFile file(path);
    if (!file.open(QIODevice::ReadOnly))
        return {};
    return QJsonDocument::fromJson(file.readAll()).object();
}

void writeJsonFile(const QString &path, const QJsonObject &object) {
    QDir().mkpath(QFileInfo(path).absolutePath());
    QSaveFile file(path);
    if (!file.open(QIODevice::WriteOnly))
        fail(QStringLiteral("Can't write %1: %2").arg(QDir::toNativeSeparators(path), file.errorString()));
    file.write(QJsonDocument(object).toJson());
    if (!file.commit())
        fail(QStringLiteral("Can't write %1: %2").arg(QDir::toNativeSeparators(path), file.errorString()));
}

QString filesDir(const QString &addon) { return QDir(addon).filePath("files"); }
QString builtFile(const QString &addon, const QString &archive, const QString &entry) {
    return QDir(filesDir(addon)).filePath(archive + '/' + entry);
}

// ---------------------------------------------------------------- stored-ZIP writer
struct CentralRecord {
    QString name;
    QByteArray raw;
};

// Reads the central directory of a stored ZIP on disk: records in order, where it starts.
void readDirectory(QFile &file, QVector<CentralRecord> &records, qint64 &directoryStart, qint64 &shift) {
    const qint64 total = file.size();
    const qint64 tailSize = std::min<qint64>(total, 65536 + 22);
    file.seek(total - tailSize);
    const QByteArray tail = file.read(tailSize);
    const int eocd = tail.lastIndexOf(QByteArray("PK\x05\x06", 4));
    if (eocd < 0 || eocd + 22 > tail.size())
        fail(QStringLiteral("%1 is damaged (no ZIP directory).").arg(QFileInfo(file.fileName()).fileName()));
    const auto *e = reinterpret_cast<const uchar *>(tail.constData()) + eocd;
    const qint64 size = qFromLittleEndian<quint32>(e + 12);
    const qint64 stored = qFromLittleEndian<quint32>(e + 16);
    if (stored == 0xFFFFFFFF)
        fail(QStringLiteral("%1 is a ZIP64 archive, which isn't supported.").arg(QFileInfo(file.fileName()).fileName()));
    directoryStart = total - tailSize + eocd - size;
    shift = directoryStart - stored;
    file.seek(directoryStart);
    const QByteArray directory = file.read(size);
    for (qint64 pos = 0; pos + 46 <= directory.size();) {
        const auto *rec = reinterpret_cast<const uchar *>(directory.constData()) + pos;
        if (qFromLittleEndian<quint32>(rec) != 0x02014b50)
            break;
        const int n = qFromLittleEndian<quint16>(rec + 28);
        const int length = 46 + n + qFromLittleEndian<quint16>(rec + 30) + qFromLittleEndian<quint16>(rec + 32);
        records.append({QString::fromUtf8(directory.constData() + pos + 46, n), directory.mid(pos, length)});
        pos += length;
    }
}

// Adds or replaces entries of a stored ZIP in place, like the game's own archives: data 16-byte
// aligned, appended after the last entry; the central directory is rewritten (order kept, new names
// at the end). A replaced entry's old bytes stay in the file unreferenced.
void zipPut(const QString &path, const QVector<QPair<QString, QString>> &entries, bool create,
            const std::function<void(qint64)> &written, const QSet<QString> &drop = {}) {
    QFile file(path);
    QVector<CentralRecord> records;
    qint64 pos = 0, shift = 0;
    if (create) {
        QDir().mkpath(QFileInfo(path).absolutePath());
        if (!file.open(QIODevice::WriteOnly | QIODevice::Truncate))
            fail(QStringLiteral("Can't create %1: %2").arg(QDir::toNativeSeparators(path), file.errorString()));
    } else {
        if (!file.open(QIODevice::ReadWrite))
            fail(QStringLiteral("Can't open %1: %2").arg(QDir::toNativeSeparators(path), file.errorString()));
        readDirectory(file, records, pos, shift);
        file.resize(pos);
    }
    if (!drop.isEmpty()) // entries taken out of the directory (their bytes stay, unreferenced)
        records.erase(std::remove_if(records.begin(), records.end(),
                                     [&](const CentralRecord &r) { return drop.contains(r.name); }),
                      records.end());
    QHash<QString, int> index;
    for (int i = 0; i < records.size(); ++i)
        index.insert(records[i].name, i);
    file.seek(pos);
    for (const auto &[name, source] : entries) {
        QFile in(source);
        if (!in.open(QIODevice::ReadOnly))
            fail(QStringLiteral("Missing built file %1: build the mod again.").arg(QDir::toNativeSeparators(source)));
        const QByteArray data = in.readAll();
        const QByteArray n = name.toUtf8();
        const qint64 pad = (16 - (pos + 30 + n.size()) % 16) % 16;
        const quint32 crc = crc32(data);
        QByteArray local(30 + pad, '\0');
        uchar *l = reinterpret_cast<uchar *>(local.data()) + pad;
        qToLittleEndian<quint32>(0x04034B50, l);
        qToLittleEndian<quint16>(10, l + 4);
        qToLittleEndian<quint32>(crc, l + 14);
        qToLittleEndian<quint32>(quint32(data.size()), l + 18);
        qToLittleEndian<quint32>(quint32(data.size()), l + 22);
        qToLittleEndian<quint16>(quint16(n.size()), l + 26);
        const qint64 header = pos + pad;
        if (file.write(local) != local.size() || file.write(n) != n.size() || file.write(data) != data.size())
            fail(QStringLiteral("Writing %1 failed: %2 (is the disk full?)").arg(QDir::toNativeSeparators(path), file.errorString()));
        QByteArray rec(46, '\0');
        uchar *c = reinterpret_cast<uchar *>(rec.data());
        qToLittleEndian<quint32>(0x02014B50, c);
        qToLittleEndian<quint16>(20, c + 4);
        qToLittleEndian<quint16>(10, c + 6);
        qToLittleEndian<quint32>(crc, c + 16);
        qToLittleEndian<quint32>(quint32(data.size()), c + 20);
        qToLittleEndian<quint32>(quint32(data.size()), c + 24);
        qToLittleEndian<quint16>(quint16(n.size()), c + 28);
        qToLittleEndian<quint32>(quint32(header - shift), c + 42);
        rec += n;
        if (index.contains(name)) {
            records[index.value(name)].raw = rec;
        } else {
            index.insert(name, records.size());
            records.append({name, rec});
        }
        pos = header + 30 + n.size() + data.size();
        if (pos - shift > 0xFFFFFFF0LL)
            fail(QStringLiteral("%1 would grow past 4 GB.").arg(QDir::toNativeSeparators(path)));
        if (written)
            written(data.size());
    }
    QByteArray directory;
    for (const auto &r : records)
        directory += r.raw;
    QByteArray end(22, '\0');
    uchar *e = reinterpret_cast<uchar *>(end.data());
    qToLittleEndian<quint32>(0x06054B50, e);
    qToLittleEndian<quint16>(quint16(records.size()), e + 8);
    qToLittleEndian<quint16>(quint16(records.size()), e + 10);
    qToLittleEndian<quint32>(quint32(directory.size()), e + 12);
    qToLittleEndian<quint32>(quint32(pos - shift), e + 16);
    if (file.write(directory) != directory.size() || file.write(end) != end.size())
        fail(QStringLiteral("Writing %1 failed: %2").arg(QDir::toNativeSeparators(path), file.errorString()));
    file.close();
}

QString appliedFile(const QString &addon) { return QDir(addon).filePath("applied.json"); }
QString gameFolder(const QString &runtime) { return QDir::cleanPath(QDir(runtime).absoluteFilePath("..")); }
QString gameBackup(const QString &addon, const QString &name) {
    return QDir(QDir(addon).filePath("original/game")).filePath(name);
}
QString sha256File(const QString &path) {
    QFile file(path);
    if (!file.open(QIODevice::ReadOnly))
        return {};
    QCryptographicHash hash(QCryptographicHash::Sha256);
    if (!hash.addData(&file))
        return {};
    return QString::fromLatin1(hash.result().toHex());
}
// Copies src over target through a temporary file next to target, then checks the copy.
void putFile(const QString &src, const QString &target, const QString &sha) {
    const QString temp = target + ".bmm-new";
    QFile::remove(temp);
    if (!QFile::copy(src, temp))
        fail(QStringLiteral("Can't write next to %1 (is the disk full?).").arg(QDir::toNativeSeparators(target)));
    if (sha256File(temp) != sha) {
        QFile::remove(temp);
        fail(QStringLiteral("Copying to %1 failed (the copy differs).").arg(QDir::toNativeSeparators(target)));
    }
    if (QFileInfo::exists(target) && !QFile::remove(target)) {
        QFile::remove(temp);
        fail(QStringLiteral("Can't replace %1: is the game still open?").arg(QDir::toNativeSeparators(target)));
    }
    if (!QFile::rename(temp, target))
        fail(QStringLiteral("Can't put %1 in place.").arg(QDir::toNativeSeparators(target)));
}
QString backupFile(const QString &addon, const QString &archive) {
    return QDir(QDir(addon).filePath("original")).filePath(archive);
}

} // namespace

// ---------------------------------------------------------------- recipe
Recipe Recipe::load(const QString &path) {
    QFile file(path);
    if (!file.open(QIODevice::ReadOnly))
        fail(QStringLiteral("The mod's recipe is missing: %1").arg(QDir::toNativeSeparators(path)));
    const QByteArray head = file.read(12);
    if (head.size() < 12 || !head.startsWith("BZMODRC1"))
        fail(QStringLiteral("%1 isn't a Buzz Mod Manager recipe.").arg(QDir::toNativeSeparators(path)));
    const quint32 jsonSize = qFromLittleEndian<quint32>(head.constData() + 8);
    const QJsonObject o = QJsonDocument::fromJson(file.read(jsonSize)).object();
    if (o.value("format").toInt() != 1)
        fail(QStringLiteral("This recipe needs a newer Mod Manager."));
    Recipe r;
    r.file = path;
    r.title = o.value("title").toString();
    r.sources = o.value("sources").toArray();
    r.archives = o.value("archives").toArray();
    r.entries = o.value("entries").toArray();
    const QByteArray count = file.read(4);
    r.opCount = qFromLittleEndian<quint32>(count.constData());
    r.opsStart = 12 + jsonSize + 4;
    r.blobStart = r.opsStart + r.opCount * 16;
    if (r.blobStart > file.size())
        fail(QStringLiteral("The mod's recipe is incomplete. Download the mod again."));
    return r;
}

QStringList Recipe::sourceIds() const {
    QStringList ids;
    for (const auto &s : sources) {
        const QString id = s.toObject().value("source").toString();
        if (id != "game" && !ids.contains(id))
            ids << id;
    }
    return ids;
}

QString gameTitle(const QString &runtime) {
    QFile sfo(QDir(runtime).filePath("disc/PS3_GAME/PARAM.SFO"));
    if (!sfo.open(QIODevice::ReadOnly))
        return {};
    return paramSfo(sfo.read(64 * 1024)).value("TITLE_ID").trimmed().toUpper();
}

bool isApplied(const QString &addon) { return QFileInfo::exists(appliedFile(addon)); }

qint64 appliedOrder(const QString &addon) {
    const auto o = readJsonFile(appliedFile(addon));
    if (o.isEmpty())
        return 0;
    if (o.contains("order"))
        return qint64(o.value("order").toDouble());
    return QDateTime::fromString(o.value("applied").toString(), Qt::ISODate).toMSecsSinceEpoch();
}

AddonFiles recipeFiles(const Recipe &recipe) { return {recipe.title, recipe.archives, recipe.entries}; }

// ---------------------------------------------------------------- script wrappers
namespace {
// A wrapper written by buildScripts: the mod that wrote it, the kept original and the mod's library
// (include names, below Global/SCRIPTS, without .clu).
struct Wrapper {
    QString mod, kept, library;
};
bool parseWrapper(const QByteArray &data, Wrapper &w) {
    static const QRegularExpression re(QStringLiteral(
        "^-- Buzz Mod Manager: (.+)\\. The game's original script is kept as (.+)\\.clu\\.\\n"
        "IncludeScript\\('[^']*'\\)\\nif type\\(\\w+\\) ~= 'table' then IncludeScript\\('([^']*)'\\) end\\n"));
    if (!data.startsWith("-- Buzz Mod Manager: "))
        return false;
    const auto m = re.match(QString::fromUtf8(data.left(4096)));
    if (!m.hasMatch())
        return false;
    w = {m.captured(1), m.captured(2), m.captured(3)};
    return true;
}
QString scriptEntry(const QString &include) { return QStringLiteral("Global/SCRIPTS/") + include + ".clu"; }

// The script archives a script mod uses that exist in this game (paths relative to runtime).
QStringList scriptArchives(const QJsonObject &scripts, const QString &runtime) {
    const QString title = gameTitle(runtime);
    QStringList out;
    for (const auto &value : scripts.value("archives").toArray()) {
        const QString rel = resolve(value.toObject().value("path").toString(), title);
        if (QFileInfo(QDir(runtime).filePath(rel)).isFile())
            out << rel;
    }
    return out;
}

// Wrappers in one archive written by mods that aren't on: entry name -> wrapper.
QMap<QString, Wrapper> leftoversIn(Dump &dump, const QString &rel, const ModIsOn &isOn) {
    QMap<QString, Wrapper> out;
    const auto entries = zipIndex(dump, rel);
    for (auto it = entries.cbegin(); it != entries.cend(); ++it) {
        if (it->size > 4096 || it->method != 0 || !it.key().endsWith(".clu", Qt::CaseInsensitive))
            continue;
        Wrapper w;
        if (parseWrapper(zipRead(dump, rel, *it), w) && !isOn(w.mod))
            out.insert(it.key(), w);
    }
    return out;
}
} // namespace

QStringList scriptLeftovers(const QJsonObject &scripts, const QString &runtime, const ModIsOn &isOn) {
    QStringList out;
    const auto dump = openFolder(runtime);
    for (const auto &rel : scriptArchives(scripts, runtime)) {
        const auto found = leftoversIn(*dump, rel, isOn);
        for (auto it = found.cbegin(); it != found.cend(); ++it)
            out << QStringLiteral("%1 in %2 (%3)").arg(it.key(), QFileInfo(rel).fileName(), it->mod);
    }
    return out;
}

void clearScriptLeftovers(const QJsonObject &scripts, const QString &runtime, const ModIsOn &isOn, const Log &log) {
    if (gameRunning())
        fail(QStringLiteral("Close Buzz! Quiz World first."));
    for (const auto &rel : scriptArchives(scripts, runtime)) {
        QVector<QPair<QString, QString>> put;
        QSet<QString> drop;
        QTemporaryDir temp;
        if (!temp.isValid())
            fail(QStringLiteral("Can't create a temporary folder."));
        {
            const auto dump = openFolder(runtime);
            const auto entries = zipIndex(*dump, rel);
            const auto found = leftoversIn(*dump, rel, isOn);
            if (found.isEmpty())
                continue;
            for (auto it = found.cbegin(); it != found.cend(); ++it) {
                // What the wrapper stands in for: the kept script, itself perhaps a leftover wrapper.
                Wrapper w = *it;
                QByteArray data;
                for (int depth = 0;; ++depth) {
                    const auto kept = entries.constFind(scriptEntry(w.kept));
                    if (kept == entries.cend() || depth > 16)
                        fail(QStringLiteral("%1 in %2 was changed by %3, which isn't on, and the original it kept is "
                                            "missing. Prepare the game again with BuzzSetup.")
                                 .arg(it.key(), QFileInfo(rel).fileName(), it->mod));
                    drop.insert(kept.key());
                    drop.insert(scriptEntry(w.library));
                    data = zipRead(*dump, rel, *kept);
                    Wrapper next;
                    if (!parseWrapper(data, next) || isOn(next.mod))
                        break;
                    w = next;
                }
                const QString file = temp.filePath(QString::number(put.size()));
                QFile out(file);
                if (!out.open(QIODevice::WriteOnly) || out.write(data) != data.size())
                    fail(QStringLiteral("Can't write a temporary file (is the disk full?)."));
                out.close();
                put.append({it.key(), file});
                log(QStringLiteral("%1: %2 put back (%3 had changed it and isn't on).")
                        .arg(rel, it.key(), it->mod));
            }
            for (const auto &p : put)
                drop.remove(p.first);
        }
        zipPut(QDir(runtime).filePath(rel), put, false, {}, drop);
    }
}

AddonFiles buildScripts(const QJsonObject &scripts, const QString &modName, const QString &runtime,
                        const QString &addon, const ModIsOn &isOn, const Log &log) {
    const QString title = gameTitle(runtime);
    if (title.isEmpty())
        fail(QStringLiteral("This BuzzPrepare folder has no prepared game (game\\runtime\\disc). Prepare Buzz! Quiz "
                            "World with BuzzSetup first."));
    if (isApplied(addon))
        fail(QStringLiteral("Turn the mod off first."));
    const QString suffix = scripts.value("suffix").toString();
    const auto library = scripts.value("library").toObject();
    const QString global = library.value("global").toString(), hook = library.value("hook").toString();
    if (suffix.isEmpty() || global.isEmpty() || hook.isEmpty() || library.value("entry").toString().isEmpty())
        fail(QStringLiteral("The mod's mod.json is incomplete (scripts)."));
    QFile libraryFile(QDir(addon).filePath(library.value("source").toString()));
    if (!libraryFile.open(QIODevice::ReadOnly))
        fail(QStringLiteral("The mod's %1 is missing. Download the mod again.").arg(library.value("source").toString()));
    const QByteArray librarySource = libraryFile.readAll();
    QDir(filesDir(addon)).removeRecursively();
    const auto dump = openFolder(runtime);
    AddonFiles out;
    out.title = title;
    auto write = [&](int archive, const QString &rel, const QString &name, const QByteArray &data) {
        const QString path = builtFile(addon, rel, name);
        QDir().mkpath(QFileInfo(path).absolutePath());
        QSaveFile file(path);
        if (!file.open(QIODevice::WriteOnly) || file.write(data) != data.size() || !file.commit())
            fail(QStringLiteral("Can't write %1 (is the disk full?).").arg(QDir::toNativeSeparators(path)));
        out.entries.append(QJsonObject{{"archive", archive}, {"name", name}, {"size", double(data.size())}});
    };
    // An include name is the entry's path below Global/SCRIPTS, without .clu.
    auto includeName = [](QString entry) {
        if (entry.startsWith("Global/SCRIPTS/", Qt::CaseInsensitive))
            entry = entry.mid(15);
        if (entry.endsWith(".clu", Qt::CaseInsensitive))
            entry.chop(4);
        return entry;
    };
    for (const auto &value : scripts.value("archives").toArray()) {
        const auto a = value.toObject();
        const QString rel = resolve(a.value("path").toString(), title);
        if (!QFileInfo(QDir(runtime).filePath(rel)).isFile()) {
            // The update's script archive exists only once its .SDAT does (and the game unpacked it).
            const QString needs = resolve(a.value("needs").toString(), title);
            if (a.value("optional").toBool() && (needs.isEmpty() || !QFileInfo(QDir(runtime).filePath(needs)).isFile()))
                continue;
            if (rel.endsWith(".dec", Qt::CaseInsensitive))
                fail(QStringLiteral("Start Buzz! Quiz World once and close it (it unpacks its update files on the first "
                                    "start), then turn the mod on."));
            fail(QStringLiteral("%1 is missing from this game.").arg(QDir::toNativeSeparators(rel)));
        }
        const int index = int(out.archives.size());
        out.archives.append(QJsonObject{{"path", a.value("path").toString()}});
        const auto entries = zipIndex(*dump, rel);
        for (const auto &w : scripts.value("wrap").toArray()) {
            const QString entry = w.toObject().value("entry").toString();
            const auto it = entries.constFind(entry);
            if (it == entries.cend())
                fail(QStringLiteral("%1 has no %2.").arg(QFileInfo(rel).fileName(), entry));
            // Another mod that is on may have wrapped this script already: the wrappers then chain (ours
            // keeps theirs as its original). A wrapper of a mod that isn't on is a leftover; turnOnMod
            // clears those first.
            const QByteArray original = zipRead(*dump, rel, *it);
            Wrapper other;
            if (parseWrapper(original, other)) {
                if (other.mod == modName || !isOn(other.mod))
                    fail(QStringLiteral("%1 in %2 still holds changes of %3, which isn't on. Turn %4 on again to "
                                        "clear them.").arg(entry, QFileInfo(rel).fileName(), other.mod, modName));
                log(QStringLiteral("%1: %2 is also changed by %3; both changes stay.").arg(rel, entry, other.mod));
            }
            const QString kept = includeName(entry) + '_' + suffix;
            write(index, rel, entry.left(entry.size() - includeName(entry).size() - 4) + kept + ".clu", original);
            const QString wrapper =
                QStringLiteral("-- Buzz Mod Manager: %1. The game's original script is kept as %2.clu.\n"
                               "IncludeScript('%2')\n"
                               "if type(%3) ~= 'table' then IncludeScript('%4') end\n"
                               "if type(%3) == 'table' and type(%3.%5) == 'function' then %3.%5() end\n")
                    .arg(modName, kept, global, includeName(library.value("entry").toString()), hook);
            write(index, rel, entry, wrapper.toUtf8());
        }
        write(index, rel, library.value("entry").toString(), librarySource);
        log(QStringLiteral("%1: %2 scripts wrapped.").arg(rel).arg(scripts.value("wrap").toArray().size()));
    }
    if (out.archives.isEmpty())
        fail(QStringLiteral("None of the game's script archives was found."));
    return out;
}

bool isBuilt(const QString &addon) {
    return readJsonFile(QDir(addon).filePath("addon_manifest.json")).value("status").toString() == "built";
}

bool gameRunning() {
#ifdef Q_OS_WIN
    QProcess tasklist;
    tasklist.start("tasklist", {"/FI", "IMAGENAME eq BuzzQuizWorldRecomp.exe", "/NH"});
    if (!tasklist.waitForFinished(10000))
        return false;
    return QString::fromLocal8Bit(tasklist.readAll()).contains("BuzzQuizWorldRecomp.exe", Qt::CaseInsensitive);
#else
    return false;
#endif
}

void buildRecipe(const Recipe &recipe, const QMap<QString, QString> &picked, const QString &runtime,
                 const QString &addon, const Progress &progress, const Log &log) {
    const QString title = gameTitle(runtime);
    if (title.isEmpty())
        fail(QStringLiteral("This BuzzPrepare folder has no prepared game (game\\runtime\\disc). Prepare Buzz! Quiz "
                            "World with BuzzSetup first."));
    if (title != recipe.title)
        fail(QStringLiteral("This mod was made for Buzz! Quiz World %1, but this folder holds %2.").arg(recipe.title, title));
    if (isApplied(addon))
        fail(QStringLiteral("Turn the mod off before building it again."));
    // Open every archive the recipe reads.
    std::map<QString, std::unique_ptr<Dump>> dumps;
    dumps["game"] = openFolder(runtime);
    for (const auto &id : recipe.sourceIds())
        dumps[id] = openDump(picked.value(id));
    struct Archive {
        Dump *dump;
        QString path;
        QHash<QString, ZipEntry> index;
    };
    std::map<std::pair<QString, QString>, Archive> archives;
    auto archive = [&](const QString &source, const QString &path) -> Archive & {
        const auto key = std::make_pair(source, path);
        auto it = archives.find(key);
        if (it == archives.end()) {
            Dump *dump = dumps.at(source).get();
            const QString resolved = resolve(path, title);
            if (!dump->exists(resolved)) {
                if (source == "game" && resolved.endsWith(".dec", Qt::CaseInsensitive))
                    fail(QStringLiteral("Start Buzz! Quiz World once and close it (it unpacks its update files on the "
                                        "first start), then build again."));
                fail(QStringLiteral("%1 is missing from %2.").arg(resolved, source == "game" ? QStringLiteral("this game")
                                                                                             : source));
            }
            it = archives.emplace(key, Archive{dump, resolved, zipIndex(*dump, resolved)}).first;
        }
        return it->second;
    };
    // Source entries are read once and kept while they're used (entries come grouped by folder).
    QHash<int, QByteArray> cache;
    qint64 cached = 0;
    auto sourceData = [&](int i) -> const QByteArray & {
        auto it = cache.find(i);
        if (it != cache.end())
            return *it;
        if (cached > 512LL * 1024 * 1024) {
            cache.clear();
            cached = 0;
        }
        const auto s = recipe.sources.at(i).toObject();
        const QString source = s.value("source").toString();
        auto &a = archive(source, s.value("archive").toString());
        const QString entry = s.value("entry").toString();
        if (!a.index.contains(entry))
            fail(QStringLiteral("%1 has no %2: this copy of the game differs from the one the mod was made with.")
                     .arg(source == "game" ? QStringLiteral("Buzz! Quiz World") : source, entry));
        QByteArray data = zipRead(*a.dump, a.path, a.index.value(entry));
        if (sha1(data) != s.value("sha1").toString())
            fail(QStringLiteral("%1 in %2 differs from the copy the mod was made with (%3).")
                     .arg(entry, source == "game" ? QStringLiteral("Buzz! Quiz World") : source, a.path));
        cached += data.size();
        return *cache.insert(i, data);
    };

    QFile file(recipe.file);
    if (!file.open(QIODevice::ReadOnly))
        fail(QStringLiteral("Can't open the recipe."));
    QDir(filesDir(addon)).removeRecursively();
    qint64 total = 0, done = 0;
    for (const auto &e : recipe.entries)
        total += qint64(e.toObject().value("size").toDouble());
    int lastPercent = -1;
    for (const auto &value : recipe.entries) {
        const auto e = value.toObject();
        const QString arch = resolve(recipe.archives.at(e.value("archive").toInt()).toObject().value("path").toString(), title);
        const QString name = e.value("name").toString();
        const auto ops = e.value("ops").toArray();
        const auto lit = e.value("lit").toArray();
        QByteArray literal;
        if (const qint64 size = qint64(lit.at(1).toDouble()); size > 0) {
            file.seek(recipe.blobStart + qint64(lit.at(0).toDouble()));
            literal = qUncompress(file.read(size));
            if (literal.isEmpty())
                fail(QStringLiteral("The mod's recipe is damaged at %1. Download the mod again.").arg(name));
        }
        file.seek(recipe.opsStart + qint64(ops.at(0).toDouble()) * 16);
        const QByteArray opBytes = file.read(qint64(ops.at(1).toDouble()) * 16);
        QByteArray out;
        out.reserve(qint64(e.value("size").toDouble()));
        qint64 lp = 0;
        for (qint64 p = 0; p + 16 <= opBytes.size(); p += 16) {
            const auto *op = reinterpret_cast<const uchar *>(opBytes.constData()) + p;
            const quint32 ref = qFromLittleEndian<quint32>(op + 4);
            const quint32 offset = qFromLittleEndian<quint32>(op + 8);
            const quint32 length = qFromLittleEndian<quint32>(op + 12);
            if (op[0] == 1) {
                const QByteArray &src = sourceData(int(ref));
                if (qint64(offset) + length > src.size())
                    fail(QStringLiteral("The mod's recipe is damaged at %1.").arg(name));
                out.append(src.constData() + offset, length);
            } else {
                if (lp + length > literal.size())
                    fail(QStringLiteral("The mod's recipe is damaged at %1.").arg(name));
                out.append(literal.constData() + lp, length);
                lp += length;
            }
        }
        if (sha1(out) != e.value("sha1").toString())
            fail(QStringLiteral("%1 didn't rebuild correctly: one of your game copies differs from the ones the mod "
                                "was made with.").arg(name));
        const QString target = builtFile(addon, arch, name);
        QDir().mkpath(QFileInfo(target).absolutePath());
        QFile outFile(target);
        if (!outFile.open(QIODevice::WriteOnly) || outFile.write(out) != out.size())
            fail(QStringLiteral("Can't write %1 (is the disk full?).").arg(QDir::toNativeSeparators(target)));
        done += out.size();
        const int percent = int(20 + 75 * double(done) / std::max<qint64>(1, total));
        if (percent != lastPercent) {
            lastPercent = percent;
            progress(percent, QStringLiteral("Building %1 (%2 of %3 MB)…")
                                  .arg(QFileInfo(arch).fileName()).arg(done >> 20).arg(total >> 20));
        }
    }
    log(QStringLiteral("Rebuilt %1 files (%2 MB), every one checked against the tested version.")
            .arg(recipe.entries.size()).arg(total >> 20));
}

void applyMod(const Recipe &recipe, const QString &runtime, const QString &addon, const Progress &progress,
              const Log &log) {
    if (!isBuilt(addon))
        fail(QStringLiteral("Build the mod first (Configure → Save & Build)."));
    applyFiles(recipeFiles(recipe), runtime, addon, progress, log);
}

void applyFiles(const AddonFiles &recipe, const QString &runtime, const QString &addon, const Progress &progress,
                const Log &log) {
    const QString title = gameTitle(runtime);
    if (title != recipe.title)
        fail(QStringLiteral("This mod was made for Buzz! Quiz World %1, but this folder holds %2.").arg(recipe.title, title));
    if (gameRunning())
        fail(QStringLiteral("Close Buzz! Quiz World first."));
    if (isApplied(addon))
        removeMod(runtime, addon, progress, log); // re-apply cleanly
    // Group entries per archive and check everything before changing anything.
    QVector<QVector<QPair<QString, QString>>> perArchive(recipe.archives.size());
    qint64 total = 0;
    for (const auto &value : recipe.entries) {
        const auto e = value.toObject();
        const int a = e.value("archive").toInt();
        const QString arch = resolve(recipe.archives.at(a).toObject().value("path").toString(), title);
        const QString built = builtFile(addon, arch, e.value("name").toString());
        if (QFileInfo(built).size() != qint64(e.value("size").toDouble()))
            fail(QStringLiteral("The built files are incomplete: build the mod again (Configure → Save & Build)."));
        perArchive[a].append({e.value("name").toString(), built});
        total += qint64(e.value("size").toDouble());
    }
    for (const auto &value : recipe.archives) {
        const auto a = value.toObject();
        const QString path = QDir(runtime).filePath(resolve(a.value("path").toString(), title));
        if (!a.value("create").toBool() && !QFileInfo(path).isFile()) {
            if (path.endsWith(".dec", Qt::CaseInsensitive))
                fail(QStringLiteral("Start Buzz! Quiz World once and close it (it unpacks its update files on the first "
                                    "start), then turn the mod on."));
            fail(QStringLiteral("%1 is missing from this game.").arg(QDir::toNativeSeparators(path)));
        }
    }
    QJsonArray state;
    const qint64 order = QDateTime::currentMSecsSinceEpoch();
    auto save = [&] {
        writeJsonFile(appliedFile(addon), QJsonObject{{"title", title},
                                                      {"applied", QDateTime::currentDateTime().toString(Qt::ISODate)},
                                                      {"order", double(order)},
                                                      {"archives", state}});
    };
    qint64 done = 0;
    try {
        for (int i = 0; i < recipe.archives.size(); ++i) {
            const auto a = recipe.archives.at(i).toObject();
            const QString rel = resolve(a.value("path").toString(), title);
            const QString target = QDir(runtime).filePath(rel);
            const bool exists = QFileInfo(target).isFile();
            const bool create = a.value("create").toBool();
            QJsonObject record{{"path", rel}, {"created", !exists}};
            if (exists) {
                // New entries go where the archive's directory starts, and nothing before it changes. So the
                // backup is just that original end of the file; turning off cuts the file back and rewrites it.
                QFile file(target);
                if (!file.open(QIODevice::ReadOnly))
                    fail(QStringLiteral("Can't open %1: %2").arg(QDir::toNativeSeparators(target), file.errorString()));
                QVector<CentralRecord> records;
                qint64 start = 0, shift = 0;
                readDirectory(file, records, start, shift);
                file.seek(start);
                const QByteArray tail = file.readAll();
                const qint64 size = file.size();
                file.close();
                const QString backup = backupFile(addon, rel) + ".end";
                QDir().mkpath(QFileInfo(backup).absolutePath());
                QSaveFile out(backup);
                if (!out.open(QIODevice::WriteOnly) || out.write(tail) != tail.size() || !out.commit())
                    fail(QStringLiteral("Can't back up %1 (is the disk full?).").arg(QDir::toNativeSeparators(target)));
                record["backup"] = "end";
                record["offset"] = double(start);
                record["size"] = double(size);
                record["sha1"] = sha1(tail);
            }
            state.append(record);
            save();
            zipPut(target, perArchive[i], create || !exists, [&](qint64 bytes) {
                done += bytes;
                progress(int(100 * double(done) / std::max<qint64>(1, total)),
                         QStringLiteral("Adding to %1…").arg(QFileInfo(rel).fileName()));
            });
            log(QStringLiteral("%1: %2 %3 entries.").arg(rel, exists ? "added/replaced" : "created with").arg(perArchive[i].size()));
        }
    } catch (...) {
        log(QStringLiteral("Failed; putting the original files back."));
        try {
            removeMod(runtime, addon, [](int, const QString &) {}, log);
        } catch (...) {
        }
        throw;
    }
    progress(100, QStringLiteral("On."));
}

QStringList gameFileNames() { return {"BuzzQuizWorldRecomp.exe", "game-build.json"}; }

void applyGameFiles(const QVector<GameFile> &files, const QString &runtime, const QString &addon,
                    const Progress &progress, const Log &log) {
    if (gameRunning())
        fail(QStringLiteral("Close Buzz! Quiz World first."));
    if (isApplied(addon))
        removeMod(runtime, addon, progress, log); // re-apply cleanly
    const QString game = gameFolder(runtime);
    // Check everything before changing anything.
    for (const auto &f : files) {
        if (!gameFileNames().contains(f.name))
            fail(QStringLiteral("This mod wants to replace %1, which a mod may not replace.").arg(f.name));
        const QString src = QDir(addon).filePath(f.from);
        const QString target = QDir(game).filePath(f.name);
        progress(0, QStringLiteral("Checking %1…").arg(f.name));
        if (sha256File(src) != f.patched.toLower())
            fail(QStringLiteral("The mod's %1 is missing or damaged. Download the mod again.").arg(f.from));
        const QString now = sha256File(target);
        if (now.isEmpty())
            fail(QStringLiteral("%1 is missing from this game.").arg(QDir::toNativeSeparators(target)));
        if (now == f.patched.toLower())
            fail(QStringLiteral("game\\%1 is already this mod's version (copied in by hand?), so the original can't be "
                                "backed up. Put the original back, then turn the mod on.").arg(f.name));
        if (now != f.original.toLower())
            fail(QStringLiteral("game\\%1 isn't the version this mod was made for (was the runtime updated?). "
                                "This mod can't go on: it would put an old runtime back.").arg(f.name));
    }
    QJsonArray state;
    const qint64 order = QDateTime::currentMSecsSinceEpoch();
    auto save = [&] {
        writeJsonFile(appliedFile(addon), QJsonObject{{"title", gameTitle(runtime)},
                                                      {"applied", QDateTime::currentDateTime().toString(Qt::ISODate)},
                                                      {"order", double(order)},
                                                      {"archives", state}});
    };
    int n = 0;
    try {
        for (const auto &f : files) {
            const QString target = QDir(game).filePath(f.name);
            const QString backup = gameBackup(addon, f.name);
            progress(int(100.0 * n++ / std::max<qsizetype>(1, files.size())), QStringLiteral("Replacing %1…").arg(f.name));
            QDir().mkpath(QFileInfo(backup).absolutePath());
            QFile::remove(backup);
            if (!QFile::copy(target, backup) || sha256File(backup) != f.original.toLower())
                fail(QStringLiteral("Can't back up %1 (is the disk full?).").arg(QDir::toNativeSeparators(target)));
            state.append(QJsonObject{{"path", f.name}, {"game", true},
                                     {"original", f.original.toLower()}, {"patched", f.patched.toLower()}});
            save();
            putFile(QDir(addon).filePath(f.from), target, f.patched.toLower());
            log(QStringLiteral("game\\%1: replaced (original backed up).").arg(f.name));
        }
    } catch (...) {
        log(QStringLiteral("Failed; putting the original files back."));
        try {
            removeMod(runtime, addon, [](int, const QString &) {}, log);
        } catch (...) {
        }
        throw;
    }
    progress(100, QStringLiteral("On."));
}

void removeMod(const QString &runtime, const QString &addon, const Progress &progress, const Log &log) {
    const auto applied = readJsonFile(appliedFile(addon));
    if (applied.isEmpty())
        return;
    if (gameRunning())
        fail(QStringLiteral("Close Buzz! Quiz World first."));
    const auto archives = applied.value("archives").toArray();
    int n = 0;
    for (const auto &value : archives) {
        const auto a = value.toObject();
        const QString rel = a.value("path").toString();
        const QString target = QDir(runtime).filePath(rel);
        progress(int(100.0 * n++ / std::max<qsizetype>(1, archives.size())),
                 QStringLiteral("Restoring %1…").arg(QFileInfo(rel).fileName()));
        if (a.value("game").toBool()) { // a whole game file (applyGameFiles)
            const QString game = QDir(gameFolder(runtime)).filePath(rel);
            const QString backup = gameBackup(addon, rel);
            const QString now = sha256File(game);
            if (now == a.value("original").toString()) {
                log(QStringLiteral("game\\%1: already the original.").arg(rel));
            } else if (now == a.value("patched").toString() || now.isEmpty()) {
                if (sha256File(backup) != a.value("original").toString())
                    fail(QStringLiteral("The backup of game\\%1 is missing or damaged; prepare the game again with "
                                        "BuzzSetup to get the original file back.").arg(rel));
                putFile(backup, game, a.value("original").toString());
                log(QStringLiteral("game\\%1: original restored.").arg(rel));
            } else {
                log(QStringLiteral("game\\%1 was replaced since this mod went on (a runtime update?): left as it is.")
                        .arg(rel));
            }
            QFile::remove(backup);
            continue;
        }
        if (a.value("backup").toString() == "end") {
            const QString backup = backupFile(addon, rel) + ".end";
            QFile saved(backup);
            if (!saved.open(QIODevice::ReadOnly))
                fail(QStringLiteral("The backup of %1 is missing; prepare the game again with BuzzSetup to get the "
                                    "original file back.").arg(rel));
            const QByteArray tail = saved.readAll();
            saved.close();
            if (sha1(tail) != a.value("sha1").toString())
                fail(QStringLiteral("The backup of %1 is damaged.").arg(rel));
            const qint64 offset = qint64(a.value("offset").toDouble());
            QFile file(target);
            if (!file.open(QIODevice::ReadWrite) || file.size() < offset)
                fail(QStringLiteral("Can't restore %1: is the game still open?").arg(QDir::toNativeSeparators(target)));
            if (!file.resize(offset) || !file.seek(offset) || file.write(tail) != tail.size())
                fail(QStringLiteral("Can't restore %1: %2").arg(QDir::toNativeSeparators(target), file.errorString()));
            file.close();
            if (QFileInfo(target).size() != qint64(a.value("size").toDouble()))
                fail(QStringLiteral("%1 wasn't restored to its original size.").arg(QDir::toNativeSeparators(target)));
            QFile::remove(backup);
            if (target.endsWith(".dec", Qt::CaseInsensitive)) {
                QFile f(target);
                if (f.open(QIODevice::ReadWrite))
                    f.setFileTime(QDateTime::currentDateTime(), QFileDevice::FileModificationTime);
            }
        } else if (a.value("backup").toBool()) { // whole-file backup (Mod Manager 0.2.0)
            const QString backup = backupFile(addon, rel);
            if (!QFileInfo::exists(backup))
                fail(QStringLiteral("The backup of %1 is missing; prepare the game again with BuzzSetup to get the "
                                    "original file back.").arg(rel));
            if (QFileInfo::exists(target) && !QFile::remove(target))
                fail(QStringLiteral("Can't replace %1: is the game still open?").arg(QDir::toNativeSeparators(target)));
            if (!QFile::rename(backup, target) && !QFile::copy(backup, target))
                fail(QStringLiteral("Can't restore %1.").arg(QDir::toNativeSeparators(target)));
            QFile::remove(backup);
            // A restored cache must stay newer than its encrypted file, or the runtime rebuilds it anyway.
            if (target.endsWith(".dec", Qt::CaseInsensitive)) {
                QFile f(target);
                if (f.open(QIODevice::ReadWrite))
                    f.setFileTime(QDateTime::currentDateTime(), QFileDevice::FileModificationTime);
            }
        } else if (a.value("created").toBool()) {
            QFile::remove(target);
        }
        log(QStringLiteral("%1: original restored.").arg(rel));
    }
    QDir(QDir(addon).filePath("original")).removeRecursively();
    QFile::remove(appliedFile(addon));
    progress(100, QStringLiteral("Off."));
}

} // namespace modmgr
