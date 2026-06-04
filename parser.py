# Привет :)

import requests
from datetime import datetime, timedelta

def parse_school_portal(username, password, target_day="today", status_callback=None):
    """
    Получает расписание напрямую через API школы без запуска тяжелого браузера.
    Полностью заменяет старую версию на Playwright.
    """
    def update_status(text):
        print(text)
        if status_callback:
            status_callback(text)

    # Создаем сессию, которая будет автоматически сохранять и пересылать куки
    session = requests.Session()

    # Авторизация
    update_status("🚀 Прохожу авторизацию через API...")
    login_url = "https://v2.link-onlineservice.com/iss/services/login"
    
    login_headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:151.0) Gecko/20100101 Firefox/151.0",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Content-Type": "application/x-www-form-urlencoded",
        "Origin": "https://www.international-school.edu.rs",
        "Referer": "https://www.international-school.edu.rs//onlineservis/",
        "Connection": "keep-alive"
    }
    
    login_payload = {
        "username": username,
        "password": password,
        "ustanova": "ISS",
        "user_type": "1",
        "subPrijava": ""
    }

    try:
        # Отправляем запрос на логин
        login_response = session.post(login_url, headers=login_headers, data=login_payload, timeout=10)
        
        # Если после запроса в куках не появилась сессия 'ci_session', значит пароль/логин не подошли
        if "ci_session" not in session.cookies.get_dict():
            update_status("❌ Ошибка: Неверный логин или пароль.")
            return None

        update_status("📅 Авторизация успешна! Запрашиваю календарь...")

        # Вычисление даты
        target_date = datetime.now()
        if target_day == "tomorrow":
            target_date = datetime.now() + timedelta(days=1)
        elif target_day == "today":
            target_date = datetime.now()
        else:
            try:
                target_date = datetime.strptime(target_day, "%Y-%m-%d")
            except ValueError:
                target_date = datetime.now()
            
        godina = target_date.strftime("%Y")  # '2026'
        mesec = target_date.strftime("%m")    # '06'
        target_date_str = target_date.strftime("%Y-%m-%d") # '2026-06-03'

        # Запрос расписания
        calendar_url = "https://v2.link-onlineservice.com/services/KalendarPredavanja/vratiPredavanjaZaMesec"
        
        calendar_headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:151.0) Gecko/20100101 Firefox/151.0",
            "Accept": "*/*",
            "Accept-Language": "en-US,en;q=0.9",
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "X-Requested-With": "XMLHttpRequest",
            "Origin": "https://v2.link-onlineservice.com",
            "Referer": "https://v2.link-onlineservice.com/iss/services/kalendarPredavanja",
            "Connection": "keep-alive"
        }
        
        calendar_payload = {
            "godina": godina,
            "mesec": mesec
        }

        calendar_response = session.post(calendar_url, headers=calendar_headers, data=calendar_payload, timeout=10)
        
        if calendar_response.status_code != 200:
            update_status(f"❌ Сервер школы вернул ошибку: {calendar_response.status_code}")
            return None

        all_lectures = calendar_response.json()
        schedule_data = []

        # Сбор ответа
        for lecture in all_lectures:
            lecture_date = lecture.get("start")
            
            if lecture_date and target_date_str in lecture_date:
                
                vreme_od = lecture.get("vreme", "??:??")[:5]
                vreme_do = lecture.get("vremeEnd", "??:??")[:5]
                time_text = f"{vreme_od} - {vreme_do}"
                
                title_text = lecture.get("title") or "Урок"
                
                room_text = lecture.get("lokacija") or "Не указан"

                schedule_data.append({
                    "time": time_text,
                    "title": title_text,
                    "room": room_text
                })

        update_status(f"✅ Успешно найдено уроков: {len(schedule_data)}")
        return schedule_data

    except Exception as e:
        update_status(f"❌ Критическая ошибка: {e}")
        return None