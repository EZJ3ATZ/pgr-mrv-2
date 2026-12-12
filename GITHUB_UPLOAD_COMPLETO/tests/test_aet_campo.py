# -*- coding: utf-8 -*-
"""AET de campo — protótipo para a reunião de 16/12/2026 (Henrique e Bernardo).

O que estes testes travam:
  - a tela abre para quem está logado (qualquer papel, pela URL) e manda para o
    login quem não está: é página, então REDIRECIONA, em vez do 401 em JSON que
    o blueprint dá para as APIs;
  - o POST devolve um .docx que abre (zip íntegro, todo XML bem formado) com a
    empresa, o posto, os riscos classificados pela matriz da AET e a foto;
  - a foto que entra no documento é regravada no servidor: EXIF (aparelho, GPS)
    não passa, e o que não é imagem é recusado com 400, sem documento;
  - o link no menu do Portal é só de admin e coordenação (protótipo);
  - o JavaScript da tela, como sai renderizado, é JavaScript válido (node).
"""
import base64
import io
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
import zipfile

import pytest
from PIL import Image

from app import app
from controle.db import get_db, init_db

EMAILS = {
    'admin': 'aet.admin@ocupacional.com.br',
    'coordenacao': 'aet.coord@ocupacional.com.br',
    'tecnico': 'aet.tecnico@ocupacional.com.br',
    'visualizador': 'aet.visual@ocupacional.com.br',
}
DOCX = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'


@pytest.fixture(autouse=True)
def _usuarios():
    init_db()
    with get_db() as conn:
        for role, email in EMAILS.items():
            conn.execute('DELETE FROM usuarios WHERE email=?', (email,))
            conn.execute("INSERT INTO usuarios (nome, email, senha_hash, role, ativo) VALUES (?,?,?,?,1)",
                         (f'AET {role}', email, '', role))
    yield
    with get_db() as conn:
        for email in EMAILS.values():
            conn.execute('DELETE FROM usuarios WHERE email=?', (email,))


def _cliente(role=None):
    cli = app.test_client()
    if role:
        with get_db() as conn:
            uid = conn.execute('SELECT id FROM usuarios WHERE email=?', (EMAILS[role],)).fetchone()['id']
        with cli.session_transaction() as s:
            s['_user_id'] = str(uid)
            s['_fresh'] = True
    return cli


def _foto(com_exif=False):
    im = Image.new('RGB', (64, 48), (180, 120, 90))
    buf = io.BytesIO()
    extra = {}
    if com_exif:
        exif = Image.Exif()
        exif[0x010F] = 'CelularDoTecnico'   # Make
        exif[0x0110] = 'Modelo X'           # Model
        extra['exif'] = exif.tobytes()
    im.save(buf, 'JPEG', quality=80, **extra)
    return 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode()


def _payload(img):
    return {
        'empresa': 'Indústria Modelo Ltda', 'os': '4321', 'data': '2026-12-16',
        'avaliador': 'AET tecnico', 'estilo': 'desfoque',
        'postos': [{
            'setor': 'Expedição', 'funcao': 'Auxiliar de logística', 'ghe': '03', 'trabalhadores': 4,
            'atividade': 'Separa e embala pedidos.', 'postura': 'Em pé', 'metodos': ['NIOSH'],
            'riscos': [{'id': 'carga', 'p': 3, 's': 3, 'detalhe': 'caixas de 18 kg'},
                       {'id': 'postura', 'p': 2, 's': 2}],
            'observacao': 'Bancada abaixo da altura do cotovelo.',
            'recomendacao': 'Elevar a bancada\nTreinar levantamento de carga',
            'fotos': [{'img': img, 'legenda': 'Vista lateral do posto', 'rostos': 1, 'manuais': 0}],
        }],
    }


# ── tela ──────────────────────────────────────────────────────────────

def test_tela_redireciona_para_o_login_sem_sessao():
    r = _cliente().get('/controle/aet-campo')
    assert r.status_code in (301, 302, 303), r.status_code
    assert '/auth/login' in r.headers['Location']


@pytest.mark.parametrize('role', ['admin', 'coordenacao', 'tecnico', 'visualizador'])
def test_tela_abre_logado_em_qualquer_papel(role):
    r = _cliente(role).get('/controle/aet-campo')
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    # câmera nativa pelo input: a página manda Permissions-Policy camera=(),
    # então getUserMedia nunca funcionaria aqui
    assert 'capture="environment"' in html
    assert 'mediaDevices' not in html
    assert 'blaze_face_short_range' in html
    assert '/controle/aet-campo/documento' in html
    assert 'lang="pt-BR"' in html


def test_js_renderizado_e_valido():
    node = shutil.which('node')
    if not node:
        pytest.skip('node não instalado')
    html = _cliente('tecnico').get('/controle/aet-campo').get_data(as_text=True)
    scripts = re.findall(r'<script>(.*?)</script>', html, re.S)
    assert scripts, 'tela sem script'
    for js in scripts:
        r = subprocess.run([node, '--check', '-'], input=js.encode('utf-8'),
                           capture_output=True, timeout=60)
        assert r.returncode == 0, r.stderr.decode('utf-8', 'replace')[:800]


# ── documento ─────────────────────────────────────────────────────────

def test_post_gera_docx_valido_com_um_posto_e_uma_foto():
    r = _cliente('tecnico').post('/controle/aet-campo/documento', json=_payload(_foto(com_exif=True)))
    assert r.status_code == 200, r.get_data(as_text=True)[:400]
    assert r.mimetype == DOCX
    assert 'AET_INDUSTRIAMODELOLTDA_12_2026_campo.docx' in r.headers['Content-Disposition']

    z = zipfile.ZipFile(io.BytesIO(r.data))
    assert z.testzip() is None
    nomes = z.namelist()
    for obrigatorio in ('[Content_Types].xml', '_rels/.rels', 'word/document.xml', 'word/styles.xml',
                        'word/_rels/document.xml.rels', 'word/header1.xml', 'word/footer1.xml'):
        assert obrigatorio in nomes, obrigatorio
    for parte in nomes:
        if parte.endswith(('.xml', '.rels')):
            ET.fromstring(z.read(parte))   # levanta se o XML estiver quebrado

    doc = z.read('word/document.xml').decode('utf-8')
    for trecho in ('Indústria Modelo Ltda', 'Expedição', 'Auxiliar de logística', 'GHE 03',
                   'Levantamento e transporte manual de cargas', 'caixas de 18 kg', 'NIOSH',
                   'Vista lateral do posto', 'Elevar a bancada', '9. Diagnóstico de Riscos Ergonômicos',
                   '16. Anexos'):
        assert trecho in doc, trecho
    # matriz da AET: P3×S3 = Alto, P2×S2 = Baixo
    assert '>Alto<' in doc and '>Baixo<' in doc

    fotos = [n for n in nomes if n.startswith('word/media/foto')]
    assert fotos == ['word/media/foto1.jpeg']
    assert 'media/foto1.jpeg' in z.read('word/_rels/document.xml.rels').decode()
    im = Image.open(io.BytesIO(z.read(fotos[0])))
    assert im.format == 'JPEG' and im.size == (64, 48)
    assert not im.getexif(), 'EXIF do celular passou para o documento'


def test_foto_que_nao_e_imagem_e_recusada():
    falsa = 'data:image/jpeg;base64,' + base64.b64encode(b'<script>alert(1)</script>').decode()
    r = _cliente('tecnico').post('/controle/aet-campo/documento', json=_payload(falsa))
    assert r.status_code == 400
    assert 'foto' in r.get_json()['erro'].lower()


def test_sem_empresa_ou_sem_posto_e_400():
    p = _payload(_foto())
    p['empresa'] = '  '
    assert _cliente('tecnico').post('/controle/aet-campo/documento', json=p).status_code == 400
    p = _payload(_foto())
    p['postos'] = []
    assert _cliente('tecnico').post('/controle/aet-campo/documento', json=p).status_code == 400


def test_documento_exige_login_e_visualizador_nao_gera():
    assert _cliente().post('/controle/aet-campo/documento', json=_payload(_foto())).status_code == 401
    assert _cliente('visualizador').post('/controle/aet-campo/documento',
                                         json=_payload(_foto())).status_code == 403


# ── menu ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize('role,ve', [('admin', True), ('coordenacao', True),
                                     ('tecnico', False), ('visualizador', False)])
def test_link_no_menu_so_para_admin_e_coordenacao(role, ve):
    html = _cliente(role).get('/').get_data(as_text=True)
    assert ('/controle/aet-campo' in html) is ve, role
