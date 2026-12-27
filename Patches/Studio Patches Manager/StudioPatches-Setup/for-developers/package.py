"""Makes the packages in dist/ (new folder each time) from build/.
Patched Studios of other releases that are already in dist/ are kept, so one package fits several releases.

    python package.py <original BuzzQuestionStudio.exe of the release>
"""
import hashlib
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKIP = shutil.ignore_patterns("__pycache__", "*.pyc")


def main(original):
    j = lambda *p: os.path.join(HERE, *p)
    data = open(original, "rb").read()
    if b"openStudioPatches" in data:
        sys.exit("That Studio is already patched; give the release's original.")
    built = j("build", "studio", "BuzzQuestionStudio.exe")
    if b"openStudioPatches" not in open(built, "rb").read():
        sys.exit("build/studio has no patched Studio.")
    out = j("dist")
    digest = hashlib.sha256(data).hexdigest()
    old = os.path.join(out, "Studio Patches Manager", "StudioPatches-Setup", "studio")
    others = {}
    for name in os.listdir(old) if os.path.isdir(old) else ():
        if name != digest:
            others[name] = open(os.path.join(old, name, "BuzzQuestionStudio.exe"), "rb").read()
    if os.path.exists(out):
        shutil.rmtree(out)
    manager = os.path.join(out, "Studio Patches Manager")
    setup = os.path.join(manager, "StudioPatches-Setup")
    studio = os.path.join(setup, "studio", digest)
    os.makedirs(studio)
    for name in ("Install-StudioPatches.bat", "Uninstall-StudioPatches.bat"):
        shutil.copyfile(j("installer", name), os.path.join(manager, name))
    # Not next to the .bat files: BuzzPrepare has a README.txt of its own.
    shutil.copyfile(j("installer", "README.txt"), os.path.join(setup, "README.txt"))
    shutil.copyfile(j("build", "manager", "StudioPatchesManager.exe"), os.path.join(setup, "StudioPatchesManager.exe"))
    shutil.copyfile(built, os.path.join(studio, "BuzzQuestionStudio.exe"))
    for name, exe in others.items():
        folder = os.path.join(setup, "studio", name)
        os.makedirs(folder)
        with open(os.path.join(folder, "BuzzQuestionStudio.exe"), "wb") as f:
            f.write(exe)
    dev = os.path.join(setup, "for-developers")
    for name in ("src", "docs", "studio-patch", "installer"):
        shutil.copytree(j(name), os.path.join(dev, name), ignore=SKIP)
    for name in ("build.ps1", "package.py"):
        shutil.copyfile(j(name), os.path.join(dev, name))
    for name in sorted(os.listdir(j("patches"))):
        shutil.copytree(j("patches", name), os.path.join(out, name), ignore=SKIP)
    for folder, _, files in os.walk(out):
        for f in files:
            p = os.path.join(folder, f)
            print(os.path.getsize(p), os.path.relpath(p, out))


if __name__ == "__main__":
    main(sys.argv[1])
