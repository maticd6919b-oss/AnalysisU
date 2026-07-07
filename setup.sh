#!/bin/bash
# Скрипт автоматической установки проекта анализа гиростабилизатора
# Использование: ./setup.sh [--minimal|--full|--test]

set -e  # Выход при ошибке

# Цвета для вывода
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

print_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Проверка Python
check_python() {
    if command -v python3 &>/dev/null; then
        PYTHON_CMD="python3"
    elif command -v python &>/dev/null; then
        PYTHON_CMD="python"
    else
        print_error "Python не найден. Установите Python 3.8 или выше."
        exit 1
    fi
    
    PYTHON_VERSION=$($PYTHON_CMD -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
    print_info "Найден Python $PYTHON_VERSION ($PYTHON_CMD)"
    
    # Проверка версии
    if $PYTHON_CMD -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)"; then
        print_info "Версия Python подходит (>= 3.8)"
    else
        print_error "Требуется Python 3.8 или выше. Текущая версия: $PYTHON_VERSION"
        exit 1
    fi
}

# Проверка pip
check_pip() {
    if $PYTHON_CMD -m pip --version &>/dev/null; then
        print_info "pip доступен"
    else
        print_warn "pip не найден. Установка pip..."
        curl -sSL https://bootstrap.pypa.io/get-pip.py | $PYTHON_CMD
    fi
}

# Создание виртуального окружения
create_venv() {
    if [ ! -d ".venv" ]; then
        print_info "Создание виртуального окружения..."
        $PYTHON_CMD -m venv .venv
        
        if [ -f ".venv/bin/activate" ]; then
            VENV_ACTIVATE=".venv/bin/activate"
        elif [ -f ".venv/Scripts/activate" ]; then
            VENV_ACTIVATE=".venv/Scripts/activate"
        else
            print_error "Не удалось найти скрипт активации виртуального окружения"
            exit 1
        fi
    else
        print_info "Виртуальное окружение уже существует"
    fi
}

# Активация виртуального окружения
activate_venv() {
    if [ -n "$VENV_ACTIVATE" ]; then
        source "$VENV_ACTIVATE"
        print_info "Виртуальное окружение активировано"
    fi
}

# Установка зависимостей
install_deps() {
    local mode=$1
    
    case $mode in
        minimal)
            REQUIREMENTS_FILE="requirements-minimal.txt"
            print_info "Установка минимальных зависимостей..."
            ;;
        full)
            REQUIREMENTS_FILE="requirements.txt"
            print_info "Установка всех зависимостей (включая инструменты разработки)..."
            ;;
        *)
            print_error "Неизвестный режим: $mode"
            exit 1
            ;;
    esac
    
    if [ ! -f "$REQUIREMENTS_FILE" ]; then
        print_error "Файл $REQUIREMENTS_FILE не найден"
        exit 1
    fi
    
    pip install --upgrade pip
    pip install -r "$REQUIREMENTS_FILE"
    
    if [ $? -eq 0 ]; then
        print_info "Зависимости успешно установлены"
    else
        print_error "Ошибка при установке зависимостей"
        exit 1
    fi
}

# Проверка установки
verify_installation() {
    print_info "Проверка установки..."
    
    # Проверка основных пакетов
    $PYTHON_CMD -c "import PyQt5, pyqtgraph, numpy, scipy, pandas, yaml, matplotlib" 2>/dev/null
    if [ $? -eq 0 ]; then
        print_info "Основные пакеты импортируются успешно"
    else
        print_error "Ошибка импорта основных пакетов"
        exit 1
    fi
    
    # Проверка структуры проекта
    if [ -f "main.py" ]; then
        print_info "Главный файл main.py найден"
    else
        print_warn "Файл main.py не найден"
    fi
    
    if [ -d "gimbal_analyze" ]; then
        print_info "Пакет gimbal_analyze найден"
    else
        print_warn "Пакет gimbal_analyze не найден"
    fi
}

# Запуск тестов
run_tests() {
    if command -v pytest &>/dev/null; then
        print_info "Запуск тестов..."
        pytest gimbal_analyze/tests/ -v
    else
        print_warn "pytest не найден, пропуск тестов"
    fi
}

# Основная функция
main() {
    echo -e "${GREEN}========================================${NC}"
    echo -e "${GREEN}  Установка проекта анализа гиростабилизатора  ${NC}"
    echo -e "${GREEN}========================================${NC}"
    
    MODE="minimal"
    RUN_TESTS=false
    
    # Парсинг аргументов
    while [[ $# -gt 0 ]]; do
        case $1 in
            --minimal)
                MODE="minimal"
                shift
                ;;
            --full)
                MODE="full"
                shift
                ;;
            --test)
                RUN_TESTS=true
                shift
                ;;
            *)
                print_warn "Неизвестный аргумент: $1"
                shift
                ;;
        esac
    done
    
    print_info "Режим установки: $MODE"
    
    # Выполнение шагов
    check_python
    check_pip
    create_venv
    activate_venv
    install_deps "$MODE"
    verify_installation
    
    if [ "$RUN_TESTS" = true ]; then
        run_tests
    fi
    
    echo -e "${GREEN}========================================${NC}"
    print_info "Установка завершена успешно!"
    echo ""
    print_info "Для запуска приложения выполните:"
    echo "  source .venv/bin/activate  # Активация окружения (Linux/macOS)"
    echo "  .venv\\Scripts\\activate     # Активация окружения (Windows)"
    echo "  python main.py             # Запуск GUI"
    echo ""
    print_info "Для проверки окружения: python check_environment.py"
    echo -e "${GREEN}========================================${NC}"
}

# Запуск основной функции
main "$@"