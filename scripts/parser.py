#!/usr/bin/env python3
"""ГПВ Вінниця: графік із публічного Telegram-каналу BezSvitla (вебверсія t.me/s)."""
import json
import re
import sys
from datetime import datetime, timedelta, timezone

import requests
from bs4 import BeautifulSoup

CHANNEL_URL = "https://t.me/s/vinnytska_bezsvitla"
OUTPUT_FILE = "data/Vinnytsiaoblenerho.json"
KYIV_TZ = timezone(timedelta(hours=2))


def parse_time_slot(t):
    m = re.search(r'(\d{1,2}):(\d{2})\s*[––\-\s–]\s*(\d{1,2}):(\d{2})', t)
    return tuple(map(int, m.groups())) if m else None


def round_minutes_to_half_hour(minutes):
    return 30 if minutes >= 30 else 0


def hour_to_slot(h):
    return 1 if h == 0 else h + 1


def intervals_to_slots(time_strings):
    """Перетворює список рядків виду ['08:00-10:00', '22:00-24:00'] у слоти 1..24."""
    slots = {str(i): "yes" for i in range(1, 25)}
    for raw_t in time_strings:
        t = parse_time_slot(raw_t)
        if not t:
            continue

        start_hour, start_minute, end_hour, end_minute = t
        start_slot = hour_to_slot(start_hour)

        rounded_end_minute = round_minutes_to_half_hour(end_minute)
        actual_end_hour = end_hour + 1 if rounded_end_minute == 30 else end_hour
        end_slot = hour_to_slot(actual_end_hour)

        for slot in range(start_slot, end_slot):
            if 1 <= slot <= 24:
                slots[str(slot)] = "no"

        if start_minute != 0 and start_slot <= 24:
            slots[str(start_slot)] = "second" if start_minute >= 30 else "first"

        if end_minute != 0:
            last_full_hour = actual_end_hour - 1
            last_slot = hour_to_slot(last_full_hour)
            if last_slot <= 24 and not (end_hour == 23 and end_minute == 59):
                slots[str(last_slot)] = "first" if end_minute <= 30 else "second"

    return slots


def parse_channel(html):
    """{"21.12.2026": {"GPV1.1": слоти, ...}}. Пізніший пост замінює попередній."""
    days = {}
    for msg in BeautifulSoup(html, "html.parser").select("div.tgme_widget_message_text"):
        for br in msg.find_all("br"):
            br.replace_with("\n")
        text = msg.get_text()
        date = re.search(r"(\d{2}\.\d{2}\.\d{4})", text)
        queues = {}
        for num, line in re.findall(r"Черга\s*([1-6]\.[12])\s*:\s*\n([^\n]*)", text):
            times = re.findall(r"\d{1,2}:\d{2}\s*[-–]\s*\d{1,2}:\d{2}", line)
            if times:
                queues["GPV" + num] = intervals_to_slots(times)
        # черги, якої немає в пості, не вигадуємо: пристрій покаже "очікується"
        if date and queues:
            days[date.group(1)] = queues
    return days


def main():
    r = requests.get(CHANNEL_URL, timeout=20)
    print(f"HTTP {r.status_code}, {len(r.text)} символів")
    r.raise_for_status()
    days = parse_channel(r.text)
    print("Знайдено дати:", {d: len(q) for d, q in days.items()})

    now = datetime.now(KYIV_TZ)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    data = {}
    for day in (today, today + timedelta(days=1)):
        queues = days.get(day.strftime("%d.%m.%Y"))
        if queues:
            data[str(int(day.timestamp()))] = queues
    if str(int(today.timestamp())) not in data:
        sys.exit("Немає графіка на сьогодні: JSON не змінюю")

    result = {
        "regionId": "vinnytsia",
        "lastUpdated": now.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "fact": {"data": data, "update": now.strftime("%d.%m.%Y %H:%M"), "today": int(today.timestamp())},
        "preset": {"time_type": {"yes": "Світло є", "no": "Світла немає",
                                 "first": "Світла не буде перші 30 хв.", "second": "Світла не буде другі 30 хв"}},
    }
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print("SAVED", OUTPUT_FILE)


if __name__ == "__main__":
    main()
