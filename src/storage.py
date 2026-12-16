"""Транзакционная запись учебного снимка и контрольные SQL-запросы."""
import json
import sqlite3
import sys
from pathlib import Path
from algorithms import build_schedule,assign_tasks,calc_session_cost
from interop import cents
ROOT=Path(__file__).resolve().parents[1]

def connect(path=':memory:'):
    db=sqlite3.connect(path)
    db.execute('PRAGMA foreign_keys=ON')
    db.executescript((ROOT/'sql/schema.sql').read_text(encoding='utf-8'))
    return db

def save(db,data):
    """Заменяет весь набор в одной транзакции. Реальных платежей не импортирует."""
    tasks=build_schedule(data['zones'],{s['code']:s for s in data['services']},data['year'],data['month'],set(data['holidays']))
    assigned,_=assign_tasks(tasks,data['groups'])
    groups={(t['date'],t['zone_id'],t['service']):t['group_id'] for t in assigned}
    zones={z['id']:z for z in data['zones']}
    with db:
        for table in ['task','employee','payment','parking_session','vehicle','driver','tariff','zone_service','work_type','zone','inspection_group','metadata']:
            db.execute(f'DELETE FROM {table}')
        for z in data['zones']:
            db.execute('INSERT INTO zone VALUES(?,?,?,?,?)',(z['id'],z['name'],z['type'],z['places'],data['zone_coefficients'][z['type']]))
        for s in data['services']:
            db.execute('INSERT INTO work_type VALUES(?,?,?,?)',(s['code'],s['name'],s['periodicity'],s['minutes_per_100_places']))
        for z in data['zones']:
            for code in z['services']:db.execute('INSERT INTO zone_service VALUES(?,?)',(z['id'],code))
            for t in data['tariffs']:
                for start,end in t['ranges']:
                    db.execute('INSERT INTO tariff VALUES(?,?,?,?,?)',(z['id'],t['code'],start,end,cents(t['rate'])))
        for g in data['groups']:
            db.execute('INSERT INTO inspection_group VALUES(?,?,?)',(g['id'],g['name'],cents(g['capacity_hours'])))
            db.execute('INSERT INTO employee VALUES(?,?,?,?)',('E-'+g['id'],g['id'],'Учебный сотрудник '+g['id'],'Инспектор'))
        for z in data['zones']:
            db.execute('INSERT INTO driver VALUES(?,?)',('D-'+z['id'],'Учебный водитель '+z['id']))
            db.execute('INSERT INTO vehicle VALUES(?,?,?)',('V-'+z['id'],'D-'+z['id'],'DEMO-'+z['id']))
        for s in data['sessions']:
            z=zones[s['zone_id']]
            cost=cents(calc_session_cost(s,z,data['tariffs'],data['zone_coefficients'],data['free_minutes']))
            db.execute('INSERT INTO parking_session VALUES(?,?,?,?,?,?)',(s['id'],'V-'+z['id'],z['id'],s['entry'],s['exit'],cost))
            # Условная полная оплата для демонстрации связи; не реальные поступления.
            db.execute('INSERT INTO payment VALUES(?,?,?,?,?)',('P-'+s['id'],s['id'],cost,'DEMO',s['exit']))
        for i,t in enumerate(tasks,1):
            db.execute('INSERT INTO task VALUES(?,?,?,?,?,?)',(i,t['date'].isoformat(),t['zone_id'],t['service'],groups.get((t['date'],t['zone_id'],t['service'])),cents(t['hours'])))
        config={k:data[k] for k in ('year','month','free_minutes','holidays')}
        db.execute('INSERT INTO metadata VALUES(?,?)',('config',json.dumps(config)))
        if db.execute('PRAGMA foreign_key_check').fetchall():raise ValueError('Нарушение связей')

def summary(db):
    return {'revenue':db.execute('SELECT zone_id,sessions,revenue_cents FROM zone_revenue ORDER BY zone_id').fetchall(),
            'tasks':db.execute('SELECT COUNT(*),COUNT(group_id),COUNT(*)-COUNT(group_id) FROM task').fetchone(),
            'foreign_keys':db.execute('PRAGMA foreign_key_check').fetchall(),
            'integrity':db.execute('PRAGMA integrity_check').fetchone()[0],
            'unpaid':db.execute('SELECT * FROM payment_difference WHERE unpaid_cents<>0').fetchall(),
            'overload':db.execute('SELECT l.* FROM daily_load l JOIN inspection_group g USING(group_id) WHERE l.load100>g.capacity100').fetchall()}

if __name__=='__main__':
    target=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'data/parking.sqlite'
    if target.exists():raise SystemExit('Файл уже существует. Выберите другое имя; запись отменена.')
    data=json.loads((ROOT/'data/sample_data.json').read_text(encoding='utf-8'))
    with connect(target) as db:
        save(db,data)
        print(json.dumps(summary(db),ensure_ascii=False,indent=2))
