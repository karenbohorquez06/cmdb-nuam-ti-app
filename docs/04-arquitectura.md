# 4. Diagrama de arquitectura de la solución

## 4.1 Vista de despliegue

```mermaid
flowchart LR
    subgraph RED["Red corporativa"]
        U["Equipo del usuario<br/>Edge / Chrome<br/>(sesión de dominio)"]
        DNS["DNS interno<br/>validadorcmdb.&lt;dominio&gt; → 192.168.192.134"]
        DC["Controladores de dominio<br/>Active Directory (Kerberos / NTLM)"]
    end

    subgraph SRV["Windows Server 2019 · 192.168.192.134"]
        FW{{"Firewall de Windows<br/>80/443 permitidos (LocalSubnet)<br/>8501 bloqueado"}}
        subgraph IIS["IIS 10 · sitio ValidadorCMDB"]
            AUTH["Autenticación de Windows<br/>+ Autorización por grupo AD"]
            TLS["TLS 443 (certificado)<br/>80 → 301 HTTPS"]
            RW["URL Rewrite + ARR<br/>proxy HTTP/WebSocket<br/>agrega X-CMDB-User"]
        end
        subgraph SVC["Servicio Windows ValidadorCMDB (WinSW · LocalService)"]
            RS["run_server.py<br/>(config .env, logs)"]
            ST["Streamlit 1.67 · Uvicorn<br/>127.0.0.1:8501"]
            APP["app.py · validadores · reglas CMDB<br/>(procesamiento en memoria)"]
        end
        FS[("C:\Apps\ValidadorCMDB<br/>config\.env · logs\ · releases\ · backups\")]
    end

    U -- "1. resuelve nombre" --> DNS
    U -- "2. HTTPS 443 / WSS" --> FW --> TLS --> AUTH --> RW
    AUTH -. "valida credenciales y grupo" .-> DC
    RW -- "3. HTTP/WS 127.0.0.1:8501<br/>X-CMDB-User: DOMINIO\\usuario" --> ST
    RS --> ST --> APP
    APP -- "app.log · auditoria.log" --> FS
    RS -- "lee config\.env" --> FS
```

## 4.2 Vista ASCII (para entornos sin visor Mermaid)

```
                 Red corporativa                                     Windows Server 2019 (192.168.192.134)
 ┌──────────────────────────────┐            ┌────────────────────────────────────────────────────────────────────────┐
 │ Navegador (usuario dominio)  │  HTTPS 443 │  Firewall: 80/443 permitidos · 8501 bloqueado                          │
 │  https://validadorcmdb.<dom> ├───────────►│  ┌──────────────── IIS 10 (sitio ValidadorCMDB) ───────────────────┐   │
 │  https://NOMBRE_SERVIDOR     │  HTTP 80   │  │ TLS (cert) · 80→301 HTTPS                                       │   │
 │  https://192.168.192.134     ├───────────►│  │ Windows Auth (Kerberos/NTLM) ◄──► Controladores de dominio (AD) │   │
 └──────────────────────────────┘            │  │ Autorización: solo grupos AllowedGroups                         │   │
                                             │  │ URL Rewrite + ARR: proxy HTTP + WebSocket, X-CMDB-User          │   │
                                             │  └──────────────────────────────┬──────────────────────────────────┘   │
                                             │                                 │ http://127.0.0.1:8501 (solo local)   │
                                             │  ┌──────────────────────────────▼──────────────────────────────────┐   │
                                             │  │ Servicio "ValidadorCMDB" (WinSW, NT AUTHORITY\LocalService)     │   │
                                             │  │  run_server.py → Streamlit 1.67 (Uvicorn/Starlette)             │   │
                                             │  │  app.py: carga · limpieza · comparación · validación por esquema│   │
                                             │  │  Datos de usuario: solo en memoria de la sesión (sin BD)        │   │
                                             │  └──────────────────────────────┬──────────────────────────────────┘   │
                                             │  C:\Apps\ValidadorCMDB: config\.env · logs\ (app, auditoría,       │   │
                                             │     servicio) · releases\<versión>\.venv · current → versión activa    │
                                             └────────────────────────────────────────────────────────────────────────┘
```

## 4.3 Componentes

| Capa | Componente | Responsabilidad |
|---|---|---|
| Presentación (frontend) | Interfaz de Streamlit (React, servida por Streamlit) | Asistente de carga, comparación, validación y descargas. Se comunica por WebSocket (`/_stcore/stream`). |
| Proxy inverso | IIS 10 + URL Rewrite 2.1 + ARR 3.0 | TLS, redirección HTTPS, autenticación y autorización con AD, cabeceras de seguridad, límite de carga y proxy HTTP/WS. |
| Servidor de aplicaciones | Streamlit 1.67 (Uvicorn/Starlette ASGI) lanzado por `run_server.py` | Servidor de producción de Streamlit, sin recarga automática ni modo de desarrollador. |
| Backend / lógica | `app.py`, `data_loader`, `comparator`, `diffing`, `validators`, `reglas_cmdb`, `validacion_base`, `catalogos` | Reglas de negocio y de calidad de datos. |
| Transversal | `configuracion.py` y `seguridad.py` | Configuración por entorno, logs rotativos, control de acceso y auditoría. |
| Proceso | WinSW 2.12 (servicio de Windows) | Inicio automático, reinicio ante fallos y log de salida estándar con rotación. |
| Persistencia | Archivos en `C:\Apps\ValidadorCMDB` | Solo configuración, logs, versiones y respaldos. **No hay base de datos.** |
| Integraciones externas | Active Directory, vía IIS | La aplicación no llama a APIs externas ni a LDAP. |

## 4.4 Flujo de una petición

1. El usuario abre `https://validadorcmdb.<dominio>`. El DNS interno devuelve 192.168.192.134.
2. IIS negocia TLS. Con la Autenticación de Windows obtiene la identidad del usuario por Kerberos, o NTLM como alternativa, y comprueba que pertenece a `AllowedGroups`. Si no pertenece, responde 401.
3. URL Rewrite reenvía la petición a `http://127.0.0.1:8501`, incluida la conexión WebSocket, con la cabecera `X-CMDB-User`.
4. La aplicación lee la cabecera. Si falta, bloquea la página. Si llega, registra `inicio_sesion` en `auditoria.log` y atiende al usuario.
5. Los archivos cargados viven en la memoria de la sesión y se descartan al cerrarla. Los reportes se generan en memoria y se descargan desde el navegador.

## 4.5 Ciclo de versiones

```
releases\1.0.0  ◄── current (junction)        actualizar.ps1:  respaldo → releases\1.1.0 (+.venv, pruebas)
releases\1.1.0                                                 → detener → current=1.1.0 → iniciar → health
                                                               → si falla: current=1.0.0 (rollback automático)
```
