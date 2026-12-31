# A pasta do segundo lugar do backup, para quem usa o Docker (etapa 7.12).
#
# Nao se roda direto: o backup.bat o chama para a pessoa escolher a pasta, e o
# _modo-gpu.bat para conferir, a cada subida, se ela ainda esta la.
#
# **O caminho nunca passa pelo cmd.** Ele le arquivo na pagina de codigo do
# console, e uma pasta com acento viraria outra. Este script escreve direto o
# arquivo que o compose le (em UTF-8), e o _modo-gpu.bat so diz que ele existe.
#
# Escreve em data\backup\, que nao vai para o git nem para as copias (a pasta e
# DESTE computador):
#   docker.yml              monta a pasta e conta ao motor onde ela fica
#   docker-sem-a-pasta.yml  so conta: a pasta nao esta la, e o motor sobe e diz isso
#
# Monta so a pasta Virtu Clips de dentro da escolhida, e nao a escolhida: o
# container nao tem por que enxergar a nuvem inteira da pessoa.
#
# Sem acento de proposito: o PowerShell do Windows le um .ps1 sem BOM na pagina
# de codigo do Windows, e cada acento viraria dois caracteres estranhos.
#
# Uso: powershell -File _pasta-do-backup.ps1 <acao> -Raiz <projeto>
# Sai com 0 quando deu certo (ou "sim") e com 1 quando nao. A pasta que a pessoa
# arrastou para cima do backup.bat chega pela variavel CORTES_PASTA, e nao por
# argumento: numa linha do cmd, um `&` no nome dela seria outro comando.

param(
    [ValidateSet("mostrar", "ocupado", "escolher", "conferir", "desfazer", "esquecer")]
    [string]$Acao = "mostrar",
    [Parameter(Mandatory = $true)][string]$Raiz,
    [string]$Motor = "http://localhost:8000"
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$barra = [string][IO.Path]::DirectorySeparatorChar
$area = [IO.Path]::Combine($Raiz, "data", "backup")
$comPasta = [IO.Path]::Combine($area, "docker.yml")
$semPasta = [IO.Path]::Combine($area, "docker-sem-a-pasta.yml")
$deAntes = [IO.Path]::Combine($area, "docker.yml.antes")
# Os mesmos nomes do copias_fora.py (NOSSA_PASTA, MARCA, LEIA_ME).
$nossa = "Virtu Clips"
$marca = ".pasta-do-backup"
$leiaMe = "LEIA-ME.txt"

# `Combine`, e nao `Join-Path`: este da erro quando a unidade nao existe, que e
# justamente o caso do disco que saiu.
function Caminho-Da-Marca([string]$pasta) {
    return [IO.Path]::Combine($pasta, $nossa, $marca)
}

# Le, alem de ver se existe: num computador novo o OneDrive mostra os arquivos sem
# te-los baixado, e ler daqui os traz. O container talvez nao consiga, e diria que a
# pasta nao e a certa.
function Trazer-Da-Nuvem([string]$arquivo) {
    try { [IO.File]::ReadAllText($arquivo) | Out-Null } catch { }
}

function Tem-Marca([string]$pasta) {
    $arquivo = Caminho-Da-Marca $pasta
    if (-not [IO.File]::Exists($arquivo)) { return $false }
    Trazer-Da-Nuvem $arquivo
    return $true
}

function Ler-Escolha([string]$arquivo) {
    if (-not [IO.File]::Exists($arquivo)) { return $null }
    $texto = [IO.File]::ReadAllText($arquivo)
    if ($texto -match "(?m)^\s+BACKUP_FORA_NO_WINDOWS: '(.*)'\s*$") {
        return $Matches[1].Replace("''", "'").Replace('$$', '$')
    }
    return $null
}

# Aspas simples: no YAML a barra invertida vale por ela mesma. O cifrao dobrado e
# do compose, que trocaria `$nome` por uma variavel.
function No-Yaml([string]$texto) {
    return "'" + $texto.Replace("'", "''").Replace('$', '$$') + "'"
}

function Gravar-Escolha([string]$pasta) {
    $sem = @(
        "# Escrito pelo atalhos\backup.bat. Para mudar a pasta, rode o atalho de novo.",
        "services:",
        "  backend:",
        "    environment:",
        "      BACKUP_FORA: /fora",
        "      BACKUP_FORA_NO_WINDOWS: $(No-Yaml $pasta)"
    )
    # `create_host_path`: sem ele, uma pasta que nao estivesse la na hora de o
    # Windows ligar impediria o container de subir. Com ele o Docker cria uma
    # vazia no lugar, o motor nao acha a marca nela e nao grava nada.
    $com = $sem + @(
        "    volumes:",
        "      - type: bind",
        "        source: $(No-Yaml ([IO.Path]::Combine($pasta, $nossa)))",
        "        target: /fora/$nossa",
        "        bind:",
        "          create_host_path: true"
    )
    [IO.Directory]::CreateDirectory($area) | Out-Null
    $utf8 = New-Object Text.UTF8Encoding $false
    [IO.File]::WriteAllText($semPasta, ($sem -join "`n") + "`n", $utf8)
    [IO.File]::WriteAllText($comPasta, ($com -join "`n") + "`n", $utf8)
}

function Apagar([string]$arquivo) {
    if ([IO.File]::Exists($arquivo)) { [IO.File]::Delete($arquivo) }
}

# $true: ligado por fora (USB). $false: de dentro. $null: o Windows nao diz.
function E-Externo([string]$unidade) {
    try {
        $disco = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='$unidade'" |
            Get-CimAssociatedInstance -ResultClassName Win32_DiskPartition |
            Get-CimAssociatedInstance -ResultClassName Win32_DiskDrive |
            Select-Object -First 1
        if (-not $disco) { return $null }
        return ("$($disco.InterfaceType)" -eq "USB") -or ("$($disco.MediaType)" -like "External*")
    } catch {
        return $null
    }
}

function Parece-Nuvem([string]$pasta) {
    foreach ($parte in $pasta.Split($barra)) {
        if ($parte -match "^(OneDrive|Dropbox|Google Drive|Meu Drive|My Drive|iCloudDrive|MEGA|Nextcloud)") {
            return $true
        }
    }
    return $false
}

# As linhas que explicam por que a pasta nao serve, ou nada.
#
# O disco de fora fica de fora por um motivo so do Docker: a pasta entra no
# container quando ele liga, junto com o Windows. Com o disco desligado nessa
# hora o Docker recusa o container INTEIRO, e o programa -- com os posts
# agendados -- nao abre.
function Por-Que-Nao([string]$pasta) {
    $deFora = @(
        " Com o Docker, a pasta precisa estar sempre la: se o disco estiver",
        " desligado quando o Windows abrir, o programa nao abre.",
        "",
        " Escolha a pasta do OneDrive, do Google Drive ou do Dropbox, ou outro",
        " disco de DENTRO do computador. HD externo e pasta de rede funcionam",
        " na versao do programa sem Docker."
    )
    if ($pasta.StartsWith("\\")) {
        return @(" Esta e uma pasta de rede.", "") + $deFora
    }
    if (-not [IO.Directory]::Exists($pasta)) {
        return @(" Esta pasta nao existe: $pasta")
    }
    $projeto = [IO.Path]::GetFullPath($Raiz).TrimEnd($barra) + $barra
    if (($pasta.TrimEnd($barra) + $barra).StartsWith(
            $projeto, [StringComparison]::OrdinalIgnoreCase)) {
        return @(" Esta pasta fica dentro da pasta do programa: o que acontecer com",
                 " uma acontece com a outra. Escolha uma de fora dela.")
    }
    $raizDoDisco = [IO.Path]::GetPathRoot($pasta)
    $tipo = ""
    $rotulo = ""
    try {
        $disco = New-Object IO.DriveInfo $raizDoDisco
        $tipo = "$($disco.DriveType)"
        $rotulo = "$($disco.VolumeLabel)"
    } catch { }
    if ($tipo -eq "Network") { return @(" Esta e uma pasta de rede.", "") + $deFora }
    if ($tipo -eq "Removable" -or $tipo -eq "CDRom") {
        return @(" Este e um disco removivel.", "") + $deFora
    }
    if ($rotulo -like "*Google Drive*") {
        return @(
            " Esta e a unidade virtual do Google Drive, e o Docker nao chega nela.",
            "",
            " No Google Drive, abra Preferencias, Pastas do Meu Drive, e troque",
            " 'Fazer streaming' por 'Espelhar arquivos'. O Meu Drive passa a ser",
            " uma pasta comum deste computador: escolha essa.")
    }
    if ((E-Externo $raizDoDisco.TrimEnd($barra)) -eq $true) {
        return @(" Este e um HD externo.", "") + $deFora
    }
    return @()
}

function Escolher-Na-Janela([string]$inicio) {
    try {
        Add-Type -AssemblyName System.Windows.Forms
        $janela = New-Object System.Windows.Forms.FolderBrowserDialog
        $janela.Description = "Onde guardar o backup: a pasta do OneDrive, do Google Drive " +
            "ou do Dropbox, ou outro disco. O programa cria dentro dela a pasta $nossa."
        $janela.ShowNewFolderButton = $true
        if ($inicio -and [IO.Directory]::Exists($inicio)) { $janela.SelectedPath = $inicio }
        # Sem um dono na frente de tudo, a janela de um console nasce atras das outras.
        $dono = New-Object System.Windows.Forms.Form
        $dono.TopMost = $true
        $resposta = $janela.ShowDialog($dono)
        $dono.Dispose()
        if ($resposta -ne [System.Windows.Forms.DialogResult]::OK) { return $null }
        return $janela.SelectedPath
    } catch {
        Write-Host ""
        Write-Host " A janela de escolher pasta nao abriu. Cole aqui o caminho dela,"
        Write-Host " ou aperte Enter para desistir."
        return (Read-Host " Pasta").Trim().Trim('"')
    }
}

# So o que nos pusemos, e so se nada mais chegou ali.
function Tirar-O-Que-Pusemos([string]$pasta) {
    try {
        $dentro = [IO.Path]::Combine($pasta, $nossa)
        if (-not [IO.Directory]::Exists($dentro)) { return }
        foreach ($item in [IO.Directory]::GetFileSystemEntries($dentro)) {
            if (@($marca, $leiaMe) -notcontains [IO.Path]::GetFileName($item)) { return }
        }
        Apagar ([IO.Path]::Combine($dentro, $marca))
        Apagar ([IO.Path]::Combine($dentro, $leiaMe))
        [IO.Directory]::Delete($dentro)
    } catch { }
}

switch ($Acao) {
    "mostrar" {
        $atual = Ler-Escolha $comPasta
        if (-not $atual) { exit 1 }
        Write-Host ""
        Write-Host " Hoje a segunda copia do backup vai para:"
        Write-Host "   $atual"
        exit 0
    }

    "ocupado" {
        try {
            $saude = Invoke-RestMethod -Uri "$Motor/health" -TimeoutSec 4
            if ([int]$saude.jobs_ativos -gt 0) { exit 0 }
        } catch { }
        exit 1
    }

    "escolher" {
        $atual = Ler-Escolha $comPasta
        $pedida = "$($env:CORTES_PASTA)".Trim().Trim('"')
        if (-not $pedida) {
            $inicio = $atual
            if (-not $inicio) { $inicio = $env:OneDrive }
            Write-Host ""
            Write-Host " Escolha a pasta na janela que vai abrir."
            $pedida = Escolher-Na-Janela $inicio
            if (-not $pedida) {
                Write-Host ""
                Write-Host " Nenhuma pasta escolhida: nada mudou."
                exit 1
            }
        }
        $escolhida = [IO.Path]::GetFullPath($pedida)
        if ($escolhida.Length -gt [IO.Path]::GetPathRoot($escolhida).Length) {
            $escolhida = $escolhida.TrimEnd($barra)
        }
        # Escolheu a nossa pasta, e nao a de cima: vale a de cima.
        if ([IO.Path]::GetFileName($escolhida) -eq $nossa) {
            $deCima = [IO.Path]::GetDirectoryName($escolhida)
            if ($deCima -and (Tem-Marca $deCima)) { $escolhida = $deCima }
        }
        $motivo = @(Por-Que-Nao $escolhida)
        if ($motivo.Count -gt 0) {
            Write-Host ""
            foreach ($linha in $motivo) { Write-Host $linha }
            Write-Host ""
            Write-Host " Nada mudou."
            exit 1
        }
        try {
            [IO.Directory]::CreateDirectory([IO.Path]::Combine($escolhida, $nossa)) | Out-Null
            if (-not (Tem-Marca $escolhida)) {
                [IO.File]::WriteAllText((Caminho-Da-Marca $escolhida),
                                        [Guid]::NewGuid().ToString("N") + "`n")
            }
            # O container o reescreve, para provar que grava ali.
            Trazer-Da-Nuvem ([IO.Path]::Combine($escolhida, $nossa, $leiaMe))
        } catch {
            Write-Host ""
            Write-Host " O Windows nao deixou gravar nesta pasta:"
            Write-Host "   $($_.Exception.Message)"
            Write-Host " Nada mudou."
            exit 1
        }
        [IO.Directory]::CreateDirectory($area) | Out-Null
        Apagar $deAntes
        if ($atual) { [IO.File]::Copy($comPasta, $deAntes) }
        Gravar-Escolha $escolhida
        Write-Host ""
        Write-Host " Pasta escolhida: $escolhida"
        $mesmoDisco = [IO.Path]::GetPathRoot($escolhida) -eq [IO.Path]::GetPathRoot(
            [IO.Path]::GetFullPath($Raiz))
        if ($mesmoDisco -and -not (Parece-Nuvem $escolhida)) {
            Write-Host ""
            Write-Host " Atencao: ela fica no mesmo disco do programa. Se nao for a pasta de"
            Write-Host " uma nuvem, um disco com defeito leva os dois juntos."
        }
        exit 0
    }

    "conferir" {
        $atual = Ler-Escolha $comPasta
        if ($atual -and (Tem-Marca $atual)) {
            if (-not [IO.File]::Exists($semPasta)) { Gravar-Escolha $atual }
            exit 0
        }
        if (-not $atual) {
            # Mexeram no arquivo a mao. O compose ainda precisa de um que abra.
            [IO.File]::WriteAllText($semPasta, "services:`n  backend: {}`n")
            Write-Host ""
            Write-Host " Nao deu para ler qual e a pasta do backup: rode o backup.bat e escolha"
            Write-Host " de novo. O programa abre sem ela."
            Write-Host ""
            exit 1
        }
        if (-not [IO.File]::Exists($semPasta)) { Gravar-Escolha $atual }
        Write-Host ""
        Write-Host " A pasta do backup nao esta la: $atual"
        Write-Host " O programa abre sem ela, e as copias continuam saindo neste computador."
        Write-Host " Quando ela voltar, rode o subir.bat de novo. Para escolher outra, rode"
        Write-Host " o backup.bat."
        Write-Host ""
        exit 1
    }

    "desfazer" {
        $recusada = Ler-Escolha $comPasta
        $anterior = Ler-Escolha $deAntes
        if ($recusada -and $recusada -ne $anterior) { Tirar-O-Que-Pusemos $recusada }
        Apagar $deAntes
        if ($anterior) {
            Gravar-Escolha $anterior
        } else {
            Apagar $comPasta
            Apagar $semPasta
        }
        exit 0
    }

    "esquecer" {
        $atual = Ler-Escolha $comPasta
        Apagar $comPasta
        Apagar $semPasta
        Apagar $deAntes
        Write-Host ""
        Write-Host " As copias deixam de ir para:"
        Write-Host "   $atual"
        Write-Host " O que ja esta la continua la."
        exit 0
    }
}
