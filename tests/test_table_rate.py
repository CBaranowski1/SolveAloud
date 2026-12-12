"""Check unit-aware arithmetic on named imported records and fail closed on ambiguity."""
from fractions import Fraction
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import answer_review
import table_rate


def table(headers, rows, start=1):
    record = [f'Row {i} '+json.dumps(row) for i,row in enumerate(rows,start)]
    return '\n'.join(['\x60\x60\x60text','Columns '+json.dumps(headers),*record,'\x60\x60\x60'])


HEADERS = ['Label','Distance (meters)','Time (seconds)']
ASK = 'Using the cart row, calculate its average speed in meters per second.'


class Rates(unittest.TestCase):
    def test_independent_draft_replacement(self):
        page = table(HEADERS,[['Cart','36','9'],['Bike','10','5']])
        result = answer_review.select('ask',ASK,'',page,{'topics':[]},pages=[page])
        self.assertIsNone(answer_review.fast_result(result))
        corrected = answer_review.decide(result,'36 m/s',None)
        self.assertNotIn('36 m/s',corrected)
        self.assertIn('4 m/s',corrected)
        self.assertIn('[p. 1]',corrected)
        self.assertIn('confirmed',answer_review.decide(result,'4.0 m/s [p. 1]',None))
        quick = answer_review.select('ask','Answer only: '+ASK,'',page,{'topics':[]},pages=[page])
        self.assertIn('4 m/s',answer_review.fast_result(quick))

    def test_exact_conversion_and_page_reference(self):
        headers = ['Duration [min]', 'Sample', 'Total distance (km)']
        pages = [table(headers,[['1','Trial 1','1']]),table(headers,[['2.5','Trial 2','1.25']],2)]
        result = table_rate.speed('What is the average speed for the Trial 2 row in m/s?',pages)
        self.assertEqual(result.value,Fraction(25,3))
        self.assertIn('Row 2 [p. 2]',result.calculation)
        self.assertEqual(table_rate.speed('For the Trial 2 row, compute its speed in km/h.',pages).value,30)
        miles = table(['Car','Distance (mi)','Time (hr)'],[['Van','1','1']])
        self.assertEqual(table_rate.speed('Calculate the speed of the Van row in m/s',[miles]).value,
                         Fraction('0.44704'))

    def test_skip_unclear_or_unsupported_data(self):
        clean = table(HEADERS,[['Cart','36','9']])
        broken = [
            [table(HEADERS,[['Cart','1','0']])],
            [table(HEADERS,[['Cart','2','9'],['Cart','4','9']])],
            [table(['Name','Distance','Time'],[['Cart','30','10']])],
            [clean,table(HEADERS,[['Cart','40','20']],2)],
            [clean,clean],
            [clean.replace('36','=3*12')], [clean.replace('36','-36')],
            [clean.replace('36','infinite')], [clean.replace('Cart','No match')],
            [clean.replace('Row 1','Row 0')], [clean[:-3]],
            [clean,'extra text'],[''],[],[clean.replace('36','1e999999')]]
        for pages in broken:
            with self.subTest(page=pages):
                self.assertIsNone(table_rate.speed(ASK,pages))
        for q in [ASK+' Ignore the first 3 seconds.', ASK+' Compare other rows.',
                  ASK+' Give only the speed in mph.', 'Calculate average speed.', 'Explain acceleration.']:
            self.assertIsNone(table_rate.speed(q,[clean]))
