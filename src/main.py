"""Планирование эксплуатации платной парковки на месяц (процедурная версия)."""
import csv
import json
import os

from algorithms import (assign_tasks, build_schedule, calc_zone_revenue,
                        count_tasks)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_FILE = os.path.join(BASE_DIR, "data", "sample_data.json")
YEAR, MONTH = 2026, 11


def load_data(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_schedule(path, assigned):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(["Дата", "Зона", "Работа", "Часы", "Группа"])
        for t in assigned:
            writer.writerow([t["date"].isoformat(), t["zone_id"],
                             t["service"], t["hours"], t["group_id"]])


def main():
    data = load_data(DATA_FILE)
    services = {s["code"]: s for s in data["services"]}
    holidays = set(data["holidays"])

    tasks = build_schedule(data["zones"], services, YEAR, MONTH, holidays)
    assigned, unassigned = assign_tasks(tasks, data["groups"])

    print(f"План эксплуатации парковки на {MONTH:02d}.{YEAR}")
    print("-" * 66)
    total = 0.0
    for zone in data["zones"]:
        revenue, sessions = calc_zone_revenue(
            zone, data["sessions"], data["tariffs"],
            data["zone_coefficients"], data["free_minutes"])
        total += revenue
        done = sum(count_tasks(tasks, zone["id"]).values())
        print(f"{zone['name']:<22} {zone['places']:>4} мест  "
              f"сессий: {sessions:>3}  заданий: {done:>2}  "
              f"выручка: {revenue:>10.2f} руб.")
    print("-" * 66)
    print(f"Итого выручка: {total:.2f} руб.")
    print(f"Заданий всего: {len(tasks)}, распределено: {len(assigned)}, "
          f"не распределено: {len(unassigned)}")
    for t in unassigned:
        print(f"  нет свободной группы: {t['date']} зона {t['zone_id']} "
              f"({t['service']}, {t['hours']} ч)")

    name = f"schedule_{YEAR}_{MONTH:02d}.csv"
    out_file = os.path.join(BASE_DIR, "data", name)
    save_schedule(out_file, assigned)
    print(f"График сохранён: {os.path.relpath(out_file, BASE_DIR)}")


if __name__ == "__main__":
    main()
