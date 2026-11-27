# Validador CMDB: paquete de despliegue On-Premise

Versión 1.0.1 · Windows Server 2019 · Streamlit 1.67 / Python 3.13 · IIS + Active Directory

## Instalación rápida (para el administrador)

1. Instale Python 3.13 x64 "para todos los usuarios" en `C:\Program Files\Python313`.
2. Descomprima el ZIP, abra PowerShell como Administrador y entre a la carpeta de scripts:

   ```powershell
   cd <paquete>\deploy\windows
   ```

3. Edite `parametros.psd1` y complete todos los valores que dicen `CAMBIAR`.
4. Ejecute los scripts en este orden:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\00-verificar-requisitos.ps1
   ```

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\01-instalar-aplicacion.ps1
   ```

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\02-configurar-iis.ps1
   ```

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\estado.ps1
   ```

5. Configure el DNS, distribuya el certificado y defina la zona de intranet (documento 3). Luego ejecute el plan de pruebas (documento 8).

## Entregables

| # | Entregable | Ubicación |
|---|---|---|
| 1 | Paquete ZIP de la aplicación | `ValidadorCMDB-1.0.1.zip` (este contenido) |
| 2 | Requisitos técnicos de infraestructura | [01-requisitos-infraestructura.md](01-requisitos-infraestructura.md) |
| 3 | Manual de instalación y despliegue | [02-manual-instalacion-despliegue.md](02-manual-instalacion-despliegue.md) |
| 4 | Manual de configuración y publicación por URL | [03-manual-configuracion-publicacion-url.md](03-manual-configuracion-publicacion-url.md) |
| 5 | Diagrama de arquitectura | [04-arquitectura.md](04-arquitectura.md) |
| 6 | Scripts de automatización | [`deploy/windows/`](../deploy/windows), [`deploy/iis/`](../deploy/iis) |
| 7 | Matriz de puertos, permisos y conectividad | [05-matriz-puertos-permisos-conectividad.md](05-matriz-puertos-permisos-conectividad.md) |
| 8 | Inventario de dependencias y versiones | [06-inventario-dependencias.md](06-inventario-dependencias.md), `requirements.txt`, `requirements-lock.txt` |
| 9 | Checklist de seguridad | [07-checklist-seguridad.md](07-checklist-seguridad.md) |
| 10 | Plan de pruebas y criterios de aceptación | [08-plan-pruebas.md](08-plan-pruebas.md) |
| 11 | Procedimiento de rollback | [09-procedimiento-rollback.md](09-procedimiento-rollback.md) |
| 12 | Manual de operación y mantenimiento | [10-manual-operacion-mantenimiento.md](10-manual-operacion-mantenimiento.md) |
| 13 | Informe de hallazgos, riesgos y modificaciones | [11-informe-hallazgos.md](11-informe-hallazgos.md) |

## Scripts

| Script | Uso |
|---|---|
| `empaquetar.ps1` | **Equipo de desarrollo.** Genera `dist\ValidadorCMDB-<VERSION>.zip` y su `.sha256` tras ejecutar las pruebas sobre la copia. |
| `parametros.psd1` | **Único archivo que se edita.** Rutas, nombres, grupos de AD, certificado, firewall y hashes de componentes. |
| `00-verificar-requisitos.ps1` | Verificación previa; no modifica nada. |
| `01-instalar-aplicacion.ps1` | Directorios, venv, dependencias, pruebas, `.env`, servicio, permisos y arranque. |
| `02-configurar-iis.ps1` | IIS, ARR, URL Rewrite, sitio, TLS, AD, autorización y firewall. |
| `iniciar.ps1` / `detener.ps1` / `reiniciar.ps1` | Control del servicio. |
| `estado.ps1` | Estado, health check, recursos y logs (código 0/1 para el monitoreo). |
| `actualizar.ps1` | Nueva versión con respaldo y rollback automático. |
| `rollback.ps1` | Volver a una versión anterior (`-Listar`, `-Version`). |
| `respaldar.ps1` / `restaurar.ps1` | Copias de seguridad de la configuración y del código activo. |
| `desinstalar.ps1` | Baja del servicio, el sitio y el firewall (con respaldo previo). |
| `preparar-instalacion-offline.ps1` | Prepara `wheels\` y `tools\` para servidores sin Internet. |
| `comun.ps1`, `release.ps1` | Funciones compartidas (no se ejecutan solos). |
