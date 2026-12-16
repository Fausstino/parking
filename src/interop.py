"""Общий UTF-8 TSV: экспорт исходных данных и независимый вывод Python."""
import json
from pathlib import Path
from decimal import Decimal, ROUND_HALF_UP
from algorithms import build_schedule, assign_tasks, calc_session_cost, calc_zone_revenue
ROOT = Path(__file__).resolve().parents[1]

def cents(value):
    return int(Decimal(str(value)).scaleb(2).quantize(Decimal(1), rounding=ROUND_HALF_UP))

def export(data, path):
    lines = [f"CONFIG\t{data['year']}\t{data['month']}\t{data['free_minutes']}"]
    for z in data['zones']:
        lines.append(f"ZONE\t{z['id']}\t{z['places']}\t{data['zone_coefficients'][z['type']]}\t{','.join(z['services'])}")
    for g in data['groups']:lines.append(f"GROUP\t{g['id']}\t{g['capacity_hours']}")
    for s in data['services']:lines.append(f"SERVICE\t{s['code']}\t{s['periodicity']}\t{s['minutes_per_100_places']}")
    for t in data['tariffs']:
        for start,end in t['ranges']:lines.append(f"TARIFF\t{start}\t{end}\t{t['rate']}")
    for h in data['holidays']:lines.append(f"HOLIDAY\t{h}")
    for s in data['sessions']:lines.append(f"SESSION\t{s['id']}\t{s['zone_id']}\t{s['entry']}\t{s['exit']}")
    Path(path).write_text('\n'.join(lines)+'\n',encoding='utf-8')

def result(data):
    lines=[]
    for z in data['zones']:
        for s in data['sessions']:
            if s['zone_id']==z['id']:
                value=calc_session_cost(s,z,data['tariffs'],data['zone_coefficients'],data['free_minutes'])
                lines.append(f"SESSION\t{s['id']}\t{cents(value)}")
        total,count=calc_zone_revenue(z,data['sessions'],data['tariffs'],data['zone_coefficients'],data['free_minutes'])
        lines.append(f"REVENUE\t{z['id']}\t{cents(total)}\t{count}")
    tasks=build_schedule(data['zones'],{s['code']:s for s in data['services']},data['year'],data['month'],set(data['holidays']))
    assigned,_=assign_tasks(tasks,data['groups'])
    allocations={(t['date'],t['zone_id'],t['service']):t['group_id'] for t in assigned}
    for t in tasks:
        group=allocations.get((t['date'],t['zone_id'],t['service']),'-')
        lines.append(f"TASK\t{t['date']}\t{t['zone_id']}\t{t['service']}\t{cents(t['hours'])}\t{group}")
    return lines

if __name__=='__main__':
    data=json.loads((ROOT/'data/sample_data.json').read_text(encoding='utf-8'))
    export(data,ROOT/'data/input.tsv')
    (ROOT/'docs/protocols/python_result.tsv').write_text('\n'.join(result(data))+'\n',encoding='utf-8')
    print('Exported data/input.tsv and docs/protocols/python_result.tsv')
