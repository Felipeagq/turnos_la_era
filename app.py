import sqlite3
from pathlib import Path
from datetime import datetime
import streamlit as st
import pandas as pd
from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    create_engine,
    select,
    func,
)
from sqlalchemy.orm import declarative_base, sessionmaker

import hashlib

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()

def verify_password(password: str, password_hash: str) -> bool:
    return hash_password(password) == password_hash
BASE_DIR = Path(__file__).parent
DB_FILE = BASE_DIR / "workers.db"
ENGINE = create_engine(f"sqlite:///{DB_FILE}", connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=ENGINE)
Base = declarative_base()


class Worker(Base):
    __tablename__ = "workers"
    name = Column(String, primary_key=True)
    password_hash = Column(String, nullable=False)  # hashed password for worker
    status = Column(String, nullable=True)  # 'disponible', 'ocupado', 'desconocido'
    note = Column(Text, nullable=True)
    available_since = Column(String, nullable=True)
    busy_since = Column(String, nullable=True)
    clients_served = Column(Integer, nullable=False, default=0)
class ServiceDescription(Base):
    __tablename__ = "service_descriptions"
    id = Column(Integer, primary_key=True, autoincrement=True)
    description = Column(String, unique=True, nullable=False)
    active = Column(Integer, default=1)  # 1=active, 0=inactive

class WorkerHistory(Base):
    __tablename__ = "worker_history"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False)
    status = Column(String, nullable=False)
    note = Column(Text, nullable=True)
    timestamp = Column(String, nullable=False)


def now_iso():
    return datetime.utcnow().isoformat()


def init_db():
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(ENGINE)


def get_all_workers():
    with SessionLocal() as s:
        rows = s.query(Worker).all()
        result = []
        for w in rows:
            result.append(
                {
                    "name": w.name,
                    "status": w.status,
                    "note": w.note,
                    "available_since": w.available_since,
                    "busy_since": w.busy_since,
                    "clients_served": w.clients_served or 0,
                }
            )
        return result


def format_ts(ts: str) -> str:
    """Formatea un timestamp ISO a formato legible, o devuelve cadena vacía."""
    if not ts:
        return ""
    try:
        dt = datetime.fromisoformat(ts)
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return ts


def get_worker(name: str):
    with SessionLocal() as s:
        w = s.get(Worker, name)
        if not w:
            return None
        return {
            "name": w.name,
            "status": w.status,
            "note": w.note,
            "available_since": w.available_since,
            "busy_since": w.busy_since,
            "clients_served": w.clients_served or 0,
        }


def ensure_worker(name: str):
    with SessionLocal() as s:
        w = s.get(Worker, name)
        if not w:
            w = Worker(name=name, status="desconocido", note="", available_since=None, busy_since=None, clients_served=0)
            s.add(w)
            s.commit()


def set_available(name: str, note: str = ""):
    ensure_worker(name)
    now = now_iso()
    with SessionLocal() as s:
        w = s.get(Worker, name)
        w.status = "disponible"
        w.note = note
        w.available_since = now
        w.busy_since = None
        s.commit()
        # Add to history
        s.add(WorkerHistory(
            name=name,
            status="disponible",
            note=note,
            timestamp=now
        ))
        s.commit()


def set_busy(name: str, note: str = "", client_name: str = "", service_desc: str = ""):
    # Debug log: print what is being passed to set_busy
    print(f"[DEBUG] set_busy called with: name={name}, note={note}, client_name={client_name}, service_desc={service_desc}")
    ensure_worker(name)
    now = now_iso()
    with SessionLocal() as s:
        w = s.get(Worker, name)
        w.status = "ocupado"
        # Log the note field before assignment
        print(f"[DEBUG] Previous note: {w.note}")
        # Store both fields in note for now (will refactor model if needed)
        w.note = f"Cliente: {client_name} | Servicio: {service_desc}"
        w.busy_since = now
        w.available_since = None
        w.clients_served = (w.clients_served or 0) + 1
        # Log after assignment
        print(f"[DEBUG] New note: {w.note}")
        s.commit()
        # Add to history
        s.add(WorkerHistory(
            name=name,
            status="ocupado",
            note=w.note,
            timestamp=now
        ))
        s.commit()


def delete_worker(name: str) -> bool:
    """Elimina un trabajador de la base de datos. Devuelve True si se eliminó."""
    with SessionLocal() as s:
        w = s.get(Worker, name)
        if not w:
            return False
        s.delete(w)
        s.commit()
        return True


def assign_next():
    with SessionLocal() as s:
        w = s.query(Worker).filter(Worker.status == "disponible", Worker.available_since != None).order_by(Worker.available_since.asc()).first()
        if not w:
            return None
        name = w.name
    set_busy(name, note="Asignado por administrador")
    return name


def data_to_df():
    rows = get_all_workers()
    if not rows:
        return pd.DataFrame(columns=["name", "status", "note", "available_since", "busy_since", "clients_served"])
    return pd.DataFrame(rows)


def main():
    init_db()
    st.set_page_config(page_title="Turnos - Disponibilidad", layout="wide")
    st.title("Turnos — Disponibilidad de trabajadores")

    # --- Simple login system ---
    if "logged_in" not in st.session_state:
        st.session_state.logged_in = False
    if "role" not in st.session_state:
        st.session_state.role = None
    if "user" not in st.session_state:
        st.session_state.user = None

    if not st.session_state.logged_in:
        st.subheader("Iniciar sesión")
        login_role = st.selectbox("Tipo de usuario", ["Trabajador", "Administrador"])
        username = st.text_input("Usuario")
        password = st.text_input("Contraseña", type="password")
        if st.button("Entrar"):
            # Simple hardcoded credentials for demo
            if login_role == "Administrador":
                if username == "admin" and password == "admin123":
                    st.session_state.logged_in = True
                    st.session_state.role = "Administrador"
                    st.session_state.user = username
                    st.success("Bienvenido, administrador.")
                    st.rerun()
                else:
                    st.error("Credenciales de administrador incorrectas.")
            else:
                # Trabajador: username and password must match DB (admin-created)
                print(f"[DEBUG] Worker login attempt: {username}")
                if username and password:
                    with SessionLocal() as s:
                        w = s.get(Worker, username)
                        if w and verify_password(password, w.password_hash):
                            st.session_state.logged_in = True
                            st.session_state.role = "Trabajador"
                            st.session_state.user = username
                            print(f"[DEBUG] Worker login success: {username}")
                            st.success(f"Bienvenido, {username}.")
                            st.rerun()
                        else:
                            print(f"[DEBUG] Worker login failed: {username}")
                            st.error("Credenciales de trabajador incorrectas. Verifica tu usuario y contraseña.")
                else:
                    print(f"[DEBUG] Worker login missing fields: username={username}, password={'***' if password else ''}")
                    st.error("Debes ingresar usuario y contraseña.")
        st.stop()

    role = st.session_state.role
    name = st.session_state.user

    if role == "Trabajador":
        st.header("Vista Trabajador")
        name = st.session_state.user  # Use session name, not manual input
        st.info(f"Trabajador autenticado: {name}")
        client_name = st.text_input("Nombre del cliente (requerido para marcar ocupado)")
        # Fetch active service descriptions for dropdown
        with SessionLocal() as s:
            active_services = [srv.description for srv in s.query(ServiceDescription).filter_by(active=1).order_by(ServiceDescription.description).all()]
        service_desc = st.selectbox("Descripción del servicio (requerido para marcar ocupado)", options=active_services if active_services else [""])
        note = st.text_input("Nota (opcional)")

        # Debug log: print what is being entered in the UI
        print(f"[DEBUG] UI input: name={name}, client_name={client_name}, service_desc={service_desc}, note={note}")

        if not name:
            st.error("Error de sesión: no se encontró el nombre del trabajador.")
        else:
            ensure_worker(name)
            col1, col2 = st.columns(2)
            with col1:
                if st.button("Marcar disponible", key="avail"):
                    set_available(name, note)
                    st.success("Registrado como disponible.")
            with col2:
                if st.button("Marcar ocupado", key="busy"):
                    if not client_name or not service_desc:
                        st.error("Debes ingresar el nombre del cliente y la descripción del servicio para marcarte como ocupado.")
                    else:
                        set_busy(name, note, client_name, service_desc)
                        st.success("Registrado como ocupado.")

            st.subheader("Tu estado actual")
            info = get_worker(name) or {}
            if info:
                # construir dataframe con columna en español y fechas legibles
                df_info = pd.DataFrame([info])
                df_info = df_info.rename(columns={
                    "name": "Nombre",
                    "status": "Estado",
                    "note": "Nota",
                    "available_since": "Disponible desde",
                    "busy_since": "Ocupado desde",
                    "clients_served": "Clientes atendidos",
                })
                # formatear timestamps
                if "Disponible desde" in df_info.columns:
                    df_info["Disponible desde"] = df_info["Disponible desde"].apply(format_ts)
                if "Ocupado desde" in df_info.columns:
                    df_info["Ocupado desde"] = df_info["Ocupado desde"].apply(format_ts)
                st.table(df_info)
            else:
                st.write("Sin información.")

    else:
        st.header("Vista Administrador")
        st.subheader("Panel de control")

        with st.expander("Historial de todos los trabajadores"):
            with SessionLocal() as s:
                # Get all history, ordered by worker and timestamp
                history_rows = s.query(WorkerHistory).order_by(WorkerHistory.name, WorkerHistory.timestamp).all()
                # Only keep "ocupado" entries (client attentions)
                attentions = []
                last_busy = {}
                for h in history_rows:
                    if h.status == "ocupado":
                        # Parse client name and service description from note
                        client = ""
                        service = ""
                        if h.note and "Cliente:" in h.note:
                            try:
                                client = h.note.split("Cliente:")[1].split("|")[0].strip()
                            except Exception:
                                client = ""
                        if h.note and "Servicio:" in h.note:
                            try:
                                service = h.note.split("Servicio:")[1].strip()
                            except Exception:
                                service = ""
                        # Store start time and service for duration calculation
                        last_busy[(h.name, client, service)] = h.timestamp
                    elif h.status == "disponible":
                        # Find the last busy for this worker (any client/service)
                        for key in list(last_busy.keys()):
                            worker, client, service = key
                            if worker == h.name:
                                start_ts = last_busy.pop(key)
                                try:
                                    t1 = datetime.fromisoformat(start_ts)
                                    t2 = datetime.fromisoformat(h.timestamp)
                                    duration = t2 - t1
                                    minutes = int(duration.total_seconds() // 60)
                                    attentions.append({
                                        "Trabajador": worker,
                                        "Cliente": client,
                                        "Descripción del servicio": service,
                                        "Tiempo de atención (min)": minutes,
                                        "Fecha": t1.date()
                                    })
                                except Exception:
                                    pass
                # Show as table
                if attentions:
                    df_hist = pd.DataFrame(attentions)
                    st.dataframe(df_hist)
                else:
                    st.info("No hay atenciones registradas aún.")

        # --- Gráfica de atenciones por trabajador con filtro de fecha ---
        # (Mover al final del panel admin)
        # ... resto del panel admin ...



        # Procesar datos
        # if 'df_hist' in locals() and not df_hist.empty:
        #     df_hist["Fecha"] = pd.to_datetime(df_hist["Fecha"])
        #     df_filtrada = df_hist[df_hist.apply(filtrar, axis=1)]
        #     conteo = df_filtrada.groupby("Trabajador").size().reset_index(name="Clientes atendidos")
        #     if not conteo.empty:
        #         fig = px.bar(conteo, x="Trabajador", y="Clientes atendidos", title="Clientes atendidos por trabajador")
        #         st.plotly_chart(fig)
        #     else:
        #         st.info("No hay datos para el filtro seleccionado.")
        # else:
        #     st.info("No hay datos de atenciones para graficar.")

        with st.expander("Añadir trabajador manualmente"):
            new_name = st.text_input("Nombre trabajador", key="new_worker")
            new_password = st.text_input("Contraseña trabajador", type="password", key="new_worker_pw")
            if st.button("Crear trabajador") and new_name and new_password:
                # Check if worker already exists
                with SessionLocal() as s:
                    if s.get(Worker, new_name):
                        st.error(f"El trabajador '{new_name}' ya existe.")
                    else:
                        pw_hash = hash_password(new_password)
                        w = Worker(name=new_name, password_hash=pw_hash, status="desconocido", note="", available_since=None, busy_since=None, clients_served=0)
                        s.add(w)
                        s.commit()
                        print(f"[DEBUG] Admin created worker: {new_name}")
                        st.success(f"Trabajador '{new_name}' creado con contraseña.")

        with st.expander("Gestionar descripciones de servicio"):
            with SessionLocal() as s:
                services = s.query(ServiceDescription).order_by(ServiceDescription.active.desc(), ServiceDescription.description).all()
                st.markdown("### Listado de descripciones de servicio")
                # if services:
                #     df_services = pd.DataFrame([{
                #         "ID": srv.id,
                #         "Descripción": srv.description,
                #         "Estado": "Activo" if srv.active else "Inactivo"
                #     } for srv in services])
                #     st.dataframe(df_services)
                # else:
                #     st.info("No hay descripciones registradas aún.")
                st.markdown("---")
                # Add new service
                new_service = st.text_input("Nueva descripción de servicio", key="new_service")
                if st.button("Agregar descripción de servicio") and new_service:
                    if s.query(ServiceDescription).filter_by(description=new_service).first():
                        st.error("Ya existe una descripción con ese nombre.")
                    else:
                        srv = ServiceDescription(description=new_service, active=1)
                        s.add(srv)
                        s.commit()
                        print(f"[DEBUG] Admin added service: {new_service}")
                        st.success("Descripción de servicio agregada.")
                # Inactivate/reactivate/delete
                for srv in services:
                    col1, col2, col3 = st.columns([2,1,1])
                    with col1:
                        st.write(srv.description)
                    with col2:
                        if srv.active:
                            if st.button("Inactivar", key=f"inact_{srv.id}"):
                                srv.active = 0
                                s.commit()
                                print(f"[DEBUG] Admin inactivated service: {srv.description}")
                                st.success("Descripción inactivada.")
                        else:
                            if st.button("Reactivar", key=f"react_{srv.id}"):
                                srv.active = 1
                                s.commit()
                                print(f"[DEBUG] Admin reactivated service: {srv.description}")
                                st.success("Descripción reactivada.")
                    with col3:
                        if st.button("Eliminar", key=f"del_{srv.id}"):
                            s.delete(srv)
                            s.commit()
                            print(f"[DEBUG] Admin deleted service: {srv.description}")
                            st.success("Descripción eliminada.")

        # Auto-refresh admin panel every 2 seconds to reflect worker status changes
        st_autorefresh = getattr(st, "rerun", None)
        st_autorefresh_interval = 2000  # milliseconds

        # Manual refresh button for admin
        if st.button("Actualizar vista (manual)", key="admin_manual_refresh"):
            print("[DEBUG] Manual admin refresh button pressed")
            st.rerun()

        # Use Streamlit's built-in autorefresh if available, else fallback to rerun
        try:
            st.experimental_rerun = st.experimental_rerun  # just to avoid linter warning
        except Exception:
            pass
        st_autorefresh = getattr(st, "autorefresh", None)
        if st_autorefresh:
            st_autorefresh(interval=st_autorefresh_interval, key="admin_autorefresh")
        else:
            # Fallback: use a dummy widget to trigger rerun
            st.markdown(
                f"""
                <script>
                setTimeout(function() {{
                    window.location.reload();
                }}, {st_autorefresh_interval});
                </script>
                """,
                unsafe_allow_html=True,
            )

        df = data_to_df()
        if not df.empty:
            df = df.rename(columns={
                "name": "Nombre",
                "status": "Estado",
                "note": "Nota",
                "available_since": "Disponible desde",
                "busy_since": "Ocupado desde",
                "clients_served": "Clientes atendidos",
            })
            # formatear timestamps para visualización
            if "Disponible desde" in df.columns:
                df["Disponible desde"] = df["Disponible desde"].apply(format_ts)
            if "Ocupado desde" in df.columns:
                df["Ocupado desde"] = df["Ocupado desde"].apply(format_ts)

        st.subheader("Listado de trabajadores")
        # ordenar mostrando primero disponibles por tiempo de espera
        if not df.empty:
            sort_cols = [c for c in ["Estado", "Disponible desde"] if c in df.columns]
            st.dataframe(df.sort_values(sort_cols, ascending=[True] * len(sort_cols)))
        else:
            st.dataframe(df)

        col1, col2, col3 = st.columns(3)
        with col1:
            if st.button("Asignar siguiente usuario"):
                name = assign_next()
                if name:
                    st.success(f"Asignado al trabajador: {name}")
                else:
                    st.info("No hay trabajadores disponibles ahora mismo.")
        with col2:
            names = [r["name"] for r in get_all_workers()]
            sel = st.selectbox("Seleccionar trabajador para marcar disponible/ocupado", options=[""] + sorted(names))
            if sel:
                if st.button("Marcar disponible (admin)", key="adm_avail"):
                    set_available(sel, note="Forzado por admin")
                    st.success(f"{sel} marcado disponible.")
                if st.button("Marcar ocupado (admin)", key="adm_busy"):
                    set_busy(sel, note="Forzado por admin")
                    st.success(f"{sel} marcado ocupado.")
                # eliminar trabajador (doble confirmación simple)
                if "to_delete" not in st.session_state:
                    st.session_state.to_delete = None
                if st.button("Eliminar trabajador", key="del_prompt"):
                    st.session_state.to_delete = sel
                if st.session_state.to_delete == sel:
                    st.warning(f"Vas a eliminar al trabajador: {sel}. Esta acción es irreversible.")
                    if st.button("Confirmar eliminación", key="del_confirm"):
                        # Delete worker from DB (including password)
                        with SessionLocal() as s:
                            w = s.get(Worker, sel)
                            if w:
                                s.delete(w)
                                s.commit()
                                print(f"[DEBUG] Admin deleted worker: {sel}")
                                st.success(f"Trabajador '{sel}' eliminado.")
                                st.session_state.to_delete = None
                            else:
                                st.error("No se encontró el trabajador o ya fue eliminado.")
        with col3:
            if st.button("Reset: todos disponibles"):
                for n in [r["name"] for r in get_all_workers()]:
                    set_available(n, note="Reset admin")
                st.success("Todos los trabajadores marcados como disponibles.")

        st.subheader("Trabajadores disponibles (orden de atención)")
        df_all = data_to_df()
        if not df_all.empty:
            avail = df_all[df_all["status"] == "disponible"].copy()
            if not avail.empty:
                avail = avail.sort_values("available_since")
                avail = avail.rename(columns={
                    "name": "Nombre",
                    "note": "Nota",
                    "available_since": "Disponible desde",
                    "clients_served": "Clientes atendidos",
                })
                # formatear timestamps
                if "Disponible desde" in avail.columns:
                    avail["Disponible desde"] = avail["Disponible desde"].apply(format_ts)
                st.table(avail[["Nombre", "Nota", "Disponible desde", "Clientes atendidos"]].reset_index(drop=True))
            else:
                st.info("No hay trabajadores disponibles ahora mismo.")
        else:
            st.info("No hay trabajadores registrados aún.")
 # --- Gráfica de atenciones por trabajador con filtro de fecha ---
        st.markdown("---")
        st.header("Gráfica de clientes atendidos por trabajador")
        import plotly.express as px
        # Filtros de fecha
        st.markdown("#### Filtros de fecha")
        filtro = st.selectbox("Filtrar por", ["Día", "Semana", "Mes"], key="grafico_filtro")
        hoy = datetime.now()
        if filtro == "Día":
            fecha = st.date_input("Selecciona el día", value=hoy.date(), key="grafico_dia")
            def filtrar(row):
                return row["Fecha"] == fecha
        elif filtro == "Semana":
            semana = st.date_input("Selecciona un día de la semana", value=hoy.date(), key="grafico_semana")
            semana_num = semana.isocalendar()[1]
            anio = semana.year
            def filtrar(row):
                return row["Fecha"].isocalendar()[1] == semana_num and row["Fecha"].year == anio
        else:  # Mes
            mes = st.selectbox("Mes", list(range(1, 13)), index=hoy.month-1, key="grafico_mes")
            anio = st.number_input("Año", value=hoy.year, min_value=2000, max_value=2100, key="grafico_anio")
            def filtrar(row):
                return row["Fecha"].month == mes and row["Fecha"].year == anio

        # Procesar datos
        if "df_hist" in locals() and not df_hist.empty:
            df_hist["Fecha"] = pd.to_datetime(df_hist["Fecha"])
            df_filtrada = df_hist[df_hist.apply(filtrar, axis=1)]
            conteo = df_filtrada.groupby("Trabajador").size().reset_index(name="Clientes atendidos")
            if not conteo.empty:
                fig = px.bar(conteo, x="Trabajador", y="Clientes atendidos", title="Clientes atendidos por trabajador")
                st.plotly_chart(fig)
            else:
                st.info("No hay datos para el filtro seleccionado.")
        else:
            st.info("No hay datos de atenciones para graficar.")

    # nota lateral
    st.sidebar.markdown("---")
    st.sidebar.write(f"Estado guardado en `{DB_FILE}` en el directorio de la app.")

   


if __name__ == "__main__":
    main()
