# 8. Plan de pruebas y criterios de aceptación

**Ejecutada** significa que la prueba se corrió en el equipo de desarrollo (Windows 11, Python 3.13.7, 2026-11-26) y su resultado está registrado aquí. **Pendiente** significa que solo puede ejecutarse en el servidor de destino (Windows Server 2019, IIS, AD, red corporativa).

Ninguna prueba marcada Pendiente ha sido ejecutada: el despliegue en el servidor **no** se ha realizado todavía.

## 8.1 Pruebas ejecutadas en desarrollo

| ID | Prueba | Cómo | Resultado |
|---|---|---|---|
| E-01 | Instalación de dependencias en un entorno limpio | Venv nuevo + `pip install -r requirements.txt`, luego `pip check` | OK, 39 paquetes, "No broken requirements found" |
| E-02 | Vulnerabilidades conocidas | `pip-audit -r requirements-lock.txt` | OK, "No known vulnerabilities found" (antes: 42 en Pillow 12.3.0) |
| E-03 | Funcionalidades existentes | `python -m tests.run_all`: 32 pruebas de núcleo y 8 de interfaz (los 3 modos del asistente, los 11 esquemas y el contrato de validadores) | OK, 40/40 |
| E-04 | Configuración por entorno | Pruebas `test_configuracion_*` y `test_servidor_sin_debug_*` | OK: valores inválidos rechazados, `production` sin debug y sin `AUTH_MODE=none` |
| E-05 | Control de acceso sin identidad | Prueba `test_sin_identidad_de_iis_se_bloquea_el_acceso` y navegador sobre el servidor real | OK: muestra "Acceso no autorizado" y no muestra el asistente |
| E-06 | Validación de la cabecera e inyección en logs | Prueba `test_identidad_desde_cabecera_y_logs_sin_inyeccion` | OK |
| E-07 | Arranque con `run_server.py` y health check | Servidor con `.env` de testing; `GET /_stcore/health` | OK: `ok`, HTTP 200 |
| E-08 | Escucha solo local | `netstat` y conexión por la IP de red del equipo | OK: `127.0.0.1` únicamente; conexión por la IP de red rechazada |
| E-09 | Generación de logs | Revisión de `app.log` y `auditoria.log` | OK: inicio del servidor, `inicio_sesion`, `validacion`, `acceso_denegado` |
| E-10 | Flujo de instalación sin servicio ni IIS | Funciones reales de `release.ps1` en una carpeta temporal: copia, venv, pip (lock), pip check, compileall, 40 pruebas, `.env`, `--check`, junction | OK en 127 s |
| E-11 | La aplicación instalada arranca como lo hará el servicio | `current\.venv\Scripts\python.exe run_server.py` con `CMDB_ENV_FILE` y `Test-Salud` | OK |
| E-12 | Conmutación de versión y rollback | `Set-Junction` 1.0.0 → 1.0.1 → 1.0.0 y `Get-ReleaseActual` | OK, versión original intacta |
| E-13 | Sintaxis de los scripts | Parser de PowerShell 5.1 sobre los 15 `.ps1`, más verificación ASCII | OK, 0 errores |
| E-14 | Configuración inválida | `APP_ENV=production` + `AUTH_MODE=none` → `run_server.py --check` | OK: código 2 y mensaje claro |

## 8.2 Pruebas pendientes en el servidor de destino

| ID | Área | Prueba | Pasos | Resultado esperado |
|---|---|---|---|---|
| P-01 | Requisitos | Verificación previa | `00-verificar-requisitos.ps1` | Sin `[ERROR]` |
| P-02 | Dependencias | Instalación | `01-instalar-aplicacion.ps1` | "Pruebas automaticas correctas" e "Instalacion completada" |
| P-03 | Servicio | Estado y cuenta | `sc.exe qc ValidadorCMDB` | `AUTO_START (DELAYED)`, `SERVICE_START_NAME: NT AUTHORITY\LocalService` |
| P-04 | Permisos | ACL | `icacls C:\Apps\ValidadorCMDB`, `icacls ...\logs` y `icacls ...\backups` | Según la matriz del documento 5 |
| P-05 | Disponibilidad | Health local | `estado.ps1` | `ESTADO: SANO` |
| P-06 | Publicación | IIS | `02-configurar-iis.ps1` | "Health check a traves de IIS: HTTP 200" |
| P-07 | URL por IP | Navegador en otro equipo → `https://192.168.192.134` | — | Carga la aplicación (NTLM; puede pedir credenciales) |
| P-08 | URL por nombre | `https://NOMBRE_SERVIDOR` | — | Carga sin pedir contraseña |
| P-09 | URL por dominio | `https://validadorcmdb.<dominio>` | Tras el DNS (doc. 3.4) | Carga sin pedir contraseña; certificado de confianza si se distribuyó el `.cer` |
| P-10 | Redirección | `http://validadorcmdb.<dominio>` | — | 301 a `https://` |
| P-11 | Puerto interno cerrado | `Test-NetConnection 192.168.192.134 -Port 8501` desde otro equipo | — | `False` |
| P-12 | Autenticación | Usuario del grupo autorizado | — | Entra y ve "Usuario: DOMINIO\usuario" en el menú lateral |
| P-13 | Autorización | Usuario del dominio **fuera** del grupo | — | 401 de IIS |
| P-14 | Identidad propagada | Tras P-12, revisar `logs\auditoria.log` | — | `evento=inicio_sesion usuario=DOMINIO\usuario` |
| P-15 | WebSocket con Autenticación de Windows | Recorrer el asistente completo en Edge y Chrome | — | Sin mensajes "Connection error". Riesgo R-03 del informe. |
| P-16 | Funcionalidades | Los 3 modos (Comparar, Validar, Limpiar) con archivos reales de la CMDB, 2 esquemas como mínimo, y las descargas Excel/CSV | — | Mismos resultados que en desarrollo |
| P-17 | Carga grande | Archivo de ~50 MB, y luego uno de más de 200 MB | — | El de 50 MB se procesa; el de más de 200 MB se rechaza con un mensaje |
| P-18 | Persistencia | Revisar `config\`, `logs\` y `releases\` tras reiniciar el servidor | — | La configuración se conserva. No se guardan archivos de usuarios (comportamiento esperado). |
| P-19 | Logs | Rotación | Bajar temporalmente `LOG_MAX_MB=1`, generar actividad y revisar `app.log.1` | Rota sin perder escritura. Restaurar el valor. |
| P-20 | Errores | Archivo corrupto o con una extensión no permitida | — | Mensaje claro; en `testing` el detalle es plegable; queda la traza en `app.log` |
| P-21 | Reinicio automático | Terminar el proceso: `Stop-Process -Name python -Force` (solo en la POC) | — | El servicio vuelve en ≤ 15 s; `estado.ps1` SANO |
| P-22 | Reinicio del servidor | `Restart-Computer` | Después, `estado.ps1` | SANO sin intervención |
| P-23 | Rendimiento | 5 usuarios a la vez validando un archivo de 10.000 filas | `estado.ps1` durante la prueba; Administrador de tareas | Respuesta < 10 s por validación; RAM < 70 %; CPU sin saturación sostenida |
| P-24 | Actualización | Cambiar `VERSION` a 1.0.1 en una copia del paquete y ejecutar `actualizar.ps1` | — | Versión 1.0.1 activa, respaldo creado |
| P-25 | Rollback | `rollback.ps1` | — | Vuelve a 1.0.0 y `estado.ps1` SANO |
| P-26 | Rollback automático | Actualizar con un `.env` inválido (p. ej. `APP_PORT=80`) | — | `actualizar.ps1` falla y queda activa la versión anterior. Restaurar el `.env`. |
| P-27 | Respaldo y restauración | `respaldar.ps1`, cambiar `.env`, `restaurar.ps1 -Respaldo <zip>` | — | `.env` restaurado y el servicio responde |
| P-28 | Base de datos / servicios externos | — | — | No aplica (sin base de datos ni integraciones salientes). AD se prueba en P-12 y P-13. |

## 8.3 Criterios de aceptación del despliegue

El despliegue de la POC se acepta cuando se cumple **todo** lo siguiente:

1. P-01 a P-06 correctas: instalación, servicio, permisos y publicación.
2. Acceso desde **un equipo distinto al servidor** por al menos la URL de dominio o la de nombre (P-08 o P-09), con redirección HTTP→HTTPS (P-10).
3. El puerto 8501 no es accesible desde la red (P-11).
4. Solo los usuarios del grupo autorizado acceden (P-12 y P-13), y la auditoría registra el usuario (P-14).
5. El asistente completo funciona en Edge sin errores de conexión (P-15) y con archivos reales (P-16).
6. El servicio se recupera solo ante una caída del proceso y ante un reinicio del servidor (P-21 y P-22).
7. Actualización y rollback ejecutados con éxito (P-24 y P-25).
8. Sin errores en `logs\app.log` durante las pruebas, salvo los provocados en P-20.

Registre cada resultado con la fecha, el responsable y la evidencia (captura o extracto de log).
