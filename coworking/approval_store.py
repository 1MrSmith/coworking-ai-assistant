"""Durable human approval queue and atomic reservation commit."""
import datetime as dt
import re
import secrets
from .database import BookingError
from .reservation_export import clean_name, clean_car, ExportError


class ApprovalStore:
    def __init__(self, database):
        self.db = database
        with self.db.connect() as c:
            c.execute('''CREATE TABLE IF NOT EXISTS approval_requests (
                reference TEXT PRIMARY KEY, room TEXT NOT NULL REFERENCES rooms(id),
                day TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL,
                total REAL NOT NULL, name TEXT NOT NULL, email TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('pending','approved','refused')),
                created_at TEXT NOT NULL, decided_at TEXT)''')
            c.execute('BEGIN IMMEDIATE')
            columns = {r[1] for r in c.execute('PRAGMA table_info(approval_requests)')}
            if 'car_number' not in columns: c.execute("ALTER TABLE approval_requests ADD COLUMN car_number TEXT NOT NULL DEFAULT 'NO CAR'")
            if 'export_status' not in columns: c.execute("ALTER TABLE approval_requests ADD COLUMN export_status TEXT NOT NULL DEFAULT 'not_required'")
            c.execute("UPDATE approval_requests SET export_status='pending' WHERE status='approved' AND export_status='not_required'")

    @staticmethod
    def _now():
        return dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')

    def submit(self, room, day, start, end, name, email, car_number=None):
        try: name, car_number = clean_name(name), clean_car(car_number)
        except ExportError as e: raise BookingError(str(e)) from None
        if (not isinstance(name, str) or not 1 <= len(name.strip()) <= 100
                or not isinstance(email, str) or len(email) > 254
                or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email)):
            raise BookingError('Enter a valid contact name and email.')
        ref = 'NS-' + secrets.token_hex(16)
        with self.db.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            quote = self.db._validate(c, room, day, start, end)
            c.execute('INSERT INTO approval_requests(reference,room,day,start,end,total,name,email,status,created_at,car_number) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                      (ref, room, day, start, end, quote['total'], name.strip(), email,
                       'pending', self._now(), car_number))
        return self.status(ref)

    def _public(self, row):
        if row is None:
            raise BookingError('Request not found.')
        return {k: row[k] for k in ('reference','room','day','start','end','total',
                                    'status','created_at','decided_at','export_status')}

    def status(self, reference):
        with self.db.connect() as c:
            row = c.execute('''SELECT a.*, r.name AS room_label FROM approval_requests a
                JOIN rooms r ON r.id=a.room WHERE reference=?''', (reference,)).fetchone()
        result = self._public(row)
        result['room'] = row['room_label']
        return result

    def pending(self):
        with self.db.connect() as c:
            rows = c.execute('''SELECT a.*,r.name AS room_label FROM approval_requests a
                JOIN rooms r ON r.id=a.room WHERE status='pending' ORDER BY created_at,reference''').fetchall()
        return [{**self._public(r), 'room': r['room_label']} for r in rows]

    def decide(self, reference, decision):
        if decision not in ('approve', 'refuse'):
            raise BookingError('Decision must be approve or refuse.')
        target = 'approved' if decision == 'approve' else 'refused'
        with self.db.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            row = c.execute('SELECT * FROM approval_requests WHERE reference=?', (reference,)).fetchone()
            if row is None:
                raise BookingError('Request not found.')
            if row['status'] != 'pending':
                if row['status'] != target:
                    raise BookingError('This request already has a final decision.')
            else:
                if target == 'approved':
                    # No slot is held while pending. Recheck availability and agreed price
                    # under the same write lock as the final booking and status change.
                    q = self.db._validate(c, row['room'], row['day'], row['start'], row['end'])
                    if q['total'] != row['total']:
                        raise BookingError('Price changed. Refuse this request and ask the guest to resubmit.')
                    c.execute('INSERT INTO reservations VALUES(?,?,?,?,?,?,?)',
                              (reference, row['room'], row['day'], row['start'], row['end'], row['name'], row['email']))
                c.execute('UPDATE approval_requests SET status=?,decided_at=?,export_status=? WHERE reference=?',
                          (target, self._now(), 'pending' if target=='approved' else 'not_required', reference))
        return self.status(reference)
