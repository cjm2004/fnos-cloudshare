"""Plans, orders and entitlement application."""
from __future__ import annotations

import json
import time
from typing import Any

import db
import payments
import services


def _json_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(x) for x in value]
    try:
        parsed = json.loads(value or "[]")
        return [str(x) for x in parsed] if isinstance(parsed, list) else []
    except (TypeError, ValueError):
        return []


def plan_json(row, admin: bool = False) -> dict[str, Any]:
    item = {
        "id": row["id"],
        "name": row["name"],
        "subtitle": row["subtitle"],
        "price_cents": int(row["price_cents"] or 0),
        "price": payments.money(row["price_cents"]),
        "duration_days": int(row["duration_days"] or 0),
        "quota_bytes": int(row["quota_bytes"] or 0),
        "quota_days": int(row["quota_days"] or 0),
        "egress_bytes": int(row["egress_bytes"] or 0),
        "egress_days": int(row["egress_days"] or 0),
        "quota_label": services.human_size(row["quota_bytes"]) if row["quota_bytes"] else "不限",
        "speed_kbps": int(row["speed_kbps"] or 0),
        "speed_label": f"{row['speed_kbps']} KB/s" if row["speed_kbps"] else "不限速",
        "max_tasks": int(row["max_tasks"] or 0),
        "retention_days": int(row["retention_days"] or 0),
        "allowed_providers": _json_list(row["allowed_providers"]),
        "features": _json_list(row["features"]),
        "badge": row["badge"],
        "category": row["category"] if "category" in row.keys() else "",
        "enabled": bool(row["enabled"]),
        "sort": int(row["sort"] or 0),
    }
    if admin:
        item["created_at"] = row["created_at"]
    return item


def list_plans(enabled_only: bool = False) -> list[dict[str, Any]]:
    with db.db() as conn:
        sql = "SELECT * FROM plans"
        if enabled_only:
            sql += " WHERE enabled=1"
        sql += " ORDER BY sort ASC, price_cents ASC, id ASC"
        rows = conn.execute(sql).fetchall()
    return [dict(r) for r in rows]


def get_plan(plan_id: int):
    with db.db() as conn:
        return db.row_to_dict(conn.execute("SELECT * FROM plans WHERE id=?", (plan_id,)).fetchone())


# --------------------------------------------------------------------------
# entitlements
# --------------------------------------------------------------------------
def plan_active(user: dict) -> bool:
    expires = int(user.get("plan_expires_at") or 0)
    return bool(user.get("plan_id")) and (expires == 0 or expires > int(time.time()))


def plan_status(user: dict) -> dict[str, Any]:
    if user.get('id'):
        user, _ = plan_context(user)
    plan_id = int(user.get("plan_id") or 0)
    expires = int(user.get("plan_expires_at") or 0)
    active = plan_active(user)
    days_left = 0
    if expires:
        days_left = max(0, (expires - int(time.time()) + 86399) // 86400)
    quota = int(user.get("plan_quota_bytes") or 0)
    egress = int(user.get("plan_egress_bytes") or 0)
    return {
        "active": active,
        "plan_id": plan_id,
        "name": user.get("plan_name") or "",
        "started_at": int(user.get("plan_started_at") or 0),
        "expires_at": expires,
        "days_left": days_left,
        "permanent": bool(plan_id and expires == 0),
        "quota_bytes": quota if active else 0,
        "egress_bytes": egress if active else 0,
    }


DAY = 86400
TERM_FIELDS = ('duration_days', 'quota_bytes', 'quota_days', 'egress_bytes', 'egress_days',
               'speed_kbps', 'max_tasks', 'retention_days')


def _object(raw) -> dict:
    try:
        value = json.loads(raw or '{}')
        return value if isinstance(value, dict) else {}
    except (TypeError, ValueError):
        return {}


def _terms(plan) -> dict:
    plan = dict(plan)
    return {'id': int(plan['id']), 'name': str(plan['name']),
            **{key: int(plan.get(key) or 0) for key in TERM_FIELDS},
            'allowed_providers': _json_list(plan.get('allowed_providers'))}


def _families(conn, uid, now):
    states = {}
    for row in conn.execute(
        "SELECT * FROM user_plans WHERE user_id=? AND status='active' ORDER BY id", (uid,),
    ):
        terms = _object(row['snapshot'])
        if terms.get('version') != 2:
            continue
        pid, start, qty = row['plan_id'], row['started_at'], row['quantity']
        state = states.get(pid)
        if not state or (state['expires'] and state['expires'] <= start):
            state = states[pid] = {'expires': start, 'anchor': terms.get('anchor_at', start)}
        duration = terms['duration_days'] * qty
        if terms.get('legacy_baseline'):
            state['expires'] = row['expires_at']
        elif not duration or state['expires'] == 0:
            state['expires'] = 0
        else:
            state['expires'] += duration * DAY
        for bucket in ('quota', 'egress'):
            amount, days = terms[bucket + '_bytes'], terms[bucket + '_days']
            if days < 0:
                key = bucket + '_once'
                state[key] = state.get(key, 0) + amount * qty
            elif amount >= state.get(bucket + '_cycle', 0):
                state[bucket + '_cycle'] = amount
                state[bucket + '_days'] = days
        state.update(terms=terms, row_id=row['id'])
    return {pid: s for pid, s in states.items() if not s['expires'] or s['expires'] > now}


def _projection(user, states):
    # A finite purchase must not replace a permanent entitlement. Among
    # equally permanent/finite families, select the newest surviving grant.
    state = max(states.values(), key=lambda s: (not s['expires'], s['row_id']), default=None)
    terms = dict(state['terms']) if state else {'id': 0, 'name': '', 'version': 2}
    anchor = state['anchor'] if state else 0
    for bucket in ('quota', 'egress'):
        once = state.get(bucket + '_once', 0) if state else 0
        cycle = state.get(bucket + '_cycle', 0) if state else 0
        terms[bucket + '_once'] = once
        terms[bucket + '_cycle'] = cycle
        terms[bucket + '_bytes'] = once + cycle
        terms[bucket + '_days'] = state.get(bucket + '_days', 0) if cycle else -1 if once else 0
    return dict(user, plan_id=terms['id'], plan_name=terms['name'], plan_started_at=anchor,
                plan_expires_at=state['expires'] if state else 0,
                plan_quota_bytes=terms['quota_bytes'], plan_egress_bytes=terms['egress_bytes'],
                plan_cycle_start=anchor, plan_egress_start=anchor,
                plan_previous=json.dumps(terms, ensure_ascii=False)), (terms if state else None)


def _legacy_terms(conn, user):
    old = conn.execute(
        "SELECT snapshot FROM user_plans WHERE user_id=? AND plan_id=? AND status='active' "
        'ORDER BY id DESC LIMIT 1', (user['id'], user['plan_id'])).fetchone()
    terms = _object(user.get('plan_previous'))
    if old:
        terms.update(_object(old['snapshot']))
    terms.update(id=user['plan_id'], name=user['plan_name'], quota_bytes=user['plan_quota_bytes'],
                 egress_bytes=user['plan_egress_bytes'])
    return terms


def plan_context(user, conn=None, now=None):
    now = int(time.time()) if now is None else now
    if conn is None:
        with db.db() as own:
            return plan_context(user, own, now)
    current = db.row_to_dict(conn.execute('SELECT * FROM users WHERE id=?', (user['id'],)).fetchone())
    if not current or current['deleted']:
        return dict(user, plan_id=0), None
    terms = _object(current['plan_previous'])
    active = current['plan_id'] and (not current['plan_expires_at'] or current['plan_expires_at'] > now)
    if terms.get('version') == 2:
        if active:
            return current, terms
        if current['plan_id']:
            return _projection(current, _families(conn, current['id'], now))
        return current, None
    return current, _legacy_terms(conn, current) if active else None


def _store(conn, user, now):
    projected, _ = _projection(user, _families(conn, user['id'], now))
    keys = ('plan_id', 'plan_name', 'plan_started_at', 'plan_expires_at', 'plan_quota_bytes',
            'plan_egress_bytes', 'plan_cycle_start', 'plan_egress_start', 'plan_previous')
    conn.execute('UPDATE users SET ' + ','.join(f'{key}=?' for key in keys) + ' WHERE id=?',
                 (*[projected[key] for key in keys], user['id']))
    return projected


def _bootstrap_legacy(conn, user, now):
    if (_object(user['plan_previous']).get('version') == 2 or not user['plan_id']
            or (user['plan_expires_at'] and user['plan_expires_at'] <= now)):
        return
    latest = conn.execute(
        "SELECT order_no FROM user_plans WHERE user_id=? AND plan_id=? AND status='active' "
        'ORDER BY id DESC LIMIT 1', (user['id'], user['plan_id'])).fetchone()
    terms = dict(_terms(_legacy_terms(conn, user)), version=2, legacy_baseline=True,
                 anchor_at=user['plan_started_at'] or now)
    conn.execute('INSERT INTO user_plans(user_id,plan_id,order_no,plan_name,started_at,expires_at,snapshot) '
                 'VALUES (?,?,?,?,?,?,?)', (user['id'], user['plan_id'], latest[0] if latest else '',
                 user['plan_name'], user['plan_started_at'] or now, user['plan_expires_at'],
                 json.dumps(terms, ensure_ascii=False)))


def apply_plan(user_id: int, plan: dict, order_no: str = '', quantity: int = 1, *,
               conn=None, now=None) -> dict[str, Any]:
    now = int(time.time()) if now is None else now
    quantity = max(1, min(99, int(quantity or 1)))
    terms = dict(_terms(plan), version=2)
    with db.write_transaction(conn) as tx:
        user = db.row_to_dict(tx.execute('SELECT * FROM users WHERE id=? AND deleted=0', (user_id,)).fetchone())
        if not user:
            raise ValueError('用户不存在')
        _bootstrap_legacy(tx, user, now)
        active = _families(tx, user_id, now).get(terms['id'])
        terms['anchor_at'] = active['anchor'] if active else now
        expires = 0
        if terms['duration_days'] and (not active or active['expires']):
            expires = (active['expires'] if active else now) + terms['duration_days'] * DAY * quantity
        tx.execute('INSERT INTO user_plans(user_id,plan_id,order_no,plan_name,started_at,expires_at,snapshot,quantity) '
                   'VALUES (?,?,?,?,?,?,?,?)', (user_id, terms['id'], order_no, terms['name'], now, expires,
                   json.dumps(terms, ensure_ascii=False), quantity))
        projected = _store(tx, user, now)
    return {'expires_at': projected['plan_expires_at'], 'quota_bytes': projected['plan_quota_bytes'],
            'egress_bytes': projected['plan_egress_bytes']}


def validate_revoke_order(conn, user_id, order_no, now):
    user = db.row_to_dict(conn.execute('SELECT * FROM users WHERE id=? AND deleted=0', (user_id,)).fetchone())
    order = conn.execute("SELECT * FROM orders WHERE order_no=? AND user_id=? AND kind='plan'",
                         (order_no, user_id)).fetchone()
    if not user or not order:
        raise ValueError('套餐订单或用户不存在')
    if _object(order['plan_snapshot']).get('id') is not None:
        granted = conn.execute("SELECT COUNT(*) FROM user_plans WHERE user_id=? AND order_no=? "
                               "AND status='active' AND plan_id=?",
                               (user_id, order_no, order['plan_id'])).fetchone()[0]
        if granted != 1:
            raise ValueError('订单与套餐授予记录不一致，未执行退款')
    else:
        # An old aggregate can be revoked only when its source is identifiable;
        # refusing an ambiguous grant avoids revoking another paid order.
        legacy = conn.execute(
            "SELECT order_no FROM user_plans WHERE user_id=? AND plan_id=? AND status='active' "
            'ORDER BY id DESC LIMIT 1', (user_id, order['plan_id'])).fetchone()
        active = _families(conn, user_id, now).get(order['plan_id'])
        legacy_active = (user['plan_id'] == order['plan_id']
                         and (not user['plan_expires_at'] or user['plan_expires_at'] > now))
        if ((active or legacy_active) and (not legacy or legacy['order_no'] != order_no or conn.execute(
            "SELECT 1 FROM orders WHERE user_id=? AND plan_id=? AND status='paid' "
            "AND order_no<>? AND plan_snapshot='{}' LIMIT 1",
            (user_id, order['plan_id'], order_no)).fetchone())):
            raise ValueError('历史订单的套餐权益无法准确区分，请先核对权益，未执行退款')
    return user


def revoke_order(user_id: int, order_no: str, *, conn=None) -> dict[str, Any]:
    now = int(time.time())
    with db.write_transaction(conn) as tx:
        user = validate_revoke_order(tx, user_id, order_no, now)
        _bootstrap_legacy(tx, user, now)
        tx.execute("UPDATE user_plans SET status='refunded' WHERE user_id=? AND order_no=? "
                   "AND status='active'", (user_id, order_no))
        projected = _store(tx, user, now)
    return {'quota_bytes': projected['plan_quota_bytes'], 'egress_bytes': projected['plan_egress_bytes'],
            'expires_at': projected['plan_expires_at'], 'cleared': not projected['plan_id']}


def expire_if_needed(user: dict) -> bool:
    now = int(time.time())
    expires = int(user.get('plan_expires_at') or 0)
    if not user.get('plan_id') or not expires or expires > now:
        return False
    with db.write_transaction() as conn:
        current = db.row_to_dict(conn.execute('SELECT * FROM users WHERE id=?', (user['id'],)).fetchone())
        if not current or current['plan_id'] != user['plan_id'] or current['plan_expires_at'] != expires:
            return False
        _store(conn, current, now)
    db.audit('plan.expire', f'uid {user["id"]}', actor_id=user['id'])
    return True


def sweep_expired() -> int:
    with db.db() as conn:
        users = conn.execute('SELECT * FROM users WHERE plan_id>0 AND plan_expires_at BETWEEN 1 AND ?',
                             (int(time.time()),)).fetchall()
    return sum(expire_if_needed(dict(user)) for user in users)


# --------------------------------------------------------------------------
# orders
# --------------------------------------------------------------------------
def order_json(row) -> dict[str, Any]:
    total = int(row["amount_cents"] or 0)
    applied = int(row["balance_applied_cents"] or 0)
    due = 0 if row["channel"] == "balance" else total - applied
    return {
        "order_no": row["order_no"],
        "plan_id": row["plan_id"],
        "plan_name": row["plan_name"],
        "quantity": int(row["quantity"] or 1) if "quantity" in row.keys() else 1,
        "amount_cents": int(row["amount_cents"] or 0),
        "amount": payments.money(row["amount_cents"]),
        "balance_applied_cents": applied,
        "balance_applied": payments.money(applied),
        "external_amount_cents": due,
        "external_amount": payments.money(due),
        "channel": row["channel"],
        "kind": row["kind"] if "kind" in row.keys() else "plan",
        "status": row["status"],
        "trade_no": row["trade_no"],
        "code_url": row["code_url"],
        "pay_url": row["pay_url"],
        "message": row["message"],
        "created_at": row["created_at"],
        "paid_at": row["paid_at"],
        "expires_at": row["expires_at"],
    }


def get_order(order_no: str):
    with db.db() as conn:
        return db.row_to_dict(conn.execute(
            "SELECT * FROM orders WHERE order_no=?", (order_no,)).fetchone())


def create_order(user: dict, plan: dict, channel: str, quantity: int = 1, *,
                 balance_applied_cents: int = 0) -> dict[str, Any]:
    if channel not in payments.CHANNELS:
        raise ValueError("不支持的支付方式")
    if type(balance_applied_cents) is not int or balance_applied_cents < 0:
        raise ValueError("余额抵扣金额无效")
    if balance_applied_cents and channel != 'manual':
        raise ValueError("余额加差额仅支持扫码转账")
    with db.write_transaction() as conn:
        order = _create_order(conn, user, plan, channel, quantity, balance_applied_cents)
        if balance_applied_cents:
            import wallet
            wallet.debit(user['id'], balance_applied_cents, 'order_hold',
                         note='待支付订单余额抵扣', ref=order['order_no'], conn=conn)
        return order_json(order)


def _create_order(conn, user, plan, channel, quantity, applied=0):
    quantity = max(1, min(99, int(quantity or 1)))
    now, order_no = int(time.time()), payments.new_order_no()
    amount = int(plan['price_cents'] or 0) * quantity
    if applied and applied >= amount:
        raise ValueError('抵扣金额必须小于订单总额；余额充足可选余额支付')
    conn.execute(
        'INSERT INTO orders(order_no,user_id,plan_id,plan_name,quantity,amount_cents,channel,'
        'created_at,expires_at,plan_snapshot,balance_applied_cents) VALUES (?,?,?,?,?,?,?,?,?,?,?)',
        (order_no, user['id'], plan['id'], plan['name'], quantity, amount, channel, now,
         now + (86400 if applied else 1800), json.dumps(_terms(plan), ensure_ascii=False), applied))
    return conn.execute('SELECT * FROM orders WHERE order_no=?', (order_no,)).fetchone()


def purchase_with_balance(user, plan, quantity=1):
    import wallet
    with db.write_transaction() as conn:
        order = _create_order(conn, user, plan, 'balance', quantity)
        wallet.debit(user['id'], order['amount_cents'], note=f"购买 {order['plan_name']}",
                     ref=order['order_no'], conn=conn)
        result = _settle(conn, order, 'balance', '')
    db.audit('order.paid', order['order_no'], actor_id=user['id'])
    return result


def _settle(conn, order, trade_no, raw):
    now = int(time.time())
    if order['kind'] == 'topup':
        import wallet
        wallet.credit(order['user_id'], order['amount_cents'], 'topup', note='余额充值',
                      ref=order['order_no'], conn=conn)
    else:
        snapshot = _object(order['plan_snapshot'])
        if snapshot.get('id') != order['plan_id']:
            raise ValueError('订单缺少原始套餐记录，未完成结算，请联系管理员核对')
        apply_plan(order['user_id'], snapshot, order['order_no'], quantity=order['quantity'],
                   conn=conn, now=now)
    conn.execute("UPDATE orders SET status='paid', paid_at=?, trade_no=?, raw=? WHERE order_no=?",
                 (now, trade_no or order['trade_no'], raw[:4000], order['order_no']))
    return order_json(conn.execute('SELECT * FROM orders WHERE order_no=?', (order['order_no'],)).fetchone())


def mark_paid(order_no: str, trade_no: str = "", raw: str = "", *,
              manual_received_cents: int | None = None) -> dict[str, Any] | None:
    """Settle an order and its associated balance/grant atomically."""
    with db.write_transaction() as conn:
        row = conn.execute("SELECT * FROM orders WHERE order_no=?", (order_no,)).fetchone()
        if not row:
            return None
        if row['status'] != 'pending' or row['channel'] == 'balance':
            return order_json(row)
        if row['balance_applied_cents'] and row['expires_at'] <= int(time.time()):
            _close_pending(conn, row, 'expired')
            return order_json(conn.execute('SELECT * FROM orders WHERE order_no=?', (order_no,)).fetchone())
        if row['balance_applied_cents']:
            due = row['amount_cents'] - row['balance_applied_cents']
            if row['channel'] != 'manual' or type(manual_received_cents) is not int or manual_received_cents != due:
                raise ValueError('请核实实际转账差额后再确认到账')
        result = _settle(conn, row, trade_no, raw)
    db.audit('order.paid', order_no, actor_id=row['user_id'])
    return result


def close_order(order_no: str, *, status: str = 'closed', user_id: int | None = None) -> bool:
    if status not in ('closed', 'canceled', 'expired'):
        raise ValueError('无效的订单状态')
    with db.write_transaction() as conn:
        order = conn.execute('SELECT * FROM orders WHERE order_no=?', (order_no,)).fetchone()
        if not order or order['status'] != 'pending' or (user_id is not None and order['user_id'] != user_id):
            return False
        if status == 'expired' and (not order['balance_applied_cents'] or order['expires_at'] > int(time.time())):
            return False
        _close_pending(conn, order, status)
    return True


def _close_pending(conn, order, status):
    if order['balance_applied_cents']:
        import wallet
        wallet.credit(order['user_id'], order['balance_applied_cents'], 'order_release',
                      note='未完成订单退回抵扣余额', ref=order['order_no'], conn=conn)
    conn.execute('UPDATE orders SET status=? WHERE order_no=?', (status, order['order_no']))


def expire_mixed_orders(user_id: int | None = None) -> int:
    query = "SELECT order_no FROM orders WHERE status='pending' AND balance_applied_cents>0 AND expires_at<=?"
    args = (int(time.time()),)
    if user_id is not None:
        query += ' AND user_id=?'
        args += (user_id,)
    with db.db() as conn:
        rows = conn.execute(query, args).fetchall()
    return sum(close_order(row['order_no'], status='expired') for row in rows)


def user_orders(user_id: int, limit: int = 20) -> list[dict[str, Any]]:
    with db.db() as conn:
        rows = conn.execute(
            "SELECT * FROM orders WHERE user_id=? ORDER BY id DESC LIMIT ?",
            (user_id, limit)).fetchall()
    return [order_json(r) for r in rows]
