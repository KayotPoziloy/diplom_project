# EEG Meditation Neurofeedback

Desktop-приложение для демонстрации сеанса медитации с биологической обратной связью по ЭЭГ. Проект реализован как proof-of-concept для дипломной работы: приложение получает поток ЭЭГ через LSL, обрабатывает окна сигнала, рассчитывает простые спектральные признаки, формирует управляющий сигнал и изменяет громкость звукового маяка.

Приложение не делает медицинских выводов и не предназначено для диагностики.

## Назначение

Цель приложения - показать минимальный полный цикл neurofeedback-сеанса:

1. поиск и выбор EEG LSL-потока;
2. подключение к потоку и получение данных ЭЭГ;
3. оконная обработка сигнала в реальном времени;
4. фильтрация и контроль артефактов;
5. расчет признаков theta, alpha, beta, alpha/beta, theta/alpha;
6. расчет индивидуального baseline по чистым окнам;
7. адаптивное обновление baseline;
8. расчет `control_signal`;
9. управление громкостью звукового маяка;
10. запись CSV-лога сеанса.

## Архитектура модулей

```text
app/
  main.py                  точка входа PySide6-приложения
  config.py                общие параметры приложения
  gui/main_window.py       GUI и пользовательский сценарий
  lsl/stream_discovery.py  поиск LSL-потоков
  lsl/eeg_receiver.py      подключение к LSL и кольцевой буфер ЭЭГ
  processing/filters.py    notch + bandpass фильтрация
  processing/artifacts.py  контроль артефактов
  processing/features.py   спектральные признаки по Welch
  processing/baseline.py   AdaptiveBaseline
  processing/controller.py расчет control_signal
  audio/beacon.py          звуковой маяк через sounddevice
  session/session_manager.py управление стадиями сеанса
  session/logger.py        CSV-логирование
tools/
  synthetic_lsl_stream.py  тестовый EEG LSL-поток
  check_synthetic_mode.py  автоматическая проверка тестового режима
tests/                     unit-тесты
```

### GUI

Модуль `app/gui/main_window.py` реализует главное окно приложения. В окне доступны:

- поиск LSL-потоков;
- выбор потока;
- подключение;
- отображение имени потока, частоты дискретизации, числа каналов и названий каналов;
- запуск и остановка сеанса;
- текущий этап сеанса;
- таймер;
- artifact status;
- baseline ready;
- `control_signal`;
- `sound_volume`;
- путь к CSV-логу;
- простые индикаторы качества сигнала, управляющего сигнала, громкости и численные значения theta/alpha/beta.

Поиск LSL, подключение, прием данных и обновление сеанса вынесены из основного GUI-потока с помощью `QThread`, `QTimer` и фонового receiver-потока, чтобы интерфейс не блокировался.

### LSL Receiver

`app/lsl/stream_discovery.py` использует `pylsl` для поиска доступных потоков. Для каждого потока возвращаются:

- `name`;
- `type`;
- `channel_count`;
- `nominal_srate`;
- `source_id`;
- `uid`.

`app/lsl/eeg_receiver.py` подключается к выбранному LSL-потоку, получает sample rate и названия каналов, читает данные в отдельном потоке и хранит их в кольцевом буфере. Метод `get_latest_window(window_seconds)` возвращает последнее окно данных в формате `(samples, channels)`.

### Processing Pipeline

Основной цикл обработки находится в `app/session/session_manager.py`. На каждом шаге:

1. берется последнее окно ЭЭГ;
2. применяется `preprocess_window`;
3. выполняется контроль артефактов;
4. рассчитываются спектральные признаки;
5. признаки используются для baseline или сравниваются с baseline;
6. рассчитывается управляющий сигнал;
7. обновляется громкость звукового маяка;
8. строка записывается в CSV.

Окно обработки по умолчанию - 2 секунды, шаг - 0.5 секунды.

### Artifact Detector

`app/processing/artifacts.py` содержит `ArtifactDetector`. Проверяются:

- максимальная абсолютная амплитуда;
- максимальный скачок между соседними отсчетами;
- стандартное отклонение.

Артефактные окна не используются для обновления baseline.

### Adaptive Baseline

`app/processing/baseline.py` содержит `AdaptiveBaseline`. Во время калибровки baseline считается по чистым окнам. После калибровки baseline может медленно обновляться через EWMA:

```text
B_new = (1 - alpha) * B_old + alpha * current_value
```

### Controller

`app/processing/controller.py` содержит `NeurofeedbackController`. Он получает признаки и сравнение с baseline, затем формирует `control_signal` в диапазоне `0..1`.

В proof-of-concept используется простая логика:

- alpha выше baseline - положительный вклад;
- умеренное увеличение theta - положительный вклад;
- beta выше baseline - отрицательный вклад;
- alpha/beta выше baseline - положительный вклад.

Затем сигнал сглаживается через EWMA. При артефакте контроллер не делает резкого скачка и возвращает предыдущий сглаженный сигнал.

### Audio Beacon

`app/audio/beacon.py` реализует мягкий непрерывный звуковой маяк через `sounddevice`. Громкость управляется значением `sound_volume` от `0` до `1`. Если аудиоустройство недоступно, приложение не падает: ошибка логируется, а сеанс продолжается без звука.

### Logger

`app/session/logger.py` сохраняет CSV-лог каждого сеанса в папку `sessions/`.

## Установка зависимостей

Команды выполняются из папки `eeg_meditation_app`.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Запуск приложения

```powershell
python -m app.main
```

## Запуск с OpenBCI GUI через LSL

1. Подключите устройство в OpenBCI GUI.
2. Включите публикацию данных через LSL.
3. Убедитесь, что тип LSL-потока указан как `EEG`.
4. Запустите приложение:

```powershell
python -m app.main
```

5. Нажмите `Найти LSL-потоки`.
6. Выберите EEG-поток.
7. Нажмите `Подключиться`.
8. Нажмите `Начать калибровку/сеанс`.

## Запуск без OpenBCI

Для проверки без устройства используется синтетический EEG LSL-поток `SyntheticEEG`.

Терминал 1:

```powershell
python tools/synthetic_lsl_stream.py
```

Терминал 2:

```powershell
python -m app.main
```

После запуска нажмите `Найти LSL-потоки`, выберите `SyntheticEEG`, подключитесь и начните сеанс.

Автоматическая проверка тестового режима:

```powershell
python tools/check_synthetic_mode.py
```

Эта команда сама запускает `SyntheticEEG`, проверяет LSL-поиск, подключение, калибровку, готовность baseline, появление признаков, изменение `control_signal` и `sound_volume`, а также создание CSV-файла.

## CSV-логи

Каждый сеанс сохраняется в отдельный файл:

```text
sessions/YYYY-MM-DD_HH-MM-SS_session.csv
```

Колонки CSV:

```text
timestamp_unix
timestamp_formatted
stage
sample_rate
channel_count
is_artifact
artifact_reasons
max_amplitude
max_jump
std
theta
alpha
beta
alpha_beta
theta_alpha
baseline_theta
baseline_alpha
baseline_beta
baseline_alpha_beta
baseline_theta_alpha
raw_score
control_signal
sound_volume
```

CSV позволяет восстановить ход сеанса: этап, наличие артефактов, рассчитанные признаки, baseline, управляющий сигнал и громкость звукового маяка.

## Тестирование

Короткая команда:

```powershell
pytest
```

Также можно запустить:

```powershell
python -m pytest
```

Тесты покрывают фильтрацию, контроль артефактов, расчет признаков, baseline, controller, logger, receiver и session manager.

## Основные команды

```powershell
pip install -r requirements.txt
python tools/synthetic_lsl_stream.py
python -m app.main
pytest
```

## Ограничения

- Приложение не является медицинским изделием.
- Рассчитываемые признаки ЭЭГ не являются диагнозом и не должны использоваться для медицинской интерпретации.
- Реализация является proof-of-concept для дипломной работы.
- Сигнальная обработка и управляющая логика сделаны простыми и прозрачными, чтобы их можно было описать и продемонстрировать в рамках диплома.
- Для реального использования потребуются дополнительные проверки качества сигнала, валидация алгоритмов, UX-доработки и тестирование на целевом оборудовании.
