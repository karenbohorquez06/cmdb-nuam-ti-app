# 10. Manual de operación, soporte y mantenimiento

Los scripts están en `deploy\windows` del paquete instalado (o del paquete nuevo, en las actualizaciones). Ejecútelos en PowerShell como Administrador con:

```powershell
powershell -ExecutionPolicy Bypass -File .\<script>.ps1
```

## 10.1 Operación diaria

| Tarea | Comando | Notas |
|---|---|---|
| Ver el estado | `.\estado.ps1` | Código de salida 0 = sano, 1 = con problemas. Sirve para el monitoreo. |
| Iniciar | `.\iniciar.ps1` | |
| Detener | `.\detener.ps1` | Las sesiones abiertas se pierden; avise a los usuarios. |
| Reiniciar | `.\reiniciar.ps1` | Necesario después de editar `config\.env`. |
| Reiniciar IIS | `iisreset` | Solo si falla el proxy. |

## 10.2 Logs

| Log | Ubicación | Contenido | Rotación |
|---|---|---|---|
| Aplicación | `C:\Apps\ValidadorCMDB\logs\app.log` | Arranque, errores con traza (los errores al cargar archivos se registran siempre) | 10 MB × 10 (`LOG_MAX_MB`, `LOG_BACKUP_COUNT`) |
| Auditoría | `logs\auditoria.log` | `inicio_sesion`, `acceso_denegado`, `archivo_cargado` (nombre y tamaño) y `validacion` (esquema y conteos), con el usuario de AD | 10 MB × 10 |
| Servicio (stdout/stderr) | `logs\servicio\ValidadorCMDB.out.log` / `.err.log` | Salida de Streamlit y errores de arranque (p. ej. configuración inválida) | 10 MB × 8 (WinSW) |
| Despliegue | `logs\despliegue.log` | Instalaciones, actualizaciones, rollbacks | Manual (crece poco) |
| IIS | `C:\inetpub\logs\LogFiles\W3SVC<id>\` | Accesos HTTP con el usuario autenticado (`cs-username`) | Diaria (configuración de IIS); depurar según la política |
| Eventos de Windows | Visor de eventos → Sistema (Service Control Manager) | Arranques, caídas y reinicios del servicio | Windows |

Consultas útiles:

- Seguir el log de la aplicación en vivo:

  ```powershell
  Get-Content C:\Apps\ValidadorCMDB\logs\app.log -Tail 50 -Wait
  ```

- Buscar los accesos de un usuario:

  ```powershell
  Select-String -Path C:\Apps\ValidadorCMDB\logs\auditoria.log* -Pattern 'usuario=DOMINIO\\jperez'
  ```

- Ver los errores de las últimas 24 h:

  ```powershell
  Select-String -Path C:\Apps\ValidadorCMDB\logs\app.log* -Pattern ' ERROR ' | Where-Object { $_.Line -ge (Get-Date).AddDays(-1).ToString('yyyy-MM-dd') }
  ```

- Ver los eventos del servicio:

  ```powershell
  Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='Service Control Manager'} -MaxEvents 50 | Where-Object Message -match 'Validador'
  ```

## 10.3 Monitoreo de disponibilidad

- **Desde la herramienta corporativa** (PRTG, Zabbix, SCOM…): sondeo HTTP a `https://validadorcmdb.<dominio>/_stcore/health`. Es anónimo, debe responder 200 con el texto `ok`, y conviene revisarlo cada 1 a 5 minutos.
- **Desde el propio servidor:** con una tarea programada que ejecute `estado.ps1` y alerte si el código de salida es 1. Para crearla:

  ```powershell
  $a = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument '-ExecutionPolicy Bypass -File C:\Instaladores\ValidadorCMDB-1.0.1\deploy\windows\estado.ps1'
  $t = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5)
  Register-ScheduledTask -TaskName 'ValidadorCMDB-Estado' -Action $a -Trigger $t -User 'SYSTEM' -RunLevel Highest
  ```

- **Recursos:** `estado.ps1` muestra la memoria del proceso y el disco libre. Umbrales sugeridos: RAM del servidor > 80 % o disco < 5 GB.

## 10.4 Actualización de versiones

1. Reciba el ZIP de la versión nueva. El archivo `VERSION` debe ser distinto, por ejemplo `1.0.1`.
2. Descomprímalo en `C:\Instaladores\ValidadorCMDB-<versión>\`, ejecute `Unblock-File` sobre el contenido y **copie el `parametros.psd1` de la instalación actual**.
3. Ejecute:

   ```powershell
   .\actualizar.ps1
   ```

   El script respalda, prepara la versión nueva con su venv y sus pruebas, la activa y verifica la salud; si falla, hace rollback automático.
4. Valide con `estado.ps1` y con las pruebas P-12 y P-16.
5. Las versiones antiguas se depuran solas: se conservan 3.

La ventana de servicio es de unos 10 s, lo que tarda el reinicio del servicio. La preparación (venv y pruebas) se hace antes, con la versión actual todavía en línea.

## 10.5 Nuevas dependencias

En el equipo de desarrollo:

1. Agregue la dependencia con su versión exacta en `requirements.txt`.
2. Regenere el lock en un entorno limpio:

   ```powershell
   python -m venv .venv-lock; .\.venv-lock\Scripts\python.exe -m pip install -r requirements.txt; .\.venv-lock\Scripts\python.exe -m pip freeze > requirements-lock.txt
   ```

   Después, deje el encabezado del lock solo en ASCII.
3. Revise las vulnerabilidades (10.6) y ejecute `python -m tests.run_all`.
4. Suba `VERSION` y genere un paquete nuevo. En el servidor, la dependencia se instala con `actualizar.ps1`; nunca con `pip install` directo sobre la versión activa.

## 10.6 Revisión de vulnerabilidades

En un equipo con Internet, en la carpeta del paquete. Recomendado al menos una vez al mes y en cada actualización:

```powershell
python -m venv $env:TEMP\audit; & $env:TEMP\audit\Scripts\python.exe -m pip install pip-audit; & $env:TEMP\audit\Scripts\python.exe -m pip_audit -r requirements-lock.txt
```

Si hay hallazgos, actualice la versión afectada en `requirements.txt`, regenere el lock, ejecute las pruebas y publique una versión nueva.

## 10.7 Copias de seguridad

| Qué | Cuándo | Cómo |
|---|---|---|
| Configuración + código activo + historial | Automático antes de cada actualización y desinstalación | `actualizar.ps1` / `desinstalar.ps1` |
| Ídem, programado | Diario (producción) | Tarea programada con `respaldar.ps1` |
| Con logs (auditoría) | Semanal o según la política de retención | `respaldar.ps1 -IncluirLogs` |

Los respaldos quedan en `C:\Apps\ValidadorCMDB\backups\respaldo-AAAAMMDD-HHMMSS.zip` y se conservan los 10 últimos. **Cópielos a un almacenamiento externo** según la política corporativa: un respaldo en el mismo disco no protege ante la pérdida del servidor.

No hay datos de negocio que respaldar: la aplicación no tiene base de datos ni guarda archivos de usuarios.

## 10.8 Restauración

| Caso | Procedimiento |
|---|---|
| Configuración dañada | `.\restaurar.ps1 -Respaldo C:\Apps\ValidadorCMDB\backups\respaldo-<fecha>.zip` |
| Versión defectuosa | `.\rollback.ps1` (documento 9) |
| Servidor perdido o reconstruido | 1) Instalar los prerrequisitos y ejecutar `01-instalar-aplicacion.ps1` con el paquete de la misma versión y el mismo `parametros.psd1`. 2) `.\restaurar.ps1 -Respaldo <zip>`. 3) `02-configurar-iis.ps1`. 4) Volver a distribuir el certificado si se regeneró. |

## 10.9 Reinicio de servicios

| Servicio | Comando | Impacto |
|---|---|---|
| Aplicación | `.\reiniciar.ps1` | Se cierran las sesiones activas; unos 10 s sin servicio |
| IIS completo | `iisreset` | Afecta a todos los sitios de IIS del servidor |
| Solo el sitio | `Stop-Website ValidadorCMDB; Start-Website ValidadorCMDB` | Solo este sitio |

## 10.10 Renovación del certificado

- **Autofirmado:** vence a los 2 años. En los últimos 30 días de vigencia, vuelva a ejecutar `02-configurar-iis.ps1`: el script detecta que está por vencer, genera uno nuevo y lo enlaza. Después, vuelva a distribuir el `.cer`.
- **De la CA:** importe el certificado nuevo, actualice `CertificateThumbprint` y vuelva a ejecutar `02-configurar-iis.ps1`.

## 10.11 Desinstalación

| Alcance | Comando |
|---|---|
| Quitar el servicio, el sitio IIS y el firewall, conservando los archivos | `.\desinstalar.ps1` |
| Además, borrar `C:\Apps\ValidadorCMDB` (el último respaldo se copia en `C:\Users\Public`) | `.\desinstalar.ps1 -EliminarArchivos` |
| Además, quitar el certificado autofirmado | `.\desinstalar.ps1 -EliminarArchivos -EliminarCertificado` |

IIS, URL Rewrite, ARR y Python no se desinstalan porque pueden usarlos otras aplicaciones; quítelos desde *Programas y características* si corresponde. Pida también al área de DNS que elimine el registro A y, si se creó, el SPN:

```powershell
setspn -D HTTP/validadorcmdb.midominio.local MIDOMINIO\NOMBRE_SERVIDOR$
```

## 10.12 Diagnóstico de problemas frecuentes

| Síntoma | Causa probable | Solución |
|---|---|---|
| El servicio no arranca | `.env` inválido | Ver `logs\servicio\*.err.log` y validar con `run_server.py --check` (doc. 3.1) |
| "Acceso no autorizado" para todos | IIS no envía `X-CMDB-User` | Revisar las variables de servidor permitidas y que la autenticación anónima esté desactivada (doc. 3.8) |
| El navegador pide la contraseña | La URL no está en la zona de intranet | GPO de zona de intranet (doc. 3.6) |
| 401 a un usuario legítimo | El usuario no está en `AllowedGroups`, o su ticket es anterior al alta en el grupo | Agregarlo al grupo y que cierre e inicie sesión (o `klist purge`) |
| "Connection error" en la aplicación | WebSocket bloqueado | Verificar que el rol `Web-WebSockets` esté instalado y que `CORS_ALLOWED_ORIGINS` contenga la URL usada |
| HTTP 413 o la carga se corta | Archivo mayor que el límite | Subir `MAX_UPLOAD_MB` y volver a ejecutar `02-configurar-iis.ps1` |
| Advertencia de certificado | `.cer` no distribuido, o la URL no está en el SAN | Distribuir el `.cer` y acceder con una URL incluida en el SAN |
| 502.3 de IIS | La aplicación está caída | `estado.ps1`, luego `iniciar.ps1`, y revisar `app.log` |
