"""Raw-only completion and index checks with an arbitrary member ID."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cftime
import numpy as np
import xarray as xr

from elm.campaign import Campaign
from elm.combined import Handoff, Member
from elm.combined_raw import validate
from ensemble_efc import identity, raw_index, raw_one, write_json


class CombinedRawIndexTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.attempt = root/'test'/'attempt1'
        self.member = Member('odd-17',7,root/'spin',root/'hist')
        for run in (self.member.spinup,self.member.historical):
            run.mkdir()
            for name in ('H2OSOI','TSOI','NPP'):
                (run/f'{name}.nc').write_bytes(b'fixture')
        self.contract = {'site':'TEST','control_case':'test','prediction_calendar':['2013-01-01','2024-12-31'],
                         'prediction_days':4380,'active_decomposition_layer_indices_zero_based':list(range(10)),
                         'levgrnd_m':list(np.arange(1,11,dtype=float)/100),
                         'joint_reference_id':'planned','warmup_days':365,
                         'source_windows':{},'model_meteorology_synthetic_year_map':[],
                         'prediction_slices_zero_based_half_open':{'spinup':[0,1825],
                                                                    'historical':[1825,4380]},
                         'source_config_sha256':'config','surface_sha256':'surface',
                         'neon_csv_sha256':'neon'}
        handoff = Handoff(root/'summary.json','summary',root/'site.json','sitehash',
                          root/'accepted.jsonl','inventoryhash','TEST',self.contract,
                          (self.member,))
        self.campaign = Campaign(root/'campaign.json','planned','TEST','test',root/'cfg',
                                 root,(('odd-17',self.member.historical),),
                                 '2013-01-01','2024-12-31',10,('odd-17',),(1,10),handoff)
        self.raw = self.attempt/'raw'/'odd-17'/'lignin.nc'
        self.raw.parent.mkdir(parents=True)
        dates = [cftime.DatetimeNoLeap(y,m,d) for y in range(2013,2025)
                 for m,length in enumerate((31,28,31,30,31,30,31,31,30,31,30,31),1)
                 for d in range(1,length+1)]
        values = np.ones((4380,10))
        ds = xr.Dataset({f'lignin_{s}':(('time','soil_layer'),values.copy())
                         for s in ('mean','median','sd','q025','q975')},
                        coords={'time':('time',dates),'soil_layer':np.arange(1,11),
                                'soil_node_depth_cm':('soil_layer',np.asarray(self.contract['levgrnd_m'])*100)},
                        attrs={'input_mode':'two_segment','site':'TEST','member_id':'odd-17',
                               'sample_row':7,'outcomes':'Lignin','control_case':'test',
                               'planned_joint_reference_id':'planned','warmup_days':365,
                               'source_config_sha256':'config','surface_sha256':'surface',
                               'neon_csv_sha256':'neon',
                               'spinup_run_dir':str(self.member.spinup),
                               'historical_run_dir':str(self.member.historical),
                               'phase_slices_json':json.dumps(self.contract['prediction_slices_zero_based_half_open']),
                               'physical_windows_json':'{}','year_map_json':'[]',
                               'all_source_depths_cm_json':json.dumps((np.asarray(self.contract['levgrnd_m'])*100).tolist())})
        ds.soil_node_depth_cm.attrs['units']='cm'
        ds.time.encoding.update(calendar='noleap',units='days since 2013-01-01 00:00:00')
        ds.to_netcdf(self.raw)
        self.details = validate(self.raw,'odd-17',self.contract,7,
                                self.member.spinup,self.member.historical)
        write_json(self.raw.with_suffix('.json'),
                   {'state':'completed','identity':identity(self.campaign,'odd-17',self.attempt),
                    **self.details})

    def test_valid_reuse_and_raw_only_index(self):
        with patch('ensemble_efc.subprocess.run',side_effect=AssertionError('inference reran')):
            raw_one(self.campaign,self.attempt,'odd-17',1)
        raw_index(self.campaign,self.attempt,self.campaign.ids)
        index = json.loads((self.attempt/'raw_result_index.json').read_text())
        self.assertEqual(index[0]['state'],'completed')
        summary = json.loads((self.attempt/'raw_result_summary.json').read_text())
        self.assertEqual(summary['members_completed'],1)
        self.assertFalse((self.attempt/'shared_reference.json').exists())
        self.assertFalse((self.attempt/'normalized').exists())

    def test_changed_raw_or_completion_rejected(self):
        record = self.raw.with_suffix('.json')
        saved = json.loads(record.read_text())
        saved['sha256']='wrong'
        write_json(record,saved)
        with self.assertRaisesRegex(ValueError,'existing raw/completion'):
            raw_one(self.campaign,self.attempt,'odd-17',1)
        with self.assertRaisesRegex(ValueError,'raw members invalid'):
            raw_index(self.campaign,self.attempt,self.campaign.ids)
        self.assertEqual(json.loads((self.attempt/'raw_result_index.json').read_text())[0]['state'],
                         'failed')


if __name__ == '__main__':
    unittest.main()
