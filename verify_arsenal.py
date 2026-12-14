"""Stage both release ZIPs with the installed Arsenal modules in disposable profiles."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch
from uuid import UUID
import zipfile

import deck
import arsenal_quick as arsenal


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def verify(combined, loader, work):
    source = deck.package(combined)
    with zipfile.ZipFile(source) as mod, zipfile.ZipFile(loader) as mdl:
        check(mod.testzip() is None, 'Bad EmoteDeck ZIP')
        manifest = json.loads(mod.read('manifest.json'))
        uid = str(UUID(manifest['Guid']))
        check(uid not in arsenal.IDS, 'Duplicate mod GUID')
        report = json.loads(mod.read('build-report.json'))
        check(report['loader_sha256'] == deck.sky.LOADER_SHA and
              report['steam_build'] == deck.reb.BUILD, 'Incompatible release')
        # The empty MDL3 GPU sidecar matches the local SkyHop importer.
        expected = {}
        for i, (z, folder) in enumerate([(mod, 'data'), (mdl, 'Addon'), (mdl, 'MDL3')]):
            for suffix in arsenal.d.SUFFIX:
                name = f'{folder}/{deck.sky.BASE}{suffix}'
                expected[arsenal.d.PREFIX + str(i) + suffix] = (
                    b'' if i == 2 and suffix == '.gpu_resources' else z.read(name))

    entry = arsenal.entry(work / uid, source, uid)
    entry.update(label=manifest['Name'], tags=['EmoteDeck'])
    mods = [entry, arsenal.entry(work / arsenal.MDL, loader, arsenal.MDL)]
    ids = [uid, arsenal.MDL]
    stage = work / 'data'
    stage.mkdir()
    result = arsenal.helper(dict(operation='stage', mods=mods, ids=ids,
                                 stage=str(stage), temp=str(work)), work)
    for item in mods:
        item['contentHash'] = result['hashes'][item['uuid']]
    snapshot = arsenal.helper(dict(operation='snapshot', refs=result['refs'],
                                   mods=mods, ids=ids, data=str(stage)), work)
    check([m['uuid'] for m in snapshot['deployedMods']] == ids, 'Mod order mismatch')
    sizes = {k: len(v) for k, v in expected.items()}
    check({f['name']: f['size'] for f in snapshot['deployedFiles']} == sizes,
          'Arsenal snapshot mismatch')
    check({p.name for p in stage.iterdir()} == set(expected), 'Unexpected staged files')
    files, seen = {}, set()
    for name, original in expected.items():
        raw = (stage / name).read_bytes()
        check(raw == original, f'Arsenal changed {name}')
        files[name] = dict(bytes=len(raw), sha256=deck.reb.digest(raw))
        if name.endswith(('.stream', '.gpu_resources')):
            continue
        resources = deck.read_patch(raw)
        check(not seen.intersection(resources), 'Overlapping resource IDs')
        seen.update(resources)
        files[name]['resources'] = len(resources)
        if name != deck.sky.BASE:
            continue
        check(files[name]['sha256'] == report['patch_sha256'], 'Patch digest mismatch')
        required = {deck.reb.GRAPH, (deck.legacy.resource_hash(deck.routes.OWNER), deck.legacy.LUA_TYPE)}
        required.update((key, deck.na.ANIM_TYPE) for key in deck.routes.RESOURCES)
        if combined:
            required.add((deck.legacy.resource_hash(deck.legacy.RESOURCE), deck.legacy.LUA_TYPE))
            required.update((deck.legacy.resource_hash(key), deck.na.ANIM_TYPE) for key in deck.na.CLIPS)
        check(resources.keys() == required and len(resources) == report['resource_count'],
              'Variant resource list mismatch')
        check(deck.reb.digest(resources[deck.reb.GRAPH]) == report['graph_sha256'],
              'Avatar graph digest mismatch')
        check(len(report['clips']) == deck.routes.SLOTS, 'Incomplete emote list')
        for index, clip in enumerate(report['clips']):
            key = (deck.routes.RESOURCES[index], deck.na.ANIM_TYPE)
            check(deck.reb.digest(resources[key]) == clip['sha256'],
                  f'Emote {index+1} digest mismatch')
    return dict(package=source.name, guid=uid, files=files,
                resources=len(seen), snapshot_verified=True)


def main():
    if not __debug__:
        raise RuntimeError('Run with Python assertions enabled')
    version = subprocess.check_output(
        ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
         '(Get-Item -LiteralPath $env:SKYHOP_ARSENAL_EXE).VersionInfo.FileVersion'],
        env={**os.environ, 'SKYHOP_ARSENAL_EXE': str(arsenal.EXE)},
        creationflags=subprocess.CREATE_NO_WINDOW, text=True).strip()
    check(version == '0.36.2', f'Unexpected Arsenal version {version}')
    loader = deck.reb.GAME / 'MDL3' / deck.sky.LOADER
    check(deck.reb.digest(loader.read_bytes()) == deck.sky.LOADER_SHA, 'MDL3 digest mismatch')
    results = []
    for combined in (False, True):
        with tempfile.TemporaryDirectory(prefix='emotedeck-arsenal-') as tmp:
            # Arsenal also initializes its app directories during module loading.
            env = dict.fromkeys(('APPDATA', 'LOCALAPPDATA', 'USERPROFILE', 'TMP', 'TEMP'), tmp)
            env['SKYHOP_ARSENAL_EXE'] = str(arsenal.EXE)
            with patch.dict(os.environ, env):
                results.append(verify(combined, loader, Path(tmp)))
    check(results[0]['guid'] != results[1]['guid'], 'Variants share a GUID')
    print(json.dumps(dict(arsenal=version, loader=loader.name, variants=results), indent=2))


if __name__ == '__main__':
    main()
