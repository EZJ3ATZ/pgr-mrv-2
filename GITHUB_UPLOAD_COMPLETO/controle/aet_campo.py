# -*- coding: utf-8 -*-
"""AET DE CAMPO — protótipo para a reunião de quarta, 16/12/2026 (Henrique e Bernardo).

Pedido do Henrique (Higiene Ocupacional e Ergonomia) na reunião de 10/12/2026:
"eu queria análise ergonômica dentro do sistema", "eu tiro foto dentro do sistema
e já cai automático lá na minha formatação", e o que travava era "tampar o rosto
da pessoa, com a bolinha ou desfocar". Um sistema só para o técnico, sem sair de
um app para entrar em outro.

  GET  /controle/aet-campo            tela do técnico (celular primeiro; serve no notebook)
  POST /controle/aet-campo/documento  devolve o .docx da AET com o que a tela mandou

SEM BANCO: nenhuma tabela, nenhuma migração, nenhuma gravação. O rascunho fica no
aparelho (IndexedDB) e o POST manda tudo de uma vez — dados e fotos JÁ borradas,
em JPEG. O rosto é achado e coberto no navegador (MediaPipe FaceDetector, modelo
blaze_face_short_range); a foto ORIGINAL nunca sai do celular. Mesmo assim o
servidor regrava cada JPEG com o Pillow: joga fora EXIF/GPS e recusa o que não
for imagem.

Formato do documento: o das AETs que a Ergonomia emitiu em mai–jun/2026 (capa,
Referências Normativas, 1. Dados da Instituição ... 16. Anexos; no item 9, a
tabela Perigo × Embasamento × Probabilidade × Severidade × Classificação, com a
matriz 5×5 da ISO 31010, e as fotos de evidência por posto). O modelo oficial da
Ergonomia ainda não chegou: o rodapé avisa que é rascunho de campo.

Acesso: qualquer papel logado abre pela URL; o link no menu é só de admin e
coordenação enquanto for protótipo (templates/index.html).
"""
import base64
import binascii
import io
import logging
import re
import unicodedata
import zipfile
from datetime import date, datetime, timezone
from xml.sax.saxutils import escape as _escape

from flask import jsonify, render_template, request, send_file, url_for
from flask_login import current_user, login_required

log = logging.getLogger(__name__)

DOCX_MIME = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'

# Detector de rosto que roda NO NAVEGADOR. Bundle e wasm têm de ser da mesma
# versão (travada; 1.2.3 é de 11/11/2026). cdn.jsdelivr.net já está no
# script-src da CSP (app.py) e o .tflite chega por fetch (connect-src https:).
MEDIAPIPE = {
    'bundle': 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@1.2.3/vision_bundle.mjs',
    'wasm': 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@1.2.3/wasm',
    'modelo': ('https://storage.googleapis.com/mediapipe-models/face_detector/'
               'blaze_face_short_range/float16/1/blaze_face_short_range.tflite'),
}

# ── Vocabulário da AET (o mesmo da tela e do documento) ─────────────────
GRUPOS = ('Biomecânicos', 'Mobiliários e Equipamentos', 'Organizacionais',
          'Ambientais', 'Psicossociais / Cognitivos')

# (id, rótulo na tela, grupo na tabela do item 9, perigo como sai no documento,
#  ferramentas que embasam, embasamento quando nenhuma delas foi aplicada)
RISCOS = (
    ('postura', 'Postura', 'Biomecânicos',
     'Postura inadequada ou mantida por longos períodos',
     ('RULA', 'REBA', 'OWAS', 'Checklist de Couto'), 'Observação de campo'),
    ('repetitividade', 'Repetitividade', 'Biomecânicos',
     'Movimentos repetitivos de membros superiores',
     ('Moore e Garg', 'Checklist de Couto'), 'Observação de campo'),
    ('carga', 'Levantamento de carga', 'Biomecânicos',
     'Levantamento e transporte manual de cargas',
     ('NIOSH',), 'Observação de campo'),
    ('mobiliario', 'Mobiliário', 'Mobiliários e Equipamentos',
     'Mobiliário ou equipamento inadequado',
     ('Checklist de Couto',), 'Observação de campo'),
    ('iluminacao', 'Iluminação', 'Ambientais',
     'Iluminação inadequada para a tarefa', (), 'Avaliação qualitativa'),
    ('ruido', 'Ruído', 'Ambientais',
     'Ruído que prejudica a atenção ou a comunicação', (), 'Avaliação qualitativa'),
    ('temperatura', 'Temperatura', 'Ambientais',
     'Desconforto térmico', (), 'Avaliação qualitativa'),
    ('organizacao', 'Organização do trabalho', 'Organizacionais',
     'Ritmo, metas ou conteúdo das tarefas', ('Entrevista',), 'Entrevista / observação'),
    ('pausas', 'Pausas', 'Organizacionais',
     'Pausas insuficientes ou não programadas', ('Entrevista',), 'Entrevista / observação'),
    ('queixas', 'Queixas relatadas', 'Biomecânicos',
     'Queixas de dor ou desconforto relatadas pelos trabalhadores',
     ('Entrevista',), 'Entrevista'),
)
_RISCO = {r[0]: r for r in RISCOS}

METODOS = ('Checklist de Couto', 'RULA', 'REBA', 'NIOSH', 'Moore e Garg', 'OWAS',
           'COPSOQ', 'Entrevista')
_METODO_TEXTO = {
    'Checklist de Couto': 'triagem de fatores biomecânicos, de mobiliário e de organização do trabalho',
    'RULA': 'postura de membros superiores, pescoço e tronco',
    'REBA': 'postura de corpo inteiro',
    'NIOSH': 'limite de peso recomendado no levantamento manual de cargas',
    'Moore e Garg': 'risco por repetitividade em mãos, punhos e cotovelos (Strain Index)',
    'OWAS': 'posturas de tronco, braços e pernas',
    'COPSOQ': 'questionário de riscos psicossociais',
    'Entrevista': 'relato dos trabalhadores sobre a tarefa real, queixas e organização do trabalho',
}

# Campos do método com opção fechada (select na tela). Valor fora da lista vira vazio.
OPCOES = {
    'postura': ('Sentado', 'Em pé', 'Alternada (sentado e em pé)', 'Em pé com deslocamento',
                'Agachado ou ajoelhado', 'Tronco inclinado ou flexionado'),
    'esforco_fisico': ('Leve', 'Moderado', 'Pesado'),
    'esforco_mental': ('Baixo', 'Médio', 'Alto'),
    'ritmo': ('Livre', 'Semi-livre', 'Imposto (máquina, fila ou meta)'),
    'pausas': ('Programadas (almoço e intervalos)', 'Só o intervalo de almoço',
               'Livres, conforme a necessidade', 'Sem pausas definidas'),
    'horas_extras': ('Não há', 'Eventuais', 'Frequentes'),
}
# Campos de texto livre do posto e o limite de cada um.
TEXTOS_POSTO = {
    'setor': 120, 'funcao': 120, 'ghe': 60, 'atividade': 2000, 'tarefa_real': 2000,
    'jornada': 200, 'mobiliario': 1000, 'resultado_metodos': 1000, 'queixas': 1000,
    'verbalizacao': 1000, 'observacao': 3000, 'recomendacao': 3000,
}

# Matriz de risco das AETs da casa (ISO 31010): probabilidade 1..5 (A..E) ×
# severidade 1..5 (I..V). Conferida contra o documento: P2×S2 = Baixo, P3×S2 = Moderado.
MATRIZ = {
    5: ('Alto', 'Alto', 'Crítico', 'Crítico', 'Crítico'),
    4: ('Moderado', 'Alto', 'Alto', 'Crítico', 'Crítico'),
    3: ('Baixo', 'Moderado', 'Alto', 'Crítico', 'Crítico'),
    2: ('Baixo', 'Baixo', 'Moderado', 'Alto', 'Crítico'),
    1: ('Baixo', 'Baixo', 'Moderado', 'Alto', 'Alto'),
}
PROBABILIDADE = {1: 'A · Muito improvável', 2: 'B · Improvável', 3: 'C · Possível',
                 4: 'D · Provável', 5: 'E · Muito provável'}
SEVERIDADE = {1: 'I · Insignificante', 2: 'II · Pequeno', 3: 'III · Significante',
              4: 'IV · Grande', 5: 'V · Catastrófico'}
_ORDEM_CLASSE = {'Baixo': 1, 'Moderado': 2, 'Alto': 3, 'Crítico': 4}
_COR_CLASSE = {'Baixo': '92D050', 'Moderado': '8DB4E2', 'Alto': 'FFC000', 'Crítico': 'FF6B6B'}


def classificar(p, s):
    """Classificação da matriz, ou '' se faltar probabilidade ou severidade."""
    if p in MATRIZ and isinstance(s, int) and 1 <= s <= 5:
        return MATRIZ[p][s - 1]
    return ''


# ── Limites do que a tela pode mandar ───────────────────────────────────
MAX_POSTOS = 30
MAX_FOTOS_POSTO = 10
MAX_FOTOS = 60
MAX_FOTO_BYTES = 4 * 1024 * 1024
MAX_FOTO_PIXELS = 13_000_000      # foto de celular de 12 MP passa; "bomba" de descompressão não
LADO_MAX = 1600                   # a tela já reduz; aqui só garante


# ── Normalização da entrada ─────────────────────────────────────────────
_PROIBIDOS_XML = re.compile('[\x00-\x08\x0b\x0c\x0e-\x1f\x7f￾￿]')


def _txt(v, limite):
    """Texto limpo para ir ao XML: sem caractere de controle nem surrogate solto."""
    if v is None:
        return ''
    s = str(v).replace('\r\n', '\n').replace('\r', '\n').replace('\t', ' ')
    s = _PROIBIDOS_XML.sub('', s)
    s = s.encode('utf-8', 'ignore').decode('utf-8')
    return s.strip()[:limite]


def _inteiro(v, minimo, maximo):
    if isinstance(v, bool):
        return None
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    return n if minimo <= n <= maximo else None


def _data(v):
    try:
        return datetime.strptime(str(v or '')[:10], '%Y-%m-%d').date()
    except ValueError:
        try:
            from .db import agora_brt
            return agora_brt().date()
        except Exception:
            return date.today()


_DATA_URL = re.compile(r'^data:image/(jpeg|jpg|png|webp);base64,', re.I)


def foto_limpa(data_url):
    """data URL da tela -> (jpeg regravado, largura, altura).

    Regravar pelo Pillow é o que garante que só imagem entra no documento e que
    EXIF (GPS, aparelho, data) não vai junto. Levanta ValueError se não servir."""
    s = data_url if isinstance(data_url, str) else ''
    m = _DATA_URL.match(s)
    if not m:
        raise ValueError('foto em formato inválido')
    try:
        bruto = base64.b64decode(s[m.end():], validate=True)
    except (binascii.Error, ValueError):
        raise ValueError('foto em formato inválido')
    if not bruto or len(bruto) > MAX_FOTO_BYTES:
        raise ValueError('foto maior que o limite de 4 MB')
    from PIL import Image, ImageOps
    try:
        im = Image.open(io.BytesIO(bruto))
        if im.format not in ('JPEG', 'PNG', 'WEBP'):
            raise ValueError('foto em formato inválido')
        w, h = im.size
        if w < 1 or h < 1 or w * h > MAX_FOTO_PIXELS:
            raise ValueError('foto com tamanho inválido')
        im = ImageOps.exif_transpose(im)
        if im.mode != 'RGB':
            im = im.convert('RGB')
        if max(im.size) > LADO_MAX:
            im.thumbnail((LADO_MAX, LADO_MAX))
        saida = io.BytesIO()
        im.save(saida, 'JPEG', quality=85, optimize=True)
    except ValueError:
        raise
    except Exception:
        raise ValueError('foto ilegível')
    return saida.getvalue(), im.size[0], im.size[1]


def normalizar(p):
    """Valida e limpa o que a tela mandou. Levanta ValueError com a mensagem
    que vai para o técnico."""
    if not isinstance(p, dict):
        raise ValueError('Envie os dados da AET em JSON.')
    empresa = _txt(p.get('empresa'), 160)
    if not empresa:
        raise ValueError('Informe a empresa.')
    postos_in = p.get('postos')
    if not isinstance(postos_in, list) or not postos_in:
        raise ValueError('Inclua pelo menos um posto de trabalho.')
    if len(postos_in) > MAX_POSTOS:
        raise ValueError(f'No máximo {MAX_POSTOS} postos por documento.')

    dados = {
        'empresa': empresa,
        'os': _txt(p.get('os'), 60),
        'cnpj': _txt(p.get('cnpj'), 30),
        'endereco': _txt(p.get('endereco'), 200),
        'acompanhante': _txt(p.get('acompanhante'), 120),
        'avaliador': _txt(p.get('avaliador'), 120),
        'data': _data(p.get('data')),
        'estilo': 'bolinha' if p.get('estilo') == 'bolinha' else 'desfoque',
        # 13/12/2026: 'ho' = metodologia da AET do Henrique (aet_ho.py); senão, a das AETs da Ergonomia
        'modelo': 'ho' if p.get('modelo') == 'ho' else 'casa',
        'postos': [],
    }
    if dados['modelo'] == 'ho':
        from .aet_ho import FATOR_HO, FATORES_HO, nivel
        catalogo, ordem, classifica = FATOR_HO, [f[0] for f in FATORES_HO], nivel
    else:
        catalogo, ordem, classifica = _RISCO, [x[0] for x in RISCOS], classificar
    total_fotos = 0
    for n, ps in enumerate(postos_in, 1):
        if not isinstance(ps, dict):
            raise ValueError(f'Posto {n}: dados inválidos.')
        posto = {k: _txt(ps.get(k), lim) for k, lim in TEXTOS_POSTO.items()}
        if not (posto['setor'] or posto['funcao']):
            raise ValueError(f'Posto {n}: informe o setor ou a função.')
        for campo, opcoes in OPCOES.items():
            v = _txt(ps.get(campo), 80)
            posto[campo] = v if v in opcoes else ''
        posto['trabalhadores'] = _inteiro(ps.get('trabalhadores'), 0, 99999)
        metodos = ps.get('metodos') if isinstance(ps.get('metodos'), list) else []
        posto['metodos'] = [m for m in METODOS if m in metodos]

        riscos, vistos = [], set()
        for r in ps.get('riscos') if isinstance(ps.get('riscos'), list) else []:
            if not isinstance(r, dict):
                continue
            rid = r.get('id')
            if rid not in catalogo or rid in vistos:
                continue
            vistos.add(rid)
            pr, sv = _inteiro(r.get('p'), 1, 5), _inteiro(r.get('s'), 1, 5)
            riscos.append({'id': rid, 'p': pr, 's': sv, 'classe': classifica(pr, sv),
                           'detalhe': _txt(r.get('detalhe'), 300)})
        # na ordem da lista padrão, não na ordem do clique
        posto['riscos'] = sorted(riscos, key=lambda r: ordem.index(r['id']))

        fotos_in = ps.get('fotos') if isinstance(ps.get('fotos'), list) else []
        if len(fotos_in) > MAX_FOTOS_POSTO:
            raise ValueError(f'Posto {n}: no máximo {MAX_FOTOS_POSTO} fotos.')
        total_fotos += len(fotos_in)
        if total_fotos > MAX_FOTOS:
            raise ValueError(f'No máximo {MAX_FOTOS} fotos por documento.')
        fotos = []
        for k, f in enumerate(fotos_in, 1):
            if not isinstance(f, dict):
                raise ValueError(f'Posto {n}, foto {k}: dados inválidos.')
            try:
                jpeg, w, h = foto_limpa(f.get('img'))
            except ValueError as e:
                raise ValueError(f'Posto {n}, foto {k}: {e}.')
            fotos.append({'jpeg': jpeg, 'w': w, 'h': h,
                          'legenda': _txt(f.get('legenda'), 200),
                          'rostos': _inteiro(f.get('rostos'), 0, 500) or 0,
                          'manuais': _inteiro(f.get('manuais'), 0, 500) or 0,
                          'estilo': 'bolinha' if f.get('estilo') == 'bolinha' else 'desfoque'})
        posto['fotos'] = fotos
        dados['postos'].append(posto)
    return dados


def nome_arquivo(dados):
    """AET_<EMPRESA>_<MM>_<AAAA>_campo.docx — o padrão de nome das AETs da casa."""
    base = unicodedata.normalize('NFKD', dados['empresa']).encode('ascii', 'ignore').decode()
    base = re.sub(r'[^A-Za-z0-9]', '', base).upper()[:40] or 'EMPRESA'
    d = dados['data']
    return f'AET_{base}_{d:%m}_{d:%Y}_campo.docx'


# ── Montagem do .docx (OOXML à mão, como os outros geradores do projeto) ──
_NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
       'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
       'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
       'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
       'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"')
_REL_IMG = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/image'
_XML_DECL = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'

LARGURA_UTIL = 9638          # A4 (11906 twips) menos 2 cm de margem de cada lado
EMU_CM = 360000
_TEAL = '1B6B6B'
_CINZA_CAB = 'D9D9D9'
_CINZA_GRUPO = 'F2F2F2'

_MESES = ('janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto',
          'setembro', 'outubro', 'novembro', 'dezembro')


def _x(s):
    return _escape(str(s), {'"': '&quot;'})


def _r(texto, b=False, i=False, cor=None, tam=None):
    """Runs de texto; quebra de linha vira <w:br/>."""
    pr = ''
    if b:
        pr += '<w:b/><w:bCs/>'
    if i:
        pr += '<w:i/><w:iCs/>'
    if cor:
        pr += f'<w:color w:val="{cor}"/>'
    if tam:
        pr += f'<w:sz w:val="{tam}"/><w:szCs w:val="{tam}"/>'
    rpr = f'<w:rPr>{pr}</w:rPr>' if pr else ''
    out = []
    for k, parte in enumerate(str(texto).split('\n')):
        if k:
            out.append(f'<w:r>{rpr}<w:br/></w:r>')
        if parte:
            out.append(f'<w:r>{rpr}<w:t xml:space="preserve">{_x(parte)}</w:t></w:r>')
    return ''.join(out)


def _p(runs='', estilo=None, jc=None, antes=None, depois=None, keep=False,
       quebra=False, ind=None):
    pr = ''
    if estilo:
        pr += f'<w:pStyle w:val="{estilo}"/>'
    if keep:
        pr += '<w:keepNext/>'
    if quebra:
        pr += '<w:pageBreakBefore/>'
    if antes is not None or depois is not None:
        pr += ('<w:spacing' + (f' w:before="{antes}"' if antes is not None else '')
               + (f' w:after="{depois}"' if depois is not None else '') + '/>')
    if ind:
        pr += f'<w:ind w:left="{ind}"/>'
    if jc:
        pr += f'<w:jc w:val="{jc}"/>'
    return f'<w:p>{"<w:pPr>" + pr + "</w:pPr>" if pr else ""}{runs}</w:p>'


def _e(itens):
    """['a', 'b', 'c'] -> 'a, b e c'"""
    return itens[0] if len(itens) == 1 else ', '.join(itens[:-1]) + ' e ' + itens[-1]


def _rotulo(rotulo, valor):
    """'Rótulo: valor' com o rótulo em negrito (padrão do item 9 das AETs)."""
    return _p(_r(rotulo + ': ', b=True) + _r(valor), depois=80)


def _tc(conteudo, largura, fill=None, span=1, valign='center'):
    pr = f'<w:tcW w:w="{largura}" w:type="dxa"/>'
    if span > 1:
        pr += f'<w:gridSpan w:val="{span}"/>'
    if fill:
        pr += f'<w:shd w:val="clear" w:color="auto" w:fill="{fill}"/>'
    if valign:
        pr += f'<w:vAlign w:val="{valign}"/>'
    return f'<w:tc><w:tcPr>{pr}</w:tcPr>{conteudo or "<w:p/>"}</w:tc>'


def _tr(celulas, cabecalho=False):
    pr = '<w:cantSplit/>' + ('<w:tblHeader/>' if cabecalho else '')
    return f'<w:tr><w:trPr>{pr}</w:trPr>{"".join(celulas)}</w:tr>'


def _tbl(linhas, larguras, bordas=True):
    lados = ('top', 'left', 'bottom', 'right', 'insideH', 'insideV')
    if bordas:
        bd = ''.join(f'<w:{l} w:val="single" w:sz="4" w:space="0" w:color="A6A6A6"/>' for l in lados)
    else:
        bd = ''.join(f'<w:{l} w:val="nil"/>' for l in lados)
    grade = ''.join(f'<w:gridCol w:w="{w}"/>' for w in larguras)
    return (f'<w:tbl><w:tblPr><w:tblW w:w="{sum(larguras)}" w:type="dxa"/><w:jc w:val="center"/>'
            f'<w:tblBorders>{bd}</w:tblBorders><w:tblLayout w:type="fixed"/>'
            '<w:tblCellMar><w:top w:w="45" w:type="dxa"/><w:left w:w="85" w:type="dxa"/>'
            '<w:bottom w:w="45" w:type="dxa"/><w:right w:w="85" w:type="dxa"/></w:tblCellMar>'
            '<w:tblLook w:val="04A0" w:firstRow="1" w:lastRow="0" w:firstColumn="1" '
            'w:lastColumn="0" w:noHBand="0" w:noVBand="1"/></w:tblPr>'
            f'<w:tblGrid>{grade}</w:tblGrid>{"".join(linhas)}</w:tbl>')


def _cel_txt(texto, largura, b=False, fill=None, jc=None, tam=18, span=1, cor=None, i=False, keep=False):
    return _tc(_p(_r(texto, b=b, tam=tam, cor=cor, i=i), jc=jc, antes=0, depois=0, keep=keep),
               largura, fill=fill, span=span)


def _desenho(rid, cx, cy, did, nome, descr):
    return ('<w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0">'
            f'<wp:extent cx="{cx}" cy="{cy}"/><wp:effectExtent l="0" t="0" r="0" b="0"/>'
            f'<wp:docPr id="{did}" name="{_x(nome)}" descr="{_x(descr)}"/>'
            '<wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/></wp:cNvGraphicFramePr>'
            '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            f'<pic:pic><pic:nvPicPr><pic:cNvPr id="{did}" name="{_x(nome)}"/><pic:cNvPicPr/></pic:nvPicPr>'
            f'<pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic>'
            '</a:graphicData></a:graphic></wp:inline></w:drawing>')


def _encaixar(w, h, larg_cm, alt_cm):
    """Tamanho em EMU que cabe na caixa larg × alt mantendo a proporção."""
    cx = larg_cm * EMU_CM
    cy = cx * h / w
    if cy > alt_cm * EMU_CM:
        cy = alt_cm * EMU_CM
        cx = cy * w / h
    return int(cx), int(cy)


class _Pacote:
    """Acumula as fotos (word/media) e os vínculos do document.xml.rels."""

    def __init__(self):
        self.midias = []
        self.rels = []
        self._desenho_id = 0

    def foto(self, foto, larg_cm, alt_cm, descr):
        n = len(self.midias) + 1
        nome = f'foto{n}.jpeg'
        rid = f'rIdFoto{n}'
        self.midias.append((nome, foto['jpeg']))
        self.rels.append((rid, _REL_IMG, f'media/{nome}'))
        self._desenho_id += 1
        cx, cy = _encaixar(foto['w'], foto['h'], larg_cm, alt_cm)
        return _desenho(rid, cx, cy, self._desenho_id, nome, descr)


def _rotulo_posto(posto):
    partes = []
    if posto['setor']:
        partes.append(f"Setor: {posto['setor']}")
    if posto['funcao']:
        partes.append(f"Função: {posto['funcao']}")
    titulo = ' — '.join(partes)
    if posto['ghe']:
        titulo += f" (GHE {posto['ghe']})"
    return titulo


def _embasamento(risco, posto):
    _id, _rot, _grupo, _perigo, metodos, padrao = _RISCO[risco['id']]
    aplicados = [m for m in metodos if m in posto['metodos']]
    return ' / '.join(aplicados) if aplicados else padrao


def _classe_maior(riscos):
    classes = [r['classe'] for r in riscos if r['classe']]
    return max(classes, key=lambda c: _ORDEM_CLASSE[c]) if classes else ''


def _tabela_riscos(posto):
    larg = (3050, 2250, 1250, 1200, 1888)
    cab = _tr([_cel_txt(t, w, b=True, fill=_CINZA_CAB, jc='center')
               for t, w in zip(('Perigo', 'Embasamento', 'Probabilidade', 'Severidade',
                                'Classificação do Risco'), larg)], cabecalho=True)
    linhas = [cab]
    for grupo in GRUPOS:
        do_grupo = [r for r in posto['riscos'] if _RISCO[r['id']][2] == grupo]
        if not do_grupo:
            linhas.append(_tr([_cel_txt(f'{grupo} - Não identificado no levantamento', sum(larg),
                                        b=True, fill=_CINZA_GRUPO, span=5)]))
            continue
        linhas.append(_tr([_cel_txt(grupo, sum(larg), b=True, fill=_CINZA_GRUPO, span=5)]))
        for r in do_grupo:
            perigo = _r(_RISCO[r['id']][3], tam=18)
            if r['detalhe']:
                perigo += _r(f" — {r['detalhe']}", i=True, tam=16, cor='595959')
            classe = r['classe'] or 'A classificar'
            linhas.append(_tr([
                _tc(_p(perigo, antes=0, depois=0), larg[0]),
                _cel_txt(_embasamento(r, posto), larg[1], jc='center'),
                _cel_txt(str(r['p']) if r['p'] else '—', larg[2], jc='center'),
                _cel_txt(str(r['s']) if r['s'] else '—', larg[3], jc='center'),
                _cel_txt(classe, larg[4], jc='center', b=bool(r['classe']),
                         fill=_COR_CLASSE.get(r['classe']), i=not r['classe']),
            ]))
    return _tbl(linhas, larg)


def _tabela_matriz():
    larg = (2238,) + (1480,) * 5
    sev = [SEVERIDADE[s] for s in range(1, 6)]
    # keepNext em toda linha menos a última: a matriz não se parte entre páginas
    linhas = [
        _tr([_cel_txt('Probabilidade (chance)', larg[0], b=True, fill=_CINZA_CAB, jc='center', keep=True),
             _cel_txt('Severidade (impacto)', sum(larg[1:]), b=True, fill=_CINZA_CAB,
                      jc='center', span=5, keep=True)], cabecalho=True),
        _tr([_cel_txt('', larg[0], fill=_CINZA_CAB, keep=True)]
            + [_cel_txt(t.replace(' · ', '\n'), w, b=True, fill=_CINZA_GRUPO, jc='center', tam=16, keep=True)
               for t, w in zip(sev, larg[1:])], cabecalho=True),
    ]
    for p in range(5, 0, -1):
        cel = [_cel_txt(PROBABILIDADE[p].replace(' · ', ' (' + str(p) + ') · ', 1)
                        .replace(' · ', '\n'), larg[0], b=True, fill=_CINZA_GRUPO, tam=16, keep=p > 1)]
        for s in range(1, 6):
            c = MATRIZ[p][s - 1]
            cel.append(_cel_txt(c, larg[s], jc='center', fill=_COR_CLASSE[c], tam=16, keep=p > 1))
        linhas.append(_tr(cel))
    return _tbl(linhas, larg)


def _tabela_fotos(pacote, posto, n_posto):
    fotos = posto['fotos']
    if not fotos:
        return _p(_r('Sem registro fotográfico deste posto.', i=True, cor='595959'))
    larg = (4819, 4819)
    linhas = []
    for k in range(0, len(fotos), 2):
        cel = []
        for j, foto in enumerate(fotos[k:k + 2]):
            num = k + j + 1
            leg = f'Foto {n_posto}.{num}' + (f" — {foto['legenda']}" if foto['legenda'] else '')
            desenho = pacote.foto(foto, 8.0, 7.6, leg)
            cel.append(_tc(_p(f'<w:r>{desenho}</w:r>', jc='center', antes=60, depois=40)
                           + _p(_r(leg, i=True, tam=16, cor='595959'), jc='center', depois=120),
                           larg[j], valign='top'))
        if len(cel) == 1:
            cel.append(_tc('', larg[1]))
        linhas.append(_tr(cel))
    return _tbl(linhas, larg, bordas=False)


def _secao(numero_titulo, quebra=False):
    return _p(_r(numero_titulo), estilo='Heading1', quebra=quebra)


def _documento_xml(dados, pacote):
    emp = dados['empresa']
    postos = dados['postos']
    d = dados['data']
    data_br = d.strftime('%d/%m/%Y')
    corpo = []
    add = corpo.append

    # ── Capa ─────────────────────────────────────────────────────────
    add(_p(_r('Análise Ergonômica do Trabalho', b=True, tam=48, cor='1F2937'), antes=4200, depois=120))
    add(_p(_r('NR 17 – Ergonomia (Portaria MTP n.º 4.219, de 20 de dezembro de 2022)', tam=22),
           depois=360))
    add(_p(_r(emp.upper(), b=True, tam=28, cor=_TEAL), depois=120))
    linha = f'Levantamento de campo em {data_br}'
    if dados['os']:
        linha += f" · OS {dados['os']}"
    add(_p(_r(linha, tam=20, cor='595959'), depois=3800))
    add(_tbl([_tr([_tc(
        _p(_r('Ocupacional Medicina e Segurança do Trabalho', b=True, cor='FFFFFF', tam=18),
           antes=80, depois=0)
        + _p(_r('(31) 3337-1919 · contato@ocupacional.com.br · ocupacional.com.br',
                cor='FFFFFF', tam=16), antes=0, depois=80),
        LARGURA_UTIL, fill='134E57')])], (LARGURA_UTIL,), bordas=False))

    # ── Referências normativas e sumário ─────────────────────────────
    add(_p(_r('Referências Normativas'), estilo='Heading1', quebra=True))
    for ref in ('NR 17 – Ergonomia (Portaria MTP n.º 4.219, de 20 de dezembro de 2022)',
                'NR 01 – Disposições gerais e gerenciamento de riscos ocupacionais',
                'ABNT NBR ISO 31010 – Técnicas para o processo de avaliação de riscos',
                'ACGIH (American Conference of Governmental Industrial Hygienists)',
                'NIOSH (National Institute for Occupational Safety and Health)',
                'OMS (Organização Mundial da Saúde) e OIT (Organização Internacional do Trabalho)',
                'Lei n.º 13.709/2018 – LGPD (registro fotográfico dos trabalhadores)'):
        add(_p(_r('•  ' + ref), ind=284, depois=60))

    secoes = ('Referências Normativas', '1. Dados da Instituição', '2. Introdução', '3. Objetivo',
              '4. Análise da Demanda', '5. Análise do funcionamento da organização',
              '6. Metodologia', '7. Análise da População de Trabalhadores',
              '8. Análise da Tarefa (Prescrita x Real)', '9. Diagnóstico de Riscos Ergonômicos',
              '10. Recomendações Ergonômicas', '11. Plano de Ação',
              '12. Síntese – Diagnóstico Ergonômico (item 9)',
              '13. Validade e Critério de Revisão da AET', '14. Considerações Finais',
              '15. Autores e Colaboradores', '16. Anexos')
    add(_p(_r('Sumário', b=True, tam=26, cor=_TEAL), antes=480, depois=120))
    # Campo TOC de verdade com as entradas já escritas: abre pronto e, no Word,
    # "Atualizar campo" põe os números de página.
    for k, s in enumerate(secoes):
        ini = ''
        if k == 0:
            ini = ('<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
                   '<w:r><w:instrText xml:space="preserve"> TOC \\o "1-1" \\h \\z \\u </w:instrText></w:r>'
                   '<w:r><w:fldChar w:fldCharType="separate"/></w:r>')
        fim = '<w:r><w:fldChar w:fldCharType="end"/></w:r>' if k == len(secoes) - 1 else ''
        add(_p(ini + _r(s) + fim, estilo='TOC1'))
    add(_p(_r('No Word: botão direito no sumário → Atualizar campo, para numerar as páginas.',
              i=True, tam=16, cor='808080'), antes=120))

    # ── 1. Dados da instituição ──────────────────────────────────────
    add(_secao('1. Dados da Instituição', quebra=True))
    larg = (2600, LARGURA_UTIL - 2600)
    linhas = []
    for rot, val in (('Empresa', emp), ('CNPJ', dados['cnpj']), ('Endereço / unidade', dados['endereco']),
                     ('Ordem de serviço', dados['os']), ('Data do levantamento', data_br),
                     ('Acompanhou a visita', dados['acompanhante'])):
        linhas.append(_tr([_cel_txt(rot, larg[0], b=True, fill=_CINZA_GRUPO, tam=20),
                           _cel_txt(val or '—', larg[1], tam=20)]))
    add(_tbl(linhas, larg))

    # ── 2 a 5. Textos da AET ─────────────────────────────────────────
    add(_secao('2. Introdução'))
    add(_p(_r('A Análise Ergonômica do Trabalho (AET) foi elaborada de acordo com a NR 17 (Portaria MTP '
              'n.º 4.219/2022). Ela levanta as condições de trabalho — aspectos biomecânicos, '
              'organizacionais, ambientais, cognitivos e psicossociais — das funções e postos analisados, '
              'para avaliar a adaptação dessas condições às características psicofisiológicas dos '
              'trabalhadores e orientar as melhorias necessárias. A AET integra o gerenciamento de riscos '
              'ocupacionais (NR 01) e deve estar articulada com o PGR da empresa.'), jc='both'))
    add(_secao('3. Objetivo'))
    add(_p(_r('Identificar e classificar os fatores de risco ergonômico dos postos avaliados e recomendar as '
              'intervenções necessárias no ambiente, no mobiliário, nos equipamentos e ferramentas e na '
              'organização do trabalho, de modo a preservar a saúde dos trabalhadores e prevenir distúrbios '
              'osteomusculares relacionados ao trabalho (LER/DORT) e agravos ligados a fatores '
              'psicossociais.'), jc='both'))
    add(_secao('4. Análise da Demanda'))
    demanda = f'Esta AET de {emp} foi realizada em atendimento à NR 17'
    demanda += f", conforme a OS {dados['os']}." if dados['os'] else '.'
    demanda += (' O levantamento de campo contou com a participação dos trabalhadores das funções '
                'avaliadas e confrontou a tarefa prescrita com a tarefa real observada, para diagnosticar '
                'as situações de trabalho e apontar a necessidade, ou não, de mudanças.')
    add(_p(_r(demanda), jc='both'))
    add(_secao('5. Análise do funcionamento da organização'))
    add(_p(_r('O funcionamento da organização — jornada, ritmo, pausas, metas e conteúdo das tarefas — foi '
              'observado em campo e está descrito, por setor, função e GHE, no diagnóstico do item 9.'),
           jc='both'))

    # ── 6. Metodologia ───────────────────────────────────────────────
    add(_secao('6. Metodologia'))
    add(_p(_r('A avaliação seguiu a análise individualizada dos postos e de seus ocupantes: avaliação '
              'ergonômica preliminar, levantamento em campo (observação da atividade, entrevista com os '
              'trabalhadores e registro fotográfico) e aplicação das ferramentas indicadas para cada posto. '
              'Os fatores de risco identificados foram classificados pela matriz de probabilidade × '
              'severidade (ABNT NBR ISO 31010) abaixo.'), jc='both'))
    add(_tabela_matriz())
    usados = [m for m in METODOS if any(m in p['metodos'] for p in postos)]
    add(_p(_r('Ferramentas aplicadas neste levantamento', b=True), antes=200, keep=True))
    if usados:
        for m in usados:
            add(_p(_r(f'{m}: ', b=True) + _r(_METODO_TEXTO[m] + '.'), ind=284, depois=60))
    else:
        add(_p(_r('Nenhuma ferramenta marcada em campo: a escolha fica com a Ergonomia na consolidação.',
                  i=True)))
    n_fotos = sum(len(p['fotos']) for p in postos)
    n_auto = sum(f['rostos'] for p in postos for f in p['fotos'])
    n_mao = sum(f['manuais'] for p in postos for f in p['fotos'])
    estilos = {f['estilo'] for p in postos for f in p['fotos']} or {dados['estilo']}
    como = {frozenset({'desfoque'}): 'desfocados',
            frozenset({'bolinha'}): 'cobertos com tarja oval (bolinha)'}.get(
        frozenset(estilos), 'desfocados ou cobertos com tarja oval (bolinha)')
    add(_p(_r('Registro fotográfico e LGPD', b=True), antes=200, keep=True))
    add(_p(_r(f'As fotos foram tiradas pelo próprio sistema, no celular do avaliador, e os rostos foram '
              f'{como} no aparelho antes de qualquer envio: o sistema acha os rostos sozinho e o técnico '
              f'confere e pode marcar áreas a mais à mão. A foto original não sai do celular e não é '
              f'armazenada (Lei n.º 13.709/2018 – LGPD). Neste levantamento: {n_fotos} foto(s), '
              f'{n_auto} rosto(s) achado(s) automaticamente e {n_mao} área(s) marcada(s) à mão.'),
           jc='both'))

    # ── 7. População ─────────────────────────────────────────────────
    add(_secao('7. Análise da População de Trabalhadores'))
    total = sum(p['trabalhadores'] or 0 for p in postos)
    pop = f'Postos avaliados: {len(postos)}.'
    if any(p['trabalhadores'] is not None for p in postos):
        pop += f' Trabalhadores nos postos avaliados (informado em campo): {total}.'
    add(_p(_r(pop)))
    add(_p(_r('Funções analisadas:', b=True), keep=True, depois=60))
    for p in postos:
        f = p['funcao'] or '(função não informada)'
        extra = f" — {p['setor']}" if p['setor'] else ''
        if p['trabalhadores'] is not None:
            extra += f" · {p['trabalhadores']} trabalhador(es)"
        add(_p(_r('•  ' + f + extra), ind=284, depois=40))

    # ── 8. Tarefa prescrita × real ───────────────────────────────────
    add(_secao('8. Análise da Tarefa (Prescrita x Real)'))
    for p in postos:
        add(_p(_r(_rotulo_posto(p), b=True), keep=True, antes=120, depois=60))
        add(_rotulo('Tarefa prescrita', p['atividade'] or 'Não registrada em campo.'))
        add(_rotulo('Tarefa real', p['tarefa_real'] or 'Não registrada em campo.'))

    # ── 9. Diagnóstico ───────────────────────────────────────────────
    add(_secao('9. Diagnóstico de Riscos Ergonômicos', quebra=True))
    add(_p(_r('Resultado do levantamento por posto: fatores de risco classificados na matriz do item 6, '
              'evidências fotográficas e observações de campo.'), jc='both'))
    for n, p in enumerate(postos, 1):
        add(_p(_r(f'9.{n}  {_rotulo_posto(p)}'), estilo='Heading2', quebra=n > 1))
        if p['trabalhadores'] is not None:
            add(_rotulo('Trabalhadores no posto', str(p['trabalhadores'])))
        add(_tabela_riscos(p))
        add(_p(_r('Evidências', b=True, tam=22), antes=200, keep=True))
        add(_tabela_fotos(pacote, p, n))
        if p['metodos'] or p['resultado_metodos']:
            add(_rotulo('Ferramentas aplicadas', ', '.join(p['metodos']) or '—'))
            if p['resultado_metodos']:
                add(_rotulo('Resultado', p['resultado_metodos']))
        if p['esforco_fisico']:
            add(_rotulo('Esforço físico', p['esforco_fisico']))
        if p['esforco_mental']:
            add(_rotulo('Esforço cognitivo / mental', p['esforco_mental']))
        if p['postura']:
            add(_rotulo('Postura do trabalhador', p['postura']))
        marcados = {r['id'] for r in p['riscos']}
        amb = (('iluminacao', 'iluminação'), ('ruido', 'ruído'), ('temperatura', 'temperatura'))
        com = [n for rid, n in amb if rid in marcados]
        sem = [n for rid, n in amb if rid not in marcados]
        frases = []
        if com:
            frases.append(f'fator de risco apontado em {_e(com)} (ver tabela)')
        if sem:
            frases.append(f'sem apontamento no levantamento para {_e(sem)}')
        texto = '; '.join(frases) + '.'
        add(_rotulo('Condições ambientais do trabalho', texto[0].upper() + texto[1:]))
        if p['mobiliario']:
            add(_rotulo('Mobiliário e equipamentos', p['mobiliario']))
        add(_rotulo('Queixas', p['queixas'] or ('Relatadas (ver tabela).' if 'queixas' in marcados
                                                else 'Não houve relatos no levantamento.')))
        org = [f'{rot}: {p[k]}' for k, rot in (('jornada', 'Turno / jornada'), ('ritmo', 'Ritmo de trabalho'),
                                               ('pausas', 'Pausas'), ('horas_extras', 'Horas extras'))
               if p[k]]
        if org:
            add(_rotulo('Organização do trabalho', '; '.join(org) + '.'))
        if p['verbalizacao']:
            add(_rotulo('Verbalização', f"“{p['verbalizacao']}”"))
        if p['observacao']:
            add(_rotulo('Observações / diagnóstico', p['observacao']))

    # ── 10. Recomendações ────────────────────────────────────────────
    add(_secao('10. Recomendações Ergonômicas', quebra=True))
    larg = (2300, 2500, LARGURA_UTIL - 4800)
    linhas = [_tr([_cel_txt(t, w, b=True, fill=_CINZA_CAB, jc='center')
                   for t, w in zip(('Setor', 'Função / Posto', 'Recomendação'), larg)], cabecalho=True)]
    for n, p in enumerate(postos, 1):
        rec = p['recomendacao'] or 'A definir pela Ergonomia.'
        linhas.append(_tr([_cel_txt(p['setor'] or '—', larg[0]),
                           _cel_txt(f"{p['funcao'] or '—'} (posto {n})", larg[1]),
                           _cel_txt(rec, larg[2], i=not p['recomendacao'])]))
    add(_tbl(linhas, larg))

    # ── 11. Plano de ação ────────────────────────────────────────────
    add(_secao('11. Plano de Ação'))
    add(_p(_r('Ações sugeridas a partir das recomendações do item 10; previsão e responsável a definir com a '
              'empresa.'), jc='both'))
    acoes = ['Divulgação da Análise Ergonômica do Trabalho aos trabalhadores']
    for p in postos:
        for ln in p['recomendacao'].split('\n'):
            ln = ln.strip().lstrip('-•*').strip()
            if ln and ln not in acoes:
                acoes.append(ln)
    larg = (5400, 1900, LARGURA_UTIL - 7300)
    linhas = [_tr([_cel_txt(t, w, b=True, fill=_CINZA_CAB, jc='center')
                   for t, w in zip(('Ação', 'Previsão', 'Responsável'), larg)], cabecalho=True)]
    for a in acoes:
        linhas.append(_tr([_cel_txt(a, larg[0]), _cel_txt('A definir', larg[1], jc='center'),
                           _cel_txt(emp, larg[2], jc='center')]))
    add(_tbl(linhas, larg))

    # ── 12. Síntese ──────────────────────────────────────────────────
    add(_secao('12. Síntese – Diagnóstico Ergonômico (item 9)'))
    larg = (2000, 2500, 3438, 1700)
    linhas = [_tr([_cel_txt(t, w, b=True, fill=_CINZA_CAB, jc='center')
                   for t, w in zip(('Setor', 'Funções envolvidas', 'Riscos identificados',
                                    'Classificação do Risco'), larg)], cabecalho=True)]
    for p in postos:
        if p['riscos']:
            riscos = '\n'.join(f"{_RISCO[r['id']][3]} — {r['classe'] or 'a classificar'}"
                               for r in p['riscos'])
        else:
            riscos = 'Nenhum fator de risco marcado em campo'
        maior = _classe_maior(p['riscos'])
        linhas.append(_tr([_cel_txt(p['setor'] or '—', larg[0]), _cel_txt(p['funcao'] or '—', larg[1]),
                           _cel_txt(riscos, larg[2], tam=16),
                           _cel_txt(maior or '—', larg[3], jc='center', b=bool(maior),
                                    fill=_COR_CLASSE.get(maior))]))
    add(_tbl(linhas, larg))

    # ── 13 a 16 ──────────────────────────────────────────────────────
    add(_secao('13. Validade e Critério de Revisão da AET', quebra=True))
    add(_p(_r('A NR 17 não fixa periodicidade para a AET: ela vale enquanto as condições analisadas se '
              'mantiverem e deve ser revista sempre que houver mudança no processo, no layout, no '
              'mobiliário, nos equipamentos ou na organização do trabalho (ritmo, jornada, metas, pausas), '
              'aumento de queixas ou de adoecimento relacionado a fatores ergonômicos, e na atualização do '
              'inventário de riscos do PGR (NR 01, item 1.5).'), jc='both'))
    add(_secao('14. Considerações Finais'))
    add(_p(_r('Este documento é um instrumento técnico de natureza dinâmica, a ser atualizado quando houver '
              'mudança nas condições de trabalho, na organização das atividades ou na identificação de novos '
              'riscos. As recomendações visam melhorar as condições de trabalho e prevenir agravos à saúde '
              'dos trabalhadores.'), jc='both'))
    add(_secao('15. Autores e Colaboradores'))
    campo = dados['avaliador'] or 'Avaliador de campo'
    if dados.get('registro_mte'):
        campo += f" — Reg. MTE {dados['registro_mte']}"
    add(_rotulo('Levantamento de campo', f'{campo} (Portal de Medições, {data_br})'))
    for papel in ('Responsável técnico pela elaboração da AET (Ergonomia)',
                  'Responsável pela aprovação da AET', 'Responsável legal da empresa'):
        add(_p(_r('_' * 52), antes=480, depois=0))
        add(_p(_r(papel, tam=18, cor='595959')))
    add(_p(_r(f'{_MESES[d.month - 1].capitalize()}/{d.year}', cor='595959'), antes=240))
    add(_secao('16. Anexos'))
    add(_p(_r('I. Checklists e planilhas das ferramentas aplicadas (a anexar pela Ergonomia).')))
    add(_p(_r('II. Certificados de calibração dos instrumentos, quando houver medição.')))

    sect = ('<w:sectPr><w:headerReference w:type="default" r:id="rIdCab"/>'
            '<w:footerReference w:type="default" r:id="rIdRod"/>'
            '<w:pgSz w:w="11906" w:h="16838"/>'
            '<w:pgMar w:top="1800" w:right="1134" w:bottom="1418" w:left="1134" w:header="567" '
            'w:footer="510" w:gutter="0"/></w:sectPr>')
    return f'{_XML_DECL}<w:document {_NS}><w:body>{"".join(corpo)}{sect}</w:body></w:document>'


def _cabecalho_xml(dados):
    logo = _desenho('rIdLogo', int(4.4 * EMU_CM), int(4.4 * EMU_CM * 98 / 720), 9001,
                    'logo-ocupacional.png', 'Ocupacional')
    titulo = f"Análise Ergonômica do Trabalho · {dados['empresa']}"
    return (f'{_XML_DECL}<w:hdr {_NS}><w:p><w:pPr><w:tabs><w:tab w:val="right" w:pos="{LARGURA_UTIL}"/>'
            '</w:tabs><w:spacing w:after="0"/></w:pPr>'
            f'<w:r>{logo}</w:r><w:r><w:tab/></w:r>{_r(titulo, tam=15, cor="808080")}</w:p>'
            '<w:p><w:pPr><w:pBdr><w:bottom w:val="single" w:sz="6" w:space="1" w:color="1B6B6B"/></w:pBdr>'
            '<w:spacing w:after="0"/></w:pPr></w:p></w:hdr>')


def _rodape_xml(modelo=None):
    num = '<w:rPr><w:b/><w:color w:val="FFFFFF"/><w:sz w:val="18"/><w:shd w:val="clear" w:color="auto" w:fill="1B6B6B"/></w:rPr>'
    aviso = ('Rascunho de campo gerado no Portal de Medições (protótipo) · estrutura das AETs da Ergonomia '
             '(mai–jun/2026) · conferência, revisão e assinatura pela Ergonomia')
    if modelo == 'ho':
        aviso = ('Rascunho de campo gerado no Portal de Medições · metodologia da AET do Henrique Oliveira (HO) · '
                 'conferência, revisão e assinatura pelo responsável técnico')
    return (f'{_XML_DECL}<w:ftr {_NS}>'
            '<w:p><w:pPr><w:spacing w:after="40"/><w:jc w:val="center"/></w:pPr>'
            f'<w:r>{num}<w:t xml:space="preserve">\u00a0\u00a0\u00a0</w:t></w:r>'
            f'<w:fldSimple w:instr=" PAGE "><w:r>{num}<w:t>1</w:t></w:r></w:fldSimple>'
            f'<w:r>{num}<w:t xml:space="preserve">\u00a0\u00a0\u00a0</w:t></w:r></w:p>'
            f'<w:p><w:pPr><w:spacing w:after="0"/><w:jc w:val="center"/></w:pPr>{_r(aviso, tam=13, cor="808080")}</w:p>'
            '</w:ftr>')


_ESTILOS = (_XML_DECL +
    '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
    '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:eastAsia="Calibri" '
    'w:cs="Calibri"/><w:sz w:val="21"/><w:szCs w:val="21"/><w:lang w:val="pt-BR" w:eastAsia="en-US" '
    'w:bidi="ar-SA"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="264" '
    'w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
    '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>'
    '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/>'
    '<w:next w:val="Normal"/><w:uiPriority w:val="9"/><w:qFormat/><w:pPr><w:keepNext/><w:keepLines/>'
    '<w:spacing w:before="320" w:after="120"/><w:outlineLvl w:val="0"/></w:pPr><w:rPr><w:b/><w:bCs/>'
    '<w:color w:val="1B6B6B"/><w:sz w:val="26"/><w:szCs w:val="26"/></w:rPr></w:style>'
    '<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/>'
    '<w:next w:val="Normal"/><w:uiPriority w:val="9"/><w:unhideWhenUsed/><w:qFormat/><w:pPr><w:keepNext/>'
    '<w:keepLines/><w:spacing w:before="200" w:after="120"/><w:outlineLvl w:val="1"/></w:pPr><w:rPr><w:b/>'
    '<w:bCs/><w:color w:val="145252"/><w:sz w:val="23"/><w:szCs w:val="23"/></w:rPr></w:style>'
    '<w:style w:type="paragraph" w:styleId="TOC1"><w:name w:val="toc 1"/><w:basedOn w:val="Normal"/>'
    '<w:next w:val="Normal"/><w:uiPriority w:val="39"/><w:unhideWhenUsed/><w:pPr><w:tabs>'
    '<w:tab w:val="right" w:leader="dot" w:pos="9628"/></w:tabs><w:spacing w:after="60"/></w:pPr></w:style>'
    '<w:style w:type="table" w:default="1" w:styleId="TableNormal"><w:name w:val="Normal Table"/>'
    '<w:uiPriority w:val="99"/><w:semiHidden/><w:unhideWhenUsed/><w:tblPr><w:tblInd w:w="0" w:type="dxa"/>'
    '<w:tblCellMar><w:top w:w="0" w:type="dxa"/><w:left w:w="108" w:type="dxa"/><w:bottom w:w="0" '
    'w:type="dxa"/><w:right w:w="108" w:type="dxa"/></w:tblCellMar></w:tblPr></w:style>'
    '</w:styles>')

_CONFIG = (_XML_DECL +
    '<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
    '<w:zoom w:percent="100"/><w:defaultTabStop w:val="708"/><w:hyphenationZone w:val="425"/>'
    '<w:characterSpacingControl w:val="doNotCompress"/><w:compat><w:compatSetting '
    'w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat>'
    '</w:settings>')


def _logo_png():
    import os
    caminho = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           'static', 'logo-ocupacional-print.png')
    with open(caminho, 'rb') as f:
        return f.read()


def gerar_docx(dados):
    """Monta o .docx da AET. `dados` é a saída de normalizar()."""
    pacote = _Pacote()
    if dados.get('modelo') == 'ho':
        from .aet_ho import documento_xml_ho
        documento = documento_xml_ho(dados, pacote)
    else:
        documento = _documento_xml(dados, pacote)
    agora = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    rels_doc = ''.join(f'<Relationship Id="{rid}" Type="{tipo}" Target="{alvo}"/>'
                       for rid, tipo, alvo in pacote.rels)
    base = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    partes = [
        ('[Content_Types].xml', _XML_DECL +
         '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
         '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
         '<Default Extension="xml" ContentType="application/xml"/>'
         '<Default Extension="jpeg" ContentType="image/jpeg"/>'
         '<Default Extension="png" ContentType="image/png"/>'
         '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
         '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
         '<Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>'
         '<Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>'
         '<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>'
         '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
         '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>'
         '</Types>'),
        ('_rels/.rels', _XML_DECL +
         '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
         f'<Relationship Id="rId1" Type="{base}/officeDocument" Target="word/document.xml"/>'
         '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/'
         'metadata/core-properties" Target="docProps/core.xml"/>'
         f'<Relationship Id="rId3" Type="{base}/extended-properties" Target="docProps/app.xml"/>'
         '</Relationships>'),
        ('docProps/core.xml', _XML_DECL +
         '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
         'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
         'xmlns:dcmitype="http://purl.org/dc/dcmitype/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
         f'<dc:title>{_x("Análise Ergonômica do Trabalho — " + dados["empresa"])}</dc:title>'
         '<dc:creator>Portal de Medições — AET de campo</dc:creator>'
         f'<dcterms:created xsi:type="dcterms:W3CDTF">{agora}</dcterms:created>'
         f'<dcterms:modified xsi:type="dcterms:W3CDTF">{agora}</dcterms:modified>'
         '</cp:coreProperties>'),
        ('docProps/app.xml', _XML_DECL +
         '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
         '<Application>Portal de Medições Ocupacional</Application></Properties>'),
        ('word/document.xml', documento),
        ('word/styles.xml', _ESTILOS),
        ('word/settings.xml', _CONFIG),
        ('word/header1.xml', _cabecalho_xml(dados)),
        ('word/footer1.xml', _rodape_xml(dados.get('modelo'))),
        ('word/_rels/document.xml.rels', _XML_DECL +
         '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
         f'<Relationship Id="rIdEstilos" Type="{base}/styles" Target="styles.xml"/>'
         f'<Relationship Id="rIdConfig" Type="{base}/settings" Target="settings.xml"/>'
         f'<Relationship Id="rIdCab" Type="{base}/header" Target="header1.xml"/>'
         f'<Relationship Id="rIdRod" Type="{base}/footer" Target="footer1.xml"/>'
         f'{rels_doc}</Relationships>'),
        ('word/_rels/header1.xml.rels', _XML_DECL +
         '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
         f'<Relationship Id="rIdLogo" Type="{_REL_IMG}" Target="media/logo-ocupacional.png"/>'
         '</Relationships>'),
    ]
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, 'w', zipfile.ZIP_DEFLATED) as z:
        for nome, conteudo in partes:
            z.writestr(nome, conteudo.encode('utf-8'))
        z.writestr('word/media/logo-ocupacional.png', _logo_png())
        for nome, blob in pacote.midias:
            z.writestr(f'word/media/{nome}', blob)
    return saida.getvalue()


# ── Sugestões para a tela (demandas abertas) ────────────────────────────
def sugestoes_demandas(limite=400):
    """Empresas e OS das demandas abertas, para o técnico não digitar do zero.
    Só leitura; se o banco falhar a tela abre sem sugestão."""
    try:
        from .db import get_db, row_to_dict
        with get_db() as conn:
            linhas = conn.execute(
                "SELECT d.numero_os AS os, e.nome AS empresa, e.cnpj AS cnpj "
                "FROM demandas d JOIN empresas e ON e.id = d.empresa_id "
                "WHERE COALESCE(d.status, '') NOT IN ('concluida', 'cancelada') "
                f"ORDER BY d.id DESC LIMIT {int(limite)}").fetchall()
        vistos, saida = set(), []
        for ln in linhas:
            d = row_to_dict(ln)
            chave = (d.get('os') or '', d.get('empresa') or '')
            if not chave[1] or chave in vistos:
                continue
            vistos.add(chave)
            saida.append({'os': _txt(d.get('os'), 60), 'empresa': _txt(d.get('empresa'), 160),
                          'cnpj': _txt(d.get('cnpj'), 30)})
        return saida
    except Exception as e:
        log.warning('[aet_campo] sugestões indisponíveis: %s', e)
        return []


def config_tela(modelo='casa'):
    """Tudo que a tela precisa, de uma fonte só (riscos, opções, matriz, detector)."""
    cfg = {
        'modelo': 'casa',
        'classes_css': {'Baixo': 'baixo', 'Moderado': 'moderado', 'Alto': 'alto', 'Crítico': 'critico'},
        'rotulo_detalhe': 'Detalhe (opcional)',
        'dica_detalhe': 'Ex.: flexão de tronco ao alcançar a prateleira baixa',
        'riscos': [{'id': r[0], 'rotulo': r[1], 'grupo': r[2]} for r in RISCOS],
        'metodos': list(METODOS),
        'opcoes': {k: list(v) for k, v in OPCOES.items()},
        'matriz': {str(p): list(v) for p, v in MATRIZ.items()},
        'probabilidade': {str(k): v for k, v in PROBABILIDADE.items()},
        'severidade': {str(k): v for k, v in SEVERIDADE.items()},
        'mediapipe': MEDIAPIPE,
        'url_documento': url_for('controle.aet_campo_documento'),
        'avaliador': getattr(current_user, 'nome', '') or '',
        'sugestoes': sugestoes_demandas(),
        'limites': {'postos': MAX_POSTOS, 'fotos_posto': MAX_FOTOS_POSTO, 'fotos': MAX_FOTOS,
                    'lado': LADO_MAX},
    }
    if modelo == 'ho':
        from .aet_ho import config_ho
        cfg.update(config_ho())
        cfg['modelo'] = 'ho'
    cfg['url_casa'] = '/controle/aet-campo'
    cfg['url_ho'] = '/controle/aet-campo?modelo=ho'
    return cfg


# ── Rotas ───────────────────────────────────────────────────────────────
def registrar_rotas(bp):
    @bp.route('/aet-campo/documento', methods=['POST'])
    @login_required
    def aet_campo_documento():
        p = request.get_json(silent=True)
        try:
            dados = normalizar(p)
        except ValueError as e:
            return jsonify({'ok': False, 'erro': str(e)}), 400
        # Registro MTE só quando o avaliador do documento é quem está logado:
        # nunca sai no documento o registro de outra pessoa.
        nome_logado = _txt(getattr(current_user, 'nome', ''), 120)
        dados['registro_mte'] = (_txt(getattr(current_user, 'registro_mte', ''), 40)
                                 if dados['avaliador'] and dados['avaliador'] == nome_logado else '')
        try:
            blob = gerar_docx(dados)
        except Exception:
            log.exception('[aet_campo] falha ao montar o docx')
            return jsonify({'ok': False, 'erro': 'Não foi possível montar o documento. Tente de novo.'}), 500
        return send_file(io.BytesIO(blob), mimetype=DOCX_MIME, as_attachment=True,
                         download_name=nome_arquivo(dados))

    def aet_campo_tela():
        return render_template('aet_campo.html',
                               cfg=config_tela('ho' if request.args.get('modelo') == 'ho' else 'casa'))

    # A TELA fica fora do before_request do blueprint, que responde 401 em JSON
    # para quem não está logado: página aberta pelo link precisa REDIRECIONAR
    # para o login. Mesmo endereço (/controle/aet-campo), regra no app.
    bp.record_once(lambda estado: estado.app.add_url_rule(
        '/controle/aet-campo', 'aet_campo_tela', login_required(aet_campo_tela)))
