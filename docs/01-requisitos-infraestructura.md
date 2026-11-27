# 1. Requisitos técnicos de infraestructura

Validador CMDB 1.0.1. La aplicación es Streamlit con Python 3.13. Se instala On-Premise en Windows Server con IIS como proxy inverso y autenticación de Active Directory.

## 1.1 Ficha del despliegue (datos recibidos y pendientes)

| Dato | Valor | Estado |
|---|---|---|
| Ambiente | Pruebas / POC (`APP_ENV=testing`) | Confirmado |
| Sistema operativo | Windows Server 2019 | Confirmado |
| Framework | Streamlit | Confirmado (Streamlit 1.67.0) |
| Python | 3.13 | Confirmado (64 bits, para todos los usuarios) |
| IP del servidor | 192.168.192.134 | Confirmado |
| Nombre del servidor | "Servidor ativos" | **Pendiente.** Con espacio no puede ser un hostname. Se necesita la salida del comando `hostname` en el servidor. |
| URL esperada | "ValidadorCMDB.com" | **Pendiente.** `.com` es un dominio público. Se parametriza como `validadorcmdb.<dominio-AD>`; ver la sección 1.6. |
| Puerto de la aplicación | 8501 | Confirmado. Escucha solo en 127.0.0.1 y se publica por IIS en 80/443. |
| Base de datos | No aplica | Confirmado |
| Recursos del servidor | Por confirmar | **Pendiente.** Se validan con `00-verificar-requisitos.ps1`. |
| Docker | Por confirmar | No se usa en la POC; ver la sección 1.8. |
| Acceso a Internet | Sí | Confirmado. Igualmente se incluye la instalación offline. |
| Autenticación | Active Directory, con SSO de Windows en IIS | Confirmado. **Pendiente:** el nombre del dominio y los grupos de AD autorizados. |
| Certificado | Autofirmado (POC) | Confirmado |

## 1.2 Hardware

La aplicación carga cada archivo en memoria y lo procesa con pandas. Como regla práctica, el consumo es de 5 a 10 veces el tamaño del archivo por cada usuario que trabaja a la vez.

| Recurso | Pruebas / POC (mínimo) | Producción (recomendado) | Base de cálculo |
|---|---|---|---|
| CPU | 2 vCPU | 4 vCPU | Validar 5.000 filas tarda unos 3 s en 1 núcleo. Hay un proceso por servidor y cada sesión usa su propio hilo. |
| RAM | 4 GB | 8 GB (16 GB si se suben archivos cercanos a 200 MB con varios usuarios a la vez) | Windows + IIS ≈ 2 GB; la aplicación en reposo ≈ 250 MB; cada sesión activa ocupa de 5 a 10 veces el tamaño del archivo. |
| Disco | 5 GB libres | 20 GB libres | Cada versión con su entorno virtual ocupa ≈ 600 MB y se conservan 3. Logs: hasta 2 × 10 × 10 MB. Respaldos: 10 ZIP. |
| Red | 100 Mbps LAN | 1 Gbps LAN | Las cargas de archivos viajan del navegador al servidor. |

La memoria y la CPU reales se miden con `estado.ps1` durante las pruebas de rendimiento (plan de pruebas PR-01).

## 1.3 Software

| Componente | Requisito | Quién lo instala |
|---|---|---|
| Windows Server | 2019 o superior, 64 bits, unido al dominio de AD | Infraestructura |
| PowerShell | 5.1 (incluido en Windows) | — |
| Python | 3.13.x de 64 bits desde python.org, con "Install for all users" y en `C:\Program Files\Python313` | Infraestructura (prerrequisito) |
| IIS 10 + WebSockets + Autenticación de Windows + Autorización URL | Roles de Windows | `02-configurar-iis.ps1` |
| URL Rewrite 2.1 y ARR 3.0 | Extensiones de IIS de Microsoft | `02-configurar-iis.ps1` |
| WinSW 2.12 | Servicio de Windows | `01-instalar-aplicacion.ps1` |
| Motor de base de datos | **No aplica** | — |

## 1.4 Permisos

| Quién | Necesita |
|---|---|
| Administrador que instala | Administrador local del servidor (consola elevada). Para el DNS y el SPN, un usuario con permisos en DNS y AD, o una solicitud al área correspondiente. |
| Cuenta del servicio | `NT AUTHORITY\LocalService` (sin privilegios). Solo lectura sobre la aplicación y escritura en `logs\`. Ver la matriz del documento 5. |
| Grupo de aplicaciones de IIS | `ApplicationPoolIdentity`, con solo lectura sobre `iis\` |
| Usuarios finales | Pertenecer al grupo de AD autorizado (`AllowedGroups`) |

## 1.5 Conectividad y puertos

Ver el detalle en el documento 5. En resumen:

- **Entrada desde la red corporativa:** TCP 443 (HTTPS) y TCP 80 (solo redirige a HTTPS).
- **TCP 8501:** solo en local (127.0.0.1) y bloqueado en el firewall.
- **Salida del servidor hacia los controladores de dominio:** Kerberos 88, LDAP 389 y RPC/SMB, que el servidor ya usa por estar unido al dominio. La aplicación no abre conexiones LDAP propias.
- **Salida a Internet:** solo durante la instalación, hacia `pypi.org`, `files.pythonhosted.org`, `github.com` y `download.microsoft.com`. En ejecución no necesita Internet; la telemetría de Streamlit queda desactivada.

## 1.6 DNS interno

El nombre "ValidadorCMDB.com" es un dominio público de Internet, que podría estar registrado por un tercero. Usarlo dentro de la red obliga a crear una zona `ValidadorCMDB.com` en el DNS interno, que oculta el dominio público, y dificulta emitir certificados. Se recomienda un nombre bajo el dominio de AD:

| Registro | Tipo | Valor |
|---|---|---|
| `validadorcmdb.<dominio-AD>` | A | 192.168.192.134 |

Si la organización exige el nombre `ValidadorCMDB.com`, basta con poner ese valor en `PublicHostName` y crear la zona interna; no hay que cambiar código.

## 1.7 Certificados SSL/TLS

| Ambiente | Certificado |
|---|---|
| Pruebas / POC | Autofirmado, generado por `02-configurar-iis.ps1`, válido 2 años, RSA 2048 / SHA-256. Incluye en el SAN el nombre DNS, el nombre corto y la IP. Los navegadores mostrarán una advertencia hasta que el `.cer` se distribuya a los equipos (por GPO o importándolo a mano). |
| Producción | Emitido por la CA corporativa (AD CS), con el mismo SAN. Se importa en `LocalMachine\My` y se configura `CertificateMode='Thumbprint'`. |

## 1.8 Contenedores

Windows Server 2019 no ejecuta contenedores Linux de forma soportada, y la imagen de Python es Linux. Por eso la POC usa el servicio de Windows con IIS. Se entregan `Dockerfile` y `docker-compose.yml` para un posible host Linux futuro, sin probar (ver el informe de hallazgos).

## 1.9 Servidores sin acceso a Internet

1. En un equipo con Internet y Python 3.13 x64, ejecute `deploy\windows\preparar-instalacion-offline.ps1` dentro del paquete descomprimido. El script descarga:
   - todas las dependencias (`wheels\`, unos 100 MB);
   - WinSW, URL Rewrite y ARR (`tools\`);
   - el archivo de hashes SHA-256 (`SHA256SUMS-offline.txt`).
2. Copie la carpeta completa al servidor. Los instaladores detectan `wheels\` y `tools\` y no se conectan a Internet.
3. El instalador de Python 3.13 x64 se copia y se instala a mano, porque es un prerrequisito.

## 1.10 Diferencias entre Pruebas y Producción

| Aspecto | Pruebas / POC | Producción |
|---|---|---|
| `APP_ENV` | `testing` | `production` |
| Detalle técnico de errores | Visible para los usuarios autenticados (facilita el soporte) | Oculto; queda solo en `logs\app.log` |
| Errores de Streamlit (`showErrorDetails`) | `type` | `none` |
| Autenticación | Windows (AD) por IIS | Igual; no se puede desactivar (`AUTH_MODE=none` está prohibido) |
| Certificado | Autofirmado | CA corporativa |
| CPU / RAM | 2 vCPU / 4 GB | 4 vCPU / 8-16 GB |
| Firewall 80/443 | `LocalSubnet` | Las redes de usuarios definidas por seguridad |
| Monitoreo | `estado.ps1` manual | `estado.ps1` programado o sondeo de `https://<url>/_stcore/health` desde la herramienta corporativa |
| Respaldos | Antes de cada cambio | Además, diarios con el Programador de tareas |
