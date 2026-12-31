"""O segundo lugar do backup para quem usa o Docker (etapa 7.12).

`atalhos/backup.bat` escolhe a pasta, `_pasta-do-backup.ps1` escreve o arquivo do
compose e `_modo-gpu.bat` o soma em toda subida. O que se protege:

* o motor sobe SEMPRE, com a pasta la ou nao: com ele fora do ar param os posts;
* atualizar ou reconstruir nao tira a pasta em silencio, como tirava a placa
  (`test_atalhos_gpu.py`);
* o caminho chega ao compose como ele e: com acento, apostrofo e cifrao;
* uma pasta que o Docker nao enxerga nunca fica valendo.

O script roda de verdade onde ha PowerShell (o Linux do GitHub tem o `pwsh`), e os
`.bat` rodam de verdade no Windows, com um `docker` e um `nvidia-smi` de mentira
que anotam o que receberam.
"""
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import threading

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

import copias                                                # noqa: E402
import copias_fora                                           # noqa: E402

ATALHOS = os.path.join(RAIZ, "atalhos")
SCRIPT = "_pasta-do-backup.ps1"
POWERSHELL = shutil.which("powershell") or shutil.which("pwsh")
com_powershell = pytest.mark.skipif(not POWERSHELL, reason="sem PowerShell nesta maquina")
so_no_windows = pytest.mark.skipif(os.name != "nt", reason="os .bat precisam do cmd.exe")


def _texto(nome):
    # Sem `newline=""`: no Windows o git entrega estes arquivos com CRLF.
    with open(os.path.join(ATALHOS, nome), encoding="utf-8") as f:
        return f.read()


def _codigo(nome):
    return [l.strip() for l in _texto(nome).splitlines()
            if l.strip() and not l.strip().upper().startswith("REM")]


# --------------------------------------------------------------------------- #
# A forma, em qualquer sistema
# --------------------------------------------------------------------------- #

def test_o_script_nao_tem_acento():
    """O PowerShell do Windows le um `.ps1` sem BOM na pagina de codigo dele."""
    assert _texto(SCRIPT).isascii()


def test_o_script_e_o_motor_falam_dos_mesmos_nomes():
    texto = _texto(SCRIPT)
    for variavel, valor in (("nossa", copias_fora.NOSSA_PASTA), ("marca", copias_fora.MARCA),
                            ("leiaMe", copias_fora.LEIA_ME)):
        assert f'${variavel} = "{valor}"' in texto
    assert f'"data", "{copias.PASTA}"' in texto, "a escolha tem de ficar fora das copias"
    lidas = copias_fora.onde("x", {"BACKUP_FORA": "/fora", "BACKUP_FORA_NO_WINDOWS": "C:\\x"})
    assert lidas == {"raiz": "/fora", "mostrar": "C:\\x", "por": "atalho"}
    assert "BACKUP_FORA: /fora" in texto and "target: /fora/$nossa" in texto


def test_toda_acao_que_os_atalhos_pedem_existe():
    acoes = set(re.findall(r'"(\w+)"', re.search(r"ValidateSet\(([^)]*)\)",
                                                 _texto(SCRIPT)).group(1)))
    pedidas = set()
    for nome in ("backup.bat", "_modo-gpu.bat"):
        for linha in _codigo(nome):
            if SCRIPT in linha:
                pedidas.add(linha.split(f'{SCRIPT}" ')[1].split()[0])
    assert "%_ACAO%" in pedidas
    assert pedidas - {"%_ACAO%"} | {"escolher", "esquecer"} == acoes
    for acao in acoes:
        assert re.search(rf'^    "{acao}" {{$', _texto(SCRIPT), re.M), acao


def test_so_o_modo_gpu_soma_a_pasta():
    """Um atalho que subisse sem ela recriaria o backend, e as copias parariam de
    ir para la sem ninguem saber. Todo `up` ja passa pelo `_modo-gpu.bat`."""
    for nome in os.listdir(ATALHOS):
        if nome.endswith(".bat") and nome != "_modo-gpu.bat":
            assert "docker.yml" not in "\n".join(_codigo(nome)), nome
    codigo = "\n".join(_codigo("_modo-gpu.bat"))
    ultima = codigo.rindex('set "COMPOSE_FILE=')
    assert "%_CORTES_PASTA%" in codigo[ultima:].splitlines()[0], "com a placa, sem a pasta"
    assert 'set "CORTES_COMPOSE_CPU=%_CORTES_RAIZ%\\docker-compose.yml%_CORTES_PASTA%"' in codigo


def test_a_pasta_que_o_docker_nao_ve_nao_fica_valendo():
    codigo = _codigo("backup.bat")
    confere = next(i for i, l in enumerate(codigo) if "python copias_fora.py" in l)
    depois = codigo[confere + 1:]
    assert depois[0] == "if errorlevel 1 ("
    bloco = depois[1:depois.index(")")]
    ordem = [next(i for i, l in enumerate(bloco) if trecho in l)
             for trecho in ("desfazer", "_modo-gpu.bat", "_subir.bat", "exit /b 1")]
    assert ordem == sorted(ordem)


class TestDeDentroDoContainer:

    def _ambiente(self, tmp_path):
        (tmp_path / "fora").mkdir()
        return {"BACKUP_FORA": str(tmp_path / "fora"), "DATA_DIR": str(tmp_path)}

    def test_a_pasta_do_windows_chegou(self, tmp_path):
        ambiente = self._ambiente(tmp_path)
        copias_fora.preparar_lugar(str(tmp_path / "fora"))
        os.remove(tmp_path / "fora" / copias_fora.NOSSA_PASTA / copias_fora.LEIA_ME)
        assert copias_fora.conferir_o_montado(ambiente)[0] is True
        assert (tmp_path / "fora" / copias_fora.NOSSA_PASTA / copias_fora.LEIA_ME).exists()

    def test_a_vazia_que_o_docker_pos_no_lugar(self, tmp_path):
        deu, frase = copias_fora.conferir_o_montado(self._ambiente(tmp_path))
        assert deu is False and "vazia" in frase
        assert os.listdir(tmp_path / "fora") == [], "gravar ali seria fingir"

    def test_nao_chegou_pasta_nenhuma(self, tmp_path):
        assert copias_fora.conferir_o_montado({"DATA_DIR": str(tmp_path)})[0] is False
        deu, _ = copias_fora.conferir_o_montado({"BACKUP_FORA": str(tmp_path / "nao-ha")})
        assert deu is False

    def test_como_o_atalho_chama(self, tmp_path):
        for marca, codigo in ((False, 1), (True, 0)):
            ambiente = {**os.environ, **(self._ambiente(tmp_path / str(codigo))
                                         if (tmp_path / str(codigo)).mkdir() is None else {})}
            if marca:
                copias_fora.preparar_lugar(ambiente["BACKUP_FORA"])
            r = subprocess.run([sys.executable, "copias_fora.py"], cwd=RAIZ, env=ambiente,
                               capture_output=True, text=True, timeout=60)
            assert r.returncode == codigo, r.stderr
            assert r.stdout.strip() and r.stdout.isascii()


# --------------------------------------------------------------------------- #
# O script, rodando
# --------------------------------------------------------------------------- #

@pytest.fixture
def projeto(tmp_path):
    pasta = tmp_path / "projeto"
    (pasta / "data").mkdir(parents=True)
    return pasta


def _roda(projeto, acao, pasta=None, *mais):
    ambiente = {**os.environ, "CORTES_PASTA": str(pasta or "")}
    r = subprocess.run(
        [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
         os.path.join(ATALHOS, SCRIPT), acao, "-Raiz", str(projeto), *mais],
        capture_output=True, stdin=subprocess.DEVNULL, env=ambiente, timeout=120)
    # O console do Windows fala a pagina de codigo dele; o que se confere e ASCII.
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")


def _escolhida(projeto):
    """A pasta que o compose vai montar, desfeitas as aspas do YAML e o cifrao."""
    texto = (projeto / "data" / "backup" / "docker.yml").read_text(encoding="utf-8")
    mostrar, montada = [
        a.replace("''", "'").replace("$$", "$") for a in
        re.findall(r"^\s+(?:BACKUP_FORA_NO_WINDOWS|source): '(.*)'\r?$", texto, re.M)]
    assert montada == os.path.join(mostrar, copias_fora.NOSSA_PASTA)
    return mostrar


def _arquivos(projeto):
    pasta = projeto / "data" / "backup"
    return sorted(os.listdir(pasta)) if pasta.is_dir() else []


@com_powershell
class TestEscolher:

    def test_o_caminho_chega_inteiro_e_o_motor_reconhece_a_pasta(self, projeto, tmp_path):
        nuvem = tmp_path / "João d'Ávila $HOME & cia" / "OneDrive"
        nuvem.mkdir(parents=True)
        codigo, saida = _roda(projeto, "escolher", nuvem)
        assert codigo == 0, saida
        assert _escolhida(projeto) == str(nuvem)
        assert _arquivos(projeto) == ["docker-sem-a-pasta.yml", "docker.yml"]
        assert copias_fora.situacao(str(nuvem)) == "ok"
        assert copias_fora.ler_marca(str(nuvem)) != "sem-id"
        assert "mesmo disco" not in saida, "a pasta da nuvem nao precisa do alerta"
        sem = (projeto / "data" / "backup" / "docker-sem-a-pasta.yml").read_text("utf-8")
        assert "BACKUP_FORA_NO_WINDOWS" in sem and "volumes" not in sem
        com = (projeto / "data" / "backup" / "docker.yml").read_bytes()
        assert "João d''Ávila $$HOME & cia".encode() in com, "a aspa e do YAML, o cifrao do compose"
        assert not com.startswith(b"\xef\xbb\xbf")

    def test_a_marca_que_ja_existe_fica(self, projeto, tmp_path):
        """Escolher de novo a pasta de antes (computador formatado, programa
        reinstalado) nao pode parecer outra pasta."""
        pasta = tmp_path / "HD"
        pasta.mkdir()
        antes = copias_fora.preparar_lugar(str(pasta))
        assert _roda(projeto, "escolher", pasta)[0] == 0
        assert copias_fora.ler_marca(str(pasta)) == antes

    def test_traz_da_nuvem_o_que_o_container_vai_ler(self, projeto, tmp_path):
        """Num computador novo, o OneDrive mostra os arquivos sem te-los baixado, e ler
        do Windows e o que os traz. O container talvez nao consiga."""
        pasta = tmp_path / "OneDrive"
        pasta.mkdir()
        copias_fora.preparar_lugar(str(pasta))
        dentro = pasta / copias_fora.NOSSA_PASTA
        testemunha = tmp_path / "testemunha.txt"
        testemunha.write_text("x")
        arquivos = [testemunha, dentro / copias_fora.MARCA, dentro / copias_fora.LEIA_ME]
        for a in arquivos:
            os.utime(a, (0, a.stat().st_mtime))     # "ninguem le desde 1970"
        testemunha.read_text()
        if testemunha.stat().st_atime == 0:
            pytest.skip("este disco nao anota a hora da leitura")
        assert _roda(projeto, "escolher", pasta)[0] == 0
        assert [a.name for a in arquivos if a.stat().st_atime == 0] == []

    def test_escolheu_a_nossa_pasta_e_nao_a_de_cima(self, projeto, tmp_path):
        pasta = tmp_path / "HD"
        pasta.mkdir()
        copias_fora.preparar_lugar(str(pasta))
        assert _roda(projeto, "escolher", pasta / copias_fora.NOSSA_PASTA)[0] == 0
        assert _escolhida(projeto) == str(pasta)

    def test_a_barra_no_fim_sai(self, projeto, tmp_path):
        (tmp_path / "HD").mkdir()
        assert _roda(projeto, "escolher", str(tmp_path / "HD") + os.sep)[0] == 0
        assert _escolhida(projeto) == str(tmp_path / "HD")

    def test_fora_da_nuvem_e_no_mesmo_disco_avisa(self, projeto, tmp_path):
        (tmp_path / "Backup").mkdir()
        codigo, saida = _roda(projeto, "escolher", tmp_path / "Backup")
        assert codigo == 0 and "mesmo disco" in saida

    @pytest.mark.parametrize("qual,motivo", [
        ("nao-existe", "nao existe"), ("dentro", "dentro da pasta do programa"),
        ("projeto", "dentro da pasta do programa"),
        pytest.param("rede", "pasta de rede", marks=so_no_windows)])
    def test_o_que_nao_serve_nao_muda_nada(self, projeto, tmp_path, qual, motivo):
        (projeto / "output").mkdir()
        pasta = {"nao-existe": tmp_path / "nao-ha", "dentro": projeto / "output",
                 "projeto": projeto, "rede": r"\\servidor\backup"}[qual]
        codigo, saida = _roda(projeto, "escolher", pasta)
        assert codigo == 1 and motivo in saida, saida
        assert _arquivos(projeto) == [] and os.listdir(projeto / "output") == []


@com_powershell
class TestCadaSubida:

    @pytest.fixture
    def escolhido(self, projeto, tmp_path):
        self.pasta = tmp_path / "d'Ávila $HOME" / "OneDrive"
        self.pasta.mkdir(parents=True)
        assert _roda(projeto, "escolher", self.pasta)[0] == 0
        return projeto

    def test_com_a_pasta_la(self, escolhido):
        assert _roda(escolhido, "conferir") == (0, "")
        codigo, saida = _roda(escolhido, "mostrar")
        assert codigo == 0 and "OneDrive" in saida

    def test_a_pasta_saiu_do_lugar(self, escolhido):
        os.rename(self.pasta, str(self.pasta) + "-antiga")
        codigo, saida = _roda(escolhido, "conferir")
        assert codigo == 1 and "OneDrive" in saida and "subir.bat" in saida
        # A pasta existe de novo, mas vazia: nao e a de antes. E o arquivo com que o
        # programa sobe sem ela tem de estar la, mesmo que alguem o tenha apagado.
        self.pasta.mkdir()
        sem = escolhido / "data" / "backup" / "docker-sem-a-pasta.yml"
        sem.unlink()
        assert _roda(escolhido, "conferir")[0] == 1
        assert "BACKUP_FORA_NO_WINDOWS" in sem.read_text("utf-8")

    def test_mexeram_no_arquivo_a_mao(self, escolhido):
        area = escolhido / "data" / "backup"
        (area / "docker.yml").write_text("qualquer coisa")
        (area / "docker-sem-a-pasta.yml").unlink()
        assert _roda(escolhido, "conferir")[0] == 1
        assert (area / "docker-sem-a-pasta.yml").read_text().startswith("services:")

    def test_o_docker_recusou_a_primeira_escolha(self, escolhido):
        assert _roda(escolhido, "desfazer")[0] == 0
        assert _arquivos(escolhido) == [] and os.listdir(self.pasta) == []
        assert _roda(escolhido, "mostrar")[0] == 1

    def test_o_docker_recusou_a_troca(self, escolhido, tmp_path):
        (tmp_path / "Outra").mkdir()
        assert _roda(escolhido, "escolher", tmp_path / "Outra")[0] == 0
        assert _roda(escolhido, "desfazer")[0] == 0
        assert _escolhida(escolhido) == str(self.pasta) and os.listdir(tmp_path / "Outra") == []
        assert _arquivos(escolhido) == ["docker-sem-a-pasta.yml", "docker.yml"]

    def test_desfazer_nunca_leva_as_copias_de_ninguem(self, escolhido):
        nossa = self.pasta / copias_fora.NOSSA_PASTA
        (nossa / "desde-2026-01-01-abcd").mkdir()
        _roda(escolhido, "desfazer")
        assert (nossa / copias_fora.MARCA).exists() and (nossa / "desde-2026-01-01-abcd").exists()

    def test_escolher_a_mesma_e_ela_falhar_nao_tira_a_marca(self, escolhido):
        assert _roda(escolhido, "escolher", self.pasta)[0] == 0
        assert _roda(escolhido, "desfazer")[0] == 0
        assert _escolhida(escolhido) == str(self.pasta)
        assert copias_fora.situacao(str(self.pasta)) == "ok"

    def test_parar_de_usar_deixa_o_que_ja_foi(self, escolhido):
        codigo, saida = _roda(escolhido, "esquecer")
        assert codigo == 0 and "continua la" in saida
        assert _arquivos(escolhido) == [] and copias_fora.situacao(str(self.pasta)) == "ok"

    @pytest.mark.parametrize("jobs,codigo", [(1, 0), (0, 1)])
    def test_pergunta_ao_motor_se_ha_video(self, escolhido, jobs, codigo):
        class Motor(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                corpo = json.dumps({"status": "ok", "jobs_ativos": jobs}).encode()
                self.send_response(200 if self.path == "/health" else 404)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo)

            def log_message(self, *a):
                pass
        servidor = http.server.HTTPServer(("127.0.0.1", 0), Motor)
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        try:
            endereco = f"http://127.0.0.1:{servidor.server_port}"
            assert _roda(escolhido, "ocupado", None, "-Motor", endereco)[0] == codigo
        finally:
            servidor.shutdown()
            servidor.server_close()
        assert _roda(escolhido, "ocupado", None, "-Motor", endereco)[0] == 1, "motor desligado"

    def test_o_compose_monta_a_pasta(self, escolhido):
        """Com o compose de verdade, quando a maquina tem um."""
        comando = next((c for c in (["docker", "compose"], ["docker-compose"])
                        if shutil.which(c[0]) and subprocess.run(
                            [*c, "version"], capture_output=True).returncode == 0), None)
        if comando is None:
            pytest.skip("sem docker compose nesta maquina")
        area = escolhido / "data" / "backup"

        def _config(*mais):
            arquivos = [os.path.join(RAIZ, "docker-compose.yml"),
                        os.path.join(RAIZ, "docker-compose.gpu.yml"), *mais]
            r = subprocess.run(
                [*comando, *(p for a in arquivos for p in ("-f", str(a))), "config",
                 "--format", "json"], capture_output=True, text=True, encoding="utf-8")
            assert r.returncode == 0, r.stderr
            # O `config` devolve um compose: cada cifrao sai dobrado de novo.
            return json.loads(r.stdout.replace("$$", "$"))["services"]["backend"]
        com = _config(area / "docker.yml")
        (montada,) = [v for v in com["volumes"] if v["target"].startswith("/fora")]
        assert montada["target"] == f"/fora/{copias_fora.NOSSA_PASTA}"
        assert montada["source"] == str(self.pasta / copias_fora.NOSSA_PASTA)
        # O compose novo cala o valor que ja e o padrao dele.
        assert montada["type"] == "bind" and montada["bind"].get("create_host_path", True)
        assert com["environment"]["BACKUP_FORA_NO_WINDOWS"] == str(self.pasta)
        assert com["environment"]["WHISPER_DEVICE"] == "cuda", "a placa ficou"
        sem = _config(area / "docker-sem-a-pasta.yml")
        assert sem["environment"]["BACKUP_FORA"] == "/fora"
        assert not [v for v in sem["volumes"] if v["target"].startswith("/fora")]


# --------------------------------------------------------------------------- #
# Os .bat, no Windows, com um Docker que so anota
# --------------------------------------------------------------------------- #

_FALSO = r"""
using System; using System.IO;
class Falso {
  static string V(string nome) { return Environment.GetEnvironmentVariable(nome) ?? ""; }
  static int Main(string[] a) {
    if (AppDomain.CurrentDomain.FriendlyName.StartsWith("nvidia"))
      return V("FALSO_PLACA") == "1" ? 0 : 1;
    string linha = string.Join(" ", a), arquivos = V("COMPOSE_FILE");
    File.AppendAllText(V("FALSO_LOG"), linha + "|" + arquivos + "\n");
    if (linha.StartsWith("compose up"))
      foreach (string r in V("FALSO_RECUSA").Split(','))
        if (r != "" && arquivos.Contains(r)) return 1;
    return linha.StartsWith("compose exec") && V("FALSO_EXEC") != "" ? 1 : 0;
  }
}
"""


@pytest.fixture(scope="module")
def falsos(tmp_path_factory):
    pasta = tmp_path_factory.mktemp("falsos")
    (pasta / "falso.cs").write_text(_FALSO)
    r = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "Add-Type -TypeDefinition (Get-Content -Raw falso.cs) -OutputAssembly docker.exe "
         "-OutputType ConsoleApplication"], cwd=pasta, capture_output=True, text=True)
    assert (pasta / "docker.exe").exists(), r.stdout + r.stderr
    shutil.copyfile(pasta / "docker.exe", pasta / "nvidia-smi.exe")
    return pasta


@so_no_windows
class TestNoWindows:

    @pytest.fixture
    def maquina(self, falsos, tmp_path):
        raiz = tmp_path / "O meu projeto"
        shutil.copytree(ATALHOS, raiz / "atalhos")
        (raiz / "data").mkdir()
        # O navegador do computador que testa nao abre.
        atalho = raiz / "atalhos" / "backup.bat"
        texto = atalho.read_text(encoding="utf-8")
        assert 'start "" "http' in texto
        atalho.write_text(texto.replace('start "" "http', 'echo ABRIU "http'), encoding="utf-8")
        nuvem = tmp_path / "João" / "OneDrive"
        nuvem.mkdir(parents=True)

        class Maquina:
            pasta = nuvem

            def roda(self, atalho, *argumentos, digita="", placa="1", **falso):
                log = tmp_path / "docker.log"
                log.write_text("")
                ambiente = {**os.environ, "FALSO_LOG": str(log), "FALSO_PLACA": placa,
                            "PATH": f"{falsos};{os.environ['PATH']}",
                            **{f"FALSO_{k.upper()}": v for k, v in falso.items()}}
                # A linha pronta, e nao uma lista: com `/s` o cmd tira so as aspas de fora.
                linha = " ".join(f'"{a}"' for a in (raiz / "atalhos" / atalho, *argumentos))
                r = subprocess.run(f'cmd /s /c "{linha}"', capture_output=True,
                                   input=digita.encode(), env=ambiente, timeout=180)
                self.saida = (r.stdout + r.stderr).decode("utf-8", "replace")
                self.codigo = r.returncode
                self.pedidos = [l.split("|") for l in log.read_text("utf-8").splitlines()]
                return [[os.path.basename(a) for a in arquivos.split(";")]
                        for pedido, arquivos in self.pedidos if pedido.startswith("compose up")]
        return Maquina()

    BASE, PLACA = "docker-compose.yml", "docker-compose.gpu.yml"
    COM, SEM = "docker.yml", "docker-sem-a-pasta.yml"

    def test_quem_nunca_escolheu_pasta_sobe_como_sempre(self, maquina):
        """Um arquivo a mais recriaria o backend de todo mundo na atualizacao."""
        assert maquina.roda("subir.bat") == [[self.BASE, self.PLACA]]
        assert maquina.roda("subir.bat", placa="0") == [[self.BASE]]

    def test_escolher_monta_confere_e_abre_o_painel(self, maquina):
        assert maquina.roda("backup.bat", maquina.pasta) == [[self.BASE, self.PLACA, self.COM]]
        assert maquina.codigo == 0 and "ABRIU" in maquina.saida, maquina.saida
        confere = [p for p, _ in maquina.pedidos if "copias_fora.py" in p]
        assert confere == ["compose exec -T backend python copias_fora.py"]
        assert copias_fora.situacao(str(maquina.pasta)) == "ok"
        # Dali em diante, toda subida leva a pasta.
        assert maquina.roda("subir.bat") == [[self.BASE, self.PLACA, self.COM]]
        assert maquina.roda("subir.bat", placa="0") == [[self.BASE, self.COM]]
        # E com ela fora do lugar o motor sobe do mesmo jeito.
        os.rename(maquina.pasta, str(maquina.pasta) + "-antiga")
        assert maquina.roda("subir.bat") == [[self.BASE, self.PLACA, self.SEM]]
        assert "nao esta la" in maquina.saida and maquina.codigo == 0

    def test_a_pasta_que_o_docker_nao_ve_e_desfeita(self, maquina):
        assert maquina.roda("backup.bat", maquina.pasta, exec="nao") == [
            [self.BASE, self.PLACA, self.COM], [self.BASE, self.PLACA]]
        assert maquina.codigo == 1 and "nao chegou nessa pasta" in maquina.saida
        assert os.listdir(maquina.pasta) == []

    def test_o_docker_recusa_a_pasta_mas_o_motor_sobe(self, maquina):
        maquina.roda("backup.bat", maquina.pasta)
        subidas = maquina.roda("subir.bat", recusa="\\docker.yml")
        assert subidas == [[self.BASE, self.PLACA, self.COM], [self.BASE, self.PLACA, self.SEM]]
        assert maquina.codigo == 0, maquina.saida

    def test_o_docker_recusa_a_placa_e_a_pasta_fica(self, maquina):
        maquina.roda("backup.bat", maquina.pasta)
        subidas = maquina.roda("subir.bat", recusa=self.PLACA)
        assert subidas[-1] == [self.BASE, self.COM] and len(subidas) == 3

    def test_o_docker_recusa_as_duas(self, maquina):
        maquina.roda("backup.bat", maquina.pasta)
        subidas = maquina.roda("subir.bat", recusa=f"{self.PLACA},\\docker.yml")
        assert subidas[-1] == [self.BASE, self.SEM] and maquina.codigo == 0

    def test_o_docker_recusa_tudo_e_o_atalho_diz(self, maquina):
        """Sem a pasta do backup, as tentativas sao as de antes: duas."""
        assert len(maquina.roda("subir.bat", recusa=self.BASE)) == 2
        assert maquina.codigo == 1 and "Nao subiu" in maquina.saida

    def test_parar_de_usar(self, maquina):
        maquina.roda("backup.bat", maquina.pasta)
        assert maquina.roda("backup.bat", digita="N") == [] and maquina.codigo == 0
        assert maquina.roda("backup.bat", digita="P") == [[self.BASE, self.PLACA]]
        assert maquina.codigo == 0 and copias_fora.situacao(str(maquina.pasta)) == "ok"
