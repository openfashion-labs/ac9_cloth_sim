# SPDX-License-Identifier: GPL-3.0-or-later
"""Translation route inventory and dated evidence, shared by source and installed-copy checks.

The Markdown view is generated from evidence. Previous success is kept separately
from the latest attempt; validity always compares the real inputs, including tests.
"""
import datetime
import hashlib
import json
from pathlib import Path
import subprocess

ROUTES = {
    'saved_status': ('保存された状態文', ('test_saved_status_before_wrapping', 'test_message_save_reload', 'test_message_boundaries_regression')),
    'tools': ('ツール名・説明・設定', ('test_labels_and_tooltips', 'test_tool_registry_and_settings')),
    'dynamic_tooltips': ('条件別ツールチップと独立した翻訳設定', ('test_dynamic_tooltip_exits',)),
    'meaning_and_contract': ('意味・確定用語・Message消費契約', ('test_glossary_bindings', 'test_message_consumers', 'test_stop_sentence_and_expired_saved_source', 'test_explicit_runtime_and_outside_refusals_keep_their_reason', 'test_product_report_literals_at_both_exits')),
    'modal': ('操作中の案内', ('test_modal_text_boundaries',)),
    'refusals': ('エラー・警告・カーソル', ('test_refusal_boundaries', 'test_actual_refusal_sources', 'test_report_sources_preserve_identity')),
    'detector': ('未訳判定器', ('test_detector_counterexamples', 'test_mutations_are_rejected')),
    'panels': ('パネル・メニュー', ('test_every_drawn_text_is_japanese',)),
    'source': ('ソース内の表示文', ('test_literals_have_japanese', 'test_status_writes_use_boundary', 'test_no_fstrings_where_text_is_shown', 'test_placeholders_match', 'test_skip_marks_few')),
    'evidence': ('最終検査記録と失効', ('test_evidence_freshness',)),
}
SUFFIXES = {'.py', '.json', '.toml'}
JST = datetime.timezone(datetime.timedelta(hours=9))


def inputs(root):
    root = Path(root).resolve()
    entries = {}
    for path in sorted(root.rglob('*')):
        if (path.is_file() and path.suffix in SUFFIXES and '__pycache__' not in path.parts
                and not any(part.startswith('.') for part in path.relative_to(root).parts)):
            entries[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    digest = hashlib.sha256(json.dumps(entries, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    return {'sha256': digest, 'files': entries}


def source_commit(root):
    parent = Path(root).resolve().parent
    if (parent / '.git').exists():
        try:
            return subprocess.check_output(['git', '-C', str(parent), 'rev-parse', 'HEAD'],
                                           text=True, timeout=10).strip()
        except (OSError, subprocess.SubprocessError):
            pass
    return None


def evidence(root, *, run_id, release, checks, ok, tests_run):
    return {'schema': 1, 'run_id': run_id,
            'checked_at_jst': datetime.datetime.now(JST).isoformat(timespec='seconds'),
            'source_commit': source_commit(root), 'inputs': inputs(root),
            'registry_sha256': hashlib.sha256(json.dumps(ROUTES, ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
            'release': bool(release), 'checks': checks, 'tests_run': tests_run, 'ok': bool(ok)}


def complete(result):
    checks = result.get('checks', {})
    return all(all(checks.get(test, {}).get('ok') is True and checks[test].get('count', 0) > 0
                   for test in tests) for _name, tests in ROUTES.values())


def current(result, root):
    registry = hashlib.sha256(json.dumps(ROUTES, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return (result.get('inputs', {}).get('sha256') == inputs(root)['sha256']
            and result.get('registry_sha256') == registry)


def release_success(result):
    counts = result.get('counts', {})
    zero = ('draw_errors', 'drawn_missing', 'tx_missing', 'registered', 'source_fstrings', 'source_missing', 'buttons')
    return (result.get('ok') is True and result.get('release') is True and complete(result)
            and counts.get('states', 0) >= 14 and all(counts.get(name) == 0 for name in zero))


def historical_release_success(result):
    """Validate the recorded run on its own terms, never against today's routes."""
    counts = result.get('counts', {})
    checks = result.get('checks', {})
    zero = ('draw_errors', 'drawn_missing', 'tx_missing', 'registered', 'source_fstrings', 'source_missing', 'buttons')
    return (result.get('ok') is True and result.get('release') is True
            and bool(checks) and result.get('tests_run') == len(checks)
            and all(check.get('ok') is True and check.get('count', 0) > 0 for check in checks.values())
            and counts.get('states', 0) >= 14 and all(counts.get(name) == 0 for name in zero))


def update_record(path, attempt, root, evidence_path):
    path = Path(path)
    try:
        old = json.loads(path.read_text('utf-8'))
    except (OSError, ValueError):
        old = {}
    success = old.get('last_success')
    if success and not historical_release_success(success):
        success = None
    # A development pass may intentionally allow untranslated warnings. It is
    # progress, never a replacement for a completed strict release inspection.
    if release_success(attempt):
        success = {**attempt, 'evidence_path': str(Path(evidence_path).resolve())}
    latest = {**attempt, 'evidence_path': str(Path(evidence_path).resolve())}
    route_attempts = old.get('route_attempts', {})
    # A partial run must not erase the last inspection date of an untouched route.
    for candidate in (old.get('latest_attempt', {}), latest):
        for key, (_label, tests) in ROUTES.items():
            if any(test in candidate.get('checks', {}) for test in tests):
                route_attempts[key] = candidate
    data = {'last_success': success, 'latest_attempt': latest, 'route_attempts': route_attempts}
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), 'utf-8')
    valid = bool(success) and current(success, root)
    rows = ['# 翻訳の表示経路と最終検査', '',
            '翻訳の表示経路だけの検査。全体試験・実配布ZIP・D実行コピー・実画面の合否は親のRELEASES.mdを参照。', '',
            '検査結果から生成。生成表自身は検査入力に含めない。前回成功は厳格なrelease検査のみ。通常・失敗・部分実行では更新しない。', '',
            f"前回成功: {success['checked_at_jst'] if success else 'なし'}。現在の入力にも有効: {'はい' if valid else 'いいえ（再検査が必要）'}。", '',
            f"今回の実行: {attempt['checked_at_jst']} / {attempt['run_id']} / {'release（未訳0を必須）' if attempt.get('release') else '通常（進捗確認）'} / {'成功' if attempt['ok'] else '失敗'}。", '',
            '| 表示経路 | 最終検査日時（JST・結果を問わない） | 最新結果 | 前回release成功日時（JST） | 最終検査の対象commit | 実行範囲 | 最終検査の証拠 | 前回成功後のコード変更 |',
            '|---|---|---|---|---|---|---|---|']
    for key, (label, tests) in ROUTES.items():
        inspected = route_attempts.get(key, {})
        stamp = success['checked_at_jst'] if success else '未検査'
        commit = inspected.get('source_commit') or '展開済み実ファイル'
        tested = [test for test in tests if test in inspected.get('checks', {})]
        last_checked = inspected['checked_at_jst'] if tested else '未検査'
        if tested and len(tested) != len(tests):
            last_checked += '（一部のみ）'
        link = inspected.get('evidence_path')
        scopes = [inspected.get('checks', {}).get(test, {}).get('scope', test if test in tested else '未実行: ' + test) for test in tests]
        latest_result = ('未完了' if len(tested) != len(tests) else
                         '成功' if all(inspected['checks'][test].get('ok') is True for test in tests) else '失敗')
        link = '[検査結果](<' + link.replace('\\', '/') + '>)' if link else 'なし'
        rows.append(f"| {label} | {last_checked} | {latest_result} | {stamp} | {commit} | {' / '.join(scopes)} | {link} | {'なし' if valid else '再検査が必要'} |")
    rows += ['', f"表の生成日時（検査日時ではない）: {datetime.datetime.now(JST).isoformat(timespec='seconds')}",
             'コード変更後はこの表を再生成して照合する。配布関門は表示上の合格印を読まず、実ファイルの指紋を必ず再照合する。', '',
             f"対象・検査器・対応表の入力指紋: {success['inputs']['sha256'] if success else 'なし'}", '']
    path.with_suffix('.md').write_text('\n'.join(rows), 'utf-8')
    return data


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--record', type=Path, required=True)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    record = json.loads(args.record.read_text('utf-8'))
    attempt = record['latest_attempt']
    update_record(args.record, attempt, args.root, attempt['evidence_path'])
