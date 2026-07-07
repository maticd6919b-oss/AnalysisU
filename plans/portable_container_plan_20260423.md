# План создания контейнерного приложения (portable-версии)

Дата: 2026-04-23

## 1. Цель

Создать систему сборки portable-контейнера для запуска GimbalAnalyze GUI на разных ОС (Linux, Windows, macOS) без необходимости установки Python и зависимостей.

## 2. Архитектура решения

### 2.1 Структура portable-пакета

```
GimbalAnalyze-Portable/
├── build.sh              # Скрипт сборки (Linux/macOS)
├── build.bat             # Скрипт сборки (Windows)
├── run.sh                # Запуск приложения (Linux/macOS)
├── run.bat               # Запуск приложения (Windows)
├── Dockerfile            # Docker-образ (опционально)
├── requirements.txt      # Зависимости Python
├── .venv/                # Виртуальное окружение (создаётся при сборке)
├── config/               # Конфигурации
├── gimbal_analyze/       # Исходный код анализа
├── klinlog_gui/          # Исходный код GUI
└── data/                 # Данные (логи, результаты)
```

### 2.2 Варианты реализации

#### Вариант A: venv + скрипты (рекомендуемый)
- Создаётся локальный `.venv` с Python и зависимостями
- Пользователю нужен только Python 3.9+ (или bundled Python)
- Кроссплатформенность через скрипты

#### Вариант B: Docker-контейнер
- Полная изоляция среды
- Требует установленного Docker
- Меньше контроля у пользователя

#### Вариант C: PyInstaller/Nuitka
- Полностью автономный бинарник
- Большой размер (~200-500 МБ)
- Сложнее отладка

**Рекомендация:** Вариант A как основной, Вариант B как опция для production.

## 3. План реализации

### Шаг 1. Подготовка зависимостей

**Файл:** `requirements.txt`

```txt
# GUI
PyQt5>=5.15.0
matplotlib>=3.5.0

# Анализ данных
pandas>=1.4.0
numpy>=1.21.0
scipy>=1.8.0

# Конфигурация
PyYAML>=6.0
jsonschema>=4.0.0

# Утилиты
pyqtgraph>=0.13.0  # Опционально, для быстрой визуализации
```

**Оценка:** 1 час

### Шаг 2. Создание build.sh (Linux/macOS)

```bash
#!/bin/bash
# build.sh - Сборка portable-версии для Linux/macOS

set -e

APP_NAME="GimbalAnalyze"
VENV_DIR=".venv"
PYTHON="${VENV_DIR}/bin/python"

echo "=== Сборка ${APP_NAME} Portable ==="

# Проверка Python
if ! command -v python3 &> /dev/null; then
    echo "Ошибка: Python3 не найден. Установите Python 3.9+"
    exit 1
fi

# Создание venv
echo "Создание виртуального окружения..."
python3 -m venv ${VENV_DIR}

# Активация и установка зависимостей
echo "Установка зависимостей..."
${PYTHON} -m pip install --upgrade pip
${PYTHON} -m pip install -r requirements.txt

# Проверка
echo "Проверка установки..."
${PYTHON} -c "import PyQt5; import pandas; import matplotlib; print('Все зависимости установлены')"

# Создание run.sh
cat > run.sh << 'EOF'
#!/bin/bash
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
${SCRIPT_DIR}/.venv/bin/python ${SCRIPT_DIR}/run_klinlog_gui.py "$@"
EOF
chmod +x run.sh

echo "=== Сборка завершена ==="
echo "Для запуска: ./run.sh"
```

**Оценка:** 2 часа

### Шаг 3. Создание build.bat (Windows)

```batch
@echo off
REM build.bat - Сборка portable-версии для Windows

setlocal
set APP_NAME=GimbalAnalyze
set VENV_DIR=.venv

echo === Сборка %APP_NAME% Portable ===

REM Проверка Python
where python >nul 2>nul
if %ERRORLEVEL% neq 0 (
    echo Ошибка: Python не найден. Установите Python 3.9+
    pause
    exit /b 1
)

REM Создание venv
echo Создание виртуального окружения...
python -m venv %VENV_DIR%

REM Активация и установка зависимостей
echo Установка зависимостей...
call %VENV_DIR%\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

REM Проверка
echo Проверка установки...
python -c "import PyQt5; import pandas; import matplotlib; print('Все зависимости установлены')"

REM Создание run.bat
(
echo @echo off
echo setlocal
echo set SCRIPT_DIR=%%~dp0
echo call %%SCRIPT_DIR%%\.venv\Scripts\activate.bat
echo python %%SCRIPT_DIR%%\run_klinlog_gui.py %%*
echo endlocal
) > run.bat

echo === Сборка завершена ===
echo Для запуска: run.bat
pause
```

**Оценка:** 2 часа

### Шаг 4. Создание Dockerfile (опционально)

```dockerfile
FROM python:3.11-slim

WORKDIR /app

# Установка системных зависимостей для PyQt5
RUN apt-get update && apt-get install -y \
    libgl1-mesa-glx \
    libxkbcommon-x11-0 \
    libxcb-icccm4 \
    libxcb-image0 \
    libxcb-keysyms1 \
    libxcb-randr0 \
    libxcb-render-util0 \
    libxcb-xinerama0 \
    libxcb-xfixes0 \
    && rm -rf /var/lib/apt/lists/*

# Копирование зависимостей
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Копирование приложения
COPY . .

# Запуск
CMD ["python", "run_klinlog_gui.py"]
```

**Оценка:** 2 часа

### Шаг 5. Тестирование на разных ОС

| ОС | Тест | Статус |
|---|---|---|
| Ubuntu 22.04 | build.sh + run.sh | ⏳ |
| Windows 10/11 | build.bat + run.bat | ⏳ |
| macOS 13+ | build.sh + run.sh | ⏳ |
| Docker | docker build + run | ⏳ |

**Оценка:** 4-6 часов

### Шаг 6. Документация

**Файл:** `PORTABLE.md`

```markdown
# GimbalAnalyze Portable

## Требования
- Python 3.9+ (для venv-варианта)
- ИЛИ Docker (для контейнерного варианта)

## Быстрый старт

### Linux/macOS
```bash
./build.sh
./run.sh
```

### Windows
```cmd
build.bat
run.bat
```

### Docker
```bash
docker build -t gimbal-analyze .
docker run -it --rm -v $(pwd)/data:/app/data gimbal-analyze
```

## Структура
- `build.sh/bat` — скрипты сборки
- `run.sh/bat` — скрипты запуска
- `.venv/` — виртуальное окружение (создаётся при сборке)
- `data/` — папка для логов и результатов
```

**Оценка:** 2 часа

## 4. Сводная оценка

| Шаг | Описание | Время |
|---|---|---|
| 1 | Подготовка requirements.txt | 1 ч |
| 2 | Создание build.sh | 2 ч |
| 3 | Создание build.bat | 2 ч |
| 4 | Создание Dockerfile | 2 ч |
| 5 | Тестирование на разных ОС | 4-6 ч |
| 6 | Документация | 2 ч |
| **Итого** | | **13-15 часов** |

## 5. Риски и митигация

| Риск | Вероятность | Влияние | Митигация |
|---|---|---|---|
| PyQt5 не устанавливается на некоторых ОС | Средняя | Высокое | Добавить fallback на PySide6 |
| Проблемы с GUI в Docker | Высокая | Среднее | Использовать X11 forwarding или VNC |
| Большой размер venv | Низкая | Низкое | Использовать --no-cache-dir |
| Проблемы с кодировкой Windows | Средняя | Среднее | Добавить UTF-8 в скрипты |

## 6. Критерий готовности

- [ ] `build.sh` работает на Ubuntu 22.04 и macOS 13+
- [ ] `build.bat` работает на Windows 10/11
- [ ] GUI запускается и загружает логи
- [ ] Все зависимости установлены без ошибок
- [ ] Документация написана

## 7. Связанные документы

- [`plans/architecture_priorities_and_bugfixes_20260423.md`](architecture_priorities_and_bugfixes_20260423.md)
- [`plans/preprod_assessment_critical_issues_20260420.md`](preprod_assessment_critical_issues_20260420.md)
