# -*- coding: utf-8 -*-
"""Tema e tour de boas-vindas salvos na CONTA (14/12/2026).

Antes os dois ficavam só no localStorage do aparelho: quem entrava pelo celular e depois pelo
computador tinha de trocar para o modo claro de novo e via o tour outra vez. O que estes testes travam:
  - POST /api/me/preferencias exige login (401), aceita só tema light/dark e onboarding_visto
    booleano (o resto é ignorado; nada válido = 400) e mescla com o que a conta já tinha;
  - GET /api/me devolve as preferências;
  - a página principal e a AET de campo já saem com o tema da conta aplicado antes de pintar, e a
    principal marca no <body> que o tour já foi visto;
  - o JavaScript da página principal, como sai renderizado, continua válido (node).
"""
import json
import re
import shutil
import subprocess

import pytest

from app import app
from controle.db import get_db, init_db

EMAIL = 'pref.conta@ocupacional.com.br'


@pytest.fixture(autouse=True)
def _usuario():
    init_db()
    with get_db() as conn:
        conn.execute('DELETE FROM usuarios WHERE email=?', (EMAIL,))
        conn.execute("INSERT INTO usuarios (nome, email, senha_hash, role, ativo) VALUES (?,?,?,?,1)",
                     ('Pref Conta', EMAIL, '', 'coordenacao'))
    yield
    with get_db() as conn:
        conn.execute('DELETE FROM usuarios WHERE email=?', (EMAIL,))


def _uid():
    with get_db() as conn:
        return conn.execute('SELECT id FROM usuarios WHERE email=?', (EMAIL,)).fetchone()['id']


def _cliente(logado=True):
    cli = app.test_client()
    if logado:
        with cli.session_transaction() as s:
            s['_user_id'] = str(_uid())
            s['_fresh'] = True
    return cli


def _gravado():
    with get_db() as conn:
        txt = conn.execute('SELECT preferencias FROM usuarios WHERE email=?', (EMAIL,)).fetchone()['preferencias']
    return json.loads(txt) if txt else {}


def test_sem_login_e_401():
    r = _cliente(logado=False).post('/api/me/preferencias', json={'tema': 'light'})
    assert r.status_code == 401


def test_grava_tema_e_devolve_no_api_me():
    cli = _cliente()
    r = cli.post('/api/me/preferencias', json={'tema': 'light'})
    assert r.status_code == 200, r.get_data(as_text=True)
    assert _gravado() == {'tema': 'light'}
    assert cli.get('/api/me').get_json()['preferencias'] == {'tema': 'light'}


def test_mescla_com_o_que_ja_tinha():
    cli = _cliente()
    cli.post('/api/me/preferencias', json={'tema': 'light'})
    cli.post('/api/me/preferencias', json={'onboarding_visto': True})
    assert _gravado() == {'tema': 'light', 'onboarding_visto': True}
    cli.post('/api/me/preferencias', json={'tema': 'dark'})
    assert _gravado() == {'tema': 'dark', 'onboarding_visto': True}


@pytest.mark.parametrize('corpo', [
    {'tema': 'azul'},
    {'tema': 1},
    {'onboarding_visto': 1},
    {'onboarding_visto': 'sim'},
    {'qualquer': 'coisa'},
    {},
])
def test_valor_invalido_nao_grava(corpo):
    r = _cliente().post('/api/me/preferencias', json=corpo)
    assert r.status_code == 400
    assert _gravado() == {}


def test_chave_desconhecida_e_ignorada_junto_de_uma_valida():
    r = _cliente().post('/api/me/preferencias', json={'tema': 'light', 'role': 'admin'})
    assert r.status_code == 200
    assert _gravado() == {'tema': 'light'}


def test_pagina_sai_com_o_tema_e_o_tour_da_conta():
    cli = _cliente()
    html = cli.get('/').get_data(as_text=True)
    assert 'window._temaConta = null;' in html
    assert 'data-ob-visto=""' in html

    cli.post('/api/me/preferencias', json={'tema': 'light', 'onboarding_visto': True})
    html = _cliente().get('/').get_data(as_text=True)          # sessão nova: o usuário é lido do banco
    assert 'window._temaConta = "light";' in html
    assert 'data-ob-visto="1"' in html

    aet = _cliente().get('/controle/aet-campo').get_data(as_text=True)
    assert 'var temaConta = "light";' in aet


def test_js_da_pagina_principal_e_valido():
    node = shutil.which('node')
    if not node:
        pytest.skip('node não instalado')
    _cliente().post('/api/me/preferencias', json={'tema': 'light', 'onboarding_visto': True})
    html = _cliente().get('/').get_data(as_text=True)
    scripts = re.findall(r'<script>(.*?)</script>', html, re.S)
    assert scripts, 'página sem script'
    for js in scripts:
        if '_temaConta' not in js and '_salvarPref' not in js and 'OB_KEY' not in js:
            continue
        r = subprocess.run([node, '--check', '-'], input=js.encode('utf-8'), capture_output=True, timeout=60)
        assert r.returncode == 0, r.stderr.decode('utf-8', 'replace')[:800]
