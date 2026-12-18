import unittest
import json
from pathlib import Path
from recipe_selector import RecipeSelector, UnknownExcludedProducts

ROOT = Path(__file__).parent
PRODUCTS = json.loads((ROOT / 'products.json').read_text(encoding='utf-8-sig'))['products']


def fixture():
    return json.loads((ROOT / 'recipes.json').read_text(encoding='utf-8-sig'))


def ids(rows):
    return [r['recipe_id'] for r in rows]


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.s = RecipeSelector(fixture(), PRODUCTS)

    def test_01_zero(self):
        self.assertEqual(ids(self.s.search(['P01','P02','P03','P04'],[],0)), ['R01','R02'])

    def test_02_empty(self):
        self.assertEqual(self.s.search([],[],2), [dict(recipe_id='R01',available_ingredients=[],missing_required_ingredients=['P01','P02'],missing_count=2,match_percent=0.0,cooking_time=20)])

    def test_03_exclusion_priority(self):
        self.assertEqual(ids(self.s.search(['P01','P02','P03','P04'],['P02'],3)), ['R02','R04','R09','R03','R06','R07'])

    def test_04_synonyms_duplicates(self):
        c = fixture()
        c['recipe_ingredients'] += [dict(recipe_id='R02',product_id='P01',required=True),dict(recipe_id='R02',product_id='P04',required=True)]
        s = RecipeSelector(c, PRODUCTS)
        rows = s.search([' РИС ','рисовая   крупа','Морковь','P01'],[],1)
        self.assertEqual(ids(rows), ['R02','R04','R01'])
        self.assertEqual(next(r for r in rows if r['recipe_id']=='R02'),dict(recipe_id='R02',available_ingredients=['P01','P03'],missing_required_ingredients=['P04'],missing_count=1,match_percent=66.7,cooking_time=25))

    def test_05_unknown(self):
        with self.assertWarnsRegex(UserWarning,'Булгур'):
            self.assertEqual(self.s.search(['Рис','Булгур'],[],1),self.s.search(['P01'],[],1))
        with self.assertRaises(UnknownExcludedProducts) as ctx:
            self.s.search(['P01'],['Булгур'],'unlimited')
        self.assertEqual(ctx.exception.names,['Булгур'])
        self.assertEqual(ids(self.s.search(['P01'],['P01'],'unlimited')),['R10','R06','R07','R08','R05'])

    def test_06_limits(self):
        for limit, allowed in [(0,False),(1,False),(2,True),(3,True),('unlimited',True)]:
            with self.subTest(limit=limit):
                rows = self.s.search(['P01'],[],limit)
                self.assertEqual('R02' in ids(rows),allowed)
                if allowed:
                    row = next(r for r in rows if r['recipe_id']=='R02')
                    self.assertEqual((row['missing_count'],row['match_percent'],row['missing_required_ingredients']),(2,33.3,['P03','P04']))

    def test_07_optional_excluded(self):
        self.assertEqual(ids(self.s.search(['P01','P03','P04'],['P05'],'unlimited')),['R09','R01','R03','R08','R05','R10','R06','R07'])

    def test_optional_present_or_absent(self):
        a = self.s.search(['P01','P03','P04'],[],0)
        self.assertEqual(a,self.s.search(['P01','P03','P04','P05'],[],0))
        self.assertEqual(a[0]['match_percent'],100)

    def test_no_results(self):
        self.assertEqual(self.s.search([],[],0),[])

    def test_catalog_order(self):
        self.assertEqual(ids(self.s.search([], [], 'unlimited')), ['R01','R10','R03','R02','R04','R06','R07','R09','R08','R05'])

    def test_sort_ties(self):
        c = {'recipes':[], 'recipe_ingredients':[]}
        for rid,t,nums in [('D',5,[1,2,3,4]),('C',20,[1,3]),('B',10,[1,3]),('A',10,[1,3])]:
            c['recipes'].append(dict(recipe_id=rid,cooking_time=t))
            c['recipe_ingredients'].extend(dict(recipe_id=rid,product_id=f'P{n:02}',required=True) for n in nums)
        self.assertEqual(ids(RecipeSelector(c,PRODUCTS).search(['P01','P02'],[],'unlimited')),['A','B','C','D'])

    def test_real_catalog(self):
        c = json.loads(Path(__file__).with_name('recipes.json').read_text(encoding='utf-8'))
        s = RecipeSelector.from_files(ROOT / 'recipes.json', ROOT / 'products.json')
        self.assertEqual(len(PRODUCTS),14)
        self.assertEqual(len(c['recipe_ingredients']),43)
        self.assertEqual(len(s.search([],[],'unlimited')),10)
        self.assertEqual(ids(s.search(['P01','P02','P03','P04'],[],0)),['R01','R02'])
        self.assertEqual(ids(s.search(['P01','P03','P04'],['P05'],0)),[])
        self.assertNotIn('R05',ids(s.search([],[],3)))
        self.assertIn('R05',ids(s.search([],[],'unlimited')))

    def test_invalid_limit(self):
        for value in [True,-1,4,'3',None]:
            with self.assertRaises(ValueError): self.s.search([],[],value)

    def test_invalid_catalog(self):
        c = fixture()
        c['recipe_ingredients'][0]['product_id']='UNKNOWN'
        with self.assertRaises(ValueError): RecipeSelector(c,PRODUCTS)


if __name__ == '__main__':
    unittest.main()
