#!/usr/bin/env python3
"""Собрать презентацию из актуального шаблона и текста слайдов 18–19.

Остальные слайды и заметки берутся из шаблона, включая ручные правки.
Для обновления этих слайдов редактируйте шаблон в PowerPoint.
"""
from copy import deepcopy
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import re
import subprocess
from lxml import etree as ET
from PIL import ImageFont

BASE = Path(__file__).resolve().parent
OUTLINE = BASE / 'local-llm-it-management-slides-outline.md'
TEMPLATE = BASE / 'save/local-llm-it-management-template.pptx'
OUTPUT = BASE / 'local-llm-it-management-slides.pptx'
COMPANIONS = (OUTLINE, BASE / 'local-llm-management-concept.md',
              BASE / 'local-llm-telemetry-implementation-guide.md')
FOOTER = 'Локальный ИИ-ассистент для ИТ-службы'
NS = {'p': 'http://schemas.openxmlformats.org/presentationml/2006/main',
      'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
      'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
EMU = 914400
FONTS = {}

def font(size, bold):
    key = size, bold
    if key not in FONTS:
        path = subprocess.check_output(['fc-match','-f','%{file}',
            'Open Sans' + (':style=Bold' if bold else '')], text=True).strip()
        FONTS[key] = ImageFont.truetype(path, round(size * 8))
    return FONTS[key]

def wrap(text, width, size, bold):
    f = font(size, bold)
    lines = []
    for paragraph in text.split('\n'):
        line = ''
        for word in paragraph.split():
            trial = (line + ' ' + word).strip()
            if f.getlength(trial) <= width * 8 * .96:
                line = trial
            else:
                if line:
                    lines.append(line)
                line = word
        lines.append(line)
    return lines

def set_text(shape, value):
    body = shape.find('p:txBody',NS)
    paragraphs = body.findall('a:p',NS)
    sample = paragraphs[0]
    run = sample.find('a:r',NS)
    # Bullet runs have their own colour and a smaller size; preserve both styles.
    all_runs = sample.findall('a:r',NS)
    content_run = all_runs[-1]
    style = deepcopy(content_run.find('a:rPr',NS))
    bullet_style = deepcopy(run.find('a:rPr',NS))
    para_style = sample.find('a:pPr',NS)
    body_pr = body.find('a:bodyPr',NS)
    extent = shape.find('p:spPr/a:xfrm/a:ext',NS)
    width = int(extent.get('cx')) / EMU * 72
    height = int(extent.get('cy')) / EMU * 72
    width -= (int(body_pr.get('lIns','91440'))+int(body_pr.get('rIns','91440'))) / EMU * 72
    height -= (int(body_pr.get('tIns','45720'))+int(body_pr.get('bIns','45720'))) / EMU * 72
    original_size = int(style.get('sz','1200'))/100
    bold = style.get('b') == '1'
    items = value if isinstance(value,list) else [value]
    is_list = isinstance(value,list)
    size = original_size
    while True:
        # Narrow inset is applied only to rewritten list text, matching its dash prefix.
        wrapped = [wrap(('— ' if is_list else '')+item, width, size, bold) for item in items]
        gap = min(5, size*.35) if is_list else 0
        needed = sum(len(lines)*size*1.23 for lines in wrapped)+gap*(len(items)-1)
        if (needed <= height + .01 and all(font(size, bold).getlength(line) <= width*8*.96
                for lines in wrapped for line in lines)):
            break
        size -= .25
        if size < 7:
            raise ValueError(f'Text cannot fit without unreadable type: {value}')
    for p in paragraphs:
        body.remove(p)
    body_pr.set('wrap','none')
    for node in list(body_pr):
        if ET.QName(node).localname in ('spAutoFit','normAutofit','noAutofit'):
            body_pr.remove(node)
    ET.SubElement(body_pr, '{'+NS['a']+'}noAutofit')
    for lines in wrapped:
        p = ET.SubElement(body,'{'+NS['a']+'}p')
        pp = deepcopy(para_style) if para_style is not None else ET.Element('{'+NS['a']+'}pPr')
        for node in list(pp):
            if ET.QName(node).localname in ('lnSpc','spcBef','spcAft'):
                pp.remove(node)
        ln = ET.SubElement(pp,'{'+NS['a']+'}lnSpc')
        ET.SubElement(ln,'{'+NS['a']+'}spcPts',val=str(round(size*1.23*100)))
        aft=ET.SubElement(pp,'{'+NS['a']+'}spcAft')
        ET.SubElement(aft,'{'+NS['a']+'}spcPts',val=str(round(gap*100)))
        p.append(pp)
        for i,line in enumerate(lines):
            if i: ET.SubElement(p,'{'+NS['a']+'}br')
            segments = [(line, style)]
            if is_list and i == 0 and line.startswith('— '):
                segments = [('— ', bullet_style), (line[2:], style)]
            for text, run_style in segments:
                r = ET.SubElement(p,'{'+NS['a']+'}r')
                rp = deepcopy(run_style)
                rp.set('sz',str(round(size*100)))
                r.append(rp)
                ET.SubElement(r,'{'+NS['a']+'}t').text=text

def notes_xml(paragraphs):
    root = ET.Element('{'+NS['p']+'}notes',nsmap=NS)
    cs = ET.SubElement(root,'{'+NS['p']+'}cSld')
    tree = ET.SubElement(cs,'{'+NS['p']+'}spTree')
    nv = ET.SubElement(tree,'{'+NS['p']+'}nvGrpSpPr')
    ET.SubElement(nv,'{'+NS['p']+'}cNvPr',id='1',name='')
    ET.SubElement(nv,'{'+NS['p']+'}cNvGrpSpPr')
    ET.SubElement(nv,'{'+NS['p']+'}nvPr')
    ET.SubElement(tree,'{'+NS['p']+'}grpSpPr')
    shape=ET.SubElement(tree,'{'+NS['p']+'}sp')
    nv=ET.SubElement(shape,'{'+NS['p']+'}nvSpPr')
    ET.SubElement(nv,'{'+NS['p']+'}cNvPr',id='2',name='Notes Placeholder 1')
    ET.SubElement(nv,'{'+NS['p']+'}cNvSpPr')
    props=ET.SubElement(nv,'{'+NS['p']+'}nvPr')
    ET.SubElement(props,'{'+NS['p']+'}ph',type='body',idx='1')
    ET.SubElement(shape,'{'+NS['p']+'}spPr')
    body=ET.SubElement(shape,'{'+NS['p']+'}txBody')
    ET.SubElement(body,'{'+NS['a']+'}bodyPr')
    ET.SubElement(body,'{'+NS['a']+'}lstStyle')
    for text in paragraphs:
        p=ET.SubElement(body,'{'+NS['a']+'}p')
        r=ET.SubElement(p,'{'+NS['a']+'}r')
        ET.SubElement(r,'{'+NS['a']+'}t').text=text
    override=ET.SubElement(root,'{'+NS['p']+'}clrMapOvr')
    ET.SubElement(override,'{'+NS['a']+'}masterClrMapping')
    return root

def xml_bytes(root):
    return ET.tostring(root,xml_declaration=True,encoding='UTF-8',standalone=True)

def shapes_by_id(root):
    return {int(s.find('p:nvSpPr/p:cNvPr', NS).get('id')): s
            for s in root.findall('.//p:sp', NS)}

def resize(shape, x=None, y=None, w=None, h=None):
    transform = shape.find('p:spPr/a:xfrm', NS)
    for value, child, key in zip((x,y,w,h), ('off','off','ext','ext'), ('x','y','cx','cy')):
        if value is not None:
            transform.find('a:'+child, NS).set(key, str(round(value*EMU)))

def edit(shape, text, size=None):
    if size is not None:
        for style in shape.findall('.//a:rPr', NS):
            style.set('sz', str(round(size*100)))
    set_text(shape, text)

def section(number):
    text = OUTLINE.read_text(encoding='utf-8')
    match = re.search(rf'^## Слайд {number}\. (.*?)(?=^## Слайд \d+\.|\Z)',
                      text, flags=re.MULTILINE | re.DOTALL)
    if match is None:
        raise ValueError(f'Не найден слайд {number} в Markdown')
    return match.group(1).strip()


def update_slide(files, number, path):
    content, notes = section(number).split('Комментарий докладчика:', 1)
    title, body = content.strip().split('\n', 1)
    intro, first, second, last = body.strip().split('### ')
    label1, body1 = first.strip().split('\n', 1)
    label2, body2 = second.strip().split('\n', 1)
    label3, footer = last.strip().split('\n', 1)
    items = lambda value: [line[2:] for line in value.splitlines() if line.startswith('- ')]
    root = ET.fromstring(files[path])
    shapes = shapes_by_id(root)
    values = {4: title, 5: intro.strip(), 9: label1, 10: items(body1),
              13: label2, 14: items(body2), 15: footer.strip(), 101: label3}
    sizes = {4: 25, 5: 12, 9: 17, 10: 14, 13: 17, 14: 14, 15: 11.5, 101: 13}
    for shape_id, value in values.items():
        edit(shapes[shape_id], value, sizes[shape_id])
    files[path] = xml_bytes(root)
    part = Path(path).name
    rel_path = f'ppt/slides/_rels/{part}.rels'
    rels = ET.fromstring(files[rel_path])
    note_rel = next(r for r in rels if r.get('Type', '').endswith('/notesSlide'))
    import posixpath
    note_path = posixpath.normpath(posixpath.join('ppt/slides', note_rel.get('Target')))
    note = ET.fromstring(files[note_path])
    body_shape = next(s for s in note.findall('.//p:sp', NS)
                      if s.find('p:nvSpPr/p:nvPr/p:ph', NS) is not None
                      and s.find('p:nvSpPr/p:nvPr/p:ph', NS).get('type') == 'body')
    text_body = body_shape.find('p:txBody', NS)
    for paragraph in text_body.findall('a:p', NS):
        text_body.remove(paragraph)
    paragraphs = [' '.join(p.split()) for p in re.split(r'\n\s*\n', notes.strip())]
    for paragraph in notes_xml(paragraphs).findall('.//p:txBody/a:p', NS):
        text_body.append(deepcopy(paragraph))
    files[note_path] = xml_bytes(note)


def presentation_version():
    """Читает общую версию комплекта и отклоняет рассинхронизацию документов."""
    versions = []
    for path in COMPANIONS:
        match = re.search(r'^\*\*Версия комплекта: (v\d+\.\d+\.\d+)\*\*',
                          path.read_text(encoding='utf-8'), re.MULTILINE)
        if match is None:
            raise ValueError(f'Не указана версия комплекта: {path.name}')
        versions.append(match.group(1))
    if len(set(versions)) != 1:
        raise ValueError('Версии сопровождающих документов не совпадают')
    changelog = (BASE / 'CHANGELOG.md').read_text(encoding='utf-8')
    latest = re.search(r'^## (v\d+\.\d+\.\d+)\b', changelog, re.MULTILINE)
    if latest is None or latest.group(1) != versions[0]:
        raise ValueError('Последняя версия CHANGELOG.md не совпадает с версией комплекта')
    return versions[0]


def stamp_version(files, version):
    """Добавляет версию в колонтитулы слайдов без изменения оформления и заметок."""
    for path in files:
        if not re.fullmatch(r'ppt/slides/slide\d+\.xml', path):
            continue
        root = ET.fromstring(files[path])
        found = 0
        for shape in root.findall('.//p:sp', NS):
            nodes = shape.findall('.//a:t', NS)
            text = ''.join(node.text or '' for node in nodes)
            if re.fullmatch(re.escape(FOOTER) + r'(?:\s*[·|—-]?\s*v\d+\.\d+\.\d+)?', text):
                nodes[0].text = FOOTER + ' · ' + version
                for node in nodes[1:]:
                    node.text = ''
                found += 1
        if found != 1:
            raise ValueError(f'Ожидается один колонтитул в {path}, найдено: {found}')
        files[path] = xml_bytes(root)


def build_deck():
    version = presentation_version()
    with ZipFile(TEMPLATE) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    presentation = ET.fromstring(files['ppt/presentation.xml'])
    rels = ET.fromstring(files['ppt/_rels/presentation.xml.rels'])
    targets = {r.get('Id'): r.get('Target') for r in rels}
    slides = presentation.find('p:sldIdLst', NS)
    if len(slides) != 21:
        raise ValueError('Шаблон должен содержать 21 слайд')
    for number in (18, 19):
        rid = slides[number - 1].get('{'+NS['r']+'}id')
        update_slide(files, number, 'ppt/' + targets[rid])
    stamp_version(files, version)
    temp = OUTPUT.with_name(OUTPUT.name + '.tmp')
    try:
        with ZipFile(temp, 'w', ZIP_DEFLATED) as archive:
            for path, data in files.items():
                archive.writestr(path, data)
        with ZipFile(temp) as archive:
            if archive.testzip() is not None:
                raise ValueError('Ошибка проверки PPTX')
        temp.replace(OUTPUT)
    finally:
        if temp.exists():
            temp.unlink()
    return OUTPUT


if __name__ == '__main__':
    print(build_deck())
