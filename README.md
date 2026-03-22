# 🚲 BikeDeals Ufa

Агрегатор выгодных предложений на велосипеды в Уфе.  
Мониторит **Avito, Wildberries, Ozon, Яндекс Маркет** каждые 30 минут.  
Статический сайт на **GitHub Pages** — без серверов, бесплатно.

## Как это работает

```
GitHub Actions (каждые 30 мин)
  → Python-парсер собирает данные с 4 площадок
  → Сохраняет в data.json
  → Коммитит в репо
  → GitHub Pages автоматически обновляет сайт
```

## Деплой за 5 минут

### 1. Форкните / создайте репо

```bash
# Создайте новый репозиторий на GitHub, например bike-deals-ufa
git init
git add .
git commit -m "init"
git remote add origin https://github.com/YOUR_USER/bike-deals-ufa.git
git push -u origin main
```

### 2. Включите GitHub Pages

1. Откройте **Settings → Pages** в вашем репо
2. Source: **Deploy from a branch**
3. Branch: `main`, папка `/` (root)
4. Save

Сайт будет доступен по адресу: `https://YOUR_USER.github.io/bike-deals-ufa/`

### 3. Разрешите Actions писать в репо

1. **Settings → Actions → General**
2. В разделе "Workflow permissions" выберите **Read and write permissions**
3. Save

### 4. Запустите первый парсинг

1. Откройте **Actions → 🚲 Scrape Bike Deals**
2. Нажмите **Run workflow**
3. Через пару минут `data.json` обновится реальными данными

Дальше парсер будет запускаться автоматически каждые 30 минут (с 6:00 до 23:00 МСК).

## Структура проекта

```
├── index.html                    # Сайт (GitHub Pages)
├── data.json                     # Данные (генерируется парсером)
├── scripts/
│   ├── scrape.py                 # Парсер всех площадок
│   └── requirements.txt          # Зависимости Python
├── .github/workflows/
│   └── scrape.yml                # GitHub Actions workflow
└── README.md
```

## Настройка

В `.github/workflows/scrape.yml` можно поменять:

| Переменная | По умолчанию | Описание |
|---|---|---|
| `MAX_PRICE` | 100000 | Максимальная цена (₽) |
| `MIN_DISCOUNT` | 5 | Минимальная скидка (%) |
| `cron` | `*/30 3-20 * * *` | Расписание (UTC) |

## Площадки

| Площадка | Метод | Надёжность |
|---|---|---|
| **Wildberries** | Публичное API | ⭐⭐⭐⭐⭐ |
| **Avito** | HTML-парсинг | ⭐⭐⭐ (может блокировать) |
| **Ozon** | __NEXT_DATA__ JSON | ⭐⭐⭐ |
| **Яндекс Маркет** | __NEXT_DATA__ JSON | ⭐⭐⭐ |

> Wildberries — самый стабильный, у них открытое API для каталога.  
> Avito может начать блокировать GitHub Actions IP — в этом случае можно подключить прокси.

## Кастомный домен (опционально)

1. Купите домен (например, `bikedeals-ufa.ru`)
2. В Settings → Pages → Custom domain укажите домен
3. Добавьте CNAME запись в DNS: `YOUR_USER.github.io`
