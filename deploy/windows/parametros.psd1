# =============================================================================
# Validador CMDB - parametros del despliegue en Windows Server
# Este es el UNICO archivo que el administrador debe editar antes de instalar.
# Los valores marcados con CAMBIAR deben confirmarse con infraestructura.
# =============================================================================
@{
    # --- Rutas ----------------------------------------------------------------
    InstallRoot        = 'C:\Apps\ValidadorCMDB'
    # Python 3.13 x64 instalado "para todos los usuarios" (no dentro de C:\Users).
    PythonExe          = 'C:\Program Files\Python313\python.exe'

    # --- Servicio de Windows --------------------------------------------------
    ServiceName        = 'ValidadorCMDB'
    ServiceDisplayName = 'Validador CMDB'
    # Cuenta con minimo privilegio. Alternativa: una cuenta de servicio de dominio (gMSA).
    ServiceAccount     = 'NT AUTHORITY\LocalService'

    # --- Aplicacion -----------------------------------------------------------
    AppEnv             = 'testing'      # testing (POC) | production
    AppPort            = 8501           # solo escucha en 127.0.0.1; no se abre en el firewall
    MaxUploadMB        = 200

    # --- Publicacion en IIS ---------------------------------------------------
    SiteName           = 'ValidadorCMDB'
    ServerIP           = '192.168.192.134'
    # CAMBIAR: nombre real del equipo (comando: hostname). No puede tener espacios.
    ServerShortName    = 'CAMBIAR-NOMBRE-SERVIDOR'
    # CAMBIAR: nombre DNS interno, por ejemplo validadorcmdb.midominio.local
    PublicHostName     = 'validadorcmdb.CAMBIAR-DOMINIO.local'
    # CAMBIAR: grupos de Active Directory con acceso (DOMINIO\Grupo).
    AllowedGroups      = @('CAMBIAR-DOMINIO\GG-ValidadorCMDB-Usuarios')
    # Si otro sitio (Default Web Site) usa el puerto 80/443, detenerlo.
    StopDefaultWebSite = $true

    # --- Certificado TLS ------------------------------------------------------
    # SelfSigned: lo genera el script (POC). Thumbprint: uno ya importado en LocalMachine\My.
    CertificateMode       = 'SelfSigned'
    CertificateThumbprint = ''

    # --- Firewall -------------------------------------------------------------
    # Origenes permitidos hacia 80/443: 'LocalSubnet', 'Any' o lista CIDR, ej. @('192.168.0.0/16')
    FirewallRemoteAddress = @('LocalSubnet')

    # --- Componentes externos (descarga si no estan en <paquete>\tools) --------
    WinSWUrl       = 'https://github.com/winsw/winsw/releases/download/v2.12.0/WinSW-x64.exe'
    UrlRewriteUrl  = 'https://download.microsoft.com/download/1/2/8/128E2E22-C1B9-44A4-BE2A-5859ED1D4592/rewrite_amd64_en-US.msi'
    ArrUrl         = 'https://download.microsoft.com/download/E/9/8/E9849D6A-020E-47E4-9FD0-A023E99B54EB/requestRouter_amd64.msi'
    # SHA-256 esperado de cada componente (recomendado). Si se indica, el instalador rechaza un
    # archivo distinto, descargado o copiado a mano. Obtengalo con: Get-FileHash <archivo>
    WinSWSha256      = ''
    UrlRewriteSha256 = ''
    ArrSha256        = ''

    # --- Retencion ------------------------------------------------------------
    ReleasesToKeep = 3
    BackupsToKeep  = 10
}
