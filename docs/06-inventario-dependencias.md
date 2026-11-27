# 6. Inventario de dependencias y versiones

Validador CMDB 1.0.0. Inventario generado el 2026-11-26 a partir de un entorno virtual limpio creado con `requirements.txt` (Python 3.13.7, Windows 11 x64).

## Plataforma

| Componente | Versión | Origen | Observación |
|---|---|---|---|
| Windows Server | 2019 (build 17763) o superior | Infraestructura | Se valida con `00-verificar-requisitos.ps1`. |
| Python | 3.13.x, 64 bits | python.org | Instalar "para todos los usuarios" (`C:\Program Files\Python313`). |
| IIS | 10.0 (incluido en Windows Server 2019) | Rol de Windows | Roles necesarios: Web-Server, Web-WebSockets, Web-Windows-Auth, Web-Url-Auth y Web-Filtering. |
| IIS URL Rewrite | 2.1 | Microsoft | Lo instala `02-configurar-iis.ps1`. |
| IIS Application Request Routing (ARR) | 3.0 | Microsoft | Lo instala `02-configurar-iis.ps1`. |
| WinSW | 2.12.0 (x64) | github.com/winsw/winsw (licencia MIT) | Envoltorio que registra Python como servicio de Windows. |
| Base de datos | No aplica | — | La aplicación procesa los archivos en memoria y no persiste datos de negocio. |

## Paquetes de Python

- `requirements.txt` lista las 8 dependencias directas, con versión fijada.
- `requirements-lock.txt` contiene el árbol completo de 39 paquetes. Es el archivo con el que instalan los scripts.

| Paquete | Versión | Tipo | Licencia | Uso |
|---|---|---|---|---|
| altair | 6.3.0 | Transitiva | BSD |  |
| anyio | 4.16.0 | Transitiva | MIT |  |
| attrs | 26.1.0 | Transitiva | MIT |  |
| certifi | 2026.11.20 | Transitiva | MPL-2.0 | Certificados raíz para conexiones HTTPS salientes (no se usan en tiempo de ejecución). |
| charset-normalizer | 3.5.3 | Transitiva | MIT |  |
| click | 8.5.1 | Transitiva | BSD-3-Clause |  |
| et_xmlfile | 2.0.0 | Transitiva | MIT |  |
| h11 | 0.16.0 | Transitiva | MIT |  |
| idna | 3.20 | Transitiva | BSD-3-Clause |  |
| itsdangerous | 2.2.0 | Transitiva | BSD |  |
| Jinja2 | 3.1.6 | Transitiva | BSD |  |
| jsonschema | 4.26.0 | Transitiva | MIT |  |
| jsonschema-specifications | 2025.9.1 | Transitiva | MIT |  |
| MarkupSafe | 3.0.4 | Transitiva | BSD-3-Clause |  |
| narwhals | 2.29.0 | Transitiva | MIT |  |
| numpy | 2.5.0 | **Directa** | BSD-3-Clause y otras permisivas | Cálculo numérico (base de pandas). |
| openpyxl | 3.1.5 | **Directa** | MIT | Lectura y escritura de Excel .xlsx/.xlsm. |
| packaging | 26.4 | Transitiva | Apache-2.0 o BSD-2-Clause |  |
| pandas | 3.0.3 | **Directa** | BSD | Lectura y procesamiento de datos tabulares. |
| pillow | 13.0.0 | **Directa** (fijada) | MIT-CMU | La usa Streamlit. Se fija en 13.x porque la 12.x tiene CVE conocidos. |
| plotly | 6.8.0 | **Directa** | MIT | Gráficos interactivos. |
| protobuf | 7.36.2 | Transitiva | BSD-3-Clause | Protocolo entre el navegador y el servidor de Streamlit. |
| pyarrow | 26.0.1 | Transitiva | Apache-2.0 | Transferencia de tablas al navegador. |
| pydeck | 0.9.3 | Transitiva | Apache-2.0 |  |
| python-dateutil | 4.0.0 | Transitiva | BSD-3-Clause |  |
| python-dotenv | 1.2.2 | **Directa** | BSD-3-Clause | Carga la configuración desde `.env`. |
| python-multipart | 0.0.34 | Transitiva | Apache-2.0 | Carga de archivos. |
| referencing | 0.37.0 | Transitiva | MIT |  |
| requests | 2.34.2 | Transitiva | Apache-2.0 |  |
| rpds-py | 2026.9.1 | Transitiva | MIT |  |
| starlette | 1.10.0 | Transitiva | BSD-3-Clause | Framework ASGI del servidor de Streamlit. |
| streamlit | 1.67.0 | **Directa** | Apache-2.0 | Framework web e interfaz. Incluye el servidor de aplicaciones Uvicorn/Starlette. |
| typing_extensions | 4.16.0 | Transitiva | PSF-2.0 |  |
| tzdata | 2026.6 | Transitiva | Apache-2.0 |  |
| urllib3 | 2.8.0 | Transitiva | MIT |  |
| uvicorn | 0.54.0 | Transitiva | BSD-3-Clause | Servidor ASGI de producción, con HTTP y WebSocket. |
| watchdog | 7.1.1 | Transitiva | Apache-2.0 | Detecta cambios en archivos. Se desactiva en pruebas y producción (`FILE_WATCHER=none`). |
| websockets | 17.4 | Transitiva | BSD-3-Clause | Canal WebSocket entre el navegador y la aplicación. |
| xlrd | 2.0.2 | **Directa** | BSD | Lectura de Excel 97-2003 (.xls). |

Ninguna de estas licencias es copyleft fuerte (GPL o AGPL).

## Revisión de vulnerabilidades (`pip-audit`, 2026-11-26)

| Momento | Resultado |
|---|---|
| Versiones iniciales: Streamlit 1.58.0 y Pillow 12.3.0 | **42 vulnerabilidades conocidas en Pillow 12.3.0**, que se corrigen en 13.0.0. Streamlit 1.58 exige `pillow<13`. |
| Versiones entregadas: Streamlit 1.67.0 y Pillow 13.0.0 | **No known vulnerabilities found.** Las 40 pruebas automáticas pasan con estas versiones. |

Para repetir la revisión en cualquier momento, ver el manual de operación, sección "Revisión de vulnerabilidades".

## Cambios respecto al `requirements.txt` original

| Antes | Ahora | Motivo |
|---|---|---|
| `pandas>=2.0.0`, `streamlit>=1.28.0`, … (sin fijar) | Versiones exactas, más el archivo lock | Instalaciones reproducibles e idénticas en pruebas y producción. |
| `xlrd>=2.0.1` (no estaba instalado en el equipo de desarrollo) | `xlrd==2.0.2` | Los archivos `.xls` fallaban si faltaba el paquete. |
| — | `python-dotenv==1.2.2` | Lectura de la configuración desde `.env`. |
| — | `pillow==13.0.0` | Corrección de los CVE de Pillow 12.x. |
| Streamlit 1.58.0 (en el equipo de desarrollo) | Streamlit 1.67.0 | Es la primera versión compatible con Pillow 13. |
