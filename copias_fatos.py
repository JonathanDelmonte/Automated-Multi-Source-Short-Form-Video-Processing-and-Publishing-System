"""O que ja aconteceu nao volta no tempo (Fase 7, etapa 7.12).

Voltar para a copia de ontem e voltar para as ESCOLHAS de ontem: os canais, as
contas, a agenda, as receitas, os estilos. Os FATOS de hoje continuam sendo
fatos: o post que foi ao ar esta no ar, o video que a automacao cortou ja foi
cortado, o projeto esta no disco. Um banco que volta sem eles faz de novo o que
ja foi feito -- a busca acharia o mesmo video "novo", e o canal postaria outra
vez o que todo mundo ja viu.

Por isso, com o banco de agora na mao, o que volta recebe dele (`conciliar`):

- os projetos que a copia nao conhece: fonte, licenca, cortes, serie, criacao;
- tudo o que foi ao ar, com o link, as medidas e a playlist;
- o que a automacao ja usou: as candidatas cortadas e as ideias criadas.

**Um post e "o corte N do projeto X na conta @y", e nao um id.** Cancelar e
agendar de novo, refazer a conta ou registrar o projeto outra vez da ids novos a
mesma coisa. Casado so pelo id, o post de hoje entraria ao lado do agendamento
de ontem, e o de ontem sairia de novo.

**A senha de agora tambem fica.** Ela e a que a pessoa sabe, e trocar a senha e
como se tira o acesso de alguem: voltar no tempo devolveria a senha antiga e as
sessoes que aquela troca encerrou.

**So anda para a frente.** O banco "de agora" pode ser o mais velho dos dois (quem
trabalha ora no PC, ora no notebook, levando a copia): uma decisao so passa por
cima da que esta na copia se for mais nova que ela.

Sem o banco de agora (computador novo, banco quebrado) nada disto se sabe. Ai o
que a automacao tinha no meio do caminho na hora da copia fica para a pessoa
(`_cautela`): ela confere e agenda a mao, em vez de o programa postar no escuro.

**E o que ela ainda nao respondeu continua sendo pergunta** (`duvidas`). Quem volta
para uma copia, olha a lista e troca por outra antes de terminar nao disse nada
sobre aqueles posts: a copia seguinte pode nem os conhecer, e a automacao agendaria
os cortes deles outra vez. A pergunta que nao cabe no banco que volta (a conta nao
existe nele, ou a pessoa esta desfazendo a volta) nao e feita -- e ai a automacao
nao mexe naquele video: a mesma `_cautela`.

Stdlib pura, como o `copias.py`, que o chama. As tabelas e as chaves saem do
proprio banco (`PRAGMA`), entao uma copia de uma versao antiga recebe o que cabe.
"""
from __future__ import annotations

import contextlib
import json
import os
import sqlite3
from datetime import datetime, timezone
from typing import Iterable, Mapping, Optional


def hora_do_sqlite(quando: datetime) -> str:
    """A hora como o SQLAlchemy a grava no SQLite: UTC, sem fuso, com os
    microssegundos -- e o que deixa comparar como texto."""
    if quando.tzinfo is None:
        quando = quando.replace(tzinfo=timezone.utc)
    return quando.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")


def tem_tabela(con, nome: str, esquema: str = "main") -> bool:
    return con.execute(f"SELECT 1 FROM {esquema}.sqlite_master WHERE type='table' AND name=?",
                       (nome,)).fetchone() is not None


def colunas(con, tabela: str, esquema: str = "main") -> list:
    return [linha[1] for linha in con.execute(f'PRAGMA {esquema}.table_info("{tabela}")')]


def _nos_dois(con, tabela: str) -> bool:
    return tem_tabela(con, tabela) and tem_tabela(con, tabela, "agora")


def _json(texto) -> dict:
    try:
        dados = json.loads(texto)
    except (TypeError, ValueError):
        return {}
    return dados if isinstance(dados, dict) else {}


# --------------------------------------------------------------------------- #
# Levar linhas inteiras
# --------------------------------------------------------------------------- #

def _pais(con, tabela: str) -> list:
    """`[(tabela pai, [(coluna daqui, coluna de la)])]`, das chaves da copia."""
    grupos: dict = {}
    for linha in con.execute(f'PRAGMA main.foreign_key_list("{tabela}")'):
        grupos.setdefault(linha[0], (linha[2], []))[1].append((linha[3], linha[4] or "id"))
    return list(grupos.values())


def _levar_linhas(con, tabela: str, condicao: str = "", args: Optional[Mapping] = None,
                  trocar: Optional[Mapping] = None) -> int:
    """As linhas que so o banco de agora tem, quando os pais delas existem na
    copia. `trocar` da outro valor a uma coluna. Devolve quantas entraram.

    A conta que a copia nao tem nao existe para ela: a linha que apontaria para o
    nada nao entra. `OR IGNORE` cobre o resto -- a mesma coisa ja la com outro id."""
    if not _nos_dois(con, tabela):
        return 0
    trocar = dict(trocar or {})
    de_la = colunas(con, tabela, "agora")
    nomes = [c for c in colunas(con, tabela) if c in de_la]

    def valor(coluna: str) -> str:
        return f":troca_{coluna}" if coluna in trocar else f'a."{coluna}"'

    onde = [f'NOT EXISTS (SELECT 1 FROM main."{tabela}" m WHERE m.id = a.id)']
    if condicao:
        onde.append(f"({condicao})")
    for pai, pares in _pais(con, tabela):
        nulo = " OR ".join(f"{valor(aqui)} IS NULL" for aqui, _ in pares)
        igual = " AND ".join(f'p."{la}" = {valor(aqui)}' for aqui, la in pares)
        onde.append(f'({nulo} OR EXISTS (SELECT 1 FROM main."{pai}" p WHERE {igual}))')
    lista = ", ".join(f'"{c}"' for c in nomes)
    feito = con.execute(
        f'INSERT OR IGNORE INTO main."{tabela}" ({lista}) '
        f'SELECT {", ".join(valor(c) for c in nomes)} FROM agora."{tabela}" a '
        f'WHERE {" AND ".join(onde)}',
        {**(args or {}), **{f"troca_{c}": v for c, v in trocar.items() if c in nomes}})
    return max(0, feito.rowcount)


# --------------------------------------------------------------------------- #
# Os projetos
# --------------------------------------------------------------------------- #

def _manter_as_senhas(con) -> None:
    """A senha, o e-mail e a versao das sessoes de quem tem senha AGORA. Quem
    ainda nao tem (um computador novo) fica com a da copia."""
    precisa = {"password_hash", "token_version", "email"}
    if not (_nos_dois(con, "users") and precisa <= set(colunas(con, "users"))
            and precisa <= set(colunas(con, "users", "agora"))):
        return
    for ident, email, senha, versao in con.execute(
            "SELECT id, email, password_hash, token_version FROM agora.users "
            "WHERE password_hash IS NOT NULL").fetchall():
        con.execute("UPDATE main.users SET password_hash = ?, "
                    "token_version = max(token_version, ?) WHERE id = ?",
                    (senha, versao, ident))
        # A parte: outro usuario da copia pode ter este e-mail no mesmo tenant.
        con.execute("UPDATE OR IGNORE main.users SET email = ? WHERE id = ?", (email, ident))


def _levar_os_projetos(con) -> list:
    """Os projetos feitos depois da copia: a pasta deles esta no disco. Devolve
    os ids. A fonte vai junto, e e ela que impede a automacao de cortar o mesmo
    video de novo."""
    # Quem ganhou acesso depois da copia continua entrando: os projetos dele
    # estao no disco com o nome dele. So quem a copia nao conhece.
    if _nos_dois(con, "tenants"):
        novos = [l[0] for l in con.execute(
            "SELECT id FROM agora.tenants WHERE id NOT IN (SELECT id FROM main.tenants)")]
        _levar_linhas(con, "tenants")
        for novo in novos:
            _levar_linhas(con, "users", "a.tenant_id = :novo", {"novo": novo})
    _levar_linhas(con, "sources")
    _levar_linhas(con, "source_licenses")
    antes = ({l[0] for l in con.execute("SELECT id FROM main.jobs")}
             if _nos_dois(con, "jobs") else set())
    novos_projetos = []
    if _levar_linhas(con, "jobs"):
        novos_projetos = [l[0] for l in con.execute("SELECT id FROM main.jobs ORDER BY rowid")
                          if l[0] not in antes]
    if _nos_dois(con, "jobs") and "finished_at" in colunas(con, "jobs"):
        # O que estava rodando na hora da copia ja terminou.
        con.execute(
            "UPDATE main.jobs AS m SET (stage, status, error, timings_json, finished_at) = "
            "(SELECT a.stage, a.status, a.error, a.timings_json, a.finished_at "
            " FROM agora.jobs a WHERE a.id = m.id) "
            "WHERE m.status IN ('queued', 'running') AND EXISTS (SELECT 1 FROM agora.jobs a "
            " WHERE a.id = m.id AND a.status NOT IN ('queued', 'running'))")
    # Os cortes de um projeto entram juntos ou nao entram: um projeto registrado
    # duas vezes (de novo, a partir da pasta) teria cada corte com dois ids, e o
    # segundo pareceria nunca ter sido postado.
    if _nos_dois(con, "clips") and "job_id" in colunas(con, "clips"):
        _levar_linhas(con, "clips", "NOT EXISTS (SELECT 1 FROM main.clips c "
                                    "WHERE c.job_id = a.job_id)")
    for tabela in ("channel_jobs", "creations", "series", "series_parts"):
        _levar_linhas(con, tabela)
    return novos_projetos


# --------------------------------------------------------------------------- #
# O que foi ao ar
# --------------------------------------------------------------------------- #

def _numero_do_corte(rubrica) -> Optional[int]:
    numero = _json(rubrica).get("clip_index")
    return numero if isinstance(numero, int) and not isinstance(numero, bool) else None


def _levar_os_posts(con, duvidas: set, perguntar: bool) -> tuple:
    """`(quantos posts a copia passou a conhecer, {id de agora: id na copia},
    {projetos com um post em duvida que ficou de fora})`."""
    if not (_nos_dois(con, "publications") and _nos_dois(con, "clips")
            and _nos_dois(con, "accounts")):
        return 0, {}, set()
    da_copia = {l[0] for l in con.execute("SELECT id FROM main.accounts")}
    # A conta criada depois da copia que ja postou: o post precisa de onde ficar.
    # A que so mudou de id (apagada e refeita) e a mesma conta, e nao entra outra.
    _levar_linhas(con, "accounts",
                  "EXISTS (SELECT 1 FROM agora.publications x WHERE x.account_id = a.id "
                  "        AND x.status = 'published') "
                  "AND NOT EXISTS (SELECT 1 FROM main.accounts y WHERE y.tenant_id = a.tenant_id "
                  "        AND y.platform = a.platform AND lower(y.handle) = lower(a.handle))")
    com_job = "job_id" in colunas(con, "clips") and "job_id" in colunas(con, "clips", "agora")
    com_rubrica = (com_job and "rubric_json" in colunas(con, "clips")
                   and "rubric_json" in colunas(con, "clips", "agora"))
    corte_de_la = "c.job_id, c.rubric_json" if com_rubrica else "NULL, NULL"

    cortes, por_numero = set(), {}
    for clip_id, job_id, rubrica in con.execute(
            f"SELECT c.id, {corte_de_la} FROM main.clips c").fetchall():
        cortes.add(clip_id)
        numero = _numero_do_corte(rubrica)
        if numero is not None:
            por_numero.setdefault((job_id, numero), clip_id)
    contas, por_nome = set(), {}
    for conta, tenant, plataforma, handle in con.execute(
            "SELECT id, tenant_id, platform, handle FROM main.accounts").fetchall():
        contas.add(conta)
        por_nome[(tenant, plataforma, (handle or "").lower())] = conta
    na_copia = {(c, a): (i, s) for i, c, a, s in con.execute(
        "SELECT id, clip_id, account_id, status FROM main.publications").fetchall()}

    nomes = [c for c in colunas(con, "publications") if c in colunas(con, "publications", "agora")]
    lista = ", ".join(f'"{c}"' for c in nomes)
    tem_remoto = "remote_id" in nomes

    def entra(pub: str, corte: str, conta: str, status: str) -> None:
        trocas = {"clip_id": corte, "account_id": conta}
        valores = ", ".join(f":{c}" if c in trocas else f'"{c}"' for c in nomes)
        sql = (f"INSERT INTO main.publications ({lista}) SELECT {{valores}} "
               "FROM agora.publications WHERE id = :de")
        try:
            con.execute(sql.format(valores=valores), {**trocas, "de": pub})
        except sqlite3.IntegrityError:
            # Um driver que a regra daquela versao nao conhece. O post aconteceu:
            # entra como feito a mao.
            con.execute(sql.format(valores=valores.replace('"driver"', "'manual'")),
                        {**trocas, "de": pub})
        na_copia[(corte, conta)] = (pub, status)

    levados, de_para, sem_resposta = 0, {}, set()
    sairam, na_fila_de_hoje = [], set()
    for pub, status, clip_id, conta, tenant, job_id, rubrica, plataforma, handle in con.execute(
            f"SELECT p.id, p.status, p.clip_id, p.account_id, p.tenant_id, {corte_de_la}, "
            "x.platform, x.handle FROM agora.publications p "
            "JOIN agora.clips c ON c.id = p.clip_id "
            "JOIN agora.accounts x ON x.id = p.account_id").fetchall():
        corte = clip_id if clip_id in cortes else por_numero.get((job_id, _numero_do_corte(rubrica)))
        conta = conta if conta in contas else por_nome.get((tenant, plataforma,
                                                            (handle or "").lower()))
        na_fila = status in ("scheduled", "publishing")
        if na_fila and pub in duvidas and (corte, conta) not in na_copia:
            if perguntar and corte is not None and conta in da_copia:
                entra(pub, corte, conta, status)
            else:
                sem_resposta.add(job_id)
        if corte is None or conta is None:
            continue
        if status != "published":
            if na_fila:
                na_fila_de_hoje.add((corte, conta))
            continue
        sairam.append((corte, conta, plataforma))
        aqui = na_copia.get((corte, conta))
        if aqui is None:
            entra(pub, corte, conta, "published")
            de_para[pub] = pub
            levados += 1
            continue
        de_para[pub] = aqui[0]
        if aqui[1] != "published":
            con.execute("UPDATE main.publications SET status = 'published' WHERE id = ?",
                        (aqui[0],))
            na_copia[(corte, conta)] = (aqui[0], "published")
            levados += 1
        if tem_remoto:
            con.execute("UPDATE main.publications SET remote_id = COALESCE(remote_id, "
                        "(SELECT remote_id FROM agora.publications WHERE id = ?)) WHERE id = ?",
                        (pub, aqui[0]))
    _nao_repetir(con, sairam, na_fila_de_hoje)
    return levados, de_para, sem_resposta


def _nao_repetir(con, sairam: list, na_fila_de_hoje: set) -> None:
    """O corte que mudou de conta depois da copia: tirado da fila de uma e postado
    noutra da MESMA plataforma. A agenda que volta ainda tem a primeira, e o mesmo
    corte sairia nas duas -- o que o motor recusa ao agendar
    (`publish_queue._repetido_na_plataforma`), e que o laco nao pergunta de novo.

    So sai da agenda o que hoje nao esta mais na fila: um corte que a pessoa tem
    nas duas contas continua nas duas."""
    na_agenda: dict = {}
    for pub, corte, conta, plataforma in con.execute(
            "SELECT p.id, p.clip_id, p.account_id, x.platform FROM main.publications p "
            "JOIN main.accounts x ON x.id = p.account_id "
            "WHERE p.status IN ('scheduled', 'publishing')").fetchall():
        na_agenda.setdefault((corte, plataforma), []).append((pub, conta))
    saem = {pub for corte, conta, plataforma in sairam
            for pub, outra in na_agenda.get((corte, plataforma), ())
            if outra != conta and (corte, outra) not in na_fila_de_hoje}
    con.executemany("UPDATE main.publications SET status = 'cancelled' WHERE id = ?",
                    [(pub,) for pub in sorted(saem)])


def _levar_o_dos_posts(con, de_para: Mapping) -> None:
    """O link, as medidas, as marcas e a playlist do que foi ao ar."""
    _levar_linhas(con, "series_playlists")
    trocados = {de: para for de, para in de_para.items() if de != para}
    for tabela in ("publication_posts", "publication_flags", "metrics", "series_playlist_items"):
        _levar_linhas(con, tabela)
        for de, para in trocados.items():
            _levar_linhas(con, tabela, "a.publication_id = :de", {"de": de},
                          trocar={"publication_id": para})
    _levar_linhas(con, "metric_details")
    if _nos_dois(con, "publication_posts"):
        # O link que a pessoa colou depois da copia: sem ele o post nao e medido.
        con.execute(
            "UPDATE main.publication_posts AS m SET url = (SELECT a.url FROM "
            " agora.publication_posts a WHERE a.id = m.id) "
            "WHERE m.url IS NULL AND EXISTS (SELECT 1 FROM agora.publication_posts a "
            " WHERE a.id = m.id AND a.url IS NOT NULL)")


# --------------------------------------------------------------------------- #
# A automacao
# --------------------------------------------------------------------------- #

CONFIRA = ("voltou de uma cópia: o programa não sabe se os cortes deste vídeo já foram "
           "postados. Confira o projeto e agende à mão")


def _cautela(con) -> None:
    """O que a automacao tinha no meio do caminho na hora da copia.

    O corte terminou depois, e o fim dele poria os cortes na agenda sozinho. Sem
    saber se ja foram postados, o programa nao decide: marca como feito e deixa
    para a pessoa. O que o banco de agora souber passa por cima, logo depois."""
    if tem_tabela(con, "candidates"):
        con.execute("UPDATE main.candidates SET status = 'processado', reason = ? "
                    "WHERE status = 'processando'", (CONFIRA,))
    if tem_tabela(con, "recipes") and "state_json" in colunas(con, "recipes"):
        for receita, texto in con.execute("SELECT id, state_json FROM main.recipes").fetchall():
            estado = _json(texto)
            criando = estado.pop("criando", None)
            if not isinstance(criando, dict):
                continue
            if criando.get("ideia"):
                estado["feitas"] = [*(estado.get("feitas") or []), criando["ideia"]]
            estado["situacao"] = CONFIRA
            con.execute("UPDATE main.recipes SET state_json = ? WHERE id = ?",
                        (json.dumps(estado, ensure_ascii=False), receita))


def juntar_estado(da_copia: dict, de_agora: dict) -> dict:
    """O estado de uma receita: o mais novo dos dois, com as ideias feitas e
    puladas de ambos -- uma ideia que virou video virou video."""
    mais_novo = (de_agora if str(de_agora.get("ultima_volta") or "")
                 >= str(da_copia.get("ultima_volta") or "") else da_copia)
    junto = dict(mais_novo)
    for campo in ("feitas", "puladas"):
        ideias = [i for i in [*(da_copia.get(campo) or []), *(de_agora.get(campo) or [])]
                  if isinstance(i, str)]
        if ideias:
            junto[campo] = list(dict.fromkeys(ideias))
    return junto


def _levar_a_automacao(con, duvidas: set, sem_resposta: set) -> None:
    if _nos_dois(con, "candidates"):
        mais_nova = ("a.decided_at IS NOT NULL AND (m.decided_at IS NULL "
                     "OR a.decided_at > m.decided_at)")
        # O video cortado DEPOIS da copia: a agenda que os cortes dele ganharam
        # nao volta. `processando` faz a automacao terminar o servico de novo --
        # ela pula o que ja foi ao ar, que o passo dos posts acabou de trazer.
        # Menos a que ja voltou de outra copia sem ninguem saber o que saiu.
        terminar = con.execute(
            "SELECT a.id, a.job_id FROM agora.candidates a "
            "LEFT JOIN main.candidates m ON m.id = a.id "
            "WHERE a.status = 'processado' AND a.job_id IS NOT NULL "
            f"AND COALESCE(a.reason, '') <> ? AND (m.id IS NULL OR ({mais_nova}))",
            (CONFIRA,)).fetchall()
        _levar_linhas(con, "candidates")
        con.execute(
            "UPDATE main.candidates AS m SET (status, reason, job_id, decided_at) = "
            "(SELECT a.status, a.reason, a.job_id, a.decided_at FROM agora.candidates a "
            " WHERE a.id = m.id) WHERE EXISTS (SELECT 1 FROM agora.candidates a "
            f" WHERE a.id = m.id AND {mais_nova})")
        con.executemany("UPDATE main.candidates SET status = 'processando' WHERE id = ?",
                        [(i,) for i, projeto in terminar if projeto not in sem_resposta])
        con.executemany("UPDATE main.candidates SET reason = ? WHERE id = ?",
                        [(CONFIRA, i) for i, projeto in terminar if projeto in sem_resposta])
    if _nos_dois(con, "recipes") and "state_json" in colunas(con, "recipes"):
        for receita, da_copia, de_agora in con.execute(
                "SELECT m.id, m.state_json, a.state_json FROM main.recipes m "
                "JOIN agora.recipes a ON a.id = m.id").fetchall():
            con.execute("UPDATE main.recipes SET state_json = ? WHERE id = ?",
                        (json.dumps(juntar_estado(_json(da_copia), _json(de_agora)),
                                    ensure_ascii=False), receita))
    _levar_as_aprovacoes(con, duvidas)


#: Um corte aprovado cujos posts ja sairam TODOS: nao ha mais o que aprovar. O que
#: a pessoa tirou da fila nao conta como um que falta. Nem o que pode ter saido:
#: aprovar de novo o postaria outra vez.
_JA_SAIU_INTEIRO = ("EXISTS (SELECT 1 FROM agora.publications x WHERE x.clip_id = a.clip_id "
                    "        AND x.status <> 'cancelled') "
                    "AND NOT EXISTS (SELECT 1 FROM agora.publications x "
                    "        WHERE x.clip_id = a.clip_id "
                    "        AND x.status NOT IN ('published', 'cancelled') "
                    "        AND x.id NOT IN (SELECT value FROM json_each(:duvidas)))")


def _levar_as_aprovacoes(con, duvidas: set) -> None:
    """A caixa de aprovacao: a recusa fica, e o aprovado que ainda nao saiu volta
    a esperar -- a agenda que a aprovacao dele criou ficou para tras."""
    if not (_nos_dois(con, "clip_approvals") and _nos_dois(con, "publications")):
        return
    decidida = f"a.status = 'recusado' OR (a.status = 'aprovado' AND {_JA_SAIU_INTEIRO})"
    args = {"duvidas": json.dumps(sorted(duvidas))}
    _levar_linhas(con, "clip_approvals", decidida, args)
    _levar_linhas(con, "clip_approvals", trocar={"status": "esperando", "decided_at": None})
    con.execute(
        "UPDATE main.clip_approvals AS m SET (status, decided_at) = (SELECT a.status, "
        " a.decided_at FROM agora.clip_approvals a WHERE a.id = m.id) "
        "WHERE m.status = 'esperando' AND EXISTS (SELECT 1 FROM agora.clip_approvals a "
        f" WHERE a.id = m.id AND ({decidida}))", args)


# --------------------------------------------------------------------------- #
# Juntar tudo
# --------------------------------------------------------------------------- #

def levar_os_fatos(con, banco_atual: str, duvidas: Iterable[str] = (),
                   perguntar: bool = True) -> dict:
    """Poe no banco que volta (`con`) o que o de agora sabe que aconteceu.
    `{"levadas": quantos posts, "projetos": [ids]}`. Tudo ou nada: levanta
    `sqlite3.Error` sem ter mudado coisa alguma."""
    # Nao usa a URI de so-leitura do SQLite: um banco que ficou com o diario de
    # uma escrita interrompida precisa ser recuperado antes de ser lido.
    duvidas = set(duvidas)
    con.execute("ATTACH DATABASE ? AS agora", (banco_atual,))
    try:
        con.execute("BEGIN IMMEDIATE")
        projetos = _levar_os_projetos(con)
        _manter_as_senhas(con)
        levadas, de_para, sem_resposta = _levar_os_posts(con, duvidas, perguntar)
        _levar_o_dos_posts(con, de_para)
        _levar_a_automacao(con, duvidas, sem_resposta)
        con.execute("COMMIT")
        return {"levadas": levadas, "projetos": projetos}
    except sqlite3.Error:
        with contextlib.suppress(sqlite3.Error):
            con.execute("ROLLBACK")
        raise
    finally:
        with contextlib.suppress(sqlite3.Error):
            con.execute("DETACH DATABASE agora")


def conciliar(banco_da_copia: str, banco_atual: Optional[str],
              agora: Optional[datetime] = None, duvidas: Iterable[str] = (),
              perguntar: bool = True) -> dict:
    """Poe o banco que volta de acordo com o que ja se sabe, e diz o que sobra
    para a pessoa conferir.

    `{"levadas": quantos posts, "projetos": [ids], "leu_o_de_agora": bool,
    "pendentes": [{"id", "tenant_id"}]}`. Pendente e o post que a copia tem na
    agenda com a hora ja passada: pode ter saido depois dela, ou nao. O que estava
    SUBINDO na hora da copia conta como um deles -- ninguem mais vai fechar
    aquela linha. `duvidas`: os posts que uma conferencia de antes, que ninguem
    terminou, ainda pergunta (os ids do banco de agora). Sem `perguntar`, eles nao vem
    para esta."""
    agora_txt = hora_do_sqlite(agora or datetime.now(timezone.utc))
    con = sqlite3.connect(banco_da_copia, isolation_level=None, timeout=30)
    try:
        saida = {"levadas": 0, "projetos": [], "leu_o_de_agora": False, "pendentes": []}
        if not tem_tabela(con, "publications"):
            return saida
        con.execute("BEGIN IMMEDIATE")
        _cautela(con)
        con.execute("COMMIT")
        if banco_atual and os.path.exists(banco_atual):
            try:
                saida.update(levar_os_fatos(con, banco_atual, duvidas, perguntar),
                             leu_o_de_agora=True)
            except sqlite3.Error as e:
                # O banco de agora quebrado e um dos motivos de voltar: segue so
                # com a copia, e a lista de conferir fica maior.
                print(f"⚠️  Backup: nao deu para ler o banco de agora ({e}); os posts "
                      "de hoje vao para a lista de conferir.")
        con.execute("BEGIN IMMEDIATE")
        con.execute("UPDATE publications SET status='scheduled', "
                    "scheduled_at=COALESCE(scheduled_at, ?) WHERE status='publishing'",
                    (agora_txt,))
        saida["pendentes"] = [{"id": l[0], "tenant_id": l[1]} for l in con.execute(
            "SELECT id, tenant_id FROM publications WHERE status='scheduled' "
            "AND scheduled_at IS NOT NULL AND scheduled_at <= ? ORDER BY scheduled_at",
            (agora_txt,))]
        con.execute("COMMIT")
        return saida
    finally:
        con.close()
