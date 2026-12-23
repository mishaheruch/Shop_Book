# Книжковий магазин

Інтернет-магазин книг на Django: каталог, кошик, замовлення та оплата карткою через Stripe. Інтерфейс українською та англійською.

## Можливості

- Каталог із категоріями, пошуком за назвою й автором і пагінацією
- Кошик у сесії, оформлення замовлення для гостей і зареєстрованих користувачів
- Оплата готівкою або карткою (Stripe Checkout, статус оновлює webhook)
- Лист із підтвердженням замовлення
- Ролі `Customers` і `ContentManagers`, керування книгами за правами доступу
- Асинхронний JSON API

## Технології

Python 3.12+, Django 6.0, PostgreSQL 16, Stripe, Bootstrap 5, pytest, factory-boy, Docker.

## Запуск через Docker

1. Створіть у корені проєкту файл `.env`:

   ```env
   POSTGRES_DB=django_shop
   POSTGRES_USER=django_user
   POSTGRES_PASSWORD=change-me
   DB_HOST=db
   DB_PORT=5432

   DEBUG=1
   DJANGO_SECRET_KEY=change-me
   DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1

   # Необов'язково: оплата карткою
   STRIPE_SECRET_KEY=
   STRIPE_WEBHOOK_SECRET=
   STRIPE_CURRENCY=uah

   # Необов'язково: листи. Цей backend друкує їх у консоль
   EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
   ```

2. Запустіть контейнери (міграції виконаються автоматично):

   ```bash
   docker compose up --build
   ```

3. Створіть адміністратора:

   ```bash
   docker compose exec web python manage.py createsuperuser
   ```

Сайт: <http://localhost:8000/>, адмінка: <http://localhost:8000/admin/>.

## Структура

| Папка | Вміст |
|---|---|
| `catalog/` | Книги, категорії, API каталогу |
| `orders/` | Кошик, замовлення, Stripe, листи |
| `accounts/` | Користувачі, реєстрація, ролі |
| `django_projecrs/` | Налаштування, адреси, middleware |
| `locale/` | Переклади (uk, en) |

## API

Адреси мають мовний префікс `/uk/` або `/en/`.

| Адреса | Опис |
|---|---|
| `GET /uk/api/books/?q=...` | Список книг, до 50 |
| `GET /uk/api/books/<id>/` | Одна книга |
| `GET /uk/api/stats/` | Статистика каталогу |
| `GET /uk/orders/api/<id>/status/` | Статус власного замовлення (потрібен вхід) |
| `POST /orders/stripe/webhook/` | Події Stripe (без префікса) |

## Тести

```bash
pip install -r requirements.txt
pytest
```

Тести використовують SQLite в пам'яті, тому PostgreSQL не потрібен. Зараз це 152 тести з покриттям 97%. Повний звіт: [coverage_report.txt](coverage_report.txt).

## AI Usage

Для покращення проєкту використано **Claude Code** (модель Claude Opus 5.6).

| Що зроблено з AI | Результат |
|---|---|
| Code review `checkout`, `stripe_webhook`, `payment_success` | [AI_REVIEW.md](AI_REVIEW.md) |
| Тести для моделей `Book`, `Category`, `Order`, `OrderItem`, `StripeWebhookEvent` | `catalog/tests/test_ai_models.py`, `orders/tests/test_ai_models.py` |
| Регресійні тести на знайдені помилки | `orders/tests/test_review_fixes.py` |
| Docstrings для всіх views і цей README | `*/views.py`, `README.md` |

**Промпти.** Claude Code отримав один великий промпт із текстом завдання і сам розбив його на підзавдання: review кожного view, перевірка знахідок тестами, виправлення, тести моделей, docstrings, README, coverage. Формулювання всіх кроків: [AI_PROMPTS.md](AI_PROMPTS.md).

Не всі поради AI застосовано. Відхилені та відкладені рекомендації з поясненнями також є в [AI_REVIEW.md](AI_REVIEW.md).
