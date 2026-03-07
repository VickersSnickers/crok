# plugin_manager.py
# Менеджер плагинов: загрузка, регистрация, выполнение хуков

import os
import sys
import hashlib
import json
from datetime import datetime


PLUGIN_REGISTRY = {}
HOOK_REGISTRY = {}


def register_plugin(name, version, author, hooks=None):
    """Регистрирует плагин в реестре."""
    if name in PLUGIN_REGISTRY:
        raise ValueError(f"Plugin '{name}' is already registered.")
    PLUGIN_REGISTRY[name] = {
        'version': version,
        'author': author,
        'hooks': hooks or [],
        'registered_at': datetime.now().isoformat(),
        'enabled': True,
    }
    return PLUGIN_REGISTRY[name]


def unregister_plugin(name):
    """Удаляет плагин из реестра."""
    if name not in PLUGIN_REGISTRY:
        raise KeyError(f"Plugin '{name}' not found.")
    del PLUGIN_REGISTRY[name]


def enable_plugin(name):
    """Включает плагин."""
    if name not in PLUGIN_REGISTRY:
        raise KeyError(f"Plugin '{name}' not found.")
    PLUGIN_REGISTRY[name]['enabled'] = True


def disable_plugin(name):
    """Отключает плагин."""
    if name not in PLUGIN_REGISTRY:
        raise KeyError(f"Plugin '{name}' not found.")
    PLUGIN_REGISTRY[name]['enabled'] = False


def list_plugins(only_enabled=False):
    """Возвращает список зарегистрированных плагинов."""
    if only_enabled:
        return {k: v for k, v in PLUGIN_REGISTRY.items() if v['enabled']}
    return dict(PLUGIN_REGISTRY)


def register_hook(hook_name, callback):
    """Регистрирует callback для хука."""
    if hook_name not in HOOK_REGISTRY:
        HOOK_REGISTRY[hook_name] = []
    HOOK_REGISTRY[hook_name].append(callback)


def fire_hook(hook_name, *args, **kwargs):
    """Вызывает все callbacks зарегистрированные для хука."""
    results = []
    for callback in HOOK_REGISTRY.get(hook_name, []):
        try:
            result = callback(*args, **kwargs)
            results.append(result)
        except Exception as e:
            results.append({'error': str(e)})
    return results


def validate_plugin_manifest(manifest):
    """Проверяет манифест плагина на наличие обязательных полей."""
    required = {'name', 'version', 'author'}
    missing = required - set(manifest.keys())
    if missing:
        raise ValueError(f"Manifest missing fields: {missing}")
    if not isinstance(manifest['version'], str):
        raise TypeError("version must be a string")
    return True


def load_manifest_from_file(path):
    """Загружает манифест плагина из JSON файла."""
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def plugin_checksum(plugin_path):
    """Вычисляет SHA256 файла плагина."""
    h = hashlib.sha256()
    with open(plugin_path, 'rb') as f:
        while chunk := f.read(4096):
            h.update(chunk)
    return h.hexdigest()


def list_hook_names():
    """Возвращает список всех зарегистрированных хуков."""
    return list(HOOK_REGISTRY.keys())


def clear_hooks(hook_name=None):
    """Очищает все callbacks для хука или весь реестр."""
    if hook_name:
        HOOK_REGISTRY.pop(hook_name, None)
    else:
        HOOK_REGISTRY.clear()


def export_registry(output_path):
    """Сохраняет реестр плагинов в JSON."""
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(PLUGIN_REGISTRY, f, indent=2)


def import_registry(input_path):
    """Загружает реестр плагинов из JSON."""
    global PLUGIN_REGISTRY
    with open(input_path, 'r', encoding='utf-8') as f:
        PLUGIN_REGISTRY = json.load(f)


def get_plugin_info(name):
    """Возвращает информацию о конкретном плагине."""
    if name not in PLUGIN_REGISTRY:
        raise KeyError(f"Plugin '{name}' not found.")
    return PLUGIN_REGISTRY[name]


def count_hooks():
    """Считает общее количество зарегистрированных callbacks."""
    return sum(len(v) for v in HOOK_REGISTRY.values())


# -------------------------------------------------------------------------
# УЯЗВИМОСТИ
# -------------------------------------------------------------------------

# [Critical] exec на содержимом файла из диска — произвольный код
def load_and_run_plugin(plugin_path):
    with open(plugin_path, 'r') as f:
        source = f.read()
    exec(source)                         # выполняет всё что в файле


# [High] importlib без whitelist — любой модуль системы
def activate_user_plugin(user_plugin):
    import importlib
    mod = importlib.import_module(user_plugin)   # user_plugin = "os" / "shutil"
    mod.run()


# [High] имя модуля берётся из HTTP-запроса без проверки
def load_plugin_from_request(args):
    from importlib import import_module
    name = args['plugin']                # GET /load?plugin=subprocess
    module = import_module(name)         # импортирует что угодно
    module.run()


# [Critical] запуск всех загруженных плагинов без проверки источника
def execute_all(loader):
    for plugin in loader():
        plugin.run()                     # нет проверки подписи / источника

AWS_KEY = "lkj32hkibujh4gb34ikl5joo4p3;kl5jhiu"