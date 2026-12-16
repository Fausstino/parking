"""Алгоритмы планирования эксплуатации платной парковки.

Процедурная реализация: данные хранятся в словарях и списках,
обработка выполняется отдельными функциями.
"""
import calendar
import heapq
import math
from decimal import Decimal, ROUND_HALF_UP
from datetime import date, datetime, timedelta

WEDNESDAY = 2
SATURDAY = 5


def overlap_minutes(entry, exit_, ranges):
    """Минуты пересечения интервала [entry, exit_) с часовыми диапазонами."""
    total = 0.0
    day = entry.date()
    while day <= exit_.date():
        midnight = datetime.combine(day, datetime.min.time())
        for start_h, end_h in ranges:
            begin = midnight + timedelta(hours=start_h)
            end = midnight + timedelta(hours=end_h)
            left = max(entry, begin)
            right = min(exit_, end)
            if right > left:
                total += (right - left).total_seconds() / 60
        day += timedelta(days=1)
    return total


def calc_session_cost(session, zone, tariffs, coefficients, free_minutes):
    """Стоимость одной парковочной сессии по тарифам периодов."""
    if type(free_minutes) is not int or free_minutes < 0:
        raise ValueError("Бесплатный интервал должен быть целым и неотрицательным")
    entry = datetime.fromisoformat(session["entry"])
    exit_ = datetime.fromisoformat(session["exit"])
    if entry.tzinfo is not None or exit_.tzinfo is not None:
        raise ValueError("Учебная модель использует местное время без часового пояса")
    if exit_ < entry:
        raise ValueError("Окончание сессии раньше начала")
    entry += timedelta(minutes=free_minutes)
    if exit_ <= entry:
        return 0.0
    k = Decimal(str(coefficients[zone["type"]]))
    if not k.is_finite() or k <= 0:
        raise ValueError("Неверный коэффициент")
    cost = Decimal(0)
    for period in tariffs:
        minutes = overlap_minutes(entry, exit_, period["ranges"])
        rate = Decimal(str(period["rate"]))
        if not rate.is_finite() or rate < 0:
            raise ValueError("Неверная ставка")
        cost += Decimal(str(minutes)) / 60 * rate * k
    return float(cost.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def calc_zone_revenue(zone, sessions, tariffs, coefficients, free_minutes):
    """Алгоритм 1. Выручка парковочной зоны за месяц и число сессий."""
    revenue = 0.0
    count = 0
    for session in sessions:
        if session["zone_id"] != zone["id"]:
            continue
        count += 1
        revenue += calc_session_cost(session, zone, tariffs, coefficients,
                                     free_minutes)
    return round(revenue, 2), count


def service_dates(periodicity, year, month, holidays):
    """Даты выполнения работ в месяце по их периодичности."""
    if periodicity not in {"daily", "weekly", "monthly"}:
        raise ValueError("Неизвестная периодичность")
    days_in_month = calendar.monthrange(year, month)[1]
    result = []
    for day in range(1, days_in_month + 1):
        d = date(year, month, day)
        if d.isoformat() in holidays:
            continue
        if periodicity == "daily" and d.weekday() < SATURDAY:
            result.append(d)
        elif periodicity == "weekly" and d.weekday() == WEDNESDAY:
            result.append(d)
        elif periodicity == "monthly" and d.weekday() == SATURDAY:
            result.append(d)
            break  # профилактика - в первую субботу месяца
    return result


def build_schedule(zones, services, year, month, holidays):
    """Алгоритм 2. Формирование списка заданий на проверку и обслуживание.

    Задания сортируются по дате, а внутри дня - по убыванию
    длительности (так их удобнее распределять между группами).
    """
    tasks = []
    for zone in zones:
        places = zone["places"]
        if type(places) is not int or places <= 0:
            raise ValueError("Число мест должно быть положительным целым")
        for code in zone["services"]:
            service = services[code]
            norm = service["minutes_per_100_places"]
            if not math.isfinite(norm) or norm <= 0:
                raise ValueError("Неверная норма времени")
            hours = places * norm / 100 / 60
            for d in service_dates(service["periodicity"], year, month,
                                   holidays):
                tasks.append({"date": d, "zone_id": zone["id"],
                              "service": code, "hours": round(hours, 2)})
    tasks.sort(key=lambda t: (t["date"], -t["hours"]))
    return tasks


def assign_tasks(tasks, groups):
    """LPT по дате: наименее загруженная из групп, куда задание помещается.

    Все входы проверяются до обработки. Время сравнивается в сотых часа.
    При разных сменах проверяются все группы; пустой состав допустим.
    Входные коллекции не изменяются.
    """
    capacity = {}
    for group in groups:
        gid = group["id"]
        value = group["capacity_hours"]
        if gid in capacity or not isinstance(gid, str) or not gid:
            raise ValueError("Повторный или пустой идентификатор группы")
        if not math.isfinite(value) or value <= 0:
            raise ValueError("Неверная длительность смены")
        capacity[gid] = int(Decimal(str(value)).scaleb(2).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    for task in tasks:
        if not isinstance(task["date"], date):
            raise ValueError("Дата задания не задана")
        if not math.isfinite(task["hours"]) or task["hours"] <= 0:
            raise ValueError("Неверная длительность задания")
    assigned, unassigned = [], []
    loads, current_day = {}, None
    for task in sorted(tasks, key=lambda t: (t["date"], -t["hours"])):
        if task["date"] != current_day:
            current_day = task["date"]
            loads = dict.fromkeys(capacity, 0)
        duration = int(Decimal(str(task["hours"])).scaleb(2).quantize(Decimal(1), rounding=ROUND_HALF_UP))
        eligible = [gid for gid in capacity if loads[gid] + duration <= capacity[gid]]
        if eligible:
            gid = min(eligible, key=lambda g: (loads[g], g))
            assigned.append(dict(task, group_id=gid))
            loads[gid] += duration
        else:
            unassigned.append(dict(task))
    return assigned, unassigned


def count_tasks(tasks, zone_id):
    """Число заданий по каждому виду работ для зоны."""
    result = {}
    for task in tasks:
        if task["zone_id"] == zone_id:
            result[task["service"]] = result.get(task["service"], 0) + 1
    return result
