"""Editing only known CQ5 attributes; no modifications to DMX steps."""
import re, xml.etree.ElementTree as ET
from xml.sax.saxutils import quoteattr
from pathlib import Path
from collections import Counter
from cq5 import color_for

def inspect(raw):
    root=ET.fromstring(raw)
    if root.tag!='LPFile' or b'<!DOCTYPE' in raw.upper(): raise ValueError('Неподдерживаемый CQ5')
    result=[]
    for tag in ('LPScene','LPCustomCtrl'):
        rows=[]
        for i,e in enumerate(root.iter(tag)):
            t=e.find('LPMainTrigger'); p=t.get('LPMidiTrigger','').split('|') if t is not None else []
            kind='1' if tag=='LPScene' else '2'
            supported=t is not None and (not t.get('LPMidiTrigger') or (len(p)==6 and p[:2]==[kind,'0']))
            n=int(p[2]) if supported and len(p)==6 else None
            if n is not None and not 0<=n< (64 if tag=='LPScene' else 128): supported=False
            rows.append(dict(index=i,name=e.get('LPName',''),note=n,supported=supported,release=e.get('LPRelease','0'),release_list=e.get('LPReleaseList',''),color=color_for(e.get('LPName',''))))
        result.append(rows)
    return result

def patch(raw,notes,ccs,releases):
    root=ET.fromstring(raw); info=inspect(raw); edits=[]
    def change(tag,vals):
        for k,v in vals.items():
            pat=rb'\s+'+k.encode()+rb'\s*=\s*(?:"[^"]*"|\'[^\']*\')'
            rep=b'' if v is None else (' '+k+'='+quoteattr(str(v))).encode()
            tag,count=re.subn(pat,lambda _:rep,tag)
            if not count and v is not None:
                end=2 if tag.endswith(b'/>') else 1
                tag=tag[:-end]+rep+tag[-end:]
        return tag
    for typ, mapping, rows in zip(('LPScene','LPCustomCtrl'),(notes,ccs),info):
        elements=list(root.iter(typ)); blocks=list(re.finditer(rb'<'+typ.encode()+rb'(?=[\s/>])[^>]*?(?:/>|>.*?</'+typ.encode()+rb'\s*>)',raw,re.S))
        if len(elements)!=len(blocks):raise ValueError('Неоднозначная структура '+typ)
        final=[mapping.get(i,r['note']) for i,r in enumerate(rows) if r['supported']]; counts=Counter(x for x in final if x is not None)
        if any(v>1 for v in counts.values()):raise ValueError('Конфликт MIDI '+typ)
        for i in set(mapping)| (set(releases) if typ=='LPScene' else set()):
            e=elements[i]; b=blocks[i]; data=b.group(); t=e.find('LPMainTrigger')
            if i in mapping:
                if not rows[i]['supported']:raise ValueError('Неподдерживаемая привязка')
                n=mapping[i]; kind='1' if typ=='LPScene' else '2'
                if n is not None and not 0<=n<(64 if kind=='1' else 128):raise ValueError('MIDI вне диапазона')
                p=t.get('LPMidiTrigger','').split('|'); p=p if len(p)==6 else [kind,'0','0','64' if kind=='1' else '0','127','0']
                if n is not None:p[2]=str(n)
                vals={'LPMidiTrigger':None if n is None else '|'.join(p),'LPMidiFeedBack':'0'}
                if kind=='1':vals.update(LPMidiOutTrigger=None if n is None else f'1|6|{n}|3|127',LPMidiOutTriggerOff=None if n is None else f'1|0|{n}|3|127')
                m=list(re.finditer(rb'<LPMainTrigger(?=[\s/>])[^>]*>',data))
                if len(m)!=1 or ET.fromstring(m[0].group()).attrib!=t.attrib:raise ValueError('Неоднозначный триггер')
                for k,v in vals.items():
                    if v is None:t.attrib.pop(k,None)
                    else:t.set(k,v)
                a,z=m[0].span(); edits.append((b.start()+a,b.start()+z,change(m[0].group(),vals)))
            if typ=='LPScene' and i in releases:
                others=releases[i]
                if i in others or any(not 0<=j<len(elements) for j in others):raise ValueError('Некорректная группа')
                vals={'LPRelease':'4' if others else '0','LPReleaseList':'|'.join(map(str,others)) if others else None}
                m=re.match(rb'<LPScene(?=[\s>])[^>]*>',data)
                for k,v in vals.items():
                    if v is None:e.attrib.pop(k,None)
                    else:e.set(k,v)
                edits.append((b.start(),b.start()+m.end(),change(m.group(),vals)))
    out=raw
    for a,b,v in sorted(edits,reverse=True):out=out[:a]+v+out[b:]
    if ET.tostring(ET.fromstring(out))!=ET.tostring(root):raise ValueError('Проверка XML не пройдена')
    return out
