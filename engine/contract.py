"""Shared V2 production rules; the schema is also embedded in the Rust CLI."""
import json
from pathlib import Path

SCHEMA = Path(__file__).resolve().parents[1] / 'schemas' / 'skit.schema.json'
PROFILES = {'micro': (10, 15), 'standard': (15, 30), 'story': (30, 60), 'extended': (60, 180)}


def use_endcard(sk):
    return bool(sk.get('handle') and sk.get('endcard', sk.get('schema_version', 1) == 1))


def semantic_audit(sk):
    errors, warnings = [], []
    for i, line in enumerate(sk['lines']):
        prefix = f'/lines/{i}'
        who = line['who']
        for key in ('who', 'focus'):
            if key in line and line[key] not in sk['cast']:
                errors.append(f'{prefix}/{key}: unknown character {line[key]!r}')
        reactions = line.get('react', {})
        if isinstance(reactions, dict):
            for listener in reactions:
                if listener not in sk['cast'] or listener == who:
                    errors.append(f'{prefix}/react: invalid listener {listener!r}')
        words = len(line['say'].replace('*', '').split())
        stars = line['say'].count('*')
        if not words:
            errors.append(f'{prefix}/say: no spoken words')
        if stars % 2:
            errors.append(f'{prefix}/say: unbalanced highlight markers')
        if stars != 2:
            warnings.append(f'{prefix}/say: prefer one highlighted phrase')
        if words > 8:
            warnings.append(f'{prefix}/say: {words} words; consider splitting the line')
        if any(len(word) > 45 for word in line['say'].replace('*', '').split()):
            warnings.append(f'{prefix}/say: unusually long word may require a very small caption; revise or split it')
    if sk.get('handle') == '@yourhandle':
        warnings.append('Replace or remove the placeholder watermark before publishing')
    if sk.get('schema_version', 1) == 1:
        warnings.append('Legacy skit: strict duration and YouTube metadata are optional')
    youtube = sk.get('youtube', {})
    if 'review' in (youtube.get('audience'), youtube.get('synthetic_content')):
        warnings.append('Audience/AI disclosure needs human review')
    return errors, warnings


def validate(sk):
    try:
        from jsonschema import Draft202012Validator
    except ImportError as exc:
        raise RuntimeError('Install the project dependencies: python -m pip install -r requirements.txt') from exc
    schema = json.loads(SCHEMA.read_text(encoding='utf8'))
    errors = [f'{e.json_path}: {e.message}' for e in Draft202012Validator(schema).iter_errors(sk)]
    return (errors, []) if errors else semantic_audit(sk)


def duration_issue(sk, seconds):
    profile = sk.get('duration_profile', 'micro')
    lo, hi = PROFILES[profile]
    if not lo <= seconds <= hi:
        return f'Measured timeline {seconds:.2f}s is outside {profile} ({lo}-{hi}s). Adjust script, pauses, tail or profile.'
    return None


def estimate_no_voice(sk):
    return (float(sk.get('lead', .25)) + float(sk.get('tail', 1.1))
            + sum(.3 + .3 * len(line['say'].replace('*', '').split()) for line in sk['lines'])
            + sum(float(line.get('pause', .2)) for line in sk['lines'][:-1])
            + (1.4 if use_endcard(sk) else 0.0))


def srt_time(seconds):
    ms = max(0, int(round(seconds * 1000)))
    hours, ms = divmod(ms, 3600000)
    minutes, ms = divmod(ms, 60000)
    sec, ms = divmod(ms, 1000)
    return f'{hours:02d}:{minutes:02d}:{sec:02d},{ms:03d}'


def build_srt(lines):
    return '\n'.join(f'{i}\n{srt_time(line["_t0"])} --> {srt_time(line["_t1"])}\n{line["_tts"]}\n'
                     for i, line in enumerate(lines, 1))


def write_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf8')


def export_package(out, sk, report, renderer, music=None):
    """Sidecars are draft publication aids, not authorization to upload."""
    stem = Path(out).with_suffix('')
    def sidecar(suffix):
        return stem.parent / (stem.name + suffix)
    sidecar('.subtitle.srt').write_text(build_srt(sk['lines']), encoding='utf8')
    metadata = dict(sk.get('youtube', {}))
    metadata.setdefault('title', sk.get('title', stem.name))
    metadata.setdefault('description', '')
    metadata.setdefault('audience', 'review')
    metadata.setdefault('synthetic_content', 'review')
    metadata.update({'status': 'draft', 'human_approval_required': True})
    write_json(sidecar('.metadata.json'), metadata)
    assets = list(sk.get('assets', []))
    assets.extend([
        {'name': 'Inter-Black.otf', 'kind': 'font', 'source': 'fonts/OFL.txt', 'license': 'SIL OFL', 'status': 'verified'},
        {'name': 'Procedural graphics and SFX', 'kind': 'artwork', 'source': 'engine/draw.py, engine/sfx.py', 'license': 'Project source; confirm ownership', 'status': 'review'},
    ])
    if sk['voice'] != 'none':
        assets.append({'name': sk['voice'], 'kind': 'voice', 'source': sk['voice'], 'license': 'Confirm commercial-use permission', 'status': 'review'})
    if music:
        assets.append({'name': Path(music).name, 'kind': 'music', 'source': 'User-supplied file', 'license': 'Confirm commercial-use permission', 'status': 'review'})
    write_json(sidecar('.asset-licenses.json'), {'assets': assets, 'human_approval_required': True})
    cover_time = min(max(0, float(sk.get('cover_at', sk['lines'][0]['_t0'] + .15))), max(0, sk['_end_lines'] - 1 / renderer.fps))
    renderer.frame(cover_time).save(sidecar('.cover-frame.png'))
    report['cover_time_seconds'] = round(cover_time, 3)
    write_json(sidecar('.quality-report.json'), report)
