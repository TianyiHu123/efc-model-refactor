"""Portable campaign routing with a stub predictor and temporary fixtures."""
import csv
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
import xarray as xr

import ensemble_efc
from elm.campaign import load_campaign


class CampaignTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root/'case.cfg').write_text(
            '[simulation]\nsites = TEST\ncase_names = case\n'
            '[run_lengths]\ntrans_startyear = 2021\nnyears_trans = 2\n'
            '[case_options]\nsurffile = /tmp/unused.nc\nuse_vertsoilc = .true.\n')
        (self.root/'static').mkdir()
        self.ids = ['x-7', 'alpha']
        hours = np.arange(400*24, dtype=float)/24
        depth = xr.DataArray([.01, .05], dims='levgrnd', attrs={'units': 'm'})
        for member in self.ids:
            run = self.root/'runs'/member; run.mkdir(parents=True)
            for name, units in [('H2OSOI','mm3/mm3'),('TSOI','K'),('NPP','gC/m^2/s')]:
                data = np.ones((len(hours), 2, 1)) if name != 'NPP' else np.ones((len(hours), 1))
                dims = ('time','levgrnd','lndgrid') if name != 'NPP' else ('time','lndgrid')
                ds = xr.Dataset({name:(dims,data,{'units':units})},
                                coords={'time':('time',hours,{'units':'days since 2021-01-01 00:00:00','calendar':'noleap'})})
                if name != 'NPP': ds = ds.assign_coords(levgrnd=depth)
                ds.to_netcdf(run/f'{name}.nc')
        with (self.root/'members.csv').open('w',newline='') as f:
            w=csv.writer(f);w.writerow(['member_id','run_dir'])
            for member in self.ids:w.writerow([member,f'runs/{member}'])
        self.data = {'reference_id':'portable-test-v1','site':'TEST','control_case':'case',
                     'elm_config':'case.cfg','neon_csv_root':'static','member_inventory':'members.csv',
                     'prediction_start':'2022-02-01','prediction_end':'2022-02-03',
                     'active_layers':2,'diagnostic_members':['alpha'],'diagnostic_layers':[2]}
        self.campaign_path = self.root/'campaign.json'
        self.campaign_path.write_text(json.dumps(self.data))
        self.campaign = load_campaign(self.campaign_path)

    def test_config_and_order(self):
        c=self.campaign
        self.assertEqual(c.ids,self.ids)
        self.assertEqual(c.select(index=0),['x-7'])
        self.assertEqual(c.select(index=1),['alpha'])
        self.assertEqual(c.select('alpha,x-7'),['alpha','x-7'])
        with self.assertRaisesRegex(ValueError,'unknown'):c.select('g00001')
        with self.assertRaisesRegex(ValueError,'duplicate'):c.select('alpha,alpha')
        with self.assertRaisesRegex(ValueError,'combined'):c.select('alpha',index=0)
        self.assertEqual(c.run_dir('alpha'),self.root/'runs/alpha')
        bad=dict(self.data,site='ABBY');self.campaign_path.write_text(json.dumps(bad))
        with self.assertRaisesRegex(ValueError,'differs'):load_campaign(self.campaign_path)

    def test_stub_pipeline_complete_population(self):
        c=self.campaign;attempt=self.root/'test'/'attempt1'
        ensemble_efc.inventory(c,attempt,c.ids)
        rows=json.loads((attempt/'source_inventory.json').read_text())
        self.assertEqual([x['status'] for x in rows],['inputs_present']*2)
        self.assertIn('2021-01-01/2022-02-04',rows[0]['coverage'])
        def stub(cmd, **kwargs):
            member=cmd[cmd.index('--member-id')+1]
            self.assertEqual(cmd[0],sys.executable)
            self.assertEqual(cmd[cmd.index('--prediction-start')+1],c.start)
            self.assertEqual(cmd[cmd.index('--prediction-end')+1],c.end)
            out=Path(cmd[cmd.index('--output-dir')+1])
            data=np.array([[1.,2.],[2.,3.],[3.,4.]]) + (0 if member=='x-7' else 1)
            ds=xr.Dataset({'lignin_mean':(('time','soil_layer'),data)},
                          coords={'time':pd.date_range(c.start,c.end),'soil_layer':[1,2],
                                  'soil_node_depth_cm':('soil_layer',[1.,5.])},
                          attrs={'member_id':member,'outcomes':'Lignin','site':'TEST','control_case':'case'})
            ds.to_netcdf(out/f'{member}_EFC_predictions.nc')
        with patch('ensemble_efc.subprocess.run',side_effect=stub):
            ensemble_efc.raw_one(c,attempt,'x-7',1)
            with self.assertRaises((FileNotFoundError,ValueError)):
                ensemble_efc.freeze(c,attempt,c.ids)
            ensemble_efc.raw_one(c,attempt,'alpha',1)
            ensemble_efc.raw_one(c,attempt,'x-7',1)  # validated resume skips stub
        ensemble_efc.freeze(c,attempt,c.ids)
        for member in c.ids: ensemble_efc.normalized_one(c,attempt,member)
        ensemble_efc.result_index(c,attempt,c.ids)
        ensemble_efc.diagnostics(c,attempt)
        index=json.loads((attempt/'result_index.json').read_text())
        self.assertTrue(all(x['raw_state']==x['normalized_state']=='completed' for x in index))
        self.assertTrue((attempt/'diagnostics/representative_modes.png').is_file())
        with xr.open_dataset(attempt/'normalized/alpha/lignin.nc') as ds:
            np.testing.assert_allclose(ds.lignin_mean_minmax.values, [[1/3,1/3],[2/3,2/3],[1.,1.]])

    def test_submission_example_uses_inventory_ordinals_and_dependencies(self):
        fake_bin=self.root/'bin';fake_bin.mkdir()
        fake_sbatch=fake_bin/'sbatch'
        fake_sbatch.write_text('#!/bin/bash\n'
                               'n=$(cat "$EFC_FAKE_COUNTER" 2>/dev/null || echo 0)\n'
                               'n=$((n+1)); echo "$n" > "$EFC_FAKE_COUNTER"\n'
                               'printf "%s\\n" "$*" >> "$EFC_FAKE_LOG"\n'
                               'echo "job$n"\n')
        fake_sbatch.chmod(0o755)
        repo=Path(__file__).resolve().parents[1]
        env=dict(os.environ,PATH=f'{fake_bin}:{os.environ["PATH"]}',
                 EFC_FAKE_COUNTER=str(self.root/'counter'),EFC_FAKE_LOG=str(self.root/'sbatch.log'),
                 EFC_PYTHON=sys.executable,EFC_REPO=str(repo),EFC_CAMPAIGN=str(self.campaign_path),
                 EFC_ATTEMPT=str(self.root/'test'/'attempt1'),EFC_ACCOUNT='test',
                 EFC_QOS='shared',EFC_CONSTRAINT='cpu',EFC_ARRAY_CONCURRENCY='2',EFC_JOBS='1')
        (self.root/'test').mkdir()
        result=subprocess.run(['bash',str(repo/'slurm/submit_ensemble_example.sh')],
                              env=env,text=True,capture_output=True,check=True)
        self.assertIn('members=2 raw=job1 reference=job2 normalized=job3 diagnostics=job4',result.stdout)
        lines=(self.root/'sbatch.log').read_text().splitlines()
        self.assertEqual(len(lines),4)
        self.assertIn('--array=0-1%2',lines[0]);self.assertIn('--array=0-1%2',lines[2])
        self.assertIn('--dependency=afterok:job1',lines[1])
        self.assertIn('--dependency=afterok:job2',lines[2])
        self.assertIn('--dependency=afterok:job3',lines[3])


if __name__=='__main__': unittest.main()
