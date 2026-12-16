"""Алгоритмы планирования эксплуатации платной парковки.

Процедурная реализация: данные хранятся в словарях и списках,
обработка выполняется отдельными функциями.
"""
import calendar
import heapq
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
    entry = datetime.fromisoformat(session["entry"])
    entry += timedelta(minutes=free_minutes)
    exit_ = datetime.fromisoformat(session["exit"])
    if exit_ <= entry:
        return 0.0
    k = coefficients[zone["type"]]
    cost = 0.0
    for period in tariffs:
        minutes = overlap_minutes(entry, exit_, period["ranges"])
        cost += minutes / 60 * period["rate"] * k
    return round(cost, 2)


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
        for code in zone["services"]:
            service = services[code]
            hours = places * service["minutes_per_100_places"] / 100 / 60
            for d in service_dates(service["periodicity"], year, month,
                                   holidays):
                tasks.append({"date": d, "zone_id": zone["id"],
                              "service": code, "hours": round(hours, 2)})
    tasks.sort(key=lambda t: (t["date"], -t["hours"]))
    return tasks


def assign_tasks(tasks, groups):
    """Алгоритм 3. Распределение заданий между инспекторскими группами.

    Для каждого дня задание получает группа с наименьшей текущей
    загрузкой (минимальная куча). Если даже у неё не хватает
    времени смены, задание попадает в список нераспределённых.
    """
    capacity = {g["id"]: g["capacity_hours"] for g in groups}
    assigned = []
    unassigned = []
    heap = []
    current_day = None
    for task in tasks:
        if task["date"] != current_day:
            current_day = task["date"]
            heap = [(0.0, g["id"]) for g in groups]
            heapq.heapify(heap)
        load, group_id = heapq.heappop(heap)
        if load + task["hours"] <= capacity[group_id]:
            assigned.append(dict(task, group_id=group_id))
            load += task["hours"]
        else:
            unassigned.append(task)
        heapq.heappush(heap, (load, group_id))
    return assigned, unassigned


def count_tasks(tasks, zone_id):
    """Число заданий по каждому виду работ для зоны."""
    result = {}
    for task in tasks:
        if task["zone_id"] == zone_id:
            result[task["service"]] = result.get(task["service"], 0) + 1
    return result
