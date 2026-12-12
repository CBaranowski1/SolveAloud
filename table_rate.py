"""Independent average-speed check for named rows in the reader's CSV/TSV format."""
from dataclasses import dataclass
from fractions import Fraction
import json
import re

_DISTANCE = {'m':1, 'km':1000, 'mi':Fraction('1609.344')}
_TIME = {'s':1, 'min':60, 'h':3600}
_UNITS = {'meters':'m','metres':'m','kilometers':'km','kilometres':'km','miles':'mi',
          'seconds':'s','minutes':'min','hours':'h','hr':'h','sec':'s'}
_ROW = r'(?:the )?([a-z0-9][a-z0-9 _-]{0,59}?) row'
_ASK = r'(?:what is|calculate|compute|find|give)(?: the| its)? (?:average |mean )?speed'
_TARGET = r'(?: in (m/s|km/h|mph|mi/h|(?:meters|metres) per second|kilometers per hour|kilometres per hour|miles per hour))?'
_SUFFIX = r'(?:[.?] (?:give|return) only (?:the )?(?:numerical )?(?:speed|answer|result)(?: and units)?' + _TARGET + r'(?:,? (?:followed by|with) the page number)?)?[.?]?'
_PREFIX = re.compile(r'(?:using|for|from) ' + _ROW + r',? ' + _ASK + _TARGET + _SUFFIX)
_POSTFIX = re.compile(_ASK + r' (?:of|for|in) ' + _ROW + _TARGET + _SUFFIX)
_NAMES = {'m/s':'m/s','meters per second':'m/s','metres per second':'m/s',
          'km/h':'km/h','kilometers per hour':'km/h','kilometres per hour':'km/h',
          'mph':'mi/h','mi/h':'mi/h','miles per hour':'mi/h'}
_NUMBER = r'[0-9]{1,12}(?:\.[0-9]{1,8})?'


@dataclass(frozen=True)
class Speed:
    value: Fraction
    unit: str
    calculation: str

    def review(self, draft):
        # A single bare value with matching units may be reported as confirmed.
        # Otherwise display only the exact calculation, never infer the model's intent.
        text = draft.lower().strip()
        match = re.fullmatch(r'('+_NUMBER+r')\s*([a-z /]+?)(?:\s*\[p\. [0-9]+\])?\.?',text)
        confirmed = (match and _NAMES.get(match[2].strip())==self.unit
                     and Fraction(match[1])==self.value)
        return ('Speed confirmed. ' if confirmed else 'Independent table calculation. ') + self.calculation


def _column(headers, pattern, units):
    matches = []
    for i, heading in enumerate(headers):
        match = re.fullmatch(pattern + r' (?:\(([a-z]+)\)|\[([a-z]+)\])',heading.lower().strip())
        if match:
            unit = match[1] or match[2]
            matches.append((i,_UNITS.get(unit,unit)))
    if len(matches)!=1 or matches[0][1] not in units:
        raise ValueError
    return matches[0]


def _records(pages):
    headers = None
    count = 0
    for page, text in enumerate(pages,1):
        lines = text.splitlines()
        if (len(lines)<4 or lines[0]!='\x60\x60\x60text' or lines[-1]!='\x60\x60\x60' or
                not lines[1].startswith('Columns ')):
            raise ValueError
        columns = json.loads(lines[1][8:])
        if (not isinstance(columns,list) or len(columns)!=3 or not all(isinstance(s,str) for s in columns)
                or (headers is not None and columns!=headers)):
            raise ValueError
        headers = columns
        for line in lines[2:-1]:
            count += 1
            prefix = f'Row {count} '
            if not line.startswith(prefix):
                raise ValueError
            cells = json.loads(line[len(prefix):])
            if not isinstance(cells,list) or len(cells)!=3 or not all(isinstance(s,str) for s in cells):
                raise ValueError
            yield headers,cells,page,count


def speed(question,pages):
    """Decline ambiguous units, duplicate labels, incomplete tables and extra conditions."""
    if not pages or len(question)>380 or len(pages)>100:
        return None
    text = ' '.join(question.lower().split())
    match = _PREFIX.fullmatch(text) or _POSTFIX.fullmatch(text)
    if not match:
        return None
    label, first, second = match.groups()
    if first and second and _NAMES[first]!=_NAMES[second]:
        return None
    target = _NAMES.get(first or second)
    found = None
    try:
        for headers, cells, page, row in _records(pages):
            if row==1:
                d, du = _column(headers, r'(?:total )?distance', _DISTANCE)
                t, tu = _column(headers, r'(?:(?:elapsed |total )?time|duration)', _TIME)
                name = 3 - d - t
            if cells[name].strip().lower()!=label:
                continue
            if found or not all(re.fullmatch(_NUMBER,cells[i].strip()) for i in (d,t)):
                return None
            dist, elapsed = Fraction(cells[d]), Fraction(cells[t])
            if not elapsed:
                return None
            unit = target or f'{du}/{tu}'
            dest_d,dest_t = unit.split('/')
            distance = dist*_DISTANCE[du]/_DISTANCE[dest_d]
            duration = elapsed*_TIME[tu]/_TIME[dest_t]
            value = distance/duration
            found = Speed(value,unit,f'Row {row} [p. {page}]. Average speed = distance / time. '
                          f'({distance} {dest_d}) / ({duration} {dest_t}) = {value} {unit}.')
        return found
    except (ValueError, RecursionError, OverflowError, ZeroDivisionError):
        return None
