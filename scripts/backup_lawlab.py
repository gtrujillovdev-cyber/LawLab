"""Backup/restore local LawLab (fase 5): SQLite + uploads + knowledge.

Uso (desde backend-api/):
  python ../scripts/backup_lawlab.py backup  [destino.zip]
  python ../scripts/backup_lawlab.py restore <backup.zip> <directorio_destino>
El backup va FUERA del repo (contiene datos del despacho). Restore nunca
sobrescribe en sitio: extrae a un directorio nuevo para verificar antes.
"""
import sqlite3
import sys
import zipfile
from datetime import datetime
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend-api"
DATA = BACKEND / "data"
FILES = ("firm.sqlite3", "knowledge.sqlite3", "lawlab.sqlite3")


def _snapshot_sqlite(src: Path, dest: Path) -> None:
    conn = sqlite3.connect(src)
    out = sqlite3.connect(dest)
    conn.backup(out)
    out.close(); conn.close()


def backup(dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.parent / f".{dest.stem}-tmp"
    tmp.mkdir(exist_ok=True)
    try:
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zf:
            for name in FILES:
                src = DATA / name
                if src.exists():
                    snap = tmp / name
                    _snapshot_sqlite(src, snap)
                    zf.write(snap, f"data/{name}")
            uploads = DATA / "uploads"
            if uploads.exists():
                for path in uploads.rglob("*"):
                    if path.is_file():
                        zf.write(path, f"data/uploads/{path.relative_to(uploads)}")
    finally:
        for path in tmp.glob("*"):
            path.unlink()
        tmp.rmdir()
    return dest


def restore(archive: Path, target: Path) -> Path:
    target.mkdir(parents=True, exist_ok=False)
    with zipfile.ZipFile(archive) as zf:
        for member in zf.namelist():
            if member.startswith("/") or ".." in Path(member).parts:
                raise ValueError(f"Ruta insegura en backup: {member}")
        zf.extractall(target)
    for name in FILES:
        db = target / "data" / name
        if db.exists():
            conn = sqlite3.connect(db)
            ok = conn.execute("PRAGMA integrity_check").fetchone()[0]
            conn.close()
            if ok != "ok":
                raise ValueError(f"Integridad fallida en {name}: {ok}")
    return target


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "backup"
    if cmd == "backup":
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        dest = Path(sys.argv[2]) if len(sys.argv) > 2 else \
            Path.home() / "LawLab-backups" / f"lawlab-{stamp}.zip"
        print("Backup:", backup(dest))
    elif cmd == "restore" and len(sys.argv) == 4:
        print("Restaurado en:", restore(Path(sys.argv[2]), Path(sys.argv[3])))
    else:
        raise SystemExit(__doc__)
