# 🤖 VK Bot — Менеджер мероприятий (МП) с Google Таблицами

Бот для бесед ВКонтакте для учёта и планирования мероприятий (МП), сдачи отчётов и автоматической синхронизации с **Google Таблицами** (отдельный лист на каждую дату).

---

## 🚀 Основные команды

### Для всех участников беседы:
* `/мп` — список занятых МП на завтра (или `/мп сегодня`, `/мп 26.10.2026`).
* `/мп_база [название или ID]` — поиск по справочнику из 125 мероприятий.
* `/мп_занять Ник | ID_МП | Время | [Дата]` — занять МП строго по ID из базы (работает и через пробелы, дату можно писать в любом месте).
* `/замена Ник Название(или ID) Время [Дата]` — заменить проводящего МП.
* `/мп_время [номер_записи]` — изменить время МП интерактивными кнопками (Утро / День / Вечер) или через `/мп_новое_время <номер_записи> <время>`.
* `/мп_удалить [номер_записи]` — удалить мероприятие из базы и Google Таблицы.
* `/отчет <номер_записи> <ссылка> <кол-во_людей> [проблемы]` — сдать отчёт о проведённом МП.
* `/помощь` / `/команды` — справка по командам.

### Для владельца бота (`OWNER_ID`):
* `/кик [упоминание / ссылка / ответ]` — исключить участника из беседы.
* `/очистка` — удалить все листы дат в Google Таблице и очистить локальную базу (с подтверждением).

### Автоматические напоминания (МСК):
* **08:00** — сводка мероприятий на **текущий день** (`сегодня`).
* **20:00** — сводка мероприятий на **следующий день** (`завтра`).

---

## 🛠️ Развёртывание на хостинге (Linux VPS / Ubuntu)

### 1. Подготовка сервера и клонирование
```bash
sudo apt update && sudo apt install -y python3 python3-venv python3-pip git
git clone <URL_ВАШЕГО_РЕПОЗИТОРИЯ>
cd googletables
```

### 2. Виртуальное окружение и зависимости
```bash
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Настройка `.env` и `credentials.json`
Создайте `.env` на основе примера:
```bash
cp .env.example .env
nano .env
```
Заполните поля:
* `VK_TOKEN` — токен сообщества ВК (с доступом к сообщениям, управлению сообществом и включённым Bots Long Poll API).
* `OWNER_ID` — числовой VK ID владельца бота.
* `GOOGLE_SERVICE_ACCOUNT_FILE=credentials.json`
* `GOOGLE_SPREADSHEET_ID` — ID Google Таблицы из адресной строки.

Загрузите файл ключа сервисного аккаунта `credentials.json` в корень папки проекта (`googletables/credentials.json`). Не забудьте выдать email сервисного аккаунта права **Редактора** в самой Google Таблице.

### 4. Тестовый запуск
```bash
source venv/bin/activate
python main.py
```
Если в логах появились сообщения об успешном подключении к Google Sheets API и запуске LongPoll — остановите тест (`Ctrl+C`) и настройте автозапуск.

### 5. Автозапуск через `systemd` (фоновая работа 24/7)
Создайте файл сервиса:
```bash
sudo nano /etc/systemd/system/vkbot-tables.service
```
Вставьте конфигурацию (замените `/root/googletables` и `User=root` на ваш путь и пользователя):
```ini
[Unit]
Description=VK Bot MP Google Tables
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/root/googletables
ExecStart=/root/googletables/venv/bin/python main.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```
Включите и запустите сервис:
```bash
sudo systemctl daemon-reload
sudo systemctl enable vkbot-tables
sudo systemctl start vkbot-tables
sudo systemctl status vkbot-tables
```
Просмотр логов в реальном времени:
```bash
journalctl -u vkbot-tables -f
```
