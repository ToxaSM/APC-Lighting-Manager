"""Conservative CQ5 editor: patch only the original LPMainTrigger start tags."""
from pathlib import Path
import re, xml.etree.ElementTree as ET
from collections import Counter
from xml.sax.saxutils import quoteattr

ATTRS=('LPMidiTrigger','LPMidiOutTrigger','LPMidiOutTriggerOff','LPMidiFeedBack')
def color_for(name):
    n=name.lower().replace('ё','е')
    for key,c in [('радуг',53),('диск',48),('снег',37),('крас',5),('зелен',21),('син',45),('желт',13),('кулис',9)]:
        if key in n:return c
    return 3

def read(path):
    raw=Path(path).read_bytes(); root=ET.fromstring(raw)
    if root.tag!='LPFile' or b'<!DOCTYPE' in raw.upper(): raise ValueError('Неподдерживаемый CQ5')
    scenes=[]
    for i,e in enumerate(root.iter('LPScene')):
        t=e.find('LPMainTrigger')
        if t is None:continue
        parts=t.get('LPMidiTrigger','').split('|')
        if len(parts)!=6 or parts[0]!='1' or parts[1]!='0':continue
        try:n=int(parts[2])
        except ValueError:continue
        if 0<=n<64:scenes.append(dict(index=i,name=e.get('LPName',''),note=n,attrs=dict(t.attrib),color=color_for(e.get('LPName',''))))
    return raw,scenes

def patch(raw, changes):
    root=ET.fromstring(raw); scenes=list(root.iter('LPScene'))
    # Match exact scene blocks in original bytes, avoiding any reserialization.
    blocks=list(re.finditer(rb'<LPScene(?=[\s>])[^>]*>.*?</LPScene\s*>',raw,re.S))
    if len(blocks)!=len(scenes):raise ValueError('Структура сцен не совпадает; запись отменена')
    final_notes=[]
    for i,e in enumerate(scenes):
        t=e.find('LPMainTrigger'); p=t.get('LPMidiTrigger','').split('|') if t is not None else []
        if len(p)==6 and p[:2]==['1','0']:
            final_notes.append(changes.get(i,int(p[2])))
    if any(v>1 for v in Counter(final_notes).values()):raise ValueError('Дублирующиеся MIDI Note; исправьте назначения')
    edits=[]
    for i,n in changes.items():
        if not 0<=n<64:raise ValueError('Note вне диапазона 0–63')
        t=scenes[i].find('LPMainTrigger'); p=t.get('LPMidiTrigger','').split('|')
        if len(p)!=6 or p[:2]!=['1','0']:raise ValueError('Неподдерживаемый триггер')
        p[2]=str(n)
        vals=dict(zip(ATTRS,['|'.join(p),f'1|6|{n}|3|127',f'1|0|{n}|3|127','0']))
        b=blocks[i]; matches=list(re.finditer(rb'<LPMainTrigger(?=[\s/>])[^>]*?/?>',b.group()))
        if len(matches)!=1:raise ValueError('Неоднозначный триггер сцены')
        m=matches[0]; tag=m.group()
        if ET.fromstring(tag).attrib!=t.attrib:raise ValueError('Триггер не совпадает')
        for k,v in vals.items():
            pat=rb'(?<!\S)'+k.encode()+rb'\s*=\s*(?:"[^"]*"|\'[^\']*\')'
            replacement=(k+'='+quoteattr(v)).encode()
            tag,count=re.subn(pat,lambda _:replacement,tag)
            if not count:tag=tag[:-2]+b' '+replacement+b'/>'
            t.set(k,v)
        edits.append((b.start()+m.start(),b.start()+m.end(),tag))
    out=raw
    for a,b,v in sorted(edits,reverse=True):out=out[:a]+v+out[b:]
    if ET.tostring(ET.fromstring(out))!=ET.tostring(root):raise ValueError('Проверка целостности не пройдена')
    return out
