import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from setup_work_hermes import install_shared_skill

ROOT=Path(__file__).parents[1]
SPEC=importlib.util.spec_from_file_location('fixes',ROOT/'shared/skills/issue-commonalities/scripts/collect_fixes.py')
fixes=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(fixes)


def git(repo,date,*args):
    env={'GIT_AUTHOR_DATE':date,'GIT_COMMITTER_DATE':date,'GIT_AUTHOR_NAME':'T','GIT_AUTHOR_EMAIL':'t@example.com',
         'GIT_COMMITTER_NAME':'T','GIT_COMMITTER_EMAIL':'t@example.com','PATH':'/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin'}
    subprocess.run(['git','-C',str(repo),*args],check=True,capture_output=True,env=env)


def commit(repo,message,files,date,tag=None):
    for name,text in files.items():
        path=repo/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text)
    run=lambda *a: git(repo,date,*a)
    run('add','-A');run('commit','-q','-m',message)
    if tag:run('tag','-a',tag,'-m',tag)
    return subprocess.run(['git','-C',str(repo),'rev-parse','HEAD'],capture_output=True,text=True).stdout.strip()


class FixHistory(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.repo=Path(self.temp.name)/'repo';self.repo.mkdir()
        subprocess.run(['git','init','-q',str(self.repo)],check=True)
        commit(self.repo,'feat: add the export',{'app/export.py':'v1'},'2026-01-05T10:00:00+00:00',tag='v1.0.0')
        commit(self.repo,'fix(export): use UTC for the day boundary\n\nFixes #12',{'app/export.py':'v2','tests/test_export.py':'t'},'2026-01-06T10:00:00+00:00',tag='v1.0.1')
        bad=commit(self.repo,'feat: cache the report',{'app/report.py':'v1'},'2026-01-06T15:00:00+00:00')
        commit(self.repo,f'Revert "feat: cache the report"\n\nThis reverts commit {bad}.',{'app/report.py':'v0'},'2026-01-06T20:00:00+00:00',tag='v1.0.2')
        commit(self.repo,'Handle empty list in search, broken since #12',{'app/search.py':'v2'},'2026-01-08T10:00:00+00:00')

    def tearDown(self):self.temp.cleanup()

    def run_collector(self,*extra):
        out=Path(self.temp.name)/'out'
        code=fixes.main(['--repo-dir',str(self.repo),'--since','2026-01-01','--output',str(out),*extra])
        return code,out

    def test_classifies_fixes_reverts_issues_tests_and_tags(self):
        code,out=self.run_collector();self.assertEqual(code,0)
        records=[json.loads(l) for l in (out/'fixes.jsonl').read_text().splitlines()]
        kinds={r['subject'].split('\n')[0][:20]:r['kind'] for r in records}
        self.assertEqual(sorted(r['kind'] for r in records),['fix','fix','revert'])
        utc=[r for r in records if r['scope']=='export'][0]
        self.assertEqual((utc['closes'],utc['class_guess'],utc['tests_touched']),([12],'time-date',True))
        revert=[r for r in records if r['kind']=='revert'][0];self.assertEqual(len(revert['reverts']),1)
        empty=[r for r in records if 'empty list' in r['subject']][0]
        self.assertEqual((empty['issues'],empty['closes'],empty['class_guess']),([12],[],'null-empty-limits'))
        summary=json.loads((out/'summary.json').read_text())
        self.assertEqual(summary['tags'],{'total':3,'patch_releases':2,'within_24h_of_previous':1,'days_with_a_tag':2})
        manifest=json.loads((out/'manifest.json').read_text())
        self.assertEqual((manifest['coverage']['commits_scanned'],manifest['network']),(5,False))
        self.assertNotIn('feat: add the export',kinds)

    def test_refuses_existing_output_and_the_checkout(self):
        out=Path(self.temp.name)/'exists';out.mkdir()
        self.assertEqual(fixes.main(['--repo-dir',str(self.repo),'--since','2026-01-01','--output',str(out)]),2)
        self.assertEqual(fixes.main(['--repo-dir',str(self.repo),'--since','2026-01-01','--output',str(self.repo/'out')]),2)
        self.assertFalse((self.repo/'out').exists())


class PullRequestMerges(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.repo=Path(self.temp.name)/'repo';self.repo.mkdir()
        subprocess.run(['git','init','-q','-b','main',str(self.repo)],check=True)
        commit(self.repo,'feat: sign-in page',{'app/login.py':'v1'},'2026-02-01T10:00:00+00:00')
        git(self.repo,'2026-02-02T10:00:00+00:00','checkout','-q','-b','fix/login-loop')
        commit(self.repo,'fix: stop the login loop',{'app/login.py':'v2'},'2026-02-02T10:00:00+00:00')
        commit(self.repo,'fix(login): address review\n\nCo-authored-by: R <r@example.com>',{'tests/test_login.py':'t'},'2026-02-02T11:00:00+00:00')
        git(self.repo,'2026-02-02T12:00:00+00:00','checkout','-q','main')
        git(self.repo,'2026-02-02T12:00:00+00:00','merge','-q','--no-ff','fix/login-loop','-m',
            'Merge pull request #40 from org/fix/login-loop\n\nStop the redirect loop after sign-in')
        commit(self.repo,'fix: correct the totals\n\nCo-authored-by: R <r@example.com>',{'app/totals.py':'v2'},'2026-02-03T10:00:00+00:00')
        commit(self.repo,'feat: export view (#41)\n\n* fix: one\n\n* Revert "fix: one"\n\nThis reverts commit 0123456789abcdef.',
               {'app/view.py':'v1'},'2026-02-04T10:00:00+00:00')

    def tearDown(self):self.temp.cleanup()

    def collect(self,name,*extra):
        out=Path(self.temp.name)/name
        self.assertEqual(fixes.main(['--repo-dir',str(self.repo),'--since','2026-01-01','--output',str(out),*extra]),0)
        records=[json.loads(l) for l in (out/'fixes.jsonl').read_text().splitlines()]
        return records,json.loads((out/'manifest.json').read_text())['coverage']

    def test_reads_a_pull_request_as_one_landed_change(self):
        records,coverage=self.collect('landed')
        merged=[r for r in records if 40 in r['issues']]
        self.assertEqual(len(records),2);self.assertEqual(len(merged),1)
        self.assertEqual((merged[0]['subject'],merged[0]['kind'],merged[0]['tests_touched']),
                         ('Stop the redirect loop after sign-in','fix',True))
        self.assertEqual((coverage['commits_scanned'],coverage['pull_request_merges']),(4,1))
        totals=[r for r in records if 'totals' in r['subject']][0]
        self.assertNotEqual(totals['class_guess'],'auth-tenancy');self.assertNotIn('Co-authored-by',totals['body'])

    def test_all_commits_skips_review_iterations(self):
        records,coverage=self.collect('all','--all-commits')
        self.assertEqual(sorted(r['subject'] for r in records),['fix: correct the totals','fix: stop the login loop'])
        self.assertEqual((coverage['commits_scanned'],coverage['review_iteration_skipped']),(5,1))


class Install(unittest.TestCase):
    def test_entrypoints_share_one_workflow(self):
        with tempfile.TemporaryDirectory() as temp:
            installs={}
            for platform in ['generic','claude-code','hermes','codex']:
                out=Path(temp)/platform;install_shared_skill('issue-commonalities',out,True,platform);installs[platform]=out
                self.assertTrue((out/'WORKFLOW.md').is_file());self.assertFalse((out/'adapters').exists())
            for name in ['WORKFLOW.md','references/bug-taxonomy.md','references/truth-map.md','scripts/collect_fixes.py']:
                self.assertEqual(len({(p/name).read_bytes() for p in installs.values()}),1)
            self.assertEqual(len({(p/'SKILL.md').read_bytes() for p in installs.values()}),4)
            self.assertIn('$ARGUMENTS',(installs['claude-code']/'SKILL.md').read_text())
            self.assertIn('file_path="WORKFLOW.md"',(installs['hermes']/'SKILL.md').read_text())


if __name__=='__main__':
    unittest.main()
