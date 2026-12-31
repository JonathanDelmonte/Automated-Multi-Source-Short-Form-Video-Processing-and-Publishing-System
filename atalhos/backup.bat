@echo off
REM Escolhe onde fica a SEGUNDA copia do backup: a pasta da nuvem ou outro
REM disco (etapa 7.12). So para quem usa o Docker.
REM
REM A copia de cada dia ja sai sozinha, em data\backup, neste computador. Isto
REM e para o dia em que o computador inteiro faltar. O motor no Docker so
REM enxerga as pastas que o Windows entrega a ele, e por isso a escolha e por
REM aqui, e nao pelo site. O que vai para la (as chaves, os cortes prontos, os
REM videos originais) se escolhe no painel: Configuracoes, na parte Backup.
REM
REM Depois de subir, confere DE DENTRO do container se a pasta e mesmo a do
REM Windows. Quando o Docker nao consegue entregar uma pasta, ele nao da erro: poe
REM uma vazia no lugar. Sem a conferencia, o backup iria para lugar nenhum e
REM diria que esta tudo bem.
REM
REM Tambem da para arrastar a pasta para cima deste arquivo.
REM
REM O `<nul` nas chamadas do PowerShell e para ele nao engolir a tecla que a
REM pessoa ja apertou para o `choice` seguinte.
setlocal
cd /d "%~dp0.."
for %%i in ("%~dp0..") do set "_RAIZ=%%~fi"
set "_ACAO=escolher"
set "CORTES_PASTA=%~1"

if not defined CORTES_PASTA (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0_pasta-do-backup.ps1" mostrar -Raiz "%_RAIZ%" <nul
  if not errorlevel 1 (
    echo.
    echo  T = trocar de pasta
    echo  P = parar de mandar para la
    echo  N = nao mudar nada
    echo.
    choice /c TPN /n /m " O que voce quer fazer? "
    if errorlevel 3 exit /b 0
    if errorlevel 2 set "_ACAO=esquecer"
  )
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0_pasta-do-backup.ps1" ocupado -Raiz "%_RAIZ%" <nul
if not errorlevel 1 (
  echo.
  echo  O programa esta fazendo um video agora, e trocar a pasta reinicia ele.
  echo  O video volta a ser feito depois, sozinho.
  echo.
  choice /c SN /n /m " Continuar mesmo assim? S ou N: "
  if errorlevel 2 exit /b 0
)

powershell -NoProfile -STA -ExecutionPolicy Bypass -File "%~dp0_pasta-do-backup.ps1" %_ACAO% -Raiz "%_RAIZ%"
if errorlevel 1 (
  echo.
  pause
  exit /b 0
)

echo.
call "%~dp0_garantir-docker.bat"
if errorlevel 1 (
  pause
  exit /b 1
)
call "%~dp0_modo-gpu.bat"
call "%~dp0_subir.bat"
if errorlevel 1 (
  echo.
  echo Nao subiu. O erro esta acima.
  pause
  exit /b 1
)

if "%_ACAO%"=="esquecer" (
  echo.
  echo ============================================================
  echo  Pronto. As copias continuam saindo neste computador, na
  echo  pasta data\backup do projeto.
  echo ============================================================
  echo.
  pause
  exit /b 0
)

echo.
echo Conferindo a pasta de dentro do Docker...
docker compose exec -T backend python copias_fora.py
if errorlevel 1 (
  echo.
  echo ============================================================
  echo  O Docker nao chegou nessa pasta: nada foi guardado nela, e
  echo  o que valia antes volta a valer.
  echo.
  echo  Tente uma pasta comum deste computador. No Google Drive,
  echo  a opcao 'Espelhar arquivos' transforma o Meu Drive numa.
  echo ============================================================
  echo.
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0_pasta-do-backup.ps1" desfazer -Raiz "%_RAIZ%" <nul
  call "%~dp0_modo-gpu.bat"
  call "%~dp0_subir.bat"
  echo.
  pause
  exit /b 1
)

echo.
echo ============================================================
echo  Pronto. As copias passam a ir para la tambem, sozinhas.
echo.
echo  No painel que vai abrir, em Configuracoes, na parte Backup,
echo  escolha o que mais vai: os cortes prontos, os videos, as
echo  chaves. Nada disso vai sem voce marcar.
echo ============================================================
echo.
start "" "http://localhost:5175/#/configuracoes/backup"
pause
