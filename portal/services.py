"""Reuse exercise modules without changing cwd or generic import names."""
import builtins
from functools import lru_cache
from pathlib import Path
import sys
import tempfile
import threading
import types

ROOT = Path(__file__).resolve().parents[1]
_IMPORT_LOCK = threading.RLock()
_PARSER_LOCK = threading.Lock()


def module_globals(folder, name):
    path = ROOT / folder / (name + '.py')
    original_import = builtins.__import__
    def scoped_import(module_name, globals=None, locals=None, fromlist=(), level=0):
        if level == 0 and '.' not in module_name and (path.parent / (module_name + '.py')).is_file():
            return local_module(folder, module_name)
        return original_import(module_name, globals, locals, fromlist, level)
    return {'__file__': str(path), '__builtins__': dict(vars(builtins), __import__=scoped_import)}


@lru_cache(maxsize=None)
def local_module(folder, name):
    # This lock also prevents concurrent sessions observing half-loaded modules.
    with _IMPORT_LOCK:
        qualified = '_smartpack_' + folder.replace('-', '_') + '_' + name
        if qualified in sys.modules:
            return sys.modules[qualified]
        module = types.ModuleType(qualified)
        module.__dict__.update(module_globals(folder, name))
        sys.modules[qualified] = module
        try:
            exec(compile((ROOT / folder / (name + '.py')).read_text(encoding='utf-8-sig'), module.__file__, 'exec'), module.__dict__)
        except BaseException:
            sys.modules.pop(qualified, None)
            raise
        return module


def run_existing(folder):
    path = ROOT / folder / 'app.py'
    namespace = module_globals(folder, 'app')
    namespace['__name__'] = '__main__'
    exec(compile(path.read_text(encoding='utf-8-sig'), str(path), 'exec'), namespace)


def trip_exports(records):
    xml = local_module('XML-JSON', 'main')
    with tempfile.TemporaryDirectory(prefix='smartpack-export-') as directory:
        exports = {}
        for extension in ('json', 'xml'):
            target = Path(directory) / ('potovanja.' + extension)
            getattr(xml, 'izvozi_' + extension)(records, target)
            exports[extension] = target.read_bytes()
        return exports


def refresh_parser(contact):
    parser = local_module('Parser', 'parser')
    contact = contact.strip()
    if not contact or any(char.isspace() for char in contact) or not ('@' in contact or contact.startswith('https://')):
        raise parser.ParserError('Neveljaven kontakt. Vnesite e-poštni naslov ali URL, ki se začne s https://.')
    user_agent = f'SmartPackParser/1.0 ({contact}; educational TIDS HTML parser) python-requests'
    html = parser.download_html(user_agent)
    categories = parser.parse_packing_html(html)
    # Existing atomic writer uses a fixed .tmp filename, so serialize saves.
    with _PARSER_LOCK:
        return parser.save_json(categories)
