"""Root recovery check. Redirect only output destinations; preserve reviewed files."""
import hashlib
import importlib.util
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEST = Path.home() / 'AppData/Local/Temp/codex-collection-workflow/M4_dsh_recovery/verify'


def module(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / filename)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    result = {'record_type': 'root environment recovery check, not independent review',
              'at': datetime.now(timezone(timedelta(hours=8))).isoformat(timespec='seconds'),
              'output_redirection': 'Reviewed functions imported unchanged; only OUT/OUT_DIR point to owned Temp',
              'checks': []}
    for label, filename, function in [
        ('verify', 'scripts/smoke/m4_install_views.py', 'cmd_verify'),
        ('crosscheck', 'scripts/smoke/m4_oracle_crosscheck.py', 'main'),
    ]:
        try:
            value = module('root_recovery_' + label, filename)
            value.OUT_DIR = DEST
            value.OUT = DEST / 'm4_oracle_crosscheck.json'
            code = getattr(value, function)()
            result['checks'].append({'name': label, 'exit_code': code})
        except Exception as error:
            result['checks'].append({'name': label, 'error_type': type(error).__name__})
            break
    result['all_ok'] = len(result['checks']) == 2 and all(c.get('exit_code') == 0 for c in result['checks'])
    result['artifacts'] = {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
                           for p in DEST.glob('*.json')}
    out = ROOT / 'docs/implementation/runtime/M4_post_recovery_verification.json'
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'all_ok': result['all_ok'], 'checks': result['checks'], 'record': str(out)}))
    return 0 if result['all_ok'] else 4


if __name__ == '__main__':
    sys.exit(main())
