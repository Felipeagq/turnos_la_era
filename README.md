# Turnos — Disponibilidad de trabajadores (Streamlit)

App minimal en Streamlit para que los trabajadores registren si están disponibles u ocupados, y para que un administrador vea la disponibilidad y asigne el siguiente usuario.

Cómo usar

1. Instalar dependencias:

```bash
pip install -r requirements.txt
```

2. Ejecutar la app:

```bash
streamlit run app.py
```

Vistas

- Trabajador: escribir nombre y marcar "Disponible" o "Ocupado". El estado se guarda en `workers.json`.
- Admin: ver listado de trabajadores, ordenar por disponibilidad, asignar el siguiente usuario, forzar estados o resetear todos a disponible.

Limitaciones y notas

- Autenticación: no hay autenticación real; la identidad se basa en el nombre ingresado por el trabajador.
- Persistencia: uso de `workers.json` en el directorio del proyecto. Para producción usar una base de datos o un backend con bloqueo/consistencia.
- Concurrencia: acceso a un único archivo JSON. En entornos con múltiples instancias necesitarás un almacenamiento central.

Si quieres, puedo añadir autenticación simple, una API backend (FastAPI) o despliegue en Streamlit Cloud/Docker.
