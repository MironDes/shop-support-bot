# Shop Support Bot

Два Telegram-бота для интернет-магазина. Клиентский бот показывает сайт и каталог, отвечает по FAQ и принимает заявки. Менеджеры берут заявки и отвечают клиентам через своего бота.

## Установка

Нужен Python 3.11 или новее. В PowerShell выполните команды из папки проекта.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
Copy-Item config.example.json config.json
```

1. Создайте два бота через [@BotFather](https://t.me/BotFather). Запишите токены в `TELEGRAM_BOT_TOKEN` и `MANAGER_BOT_TOKEN` в `.env`.
2. Укажите ссылки магазина, ответы FAQ и числовые Telegram ID менеджеров в `config.json`. Пример списка менеджеров — `"manager_users": [123456789]`.
3. Запустите `run_both.bat`. Для запуска по отдельности используйте `run_bot.bat` и `run_manager_bot.bat`.

Если нужен только клиентский бот, оставьте `manager_users` и `MANAGER_BOT_TOKEN` пустыми и запустите `run_bot.bat`.

В Linux и macOS создайте окружение через `python3 -m venv .venv` и установите зависимости через `.venv/bin/python -m pip install -r requirements.txt`. Скопируйте примеры настроек командой `cp` и запустите `main.py` и `manager_bot.py` через `.venv/bin/python` в отдельных терминалах.

## Заявки

1. Менеджер отправляет `/start` своему боту в личном чате. Клиент обращается к клиентскому боту через `/manager`.
2. Менеджер открывает `/tickets`, выбирает заявку кнопкой или командой `/take <номер>` и пишет ответ. После перезапуска можно открыть назначенную заявку снова.
3. Команда `/leave` возвращает заявку в очередь. Команда `/close` закрывает её.

Оба бота используют `tickets.sqlite3` в папке проекта. Для переноса из старой версии остановите старых ботов и положите `tickets.json` рядом с `main.py` перед первым созданием базы. При первом запуске бот перенесёт заявки и их номера. Исходный JSON можно сохранить как резервную копию. В нём и в базе есть данные клиентов.

## Dialogflow ES

Для вопросов без ответа в FAQ можно подключить агента Dialogflow ES с русским языком.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dialogflow.txt
```

Укажите `DIALOGFLOW_PROJECT_ID` в `.env` и настройте [учётные данные Google Cloud](https://docs.cloud.google.com/dialogflow/es/docs/quick/setup). Если используете файл учётных данных, храните его вне репозитория и укажите абсолютный путь в `GOOGLE_APPLICATION_CREDENTIALS`. При включённой интеграции бот отправляет в Dialogflow текст вопроса и идентификатор сессии.
