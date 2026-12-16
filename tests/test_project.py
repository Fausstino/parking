import copy
import json
from datetime import date
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from algorithms import calc_session_cost,calc_zone_revenue,service_dates,build_schedule,assign_tasks
from storage import connect,save,summary
from interop import export,result

def data():return json.loads((ROOT/'data/sample_data.json').read_text(encoding='utf-8'))
def task(hours,day=1,zone='Z1'):return {'date':date(2026,11,day),'zone_id':zone,'service':'CHECK','hours':hours}

class AlgorithmsTests(unittest.TestCase):
    def setUp(self):self.d=data();self.z=self.d['zones'][0]
    def fee(self,start,end,free=15):
        return calc_session_cost({'entry':start,'exit':end},self.z,self.d['tariffs'],self.d['zone_coefficients'],free)
    def test_free_interval(self):self.assertEqual(self.fee('2026-11-01T10:00:00','2026-11-01T10:15:00'),0)
    def test_zero_session(self):self.assertEqual(self.fee('2026-11-01T10:00:00','2026-11-01T10:00:00'),0)
    def test_day(self):self.assertEqual(self.fee('2026-11-01T10:00:00','2026-11-01T11:15:00'),200)
    def test_night(self):self.assertEqual(self.fee('2026-11-01T22:00:00','2026-11-01T23:15:00'),100)
    def test_tariff_boundary(self):self.assertEqual(self.fee('2026-11-01T20:30:00','2026-11-01T21:30:00'),100)
    def test_midnight(self):self.assertEqual(self.fee('2026-11-01T23:30:00','2026-11-02T00:45:00'),100)
    def test_multiple_days(self):self.assertEqual(self.fee('2026-11-01T08:00:00','2026-11-03T08:00:00',0),7400)
    def test_invalid_time(self):
        with self.assertRaises(ValueError):self.fee('2026-11-01T11:00:00','2026-11-01T10:00:00')
    def test_timezone_contract(self):
        with self.assertRaises(ValueError):self.fee('2026-11-01T10:00:00+03:00','2026-11-01T11:00:00+03:00')
    def test_empty_revenue(self):self.assertEqual(calc_zone_revenue(self.z,[],self.d['tariffs'],self.d['zone_coefficients'],15),(0,0))
    def test_revenue_reference(self):
        totals=[calc_zone_revenue(z,self.d['sessions'],self.d['tariffs'],self.d['zone_coefficients'],15) for z in self.d['zones']]
        self.assertEqual(totals,[(27441.67,42),(21648,58),(6620,30)])
    def test_weekdays_holiday(self):
        days=service_dates('daily',2026,11,{'2026-11-04'});self.assertEqual(len(days),20);self.assertNotIn(date(2026,11,4),days)
    def test_weekly(self):self.assertEqual(service_dates('weekly',2026,11,{'2026-11-04'}),[date(2026,11,d) for d in (11,18,25)])
    def test_monthly(self):self.assertEqual(service_dates('monthly',2026,11,set()),[date(2026,11,7)])
    def test_leap_year(self):self.assertEqual(len(service_dates('daily',2028,2,set())),21)
    def test_invalid_periodicity(self):
        with self.assertRaises(ValueError):service_dates('never',2026,11,set())
    def test_empty_groups(self):
        a,u=assign_tasks([task(2)],[]);self.assertEqual((len(a),len(u)),(0,1))
    def test_unequal_shifts_regression(self):
        a,u=assign_tasks([task(5)],[{'id':'A','capacity_hours':4},{'id':'B','capacity_hours':8}]);self.assertEqual(a[0]['group_id'],'B');self.assertFalse(u)
    def test_daily_reset(self):
        a,u=assign_tasks([task(8,1),task(8,2)],[{'id':'A','capacity_hours':8}]);self.assertEqual(len(a),2);self.assertFalse(u)
    def test_oversized_task(self):self.assertEqual(len(assign_tasks([task(9)],[{'id':'A','capacity_hours':8}])[1]),1)
    def test_input_unchanged(self):
        ts=[task(1),task(3)];before=copy.deepcopy(ts);assign_tasks(ts,self.d['groups']);self.assertEqual(ts,before)
    def test_duplicate_group(self):
        with self.assertRaises(ValueError):assign_tasks([],self.d['groups']*2)
    def test_negative_duration(self):
        with self.assertRaises(ValueError):assign_tasks([task(-1)],self.d['groups'])
    def test_reference_schedule(self):
        tasks=build_schedule(self.d['zones'],{s['code']:s for s in self.d['services']},2026,11,set(self.d['holidays']))
        a,u=assign_tasks(tasks,self.d['groups']);self.assertEqual((len(tasks),len(a),len(u)),(68,62,6))
        self.assertEqual({t['date'].day for t in u},{11,18,25})

class StorageTests(unittest.TestCase):
    def setUp(self):self.d=data();self.db=connect();save(self.db,self.d)
    def tearDown(self):self.db.close()
    def test_roundtrip_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'parking.sqlite'
            db=connect(path);save(db,self.d);expected=summary(db);db.close();db=connect(path)
            self.assertEqual(summary(db),expected);db.close()
    def test_integrity(self):self.assertEqual(summary(self.db)['integrity'],'ok');self.assertEqual(summary(self.db)['foreign_keys'],[])
    def test_totals(self):self.assertEqual(summary(self.db)['tasks'],(68,62,6));self.assertEqual(sum(r[2] for r in summary(self.db)['revenue']),5570967)
    def test_missing_zone(self):
        with self.assertRaises(sqlite3.IntegrityError):self.db.execute("INSERT INTO task VALUES(999,'2026-11-01','missing','CHECK',NULL,100)")
    def test_missing_group(self):
        with self.assertRaises(sqlite3.IntegrityError):self.db.execute("INSERT INTO task VALUES(999,'2026-11-01','Z1','CHECK','missing',100)")
    def test_capacity_insert(self):
        with self.assertRaises(sqlite3.IntegrityError):self.db.execute("INSERT INTO task VALUES(999,'2026-11-01','Z1','CHECK','G1',900)")
    def test_capacity_update(self):
        with self.assertRaises(sqlite3.IntegrityError):self.db.execute('UPDATE task SET duration100=9999 WHERE group_id IS NOT NULL')
    def test_capacity_decrease(self):
        with self.assertRaises(sqlite3.IntegrityError):self.db.execute('UPDATE inspection_group SET capacity100=1')
    def test_negative_payment(self):
        with self.assertRaises(sqlite3.IntegrityError):self.db.execute("UPDATE payment SET amount_cents=-1")
    def test_type_constraint(self):
        with self.assertRaises(sqlite3.IntegrityError):self.db.execute("UPDATE zone SET places='abc'")
    def test_rollback_snapshot(self):
        before=summary(self.db);bad=copy.deepcopy(self.d);bad['zones'][1]['id']=bad['zones'][0]['id']
        with self.assertRaises(sqlite3.IntegrityError):save(self.db,bad)
        self.assertEqual(summary(self.db),before)
    def test_payment_reconciliation(self):self.assertEqual(summary(self.db)['unpaid'],[]);self.assertEqual(summary(self.db)['overload'],[])

class JavaComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.build=Path(cls.tmp.name)/'build';cls.build.mkdir()
        subprocess.run(['java','com.sun.tools.javac.Main','-Xlint:all','-d',str(cls.build),str(ROOT/'java/src/parking/ParkingApp.java')],check=True,capture_output=True,text=True)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def compare(self,d):
        path=Path(self.tmp.name)/'input.tsv';export(d,path)
        process=subprocess.run(['java','-cp',str(self.build),'parking.ParkingApp',str(path)],check=True,capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(process.stdout.splitlines(),result(d))
    def test_reference(self):self.compare(data())
    def test_unequal_shifts(self):
        d=data();d['groups'][0]['capacity_hours']=4;self.compare(d)
    def test_no_groups(self):
        d=data();d['groups']=[];self.compare(d)
    def test_no_holidays(self):
        d=data();d['holidays']=[];self.compare(d)
    def test_free_interval_removed(self):
        d=data();d['free_minutes']=0;self.compare(d)
    def test_cross_midnight(self):
        d=data();d['sessions']=[{'id':'BOUNDARY','zone_id':'Z1','entry':'2026-11-01T20:30:00','exit':'2026-11-03T09:00:00'}];self.compare(d)

if __name__=='__main__':unittest.main()
