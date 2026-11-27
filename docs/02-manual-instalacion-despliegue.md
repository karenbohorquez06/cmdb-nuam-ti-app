# 2. Manual de instalación y despliegue (paso a paso)

Destino: Windows Server 2019, con el Validador CMDB como servicio de Windows y publicado por IIS.

Todos los comandos se ejecutan en **PowerShell como Administrador** en el servidor. No hay que modificar código fuente: solo `deploy\windows\parametros.psd1`.

## 2.0 Antes de empezar: datos que hay que confirmar

| Parámetro (`parametros.psd1`) | Qué poner | Cómo obtenerlo |
|---|---|---|
| `ServerShortName` | Nombre real del servidor, sin espacios | Comando `hostname` en el servidor |
| `PublicHostName` | Nombre DNS interno, por ejemplo `validadorcmdb.midominio.local` | Área de DNS / AD |
| `AllowedGroups` | Grupos de AD con acceso, por ejemplo `MIDOMINIO\GG-ValidadorCMDB-Usuarios` | Área de AD. Si el grupo no existe, hay que crearlo y agregarle los usuarios. |
| `PythonExe` | Ruta de `python.exe` 3.13 | Por defecto `C:\Program Files\Python313\python.exe` |
| `FirewallRemoteAddress` | Redes desde las que se permite el acceso | Seguridad / redes. Por defecto `LocalSubnet`. |

## 2.1 Estructura que se crea

```
C:\Apps\ValidadorCMDB\
├── releases\
│   ├── 1.0.0\            código de la versión + .venv propio (solo lectura para el servicio)
│   └── historial.txt     registro de activaciones (lo usa el rollback)
├── current  ──►          unión (junction) a la versión activa
├── config\.env           configuración (se conserva entre versiones)
├── config\ValidadorCMDB-certificado.cer   certificado público para distribuir (POC)
├── logs\                 app.log, auditoria.log, despliegue.log, servicio\ (escritura del servicio)
├── service\              ValidadorCMDB.exe (WinSW) + ValidadorCMDB.xml
├── iis\web.config        sitio IIS (proxy inverso)
├── backups\              respaldos ZIP
└── tools\                instaladores descargados (WinSW, URL Rewrite, ARR)
```

## 2.2 Paso 1: prerrequisitos

1. **Python 3.13 x64.** Descargue el instalador de python.org (Windows installer, 64-bit). Para una instalación desatendida:

   ```powershell
   .\python-3.13.X-amd64.exe /quiet InstallAllUsers=1 PrependPath=0 Include_test=0 TargetDir="C:\Program Files\Python313"
   ```

   Verifique la instalación:

   ```powershell
   & "C:\Program Files\Python313\python.exe" --version
   ```

2. **Unir el servidor al dominio**, si aún no lo está. Es necesario para el inicio de sesión con Active Directory.
3. **Copiar y descomprimir el paquete**, por ejemplo en `C:\Instaladores\ValidadorCMDB-1.0.1\`:

   ```powershell
   Expand-Archive -Path C:\Instaladores\ValidadorCMDB-1.0.1.zip -DestinationPath C:\Instaladores\ValidadorCMDB-1.0.1
   ```

   ```powershell
   Get-ChildItem -Recurse C:\Instaladores\ValidadorCMDB-1.0.1 | Unblock-File
   ```

   ```powershell
   cd C:\Instaladores\ValidadorCMDB-1.0.1\deploy\windows
   ```

4. **Editar `parametros.psd1`** con los datos de la sección 2.0:

   ```powershell
   notepad .\parametros.psd1
   ```

5. **Verificar los requisitos.** El script no modifica nada:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\00-verificar-requisitos.ps1
   ```

   Corrija todo lo marcado como `[ERROR]` antes de seguir. Los `[WARN]` son avisos, por ejemplo que el DNS todavía no está creado.

> **Sin Internet:** antes de copiar el paquete, ejecute `preparar-instalacion-offline.ps1` en un equipo con Internet (ver documento 1, sección 1.9).

## 2.3 Paso 2: instalar la aplicación y el servicio

```powershell
powershell -ExecutionPolicy Bypass -File .\01-instalar-aplicacion.ps1
```

El script hace lo siguiente y deja todo registrado en `C:\Apps\ValidadorCMDB\logs\despliegue.log`:

1. Crea los directorios de la sección 2.1.
2. Copia el código a `releases\1.0.0`.
3. **Crea el entorno virtual** (`python -m venv`).
4. **Instala las dependencias** desde `requirements-lock.txt`, desde PyPI o desde `wheels\` si está presente.
5. Ejecuta `pip check` y precompila el código.
6. Ejecuta las **40 pruebas automáticas**. Si alguna falla, la versión no se activa. Se pueden omitir con `-OmitirPruebas`.
7. Crea `config\.env` a partir de `.env.example` con los valores de `parametros.psd1` y **valida la configuración** con `run_server.py --check`.
8. **Registra el servicio de Windows** `ValidadorCMDB` con WinSW:
   - inicio **automático (retrasado)**, para que arranque solo después de reiniciar el servidor;
   - cuenta `NT AUTHORITY\LocalService`;
   - **recuperación ante fallos**: reinicia a los 10 s, 30 s y 60 s, y el contador se reinicia cada hora. La configura tanto en WinSW como en el Administrador de servicios.
9. Aplica **permisos de mínimo privilegio** (documento 5).
10. Arranca el servicio y comprueba `http://127.0.0.1:8501/_stcore/health`, que debe responder `ok`.

Resultado esperado al final: `Version activa y respondiendo ...` y `Instalacion completada`.

## 2.4 Paso 3: publicar en IIS (URL, HTTPS, AD y firewall)

```powershell
powershell -ExecutionPolicy Bypass -File .\02-configurar-iis.ps1
```

El script:

1. Instala los roles de IIS: WebSockets, Autenticación de Windows y Autorización URL.
2. Instala URL Rewrite y ARR, y habilita el proxy.
3. Crea el sitio y el grupo de aplicaciones `ValidadorCMDB` con enlaces en los puertos 80 y 443.
4. Genera el certificado autofirmado y lo enlaza al 443.
5. Activa la Autenticación de Windows y desactiva la anónima.
6. Autoriza solo los grupos de `AllowedGroups`.
7. Abre los puertos 80 y 443 en el firewall y bloquea el 8501.
8. Verifica el health check a través de IIS.

Si Windows pide reiniciar después de instalar los roles, reinicie y vuelva a ejecutar el script: es idempotente.

Después, complete la publicación según el documento 3: DNS, distribución del certificado, zona de intranet y SPN.

## 2.5 Paso 4: validar el estado

```powershell
powershell -ExecutionPolicy Bypass -File .\estado.ps1
```

Debe mostrar:

- `Servicio: Running`, inicio `Auto`, cuenta `NT AUTHORITY\LocalService`.
- `Health directo: OK` y `Health IIS: OK`.
- `Escucha: 127.0.0.1:8501`.
- `ESTADO: SANO`.

Luego ejecute el plan de pruebas (documento 8), empezando por el acceso desde **otro equipo** de la red.

## 2.6 Configuración de la base de datos

**No aplica.** La aplicación no usa base de datos: los archivos se procesan en memoria durante la sesión y los resultados se descargan desde el navegador. No hay scripts de inicialización ni de migración.

## 2.7 Comandos de referencia del servicio

| Acción | Comando |
|---|---|
| Iniciar | `.\iniciar.ps1` (o `Start-Service ValidadorCMDB`) |
| Detener | `.\detener.ps1` |
| Reiniciar | `.\reiniciar.ps1` |
| Estado | `.\estado.ps1` |
| Ver el tipo de inicio y la recuperación | `sc.exe qc ValidadorCMDB` y `sc.exe qfailure ValidadorCMDB` |

## 2.8 Recuperación ante fallos

| Falla | Qué pasa | Acción del administrador |
|---|---|---|
| El proceso de Python termina inesperadamente | WinSW y el Administrador de servicios lo reinician a los 10, 30 y 60 s | Revisar `logs\app.log` y `logs\servicio\*.err.log` |
| Reinicio del servidor | El servicio arranca solo (inicio automático retrasado) y el grupo de aplicaciones de IIS arranca con `AlwaysRunning` | Verificar con `estado.ps1` |
| Una actualización no responde | `actualizar.ps1` vuelve solo a la versión anterior | Ver el documento 9 |
| IIS caído | Los usuarios no tienen acceso; la aplicación sigue sana en 127.0.0.1 | `iisreset`, y luego `estado.ps1` |

## 2.9 Anexo: ejecución manual para diagnóstico

Sirve para ver los errores de arranque en la consola. Primero detenga el servicio:

```powershell
.\detener.ps1
```

```powershell
$env:CMDB_ENV_FILE = 'C:\Apps\ValidadorCMDB\config\.env'; cd C:\Apps\ValidadorCMDB\current; .\.venv\Scripts\python.exe run_server.py
```

Para terminar, pulse `Ctrl+C` y vuelva a iniciar el servicio con `.\iniciar.ps1`. No use `streamlit run app.py` en producción: `run_server.py` es el que aplica la configuración segura (sin modo de desarrollo, sin recarga automática, sin telemetría y escuchando solo en local).

## 2.10 Generar el paquete (equipo de desarrollo)

El ZIP se genera siempre con el script, nunca a mano. El script copia solo los archivos permitidos, comprueba que estén los imprescindibles, ejecuta las pruebas sobre la copia y escribe el SHA-256:

```powershell
powershell -ExecutionPolicy Bypass -File .\deploy\windows\empaquetar.ps1
```

Resultado: `dist\ValidadorCMDB-<VERSION>.zip` y `dist\ValidadorCMDB-<VERSION>.zip.sha256`. Para una versión nueva, primero se sube el número en `VERSION`; el script se niega a sobrescribir un ZIP existente salvo que se use `-Force`. En el servidor, antes de descomprimir:

```powershell
(Get-FileHash C:\Instaladores\ValidadorCMDB-1.0.1.zip -Algorithm SHA256).Hash
```

El valor debe coincidir con el del archivo `.sha256`.

## 2.11 Anexo: Docker (opcional, hosts Linux)

No aplica a la POC en Windows Server 2019 y **no se probó**: Docker no está disponible en el equipo de desarrollo. En un host Linux con Docker:

```bash
cp .env.example .env    # ajustar APP_ENV, AUTH_MODE, LOG_DIR=/app/logs
docker compose up -d --build
```

El contenedor publica el puerto solo en `127.0.0.1:8501` del host. Debe ponerse detrás de un proxy inverso con autenticación corporativa que envíe `X-CMDB-User`, por ejemplo Nginx con un módulo de SSO.
