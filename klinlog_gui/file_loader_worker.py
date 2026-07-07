from PyQt5.QtCore import QThread, pyqtSignal

class FileLoaderWorker(QThread):
    """Поток для загрузки данных файла в фоне."""
    finished = pyqtSignal(str, object)  # file_path, df

    def __init__(self, file_path, adapter):
        super().__init__()
        self.file_path = file_path
        self.adapter = adapter

    def run(self):
        try:
            df = self.adapter.load(self.file_path)
            self.finished.emit(self.file_path, df)
        except Exception as e:
            print(f"Ошибка загрузки файла {self.file_path}: {e}")
            self.finished.emit(self.file_path, None)
