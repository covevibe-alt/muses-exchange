import importlib.util, json, pathlib, shutil, sys, tempfile
from datetime import datetime, timezone

# Resolved from this file's own location, not the working directory: these
# were absolute paths from the machine the test was written on, which worked
# there and nowhere else.
_HERE = pathlib.Path(__file__).resolve().parent
SRC = str(_HERE / 'ucl-fetch.py')
REAL = str(_HERE / 'ucl-data.json')

def load(tmp, seed_stamp):
    spec = importlib.util.spec_from_file_location(f'f{id(tmp)}', SRC)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    j = pathlib.Path(tmp) / 'ucl-data.json'
    data = json.load(open(REAL))
    if seed_stamp: data['sweptAt'] = seed_stamp
    else: data.pop('sweptAt', None)
    j.write_text(json.dumps(data))
    mod.JSON_PATH = j
    mod.JS_PATH = pathlib.Path(tmp) / 'ucl-data.js'
    asked = []
    def fake_fetch(params=''):
        if params.startswith('&dates='): asked.append(params.split('=')[1])
        return {'events': []}, None
    mod.fetch = fake_fetch
    mod.time.sleep = lambda *_: None
    return mod, asked, j

def run(label, seed_stamp, expect_sweep):
    with tempfile.TemporaryDirectory() as tmp:
        mod, asked, j = load(tmp, seed_stamp)
        mod.main()
        days = sorted(asked)
        jan = [d for d in days if d.startswith('202701')]
        print(f'\n── {label} ──')
        print(f'   days requested : {len(days)}   range {days[0]} … {days[-1]}')
        print(f'   January 2027   : {len(jan)} days' + (f'  (e.g. {jan[:3]})' if jan else ''))
        swept = len(days) > 60
        ok = swept == expect_sweep
        print(f'   forward sweep  : {"YES" if swept else "no"}  → {"OK" if ok else "WRONG"}')
        return ok

results = []
# Case A: never swept → must sweep, and must reach January and season end.
results.append(run('no sweptAt stamp (first run after this change)', None, True))
# Case B: swept just now → must NOT sweep again.
now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
results.append(run('swept 0h ago', now, False))
# Case C: swept 21h ago → due again.
old = datetime.now(timezone.utc).replace(microsecond=0)
from datetime import timedelta
results.append(run('swept 21h ago', (old - timedelta(hours=21)).strftime('%Y-%m-%dT%H:%M:%SZ'), True))
# Case D: garbage stamp → must sweep rather than crash.
results.append(run('sweptAt = "banana"', 'banana', True))

# Case E: the stamp is written, and carried forward on a non-sweeping run.
print('\n── stamp persistence ──')
with tempfile.TemporaryDirectory() as tmp:
    mod, asked, j = load(tmp, None)
    mod.parse_all = lambda p: [{'id': '999', 'date': '2027-01-20T20:00:00Z',
                                'completed': False, 'scorers': None}]
    mod.main()
    wrote = json.load(open(j)).get('sweptAt')
    print(f'   after a sweeping run : sweptAt = {wrote}')
    stamp_ok = bool(wrote)
    # second run, now not due — stamp must survive untouched
    mod2, asked2, _ = load(tmp, wrote)
    mod2.JSON_PATH = j; mod2.JS_PATH = pathlib.Path(tmp) / 'x.js'
    mod2.parse_all = lambda p: [{'id': '999', 'date': '2027-01-20T20:00:00Z',
                                 'completed': False, 'scorers': None}]
    mod2.main()
    kept = json.load(open(j)).get('sweptAt')
    print(f'   after a quiet run    : sweptAt = {kept}  → {"kept" if kept == wrote else "CHANGED"}')
    results.append(stamp_ok and kept == wrote)

print('\n' + ('✅ all sweep cases pass' if all(results) else '❌ FAILURES'))
sys.exit(0 if all(results) else 1)
