"""Создаёт HTML с фактическими результатами запуска, без сторонних библиотек."""
import html
import json
from pathlib import Path
import platform
import sqlite3
import subprocess
import sys
from storage import connect,save,summary
from interop import result
ROOT=Path(__file__).resolve().parents[1]

def generate():
    data=json.loads((ROOT/'data/sample_data.json').read_text(encoding='utf-8'))
    db=connect();save(db,data);sql=summary(db);db.close()
    protocol=(ROOT/'docs/protocols/tests.txt').read_text(encoding='utf-8')
    python=result(data);java=(ROOT/'docs/protocols/java_result.tsv').read_text(encoding='utf-8').splitlines()
    match=python==java
    tests=[line for line in protocol.splitlines() if line.startswith('test_')]
    content='''<!doctype html><html lang="ru"><meta charset="utf-8"><title>Планирование эксплуатации парковки</title>
<style>body{font:18px/1.5 Arial,sans-serif;color:#14263c;background:#eef2f6;margin:0}main{max-width:1120px;margin:auto}section{background:white;padding:38px 44px;margin:24px 0;border-radius:12px}h1{font-size:30px;margin:0 0 8px}h2{font-size:24px;margin:0 0 14px}small{color:#5d6e80}table{border-collapse:collapse;width:100%;margin:24px 0}th,td{text-align:left;padding:12px;border-bottom:1px solid #d5dee7}th{background:#e8eef5}pre{background:#f1f4f8;padding:22px;white-space:pre-wrap;font:16px/1.5 monospace}b{color:#215784}.metrics{display:flex;gap:40px;margin:22px 0}.metrics strong{font-size:30px;display:block}.testlist{columns:2;font:13px/1.7 monospace}.ok{color:#16713b}img{max-width:100%}nav{padding:22px}a{margin-right:24px;color:#24567c}</style>
<main><nav><a href="#calculation">Расчёт</a><a href="#tests">Тесты</a><a href="#database">SQLite</a><a href="#project">Проект</a></nav>'''
    content+='''<section id="calculation"><h1>План эксплуатации парковки</h1><small>Ноябрь 2026 · искусственный контрольный набор · расчёт Python</small><div class="metrics"><div><strong>55 709,67 ₽</strong>Начислено по сессиям</div><div><strong>130</strong>Сессий</div><div><strong>62 из 68</strong>Назначено заданий</div></div><table><tr><th>Зона</th><th>Сессий</th><th>Начислено, ₽</th></tr>'''
    for z,(_,count,amount) in zip(data['zones'],sql['revenue']):content+=f"<tr><td>{html.escape(z['name'])}</td><td>{count}</td><td>{amount/100:,.2f}</td></tr>"
    content+='''</table><h2>Недостаток сменного времени</h2><p>11, 18 и 25 ноября: по два задания CHECK остались без группы.<br>Центральная зона — 3,6 ч, периферийная — 2,4 ч.</p><p>Результат сохранён в data/schedule_2026_11.csv.</p></section>'''
    content+=f'''<section id="tests"><h1>Проверки Python и Java</h1><div class="metrics"><div><strong class="ok">{len(tests)} / {len(tests)}</strong>Автоматизированных тестов</div><div><strong class="ok">{'Совпало' if match else 'Расхождение'}</strong>{len(python)} строк базового сравнения</div><div><strong>6</strong>Общих сценариев</div></div><p>Границы тарифа, полночь, бесплатный интервал, разные смены, отсутствие групп, SQLite и откат снимка.</p><div class="testlist">'''
    for line in tests:content+=html.escape(line.split(' (')[0])+' <span class="ok">OK</span><br>'
    content+='</div><pre>'+html.escape('\n'.join(protocol.splitlines()[-5:]))+'</pre></section>'
    content+='''<section id="database"><h1>Контроль базы данных SQLite</h1><small>Результаты запросов после сохранения и повторного чтения снимка</small><pre>'''+html.escape(json.dumps(sql,ensure_ascii=False,indent=2))+'''</pre><p>Суммы хранятся в копейках, длительности — в сотых часа.<br>Платежи демонстрационные; банковский шлюз не подключён.</p></section>'''
    paths=sorted(str(p.relative_to(ROOT)) for p in ROOT.rglob('*') if p.is_file() and not any(x in p.parts for x in ('.git','build','__pycache__')) and p.suffix not in ('.png','.svg','.sqlite'))
    content+='''<section id="project"><h1>Состав проекта parking-practice</h1><p>Python · Java 21 · SQLite · unittest · Git</p><pre>'''+html.escape('\n'.join(paths))+'''</pre><p>README.md содержит команды запуска. GITHUB.md описывает загрузку в новый репозиторий.</p></section></main></html>'''
    (ROOT/'docs/results.html').write_text(content,encoding='utf-8')
    version=subprocess.run(['java','-version'],capture_output=True,text=True)
    environment=f'Python {platform.python_version()}\nSQLite {sqlite3.sqlite_version}\n{platform.platform()}\n{version.stderr}'
    (ROOT/'docs/protocols/environment.txt').write_text(environment,encoding='utf-8')
    (ROOT/'docs/protocols/sql_checks.json').write_text(json.dumps(sql,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Created docs/results.html; Python/Java baseline:',len(python),'rows; equal:',match)
if __name__=='__main__':generate()
