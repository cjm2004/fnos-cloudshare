"""Persisted voucher and plan quota charges (网盘 → NAS and NAS → user)."""
from __future__ import annotations

import json
import time

import db
import grants


def plan_allows_provider(plan: dict | None, provider: str | None) -> bool:
    if not plan or not provider:
        return True
    allowed = plan.get('allowed_providers') or []
    if isinstance(allowed, str):
        try:
            allowed = json.loads(allowed)
        except ValueError:
            return False
    if not isinstance(allowed, (list, tuple)):
        return False
    normalize = lambda value: 'baidu' if value == 'baidu_fnos' else value
    return not allowed or normalize(provider) in {normalize(value) for value in allowed}


def bucket(conn, user, plan, provider, family, now):
    """Compute persisted usage of the one-off and recurring parts separately."""
    active = bool(plan and plan_allows_provider(plan, provider))
    plan_id = int(plan['id']) if active else 0
    amount = int(plan.get(f'{family}_bytes') or 0) if active else 0
    days = int(plan.get(f'{family}_days') or 0) if active else 0
    once = int(plan.get(f'{family}_once', amount if days < 0 else 0)) if active else 0
    cycle = int(plan.get(f'{family}_cycle', amount if days >= 0 else 0)) if active else 0
    anchor = int(user.get('plan_started_at') or now)
    if days > 0:
        span = days * 86400
        start = anchor + max(0, (now - anchor) // span) * span
    elif days == 0:
        start = max(anchor, db.quota_cycle_start(user, now, persist=False))
    else:
        start = anchor
    table, ts = ('usage_charges', 'at') if family == 'quota' else ('download_logs', 'created_at')
    # Untagged ingress is legacy usage. Untagged egress is counted conservatively
    # only against a plan already active when the download occurred.
    legacy = 'plan_bytes' if family == 'quota' else 'bytes'
    once_used, cycle_used = conn.execute(
        f'SELECT COALESCE(SUM(CASE WHEN {ts}>=? THEN '
        f'COALESCE(plan_once_bytes, CASE WHEN ? THEN COALESCE(plan_bytes,{legacy}) ELSE 0 END) ELSE 0 END),0), '
        f'COALESCE(SUM(CASE WHEN {ts}>=? THEN COALESCE(plan_bytes,{legacy}) - '
        f'COALESCE(plan_once_bytes, CASE WHEN ? THEN COALESCE(plan_bytes,{legacy}) ELSE 0 END) ELSE 0 END),0) '
        f'FROM {table} WHERE user_id=? AND {ts}>=? AND (plan_id=? OR (plan_id=0 AND plan_once_bytes IS NULL))',
        (anchor, bool(once), start, bool(once), user['id'], min(anchor, start), plan_id),
    ).fetchone() if amount else (0, 0)
    once_left, cycle_left = max(0, once - once_used), max(0, cycle - cycle_used)
    return {'quota': amount, 'used': amount - once_left - cycle_left,
            'remaining': once_left + cycle_left, 'once_remaining': once_left,
            'cycle_remaining': cycle_left, 'window_start': start if amount else 0,
            'cycle_days': (days or int(user.get('quota_days') or 0)) if amount else 0,
            'plan_id': plan_id}


def _voucher_state(conn, uid, kind, now):
    items = grants.voucher_items(conn, uid, kind, now)
    return {'items': items, 'total': sum(item['bytes_total'] for item in items),
            'used': sum(item['used_bytes'] for item in items),
            'remaining': sum(item['remaining_bytes'] for item in items)}


def state(user, plan, provider=None):
    now = int(time.time())
    cycle = db.quota_cycle_start(user, now, persist=False)
    with db.db() as conn:
        vouchers = _voucher_state(conn, user['id'], ('quota', 'speed'), now)
        info = bucket(conn, user, plan, provider, 'quota', now)
        ledger = conn.execute('SELECT COALESCE(SUM(bytes),0) FROM usage_ledger WHERE user_id=? AND created_at>=?',
                              (user['id'], cycle)).fetchone()[0]
        charged = conn.execute('SELECT COALESCE(SUM(voucher_bytes+plan_bytes),0) FROM usage_charges '
                               'WHERE user_id=? AND at>=?', (user['id'], cycle)).fetchone()[0]
    return {'vouchers': vouchers, 'plan': info,
            'base': {'used': max(0, ledger - charged), 'window_start': cycle}}


def _allocate(conn, uid, plan_info, total, now):
    vouchers = grants.consume_bytes(conn, uid, ('quota', 'speed'), total, now, now)
    remainder = total - vouchers
    cycle = min(remainder, plan_info['cycle_remaining'])
    once = min(remainder - cycle, plan_info['once_remaining'])
    return vouchers, cycle + once, once


def record_ingress(user_id, task_id, total, provider=''):
    """Atomically record a completed transfer once and allocate its allowance."""
    import plans
    now, total = int(time.time()), max(0, int(total))
    with db.write_transaction() as conn:
        if not conn.execute('INSERT OR IGNORE INTO usage_ledger(user_id,task_id,bytes,created_at) VALUES (?,?,?,?)',
                            (user_id, task_id, total, now)).rowcount:
            return
        user, plan = plans.plan_context({'id': user_id}, conn, now)
        info = bucket(conn, user, plan, provider, 'quota', now)
        voucher, plan_bytes, once = _allocate(conn, user_id, info, total, now)
        conn.execute('INSERT INTO usage_charges(user_id,task_id,voucher_bytes,plan_bytes,plan_id,plan_once_bytes,at) '
                     'VALUES (?,?,?,?,?,?,?)', (user_id, task_id, voucher, plan_bytes, info['plan_id'], once, now))


def split(user, plan, total, provider=None):
    """Compatibility with an older worker; prefer record_ingress."""
    import plans
    now = int(time.time())
    with db.write_transaction() as conn:
        user, plan = plans.plan_context(user, conn, now)
        info = bucket(conn, user, plan, provider, 'quota', now)
        voucher, plan_bytes, once = _allocate(conn, user['id'], info, max(0, int(total)), now)
        conn.execute('INSERT INTO usage_charges(user_id,task_id,voucher_bytes,plan_bytes,plan_id,plan_once_bytes,at) '
                     'VALUES (?,?,?,?,?,?,?)', (user['id'], '', voucher, plan_bytes, info['plan_id'], once, now))
    return voucher, plan_bytes
