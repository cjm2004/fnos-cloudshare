"""每日签到与每日抽奖。"""
from __future__ import annotations

import random
import time
from datetime import date, timedelta
from typing import Any

import db

DAY_FMT = "%Y-%m-%d"


def today() -> str:
    return time.strftime(DAY_FMT)


def month_days() -> tuple[str, int]:
    """返回 (YYYY-MM, 当月天数)。"""
    now = time.localtime()
    y, m = now.tm_year, now.tm_mon
    # 当月天数
    if m == 12:
        nxt = (y + 1, 1)
    else:
        nxt = (y, m + 1)
    import calendar
    days = calendar.monthrange(y, m)[1]
    return f"{y:04d}-{m:02d}", days


# --------------------------------------------------------------------------
# 签到
# --------------------------------------------------------------------------
def checkin_status(user_id: int) -> dict[str, Any]:
    ym, days = month_days()
    with db.db() as conn:
        rows = conn.execute(
            "SELECT day, reward_bytes FROM checkins WHERE user_id=? AND day LIKE ? ORDER BY day",
            (user_id, ym + "%")).fetchall()
    signed = {r["day"]: int(r["reward_bytes"] or 0) for r in rows}
    today_key = today()
    mn, mx = reward_range()
    emn, emx = egress_range()
    st = streak(user_id, day=today_key)
    with db.db() as conn:
        hist = conn.execute(
            "SELECT day, reward_bytes, COALESCE(egress_bytes,0) AS egress_bytes "
            "FROM checkins WHERE user_id=? ORDER BY day DESC LIMIT 60",
            (user_id,)).fetchall()
    history = [{"day": r["day"], "reward_bytes": int(r["reward_bytes"] or 0),
                "reward_text": human(int(r["reward_bytes"] or 0)),
                "egress_bytes": int(r["egress_bytes"] or 0),
                "egress_text": human(int(r["egress_bytes"] or 0))} for r in hist]
    return {
        "days": days,
        "month": ym,
        "history": history,
        "signed": signed,
        "signed_today": today_key in signed,
        "min_bytes": mn,
        "max_bytes": mx,
        "reward_text": human(mn) + " ~ " + human(mx) if mx > mn else human(mx),
        "egress_min_bytes": emn,
        "egress_max_bytes": emx,
        "egress_reward_text": (human(emn) + " ~ " + human(emx)) if emx > emn else human(emx),
        "streak": st,
        "count": len(signed),
    }


def reward_range() -> tuple[int, int]:
    mn = int(db.get_setting("checkin_reward_min_bytes", 0) or 0)
    mx = int(db.get_setting("checkin_reward_max_bytes", 0) or 0)
    return min(mn, mx), max(mn, mx)


def egress_range() -> tuple[int, int]:
    mn = int(db.get_setting("checkin_egress_min_bytes", 0) or 0)
    mx = int(db.get_setting("checkin_egress_max_bytes", 0) or 0)
    return min(mn, mx), max(mn, mx)


def streak(user_id: int, *, day: str | None = None, include_today: bool = True) -> int:
    """已签时从今天算，否则从昨天算；奖励权重始终从昨天算。"""
    day = day or today()
    with db.db() as conn:
        rows = conn.execute(
            "SELECT day FROM checkins WHERE user_id=? AND day<=?",
            (user_id, day)).fetchall()
    days = {r["day"] for r in rows}
    d = date.fromisoformat(day)
    if not include_today or day not in days:
        d -= timedelta(days=1)
    n = 0
    while d.strftime(DAY_FMT) in days:
        n += 1
        d -= timedelta(days=1)
    return n


def roll_reward(mn: int, mx: int, streak_days: int) -> int:
    """按连签天数加权：连签越久，越接近上限。"""
    if mx <= 0:
        return 0
    if mn >= mx:
        return mx
    samples = max(1, streak_days + 1)
    best = 0.0
    for _ in range(samples):
        best = max(best, random.random())
    return int(mn + (mx - mn) * best)


def human(b: int) -> str:
    if not b:
        return "0 B"
    gb = b / 1073741824
    if gb >= 1:
        if gb < 10:
            return f"{gb:.2f}".rstrip("0").rstrip(".") + " GB"
        return f"{gb:.0f} GB"
    mb = b / 1048576
    return f"{mb:.0f} MB"


def do_checkin(user_id: int) -> dict[str, Any]:
    day = today()
    mn, mx = reward_range()
    emn, emx = egress_range()
    st = streak(user_id, day=day, include_today=False)
    reward = roll_reward(mn, mx, st)
    egress = roll_reward(emn, emx, st)
    with db.db() as conn:
        exists = conn.execute("SELECT 1 FROM checkins WHERE user_id=? AND day=?",
                              (user_id, day)).fetchone()
        if exists:
            raise ValueError("今天已经签到过了")
        conn.execute("INSERT INTO checkins(user_id,day,reward_bytes,egress_bytes,created_at) "
                     "VALUES (?,?,?,?,?)",
                     (user_id, day, reward, egress, int(time.time())))
    import grants
    if reward > 0:
        grants.create_grant(user_id, "quota", title=f"签到奖励 {day}",
                            note="每日签到赠送的转存容量，点击「使用」后生效。",
                            bytes_total=reward, speed_kbps=0, expires_at=0, created_by=0)
    if egress > 0:
        grants.create_grant(user_id, "egress", title=f"签到奖励 {day}",
                            note="每日签到赠送的下载流量，点击「使用」后生效。",
                            bytes_total=egress, speed_kbps=0, expires_at=0, created_by=0)
    db.audit("checkin", f"uid {user_id} 转存{human(reward)} 下载{human(egress)}", actor_id=user_id)
    return {"day": day, "reward_bytes": reward, "reward_text": human(reward),
             "egress_bytes": egress, "egress_text": human(egress), "streak": st + 1}


# --------------------------------------------------------------------------
# 抽奖
# --------------------------------------------------------------------------
def prize_json(row) -> dict[str, Any]:
    return {"id": row["id"], "name": row["name"],
            "bytes": int(row["bytes"] or 0), "text": human(row["bytes"]),
            "egress_bytes": int(row["egress_bytes"] or 0), "egress_text": human(row["egress_bytes"]),
            "weight": int(row["weight"] or 1), "enabled": bool(row["enabled"]),
            "sort": int(row["sort"] or 0)}


def list_prizes(enabled_only: bool = True) -> list[dict[str, Any]]:
    sql = "SELECT * FROM lottery_prizes"
    if enabled_only:
        sql += " WHERE enabled=1"
    sql += " ORDER BY sort ASC, id ASC"
    with db.db() as conn:
        rows = conn.execute(sql).fetchall()
    return [prize_json(r) for r in rows]


def lottery_status(user_id: int) -> dict[str, Any]:
    day = today()
    with db.db() as conn:
        row = conn.execute("SELECT 1 FROM lottery_records WHERE user_id=? AND day=?",
                           (user_id, day)).fetchone()
    with db.db() as conn:
        hist = conn.execute(
            "SELECT prize_name, bytes, COALESCE(egress_bytes,0) AS egress_bytes, created_at "
            "FROM lottery_records "
            "WHERE user_id=? ORDER BY id DESC LIMIT 60", (user_id,)).fetchall()
    history = [{"prize_name": r["prize_name"] or "奖项",
                "bytes": int(r["bytes"] or 0),
                "text": human(int(r["bytes"] or 0)),
                "egress_bytes": int(r["egress_bytes"] or 0),
                "egress_text": human(int(r["egress_bytes"] or 0)),
                "created_at": int(r["created_at"] or 0)} for r in hist]
    return {
        "prizes": list_prizes(True),
        "drawn_today": bool(row),
        "history": history,
    }


def do_lottery(user_id: int) -> dict[str, Any]:
    day = today()
    with db.db() as conn:
        exists = conn.execute("SELECT 1 FROM lottery_records WHERE user_id=? AND day=?",
                              (user_id, day)).fetchone()
        if exists:
            raise ValueError("今天已经抽过奖了")
        prizes = [dict(r) for r in conn.execute(
            "SELECT * FROM lottery_prizes WHERE enabled=1").fetchall()]
        if not prizes:
            raise ValueError("暂无奖项")
        total = sum(int(p["weight"] or 1) for p in prizes)
        pick = random.randint(1, max(1, total))
        acc = 0
        chosen = prizes[-1]
        for p in prizes:
            acc += int(p["weight"] or 1)
            if pick <= acc:
                chosen = p
                break
        conn.execute("INSERT INTO lottery_records(user_id,prize_id,prize_name,bytes,egress_bytes,day,created_at) "
                     "VALUES (?,?,?,?,?,?,?)",
                     (user_id, chosen["id"], chosen["name"], int(chosen["bytes"] or 0),
                      int(chosen.get("egress_bytes") or 0), day, int(time.time())))
    import grants
    if int(chosen["bytes"] or 0) > 0:
        grants.create_grant(user_id, "quota", title=f"抽奖奖励 {day}",
                            note="每日抽奖获得的转存容量，点击「使用」后生效。",
                            bytes_total=int(chosen["bytes"] or 0), speed_kbps=0,
                            expires_at=0, created_by=0)
    if int(chosen.get("egress_bytes") or 0) > 0:
        grants.create_grant(user_id, "egress", title=f"抽奖奖励 {day}",
                            note="每日抽奖获得的下载流量，点击「使用」后生效。",
                            bytes_total=int(chosen.get("egress_bytes") or 0), speed_kbps=0,
                            expires_at=0, created_by=0)
    db.audit("lottery", f"uid {user_id} {chosen['name']}", actor_id=user_id)
    return {"day": day, "prize": prize_json(chosen), "drawn_today": True}


def save_prizes(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    with db.db() as conn:
        conn.execute("DELETE FROM lottery_prizes")
        for it in items:
            name = str(it.get("name") or "").strip()[:30] or "奖项"
            conn.execute(
                "INSERT INTO lottery_prizes(name,bytes,egress_bytes,weight,enabled,sort) "
                "VALUES (?,?,?,?,?,?)",
                (name, max(0, int(it.get("bytes") or 0)),
                 max(0, int(it.get("egress_bytes") or 0)),
                 max(1, min(1000, int(it.get("weight") or 1))),
                 1 if it.get("enabled", True) else 0,
                 max(0, int(it.get("sort") or 0))))
    return list_prizes(False)
