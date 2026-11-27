# app-cmdb

App en **Streamlit** para revisar y comparar archivos de Excel/CSV sin depender de campos fijos.

## Qué hace
- Detecta automáticamente columnas comunes entre dos archivos.
- Permite elegir dinámicamente la(s) columna(s) clave por carga.
- Compara columnas seleccionadas y separa resultados en:
  - Altas
  - Bajas
  - Modificados
  - Sin cambios
- Descarga un reporte consolidado en Excel.

## Requisitos
Python 3.13 (64 bits).
```bash
pip install -r requirements-lock.txt
```

## Ejecutar (desarrollo)
```bash
python run_server.py          # APP_ENV=development por defecto: http://127.0.0.1:8501
```
`streamlit run app.py` sigue funcionando para desarrollo, pero `run_server.py` aplica la
configuración de `.env` (ver `.env.example`): dirección y puerto, entorno, logs y autenticación.

## Despliegue en servidor (On-Premise)
Instalación en Windows Server como servicio, publicada por IIS con HTTPS y Active Directory:
ver [docs/README.md](docs/README.md). Los scripts están en `deploy/windows/` y el único archivo
que se edita es `deploy/windows/parametros.psd1`.

## Uso rápido (asistente paso a paso)
1. **Configuración**: elija el modo (comparar, validar o limpiar) y el esquema de reglas.
2. **Carga de archivos**: suba Excel (.xlsx, .xlsm, .xls) o CSV (coma o punto y coma).
   - Si el libro tiene varias hojas, seleccione la que contiene los datos.
   - Revise los avisos preventivos: celdas combinadas, filas/columnas ocultas o agrupadas,
     encabezados vacíos o repetidos. Puede rellenar celdas combinadas, excluir filas/columnas
     ocultas o indicar en qué fila está el encabezado.
3. **Esquema de datos**: confirme el tipo de cada columna (Texto, Identificador, Email, Entero,
   Decimal, Fecha, Booleano). Los valores incompatibles se marcan en rojo antes de procesar.
4. **Resultados**: validación con filas/celdas incoherentes resaltadas en rojo; en comparación,
   la vista se actualiza al instante al cambiar la columna clave y las celdas modificadas se
   resaltan en rojo. Descargue el reporte en Excel o CSV.

## Comparación de archivos
- **Navegación por modos** en el menú lateral (comparar, validar, limpiar).
- **Duplicados sin pérdida**: si una clave se repite, los registros se emparejan 1 a 1 por orden
  de aparición (1ª con 1ª, 2ª con 2ª...). Ninguna fila se descarta; las claves con distinta
  cantidad de repeticiones se reportan en «Repetidos» con los registros que quedan sin pareja.
- **Glosario de estados**: 🟢 Altas, 🔴 Bajas, 🟡 Modificaciones, ⚪ Sin cambios, con tooltips.
- **Inclusión del Archivo 1 en el Archivo 2**: indicador SÍ / PARCIAL / NO con el porcentaje de
  cobertura exacta (registros idénticos) y por clave.
- **Doble cruce**: por clave (sin importar el orden) y posicional (fila N contra fila N), que
  detecta filas desplazadas, insertadas o eliminadas en la secuencia.
- **Detalle carácter a carácter** con el tipo de cada diferencia: mayúsculas/minúsculas,
  tildes/acentos, espacios, formato de fecha, numérica o texto distinto.
- **Tolerancias configurables** antes de comparar: margen numérico (±), formato de fecha/hora,
  mayúsculas, tildes, espacios, columnas volátiles a excluir y coincidencia difusa
  (Jaro-Winkler o Levenshtein) para sugerir equivalencias entre altas y bajas.

## Estructura del proyecto
```
app.py                  Orquestación del asistente (pasos, estado y pantallas)
ui/styles.py            Paleta de colores y hoja de estilos CSS
ui/components.py        Componentes visuales reutilizables (tarjetas, tablas con color, gráficos)
data_loader.py          Lectura de archivos, selección de hoja, revisión preventiva y errores claros
data_cleaning.py        Limpieza estructural y normalización de texto
schema_mapper.py        Detección y aplicación de tipos de datos sin pérdida de formato
comparator.py           Motor de comparación (duplicados 1:1, tolerancias, inclusión, cruce posicional)
diffing.py              Similitud de texto, tipo de diferencia y resaltado por carácter
catalogos.py            Valores permitidos y maestros de cada esquema (se editan aquí)
validators.py           Reglas de negocio por esquema (registro de todos los esquemas)
reglas_cmdb.py          Esquemas CMDB declarativos: Organizaciones, Proveedores, Contratos, Telecomunicaciones,
                        Seguridad Informática
validacion_base.py      Utilidades comunes de validación (formatos, país, documento tributario, nulos)
validation_engine.py    Métricas genéricas de calidad (nulos, score)
reporting.py            Perfil de columnas y exportación a Excel
configuracion.py        Configuración por entorno (.env), perfiles dev/testing/production y logs rotativos
seguridad.py            Identidad del usuario enviada por IIS (Active Directory) y auditoría
run_server.py           Punto de entrada del servidor (configuración segura de Streamlit)
deploy/                 Scripts de instalación, servicio de Windows, IIS, actualización y rollback
docs/                   Manuales de despliegue, operación, seguridad y pruebas
tests/                  Pruebas del núcleo y de la interfaz
```
Los módulos de lógica no importan Streamlit, así que pueden probarse y reutilizarse fuera de la app.

## Valores de validación
Todo lo que las reglas consideran «permitido» vive en [catalogos.py](catalogos.py): listas de
países, estados, tipos y los maestros de referencia (aplicaciones y responsables). No hay base de
datos: se editan directamente en ese archivo.

**Una lista vacía significa que ese campo no se valida.** Por ejemplo, mientras `aplicaciones`
esté vacía no se comprueba que "Producto asociado" exista en ningún maestro; en cuanto se cargan
las aplicaciones reales, la comprobación se activa sola. Así no aparecen advertencias falsas.

El diccionario `PENDIENTES_DE_APLICAR` del mismo archivo guarda listas que existen en el negocio
(monedas, entornos, tipos de vigencia...) pero que todavía ninguna regla compara.

## Pruebas
```bash
python -m tests.run_all
```
Cubren la carga de archivos (CSV con codificación ANSI, Excel multihoja con celdas combinadas y
filas ocultas), la detección de tipos y del separador decimal, el motor de comparación
(duplicados, tolerancias, inclusión, orden) y el recorrido completo del asistente en los tres modos.

Revisión rápida de estilo (imports sin usar, funciones largas, `except:` desnudos):
```bash
python tests/revisar_estilo.py
```

## Módulos
- `data_loader.py`: lectura de archivos, selección de hoja, revisión preventiva y mensajes de error en lenguaje natural.
- `schema_mapper.py`: detección y aplicación de tipos de datos sin pérdida de formato.
- `comparator.py`: motor de comparación (duplicados 1:1, tolerancias, inclusión, cruce posicional).
- `diffing.py`: similitud de texto, clasificación del tipo de diferencia y resaltado por carácter.
- `validators.py`: reglas de negocio por esquema (Licencias TI, Dominios, Certificados, Cuentas, Usuario,
  Infraestructura) y registro de los esquemas CMDB.
- `reglas_cmdb.py`: Organizaciones, Proveedores, Contratos, Telecomunicaciones y Seguridad Informática.
  Cada esquema se declara
  campo a campo (`Campo(alias, nivel, catalogo, formato, unico)`) y un motor común aplica obligatoriedad,
  marcadores genéricos («N/A», «-»), formato, catálogo, unicidad, umbrales de nulos (5 % medio, 20 % bajo)
  y el score 40/35/25. Las reglas propias (documento tributario por país, duplicados por país,
  vencimientos, EOS/EOL, IP dentro de su subred, monitoreo de activos críticos) son funciones de regla cruzada. Para añadir un campo basta con declararlo.
