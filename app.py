import os
import json
import base64
import urllib.request
import urllib.error
import sqlite3
import smtplib
from email.message import EmailMessage
from datetime import date, timedelta
from io import BytesIO
from pathlib import Path

import holidays
import pandas as pd
import streamlit as st
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

APP_DIR = Path(__file__).parent
ASSETS = APP_DIR / "assets"
DB_PATH = APP_DIR / "vacaciones_sei_sai.db"
JEFE_EMAIL = "tony.diaz@aerocivil.gov.co"

st.set_page_config(page_title="Control Interno de Vacaciones SEI SAI", page_icon="🗓️", layout="wide")

COMPANIES = {
    "ALFA": [
        "VALERY HEREDIO HUDSON HERNANDEZ",
        "PATRICK GOODFREY STEPHENS PETERSON",
        "LUIS DAYVIS CARVAJAL ARRIETA",
        "JOHN FREDY RUA OROZCO",
        "MARIA VOLODIA ESPITIA TOVAR",
        "JOSHUA ALEXANDER MYLES HOOKER",
        "ANDRES DAVID CUELLAR TORRES",
        "ARLIS HANK WILLIAMS WALTER",
        "Otros",
    ],
    "BRAVO": [
        "TONY HENRY DIAZ TERÁN",
        "LEONARD AUGUSTO FERNANDEZ FORBES",
        "SALVANDO FRANSISCO LEVER SILVIA",
        "JAIME LUIS OVIEDO VILLALBA",
        "JORDAN LEE HOOKER HENRY",
        "CARLOS ANDRES RIVERA GARCIA",
        "REMO CANZIUS SMITH",
        "ERICK LEONCIO FORBES HOOKER",
        "Otros",
    ],
    "CHARLIE": [
        "HAROLD ENRIQUE MITCHELL MANUEL",
        "JOHN BYRON GALLEGO RIOS",
        "ERNESTO DONALD KINGSBERRY DOWNS",
        "JASON ELIEZER PEREZ LOPERA",
        "RAFAEL FRANCHESCOLY STEPHENS JOHNSON",
        "JOHN MARK GARCIA DE LA OSSA",
        "JOHN MARK HENRY ACOSTA",
        "TYRON LEMESIO POWELL CASTILLO",
        "Otros",
    ],
    "Otros": ["Otros"],
}

def db():
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("""
        CREATE TABLE IF NOT EXISTS requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company TEXT NOT NULL, employee TEXT NOT NULL,
            start_date TEXT NOT NULL, end_date TEXT NOT NULL,
            business_days INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'Solicitada',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
    con.commit()
    return con

def colombia_holidays(year):
    return holidays.country_holidays("CO", years=[year, year + 1, year + 2])

def add_business_days(start, count):
    """Cuenta el día inicial como día hábil 1; excluye sábados, domingos y festivos colombianos."""
    if count < 1:
        raise ValueError("Los días hábiles deben ser al menos 1.")
    holiday_set = colombia_holidays(start.year)
    current, counted = start, 0
    while True:
        if current.weekday() < 5 and current not in holiday_set:
            counted += 1
            if counted == count:
                return current
        current += timedelta(days=1)
        if current.year not in holiday_set:
            holiday_set.update(colombia_holidays(current.year))

def overlap(a_start, a_end, b_start, b_end):
    return max(a_start, b_start) <= min(a_end, b_end)

def classify(company, start, end, existing):
    same_month = []
    for r in existing:
        rs, re = date.fromisoformat(r["start_date"]), date.fromisoformat(r["end_date"])
        if rs.year == start.year and rs.month == start.month:
            same_month.append((r, rs, re))
    same_company_month = [(r, rs, re) for r, rs, re in same_month if r["company"] == company]
    collisions = [(r, rs, re) for r, rs, re in same_company_month if overlap(start, end, rs, re)]
    if collisions:
        days = []
        for _, rs, re in collisions:
            left, right = max(start, rs), min(end, re)
            days.extend((left + timedelta(days=i)).isoformat() for i in range((right-left).days + 1))
        return "rojo", sorted(set(days)), collisions
    if same_company_month:
        return "amarillo", [], same_company_month
    if same_month:
        return "azul", [], same_month
    return "verde", [], []

def make_pdf(row):
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, rightMargin=42, leftMargin=42, topMargin=42, bottomMargin=42)
    styles = getSampleStyleSheet()
    title = ParagraphStyle("TitleCustom", parent=styles["Title"], alignment=TA_CENTER, textColor=colors.HexColor("#173b70"))
    story = [
        Paragraph("CONTROL INTERNO DE VACACIONES SEI SAI", title),
        Spacer(1, 18),
        Paragraph("<b>SOLICITUD DE VACACIONES</b>", styles["Heading2"]),
        Spacer(1, 10),
    ]
    data = [
        ["Número de solicitud", str(row["id"])],
        ["Compañía", row["company"]],
        ["Funcionario", row["employee"]],
        ["Día inicial", row["start_date"]],
        ["Día final", row["end_date"]],
        ["Días hábiles", str(row["business_days"])],
        ["Estado", row["status"]],
        ["Fecha de registro", row["created_at"]],
    ]
    table = Table(data, colWidths=[155, 345])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (0,-1), colors.HexColor("#e8eef7")),
        ("TEXTCOLOR", (0,0), (0,-1), colors.HexColor("#173b70")),
        ("GRID", (0,0), (-1,-1), .5, colors.HexColor("#9aa8ba")),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("PADDING", (0,0), (-1,-1), 8),
    ]))
    story.extend([table, Spacer(1, 18), Paragraph(
        "Documento generado por la aplicación Control Interno de Vacaciones SEI SAI.",
        styles["Normal"])])
    doc.build(story)
    return buffer.getvalue()

def send_email(row, pdf_bytes):
    api_key = st.secrets.get("BREVO_API_KEY", os.getenv("BREVO_API_KEY", "")).strip()
    sender = st.secrets.get("SMTP_FROM", os.getenv("SMTP_FROM", "estacionseisai@gmail.com")).strip()

    if not api_key:
        raise RuntimeError("Falta configurar BREVO_API_KEY en .streamlit/secrets.toml.")

    pdf_base64 = base64.b64encode(pdf_bytes).decode("utf-8")

    payload = {
        "sender": {"name": "Control Vacaciones SEI SAI", "email": sender},
        "to": [{"email": JEFE_EMAIL}],
        "subject": f"Solicitud de vacaciones SEI SAI #{row['id']} - {row['employee']}",
        "textContent": (
            f"Se remite solicitud aprobada de vacaciones.\n\n"
            f"Funcionario: {row['employee']}\nCompañía: {row['company']}\n"
            f"Periodo: {row['start_date']} al {row['end_date']}\n"
            f"Días hábiles: {row['business_days']}\nEstado: {row['status']}\n"
        ),
        "attachment": [
            {
                "content": pdf_base64,
                "name": f"Solicitud_vacaciones_SEI_SAI_{row['id']}.pdf"
            }
        ]
    }

    req = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/email",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "accept": "application/json",
            "api-key": api_key,
            "content-type": "application/json",
            "User-Agent": "Mozilla/5.0"
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(req, timeout=25) as response:
            if response.status not in (200, 201, 202):
                raise RuntimeError(f"Error del servidor de correo: {response.status}")
    except urllib.error.HTTPError as e:
        detalle = e.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"Error {e.code} de Brevo: {detalle}")

def get_request(request_id):
    con = db()
    row = con.execute("SELECT * FROM requests WHERE id=?", (request_id,)).fetchone()
    con.close()
    return row

st.markdown("""
<style>
/* 1. Fondo principal de la aplicación en azul oscuro */
.stApp {
    background: radial-gradient(circle at center, #0e2445 0%, #071326 100%);
}
.block-container {
    padding-top: 1.6rem;
    padding-bottom: 2rem;
    margin-top: 1rem;
    margin-bottom: 1rem;
    background-color: rgba(11, 29, 58, 0.90);
    border-radius: 18px;
    border: 2px solid rgba(255, 255, 255, 0.15);
    box-shadow: 0 8px 32px rgba(0, 0, 0, 0.45);
}

/* 2. Textos principales, subtítulos y etiquetas de campos en BLANCO */
h1, h2, h3, h4, label, [data-testid="stWidgetLabel"] p {
    color: #ffffff !important;
}

/* Textos de párrafos generales y pestañas en GRIS CLARO */
p, .stMarkdown, button[data-baseweb="tab"] p {
    color: #cbd5e1 !important;
}

/* Pestaña activa en BLANCO */
button[data-baseweb="tab"][aria-selected="true"] p {
    color: #ffffff !important;
    font-weight: 700;
}

/* Textos secundarios (captions) en GRIS */
[data-testid="stCaptionContainer"] p {
    color: #94a3b8 !important;
}

/* 3. Mantener texto NEGRO y fondo BLANCO dentro de las casillas de listas, fechas y números */
div[data-baseweb="select"] > div,
div[data-baseweb="input"] > div,
input {
    background-color: #ffffff !important;
    color: #000000 !important;
    border: 1px solid #475569 !important;
}

/* Asegurar que el texto seleccionado y las opciones desplegables sean negras */
div[data-baseweb="select"] span,
div[data-baseweb="select"] div,
ul[data-baseweb="menu"] li,
ul[data-baseweb="menu"] li span {
    color: #000000 !important;
}

/* 4. Encabezado (Hero) azul muy oscuro con letras blancas y amarillas */
.hero {
    background: linear-gradient(110deg, #061021, #0f294d);
    padding: 20px 24px;
    border-radius: 14px;
    border: 1px solid rgba(255, 215, 0, 0.35);
    box-shadow: 0 4px 16px rgba(0, 0, 0, 0.4);
}
.hero h1 {
    color: #ffffff !important;
    margin: 0;
    font-size: 2rem;
}
.hero h1 span {
    color: #ffd700 !important; /* Amarillo para palabras clave del título */
}
.hero div {
    color: #cbd5e1 !important; /* Subtítulo en gris claro */
    margin-top: 4px;
}

/* 5. Contenedor del formulario en azul oscuro translúcido */
[data-testid="stForm"] {
    background-color: rgba(18, 44, 84, 0.65);
    border: 1px solid rgba(255, 255, 255, 0.18);
    border-radius: 12px;
    padding: 16px;
}

/* 6. Alertas y notificaciones con texto oscuro legible sobre fondos claros */
.notice {
    padding: 13px 16px;
    border-radius: 9px;
    margin: 8px 0;
    color: #17202a !important;
    font-weight: 600;
}
.green {background: #d9f2df; border-left: 7px solid #239447;}
.yellow {background: #fff0b3; border-left: 7px solid #d6a000;}
.blue {background: #d8f0ff; border-left: 7px solid #2995c7;}
.red {background: #ffd9d9; border-left: 7px solid #c62828;}

[data-testid="stAlert"] p {
    color: #17202a !important;
}
</style>
""", unsafe_allow_html=True)

head_left, head_right = st.columns([5, 1])
with head_left:
    st.markdown('<div class="hero"><h1>Control Interno de Vacaciones SEI SAI</h1><div>Programación, seguimiento y control de vacaciones del personal de bomberos aeronáuticos</div></div>', unsafe_allow_html=True)
with head_right:
    if (ASSETS / "aerologo.jpeg").exists():
        st.image(str(ASSETS / "aerologo.jpeg"), use_container_width=True)
if (ASSETS / "image_ae395ef9.jpg").exists():
    _, center, _ = st.columns([1, 2, 1])
    with center:
        st.image(str(ASSETS / "image_ae395ef9.jpg"), use_container_width=True)

st.caption("Calendario calculado con festivos nacionales de Colombia y zona horaria America/Bogota (UTC−05:00).")
tab_new, tab_db, tab_preview, tab_config = st.tabs(["➕ Nueva solicitud", "🗃️ Base de datos", "📄 Vista previa / PDF", "⚙️ Correo"])

with tab_new:
    st.subheader("Registrar solicitud de vacaciones")
    
    # 1. Selectores dinámicos FUERA del formulario para actualización instantánea
    c1, c2 = st.columns(2)
    company_choice = c1.selectbox("Compañía", list(COMPANIES.keys()))
    if company_choice == "Otros":
        custom_company = c1.text_input("Escriba el nombre de la compañía", placeholder="Ej. DELTA")
        company = custom_company.strip().upper()
    else:
        company = company_choice

    employee_choice = c2.selectbox("Funcionario", COMPANIES[company_choice])
    if employee_choice == "Otros" or company_choice == "Otros":
        custom_employee = c2.text_input("Escriba el nombre completo del funcionario", placeholder="Ej. JUAN PEREZ GOMEZ")
        employee = custom_employee.strip().upper()
    else:
        employee = employee_choice

    # 2. Formulario solo para los datos de fechas y el botón de envío
    with st.form("new_request"):
        c3, c4 = st.columns(2)
        start = c3.date_input("Fecha inicial de vacaciones", value=date.today(), min_value=date.today())
        days = c4.number_input("Cantidad de días hábiles", min_value=1, max_value=60, value=15, step=1,
                               help="Se cuenta la fecha inicial si es día hábil. Se excluyen sábados, domingos y festivos nacionales.")
        submitted = st.form_submit_button("Calcular y registrar solicitud", type="primary")

    if submitted:
        if not company:
            st.error("Por favor, escriba el nombre de la compañía.")
        elif not employee:
            st.error("Por favor, escriba el nombre completo del funcionario.")
        else:
            try:
                end = add_business_days(start, int(days))
                con = db()
                existing = con.execute("SELECT * FROM requests WHERE status != 'Rechazada'").fetchall()
                level, conflict_days, related = classify(company, start, end, existing)
                cur = con.execute(
                    "INSERT INTO requests(company,employee,start_date,end_date,business_days,status) VALUES(?,?,?,?,?,'Solicitada')",
                    (company, employee, start.isoformat(), end.isoformat(), int(days)))
                con.commit()
                new_id = cur.lastrowid
                con.close()
                st.session_state["last_request_id"] = new_id
                st.success(f"Solicitud #{new_id} registrada. Día inicial: {start:%d/%m/%Y}. Día final: {end:%d/%m/%Y}.")
                if level == "rojo":
                    st.markdown('<div class="notice red">🔴 ALERTA ROJA: hay cruce de vacaciones con personal de la misma compañía. Días que se cruzan: '
                                + ", ".join(conflict_days) +
                                '. Dificultad de expedir vacaciones por recorte de personal y afecta el servicio en esta compañía.</div>',
                                unsafe_allow_html=True)
                elif level == "amarillo":
                    st.markdown('<div class="notice yellow">🟡 ALERTA AMARILLA: compañeros de la misma compañía solicitaron vacaciones en el mismo mes, pero los días no se cruzan.</div>', unsafe_allow_html=True)
                elif level == "azul":
                    st.markdown('<div class="notice blue">🔵 ALERTA AZUL CLARO: hay solicitudes en el mismo mes, pero pertenecen a compañías diferentes; no afecta por ser de compañías diferentes.</div>', unsafe_allow_html=True)
                else:
                    st.markdown('<div class="notice green">🟢 LUZ VERDE PARA VACACIONES SOLICITADAS: no se cruza ni el mes ni los días con otra solicitud.</div>', unsafe_allow_html=True)
                st.info("La solicitud queda en estado «Solicitada». Un usuario autorizado debe aprobarla en la pestaña Base de datos antes de enviarla por correo.")
            except Exception as exc:
                st.error(f"No fue posible registrar la solicitud: {exc}")

with tab_db:
    st.subheader("Base de datos interna de solicitudes")
    con = db()
    records = con.execute("SELECT * FROM requests ORDER BY id DESC").fetchall()
    con.close()
    if records:
        df = pd.DataFrame([dict(r) for r in records])
        st.dataframe(df, use_container_width=True, hide_index=True)
        selected_id = st.selectbox("Seleccione la solicitud que desea gestionar", [r["id"] for r in records],
                                   format_func=lambda x: f"#{x} — {next(r['employee'] for r in records if r['id']==x)}")
        selected = get_request(selected_id)
        a, b = st.columns([2, 3])
        with a:
            new_status = st.selectbox("Cambiar estado", ["Solicitada", "Aprobada", "Rechazada"],
                                      index=["Solicitada", "Aprobada", "Rechazada"].index(selected["status"]))
            if st.button("Guardar estado"):
                con = db()
                con.execute("UPDATE requests SET status=? WHERE id=?", (new_status, selected_id))
                con.commit()
                con.close()
                st.success("Estado actualizado.")
                st.rerun()
        with b:
            st.write(f"**{selected['employee']}** — Compañía {selected['company']}")
            st.write(f"Periodo: {selected['start_date']} a {selected['end_date']} ({selected['business_days']} días hábiles)")
            st.divider()
            confirm_delete = st.checkbox(f"Confirmar eliminación permanente de la solicitud #{selected_id}", key=f"del_chk_{selected_id}")
            if st.button("🗑️ Eliminar solicitud", type="secondary", disabled=not confirm_delete):
                con = db()
                con.execute("DELETE FROM requests WHERE id=?", (selected_id,))
                con.commit()
                con.close()
                st.success(f"Solicitud #{selected_id} eliminada correctamente.")
                st.rerun()
    else:
        st.info("Aún no hay solicitudes registradas.")

with tab_preview:
    st.subheader("Vista previa y descarga de solicitud")
    con = db()
    ids = [r["id"] for r in con.execute("SELECT id FROM requests ORDER BY id DESC").fetchall()]
    con.close()
    if ids:
        chosen = st.selectbox("Solicitud para previsualizar", ids, key="preview_id")
        row = get_request(chosen)
        st.markdown(f"### Solicitud #{row['id']}")
        st.write(f"**Funcionario:** {row['employee']}  |  **Compañía:** {row['company']}")
        st.write(f"**Periodo:** {row['start_date']} al {row['end_date']}")
        st.write(f"**Días hábiles:** {row['business_days']}  |  **Estado:** {row['status']}")
        pdf = make_pdf(row)
        st.download_button("⬇️ Descargar solicitud en PDF", data=pdf,
                           file_name=f"Solicitud_vacaciones_SEI_SAI_{row['id']}.pdf",
                           mime="application/pdf", type="primary")
        if row["status"] == "Aprobada":
            st.success("Solicitud aprobada. Puede enviarse al correo del jefe de estación.")
            if st.button("✉️ Enviar solicitud aprobada al jefe de estación"):
                try:
                    send_email(row, pdf)
                    st.success(f"Correo enviado a {JEFE_EMAIL}.")
                except Exception as exc:
                    st.error(f"No se pudo enviar el correo: {exc}")
        else:
            st.warning("El envío por correo solo está disponible cuando el estado sea «Aprobada».")
    else:
        st.info("Registre una solicitud para habilitar la vista previa.")

with tab_config:
    st.subheader("Configuración de correo electrónico")
    st.write(f"Destinatario fijo: **{JEFE_EMAIL}**")

    remitente = st.secrets.get("SMTP_FROM", "estacionseisai@gmail.com")
    clave_api = st.secrets.get("BREVO_API_KEY", "")

    if clave_api:
        st.success(f"✅ Servicio de correo activo. Remitente configurado: **{remitente}**")
    else:
        st.error("⚠️ No se encontró BREVO_API_KEY en el archivo .streamlit/secrets.toml")
st.divider()
st.caption("Los registros se guardan localmente en vacaciones_sei_sai.db. Haga copias de seguridad periódicas; en despliegues con varias instancias use una base de datos compartida.")
