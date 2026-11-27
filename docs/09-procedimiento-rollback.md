# 9. Procedimiento de rollback

## 9.1 Qué se puede revertir

| Elemento | Cómo se conserva | Cómo se revierte |
|---|---|---|
| Código y dependencias | Cada versión vive en `releases\<versión>\` con su propio `.venv`. Se conservan las 3 últimas (`ReleasesToKeep`). | `rollback.ps1`: la junction `current` vuelve a apuntar a la versión anterior. |
| Configuración (`config\.env`) | Se conserva entre versiones; `actualizar.ps1` la respalda antes de cada cambio. | `restaurar.ps1 -Respaldo <zip>` o `rollback.ps1 -RestaurarConfigDesde <zip>`. |
| Publicación IIS (`web.config`) | `02-configurar-iis.ps1` deja una copia `web.config.<fecha>.bak`, y también se guarda en los respaldos. | `restaurar.ps1`, o copiar el `.bak` sobre `web.config`. |
| Datos de negocio | **No aplica**: no hay base de datos. | — |

## 9.2 Rollback automático durante una actualización

`actualizar.ps1` activa la versión nueva y comprueba `/_stcore/health` durante un máximo de 80 s. Si no responde, vuelve sola a la versión anterior y termina con código 1. El detalle queda en `logs\despliegue.log`.

## 9.3 Rollback manual (los comandos que ejecuta el administrador)

Use PowerShell como Administrador y sitúese en la carpeta de scripts:

```powershell
cd C:\Instaladores\ValidadorCMDB-1.0.1\deploy\windows
```

1. Vea las versiones instaladas y el historial:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\rollback.ps1 -Listar
   ```

2. Vuelva a la versión anterior. El script detiene el servicio, cambia `current`, arranca y verifica la salud:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\rollback.ps1
   ```

   O, a una versión concreta:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\rollback.ps1 -Version 1.0.0
   ```

3. Si la actualización también cambió la configuración, restáurela en el mismo paso:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\rollback.ps1 -RestaurarConfigDesde C:\Apps\ValidadorCMDB\backups\respaldo-AAAAMMDD-HHMMSS.zip
   ```

4. Verifique el resultado:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\estado.ps1
   ```

   Luego ejecute las pruebas P-12 y P-16 del plan de pruebas.

Si la versión de destino tampoco responde, el script reactiva la versión desde la que se partió y termina con error.

## 9.4 Rollback sin scripts (contingencia)

```powershell
Stop-Service ValidadorCMDB -Force
```

```powershell
cmd /c rmdir C:\Apps\ValidadorCMDB\current
```

```powershell
New-Item -ItemType Junction -Path C:\Apps\ValidadorCMDB\current -Target C:\Apps\ValidadorCMDB\releases\1.0.0
```

```powershell
Start-Service ValidadorCMDB
```

```powershell
Invoke-WebRequest http://127.0.0.1:8501/_stcore/health -UseBasicParsing
```

`rmdir` sobre una junction elimina solo el enlace, no la versión a la que apunta.

## 9.5 Revertir la publicación en IIS

- Para dejar de publicar sin tocar la aplicación:

  ```powershell
  Stop-Website ValidadorCMDB
  ```

- Para volver a publicar:

  ```powershell
  Start-Website ValidadorCMDB
  ```

- Para volver al `web.config` anterior:

  ```powershell
  Copy-Item C:\Apps\ValidadorCMDB\iis\web.config.<fecha>.bak C:\Apps\ValidadorCMDB\iis\web.config -Force
  ```

- Para quitar todo (servicio, sitio y firewall) con un respaldo previo:

  ```powershell
  .\desinstalar.ps1
  ```

## 9.6 Criterio para decidir un rollback

Haga rollback si después de una actualización ocurre alguna de estas situaciones:

- `estado.ps1` no queda SANO en 5 minutos;
- los usuarios no pueden completar el asistente;
- aparecen errores nuevos en `app.log`;
- una regla de validación produce resultados incorrectos confirmados por el negocio.

Comunique el rollback y la versión activa resultante, que muestra `rollback.ps1 -Listar`.
