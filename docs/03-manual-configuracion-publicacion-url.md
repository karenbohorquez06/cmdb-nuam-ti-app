# 3. Manual de configuración y publicación mediante URL

## 3.1 Configuración de la aplicación (`C:\Apps\ValidadorCMDB\config\.env`)

Para aplicar cualquier cambio, guarde el archivo y ejecute `.\reiniciar.ps1`. Si un valor no es válido, el servicio no arranca y `logs\servicio\*.err.log` dice cuál es (por ejemplo, `Configuración inválida: APP_PORT=80 debe estar entre 1024 y 65535`). Puede validar el archivo antes de reiniciar:

```powershell
$env:CMDB_ENV_FILE='C:\Apps\ValidadorCMDB\config\.env'; & C:\Apps\ValidadorCMDB\current\.venv\Scripts\python.exe C:\Apps\ValidadorCMDB\current\run_server.py --check
```

| Variable | Valor POC | Descripción |
|---|---|---|
| `APP_ENV` | `testing` | Perfil del entorno: `development`, `testing` o `production`. Define los valores por defecto de las variables marcadas con *. |
| `APP_HOST` | `127.0.0.1` | Dirección de escucha. **No cambiar**: la red accede por IIS. |
| `APP_PORT` | `8501` | Puerto interno. Si se cambia, hay que volver a ejecutar `02-configurar-iis.ps1` con el mismo `AppPort`. |
| `MAX_UPLOAD_MB` | `200` | Tamaño máximo de archivo. IIS se configura con este valor más 10 MB. |
| `LOG_DIR` | `C:\Apps\ValidadorCMDB\logs` | Carpeta de `app.log` y `auditoria.log`. |
| `LOG_LEVEL`* | `INFO` | `DEBUG`, `INFO`, `WARNING` o `ERROR`. |
| `LOG_MAX_MB` / `LOG_BACKUP_COUNT` | `10` / `10` | Rotación por tamaño: hasta 10 archivos de 10 MB por log. |
| `AUTH_MODE`* | `iis` | `iis` (Active Directory vía IIS) o `none` (solo desarrollo; prohibido en `production`). |
| `AUTH_HEADER` | `X-CMDB-User` | Cabecera con el usuario que envía IIS. |
| `AUTH_HEADER_REQUIRED` | `true` | Sin la cabecera, el acceso se bloquea. `false` es una contingencia (ver 3.8). |
| `CORS_ALLOWED_ORIGINS` | `https://<PublicHostName>,https://<ServerShortName>,https://<ServerIP>` | Orígenes desde los que se abre la aplicación. Agregue aquí cualquier URL nueva. |
| `SHOW_TECHNICAL_DETAILS`* | `true` (testing) / `false` (production) | Muestra u oculta al usuario el detalle técnico de los errores. |
| `STREAMLIT_ERROR_DETAILS`* | `type` / `none` | Nivel de detalle de las excepciones no controladas. |
| `STREAMLIT_TOOLBAR_MODE`* | `viewer` | Oculta las opciones de desarrollador. |
| `FILE_WATCHER`* | `none` | Sin recarga automática del código. |

El **modo debug queda deshabilitado** fuera de `development`: sin recarga automática, sin herramientas de desarrollador, sin telemetría y sin trazas para el usuario en `production`.

### Valores de los catálogos de reglas

Las listas de valores permitidos (países, estados, maestros de proveedores, etc.) se editan en `catalogos.py` de la versión. Ese cambio funcional se publica como una versión nueva (documento 10, "Actualización").

## 3.2 Arquitectura de publicación

```
Equipo del usuario ──HTTPS 443──► IIS (Windows Auth + grupo AD + TLS) ──HTTP/WS 127.0.0.1:8501──► Servicio ValidadorCMDB
                    ──HTTP 80───► IIS: redirección 301 a HTTPS
                    ──TCP 8501──► BLOQUEADO (firewall y escucha solo local)
```

## 3.3 Escenarios de acceso

| Escenario | URL | Requisitos | Inicio de sesión |
|---|---|---|---|
| IP | `https://192.168.192.134` (y `http://192.168.192.134`, que redirige) | Ninguno adicional. La IP está en el SAN del certificado. | NTLM. El navegador puede pedir usuario y contraseña porque la IP no se considera intranet; ver 3.6. |
| Nombre del servidor | `https://NOMBRE_SERVIDOR` (y `http://`, que redirige) | El nombre corto resuelve por DNS o sufijo del dominio | SSO automático (zona de intranet). Kerberos con el SPN `HOST/` del equipo. |
| Dominio corporativo | `https://validadorcmdb.<dominio-AD>` | Registro DNS A (3.4), y SPN (3.7) para Kerberos | SSO automático si la URL está en la zona de intranet (3.6). |
| IP y puerto `http://IP:8501` | **No disponible, por diseño.** | — | Ese acceso se saltaría la autenticación. Por decisión de la POC queda bloqueado. |

La aplicación no depende de `localhost` para los usuarios: IIS escucha en todas las interfaces (`*:80` y `*:443`), sin filtro de nombre de host, así que responde a los tres nombres. Solo la conexión interna entre IIS y Streamlit usa 127.0.0.1.

## 3.4 DNS interno

En el servidor DNS de AD (o pídalo al área de DNS):

```powershell
Add-DnsServerResourceRecordA -ZoneName "midominio.local" -Name "validadorcmdb" -IPv4Address "192.168.192.134"
```

Para comprobarlo desde un equipo cliente:

```powershell
Resolve-DnsName validadorcmdb.midominio.local
```

## 3.5 Certificado TLS

**POC (autofirmado).**

- `02-configurar-iis.ps1` lo genera con SAN `DNS=<PublicHostName>`, `DNS=<ServerShortName>` e `IP=192.168.192.134`.
- Exporta el certificado público a `C:\Apps\ValidadorCMDB\config\ValidadorCMDB-certificado.cer`.
- Para que los navegadores no muestren la advertencia, distribuya ese `.cer`, que **no contiene la clave privada**:
  - **Por GPO:** *Configuración del equipo → Directivas → Configuración de Windows → Configuración de seguridad → Directivas de clave pública → Entidades de certificación raíz de confianza → Importar*.
  - **A mano, en un equipo de prueba:**

    ```powershell
    Import-Certificate -FilePath .\ValidadorCMDB-certificado.cer -CertStoreLocation Cert:\LocalMachine\Root
    ```

**Producción (CA corporativa).**

1. Solicite un certificado de servidor web con el mismo SAN.
2. Impórtelo con su clave privada:

   ```powershell
   Import-PfxCertificate -FilePath .\validadorcmdb.pfx -CertStoreLocation Cert:\LocalMachine\My -Password (Read-Host -AsSecureString)
   ```

3. En `parametros.psd1`, ponga `CertificateMode='Thumbprint'` y `CertificateThumbprint='<huella>'`.
4. Vuelva a ejecutar `02-configurar-iis.ps1`.

**Redirección HTTP → HTTPS:** ya está activa (regla "HTTP a HTTPS" del `web.config`, 301). **HSTS** no se activa en la POC porque el certificado es autofirmado; para producción, ver el checklist de seguridad.

## 3.6 Inicio de sesión automático (SSO) en los navegadores

Edge y Chrome solo envían las credenciales de Windows automáticamente a los sitios de la **zona de intranet local**. Agregue las URLs por GPO en *Configuración del usuario → Plantillas administrativas → Componentes de Windows → Internet Explorer → Panel de control de Internet → Página de seguridad → Lista de asignación de sitios a zonas*, con zona **1 (Intranet)**:

- `https://validadorcmdb.<dominio-AD>`
- `https://NOMBRE_SERVIDOR`
- `https://192.168.192.134`, solo si se usará el acceso por IP

Firefox requiere además la directiva `network.negotiate-auth.trusted-uris`.

## 3.7 Kerberos para el nombre DNS personalizado (recomendado)

Sin SPN, el acceso por `validadorcmdb.<dominio>` funciona con NTLM. Para usar Kerberos, registre el SPN en la cuenta del equipo, porque el grupo de aplicaciones usa `ApplicationPoolIdentity` y modo kernel. Se necesita un administrador de dominio:

```powershell
setspn -S HTTP/validadorcmdb.midominio.local MIDOMINIO\NOMBRE_SERVIDOR$
```

Para comprobarlo:

```powershell
setspn -L MIDOMINIO\NOMBRE_SERVIDOR$
```

Para ver qué protocolo se usó, abra `klist` en el equipo cliente: debe aparecer un ticket `HTTP/validadorcmdb...`.

## 3.8 Identidad del usuario dentro de la aplicación

- IIS autentica, autoriza por grupo y envía `X-CMDB-User: DOMINIO\usuario`. La regla de reescritura sobrescribe cualquier valor que envíe el cliente.
- La aplicación muestra el usuario en el menú lateral y lo registra en `logs\auditoria.log`.
- Si la cabecera no llega, la aplicación muestra **"Acceso no autorizado"**. Revise que la variable de servidor `HTTP_X_CMDB_USER` esté en *URL Rewrite → Ver variables de servidor* del sitio, y que la autenticación anónima esté desactivada.
- **Contingencia:** `AUTH_HEADER_REQUIRED=false`. IIS sigue exigiendo AD y el grupo, pero la auditoría registra `desconocido`.

## 3.9 Firewall

`02-configurar-iis.ps1` crea estas reglas:

| Regla | Dirección | Puerto | Origen | Acción |
|---|---|---|---|---|
| Validador CMDB - HTTP/HTTPS | Entrada | TCP 80, 443 | `FirewallRemoteAddress` (POC: `LocalSubnet`) | Permitir (perfiles de dominio y privado) |
| Validador CMDB - bloquear puerto interno 8501 | Entrada | TCP 8501 | Cualquiera | Bloquear |

Si hay un firewall perimetral entre los usuarios y el servidor, pida abrir **TCP 443 y 80 hacia 192.168.192.134** solo desde las redes de usuarios. **No publique la aplicación a Internet.**

## 3.10 Rutas y recursos estáticos

Streamlit sirve sus propios recursos (JS, CSS, fuentes) desde el mismo servidor, y todo pasa por el proxy de IIS. Rutas relevantes:

| Ruta | Uso | Autenticación |
|---|---|---|
| `/` | Aplicación | AD + grupo |
| `/_stcore/stream` | WebSocket de la sesión (requiere la característica WebSocket de IIS) | AD + grupo |
| `/_stcore/upload_file/...` | Carga de archivos (límite `maxAllowedContentLength`) | AD + grupo |
| `/_stcore/health` | Health check (`ok`) | Anónima, solo esta ruta |
| `/static/...` | Recursos de la interfaz | AD + grupo |

La aplicación se publica en la raíz del sitio. Para usar un subdirectorio (`/validador`) habría que configurar `server.baseUrlPath` en Streamlit; no está contemplado en esta versión.

## 3.11 Validación desde otros equipos

Hágala desde un equipo del dominio que **no** sea el servidor, con un usuario del grupo autorizado:

```powershell
Test-NetConnection 192.168.192.134 -Port 443
```

```powershell
Test-NetConnection 192.168.192.134 -Port 8501
```

```powershell
Invoke-WebRequest https://validadorcmdb.midominio.local/_stcore/health -UseBasicParsing
```

```powershell
Invoke-WebRequest https://validadorcmdb.midominio.local/ -UseDefaultCredentials -UseBasicParsing | Select-Object StatusCode
```

Resultados esperados:

| Prueba | Resultado esperado |
|---|---|
| Puerto 443 | `TcpTestSucceeded : True` |
| Puerto 8501 | `TcpTestSucceeded : False` |
| Health check | `ok` |
| Página principal con credenciales | `200` |

Luego abra la URL en Edge: debe entrar sin pedir contraseña y mostrar el usuario en el menú lateral. Con un usuario **fuera** del grupo, IIS debe responder **401** (acceso denegado).
