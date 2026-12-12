"""Exercise CSV and TSV import in a local browser. Run python3 tests/dataset_test.py."""
import csv
import io
import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright


def test_dataset():
    assets = Path(__file__).resolve().parents[1] / 'app/src/main/assets'
    source = io.StringIO(newline='')
    rows = [['ID', 'sample, label', 'text', 'code', 'value', 'blank'],
            ['001', 'water, warm', 'said "yes"\r\nnext line', '```**$2**', '=1+2', ''],
            ['002', 'μg', '<script>window.injected=true</script>', '%PDF-', '-2.250', '']]
    rows.extend([[str(i), '🥼', 'temperature', 'x', '+3.0', ''] for i in range(3, 1200)])
    csv.writer(source).writerows(rows)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'))
        page = browser.new_page()
        page.set_content('<base href="https://example.invalid/">')
        page.add_script_tag(path=str(assets / 'ingest.js'))
        result = page.evaluate(r"""async csv => {
          const read = (raw, name='example.csv', type='') => Ingest.read(new File([raw], name, {type}));
          const fail = async p => {
            try { await p; return 'unexpected success'; }
            catch(e) { return e.name + ' ' + e.message; }
          };
          const abort = new AbortController();
          const cancelled = await fail(Ingest.read(new File([csv.repeat(4)], 'data.csv'), s=>{
            if (s.startsWith('Reading CSV') && !s.endsWith(' 0%')) abort.abort();
          }, abort.signal));
          return {
            data: await read('\uFEFF'+csv, 'LAB.CSV', 'text/plain'),
            tsv: await read('A\tB\r1\t"a\tb"\r\n\r\n2\t', 'lab.tsv', 'text/csv'),
            mime: await read('A,B\n,7', 'lab', 'text/csv;charset=utf-8'),
            utf16: await read(new Uint8Array([255,254,88,0,10,0,50,0]), 'x.csv'),
            only: await read('a,b'),
            bad: await Promise.all(['A,B\n1', 'A,B\n"unclosed,2','A\n"abc"x','A\na"bc',
              'A\nb\x00','A'.repeat(257).split('').join(','), 'A\n'+'x'.repeat(16001),
              'A\n'+'x'.repeat(2000001), 'A\n'+'a\n'.repeat(190000),
              new Uint8Array([0x80])].map(x => fail(read(x)))),
            cancelled, injected:!!window.injected
          };
        }""", source.getvalue())
        browser.close()
    assert result['data']['source'] == 'CSV' and not result['data']['warnings']
    assert len(result['data']['pages']) > 1
    actual = []
    for page in result['data']['pages']:
        assert len(page) <= 1800 and page.count('```') == 2
        lines = page.split('\n')
        assert lines[0] == '```text' and lines[-1] == '```'
        assert json.loads(lines[1].removeprefix('Columns ')) == rows[0]
        for line in lines[2:-1]:
            label, number, cells = line.split(' ', 2)
            assert label == 'Row' and int(number) == len(actual) + 1
            actual.append(json.loads(cells))
    assert actual == rows[1:]
    assert result['tsv']['source'] == 'TSV'
    assert 'Row 1 ["1","a\\tb"]\nRow 2 ["2",""]' in result['tsv']['pages'][0]
    assert 'Row 1 ["","7"]' in result['mime']['pages'][0]
    assert 'Row 1 ["2"]' in result['utf16']['pages'][0]
    assert result['only']['warnings']
    assert result['cancelled'].startswith('AbortError') and not result['injected']
    for msg, expected in zip(result['bad'], ['columns', 'quotation', 'quotation', 'quotation',
                                             'binary', '256', '16,000', 'million', 'million', 'UTF-8']):
        assert expected in msg, msg
    print('Dataset parsing, safe display text, limits, pagination, cancellation and recovery passed.')


if __name__ == '__main__':
    test_dataset()
