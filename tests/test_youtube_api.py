"""Driver `youtube-api`, contador de quota e cofre (Fase 3, bloco 3.4; cota
nova na etapa 7.3).

O numero de hoje: **100 `videos.insert` por dia, numa cota so do envio**, e
10.000 unidades para as outras chamadas (desde jun-2026; antes, 1.600 das
10.000 por envio, 6 por dia). O contador existe para que o envio que nao cabe
CAIA NA FILA MANUAL em vez de virar um job vermelho -- que e o oposto do que a
cascata da secao 6 promete.

A parte de rede deste driver nao tem como ser exercitada aqui, e por isso ela
esta isolada em tres funcoes pequenas. O que da para testar -- o que decide -- e
o que estes testes cobrem: quota, credencial, o corpo do `videos.insert` e a
traducao dos erros.
"""
import json
import os
from datetime import datetime, timezone

import pytest

import publishers
import vault
from publishers import (Account, PostMeta, PublishOptions, PublisherError,
                        QuotaEsgotada, RenderedClip, quota)
from publishers.youtube_api import (YouTubeApiPublisher, corpo_do_video,
                                    erro_da_resposta, privacidade, ref_de)


@pytest.fixture(autouse=True)
def ambiente(tmp_path, monkeypatch):
    for nome in list(os.environ):
        if nome.startswith("YOUTUBE_"):
            monkeypatch.delenv(nome, raising=False)
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "saida"))
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "dados"))
    yield


@pytest.fixture()
def credenciado(monkeypatch):
    monkeypatch.setenv("YOUTUBE_CLIENT_ID", "id-de-cliente")
    monkeypatch.setenv("YOUTUBE_CLIENT_SECRET", "segredo-de-cliente")
    monkeypatch.setenv("YOUTUBE_REFRESH_TOKEN", "token-de-renovacao")
    yield


def conta(**kw):
    base = dict(id="acc", platform="youtube", handle="canal")
    base.update(kw)
    return Account(**base)


# --------------------------------------------------------------------------- #
# Quota
# --------------------------------------------------------------------------- #

class TestQuota:

    def test_o_numero_de_hoje(self):
        """Congelado de proposito: a regra do YouTube ja mudou duas vezes, e
        o 6 antigo ficou no codigo meses depois de deixar de valer. Se mudar
        de novo, este teste obriga a mudanca a ser uma decisao."""
        assert quota.UPLOADS_POR_DIA_PADRAO == 100
        assert quota.uploads_por_dia() == 100
        assert quota.TETO_PADRAO == 10000

    def test_o_envio_nao_gasta_as_unidades(self):
        """Desde jun-2026 o envio mora na cota dele. Debitar unidades por
        envio, como antes, faria o coletor de metricas achar que o dia acabou."""
        for _ in range(3):
            quota.registrar_upload()
        assert quota.uploads_hoje() == 3
        assert quota.usadas() == 0
        assert quota.restante() == quota.TETO_PADRAO

    def test_o_envio_que_passa_do_teto_nao_cabe(self, monkeypatch):
        monkeypatch.setenv("YOUTUBE_UPLOADS_DAILY", "3")
        for _ in range(3):
            assert quota.cabe()
            quota.registrar_upload()
        assert quota.cabe() is False
        assert quota.estado()["uploads_hoje"] == 3

    def test_o_centesimo_primeiro_nao_cabe(self):
        for _ in range(100):
            quota.registrar_upload()
        assert quota.cabe() is False
        assert quota.uploads_restantes() == 0

    def test_as_outras_chamadas_saem_das_unidades(self):
        assert quota.registrar_unidades(1) == quota.TETO_PADRAO - 1
        assert quota.usadas() == 1
        assert quota.uploads_hoje() == 0
        assert quota.cabe_unidades(quota.TETO_PADRAO - 1)
        assert not quota.cabe_unidades(quota.TETO_PADRAO)

    def test_aumento_de_cota_muda_os_tetos(self, monkeypatch):
        monkeypatch.setenv("YOUTUBE_UPLOADS_DAILY", "250")
        monkeypatch.setenv("YOUTUBE_QUOTA_DAILY", "50000")
        assert quota.uploads_por_dia() == 250
        assert quota.teto_diario() == 50000

    @pytest.mark.parametrize("variavel", ["YOUTUBE_UPLOADS_DAILY", "YOUTUBE_QUOTA_DAILY"])
    def test_teto_invalido_cai_no_padrao(self, monkeypatch, variavel):
        for valor in ("zero", "-5", "0", ""):
            monkeypatch.setenv(variavel, valor)
            assert quota.uploads_por_dia() == quota.UPLOADS_POR_DIA_PADRAO
            assert quota.teto_diario() == quota.TETO_PADRAO

    def test_o_dia_e_o_do_pacifico_e_nao_o_nosso(self):
        """A quota zera a meia-noite no Pacifico. Contar em UTC daria 7-8 horas
        por dia em que o contador e a API discordam."""
        # 06:00 UTC de 16-set ainda e dia 15 no Pacifico.
        manha_utc = datetime(2026, 9, 16, 6, 0, tzinfo=timezone.utc)
        assert quota.dia_do_youtube(manha_utc) == "2026-09-15"
        assert quota.dia_do_youtube(
            datetime(2026, 9, 16, 20, 0, tzinfo=timezone.utc)) == "2026-09-16"

    def test_o_contador_zera_na_virada(self, monkeypatch):
        quota.registrar_upload()
        quota.registrar_unidades(7)
        assert quota.uploads_hoje() == 1 and quota.usadas() == 7
        monkeypatch.setattr(quota, "dia_do_youtube", lambda agora=None: "2099-01-01")
        assert quota.uploads_hoje() == 0 and quota.usadas() == 0

    def test_o_arquivo_de_antes_continua_lido(self):
        """O arquivo de quem usava a cota antiga tem as duas contagens; so o
        significado das unidades mudou."""
        os.makedirs(os.environ["OUTPUT_DIR"], exist_ok=True)
        with open(os.path.join(os.environ["OUTPUT_DIR"], quota.ARQUIVO), "w") as fh:
            json.dump({"dia": quota.dia_do_youtube(), "unidades": 3200, "uploads": 2}, fh)
        assert quota.uploads_hoje() == 2
        assert quota.uploads_restantes() == 98

    def test_arquivo_corrompido_nao_derruba(self):
        os.makedirs(os.environ["OUTPUT_DIR"], exist_ok=True)
        with open(os.path.join(os.environ["OUTPUT_DIR"], quota.ARQUIVO), "w") as fh:
            fh.write("{isso nao e json")
        assert quota.usadas() == 0
        assert quota.cabe() is True

    def test_disco_somente_leitura_nao_derruba(self, monkeypatch):
        """O contador e melhor-esforco, como o orcamento de LLM: nunca quebra
        o que estava funcionando."""
        monkeypatch.setattr(quota, "_gravar", lambda dados: None)
        assert quota.registrar_upload() >= 0
        assert quota.registrar_unidades(1) >= 0

    def test_estado_explica_por_que_caiu_na_fila(self, monkeypatch):
        monkeypatch.setenv("YOUTUBE_UPLOADS_DAILY", "2")
        for _ in range(2):
            quota.registrar_upload()
        quota.registrar_unidades(5)
        estado = quota.estado()
        assert estado["cabe_mais_um"] is False
        assert estado["uploads_hoje"] == 2
        assert estado["uploads_restantes"] == 0
        assert estado["restante"] == quota.TETO_PADRAO - 5


# --------------------------------------------------------------------------- #
# Cofre
# --------------------------------------------------------------------------- #

class TestCofre:

    def test_o_endereco_do_schema_e_o_que_ele_le(self):
        import db_models
        ref = db_models.vault_ref("local", "youtube", "canal-principal")
        assert vault.partes(ref) == ("local", "youtube", "canal-principal")

    @pytest.mark.parametrize("ref", [
        "", None, "youtube/canal", "vault://local/youtube",
        "vault://local/youtube/canal/extra", "vault://nuvem/youtube/canal",
        "vault://local//canal",
    ])
    def test_endereco_invalido_e_recusado(self, ref):
        with pytest.raises(vault.VaultError):
            vault.partes(ref)

    def test_env_da_conta_padrao(self, credenciado):
        segredo = vault.resolve("vault://env/youtube/canal", vault.CAMPOS)
        assert segredo["client_id"] == "id-de-cliente"

    def test_env_com_handle_vence_o_generico(self, credenciado, monkeypatch):
        monkeypatch.setenv("YOUTUBE_CANAL_CLIENT_ID", "id-do-canal")
        segredo = vault.resolve("vault://env/youtube/canal")
        assert segredo["client_id"] == "id-do-canal"

    @pytest.mark.skipif(os.name == "nt", reason="o Windows nao tem bits de permissao POSIX; "
                        "la o arquivo mora em %LOCALAPPDATA%, que ja e so do usuario")
    def test_arquivo_local_nasce_com_0600(self):
        """Um segredo legivel por todo mundo no container e um segredo."""
        caminho = vault.gravar("vault://local/youtube/canal",
                               {"refresh_token": "abc"})
        assert oct(os.stat(caminho).st_mode & 0o777) == "0o600"
        assert vault.resolve("vault://local/youtube/canal")["refresh_token"] == "abc"

    def test_backend_env_nao_e_gravavel(self):
        """Escrever variavel de ambiente de dentro do processo nao sobrevive ao
        restart, e mexer no `.env` de quem o mantem e pior que nao gravar."""
        with pytest.raises(vault.VaultError):
            vault.gravar("vault://env/youtube/canal", {"refresh_token": "a"})

    def test_a_falta_e_dita_por_nome_de_campo(self):
        vault.gravar("vault://local/youtube/canal", {"client_id": "so-esse"})
        with pytest.raises(vault.VaultError) as e:
            vault.resolve("vault://local/youtube/canal", vault.CAMPOS)
        assert "client_secret" in str(e.value)
        assert "refresh_token" in str(e.value)

    def test_nenhuma_mensagem_carrega_o_segredo(self, credenciado):
        """Um token no log de um job e um token vazado: o log aparece no painel
        e vai para o WhatsApp quando alguem pede ajuda."""
        vault.gravar("vault://local/youtube/outro", {"client_id": "id-de-cliente"})
        mensagens = []
        for ref in ("vault://local/youtube/outro", "vault://nuvem/x/y", "",
                    "vault://local/youtube/nao-existe"):
            try:
                vault.resolve(ref, vault.CAMPOS)
            except vault.VaultError as e:
                mensagens.append(str(e))
        juntas = " ".join(mensagens)
        for segredo in ("id-de-cliente", "segredo-de-cliente", "token-de-renovacao"):
            assert segredo not in juntas

    @pytest.mark.parametrize("ref", [
        "vault://local/../canal",
        "vault://local/./canal",
        "vault://local/youtube/..",
        "vault://local/youtube/.",
        "vault://local/....../canal",
    ])
    def test_nenhum_endereco_escreve_fora_da_pasta_do_cofre(self, ref):
        """O endereco vem do corpo de `POST /api/contas`.

        `vault://local/../canal` dava `<DATA_DIR>/vault/../canal.json` -- um
        arquivo FORA do cofre, escolhido por quem mandou a requisicao. Nenhuma
        plataforma nem handle de verdade precisa de ponto-ponto.
        """
        _, plataforma, handle = vault.partes(ref)
        caminho = os.path.abspath(vault.caminho_local(plataforma, handle))
        raiz = os.path.abspath(os.path.join(os.environ["DATA_DIR"], "vault"))
        assert caminho.startswith(raiz + os.sep)

    def test_endereco_com_barra_a_mais_e_recusado_antes(self):
        """Duas barras extras nao viram nome sanitizado: nao sao um endereco."""
        with pytest.raises(vault.VaultError):
            vault.partes("vault://local/youtube/../../x")

    def test_o_nome_util_sobrevive_a_limpeza(self):
        """A defesa nao pode estragar o caso normal."""
        assert vault.caminho_local("youtube", "canal-principal").endswith(
            os.path.join("youtube", "canal-principal.json"))

    def test_existe_nao_levanta(self):
        assert vault.existe(None) is False
        assert vault.existe("lixo") is False
        assert vault.existe("vault://env/youtube/canal", vault.CAMPOS) is False

    def test_arquivo_ilegivel_e_ausencia_e_nao_erro(self, tmp_path):
        caminho = vault.caminho_local("youtube", "canal")
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        with open(caminho, "w") as fh:
            fh.write("[1,2,3]")
        assert vault.resolve("vault://local/youtube/canal") == {}


# --------------------------------------------------------------------------- #
# O corpo do videos.insert
# --------------------------------------------------------------------------- #

class TestCorpoDoVideo:

    def test_privacidade_desconhecida_cai_no_mais_fechado(self):
        """Um erro de digitacao num campo de visibilidade nao pode ser o que
        publica um corte para o mundo."""
        assert privacidade("publico") == "private"
        assert privacidade("") == "private"
        assert privacidade(None) == "private"
        assert privacidade("PUBLIC") == "public"
        assert privacidade("unlisted") == "unlisted"

    def test_titulo_perde_as_setas(self):
        """A API recusa `<` e `>`, e a recusa vem DEPOIS do upload: um envio
        da cota do dia gasto porque um hook trazia uma seta."""
        corpo = corpo_do_video(PostMeta(title="Olha isso <aqui>"),
                               PublishOptions())
        assert corpo["snippet"]["title"] == "Olha isso aqui"

    def test_titulo_cabe_em_100_chars(self):
        corpo = corpo_do_video(PostMeta(title="a" * 200), PublishOptions())
        assert len(corpo["snippet"]["title"]) == 100

    def test_titulo_vazio_ainda_e_valido(self):
        """A API recusa video sem titulo, e um corte sem titulo ainda e um
        corte."""
        assert corpo_do_video(PostMeta(), PublishOptions())["snippet"]["title"] == "Corte"

    def test_descricao_cabe_em_5000(self):
        meta = PostMeta(descriptions={"youtube": "x" * 9000})
        corpo = corpo_do_video(meta, PublishOptions())
        assert len(corpo["snippet"]["description"]) == 5000

    def test_hashtags_viram_tags_sem_cerquilha(self):
        meta = PostMeta(hashtags=("#corte", "shorts", "  ", "#viral"))
        assert corpo_do_video(meta, PublishOptions())["snippet"]["tags"] == \
            ["corte", "shorts", "viral"]

    def test_tags_respeitam_o_teto_de_500_chars(self):
        """O teto e da soma, e estourar faz a API recusar o video inteiro."""
        meta = PostMeta(hashtags=tuple(f"tag{'x' * 40}{i}" for i in range(30)))
        tags = corpo_do_video(meta, PublishOptions())["snippet"]["tags"]
        assert sum(len(t) for t in tags) <= 500
        assert len(tags) < 30

    def test_declara_que_nao_e_para_criancas(self):
        """Deixar o campo fora faz a API assumir o pior."""
        corpo = corpo_do_video(PostMeta(), PublishOptions())
        assert corpo["status"]["selfDeclaredMadeForKids"] is False

    def test_agendamento_so_em_video_privado(self):
        """`publishAt` num video ja publico e erro 400."""
        quando = "2026-09-20T12:00:00Z"
        privado = corpo_do_video(PostMeta(),
                                 PublishOptions(visibility="private",
                                                scheduled_at=quando))
        publico = corpo_do_video(PostMeta(),
                                 PublishOptions(visibility="public",
                                                scheduled_at=quando))
        assert privado["status"]["publishAt"] == quando
        assert "publishAt" not in publico["status"]

    def test_idioma_entra_quando_conhecido(self):
        corpo = corpo_do_video(PostMeta(language="pt"), PublishOptions())
        assert corpo["snippet"]["defaultLanguage"] == "pt"
        assert "defaultLanguage" not in corpo_do_video(PostMeta(),
                                                       PublishOptions())["snippet"]

    def test_categoria_configuravel(self, monkeypatch):
        assert corpo_do_video(PostMeta(), PublishOptions())["snippet"]["categoryId"] == "22"
        monkeypatch.setenv("YOUTUBE_CATEGORY_ID", "28")
        assert corpo_do_video(PostMeta(), PublishOptions())["snippet"]["categoryId"] == "28"


class TestTraducaoDeErro:

    @pytest.mark.parametrize("razao", ["quotaExceeded", "dailyLimitExceeded",
                                       "rateLimitExceeded"])
    def test_quota_vira_quota_esgotada(self, razao):
        """Quota estourada nao e falha do corte: e o sinal de que os proximos
        vao para a fila manual."""
        corpo = json.dumps({"error": {"message": "sem quota",
                                      "errors": [{"reason": razao}]}})
        assert isinstance(erro_da_resposta(403, corpo), QuotaEsgotada)

    def test_outro_erro_e_erro_de_driver(self):
        corpo = json.dumps({"error": {"message": "titulo invalido",
                                      "errors": [{"reason": "invalidTitle"}]}})
        erro = erro_da_resposta(400, corpo)
        assert isinstance(erro, PublisherError)
        assert not isinstance(erro, QuotaEsgotada)
        assert "titulo invalido" in str(erro)

    def test_resposta_que_nao_e_json_nao_derruba(self):
        erro = erro_da_resposta(502, "<html>Bad Gateway</html>")
        assert isinstance(erro, PublisherError)
        assert "502" in str(erro)

    def test_resposta_vazia(self):
        assert isinstance(erro_da_resposta(500, ""), PublisherError)


# --------------------------------------------------------------------------- #
# O driver na cascata
# --------------------------------------------------------------------------- #

class TestDriverNaCascata:

    def test_a_ordem_e_a_da_secao_6(self):
        ids = publishers.driver_ids()
        assert ids.index("youtube-api") < ids.index("aggregator") < ids.index("manual")

    def test_sem_credencial_cai_na_fila_manual(self):
        assert publishers.resolve("youtube", conta()).id == "manual"

    def test_com_credencial_e_quota_ele_atende(self, credenciado):
        assert publishers.resolve("youtube", conta()).id == "youtube-api"

    def test_quota_acabada_devolve_o_corte_para_a_fila(self, credenciado):
        """O comportamento inteiro do bloco em uma linha: o 7o upload do dia
        cai na fila manual em vez de virar um job vermelho."""
        for _ in range(quota.uploads_por_dia()):
            quota.registrar_upload()
        assert publishers.resolve("youtube", conta()).id == "manual"

    def test_a_conta_pode_pedir_a_fila_manual(self, credenciado):
        assert publishers.resolve(
            "youtube", conta(driver_pref="manual")).id == "manual"

    def test_custo_em_envios_da_cota(self):
        """Na cota do envio a unidade e a chamada: tres cortes, tres envios."""
        custo = YouTubeApiPublisher().cost(3)
        assert custo.quota_units == 3
        assert custo.usd == 0.0
        assert custo.risk_score == 0.0

    def test_e_de_risco_zero_como_o_manual(self):
        """"Seu canal do YouTube" -- e a API oficial, com o token do dono."""
        assert publishers.entra_na_cascata(YouTubeApiPublisher()) is True

    def test_capability_diz_por_que_nao_atende(self, credenciado):
        driver = YouTubeApiPublisher()
        assert driver.capability(conta()) == "public"
        for _ in range(quota.uploads_por_dia()):
            quota.registrar_upload()
        assert driver.capability(conta()) == "none"

    def test_app_nao_verificado_e_private_only(self, credenciado, monkeypatch):
        monkeypatch.setenv("YOUTUBE_APP_UNVERIFIED", "1")
        assert YouTubeApiPublisher().capability(conta()) == "private_only"

    def test_outra_plataforma_nao_e_com_ele(self, credenciado):
        assert YouTubeApiPublisher().capability(
            conta(platform="tiktok")) == "none"

    def test_ref_padrao_quando_a_conta_nao_tem(self):
        assert ref_de(conta()) == "vault://env/youtube/canal"
        assert ref_de(conta(credentials_ref="vault://local/youtube/x")) == \
            "vault://local/youtube/x"


class TestPublish:

    def test_arquivo_ausente_e_falha_e_nao_excecao(self, credenciado, tmp_path):
        r = YouTubeApiPublisher().publish(
            RenderedClip(path=str(tmp_path / "nao-existe.mp4"), job_id="j", index=0),
            PostMeta(), PublishOptions(), conta())
        assert r.ok is False and r.status == "failed"

    def test_sem_quota_levanta_quota_esgotada(self, credenciado, tmp_path):
        arquivo = tmp_path / "c.mp4"
        arquivo.write_bytes(b"x")
        for _ in range(quota.uploads_por_dia()):
            quota.registrar_upload()
        with pytest.raises(QuotaEsgotada) as e:
            YouTubeApiPublisher().publish(
                RenderedClip(path=str(arquivo), job_id="j", index=0),
                PostMeta(), PublishOptions(), conta())
        assert "fila manual" in str(e.value)

    def test_dry_run_nao_gasta_quota_nem_toca_a_rede(self, credenciado, tmp_path):
        arquivo = tmp_path / "c.mp4"
        arquivo.write_bytes(b"x")
        r = YouTubeApiPublisher().publish(
            RenderedClip(path=str(arquivo), job_id="j", index=0),
            PostMeta(title="T"), PublishOptions(dry_run=True), conta())
        assert r.ok is True
        assert quota.uploads_hoje() == 0
        assert '"title": "T"' in r.detail

    def test_debita_a_quota_antes_de_chamar(self, credenciado, tmp_path,
                                            monkeypatch):
        """O YouTube cobra quando aceita a requisicao: um upload que morre no
        meio ja gastou o envio. Contar so no sucesso deixaria o contador abaixo
        da verdade justamente no dia ruim."""
        from publishers import youtube_api

        arquivo = tmp_path / "c.mp4"
        arquivo.write_bytes(b"x" * 10)

        def explode(*a, **kw):
            raise PublisherError("a rede caiu no meio")

        monkeypatch.setattr(youtube_api, "_token_de_acesso", lambda s: "tok")
        monkeypatch.setattr(youtube_api, "_abrir_sessao", explode)
        with pytest.raises(PublisherError):
            YouTubeApiPublisher().publish(
                RenderedClip(path=str(arquivo), job_id="j", index=0),
                PostMeta(title="T"), PublishOptions(), conta())
        assert quota.uploads_hoje() == 1

    def test_a_conexao_vencida_nao_gasta_envio_e_marca_a_conta(
            self, credenciado, tmp_path, monkeypatch):
        """O token vem do Google, nao do YouTube: pedir um nao gasta cota. Por
        isso o pedido vem ANTES do debito -- e a conexao que o Google recusou
        (`invalid_grant`) fica marcada, e a conta vai para a fila manual ate
        conectar de novo (7.11)."""
        from publishers import youtube_api

        arquivo = tmp_path / "c.mp4"
        arquivo.write_bytes(b"x" * 10)

        class Resposta:
            status_code = 400
            text = '{"error": "invalid_grant", "error_description": "Token has been expired or revoked."}'

        monkeypatch.setattr("httpx.post", lambda *a, **kw: Resposta())
        publicador = YouTubeApiPublisher()
        assert publicador.disponivel(conta()) is True
        with pytest.raises(publishers.ConexaoVencida) as erro:
            publicador.publish(RenderedClip(path=str(arquivo), job_id="j", index=0),
                               PostMeta(title="T"), PublishOptions(), conta())
        assert erro.value.nada_enviado is True
        assert quota.uploads_hoje() == 0
        assert publicador.disponivel(conta()) is False
        assert publicador.capability(conta()) == "none"
        # E a cascata leva a conta para a fila manual.
        assert publishers.resolve("youtube", conta()).id == "manual"

    def test_outro_erro_do_token_nao_marca_a_conta(self, credenciado, tmp_path, monkeypatch):
        """So o `invalid_grant` diz que a conexao acabou. Um 500 do Google e o
        Google fora do ar: a conta continua conectada."""
        from publishers import youtube_api

        arquivo = tmp_path / "c.mp4"
        arquivo.write_bytes(b"x" * 10)

        class Resposta:
            status_code = 500
            text = '{"error": "internal_failure"}'

        monkeypatch.setattr("httpx.post", lambda *a, **kw: Resposta())
        with pytest.raises(PublisherError) as erro:
            YouTubeApiPublisher().publish(
                RenderedClip(path=str(arquivo), job_id="j", index=0),
                PostMeta(title="T"), PublishOptions(), conta())
        assert not isinstance(erro.value, publishers.ConexaoVencida)
        assert YouTubeApiPublisher().disponivel(conta()) is True

    def test_conectar_de_novo_tira_a_marca(self, tmp_path, monkeypatch):
        """No cofre local a marca e um campo do arquivo; conectar de novo grava
        a credencial inteira por cima, e a marca vai junto."""
        import vault
        monkeypatch.setenv("DATA_DIR", str(tmp_path / "dados"))
        ref = "vault://local/youtube/canal"
        segredo = {"client_id": "c", "client_secret": "s", "refresh_token": "r1"}
        vault.gravar(ref, segredo)
        publishers.marcar_vencida(ref, segredo)
        assert publishers.vencida(ref) is True
        vault.gravar(ref, {**segredo, "refresh_token": "r2"})
        assert publishers.vencida(ref) is False

    def test_no_cofre_env_a_marca_e_da_credencial_e_nao_do_endereco(self, monkeypatch):
        """O cofre `env` e somente leitura: a marca fica na memoria, presa ao
        token. Trocar o token no `.env` (e reiniciar) tira a marca."""
        ref = "vault://env/youtube/canal"
        velho = {"refresh_token": "velho"}
        publishers.marcar_vencida(ref, velho)
        assert publishers.vencida(ref, velho) is True
        assert publishers.vencida(ref, {"refresh_token": "novo"}) is False

    def test_conectar_de_novo_no_meio_da_recusa_nao_perde_a_conexao(
            self, tmp_path, monkeypatch):
        """A recusa chega segundos depois de o segredo ser lido. Se nesse meio a
        pessoa conectou de novo, a marca nao vale para a credencial nova -- e a
        velha nao e gravada por cima dela."""
        import vault
        monkeypatch.setenv("DATA_DIR", str(tmp_path / "dados"))
        monkeypatch.setattr("publishers.base._VENCIDAS", {})
        ref = "vault://local/youtube/canal"
        velho = {"client_id": "c", "client_secret": "s", "refresh_token": "r1"}
        vault.gravar(ref, velho)
        novo = {**velho, "refresh_token": "r2"}
        vault.gravar(ref, novo)
        publishers.marcar_vencida(ref, velho)
        assert vault.resolve(ref) == novo
        assert publishers.vencida(ref) is False

    def test_desconectar_no_meio_da_recusa_nao_ressuscita_a_credencial(
            self, tmp_path, monkeypatch):
        import vault
        monkeypatch.setenv("DATA_DIR", str(tmp_path / "dados"))
        monkeypatch.setattr("publishers.base._VENCIDAS", {})
        ref = "vault://local/youtube/canal"
        velho = {"client_id": "c", "client_secret": "s", "refresh_token": "r1"}
        vault.gravar(ref, velho)
        vault.apagar(ref)
        publishers.marcar_vencida(ref, velho)
        assert vault.resolve(ref) == {}
        assert publishers.vencida(ref) is False

    def test_caminho_feliz_com_a_rede_dublada(self, credenciado, tmp_path,
                                              monkeypatch):
        from publishers import youtube_api

        arquivo = tmp_path / "c.mp4"
        arquivo.write_bytes(b"x" * 10)
        monkeypatch.setattr(youtube_api, "_token_de_acesso", lambda s: "tok")
        monkeypatch.setattr(youtube_api, "_abrir_sessao",
                            lambda t, c, n: "https://upload/sessao")
        monkeypatch.setattr(youtube_api, "_enviar_arquivo", lambda d, c: {
            "id": "VIDEOID123", "status": {"privacyStatus": "private"}})
        r = YouTubeApiPublisher().publish(
            RenderedClip(path=str(arquivo), job_id="j", index=0),
            PostMeta(title="T"), PublishOptions(visibility="private"), conta())
        assert r.ok is True
        assert r.status == "published"
        assert r.remote_id == "VIDEOID123"
        assert r.url == "https://www.youtube.com/watch?v=VIDEOID123"
        assert "restam 99 envio(s) hoje" in r.detail

    def test_avisa_quando_o_youtube_rebaixa_a_privacidade(self, credenciado,
                                                          tmp_path, monkeypatch):
        """Pedir `public` e receber `private` e a diferenca entre "publiquei" e
        "subiu, mas ninguem ve"."""
        from publishers import youtube_api

        arquivo = tmp_path / "c.mp4"
        arquivo.write_bytes(b"x" * 10)
        monkeypatch.setattr(youtube_api, "_token_de_acesso", lambda s: "tok")
        monkeypatch.setattr(youtube_api, "_abrir_sessao", lambda t, c, n: "u")
        monkeypatch.setattr(youtube_api, "_enviar_arquivo", lambda d, c: {
            "id": "V", "status": {"privacyStatus": "private"}})
        r = YouTubeApiPublisher().publish(
            RenderedClip(path=str(arquivo), job_id="j", index=0),
            PostMeta(title="T"), PublishOptions(visibility="public"), conta())
        assert "pedimos public" in r.detail
        assert "verificado" in r.detail

    def test_status_devolvido_cabe_no_check_do_banco(self, credenciado,
                                                     tmp_path, monkeypatch):
        import db_models
        from publishers import youtube_api

        arquivo = tmp_path / "c.mp4"
        arquivo.write_bytes(b"x")
        monkeypatch.setattr(youtube_api, "_token_de_acesso", lambda s: "tok")
        monkeypatch.setattr(youtube_api, "_abrir_sessao", lambda t, c, n: "u")
        monkeypatch.setattr(youtube_api, "_enviar_arquivo",
                            lambda d, c: {"id": "V"})
        r = YouTubeApiPublisher().publish(
            RenderedClip(path=str(arquivo), job_id="j", index=0),
            PostMeta(), PublishOptions(), conta())
        assert r.status in db_models.PUB_STATUSES


class TestAjudanteDeOAuth:
    """O script que emite o refresh token. Sem ele o driver e inutilizavel: a
    API exige um token que so nasce de um consentimento no navegador."""

    def test_o_escopo_e_so_o_de_upload(self):
        """`youtube` completo daria a este token o poder de APAGAR videos do
        canal. Se ele vazar, a diferenca entre os dois escopos e a diferenca
        entre um video indesejado e um canal vazio."""
        import youtube_oauth
        assert youtube_oauth.ESCOPO.endswith("/youtube.upload")

    def test_pede_offline_e_consent(self):
        """`access_type=offline` e o que faz o Google devolver refresh_token;
        sem `prompt=consent` a segunda execucao volta SEM ele, e o erro nao diz
        por que."""
        import inspect

        import youtube_oauth
        fonte = inspect.getsource(youtube_oauth.main)
        assert '"access_type": "offline"' in fonte
        assert '"prompt": "consent"' in fonte

    def test_grava_no_mesmo_endereco_que_o_driver_le(self, tmp_path,
                                                     monkeypatch):
        """O script e o driver tem de concordar sobre onde o segredo mora."""
        import youtube_oauth
        from publishers.youtube_api import ref_de

        ref = f"vault://local/youtube/{'canal'}"
        vault.gravar(ref, {"client_id": "i", "client_secret": "s",
                           "refresh_token": "r"})
        assert vault.existe(ref, vault.CAMPOS)
        assert ref_de(conta(credentials_ref=ref)) == ref
        assert youtube_oauth.ESCOPO  # o modulo carrega sem rede

    def test_sem_client_id_sai_com_erro_em_vez_de_travar(self, monkeypatch,
                                                         capsys):
        import youtube_oauth
        monkeypatch.setattr("builtins.input", lambda *a: "")
        assert youtube_oauth.main(["--handle", "x"]) == 2
        assert "Client ID" in capsys.readouterr().err


# --------------------------------------------------------------------------- #
# O envio em pedacos, com retomada (etapa 7.8)
# --------------------------------------------------------------------------- #

import re as _re

from publishers import youtube_api


class YouTubeDeMentira:
    """A sessao de envio retomavel como a documentacao do YouTube descreve: o
    308 com o `Range` do que ficou guardado, o `bytes */total` que pergunta
    onde parou, e o 200 com o video no ultimo pedaco."""

    def __init__(self, total, quedas=(), guarda_so=None, expira=False):
        self.total = total
        self.recebido = bytearray()
        self.pedidos = []
        self.quedas = list(quedas)          # numeros dos pedidos que caem
        self.guarda_so = guarda_so          # guarda so N bytes de um pedaco
        self.expira = expira

    def _faixa(self):
        return {"range": f"bytes=0-{len(self.recebido) - 1}"} if self.recebido else {}

    def __call__(self, destino, dados, cabecalhos):
        faixa = cabecalhos["Content-Range"]
        self.pedidos.append(faixa)
        if faixa.startswith("bytes */"):
            if self.expira:
                return 404, {}, "sessao expirada"
            if len(self.recebido) == self.total:
                return 200, {}, json.dumps({"id": "vid123"})
            return 308, self._faixa(), ""
        if len(self.pedidos) in self.quedas:
            self.quedas.remove(len(self.pedidos))
            raise ConnectionError("a conexao caiu")
        inicio, fim, total = map(int, _re.match(r"bytes (\d+)-(\d+)/(\d+)", faixa).groups())
        assert inicio == len(self.recebido) and total == self.total
        assert int(cabecalhos["Content-Length"]) == len(dados) == fim - inicio + 1
        if self.guarda_so is not None:
            dados, self.guarda_so = dados[:self.guarda_so], None
        self.recebido += dados
        if len(self.recebido) == self.total:
            return 200, {}, json.dumps({"id": "vid123", "status": {"privacyStatus": "public"}})
        return 308, self._faixa(), ""


@pytest.fixture()
def arquivo_grande(tmp_path, monkeypatch):
    monkeypatch.setattr(youtube_api, "PEDACO", 256 * 1024)
    conteudo = os.urandom(1024 * 1024 + 5)
    caminho = tmp_path / "episodio.mp4"
    caminho.write_bytes(conteudo)
    return str(caminho), conteudo


def test_proximo_byte():
    assert youtube_api.proximo_byte("bytes=0-262143") == 262144
    assert youtube_api.proximo_byte(None) == 0
    assert youtube_api.proximo_byte("bytes=10-20") == 0
    assert youtube_api.proximo_byte("lixo") == 0


def test_o_video_longo_sobe_em_pedacos(arquivo_grande):
    caminho, conteudo = arquivo_grande
    servidor = YouTubeDeMentira(len(conteudo))
    resposta = youtube_api._enviar_em_pedacos("https://sessao", caminho, put=servidor)
    assert resposta["id"] == "vid123" and bytes(servidor.recebido) == conteudo
    assert servidor.pedidos[0] == f"bytes 0-262143/{len(conteudo)}"
    assert servidor.pedidos[-1] == f"bytes 1048576-1048580/{len(conteudo)}"
    assert len(servidor.pedidos) == 5


def test_a_queda_pergunta_onde_parou_e_retoma(arquivo_grande):
    caminho, conteudo = arquivo_grande
    servidor = YouTubeDeMentira(len(conteudo), quedas=[3])
    esperas = []
    resposta = youtube_api._enviar_em_pedacos("https://sessao", caminho, put=servidor,
                                              esperar=esperas.append)
    assert resposta["id"] == "vid123" and bytes(servidor.recebido) == conteudo
    assert f"bytes */{len(conteudo)}" in servidor.pedidos and esperas == [2]


def test_o_que_o_youtube_guardou_manda_no_proximo_pedaco(arquivo_grande):
    """Ele pode guardar menos do que recebeu: o proximo pedaco parte do Range."""
    caminho, conteudo = arquivo_grande
    servidor = YouTubeDeMentira(len(conteudo), guarda_so=1000)
    youtube_api._enviar_em_pedacos("https://sessao", caminho, put=servidor)
    assert bytes(servidor.recebido) == conteudo
    assert servidor.pedidos[1].startswith("bytes 1000-")


def test_quedas_demais_no_mesmo_ponto_desistem(arquivo_grande):
    caminho, conteudo = arquivo_grande

    def sempre_503(destino, dados, cabecalhos):
        if cabecalhos["Content-Range"].startswith("bytes */"):
            return 503, {}, "backend error"
        return 503, {}, "backend error"

    with pytest.raises(PublisherError, match="o envio parou em 0 de 1 MB"):
        youtube_api._enviar_em_pedacos("https://sessao", caminho, put=sempre_503,
                                       esperar=lambda s: None)


def test_a_sessao_que_expirou_nao_se_retoma(arquivo_grande):
    caminho, conteudo = arquivo_grande
    servidor = YouTubeDeMentira(len(conteudo), quedas=[2], expira=True)
    with pytest.raises(PublisherError, match="expirou"):
        youtube_api._enviar_em_pedacos("https://sessao", caminho, put=servidor,
                                       esperar=lambda s: None)


def test_o_pedido_recusado_nao_insiste(arquivo_grande):
    caminho, _ = arquivo_grande

    def recusa(destino, dados, cabecalhos):
        return 403, {}, json.dumps({"error": {"errors": [{"reason": "quotaExceeded"}],
                                              "message": "quota"}})

    with pytest.raises(QuotaEsgotada):
        youtube_api._enviar_em_pedacos("https://sessao", caminho, put=recusa)


def test_so_o_arquivo_grande_vai_em_pedacos(tmp_path, monkeypatch):
    usados = []
    monkeypatch.setattr(youtube_api, "_enviar_em_pedacos",
                        lambda destino, caminho: usados.append(caminho) or {"id": "x"})
    grande = tmp_path / "grande.mp4"
    grande.write_bytes(b"\x00" * 2048)
    monkeypatch.setattr(youtube_api, "LIMITE_DE_UM_PUT", 1024)
    assert youtube_api._enviar_arquivo("https://sessao", str(grande)) == {"id": "x"}
    assert usados == [str(grande)]
    # O PEDACO respeita a regra da API: multiplo de 256 KiB.
    assert youtube_api.PEDACO % (256 * 1024) == 0
