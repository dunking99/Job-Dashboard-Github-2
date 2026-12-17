import json, pathlib, sys, unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import collect

class CollectorTests(unittest.TestCase):
    def test_greenhouse_sections_are_included(self):
        data=json.loads((ROOT/'samples/greenhouse_questions_fixture.json').read_text())
        rows=collect.gh_questions(data)
        by={r[1]:r for r in rows}
        self.assertIn('work_authorization',by)
        self.assertIn('ethnicity',by)
        self.assertEqual(by['ethnicity'][5],'demographic_questions')
        self.assertEqual(by['work_authorization'][4],['Yes','No'])
        self.assertEqual(by['work_authorization'][0],'choice')
        self.assertEqual(by['work_authorization'][5],'compliance')
        self.assertEqual(by['ethnicity'][4],['Prefer not to say','White'])
    def test_actual_greenhouse_nested_sections_and_answer_options(self):
        comp=json.loads((ROOT/'samples/greenhouse_compliance_response.json').read_text())
        comp_rows=collect.gh_questions(comp)
        veteran=next(r for r in comp_rows if r[1]=='veteran_status')
        self.assertEqual(veteran[5],'compliance')
        self.assertIn('I am not a protected veteran',veteran[4])
        demo=json.loads((ROOT/'samples/greenhouse_eu_demographic_response.json').read_text())
        demo_rows=collect.gh_questions(demo)
        ethnicity=next(r for r in demo_rows if r[2]=='What is your ethnic group?')
        self.assertEqual(ethnicity[5],'demographic_questions')
        self.assertIn('White',ethnicity[4])
    def test_eu_greenhouse_uses_shared_api_host(self):
        self.assertEqual(collect.greenhouse_api_url('acme','123','Greenhouse EU'), 'https://boards-api.greenhouse.io/v1/boards/acme/jobs/123?questions=true')
    def test_static_form_controls(self):
        p=collect.FormParser(); p.feed((ROOT/'samples/form.html').read_text())
        rows=p.rows(); by={r[1]:r for r in rows}
        self.assertEqual(by['country'][4],['United States','United Kingdom'])
        self.assertEqual(by['arrangement'][0],'choice')
        self.assertEqual(by['arrangement'][2],'Work arrangement')
        self.assertEqual(by['languages'][0],'multichoice')
        self.assertEqual(by['languages'][2],'Languages')
        self.assertEqual(by['languages'][4],['en','fr'])
    def test_ashby_readonly_graphql_form_extracts_selectable_values(self):
        data=json.loads((ROOT/'samples/ashby_graphql_response.json').read_text())
        rows=collect.ashby_rows(data)
        self.assertTrue(rows)
        self.assertTrue(any(r[0]=='choice' and r[4]==['Yes','No'] for r in rows))
    def test_lever_base_template_one_row_per_question(self):
        body=(ROOT/'samples/lever_form.html').read_text()
        rows=collect.lever_rows(body)
        self.assertEqual(len(rows),2)
        by={r[2]:r for r in rows}
        self.assertEqual(by['Do you have UK work rights?'][4],['Yes','No'])
        self.assertEqual(by['Which languages do you speak?'][0],'multichoice')
        self.assertEqual(by['Which languages do you speak?'][4],['English','French','German'])
    def test_workable_public_form_json_dropdown_options(self):
        data=json.loads((ROOT/'samples/workable_form_response.json').read_text())
        rows=collect.workable_rows(data)
        heard=next(r for r in rows if r[2]=='Where did you hear about this role?')
        self.assertEqual(heard[0],'choice')
        self.assertIn('LinkedIn',heard[4])
        self.assertGreaterEqual(len(heard[4]),10)
    def test_real_lever_survey_and_checkbox_questions_have_labels(self):
        body=(ROOT/'samples/lever_360learning_apply.html').read_text()
        rows=collect.lever_rows(body)
        pronouns=next(r for r in rows if r[2]=='Pronouns')
        self.assertEqual(pronouns[0],'multichoice')
        self.assertIn('Custom',pronouns[4])
        gender=next(r for r in rows if r[2]=='What gender do you identify as?')
        self.assertIn('Female',gender[4])
        self.assertTrue(gender[5].startswith('survey:'))
        self.assertTrue(all(r[2] for r in rows))
    def test_portal_classification(self):
        self.assertEqual(collect.portal_for('https://job-boards.eu.greenhouse.io/acme/jobs/123'),'Greenhouse EU')
        self.assertEqual(collect.portal_for('https://x.wd5.myworkdayjobs.com/Ext/job/a/b'),'Workday')
        self.assertEqual(collect.portal_for('https://jobs.workable.com/acme/123'),'Workable')
    def test_database_schema(self):
        import sqlite3
        db=sqlite3.connect(':memory:'); collect.init_db(db)
        try:
            cols=[x[1] for x in db.execute('pragma table_info(questions)')]
            self.assertEqual(cols,['portal','company','advert_url','section','field','label','kind','required','options_json','fetched_at'])
            sql=db.execute("select sql from sqlite_master where name='questions'").fetchone()[0]
            self.assertIn('PRIMARY KEY(advert_url,section,field)',sql)
        finally: db.close()

if __name__=='__main__': unittest.main()
