#include "sources.h"
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QHash>
#include <QSet>
#include <QtEndian>
#include <stdexcept>

namespace modmgr {
namespace {

[[noreturn]] void fail(const QString &message) { throw std::runtime_error(message.toStdString()); }

QString normal(QString path) { return path.replace('\\', '/').toUpper(); }

// ---------------------------------------------------------------- folder dumps
class FolderDump : public Dump {
  public:
    explicit FolderDump(QString root) : root_(std::move(root)) {}
    QString kind() const override { return "folder"; }
    QString root() const override { return root_; }
    bool exists(const QString &path) override { return QFileInfo(locate(path)).isFile(); }
    qint64 size(const QString &path) override { return QFileInfo(locate(path)).size(); }
    QByteArray readAt(const QString &path, qint64 offset, qint64 length) override {
        QFile file(locate(path));
        if (!file.open(QIODevice::ReadOnly) || !file.seek(offset))
            return {};
        return file.read(length);
    }

  private:
    QString root_;
    // Windows paths are case-insensitive; elsewhere match each part ignoring case.
    QString locate(const QString &path) const {
        QString current = root_;
        for (const auto &part : path.split('/', Qt::SkipEmptyParts)) {
            const QString direct = QDir(current).filePath(part);
            if (QFileInfo::exists(direct)) {
                current = direct;
                continue;
            }
            const auto names = QDir(current).entryList(QDir::AllEntries | QDir::NoDotAndDotDot | QDir::Hidden);
            const auto match = std::find_if(names.begin(), names.end(), [&](const QString &name) {
                return name.compare(part, Qt::CaseInsensitive) == 0;
            });
            if (match == names.end())
                return direct;
            current = QDir(current).filePath(*match);
        }
        return current;
    }
};

// ---------------------------------------------------------------- ISO 9660 dumps
class IsoDump : public Dump {
  public:
    explicit IsoDump(const QString &path) : file_(path) {
        if (!file_.open(QIODevice::ReadOnly))
            fail(QStringLiteral("Can't open the disc image: %1").arg(file_.errorString()));
        const QByteArray pvd = raw(16 * 2048, 2048);
        if (pvd.size() < 2048 || pvd.mid(1, 5) != "CD001")
            fail(QStringLiteral("This file isn't a PS3 disc image (no ISO 9660 file system found)."));
        const auto *root = reinterpret_cast<const uchar *>(pvd.constData()) + 156;
        walk(qFromLittleEndian<quint32>(root + 2), qFromLittleEndian<quint32>(root + 10), {}, 0);
    }
    QString kind() const override { return "iso"; }
    QString root() const override { return file_.fileName(); }
    bool exists(const QString &path) override { return files_.contains(normal(path)); }
    qint64 size(const QString &path) override {
        const auto it = files_.constFind(normal(path));
        if (it == files_.cend())
            return -1;
        qint64 total = 0;
        for (const auto &extent : *it)
            total += extent.second;
        return total;
    }
    QByteArray readAt(const QString &path, qint64 offset, qint64 length) override {
        const auto it = files_.constFind(normal(path));
        if (it == files_.cend())
            return {};
        QByteArray out;
        for (const auto &[start, extentSize] : *it) {
            if (length <= 0)
                break;
            if (offset >= extentSize) {
                offset -= extentSize;
                continue;
            }
            const qint64 take = std::min(length, extentSize - offset);
            out += raw(start + offset, take);
            length -= take;
            offset = 0;
        }
        return out;
    }

  private:
    QFile file_;
    QHash<QString, QVector<QPair<qint64, qint64>>> files_; // path -> (byte offset, size) extents

    QByteArray raw(qint64 offset, qint64 length) {
        if (!file_.seek(offset))
            return {};
        return file_.read(length);
    }
    void walk(quint32 lba, quint32 size, const QString &prefix, int depth) {
        if (depth > 12 || size > 16 * 1024 * 1024)
            return;
        const QByteArray dir = raw(qint64(lba) * 2048, size);
        QSet<QString> seenDirs;
        for (qint64 pos = 0; pos < dir.size();) {
            const auto *rec = reinterpret_cast<const uchar *>(dir.constData()) + pos;
            const int length = rec[0];
            if (length == 0) { // records don't cross sectors: skip to the next one
                pos = (pos / 2048 + 1) * 2048;
                continue;
            }
            if (pos + length > dir.size() || length < 34)
                break;
            const quint32 extent = qFromLittleEndian<quint32>(rec + 2);
            const quint32 dataSize = qFromLittleEndian<quint32>(rec + 10);
            const int flags = rec[25];
            const int nameLength = rec[32];
            QByteArray name(reinterpret_cast<const char *>(rec + 33), nameLength);
            pos += length;
            if (nameLength == 1 && (name[0] == '\0' || name[0] == '\1'))
                continue; // "." and ".."
            if (const int version = name.indexOf(';'); version >= 0)
                name.truncate(version);
            if (name.endsWith('.'))
                name.chop(1);
            const QString path = prefix + QString::fromLatin1(name).toUpper();
            if (flags & 0x02) {
                if (!seenDirs.contains(path)) {
                    seenDirs.insert(path);
                    walk(extent, dataSize, path + '/', depth + 1);
                }
            } else {
                // Files over 4 GiB come as several records of the same name (multi-extent).
                files_[path].append({qint64(extent) * 2048, qint64(dataSize)});
            }
        }
    }
};

QString findDumpRoot(const QString &picked) {
    // The folder itself, or a parent of the file/folder the user picked.
    QFileInfo info(picked);
    QDir dir = info.isDir() ? QDir(info.absoluteFilePath()) : info.absoluteDir();
    for (int up = 0; up < 6; ++up) {
        if (QFileInfo(dir.filePath("PS3_GAME/PARAM.SFO")).isFile())
            return dir.absolutePath();
        if (!dir.cdUp())
            break;
    }
    return {};
}

} // namespace

QByteArray Dump::readAll(const QString &path, qint64 limit) {
    const qint64 total = size(path);
    if (total < 0)
        return {};
    return readAt(path, 0, std::min(total, limit));
}

std::unique_ptr<Dump> openFolder(const QString &root) { return std::make_unique<FolderDump>(root); }

std::unique_ptr<Dump> openDump(const QString &picked) {
    const QString path = QDir::cleanPath(picked.trimmed());
    if (path.isEmpty())
        fail(QStringLiteral("Not set."));
    const QFileInfo info(path);
    if (!info.exists())
        fail(QStringLiteral("This path doesn't exist."));
    if (info.isFile() && info.suffix().compare("iso", Qt::CaseInsensitive) == 0)
        return std::make_unique<IsoDump>(info.absoluteFilePath());
    const QString root = findDumpRoot(path);
    if (root.isEmpty())
        fail(QStringLiteral("No PS3 game here: choose the dump folder that holds PS3_GAME, or a .iso file."));
    return std::make_unique<FolderDump>(root);
}

QMap<QString, QString> paramSfo(const QByteArray &data) {
    QMap<QString, QString> values;
    if (data.size() < 20 || !data.startsWith(QByteArray("\0PSF", 4)))
        return values;
    const auto *base = reinterpret_cast<const uchar *>(data.constData());
    const quint32 keys = qFromLittleEndian<quint32>(base + 8);
    const quint32 table = qFromLittleEndian<quint32>(base + 12);
    const quint32 count = qFromLittleEndian<quint32>(base + 16);
    for (quint32 i = 0; i < count && 20 + (i + 1) * 16 <= quint32(data.size()); ++i) {
        const auto *entry = base + 20 + i * 16;
        const quint32 keyOffset = keys + qFromLittleEndian<quint16>(entry);
        const quint16 format = qFromLittleEndian<quint16>(entry + 2);
        const quint32 length = qFromLittleEndian<quint32>(entry + 4);
        const quint32 dataOffset = table + qFromLittleEndian<quint32>(entry + 12);
        if (keyOffset >= quint32(data.size()) || dataOffset + length > quint32(data.size()))
            continue;
        const QString key = QString::fromLatin1(data.constData() + keyOffset);
        if (format == 0x0204 || format == 0x0004) // UTF-8 text
            values[key] = QString::fromUtf8(data.constData() + dataOffset, int(length)).section(QChar('\0'), 0, 0);
        else if (format == 0x0404 && length >= 4)
            values[key] = QString::number(qFromLittleEndian<quint32>(base + dataOffset));
    }
    return values;
}

QHash<QString, ZipEntry> zipIndex(Dump &dump, const QString &path) {
    const QString file = QFileInfo(path).fileName();
    const qint64 total = dump.size(path);
    if (total < 22)
        fail(QStringLiteral("%1 is missing or empty.").arg(file));
    // Buzz .PAK files are stored ZIPs, often after a few bytes of zero padding.
    // Anything else at the start means the data is still encrypted.
    const QByteArray head = dump.readAt(path, 0, 64);
    int start = 0;
    while (start < head.size() && head[start] == '\0')
        ++start;
    if (head.mid(start, 4) != QByteArray("PK\x03\x04", 4))
        fail(QStringLiteral("%1 can't be read: the data is encrypted.").arg(file));
    const qint64 tailSize = std::min<qint64>(total, 65536 + 22);
    const qint64 tailStart = total - tailSize;
    const QByteArray tail = dump.readAt(path, tailStart, tailSize);
    const int eocd = tail.lastIndexOf(QByteArray("PK\x05\x06", 4));
    if (eocd < 0 || eocd + 22 > tail.size())
        fail(QStringLiteral("%1 is damaged (no ZIP directory).").arg(file));
    const auto *e = reinterpret_cast<const uchar *>(tail.constData()) + eocd;
    qint64 count = qFromLittleEndian<quint16>(e + 10);
    qint64 directorySize = qFromLittleEndian<quint32>(e + 12);
    qint64 storedOffset = qFromLittleEndian<quint32>(e + 16);
    // Like Python's zipfile, place the directory right before its end record; stored offsets are
    // corrected by the same amount if they don't count leading data.
    qint64 directoryOffset = tailStart + eocd - directorySize;
    if (storedOffset == 0xFFFFFFFF || count == 0xFFFF) { // ZIP64
        const int locator = eocd - 20;
        if (locator < 0 || tail.mid(locator, 4) != QByteArray("PK\x06\x07", 4))
            fail(QStringLiteral("%1 is damaged (bad ZIP64 directory).").arg(file));
        const qint64 record = tailStart + locator - 56;
        const QByteArray z64 = dump.readAt(path, record, 56);
        if (z64.size() < 56 || !z64.startsWith(QByteArray("PK\x06\x06", 4)))
            fail(QStringLiteral("%1 is damaged (bad ZIP64 record).").arg(file));
        const auto *z = reinterpret_cast<const uchar *>(z64.constData());
        count = qint64(qFromLittleEndian<quint64>(z + 32));
        directorySize = qint64(qFromLittleEndian<quint64>(z + 40));
        storedOffset = qint64(qFromLittleEndian<quint64>(z + 48));
        directoryOffset = record - directorySize;
    }
    if (directorySize > 256 * 1024 * 1024 || directoryOffset < 0 || directoryOffset + directorySize > total)
        fail(QStringLiteral("%1 is damaged (bad ZIP directory).").arg(file));
    const qint64 shift = directoryOffset - storedOffset;
    const QByteArray directory = dump.readAt(path, directoryOffset, directorySize);
    QHash<QString, ZipEntry> entries;
    entries.reserve(int(count));
    for (qint64 pos = 0; pos + 46 <= directory.size() && entries.size() < count;) {
        const auto *rec = reinterpret_cast<const uchar *>(directory.constData()) + pos;
        if (qFromLittleEndian<quint32>(rec) != 0x02014b50)
            break;
        const int nameLength = qFromLittleEndian<quint16>(rec + 28);
        const int extra = qFromLittleEndian<quint16>(rec + 30);
        const int comment = qFromLittleEndian<quint16>(rec + 32);
        ZipEntry entry;
        entry.method = qFromLittleEndian<quint16>(rec + 10);
        entry.crc = qFromLittleEndian<quint32>(rec + 16);
        entry.size = qFromLittleEndian<quint32>(rec + 24);
        entry.localOffset = qint64(qFromLittleEndian<quint32>(rec + 42)) + shift;
        entries.insert(QString::fromUtf8(directory.constData() + pos + 46, nameLength), entry);
        pos += 46 + nameLength + extra + comment;
    }
    return entries;
}

QByteArray zipRead(Dump &dump, const QString &path, const ZipEntry &entry) {
    const QByteArray local = dump.readAt(path, entry.localOffset, 30);
    if (local.size() < 30 || !local.startsWith(QByteArray("PK\x03\x04", 4)))
        fail(QStringLiteral("%1 is damaged (bad entry header).").arg(QFileInfo(path).fileName()));
    if (entry.method != 0)
        fail(QStringLiteral("%1 has a compressed entry; Buzz archives are expected to be stored.")
                 .arg(QFileInfo(path).fileName()));
    const auto *l = reinterpret_cast<const uchar *>(local.constData());
    const qint64 data = entry.localOffset + 30 + qFromLittleEndian<quint16>(l + 26) + qFromLittleEndian<quint16>(l + 28);
    QByteArray bytes = dump.readAt(path, data, entry.size);
    if (bytes.size() != entry.size)
        fail(QStringLiteral("%1 is damaged (entry cut short).").arg(QFileInfo(path).fileName()));
    return bytes;
}

QStringList zipEntries(Dump &dump, const QString &path) { return zipIndex(dump, path).keys(); }

CheckResult checkSource(const SourceSpec &spec, const QString &picked) {
    CheckResult result;
    try {
        auto dump = openDump(picked);
        result.resolvedRoot = QDir::toNativeSeparators(dump->root());
        result.kind = dump->kind();
        const auto sfo = paramSfo(dump->readAll("PS3_GAME/PARAM.SFO", 64 * 1024));
        if (sfo.isEmpty()) {
            if (dump->kind() == "iso")
                fail(QStringLiteral("This disc image is encrypted. Decrypt it first (or extract it to a folder), then pick it again."));
            fail(QStringLiteral("PS3_GAME/PARAM.SFO is missing or damaged."));
        }
        result.titleId = sfo.value("TITLE_ID").trimmed().toUpper();
        result.title = sfo.value("TITLE").simplified();
        if (!spec.titleIds.isEmpty() && !spec.titleIds.contains(result.titleId))
            fail(QStringLiteral("This is %1 (%2), not %3.")
                     .arg(result.titleId, result.title, spec.titleIds.join(QStringLiteral(" / "))));
        for (auto it = spec.files.cbegin(); it != spec.files.cend(); ++it) {
            QStringList entries;
            try {
                entries = zipEntries(*dump, it.key());
            } catch (const std::runtime_error &error) {
                if (dump->kind() == "iso" && QString::fromUtf8(error.what()).contains("encrypted"))
                    fail(QStringLiteral("This disc image is encrypted. Decrypt it first (or extract it to a folder), then pick it again."));
                throw;
            }
            QSet<QString> lower;
            for (const auto &name : entries)
                lower.insert(name.toLower());
            for (const auto &need : it.value()) {
                const QString want = need.toLower();
                const bool found = want.endsWith('/')
                    ? std::any_of(entries.cbegin(), entries.cend(),
                                  [&](const QString &name) { return name.toLower().startsWith(want); })
                    : lower.contains(want);
                if (!found)
                    fail(QStringLiteral("%1 has no %2: is this dump complete?").arg(QFileInfo(it.key()).fileName(), need));
            }
            result.details.insert(it.key(), QJsonObject{{"size", double(dump->size(it.key()))},
                                                        {"entries", int(entries.size())}});
        }
        result.ok = true;
        result.message = QStringLiteral("%1 · %2 · %3")
                             .arg(result.titleId, result.title,
                                  result.kind == "iso" ? QStringLiteral("disc image") : QStringLiteral("folder"));
    } catch (const std::exception &error) {
        result.ok = false;
        result.message = QString::fromUtf8(error.what());
    }
    return result;
}

} // namespace modmgr
