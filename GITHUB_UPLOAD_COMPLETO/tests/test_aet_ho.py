# -*- coding: utf-8 -*-
"""AET no modelo do Henrique (HO), 13/12/2026: a matriz 5×5 dele (Trivial a Intolerável), a tela em ?modelo=ho e o
documento por Setor / Cargo com fatores, nível, descrição, equipamentos e intervenções (ação padrão quando o técnico
não escreve). O modelo da casa continua igual (tests/test_aet_campo.py)."""
import io
import xml.etree.ElementTree as ET
import zipfile

from controle.aet_ho import FATORES_HO, MATRIZ_HO, nivel
from tests.test_aet_campo import DOCX, _cliente, _foto, _usuarios  # noqa: F401 (fixture)


def test_matriz_confere_com_a_aet_da_hwn():
    # B×II = Tolerável, A×II = Trivial, B×III = Atenção (AET HWN Obra 139, nov/2026)
    assert nivel(2, 2) == 'Tolerável'
    assert nivel(1, 2) == 'Trivial'
    assert nivel(2, 3) == 'Atenção'
    assert nivel(5, 5) == 'Intolerável'
    assert nivel(None, 2) == '' and nivel(2, None) == ''
    assert all(len(v) == 5 for v in MATRIZ_HO.values())
    assert len({f[0] for f in FATORES_HO}) == len(FATORES_HO)


def _payload_ho(img):
    return {
        'modelo': 'ho', 'empresa': 'HWN Engenharia Ltda', 'os': 'AET-131226-001', 'data': '2026-12-16',
        'endereco': 'Obra 139 – Ecovias Araguaia', 'avaliador': 'AET tecnico', 'estilo': 'desfoque',
        'postos': [
            {'setor': 'Operacional', 'funcao': 'Ajudante', 'atividade': 'Auxiliar no preparo do canteiro de obra.',
             'mobiliario': 'Pá, enxada.',
             'riscos': [{'id': 'ho_carga', 'p': 2, 's': 2}, {'id': 'ho_pe', 'p': 2, 's': 2},
                        {'id': 'carga', 'p': 3, 's': 3}],   # id do modelo da casa: ignorado
             'fotos': [{'img': img, 'legenda': 'Capina manual', 'rostos': 1, 'manuais': 0}]},
            {'setor': 'Administrativo', 'funcao': 'Encarregado Administrativo', 'atividade': 'Supervisionar a equipe.',
             'riscos': [{'id': 'ho_assento', 'p': 2, 's': 3, 'detalhe': 'Trocar a cadeira por uma com regulagem'}],
             'fotos': []},
        ],
    }


def test_tela_no_modelo_ho_traz_os_fatores_e_a_matriz_dele():
    html = _cliente('tecnico').get('/controle/aet-campo?modelo=ho').get_data(as_text=True)
    assert 'metodologia do Henrique (HO)' in html
    assert 'Uso frequente de pedais' in html and 'Substancial' in html  # o JSON da tela escapa acento
    # a opção da tela é montada com ' · ': sem ele saía "2 · undefined" (visto no print de 13/12)
    assert '"B \\u00b7 Improv\\u00e1vel"' in html and '"II \\u00b7 Pequeno"' in html
    casa = _cliente('tecnico').get('/controle/aet-campo').get_data(as_text=True)
    assert 'trocar para a metodologia do Henrique (HO)' in casa
    assert 'Uso frequente de pedais' not in casa


def test_documento_no_modelo_ho():
    r = _cliente('tecnico').post('/controle/aet-campo/documento', json=_payload_ho(_foto(com_exif=True)))
    assert r.status_code == 200, r.get_data(as_text=True)[:400]
    assert r.mimetype == DOCX
    z = zipfile.ZipFile(io.BytesIO(r.data))
    assert z.testzip() is None
    for parte in z.namelist():
        if parte.endswith(('.xml', '.rels')):
            ET.fromstring(z.read(parte))
    doc = z.read('word/document.xml').decode('utf-8')
    for trecho in ('ANÁLISE ERGONÔMICA DO TRABALHO', 'HWN ENGENHARIA LTDA', 'Obra 139', '6. Setores / Cargo',
                   '6.1 OPERACIONAL / Ajudante', '6.2 ADMINISTRATIVO / Encarregado Administrativo',
                   'Levantamento e transporte manual de cargas ou volumes', 'B – Improvável', 'II – Pequeno',
                   '>Tolerável<', '>Atenção<', 'Risco não evidente', 'Em anexo', 'Descrição da Atividade',
                   'Pá, enxada.', 'Intervenções',
                   'Treinamento sobre técnicas adequadas de levantamento e transporte manual de cargas',
                   'Trocar a cadeira por uma com regulagem', '7. Recomendações gerais',
                   '8.1 Modelo de check list – Cadeira', 'Capina manual', 'Índice', 'Responsável técnico'):
        assert trecho in doc, trecho
    # a seção 5 (matriz) começa em página nova: a tabela não quebra no meio (visto no documento de 13/12)
    i5 = doc.rindex('5. Perigos e riscos ergonômicos')  # a primeira ocorrência é a do índice
    assert '<w:pageBreakBefore/>' in doc[max(0, i5 - 300):i5]
    # o fator do modelo da casa (id 'carga') não entra no documento HO
    assert '9. Diagnóstico de Riscos Ergonômicos' not in doc
    assert 'metodologia da AET do Henrique' in z.read('word/footer1.xml').decode('utf-8')
    assert [n for n in z.namelist() if n.startswith('word/media/foto')] == ['word/media/foto1.jpeg']
