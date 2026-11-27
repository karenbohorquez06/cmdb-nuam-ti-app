# 11. Informe de hallazgos, riesgos, restricciones y modificaciones

Validador CMDB 1.0.0, paquete de despliegue On-Premise para Windows Server 2019 (POC). Fecha: 2026-11-26.

## 11.1 Análisis del desarrollo existente

| Aspecto | Hallazgo |
|---|---|
| Framework | **Streamlit** (versión 1.58.0 en el equipo de desarrollo). Aplicación de una sola página con un asistente de 4 pasos y 3 modos: Comparar, Validar y Limpiar. |
| Frontend | Interfaz generada por Streamlit (React), con CSS propio en `ui/styles.py` y componentes en `ui/components.py`. Sin recursos estáticos propios. |
| Backend | Módulos Python: `data_loader` (carga de Excel/CSV), `schema_mapper` (tipos), `comparator`/`diffing` (comparación), `validators` + `reglas_cmdb` + `validacion_base` + `catalogos` (reglas de 11 esquemas), `data_cleaning`, `reporting` (Excel en memoria). |
| Base de datos | **Ninguna.** El repositorio tenía un `database.py`, eliminado antes de esta tarea; `catalogos.py` lo reemplaza. |
| APIs e integraciones | Ninguna saliente. No expone una API propia (solo los endpoints internos de Streamlit). |
| Persistencia | Los archivos se procesan en memoria de la sesión; los reportes se descargan desde el navegador. No escribe en disco. |
| Rutas absolutas locales | **No había** en el código. Las únicas rutas de equipo estaban en `.claude/launch.json` (configuración del editor), que no forma parte del paquete. |
| Configuración | **No estaba parametrizada:** se ejecutaba con `streamlit run app.py` y los valores por defecto (modo de desarrollador, telemetría activa, escucha en todas las interfaces, recarga automática). |
| Logs | **No había** logs de aplicación ni de auditoría. |
| Errores | Manejo correcto, con mensajes en lenguaje natural (`show_error`), pero **se mostraba la traza técnica completa a cualquier usuario**. |
| Seguridad | Sin autenticación ni autorización. El HTML que se genera con datos del usuario se escapa correctamente (`html.escape`). |
| Dependencias | `requirements.txt` sin versiones fijas (`>=`). `xlrd` figuraba pero **no estaba instalado**, por lo que los `.xls` fallaban en ese entorno. **Pillow 12.3.0 tenía 42 vulnerabilidades conocidas** (pip-audit). |
| Pruebas | 36 pruebas automáticas propias (`tests/run_all.py`), todas correctas. Con Streamlit 1.67, 7 de ellas fallaban por un cambio en la forma de resolver rutas de `AppTest`. |

## 11.2 Modificaciones realizadas

Ninguna cambia las funcionalidades del validador: las reglas, la comparación y la limpieza son idénticas, y las 36 pruebas originales siguen pasando.

| Archivo | Cambio | Motivo |
|---|---|---|
| `configuracion.py` (nuevo) | Configuración por variables de entorno o `.env`, con perfiles `development`, `testing` y `production`; validación de valores; logs rotativos `app.log` y `auditoria.log`. | Parametrizar, separar entornos y tener logs con rotación. |
| `seguridad.py` (nuevo) | Lectura de la identidad que envía IIS (`X-CMDB-User`), bloqueo si falta (falla cerrado), auditoría sin contenido de archivos y saneamiento contra la inyección en logs. | Autenticación y auditoría. |
| `run_server.py` (nuevo) | Lanzador de producción. Carga `.env`, valida la configuración (`--check`) y arranca Streamlit con: escucha local, sin modo de desarrollador, sin recarga automática, sin telemetría, XSRF/CORS activos, límite de carga y orígenes permitidos. | Sustituye `streamlit run` por una ejecución con configuración segura y controlada. |
| `app.py` | Al inicio, carga la configuración y los logs y exige el acceso. Muestra el usuario en el menú lateral y audita la carga de archivos y las validaciones. | Seguridad y trazabilidad. |
| `ui/components.py` | `show_error` registra siempre la traza en `app.log`, y la oculta al usuario cuando `SHOW_TECHNICAL_DETAILS=false` (producción). | No exponer información técnica. |
| `requirements.txt` / `requirements-lock.txt` (nuevo) | Versiones fijadas y lock de 39 paquetes. Streamlit 1.67.0, Pillow 13.0.0, xlrd 2.0.2 y python-dotenv. | Reproducibilidad y corrección de los CVE. |
| `tests/test_app.py` | Ruta absoluta de `app.py` en `AppTest`; nueva prueba de bloqueo sin identidad. | Compatibilidad con Streamlit 1.67. |
| `tests/test_nucleo.py` | 3 pruebas nuevas: configuración, argumentos del servidor e identidad/logs. | Cobertura de las adecuaciones. |
| `.env.example`, `VERSION`, `.gitignore`, `.dockerignore`, `Dockerfile`, `docker-compose.yml` (nuevos o ampliados) | Configuración de ejemplo sin secretos, versión del paquete y exclusiones. | Empaquetado. |
| `deploy/` (nuevo) | 15 scripts de PowerShell, plantilla del servicio (WinSW) y plantilla de `web.config` de IIS. | Automatización del despliegue. |
| `docs/` (nuevo) | 11 documentos de entrega. | Documentación. |

## 11.3 Decisiones de arquitectura

| Decisión | Alternativa descartada | Motivo |
|---|---|---|
| **IIS** como proxy inverso | Nginx para Windows | IIS es nativo, tiene soporte del fabricante en Windows Server y se integra con AD sin módulos de terceros. |
| **SSO de Windows en IIS** (Kerberos/NTLM) + autorización por grupo | Formulario LDAP en la aplicación | Decisión confirmada por el cliente. La aplicación nunca recibe contraseñas y no se necesitan cuentas de servicio LDAP. |
| Streamlit escucha solo en **127.0.0.1** | Abrir el 8501 a la red | Decisión confirmada por el cliente. Evita saltarse la autenticación. |
| Servidor de aplicaciones: el **servidor integrado de Streamlit** (Uvicorn/Starlette, ASGI) | Gunicorn, Waitress u otro WSGI | Streamlit no es una aplicación WSGI, y su servidor integrado es el de producción. Se desactivan las funciones de desarrollo y se pone detrás de IIS. Gunicorn no existe para Windows. |
| **WinSW** como envoltorio del servicio | NSSM, o una tarea programada | WinSW es MIT, se configura con XML versionable y tiene reinicio ante fallos y rotación de logs. NSSM no tiene versiones nuevas desde 2017. |
| Versiones en `releases\` + junction `current` | Sobrescribir en sitio | Permite actualizar con la versión anterior en línea y hacer rollback en segundos. |
| Certificado autofirmado | — | Decisión confirmada por el cliente para la POC. Producción debe usar la CA corporativa. |
| Dominio parametrizable | `ValidadorCMDB.com` fijo | Decisión confirmada por el cliente. `.com` es un dominio público. |

## 11.4 Riesgos

| ID | Riesgo | Prob. | Impacto | Mitigación |
|---|---|---|---|---|
| R-01 | El nombre "Servidor ativos" tiene un espacio y no es un hostname válido; los nombres de la URL no están confirmados | Alta | Medio | Parámetros `ServerShortName` y `PublicHostName`. `00-verificar-requisitos.ps1` bloquea la publicación mientras digan `CAMBIAR`. |
| R-02 | Recursos del servidor sin confirmar | Media | Alto | Requisitos del documento 1, verificación automática y prueba de rendimiento P-23. |
| R-03 | **WebSocket + Autenticación de Windows + ARR** no se pudo probar sin el servidor. Con NTLM, algún navegador podría no reautenticar el handshake WebSocket. | Media | Alto | Prueba P-15 en Edge y Chrome. Preferir Kerberos (SPN, doc. 3.7) y la zona de intranet. |
| R-04 | Que URL Rewrite **no complete `{LOGON_USER}`** en la cabecera, según el orden de los módulos de IIS. Sin validar en el servidor. | Media | Medio | La aplicación falla cerrada (bloquea el acceso). Prueba P-14. Contingencia: `AUTH_HEADER_REQUIRED=false`; IIS sigue autenticando y autorizando, pero se pierde el usuario en la auditoría de la aplicación (queda en el log de IIS). |
| R-05 | El certificado autofirmado provoca advertencias y que los usuarios se acostumbren a aceptarlas | Alta | Medio | Distribuir el `.cer` por GPO. Usar la CA corporativa en producción. |
| R-06 | Sesiones concurrentes con archivos grandes pueden agotar la RAM (procesamiento en memoria) | Media | Alto | Límite de 200 MB, dimensionamiento de RAM y monitoreo. |
| R-07 | URLs de descarga de URL Rewrite, ARR o WinSW que cambien o no estén accesibles por el proxy corporativo | Baja | Medio | Paquete offline (`tools\`), o descarga manual a `C:\Apps\ValidadorCMDB\tools`. |
| R-08 | `Default Web Site` ocupando los puertos 80/443 con otra aplicación | Baja | Alto | `StopDefaultWebSite` en los parámetros; verificación previa de puertos. Confirmar que el servidor no aloja otros sitios. |
| R-09 | Cambio funcional menor: el usuario ve "Usuario: DOMINIO\usuario" en el menú lateral, y en producción no ve el detalle técnico de los errores | — | Bajo | Necesario para la seguridad y la trazabilidad. Se informa aquí. |
| R-10 | Nueva versión de Streamlit (1.58 → 1.67) | Baja | Medio | Las 40 pruebas pasan con 1.67, incluidas las 8 que recorren la interfaz con `AppTest`. En el navegador solo se verificó el arranque (la pantalla de acceso sin identidad). Validar con usuarios en P-16. |

## 11.5 Restricciones

- **No se ha desplegado en el servidor de destino.** Todo lo ejecutado lo fue en el equipo de desarrollo (Windows 11). No se ejecutaron en ningún momento la instalación de IIS, ARR o URL Rewrite, el registro del servicio, las ACL, el firewall ni el certificado (requieren el servidor y privilegios de administrador). Ver el documento 8, sección 8.2.
- Docker no está disponible en el equipo de desarrollo: `Dockerfile` y `docker-compose.yml` **no se probaron**, y no aplican a Windows Server 2019.
- No hay base de datos: no aplican scripts de inicialización ni de migración.
- La aplicación se publica en la raíz del sitio; un subdirectorio requeriría `server.baseUrlPath` (no incluido).
- Una sola instancia: Streamlit guarda las sesiones en memoria. Para alta disponibilidad con varias instancias se necesitaría afinidad de sesión (ARR Server Farm con *client affinity*), fuera del alcance de la POC.

## 11.6 Cambios de la versión 1.0.1 (2026-11-27)

Revisión técnica del paquete 1.0.0. No cambia ninguna funcionalidad del validador.

| Hallazgo | Gravedad | Corrección |
|---|---|---|
| La carpeta del proyecto había perdido 38 archivos que sí estaban en `ValidadorCMDB-1.0.0.zip`: `configuracion.py`, `seguridad.py`, `run_server.py`, `deploy/`, `docs/` y Docker. Sin ellos `app.py` no arrancaba. El ZIP se había armado a mano y no había forma de regenerarlo. | Alta | Se restauraron desde el ZIP, con checksum verificado. Nuevo `deploy/windows/empaquetar.ps1`: el paquete se genera desde una lista de archivos permitidos, comprueba los imprescindibles y ejecuta las pruebas sobre la copia antes de crear el ZIP. |
| Un `.env` con BOM, como lo guardan el Bloc de notas y `Set-Content -Encoding UTF8` de PowerShell 5.1, hacía que `APP_ENV` se ignorara en silencio. La aplicación arrancaba en `development`, con `AUTH_MODE=none` si no estaba indicado, y mostraba el detalle técnico. | Alta | `configuracion.py` lee el `.env` con `utf-8-sig`. Prueba automática nueva. |
| Si `CMDB_ENV_FILE` apuntaba a un archivo inexistente, la aplicación arrancaba con los valores de desarrollo. | Media | Ahora no arranca y `run_server.py` termina con código 2 y un mensaje claro. |
| Los componentes descargados (WinSW, URL Rewrite, ARR) no se verificaban. | Media | Parámetros `WinSWSha256`, `UrlRewriteSha256` y `ArrSha256`: si se completan, se rechaza cualquier archivo distinto. |
| Faltaban las cabeceras CSP `frame-ancestors` y `Permissions-Policy`, y HSTS estaba pendiente para producción. | Baja | Se agregan las dos cabeceras. HSTS se activa automáticamente solo con un certificado de CA. |

Verificado en el equipo de desarrollo:

- 41 pruebas automáticas correctas, también sobre la copia empaquetada.
- El checksum del ZIP coincide.
- El ZIP no contiene `.env`, logs ni `__pycache__`, y sus rutas usan `/`.
- El paquete descomprimido arranca en `production`, responde `ok` en `/_stcore/health`, bloquea el acceso sin la cabecera de identidad y lo registra en `auditoria.log`.
- Todos los scripts PowerShell compilan y el `web.config` generado es XML válido en ambos modos de certificado.

**Sigue sin probarse en el servidor de destino.**

## 11.7 Información pendiente del cliente

1. El hostname real del servidor (`hostname`).
2. El dominio de AD y el nombre DNS definitivo de la URL.
3. Los grupos de AD autorizados (y su creación si no existen).
4. CPU, RAM y disco del servidor.
5. Las redes de usuarios permitidas en el firewall.
6. Para producción: el certificado de la CA corporativa y la política de retención de logs y respaldos.
