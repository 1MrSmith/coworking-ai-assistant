"""Transactional dynamic data and private reservations in a separate SQLite database."""
import datetime as dt
import re
import secrets
import sqlite3
from pathlib import Path

ROOMS = [('focus','Focus Desk',1,12),('horizon','Horizon Meeting Room',8,25),('summit','Summit Meeting Room',12,40)]

class BookingError(ValueError): pass

class Database:
    def __init__(self,path):
        self.path=Path(path); self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS rooms(id TEXT PRIMARY KEY, name TEXT, capacity INTEGER, rate INTEGER);
            CREATE TABLE IF NOT EXISTS hours(day INTEGER PRIMARY KEY, opens TEXT, closes TEXT);
            CREATE TABLE IF NOT EXISTS reservations(ref TEXT PRIMARY KEY, room TEXT NOT NULL REFERENCES rooms(id), day TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL, name TEXT NOT NULL, email TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS slot_idx ON reservations(room,day,start,end);''')
            db.executemany('INSERT OR IGNORE INTO rooms VALUES(?,?,?,?)',ROOMS)
            db.executemany('INSERT OR IGNORE INTO hours VALUES(?,?,?)',[(i,'08:00','20:00') for i in range(5)]+[(5,'09:00','17:00'),(6,None,None)])

    def connect(self):
        db=sqlite3.connect(self.path,timeout=10); db.row_factory=sqlite3.Row; db.execute('PRAGMA foreign_keys=ON'); return db

    def rooms(self):
        with self.connect() as db: return [dict(r) for r in db.execute('SELECT * FROM rooms ORDER BY rate')]

    def hours(self):
        with self.connect() as db: return [dict(r) for r in db.execute('SELECT * FROM hours ORDER BY day')]

    def _validate(self,db,room,day,start,end):
        try:
            if not all(isinstance(s,str) for s in (room,day,start,end)): raise ValueError()
            date=dt.date.fromisoformat(day)
            if date.isoformat()!=day or date<dt.date.today(): raise ValueError()
            if not all(re.fullmatch(r'\d{2}:\d{2}',t) for t in (start,end)): raise ValueError()
            st=dt.time.fromisoformat(start); en=dt.time.fromisoformat(end)
            if st>=en: raise ValueError()
        except (ValueError,TypeError): raise BookingError('Choose a valid future or current date and a start time before the end time.') from None
        r=db.execute('SELECT * FROM rooms WHERE id=?',(room,)).fetchone()
        if not r: raise BookingError('Unknown workspace.')
        h=db.execute('SELECT * FROM hours WHERE day=?',(date.weekday(),)).fetchone()
        if not h['opens'] or start<h['opens'] or end>h['closes']: raise BookingError('The selected time is outside opening hours.')
        if date==dt.date.today() and st<=dt.datetime.now().time(): raise BookingError('The start time has already passed.')
        if db.execute('SELECT 1 FROM reservations WHERE room=? AND day=? AND start<? AND end>?',(room,day,end,start)).fetchone(): raise BookingError('That time slot is already reserved.')
        minutes=(en.hour*60+en.minute)-(st.hour*60+st.minute)
        return {'room':r['name'],'day':day,'start':start,'end':end,'total':round(r['rate']*minutes/60,2)}

    def quote(self,room,day,start,end):
        with self.connect() as db: return self._validate(db,room,day,start,end)

    def reserve(self,room,day,start,end,name,email):
        if not isinstance(name,str) or not 1<=len(name.strip())<=100 or not isinstance(email,str) or len(email)>254 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email):
            raise BookingError('Enter a valid contact name and email.')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            result=self._validate(db,room,day,start,end)
            ref='NS-'+secrets.token_hex(4).upper()
            db.execute('INSERT INTO reservations VALUES(?,?,?,?,?,?,?)',(ref,room,day,start,end,name.strip(),email.strip()))
        return {**result,'reference':ref}
