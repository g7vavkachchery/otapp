import datetime
import io
import os
import re
from typing import Iterable, Tuple

import fitz  # PyMuPDF
import pandas as pd
import streamlit as st

# ----------------- PAGE CONFIGURATION -----------------
st.set_page_config(
    page_title="General 35 A | OT Studio",
    page_icon="📄",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ----------------- SRI LANKAN HOLIDAYS (2026) -----------------
# Sources: Gazette / CBSL 2026 calendar (editable per month in UI)
SRI_LANKA_HOLIDAYS_2026 = {
    datetime.date(2026, 1, 3): "Duruthu Full Moon Poya Day",
    datetime.date(2026, 1, 15): "Tamil Thai Pongal Day",
    datetime.date(2026, 2, 1): "Navam Full Moon Poya Day",
    datetime.date(2026, 2, 4): "Independence Day",
    datetime.date(2026, 2, 15): "Maha Sivarathri Day",
    datetime.date(2026, 3, 2): "Medin Full Moon Poya Day",
    datetime.date(2026, 3, 21): "Id-Ul-Fitr (Ramazan)",
    datetime.date(2026, 4, 1): "Bak Full Moon Poya Day",
    datetime.date(2026, 4, 3): "Good Friday",
    datetime.date(2026, 4, 13): "Day Prior to Sinhala & Tamil New Year",
    datetime.date(2026, 4, 14): "Sinhala & Tamil New Year Day",
    datetime.date(2026, 5, 1): "Vesak Full Moon Poya & May Day",
    datetime.date(2026, 5, 2): "Day Following Vesak Poya (Mercantile)",
    datetime.date(2026, 5, 28): "Id-Ul-Alha (Hadji)",
    datetime.date(2026, 5, 30): "Adhi Poson Full Moon Poya Day",
    datetime.date(2026, 5, 31): "Public Holiday (Post-Vesak Observance)",
    datetime.date(2026, 6, 29): "Poson Full Moon Poya Day",
    datetime.date(2026, 7, 29): "Esala Full Moon Poya Day",
    datetime.date(2026, 8, 26): "Milad-Un-Nabi",
    datetime.date(2026, 8, 27): "Nikini Full Moon Poya Day",
    datetime.date(2026, 9, 26): "Binara Full Moon Poya Day",
    datetime.date(2026, 10, 25): "Vap Full Moon Poya Day",
    datetime.date(2026, 11, 8): "Deepavali Festival Day",
    datetime.date(2026, 11, 24): "Il Full Moon Poya Day",
    datetime.date(2026, 12, 23): "Unduvap Full Moon Poya Day",
    datetime.date(2026, 12, 25): "Christmas Day",
}

# ----------------- CREATIVE UI STYLING -----------------
st.markdown(
    """
    <style>
        .stApp {
            background:
                radial-gradient(circle at 10% 0%, rgba(14, 116, 144, 0.08), transparent 40%),
                radial-gradient(circle at 90% 10%, rgba(217, 119, 6, 0.08), transparent 38%),
                #f8fafc;
        }
        .hero-banner {
            background: linear-gradient(125deg, #0f172a 0%, #155e75 58%, #0e7490 100%);
            color: #ffffff;
            padding: 1.6rem 2rem;
            border-radius: 18px;
            box-shadow: 0 14px 34px rgba(15, 23, 42, 0.16);
            margin-bottom: 1.2rem;
        }
        .hero-badge {
            display: inline-block;
            background: rgba(255, 255, 255, 0.16);
            border: 1px solid rgba(255, 255, 255, 0.25);
            padding: 0.22rem 0.7rem;
            border-radius: 999px;
            font-size: 0.78rem;
            letter-spacing: 0.04em;
            margin-bottom: 0.55rem;
        }
        .hero-title { margin: 0; font-size: 1.75rem; font-weight: 700; }
        .hero-sub { margin: 0.35rem 0 0; color: rgba(255, 255, 255, 0.86); font-size: 0.98rem; }
        .kpi-card {
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-left: 5px solid #0e7490;
            border-radius: 14px;
            padding: 0.95rem 1.15rem;
            box-shadow: 0 4px 14px rgba(15, 23, 42, 0.05);
        }
        .kpi-card.warn { border-left-color: #d97706; }
        .kpi-label { font-size: 0.78rem; text-transform: uppercase; color: #64748b; font-weight: 600; }
        .kpi-value { font-size: 1.45rem; font-weight: 700; color: #0f172a; margin-top: 0.15rem; }
        .kpi-note { font-size: 0.8rem; color: #475569; margin-top: 0.15rem; }
        .stButton>button {
            width: 100%; border-radius: 10px; font-weight: 700;
            background: linear-gradient(90deg, #0f766e 0%, #0e7490 100%);
            color: #fff; border: none; height: 50px;
        }
        .stDownloadButton>button {
            width: 100%; border-radius: 10px; font-weight: 700;
            height: 48px; border: 2px solid #0e7490; color: #0e7490; background: #fff;
        }
        .doc-preview img {
            border: 1px solid #cbd5e1; border-radius: 12px;
            box-shadow: 0 12px 28px rgba(15, 23, 42, 0.12);
        }
    </style>
    """,
    unsafe_allow_html=True,
)

# ----------------- HELPER FUNCTIONS -----------------
def number_to_words(amount: float) -> str:
    units = [
        "", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten",
        "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen",
    ]
    tens = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]

    def _below_thousand(n: int) -> str:
        if n == 0:
            return ""
        if n < 20:
            return units[n]
        if n < 100:
            return tens[n // 10] + (" " + units[n % 10] if n % 10 else "")
        return units[n // 100] + " Hundred" + (" " + _below_thousand(n % 100) if n % 100 else "")

    def _convert(n: int) -> str:
        if n == 0:
            return "Zero"
        parts = []
        if n >= 1_000_000:
            parts.append(_below_thousand(n // 1_000_000) + " Million")
            n %= 1_000_000
        if n >= 1_000:
            parts.append(_below_thousand(n // 1_000) + " Thousand")
            n %= 1_000
        if n > 0:
            parts.append(_below_thousand(n))
        return " ".join(parts)

    rupees = int(amount)
    cents = int(round((amount - rupees) * 100))
    rupees_words = _convert(rupees) + (" Rupee" if rupees == 1 else " Rupees")
    if cents > 0:
        cents_words = _convert(cents) + (" Cent" if cents == 1 else " Cents")
        return f"{rupees_words} and {cents_words}"
    return f"{rupees_words} Only"


def format_time_no_seconds(time_val) -> str:
    s = str(time_val).strip()
    if pd.isna(time_val) or s in ["nan", "None", "", "-"]:
        return ""
    if ":" in s:
        parts = s.split(":")
        if len(parts) >= 2:
            return f"{parts[0].zfill(2)}:{parts[1].zfill(2)}"
    return s


def parse_time_minutes(val):
    if pd.isna(val):
        return None
    s = str(val).strip()
    if s in ["", "-", "nan", "None", "NaT"]:
        return None
    if isinstance(val, datetime.time):
        return val.hour * 60 + val.minute + val.second / 60.0
    if isinstance(val, datetime.datetime):
        return val.hour * 60 + val.minute + val.second / 60.0
    if isinstance(val, (int, float)):
        # Excel fractional day
        return float(val) * 24.0 * 60.0
    m = re.match(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$", s)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2)) + int(m.group(3) or 0) / 60.0
    dt = pd.to_datetime(s, errors="coerce")
    if pd.notna(dt):
        return dt.hour * 60 + dt.minute + dt.second / 60.0
    return None


def parse_date_safe(val):
    if isinstance(val, datetime.datetime):
        return val.date()
    if isinstance(val, datetime.date):
        return val
    dt = pd.to_datetime(val, errors="coerce")
    return dt.date() if pd.notna(dt) else None


def resolve_template_path() -> str:
    for candidate in ("gen-35a-cpy.pdf", "gen-35a.pdf"):
        if os.path.exists(candidate):
            return candidate
    raise FileNotFoundError("Neither 'gen-35a-cpy.pdf' nor 'gen-35a.pdf' was found.")


# ----------------- ADAPTIVE PDF TYPOGRAPHY -----------------
def insert_fitted_textbox(
    page: fitz.Page,
    rect: fitz.Rect,
    text: str,
    max_fontsize: float = 10.0,
    min_fontsize: float = 5.5,
    align: int = fitz.TEXT_ALIGN_LEFT,
    fontname: str = "helv",
    color: Tuple[float, float, float] = (0, 0, 0),
) -> None:
    """Automatically scales font size and line spacing to fit inside rect."""
    text = "" if text is None else str(text).strip()
    if not text:
        return

    pad_x = min(1.5, rect.width * 0.04)
    pad_y = min(1.0, rect.height * 0.05)
    inner = fitz.Rect(rect.x0 + pad_x, rect.y0 + pad_y, rect.x1 - pad_x, rect.y1 - pad_y)
    if inner.width <= 1 or inner.height <= 1:
        inner = rect

    line_heights = (1.18, 1.08, 1.0, 0.94)
    steps = int((max_fontsize - min_fontsize) / 0.5) + 1
    sizes = [max_fontsize - i * 0.5 for i in range(steps)] + [min_fontsize]

    # Try fitting by reducing font size first, then adjusting line spacing
    for lh in line_heights:
        for fs in sizes:
            needed_lines = max(1, len(text.splitlines()))
            # Quick height guard against PyMuPDF clipping edge cases
            if needed_lines * fs * lh > inner.height * 1.45 and fs > min_fontsize:
                continue
            # Probe using a temporary/dry check via get_textbox or css-like estimation
            probe = fitz.open()
            p_page = probe.new_page(width=page.rect.width, height=page.rect.height)
            # PyMuPDF insert_textbox returns negative value if overflow occurs
            rc = p_page.insert_textbox(
                inner,
                text,
                fontsize=fs,
                fontname=fontname,
                align=align,
                color=color,
            )
            probe.close()
            if rc >= 0:
                # Adjust vertical offset slightly if lineheight is tighter than default
                adj_rect = fitz.Rect(
                    inner.x0,
                    inner.y0,
                    inner.x1,
                    inner.y0 + inner.height * (lh / 1.18),
                )
                page.insert_textbox(
                    adj_rect if lh < 1.18 else inner,
                    text,
                    fontsize=fs,
                    fontname=fontname,
                    align=align,
                    color=color,
                )
                return

    # Final fallback: min font size with tightest box
    page.insert_textbox(inner, text, fontsize=min_fontsize, fontname=fontname, align=align, color=color)


def insert_fitted_point(
    page: fitz.Page,
    point: fitz.Point,
    text: str,
    max_width: float,
    max_fontsize: float = 10.0,
    min_fontsize: float = 6.0,
    fontname: str = "helv",
) -> None:
    text = "" if text is None else str(text).strip()
    if not text:
        return
    fs = max_fontsize
    while fs > min_fontsize:
        width = fitz.get_text_length(text, fontname=fontname, fontsize=fs)
        if width <= max_width:
            break
        fs -= 0.5
    page.insert_text(point, text, fontsize=max(fs, min_fontsize), fontname=fontname)


# ----------------- ATTENDANCE FORMULA ENGINE -----------------
def calculate_ot_from_attendance(
    df_raw: pd.DataFrame,
    holiday_dates: Iterable[datetime.date],
) -> pd.DataFrame:
    """
    Implements the Excel =LET(...) OT calculation for raw attendance logs:
    Columns expected: No., Person ID, Name, Position, Department, Gender,
    Date, Day of Week, Timetable, First-In, Last-Out
    """
    holiday_set = set(holiday_dates)
    records = []

    for _, row in df_raw.iterrows():
        check_date = parse_date_safe(row.get("Date"))
        day_week = str(row.get("Day of Week", "")).strip()
        first_raw = str(row.get("First-In", "")).strip()
        last_raw = str(row.get("Last-Out", "")).strip()

        is_weekend = day_week in {"Sat.", "Sun.", "Sat", "Sun", "Saturday", "Sunday"}
        if check_date and check_date.weekday() in (5, 6):
            is_weekend = True
        is_holiday = bool(check_date and check_date in holiday_set)
        is_weekend_or_holiday = is_weekend or is_holiday

        first_missing = first_raw in {"", "-", "nan", "None", "NaT"}
        last_missing = last_raw in {"", "-", "nan", "None", "NaT"}

        status = "OK"
        hours = 0.0

        if first_missing and last_missing:
            status = "Holiday" if is_weekend_or_holiday else "On Leave"
        elif first_missing or last_missing:
            status = "Need to See Signatur Book & Update"
        else:
            clean_in = parse_time_minutes(row.get("First-In"))
            clean_out = parse_time_minutes(row.get("Last-Out"))
            if clean_in is None or clean_out is None:
                status = "Need to See Signatur Book & Update"
            else:
                if is_weekend_or_holiday:
                    ot_start = max(8 * 60 + 30, clean_in)
                else:
                    ot_start = max(16 * 60 + 15, clean_in + (7 * 60 + 45))
                raw_ot = max(0.0, clean_out - ot_start)
                rounded_ot = (raw_ot // 15.0) * 15.0  # FLOOR(Raw_OT, TIME(0,15,0))
                if rounded_ot < 60.0:
                    status = "No OT"
                    hours = 0.0
                else:
                    status = "OT Eligible"
                    hours = rounded_ot / 60.0

        records.append(
            {
                "Date": check_date.strftime("%Y-%m-%d") if check_date else str(row.get("Date", "")),
                "Day of Week": day_week,
                "Holiday": holiday_set.intersection({check_date}) and SRI_LANKA_HOLIDAYS_2026.get(check_date, "Custom") or "",
                "Start_Time": "" if first_missing else format_time_no_seconds(row.get("First-In")),
                "Out_Time": "" if last_missing else format_time_no_seconds(row.get("Last-Out")),
                "OT_Status": status,
                "Hours": round(hours, 2),
            }
        )

    return pd.DataFrame(records)


# ----------------- HERO HEADER -----------------
st.markdown(
    """
    <div class="hero-banner">
        <div class="hero-badge">SRI LANKA PUBLIC SECTOR PAYROLL • AUTO-FIT PDF</div>
        <h2 class="hero-title">General 35 A Overtime Voucher Studio</h2>
        <p class="hero-sub">Raw attendance formula engine, 2026 Sri Lankan holiday calendar, approved-hours cap, and adaptive voucher typography.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

# ----------------- STEP 1: UPLOAD & MODE -----------------
st.markdown("#### 1. Timesheet Source & Calculation Mode")
c_mode, c_up = st.columns([1.15, 1.85])

with c_mode:
    calc_mode = st.radio(
        "Input Format",
        options=[
            "Raw Attendance Log (Excel LET Formula)",
            "Pre-Calculated OT Hours (OT / Start-Out)",
        ],
        help="Raw mode expects: No., Person ID, Name, Position, Department, Gender, Date, Day of Week, Timetable, First-In, Last-Out.",
    )

with c_up:
    uploaded_excel = st.file_uploader(
        "Upload Timesheet (.xlsx, .xls, .csv)",
        type=["xlsx", "xls", "csv"],
    )

df_raw = pd.DataFrame()
auto_name, auto_dept, auto_pos = "A. B. Perera", "Vavuniya North DS Office", "ICT Assistant"

if uploaded_excel is not None:
    df_raw = pd.read_csv(uploaded_excel) if uploaded_excel.name.lower().endswith(".csv") else pd.read_excel(uploaded_excel)
    df_raw.columns = df_raw.columns.astype(str).str.strip()
    if not df_raw.empty:
        if "Name" in df_raw.columns and pd.notna(df_raw["Name"].iloc[0]):
            auto_name = str(df_raw["Name"].iloc[0])
        if "Department" in df_raw.columns and pd.notna(df_raw["Department"].iloc[0]):
            auto_dept = str(df_raw["Department"].iloc[0])
        if "Position" in df_raw.columns and pd.notna(df_raw["Position"].iloc[0]):
            auto_pos = str(df_raw["Position"].iloc[0])

# ----------------- STEP 2: EMPLOYEE, DATES & HOLIDAYS -----------------
st.markdown("#### 2. Employee Details, Approved Cap & Sri Lankan Holidays")
with st.expander("Employee, Salary & Overtime Request Details", expanded=True):
    col1, col2, col3 = st.columns(3)
    with col1:
        name = st.text_input("Name", value=auto_name)
        pay_unit = st.text_input("Pay Unit / Station")
    with col2:
        designation = st.text_input("Designation", value=auto_pos)
        salary_per_month = st.number_input("Salary Per Month (LKR)", value=45000.0, step=1000.0)
    with col3:
        place_of_work = st.text_input("Place of Work", value=auto_dept)
        ot_divisor = st.number_input("OT Rate Divisor", value=244.0)

    ot_rate_per_hour = (salary_per_month / ot_divisor) if ot_divisor > 0 else 0.0

    today = datetime.date.today()
    first_day = today.replace(day=1)
    next_month = first_day.replace(day=28) + datetime.timedelta(days=4)
    last_day = next_month - datetime.timedelta(days=next_month.day)

    d1, d2, d3, d4 = st.columns([1, 1, 1, 1])
    with d1:
        req_start_date = st.date_input("OT Month First Date", value=first_day)
    with d2:
        req_end_date = st.date_input("OT Month Last Date", value=last_day)
    with d3:
        approved_hours = st.number_input("No. of Hours Approved", min_value=0.0, value=0.0, step=1.0)
    with d4:
        cap_to_approved = st.checkbox(
            "Cap payable OT to approved hours",
            value=True,
            help="When enabled and Approved Hours > 0, payment is calculated on min(Total OT, Approved Hours).",
        )

    # Pre-load Sri Lankan holidays for the selected period
    period_holidays = [
        d for d in sorted(SRI_LANKA_HOLIDAYS_2026)
        if req_start_date <= d <= req_end_date
    ]
    holiday_options = {
        f"{d.strftime('%Y-%m-%d')} — {lbl}": d
        for d, lbl in sorted(SRI_LANKA_HOLIDAYS_2026.items())
    }
    default_holiday_labels = [f"{d.strftime('%Y-%m-%d')} — {SRI_LANKA_HOLIDAYS_2026[d]}" for d in period_holidays]

    selected_holiday_labels = st.multiselect(
        "Sri Lankan Holidays Applied (Pre-loaded for Selected Month)",
        options=list(holiday_options.keys()),
        default=default_holiday_labels,
    )
    active_holidays = {holiday_options[lbl] for lbl in selected_holiday_labels}

    task_description = st.text_area(
        "Task Description",
        value="System maintenance and technical support",
        height=68,
    )

# ----------------- STEP 3: CALCULATIONS -----------------
df_calc = pd.DataFrame()
flagged_rows = pd.DataFrame()
raw_total_hours = 0.0
payable_hours = 0.0
payable_amount = 0.0

if not df_raw.empty:
    if calc_mode.startswith("Raw Attendance"):
        full_eval = calculate_ot_from_attendance(df_raw, active_holidays)
        flagged_rows = full_eval[full_eval["OT_Status"] == "Need to See Signatur Book & Update"].copy()
        df_calc = full_eval[full_eval["Hours"] > 0].copy()
    else:
        df_calc = df_raw.copy()
        if "OT" in df_calc.columns:
            df_calc["Hours"] = pd.to_numeric(df_calc["OT"], errors="coerce").fillna(0.0)
        elif "Hours" in df_calc.columns:
            df_calc["Hours"] = pd.to_numeric(df_calc["Hours"], errors="coerce").fillna(0.0)
        elif "Start_Time" in df_calc.columns and "Out_Time" in df_calc.columns:
            def _calc_hr(r):
                t_in = parse_time_minutes(r.get("Start_Time"))
                t_out = parse_time_minutes(r.get("Out_Time"))
                return max(0.0, (t_out - t_in) / 60.0) if (t_in is not None and t_out is not None) else 0.0
            df_calc["Hours"] = df_calc.apply(_calc_hr, axis=1)
        df_calc = df_calc[df_calc["Hours"] > 0].copy()

if not df_calc.empty:
    raw_total_hours = float(df_calc["Hours"].sum())
    if cap_to_approved and approved_hours > 0:
        payable_hours = min(raw_total_hours, float(approved_hours))
    else:
        payable_hours = raw_total_hours

    payable_amount = payable_hours * ot_rate_per_hour
    df_calc["OT_Amount"] = df_calc["Hours"] * ot_rate_per_hour

    st.markdown("#### 3. Overtime Summary & Ledger")
    is_capped = cap_to_approved and approved_hours > 0 and raw_total_hours > approved_hours

    k1, k2, k3, k4 = st.columns(4)
    k1.markdown(
        f"<div class='kpi-card'><div class='kpi-label'>OT Rate</div><div class='kpi-value'>Rs. {ot_rate_per_hour:.2f}</div><div class='kpi-note'>per hour</div></div>",
        unsafe_allow_html=True,
    )
    k2.markdown(
        f"<div class='kpi-card'><div class='kpi-label'>Raw OT Hours</div><div class='kpi-value'>{raw_total_hours:.2f} hrs</div><div class='kpi-note'>{len(df_calc)} eligible days</div></div>",
        unsafe_allow_html=True,
    )
    k3.markdown(
        f"<div class='kpi-card {'warn' if is_capped else ''}'><div class='kpi-label'>Payable Hours</div><div class='kpi-value'>{payable_hours:.2f} hrs</div><div class='kpi-note'>{'Capped at approved' if is_capped else 'Uncapped total'}</div></div>",
        unsafe_allow_html=True,
    )
    k4.markdown(
        f"<div class='kpi-card'><div class='kpi-label'>Final Payment</div><div class='kpi-value'>Rs. {payable_amount:,.2f}</div><div class='kpi-note'>{number_to_words(payable_amount)}</div></div>",
        unsafe_allow_html=True,
    )

    if is_capped:
        st.warning(
            f"Approved hours cap applied: Raw OT is **{raw_total_hours:.2f} hrs**, which exceeds approved **{approved_hours:.2f} hrs**. "
            f"Voucher total is calculated on **{payable_hours:.2f} hrs**."
        )

    if not flagged_rows.empty:
        st.info("Signature Book Check Required for these dates:")
        st.dataframe(flagged_rows, use_container_width=True, hide_index=True)

    st.dataframe(df_calc, use_container_width=True, hide_index=True)

    if st.button("Generate Filled General 35 A Voucher"):
        try:
            template_path = resolve_template_path()
            doc = fitz.open(template_path)
            page = doc[0]

            # 1. Header fields (auto-fit width)
            insert_fitted_point(page, fitz.Point(185, 100), name, max_width=240, fontsize=10 if False else 10)
            insert_fitted_point(page, fitz.Point(475, 119), designation, max_width=130)
            insert_fitted_point(page, fitz.Point(185, 135), place_of_work, max_width=240)
            insert_fitted_point(page, fitz.Point(448, 155), pay_unit, max_width=155)
            insert_fitted_point(page, fitz.Point(185, 175), f"Rs. {salary_per_month:,.2f}", max_width=160)
            insert_fitted_point(page, fitz.Point(447, 186), f"Rs. {ot_rate_per_hour:.2f} / hr", max_width=150)

            # 2. Request metadata (auto-fit boxes)
            insert_fitted_textbox(page, fitz.Rect(57, 333, 83, 358), req_start_date.strftime("%d/%m/%Y"), max_fontsize=8.5, align=fitz.TEXT_ALIGN_LEFT)
            insert_fitted_textbox(page, fitz.Rect(88, 333, 113, 358), req_end_date.strftime("%d/%m/%Y"), max_fontsize=8.5, align=fitz.TEXT_ALIGN_LEFT)
            insert_fitted_textbox(page, fitz.Rect(116, 333, 191, 358), f"{approved_hours}", max_fontsize=9.5, align=fitz.TEXT_ALIGN_CENTER)
            insert_fitted_textbox(page, fitz.Rect(192, 330, 374, 360), task_description, max_fontsize=9.5, align=fitz.TEXT_ALIGN_JUSTIFY)

            # 3. Rows
            current_y = 485.0
            row_height = 16.04
            for _, row in df_calc.iterrows():
                if current_y > 860:
                    break
                date_str = str(row.get("Date", ""))[:10]
                in_time = format_time_no_seconds(row.get("Start_Time", row.get("First-In", "")))
                out_time = format_time_no_seconds(row.get("Out_Time", row.get("Last-Out", "")))
                hrs = f"{float(row.get('Hours', 0)):.2f}"

                insert_fitted_point(page, fitz.Point(55, current_y), date_str, max_width=46, max_fontsize=9.0)
                insert_fitted_point(page, fitz.Point(103, current_y), in_time, max_width=26, max_fontsize=8.5)
                insert_fitted_point(page, fitz.Point(129, current_y), out_time, max_width=38, max_fontsize=8.5)
                insert_fitted_point(page, fitz.Point(169, current_y), hrs, max_width=48, max_fontsize=9.0)
                current_y += row_height

            # 4. Primary task & totals (reflecting capped payable hours)
            task_rect_primary = fitz.Rect(221, (470 + (current_y - 470) / 2), 363, 869)
            insert_fitted_textbox(page, task_rect_primary, task_description, max_fontsize=9.5, align=fitz.TEXT_ALIGN_JUSTIFY)

            hours_label = (
                f"{payable_hours:.2f} hrs (cap {approved_hours:.2f})"
                if is_capped
                else f"{payable_hours:.2f} hrs"
            )
            insert_fitted_point(page, fitz.Point(160, 886), hours_label, max_width=130, max_fontsize=10.0)

            amount_words = number_to_words(payable_amount)
            amount_rect = fitz.Rect(255, 892, 605, 915)
            insert_fitted_textbox(
                page,
                amount_rect,
                f"Rs. {payable_amount:,.2f} ({amount_words})",
                max_fontsize=9.5,
                align=fitz.TEXT_ALIGN_JUSTIFY,
            )

            buf = io.BytesIO()
            doc.save(buf)
            doc.close()
            st.session_state["pdf_bytes"] = buf.getvalue()
        except FileNotFoundError as exc:
            st.error(f"❌ {exc}")

elif uploaded_excel is not None:
    st.warning("No eligible overtime rows (`Hours > 0`) were found in the uploaded file.")

# ----------------- PREVIEW & DOWNLOAD -----------------
if "pdf_bytes" in st.session_state:
    st.divider()
    st.markdown("#### 4. Voucher Ready")
    dl_col, _ = st.columns([1, 2])
    with dl_col:
        st.download_button(
            label="Download Completed Voucher (PDF)",
            data=st.session_state["pdf_bytes"],
            file_name=f"General_35A_{name.replace(' ', '_')}.pdf",
            mime="application/pdf",
        )

    preview_doc = fitz.open(stream=st.session_state["pdf_bytes"], filetype="pdf")
    pix = preview_doc[0].get_pixmap(dpi=150)
    img_bytes = pix.tobytes("png")
    preview_doc.close()

    st.markdown('<div class="doc-preview">', unsafe_allow_html=True)
    st.image(img_bytes, use_container_width=True)
    st.markdown("</div>", unsafe_allow_html=True)