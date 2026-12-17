"""Private, idempotent text projection of approved reservations only."""
import os
import re
import sqlite3
import tempfile
import unicodedata
from pathlib import Path


class ExportError(ValueError):
    pass


def clean_name(value):
    if (not isinstance(value, str) or not 1 <= len(value.strip()) <= 100
            or '|' in value or any(unicodedata.category(c).startswith('C') for c in value)):
        raise ExportError('Enter a name without control characters or separators.')
    return value.strip()


def clean_car(value):
    if value is None or value == '':
        return 'NO CAR'
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 -]{0,19}', value.strip()):
        raise ExportError('Enter a car number (letters, digits, spaces or hyphens), or leave blank.')
    return ' '.join(value.upper().split())


def export_approved(db_path, reference=None):
    """Rebuild an exact four-field file from the authoritative SQLite ledger.

    Hold the database write lock across replacement and status updates. A crash
    between replacement and commit is safe: retry reconstructs the same file.
    No user-supplied path or personal data enters the tool arguments.
    """
    db_path = Path(db_path).resolve()
    private = db_path.parent / 'private'
    private.mkdir(mode=0o700, exist_ok=True)
    if private.is_symlink() or not private.is_dir():
        raise ExportError('Unsafe export directory.')
    if os.name == 'posix':
        private.chmod(0o700)
    destination = private / 'confirmed_reservations.txt'
    with sqlite3.connect(db_path, timeout=5) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute('BEGIN IMMEDIATE')
        if reference is not None:
            if not isinstance(reference, str) or not re.fullmatch(r'NS-[0-9a-f]{32}', reference):
                raise ExportError('Invalid reservation reference.')
            row = conn.execute('SELECT status FROM approval_requests WHERE reference=?', (reference,)).fetchone()
            if not row or row['status'] != 'approved':
                raise ExportError('Only approved reservations can be exported.')
        rows = conn.execute("""SELECT name,car_number,day,start,end,decided_at
            FROM approval_requests WHERE status='approved' ORDER BY decided_at,reference""").fetchall()
        lines = [f"{clean_name(r['name'])} | {clean_car(r['car_number'])} | {r['day']} {r['start']}-{r['end']} | {r['decided_at']}\n" for r in rows]
        # Never follow an existing destination symlink; replace it atomically.
        fd, tmp = tempfile.mkstemp(prefix='.reservations-', dir=private)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as f:
                f.writelines(lines)
                f.flush(); os.fsync(f.fileno())
            os.replace(tmp, destination)
            if os.name == 'posix':
                dfd = os.open(private, os.O_RDONLY)
                try: os.fsync(dfd)
                finally: os.close(dfd)
            conn.execute("UPDATE approval_requests SET export_status='stored' WHERE status='approved'")
        finally:
            if os.path.exists(tmp): os.unlink(tmp)
        return {'stored': len(rows)}
