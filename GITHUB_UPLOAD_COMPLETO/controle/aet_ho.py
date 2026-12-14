"""AET no modelo do Henrique (HO, 13/12/2026).

Pedido do Bernardo no grupo "Transição Henrique" (13/12, 19:58): "trazer a metodologia de construção do documento de
ergonomia do próprio Henrique para já iniciarmos". Base: a AET que o Henrique mandou no grupo (HWN Engenharia, Obra 139,
nov/2026, 61 páginas): por Setor / Cargo, fotos, tabela Risco × Fator de risco × Probabilidade (A a E) × Severidade
(I a V) × Nível de risco (matriz 5×5 da NBR ISO 31010, níveis Trivial a Intolerável), descrição da atividade,
equipamentos e ferramentas e a tabela de Intervenções (fator → ação). Fecha com recomendações gerais e o checklist da
cadeira. O vocabulário abaixo é o que aparece no documento dele; os fatores marcados "extra" completam a NR-17 e ficam
no fim da lista.
"""
from __future__ import annotations

GRUPOS_HO = ('Biomecânicos', 'Mobiliário e Equipamentos', 'Ambientais', 'Organizacionais', 'Psicossociais')

# (id, fator de risco como sai no documento, grupo, intervenção padrão)
FATORES_HO = (
    ('ho_sentada', 'Postura sentada', 'Biomecânicos', 'Orientação sobre postura adequada'),
    ('ho_pe', 'Postura de pé', 'Biomecânicos', 'Orientação sobre postura adequada'),
    ('ho_deslocamento', 'Frequente deslocamento a pé', 'Biomecânicos', 'Realizar pausas durante a jornada de trabalho'),
    ('ho_carga', 'Levantamento e transporte manual de cargas ou volumes', 'Biomecânicos',
     'Treinamento sobre técnicas adequadas de levantamento e transporte manual de cargas'),
    ('ho_pedais', 'Uso frequente de pedais', 'Biomecânicos', 'Realizar pausas durante a jornada de trabalho'),
    ('ho_equipamento', 'Equipamentos e máquinas sem recursos de regulagem ou com condições inadequadas de uso',
     'Mobiliário e Equipamentos', 'Regular o monitor à altura dos olhos\nDisponibilizar teclado para o notebook'),
    ('ho_assento', 'Assento inadequado', 'Mobiliário e Equipamentos', 'Adequar o assento conforme NR-17'),
    # extras (NR-17), fora do exemplo da HWN
    ('ho_repetitivo', 'Movimentos repetitivos de membros superiores', 'Biomecânicos',
     'Realizar pausas e rodízio de tarefas; avaliar com ferramenta (OCRA, Moore e Garg)'),
    ('ho_agachado', 'Postura agachada, ajoelhada ou com flexão de tronco', 'Biomecânicos',
     'Orientação sobre postura adequada; adequar a altura do plano de trabalho'),
    ('ho_iluminacao', 'Iluminação inadequada', 'Ambientais', 'Adequar o iluminamento conforme a NHO 11'),
    ('ho_termico', 'Desconforto térmico', 'Ambientais', 'Adequar a ventilação e a climatização do posto'),
    ('ho_ruido', 'Ruído que prejudica a atenção ou a comunicação', 'Ambientais', 'Reduzir o ruído na fonte ou isolar o posto'),
    ('ho_ritmo', 'Ritmo, metas ou pressão por produção', 'Organizacionais', 'Rever metas e ritmo com a gestão'),
    ('ho_turno', 'Trabalho em turnos ou noturno', 'Organizacionais', 'Organizar escala com descanso adequado'),
    ('ho_psico', 'Fatores psicossociais (avaliação em anexo)', 'Psicossociais', 'Ver o relatório psicossocial em anexo'),
)
FATOR_HO = {f[0]: f for f in FATORES_HO}

# Quadro 1 da AET do Henrique: linha = probabilidade (1 = A ... 5 = E), coluna = severidade I..V.
# Conferido com o documento: B×II = Tolerável, A×II = Trivial, B×III = Atenção.
MATRIZ_HO = {
    5: ('Atenção', 'Atenção', 'Substancial', 'Intolerável', 'Intolerável'),
    4: ('Tolerável', 'Atenção', 'Substancial', 'Substancial', 'Intolerável'),
    3: ('Tolerável', 'Atenção', 'Atenção', 'Substancial', 'Substancial'),
    2: ('Trivial', 'Tolerável', 'Atenção', 'Atenção', 'Atenção'),
    1: ('Trivial', 'Trivial', 'Tolerável', 'Tolerável', 'Atenção'),
}
PROB_HO = {1: 'A – Muito improvável', 2: 'B – Improvável', 3: 'C – Possível', 4: 'D – Provável', 5: 'E – Muito provável'}
SEV_HO = {1: 'I – Insignificante', 2: 'II – Pequeno', 3: 'III – Significante', 4: 'IV – Grande', 5: 'V – Catastrófico'}
ACOES_NIVEL = (
    ('Trivial / Tolerável', 'Nenhuma ação é necessária ou ações simples / pequenas'),
    ('Atenção', 'Ações deverão ser propostas e implementadas\nEstudo com uso de ferramentas (NIOSH, OCRA, RULA etc.)'),
    ('Substancial', 'Ações deverão ser propostas e implementadas'),
    ('Intolerável', 'Ação imediata – Não prosseguir'),
)
COR_NIVEL = {'Trivial': '92D050', 'Tolerável': 'C4E59F', 'Atenção': 'FFC000', 'Substancial': 'F79646',
             'Intolerável': 'FF6B6B'}
CSS_NIVEL = {'Trivial': 'baixo', 'Tolerável': 'baixo', 'Atenção': 'alto', 'Substancial': 'critico',
             'Intolerável': 'critico'}

RECOMENDACOES = ('Realizar check list das cadeiras a cada 03 meses;', 'Realizar campanhas sobre alimentação;',
                 'Realizar campanhas sobre atividades físicas;',
                 'Realizar campanhas sobre combate ao uso de álcool e drogas;')
CHECKLIST_CADEIRA = (
    'Cadeira estofada?', 'Estofado de espessura e maciez adequada?', 'Tecido da cadeira permite boa transpiração?',
    'Altura regulável?', 'Acionamento fácil da regulagem da altura?',
    'A altura máxima da cadeira é compatível com pessoas mais altas ou com pessoas baixas?',
    'Largura da cadeira de dimensão correta?', 'Assento na horizontal, não jogando o corpo do funcionário para trás?',
    'Assento de forma plana?', 'Borda anterior do assento arredondada?',
    'Apoio dorsal com regulagem da inclinação (regulagem própria ou mecanismo de amortecimento)?',
    'Apoio dorsal fornece um suporte firme?', 'Forma do apoio acompanhando as curvaturas normais da coluna?',
    'Regulagem da altura do apoio dorsal: existe e é fácil?', 'Espaço para acomodação das nádegas?', 'Giratória?',
    'Rodízios não muito duros nem muito leves?', 'Os braços da cadeira são de altura regulável e a regulagem é fácil?',
    'Os braços da cadeira prejudicam a aproximação do trabalhador até seu posto de trabalho?',
    'A cadeira tem algum outro mecanismo de conforto e que seja facilmente utilizável?',
    'Por amostragem, os mecanismos de regulagem de altura, de inclinação e da altura do apoio dorsal funcionam bem?',
)


def nivel(p, s):
    """Nível de risco da matriz do Henrique, ou '' se faltar probabilidade ou severidade."""
    if p in MATRIZ_HO and isinstance(s, int) and 1 <= s <= 5:
        return MATRIZ_HO[p][s - 1]
    return ''


def config_ho():
    """O que a tela precisa para trabalhar no modelo do Henrique."""
    return {
        'riscos': [{'id': f[0], 'rotulo': f[1], 'grupo': f[2], 'acao': f[3]} for f in FATORES_HO],
        'matriz': {str(p): list(v) for p, v in MATRIZ_HO.items()},
        # a tela monta a opção com o separador ' · ' (B · Improvável, II · Pequeno)
        'probabilidade': {str(k): v.replace(' – ', ' · ') for k, v in PROB_HO.items()},
        'severidade': {str(k): v.replace(' – ', ' · ') for k, v in SEV_HO.items()},
        'classes_css': CSS_NIVEL,
        'rotulo_detalhe': 'Intervenção (ação)',
        'dica_detalhe': 'Em branco sai a ação padrão do fator',
    }


def documento_xml_ho(dados, pacote):
    """Corpo do .docx no formato da AET do Henrique. Usa os mesmos blocos do documento da casa."""
    from .aet_campo import (LARGURA_UTIL, _NS, _XML_DECL, _cel_txt, _p, _r, _secao, _tabela_fotos, _tbl, _tc, _tr,
                            _CINZA_CAB, _CINZA_GRUPO, _TEAL, _MESES)
    emp = dados['empresa']
    d = dados['data']
    mes = f"{_MESES[d.month - 1].capitalize()} de {d.year}"
    avaliador = dados.get('avaliador') or 'Henrique França de Oliveira'
    corpo = []
    add = corpo.append

    # ── Capa ─────────────────────────────────────────────────────────
    add(_p(_r('ANÁLISE ERGONÔMICA DO TRABALHO', b=True, tam=44, cor='1F2937'), jc='center', antes=3000, depois=60))
    add(_p(_r('“A.E.T.”', b=True, tam=32, cor=_TEAL), jc='center', depois=1200))
    for rot, val in (('UNIDADE', dados.get('endereco') or '—'), ('EMPRESA', emp.upper()),
                     ('ELABORAÇÃO', 'OCUPACIONAL MEDICINA E SEGURANÇA DO TRABALHO'),
                     ('RESPONSÁVEL TÉCNICO', avaliador), ('ELABORADO', mes)):
        add(_p(_r(rot + ':', b=True, tam=20, cor='595959'), jc='center', antes=120, depois=0))
        add(_p(_r(val, tam=24), jc='center', depois=0))
    if dados.get('os'):
        add(_p(_r(f"OS {dados['os']}", tam=18, cor='808080'), jc='center', antes=240))

    # ── Índice (sem número de página: o Word não precisa atualizar campo ao abrir) ──
    add(_p(_r('Índice'), estilo='Heading1', quebra=True))
    itens = ['1. Identificação da empresa', '2. Introdução', '3. Objetivo', '4. Metodologia',
             '5. Perigos e riscos ergonômicos', '6. Setores / Cargo']
    itens += ['      6.{} {}'.format(n, ' / '.join(x for x in ((p.get('setor') or '').upper(), p.get('funcao') or '') if x))
              for n, p in enumerate(dados['postos'], 1)]
    itens += ['7. Recomendações gerais', '8. Anexos', '      8.1 Modelo de check list – Cadeira']
    for it in itens:
        add(_p(_r(it.strip(), b=not it.startswith(' ')), ind=567 if it.startswith(' ') else None, depois=60))

    # ── 1. Identificação ─────────────────────────────────────────────
    add(_secao('1. Identificação da empresa', quebra=True))
    larg = (LARGURA_UTIL // 3, LARGURA_UTIL - LARGURA_UTIL // 3)
    linhas = [_tr([_cel_txt(r, larg[0], b=True, fill=_CINZA_CAB), _cel_txt(v or '—', larg[1])]) for r, v in (
        ('Razão social', emp), ('CNPJ', dados.get('cnpj')), ('Unidade / endereço', dados.get('endereco')),
        ('Acompanhou a visita', dados.get('acompanhante')), ('Data do levantamento', d.strftime('%d/%m/%Y')))]
    add(_tbl(linhas, larg))

    # ── 2 a 5: texto da metodologia ──────────────────────────────────
    add(_secao('2. Introdução'))
    add(_p(_r('A ergonomia, conforme a Norma Regulamentadora 17, adapta as condições de trabalho às características '
              'psicofisiológicas dos trabalhadores, promovendo segurança, conforto e desempenho. A Análise Ergonômica do '
              'Trabalho (AET) avalia as condições ergonômicas dos postos de trabalho e orienta as intervenções para que as '
              'tarefas sejam executadas com o menor desconforto possível.')))
    add(_secao('3. Objetivo'))
    add(_p(_r('Avaliar as condições de trabalho dos setores administrativos e produtivos, identificar os riscos '
              'ergonômicos e orientar melhorias. A análise considera as condições observadas no momento da inspeção; '
              'mudança no ambiente ou nas atividades pede nova análise.')))
    add(_secao('4. Metodologia'))
    add(_p(_r('Conduzida conforme a NR-17 (Avaliação Ergonômica Preliminar, AET e participação dos trabalhadores) e '
              'integrada à NR-01, para que os resultados entrem no inventário de riscos e no plano de ação do PGR. '
              'Referências técnicas: ABNT NBR ISO 31000, ABNT NBR IEC 31010, ABNT NBR ISO 11228, ABNT NBR ISO 11226 e as '
              'Normas de Higiene Ocupacional da Fundacentro, quando pertinentes.')))
    for k, etapa in enumerate(('análise da demanda e do contexto (dados da organização, processo, cargos, PGR, PCMSO, '
                               'registros de acidentes e absenteísmo)',
                               'análise da tarefa (trabalho prescrito, metas, meios e exigências de tempo e qualidade)',
                               'análise da atividade por observação direta, entrevistas e registro fotográfico',
                               'avaliação dos fatores de risco e diagnóstico ergonômico',
                               'recomendações e medidas de controle hierarquizadas',
                               'restituição dos resultados aos responsáveis e trabalhadores'), 1):
        add(_p(_r(f'{k}ª etapa: ', b=True) + _r(etapa + '.'), ind=284, depois=60))
    add(_secao('5. Perigos e riscos ergonômicos', quebra=True))
    add(_p(_r('Os riscos foram classificados pela probabilidade de ocorrência (A – muito improvável a E – muito provável) '
              'e pela severidade (I – insignificante a V – catastrófico), numa matriz 5×5 (NBR ISO 31010), com os níveis '
              'Trivial, Tolerável, Atenção, Substancial e Intolerável.')))
    lm = (1700,) + ((LARGURA_UTIL - 1700) // 5,) * 5
    cab = [_cel_txt('Probab. \\ Sever.', lm[0], b=True, fill=_CINZA_CAB, tam=16)] + \
          [_cel_txt(SEV_HO[s].split(' – ')[0], lm[s], b=True, fill=_CINZA_CAB, jc='center', tam=16) for s in range(1, 6)]
    mat = [_tr(cab, cabecalho=True)]
    for p in (5, 4, 3, 2, 1):
        mat.append(_tr([_cel_txt(PROB_HO[p], lm[0], b=True, tam=16)] +
                       [_cel_txt(MATRIZ_HO[p][s - 1], lm[s], fill=COR_NIVEL[MATRIZ_HO[p][s - 1]], jc='center', tam=16)
                        for s in range(1, 6)]))
    add(_tbl(mat, lm))
    la = (2600, LARGURA_UTIL - 2600)
    add(_p('', depois=60))
    add(_tbl([_tr([_cel_txt('Nível', la[0], b=True, fill=_CINZA_CAB), _cel_txt('Ações', la[1], b=True, fill=_CINZA_CAB)],
                  cabecalho=True)] + [_tr([_cel_txt(n_, la[0], b=True), _cel_txt(a, la[1])]) for n_, a in ACOES_NIVEL], la))

    # ── 6. Setores / cargo ───────────────────────────────────────────
    add(_secao('6. Setores / Cargo', quebra=True))
    lr = (1900, 3238, 1500, 1500, 1500)
    for n, posto in enumerate(dados['postos'], 1):
        titulo = ' / '.join(x for x in ((posto.get('setor') or '').upper(), posto.get('funcao') or '') if x)
        add(_p(_r(f'6.{n} {titulo}'), estilo='Heading2', quebra=n > 1))
        add(_p(_r('Fotos da atividade', b=True), keep=True))
        add(_tabela_fotos(pacote, posto, n))
        riscos = {r['id']: r for r in posto['riscos']}
        tab = [_tr([_cel_txt(h, w, b=True, fill=_CINZA_CAB, tam=16) for h, w in zip(
            ('Risco', 'Fator de Risco', 'Probabilidade', 'Severidade', 'Nível de Risco'), lr)], cabecalho=True)]
        for grupo in GRUPOS_HO:
            do_grupo = [r for r in posto['riscos'] if FATOR_HO[r['id']][2] == grupo]
            if not do_grupo:
                txt = 'Em anexo' if grupo == 'Psicossociais' else 'Risco não evidente'
                tab.append(_tr([_cel_txt(grupo, lr[0], b=True, fill=_CINZA_GRUPO, tam=16), _cel_txt(txt, lr[1], tam=16)]
                               + [_cel_txt('NA', w, jc='center', tam=16) for w in lr[2:]]))
                continue
            for k, r in enumerate(do_grupo):
                niv = r.get('classe') or ''
                tab.append(_tr([
                    _cel_txt(grupo if k == 0 else '', lr[0], b=True, fill=_CINZA_GRUPO, tam=16),
                    _cel_txt(FATOR_HO[r['id']][1], lr[1], tam=16),
                    _cel_txt(PROB_HO.get(r['p'], '—'), lr[2], tam=16),
                    _cel_txt(SEV_HO.get(r['s'], '—'), lr[3], tam=16),
                    _cel_txt(niv or 'a classificar', lr[4], fill=COR_NIVEL.get(niv), jc='center', b=bool(niv), tam=16)]))
        add(_tbl(tab, lr))
        add(_p(_r('Descrição da Atividade', b=True), antes=160, keep=True))
        add(_p(_r(posto.get('atividade') or posto.get('tarefa_real') or '—')))
        add(_p(_r('Equipamentos e/ou ferramentas', b=True), keep=True))
        add(_p(_r(posto.get('mobiliario') or 'N.A.')))
        if posto.get('observacao'):
            add(_p(_r('Observações', b=True), keep=True))
            add(_p(_r(posto['observacao'])))
        add(_p(_r('Intervenções', b=True), antes=120, keep=True))
        add(_p(_r('Após a análise dos perigos e riscos ergonômicos apresentados acima, são necessárias as intervenções '
                  'abaixo para uma melhor qualidade de vida dos colaboradores.')))
        li = (LARGURA_UTIL // 2, LARGURA_UTIL - LARGURA_UTIL // 2)
        inter = [_tr([_cel_txt('Risco', li[0], b=True, fill=_CINZA_CAB), _cel_txt('Ação', li[1], b=True, fill=_CINZA_CAB)],
                     cabecalho=True)]
        for r in posto['riscos']:
            inter.append(_tr([_cel_txt(FATOR_HO[r['id']][1], li[0]),
                              _cel_txt(r.get('detalhe') or FATOR_HO[r['id']][3], li[1])]))
        if posto.get('recomendacao'):
            inter.append(_tr([_cel_txt('Recomendação do avaliador', li[0], i=True), _cel_txt(posto['recomendacao'], li[1])]))
        if len(inter) == 1:
            inter.append(_tr([_cel_txt('Nenhum risco evidente', li[0], i=True), _cel_txt('Manter as condições atuais', li[1])]))
        add(_tbl(inter, li))

    # ── 7. Recomendações e 8. Anexos ─────────────────────────────────
    add(_secao('7. Recomendações gerais', quebra=True))
    for rec in RECOMENDACOES:
        add(_p(_r('✓  ' + rec), ind=284, depois=60))
    add(_secao('8. Anexos'))
    add(_p(_r('8.1 Modelo de check list – Cadeira'), estilo='Heading2'))
    lc = (600, LARGURA_UTIL - 600 - 2200, 1100, 1100)
    chk = [_tr([_cel_txt(h, w, b=True, fill=_CINZA_CAB, tam=16) for h, w in zip(('Nº', 'Avaliação da cadeira', 'Não', 'Sim'), lc)],
               cabecalho=True)]
    for k, item in enumerate(CHECKLIST_CADEIRA, 1):
        chk.append(_tr([_cel_txt(f'{k:02d}', lc[0], tam=16), _cel_txt(item, lc[1], tam=16),
                        _cel_txt('( )', lc[2], jc='center', tam=16), _cel_txt('( )', lc[3], jc='center', tam=16)]))
    add(_tbl(chk, lc))
    add(_p(_r('Critério: 91 a 100% excelente · 71 a 90% boa · 51 a 70% razoável · 31 a 50% ruim · menos de 31% péssima.',
              tam=16, cor='595959'), antes=80))
    add(_p(_r('RESPONSÁVEL PELO CUMPRIMENTO DA AET, conforme NR-17:', b=True), antes=600))
    add(_p(_r(emp)))
    assinatura = avaliador + (f" · {dados['registro_mte']}" if dados.get('registro_mte') else '')
    add(_p(_r(assinatura, b=True), antes=400, depois=0))
    add(_p(_r(dados.get('titulo_responsavel') or 'Responsável técnico', tam=18, cor='595959')))

    sect = ('<w:sectPr><w:headerReference w:type="default" r:id="rIdCab"/>'
            '<w:footerReference w:type="default" r:id="rIdRod"/>'
            '<w:pgSz w:w="11906" w:h="16838"/>'
            '<w:pgMar w:top="1800" w:right="1134" w:bottom="1418" w:left="1134" w:header="567" '
            'w:footer="510" w:gutter="0"/></w:sectPr>')
    return f'{_XML_DECL}<w:document {_NS}><w:body>{"".join(corpo)}{sect}</w:body></w:document>'
