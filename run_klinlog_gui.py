"""
Скрипт для запуска модульного KlinLog GUI.
"""
import sys
import os
from pathlib import Path

# Добавляем текущую директорию в путь для импорта
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def main():
    """Запуск GUI."""
    print("🚀 Запуск модульного KlinLog GUI...")
    print("=" * 60)
    
    try:
        from klinlog_gui.main import main as gui_main
        
        print("✅ GUI модули загружены успешно")
        print("📊 Поддерживаемые категории полей KlinLog:")
        
        from klinlog_gui.utils import KLINLOG_DATA_GROUPS
        for category, fields in KLINLOG_DATA_GROUPS.items():
            print(f"   • {category}: {len(fields)} полей")
            if category in ['forcing', 'uav_data']:
                print(f"     Примеры: {fields[:2]}...")
        
        print("\n🎯 Особенности обновлённой системы:")
        print("   1. Исправленный KlinLogAdapterV2 с правильным масштабированием углов")
        print("   2. Поддержка форсинга как отдельной категории")
        print("   3. Поддержка данных БПЛА (UAV_ATTITUDE, UAV_VFR)")
        print("   4. Модульная структура GUI (файлы < 300 строк)")
        print("   5. Обновлённый DataAdapterFactory для автоматического выбора KlinLogAdapterV2")
        
        print("\n🖥️  Запуск GUI интерфейса...")
        print("   Окно GUI должно открыться через несколько секунд")
        print("   Для выхода закройте окно или нажмите Ctrl+C в терминале")
        print("=" * 60)
        
        # Запускаем GUI
        gui_main()
        
    except Exception as e:
        print(f"❌ Ошибка при запуске GUI: {e}")
        import traceback
        traceback.print_exc()
        
        print("\n🔧 Возможные решения:")
        print("   1. Убедитесь, что установлены все зависимости: pip install -r requirements.txt")
        print("   2. Проверьте наличие PyQt5: pip install PyQt5")
        print("   3. Убедитесь, что все модули GUI созданы")
        sys.exit(1)

if __name__ == "__main__":
    main()