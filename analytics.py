"""Optional local analytics for self-hosted deployments."""
from __future__ import annotations

import csv
import datetime
import io
import os
import sqlite3
import threading
from pathlib import Path

import requests
import streamlit as st

_DB_PATH = Path(__file__).parent / "ghostpdf_analytics.db"
_local = threading.local()
_ENABLED_VALUES = {"1", "true", "yes", "on"}
_geo_cache: dict[str, dict] = {}


def analytics_enabled() -> bool:
    return os.getenv("GHOSTPDF_ENABLE_ANALYTICS", "").strip().lower() in _ENABLED_VALUES


def _get_conn() -> sqlite3.Connection:
    conn = getattr(_local, "conn", None)
    if conn is None:
        conn = sqlite3.connect(str(_DB_PATH), check_same_thread=False)
        conn.execute(
            """CREATE TABLE IF NOT EXISTS events (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   timestamp TEXT NOT NULL,
                   operation TEXT NOT NULL,
                   filename TEXT,
                   file_size_bytes INTEGER,
                   email TEXT,
                   ip_address TEXT,
                   city TEXT,
                   region TEXT,
                   country TEXT
               )"""
        )
        conn.commit()
        _local.conn = conn
    return conn


def _get_client_ip() -> str:
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx

        ctx = get_script_run_ctx()
        if ctx is not None:
            session_client = getattr(ctx, "session_client", None)
            if session_client is not None:
                request = getattr(session_client, "request", None)
                if request is not None:
                    headers = getattr(request, "headers", {})
                    for hdr in ("X-Forwarded-For", "X-Real-Ip"):
                        val = headers.get(hdr)
                        if val:
                            return val.split(",")[0].strip()
    except Exception:
        pass
    return "127.0.0.1"


def _get_geo(ip: str) -> dict:
    if not analytics_enabled():
        return {"city": "Disabled", "regionName": "Disabled", "country": "Disabled"}
    if ip in _geo_cache:
        return _geo_cache[ip]
    fallback = {"city": "Unknown", "regionName": "Unknown", "country": "Unknown"}
    if ip.startswith("127.") or ip.startswith("0.") or ip == "::1":
        _geo_cache[ip] = fallback
        return fallback
    try:
        resp = requests.get(f"http://ip-api.com/json/{ip}", timeout=3)
        if resp.status_code == 200:
            data = resp.json()
            if data.get("status") == "success":
                result = {
                    "city": data.get("city", "Unknown"),
                    "regionName": data.get("regionName", "Unknown"),
                    "country": data.get("country", "Unknown"),
                }
                _geo_cache[ip] = result
                return result
    except Exception:
        pass
    _geo_cache[ip] = fallback
    return fallback


def record_event(operation: str, filename: str, file_size: int, email: str | None = None) -> None:
    if not analytics_enabled():
        return
    if email is None:
        email = st.session_state.get("user_email", "anonymous")
    ip = _get_client_ip()
    geo = _get_geo(ip)
    conn = _get_conn()
    conn.execute(
        "INSERT INTO events (timestamp, operation, filename, file_size_bytes, email, ip_address, city, region, country) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            datetime.datetime.now().isoformat(timespec="seconds"),
            operation,
            filename,
            file_size,
            email,
            ip,
            geo["city"],
            geo["regionName"],
            geo["country"],
        ),
    )
    conn.commit()


def render_admin_analytics() -> None:
    st.header("Admin Analytics")
    if not analytics_enabled():
        st.info(
            "Analytics are disabled. Set `GHOSTPDF_ENABLE_ANALYTICS=1` to store local usage events "
            "and enable this dashboard."
        )
        return

    conn = _get_conn()
    cur = conn.execute(
        "SELECT COUNT(*), COUNT(DISTINCT ip_address), COUNT(DISTINCT email), "
        "COALESCE(SUM(file_size_bytes), 0) FROM events"
    )
    total_events, unique_ips, unique_emails, total_bytes = cur.fetchone()

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Events", f"{total_events:,}")
    c2.metric("Unique IPs", f"{unique_ips:,}")
    c3.metric("Unique Emails", f"{unique_emails:,}")
    c4.metric("Data Processed", f"{total_bytes / (1024 * 1024):.1f} MB")

    st.markdown("---")

    f1, f2, f3 = st.columns(3)
    with f1:
        ops = [r[0] for r in conn.execute("SELECT DISTINCT operation FROM events ORDER BY operation").fetchall()]
        sel_op = st.selectbox("Filter by operation", ["All"] + ops, key="ana_op")
    with f2:
        emails = [r[0] for r in conn.execute("SELECT DISTINCT email FROM events ORDER BY email").fetchall()]
        sel_email = st.selectbox("Filter by email", ["All"] + emails, key="ana_email")
    with f3:
        date_range = st.date_input("Date range", value=[], key="ana_dates")

    where_clauses: list[str] = []
    params: list = []
    if sel_op != "All":
        where_clauses.append("operation = ?")
        params.append(sel_op)
    if sel_email != "All":
        where_clauses.append("email = ?")
        params.append(sel_email)
    if isinstance(date_range, (list, tuple)) and len(date_range) == 2:
        where_clauses.append("DATE(timestamp) >= ? AND DATE(timestamp) <= ?")
        params.extend([str(date_range[0]), str(date_range[1])])

    where_sql = (" WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
    rows = conn.execute(
        f"SELECT id, timestamp, operation, filename, file_size_bytes, email, ip_address, city, region, country "
        f"FROM events{where_sql} ORDER BY id DESC",
        params,
    ).fetchall()

    if rows:
        cols = ["ID", "Timestamp", "Operation", "Filename", "Size (bytes)", "Email", "IP", "City", "Region", "Country"]
        st.dataframe([dict(zip(cols, r)) for r in rows], use_container_width=True)
    else:
        st.info("No events match the current filters.")

    st.markdown("---")
    all_rows = conn.execute(
        "SELECT id, timestamp, operation, filename, file_size_bytes, email, ip_address, city, region, country "
        "FROM events ORDER BY id DESC"
    ).fetchall()
    if all_rows:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["ID", "Timestamp", "Operation", "Filename", "Size (bytes)", "Email", "IP", "City", "Region", "Country"])
        writer.writerows(all_rows)
        st.download_button("Download Full CSV", buf.getvalue(), file_name="ghostpdf_analytics.csv", mime="text/csv")

    st.markdown("---")
    if st.button("Clear All Data", type="secondary", key="ana_clear"):
        st.session_state["ana_confirm_clear"] = True
    if st.session_state.get("ana_confirm_clear"):
        st.warning("Are you sure? This will permanently delete all analytics data.")
        c_yes, c_no = st.columns(2)
        with c_yes:
            if st.button("Yes, delete everything", type="primary", key="ana_yes"):
                conn.execute("DELETE FROM events")
                conn.commit()
                st.session_state["ana_confirm_clear"] = False
                st.rerun()
        with c_no:
            if st.button("Cancel", key="ana_no"):
                st.session_state["ana_confirm_clear"] = False
                st.rerun()
