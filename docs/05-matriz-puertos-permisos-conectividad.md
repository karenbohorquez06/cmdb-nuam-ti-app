# 5. Matriz de puertos, permisos y conectividad

## 5.1 Puertos

| Puerto | Protocolo | Escucha en | Origen permitido | Destino | Uso | Estado en firewall |
|---|---|---|---|---|---|---|
| 443 | TCP/HTTPS (+WSS) | IIS, todas las interfaces | Redes de usuarios (POC: `LocalSubnet`) | Servidor | Acceso a la aplicación | **Abierto** (regla "Validador CMDB - HTTP/HTTPS") |
| 80 | TCP/HTTP | IIS, todas las interfaces | Redes de usuarios | Servidor | Solo redirección 301 a HTTPS | **Abierto** (misma regla) |
| 8501 | TCP/HTTP+WS | **127.0.0.1** (Streamlit) | Solo el propio servidor (IIS) | Servidor | Aplicación interna | **Bloqueado** (regla "bloquear puerto interno 8501") |
| 88 | TCP/UDP Kerberos | — | Servidor y clientes | Controladores de dominio | Autenticación | Saliente (ya existe por estar en el dominio) |
| 389 / 636 | LDAP / LDAPS | — | Servidor (IIS/Windows) | Controladores de dominio | Resolución de grupos (la hace Windows) | Saliente (ya existe) |
| 445, 135, 49152-65535 | SMB / RPC | — | Servidor | Controladores de dominio | Funciones del dominio (Netlogon) | Saliente (ya existe) |
| 53 | DNS | — | Clientes y servidor | Servidores DNS | Resolución de `validadorcmdb.<dominio>` | Saliente |
| 443 | HTTPS saliente | — | Servidor | `pypi.org`, `files.pythonhosted.org`, `github.com`, `download.microsoft.com` | **Solo durante la instalación o actualización.** No hace falta con el paquete offline. | Saliente (temporal) |

## 5.2 Permisos de archivos (los aplica `Set-Permisos` en `release.ps1`)

Se corta la herencia en `C:\Apps\ValidadorCMDB`; el grupo Usuarios del servidor no tiene acceso.

| Ruta | Administradores | SYSTEM | Cuenta del servicio (LocalService) | IIS_IUSRS (grupo de aplicaciones) | Usuarios |
|---|---|---|---|---|---|
| `C:\Apps\ValidadorCMDB\` (raíz, `releases\`, `current\`, `service\`, `tools\`) | Control total | Control total | Lectura y ejecución | — | — |
| `config\` (`.env`, certificado público) | Control total | Control total | Lectura | — | — |
| `logs\` | Control total | Control total | **Modificar** | — | — |
| `iis\` (`web.config`) | Control total | Control total | Lectura | Lectura y ejecución | — |
| `backups\` | Control total | Control total | **Sin acceso** | — | — |
| `C:\Program Files\Python313\` | (instalador) | — | Lectura (herencia estándar) | — | Lectura |

## 5.3 Identidades y privilegios

| Identidad | Tipo | Privilegios | Justificación |
|---|---|---|---|
| `NT AUTHORITY\LocalService` | Cuenta integrada sin privilegios y sin credenciales de red | Ejecuta el servicio; solo escribe en `logs\` | La aplicación no necesita acceder a la red ni a recursos de dominio. |
| `IIS AppPool\ValidadorCMDB` | Identidad virtual del grupo de aplicaciones | Lee `iis\web.config` | IIS solo actúa como proxy. |
| Cuenta del equipo (`NOMBRE_SERVIDOR$`) | Dominio | Titular de los SPN `HOST/` y `HTTP/validadorcmdb...` | Kerberos en modo kernel. |
| Administrador de la instalación | Usuario administrador local | Ejecuta los scripts | Solo durante la instalación y la operación. |
| Usuarios finales | Usuarios del dominio en `AllowedGroups` | Usar la aplicación | Autorización en IIS. |

## 5.4 Conectividad que hay que validar (resultado esperado)

| Desde | Hacia | Comando | Esperado |
|---|---|---|---|
| Equipo cliente | `192.168.192.134:443` | `Test-NetConnection 192.168.192.134 -Port 443` | `True` |
| Equipo cliente | `192.168.192.134:80` | `Test-NetConnection 192.168.192.134 -Port 80` | `True` (y redirige a HTTPS) |
| Equipo cliente | `192.168.192.134:8501` | `Test-NetConnection 192.168.192.134 -Port 8501` | **`False`** |
| Equipo cliente | `validadorcmdb.<dominio>` | `Resolve-DnsName validadorcmdb.<dominio>` | `192.168.192.134` |
| Servidor | `127.0.0.1:8501` | `Invoke-WebRequest http://127.0.0.1:8501/_stcore/health -UseBasicParsing` | `ok` |
| Servidor | Controlador de dominio | `nltest /sc_verify:<dominio>` | `Success` |
| Servidor (instalación) | PyPI | `Invoke-WebRequest https://pypi.org/simple/pip/ -Method Head -UseBasicParsing` | `200` (o usar el paquete offline) |
