# Control Interno de Vacaciones SEI SAI

Aplicación Streamlit para registrar y controlar solicitudes de vacaciones del personal de bomberos SEI SAI.

## Funciones
- Listas de personal de compañías ALFA, BRAVO y CHARLIE.
- Cálculo de fecha final contando días hábiles desde la fecha inicial, excluyendo sábados, domingos y festivos nacionales de Colombia.
- Alertas verde, amarilla, azul claro y roja según mes, compañía y cruce de fechas.
- Base de datos local SQLite (`vacaciones_sei_sai.db`).
- Cambio de estado: Solicitada, Aprobada o Rechazada.
- Vista previa y descarga PDF.
- Envío SMTP de solicitudes aprobadas al jefe de estación: tony.diaz@aerocivil.gov.co.

## Ejecutar en Windows (CMD)
1. Instale Python 3.10 o superior desde https://www.python.org/downloads/ y marque **Add Python to PATH**.
2. Descomprima el ZIP.
3. Abra CMD y entre a la carpeta:
   ```bat
   cd ruta\a\control_vacaciones_sei_sai
   ```
4. Cree un entorno virtual:
   ```bat
   py -m venv .venv
   ```
5. Active el entorno:
   ```bat
   .venv\Scripts\activate
   ```
6. Instale dependencias:
   ```bat
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```
7. Inicie:
   ```bat
   python -m streamlit run app.py
   ```
8. Abra la dirección local que muestra CMD, normalmente http://localhost:8501.

## Configurar el correo
El correo no se envía automáticamente al registrar una solicitud. Primero debe cambiarse su estado a **Aprobada** y luego pulsar el botón de envío en Vista previa / PDF.

Configure variables de entorno en CMD antes de iniciar Streamlit (reemplace los valores):
```bat
set SMTP_HOST=smtp.gmail.com
set SMTP_PORT=587
set SMTP_USER=cuenta_remitente@gmail.com
set SMTP_PASSWORD=CONTRASENA_DE_APLICACION
set SMTP_FROM=cuenta_remitente@gmail.com
python -m streamlit run app.py
```
Para Gmail use una contraseña de aplicación, no la contraseña habitual. Nunca publique credenciales en GitHub.

## Datos y advertencias
- La base SQLite se crea automáticamente en la carpeta del proyecto. Proteja y respalde ese archivo, pues contiene datos del personal.
- El cálculo usa el calendario de festivos nacionales de Colombia mediante la biblioteca `holidays`. No incluye festivos locales extraordinarios ni cierres administrativos.
- Se cuenta la fecha inicial como primer día hábil. El valor predeterminado es 15 días hábiles, pero se puede modificar.
- Las alertas comparan solicitudes no rechazadas del mismo mes calendario de la fecha inicial.
- La clasificación de alertas es informativa. La aprobación final debe realizarla la autoridad competente y verificar la cobertura operacional.
- Para uso institucional multiusuario o en la nube, sustituya SQLite local por PostgreSQL u otra base compartida y configure autenticación/roles antes de publicar información real.
