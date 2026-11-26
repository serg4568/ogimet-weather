import datetime
import time
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup
from flask import Flask, Response, render_template_string, request

app = Flask(__name__)

# Часовой пояс (Минск, UTC+3)
LOCAL_TZ = datetime.timezone(datetime.timedelta(hours=3))

# Эндпоинты OGIMET
OGIMET_STATIC_ENDPOINTS = {
    "synop": "https://www.ogimet.com/cgi-bin/gsynop",
    "metar_static": "https://www.ogimet.com/cgi-bin/gmetar",
}
OGIMET_NAV_METAR_URL = "https://www.ogimet.com/cgi-bin/ogimet_nav?lang=en"

# Базовые параметры карты (центр: 55N, 030E - Беларусь)
BASE_PARAMS = {
    "lang": "en",
    "esc": "2",
    "nav": "Yes",
    "lat": "55N",
    "lon": "030E",
    "proy": "orto",
    "base": "bluem",
}

# Слои данных
LAYER_CONFIG = {
    "Sg": {"param": "vsg", "label": "Погода (Sg)"},
    "Te": {"param": "vte", "label": "Температура (Te)"},
    "R2": {"param": "vr2", "label": "Осадки 12ч (R2)"},
}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=5.0">
    <title>OGIMET — Карта погоды</title>
    <style>
        * {
            box-sizing: border-box;
        }
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            background-color: #12161f;
            color: #e2e8f0;
            margin: 0;
            padding: 10px;
            display: flex;
            flex-direction: column;
            align-items: center;
        }
        .container {
            max-width: 1160px;
            width: 100%;
            background: #1e2433;
            padding: 14px;
            border-radius: 10px;
            box-shadow: 0 4px 20px rgba(0, 0, 0, 0.45);
        }
        .header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 6px;
            margin-bottom: 12px;
            border-bottom: 1px solid #2d3748;
            padding-bottom: 10px;
        }
        h1 {
            margin: 0;
            font-size: 1.15rem;
            color: #63b3ed;
        }
        .time-info {
            font-size: 0.82rem;
            color: #a0aec0;
        }
        .section-block {
            margin-bottom: 10px;
        }
        .section-label {
            display: block;
            font-size: 0.72rem;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            color: #94a3b8;
            margin-bottom: 5px;
        }
        .btn-group {
            display: flex;
            flex-wrap: wrap;
            gap: 6px;
        }
        .btn {
            background: #2d3748;
            color: #e2e8f0;
            border: 1px solid #4a5568;
            padding: 7px 12px;
            border-radius: 6px;
            text-decoration: none;
            font-size: 0.85rem;
            cursor: pointer;
            transition: background 0.15s, border-color 0.15s;
            text-align: center;
            white-space: nowrap;
            user-select: none;
            display: inline-flex;
            align-items: center;
            justify-content: center;
        }
        .btn:hover {
            background: #3c485e;
        }
        .btn.active {
            background: #3182ce;
            border-color: #63b3ed;
            color: #fff;
            font-weight: 600;
        }
        .btn.mode-nav.active {
            background: #2f855a;
            border-color: #68d391;
        }
        .btn.disabled {
            opacity: 0.4;
            pointer-events: none;
        }
        .hours-scroll {
            display: flex;
            gap: 6px;
            overflow-x: auto;
            padding-bottom: 3px;
            -webkit-overflow-scrolling: touch;
            scrollbar-width: thin;
        }
        .hours-scroll::-webkit-scrollbar {
            height: 3px;
        }
        .hours-scroll::-webkit-scrollbar-thumb {
            background: #4a5568;
            border-radius: 3px;
        }
        .row-flex {
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
            align-items: flex-end;
        }
        .step-buttons {
            display: flex;
            flex-wrap: wrap;
            gap: 6px;
        }
        form.inline-form {
            display: flex;
            gap: 8px;
            align-items: flex-end;
            flex-wrap: wrap;
        }
        .field {
            display: flex;
            flex-direction: column;
            gap: 3px;
        }
        .field label {
            font-size: 0.72rem;
            color: #94a3b8;
        }
        input[type="date"], select {
            background: #2d3748;
            color: #fff;
            border: 1px solid #4a5568;
            padding: 6px 8px;
            border-radius: 6px;
            font-size: 0.85rem;
            height: 34px;
        }
        .map-wrapper {
            position: relative;
            text-align: center;
            background: #0d1017;
            padding: 6px;
            border-radius: 8px;
            min-height: 320px;
            display: flex;
            flex-direction: column;
            justify-content: center;
            align-items: center;
            overflow: hidden;
            margin-top: 8px;
        }
        .map-wrapper img {
            max-width: 100%;
            height: auto;
            border-radius: 4px;
            display: block;
        }
        .metar-iframe {
            width: 100%;
            height: 75vh;
            min-height: 500px;
            border: none;
            border-radius: 6px;
            background: #fff;
        }
        .status-msg {
            color: #a0aec0;
            font-size: 0.85rem;
            padding: 16px;
        }
        .meta-footer {
            margin-top: 10px;
            font-size: 0.75rem;
            color: #718096;
            word-break: break-all;
            display: flex;
            flex-direction: column;
            gap: 3px;
        }
        .meta-footer a {
            color: #63b3ed;
        }

        /* Компактная мобильная адаптация */
        @media (max-width: 640px) {
            body {
                padding: 4px;
            }
            .container {
                padding: 8px;
                border-radius: 8px;
            }
            .header {
                margin-bottom: 8px;
                padding-bottom: 6px;
            }
            h1 {
                font-size: 0.95rem;
            }
            .time-info {
                font-size: 0.72rem;
            }
            .section-block {
                margin-bottom: 7px;
            }
            .section-label {
                font-size: 0.65rem;
                margin-bottom: 3px;
            }
            .btn-group, .step-buttons {
                gap: 4px;
            }
            .btn {
                padding: 5px 8px;
                font-size: 0.74rem;
                border-radius: 5px;
            }
            .btn-group .btn {
                flex: 1 1 auto;
            }
            .hours-scroll {
                gap: 4px;
            }
            .row-flex {
                gap: 5px;
                align-items: center;
            }
            form.inline-form {
                flex: 1 1 auto;
                gap: 4px;
                align-items: center;
            }
            .field label {
                display: none;
            }
            input[type="date"], select {
                padding: 4px 6px;
                font-size: 0.75rem;
                height: 28px;
                border-radius: 5px;
            }
            form.inline-form button {
                height: 28px;
                padding: 4px 9px;
            }
            .map-wrapper {
                padding: 3px;
                min-height: 220px;
                margin-top: 6px;
            }
            .metar-iframe {
                height: 74vh;
                min-height: 440px;
            }
            .meta-footer {
                font-size: 0.68rem;
                margin-top: 7px;
            }
        }
    </style>
</head>
<body>
<div class="container">
    <div class="header">
        <h1>OGIMET — Карта погоды</h1>
        <div class="time-info">
            {{ now_local }} (UTC+3) &bull; <strong>{{ now_utc }} UTC</strong>
        </div>
    </div>

    <!-- Выбор источника данных -->
    <div class="section-block">
        <span class="section-label">Источник данных</span>
        <div class="btn-group">
            <a href="/?mode=synop&layer={{ layer }}&date={{ selected_date }}&hora={{ selected_hora }}"
               class="btn {% if mode == 'synop' %}active{% endif %}">
                SYNOP
            </a>
            <a href="/?mode=metar_static&layer={{ layer }}&date={{ selected_date }}&hora={{ selected_hora }}&min={{ selected_min }}"
               class="btn {% if mode == 'metar_static' %}active{% endif %}">
                METAR (карта)
            </a>
            <a href="/?mode=metar_nav"
               class="btn mode-nav {% if mode == 'metar_nav' %}active{% endif %}">
                METAR (интерактив)
            </a>
        </div>
    </div>

    {% if mode in ('synop', 'metar_static') %}
        <!-- Параметры отображения и выбор минут для METAR -->
        <div class="section-block">
            <span class="section-label">Параметр{% if mode == 'metar_static' %} и минуты срока{% endif %}</span>
            <div class="row-flex">
                <div class="btn-group">
                    {% for code, info in layers.items() %}
                        {% if not (mode == 'metar_static' and code == 'R2') %}
                            <a href="/?mode={{ mode }}&layer={{ code }}&date={{ selected_date }}&hora={{ selected_hora }}&min={{ selected_min }}"
                               class="btn {% if layer == code %}active{% endif %}">
                                {{ info.label }}
                            </a>
                        {% endif %}
                    {% endfor %}
                </div>

                {% if mode == 'metar_static' %}
                    <div class="step-buttons">
                        <a href="/?mode=metar_static&layer={{ layer }}&date={{ selected_date }}&hora={{ selected_hora }}&min=00"
                           class="btn {% if selected_min == '00' %}active{% endif %}">
                            :00 мин
                        </a>
                        <a href="/?mode=metar_static&layer={{ layer }}&date={{ selected_date }}&hora={{ selected_hora }}&min=30"
                           class="btn {% if selected_min == '30' %}active{% endif %}">
                            :30 мин
                        </a>
                    </div>
                {% endif %}
            </div>
        </div>

        <!-- Основные синоптические сроки сегодня (шаг 3 часа) -->
        <div class="section-block">
            <span class="section-label">Сроки сегодня (UTC / Минск)</span>
            <div class="hours-scroll">
                <a href="/?mode={{ mode }}&layer={{ layer }}&min={{ selected_min }}"
                   class="btn {% if is_latest_synop %}active{% endif %}">
                    Крайний срок ({{ latest_synop_hora }}:00 UTC)
                </a>
                {% for h in synop_hours %}
                    <a href="/?mode={{ mode }}&layer={{ layer }}&date={{ today_utc_str }}&hora={{ h }}&min={{ selected_min }}"
                       class="btn {% if selected_date == today_utc_str and selected_hora == h %}active{% endif %}">
                        {{ h }}:{{ selected_min if mode == 'metar_static' else '00' }} ({{ "%02d"|format((h|int + 3) % 24) }}:{{ selected_min if mode == 'metar_static' else '00' }})
                    </a>
                {% endfor %}
            </div>
        </div>

        <!-- Навигация по времени: -1ч, -30м, +30м, +1ч и выбор даты/часа -->
        <div class="section-block">
            <span class="section-label">Навигация по времени (UTC)</span>
            <div class="row-flex">
                <div class="step-buttons">
                    <a href="/?mode={{ mode }}&layer={{ layer }}&date={{ prev_1h.date }}&hora={{ prev_1h.hora }}&min={{ prev_1h.min }}"
                       class="btn" title="На 1 час назад">
                        &minus;1 ч
                    </a>

                    {% if mode == 'metar_static' %}
                        <a href="/?mode=metar_static&layer={{ layer }}&date={{ prev_30m.date }}&hora={{ prev_30m.hora }}&min={{ prev_30m.min }}"
                           class="btn" title="На 30 минут назад">
                            &minus;30 м
                        </a>
                        <a href="/?mode=metar_static&layer={{ layer }}&date={{ next_30m.date }}&hora={{ next_30m.hora }}&min={{ next_30m.min }}"
                           class="btn {% if next_30m.disabled %}disabled{% endif %}" title="На 30 минут вперёд">
                            +30 м
                        </a>
                    {% endif %}

                    <a href="/?mode={{ mode }}&layer={{ layer }}&date={{ next_1h.date }}&hora={{ next_1h.hora }}&min={{ next_1h.min }}"
                       class="btn {% if next_1h.disabled %}disabled{% endif %}" title="На 1 час вперёд">
                        +1 ч
                    </a>
                </div>

                <form class="inline-form" method="GET" action="/">
                    <input type="hidden" name="mode" value="{{ mode }}">
                    <input type="hidden" name="layer" value="{{ layer }}">
                    <input type="hidden" name="min" value="{{ selected_min }}">

                    <div class="field">
                        <label for="date">Дата (UTC)</label>
                        <input type="date" id="date" name="date" value="{{ selected_date }}" max="{{ today_utc_str }}">
                    </div>

                    <div class="field">
                        <label for="hora">Час (UTC)</label>
                        <select id="hora" name="hora">
                            {% for h in range(24) %}
                                {% set h_str = "%02d"|format(h) %}
                                <option value="{{ h_str }}" {% if selected_hora == h_str %}selected{% endif %}>
                                    {{ h_str }}:{{ selected_min if mode == 'metar_static' else '00' }} UTC ({{ "%02d"|format((h + 3) % 24) }}:{{ selected_min if mode == 'metar_static' else '00' }})
                                </option>
                            {% endfor %}
                        </select>
                    </div>

                    <button type="submit" class="btn active">ОК</button>
                </form>
            </div>
        </div>

        <!-- Статичная карта SYNOP или METAR -->
        <div class="map-wrapper">
            <p id="loading-text" class="status-msg">Загрузка карты {{ 'SYNOP' if mode == 'synop' else 'METAR' }} ({{ layers[layer].label }})...</p>
            <img id="weather-map"
                 src="/map_image?mode={{ mode }}&layer={{ layer }}&ano={{ ano }}&mes={{ mes }}&day={{ day }}&hora={{ selected_hora }}&min={{ selected_min }}&t={{ cache_bust }}"
                 alt="Карта погоды на {{ selected_date }} {{ selected_hora }}:{{ selected_min if mode == 'metar_static' else '00' }} UTC"
                 onload="document.getElementById('loading-text').style.display='none';"
                 onerror="document.getElementById('loading-text').innerText='Не удалось загрузить карту за выбранный срок.';">
        </div>

        <div class="meta-footer">
            <div>
                Режим: <strong>{{ 'SYNOP' if mode == 'synop' else 'METAR (карта)' }}</strong> |
                Слой: <strong>{{ layers[layer].label }}</strong> |
                Срок: <strong>{{ selected_date }} {{ selected_hora }}:{{ selected_min if mode == 'metar_static' else '00' }} UTC</strong> ({{ "%02d"|format((selected_hora|int + 3) % 24) }}:{{ selected_min if mode == 'metar_static' else '00' }} Минск)
            </div>
            <div>
                <a href="/map_image?mode={{ mode }}&layer={{ layer }}&ano={{ ano }}&mes={{ mes }}&day={{ day }}&hora={{ selected_hora }}&min={{ selected_min }}" target="_blank">Открыть картинку в полном размере</a>
                &bull;
                <a href="{{ source_url }}" target="_blank">Страница OGIMET</a>
            </div>
        </div>

    {% else %}
        <!-- Интерактивная карта METAR из ogimet_nav -->
        <div class="map-wrapper">
            <iframe class="metar-iframe"
                    src="{{ metar_nav_url }}"
                    title="OGIMET METAR Interactive Map"
                    loading="lazy"
                    referrerpolicy="no-referrer">
            </iframe>
        </div>

        <div class="meta-footer">
            <div>Режим: <strong>METAR (ogimet_nav)</strong> — интерактивная карта с последними сводками аэропортов</div>
            <div>
                <a href="{{ metar_nav_url }}" target="_blank">Открыть ogimet_nav на весь экран</a>
            </div>
        </div>
    {% endif %}
</div>
</body>
</html>
"""


def get_ogimet_static_url(
    mode: str,
    layer: str,
    ano: str,
    mes: str,
    day: str,
    hora: str,
    minute: str = "00",
) -> str:
    base_url = OGIMET_STATIC_ENDPOINTS.get(mode, OGIMET_STATIC_ENDPOINTS["synop"])
    layer_info = LAYER_CONFIG.get(layer, LAYER_CONFIG["Sg"])
    params = BASE_PARAMS.copy()
    params.update({
        "ano": ano,
        "mes": mes,
        "day": day,
        "hora": hora,
        layer_info["param"]: layer,
    })
    if mode == "metar_static":
        params["min"] = minute if minute in ("00", "30") else "00"

    req = requests.Request("GET", base_url, params=params).prepare()
    return req.url


def find_map_img_url(soup: BeautifulSoup, page_url: str) -> str | None:
    img_with_map = soup.find("img", attrs={"usemap": True})
    if img_with_map and img_with_map.get("src"):
        return urljoin(page_url, img_with_map["src"])

    for img in soup.find_all("img"):
        src = img.get("src", "")
        if "/tmp/" in src:
            return urljoin(page_url, src)

    return None


@app.route("/")
def index():
    now_local = datetime.datetime.now(LOCAL_TZ)
    now_utc = now_local.astimezone(datetime.timezone.utc)
    now_utc_clean = now_utc.replace(second=0, microsecond=0)

    today_utc_str = now_utc.strftime("%Y-%m-%d")

    # Последний крупный синоптический срок (00, 03, 06, 09, 12, 15, 18, 21 UTC)
    latest_synop_hour = (now_utc.hour // 3) * 3
    latest_synop_hora = f"{latest_synop_hour:02d}"

    mode = request.args.get("mode", "synop").lower()
    if mode not in ("synop", "metar_static", "metar_nav"):
        mode = "synop"

    layer = request.args.get("layer", "Sg")
    if layer not in LAYER_CONFIG:
        layer = "Sg"
    if mode == "metar_static" and layer == "R2":
        layer = "Sg"

    # Минуты для METAR (только 00 или 30)
    selected_min = request.args.get("min", "00")
    if selected_min not in ("00", "30"):
        selected_min = "00"
    min_int = int(selected_min) if mode == "metar_static" else 0

    # Дата и час (по умолчанию — крайний крупный срок)
    selected_date = request.args.get("date", today_utc_str)
    selected_hora = request.args.get("hora", latest_synop_hora)

    try:
        dt = datetime.datetime.strptime(selected_date, "%Y-%m-%d")
        hour_int = max(0, min(23, int(selected_hora)))
        selected_dt_utc = dt.replace(hour=hour_int, minute=min_int, tzinfo=datetime.timezone.utc)
    except ValueError:
        selected_dt_utc = now_utc.replace(hour=latest_synop_hour, minute=min_int, second=0, microsecond=0)

    selected_date = selected_dt_utc.strftime("%Y-%m-%d")
    selected_hora = selected_dt_utc.strftime("%H")
    ano = selected_dt_utc.strftime("%Y")
    mes = selected_dt_utc.strftime("%m")
    day = selected_dt_utc.strftime("%d")

    # Шаги по времени (-1 ч, +1 ч, -30 м, +30 м)
    def make_step_info(delta: datetime.timedelta) -> dict:
        target_dt = selected_dt_utc + delta
        return {
            "date": target_dt.strftime("%Y-%m-%d"),
            "hora": target_dt.strftime("%H"),
            "min": target_dt.strftime("%M"),
            "disabled": target_dt > now_utc_clean,
        }

    prev_1h = make_step_info(datetime.timedelta(hours=-1))
    next_1h = make_step_info(datetime.timedelta(hours=1))
    prev_30m = make_step_info(datetime.timedelta(minutes=-30))
    next_30m = make_step_info(datetime.timedelta(minutes=30))

    synop_hours = [f"{h:02d}" for h in range(0, now_utc.hour + 1, 3)]

    source_url = get_ogimet_static_url(mode, layer, ano, mes, day, selected_hora, selected_min)
    is_latest_synop = (selected_date == today_utc_str) and (selected_hora == latest_synop_hora)

    return render_template_string(
        HTML_TEMPLATE,
        mode=mode,
        layer=layer,
        layers=LAYER_CONFIG,
        now_local=now_local.strftime("%Y-%m-%d %H:%M"),
        now_utc=now_utc.strftime("%Y-%m-%d %H:%M"),
        today_utc_str=today_utc_str,
        latest_synop_hora=latest_synop_hora,
        selected_date=selected_date,
        selected_hora=selected_hora,
        selected_min=selected_min,
        prev_1h=prev_1h,
        next_1h=next_1h,
        prev_30m=prev_30m,
        next_30m=next_30m,
        ano=ano,
        mes=mes,
        day=day,
        synop_hours=synop_hours,
        source_url=source_url,
        metar_nav_url=OGIMET_NAV_METAR_URL,
        is_latest_synop=is_latest_synop,
        cache_bust=int(time.time()),
    )


@app.route("/map_image")
def map_image():
    mode = request.args.get("mode", "synop").lower()
    layer = request.args.get("layer", "Sg")
    ano = request.args.get("ano")
    mes = request.args.get("mes")
    day = request.args.get("day")
    hora = request.args.get("hora")
    minute = request.args.get("min", "00")

    page_url = get_ogimet_static_url(mode, layer, ano, mes, day, hora, minute)
    session = requests.Session()
    session.headers.update(HEADERS)

    try:
        img_url = None
        for _ in range(2):
            resp = session.get(page_url, timeout=25)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")
            img_url = find_map_img_url(soup, page_url)
            if img_url:
                break
            time.sleep(1.5)

        if not img_url:
            return Response("Карта не найдена в HTML-ответе OGIMET.", status=404)

        img_resp = session.get(img_url, headers={"Referer": page_url}, timeout=25)
        img_resp.raise_for_status()

        content_type = img_resp.headers.get("Content-Type", "")
        if not content_type.startswith("image/"):
            return Response("OGIMET вернул не изображение.", status=502)

        return Response(img_resp.content, mimetype=content_type)

    except requests.RequestException as e:
        return Response(f"Ошибка при обращении к OGIMET: {e}", status=502)


if __name__ == "__main__":
    app.run(debug=False)