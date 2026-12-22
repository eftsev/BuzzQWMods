#pragma once
// Read-only access to PS3 game dumps: an extracted (JB) folder or a decrypted .iso.
// Nothing is extracted to disk; only PARAM.SFO and the ZIP directories of the .PAK
// archives are read.
#include <QByteArray>
#include <QHash>
#include <QJsonObject>
#include <QMap>
#include <QString>
#include <QStringList>
#include <QVector>
#include <memory>

namespace modmgr {

// One dump: files addressed by upper-case paths below the disc root, e.g.
// "PS3_GAME/USRDIR/GAME/GLOBAL.PAK".
class Dump {
  public:
    virtual ~Dump() = default;
    virtual QString kind() const = 0; // "folder" or "iso"
    virtual QString root() const = 0; // the folder or the .iso file
    virtual bool exists(const QString &path) = 0;
    virtual qint64 size(const QString &path) = 0;
    virtual QByteArray readAt(const QString &path, qint64 offset, qint64 length) = 0;
    QByteArray readAll(const QString &path, qint64 limit = 1 << 20);
};

// Opens what the user picked: a dump folder or any folder/file inside it
// (PS3_GAME, USRDIR, GAME, GLOBAL.PAK...), or a .iso. Throws std::runtime_error
// with a user-facing message when it is not a usable PS3 game dump.
std::unique_ptr<Dump> openDump(const QString &picked);

// A folder read as a dump without looking for PS3_GAME (e.g. game/runtime).
std::unique_ptr<Dump> openFolder(const QString &root);

// PARAM.SFO key/value pairs (TITLE_ID, TITLE, ...).
QMap<QString, QString> paramSfo(const QByteArray &data);

// A stored entry of a ZIP archive (central directory data).
struct ZipEntry {
    qint64 localOffset = 0; // actual file position of the local header
    qint64 size = 0;
    int method = 0;
    quint32 crc = 0;
};
// All entries of a ZIP archive by name. Throws std::runtime_error with a user-facing message.
QHash<QString, ZipEntry> zipIndex(Dump &dump, const QString &path);
// The bytes of a stored entry. Throws if the entry is compressed or damaged.
QByteArray zipRead(Dump &dump, const QString &path, const ZipEntry &entry);

// Entry names of a ZIP archive (the .PAK files are plain stored ZIPs); reads only
// the central directory. Throws std::runtime_error if the data is not a ZIP.
QStringList zipEntries(Dump &dump, const QString &path);

// What a source of a mod must be: its title IDs and, per archive, entries it must hold
// (a name ending in '/' means "at least one entry under this folder").
struct SourceSpec {
    QString id, label, region;
    QStringList titleIds;
    QMap<QString, QStringList> files;
    bool optional = false;
};

struct CheckResult {
    bool ok = false;
    QString message;      // one line for the UI
    QString resolvedRoot; // the dump's root folder or .iso
    QString kind;         // folder / iso
    QString titleId, title;
    QJsonObject details;  // per archive: size and entry count
};

CheckResult checkSource(const SourceSpec &spec, const QString &picked);

} // namespace modmgr
