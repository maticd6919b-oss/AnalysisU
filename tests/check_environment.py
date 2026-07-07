#!/usr/bin/env python3
"""
Скрипт проверки окружения для проекта анализа гиростабилизатора.
Проверяет наличие необходимых библиотек и их версии.
"""
import sys
import subprocess
import pkg_resources

REQUIRED_PACKAGES = [
    ('PyQt5', '5.15.0'),
    ('pyqtgraph', '0.12.0'),
    ('numpy', '1.21.0'),
    ('scipy', '1.7.0'),
]

OPTIONAL_PACKAGES = [
    ('pytest', '7.0.0'),
    ('sphinx', '5.0.0'),
    ('matplotlib', '3.5.0'),
    ('pandas', '1.4.0'),
]

def check_package(package_name, min_version):
    """Проверяет, установлен ли пакет с минимальной версией."""
    try:
        version = pkg_resources.get_distribution(package_name).version
        if pkg_resources.parse_version(version) >= pkg_resources.parse_version(min_version):
            return True, version
        else:
            return False, f"{version} (требуется >= {min_version})"
    except pkg_resources.DistributionNotFound:
        return False, "не установлен"

def main():
    print("=" * 60)
    print("Проверка окружения для проекта анализа гиростабилизатора")
    print("=" * 60)
    
    print(f"Python версия: {sys.version}")
    print(f"Платформа: {sys.platform}")
    print()
    
    print("Обязательные пакеты:")
    print("-" * 40)
    
    all_ok = True
    for package_name, min_version in REQUIRED_PACKAGES:
        ok, version = check_package(package_name, min_version)
        status = "✅" if ok else "❌"
        print(f"{status} {package_name:20} {version}")
        if not ok:
            all_ok = False
    
    print()
    print("Опциональные пакеты:")
    print("-" * 40)
    
    for package_name, min_version in OPTIONAL_PACKAGES:
        ok, version = check_package(package_name, min_version)
        status = "✓" if ok else "✗"
        print(f"{status} {package_name:20} {version}")
    
    print()
    print("Проверка импортов:")
    print("-" * 40)
    
    # Попытка импортировать ключевые модули
    imports_to_test = [
        ('PyQt5.QtWidgets', 'GUI framework'),
        ('pyqtgraph', 'Plotting library'),
        ('numpy', 'Numerical computations'),
        ('scipy.signal', 'Signal processing'),
    ]
    
    for module, description in imports_to_test:
        try:
            __import__(module.split('.')[0])
            print(f"✅ {module:25} {description}")
        except ImportError as e:
            print(f"❌ {module:25} Ошибка импорта: {e}")
            all_ok = False
    
    print()
    print("=" * 60)
    
    if all_ok:
        print("✅ Все обязательные пакеты установлены корректно.")
        print("   Вы можете запустить приложение командой: python main.py")
        
        # Предложение запустить тестовый GUI
        response = input("\nЗапустить тестовое окно приложения? (y/n): ")
        if response.lower() == 'y':
            try:
                from PyQt5.QtWidgets import QApplication, QLabel, QWidget, QVBoxLayout
                from PyQt5.QtCore import Qt
                import sys as sys2
                
                app = QApplication(sys2.argv)
                window = QWidget()
                window.setWindowTitle("Тест окружения")
                layout = QVBoxLayout()
                label = QLabel("✅ Окружение работает корректно!\n\n"
                              "PyQt5: OK\n"
                              "pyqtgraph: OK\n"
                              "numpy: OK\n"
                              "scipy: OK\n\n"
                              "Закройте это окно для продолжения.")
                label.setAlignment(Qt.AlignCenter)
                layout.addWidget(label)
                window.setLayout(layout)
                window.resize(400, 200)
                window.show()
                app.exec_()
            except Exception as e:
                print(f"Ошибка при запуске тестового GUI: {e}")
    else:
        print("❌ Обнаружены проблемы с окружением.")
        print("\nРекомендуемые действия:")
        print("1. Установите недостающие пакеты:")
        print("   pip install -r requirements-minimal.txt")
        print("2. Если возникают ошибки с SciPy, установите системные зависимости:")
        print("   Ubuntu/Debian: sudo apt-get install libblas-dev liblapack-dev gfortran")
        print("   macOS: brew install gcc openblas")
        print("3. Для PyQt5 на Linux: sudo apt-get install python3-pyqt5")
    
    print()
    return 0 if all_ok else 1

if __name__ == "__main__":
    sys.exit(main())