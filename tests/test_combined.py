"""Scheduler-free checks of the production physical-bounds reader."""
import json
import tempfile
import unittest
from pathlib import Path

import cftime
import numpy as np
import xarray as xr

from elm.combined import Member, checked, digest, inspect_driver, read_combined, verify_member_rows
from elm.combined_raw import validate as validate_raw
from elm.io import _noleap_dates
from elm.features import layer_features


def _number(date, epoch):
    y, m, d = map(int, date.split('-'))
    return cftime.date2num(cftime.DatetimeNoLeap(y, m, d), epoch, 'noleap')


def _driver(path, name, start, end, epoch, value, depths):
    n = round((_number(end, epoch) - _number(start, epoch))*24)
    lo = _number(start, epoch) + np.arange(n, dtype=np.float64)/24
    hi = _number(start, epoch) + (np.arange(n, dtype=np.float64)+1)/24
    values = np.full((n, 1) if name == 'NPP' else (n, 15, 1), value, np.float32)
    dims = ('time', 'lndgrid') if name == 'NPP' else ('time', 'levgrnd', 'lndgrid')
    ds = xr.Dataset({name: (dims, values,
                            {'units': {'NPP':'gC/m^2/s','TSOI':'K','H2OSOI':'mm3/mm3'}[name],
                             'cell_methods': 'time: mean'}),
                     'time_bounds': (('time','nbnd'), np.stack((lo,hi), axis=1))},
                    coords={'time': ('time', hi.astype(np.float32),
                                     {'units':epoch,'calendar':'noleap','bounds':'time_bounds'})})
    if name != 'NPP':
        ds = ds.assign_coords(levgrnd=('levgrnd', depths, {'units':'m'}))
    ds.to_netcdf(path)


class PhysicalReaderTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.depths = np.arange(1, 16, dtype=np.float32)/100

    def test_early_float32_midnight_and_bad_axis(self):
        path = self.root/'H2OSOI.nc'
        epoch = 'days since 0001-01-01 00:00:00'
        _driver(path, 'H2OSOI', '0201-01-01', '0201-01-03', epoch, .25, self.depths)
        axis, z, daily = inspect_driver(path, 'H2OSOI', '0201-01-02', '0201-01-03',
                                         '0201-01-01', '0201-01-03', epoch,
                                         self.depths, True)
        self.assertEqual(len(axis), 24)
        self.assertEqual(daily.shape, (1, 15))
        np.testing.assert_array_equal(daily, .25)
        np.testing.assert_array_equal(z, self.depths)
        with xr.open_dataset(path, decode_times=False) as source:
            broken = source.load()
        broken['time_bounds'].values[24,0] += 1/24
        broken.to_netcdf(path)
        with self.assertRaisesRegex(ValueError, 'shifted/gapped'):
            inspect_driver(path, 'H2OSOI', '0201-01-02', '0201-01-03',
                           '0201-01-01', '0201-01-03', epoch, self.depths, False)

    def test_reader_rejects_wrong_metadata_shape_depth_and_payload(self):
        path = self.root/'TSOI.nc'
        epoch = 'days since 0001-01-01 00:00:00'
        def inspect(read=True):
            return inspect_driver(path,'TSOI','0201-01-01','0201-01-03',
                                  '0201-01-01','0201-01-03',epoch,self.depths,read)
        _driver(path,'TSOI','0201-01-01','0201-01-03',epoch,280,self.depths)
        with self.assertRaisesRegex(ValueError,'units/calendar'):
            inspect_driver(path,'TSOI','0201-01-01','0201-01-03',
                           '0201-01-01','0201-01-03',
                           'days since 0201-01-01 00:00:00',self.depths,False)
        with xr.open_dataset(path,decode_times=False) as source:
            base = source.load()
        bad = base.copy(deep=True); bad['TSOI'].attrs['units']='C'; bad.to_netcdf(path)
        with self.assertRaisesRegex(ValueError,'units/calendar'):inspect(False)
        bad = base.copy(deep=True); bad['levgrnd'].values[1] += .01; bad.to_netcdf(path)
        with self.assertRaisesRegex(ValueError,'depth mismatch'):inspect(False)
        bad = base.isel(levgrnd=slice(0,10)); bad.to_netcdf(path)
        with self.assertRaisesRegex(ValueError,'depth geometry'):inspect(False)
        _driver(path,'TSOI','0201-01-01','0201-01-03',epoch,280,self.depths)
        with xr.open_dataset(path,decode_times=False) as source:
            base = source.load()
        bad = base.copy(deep=True); bad['TSOI'].values[0,0,0] = np.nan; bad.to_netcdf(path)
        with self.assertRaisesRegex(ValueError,'nonfinite/masked'):inspect(True)

    def test_combined_production_path_and_noleap_history(self):
        spin = self.root/'spin'; hist = self.root/'hist'
        spin.mkdir(); hist.mkdir()
        epochs = ('days since 0001-01-01 00:00:00', 'days since 2018-01-01 00:00:00')
        for folder, start, end, epoch, sm in ((spin,'0201-01-01','0211-01-01',epochs[0],.2),
                                              (hist,'2018-01-01','2025-01-01',epochs[1],.4)):
            for name, value in (('H2OSOI',sm),('TSOI',280),('NPP',-.001)):
                _driver(folder/f'{name}.nc', name, start, end, epoch, value, self.depths)
        contract = {'levgrnd_m':self.depths.tolist(),
                    'source_epochs':{'spinup':epochs[0], 'historical':epochs[1]},
                    'source_windows':{'spinup_full':['0201-01-01','0211-01-01',87600],
                                      'spinup_predictor_slice':['0205-01-01','0211-01-01',52560],
                                      'historical':['2018-01-01','2025-01-01',61320]},
                    'model_meteorology_synthetic_year_map':[{'predictor_year':2012}],
                    'daily_input_days':4745,
                    'prediction_calendar':['2013-01-01','2024-12-31']}
        daily = read_combined(Member('arbitrary-id', 7, spin, hist), contract)
        self.assertEqual((len(daily.dates), daily.nlayer), (4745,15))
        self.assertEqual(daily.sm.dtype, np.float64)
        self.assertEqual(str(daily.dates[2190].date()), '2018-01-01')
        self.assertEqual(str(daily.dates[2555].date()), '2019-01-01')
        self.assertNotIn('2016-02-29', [str(x.date()) for x in daily.dates])
        np.testing.assert_allclose(daily.sm[1825:2190], .2)
        np.testing.assert_allclose(daily.sm[2190:], .4)
        np.testing.assert_allclose(daily.sm[2190-365:2190], .2)
        self.assertEqual(np.count_nonzero(np.isclose(daily.sm[2191-365:2191,0], .4)), 1)
        np.testing.assert_allclose(daily.sm[2555-365:2555], .4)
        np.testing.assert_allclose(daily.npp, -.001, atol=1e-10)
        self.assertEqual((len(daily.dates)-365, 2190-365, 4745-2190),
                         (4380,1825,2555))

    def test_raw_cf_round_trip_and_rejection(self):
        path = self.root/'raw.nc'
        dates = [cftime.DatetimeNoLeap(y,m,d)
                 for y in range(2013,2025)
                 for m,length in enumerate((31,28,31,30,31,30,31,31,30,31,30,31),1)
                 for d in range(1,length+1)]
        a = np.ones((4380,10))
        ds = xr.Dataset({f'lignin_{s}':(('time','soil_layer'), a.copy())
                         for s in ('mean','median','sd','q025','q975')},
                        coords={'time':('time',dates), 'soil_layer':np.arange(1,11),
                                'soil_node_depth_cm':('soil_layer',
                                                      np.arange(1,11,dtype=float)/100*100)},
                        attrs={'input_mode':'two_segment','site':'TEST','member_id':'alpha',
                               'sample_row':7,'outcomes':'Lignin','control_case':'test',
                               'planned_joint_reference_id':'planned','warmup_days':365,
                               'phase_slices_json':'{}','year_map_json':'[]',
                               'physical_windows_json':'{}',
                               'all_source_depths_cm_json':json.dumps(
                                   (np.arange(1,11,dtype=float)/100*100).tolist())})
        ds.soil_node_depth_cm.attrs['units'] = 'cm'
        ds.time.encoding.update(calendar='noleap',
                                units='days since 2013-01-01 00:00:00')
        ds.to_netcdf(path)
        contract = {'site':'TEST','prediction_calendar':['2013-01-01','2024-12-31'],
                    'prediction_days':4380,'active_decomposition_layer_indices_zero_based':list(range(10)),
                    'levgrnd_m':list(np.arange(1,11,dtype=float)/100),
                    'joint_reference_id':'planned','warmup_days':365,'control_case':'test'}
        details = validate_raw(path,'alpha',contract,7)
        self.assertEqual(details['days'],4380)
        with xr.open_dataset(path) as source:
            bad = source.load()
        bad['lignin_sd'].values[0,0] = -1
        bad.to_netcdf(path)
        with self.assertRaisesRegex(ValueError,'SD/quantile'):
            validate_raw(path,'alpha',contract,7)

    def test_trained_features_do_not_depend_on_year_labels(self):
        count = 370
        sm = (.2 + .05*np.sin(np.arange(count)/17)).reshape(-1,1)
        st = (280 + 4*np.sin(np.arange(count)/60)).reshape(-1,1)
        npp = np.arange(count,dtype=float)*1e-7
        first = layer_features(_noleap_dates(2012,count),sm,st,npp,0,1.0,'TEST')
        shifted = layer_features(_noleap_dates(2032,count),sm,st,npp,0,1.0,'TEST')
        for table in (first,shifted):
            table['c/n'] = 13.0
            table['soil c (%)'] = 2.5
        for feature in ('SM_theta_res_Y_esm','A_Y_T','c/n',
                        'SM_tau_Y_esm','soil c (%)'):
            np.testing.assert_array_equal(first[feature],shifted[feature])

    def test_handoff_member_ids_stages_and_hash_rejection(self):
        contract = {'final_case':'test_final','historical_case':'test_hist'}
        rows, audited = [], []
        for i in (1,2):
            member_id = f'g{i:05d}'
            paths = {}
            products = {}
            for stage, case in (('spinup','test_final'),('historical','test_hist')):
                run = self.root/case/member_id
                run.mkdir(parents=True)
                paths[stage] = str(run)
                products[stage] = {}
                for name in ('H2OSOI','TSOI','NPP'):
                    file = run/f'{name}.nc'
                    file.write_bytes(b'accepted')
                    products[stage][name] = {'path':str(file)}
            rows.append({'site':'TEST','member_id':member_id,'sample_row':str(i),
                         'spinup_run_dir':paths['spinup'],
                         'historical_run_dir':paths['historical']})
            audited.append({'site':'TEST','member_id':member_id,'sample_row':i,
                            'success':True,'spinup_run_dir':paths['spinup'],
                            'historical_run_dir':paths['historical'],
                            'final_case':'test_final','historical_case':'test_hist',
                            'products':products})
        self.assertEqual(len(verify_member_rows(rows,audited,contract,'TEST')),2)
        bad = [dict(x) for x in rows]; bad[1]['member_id']='g00001'
        with self.assertRaisesRegex(ValueError,'identity/order'):
            verify_member_rows(bad,audited,contract,'TEST')
        bad = [dict(x) for x in rows]; bad[1]['spinup_run_dir']=bad[1]['historical_run_dir']
        with self.assertRaisesRegex(ValueError,'stage path'):
            verify_member_rows(bad,audited,contract,'TEST')
        with self.assertRaisesRegex(ValueError,'incomplete'):
            verify_member_rows(rows[:1],audited,contract,'TEST')
        file = self.root/'hash.txt'; file.write_text('original')
        checked(file,digest(file))
        file.write_text('changed')
        with self.assertRaisesRegex(ValueError,'changed accepted input'):
            checked(file,digest(self.root/'test_final/g00001/H2OSOI.nc'))


if __name__ == '__main__':
    unittest.main()
