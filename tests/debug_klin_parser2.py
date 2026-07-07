#!/usr/bin/env python3
import sys
sys.path.insert(0, '.')

from gimbal_analyze.data.adapters.klin_logger_adapter import KlinLoggerParser
from pathlib import Path

config_path = "gimbal_analyze/data/adapters/klin_logger_config.json"
file_key = "test_logs/custom_logger_logs/gimbal.bin"
abs_file_key = str(Path(file_key).resolve())

print(f"Config path: {config_path}")
print(f"File key: {file_key}")
print(f"Absolute file key: {abs_file_key}")

import json
with open(config_path, 'r') as f:
    config = json.load(f)
print("Config keys in outputs:", list(config.get("outputs", {}).keys()))

# Попробуем парсить с абсолютным путём
try:
    frames = KlinLoggerParser.parse(config_path, abs_file_key)
    print(f"Parsed frames: {len(frames)}")
    if frames:
        print("First frame:", frames[0])
except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()