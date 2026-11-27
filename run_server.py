"""Punto de entrada del servicio: carga la configuración y arranca el servidor de Streamlit.

Uso:  python run_server.py            (lee CMDB_ENV_FILE o el .env junto a este archivo)
      python run_server.py --check    (solo valida la configuración y termina)

Streamlit no es una aplicación WSGI: su servidor web integrado (Tornado/Starlette
asíncrono con WebSockets) es el servidor de aplicaciones de producción. Aquí se
arranca sin recarga automática, sin modo desarrollador y sin telemetría, y detrás
de IIS como proxy inverso (ver deploy/).
"""
import logging
import sys

import configuracion


def argumentos_streamlit(ajustes):
    """Opciones de Streamlit derivadas de los ajustes (equivalen a .streamlit/config.toml)."""
    args = [
        f"--server.address={ajustes.host}",
        f"--server.port={ajustes.puerto}",
        "--server.headless=true",
        "--server.runOnSave=false",
        f"--server.fileWatcherType={ajustes.file_watcher}",
        f"--server.maxUploadSize={ajustes.max_upload_mb}",
        "--server.enableCORS=true",
        "--server.enableXsrfProtection=true",
        "--server.enableStaticServing=false",
        "--browser.gatherUsageStats=false",
        f"--client.showErrorDetails={ajustes.streamlit_error_details}",
        f"--client.toolbarMode={ajustes.streamlit_toolbar_mode}",
        f"--logger.level={ajustes.log_nivel.lower()}",
    ]
    # URLs públicas (IIS) desde las que el navegador abre la aplicación; Streamlit las
    # usa para validar el origen de las peticiones con la protección CORS activa.
    args += [f"--server.corsAllowedOrigins={origen}" for origen in ajustes.cors_origenes]
    return args


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        env_file = configuracion.cargar_env_file()
        ajustes = configuracion.leer()
    except configuracion.ConfiguracionInvalida as exc:
        print(f"Configuración inválida: {exc}", file=sys.stderr)
        return 2
    log = configuracion.configurar_logs(ajustes).getChild("servidor")
    resumen = (f"entorno={ajustes.entorno} version={ajustes.version} escucha={ajustes.host}:{ajustes.puerto} "
               f"auth={ajustes.auth_modo} logs={ajustes.log_dir} env_file={env_file or '-'}")
    if ajustes.auth_modo == "iis" and not ajustes.escucha_solo_local:
        log.warning("AUTH_MODE=iis con APP_HOST=%s: la cabecera de identidad podría falsificarse si se "
                    "accede sin pasar por IIS. Use APP_HOST=127.0.0.1.", ajustes.host)
    if "--check" in argv:
        print(f"Configuración válida: {resumen}")
        return 0
    log.info("Iniciando servidor: %s", resumen)

    from streamlit.web import cli as stcli
    sys.argv = ["streamlit", "run", str(configuracion.BASE_DIR / "app.py"), *argumentos_streamlit(ajustes)]
    try:
        return stcli.main()
    except SystemExit as exc:
        log.info("Servidor detenido (código %s)", exc.code)
        raise
    except Exception:
        logging.getLogger("cmdb.servidor").exception("El servidor terminó por un error")
        raise


if __name__ == "__main__":
    sys.exit(main())
