"""The heal job repairs only what it names, only when nothing is running, and never twice in a row; it holds new
board work on low battery only when asked to and gives the cap back as it found it."""
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import unittest

import heal_work_stack as heal
from setup_work_heal import heal_plist, check_owned, MARKER, LABEL, SCRIPTS
from setup_work_monitor import install_scripts

GONE={'pid':7,'executable':'/removed/by/an/upgrade/bin/node','present':False}
HERE={'pid':8,'executable':'/installed/bin/node','present':True}


class Result:
    def __init__(self,code=0,out='',err=''):self.returncode=code;self.stdout=out;self.stderr=err


class Heal(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.state=self.root/'state';self.state.mkdir()
        (self.state/'paperclip-hermes.json').write_text(json.dumps({'scope':'device','api_base':'http://127.0.0.1:3100','hermes':'/managed/hermes','company_id':'ours'}))
        self.app=self.root/'tools/cua-driver-9.9.9/CuaDriver.app';(self.app/'Contents/MacOS').mkdir(parents=True);(self.app/'Contents/MacOS/cua-driver').write_text('x')
        self.old=self.root/'tools/cua-driver-9.9.8/CuaDriver.app';(self.old/'Contents/MacOS').mkdir(parents=True)
        self.link=self.root/'Applications/CuaDriver.app';self.link.parent.mkdir()
        self.calls=[];self.live={'ours':[],'other':[]};self.served=[GONE,HERE];self.kick=0;self.loaded=0
        self.power=None;self.cap=None;self.config_code=0
    def api(self,path):
        if path=='/api/companies':return [{'id':'ours'},{'id':'other'}]
        if path.endswith('/live-runs'):return {'items':self.live[path.split('/')[3]]}
        if path=='/api/health':return {'status':'ok'}
        raise AssertionError(path)
    def runtime(self,_):return self.served[0] if not any(c[:2]==['/bin/launchctl','kickstart'] for c in self.calls) else self.served[1]
    def sh(self,argv,**_):
        self.calls.append(list(argv))
        if argv[:2]==['/bin/launchctl','print']:return Result(self.loaded)
        if argv[:2]==['/bin/launchctl','kickstart']:return Result(self.kick)
        if argv[1:]==['computer-use','status']:return Result(0,'cua-driver: installed at '+str(self.app)+'/Contents/MacOS/cua-driver (9.9.9)\n  ok\n')
        if argv==['/usr/bin/pmset','-g','batt']:return Result(0 if self.power else 1,self.power or '')
        if argv[1:]==['config','get','kanban.max_spawn']:
            return Result(1,'','Config key not set: kanban.max_spawn\n') if self.cap is None else Result(0,str(self.cap)+'\n')
        if argv[1:3]==['config','set'] and argv[3]=='kanban.max_spawn':
            if not self.config_code:self.cap=int(argv[4])
            return Result(self.config_code)
        if argv[1:]==['config','unset','kanban.max_spawn']:
            if not self.config_code:self.cap=None
            return Result(self.config_code)
        raise AssertionError(argv)
    def go(self,apply,now=1000.0,platform='darwin'):
        report=heal.heal(self.state,apply,now=now,api=self.api,runtime=self.runtime,run=self.sh,wait=lambda _:None,link=self.link,platform=platform)
        (self.state/'monitor').mkdir(exist_ok=True);(self.state/'monitor/heal-latest.json').write_text(json.dumps(report));return report
    def fault(self,report,name):return next(f for f in report['faults'] if f['fault']==name)
    def restarts(self):return [c for c in self.calls if c[:2]==['/bin/launchctl','kickstart']]

    def test_a_present_runtime_and_a_current_link_are_left_alone(self):
        self.served=[HERE,HERE];os.symlink(self.app,self.link);r=self.go(True)
        self.assertTrue(r['healthy']);self.assertEqual(self.restarts(),[]);self.assertEqual(r['attempts'],{})
        self.assertEqual([f['found'] for f in r['faults']],[False,False,False])
    def test_report_only_names_the_repairs_and_makes_none(self):
        r=self.go(False);self.assertFalse(r['healthy']);self.assertEqual(self.restarts(),[])
        self.assertIn('would restart',self.fault(r,'service_runtime_removed')['result'])
        self.assertIn('would link',self.fault(r,'driver_app_link')['result']);self.assertFalse(self.link.is_symlink())
    def test_a_removed_runtime_is_restarted_once_when_nothing_runs_anywhere(self):
        os.symlink(self.app,self.link);r=self.go(True);f=self.fault(r,'service_runtime_removed')
        self.assertEqual(len(self.restarts()),1);self.assertEqual(self.restarts()[0][-1].split('/')[-1],heal.PAPERCLIP_LABEL)
        self.assertTrue(f['result'].startswith('repaired'));self.assertTrue(r['healthy']);self.assertEqual(r['attempts']['service_runtime_removed']['at'],1000.0)
    def test_a_live_run_in_another_company_holds_the_restart(self):
        self.live['other']=[{'status':'running'}];os.symlink(self.app,self.link);r=self.go(True)
        self.assertEqual(self.restarts(),[]);self.assertFalse(r['healthy']);self.assertIn('waiting',self.fault(r,'service_runtime_removed')['result'])
        self.live['other']=[{'status':'succeeded'}];self.assertEqual(len(self.go(True) and self.restarts()),1)
    def test_a_restart_that_did_not_help_is_not_repeated_inside_the_cooldown(self):
        self.served=[GONE,GONE];os.symlink(self.app,self.link);first=self.go(True)
        self.assertIn('still not there',self.fault(first,'service_runtime_removed')['result']);self.assertFalse(first['healthy'])
        self.calls.clear();second=self.go(True,now=1000.0+heal.COOLDOWN_SECONDS-1)
        self.assertEqual(self.restarts(),[]);self.assertIn('left for a person',self.fault(second,'service_runtime_removed')['result'])
        self.assertEqual(second['attempts']['service_runtime_removed']['at'],1000.0)
        self.calls.clear();self.go(True,now=1000.0+heal.COOLDOWN_SECONDS+1);self.assertEqual(len(self.restarts()),1)
    def test_an_unloaded_job_a_failed_kickstart_and_an_unreadable_listener_change_nothing(self):
        os.symlink(self.app,self.link);self.loaded=113;r=self.go(True)
        self.assertEqual(self.restarts(),[]);self.assertIn('not loaded',self.fault(r,'service_runtime_removed')['result'])
        self.loaded=0;self.kick=5;r=self.go(True,now=9000.0);self.assertIn('exit 5',self.fault(r,'service_runtime_removed')['result']);self.assertFalse(r['healthy'])
        self.calls.clear();r=heal.heal(self.state,True,now=99999.0,api=self.api,runtime=lambda _:None,run=self.sh,wait=lambda _:None,link=self.link,platform='darwin')
        self.assertIsNone(self.fault(r,'service_runtime_removed')['found']);self.assertEqual(self.restarts(),[]);self.assertTrue(r['healthy'])
    def test_the_driver_link_is_made_repointed_and_a_real_app_is_kept(self):
        self.served=[HERE,HERE];r=self.go(True);self.assertEqual(os.readlink(self.link),str(self.app));self.assertTrue(r['healthy'])
        self.link.unlink();os.symlink(self.old,self.link);r=self.go(True,now=1000.0+heal.COOLDOWN_SECONDS+1)
        self.assertEqual(os.readlink(self.link),str(self.app));self.assertIn('repaired',self.fault(r,'driver_app_link')['result'])
        self.link.unlink();(self.link/'Contents').mkdir(parents=True);r=self.go(True,now=99999.0)
        self.assertTrue((self.link/'Contents').is_dir());self.assertFalse(self.link.is_symlink());self.assertIn('left alone',self.fault(r,'driver_app_link')['detail'])
    def test_off_macos_a_removed_runtime_is_reported_and_left_for_a_person(self):
        r=self.go(True,platform='linux');f=self.fault(r,'service_runtime_removed')
        self.assertEqual(self.restarts(),[]);self.assertIn('by hand',f['result']);self.assertFalse(r['healthy'])
    def test_no_link_is_made_off_macos_or_when_hermes_names_no_app(self):
        self.served=[HERE,HERE];self.go(True,platform='linux');self.assertFalse(self.link.is_symlink())
        (self.app/'Contents/MacOS/cua-driver').unlink();r=self.go(True)
        self.assertFalse(self.link.is_symlink());self.assertIsNone(self.fault(r,'driver_app_link')['found'])
    def test_the_job_is_ours_bounded_and_applies_only_the_heal_script(self):
        plist=heal_plist(self.state,'/repo/scripts/heal_work_stack.py','/usr/bin/python3')
        self.assertEqual(plist['Label'],LABEL);self.assertEqual(plist['StartInterval'],600);self.assertEqual(plist['Comment'],MARKER)
        self.assertEqual(plist['ProgramArguments'][1],'/repo/scripts/heal_work_stack.py');self.assertIn('--apply',plist['ProgramArguments'])
        self.assertEqual(plist['ProgramArguments'][-1],str(self.state.resolve()/'monitor/heal-latest.json'))
        foreign=self.root/'foreign.plist';foreign.write_bytes(plistlib.dumps({'Label':LABEL,'Comment':'someone else'}))
        with self.assertRaisesRegex(ValueError,'unmanaged'):check_owned(foreign)
        ours=self.root/'ours.plist';ours.write_bytes(plistlib.dumps(plist));check_owned(ours)
        link=self.root/'link.plist';os.symlink(ours,link)
        with self.assertRaisesRegex(ValueError,'symlink'):check_owned(link)
    def test_the_copies_the_job_runs_need_no_file_of_the_checkout(self):
        # Every module of this folder the repair script imports must be among the copies, or the installed job
        # dies on its first line with its output discarded.
        lib=install_scripts(self.state,SCRIPTS,True);self.assertEqual(SCRIPTS[0],'heal_work_stack.py')
        self.assertEqual(sorted(p.name for p in lib.iterdir()),sorted(SCRIPTS))
        env={k:v for k,v in os.environ.items() if k!='PYTHONPATH'}
        r=subprocess.run([sys.executable,'-B',str(lib/SCRIPTS[0]),'--help'],capture_output=True,text=True,cwd=self.root,env=env)
        self.assertEqual(r.returncode,0,r.stderr);self.assertIn('--apply',r.stdout)
    def battery(self,percent,source='Battery Power'):
        self.power="Now drawing from '%s'\n -InternalBattery-0 (id=1)\t%d%%; discharging; 1:00 remaining present: true\n"%(source,percent)
    def holding(self,threshold=30):
        (self.state/'config.json').write_text(json.dumps({'power_hold_below_percent':threshold}))
        self.served=[HERE,HERE];os.symlink(self.app,self.link)
    def writes(self):return [c[1:] for c in self.calls if c[1:3] in (['config','set'],['config','unset'])]

    def test_no_power_hold_without_its_setting_and_none_above_it_or_on_mains(self):
        self.served=[HERE,HERE];os.symlink(self.app,self.link);self.battery(5);r=self.go(True)
        self.assertEqual(self.fault(r,'power_low')['found'],False);self.assertNotIn(['/usr/bin/pmset','-g','batt'],self.calls)
        (self.state/'config.json').write_text(json.dumps({'power_hold_below_percent':True}));self.go(True)
        self.assertNotIn(['/usr/bin/pmset','-g','batt'],self.calls)
        (self.state/'config.json').write_text(json.dumps({'power_hold_below_percent':30}))
        for percent,source in [(30,'Battery Power'),(12,'AC Power')]:
            self.battery(percent,source);r=self.go(True)
            self.assertFalse(self.fault(r,'power_low')['found']);self.assertTrue(r['healthy'])
        self.assertEqual(self.writes(),[]);self.assertFalse((self.state/heal.POWER_HOLD).exists())
    def test_on_battery_under_the_setting_new_work_is_held_once_and_released_on_mains(self):
        self.holding();self.battery(29);r=self.go(False)
        self.assertIn('would set',self.fault(r,'power_low')['result']);self.assertEqual(self.writes(),[])
        r=self.go(True,now=2000.0);f=self.fault(r,'power_low')
        self.assertEqual(self.writes(),[['config','set','kanban.max_spawn','0']]);self.assertEqual(self.cap,0)
        self.assertTrue(f['result'].startswith('holding'));self.assertFalse(r['healthy'])
        record=json.loads((self.state/heal.POWER_HOLD).read_text())
        self.assertEqual((record['previous_max_spawn'],record['percent']),(None,29));self.assertIn('T',record['held_at'])
        self.calls.clear();self.battery(20);r=self.go(True,now=2600.0)
        self.assertEqual(self.writes(),[]);self.assertIn('holding since',self.fault(r,'power_low')['result'])
        self.calls.clear();self.power=None;r=self.go(True,now=3200.0)
        self.assertEqual(self.writes(),[]);self.assertTrue(self.fault(r,'power_low')['found'])
        self.calls.clear();self.battery(21,'AC Power');r=self.go(True,now=3800.0)
        self.assertEqual(self.writes(),[['config','unset','kanban.max_spawn']]);self.assertIsNone(self.cap)
        self.assertTrue(r['healthy']);self.assertFalse((self.state/heal.POWER_HOLD).exists())
    def test_a_cap_set_before_the_hold_comes_back_and_one_set_during_it_is_kept(self):
        self.holding();self.cap=4;self.battery(10);self.go(True)
        self.assertEqual(json.loads((self.state/heal.POWER_HOLD).read_text())['previous_max_spawn'],4)
        self.battery(10,'AC Power');self.go(True,now=5000.0);self.assertEqual(self.cap,4)
        self.battery(10);self.go(True,now=6000.0);self.assertEqual(self.cap,0)
        self.cap=6;self.calls.clear();self.battery(10,'AC Power');r=self.go(True,now=7000.0)
        self.assertEqual(self.writes(),[]);self.assertEqual(self.cap,6);self.assertIn('left as it is',self.fault(r,'power_low')['result'])
        self.assertFalse((self.state/heal.POWER_HOLD).exists())
    def test_a_failed_write_leaves_no_record_and_a_failed_restore_keeps_the_hold(self):
        self.holding();self.battery(10);self.config_code=3;r=self.go(True)
        self.assertIn('exit 3',self.fault(r,'power_low')['result']);self.assertIsNone(self.cap)
        self.assertFalse((self.state/heal.POWER_HOLD).exists())
        self.config_code=0;self.go(True);self.assertEqual(self.cap,0)
        self.config_code=4;self.battery(10,'AC Power');r=self.go(True,now=9000.0)
        self.assertIn('the hold stays',self.fault(r,'power_low')['result']);self.assertEqual(self.cap,0)
        self.assertTrue((self.state/heal.POWER_HOLD).exists())
        self.config_code=0;r=self.go(True,now=9600.0);self.assertIsNone(self.cap);self.assertTrue(r['healthy'])
    def test_an_operator_pause_is_not_taken_over_and_no_hold_off_macos(self):
        self.holding();self.cap=0;self.battery(10);r=self.go(True)
        self.assertEqual(self.writes(),[]);self.assertFalse((self.state/heal.POWER_HOLD).exists());self.assertIn('already 0',self.fault(r,'power_low')['detail'])
        self.cap=None;self.calls.clear();r=self.go(True,platform='linux')
        self.assertNotIn(['/usr/bin/pmset','-g','batt'],self.calls);self.assertFalse(self.fault(r,'power_low')['found'])

    def test_only_the_enrolled_work_mac_is_healed(self):
        (self.state/'paperclip-hermes.json').write_text(json.dumps({'scope':'relay','api_base':'http://127.0.0.1:3100','hermes':'/h'}))
        with self.assertRaisesRegex(ValueError,'enrolled'):self.go(True)


if __name__=='__main__':unittest.main()
