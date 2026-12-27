import hmac
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text

STATUSES = ["Present", "Absent", "Late", "Leave"]

st.set_page_config(page_title="Online Student Attendance", page_icon="📋", layout="wide")


# ---------- Database ----------

def get_engine(url):
    engine = create_engine(url, pool_pre_ping=True)
    with engine.begin() as c:
        c.execute(text("""CREATE TABLE IF NOT EXISTS students (
            roll_no TEXT PRIMARY KEY, name TEXT NOT NULL, class_name TEXT NOT NULL)"""))
        c.execute(text("""CREATE TABLE IF NOT EXISTS attendance (
            roll_no TEXT NOT NULL, day TEXT NOT NULL, status TEXT NOT NULL,
            PRIMARY KEY (roll_no, day))"""))
    return engine


def add_student(engine, roll_no, name, class_name):
    """Returns False if the roll number already exists."""
    with engine.begin() as c:
        result = c.execute(text("""INSERT INTO students VALUES (:r, :n, :c)
            ON CONFLICT (roll_no) DO NOTHING"""),
            {"r": roll_no, "n": name, "c": class_name})
    return result.rowcount == 1


def delete_student(engine, roll_no):
    with engine.begin() as c:
        c.execute(text("DELETE FROM attendance WHERE roll_no = :r"), {"r": roll_no})
        c.execute(text("DELETE FROM students WHERE roll_no = :r"), {"r": roll_no})


def list_students(engine):
    with engine.connect() as c:
        return pd.read_sql(text("SELECT * FROM students ORDER BY class_name, roll_no"), c)


def day_status(engine, day):
    with engine.connect() as c:
        rows = c.execute(text("SELECT roll_no, status FROM attendance WHERE day = :d"), {"d": day})
        return {r.roll_no: r.status for r in rows}


def save_attendance(engine, day, records):
    """records: list of (roll_no, status). Saving again updates the same day."""
    with engine.begin() as c:
        for roll_no, status in records:
            c.execute(text("""INSERT INTO attendance VALUES (:r, :d, :s)
                ON CONFLICT (roll_no, day) DO UPDATE SET status = excluded.status"""),
                {"r": roll_no, "d": day, "s": status})


def report(engine, start, end):
    query = text("""SELECT a.day, s.class_name, s.roll_no, s.name, a.status
        FROM attendance a JOIN students s ON s.roll_no = a.roll_no
        WHERE a.day BETWEEN :a AND :b ORDER BY a.day, s.class_name, s.roll_no""")
    with engine.connect() as c:
        return pd.read_sql(query, c, params={"a": start, "b": end})


# ---------- App ----------

def secret(key, default=""):
    try:
        return st.secrets.get(key, default)
    except FileNotFoundError:
        return default


@st.cache_resource
def engine_for(url):
    return get_engine(url)


def login():
    st.title("📋 Student Attendance")
    password = str(secret("ADMIN_PASSWORD"))
    if not password:
        st.error("ADMIN_PASSWORD set nahi hai. Secrets mein add karein (README dekhein).")
        st.stop()
    with st.form("login"):
        entered = st.text_input("Teacher password", type="password")
        if st.form_submit_button("Login"):
            if hmac.compare_digest(entered.encode(), password.encode()):
                st.session_state.logged_in = True
                st.rerun()
            st.error("Password ghalat hai.")


def students_page(engine):
    st.header("Students")
    with st.form("add", clear_on_submit=True):
        roll = st.text_input("Roll number")
        name = st.text_input("Name")
        class_name = st.text_input("Class (misal: 10-A)")
        if st.form_submit_button("Add student"):
            values = [roll.strip(), name.strip(), class_name.strip()]
            if not all(values):
                st.warning("Teeno fields bharein.")
            elif add_student(engine, *values):
                st.success(f"{values[1]} add ho gaya.")
            else:
                st.error("Yeh roll number pehle se maujood hai.")
    data = list_students(engine)
    if data.empty:
        st.info("Abhi koi student nahi. Upar form se add karein.")
        return
    st.dataframe(data, hide_index=True)
    victim = st.selectbox("Student delete karein", data["roll_no"], index=None)
    sure = st.checkbox("Haan, is student aur us ka record delete kar dein")
    if st.button("Delete", disabled=not (victim and sure)):
        delete_student(engine, victim)
        st.rerun()


def mark_page(engine, today):
    st.header("Attendance lagayein")
    data = list_students(engine)
    if data.empty:
        st.info("Pehle Students page par students add karein.")
        return
    class_name = st.selectbox("Class", sorted(data["class_name"].unique()))
    day = st.date_input("Date", today, max_value=today).isoformat()
    saved = day_status(engine, day)
    table = data[data["class_name"] == class_name][["roll_no", "name"]].copy()
    table["status"] = [saved.get(r, "Present") for r in table["roll_no"]]
    edited = st.data_editor(
        table,
        hide_index=True,
        disabled=["roll_no", "name"],
        column_config={"status": st.column_config.SelectboxColumn(
            "status", options=STATUSES, required=True)},
        key=f"editor-{class_name}-{day}",
    )
    if st.button("Save attendance", type="primary"):
        save_attendance(engine, day, list(zip(edited["roll_no"], edited["status"])))
        st.success("Attendance save ho gayi.")


def summarize(data):
    counts = pd.crosstab(data["roll_no"], data["status"]).reindex(columns=STATUSES, fill_value=0)
    attended = counts["Present"] + counts["Late"]
    counts["percent"] = (attended / counts.sum(axis=1) * 100).round(1)
    return counts


def ai_summary(counts):
    key = secret("GEMINI_API_KEY")
    if not key:
        st.warning("GEMINI_API_KEY secrets mein add karein.")
        return
    prompt = ("You are helping a teacher. Write a short attendance summary in Roman Urdu. "
              "Mention students below 75 percent. Use only this data:\n" + counts.to_csv())
    try:
        from google import genai
        client = genai.Client(api_key=key)
        answer = client.models.generate_content(
            model=secret("GEMINI_MODEL", "gemini-3.8-flash"), contents=prompt)
        st.write(answer.text or "AI se koi jawab nahi aaya.")
    except Exception as error:
        st.error(f"AI summary nahi ban saki: {error}")


def reports_page(engine, today):
    st.header("Reports")
    left, right = st.columns(2)
    start = left.date_input("From", today - timedelta(days=30))
    end = right.date_input("To", today)
    if start > end:
        st.error("'From' date 'To' date se pehle honi chahiye.")
        return
    data = report(engine, start.isoformat(), end.isoformat())
    if data.empty:
        st.info("In dates mein koi record nahi.")
        return
    counts = summarize(data)
    names = data.drop_duplicates("roll_no").set_index("roll_no")[["name", "class_name"]]
    st.dataframe(names.join(counts))
    st.bar_chart(counts["percent"])
    st.download_button("CSV download karein", data.to_csv(index=False).encode("utf-8-sig"),
                       "attendance.csv", "text/csv")
    st.caption("AI ko sirf roll numbers aur ginti bheji jati hai, naam nahi.")
    if st.button("AI summary banayein"):
        ai_summary(counts)


def main():
    if not st.session_state.get("logged_in"):
        login()
        return
    engine = engine_for(secret("DATABASE_URL", "sqlite:///attendance.db"))
    today = datetime.now(ZoneInfo("Asia/Karachi")).date()
    page = st.sidebar.radio("Menu", ["Attendance", "Students", "Reports"])
    if st.sidebar.button("Logout"):
        st.session_state.clear()
        st.rerun()
    if page == "Students":
        students_page(engine)
    elif page == "Attendance":
        mark_page(engine, today)
    else:
        reports_page(engine, today)


main()
