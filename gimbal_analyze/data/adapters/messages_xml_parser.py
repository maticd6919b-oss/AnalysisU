"""
Парсер конфигурации messages.xml для бинарных логов САУ Клин.
"""
import xml.etree.ElementTree as ET
from typing import Dict, List, Any, Optional, Tuple
import struct
import logging

logger = logging.getLogger(__name__)


class FieldDefinition:
    """Определение поля в сообщении."""
    
    def __init__(self, name: str, field_type: str, scale: float = 1.0, 
                 offset: float = 0.0, units: str = "", value: Any = None,
                 length: Optional[int] = None, length_from: Optional[str] = None):
        self.name = name
        self.type = field_type
        self.scale = scale
        self.offset = offset
        self.units = units
        self.default_value = value
        self.length = length
        self.length_from = length_from
        
        # Определяем размер в байтах
        self.size_bytes = self._get_type_size()
    
    def _get_type_size(self) -> int:
        """Возвращает размер типа в байтах."""
        type_sizes = {
            'uint8': 1,
            'int8': 1,
            'uint16': 2,
            'int16': 2,
            'uint32': 4,
            'int32': 4,
            'uint64': 8,
            'int64': 8,
            'float': 4,
            'double': 8,
            'bool': 1,
        }
        return type_sizes.get(self.type, 0)
    
    def parse_value(self, raw_bytes: bytes, offset: int = 0) -> Any:
        """Парсит значение из сырых байтов."""
        if self.type == 'uint8':
            return struct.unpack_from('<B', raw_bytes, offset)[0]
        elif self.type == 'int8':
            return struct.unpack_from('<b', raw_bytes, offset)[0]
        elif self.type == 'uint16':
            return struct.unpack_from('<H', raw_bytes, offset)[0]
        elif self.type == 'int16':
            return struct.unpack_from('<h', raw_bytes, offset)[0]
        elif self.type == 'uint32':
            return struct.unpack_from('<I', raw_bytes, offset)[0]
        elif self.type == 'int32':
            return struct.unpack_from('<i', raw_bytes, offset)[0]
        elif self.type == 'uint64':
            return struct.unpack_from('<Q', raw_bytes, offset)[0]
        elif self.type == 'int64':
            return struct.unpack_from('<q', raw_bytes, offset)[0]
        elif self.type == 'float':
            return struct.unpack_from('<f', raw_bytes, offset)[0]
        elif self.type == 'double':
            return struct.unpack_from('<d', raw_bytes, offset)[0]
        elif self.type == 'bool':
            return bool(struct.unpack_from('<B', raw_bytes, offset)[0])
        elif self.type == 'bytes':
            # Для полей типа bytes возвращаем None или пустой список
            # так как они не содержат полезных числовых данных
            if self.length:
                # Возвращаем список байтов указанной длины
                return list(raw_bytes[offset:offset + self.length])
            else:
                return None
        else:
            raise ValueError(f"Неизвестный тип поля: {self.type}")
    
    def apply_conversion(self, raw_value: Any) -> Any:
        """Применяет масштабирование и смещение к сырому значению."""
        if raw_value is None:
            return None
        
        # Для полей типа bytes не применяем масштабирование
        if self.type == 'bytes':
            return raw_value  # Возвращаем как есть (None или список байтов)
        
        # Применяем scale и offset
        converted = raw_value * self.scale + self.offset
        
        # Для целых типов округляем
        if self.type in ['uint8', 'int8', 'uint16', 'int16', 'uint32', 'int32', 'uint64', 'int64']:
            converted = int(converted)
        
        return converted
    
    def __repr__(self):
        return f"FieldDefinition(name={self.name}, type={self.type}, scale={self.scale}, units={self.units})"


class MessageDefinition:
    """Определение сообщения."""
    
    def __init__(self, message_id: int, name: str):
        self.id = message_id
        self.name = name
        self.fields: List[FieldDefinition] = []
        self.total_size = 0
    
    def add_field(self, field: FieldDefinition):
        """Добавляет поле в сообщение."""
        self.fields.append(field)
        self.total_size += field.size_bytes
    
    def parse_payload(self, payload_bytes: bytes) -> Dict[str, Any]:
        """Парсит payload сообщения в словарь значений."""
        if len(payload_bytes) < self.total_size:
            logger.warning(f"Payload слишком короткий для сообщения {self.name}: "
                          f"ожидалось {self.total_size}, получено {len(payload_bytes)}")
            return {}
        
        result = {}
        offset = 0
        for field in self.fields:
            try:
                raw_value = field.parse_value(payload_bytes, offset)
                converted_value = field.apply_conversion(raw_value)
                result[field.name] = converted_value
            except Exception as e:
                logger.error(f"Ошибка парсинга поля {field.name}: {e}")
                result[field.name] = None
            
            offset += field.size_bytes
        
        return result
    
    def __repr__(self):
        return f"MessageDefinition(id={self.id}, name={self.name}, fields={len(self.fields)}, size={self.total_size})"


class MessagesXmlParser:
    """Парсер конфигурации messages.xml."""
    
    def __init__(self, xml_path: str):
        self.xml_path = xml_path
        self.messages: Dict[int, MessageDefinition] = {}
        self.header_message: Optional[MessageDefinition] = None
        self.validation_errors: List[str] = []
        self.validation_warnings: List[str] = []
        self._parse_xml()
    
    def validate_xml_structure(self) -> Tuple[bool, List[str]]:
        """
        Валидация структуры messages.xml с гибкими правилами.
        
        Returns:
            (is_valid, errors) - кортеж с флагом валидности и списком ошибок
        """
        errors = []
        
        try:
            tree = ET.parse(self.xml_path)
            root = tree.getroot()
            
            # Проверяем наличие корневого элемента (гибкая проверка)
            valid_root_tags = ['messages', 'MessagesStructs']
            if root.tag not in valid_root_tags:
                errors.append(f"Неправильный корневой элемент: ожидается {valid_root_tags}, найдено '{root.tag}'")
            
            # Проверяем наличие заголовочного сообщения (без id)
            if self.header_message is None:
                errors.append("Отсутствует заголовочное сообщение (без id) в messages.xml")
            
            # Проверяем наличие сообщений с ID
            if len(self.messages) == 0:
                errors.append("Отсутствуют сообщения с ID в messages.xml")
            
            # Проверяем уникальность имен полей
            field_names = set()
            for message in self.messages.values():
                for field in message.fields:
                    if field.name in field_names:
                        errors.append(f"Дублирующееся имя поля '{field.name}' в сообщении {message.name}")
                    field_names.add(field.name)
            
            # Проверяем сообщения на наличие полей
            for msg_id, message in self.messages.items():
                if len(message.fields) == 0:
                    errors.append(f"Сообщение {message.name} (ID: {msg_id}) не содержит полей")
                
                # Проверяем, что хотя бы одно поле имеет числовой тип
                numeric_fields = [f for f in message.fields if f.type in ['uint8', 'int8', 'uint16', 'int16', 'uint32', 'int32', 'uint64', 'int64', 'float', 'double']]
                bool_fields = [f for f in message.fields if f.type == 'bool']
                
                if len(numeric_fields) == 0 and len(bool_fields) == 0:
                    errors.append(f"Сообщение {message.name} (ID: {msg_id}) не содержит числовых или булевых полей")
                elif len(numeric_fields) == 0:
                    self.validation_warnings.append(f"Сообщение {message.name} (ID: {msg_id}) содержит только булевы поля")
            
            # Проверяем размерность сообщений
            for msg_id, message in self.messages.items():
                if message.total_size == 0:
                    errors.append(f"Сообщение {message.name} (ID: {msg_id}) имеет нулевой размер")
            
            return (len(errors) == 0, errors)
            
        except ET.ParseError as e:
            errors.append(f"Ошибка парсинга XML: {e}")
            return (False, errors)
        except Exception as e:
            errors.append(f"Непредвиденная ошибка при валидации: {e}")
            return (False, errors)
    
    def get_validation_report(self) -> Dict[str, Any]:
        """
        Получение отчета о валидации messages.xml.
        
        Returns:
            Словарь с информацией о валидации
        """
        is_valid, errors = self.validate_xml_structure()
        
        return {
            'xml_path': self.xml_path,
            'is_valid': is_valid,
            'validation_errors': errors,
            'validation_warnings': self.validation_warnings,
            'message_count': len(self.messages),
            'header_message': self.header_message.name if self.header_message else None,
            'field_count': sum(len(m.fields) for m in self.messages.values())
        }
    
    def get_validation_report(self) -> Dict[str, Any]:
        """
        Получение отчета о валидации messages.xml.
        
        Returns:
            Словарь с информацией о валидации
        """
        is_valid, errors = self.validate_xml_structure()
        
        return {
            'xml_path': self.xml_path,
            'is_valid': is_valid,
            'validation_errors': errors,
            'message_count': len(self.messages),
            'header_message': self.header_message.name if self.header_message else None,
            'field_count': sum(len(m.fields) for m in self.messages.values())
        }
    
    def _parse_xml(self):
        """Парсит XML файл и создаёт определения сообщений."""
        try:
            tree = ET.parse(self.xml_path)
            root = tree.getroot()
            
            # Парсим все message элементы
            for msg_elem in root.findall('message'):
                # Проверяем, является ли это заголовочным сообщением (без id)
                msg_id = msg_elem.get('id')
                msg_name = msg_elem.get('name', 'UNKNOWN')
                
                if msg_id is None:
                    # Это заголовочное сообщение (стартовый байт, id, размер, timestamp)
                    self.header_message = self._parse_message_element(msg_elem, 0, "HEADER")
                else:
                    # Обычное сообщение с ID
                    msg_id_int = int(msg_id)
                    message_def = self._parse_message_element(msg_elem, msg_id_int, msg_name)
                    self.messages[msg_id_int] = message_def
            
            logger.info(f"Загружено {len(self.messages)} сообщений из {self.xml_path}")
            if self.header_message:
                logger.info(f"Заголовочное сообщение: {self.header_message}")
            
        except Exception as e:
            logger.error(f"Ошибка парсинга XML {self.xml_path}: {e}")
            raise
    
    def _parse_message_element(self, msg_elem: ET.Element, msg_id: int, msg_name: str) -> MessageDefinition:
        """Парсит элемент message и создаёт определение сообщения."""
        message_def = MessageDefinition(msg_id, msg_name)
        
        for field_elem in msg_elem.findall('field'):
            name = field_elem.get('name')
            field_type = field_elem.get('type')
            units = field_elem.get('unit', '')
            scale = float(field_elem.get('scale', '1.0'))
            offset = float(field_elem.get('offset', '0.0'))
            value = field_elem.get('value')
            length = field_elem.get('length')
            length_from = field_elem.get('length_from')
            
            # Преобразуем value в соответствующий тип
            if value is not None:
                if field_type in ['uint8', 'int8', 'uint16', 'int16', 'uint32', 'int32', 'uint64', 'int64']:
                    value = int(value, 0) if '0x' in value else int(value)
                elif field_type in ['float', 'double']:
                    value = float(value)
                elif field_type == 'bool':
                    value = bool(int(value))
            
            # Обрабатываем length
            length_int = None
            if length is not None:
                length_int = int(length)
            
            field_def = FieldDefinition(
                name=name,
                field_type=field_type,
                scale=scale,
                offset=offset,
                units=units,
                value=value,
                length=length_int,
                length_from=length_from
            )
            
            message_def.add_field(field_def)
        
        return message_def
    
    def get_message(self, message_id: int) -> Optional[MessageDefinition]:
        """Возвращает определение сообщения по ID."""
        return self.messages.get(message_id)
    
    def get_all_messages(self) -> Dict[int, MessageDefinition]:
        """Возвращает все определения сообщений."""
        return self.messages.copy()
    
    def get_header_message(self) -> Optional[MessageDefinition]:
        """Возвращает определение заголовочного сообщения."""
        return self.header_message
    
    def validate_payload_size(self, message_id: int, payload_size: int) -> bool:
        """Проверяет, соответствует ли размер payload ожидаемому."""
        message = self.get_message(message_id)
        if message is None:
            return False
        
        return payload_size == message.total_size
    
    def get_fields(self) -> List[str]:
        """Возвращает список всех уникальных имён полей из всех сообщений."""
        fields = set()
        for message in self.messages.values():
            for field in message.fields:
                fields.add(field.name)
        return sorted(list(fields))
    
    @property
    def fields(self) -> List[str]:
        """Свойство для обратной совместимости, возвращает список полей."""
        return self.get_fields()


class BinaryLogParser:
    """Парсер бинарного лога на основе messages.xml."""
    
    START_BYTE = 0x3E  # Стартовый байт сообщения
    
    def __init__(self, xml_path: str):
        self.xml_parser = MessagesXmlParser(xml_path)
        self.header_def = self.xml_parser.get_header_message()
        
        if self.header_def is None:
            raise ValueError("В messages.xml отсутствует заголовочное сообщение")
    
    def parse_file(self, filepath: str) -> List[Dict[str, Any]]:
        """Парсит бинарный файл и возвращает список распарсенных сообщений."""
        messages = []
        
        try:
            with open(filepath, 'rb') as f:
                buffer = b""
                chunk_size = 4096
                
                while True:
                    chunk = f.read(chunk_size)
                    if not chunk:
                        break
                    
                    buffer += chunk
                    buffer, parsed = self._parse_buffer(buffer)
                    messages.extend(parsed)
                
                # Обрабатываем оставшийся буфер
                if buffer:
                    logger.warning(f"Осталось {len(buffer)} непрочитанных байт в буфере")
            
            logger.info(f"Распаршено {len(messages)} сообщений из {filepath}")
            return messages
            
        except Exception as e:
            logger.error(f"Ошибка парсинга файла {filepath}: {e}")
            raise
    
    def _parse_buffer(self, buffer: bytes) -> Tuple[bytes, List[Dict[str, Any]]]:
        """Парсит буфер, возвращает оставшийся буфер и список распарсенных сообщений."""
        messages = []
        offset = 0
        
        while offset < len(buffer):
            # Ищем стартовый байт
            start_pos = buffer.find(self.START_BYTE.to_bytes(1, 'little'), offset)
            if start_pos == -1:
                # Стартовый байт не найден, обрезаем буфер
                return b"", messages
            
            # Проверяем, что после стартового байта достаточно данных для заголовка
            if start_pos + self.header_def.total_size > len(buffer):
                # Недостаточно данных, оставляем в буфере
                return buffer[start_pos:], messages
            
            # Парсим заголовок
            header_data = {}
            header_offset = start_pos
            for field in self.header_def.fields:
                try:
                    raw_value = field.parse_value(buffer, header_offset)
                    converted_value = field.apply_conversion(raw_value)
                    header_data[field.name] = converted_value
                except Exception as e:
                    logger.error(f"Ошибка парсинга заголовочного поля {field.name}: {e}")
                    break
                
                header_offset += field.size_bytes
            
            # Извлекаем поля заголовка
            message_id = header_data.get('id')
            payload_size = header_data.get('payload_size')
            timestamp = header_data.get('timestamp')
            
            if message_id is None or payload_size is None:
                logger.warning("Не удалось извлечь id или payload_size из заголовка")
                offset = start_pos + 1
                continue
            
            # Проверяем, что после заголовка достаточно данных для payload
            payload_start = header_offset
            payload_end = payload_start + payload_size
            
            if payload_end > len(buffer):
                # Недостаточно данных для payload, оставляем в буфере
                return buffer[start_pos:], messages
            
            # Извлекаем payload
            payload_bytes = buffer[payload_start:payload_end]
            
            # Парсим payload
            message_def = self.xml_parser.get_message(message_id)
            if message_def is None:
                logger.warning(f"Неизвестный ID сообщения: {message_id}")
                payload_data = {}
            else:
                payload_data = message_def.parse_payload(payload_bytes)
            
            # Собираем полное сообщение
            full_message = {
                'timestamp': timestamp,
                'message_id': message_id,
                'message_name': message_def.name if message_def else f"UNKNOWN_{message_id}",
                'header': header_data,
                'payload': payload_data
            }
            
            messages.append(full_message)
            
            # Перемещаем offset за текущее сообщение
            offset = payload_end
        
        # Возвращаем пустой буфер (весь обработан) и сообщения
        return b"", messages
    
    def messages_to_dataframe(self, messages: List[Dict[str, Any]]) -> 'pd.DataFrame':
        """Преобразует список сообщений в pandas DataFrame."""
        import pandas as pd
        
        rows = []
        for msg in messages:
            row = {
                'timestamp': msg['timestamp'],
                'message_id': msg['message_id'],
                'message_name': msg['message_name']
            }
            
            # Добавляем поля payload
            for key, value in msg['payload'].items():
                row[key] = value
            
            rows.append(row)
        
        df = pd.DataFrame(rows)
        
        # Сортируем по timestamp
        if 'timestamp' in df.columns:
            df = df.sort_values('timestamp').reset_index(drop=True)
        
        return df