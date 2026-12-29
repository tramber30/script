#!/usr/bin/env python3
"""Met à jour l'AppImage Epic Games Launcher.

- Détection : numéro de build lu dans la redirection, sans téléchargement.
- Confirmation : comparaison octet par octet après téléchargement.
- Sauvegarde : les KEEP_OLD versions précédentes, nommées par build.
"""

import filecmp
import os
import re
import shutil
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

URL = ("https://launcher-public-service-prod06.ol.epicgames.com/"
       "launcher/api/installer/download/EpicGamesLauncher-x86_64.AppImage")
USER_AGENT = "epic-launcher-updater/1.1"
DEST_DIR = Path.home() / "Applications"
DEST = DEST_DIR / "EpicGamesLauncher-x86_64.AppImage"
DATA_DIR = Path.home() / ".local" / "share" / "epic-launcher"
VERSIONS_DIR = DATA_DIR / "versions"
STATE_FILE = Path.home() / ".local" / "state" / "epic-launcher" / "build.txt"
TMP_DIR = Path.home() / ".cache" / "epic-launcher-updater"
KEEP_OLD = 2
MIN_SIZE = 1024 * 1024
TIMEOUT = 60


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # on veut le Location, pas la cible


def remote_build() -> str | None:
    """Renvoie le build distant (ex. '0.139.0+g4a988bb') sans télécharger le binaire."""
    opener = urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(URL, method="HEAD", headers={"User-Agent": USER_AGENT})
    try:
        opener.open(req, timeout=TIMEOUT)
        location = None
    except urllib.error.HTTPError as e:  # la redirection 302 remonte ici
        location = e.headers.get("Location")
    if not location:
        return None
    m = re.search(r"/EGLv2/([^/]+)/", urllib.parse.unquote(location))
    return m.group(1) if m else None


def read_state() -> str | None:
    if STATE_FILE.exists():
        return STATE_FILE.read_text().strip() or None
    return None


def write_state(build: str) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(build + "\n")


def looks_like_appimage(path: Path) -> bool:
    # Magic ELF, puis marqueur "AI\x02" (AppImage type 2) à l'offset 8
    with path.open("rb") as f:
        head = f.read(11)
    return head[:4] == b"\x7fELF" and head[8:11] == b"AI\x02"


def link_or_copy(src: Path, dst: Path) -> None:
    if dst.exists():
        dst.unlink()
    try:
        os.link(src, dst)  # hardlink : pas d'espace disque supplémentaire
    except OSError:
        shutil.copy2(src, dst)


def backup_current(build: str | None) -> None:
    """Sauvegarde la version installée, puis élague les plus anciennes."""
    VERSIONS_DIR.mkdir(parents=True, exist_ok=True)
    name = build or datetime.now().strftime("unknown-%Y%m%d-%H%M%S")
    link_or_copy(DEST, VERSIONS_DIR / f"{name}.AppImage")

    backups = sorted(VERSIONS_DIR.glob("*.AppImage"),
                     key=lambda p: p.stat().st_mtime, reverse=True)
    for old in backups[KEEP_OLD:]:
        old.unlink()


def main() -> int:
    DEST_DIR.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)

    try:
        remote = remote_build()
        stored = read_state()

        if remote and remote == stored and DEST.exists():
            print(f"Build {remote} déjà installé.")
            return 0

        fd, tmp_name = tempfile.mkstemp(dir=TMP_DIR, suffix=".part")
        os.close(fd)
        tmp = Path(tmp_name)
        try:
            req = urllib.request.Request(URL, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp, tmp.open("wb") as out:
                expected = resp.headers.get("Content-Length")
                shutil.copyfileobj(resp, out, 1024 * 1024)

            size = tmp.stat().st_size
            if expected and int(expected) != size:
                print(f"Taille incohérente ({size} au lieu de {expected}) : abandon.",
                      file=sys.stderr)
                return 1
            if size < MIN_SIZE or not looks_like_appimage(tmp):
                print("Fichier invalide (pas une AppImage ou trop petit) : abandon.",
                      file=sys.stderr)
                return 1

            if DEST.exists() and filecmp.cmp(DEST, tmp, shallow=False):
                print("Contenu identique à la version installée.")
                if remote:
                    write_state(remote)
                return 0

            if DEST.exists():
                backup_current(stored)

            # Staging dans le même dossier, puis rename atomique :
            # pas de fichier à moitié écrit, et pas de "Text file busy"
            # si le launcher tourne pendant la mise à jour.
            staged = DEST.with_name(DEST.name + ".new")
            shutil.move(str(tmp), staged)
            staged.chmod(0o755)
            os.replace(staged, DEST)

            if remote:
                write_state(remote)
            print(f"Mis à jour vers {remote or 'build inconnu'} : {DEST}")
            return 0
        finally:
            if tmp.exists():
                tmp.unlink()

    except (urllib.error.URLError, OSError) as e:
        print(f"Erreur réseau ou fichier : {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())


