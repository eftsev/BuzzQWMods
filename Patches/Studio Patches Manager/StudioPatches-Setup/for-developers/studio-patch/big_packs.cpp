#include "big_packs.h"
#include <QCoreApplication>
#include <QDateTime>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QMutex>

namespace studio {
namespace {
const QString patchId = QStringLiteral("big-packs");
QJsonObject readJson(const QString &path) {
    QFile file(path);
    return file.open(QIODevice::ReadOnly) ? QJsonDocument::fromJson(file.readAll()).object() : QJsonObject();
}
QDir patchesFolder() { return QDir(QCoreApplication::applicationDirPath() + "/patches"); }
} // namespace

bool bigPacksOn() {
    if (const auto forced = qEnvironmentVariable("BUZZ_STUDIO_PATCHES"); !forced.isNull())
        return forced.split(QLatin1Char(','), Qt::SkipEmptyParts).contains(patchId);
    // Packs are built on a worker thread.
    static QMutex mutex;
    static QDateTime stamp;
    static qint64 size = -1;
    static bool enabled = false;
    const QMutexLocker lock(&mutex);
    const QFileInfo info(patchesFolder().filePath("patches.json"));
    const auto now = info.exists() ? info.lastModified() : QDateTime();
    const qint64 nowSize = info.exists() ? info.size() : -1;
    if (now != stamp || nowSize != size) {
        stamp = now;
        size = nowSize;
        enabled = readJson(info.filePath()).value("enabled").toArray().contains(patchId);
    }
    return enabled;
}
int maxPackCategories() { return bigPacksOn() ? 5000 : 499; }
int maxCategoryId() { return bigPacksOn() ? 9999 : stockCategoryIdLimit; }
QString withCategoryLimit(QString message) {
    return message.replace(QStringLiteral("499"), QString::number(maxPackCategories()));
}
QString bigPacksGameProblem(const QString &runtimeRoot) {
    const auto build = readJson(QDir(runtimeRoot).filePath("../game-build.json"));
    const auto exe = build.value("exe_sha256").toString();
    if (exe.isEmpty())
        return {}; // not a prepared PC game: nothing to compare
    const auto folders = patchesFolder().entryInfoList(QDir::Dirs | QDir::NoDotAndDotDot);
    for (const auto &folder : folders) {
        const auto patch = readJson(QDir(folder.filePath()).filePath("patch.json"));
        if (patch.value("id").toString() != patchId)
            continue;
        for (const auto &game : patch.value("gamePatches").toArray())
            if (game.toObject().value("patched").toString().compare(exe, Qt::CaseInsensitive) == 0)
                return {};
    }
    return QCoreApplication::translate(
        "PackBuilder", "This pack needs category numbers above 999, and this game does not have the Big Packs change. "
                       "Turn Big Packs off and on again in Studio Patches Manager (a game update removes it).");
}
} // namespace studio
