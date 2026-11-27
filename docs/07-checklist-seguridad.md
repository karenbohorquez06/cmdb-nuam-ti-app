# 7. Checklist de seguridad

Estados:

- **Implementado:** está en el código o en los scripts.
- **Verificado:** además se comprobó en el equipo de desarrollo.
- **Servidor:** se comprueba en el servidor de destino (plan de pruebas).
- **Pendiente:** requiere una decisión o acción del cliente.

| # | Control | Cómo se cumple | Estado |
|---|---|---|---|
| S-01 | Sin credenciales en el código fuente | La aplicación no usa contraseñas, claves ni cadenas de conexión. El `.env` no contiene secretos y el `.env.example` no tiene valores reales. | Verificado |
| S-02 | Gestión de secretos | No hay secretos que gestionar: la autenticación la hace IIS con Kerberos/NTLM y la aplicación nunca ve contraseñas. Si en el futuro se agregan secretos, deben ir en variables de entorno del servicio o en DPAPI, nunca en el repositorio. `.env` está en `.gitignore`. | Implementado |
| S-03 | Autenticación corporativa | Autenticación de Windows (AD) en IIS, con la anónima desactivada salvo en `/_stcore/health`. | Implementado · Servidor |
| S-04 | Autorización | Reglas de Autorización URL de IIS: solo los grupos de `AllowedGroups`. | Implementado · Servidor |
| S-05 | Integración con AD/LDAP | Se usa la integración nativa de Windows (SSO). La aplicación no hace binds LDAP ni guarda cuentas de servicio. | Implementado |
| S-06 | La aplicación no puede saltarse | Streamlit escucha solo en `127.0.0.1`, el firewall bloquea el 8501 y la aplicación bloquea la sesión si falta la cabecera de identidad (falla cerrado). | Verificado (escucha local, bloqueo sin cabecera) · Servidor (firewall) |
| S-07 | La cabecera de identidad no se puede falsificar | IIS sobrescribe `X-CMDB-User` con `{LOGON_USER}`. Solo IIS habla con 127.0.0.1:8501. Se valida el formato del usuario (máx. 128 caracteres, caracteres permitidos). | Implementado · Verificado (validación) · Servidor (sobrescritura) |
| S-08 | Cifrado en tránsito | HTTPS con TLS en 443 y redirección 301 de HTTP a HTTPS. Los protocolos y cifrados los define Windows (SCHANNEL); revisar que TLS 1.0/1.1 estén deshabilitados según la política. | Implementado · Servidor |
| S-09 | Certificado | POC: autofirmado, RSA 2048/SHA-256, clave no exportable. Producción: CA corporativa. | Implementado · **Pendiente** (certificado de CA para producción) |
| S-10 | HSTS | `02-configurar-iis.ps1` agrega `Strict-Transport-Security: max-age=31536000` (sin `includeSubDomains`) **solo** con `CertificateMode='Thumbprint'` (CA corporativa). Con el autofirmado no se activa, porque impediría aceptar la advertencia del navegador. | Implementado (1.0.1) · Servidor |
| S-11 | Cabeceras de seguridad | `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: same-origin`, `Content-Security-Policy: frame-ancestors 'self'` y `Permissions-Policy` sin cámara, micrófono ni ubicación (1.0.1). Se eliminan `Server` y `X-Powered-By`. | Implementado · Servidor |
| S-12 | Protección CSRF/XSRF y CORS | `server.enableXsrfProtection=true` y `server.enableCORS=true`, con orígenes permitidos explícitos (`CORS_ALLOWED_ORIGINS`). | Verificado (configuración) · Servidor |
| S-13 | Validación de entradas | Solo se aceptan `.xlsx`, `.xlsm`, `.xls` y `.csv` (`check_extension`). Tamaño máximo de 200 MB en Streamlit y en IIS. Los archivos se leen como datos (`dtype=str`), sin ejecutar macros ni fórmulas. Los textos del usuario se escapan con `html.escape` antes de mostrarse como HTML. | Verificado (pruebas) |
| S-14 | Errores sin exponer información | En `production`, el usuario no ve trazas (`showErrorDetails=none`, `SHOW_TECHNICAL_DETAILS=false`) y el detalle va a `app.log`. En `testing` el detalle es visible para los usuarios autenticados, a propósito, para facilitar el soporte. | Verificado (pruebas de configuración) |
| S-15 | Modo debug deshabilitado | Fuera de `development`: sin recarga automática, sin herramientas de desarrollador, sin `runOnSave`. Se rechaza `APP_ENV=production` con `AUTH_MODE=none`. | Verificado |
| S-16 | Telemetría y conexiones salientes | `browser.gatherUsageStats=false`. La aplicación no hace llamadas salientes en ejecución. | Verificado (configuración) |
| S-17 | Mínimo privilegio en el servicio | `NT AUTHORITY\LocalService`, con solo lectura sobre el código y escritura únicamente en `logs\`, y sin acceso a `backups\`. | Implementado · Servidor |
| S-18 | Mínimo privilegio en IIS | `ApplicationPoolIdentity`, con solo lectura sobre `iis\` y sin código administrado. | Implementado · Servidor |
| S-19 | Auditoría y trazabilidad | `auditoria.log` registra inicio de sesión, acceso denegado, archivo cargado (nombre y tamaño) y validación (esquema y conteos), siempre con el usuario de AD. IIS deja su log de accesos en `C:\inetpub\logs\LogFiles`, y `despliegue.log` registra cada instalación, actualización o rollback. | Verificado (auditoría) · Servidor (IIS) |
| S-20 | Información sensible en logs | No se registra el contenido de los archivos, solo metadatos. Se eliminan los saltos de línea y caracteres de control de los valores registrados (anti-inyección en logs) y se recortan los textos largos. | Verificado |
| S-21 | Rotación de logs | `RotatingFileHandler` de 10 MB × 10 por log, y WinSW de 10 MB × 8 para la salida estándar. | Verificado (configuración) |
| S-22 | Vulnerabilidades de dependencias | `pip-audit` sobre `requirements-lock.txt`: **0 vulnerabilidades conocidas** (2026-11-26), después de pasar de Pillow 12.3 a 13.0 y de Streamlit 1.58 a 1.67. Repetir en cada actualización. | Verificado |
| S-23 | Integridad de la instalación offline | `SHA256SUMS-offline.txt` con los hashes de los wheels y los instaladores. | Implementado |
| S-24 | Sin exposición a Internet | Las reglas de firewall se limitan a los perfiles de dominio y privado y a `FirewallRemoteAddress`. No publicar en el perímetro sin autorización de seguridad. | Implementado · **Pendiente** (definir las redes de usuarios) |
| S-25 | Datos en reposo | No hay base de datos ni se guardan archivos de usuarios: los datos viven solo en la memoria de la sesión. Los respaldos contienen configuración y código, no datos de negocio. | Verificado (revisión de código) |
| S-26 | Componentes de terceros descargados | WinSW se descarga de su release oficial de GitHub. URL Rewrite y ARR, de `download.microsoft.com`. Desde 1.0.1, si se completan `WinSWSha256`, `UrlRewriteSha256` y `ArrSha256` en `parametros.psd1`, los instaladores rechazan cualquier archivo que no coincida; si están vacíos, avisan y muestran el hash. Verificar además la firma de los MSI (`Get-AuthenticodeSignature`) si la política lo exige. | Implementado (1.0.1) · **Pendiente** (que el cliente fije los hashes aprobados) |
| S-28 | Configuración que falla cerrado | Desde 1.0.1: un `.env` guardado con BOM (Bloc de notas, `Set-Content -Encoding UTF8` de PowerShell 5.1) se lee correctamente. Antes, `APP_ENV` se ignoraba y la aplicación arrancaba en `development` sin autenticación. Si `CMDB_ENV_FILE` apunta a un archivo que no existe, el servicio no arranca. | Verificado (pruebas y arranque del paquete) |
| S-29 | Integridad del paquete | `empaquetar.ps1` genera el ZIP desde una lista de archivos permitidos (nunca `.env`, logs ni entornos virtuales), comprueba que estén los archivos imprescindibles, ejecuta las pruebas sobre la copia y publica el SHA-256. | Verificado |
| S-27 | Protección contra el uso excesivo de recursos | Límite de carga de 200 MB. No hay límite de sesiones concurrentes: dimensionar la RAM (documento 1) y vigilar con `estado.ps1`. | Implementado · Servidor (prueba de rendimiento) |
